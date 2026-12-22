# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Read Antigravity CLI generation usage from its local SQLite conversations."""

from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import sys
import time
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import unquote, urlsplit

from loaders.agy_disk_cache import flush_caches, seed_caches
from loaders.disk_cache_lifecycle import (
    flush_caches_if_due,
    needs_cache_seed,
)
from loaders.disk_cache_lifecycle import (
    flush_caches_on_terminate as _flush_caches_on_terminate,
)
from usage_common.project_resolver import project_from_encoded_path, resolve_project_name

logger = logging.getLogger(__name__)

AGY_SESSIONS_DIR = Path(os.path.expanduser("~/.gemini/antigravity-cli/conversations"))
AGY_APP_SESSIONS_DIR = Path(os.path.expanduser("~/.gemini/antigravity/conversations"))


def session_dirs() -> tuple[Path, ...]:
    """Return configured Antigravity conversation directories (CLI and desktop app)."""
    dirs: list[Path] = []
    for directory in (AGY_SESSIONS_DIR, AGY_APP_SESSIONS_DIR):
        if directory not in dirs:
            dirs.append(directory)
    return tuple(dirs)


# Must comfortably exceed a real user's total *.db conversation count. A cap
# below that count evicts databases parsed during the prior refresh, causing a
# permanent full SQLite/protobuf reparse on every load (LRU thrashing).
_FILE_CACHE_MAXSIZE = 16384
_file_cache_maxsize = 0
_AGY_DB_CACHE_SCHEMA = 6
# Earlier versions stored a source-code fragment, or the tool's own name, as the project.
LEGACY_FALSE_PROJECTS = frozenset({"((?:[^", "Antigravity"})
AGY_CACHE_PATH = Path(os.path.expanduser("~/.usage/agy_db_cache.json"))
_disk_cache_seeded = False
_DISK_CACHE_FLUSH_INTERVAL_S = 300.0


def _readonly_sqlite_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro"


_disk_cache_dirty = False
_last_disk_cache_flush_at: float | None = None
_monotonic = time.monotonic


@dataclass(frozen=True, slots=True)
class AgyUsageEntry:
    """One deduplicated Antigravity CLI generation."""

    timestamp: datetime
    model: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    thinking_tokens: int
    dedup_key: str
    session_id: str
    project: str = ""

    @property
    def total_tokens(self) -> int:
        return (
            self.input_tokens + self.output_tokens + self.cache_read_tokens + self.thinking_tokens
        )

    @property
    def active_tokens(self) -> int:
        return self.input_tokens + self.output_tokens + self.thinking_tokens


@dataclass(frozen=True, slots=True)
class AgyLoadResult:
    """Loaded entries plus rows omitted because they lacked a deduplication key."""

    entries: list[AgyUsageEntry]
    skipped_missing_dedup_key: int


@dataclass(slots=True)
class _FileCacheEntry:
    mtime: float
    size: int
    entries: list[AgyUsageEntry]
    skipped_missing_dedup_key: int
    wal: tuple[int, int] | None = None


_file_cache: OrderedDict[Path, _FileCacheEntry] = OrderedDict()


def load_entries(hours_back: int = 0) -> list[AgyUsageEntry]:
    """Load deduplicated entries from the last ``hours_back`` hours.

    A zero value means all available history. Files being written by Antigravity
    are skipped rather than interrupting the caller's refresh cycle.
    """
    return load_entries_with_stats(hours_back).entries


def load_entries_with_stats(hours_back: int = 0) -> AgyLoadResult:
    """Load entries and report how many usage rows lacked a deduplication key."""
    global _disk_cache_dirty, _file_cache_maxsize

    _seed_caches_from_disk()
    cutoff = datetime.now(UTC) - timedelta(hours=hours_back) if hours_back > 0 else None
    existing_dirs = [directory for directory in session_dirs() if directory.is_dir()]
    if not existing_dirs:
        return AgyLoadResult(entries=[], skipped_missing_dedup_key=0)

    paths = tuple(path for directory in existing_dirs for path in directory.glob("*.db"))
    _file_cache_maxsize = max(_file_cache_maxsize, 2 * len(paths))
    entries: list[AgyUsageEntry] = []
    seen_dedup_keys: set[str] = set()
    skipped_missing_dedup_key = 0
    cutoff_ts = cutoff.timestamp() if cutoff else None
    file_cache_snapshot = {
        str(path): (entry.mtime, entry.size, entry.wal) for path, entry in _file_cache.items()
    }
    path_set = set(paths)
    for cached_path in list(_file_cache):
        if cached_path not in path_set and not cached_path.exists():
            del _file_cache[cached_path]
    for path in paths:
        if cutoff_ts is not None:
            try:
                modified = path.stat().st_mtime
            except OSError as exc:
                logger.warning("failed to stat Antigravity database %s: %s", path, exc)
                continue
            wal = _wal_fingerprint(path)
            if max(modified, wal[0] / 1e9 if wal else 0.0) < cutoff_ts:
                continue
        file_entries, skipped = _load_database(path, cutoff, seen_dedup_keys)
        entries.extend(file_entries)
        skipped_missing_dedup_key += skipped

    if {
        str(path): (entry.mtime, entry.size, entry.wal) for path, entry in _file_cache.items()
    } != file_cache_snapshot:
        _disk_cache_dirty = True
        _flush_caches_to_disk()
    elif _disk_cache_dirty:
        _flush_caches_to_disk()

    entries.sort(key=lambda entry: entry.timestamp)
    return AgyLoadResult(
        entries=entries,
        skipped_missing_dedup_key=skipped_missing_dedup_key,
    )


