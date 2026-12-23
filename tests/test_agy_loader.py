# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

from loaders import agy_loader, cache_quarantine


def _varint(value: int) -> bytes:
    encoded = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        encoded.append(byte | 0x80 if value else byte)
        if not value:
            return bytes(encoded)


def _varint_field(field: int, value: int) -> bytes:
    return _varint(field << 3) + _varint(value)


def _message_field(field: int, payload: bytes) -> bytes:
    return _varint((field << 3) | 2) + _varint(len(payload)) + payload


def _timestamp_blob(timestamp: datetime) -> bytes:
    seconds = int(timestamp.timestamp())
    nanos = timestamp.microsecond * 1_000
    return _varint_field(1, seconds) + _varint_field(2, nanos)


def _generation_blob(
    *,
    timestamp: datetime | None,
    dedup_key: str | None,
    model: str = "gemini-3.5-flash-low",
    model_enum: int = 1_525,
    input_tokens: int = 200,
    cache_read_tokens: int = 70_000,
    output_tokens: int | None = 30,
    thinking_tokens: int = 4,
    total_output_tokens: int | None = 34,
) -> bytes:
    usage = b"".join(
        (
            _varint_field(1, model_enum),
            _varint_field(2, input_tokens),
            _varint_field(5, cache_read_tokens),
            _varint_field(9, thinking_tokens),
        )
    )
    if total_output_tokens is not None:
        usage += _varint_field(3, total_output_tokens)
    if output_tokens is not None:
        usage += _varint_field(10, output_tokens)
    if dedup_key is not None:
        usage += _message_field(11, dedup_key.encode())
    chat_model = _message_field(4, usage) + _message_field(19, model.encode())
    if timestamp is not None:
        chat_model += _message_field(9, _message_field(4, _timestamp_blob(timestamp)))
    return _message_field(1, chat_model)


def _trajectory_blob(timestamp: datetime) -> bytes:
    return _message_field(2, _timestamp_blob(timestamp))


def _step_metadata_blob(timestamp: datetime, response_id: str, gen_idx: int) -> bytes:
    return b"".join(
        (
            _message_field(1, _timestamp_blob(timestamp)),
            _message_field(9, _message_field(11, response_id.encode())),
            _message_field(20, _varint_field(3, gen_idx)),
        )
    )


