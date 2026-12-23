# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from loaders.claude_paths import claude_config_dirs
from loaders.disk_cache_lifecycle import (
    flush_caches_if_due,
    needs_cache_seed,
)
from loaders.disk_cache_lifecycle import (
    flush_caches_on_terminate as _flush_caches_on_terminate,
)
from loaders.history_disk_cache import _shard_index, flush_caches, seed_caches
from loaders.jsonl_limits import read_bounded_jsonl_line
from usage_common.project_resolver import (
    project_from_encoded_path,
    resolve_conversation_project,
    resolve_project_name,
)
from usage_common.time_utils import parse_optional_iso8601_utc

logger = logging.getLogger(__name__)

# Must comfortably exceed a real user's total *.jsonl file count. A cap at or
# below that count means every load_entries() call evicts and re-parses files
# that were just cached last refresh (LRU thrashing) — measured 512 capped at
# 640 real project files into a permanent 3+ second full-reparse every single
# call, even with per-file incremental caching working correctly in isolation.
_FILE_CACHE_MAXSIZE = 16384
_file_cache_maxsize = 0


@dataclass(slots=True)
class _FileCacheEntry:
    mtime: float
    size: int
    entries: list[UsageEntry]
    confirmed_offset: int
    confirmed_prefix_digest: bytes


_file_cache: OrderedDict[Path, _FileCacheEntry] = OrderedDict()

HISTORY_CACHE_PATH = Path(os.path.expanduser("~/.usage/history_jsonl_cache.json"))
_HISTORY_JSONL_CACHE_SCHEMA = 6
_disk_cache_seeded = False
_DISK_CACHE_FLUSH_INTERVAL_S = 300.0
_disk_cache_dirty = False
_dirty_cache_shards: set[int] = set()
_last_disk_cache_flush_at: float | None = None
_monotonic = time.monotonic
_load_lock = threading.Lock()


def _claude_projects_dirs() -> list[Path]:
    return [path / "projects" for path in claude_config_dirs()]


@dataclass(slots=True)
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
    cache_creation_1h_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_creation_tokens
            + self.cache_read_tokens
        )

    @property
    def active_tokens(self) -> int:
        return self.input_tokens + self.output_tokens + self.cache_creation_tokens


def load_entries(
    hours_back: int = 0,
    *,
    jsonl_paths: Iterable[Path] | None = None,
    read_failures: list[Path] | None = None,
) -> list[UsageEntry]:
    # The panel refresh and history_persist's background thread share these caches.
    with _load_lock:
        return _load_entries_locked(hours_back, jsonl_paths, read_failures)


def _load_entries_locked(
    hours_back: int, jsonl_paths: Iterable[Path] | None, read_failures: list[Path] | None
) -> list[UsageEntry]:
    global _disk_cache_dirty, _file_cache_maxsize

    _seed_caches_from_disk()

    entries: list[UsageEntry] = []
    seen: set[str] = set()
    cutoff = datetime.now(UTC) - timedelta(hours=hours_back) if hours_back > 0 else None

    projects_dirs = _claude_projects_dirs()
    if jsonl_paths is None and not any(path.is_dir() for path in projects_dirs):
        return []

    cutoff_ts = cutoff.timestamp() if cutoff else None
    paths = (
        tuple(path for directory in projects_dirs for path in directory.rglob("*.jsonl"))
        if jsonl_paths is None
        else tuple(jsonl_paths)
    )
    _file_cache_maxsize = max(_file_cache_maxsize, 2 * len(paths))
    file_cache_snapshot = {path: (entry.mtime, entry.size) for path, entry in _file_cache.items()}
    path_set = set(paths)
    for cached_path in list(_file_cache):
        if cached_path not in path_set and not cached_path.exists():
            del _file_cache[cached_path]
    for jsonl_path in paths:
        if cutoff_ts is not None:
            try:
                if jsonl_path.stat().st_mtime < cutoff_ts:
                    continue
            except OSError as exc:
                logger.warning("failed to stat Claude project log %s: %s", jsonl_path, exc)
                continue
        projects_dir = _projects_dir_for_path(jsonl_path)
        project = (
            project_from_encoded_path(jsonl_path, projects_dir)
            if projects_dir is not None
            else "unknown"
        )
        if (
            not _load_file(jsonl_path, project, cutoff, seen, entries, projects_dir=projects_dir)
            and read_failures is not None
        ):
            read_failures.append(jsonl_path)

    current_file_cache = {path: (entry.mtime, entry.size) for path, entry in _file_cache.items()}
    changed_paths = {
        path
        for path in file_cache_snapshot.keys() | current_file_cache.keys()
        if file_cache_snapshot.get(path) != current_file_cache.get(path)
    }
    if changed_paths:
        _dirty_cache_shards.update(_shard_index(path) for path in changed_paths)
        _disk_cache_dirty = True
        _flush_caches_to_disk()
    elif _disk_cache_dirty:
        _flush_caches_to_disk()

    entries.sort(key=lambda entry: entry.timestamp)
    return entries