def _seed_caches_from_disk() -> None:
    global _disk_cache_seeded

    if not needs_cache_seed(_disk_cache_seeded):
        return
    _disk_cache_seeded = True
    seed_caches(AGY_CACHE_PATH, _AGY_DB_CACHE_SCHEMA, sys.maxsize, _file_cache)


def _flush_caches_to_disk(*, force: bool = False) -> None:
    global _disk_cache_dirty, _last_disk_cache_flush_at

    _disk_cache_dirty, _last_disk_cache_flush_at = flush_caches_if_due(
        _disk_cache_dirty,
        _last_disk_cache_flush_at,
        _monotonic,
        _DISK_CACHE_FLUSH_INTERVAL_S,
        lambda: flush_caches(AGY_CACHE_PATH, _AGY_DB_CACHE_SCHEMA, _file_cache),
        force=force,
    )


def flush_caches_on_terminate() -> None:
    """Best-effort persistence of cache changes still waiting for the throttle."""
    _flush_caches_on_terminate(lambda: _flush_caches_to_disk(force=True))


def _wal_fingerprint(path: Path) -> tuple[int, int] | None:
    """Return the ``-wal`` file's (mtime_ns, size); WAL commits leave the main file untouched."""
    try:
        stat = Path(f"{path}-wal").stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def _load_database(
    path: Path,
    cutoff: datetime | None,
    seen_dedup_keys: set[str],
) -> tuple[list[AgyUsageEntry], int]:
    try:
        st = path.stat()
    except OSError as exc:
        logger.warning("failed to stat Antigravity database %s: %s", path, exc)
        return [], 0

    wal = _wal_fingerprint(path)
    cached = _file_cache.get(path)
    if (
        cached is not None
        and cached.mtime == st.st_mtime
        and cached.size == st.st_size
        and cached.wal == wal
    ):
        _file_cache.move_to_end(path)
        return _filter_entries(
            cached.entries,
            cached.skipped_missing_dedup_key,
            cutoff,
            seen_dedup_keys,
        )

    parsed = _parse_database(path)
    if parsed is None:
        return [], 0
    parsed_entries, skipped_missing_dedup_key = parsed
    if path not in _file_cache and len(_file_cache) >= max(
        _FILE_CACHE_MAXSIZE, _file_cache_maxsize
    ):
        _file_cache.popitem(last=False)
    _file_cache[path] = _FileCacheEntry(
        mtime=st.st_mtime,
        size=st.st_size,
        entries=parsed_entries,
        skipped_missing_dedup_key=skipped_missing_dedup_key,
        wal=wal,
    )
    return _filter_entries(parsed_entries, skipped_missing_dedup_key, cutoff, seen_dedup_keys)


def _filter_entries(
    candidates: list[AgyUsageEntry],
    skipped_missing_dedup_key: int,
    cutoff: datetime | None,
    seen_dedup_keys: set[str],
) -> tuple[list[AgyUsageEntry], int]:
    entries: list[AgyUsageEntry] = []
    for entry in candidates:
        if cutoff is not None and entry.timestamp < cutoff:
            continue
        if entry.dedup_key in seen_dedup_keys:
            continue
        seen_dedup_keys.add(entry.dedup_key)
        entries.append(entry)
    return entries, skipped_missing_dedup_key