def _write_database(
    path: Path,
    rows: list[bytes],
    session_timestamp: datetime,
    steps_payloads: list[bytes] | None = None,
    steps_metadata: list[tuple[int, bytes]] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript(
            "CREATE TABLE gen_metadata (idx INTEGER PRIMARY KEY, data BLOB, size INTEGER);"
            "CREATE TABLE trajectory_metadata_blob (data BLOB);"
        )
        connection.executemany(
            "INSERT INTO gen_metadata (idx, data, size) VALUES (?, ?, ?)",
            [(index, blob, len(blob)) for index, blob in enumerate(rows)],
        )
        connection.execute(
            "INSERT INTO trajectory_metadata_blob (data) VALUES (?)",
            (_trajectory_blob(session_timestamp),),
        )
        if steps_payloads is not None or steps_metadata is not None:
            connection.execute(
                "CREATE TABLE steps "
                "(idx INTEGER PRIMARY KEY, step_payload BLOB, step_type INTEGER, metadata BLOB);"
            )
            connection.executemany(
                "INSERT INTO steps (idx, step_payload) VALUES (?, ?)",
                [(index, payload) for index, payload in enumerate(steps_payloads or [])],
            )
            connection.executemany(
                "INSERT INTO steps (idx, step_type, metadata) VALUES (?, ?, ?)",
                [
                    (index, step_type, metadata)
                    for index, (step_type, metadata) in enumerate(
                        steps_metadata or [], start=len(steps_payloads or [])
                    )
                ],
            )


@pytest.fixture
def sessions_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    directory = tmp_path / "conversations"
    app_directory = tmp_path / "app-conversations"
    monkeypatch.setattr(agy_loader, "AGY_SESSIONS_DIR", directory)
    monkeypatch.setattr(agy_loader, "AGY_APP_SESSIONS_DIR", app_directory)
    return directory


@pytest.fixture(autouse=True)
def _clear_file_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    agy_loader._file_cache.clear()
    monkeypatch.setattr(agy_loader, "AGY_CACHE_PATH", tmp_path / "agy_db_cache.json")
    monkeypatch.setattr(agy_loader, "_disk_cache_seeded", False)
    monkeypatch.setattr(agy_loader, "_disk_cache_dirty", False)
    monkeypatch.setattr(agy_loader, "_last_disk_cache_flush_at", None)
    monkeypatch.setattr(agy_loader, "_file_cache_maxsize", 0)


def test_active_tokens_excludes_cache_read_tokens() -> None:
    entry = agy_loader.AgyUsageEntry(
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
        model="gemini-3.5-flash-low",
        input_tokens=100,
        output_tokens=100,
        cache_read_tokens=5_000_000,
        thinking_tokens=100,
        dedup_key="opaque-response-id",
        session_id="session",
    )

    assert entry.active_tokens == 300


def test_load_entries_parses_usage_deduplicates_and_skips_non_generation_rows(
    sessions_dir: Path,
) -> None:
    now = datetime.now(UTC).replace(microsecond=250_000)
    _write_database(
        sessions_dir / "first.db",
        [
            _message_field(1, b"feature-flag-setting"),
            _generation_blob(timestamp=now, dedup_key="opaque-response-id"),
            _generation_blob(timestamp=now, dedup_key="opaque-response-id"),
            _generation_blob(timestamp=now, dedup_key=None),
        ],
        now - timedelta(minutes=1),
    )

    result = agy_loader.load_entries_with_stats()

    assert result.skipped_missing_dedup_key == 1
    assert len(result.entries) == 1
    entry = result.entries[0]
    assert entry.timestamp == now
    assert entry.session_id == "first"
    assert entry.model == "gemini-3.5-flash-low"
    assert entry.input_tokens == 200
    assert entry.output_tokens == 30
    assert entry.cache_read_tokens == 70_000
    assert entry.thinking_tokens == 4
    assert entry.dedup_key == "opaque-response-id"


def test_generation_with_only_model_enum_is_skipped(sessions_dir: Path) -> None:
    now = datetime.now(UTC)
    usage = _varint_field(1, 1525)
    blob = _message_field(1, _message_field(4, usage))
    _write_database(sessions_dir / "empty.db", [blob], now)

    result = agy_loader.load_entries_with_stats()

    assert result.entries == []
    assert result.skipped_missing_dedup_key == 0


@pytest.mark.parametrize(
    ("total_output", "thinking", "output", "expected"),
    [(30, 4, None, 26), (3, 4, None, 0), (None, 4, None, 0), (30, 4, 0, 0)],
)
def test_generation_output_fallback(
    sessions_dir: Path,
    total_output: int | None,
    thinking: int,
    output: int | None,
    expected: int,
) -> None:
    now = datetime.now(UTC)
    blob = _generation_blob(
        timestamp=now,
        dedup_key="response",
        total_output_tokens=total_output,
        thinking_tokens=thinking,
        output_tokens=output,
    )
    _write_database(sessions_dir / "output.db", [blob], now)

    entries = agy_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].output_tokens == expected
    assert entries[0].thinking_tokens == thinking


def test_load_entries_filters_on_generation_timestamp_and_falls_back_to_session_timestamp(
    sessions_dir: Path,
) -> None:
    now = datetime.now(UTC)
    old = now - timedelta(hours=2)
    _write_database(
        sessions_dir / "timestamps.db",
        [
            _generation_blob(timestamp=old, dedup_key="old"),
            _generation_blob(timestamp=None, dedup_key="fallback"),
        ],
        now,
    )

    entries = agy_loader.load_entries(hours_back=1)

    assert [entry.dedup_key for entry in entries] == ["fallback"]
    assert entries[0].timestamp == now


def test_load_entries_uses_step_response_id_timestamp(sessions_dir: Path) -> None:
    session_timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    step_timestamp = datetime(2026, 1, 2, 3, 4, 5, 123_456, tzinfo=UTC)
    _write_database(
        sessions_dir / "response_id.db",
        [_generation_blob(timestamp=None, dedup_key=" response-id ")],
        session_timestamp,
        steps_metadata=[(15, _step_metadata_blob(step_timestamp, "response-id", 99))],
    )

    entries = agy_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == step_timestamp


