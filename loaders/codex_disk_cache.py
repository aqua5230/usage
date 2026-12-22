# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Sharded disk persistence for codex_loader's parse caches."""

from __future__ import annotations

import logging
import os
from collections import OrderedDict
from contextlib import suppress
from pathlib import Path
from typing import Any

from loaders.cache_quarantine import quarantine
from loaders.codex_events import _SessionFileInfo, _TokenUsage
from loaders.disk_cache_common import (
    _SHARD_COUNT,
    _cache_dir,
    _deserialize_usage_entry,
    _encoded_payload,
    _load_payload,
    _remove_legacy_cache,
    _serialize_usage_entry,
    _shard_index,
    _shard_path,
    _write_if_changed,
)

logger = logging.getLogger(__name__)

__all__ = ["_shard_index", "_shard_path", "flush_caches", "seed_caches"]

# The SQLite log cache has its own format, independent of the session shards.
_SQLITE_LOG_CACHE_SCHEMA = 8

_JsonlCache = OrderedDict[Path, Any]
_FileInfoCache = OrderedDict[Path, tuple[float, int, _SessionFileInfo]]


def _serialize_token_usage(value: _TokenUsage | None) -> dict[str, int] | None:
    if value is None:
        return None
    return {
        "input_tokens": value.input_tokens,
        "output_tokens": value.output_tokens,
        "cache_read_tokens": value.cache_read_tokens,
    }