def _parse_database(path: Path) -> tuple[list[AgyUsageEntry], int] | None:
    try:
        with closing(sqlite3.connect(_readonly_sqlite_uri(path), uri=True)) as connection:
            session_timestamp = _session_timestamp(connection, path)
            project = _session_project(connection)
            by_response_id: dict[str, datetime] = {}
            by_gen_idx: dict[int, datetime] = {}
            try:
                for (metadata,) in connection.execute(
                    "SELECT metadata FROM steps WHERE step_type = 15 AND metadata IS NOT NULL"
                ):
                    if not isinstance(metadata, bytes):
                        continue
                    timestamp = _timestamp(_message_field(metadata, 1))
                    if timestamp is None:
                        continue
                    response_metadata = _message_field(metadata, 9)
                    response_id = _string_field(response_metadata or b"", 11)
                    if response_id and response_id.strip():
                        by_response_id[response_id.strip()] = timestamp
                    generation_metadata = _message_field(metadata, 20)
                    gen_idx = _varint_field(generation_metadata or b"", 3)
                    if gen_idx is not None:
                        by_gen_idx[gen_idx] = timestamp
            except sqlite3.Error:
                by_response_id.clear()
                by_gen_idx.clear()
            rows = connection.execute("SELECT idx, data FROM gen_metadata ORDER BY idx")
            entries: list[AgyUsageEntry] = []
            skipped_missing_dedup_key = 0
            for gen_idx, blob in rows:
                if not isinstance(blob, bytes):
                    continue
                entry, missing_dedup_key = _parse_generation(
                    blob,
                    path.stem,
                    session_timestamp,
                    set(),
                    gen_idx=gen_idx,
                    by_response_id=by_response_id,
                    by_gen_idx=by_gen_idx,
                    project=project,
                )
                skipped_missing_dedup_key += missing_dedup_key
                if entry is not None:
                    entries.append(entry)
            return entries, skipped_missing_dedup_key
    except sqlite3.Error as exc:
        logger.debug("skipping Antigravity database %s: %s", path, exc)
        return None


def _session_timestamp(connection: sqlite3.Connection, path: Path) -> datetime:
    try:
        row = connection.execute("SELECT data FROM trajectory_metadata_blob LIMIT 1").fetchone()
    except sqlite3.Error:
        row = None
    if row is not None and isinstance(row[0], bytes):
        timestamp = _timestamp(_message_field(row[0], 2))
        if timestamp is not None:
            return timestamp
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        return datetime.fromtimestamp(0, UTC)


def _session_project(connection: sqlite3.Connection) -> str:
    return _workspace_project(connection) or _tool_call_project(connection)


def _workspace_project(connection: sqlite3.Connection) -> str:
    """Read the folder Antigravity records for the conversation, preferring its Git root."""
    try:
        row = connection.execute("SELECT data FROM trajectory_metadata_blob LIMIT 1").fetchone()
    except sqlite3.Error:
        return ""
    if row is None or not isinstance(row[0], bytes):
        return ""
    workspace = _message_field(row[0], 1) or b""
    for field in (2, 1):
        project = _project_from_cwd(_path_from_file_uri(_string_field(workspace, field) or ""))
        if project:
            return project
    return ""


def _path_from_file_uri(uri: str) -> str:
    parts = urlsplit(uri)
    if parts.scheme != "file":
        return ""
    path = unquote(uri.removeprefix("file://"))
    if parts.netloc:
        return "//" + path
    # file:///C:/work carries a slash in front of the drive letter.
    return path[1:] if PureWindowsPath(path[1:]).is_absolute() else path


def _project_from_cwd(cwd: str) -> str:
    """Name the project for an absolute path from any platform, or return an empty string."""
    if "\x00" in cwd:
        return ""
    windows_path = PureWindowsPath(cwd)
    if windows_path.is_absolute():
        return resolve_project_name(cwd) if os.name == "nt" else windows_path.name or "unknown"
    posix_path = PurePosixPath(cwd)
    if posix_path.is_absolute():
        project = _project_from_claude_scratchpad(cwd)
        if project:
            return project
        return posix_path.name or "unknown" if os.name == "nt" else resolve_project_name(cwd)
    return ""


def _project_from_claude_scratchpad(cwd: str) -> str:
    """Claude Code's temp folders carry the encoded path of the project that opened them."""
    match = re.search(r"/claude-\d+/(-[^/]+)/", cwd)
    if match is None:
        return ""
    encoded = match.group(1)
    root = Path(os.sep)
    project = project_from_encoded_path(root / encoded / "session.jsonl", root)
    return "" if project == encoded.removeprefix("-") else project