def test_load_entries_uses_step_generation_index_when_response_id_differs(
    sessions_dir: Path,
) -> None:
    session_timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    step_timestamp = datetime(2026, 1, 2, tzinfo=UTC)
    _write_database(
        sessions_dir / "generation_index.db",
        [_generation_blob(timestamp=None, dedup_key="generation")],
        session_timestamp,
        steps_metadata=[(15, _step_metadata_blob(step_timestamp, "other", 0))],
    )

    entries = agy_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == step_timestamp


def test_load_entries_falls_back_when_step_does_not_match(sessions_dir: Path) -> None:
    session_timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    step_timestamp = datetime(2026, 1, 2, tzinfo=UTC)
    _write_database(
        sessions_dir / "unmatched.db",
        [_generation_blob(timestamp=None, dedup_key="generation")],
        session_timestamp,
        steps_metadata=[
            (14, _step_metadata_blob(step_timestamp, "generation", 0)),
            (15, _step_metadata_blob(step_timestamp, "other", 99)),
        ],
    )

    entries = agy_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == session_timestamp


def test_load_entries_prefers_legacy_generation_timestamp(sessions_dir: Path) -> None:
    session_timestamp = datetime(2026, 1, 1, tzinfo=UTC)
    step_timestamp = datetime(2026, 1, 2, tzinfo=UTC)
    generation_timestamp = datetime(2026, 1, 3, tzinfo=UTC)
    _write_database(
        sessions_dir / "legacy.db",
        [_generation_blob(timestamp=generation_timestamp, dedup_key="generation")],
        session_timestamp,
        steps_metadata=[(15, _step_metadata_blob(step_timestamp, "generation", 0))],
    )

    entries = agy_loader.load_entries()

    assert len(entries) == 1
    assert entries[0].timestamp == generation_timestamp


