# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Self
from unittest.mock import Mock

import pytest
import zstandard

from loaders import (
    cache_quarantine,
    codex_disk_cache,
    codex_loader,
    codex_session_logs,
    disk_cache_common,
)
from loaders.history_loader import UsageEntry
from tests.helpers import write_codex_session as _write_session
from tests.helpers import (
    write_codex_session_with_turn_context_model as _write_session_with_turn_context_model,
)


@pytest.fixture(autouse=True)
def _clear_jsonl_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    codex_loader._jsonl_cache.clear()
    codex_loader._fork_replay_cache.clear()
    codex_loader._file_info_cache.clear()
    codex_loader._sqlite_log_cache.watermark = None
    codex_loader._sqlite_log_cache.entries.clear()
    monkeypatch.setattr(codex_loader, "_thread_metadata_cache_key", None)
    monkeypatch.setattr(codex_loader, "_thread_metadata_cache", {})
    monkeypatch.setattr(codex_loader, "_sqlite_rate_limits_cache_key", None)
    monkeypatch.setattr(codex_loader, "_sqlite_rate_limits_rows_cache", [])
    monkeypatch.setattr(codex_loader, "ARCHIVED_SESSIONS_DIR", tmp_path / "missing-archived")
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", tmp_path / "codex-cache.json")
    monkeypatch.setattr(codex_loader, "LOGS_DB", tmp_path / "missing-logs.sqlite")
    monkeypatch.setattr(codex_loader, "STATE_DB", tmp_path / "missing-state.sqlite")
    monkeypatch.setattr(codex_loader, "_disk_cache_dirty", False)
    monkeypatch.setattr(codex_loader, "_last_disk_cache_flush_at", None)
    monkeypatch.setattr(codex_loader, "_jsonl_cache_maxsize", 0)


def test_disk_cache_flush_is_throttled_and_terminate_flushes_dirty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flush = Mock()
    now = 100.0
    monkeypatch.setattr(codex_loader, "flush_caches", flush)
    monkeypatch.setattr(codex_loader, "_monotonic", lambda: now)
    monkeypatch.setattr(codex_loader, "_disk_cache_dirty", True)

    codex_loader._flush_caches_to_disk()
    now = 200.0
    monkeypatch.setattr(codex_loader, "_disk_cache_dirty", True)
    codex_loader._flush_caches_to_disk()
    assert flush.call_count == 1
    assert codex_loader._disk_cache_dirty is True

    codex_loader.flush_caches_on_terminate()
    assert flush.call_count == 2
    assert codex_loader._disk_cache_dirty is False


def _write_rate_limit_session(
    path: Path, timestamp: str, rate_limits: dict[str, Any] | None, mtime: float
) -> None:  # noqa: E501
    _write_session(
        path, session_id=path.stem, timestamp=timestamp, rate_limits=rate_limits, mtime=mtime
    )  # noqa: E501


def _rate_limits() -> dict[str, Any]:
    return {
        "primary": {"used_percent": 30, "resets_at": 9_999_999_999},
        "secondary": {"used_percent": 60, "resets_at": 9_999_999_999},
    }  # noqa: E501


def _compress_session(path: Path) -> Path:
    compressed = path.with_name(path.name + ".zst")
    compressed.write_bytes(
        zstandard.ZstdCompressor(write_checksum=True).compress(path.read_bytes())
    )
    return compressed


def test_compressed_codex_archive_loads_usage_and_rate_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plain = codex_loader.ARCHIVED_SESSIONS_DIR / "archive.jsonl"
    now = datetime.now(UTC)
    _write_session(
        plain,
        session_id="archive",
        timestamp=now.isoformat(),
        usage={"input_tokens": 99, "output_tokens": 12},
        rate_limits=_rate_limits(),
    )
    compressed = _compress_session(plain)
    plain.unlink()

    entries = codex_loader.load_entries(hours_back=1)
    assert [(entry.session_id, entry.input_tokens, entry.output_tokens) for entry in entries] == [
        ("archive", 99, 12)
    ]
    assert codex_loader.load_entries(jsonl_paths=[compressed]) == entries
    limits = codex_loader.load_rate_limits()
    assert limits is not None and limits.five_hour_pct == 30
    limits = codex_loader.load_rate_limits(
        jsonl_candidates=[(compressed, compressed.stat().st_mtime)]
    )
    assert limits is not None and limits.five_hour_pct == 30
    codex_loader._jsonl_cache.clear()
    codex_loader._file_info_cache.clear()
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    monkeypatch.setattr(
        codex_loader, "open_session_log", lambda _: pytest.fail("expected a disk cache hit")
    )
    assert codex_loader.load_entries() == entries