def _tool_call_project(connection: sqlite3.Connection) -> str:
    """Fall back to the first tool call's Cwd, which older Antigravity versions recorded."""
    try:
        with closing(
            connection.execute(
                "SELECT step_payload FROM steps WHERE instr(step_payload, ?) > 0 ORDER BY idx",
                (b'"Cwd":"',),
            )
        ) as rows:
            for (payload,) in rows:
                if not isinstance(payload, bytes):
                    continue
                for match in re.finditer(rb'"Cwd":"((?:[^"\\]|\\.)*)"', payload):
                    try:
                        cwd = json.loads('"' + match.group(1).decode("utf-8") + '"')
                    except (json.JSONDecodeError, UnicodeDecodeError):
                        continue
                    project = _project_from_cwd(cwd)
                    if project:
                        return project
    except sqlite3.Error:
        return ""
    return ""


def _parse_generation(
    blob: bytes,
    session_id: str,
    session_timestamp: datetime,
    seen_dedup_keys: set[str],
    *,
    gen_idx: int,
    by_response_id: dict[str, datetime],
    by_gen_idx: dict[int, datetime],
    project: str = "",
) -> tuple[AgyUsageEntry | None, int]:
    chat_model = _message_field(blob, 1)
    if chat_model is None:
        return None, 0
    usage = _message_field(chat_model, 4)
    if usage is None:
        return None, 0

    input_tokens = _varint_field(usage, 2) or 0
    cache_read_tokens = _varint_field(usage, 5) or 0
    thinking_tokens = _varint_field(usage, 9) or 0
    output_tokens = _varint_field(usage, 10)
    if output_tokens is None:
        output_tokens = max((_varint_field(usage, 3) or 0) - thinking_tokens, 0)
    token_counts = (
        input_tokens,
        cache_read_tokens,
        output_tokens,
        thinking_tokens,
    )
    if not any(token_counts):
        return None, 0

    dedup_key = _string_field(usage, 11)
    if dedup_key is None or not dedup_key.strip():
        return None, 1
    if dedup_key in seen_dedup_keys:
        return None, 0
    seen_dedup_keys.add(dedup_key)

    timestamp = (
        _timestamp(_message_field(_message_field(chat_model, 9) or b"", 4))
        or by_response_id.get(dedup_key.strip())
        or by_gen_idx.get(gen_idx)
        or session_timestamp
    )
    model = _string_field(chat_model, 19) or "unknown"
    return (
        AgyUsageEntry(
            timestamp=timestamp,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_read_tokens=cache_read_tokens,
            thinking_tokens=thinking_tokens,
            dedup_key=dedup_key,
            session_id=session_id,
            project=project,
        ),
        0,
    )


def _timestamp(blob: bytes | None) -> datetime | None:
    if blob is None:
        return None
    seconds = _varint_field(blob, 1)
    nanos = _varint_field(blob, 2) or 0
    if seconds is None or not 0 <= nanos <= 999_999_999:
        return None
    try:
        return datetime.fromtimestamp(seconds + nanos / 1_000_000_000, UTC)
    except (OSError, OverflowError, ValueError):
        return None


def _message_field(blob: bytes, target_field: int) -> bytes | None:
    for field, wire_type, value in _fields(blob):
        if field == target_field and wire_type == 2 and isinstance(value, bytes):
            return value
    return None


def _varint_field(blob: bytes, target_field: int) -> int | None:
    for field, wire_type, value in _fields(blob):
        if field == target_field and wire_type == 0 and isinstance(value, int):
            return value
    return None


def _string_field(blob: bytes, target_field: int) -> str | None:
    value = _message_field(blob, target_field)
    if value is None:
        return None
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _fields(blob: bytes) -> Iterator[tuple[int, int, int | bytes]]:
    position = 0
    while position < len(blob):
        tag_and_position = _read_varint(blob, position)
        if tag_and_position is None:
            return
        tag, position = tag_and_position
        field = tag >> 3
        wire_type = tag & 7
        if field == 0:
            return
        if wire_type == 0:
            value_and_position = _read_varint(blob, position)
            if value_and_position is None:
                return
            value, position = value_and_position
            yield field, wire_type, value
        elif wire_type == 1:
            position += 8
            if position > len(blob):
                return
        elif wire_type == 2:
            length_and_position = _read_varint(blob, position)
            if length_and_position is None:
                return
            length, position = length_and_position
            end = position + length
            if end > len(blob):
                return
            yield field, wire_type, blob[position:end]
            position = end
        elif wire_type == 5:
            position += 4
            if position > len(blob):
                return
        else:
            return


def _read_varint(blob: bytes, position: int) -> tuple[int, int] | None:
    value = 0
    for shift in range(0, 70, 7):
        if position >= len(blob):
            return None
        byte = blob[position]
        position += 1
        value |= (byte & 0x7F) << shift
        if byte & 0x80 == 0:
            return value, position
    return None