def _seed_caches_from_disk() -> None:
    global _disk_cache_dirty, _disk_cache_seeded

    if not needs_cache_seed(_disk_cache_seeded):
        return
    _disk_cache_seeded = True
    _dirty_cache_shards.update(
        seed_caches(
            HISTORY_CACHE_PATH,
            _HISTORY_JSONL_CACHE_SCHEMA,
            sys.maxsize,
            _file_cache,
        )
    )
    _disk_cache_dirty = bool(_dirty_cache_shards)


def _flush_caches_to_disk(*, force: bool = False) -> None:
    global _disk_cache_dirty, _last_disk_cache_flush_at

    _disk_cache_dirty, _last_disk_cache_flush_at = flush_caches_if_due(
        _disk_cache_dirty,
        _last_disk_cache_flush_at,
        _monotonic,
        _DISK_CACHE_FLUSH_INTERVAL_S,
        _flush_dirty_cache_shards,
        force=force,
    )


def _flush_dirty_cache_shards() -> bool:
    written = flush_caches(
        HISTORY_CACHE_PATH,
        _HISTORY_JSONL_CACHE_SCHEMA,
        _file_cache,
        set(_dirty_cache_shards),
    )
    _dirty_cache_shards.difference_update(written)
    return not _dirty_cache_shards


def flush_caches_on_terminate() -> None:
    """Best-effort persistence of cache changes still waiting for the throttle."""
    # Quitting must not wait for a long parse; the next launch re-reads what is missing.
    if _load_lock.acquire(timeout=1.0):
        try:
            _flush_caches_on_terminate(lambda: _flush_caches_to_disk(force=True))
        finally:
            _load_lock.release()


def _load_file(
    path: Path,
    project: str,
    cutoff: datetime | None,
    seen: set[str],
    entries: list[UsageEntry],
    *,
    projects_dir: Path | None = None,
) -> bool:
    """Append the file's entries; return False when it could not be read."""
    try:
        st = path.stat()
    except OSError as exc:
        logger.warning("failed to stat Claude project log %s: %s", path, exc)
        return False

    cached = _file_cache.get(path)
    if cached is not None and cached.mtime == st.st_mtime and cached.size == st.st_size:
        _file_cache.move_to_end(path)
        for entry in cached.entries:
            if cutoff is not None and entry.timestamp < cutoff:
                continue
            dedup_key = _dedup_key(entry)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)
            entries.append(entry)
        return True

    refreshed = _refresh_cache(path, st, project, cached, projects_dir=projects_dir)
    if refreshed is None:
        return False

    if path not in _file_cache and len(_file_cache) >= max(
        _FILE_CACHE_MAXSIZE, _file_cache_maxsize
    ):
        _file_cache.popitem(last=False)
    _file_cache[path] = refreshed

    for entry in refreshed.entries:
        if cutoff is not None and entry.timestamp < cutoff:
            continue
        dedup_key = _dedup_key(entry)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        entries.append(entry)
    return True