def _deserialize_token_usage(value: Any) -> _TokenUsage | None:
    if not isinstance(value, dict):
        return None
    try:
        return _TokenUsage(
            input_tokens=int(value["input_tokens"]),
            output_tokens=int(value["output_tokens"]),
            cache_read_tokens=int(value["cache_read_tokens"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _sqlite_log_path(cache_path: Path) -> Path:
    return _cache_dir(cache_path) / "sqlite-log.json"


def seed_caches(
    cache_path: Path,
    schema_version: int,
    maxsize: int,
    jsonl_cache: _JsonlCache,
    file_info_cache: _FileInfoCache,
    sqlite_log_cache: Any,
) -> set[int]:
    """Seed valid shards, skipping only corrupt or stale shards."""
    from loaders.codex_loader import _JsonlCacheEntry, _JsonlParseState

    dirty_shards: set[int] = set()
    values: dict[Any, Any] = {}
    _remove_legacy_cache(cache_path)
    sqlite_path = _sqlite_log_path(cache_path)
    sqlite_payload = _load_payload(sqlite_path, _SQLITE_LOG_CACHE_SCHEMA)
    if sqlite_payload is not None:
        try:
            watermark_data = sqlite_payload["watermark"]
            entries_data = sqlite_payload["entries"]
            if not isinstance(entries_data, list):
                raise ValueError("invalid SQLite cache entries")
            if watermark_data is None and not entries_data:
                watermark = None
            elif (
                isinstance(watermark_data, list)
                and len(watermark_data) == 3
                and all(type(item) is int for item in watermark_data)
            ):
                watermark = tuple(watermark_data)
            else:
                raise ValueError("invalid SQLite cache watermark")
            entries = [_deserialize_usage_entry(entry, values) for entry in entries_data]
            if any(
                entry.timestamp.utcoffset() is None
                or any(
                    type(count) is not int
                    for count in (
                        entry.input_tokens,
                        entry.output_tokens,
                        entry.cache_creation_tokens,
                        entry.cache_read_tokens,
                        entry.cache_creation_1h_tokens,
                    )
                )
                for entry in entries
            ):
                raise ValueError("invalid SQLite cache entry fields")
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError):
            sqlite_log_cache.watermark, sqlite_log_cache.entries = None, []
            quarantine(sqlite_path, "parse-error")
            with suppress(OSError):
                sqlite_path.unlink(missing_ok=True)
        else:
            sqlite_log_cache.watermark, sqlite_log_cache.entries = watermark, entries

    for index in range(_SHARD_COUNT):
        payload = _load_payload(_shard_path(cache_path, index), schema_version)
        if payload is None:
            continue
        files = payload.get("files")
        if not isinstance(files, dict):
            continue
        for path_str, file_data in files.items():
            if not isinstance(file_data, dict):
                continue
            try:
                path = Path(path_str)
                try:
                    path.stat()
                except FileNotFoundError:
                    dirty_shards.add(index)
                    continue
                except OSError:
                    pass
                mtime = file_data["mtime"]
                size = file_data["size"]
                session_id = file_data["session_id"]
                forked_from_id = file_data["forked_from_id"]
                is_thread_spawn = file_data["is_thread_spawn"]
                if not isinstance(is_thread_spawn, bool):
                    continue
                entries_data = file_data["entries"]
                confirmed_offset = int(file_data.get("confirmed_offset", 0))
                digest_hex = file_data.get("confirmed_prefix_digest", "")
                parse_state_data = file_data.get("parse_state", {})
                if not isinstance(parse_state_data, dict):
                    parse_state_data = {}

                if len(file_info_cache) >= maxsize:
                    file_info_cache.popitem(last=False)
                file_info_cache[path] = (
                    mtime,
                    size,
                    _SessionFileInfo(
                        session_id=session_id,
                        forked_from_id=forked_from_id,
                        is_thread_spawn=is_thread_spawn,
                    ),
                )
                if entries_data is None:
                    continue
                if not isinstance(entries_data, list):
                    continue
                if (
                    "confirmed_offset" not in file_data
                    or "confirmed_prefix_digest" not in file_data
                    or "parse_state" not in file_data
                ):
                    continue
                fallback_entry_indexes = parse_state_data.get("fallback_entry_indexes")
                if not isinstance(fallback_entry_indexes, list) or any(
                    type(index) is not int or not 0 <= index < len(entries_data)
                    for index in fallback_entry_indexes
                ):
                    continue
                state = _JsonlParseState(
                    session_timestamp=str(parse_state_data.get("session_timestamp", "")),
                    project=str(parse_state_data.get("project", "unknown")),
                    session_model=str(parse_state_data.get("session_model", "unknown")),
                    previous_usage=_deserialize_token_usage(parse_state_data.get("previous_usage")),
                    token_count_index=int(parse_state_data.get("token_count_index", 0)),
                    turn_model=str(parse_state_data.get("turn_model", "")),
                    record_model=str(parse_state_data.get("record_model", "")),
                    fallback_entry_indexes=fallback_entry_indexes,
                )
                if len(jsonl_cache) >= maxsize:
                    jsonl_cache.popitem(last=False)
                jsonl_cache[path] = _JsonlCacheEntry(
                    mtime=mtime,
                    size=size,
                    replay_cache_key=None,
                    entries=[_deserialize_usage_entry(entry, values) for entry in entries_data],
                    confirmed_offset=confirmed_offset,
                    confirmed_prefix_digest=bytes.fromhex(digest_hex)
                    if isinstance(digest_hex, str)
                    else b"",
                    state=state,
                    fallback_entry_indexes=fallback_entry_indexes,
                )
            except (KeyError, TypeError, ValueError):
                continue
    return dirty_shards


def flush_caches(
    cache_path: Path,
    schema_version: int,
    jsonl_cache: _JsonlCache,
    file_info_cache: _FileInfoCache,
    sqlite_log_cache: Any,
) -> None:
    """Atomically replace only shards whose serialized contents changed."""
    try:
        _remove_legacy_cache(cache_path)
        shards: list[dict[str, Any]] = [{} for _ in range(_SHARD_COUNT)]
        for path in dict.fromkeys((*jsonl_cache, *file_info_cache)):
            entry = jsonl_cache.get(path)
            info = file_info_cache.get(path)
            if (
                entry is None
                or entry.replay_cache_key is not None
                or (info is not None and info[2].forked_from_id)
            ):
                if info is None or (entry is None and not info[2].forked_from_id):
                    continue
                shards[_shard_index(path)][str(path)] = {
                    "mtime": info[0],
                    "size": info[1],
                    "session_id": info[2].session_id,
                    "forked_from_id": info[2].forked_from_id,
                    "is_thread_spawn": info[2].is_thread_spawn,
                    "entries": None,
                }
                continue
            else:
                entries_data = [_serialize_usage_entry(item) for item in entry.entries]
                if entry.entries:
                    session_id = entry.entries[0].session_id
                    forked_from_id = ""
                elif info is not None:
                    session_id = info[2].session_id
                    forked_from_id = info[2].forked_from_id
                else:
                    continue
            shards[_shard_index(path)][str(path)] = {
                "mtime": entry.mtime,
                "size": entry.size,
                "session_id": session_id,
                "forked_from_id": forked_from_id,
                "is_thread_spawn": info[2].is_thread_spawn if info is not None else False,
                "entries": entries_data,
                "confirmed_offset": entry.confirmed_offset,
                "confirmed_prefix_digest": entry.confirmed_prefix_digest.hex(),
                "parse_state": {
                    "session_timestamp": entry.state.session_timestamp,
                    "project": entry.state.project,
                    "session_model": entry.state.session_model,
                    "previous_usage": _serialize_token_usage(entry.state.previous_usage),
                    "token_count_index": entry.state.token_count_index,
                    "turn_model": entry.state.turn_model,
                    "record_model": entry.state.record_model,
                    "fallback_entry_indexes": entry.state.fallback_entry_indexes,
                },
            }

        for index, files in enumerate(shards):
            path = _shard_path(cache_path, index)
            if files:
                _write_if_changed(
                    path,
                    _encoded_payload({"schema_version": schema_version, "files": files}),
                )
            else:
                path.unlink(missing_ok=True)

        sqlite_payload = {
            "schema_version": _SQLITE_LOG_CACHE_SCHEMA,
            "watermark": list(sqlite_log_cache.watermark)
            if sqlite_log_cache.watermark is not None
            else None,
            "entries": [_serialize_usage_entry(entry) for entry in sqlite_log_cache.entries],
        }
        _write_if_changed(_sqlite_log_path(cache_path), _encoded_payload(sqlite_payload))
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("failed to write codex jsonl cache %s: %s", cache_path, exc)
