# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

import math
import os
import sys
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loaders.claude_paths import claude_config_dirs
from loaders.jsonl_utils import iter_jsonl_dicts
from usage_common.project_resolver import resolve_conversation_project, resolve_project_name
from usage_common.time_utils import parse_optional_iso8601_utc

from .types import AgentInfo


@dataclass
class UsageEntry:
    timestamp: datetime
    session_id: str
    message_id: str
    request_id: str
    model: str
    input_tokens: int
    output_tokens: int
    cache_creation_tokens: int
    cache_read_tokens: int
    cost_usd: float | None
    project: str
    agent_id: str
    cache_creation_1h_tokens: int = 0
    message_count: int = 1

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_creation_tokens
            + self.cache_read_tokens
        )

    @property
    def dedup_key(self) -> str:
        return f"{self.message_id}:{self.request_id}"


# Must exceed a real user's session file count (loaders/history_loader.py explains
# why): at 512, a machine with 822 files re-parsed every file on each report.
_FILE_CACHE_MAXSIZE = 4096
_file_cache_maxsize = 0
_file_cache: OrderedDict[Path, tuple[float, int, list[UsageEntry]]] = OrderedDict()


def detect() -> AgentInfo | None:
    for d in get_claude_dirs():
        if Path(d).is_dir():
            return AgentInfo(
                id="claude-code",
                name="Claude Code",
                data_dir=d,
                installed=True,
            )
    return None


def load_entries(hours_back: int = 0) -> list[UsageEntry]:
    global _file_cache_maxsize

    entries: list[UsageEntry] = []
    seen: set[str] = set()
    cutoff = None
    if hours_back > 0:
        from datetime import timedelta

        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_back)

    path_pairs: list[tuple[Path, Path]] = []
    for base_dir in get_claude_dirs():
        base = Path(base_dir)
        if not base.is_dir():
            continue
        for jsonl_path in base.rglob("*.jsonl"):
            path_pairs.append((base, jsonl_path))

    _file_cache_maxsize = max(_file_cache_maxsize, 2 * len(path_pairs))
    path_set = {jsonl_path for _, jsonl_path in path_pairs}
    for cached_path in list(_file_cache):
        if cached_path not in path_set and not cached_path.exists():
            del _file_cache[cached_path]

    for base, jsonl_path in path_pairs:
        fallback_project = extract_project_from_dir(jsonl_path, base)
        parse_jsonl(jsonl_path, fallback_project, entries, seen, cutoff, projects_dir=base)

    entries.sort(key=lambda e: e.timestamp)
    return entries


def get_claude_dirs() -> list[str]:
    dirs = [str(path / "projects") for path in claude_config_dirs()]
    for projects_dir in (
        os.path.expanduser("~/.claude/projects"),
        os.path.expanduser("~/.config/claude/projects"),
    ):
        if projects_dir not in dirs:
            dirs.append(projects_dir)
    return dirs


def project_from_cwd(cwd: str) -> str:
    # Same resolver as the Codex, Grok and Antigravity loaders: a session started
    # in a repo subfolder (panels/, tests/) counts toward the repo, not a new project.
    return resolve_project_name(cwd)


def extract_project_from_dir(jsonl_path: Path, base: Path) -> str:
    rel = jsonl_path.relative_to(base)
    project_dir = str(rel.parts[0]) if rel.parts else "unknown"
    decoded = project_dir.replace("-", os.sep).strip(os.sep)
    home = os.path.expanduser("~").strip(os.sep)
    if decoded.startswith(home):
        decoded = decoded[len(home) :].strip(os.sep)
    parts = decoded.split(os.sep)
    return parts[-1] if parts else "unknown"


def _projects_dir_for_path(jsonl_path: Path) -> Path | None:
    for base_dir in get_claude_dirs():
        base = Path(base_dir)
        if jsonl_path.is_relative_to(base):
            return base
    return None


def parse_jsonl(
    path: Path,
    project: str,
    entries: list[Any],
    seen: set[str],
    cutoff: datetime | None,
    *,
    projects_dir: Path | None = None,
) -> None:
    if projects_dir is None:
        projects_dir = _projects_dir_for_path(path)
    try:
        st = path.stat()
    except (OSError, PermissionError) as exc:
        _debug_file_error("failed to stat Claude log", path, exc)
        return

    cached = _file_cache.get(path)
    parsed_entries: list[UsageEntry]
    if cached is not None and cached[0] == st.st_mtime and cached[1] == st.st_size:
        _file_cache.move_to_end(path)
        parsed_entries = cached[2]
    else:
        by_key: dict[str, UsageEntry] = {}
        try:
            for data in iter_jsonl_dicts(path):
                if data.get("type") != "assistant":
                    continue

                for entry in _parse_assistant_entry(
                    data,
                    project,
                    jsonl_path=path,
                    projects_dir=projects_dir,
                ):
                    kept = by_key.setdefault(entry.dedup_key, entry)
                    # Subagent transcripts log one request several times while it streams,
                    # with output_tokens still growing, so keep the largest, not the first.
                    # Without ids the key cannot tell requests apart, so never merge those.
                    if entry.message_id or entry.request_id:
                        kept.output_tokens = max(kept.output_tokens, entry.output_tokens)
        except (OSError, PermissionError, UnicodeDecodeError) as exc:
            _debug_file_error("failed to read Claude log", path, exc)
            return
        parsed_entries = list(by_key.values())

        if path not in _file_cache and len(_file_cache) >= max(
            _FILE_CACHE_MAXSIZE, _file_cache_maxsize
        ):
            _file_cache.popitem(last=False)
        _file_cache[path] = (st.st_mtime, st.st_size, parsed_entries)

    for entry in parsed_entries:
        if cutoff and entry.timestamp < cutoff:
            continue

        if entry.dedup_key in seen:
            continue
        seen.add(entry.dedup_key)

        entries.append(entry)