@pytest.mark.parametrize("compressed", [False, True])
def test_model_fallback_preserves_explicit_record_on_cache_hits(
    compressed: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    _create_state_db(codex_loader.STATE_DB, [("mixed", "gpt-sol", "/work")])
    path = sessions / "mixed.jsonl"
    timestamp = datetime.now(UTC).isoformat()
    _write_session(path, session_id="mixed", timestamp=timestamp, usage={"input_tokens": 100})
    meta, tokens = path.read_text(encoding="utf-8").splitlines()
    record = json.dumps({"type": "token_usage_record", "payload": {"model": "gpt-astra"}})
    second = json.loads(tokens)
    second["payload"]["info"]["total_token_usage"]["input_tokens"] = 120
    path.write_text("\n".join((meta, record, tokens, json.dumps(second))) + "\n", encoding="utf-8")
    if compressed:
        _compress_session(path)
        path.unlink()

    def usage() -> list[tuple[str, int]]:
        return [(entry.model, entry.input_tokens) for entry in codex_loader.load_entries()]

    expected = [("gpt-astra", 100), ("gpt-sol", 20)]
    assert usage() == expected
    assert usage() == expected
    codex_loader._jsonl_cache.clear()
    codex_loader._file_info_cache.clear()
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    monkeypatch.setattr(
        codex_loader, "open_session_log", lambda _: pytest.fail("expected a disk cache hit")
    )
    assert usage() == expected


@pytest.mark.parametrize("in_archive", [False, True])
def test_rate_limits_retry_disappearing_plain_log(
    in_archive: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "sessions")
    plain = codex_loader.SESSIONS_DIR / "transition.jsonl"
    _write_session(
        plain,
        session_id="transition",
        timestamp=datetime.now(UTC).isoformat(),
        rate_limits=_rate_limits(),
    )
    compressed = _compress_session(plain)
    candidates = [(plain, plain.stat().st_mtime)]
    if in_archive:
        codex_loader.ARCHIVED_SESSIONS_DIR.mkdir()
        compressed = compressed.rename(codex_loader.ARCHIVED_SESSIONS_DIR / compressed.name)
        candidates.append((compressed, compressed.stat().st_mtime))
    plain.unlink()

    limits = codex_loader.load_rate_limits(jsonl_candidates=candidates)
    assert limits is not None and limits.five_hour_pct == 30


@pytest.mark.parametrize("in_archive", [False, True])
def test_codex_prefers_plain_session_over_newer_compressed_copy(in_archive: bool) -> None:
    plain = codex_loader.SESSIONS_DIR / "same.jsonl"
    now = datetime.now(UTC)
    _write_session(
        plain,
        session_id="same",
        timestamp=now.isoformat(),
        usage={"input_tokens": 999},
        rate_limits={**_rate_limits(), "primary": {"used_percent": 90}},
    )
    compressed = _compress_session(plain)
    if in_archive:
        codex_loader.ARCHIVED_SESSIONS_DIR.mkdir()
        compressed = compressed.rename(codex_loader.ARCHIVED_SESSIONS_DIR / compressed.name)
    _write_session(
        plain,
        session_id="same",
        timestamp=(now - timedelta(minutes=1)).isoformat(),
        usage={"input_tokens": 50},
        rate_limits=_rate_limits(),
        mtime=now.timestamp() - 60,
    )

    entries = codex_loader.load_entries()
    assert [entry.input_tokens for entry in entries] == [50]
    assert codex_loader.load_entries(jsonl_paths=[compressed, plain]) == entries
    limits = codex_loader.load_rate_limits(
        jsonl_candidates=[(compressed, compressed.stat().st_mtime), (plain, plain.stat().st_mtime)]
    )
    assert limits is not None and limits.five_hour_pct == 30


def test_codex_replaces_plain_log_that_disappears_after_discovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plain = codex_loader.SESSIONS_DIR / "transition.jsonl"
    _write_session(plain, session_id="transition", timestamp="2026-11-10T00:00:00Z")
    expected = codex_loader.load_entries()
    compressed = _compress_session(plain)
    plain.unlink()

    assert codex_loader.load_entries(jsonl_paths=[plain]) == expected
    assert plain not in codex_loader._jsonl_cache
    assert compressed in codex_loader._jsonl_cache


def test_codex_without_zstandard_skips_compressed_logs_and_warns_once(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    plain = codex_loader.SESSIONS_DIR / "active.jsonl"
    old = codex_loader.SESSIONS_DIR / "old.jsonl"
    _write_session(plain, session_id="active", timestamp="2026-11-10T00:00:00Z")
    _write_session(old, session_id="old", timestamp="2026-11-09T00:00:00Z")
    _compress_session(old)
    old.unlink()
    assert len(codex_loader.load_entries()) == 2

    monkeypatch.setitem(sys.modules, "zstandard", None)
    codex_session_logs._zstandard.cache_clear()
    try:
        assert [entry.session_id for entry in codex_loader.load_entries()] == ["active"]
        assert [entry.session_id for entry in codex_loader.load_entries()] == ["active"]
        assert sum("zstandard is unavailable" in record.message for record in caplog.records) == 1
    finally:
        codex_session_logs._zstandard.cache_clear()


def test_bad_compressed_codex_session_does_not_hide_other_usage() -> None:
    good = codex_loader.SESSIONS_DIR / "good.jsonl"
    bad = codex_loader.SESSIONS_DIR / "bad.jsonl"
    _write_session(good, session_id="good", timestamp="2026-11-10T00:00:00Z")
    _write_session(bad, session_id="bad", timestamp="2026-11-09T00:00:00Z")
    _compress_session(good)
    broken = _compress_session(bad)
    raw = broken.read_bytes()
    broken.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
    good.unlink()
    bad.unlink()

    assert [entry.session_id for entry in codex_loader.load_entries()] == ["good"]


def _write_session_with_usage_events(
    path: Path,
    *,
    session_id: str,
    events: list[tuple[str, dict[str, Any]]],
    cwd: str = "/tmp/demo",
) -> None:
    lines = [
        {
            "type": "session_meta",
            "payload": {"id": session_id, "timestamp": events[0][0], "cwd": cwd},
        },
    ]
    lines.extend(
        {
            "type": "event_msg",
            "timestamp": timestamp,
            "payload": {"type": "token_count", "info": {"total_token_usage": usage}},
        }
        for timestamp, usage in events
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")


def _write_fork_session(
    path: Path,
    *,
    session_id: str,
    parent_session_id: str,
    timestamp: str,
    replay_events: list[dict[str, Any]],
    own_events: list[tuple[str, dict[str, Any]]],
    source: str | dict[str, Any] = "exec",
) -> None:
    lines = [
        {
            "type": "session_meta",
            "timestamp": timestamp,
            "payload": {
                "id": session_id,
                "forked_from_id": parent_session_id,
                "timestamp": timestamp,
                "cwd": "/tmp/fork",
                "source": source,
            },
        },
        {
            "type": "session_meta",
            "timestamp": timestamp,
            "payload": {
                "id": parent_session_id,
                "timestamp": "2026-01-01T00:00:00+00:00",
                "cwd": "/tmp/parent",
                "source": "exec",
            },
        },
    ]
    lines.extend(
        {
            "type": "event_msg",
            "timestamp": timestamp,
            "payload": {"type": "token_count", "info": {"total_token_usage": usage}},
        }
        for usage in replay_events
    )
    lines.append(
        {
            "type": "event_msg",
            "timestamp": timestamp,
            "payload": {"type": "thread_rolled_back", "num_turns": 1},
        }
    )
    lines.extend(
        {
            "type": "event_msg",
            "timestamp": event_timestamp,
            "payload": {"type": "token_count", "info": {"total_token_usage": usage}},
        }
        for event_timestamp, usage in own_events
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")


def test_compressing_codex_fork_and_parent_preserves_usage() -> None:
    parent = codex_loader.ARCHIVED_SESSIONS_DIR / "parent.jsonl"
    child = codex_loader.SESSIONS_DIR / "child.jsonl"
    earlier = "2026-11-10T00:00:00Z"
    later = "2026-11-11T00:00:00Z"
    parent_usage = {"input_tokens": 100, "output_tokens": 30}
    _write_session_with_usage_events(parent, session_id="parent", events=[(earlier, parent_usage)])
    _write_fork_session(
        child,
        session_id="child",
        parent_session_id="parent",
        timestamp=later,
        replay_events=[parent_usage],
        own_events=[(later, {"input_tokens": 60, "output_tokens": 8})],
    )
    expected = codex_loader.load_entries()
    assert [(entry.session_id, entry.total_tokens) for entry in expected] == [
        ("parent", 130),
        ("child", 68),
    ]

    for path in (parent, child):
        _compress_session(path)
        assert codex_loader.load_entries() == expected
        path.unlink()
        assert codex_loader.load_entries() == expected
        assert path not in codex_loader._jsonl_cache


def test_load_entries_returns_empty_list_when_sessions_dir_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing")
    monkeypatch.setattr(codex_loader, "LOGS_DB", tmp_path / "missing.sqlite")

    assert codex_loader.load_entries() == []


def test_load_entries_parses_valid_jsonl_and_filters_by_hours_back(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(
        codex_loader,
        "_load_thread_metadata",
        lambda: {
            "session-old": codex_loader._ThreadMetadata(model="gpt-test"),
            "session-new": codex_loader._ThreadMetadata(model="gpt-test"),
        },
    )
    old_ts = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    new_ts = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    _write_session(
        sessions_dir / "old.jsonl",
        session_id="session-old",
        timestamp=old_ts,
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
    )
    _write_session(
        sessions_dir / "new.jsonl",
        session_id="session-new",
        timestamp=new_ts,
        usage={"input_tokens": 20, "cached_input_tokens": 5, "output_tokens": 7},
    )

    all_entries = codex_loader.load_entries()
    recent_entries = codex_loader.load_entries(hours_back=1)

    assert [entry.input_tokens for entry in all_entries] == [8, 15]
    assert [entry.output_tokens for entry in all_entries] == [3, 7]
    assert all(entry.model == "gpt-test" for entry in all_entries)
    assert len(recent_entries) == 1
    assert recent_entries[0].input_tokens == 15
    assert recent_entries[0].output_tokens == 7


def test_load_entries_includes_archived_sessions_when_present(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    archived_sessions_dir = tmp_path / "archived_sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "ARCHIVED_SESSIONS_DIR", archived_sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})

    timestamp = datetime.now(UTC).isoformat()
    _write_session(
        sessions_dir / "active.jsonl",
        session_id="active-session",
        timestamp=timestamp,
        usage={"input_tokens": 10, "output_tokens": 1},
    )

    active_only_entries = codex_loader.load_entries()

    _write_session(
        archived_sessions_dir / "2026" / "06" / "archived.jsonl",
        session_id="archived-session",
        timestamp=timestamp,
        usage={"input_tokens": 20, "output_tokens": 2},
    )

    all_entries = codex_loader.load_entries()

    assert [entry.session_id for entry in active_only_entries] == ["active-session"]
    assert sum(entry.total_tokens for entry in active_only_entries) == 11
    assert {entry.session_id for entry in all_entries} == {
        "active-session",
        "archived-session",
    }
    assert sum(entry.total_tokens for entry in all_entries) == 33


def test_load_entries_keeps_latest_duplicate_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    older_ts = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    newer_ts = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    _write_session(
        sessions_dir / "newer-dir" / "newer.jsonl",
        session_id="same-session",
        timestamp=newer_ts,
        usage={"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
    )
    _write_session(
        sessions_dir / "older-dir" / "older.jsonl",
        session_id="same-session",
        timestamp=older_ts,
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
    )

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == datetime.fromisoformat(newer_ts)
    assert entries[0].total_tokens == 130


def test_load_entries_keeps_larger_duplicate_when_timestamps_match(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    timestamp = datetime.now(UTC).isoformat()
    _write_session(
        sessions_dir / "small.jsonl",
        session_id="same-session",
        timestamp=timestamp,
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
    )
    _write_session(
        sessions_dir / "large.jsonl",
        session_id="same-session",
        timestamp=timestamp,
        usage={"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
    )

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].total_tokens == 130


def test_load_entries_deduplicates_session_across_files_without_summing_logs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regression guard: duplicate session jsonl files must not double-count tokens."""
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    timestamp_1 = datetime(2026, 1, 1, 0, 0, tzinfo=UTC).isoformat()
    timestamp_2 = datetime(2026, 1, 1, 0, 1, tzinfo=UTC).isoformat()
    timestamp_3 = datetime(2026, 1, 1, 0, 2, tzinfo=UTC).isoformat()
    _write_session_with_usage_events(
        sessions_dir / "partial.jsonl",
        session_id="duplicated-session",
        events=[
            (
                timestamp_1,
                {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
            ),
            (
                timestamp_3,
                {"input_tokens": 120, "cached_input_tokens": 25, "output_tokens": 35},
            ),
        ],
    )
    _write_session_with_usage_events(
        sessions_dir / "complete.jsonl",
        session_id="duplicated-session",
        events=[
            (
                timestamp_1,
                {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
            ),
            (
                timestamp_2,
                {"input_tokens": 130, "cached_input_tokens": 25, "output_tokens": 40},
            ),
            (
                timestamp_3,
                {"input_tokens": 180, "cached_input_tokens": 30, "output_tokens": 60},
            ),
        ],
    )

    entries = codex_loader.load_entries()

    assert [entry.message_id for entry in entries] == [
        "duplicated-session:1",
        "duplicated-session:2",
        "duplicated-session:3",
    ]
    assert [entry.total_tokens for entry in entries] == [130, 40, 70]
    assert sum(entry.total_tokens for entry in entries) == 240


def test_load_entries_splits_cumulative_usage_into_time_range_deltas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    old_ts = (datetime.now(UTC) - timedelta(days=20)).isoformat()
    recent_ts = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    _write_session_with_usage_events(
        sessions_dir / "long-running.jsonl",
        session_id="long-running",
        events=[
            (
                old_ts,
                {
                    "input_tokens": 110,
                    "cached_input_tokens": 10,
                    "output_tokens": 50,
                },
            ),
            (
                recent_ts,
                {
                    "input_tokens": 160,
                    "cached_input_tokens": 20,
                    "output_tokens": 70,
                    "reasoning_output_tokens": 10,
                },
            ),
        ],
    )

    all_entries = codex_loader.load_entries()
    week_entries = codex_loader.load_entries(hours_back=168)

    assert [entry.total_tokens for entry in all_entries] == [160, 70]
    assert [entry.total_tokens for entry in week_entries] == [70]
    assert week_entries[0].input_tokens == 40
    assert week_entries[0].output_tokens == 20
    assert week_entries[0].cache_read_tokens == 10


def test_load_entries_skips_jsonl_when_file_mtime_is_older_than_cutoff(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regression guard: old session file mtimes must stay outside cutoff scans."""
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    recent_ts = datetime.now(UTC).replace(microsecond=0)
    stale_mtime = (recent_ts - timedelta(hours=2)).timestamp()
    _write_session(
        sessions_dir / "stale-file.jsonl",
        session_id="stale-file",
        timestamp=recent_ts.isoformat(),
        usage={"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
        mtime=stale_mtime,
    )
    _write_session(
        sessions_dir / "fresh-file.jsonl",
        session_id="fresh-file",
        timestamp=recent_ts.isoformat(),
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
        mtime=recent_ts.timestamp(),
    )

    entries = codex_loader.load_entries(hours_back=1)

    assert [entry.session_id for entry in entries] == ["fresh-file"]
    assert entries[0].total_tokens == 13


def test_load_entries_excludes_replayed_parent_usage_from_fork(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    old_ts = "2026-01-01T00:00:00+00:00"
    fork_ts = datetime.now(UTC).replace(microsecond=0)
    replay_ts = fork_ts.isoformat()
    own_ts_1 = (fork_ts + timedelta(minutes=1)).isoformat()
    own_ts_2 = (fork_ts + timedelta(minutes=2)).isoformat()
    parent_usage = [
        {
            "input_tokens": 100,
            "cached_input_tokens": 20,
            "output_tokens": 30,
            "reasoning_output_tokens": 10,
        },
        {
            "input_tokens": 150,
            "cached_input_tokens": 30,
            "output_tokens": 40,
            "reasoning_output_tokens": 15,
        },
    ]
    _write_session_with_usage_events(
        sessions_dir / "parent.jsonl",
        session_id="parent",
        events=[(old_ts, parent_usage[0]), (old_ts, parent_usage[1])],
    )
    _write_fork_session(
        sessions_dir / "fork.jsonl",
        session_id="fork",
        parent_session_id="parent",
        timestamp=replay_ts,
        replay_events=parent_usage,
        own_events=[
            (
                own_ts_1,
                {
                    "input_tokens": 60,
                    "cached_input_tokens": 10,
                    "output_tokens": 8,
                    "reasoning_output_tokens": 3,
                },
            ),
            (
                own_ts_2,
                {
                    "input_tokens": 90,
                    "cached_input_tokens": 20,
                    "output_tokens": 12,
                    "reasoning_output_tokens": 5,
                },
            ),
        ],
    )

    entries = codex_loader.load_entries()
    recent_entries = codex_loader.load_entries(hours_back=24)

    assert [entry.session_id for entry in entries] == ["parent", "parent", "fork", "fork"]
    assert [entry.total_tokens for entry in entries] == [130, 60, 68, 34]
    assert [entry.session_id for entry in recent_entries] == ["fork", "fork"]
    assert [entry.timestamp for entry in recent_entries] == [
        datetime.fromisoformat(own_ts_1),
        datetime.fromisoformat(own_ts_2),
    ]


def test_load_entries_excludes_recent_replay_events_from_fork_cutoff_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regression guard for #40: fork replay timestamps must not become new usage."""
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    parent_ts = "2026-01-01T00:00:00+00:00"
    fork_ts = datetime.now(UTC).replace(microsecond=0)
    own_ts = (fork_ts + timedelta(minutes=1)).isoformat()
    parent_usage = [
        {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
        {"input_tokens": 150, "cached_input_tokens": 30, "output_tokens": 40},
    ]
    _write_session_with_usage_events(
        sessions_dir / "parent.jsonl",
        session_id="parent",
        events=[(parent_ts, parent_usage[0]), (parent_ts, parent_usage[1])],
    )
    _write_fork_session(
        sessions_dir / "fork.jsonl",
        session_id="fork",
        parent_session_id="parent",
        timestamp=fork_ts.isoformat(),
        replay_events=parent_usage,
        own_events=[
            (
                own_ts,
                {"input_tokens": 80, "cached_input_tokens": 10, "output_tokens": 12},
            )
        ],
    )

    entries = codex_loader.load_entries(hours_back=24)

    assert [entry.session_id for entry in entries] == ["fork"]
    assert [entry.timestamp for entry in entries] == [datetime.fromisoformat(own_ts)]
    assert [entry.total_tokens for entry in entries] == [92]


def test_load_entries_handles_duplicate_snapshots_across_multiple_forks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    timestamp = datetime.now(UTC).replace(microsecond=0)
    first_usage = {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30}
    second_usage = {"input_tokens": 150, "cached_input_tokens": 30, "output_tokens": 40}
    replay = [first_usage, first_usage, second_usage]
    _write_session_with_usage_events(
        sessions_dir / "parent.jsonl",
        session_id="parent",
        events=[
            ("2026-01-01T00:00:00+00:00", first_usage),
            ("2026-01-01T00:01:00+00:00", first_usage),
            ("2026-01-01T00:02:00+00:00", second_usage),
        ],
    )
    for index in range(2):
        _write_fork_session(
            sessions_dir / f"fork-{index}.jsonl",
            session_id=f"fork-{index}",
            parent_session_id="parent",
            timestamp=timestamp.isoformat(),
            replay_events=replay,
            own_events=[
                (
                    (timestamp + timedelta(minutes=index + 1)).isoformat(),
                    {
                        "input_tokens": 60 + index,
                        "cached_input_tokens": 10,
                        "output_tokens": 8,
                    },
                )
            ],
        )

    entries = codex_loader.load_entries()

    assert [entry.session_id for entry in entries] == [
        "parent",
        "parent",
        "fork-0",
        "fork-1",
    ]
    assert [entry.total_tokens for entry in entries] == [130, 60, 68, 69]


@pytest.mark.parametrize("cold_start", [False, True])
def test_load_entries_counts_spawn_usage_without_replayed_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cold_start: bool
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    timestamp = "2026-11-10T00:00:00+00:00"
    parent_path = sessions_dir / "parent.jsonl"
    _write_session_with_usage_events(
        parent_path,
        session_id="parent",
        events=[(timestamp, {"input_tokens": 2_000_000, "output_tokens": 10})],
    )
    _write_fork_session(
        sessions_dir / "spawn.jsonl",
        session_id="spawn",
        parent_session_id="parent",
        timestamp=timestamp,
        source={"subagent": {"thread_spawn": {"parent_thread_id": "parent", "depth": 1}}},
        replay_events=[],
        own_events=[
            (
                timestamp,
                {
                    "input_tokens": total - 31,
                    "cached_input_tokens": 1000,
                    "output_tokens": 31,
                    "total_tokens": total,
                },
            )
            for total in (26731, 59927, 97631)
        ],
    )

    entries = codex_loader.load_entries()
    if cold_start:
        codex_loader._flush_caches_to_disk(force=True)
        codex_loader._jsonl_cache.clear()
        codex_loader._file_info_cache.clear()
        codex_loader._fork_replay_cache.clear()
        monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
        entries = codex_loader.load_entries()

    child_entries = [entry for entry in entries if entry.session_id == "spawn"]
    assert [entry.total_tokens for entry in child_entries] == [26731, 33196, 37704]
    assert sum(entry.total_tokens for entry in child_entries) == 97631

    # A previously parsed child must also be excluded if its parent disappears.
    parent_path.rename(tmp_path / "moved-parent.jsonl")
    assert codex_loader.load_entries() == []


def test_load_entries_excludes_spawn_replayed_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    timestamp = "2026-11-10T00:00:00+00:00"
    parent_usage = [
        {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30},
        {"input_tokens": 150, "cached_input_tokens": 30, "output_tokens": 40},
    ]
    _write_session_with_usage_events(
        sessions_dir / "parent.jsonl",
        session_id="parent",
        events=[(timestamp, usage) for usage in parent_usage],
    )
    _write_fork_session(
        sessions_dir / "spawn.jsonl",
        session_id="spawn",
        parent_session_id="parent",
        timestamp=timestamp,
        source={"subagent": {"thread_spawn": {"parent_thread_id": "parent"}}},
        replay_events=parent_usage,
        own_events=[
            (timestamp, {"input_tokens": 60, "cached_input_tokens": 10, "output_tokens": 8}),
            (timestamp, {"input_tokens": 90, "cached_input_tokens": 20, "output_tokens": 12}),
        ],
    )

    entries = codex_loader.load_entries()

    assert [entry.total_tokens for entry in entries if entry.session_id == "spawn"] == [68, 34]


def test_load_entries_skips_user_fork_without_matching_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    timestamp = "2026-11-10T00:00:00+00:00"
    _write_session_with_usage_events(
        sessions_dir / "parent.jsonl",
        session_id="parent",
        events=[(timestamp, {"input_tokens": 100, "output_tokens": 30})],
    )
    _write_fork_session(
        sessions_dir / "fork.jsonl",
        session_id="fork",
        parent_session_id="parent",
        timestamp=timestamp,
        replay_events=[],
        own_events=[(timestamp, {"input_tokens": 60, "output_tokens": 8})],
    )

    entries = codex_loader.load_entries()

    assert [entry.session_id for entry in entries] == ["parent"]
    fork_path = sessions_dir / "fork.jsonl"
    assert codex_loader._fork_replay_boundary(
        fork_path,
        codex_loader._read_session_file_info(fork_path),
        [sessions_dir / "parent.jsonl"],
    ) == (None, None)


def test_load_entries_skips_spawn_when_parent_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    timestamp = "2026-11-10T00:00:00+00:00"
    _write_fork_session(
        sessions_dir / "spawn.jsonl",
        session_id="spawn",
        parent_session_id="missing-parent",
        timestamp=timestamp,
        source={"subagent": {"thread_spawn": {"parent_thread_id": "missing-parent"}}},
        replay_events=[],
        own_events=[(timestamp, {"input_tokens": 26700, "output_tokens": 31})],
    )

    assert codex_loader.load_entries() == []


def test_load_entries_skips_fork_jsonl_when_parent_replay_source_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    state_db = tmp_path / "state.sqlite"
    logs_db = tmp_path / "logs.sqlite"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    timestamp = datetime.now(UTC).replace(microsecond=0)
    usage = {"input_tokens": 100, "cached_input_tokens": 20, "output_tokens": 30}
    _write_fork_session(
        sessions_dir / "fork.jsonl",
        session_id="fork",
        parent_session_id="missing-parent",
        timestamp=timestamp.isoformat(),
        replay_events=[usage],
        own_events=[((timestamp + timedelta(minutes=1)).isoformat(), usage)],
    )
    sqlite_timestamp = timestamp + timedelta(minutes=2)
    _create_state_db(state_db, [("fork", "gpt-test", "/tmp/fork")])
    _create_logs_db(
        logs_db,
        [
            (
                1,
                int(sqlite_timestamp.timestamp()),
                _sqlite_token_body(
                    session_id="fork",
                    timestamp=sqlite_timestamp.isoformat().replace("+00:00", "Z"),
                    input_tokens=50,
                    output_tokens=3,
                    cached_tokens=10,
                ),
            )
        ],
    )

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].message_id.startswith("fork:sqlite:")
    assert entries[0].total_tokens == 53


def _create_state_db(path: Path, rows: list[tuple[str, str, str]]) -> None:
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE threads (id TEXT, model TEXT, cwd TEXT)")
        conn.executemany("INSERT INTO threads (id, model, cwd) VALUES (?, ?, ?)", rows)


def _create_logs_db(
    path: Path,
    rows: list[tuple[int, int, str]],
    *,
    target: str = "codex_otel.trace_safe",
) -> None:
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE logs ("
            "id INTEGER PRIMARY KEY, "
            "ts INTEGER NOT NULL, "
            "ts_nanos INTEGER NOT NULL, "
            "level TEXT NOT NULL DEFAULT 'INFO', "
            "target TEXT NOT NULL, "
            "feedback_log_body TEXT, "
            "module_path TEXT, "
            "file TEXT, "
            "line INTEGER, "
            "thread_id TEXT, "
            "process_uuid TEXT, "
            "estimated_bytes INTEGER NOT NULL DEFAULT 0)"
        )
        for row_id, ts, body in rows:
            conn.execute(
                "INSERT INTO logs (id, ts, ts_nanos, target, feedback_log_body) "
                "VALUES (?, ?, ?, ?, ?)",
                (row_id, ts, row_id * 10, target, body),
            )


def _sqlite_token_body(
    *,
    session_id: str,
    timestamp: str,
    input_tokens: int,
    output_tokens: int,
    cached_tokens: int,
    reasoning_tokens: int = 0,
    model: str = "gpt-test",
) -> str:
    return (
        'event.name="codex.sse_event" event.kind=response.completed '
        f"input_token_count={input_tokens} output_token_count={output_tokens} "
        f"cached_token_count={cached_tokens} reasoning_token_count={reasoning_tokens} "
        f"tool_token_count={input_tokens + output_tokens} event.timestamp={timestamp} "
        f"conversation.id={session_id} model={model}"
    )


def test_sqlite_rows_intern_repeated_usage_strings() -> None:
    body = _sqlite_token_body(
        session_id="session-sqlite",
        timestamp="2026-01-01T00:00:00Z",
        input_tokens=10,
        output_tokens=2,
        cached_tokens=1,
    )
    metadata = {"session-sqlite": codex_loader._ThreadMetadata(model="gpt-state", cwd="/tmp/demo")}

    first = codex_loader._parse_sqlite_log_row(1, 0, 0, body, metadata)
    second = codex_loader._parse_sqlite_log_row(2, 0, 0, body, metadata)

    assert first is not None and second is not None
    for field in ("session_id", "model", "project"):
        assert getattr(first, field) is getattr(second, field)


def test_load_entries_includes_sqlite_logs_when_sessions_dir_is_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "missing-sessions"
    state_db = tmp_path / "state.sqlite"
    logs_db = tmp_path / "logs.sqlite"
    timestamp = datetime.now(UTC).replace(microsecond=0)
    _create_state_db(state_db, [("session-sqlite", "gpt-state", "/tmp/demo")])
    _create_logs_db(
        logs_db,
        [
            (
                1,
                int(timestamp.timestamp()),
                _sqlite_token_body(
                    session_id="session-sqlite",
                    timestamp=timestamp.isoformat().replace("+00:00", "Z"),
                    input_tokens=100,
                    output_tokens=7,
                    cached_tokens=20,
                    reasoning_tokens=3,
                ),
            )
        ],
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == timestamp
    assert entries[0].session_id == "session-sqlite"
    assert entries[0].input_tokens == 80
    assert entries[0].output_tokens == 7
    assert entries[0].cache_read_tokens == 20
    assert entries[0].total_tokens == 107
    assert entries[0].project == "demo"


def test_sqlite_reads_close_connections(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    class _Cursor:
        def __init__(self, rows: list[tuple[Any, ...]]) -> None:
            self._rows = rows

        def fetchall(self) -> list[tuple[Any, ...]]:
            return self._rows

    class _Connection:
        def __init__(self) -> None:
            self.closed = False

        def execute(self, *_args: Any) -> _Cursor:
            return _Cursor([])

        def close(self) -> None:
            self.closed = True

    connections: list[_Connection] = []

    def _connect(*_args: Any, **_kwargs: Any) -> _Connection:
        conn = _Connection()
        connections.append(conn)
        return conn

    state_db = tmp_path / "state.sqlite"
    logs_db = tmp_path / "logs.sqlite"
    state_db.touch()
    logs_db.touch()
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    monkeypatch.setattr(sqlite3, "connect", _connect)

    assert codex_loader._load_thread_metadata() == {}
    assert codex_loader._load_sqlite_rate_limits() is None
    assert codex_loader._load_sqlite_log_entries({}, None, {}) == []

    assert len(connections) == 3
    assert all(conn.closed for conn in connections)


def test_thread_metadata_cache_reuses_unchanged_database_and_invalidates_on_mtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    state_db = tmp_path / "state_5.sqlite"
    with sqlite3.connect(state_db) as conn:
        conn.execute("CREATE TABLE threads (id TEXT, model TEXT, cwd TEXT)")
        conn.execute("INSERT INTO threads VALUES ('thread-1', 'gpt-test', '/tmp/demo')")
    conn.close()  # `with` only commits/rolls back; Windows keeps the file locked otherwise.
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    original_connect = sqlite3.connect
    connect_calls = 0

    def count_connect(*args: Any, **kwargs: Any) -> Any:
        nonlocal connect_calls
        connect_calls += 1
        return original_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", count_connect)

    first = codex_loader._load_thread_metadata()
    second = codex_loader._load_thread_metadata()
    assert second == first
    assert connect_calls == 1

    stat = state_db.stat()
    os.utime(state_db, ns=(stat.st_atime_ns, stat.st_mtime_ns - 1_000_000_000))
    assert codex_loader._load_thread_metadata() == first
    assert connect_calls == 2

    state_db.unlink()
    assert codex_loader._load_thread_metadata() == {}
    assert connect_calls == 2


def test_sqlite_rate_limit_cache_reuses_unchanged_database_and_invalidates_on_mtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs_2.sqlite"
    with sqlite3.connect(logs_db) as conn:
        conn.execute(
            "CREATE TABLE logs (id INTEGER, ts INTEGER, ts_nanos INTEGER, "
            "target TEXT, feedback_log_body TEXT)"
        )
    conn.close()  # `with` only commits/rolls back; Windows keeps the file locked otherwise.
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    original_connect = sqlite3.connect
    connect_calls = 0

    def count_connect(*args: Any, **kwargs: Any) -> Any:
        nonlocal connect_calls
        connect_calls += 1
        return original_connect(*args, **kwargs)

    monkeypatch.setattr(sqlite3, "connect", count_connect)

    assert codex_loader._load_sqlite_rate_limits() is None
    assert codex_loader._load_sqlite_rate_limits() is None
    assert connect_calls == 1

    stat = logs_db.stat()
    os.utime(logs_db, ns=(stat.st_atime_ns, stat.st_mtime_ns - 1_000_000_000))
    assert codex_loader._load_sqlite_rate_limits() is None
    assert connect_calls == 2

    logs_db.unlink()
    assert codex_loader._load_sqlite_rate_limits() is None
    assert connect_calls == 2


def test_load_entries_skips_sqlite_logs_already_covered_by_jsonl(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    state_db = tmp_path / "state.sqlite"
    logs_db = tmp_path / "logs.sqlite"
    old_ts = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
    jsonl_ts = datetime(2026, 1, 1, 0, 5, tzinfo=UTC)
    new_ts = datetime(2026, 1, 1, 0, 10, tzinfo=UTC)
    _write_session(
        sessions_dir / "session.jsonl",
        session_id="same-session",
        timestamp=jsonl_ts.isoformat(),
        usage={"input_tokens": 20, "cached_input_tokens": 5, "output_tokens": 4},
    )
    _create_state_db(state_db, [("same-session", "gpt-state", "/tmp/demo")])
    _create_logs_db(
        logs_db,
        [
            (
                1,
                int(old_ts.timestamp()),
                _sqlite_token_body(
                    session_id="same-session",
                    timestamp=old_ts.isoformat().replace("+00:00", "Z"),
                    input_tokens=100,
                    output_tokens=7,
                    cached_tokens=20,
                ),
            ),
            (
                2,
                int(new_ts.timestamp()),
                _sqlite_token_body(
                    session_id="same-session",
                    timestamp=new_ts.isoformat().replace("+00:00", "Z"),
                    input_tokens=50,
                    output_tokens=3,
                    cached_tokens=10,
                ),
            ),
        ],
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    entries = codex_loader.load_entries()

    assert [entry.timestamp for entry in entries] == [jsonl_ts, new_ts]
    assert [entry.total_tokens for entry in entries] == [24, 53]


def test_sqlite_log_cache_uses_composite_watermark_and_dynamic_filters(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs.sqlite"
    log_ts = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp())
    old_event_ts = datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    new_event_ts = datetime(2026, 1, 1, 0, 2, tzinfo=UTC)
    _create_logs_db(
        logs_db,
        [
            (
                1,
                log_ts,
                _sqlite_token_body(
                    session_id="old-session",
                    timestamp=old_event_ts.isoformat(),
                    input_tokens=10,
                    output_tokens=1,
                    cached_tokens=0,
                ),
            ),
            (
                2,
                log_ts,
                _sqlite_token_body(
                    session_id="new-session",
                    timestamp=new_event_ts.isoformat(),
                    input_tokens=20,
                    output_tokens=2,
                    cached_tokens=0,
                ),
            ),
        ],
    )
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing-sessions")

    recent = codex_loader._load_sqlite_log_entries(
        {}, datetime(2026, 1, 1, 0, 1, 30, tzinfo=UTC), {}
    )
    assert [entry.session_id for entry in recent] == ["new-session"]
    assert codex_loader._sqlite_log_cache.watermark == (log_ts, 20, 2)
    assert len(codex_loader._sqlite_log_cache.entries) == 2

    later_event_ts = datetime(2026, 1, 1, 0, 3, tzinfo=UTC)
    with sqlite3.connect(logs_db) as conn:
        conn.execute(
            "INSERT INTO logs (id, ts, ts_nanos, target, feedback_log_body) VALUES (?, ?, ?, ?, ?)",
            (
                3,
                log_ts,
                30,
                "codex_otel.trace_safe",
                _sqlite_token_body(
                    session_id="later-session",
                    timestamp=later_event_ts.isoformat(),
                    input_tokens=30,
                    output_tokens=3,
                    cached_tokens=0,
                ),
            ),
        )
        conn.execute("DELETE FROM logs WHERE id IN (1, 2)")

    all_entries = codex_loader._load_sqlite_log_entries({}, None, {"new-session": new_event_ts})

    assert [entry.session_id for entry in all_entries] == [
        "old-session",
        "later-session",
    ]
    assert codex_loader._sqlite_log_cache.watermark == (log_ts, 30, 3)
    assert len(codex_loader._sqlite_log_cache.entries) == 3


def test_sqlite_log_cache_advances_watermark_without_matching_rows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs.sqlite"
    _create_logs_db(logs_db, [(1, 100, "unrelated body")], target="other-target")
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    assert codex_loader._load_sqlite_log_entries({}, None, {}) == []

    assert codex_loader._sqlite_log_cache.watermark == (100, 10, 1)
    assert codex_loader._sqlite_log_cache.entries == []

    with sqlite3.connect(logs_db) as conn:
        conn.execute("DELETE FROM logs")
    assert codex_loader._load_sqlite_log_entries({}, None, {}) == []
    assert codex_loader._sqlite_log_cache.watermark == (100, 10, 1)


def test_parse_jsonl_skips_bad_lines_and_missing_fields(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(
        "\n".join(
            [
                "{bad json",
                json.dumps({"type": "event_msg", "payload": {"type": "token_count"}}),
                json.dumps({"type": "session_meta", "payload": {"id": "s1"}}),
            ]
        ),
        encoding="utf-8",
    )

    assert codex_loader._parse_jsonl(path, {}, None) == []


def test_codex_session_with_bad_encoding_is_skipped(tmp_path: Path) -> None:
    # A non-UTF-8 session log must be skipped, not crash quota/history reads.
    path = tmp_path / "binary.jsonl"
    path.write_bytes(b"\xff\xfe not utf-8\n")

    assert codex_loader._parse_jsonl(path, {}, None) == []
    assert codex_loader._extract_rate_limits(path, {}) is None


def test_parse_jsonl_skips_oversized_line_and_continues(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    path = tmp_path / "oversized.jsonl"
    path.write_bytes(
        b"x" * 1_025
        + b"\n"
        + json.dumps({"type": "session_meta", "payload": {"id": "s1"}}).encode()
    )
    monkeypatch.setattr("loaders.jsonl_limits.MAX_JSONL_LINE_BYTES", 1_024)

    assert codex_loader._parse_jsonl(path, {}, None) == []
    assert "oversized JSONL line" in caplog.text


def test_parse_jsonl_skips_recursively_nested_lines(tmp_path: Path) -> None:
    path = tmp_path / "nested.jsonl"
    nested = "{" * 2_000 + "0" + "}" * 2_000
    path.write_bytes(
        nested.encode()
        + b"\n"
        + json.dumps({"type": "session_meta", "payload": {"id": "s1"}}).encode()
    )

    assert codex_loader._parse_jsonl(path, {}, None) == []


def test_jsonl_cache_evicts_oldest_entry_when_maxsize_exceeded(tmp_path: Path) -> None:
    timestamp = datetime.now(UTC).isoformat()
    paths = [
        tmp_path / f"session-{index}.jsonl"
        for index in range(codex_loader._JSONL_CACHE_MAXSIZE + 1)
    ]

    for index, path in enumerate(paths):
        _write_session(
            path,
            session_id=f"session-{index}",
            timestamp=timestamp,
            usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
        )
        codex_loader._parse_jsonl(path, {}, None)

    assert len(codex_loader._jsonl_cache) == codex_loader._JSONL_CACHE_MAXSIZE
    assert paths[0] not in codex_loader._jsonl_cache
    assert paths[-1] in codex_loader._jsonl_cache


def test_parse_jsonl_incremental_append_matches_full_reparse(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    session_path = tmp_path / "session.jsonl"
    base = datetime(2026, 1, 1, tzinfo=UTC)
    lines = [
        {
            "type": "session_meta",
            "payload": {
                "id": "session-linear",
                "timestamp": base.isoformat(),
                "cwd": "/tmp/project-alpha",
            },
        },
        {
            "type": "turn_context",
            "payload": {"model": "gpt-5", "cwd": "/tmp/project-alpha"},
        },
        {
            "type": "event_msg",
            "timestamp": (base + timedelta(seconds=1)).isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 10,
                        "cached_input_tokens": 2,
                        "output_tokens": 3,
                    }
                },
            },
        },
        {
            "type": "event_msg",
            "timestamp": (base + timedelta(seconds=2)).isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 25,
                        "cached_input_tokens": 5,
                        "output_tokens": 8,
                    }
                },
            },
        },
        {
            "type": "turn_context",
            "payload": {"model": "gpt-5.1", "cwd": "/tmp/project-alpha"},
        },
        {
            "type": "event_msg",
            "timestamp": (base + timedelta(seconds=3)).isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 40,
                        "cached_input_tokens": 9,
                        "output_tokens": 12,
                    }
                },
            },
        },
        {
            "type": "event_msg",
            "timestamp": (base + timedelta(seconds=4)).isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 55,
                        "cached_input_tokens": 12,
                        "output_tokens": 18,
                    }
                },
            },
        },
    ]
    rendered = [json.dumps(line) for line in lines]
    session_path.write_text("\n".join(rendered), encoding="utf-8")
    expected = codex_loader._parse_jsonl(session_path, {}, None)

    codex_loader._jsonl_cache.clear()
    partial = rendered[5][: len(rendered[5]) // 2]
    session_path.write_text(
        "\n".join(rendered[:5]) + "\n" + partial,
        encoding="utf-8",
    )

    first = codex_loader._parse_jsonl(session_path, {}, None)
    assert [(entry.message_id, entry.model) for entry in first] == [
        ("session-linear:1", "gpt-5"),
        ("session-linear:2", "gpt-5"),
    ]

    with session_path.open("a", encoding="utf-8") as file:
        file.write(rendered[5][len(partial) :] + "\n" + rendered[6])

    final = codex_loader._parse_jsonl(session_path, {}, None)

    assert final == expected
    assert [
        (entry.input_tokens, entry.output_tokens, entry.cache_read_tokens) for entry in final
    ] == [
        (8, 3, 2),
        (12, 5, 3),
        (11, 4, 4),
        (12, 6, 3),
    ]
    assert [entry.model for entry in final] == ["gpt-5", "gpt-5", "gpt-5.1", "gpt-5.1"]


def test_parse_jsonl_incremental_reapplies_updated_model_mapping(tmp_path: Path) -> None:
    session_path = tmp_path / "session.jsonl"
    base = datetime(2026, 1, 1, tzinfo=UTC)
    first_line = {
        "type": "session_meta",
        "payload": {
            "id": "session-model-update",
            "timestamp": base.isoformat(),
            "cwd": "/tmp/project-alpha",
        },
    }
    first_event = {
        "type": "event_msg",
        "timestamp": (base + timedelta(seconds=1)).isoformat(),
        "payload": {
            "type": "token_count",
            "info": {
                "total_token_usage": {
                    "input_tokens": 10,
                    "cached_input_tokens": 2,
                    "output_tokens": 3,
                }
            },
        },
    }
    session_path.write_text(
        "\n".join(json.dumps(line) for line in [first_line, first_event]),
        encoding="utf-8",
    )
    codex_loader._jsonl_cache.clear()

    # First call: session_id isn't in `models` yet (sqlite thread->model lookup
    # hasn't resolved it), so the entry falls back to the file's own "unknown".
    first = codex_loader._parse_jsonl(session_path, {}, None)
    assert [entry.model for entry in first] == ["unknown"]

    second_event = {
        "type": "event_msg",
        "timestamp": (base + timedelta(seconds=2)).isoformat(),
        "payload": {
            "type": "token_count",
            "info": {
                "total_token_usage": {
                    "input_tokens": 25,
                    "cached_input_tokens": 5,
                    "output_tokens": 8,
                }
            },
        },
    }
    with session_path.open("a", encoding="utf-8") as file:
        file.write("\n" + json.dumps(second_event))

    # Second call: file grew (triggers the incremental path) *and* `models` now
    # resolves this session_id. Both the carried-forward entry from the first
    # call and the newly parsed one must reflect the updated model — a stale
    # model on carried-forward entries would silently skew cost estimates.
    resolved = codex_loader._parse_jsonl(session_path, {"session-model-update": "gpt-5.1"}, None)
    assert [entry.model for entry in resolved] == ["gpt-5.1", "gpt-5.1"]


def test_parse_jsonl_falls_back_to_full_reparse_when_prefix_changes(tmp_path: Path) -> None:
    session_path = tmp_path / "session.jsonl"
    _write_session_with_usage_events(
        session_path,
        session_id="session-linear",
        events=[
            (
                "2026-01-01T00:00:01+00:00",
                {"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
            ),
            (
                "2026-01-01T00:00:02+00:00",
                {"input_tokens": 25, "cached_input_tokens": 5, "output_tokens": 8},
            ),
        ],
    )

    first = codex_loader._parse_jsonl(session_path, {}, None)
    assert [entry.input_tokens for entry in first] == [8, 12]

    _write_session_with_usage_events(
        session_path,
        session_id="session-linear",
        events=[
            (
                "2026-01-01T00:00:01+00:00",
                {"input_tokens": 20, "cached_input_tokens": 2, "output_tokens": 4},
            ),
            (
                "2026-01-01T00:00:02+00:00",
                {"input_tokens": 35, "cached_input_tokens": 5, "output_tokens": 9},
            ),
            (
                "2026-01-01T00:00:03+00:00",
                {"input_tokens": 50, "cached_input_tokens": 8, "output_tokens": 11},
            ),
        ],
    )

    second = codex_loader._parse_jsonl(session_path, {}, None)

    assert [
        (entry.input_tokens, entry.output_tokens, entry.cache_read_tokens) for entry in second
    ] == [
        (18, 4, 2),
        (12, 5, 3),
        (12, 2, 3),
    ]


def test_parse_jsonl_replay_cache_key_change_ignores_stale_cache(tmp_path: Path) -> None:
    session_path = tmp_path / "session.jsonl"
    _write_session_with_usage_events(
        session_path,
        session_id="session-replay",
        events=[
            (
                "2026-01-01T00:00:01+00:00",
                {"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
            ),
        ],
    )

    stat = session_path.stat()
    codex_loader._jsonl_cache[session_path] = codex_loader._JsonlCacheEntry(
        mtime=stat.st_mtime,
        size=stat.st_size,
        replay_cache_key=("parent-a", 1.0, 100, 1),
        entries=[],
    )

    parsed = codex_loader._parse_jsonl(
        session_path,
        {},
        None,
        replay_boundary=0,
        replay_cache_key=("parent-b", 2.0, 200, 1),
    )

    assert [
        (entry.input_tokens, entry.output_tokens, entry.cache_read_tokens) for entry in parsed
    ] == [
        (8, 3, 2),
    ]


def test_file_info_cache_reuses_result_on_unmodified_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Second call on unchanged file returns cached result without reopening."""
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    path = sessions_dir / "test.jsonl"
    _write_session(
        path,
        session_id="cached-session",
        timestamp="2026-01-01T00:00:00+00:00",
        usage={"input_tokens": 10},
    )

    uncached_calls = 0
    original_uncached = codex_loader._read_session_file_info_uncached

    def _counting_uncached(p: Path) -> codex_loader._SessionFileInfo:
        nonlocal uncached_calls
        uncached_calls += 1
        return original_uncached(p)

    monkeypatch.setattr(codex_loader, "_read_session_file_info_uncached", _counting_uncached)

    first = codex_loader._read_session_file_info(path)
    assert first.session_id == "cached-session"
    assert uncached_calls == 1

    second = codex_loader._read_session_file_info(path)
    assert second.session_id == "cached-session"
    assert uncached_calls == 1, "Cached hit should not call uncached function"


def test_file_info_cache_invalidates_on_mtime_or_size_change(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Cache invalidates when file mtime or size changes."""
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    path = sessions_dir / "changing.jsonl"
    original_ts = "2026-01-01T00:00:00+00:00"

    _write_session(
        path,
        session_id="original-session",
        timestamp=original_ts,
        usage={"input_tokens": 10},
    )

    first = codex_loader._read_session_file_info(path)
    assert first.session_id == "original-session"

    path.touch()  # Change mtime without changing content
    second = codex_loader._read_session_file_info(path)
    assert second.session_id == "original-session"
    assert len(codex_loader._file_info_cache) == 1

    new_ts = "2026-01-02T00:00:00+00:00"
    _write_session(
        path,
        session_id="updated-session",
        timestamp=new_ts,
        usage={"input_tokens": 20},
    )

    third = codex_loader._read_session_file_info(path)
    assert third.session_id == "updated-session"


def test_file_info_cache_evicts_oldest_entry_when_maxsize_exceeded(
    tmp_path: Path,
) -> None:
    """Cache evicts oldest entry when maxsize is exceeded."""
    timestamp = datetime.now(UTC).isoformat()
    paths = [
        tmp_path / f"session-{index}.jsonl"
        for index in range(codex_loader._JSONL_CACHE_MAXSIZE + 1)
    ]

    for index, path in enumerate(paths):
        _write_session(
            path,
            session_id=f"session-{index}",
            timestamp=timestamp,
            usage={"input_tokens": 10},
        )
        codex_loader._read_session_file_info(path)

    assert len(codex_loader._file_info_cache) == codex_loader._JSONL_CACHE_MAXSIZE
    assert paths[0] not in codex_loader._file_info_cache
    assert paths[-1] in codex_loader._file_info_cache


def test_parse_timestamp_accepts_expected_iso8601_variants() -> None:
    expected = datetime(2026, 1, 1, tzinfo=UTC)

    assert codex_loader._parse_timestamp("2026-01-01T00:00:00Z") == expected
    assert codex_loader._parse_timestamp("2026-01-01T00:00:00+00:00") == expected
    assert codex_loader._parse_timestamp("2026-01-01T00:00:00") == expected


def test_load_rate_limits_returns_none_when_sessions_dir_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing")

    assert codex_loader.load_rate_limits() is None


def test_load_rate_limits_reads_primary_and_secondary_windows(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {"session-1": "gpt-test"})
    now = datetime.now(UTC)
    meta = {
        "type": "session_meta",
        "payload": {"id": "session-1", "timestamp": now.isoformat(), "cwd": "/tmp/demo"},
    }
    payload = {
        "type": "event_msg",
        "timestamp": now.isoformat(),
        "payload": {
            "type": "token_count",
            "rate_limits": {
                "primary": {"used_percent": 25.0, "resets_at": now.timestamp() + 60},
                "secondary": {"used_percent": 70.0, "resets_at": now.timestamp() + 120},
            },
        },
    }
    path = sessions_dir / "rate.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{json.dumps(meta)}\n{json.dumps(payload)}", encoding="utf-8")

    result = codex_loader.load_rate_limits()

    assert result == codex_loader.CodexRateLimits(
        five_hour_pct=25.0,
        five_hour_resets_at=now.timestamp() + 60,
        seven_day_pct=70.0,
        seven_day_resets_at=now.timestamp() + 120,
        model="gpt-test",
        updated_at=now.isoformat(),
    )


def test_load_rate_limits_reads_jsonl_credits_and_ignores_unavailable_credits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    limits = _rate_limits()
    limits["credits"] = {"has_credits": True, "unlimited": False, "balance": "42"}
    _write_rate_limit_session(
        sessions_dir / "available.jsonl", now.isoformat(), limits, now.timestamp()
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.has_credits is True
    assert result.credit_balance == "42"
    assert result.credits_unlimited is False

    limits["credits"] = {"has_credits": False, "unlimited": False, "balance": "0"}
    _write_rate_limit_session(
        sessions_dir / "unavailable.jsonl", now.isoformat(), limits, now.timestamp() + 1
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.has_credits is False
    assert result.credit_balance == "0"
    assert result.credits_unlimited is False


def test_load_rate_limits_reads_sqlite_credits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs.sqlite"
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    body = (
        "session_loop{thread_id=session-sqlite}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"codex.rate_limits","rate_limits":{'
        '"primary":{"used_percent":40,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":null,"credits":{"has_credits":true,"unlimited":true}}}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing-sessions")

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.has_credits is True
    assert result.credit_balance is None
    assert result.credits_unlimited is True


def test_load_rate_limits_classifies_weekly_only_primary_by_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {"session-1": "gpt-test"})
    now = datetime.now(UTC)
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        now.isoformat(),
        {
            "limit_id": "codex",
            "primary": {
                "used_percent": 7.0,
                "window_minutes": 10080,
                "resets_at": now.timestamp() + 86400,
            },
            "secondary": None,
        },
        now.timestamp(),
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct is None
    assert result.five_hour_window_minutes is None
    assert result.seven_day_pct == 7.0
    assert result.seven_day_window_minutes == 10080.0


def test_merge_rate_limits_keeps_old_session_with_new_weekly_slot() -> None:
    old = codex_loader.CodexRateLimits(
        five_hour_pct=20.0,
        five_hour_resets_at=9_999_999_998.0,
        seven_day_pct=6.0,
        seven_day_resets_at=9_999_999_999.0,
        five_hour_window_minutes=300.0,
        seven_day_window_minutes=10080.0,
        model="old",
        updated_at="2026-07-13T00:00:00+00:00",
    )
    new = codex_loader.CodexRateLimits(
        five_hour_pct=None,
        five_hour_resets_at=None,
        seven_day_pct=7.0,
        seven_day_resets_at=9_999_999_999.0,
        five_hour_window_minutes=None,
        seven_day_window_minutes=10080.0,
        model="new",
        updated_at="2026-07-13T00:05:00+00:00",
        limit_id="codex",
    )

    result = codex_loader._merge_rate_limits(old, new)

    assert result is not None
    assert result.five_hour_pct == 20.0
    assert result.seven_day_pct == 7.0
    assert result.model == "new"
    assert result.limit_id == "codex"


def test_merge_rate_limits_uses_credits_from_newer_source() -> None:
    old = codex_loader.CodexRateLimits(
        five_hour_pct=20.0,
        five_hour_resets_at=9_999_999_999.0,
        seven_day_pct=None,
        seven_day_resets_at=None,
        updated_at="2026-07-13T00:00:00+00:00",
        has_credits=False,
        credit_balance="0",
    )
    new = codex_loader.CodexRateLimits(
        five_hour_pct=21.0,
        five_hour_resets_at=9_999_999_999.0,
        seven_day_pct=None,
        seven_day_resets_at=None,
        updated_at="2026-07-13T00:05:00+00:00",
        has_credits=True,
        credit_balance="99",
        credits_unlimited=True,
    )

    result = codex_loader._merge_rate_limits(old, new)

    assert result is not None
    assert result.has_credits is True
    assert result.credit_balance == "99"
    assert result.credits_unlimited is True


def test_load_rate_limits_resets_expired_primary_window_to_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {"session-1": "gpt-test"})
    now = datetime.now(UTC)
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        now.isoformat(),
        {
            "primary": {"used_percent": 42.0, "resets_at": now.timestamp() - 60},
            "secondary": {"used_percent": 70.0, "resets_at": now.timestamp() + 120},
        },
        now.timestamp(),
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 0.0
    assert result.five_hour_resets_at is None
    assert result.seven_day_pct == 70.0


def test_load_rate_limits_prefers_sqlite_websocket_rate_limits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    logs_db = tmp_path / "logs.sqlite"
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    stale_limits = _rate_limits()
    stale_limits["primary"]["used_percent"] = 9
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        now.isoformat(),
        stale_limits,
        now.timestamp(),
    )
    body = (
        "session_loop{thread_id=session-sqlite}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"codex.rate_limits","plan_type":"plus",'
        '"rate_limits":{"allowed":true,"limit_reached":false,'
        '"primary":{"used_percent":40,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":{"used_percent":6,"window_minutes":10080,"reset_at":9999999998}},'
        '"code_review_rate_limits":null}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result == codex_loader.CodexRateLimits(
        five_hour_pct=40.0,
        five_hour_resets_at=9999999999.0,
        seven_day_pct=6.0,
        seven_day_resets_at=9999999998.0,
        five_hour_window_minutes=300.0,
        seven_day_window_minutes=10080.0,
        model="gpt-5.5",
        updated_at=now.isoformat(),
    )


def test_load_rate_limits_uses_newer_jsonl_when_sqlite_is_stale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    logs_db = tmp_path / "logs.sqlite"
    old = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    new = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    new_limits = _rate_limits()
    new_limits["primary"]["used_percent"] = 25
    new_limits["secondary"]["used_percent"] = 70
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        new.isoformat(),
        new_limits,
        new.timestamp(),
    )
    body = (
        "session_loop{thread_id=session-sqlite}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"codex.rate_limits","plan_type":"plus",'
        '"rate_limits":{"allowed":true,"limit_reached":false,'
        '"primary":{"used_percent":40,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":{"used_percent":6,"window_minutes":10080,"reset_at":9999999998}},'
        '"code_review_rate_limits":null}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(old.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result == codex_loader.CodexRateLimits(
        five_hour_pct=25.0,
        five_hour_resets_at=9_999_999_999.0,
        seven_day_pct=70.0,
        seven_day_resets_at=9_999_999_999.0,
        model="unknown",
        updated_at=new.isoformat(),
    )


def test_load_rate_limits_keeps_active_sqlite_limit_over_newer_jsonl_snapshot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    logs_db = tmp_path / "logs.sqlite"
    old = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    new = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    reset_at = 9_999_999_999
    stale_limits = _rate_limits()
    stale_limits["primary"]["used_percent"] = 80
    stale_limits["primary"]["resets_at"] = reset_at
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        new.isoformat(),
        stale_limits,
        new.timestamp(),
    )
    body = (
        "session_loop{thread_id=session-error}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"error","error":{"type":"usage_limit_reached"},'
        '"headers":{"X-Codex-Primary-Used-Percent":"100",'
        '"X-Codex-Secondary-Used-Percent":"16",'
        f'"X-Codex-Primary-Reset-At":"{reset_at}",'
        '"X-Codex-Secondary-Reset-At":"9999999998"}}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(old.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 100.0
    assert result.five_hour_resets_at == float(reset_at)
    assert result.seven_day_pct == 60.0
    assert result.seven_day_resets_at == 9_999_999_999.0
    assert result.updated_at == new.isoformat()


def test_load_rate_limits_uses_newer_jsonl_after_sqlite_limit_reset_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    logs_db = tmp_path / "logs.sqlite"
    old = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    new = datetime(2026, 1, 1, 12, 5, tzinfo=UTC)
    old_reset_at = 9_999_999_000
    new_reset_at = 9_999_999_999
    new_limits = _rate_limits()
    new_limits["primary"]["used_percent"] = 1
    new_limits["primary"]["resets_at"] = new_reset_at
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl",
        new.isoformat(),
        new_limits,
        new.timestamp(),
    )
    body = (
        "session_loop{thread_id=session-error}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"error","error":{"type":"usage_limit_reached"},'
        '"headers":{"X-Codex-Primary-Used-Percent":"100",'
        '"X-Codex-Secondary-Used-Percent":"16",'
        f'"X-Codex-Primary-Reset-At":"{old_reset_at}",'
        '"X-Codex-Secondary-Reset-At":"9999999998"}}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(old.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 1.0
    assert result.five_hour_resets_at == float(new_reset_at)
    assert result.updated_at == new.isoformat()


def test_load_rate_limits_ignores_websocket_command_echoes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs.sqlite"
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    noisy_rows = [
        (
            index,
            int(now.timestamp()) + index,
            'websocket event: {"type":"response.function_call_arguments.done",'
            '"arguments":"sqlite query for \\"type\\":\\"codex.rate_limits\\""}',
        )
        for index in range(2, 82)
    ]
    body = (
        "session_loop{thread_id=session-sqlite}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"codex.rate_limits","plan_type":"plus",'
        '"rate_limits":{"allowed":true,"limit_reached":false,'
        '"primary":{"used_percent":40,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":{"used_percent":6,"window_minutes":10080,"reset_at":9999999998}},'
        '"code_review_rate_limits":null}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body), *noisy_rows],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing-sessions")
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 40.0
    assert result.seven_day_pct == 6.0


def test_load_rate_limits_skips_unescaped_quota_echoes_filling_query_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Regression for #23. Unescaped `"type":"codex.rate_limits"` echoes that are
    # NOT at the event head (e.g. inside a delta payload) matched the old loose
    # query. Being newer than the real row, 80 of them filled the entire
    # `ORDER BY ts DESC LIMIT 50` window and pushed the genuine rate-limits row
    # out of range, so Codex usage silently showed nothing. The tightened query
    # only matches `websocket event: {"type":"codex.rate_limits"` at the head and
    # ignores these echoes. Unlike the escaped variant above, this body actually
    # satisfies the old query, so it fails on the pre-fix loader and passes after.
    logs_db = tmp_path / "logs.sqlite"
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    noisy_rows = [
        (
            index,
            int(now.timestamp()) + index,
            'websocket event: {"type":"response.output_text.delta",'
            '"delta":"type":"codex.rate_limits"}',
        )
        for index in range(2, 82)
    ]
    body = (
        "session_loop{thread_id=session-sqlite}:turn{model=gpt-5.5}: "
        'websocket event: {"type":"codex.rate_limits","plan_type":"plus",'
        '"rate_limits":{"allowed":true,"limit_reached":false,'
        '"primary":{"used_percent":40,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":{"used_percent":6,"window_minutes":10080,"reset_at":9999999998}},'
        '"code_review_rate_limits":null}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body), *noisy_rows],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing-sessions")
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 40.0
    assert result.seven_day_pct == 6.0


def test_load_rate_limits_reads_sqlite_usage_limit_error_headers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs.sqlite"
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    body = (
        "session_loop{thread_id=session-error}:turn{model=gpt-5.4}: "
        'websocket event: {"type":"error","error":{"type":"usage_limit_reached"},'
        '"headers":{"X-Codex-Primary-Used-Percent":"100",'
        '"X-Codex-Secondary-Used-Percent":"47",'
        '"X-Codex-Primary-Reset-At":"9999999999",'
        '"X-Codex-Secondary-Reset-At":"9999999998"}}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "missing-sessions")
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits()

    assert result == codex_loader.CodexRateLimits(
        five_hour_pct=100.0,
        five_hour_resets_at=9999999999.0,
        seven_day_pct=47.0,
        seven_day_resets_at=9999999998.0,
        model="gpt-5.4",
        updated_at=now.isoformat(),
    )


def test_load_rate_limits_clears_expired_primary_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    rate_limits = {
        "primary": {"used_percent": 25.0, "resets_at": 1},
        "secondary": {"used_percent": 70.0, "resets_at": now.timestamp() + 120},
    }
    _write_rate_limit_session(
        sessions_dir / "rate.jsonl", now.isoformat(), rate_limits, now.timestamp()
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 0.0
    assert result.five_hour_resets_at is None
    assert result.seven_day_pct == 70.0
    assert result.seven_day_resets_at == now.timestamp() + 120


def test_load_rate_limits_skips_null_recent_sessions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:  # noqa: E501
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    valid_limits = _rate_limits()
    valid_limits["primary"].update({"limit_id": "primary-window", "plan_type": "pro"})
    valid_limits["secondary"].update({"limit_name": "weekly", "rate_limit_reached_type": None})
    for index in range(6):
        _write_rate_limit_session(
            sessions_dir / f"session-{index}.jsonl",
            "2026-05-27T16:39:00+00:00",
            valid_limits if index == 0 else None,
            100 + index,
        )  # noqa: E501

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 30.0


def test_load_rate_limits_returns_none_when_all_30_are_null(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:  # noqa: E501
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    for index in range(codex_loader._RECENT_JSONL_SCAN_LIMIT):
        _write_rate_limit_session(
            sessions_dir / f"session-{index}.jsonl", "2026-05-27T16:45:00+00:00", None, 100 + index
        )  # noqa: E501

    assert codex_loader.load_rate_limits() is None


def test_load_rate_limits_picks_most_recent_valid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:  # noqa: E501
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    old_ts = "2026-05-27T16:39:00+00:00"
    new_ts = "2026-05-27T16:45:00+00:00"
    limits = _rate_limits()
    _write_rate_limit_session(sessions_dir / "old.jsonl", old_ts, limits, 100)
    _write_rate_limit_session(sessions_dir / "new.jsonl", new_ts, limits, 200)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.updated_at == new_ts


def test_load_rate_limits_prefers_general_limit_over_first_model_specific_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    general = {
        "limit_id": "codex",
        "primary": {"used_percent": 72, "resets_at": 9_999_999_999},
        "secondary": None,
    }
    model_specific = {
        "limit_id": "codex_bengalfox",
        "primary": {"used_percent": 3, "resets_at": 9_999_999_999},
        "secondary": None,
    }
    _write_rate_limit_session(
        sessions_dir / "general.jsonl", "2026-08-12T02:24:00+00:00", general, 100
    )
    _write_rate_limit_session(
        sessions_dir / "model.jsonl", "2026-08-12T02:39:00+00:00", model_specific, 200
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.limit_id == "codex"
    assert result.five_hour_pct == 72.0


def test_load_rate_limits_falls_back_to_first_model_specific_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    first = {
        "limit_id": "codex_bengalfox",
        "primary": {"used_percent": 3, "resets_at": 9_999_999_999},
        "secondary": None,
    }
    second = {
        "limit_id": "codex_spark",
        "primary": {"used_percent": 44, "resets_at": 9_999_999_999},
        "secondary": None,
    }
    _write_rate_limit_session(sessions_dir / "first.jsonl", "2026-08-12T02:39:00+00:00", first, 200)
    _write_rate_limit_session(
        sessions_dir / "second.jsonl", "2026-08-12T02:24:00+00:00", second, 100
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.limit_id == "codex_bengalfox"
    assert result.five_hour_pct == 3.0


def test_load_rate_limits_prefers_general_limit_within_same_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    path = sessions_dir / "mixed.jsonl"
    general = {
        "limit_id": "codex",
        "primary": {"used_percent": 72, "resets_at": 9_999_999_999},
    }
    model_specific = {
        "limit_id": "codex_bengalfox",
        "primary": {"used_percent": 3, "resets_at": 9_999_999_999},
    }
    _write_rate_limit_session(path, "2026-08-12T02:24:00+00:00", general, 200)
    with path.open("a", encoding="utf-8") as file:
        file.write(
            "\n"
            + json.dumps(
                {
                    "type": "event_msg",
                    "timestamp": "2026-08-12T02:39:00+00:00",
                    "payload": {"type": "token_count", "rate_limits": model_specific},
                }
            )
        )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.limit_id == "codex"
    assert result.five_hour_pct == 72.0


def test_recent_jsonl_files_sorts_visible_sessions_by_mtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    specs: list[tuple[str, int, float]] = [
        ("2026/02/01", 10, 3000),
        ("2026/01/31", 25, 2000),
        ("2025/12/31", 10, 1000),
    ]
    for date_dir, count, base_mtime in specs:
        for index in range(count):
            _write_rate_limit_session(
                sessions_dir / date_dir / f"session-{index:02}.jsonl",
                "2026-05-27T16:45:00+00:00",
                None,
                base_mtime + index,
            )

    expected = [
        path
        for _, path in sorted(
            ((path.stat().st_mtime, path) for path in sessions_dir.rglob("*.jsonl")),
            key=lambda item: item[0],
            reverse=True,
        )[: codex_loader._RECENT_JSONL_SCAN_LIMIT]
    ]

    assert codex_loader._recent_jsonl_files() == expected


def test_load_rate_limits_uses_candidates_without_rglob(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    candidate = sessions_dir / "candidate.jsonl"
    timestamp = datetime.now(UTC).isoformat()
    _write_rate_limit_session(candidate, timestamp, _rate_limits(), 123.0)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_sqlite_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    rglob_calls = 0
    stat_calls = 0

    def count_rglob(_self: Path, _pattern: str) -> tuple[Path, ...]:
        nonlocal rglob_calls
        rglob_calls += 1
        return ()

    def count_stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        nonlocal stat_calls
        stat_calls += 1
        return original_stat(self, follow_symlinks=follow_symlinks)

    original_stat = Path.stat
    monkeypatch.setattr(Path, "rglob", count_rglob)
    monkeypatch.setattr(Path, "stat", count_stat)

    result = codex_loader.load_rate_limits(jsonl_candidates=((candidate, 123.0),))

    assert result is not None
    assert result.five_hour_pct == 30.0
    assert rglob_calls == 0
    assert stat_calls == 0


def test_recent_jsonl_files_keeps_newest_file_even_if_older_date_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    for index in range(codex_loader._RECENT_JSONL_SCAN_LIMIT + 5):
        _write_rate_limit_session(
            sessions_dir / "2026" / "06" / "12" / f"session-{index:02}.jsonl",
            "2026-06-12T15:38:27+00:00",
            None,
            1_000 + index,
        )
    important = sessions_dir / "2026" / "05" / "25" / "important.jsonl"
    _write_rate_limit_session(
        important,
        "2026-06-13T03:39:36+00:00",
        _rate_limits(),
        9_999,
    )

    assert important in codex_loader._recent_jsonl_files()


def test_recent_jsonl_files_ignores_dotfiles(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    for index in range(35):
        _write_rate_limit_session(
            sessions_dir / "2026" / "02" / "01" / f"session-{index:02}.jsonl",
            "2026-05-27T16:45:00+00:00",
            None,
            1000 + index,
        )
    (sessions_dir / ".DS_Store").write_text("", encoding="utf-8")
    (sessions_dir / "2026" / ".localized").write_text("", encoding="utf-8")
    (sessions_dir / "2026" / "02" / ".DS_Store").write_text("", encoding="utf-8")
    (sessions_dir / "2026" / "02" / "01" / ".DS_Store").write_text("", encoding="utf-8")
    fallback_only = sessions_dir / ".fallback-only.jsonl"
    _write_rate_limit_session(
        fallback_only,
        "2026-05-27T16:46:00+00:00",
        None,
        9999,
    )

    expected = [
        path
        for _, path in sorted(
            (
                (path.stat().st_mtime, path)
                for path in (sessions_dir / "2026" / "02" / "01").glob("*.jsonl")
            ),
            key=lambda item: item[0],
            reverse=True,
        )[: codex_loader._RECENT_JSONL_SCAN_LIMIT]
    ]

    assert codex_loader._recent_jsonl_files() == expected


def test_recent_jsonl_files_includes_non_date_directories(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    _write_rate_limit_session(
        sessions_dir / "2026" / "02" / "01" / "standard.jsonl",
        "2026-05-27T16:45:00+00:00",
        None,
        100,
    )
    unexpected = sessions_dir / "latest" / "unexpected.jsonl"
    _write_rate_limit_session(
        unexpected,
        "2026-05-27T16:46:00+00:00",
        None,
        200,
    )

    assert codex_loader._recent_jsonl_files()[0] == unexpected


def test_recent_jsonl_files_returns_empty_for_empty_sessions_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    sessions_dir.mkdir()
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)

    assert codex_loader._recent_jsonl_files() == []


def test_load_entries_accepts_numeric_string_usage_fields(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    timestamp = datetime.now(UTC).isoformat()
    _write_session(
        sessions_dir / "string-usage.jsonl",
        session_id="string-usage",
        timestamp=timestamp,
        usage={
            "input_tokens": "10",
            "cached_input_tokens": "2",
            "output_tokens": "3",
            "reasoning_output_tokens": "4",
        },
    )

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].input_tokens == 8
    assert entries[0].output_tokens == 3
    assert entries[0].cache_read_tokens == 2


def test_load_entries_uses_turn_context_model_when_state_db_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    timestamp = datetime.now(UTC).isoformat()
    _write_session_with_turn_context_model(
        sessions_dir / "turn-context.jsonl",
        session_id="turn-context",
        timestamp=timestamp,
        model="gpt-5.4-mini",
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
    )

    entries = codex_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].model == "gpt-5.4-mini"


def test_load_entries_cache_keeps_turn_context_model_when_state_db_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    timestamp = datetime.now(UTC).isoformat()
    _write_session_with_turn_context_model(
        sessions_dir / "turn-context.jsonl",
        session_id="turn-context",
        timestamp=timestamp,
        model="gpt-5.4-mini",
        usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
    )

    assert codex_loader.load_entries()[0].model == "gpt-5.4-mini"
    assert codex_loader.load_entries()[0].model == "gpt-5.4-mini"


def _write_mid_turn_switch(path: Path, timestamp: str, *, complete: bool) -> None:
    lines: list[dict[str, Any]] = [
        {"type": "session_meta", "payload": {"id": "switch", "timestamp": timestamp}},
        {"type": "turn_context", "payload": {"model": "gpt-a"}},
        {"type": "token_usage_record", "payload": {"model": "gpt-a"}},
        {
            "type": "event_msg",
            "timestamp": timestamp,
            "payload": {
                "type": "token_count",
                "info": {"total_token_usage": {"input_tokens": 10, "output_tokens": 1}},
            },
        },
        {"type": "token_usage_record", "payload": {"model": "gpt-b"}},
    ]
    if complete:
        lines.append(
            {
                "type": "event_msg",
                "timestamp": timestamp,
                "payload": {
                    "type": "token_count",
                    "info": {"total_token_usage": {"input_tokens": 30, "output_tokens": 4}},
                },
            }
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")


def test_load_entries_charges_each_response_to_its_record_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    _write_mid_turn_switch(
        sessions_dir / "switch.jsonl", datetime.now(UTC).isoformat(), complete=True
    )

    entries = codex_loader.load_entries()

    assert [(entry.model, entry.input_tokens) for entry in entries] == [
        ("gpt-a", 10),
        ("gpt-b", 20),
    ]


def test_load_entries_keeps_record_model_across_an_append(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    path = sessions_dir / "switch.jsonl"
    timestamp = datetime.now(UTC).isoformat()
    _write_mid_turn_switch(path, timestamp, complete=False)
    assert [entry.model for entry in codex_loader.load_entries()] == ["gpt-a"]

    _write_mid_turn_switch(path, timestamp, complete=True)
    later = path.stat().st_mtime + 5
    os.utime(path, (later, later))

    assert [entry.model for entry in codex_loader.load_entries()] == ["gpt-a", "gpt-b"]


def test_load_rate_limits_accepts_numeric_string_fields(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    _write_rate_limit_session(
        sessions_dir / "string-rate.jsonl",
        now.isoformat(),
        {
            "primary": {"used_percent": "25", "resets_at": str(now.timestamp() + 60)},
            "secondary": {"used_percent": "70.0", "resets_at": str(now.timestamp() + 120)},
        },
        now.timestamp(),
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 25.0
    assert result.seven_day_pct == 70.0


def test_load_rate_limits_uses_turn_context_model_when_state_db_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    _write_session_with_turn_context_model(
        sessions_dir / "turn-context-rate.jsonl",
        session_id="turn-context-rate",
        timestamp=now.isoformat(),
        model="gpt-5.4-mini",
        usage={"input_tokens": 1},
        rate_limits={
            "primary": {"used_percent": 25, "resets_at": now.timestamp() + 60},
            "secondary": {"used_percent": 70, "resets_at": now.timestamp() + 120},
        },
        mtime=now.timestamp(),
    )

    result = codex_loader.load_rate_limits()

    assert result == codex_loader.CodexRateLimits(
        five_hour_pct=25.0,
        five_hour_resets_at=now.timestamp() + 60,
        seven_day_pct=70.0,
        seven_day_resets_at=now.timestamp() + 120,
        model="gpt-5.4-mini",
        updated_at=now.isoformat(),
    )


def test_session_model_survives_a_thread_row_without_a_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    state_db = tmp_path / "state_5.sqlite"
    with sqlite3.connect(state_db) as conn:
        conn.execute("CREATE TABLE threads (id TEXT, model TEXT, cwd TEXT)")
        conn.execute("INSERT INTO threads VALUES ('no-model', NULL, '/tmp/demo')")
    conn.close()
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "STATE_DB", state_db)
    now = datetime.now(UTC)
    _write_session_with_turn_context_model(
        sessions_dir / "no-model.jsonl",
        session_id="no-model",
        timestamp=now.isoformat(),
        model="gpt-5.4-mini",
        usage={"input_tokens": 1},
        rate_limits={"primary": {"used_percent": 25, "resets_at": now.timestamp() + 60}},
        mtime=now.timestamp(),
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.model == "gpt-5.4-mini"


def test_rate_limits_survive_a_half_written_last_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    path = sessions_dir / "live.jsonl"
    _write_session_with_turn_context_model(
        path,
        session_id="live",
        timestamp=now.isoformat(),
        model="gpt-5.4-mini",
        usage={"input_tokens": 1},
        rate_limits={"primary": {"used_percent": 25, "resets_at": now.timestamp() + 60}},
        mtime=now.timestamp(),
    )
    with path.open("ab") as file:
        file.write(b'\n{"type":"event_msg","payload":{"text":"' + "額".encode()[:2])

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 25.0


def _write_rejected_session(path: Path, rejected_ts: str, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        {
            "timestamp": rejected_ts,
            "type": "session_meta",
            "payload": {"id": path.stem},
        },
        {
            "timestamp": rejected_ts,
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "rate_limits": {"limit_id": "codex", "primary": None, "secondary": None},
            },
        },
        {
            "timestamp": rejected_ts,
            "type": "event_msg",
            "payload": {
                "type": "task_complete",
                "error": {
                    "message": "You've hit your usage limit. Try again at 3:10 AM.",
                    "codex_error_info": "usage_limit_exceeded",
                },
            },
        },
    ]
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
    os.utime(path, (mtime, mtime))


def test_load_rate_limits_sets_only_seven_day_to_100_when_only_seven_day_resets_after_rejection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    valid_ts = (now - timedelta(hours=2)).isoformat()
    rejected_ts = (now - timedelta(minutes=10)).isoformat()

    _write_rate_limit_session(
        sessions_dir / "valid.jsonl",
        valid_ts,
        {
            "limit_id": "codex",
            "primary": {"used_percent": 40.0, "resets_at": now.timestamp() - 1800},
            "secondary": {"used_percent": 99.0, "resets_at": now.timestamp() + 86400},
        },
        now.timestamp() - 7200,
    )
    _write_rejected_session(sessions_dir / "rejected.jsonl", rejected_ts, now.timestamp())

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 0.0
    assert result.seven_day_pct == 100.0
    assert result.updated_at == rejected_ts
    assert result.limit_reached_at == rejected_ts


@pytest.mark.parametrize(
    ("five_pct", "seven_pct", "expected_five", "expected_seven"),
    [
        (40.0, 99.0, 40.0, 100.0),
        (85.0, 30.0, 100.0, 30.0),
        (50.0, 50.0, 50.0, 100.0),
    ],
)
def test_load_rate_limits_sets_higher_pct_window_to_100_when_both_resets_after_rejection(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    five_pct: float,
    seven_pct: float,
    expected_five: float,
    expected_seven: float,
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    valid_ts = (now - timedelta(hours=2)).isoformat()
    rejected_ts = (now - timedelta(minutes=10)).isoformat()

    _write_rate_limit_session(
        sessions_dir / "valid.jsonl",
        valid_ts,
        {
            "limit_id": "codex",
            "primary": {"used_percent": five_pct, "resets_at": now.timestamp() + 3600},
            "secondary": {"used_percent": seven_pct, "resets_at": now.timestamp() + 86400},
        },
        now.timestamp() - 7200,
    )
    _write_rejected_session(sessions_dir / "rejected.jsonl", rejected_ts, now.timestamp())

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == expected_five
    assert result.seven_day_pct == expected_seven
    assert result.updated_at == rejected_ts
    assert result.limit_reached_at == rejected_ts


def test_load_rate_limits_ignores_older_usage_limit_exceeded_rejection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    older_rejection_ts = (now - timedelta(hours=3)).isoformat()
    valid_ts = (now - timedelta(minutes=5)).isoformat()

    session_path = sessions_dir / "recovered.jsonl"
    session_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        {
            "timestamp": older_rejection_ts,
            "type": "session_meta",
            "payload": {"id": "recovered-session"},
        },
        {
            "timestamp": older_rejection_ts,
            "type": "event_msg",
            "payload": {
                "type": "task_complete",
                "error": {
                    "message": "You've hit your usage limit.",
                    "codex_error_info": "usage_limit_exceeded",
                },
            },
        },
        {
            "timestamp": valid_ts,
            "type": "event_msg",
            "payload": {
                "type": "token_count",
                "rate_limits": {
                    "limit_id": "codex",
                    "primary": {"used_percent": 15.0, "resets_at": now.timestamp() + 3600},
                    "secondary": {"used_percent": 20.0, "resets_at": now.timestamp() + 86400},
                },
            },
        },
    ]
    session_path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
    os.utime(session_path, (now.timestamp(), now.timestamp()))

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.limit_reached_at == ""
    assert result.five_hour_pct == 15.0
    assert result.seven_day_pct == 20.0
    assert result.updated_at == valid_ts


def test_load_rate_limits_keeps_pct_and_updated_at_when_both_resets_before_rejection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    valid_ts = (now - timedelta(hours=3)).isoformat()
    rejected_ts = (now - timedelta(minutes=10)).isoformat()

    _write_rate_limit_session(
        sessions_dir / "valid.jsonl",
        valid_ts,
        {
            "limit_id": "codex",
            "primary": {"used_percent": 40.0, "resets_at": now.timestamp() - 3600},
            "secondary": {"used_percent": 90.0, "resets_at": now.timestamp() - 1800},
        },
        now.timestamp() - 10800,
    )
    _write_rejected_session(sessions_dir / "rejected.jsonl", rejected_ts, now.timestamp())

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 0.0
    assert result.seven_day_pct == 0.0
    assert result.updated_at == valid_ts
    assert result.limit_reached_at == rejected_ts


def test_with_limit_reached_at_candidate_selection_edge_cases() -> None:
    now = datetime.now(UTC)
    valid_ts = (now - timedelta(hours=2)).isoformat()
    rejection_dt = now - timedelta(minutes=10)
    rejection_ts = rejection_dt.timestamp()
    rejection_str = rejection_dt.isoformat()

    only_seven = codex_loader._with_limit_reached_at(
        codex_loader.CodexRateLimits(
            limit_id="codex",
            five_hour_pct=40.0,
            five_hour_resets_at=rejection_ts - 60,
            seven_day_pct=99.0,
            seven_day_resets_at=rejection_ts + 3600,
            updated_at=valid_ts,
        ),
        {"codex": (rejection_dt, rejection_str)},
    )
    assert only_seven is not None
    assert only_seven.five_hour_pct == 40.0
    assert only_seven.seven_day_pct == 100.0
    assert only_seven.updated_at == rejection_str
    assert only_seven.limit_reached_at == rejection_str

    only_five = codex_loader._with_limit_reached_at(
        codex_loader.CodexRateLimits(
            limit_id="codex",
            five_hour_pct=40.0,
            five_hour_resets_at=rejection_ts + 3600,
            seven_day_pct=99.0,
            seven_day_resets_at=rejection_ts - 60,
            updated_at=valid_ts,
        ),
        {"codex": (rejection_dt, rejection_str)},
    )
    assert only_five is not None
    assert only_five.five_hour_pct == 100.0
    assert only_five.seven_day_pct == 99.0
    assert only_five.updated_at == rejection_str
    assert only_five.limit_reached_at == rejection_str

    neither = codex_loader._with_limit_reached_at(
        codex_loader.CodexRateLimits(
            limit_id="codex",
            five_hour_pct=40.0,
            five_hour_resets_at=rejection_ts - 120,
            seven_day_pct=60.0,
            seven_day_resets_at=rejection_ts - 60,
            updated_at=valid_ts,
        ),
        {"codex": (rejection_dt, rejection_str)},
    )
    assert neither is not None
    assert neither.five_hour_pct == 40.0
    assert neither.seven_day_pct == 60.0
    assert neither.updated_at == valid_ts
    assert neither.limit_reached_at == rejection_str


def _freeze_codex_time(monkeypatch: pytest.MonkeyPatch, current: datetime) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp(current.timestamp(), tz)

    monkeypatch.setattr(codex_loader, "datetime", Clock)


@pytest.mark.parametrize(
    ("five_pct", "seven_pct", "before_five", "before_seven", "after_seven"),
    [
        (99.0, 20.0, 100.0, 20.0, 20.0),
        (20.0, 99.0, 20.0, 100.0, 100.0),
        (50.0, 50.0, 50.0, 100.0, 100.0),
    ],
)
@pytest.mark.parametrize("swapped", [False, True])
def test_load_rate_limits_selects_refused_window_before_clearing_expired_windows(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    five_pct: float,
    seven_pct: float,
    before_five: float,
    before_seven: float,
    after_seven: float,
    swapped: bool,
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    rejected = snapshot + timedelta(minutes=1)
    five_reset = snapshot + timedelta(minutes=3)
    seven_reset = snapshot + timedelta(days=3)
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    primary = {"used_percent": five_pct, "resets_at": five_reset.timestamp(), "window_minutes": 300}
    secondary = {
        "used_percent": seven_pct,
        "resets_at": seven_reset.timestamp(),
        "window_minutes": 10080,
    }
    _write_rate_limit_session(
        sessions / "snapshot.jsonl",
        snapshot.isoformat(),
        {
            "limit_id": "codex",
            "primary": secondary if swapped else primary,
            "secondary": primary if swapped else secondary,
        },
        snapshot.timestamp(),
    )
    _write_rejected_session(sessions / "refused.jsonl", rejected.isoformat(), rejected.timestamp())

    _freeze_codex_time(monkeypatch, snapshot + timedelta(minutes=2))
    before = codex_loader.load_rate_limits()
    assert before is not None
    assert (before.five_hour_pct, before.seven_day_pct) == (before_five, before_seven)
    assert before.updated_at == rejected.isoformat()
    assert before.limit_reached_at == rejected.isoformat()

    _freeze_codex_time(monkeypatch, five_reset + timedelta(seconds=1))
    after = codex_loader.load_rate_limits()
    assert after is not None
    assert (after.five_hour_pct, after.seven_day_pct) == (0.0, after_seven)
    assert after.five_hour_resets_at is None
    assert after.seven_day_resets_at == seven_reset.timestamp()
    expected_updated = snapshot if five_pct > seven_pct else rejected
    assert after.updated_at == expected_updated.isoformat()
    assert after.limit_reached_at == rejected.isoformat()


@pytest.mark.parametrize("merge_jsonl", [False, True])
def test_load_rate_limits_keeps_sqlite_refused_window_after_reset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, merge_jsonl: bool
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    rejected = snapshot + timedelta(minutes=1)
    five_reset = snapshot + timedelta(minutes=3)
    seven_reset = snapshot + timedelta(days=3)
    sessions = tmp_path / "sessions"
    logs_db = tmp_path / "logs.sqlite"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    body = "websocket event: " + json.dumps(
        {
            "type": "codex.rate_limits",
            "rate_limits": {
                "limit_id": "codex",
                "primary": {
                    "used_percent": 99,
                    "reset_at": five_reset.timestamp(),
                    "window_minutes": 300,
                },
                "secondary": {
                    "used_percent": 20,
                    "reset_at": seven_reset.timestamp(),
                    "window_minutes": 10080,
                },
            },
        },
        separators=(",", ":"),
    )
    _create_logs_db(
        logs_db,
        [(1, int(snapshot.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    if merge_jsonl:
        older = snapshot - timedelta(minutes=1)
        _write_rate_limit_session(
            sessions / "weekly.jsonl",
            older.isoformat(),
            {
                "limit_id": "codex",
                "secondary": None,
                "primary": {
                    "used_percent": 20,
                    "resets_at": seven_reset.timestamp(),
                    "window_minutes": 10080,
                },
            },
            older.timestamp(),
        )
    _write_rejected_session(sessions / "refused.jsonl", rejected.isoformat(), rejected.timestamp())
    merge = Mock(wraps=codex_loader._merge_rate_limits)
    monkeypatch.setattr(codex_loader, "_merge_rate_limits", merge)

    _freeze_codex_time(monkeypatch, snapshot + timedelta(minutes=2))
    before = codex_loader.load_rate_limits()
    assert before is not None
    assert (before.five_hour_pct, before.seven_day_pct) == (100.0, 20.0)
    assert before.updated_at == rejected.isoformat()

    _freeze_codex_time(monkeypatch, five_reset + timedelta(seconds=1))
    after = codex_loader.load_rate_limits()
    assert after is not None
    assert after.five_hour_pct is None
    assert after.five_hour_resets_at is None
    assert after.seven_day_pct == 20.0
    assert after.seven_day_resets_at == seven_reset.timestamp()
    assert after.updated_at == snapshot.isoformat()
    assert after.limit_reached_at == rejected.isoformat()
    assert merge.call_count == (2 if merge_jsonl else 0)


def test_load_rate_limits_finds_rejection_behind_newer_session_mtime(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    rejected = snapshot + timedelta(minutes=1)
    current = snapshot + timedelta(minutes=2)
    _freeze_codex_time(monkeypatch, current)
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    path = sessions / "snapshot.jsonl"
    _write_rate_limit_session(
        path,
        snapshot.isoformat(),
        {
            "limit_id": "codex",
            "primary": {"used_percent": 99, "resets_at": current.timestamp() + 60},
            "secondary": {"used_percent": 20, "resets_at": current.timestamp() + 86400},
        },
        snapshot.timestamp(),
    )
    with path.open("a", encoding="utf-8") as file:
        file.write(
            "\n"
            + json.dumps(
                {
                    "timestamp": current.isoformat(),
                    "type": "event_msg",
                    "payload": {"type": "task_started"},
                }
            )
            + "\n"
        )
    os.utime(path, (current.timestamp(), current.timestamp()))
    refused = sessions / "refused.jsonl"
    _write_rejected_session(refused, rejected.isoformat(), rejected.timestamp())
    # An older snapshot must not replace the selected codex snapshot.
    _write_rate_limit_session(
        sessions / "other.jsonl",
        (snapshot - timedelta(seconds=1)).isoformat(),
        {
            "limit_id": "codex",
            "primary": {"used_percent": 5, "resets_at": current.timestamp() + 60},
        },
        snapshot.timestamp(),
    )
    extract = Mock(wraps=codex_loader._extract_rate_limits_and_rejection)
    monkeypatch.setattr(codex_loader, "_extract_rate_limits_and_rejection", extract)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert (result.five_hour_pct, result.seven_day_pct) == (100.0, 20.0)
    assert result.updated_at == rejected.isoformat()
    assert result.limit_reached_at == rejected.isoformat()
    assert [call.args[0] for call in extract.call_args_list] == [
        path,
        refused,
        sessions / "other.jsonl",
    ]
    assert all(not call.kwargs for call in extract.call_args_list)


def test_load_rate_limits_stops_before_files_older_than_selected_snapshot(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    _freeze_codex_time(monkeypatch, snapshot + timedelta(minutes=2))
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    selected = sessions / "snapshot.jsonl"
    _write_rate_limit_session(
        selected,
        snapshot.isoformat(),
        {"limit_id": "codex", **_rate_limits()},
        snapshot.timestamp() + 120,
    )
    equal = sessions / "equal.jsonl"
    _write_rejected_session(equal, snapshot.isoformat(), snapshot.timestamp())
    for index in range(30):
        older = snapshot - timedelta(seconds=index + 1)
        _write_rejected_session(
            sessions / f"old-{index}.jsonl", older.isoformat(), older.timestamp()
        )
    extract = Mock(wraps=codex_loader._extract_rate_limits_and_rejection)
    monkeypatch.setattr(codex_loader, "_extract_rate_limits_and_rejection", extract)

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert (result.five_hour_pct, result.seven_day_pct) == (30.0, 60.0)
    assert result.updated_at == snapshot.isoformat()
    assert result.limit_reached_at == ""
    assert [call.args[0] for call in extract.call_args_list] == [selected, equal]


def test_load_rate_limits_stop_check_uses_candidate_mtimes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    rejected_at = snapshot + timedelta(minutes=1)
    _freeze_codex_time(monkeypatch, snapshot + timedelta(minutes=2))
    monkeypatch.setattr(codex_loader, "_load_sqlite_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    selected = sessions / "snapshot.jsonl"
    _write_rate_limit_session(
        selected, snapshot.isoformat(), {"limit_id": "codex", **_rate_limits()}, 0.0
    )
    rejected = sessions / "rejected.jsonl"
    _write_rejected_session(rejected, rejected_at.isoformat(), 0.0)

    result = codex_loader.load_rate_limits(
        jsonl_candidates=(
            (selected, snapshot.timestamp() + 120),
            (rejected, rejected_at.timestamp()),
        )
    )

    assert result is not None
    assert result.limit_reached_at == rejected_at.isoformat()


@pytest.mark.parametrize(
    ("limit_id", "has_windows"),
    [("codex_spark", True), ("codex_spark", False), ("premium", False), ("", False)],
)
def test_load_rate_limits_does_not_apply_dedicated_or_unknown_refusal_to_codex(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, limit_id: str, has_windows: bool
) -> None:
    now = datetime.now(UTC)
    snapshot = now - timedelta(minutes=2)
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    path = sessions / "mixed.jsonl"
    _write_rate_limit_session(
        path,
        snapshot.isoformat(),
        {
            "limit_id": "codex",
            "primary": {"used_percent": 10, "resets_at": now.timestamp() + 3600},
            "secondary": {"used_percent": 20, "resets_at": now.timestamp() + 86400},
        },
        now.timestamp(),
    )
    limited: dict[str, Any] = {"limit_id": limit_id, "primary": None, "secondary": None}
    if has_windows:
        limited["primary"] = {"used_percent": 100, "resets_at": now.timestamp() + 60}
    events = [
        {
            "timestamp": (now - timedelta(minutes=1)).isoformat(),
            "type": "event_msg",
            "payload": {"type": "token_count", "rate_limits": limited},
        },
        {
            "timestamp": now.isoformat(),
            "type": "event_msg",
            "payload": {"type": "token_count", "rate_limits": None},
        },
        {
            "timestamp": now.isoformat(),
            "type": "event_msg",
            "payload": {
                "type": "task_complete",
                "error": {"codex_error_info": "usage_limit_exceeded"},
            },
        },
    ]
    with path.open("a", encoding="utf-8") as file:
        file.write("\n" + "\n".join(json.dumps(event) for event in events) + "\n")

    for result in (codex_loader.load_rate_limits(), codex_loader._extract_rate_limits(path, {})):
        assert result is not None
        assert (result.limit_id, result.five_hour_pct, result.seven_day_pct) == ("codex", 10, 20)
        assert result.updated_at == snapshot.isoformat()
        assert result.limit_reached_at == ("" if limit_id else now.isoformat())


@pytest.mark.parametrize("split_sessions", [False, True])
def test_load_rate_limits_keeps_general_rejection_after_dedicated_rejection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, split_sessions: bool
) -> None:
    snapshot = datetime(2026, 11, 14, 0, 8, tzinfo=UTC)
    current = snapshot + timedelta(minutes=4)
    _freeze_codex_time(monkeypatch, current)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path)
    general = tmp_path / "general.jsonl"
    dedicated = tmp_path / "dedicated.jsonl" if split_sessions else general
    candidates = {}
    for path, limit_id, timestamp, used_percent in (
        (general, "codex", snapshot, 97),
        (dedicated, "codex_spark", snapshot + timedelta(minutes=2), 100),
    ):
        rejected_at = timestamp + timedelta(minutes=1)
        events = [
            {
                "timestamp": timestamp.isoformat(),
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "rate_limits": {
                        "limit_id": limit_id,
                        "primary": {"used_percent": used_percent, "resets_at": 9_999_999_999},
                        "secondary": {"used_percent": 60, "resets_at": 9_999_999_999},
                    },
                },
            },
            {
                "timestamp": rejected_at.isoformat(),
                "type": "event_msg",
                "payload": {
                    "type": "task_complete",
                    "error": {"codex_error_info": "usage_limit_exceeded"},
                },
            },
        ]
        with path.open("a", encoding="utf-8") as file:
            file.writelines(json.dumps(event) + "\n" for event in events)
        candidates[path] = rejected_at.timestamp()

    result = codex_loader.load_rate_limits(jsonl_candidates=candidates.items())

    assert result is not None
    assert result.limit_id == "codex"
    assert (result.five_hour_pct, result.seven_day_pct) == (100.0, 60.0)
    assert result.limit_reached_at == (snapshot + timedelta(minutes=1)).isoformat()


@pytest.mark.parametrize("general_refused", [False, True])
def test_load_rate_limits_keeps_general_quota_with_newer_spark_sqlite_reading(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, general_refused: bool
) -> None:
    now = datetime(2026, 11, 18, 12, tzinfo=UTC)
    observed_at = now - timedelta(minutes=2)
    refused_at = now - timedelta(minutes=1)
    _freeze_codex_time(monkeypatch, now)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path)
    session = tmp_path / "quota.jsonl"
    _write_rate_limit_session(
        session,
        observed_at.isoformat(),
        {
            "limit_id": "codex",
            "primary": {"used_percent": 97, "resets_at": now.timestamp() + 3600},
            "secondary": {"used_percent": 60, "resets_at": now.timestamp() + 86400},
        },
        now.timestamp(),
    )
    if general_refused:
        with session.open("a", encoding="utf-8") as file:
            file.write(
                "\n"
                + json.dumps(
                    {
                        "timestamp": refused_at.isoformat(),
                        "type": "event_msg",
                        "payload": {
                            "type": "task_complete",
                            "error": {"codex_error_info": "usage_limit_exceeded"},
                        },
                    }
                )
                + "\n"
            )
    logs_db = tmp_path / "logs.sqlite"
    body = (
        'websocket event: {"type":"codex.rate_limits","rate_limits":{"limit_id":"codex_spark",'
        '"primary":{"used_percent":10,"window_minutes":300,"reset_at":9999999999},'
        '"secondary":{"used_percent":20,"window_minutes":10080,"reset_at":9999999999}}}'
    )
    _create_logs_db(
        logs_db,
        [(1, int(now.timestamp()), body)],
        target="codex_api::endpoint::responses_websocket",
    )
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)

    result = codex_loader.load_rate_limits(jsonl_candidates=[(session, now.timestamp())])

    assert result is not None
    assert result.limit_id == "codex"
    assert (result.five_hour_pct, result.seven_day_pct) == (100 if general_refused else 97, 60)
    assert result.updated_at == (refused_at if general_refused else observed_at).isoformat()
    assert result.limit_reached_at == (refused_at.isoformat() if general_refused else "")


def test_load_rate_limits_uses_newer_snapshot_after_resumed_session_refusal(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    sessions = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    resumed = sessions / "sess_a.jsonl"
    for path, timestamp, five, seven in (
        (resumed, now - timedelta(hours=2), 20, 50),
        (sessions / "sess_b.jsonl", now - timedelta(minutes=5), 99, 55),
    ):
        _write_rate_limit_session(
            path,
            timestamp.isoformat(),
            {
                "limit_id": "codex",
                "primary": {"used_percent": five, "resets_at": now.timestamp() + 10800},
                "secondary": {"used_percent": seven, "resets_at": now.timestamp() + 432000},
            },
            timestamp.timestamp(),
        )
    with resumed.open("a", encoding="utf-8") as file:
        file.write(
            "\n"
            + json.dumps(
                {
                    "timestamp": now.isoformat(),
                    "type": "event_msg",
                    "payload": {
                        "type": "task_complete",
                        "error": {"codex_error_info": "usage_limit_exceeded"},
                    },
                }
            )
            + "\n"
        )
    os.utime(resumed, (now.timestamp(), now.timestamp()))

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert (result.five_hour_pct, result.seven_day_pct) == (100, 55)
    assert result.updated_at == now.isoformat()
    assert result.limit_reached_at == now.isoformat()


# ===== Disk cache tests =====


def test_usage_entry_round_trip() -> None:
    """Test that UsageEntry serialization/deserialization is lossless."""
    from loaders.history_loader import UsageEntry

    original = UsageEntry(
        timestamp=datetime(2026, 6, 24, 12, 0, 0, tzinfo=UTC),
        session_id="test-session",
        message_id="test-session:1",
        request_id="req-123",
        model="gpt-5.4-mini",
        input_tokens=100,
        output_tokens=50,
        cache_creation_tokens=10,
        cache_read_tokens=5,
        cost_usd=None,  # Codex entries always have None
        project="/tmp/demo",
    )

    serialized = disk_cache_common._serialize_usage_entry(original)
    deserialized = disk_cache_common._deserialize_usage_entry(serialized)

    # All fields must be equal
    assert deserialized == original
    assert deserialized.timestamp == original.timestamp
    assert deserialized.timestamp.tzinfo == UTC  # Timezone preserved
    assert deserialized.cost_usd is None  # None preserved
    assert deserialized.session_id is sys.intern(deserialized.session_id)
    assert deserialized.model is sys.intern(deserialized.model)
    assert deserialized.project is sys.intern(deserialized.project)


def test_disk_cache_seed_loads_on_cold_start(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Test that disk cache seeds memory cache on cold start."""

    cache_file = tmp_path / "codex_jsonl_cache.json"
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)

    now = datetime.now(UTC)
    session_path = sessions_dir / "2026-06-24" / "test-session.jsonl"
    session_path.parent.mkdir(parents=True, exist_ok=True)
    session_path.write_text("", encoding="utf-8")

    # Prepare pre-seeded cache with one file
    cache_data = {
        "schema_version": codex_loader._CODEX_JSONL_CACHE_SCHEMA,
        "cached_at": now.timestamp(),
        "files": {
            str(session_path): {
                "mtime": 123456.0,
                "size": 1000,
                "session_id": "test-session",
                "forked_from_id": "",
                "is_thread_spawn": False,
                "confirmed_offset": 1000,
                "confirmed_prefix_digest": "abcd",
                "parse_state": {
                    "session_timestamp": "2026-06-24T12:00:00+00:00",
                    "project": "/tmp/demo",
                    "session_model": "gpt-5.4-mini",
                    "previous_usage": {
                        "input_tokens": 100,
                        "output_tokens": 50,
                        "cache_read_tokens": 0,
                    },
                    "token_count_index": 1,
                    "turn_model": "",
                    "fallback_entry_indexes": [0],
                },
                "entries": [
                    {
                        "timestamp": "2026-06-24T12:00:00+00:00",
                        "session_id": "test-session",
                        "message_id": "test-session:1",
                        "request_id": "",
                        "model": "gpt-5.4-mini",
                        "input_tokens": 100,
                        "output_tokens": 50,
                        "cache_creation_tokens": 0,
                        "cache_read_tokens": 0,
                        "cost_usd": None,
                        "project": "/tmp/demo",
                    }
                ],
            }
        },
    }
    shard_path = codex_disk_cache._shard_path(
        cache_file, codex_disk_cache._shard_index(session_path)
    )
    shard_path.parent.mkdir()
    shard_path.write_text(json.dumps(cache_data), encoding="utf-8")

    # Clear module flag to force seed reload
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)

    codex_loader._seed_caches_from_disk()

    # Cache should be seeded from disk
    assert len(codex_loader._jsonl_cache) == 1
    assert len(codex_loader._file_info_cache) == 1

    # The seeded entry should be in cache
    assert session_path in codex_loader._jsonl_cache
    cache_entry = codex_loader._jsonl_cache[session_path]
    assert cache_entry.mtime == 123456.0
    assert cache_entry.size == 1000
    assert cache_entry.replay_cache_key is None  # Non-fork file
    assert len(cache_entry.entries) == 1
    assert cache_entry.entries[0].input_tokens == 100
    assert cache_entry.confirmed_offset == 1000
    assert cache_entry.confirmed_prefix_digest == bytes.fromhex("abcd")
    assert cache_entry.state.session_model == "gpt-5.4-mini"
    assert cache_entry.state.token_count_index == 1


def test_disk_cache_round_trips_sqlite_log_watermark_and_candidates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_file = tmp_path / "codex_jsonl_cache.json"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    candidate = UsageEntry(
        timestamp=timestamp,
        session_id="sqlite-session",
        message_id="sqlite-session:sqlite:1:10",
        request_id="",
        model="gpt-test",
        input_tokens=10,
        output_tokens=2,
        cache_creation_tokens=0,
        cache_read_tokens=3,
        cost_usd=None,
        project="demo",
    )
    codex_loader._sqlite_log_cache.watermark = (100, 10, 1)
    codex_loader._sqlite_log_cache.entries = [candidate]
    monkeypatch.setattr(codex_loader, "_disk_cache_dirty", True)

    codex_loader._flush_caches_to_disk(force=True)
    codex_loader._sqlite_log_cache.watermark = None
    codex_loader._sqlite_log_cache.entries.clear()
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    codex_loader._seed_caches_from_disk()

    assert codex_loader._sqlite_log_cache.watermark == (100, 10, 1)
    assert codex_loader._sqlite_log_cache.entries == [candidate]


def test_corrupt_sqlite_cache_discards_watermark_and_rebuilds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / "quarantine")
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    now = datetime.now(UTC)
    body = _sqlite_token_body(
        session_id="old",
        timestamp=now.isoformat(),
        input_tokens=120,
        output_tokens=30,
        cached_tokens=0,
    )
    _create_logs_db(codex_loader.LOGS_DB, [(1, int(now.timestamp()), body)])
    assert sum(entry.total_tokens for entry in codex_loader.load_entries()) == 150

    shard = codex_disk_cache._sqlite_log_path(codex_loader.JSONL_CACHE_PATH)
    payload = json.loads(shard.read_text(encoding="utf-8"))
    payload["entries"].append({**payload["entries"][0], "timestamp": "bad timestamp"})
    shard.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    monkeypatch.setattr(codex_loader, "_last_disk_cache_flush_at", None)
    codex_loader._sqlite_log_cache.watermark = None
    codex_loader._sqlite_log_cache.entries.clear()

    codex_loader._seed_caches_from_disk()
    assert codex_loader._sqlite_log_cache.watermark is None
    assert codex_loader._sqlite_log_cache.entries == []
    (backup,) = cache_quarantine.QUARANTINE_DIR.glob("sqlite-log.json.*.bak")
    assert json.loads(backup.read_text(encoding="utf-8")) == payload
    assert sum(entry.total_tokens for entry in codex_loader.load_entries()) == 150


def test_disk_cache_invalid_schema_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Test that invalid schema version is silently ignored."""
    cache_file = tmp_path / "codex_jsonl_cache.json"
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)

    # Write cache with wrong schema version
    cache_file.write_text(
        json.dumps(
            {
                "schema_version": 999,  # Wrong version
                "cached_at": datetime.now(UTC).timestamp(),
                "files": {},
            }
        ),
        encoding="utf-8",
    )

    # Clear module flag
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)

    # Should not raise error; seed is simply ignored
    codex_loader._seed_caches_from_disk()

    # Caches should remain empty
    assert len(codex_loader._jsonl_cache) == 0
    assert len(codex_loader._file_info_cache) == 0
    assert not cache_file.exists()


def test_old_codex_cache_shard_is_not_quarantined(monkeypatch: pytest.MonkeyPatch) -> None:
    shard = disk_cache_common._shard_path(codex_loader.JSONL_CACHE_PATH, 0)
    shard.parent.mkdir(parents=True)
    shard.write_text(json.dumps({"schema_version": 7, "files": {}}), encoding="utf-8")
    quarantine = Mock()
    monkeypatch.setattr(disk_cache_common, "quarantine", quarantine)
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)

    codex_loader._seed_caches_from_disk()

    quarantine.assert_not_called()
    assert not codex_loader._jsonl_cache


def test_disk_cache_corrupted_json_fails_safely(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Test that corrupted JSON is silently ignored."""
    cache_file = tmp_path / "codex_jsonl_cache.json"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)

    # Write garbage
    cache_file.write_text("not valid json {", encoding="utf-8")

    # Clear module flag
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)

    # Should not raise error
    codex_loader._seed_caches_from_disk()

    # Caches should remain empty
    assert len(codex_loader._jsonl_cache) == 0


def test_disk_cache_fork_file_entries_not_written(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Test that fork files have entries=null in disk cache."""
    cache_file = tmp_path / "codex_jsonl_cache.json"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)

    # Manually construct a fork cache entry (replay_cache_key is not None)
    fork_path = Path("/fake/fork.jsonl")
    codex_loader._jsonl_cache[fork_path] = codex_loader._JsonlCacheEntry(
        mtime=123.0,
        size=500,
        replay_cache_key=("parent-session", 123.0, 100, 5),
        entries=[],
    )
    codex_loader._file_info_cache[fork_path] = (
        123.0,
        500,
        codex_loader._SessionFileInfo(session_id="fork-session", forked_from_id="parent-session"),
    )

    # Flush to disk
    monkeypatch.setattr(codex_loader, "_disk_cache_dirty", True)
    codex_loader._flush_caches_to_disk()

    # Read back and verify fork file has null entries
    shard_path = codex_disk_cache._shard_path(cache_file, codex_disk_cache._shard_index(fork_path))
    with shard_path.open(encoding="utf-8") as f:
        data = json.load(f)

    fork_data = data["files"].get(str(fork_path))
    assert fork_data is not None
    assert fork_data["session_id"] == "fork-session"
    assert fork_data["forked_from_id"] == "parent-session"
    assert fork_data["entries"] is None  # Fork files must have null entries


def test_disk_cache_file_mtime_invalidates_seed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Test that file with mismatched mtime/size is not treated as cache hit."""

    cache_file = tmp_path / "codex_jsonl_cache.json"
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", cache_file)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)

    now = datetime.now(UTC)
    session_path = sessions_dir / "2026-06-24" / "test-session.jsonl"
    session_path.parent.mkdir(parents=True, exist_ok=True)

    # Seed cache with old mtime/size
    cache_data = {
        "schema_version": codex_loader._CODEX_JSONL_CACHE_SCHEMA,
        "cached_at": now.timestamp(),
        "files": {
            str(session_path): {
                "mtime": 100.0,  # Wrong mtime
                "size": 200,  # Wrong size
                "session_id": "test-session",
                "forked_from_id": "",
                "entries": [
                    {
                        "timestamp": "2026-06-24T12:00:00+00:00",
                        "session_id": "test-session",
                        "message_id": "test-session:1",
                        "request_id": "",
                        "model": "gpt-5.4-mini",
                        "input_tokens": 100,
                        "output_tokens": 50,
                        "cache_creation_tokens": 0,
                        "cache_read_tokens": 0,
                        "cost_usd": None,
                        "project": "/tmp/demo",
                    }
                ],
            }
        },
    }
    cache_file.write_text(json.dumps(cache_data), encoding="utf-8")

    # Write actual session file with different mtime/size
    _write_session(
        session_path,
        session_id="test-session",
        timestamp=now.isoformat(),
        usage={"input_tokens": 200, "output_tokens": 100},  # Different content
    )

    # Clear module flag
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)

    # Load entries - should parse actual file, not use stale seed
    entries = codex_loader.load_entries()
    assert len(entries) == 1
    # Should have the actual file's values, not the seed's
    assert entries[0].input_tokens == 200
    assert entries[0].output_tokens == 100


@pytest.mark.parametrize(
    "turn_models",
    [
        ["gpt-5", "gpt-5-mini"],
        [None, None],
        [None, "gpt-5"],
        ["gpt-5", "gpt-5-mini", "gpt-5-nano"],
    ],
)
def test_usage_keeps_turn_models_across_cache_and_append(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, turn_models: list[str | None]
) -> None:
    from usage_common import pricing

    sessions = tmp_path / "sessions"
    sessions.mkdir()
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    path = sessions / "session.jsonl"
    db = tmp_path / "state.sqlite"
    monkeypatch.setattr(codex_loader, "STATE_DB", db)
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE threads (id TEXT, model TEXT, cwd TEXT)")
        conn.execute(
            "INSERT INTO threads VALUES (?, ?, ?)", ("session-a", "gpt-5-mini", str(tmp_path))
        )
    rows: list[dict[str, Any]] = [
        {
            "type": "session_meta",
            "payload": {
                "id": "session-a",
                "timestamp": "2026-10-09T00:00:00Z",
                "cwd": str(tmp_path),
                "model": "gpt-5",
            },
        }
    ]
    for i, model in enumerate(turn_models, 1):
        if model is not None:
            rows.append({"type": "turn_context", "payload": {"model": model}})
        rows.append(
            {
                "type": "event_msg",
                "timestamp": f"2026-10-09T00:0{i}:00Z",
                "payload": {
                    "type": "token_count",
                    "info": {
                        "total_token_usage": {"input_tokens": i * 1000000, "output_tokens": 0}
                    },
                },
            }
        )
    path.write_text("\n".join(map(json.dumps, rows)) + "\n")
    expected = [model or "gpt-5-mini" for model in turn_models]
    for _ in range(2):
        entries = codex_loader.load_entries(jsonl_paths=[path])
        assert [entry.model for entry in entries] == expected
        assert [entry.input_tokens for entry in entries] == [1000000] * len(expected)
    if turn_models == ["gpt-5", "gpt-5-mini"]:
        monkeypatch.setattr(
            pricing,
            "get_pricing",
            lambda: {
                "gpt-5": {"input_cost_per_token": 1.25e-6},
                "gpt-5-mini": {"input_cost_per_token": 0.25e-6},
            },
        )
        assert sum(pricing.calculate_cost(entry) for entry in entries) == 1.5
    # A cold disk seed must retain turn attribution when reparsed.
    codex_loader._flush_caches_to_disk(force=True)
    codex_loader._jsonl_cache.clear()
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    assert [entry.model for entry in codex_loader.load_entries(jsonl_paths=[path])] == expected
    rows[-1]["timestamp"] = "2026-10-09T00:09:00Z"
    rows[-1]["payload"]["info"]["total_token_usage"]["input_tokens"] += 1000000
    with path.open("a") as file:
        file.write(json.dumps(rows[-1]) + "\n")
    assert [entry.model for entry in codex_loader.load_entries(jsonl_paths=[path])] == expected + [
        expected[-1]
    ]


@pytest.mark.parametrize("window", ["Primary", "Secondary"])
def test_websocket_relative_reset_uses_record_time(
    monkeypatch: pytest.MonkeyPatch, window: str
) -> None:
    recorded = 1_800_000_000
    current = recorded

    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Self:
            return cls.fromtimestamp(current, tz)

    monkeypatch.setattr(codex_loader, "datetime", Clock)
    event = {
        "headers": {
            f"X-Codex-{window}-Used-Percent": "100",
            f"X-Codex-{window}-Reset-After-Seconds": "60",
        }
    }
    for elapsed in (0, 30):
        current = recorded + elapsed
        result = codex_loader._rate_limits_from_websocket_error(event, "", recorded)
        assert result is not None
        reset = result.five_hour_resets_at if window == "Primary" else result.seven_day_resets_at
        assert reset == recorded + 60
    current = recorded + 61
    assert codex_loader._rate_limits_from_websocket_error(event, "", recorded) is None


@pytest.mark.parametrize("window", ["Primary", "Secondary"])
def test_websocket_relative_reset_with_invalid_record_time_stays_unknown(window: str) -> None:
    event = {
        "headers": {
            f"X-Codex-{window}-Used-Percent": "100",
            f"X-Codex-{window}-Reset-After-Seconds": "60",
        }
    }
    result = codex_loader._rate_limits_from_websocket_error(event, "", "invalid")
    assert result is not None
    assert result.five_hour_resets_at is None
    assert result.seven_day_resets_at is None


def test_load_entries_does_not_thrash_when_file_count_exceeds_floor(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sessions_dir = tmp_path / "sessions"
    timestamp = datetime.now(UTC).isoformat()
    for index in range(120):
        _write_session(
            sessions_dir / f"session-{index:03d}.jsonl",
            session_id=f"session-{index:03d}",
            timestamp=timestamp,
            usage={"input_tokens": 10, "cached_input_tokens": 2, "output_tokens": 3},
        )
    monkeypatch.setattr(codex_loader, "_JSONL_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "THREAD_HISTORY_DB", tmp_path / "missing-thread.sqlite")
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", True)
    refresh_jsonl = Mock(wraps=codex_loader._refresh_linear_jsonl_cache)
    read_info = Mock(wraps=codex_loader._read_session_file_info_uncached)
    monkeypatch.setattr(codex_loader, "_refresh_linear_jsonl_cache", refresh_jsonl)
    monkeypatch.setattr(codex_loader, "_read_session_file_info_uncached", read_info)

    first = codex_loader.load_entries()
    assert len(first) == 120
    assert refresh_jsonl.call_count == 120
    assert read_info.call_count == 120
    assert len(codex_loader._jsonl_cache) == 120
    assert len(codex_loader._file_info_cache) == 120

    refresh_jsonl.reset_mock()
    read_info.reset_mock()
    second = codex_loader.load_entries()
    assert len(second) == 120
    assert refresh_jsonl.call_count == 0
    assert read_info.call_count == 0


def test_load_entries_drops_deleted_files_but_keeps_cutoff_filtered_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sessions_dir = tmp_path / "sessions"
    now = datetime.now(UTC)
    old_dt = now - timedelta(days=3)
    recent_path = sessions_dir / "recent.jsonl"
    old_path = sessions_dir / "old.jsonl"
    deleted_path = sessions_dir / "deleted.jsonl"
    _write_session(
        recent_path,
        session_id="recent",
        timestamp=now.isoformat(),
        usage={"input_tokens": 10},
        mtime=now.timestamp(),
    )
    _write_session(
        old_path,
        session_id="old",
        timestamp=old_dt.isoformat(),
        usage={"input_tokens": 10},
        mtime=old_dt.timestamp(),
    )
    _write_session(
        deleted_path,
        session_id="deleted",
        timestamp=now.isoformat(),
        usage={"input_tokens": 10},
        mtime=now.timestamp(),
    )
    monkeypatch.setattr(codex_loader, "_JSONL_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "THREAD_HISTORY_DB", tmp_path / "missing-thread.sqlite")
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", True)

    assert len(codex_loader.load_entries()) == 3
    codex_loader._fork_replay_cache[deleted_path] = (
        (1.0, 1, ()),
        0,
        None,
    )

    deleted_path.unlink()
    filtered = codex_loader.load_entries(hours_back=24)

    assert [entry.session_id for entry in filtered] == ["recent"]
    assert deleted_path not in codex_loader._jsonl_cache
    assert deleted_path not in codex_loader._file_info_cache
    assert deleted_path not in codex_loader._fork_replay_cache
    assert old_path in codex_loader._jsonl_cache
    assert old_path in codex_loader._file_info_cache
    assert recent_path in codex_loader._jsonl_cache


def test_disk_cache_seeding_preserves_entries_above_floor(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sessions_dir = tmp_path / "sessions"
    timestamp = datetime.now(UTC).isoformat()
    for index in range(120):
        _write_session(
            sessions_dir / f"session-{index:03d}.jsonl",
            session_id=f"session-{index:03d}",
            timestamp=timestamp,
            usage={"input_tokens": 10},
        )
    monkeypatch.setattr(codex_loader, "_JSONL_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "THREAD_HISTORY_DB", tmp_path / "missing-thread.sqlite")
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / "quarantine")

    assert len(codex_loader.load_entries()) == 120
    codex_loader.flush_caches_on_terminate()

    codex_loader._jsonl_cache.clear()
    codex_loader._file_info_cache.clear()
    monkeypatch.setattr(codex_loader, "_disk_cache_seeded", False)
    refresh_jsonl = Mock(wraps=codex_loader._refresh_linear_jsonl_cache)
    read_info = Mock(wraps=codex_loader._read_session_file_info_uncached)
    monkeypatch.setattr(codex_loader, "_refresh_linear_jsonl_cache", refresh_jsonl)
    monkeypatch.setattr(codex_loader, "_read_session_file_info_uncached", read_info)

    entries = codex_loader.load_entries()
    assert len(entries) == 120
    assert refresh_jsonl.call_count == 0
    assert read_info.call_count == 0
    assert len(codex_loader._jsonl_cache) == 120


@pytest.mark.parametrize("forked", [False, True])
def test_session_meta_repository_url_resolves_deleted_worktree(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, forked: bool
) -> None:
    home = tmp_path / "home"
    dev = home / "Developer"
    (dev / "usage").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)

    now = datetime.now(UTC).isoformat()
    deleted_wt = str(dev / "usage-wt-kamakura")
    deleted_alpha = str(dev / "alpha")
    parent_path = sessions_dir / "parent.jsonl"
    if forked:
        parent_path.parent.mkdir(parents=True, exist_ok=True)
        parent_path.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "type": "session_meta",
                            "payload": {
                                "id": "parent",
                                "timestamp": now,
                                "cwd": deleted_wt,
                                "git": {"repository_url": "https://github.com/aqua5230/usage.git"},
                            },
                        }
                    ),
                    json.dumps(
                        {
                            "type": "event_msg",
                            "timestamp": now,
                            "payload": {
                                "type": "token_count",
                                "info": {"total_token_usage": {"input_tokens": 10}},
                            },
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        child_path = sessions_dir / "child.jsonl"
        child_path.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "type": "session_meta",
                            "payload": {
                                "id": "child",
                                "forked_from_id": "parent",
                                "timestamp": now,
                                "cwd": deleted_alpha,
                                "git": {
                                    "repository_url": "https://github.com/TickBase/TickBase.git"
                                },
                            },
                        }
                    ),
                    json.dumps(
                        {
                            "type": "event_msg",
                            "timestamp": now,
                            "payload": {
                                "type": "token_count",
                                "info": {"total_token_usage": {"input_tokens": 20}},
                            },
                        }
                    ),
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        entries = codex_loader.load_entries()
        assert {e.session_id: e.project for e in entries} == {"parent": "usage", "child": "alpha"}
    else:
        for name, cwd, repo_url in (
            ("wt", deleted_wt, "https://github.com/aqua5230/usage.git"),
            ("alpha", deleted_alpha, "https://github.com/TickBase/TickBase.git"),
        ):
            path = sessions_dir / f"{name}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "session_meta",
                                "payload": {
                                    "id": name,
                                    "timestamp": now,
                                    "cwd": cwd,
                                    "git": {"repository_url": repo_url},
                                },
                            }
                        ),
                        json.dumps(
                            {
                                "type": "event_msg",
                                "timestamp": now,
                                "payload": {
                                    "type": "token_count",
                                    "info": {"total_token_usage": {"input_tokens": 10}},
                                },
                            }
                        ),
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
        entries = codex_loader.load_entries()
        assert {e.session_id: e.project for e in entries} == {"wt": "usage", "alpha": "alpha"}


def test_weekly_only_secondary_window_stays_weekly() -> None:
    weekly = (None, None, None, 7.0, 1.0, 10080.0)

    assert codex_loader._assign_rate_limit_slots(*weekly) == weekly
    assert codex_loader._assign_rate_limit_slots(None, None, None, 7.0, 1.0, 300.0) == (
        *(7.0, 1.0, 300.0),
        *(None, None, None),
    )


def test_empty_windows_at_the_limit_keep_the_last_numbers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    reset = now.timestamp() + 3600
    path = sessions_dir / "limit.jsonl"
    path.parent.mkdir(parents=True)

    def event(payload: dict[str, Any], seconds: int) -> str:
        timestamp = (now + timedelta(seconds=seconds)).isoformat()
        return json.dumps({"timestamp": timestamp, "type": "event_msg", "payload": payload})

    window = {"used_percent": 99, "resets_at": reset, "window_minutes": 300}
    limits = {"limit_id": "codex", "primary": window}
    empty = {"limit_id": "codex", "primary": None, "secondary": None}
    path.write_text(
        "\n".join(
            [
                event({"type": "token_count", "rate_limits": limits}, -20),
                event({"type": "token_count", "rate_limits": empty}, -10),
            ]
        ),
        encoding="utf-8",
    )

    result = codex_loader.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 99.0


def test_session_is_read_again_after_a_failed_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    now = datetime.now(UTC)
    path = sessions_dir / "retry.jsonl"
    _write_session_with_turn_context_model(
        path,
        session_id="retry",
        timestamp=now.isoformat(),
        model="gpt-5.4-mini",
        usage={"input_tokens": 100},
        rate_limits={},
        mtime=now.timestamp(),
    )

    def unreadable(_path: Path) -> Any:
        raise PermissionError("locked")

    with monkeypatch.context() as locked:
        locked.setattr(codex_loader, "open_session_log", unreadable)
        assert codex_loader._parse_jsonl(path, {}, None) == []

    assert sum(entry.total_tokens for entry in codex_loader._parse_jsonl(path, {}, None)) == 100


def test_refusal_without_a_reset_time_expires_with_its_window() -> None:
    now = datetime.now(UTC)

    def pick(refused_at: datetime) -> float | None:
        return codex_loader._pick_rate_limit_window(
            100.0, None, None, refused_at, 5.0, None, None, now, window_minutes=300
        )[0]

    assert pick(now - timedelta(hours=1)) == 100.0
    assert pick(now - timedelta(days=3)) == 5.0


def test_cached_log_entries_survive_a_locked_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    logs_db = tmp_path / "logs_2.sqlite"
    logs_db.touch()
    monkeypatch.setattr(codex_loader, "LOGS_DB", logs_db)
    entry = UsageEntry(
        timestamp=datetime.now(UTC),
        session_id="old",
        message_id="old:1",
        request_id="",
        model="gpt-5",
        input_tokens=105,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=None,
        project="unknown",
    )
    monkeypatch.setattr(codex_loader._sqlite_log_cache, "entries", [entry])

    def locked(*_args: object, **_kwargs: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sqlite3, "connect", locked)

    assert codex_loader._load_sqlite_log_entries({}, None, {}) == [entry]


def test_oversized_line_is_part_of_the_resume_digest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = tmp_path / "oversized.jsonl"
    content = b"x" * 200_000 + b"\n{}\n"
    path.write_bytes(content)

    def bounded(file: Any) -> tuple[bytes, bool]:
        line = file.readline()
        return (b"", True) if len(line) > 1000 else (line, False)

    monkeypatch.setattr(codex_loader, "read_bounded_jsonl_line", bounded)
    digest = hashlib.blake2b(digest_size=16)
    with path.open("rb") as file:
        offset = codex_loader._parse_linear_jsonl_bytes(
            file,
            session_id="s",
            models={},
            entries=[],
            state=codex_loader._JsonlParseState(),
            digest=digest,
            confirmed_offset=0,
        )

    assert offset == len(content)
    assert digest.digest() == hashlib.blake2b(content, digest_size=16).digest()