def _refresh_cache(
    path: Path,
    st: os.stat_result,
    project: str,
    cached: _FileCacheEntry | None,
    *,
    projects_dir: Path | None = None,
) -> _FileCacheEntry | None:
    prefix_hasher = (
        _confirmed_prefix_hasher(path, cached)
        if cached is not None and st.st_size >= cached.confirmed_offset and st.st_size > cached.size
        else None
    )
    if prefix_hasher is not None:
        assert cached is not None
        incremental_entries = list(cached.entries)
        try:
            with path.open("rb") as file:
                file.seek(cached.confirmed_offset)
                confirmed_offset = _parse_complete_lines(
                    file,
                    project,
                    incremental_entries,
                    prefix_hasher,
                    cached.confirmed_offset,
                    jsonl_path=path,
                    projects_dir=projects_dir,
                )
        except OSError as exc:
            logger.warning("failed to read Claude project log %s: %s", path, exc)
            return None
        return _FileCacheEntry(
            mtime=st.st_mtime,
            size=st.st_size,
            entries=incremental_entries,
            confirmed_offset=confirmed_offset,
            confirmed_prefix_digest=prefix_hasher.digest(),
        )

    parsed_entries: list[UsageEntry] = []
    digest = hashlib.blake2b(digest_size=16)
    try:
        with path.open("rb") as file:
            confirmed_offset = _parse_complete_lines(
                file,
                project,
                parsed_entries,
                digest,
                0,
                jsonl_path=path,
                projects_dir=projects_dir,
            )
    except OSError as exc:
        logger.warning("failed to read Claude project log %s: %s", path, exc)
        return None
    return _FileCacheEntry(
        mtime=st.st_mtime,
        size=st.st_size,
        entries=parsed_entries,
        confirmed_offset=confirmed_offset,
        confirmed_prefix_digest=digest.digest(),
    )


def _confirmed_prefix_hasher(path: Path, cached: _FileCacheEntry) -> Any | None:
    if cached.confirmed_offset == 0:
        return hashlib.blake2b(digest_size=16)

    digest = hashlib.blake2b(digest_size=16)
    remaining = cached.confirmed_offset
    try:
        with path.open("rb") as file:
            while remaining > 0:
                chunk = file.read(min(remaining, 65536))
                if not chunk:
                    return None
                digest.update(chunk)
                remaining -= len(chunk)
    except OSError:
        return None
    if digest.digest() != cached.confirmed_prefix_digest:
        return None
    return digest


def _parse_complete_lines(
    file: Any,
    project: str,
    parsed_entries: list[UsageEntry],
    digest: Any,
    confirmed_offset: int,
    *,
    jsonl_path: Path | None = None,
    projects_dir: Path | None = None,
) -> int:
    index = {_dedup_key(entry): i for i, entry in enumerate(parsed_entries)}
    while True:
        line_start = int(file.tell())
        line, too_long = read_bounded_jsonl_line(file)
        if too_long:
            logger.warning("skipping oversized JSONL line in Claude project log %s", project)
            confirmed_offset = int(file.tell())
            continue
        if not line:
            return confirmed_offset
        parsed_entries_for_line = _parse_line(
            line.decode("utf-8", errors="replace"),
            project,
            jsonl_path=jsonl_path,
            projects_dir=projects_dir,
        )
        if not line.endswith(b"\n") and parsed_entries_for_line is None:
            return line_start
        digest.update(line)
        confirmed_offset = int(file.tell())
        if parsed_entries_for_line is not None:
            for entry in parsed_entries_for_line:
                dedup_key = _dedup_key(entry)
                kept_at = index.get(dedup_key)
                if kept_at is not None:
                    # Subagent transcripts log one request several times while it streams,
                    # with output_tokens still growing, so keep the largest, not the first.
                    kept = parsed_entries[kept_at]
                    if entry.output_tokens > kept.output_tokens:
                        parsed_entries[kept_at] = replace(kept, output_tokens=entry.output_tokens)
                    continue
                index[dedup_key] = len(parsed_entries)
                parsed_entries.append(entry)