def _parse_assistant_entry(
    data: dict[str, Any],
    project: str,
    *,
    jsonl_path: Path | None = None,
    projects_dir: Path | None = None,
) -> list[UsageEntry]:
    message = data.get("message")
    if not message or not isinstance(message, dict):
        return []

    usage = message.get("usage")
    if not usage or not isinstance(usage, dict):
        return []

    input_tokens = _as_int(usage.get("input_tokens"))
    output_tokens = _as_int(usage.get("output_tokens"))
    cache_creation = _as_int(usage.get("cache_creation_input_tokens"))
    cache_read = _as_int(usage.get("cache_read_input_tokens"))
    cache_creation_details = usage.get("cache_creation")
    cache_creation_1h_tokens = (
        _as_int(cache_creation_details.get("ephemeral_1h_input_tokens"))
        if isinstance(cache_creation_details, dict)
        else 0
    )

    ts = parse_optional_iso8601_utc(data.get("timestamp", ""))
    if ts is None:
        return []

    message_id = message.get("id", "")
    request_id = data.get("requestId") or ""
    model = message.get("model", "unknown")
    session_id = data.get("sessionId", "")
    cost_usd = _as_optional_float(data.get("costUSD"))

    cwd = data.get("cwd", "")
    if jsonl_path is not None and projects_dir is not None:
        project = resolve_conversation_project(
            cwd if isinstance(cwd, str) else "",
            jsonl_path,
            projects_dir,
        )
    elif cwd:
        project = project_from_cwd(cwd)

    entries: list[UsageEntry] = []
    if input_tokens or output_tokens or cache_creation or cache_read:
        entries.append(
            UsageEntry(
                timestamp=ts,
                session_id=session_id,
                message_id=message_id,
                request_id=request_id,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_creation_tokens=cache_creation,
                cache_read_tokens=cache_read,
                cost_usd=cost_usd,
                project=project,
                agent_id="claude-code",
                cache_creation_1h_tokens=cache_creation_1h_tokens,
            )
        )

    iterations = usage.get("iterations")
    if isinstance(iterations, list):
        for index, iteration in enumerate(iterations):
            if not isinstance(iteration, dict) or iteration.get("type") != "advisor_message":
                continue
            advisor_input_tokens = _as_int(iteration.get("input_tokens"))
            advisor_output_tokens = _as_int(iteration.get("output_tokens"))
            advisor_cache_creation_tokens = _as_int(iteration.get("cache_creation_input_tokens"))
            advisor_cache_read_tokens = _as_int(iteration.get("cache_read_input_tokens"))
            advisor_cache_creation_details = iteration.get("cache_creation")
            advisor_cache_creation_1h_tokens = (
                _as_int(advisor_cache_creation_details.get("ephemeral_1h_input_tokens"))
                if isinstance(advisor_cache_creation_details, dict)
                else 0
            )
            if not (
                advisor_input_tokens
                or advisor_output_tokens
                or advisor_cache_creation_tokens
                or advisor_cache_read_tokens
            ):
                continue
            entries.append(
                UsageEntry(
                    timestamp=ts,
                    session_id=session_id,
                    message_id=message_id,
                    request_id=f"{request_id}#advisor{index}",
                    model=_as_str(iteration.get("model")) or model,
                    input_tokens=advisor_input_tokens,
                    output_tokens=advisor_output_tokens,
                    cache_creation_tokens=advisor_cache_creation_tokens,
                    cache_read_tokens=advisor_cache_read_tokens,
                    cost_usd=None,
                    project=project,
                    agent_id="claude-code",
                    cache_creation_1h_tokens=advisor_cache_creation_1h_tokens,
                )
            )

    return entries


def _debug_file_error(action: str, path: Path, exc: Exception) -> None:
    if os.environ.get("USAGE_DEBUG") == "1":
        print(f"{action} {path}: {exc}", file=sys.stderr)


def _as_optional_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _as_int(value: Any) -> int:
    number = _as_optional_float(value)
    if number is None:
        return 0
    return int(number)


def _as_str(value: Any) -> str:
    return value if isinstance(value, str) else ""