def test_load_entries_skips_database_when_sqlite_is_locked(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    (sessions_dir / "locked.db").parent.mkdir(parents=True, exist_ok=True)
    (sessions_dir / "locked.db").touch()

    def _locked_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(sqlite3, "connect", _locked_connect)

    assert agy_loader.load_entries() == []


def test_load_entries_reuses_unchanged_database_cache(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    _write_database(
        sessions_dir / "cached.db",
        [_generation_blob(timestamp=now, dedup_key="cached")],
        now,
    )
    original_parse_database = agy_loader._parse_database
    parse_calls = 0

    def _counting_parse_database(
        path: Path,
    ) -> tuple[list[agy_loader.AgyUsageEntry], int] | None:
        nonlocal parse_calls
        parse_calls += 1
        return original_parse_database(path)

    monkeypatch.setattr(agy_loader, "_parse_database", _counting_parse_database)

    first = agy_loader.load_entries_with_stats()
    second = agy_loader.load_entries_with_stats()

    assert first == second
    assert parse_calls == 1


def test_load_entries_reparses_database_when_mtime_changes(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    path = sessions_dir / "changed.db"
    _write_database(path, [_generation_blob(timestamp=now, dedup_key="changed")], now)
    original_parse_database = agy_loader._parse_database
    parse_calls = 0

    def _counting_parse_database(
        database_path: Path,
    ) -> tuple[list[agy_loader.AgyUsageEntry], int] | None:
        nonlocal parse_calls
        parse_calls += 1
        return original_parse_database(database_path)

    monkeypatch.setattr(agy_loader, "_parse_database", _counting_parse_database)

    agy_loader.load_entries_with_stats()
    stat = path.stat()
    path.touch(exist_ok=True)
    os.utime(path, (stat.st_atime, stat.st_mtime + 10))
    agy_loader.load_entries_with_stats()

    assert parse_calls == 2


def test_load_entries_sees_generations_committed_only_to_wal(sessions_dir: Path) -> None:
    now = datetime.now(UTC)
    path = sessions_dir / "wal.db"
    _write_database(path, [_generation_blob(timestamp=now, dedup_key="first")], now)
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("PRAGMA wal_autocheckpoint=0")
        assert len(agy_loader.load_entries_with_stats().entries) == 1

        blob = _generation_blob(timestamp=now, dedup_key="second")
        writer.execute(
            "INSERT INTO gen_metadata (idx, data, size) VALUES (?, ?, ?)", (1, blob, len(blob))
        )
        writer.commit()
        assert len(agy_loader.load_entries_with_stats().entries) == 2

        stale = (now - timedelta(days=2)).timestamp()
        os.utime(path, (stale, stale))
        assert len(agy_loader.load_entries_with_stats(hours_back=24).entries) == 2


def test_load_entries_reuses_disk_cache_after_reseed(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    _write_database(
        sessions_dir / "persisted.db",
        [_generation_blob(timestamp=now, dedup_key="persisted")],
        now,
    )
    expected = agy_loader.load_entries_with_stats()
    assert agy_loader.AGY_CACHE_PATH.is_file()

    agy_loader._file_cache.clear()
    monkeypatch.setattr(agy_loader, "_disk_cache_seeded", False)

    def _unexpected_connect(*_args: object, **_kwargs: object) -> sqlite3.Connection:
        raise AssertionError("disk cache miss unexpectedly opened SQLite")

    monkeypatch.setattr(sqlite3, "connect", _unexpected_connect)

    assert agy_loader.load_entries_with_stats() == expected


def test_load_entries_resolves_project_from_steps_cwd(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    payload = b'{"CommandLine":"git status --porcelain","Cwd":"/Users/me/Developer/my-project"}'
    _write_database(
        sessions_dir / "project.db",
        [_generation_blob(timestamp=now, dedup_key="project-test")],
        now,
        steps_payloads=[b"{}", payload],
    )
    monkeypatch.setattr(
        agy_loader,
        "resolve_project_name",
        lambda cwd: "my-project" if cwd == "/Users/me/Developer/my-project" else "unexpected",
    )
    entries = agy_loader.load_entries()
    assert len(entries) == 1
    assert entries[0].project == "my-project"


def test_load_entries_falls_back_to_empty_project_when_steps_table_missing(
    sessions_dir: Path,
) -> None:
    now = datetime.now(UTC)
    _write_database(
        sessions_dir / "no_steps.db",
        [_generation_blob(timestamp=None, dedup_key="no-steps")],
        now,
    )
    entries = agy_loader.load_entries()
    assert len(entries) == 1
    assert entries[0].project == ""
    assert entries[0].timestamp == now


_CWD_SOURCE = rb"""match = re.search(rb'"Cwd":"((?:[^"\\]|\\.)*)"', row[0])"""


@pytest.mark.parametrize(
    ("payloads", "expected"),
    [
        ([_CWD_SOURCE, b'{"Cwd":"/home/me/real-project"}'], "real-project"),
        ([_CWD_SOURCE + b' {"Cwd":"/home/me/real-project"}'], "real-project"),
        ([_CWD_SOURCE], ""),
        ([b'{"Cwd":"C:relative-project"}', b'{"Cwd":"C:/Users/me/win-project"}'], "win-project"),
        ([rb'{"Cwd":"C:\\Users\\me\\win-project"}'], "win-project"),
        ([rb'{"Cwd":"\\\\server\\share\\unc-project"}'], "unc-project"),
    ],
)
def test_load_entries_skips_source_code_cwd_and_accepts_absolute_paths(
    sessions_dir: Path, payloads: list[bytes], expected: str
) -> None:
    now = datetime.now(UTC)
    _write_database(
        sessions_dir / "absolute.db",
        [_generation_blob(timestamp=now, dedup_key="absolute")],
        now,
        steps_payloads=payloads,
    )
    assert [entry.project for entry in agy_loader.load_entries()] == [expected]


def test_project_parser_upgrade_rebuilds_disk_cache(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    _write_database(
        sessions_dir / "cached.db",
        [_generation_blob(timestamp=now, dedup_key="cached-project")],
        now,
        steps_payloads=[b'{"Cwd":"/home/me/real-project"}'],
    )
    with monkeypatch.context() as old:
        old.setattr(agy_loader, "_AGY_DB_CACHE_SCHEMA", 5)
        old.setattr(agy_loader, "_session_project", lambda _connection: "Antigravity")
        entries = agy_loader.load_entries()
        assert [entry.project for entry in entries] == ["Antigravity"]
        assert (
            json.loads(agy_loader.AGY_CACHE_PATH.read_text(encoding="utf-8"))["schema_version"] == 5
        )

    agy_loader._file_cache.clear()
    monkeypatch.setattr(agy_loader, "_disk_cache_seeded", False)
    rebuilt = agy_loader.load_entries()
    assert [entry.project for entry in rebuilt] == ["real-project"]
    assert [entry.total_tokens for entry in rebuilt] == [entry.total_tokens for entry in entries]


def test_load_entries_takes_first_cwd_and_handles_escapes(
    monkeypatch: pytest.MonkeyPatch, sessions_dir: Path
) -> None:
    now = datetime.now(UTC)
    # Only a native absolute path goes through the resolver, so Windows needs a drive letter.
    drive = "C:" if os.name == "nt" else ""
    payload1 = f'{{"CommandLine":"ls","Cwd":"{drive}/path/to/first\\/project"}}'.encode()
    payload2 = f'{{"CommandLine":"git status","Cwd":"{drive}/path/to/second"}}'.encode()
    _write_database(
        sessions_dir / "multi.db",
        [_generation_blob(timestamp=now, dedup_key="multi")],
        now,
        steps_payloads=[payload1, payload2],
    )
    resolved: list[str] = []

    def _fake_resolve_project_name(cwd: str) -> str:
        resolved.append(cwd)
        return "first/project"

    monkeypatch.setattr(agy_loader, "resolve_project_name", _fake_resolve_project_name)
    entries = agy_loader.load_entries()
    assert len(entries) == 1
    assert entries[0].project == "first/project"
    assert resolved == [f"{drive}/path/to/first/project"]


def test_load_entries_does_not_thrash_when_file_count_exceeds_floor(
    monkeypatch: pytest.MonkeyPatch,
    sessions_dir: Path,
) -> None:
    now = datetime.now(UTC)
    for index in range(120):
        _write_database(
            sessions_dir / f"session-{index:03d}.db",
            [_generation_blob(timestamp=now, dedup_key=f"k-{index}")],
            now,
        )
    monkeypatch.setattr(agy_loader, "_FILE_CACHE_MAXSIZE", 100)
    parse_db = Mock(wraps=agy_loader._parse_database)
    monkeypatch.setattr(agy_loader, "_parse_database", parse_db)

    first = agy_loader.load_entries()
    assert len(first) == 120
    assert parse_db.call_count == 120
    assert len(agy_loader._file_cache) == 120

    parse_db.reset_mock()
    second = agy_loader.load_entries()
    assert len(second) == 120
    assert parse_db.call_count == 0


def test_load_entries_drops_deleted_files_but_keeps_cutoff_filtered_files(
    monkeypatch: pytest.MonkeyPatch,
    sessions_dir: Path,
) -> None:
    now = datetime.now(UTC)
    old_dt = now - timedelta(days=3)
    recent_path = sessions_dir / "recent.db"
    old_path = sessions_dir / "old.db"
    deleted_path = sessions_dir / "deleted.db"
    _write_database(recent_path, [_generation_blob(timestamp=now, dedup_key="recent")], now)
    _write_database(old_path, [_generation_blob(timestamp=old_dt, dedup_key="old")], old_dt)
    os.utime(old_path, (old_dt.timestamp(), old_dt.timestamp()))
    _write_database(deleted_path, [_generation_blob(timestamp=now, dedup_key="deleted")], now)
    monkeypatch.setattr(agy_loader, "_FILE_CACHE_MAXSIZE", 100)

    assert len(agy_loader.load_entries()) == 3
    assert set(agy_loader._file_cache) == {recent_path, old_path, deleted_path}

    deleted_path.unlink()
    filtered = agy_loader.load_entries(hours_back=24)

    assert [entry.dedup_key for entry in filtered] == ["recent"]
    assert deleted_path not in agy_loader._file_cache
    assert old_path in agy_loader._file_cache
    assert recent_path in agy_loader._file_cache


def test_disk_cache_seeding_preserves_entries_above_floor(
    monkeypatch: pytest.MonkeyPatch,
    sessions_dir: Path,
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    for index in range(120):
        _write_database(
            sessions_dir / f"session-{index:03d}.db",
            [_generation_blob(timestamp=now, dedup_key=f"k-{index}")],
            now,
        )
    monkeypatch.setattr(agy_loader, "_FILE_CACHE_MAXSIZE", 100)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / "quarantine")

    assert len(agy_loader.load_entries()) == 120
    agy_loader.flush_caches_on_terminate()

    agy_loader._file_cache.clear()
    monkeypatch.setattr(agy_loader, "_disk_cache_seeded", False)
    parse_db = Mock(wraps=agy_loader._parse_database)
    monkeypatch.setattr(agy_loader, "_parse_database", parse_db)

    entries = agy_loader.load_entries()
    assert len(entries) == 120
    assert parse_db.call_count == 0
    assert len(agy_loader._file_cache) == 120


def _workspace_connection(folder: str, git_root: str = "") -> sqlite3.Connection:
    workspace = _message_field(1, folder.encode())
    if git_root:
        workspace += _message_field(2, git_root.encode())
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE trajectory_metadata_blob (data BLOB)")
    connection.execute("CREATE TABLE steps (idx INTEGER, step_payload BLOB)")
    connection.execute(
        "INSERT INTO trajectory_metadata_blob VALUES (?)", (_message_field(1, workspace),)
    )
    connection.execute("INSERT INTO steps VALUES (0, ?)", (b'{"Cwd":"/home/me/old-cwd"}',))
    return connection


@pytest.mark.parametrize(
    ("folder", "git_root", "expected"),
    [
        ("file:///home/me/repo/docs", "file:///home/me/repo", "repo"),
        ("file:///home/me/%E8%BC%B8%E5%87%BA", "", "輸出"),
        ("file:///C:/Users/me/win-project", "", "win-project"),
        ("file:///c%3A/Users/me/win-project", "", "win-project"),
        ("file://server/share/unc-project", "", "unc-project"),
        ("vscode-remote://host/work", "", "old-cwd"),
        ("", "", "old-cwd"),
    ],
)
def test_project_comes_from_the_recorded_workspace(
    folder: str, git_root: str, expected: str
) -> None:
    with closing(_workspace_connection(folder, git_root)) as connection:
        assert agy_loader._session_project(connection) == expected


@pytest.mark.skipif(os.name == "nt", reason="Claude Code's POSIX temp folder layout")
def test_claude_scratchpad_workspace_belongs_to_the_project_that_opened_it(tmp_path: Path) -> None:
    project = tmp_path.resolve() / "my-project"
    project.mkdir()
    encoded = re.sub(r"[^A-Za-z0-9]", "-", str(project))
    uri = f"file:///private/tmp/claude-501/{encoded}/session/scratchpad/work"
    with closing(_workspace_connection(uri)) as connection:
        assert agy_loader._session_project(connection) == "my-project"
    missing = "file:///private/tmp/claude-501/-no-such-folder/session/scratchpad/work"
    with closing(_workspace_connection(missing)) as connection:
        assert agy_loader._session_project(connection) == "work"


def test_workspace_repository_url_resolves_deleted_worktree_when_repo_dir_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    dev = home / "Developer"
    (dev / "usage").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    deleted_wt = (dev / "usage-wt-kamakura").as_uri()
    deleted_alpha = (dev / "alpha").as_uri()

    for uri, repo_url, expected in (
        (deleted_wt, "https://github.com/aqua5230/usage.git", "usage"),
        (deleted_alpha, "https://github.com/TickBase/TickBase.git", "alpha"),
    ):
        workspace = _message_field(1, uri.encode()) + _message_field(
            3, _message_field(2, repo_url.encode())
        )
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.execute("CREATE TABLE trajectory_metadata_blob (data BLOB)")
            connection.execute("CREATE TABLE steps (idx INTEGER, step_payload BLOB)")
            connection.execute(
                "INSERT INTO trajectory_metadata_blob VALUES (?)", (_message_field(1, workspace),)
            )
            assert agy_loader._session_project(connection) == expected


def test_malformed_workspace_uri_is_ignored() -> None:
    assert agy_loader._path_from_file_uri("file://[broken/work") == ""
