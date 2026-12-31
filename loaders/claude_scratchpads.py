# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Map Claude Code scratchpad directories back to their owning project."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path, PureWindowsPath

from loaders.cache_quarantine import quarantine, remove_if_unchanged
from loaders.claude_paths import claude_config_dirs
from usage_common.atomic_json import write_atomic_json
from usage_common.project_resolver import (
    project_from_encoded_path,
    resolve_conversation_start_project,
)

SCRATCHPAD_CACHE_PATH = Path(os.path.expanduser("~/.usage/scratchpad_projects.json"))
_SCHEMA_VERSION = 1
_MAX_SCAN_LINES = 100
_MAX_SCAN_BYTES = 2 * 1024 * 1024
_SCAN_INTERVAL_S = 5.0

_SCRATCHPAD_DIR_RE = re.compile(rb'"scratchpadDirectory"\s*:\s*"((?:[^"\\]|\\.)*)"')
_CWD_RE = re.compile(rb'"cwd"\s*:\s*"((?:[^"\\]|\\.)*)"')
_LEGACY_SCRATCHPAD_RE = re.compile(r"/claude-\d+/(-[^/]+)/")

_monotonic = time.monotonic
_lock = threading.Lock()
_projects: dict[str, str] = {}
_scanned_files: set[Path] = set()
_loaded_path: Path | None = None
_last_scan_at: float | None = None


def _reset_cache() -> None:
    """Clear in-memory scratchpad state (used by tests)."""
    global _loaded_path, _last_scan_at
    with _lock:
        _projects.clear()
        _scanned_files.clear()
        _loaded_path = None
        _last_scan_at = None


def _normalize_scratchpad_root(path: str | Path) -> str:
    if isinstance(path, str) and os.name != "nt" and PureWindowsPath(path).is_absolute():
        return str(PureWindowsPath(path))
    return str(Path(os.path.expanduser(str(path))).resolve(strict=False))


def _project_from_claude_scratchpad(cwd: str) -> str:
    """Claude Code's legacy temp folders carry the encoded path of the project that opened them."""
    match = _LEGACY_SCRATCHPAD_RE.search(cwd.rstrip("/") + "/")
    if match is None:
        return ""
    root = Path(os.sep)
    return resolve_conversation_start_project("", root / match.group(1) / "session.jsonl", root)


def _decode_json_string(raw_inner: bytes) -> str:
    try:
        value = json.loads(b'"' + raw_inner + b'"')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return ""
    return value if isinstance(value, str) else ""


def _ensure_loaded_locked() -> bool:
    global _loaded_path

    if _loaded_path == SCRATCHPAD_CACHE_PATH:
        return True
    _projects.clear()
    _scanned_files.clear()
    _loaded_path = SCRATCHPAD_CACHE_PATH
    try:
        _projects.update(_read_projects(SCRATCHPAD_CACHE_PATH))
    except OSError:
        return False
    return True


def _read_projects(cache_path: Path) -> dict[str, str]:
    try:
        raw = cache_path.read_bytes()
    except FileNotFoundError:
        return {}

    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        reason = "decode-error" if isinstance(exc, UnicodeDecodeError) else "json-error"
        quarantine(cache_path, reason, expected_bytes=raw)
        remove_if_unchanged(cache_path, raw)
        return {}

    if not isinstance(payload, dict):
        quarantine(cache_path, "not-a-mapping", expected_bytes=raw)
        remove_if_unchanged(cache_path, raw)
        return {}

    version = payload.get("schema_version")
    if version != _SCHEMA_VERSION:
        return {}

    projects = payload.get("projects")
    if not isinstance(projects, dict):
        quarantine(cache_path, "invalid-payload", expected_bytes=raw)
        remove_if_unchanged(cache_path, raw)
        return {}

    return {
        key: value
        for key, value in projects.items()
        if isinstance(key, str) and isinstance(value, str) and key and value
    }


def _scan_jsonl_header(jsonl_path: Path) -> tuple[str, str, bool]:
    """Scan up to 100 lines / 2 MB for scratchpadDirectory and its cwd.

    Returns ``(scratchpad_dir, cwd, scan_completed)``. Files shorter than both
    limits without a match stay marked incomplete so the next pass re-reads them.
    """
    bytes_read = 0
    lines_read = 0
    last_cwd = ""
    try:
        with jsonl_path.open("rb") as handle:
            while lines_read < _MAX_SCAN_LINES and bytes_read < _MAX_SCAN_BYTES:
                remaining = _MAX_SCAN_BYTES - bytes_read
                raw_line = handle.readline(remaining)
                if not raw_line:
                    break
                bytes_read += len(raw_line)
                lines_read += 1
                if b'"cwd"' in raw_line:
                    cwd_match = _CWD_RE.search(raw_line)
                    if cwd_match is not None:
                        decoded_cwd = _decode_json_string(cwd_match.group(1))
                        if decoded_cwd:
                            last_cwd = decoded_cwd
                if b'"scratchpadDirectory"' in raw_line:
                    dir_match = _SCRATCHPAD_DIR_RE.search(raw_line)
                    if dir_match is not None:
                        found_dir = _decode_json_string(dir_match.group(1))
                        if found_dir:
                            return found_dir, last_cwd, True
    except OSError:
        return "", "", False

    scan_completed = lines_read >= _MAX_SCAN_LINES or bytes_read >= _MAX_SCAN_BYTES
    return "", "", scan_completed


def _scan_unseen_logs_locked() -> bool:
    changed = False
    for config_dir in claude_config_dirs():
        projects_dir = config_dir / "projects"
        if not projects_dir.is_dir():
            continue
        for jsonl_path in projects_dir.glob("*/*.jsonl"):
            if jsonl_path in _scanned_files:
                continue
            found_dir, found_cwd, scan_completed = _scan_jsonl_header(jsonl_path)
            if found_dir:
                found_key = _normalize_scratchpad_root(found_dir)
                project = resolve_conversation_start_project(found_cwd, jsonl_path, projects_dir)
                if not project:
                    project = project_from_encoded_path(jsonl_path, projects_dir)
                if project and project != "unknown" and _projects.get(found_key) != project:
                    _projects[found_key] = project
                    changed = True
                _scanned_files.add(jsonl_path)
            elif scan_completed:
                _scanned_files.add(jsonl_path)
    return changed


def resolve_scratchpad_project(scratchpad_root: str | Path) -> str:
    """Resolve a scratchpad root directory to its owning Claude project name."""
    legacy_project = _project_from_claude_scratchpad(str(scratchpad_root))
    if legacy_project:
        return legacy_project

    key = _normalize_scratchpad_root(scratchpad_root)
    with _lock:
        loaded = _ensure_loaded_locked()
        cached = _projects.get(key)
        if cached:
            return cached

        now = _monotonic()
        global _last_scan_at
        if _last_scan_at is not None and (now - _last_scan_at) < _SCAN_INTERVAL_S:
            return ""
        _last_scan_at = now

        if _scan_unseen_logs_locked() and loaded:
            # The app and a report run at the same time; keep what the other one saved.
            try:
                saved = _read_projects(SCRATCHPAD_CACHE_PATH)
            except OSError:
                return _projects.get(key, "")
            for saved_key, saved_project in saved.items():
                _projects.setdefault(saved_key, saved_project)
            write_atomic_json(
                SCRATCHPAD_CACHE_PATH,
                {"schema_version": _SCHEMA_VERSION, "projects": dict(_projects)},
            )
        return _projects.get(key, "")