def _parse_line(
    line: str,
    project: str,
    *,
    jsonl_path: Path | None = None,
    projects_dir: Path | None = None,
) -> list[UsageEntry] | None:
    try:
        data = json.loads(line)
    except (json.JSONDecodeError, RecursionError):
        return None

    if not isinstance(data, dict) or data.get("type") != "assistant":
        return None

    message = data.get("message")
    if not isinstance(message, dict):
        return None

    usage = message.get("usage")
    if not isinstance(usage, dict):
        return None

    timestamp = _parse_timestamp(data.get("timestamp"))
    if timestamp is None:
        return None

    input_tokens = _as_int(usage.get("input_tokens"))
    output_tokens = _as_int(usage.get("output_tokens"))
    cache_creation_tokens = _as_int(usage.get("cache_creation_input_tokens"))
    cache_read_tokens = _as_int(usage.get("cache_read_input_tokens"))
    cache_creation_details = usage.get("cache_creation")
    cache_creation_1h_tokens = (
        _as_int(cache_creation_details.get("ephemeral_1h_input_tokens"))
        if isinstance(cache_creation_details, dict)
        else 0
    )

    cwd = data.get("cwd")
    if jsonl_path is not None and projects_dir is not None:
        project = resolve_conversation_project(
            cwd if isinstance(cwd, str) else "",
            jsonl_path,
            projects_dir,
        )
    elif isinstance(cwd, str) and cwd:
        project = _project_from_cwd(cwd)

    session_id = sys.intern(_as_str(data.get("sessionId")))
    message_id = _as_str(message.get("id"))
    request_id = _as_str(data.get("requestId"))
    model = sys.intern(_as_str(message.get("model")) or "unknown")
    project = sys.intern(project)
    entries: list[UsageEntry] = []
    if input_tokens + output_tokens + cache_creation_tokens + cache_read_tokens:
        entries.append(
            UsageEntry(
                timestamp=timestamp,
                session_id=session_id,
                message_id=message_id,
                request_id=request_id,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cache_creation_tokens=cache_creation_tokens,
                cache_read_tokens=cache_read_tokens,
                cost_usd=_as_optional_float(data.get("costUSD")),
                project=project,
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
                + advisor_output_tokens
                + advisor_cache_creation_tokens
                + advisor_cache_read_tokens
            ):
                continue
            entries.append(
                UsageEntry(
                    timestamp=timestamp,
                    session_id=session_id,
                    message_id=message_id,
                    request_id=f"{request_id}#advisor{index}",
                    model=sys.intern(_as_str(iteration.get("model")) or model),
                    input_tokens=advisor_input_tokens,
                    output_tokens=advisor_output_tokens,
                    cache_creation_tokens=advisor_cache_creation_tokens,
                    cache_read_tokens=advisor_cache_read_tokens,
                    cost_usd=None,
                    project=project,
                    cache_creation_1h_tokens=advisor_cache_creation_1h_tokens,
                )
            )

    return entries or None


def _parse_timestamp(value: Any) -> datetime | None:
    return parse_optional_iso8601_utc(value)


def _projects_dir_for_path(jsonl_path: Path) -> Path | None:
    for projects_dir in _claude_projects_dirs():
        try:
            jsonl_path.relative_to(projects_dir)
        except ValueError:
            continue
        return projects_dir
    return None


def _project_from_path(jsonl_path: Path) -> str:
    projects_dir = _projects_dir_for_path(jsonl_path)
    if projects_dir is None:
        return "unknown"
    return project_from_encoded_path(jsonl_path, projects_dir)


def _project_from_cwd(cwd: str) -> str:
    return resolve_project_name(cwd)


def _dedup_key(entry: UsageEntry) -> str:
    if entry.message_id or entry.request_id:
        return f"message:{entry.message_id}:{entry.request_id}"
    return (
        f"entry:{entry.session_id}:{entry.timestamp.isoformat()}:{entry.model}:"
        f"{entry.input_tokens}:{entry.output_tokens}:"
        f"{entry.cache_creation_tokens}:{entry.cache_read_tokens}"
    )


def _as_int(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return max(0, int(value))
    if isinstance(value, str):
        normalized = value.strip()
        if normalized.isascii() and (
            normalized.isdigit() or (normalized.startswith("+") and normalized[1:].isdigit())
        ):
            return int(normalized)
    return 0


def _as_str(value: Any) -> str:
    return value if isinstance(value, str) else ""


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
