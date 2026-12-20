# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import SimpleNamespace
from typing import Any, cast

import pytest

from loaders import codex_loader, grok_loader, muse_loader
from loaders.history_loader import UsageEntry
from menubar import state as menubar_state
from panels.payload import _state_payload
from quota.burn_rate import BurnRateTracker


def _patch_history_sources(
    monkeypatch: pytest.MonkeyPatch,
    home: Path,
) -> tuple[Path, Path, Path]:
    claude = home / ".claude" / "projects"
    sessions = home / ".codex" / "sessions"
    archived = home / ".codex" / "archived_sessions"
    for root in (claude, sessions, archived):
        root.mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setattr(menubar_state, "claude_config_dirs", lambda: [claude.parent])
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(codex_loader, "ARCHIVED_SESSIONS_DIR", archived)
    monkeypatch.setattr(codex_loader, "LOGS_DB", home / ".codex" / "logs_2.sqlite")
    monkeypatch.setattr(codex_loader, "STATE_DB", home / ".codex" / "state_5.sqlite")
    monkeypatch.setattr(grok_loader, "GROK_LOG_PATH", home / ".grok" / "logs" / "unified.jsonl")
    return claude, sessions, archived


def test_history_sources_fingerprint_uses_claude_projects_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    projects_dir = home / ".claude" / "projects"
    projects_dir.mkdir(parents=True)
    (projects_dir / "project.jsonl").write_text("{}", encoding="utf-8")
    archived_dir = home / ".codex" / "archived_sessions"
    archived_dir.mkdir(parents=True)
    (archived_dir / "archived.jsonl").write_text("{}", encoding="utf-8")
    noise_dir = home / ".claude" / "sessions"
    noise_dir.mkdir(parents=True)
    (noise_dir / "noise.jsonl").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setenv("CODEX_HOME", str(home / ".codex"))
    monkeypatch.setattr(menubar_state, "claude_config_dirs", lambda: [projects_dir.parent])
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", home / ".codex" / "sessions")
    monkeypatch.setattr(codex_loader, "ARCHIVED_SESSIONS_DIR", archived_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", home / ".codex" / "logs_2.sqlite")
    monkeypatch.setattr(codex_loader, "STATE_DB", home / ".codex" / "state_5.sqlite")

    fingerprint = menubar_state.history_source_scan().fingerprint

    assert fingerprint[0][0] == str(projects_dir)
    assert fingerprint[0][1] == 1
    assert fingerprint[2][0] == str(archived_dir)
    assert fingerprint[2][1] == 1


def test_history_sources_fingerprint_includes_muse_session(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_history_sources(monkeypatch, tmp_path)
    path = tmp_path / "muse" / "2026" / "09" / "25" / "session" / "session.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(muse_loader, "MUSE_SESSIONS_DIR", tmp_path / "muse")

    fingerprint = menubar_state.history_source_scan().fingerprint

    assert any(item[0] == str(path) for item in fingerprint)


def test_history_source_tracker_skips_directory_io_when_unchanged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude, _, _ = _patch_history_sources(monkeypatch, tmp_path)
    (claude / "one.jsonl").write_text("{}", encoding="utf-8")
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    tracker.scan(now=0.0)
    jsonl_calls = 0
    stat_calls = 0

    def count_jsonl(_root: Path, **_kwargs: bool) -> tuple[Path, ...]:
        nonlocal jsonl_calls
        jsonl_calls += 1
        return ()

    def count_stat(_path: Path) -> tuple[int, int] | None:
        nonlocal stat_calls
        stat_calls += 1
        return None

    monkeypatch.setattr(menubar_state, "_jsonl_paths", count_jsonl)
    monkeypatch.setattr(menubar_state, "_stat_index_entry", count_stat)

    scan = tracker.scan(now=1.0)

    assert scan.claude_paths == (claude / "one.jsonl",)
    assert jsonl_calls == 0
    # Only the sqlite file sources get re-stat'ed; no per-jsonl stats.
    assert stat_calls == len(menubar_state._history_file_sources())


def test_history_source_tracker_only_stats_dirty_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude, _, _ = _patch_history_sources(monkeypatch, tmp_path)
    dirty = claude / "dirty.jsonl"
    unchanged = claude / "unchanged.jsonl"
    dirty.write_text("old", encoding="utf-8")
    unchanged.write_text("same", encoding="utf-8")
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    first = tracker.scan(now=0.0)
    dirty.write_text("new content", encoding="utf-8")
    calls: list[Path] = []
    original_stat = menubar_state._stat_index_entry

    def record_stat(path: Path) -> tuple[int, int] | None:
        calls.append(path)
        return original_stat(path)

    monkeypatch.setattr(menubar_state, "_stat_index_entry", record_stat)
    tracker.record_changes({dirty})
    second = tracker.scan(now=1.0)

    # File sources outside the FSEvents-watched directories (Codex's sqlite
    # files, Grok's log) are always re-stat'd on every scan regardless of
    # dirty tracking, so exclude them here: this assertion is only about the
    # directory-watched jsonl sources.
    always_restat = set(menubar_state._history_file_sources())
    directory_jsonl_calls = [
        path for path in calls if path.suffix == ".jsonl" and path not in always_restat
    ]
    assert directory_jsonl_calls == [dirty]
    assert first.fingerprint != second.fingerprint
    assert set(second.claude_paths) == {dirty, unchanged}


def test_history_source_tracker_handles_added_and_deleted_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude, _, _ = _patch_history_sources(monkeypatch, tmp_path)
    removed = claude / "removed.jsonl"
    added = claude / "added.jsonl"
    removed.write_text("old", encoding="utf-8")
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    tracker.scan(now=0.0)
    removed.unlink()
    added.write_text("new", encoding="utf-8")

    tracker.record_changes({removed, added})
    scan = tracker.scan(now=1.0)

    assert scan.claude_paths == (added,)


def test_history_scan_merges_every_claude_config_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude, _, _ = _patch_history_sources(monkeypatch, tmp_path)
    second = tmp_path / "second-claude" / "projects"
    second.mkdir(parents=True)
    (claude / "a.jsonl").write_text("{}", encoding="utf-8")
    (second / "b.jsonl").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(menubar_state, "claude_config_dirs", lambda: [claude.parent, second.parent])

    scan = menubar_state.history_source_scan()

    assert set(scan.claude_paths) == {claude / "a.jsonl", second / "b.jsonl"}


def test_history_source_tracker_full_scan_fallbacks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_history_sources(monkeypatch, tmp_path)
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    calls: list[float] = []
    original_build = menubar_state._build_history_source_index

    def record_build(now: float) -> menubar_state.HistorySourceIndex:
        calls.append(now)
        return original_build(now)

    monkeypatch.setattr(menubar_state, "_build_history_source_index", record_build)

    tracker.scan(now=0.0)
    tracker.scan(now=1.0)
    tracker.record_changes(set(), needs_full_scan=True)
    tracker.scan(now=2.0)
    tracker.scan(now=2.0 + menubar_state.HISTORY_FULL_SCAN_INTERVAL_S)

    assert calls == [0.0, 2.0, 2.0 + menubar_state.HISTORY_FULL_SCAN_INTERVAL_S]


def test_history_source_tracker_scans_every_time_without_fsevents(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_history_sources(monkeypatch, tmp_path)
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=False)
    calls = 0
    original_build = menubar_state._build_history_source_index

    def record_build(now: float) -> menubar_state.HistorySourceIndex:
        nonlocal calls
        calls += 1
        return original_build(now)

    monkeypatch.setattr(menubar_state, "_build_history_source_index", record_build)

    tracker.scan(now=0.0)
    tracker.scan(now=1.0)

    assert calls == 2


def test_history_source_tracker_detects_codex_compression(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    claude, sessions, archived = _patch_history_sources(monkeypatch, tmp_path)
    plain = sessions / "session.jsonl"
    compressed = sessions / "session.jsonl.zst"
    archived_log = archived / "archived.jsonl.zst"
    for path in (plain, archived_log, claude / "not-codec.jsonl.zst"):
        path.touch()
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    before = tracker.scan(now=0.0)
    assert set(before.codex_paths) == {plain, archived_log}
    assert before.claude_paths == ()

    plain.rename(compressed)
    tracker.record_changes({plain, compressed}, needs_full_scan=False)
    after = tracker.scan(now=1.0)
    assert set(after.codex_paths) == {compressed, archived_log}
    assert {path for path, _ in after.codex_rate_limit_candidates} == {compressed, archived_log}
    assert before.fingerprint != after.fingerprint


@pytest.mark.parametrize(
    ("root", "matching", "prefix_only"),
    [
        (
            PurePosixPath("/users/me/.codex/sessions"),
            PurePosixPath("/users/me/.codex/sessions/2026/session.jsonl"),
            PurePosixPath("/users/me/.codex/sessions-old/session.jsonl"),
        ),
        (
            PureWindowsPath("C:/Users/me/.codex/sessions"),
            PureWindowsPath("C:/Users/me/.codex/sessions/2026/session.jsonl"),
            PureWindowsPath("C:/Users/me/.codex/sessions-old/session.jsonl"),
        ),
    ],
)
def test_history_scan_matches_complete_path_parts(
    monkeypatch: pytest.MonkeyPatch,
    root: PurePosixPath | PureWindowsPath,
    matching: PurePosixPath | PureWindowsPath,
    prefix_only: PurePosixPath | PureWindowsPath,
) -> None:
    claude = root.parent / "claude-projects"
    archived = root.parent / "archived_sessions"
    matching_path = cast(Path, matching)
    roots = tuple(cast(Path, path) for path in (claude, root, archived))
    monkeypatch.setattr(menubar_state, "_history_directory_sources", lambda: roots)
    monkeypatch.setattr(menubar_state, "_history_file_sources", lambda: ())
    index = menubar_state.HistorySourceIndex(
        {
            cast(Path, prefix_only): (1_000_000_000, 10),
            matching_path: (2_000_000_000, 20),
        },
        0.0,
    )

    scan = menubar_state._history_scan_from_index(index)

    assert scan.fingerprint[1] == (str(root), 1, 2.0)
    assert scan.codex_paths == (matching_path,)
    assert scan.codex_rate_limit_candidates == ((matching_path, 2.0),)


def test_codex_stale_state_hides_fresh_data() -> None:
    now = datetime(2026, 1, 1, 1, 0, tzinfo=UTC)
    updated_at = (now - timedelta(seconds=900)).isoformat()

    assert menubar_state.codex_stale_state(updated_at, now.timestamp(), "en") is None


def test_codex_stale_state_uses_minutes_for_recent_stale_data() -> None:
    now = datetime(2026, 1, 1, 1, 0, tzinfo=UTC)
    updated_at = (now - timedelta(minutes=30)).isoformat()

    state = menubar_state.codex_stale_state(updated_at, now.timestamp(), "en")

    assert state is not None
    assert state["ageText"]


def test_codex_stale_state_uses_hours_for_old_stale_data() -> None:
    now = datetime(2026, 1, 1, 3, 0, tzinfo=UTC)
    updated_at = (now - timedelta(hours=2, minutes=30)).isoformat()

    state = menubar_state.codex_stale_state(updated_at, now.timestamp(), "en")

    assert state is not None
    assert state["ageText"]


def test_codex_stale_state_hides_missing_timestamp() -> None:
    now = datetime(2026, 1, 1, 1, 0, tzinfo=UTC).timestamp()

    assert menubar_state.codex_stale_state("", now, "en") is None


def test_codex_rows_hides_missing_session_and_uses_weekly_for_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=None,
            five_hour_resets_at=None,
            seven_day_pct=7.0,
            seven_day_resets_at=9_999_999_999.0,
            five_hour_window_minutes=None,
            seven_day_window_minutes=10080.0,
            model="gpt-test",
            updated_at="",
        ),
    )
    trackers = {
        "codex_session": BurnRateTracker(),
        "codex_weekly": BurnRateTracker(),
    }

    rows, menu_pct, _model, _stale, _credits = menubar_state.codex_rows(
        mock=False, language="en", burn_rate_trackers=trackers
    )

    assert rows[0].title == ""
    assert rows[1].title == "Weekly"
    assert menu_pct == 7.0
    assert not trackers["codex_session"]._samples


def test_codex_rows_menu_prefers_session_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=12.0,
            five_hour_resets_at=9_999_999_998.0,
            seven_day_pct=7.0,
            seven_day_resets_at=9_999_999_999.0,
            model="gpt-test",
            updated_at="",
        ),
    )
    trackers = {
        "codex_session": BurnRateTracker(),
        "codex_weekly": BurnRateTracker(),
    }

    _rows, menu_pct, _model, _stale, _credits = menubar_state.codex_rows(
        mock=False, language="en", burn_rate_trackers=trackers
    )

    assert menu_pct == 12.0


def test_history_load_error_state_none_when_no_reason() -> None:
    assert menubar_state.history_load_error_state(None, "en") is None


def test_history_load_error_state_localizes_reason() -> None:
    state = menubar_state.history_load_error_state("history_load_error_file", "en")

    assert state is not None
    assert state["reasonText"]


def test_file_event_refresh_decision_passes_through_outside_interval() -> None:
    decision = menubar_state.file_event_refresh_decision(130.0, 100.0, False)

    assert decision.refresh_now is True
    assert decision.trailing_delay is None


def test_file_event_refresh_decision_schedules_trailing_inside_interval() -> None:
    decision = menubar_state.file_event_refresh_decision(110.0, 100.0, False)

    assert decision.refresh_now is False
    assert decision.trailing_delay == 20.0


def test_file_event_refresh_decision_merges_into_existing_trailing() -> None:
    decision = menubar_state.file_event_refresh_decision(129.0, 100.0, True)

    assert decision.refresh_now is False
    assert decision.trailing_delay is None


def test_history_cache_reload_decision() -> None:
    fingerprint = (("history", 1, 10.0),)

    assert menubar_state.history_cache_needs_reload(None, fingerprint, has_cached_result=False)
    assert not menubar_state.history_cache_needs_reload(
        fingerprint, fingerprint, has_cached_result=True
    )
    assert menubar_state.history_cache_needs_reload(
        fingerprint, (("history", 2, 11.0),), has_cached_result=True
    )


def test_project_rows_for_windows_matches_window_boundaries() -> None:
    now = datetime.now(UTC).replace(microsecond=0)

    def entry(project: str, timestamp: datetime, tokens: int) -> UsageEntry:
        return UsageEntry(
            timestamp=timestamp,
            session_id=project,
            message_id=project,
            request_id=project,
            model="test",
            input_tokens=tokens,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=float(tokens),
            project=project,
        )

    rows = menubar_state.project_rows_for_windows(
        [
            entry("today", now, 4),
            entry("yesterday", now - timedelta(days=1), 5),
            entry("week", now - timedelta(days=2), 3),
            entry("month", now - timedelta(days=10), 2),
            entry("old", now - timedelta(days=40), 1),
        ],
        now=now,
    )
    rows_24h, rows_yesterday, rows_7d, rows_30d, rows_all = rows

    assert rows_24h == [("today", 4, 4.0)]
    assert rows_yesterday == [("yesterday", 5, 5.0)]
    assert rows_7d == [
        ("yesterday", 5, 5.0),
        ("today", 4, 4.0),
        ("week", 3, 3.0),
    ]
    assert rows_30d == [
        ("yesterday", 5, 5.0),
        ("today", 4, 4.0),
        ("week", 3, 3.0),
    ]
    assert rows_all == [
        ("yesterday", 5, 5.0),
        ("today", 4, 4.0),
        ("week", 3, 3.0),
    ]


@pytest.mark.parametrize("offset", [-60.0, 0.0, 30.0, 3600.0])
@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN", "ja", "ko"])
def test_quota_row_reset_display(offset: float, language: str) -> None:
    from usage_common.i18n import _t

    row = menubar_state._quota_row(
        "Session", 95.0, 1000.0 + offset, 1000.0, menubar_state.CLAUDE_COLOR, language
    )
    assert row.percent == 95.0  # Notifications continue to read the original value.
    assert row.display_percent == (0.0 if offset <= 0 else 95.0)
    assert row.percent_text == _t(language, "percent_used", value="0" if offset <= 0 else "95")
    assert not row.warning
    if offset <= 0:
        assert row.reset_text == _t(language, "reset_done")
    elif offset < 60:
        assert row.reset_text == _t(language, "reset_imminent")
    else:
        assert row.reset_text == _t(
            language, "reset_in", time=menubar_state.format_human_time(offset, language)
        )


@pytest.mark.parametrize("window_seconds", [None, 7 * 24 * 3600])
def test_reset_quota_row_cannot_warn(window_seconds: float | None) -> None:
    row = menubar_state._quota_row(
        "Weekly",
        100.0,
        999.0,
        1000.0,
        menubar_state.CLAUDE_COLOR,
        forecast_seconds=10.0,
        window_seconds=window_seconds,
    )
    assert row.display_percent == 0.0
    assert row.reset_text == "Reset"
    assert row.reset_text_compact == ""
    assert not row.warning


def test_display_reset_does_not_restore_notifications() -> None:
    from quota.notifications import QuotaNotifier

    notifier = QuotaNotifier()
    row = menubar_state._quota_row("Session", 100.0, 1001.0, 1000.0, menubar_state.CLAUDE_COLOR)
    notifier.update({"claude_session": (row.percent, row.available)})
    reset = menubar_state._quota_row("Session", 100.0, 1001.0, 1001.0, menubar_state.CLAUDE_COLOR)
    assert reset.display_percent == 0.0
    assert notifier.update({"claude_session": (reset.percent, reset.available)}) == []


def test_incremental_scan_snapshots_sources_once_and_preserves_index(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from unittest.mock import Mock

    claude, codex, _ = _patch_history_sources(monkeypatch, tmp_path)
    muse = tmp_path / "muse" / "2026" / "10" / "09" / "session" / "session.jsonl"
    muse.parent.mkdir(parents=True)
    muse.write_text("{}\n")
    monkeypatch.setattr(muse_loader, "MUSE_SESSIONS_DIR", tmp_path / "muse")
    dirty = codex / "one.jsonl"
    deleted = claude / "deleted.jsonl"
    for path in (dirty, deleted):
        path.write_text("{}\n")
    tracker = menubar_state.HistorySourceTracker(incremental_enabled=True)
    tracker.scan(now=0.0)
    deleted.unlink()
    dirty.write_text("{}\n{}\n")
    noise = tmp_path / "noise.jsonl"
    noise.write_text("{}\n")
    tracker.record_changes({dirty, deleted, noise})
    sources = Mock(wraps=menubar_state._history_file_sources)
    monkeypatch.setattr(menubar_state, "_history_file_sources", sources)
    incremental = tracker.scan(now=1.0)
    # scan(), update() and result assembly each take one snapshot, regardless of file count.
    assert sources.call_count == 3
    assert incremental == menubar_state.HistorySourceTracker().scan(now=1.0)
    assert dirty in incremental.codex_paths
    assert deleted not in incremental.claude_paths
    assert all(item[0] != str(noise) for item in incremental.fingerprint)


def test_file_event_at_eight_seconds_cannot_trigger_immediate_refresh() -> None:
    # :05 -> :13 in the supplied log cannot pass the ordinary file-event gate.
    decision = menubar_state.file_event_refresh_decision(73.0, 65.0, False)
    assert decision.refresh_now is False
    assert decision.trailing_delay == 22.0
    queued = menubar_state.file_event_refresh_decision(73.0, 65.0, True)
    assert queued.refresh_now is False
    assert queued.trailing_delay is None


def test_poll_refresh_is_independent_of_file_event_gate() -> None:
    import ast
    from types import SimpleNamespace

    # Compile only this PyObjC-free method; never import menubar.app in the sandbox.
    path = Path(__file__).resolve().parents[1] / "menubar" / "app.py"
    tree = ast.parse(path.read_text())
    delegate = next(
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "AppDelegate"
    )
    method = next(
        node
        for node in delegate.body
        if isinstance(node, ast.FunctionDef) and node.name == "timerFired_"
    )
    module = ast.Module(body=[method], type_ignores=[])
    calls: list[str] = []
    namespace = {
        "Any": object,
        "menubar_update": SimpleNamespace(on_poll_tick=lambda app: calls.append("update")),
    }
    exec(compile(module, str(path), "exec"), namespace)
    app = SimpleNamespace(
        _refresh=lambda: calls.append("refresh"),
    )
    from collections.abc import Callable

    cast(Callable[[object, object], None], namespace["timerFired_"])(app, None)
    assert calls == ["refresh", "update"]


@pytest.mark.parametrize("failure", ["swallowed", "raised"])
def test_history_entries_retry_after_read_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    import json
    from types import SimpleNamespace

    from loaders import history_loader

    path = tmp_path / "session.jsonl"
    path.write_text(
        json.dumps(
            {
                "type": "assistant",
                "timestamp": "2026-10-09T00:00:00Z",
                "sessionId": "session-a",
                "requestId": "req-a",
                "message": {
                    "id": "msg-a",
                    "model": "claude-sonnet-4-5",
                    "usage": {"input_tokens": 10, "output_tokens": 118},
                },
            }
        )
        + "\n"
    )
    monkeypatch.setattr(history_loader, "HISTORY_CACHE_PATH", tmp_path / "cache.json")
    monkeypatch.setattr(history_loader, "_claude_projects_dirs", lambda: [tmp_path])
    for loader in (codex_loader, grok_loader, muse_loader):
        monkeypatch.setattr(loader, "load_entries", lambda **kwargs: [])
    scan = menubar_state.HistorySourceScan(
        ((str(path), path.stat().st_size, path.stat().st_mtime),), (path,), ()
    )
    app = SimpleNamespace(
        mock=False,
        _history_entries_cache=None,
        _history_entries_cache_fingerprint=None,
        _history_load_error_key=None,
    )
    attempts = 0
    original = Path.open

    def transient_lock(self: Path, *args: Any, **kwargs: Any) -> Any:
        nonlocal attempts
        if self == path:
            attempts += 1
            if attempts == 1:
                raise PermissionError("temporary file lock")
        return original(self, *args, **kwargs)

    if failure == "swallowed":
        monkeypatch.setattr(Path, "open", transient_lock)
    else:
        load = history_loader.load_entries

        def raising_load(**kwargs: Any) -> list[UsageEntry]:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise PermissionError("temporary file lock")
            return load(**kwargs)

        monkeypatch.setattr(menubar_state, "load_entries", raising_load)
    assert menubar_state.app_load_history_entries(app, scan=scan) == []
    assert app._history_entries_cache is None
    assert app._history_entries_cache_fingerprint is None
    assert (app._history_load_error_key is None) == (failure == "swallowed")
    second = menubar_state.app_load_history_entries(app, scan=scan)
    assert [entry.total_tokens for entry in second] == [128]
    assert attempts == 2
    assert app._history_entries_cache == second
    assert menubar_state.app_load_history_entries(app, scan=scan) == second
    assert attempts == 2


@pytest.mark.parametrize("failed_loader", ["claude", "codex", "grok", "muse"])
def test_history_exception_returns_partial_entries_without_caching(
    monkeypatch: pytest.MonkeyPatch, failed_loader: str
) -> None:
    from types import SimpleNamespace

    entry = UsageEntry(
        timestamp=datetime(2026, 10, 9, tzinfo=UTC),
        session_id="ok",
        message_id="ok",
        request_id="",
        model="test",
        input_tokens=128,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=None,
        project="test",
    )
    attempts: dict[str, int] = {}

    def load(name: str) -> Callable[..., list[UsageEntry]]:
        def loader(**kwargs: Any) -> list[UsageEntry]:
            attempts[name] = attempts.get(name, 0) + 1
            if name == failed_loader and attempts[name] == 1:
                raise OSError("temporary read failure")
            return [entry]

        return loader

    monkeypatch.setattr(menubar_state, "load_entries", load("claude"))
    for name, module in [("codex", codex_loader), ("grok", grok_loader), ("muse", muse_loader)]:
        monkeypatch.setattr(module, "load_entries", load(name))
    app = SimpleNamespace(
        mock=False,
        _history_entries_cache=[],
        _history_entries_cache_fingerprint=(("old", 0, 0.0),),
        _history_load_error_key=None,
    )
    scan = menubar_state.HistorySourceScan((("new", 0, 0.0),), (), ())
    assert menubar_state.app_load_history_entries(app, scan=scan) == [entry] * 3
    assert app._history_entries_cache == []
    assert app._history_entries_cache_fingerprint == (("old", 0, 0.0),)
    assert menubar_state.app_load_history_entries(app, scan=scan) == [entry] * 4
    assert app._history_entries_cache == [entry] * 4
    assert attempts == dict.fromkeys(["claude", "codex", "grok", "muse"], 2)


def test_today_breakdown_uses_cached_loader_sources_and_omits_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = UsageEntry(
        timestamp=datetime.now(tz=UTC),
        session_id="session",
        message_id="message",
        request_id="request",
        model="claude-sonnet-4-5",
        input_tokens=280_100_000,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="test",
    )
    # All loaders can be handed the same model name. The provider is the loader.
    monkeypatch.setattr(menubar_state, "load_entries", lambda **kwargs: [entry])
    monkeypatch.setattr(
        codex_loader, "load_entries", lambda **kwargs: [replace(entry, input_tokens=3_900)]
    )
    monkeypatch.setattr(
        grok_loader,
        "load_entries",
        lambda **kwargs: [
            replace(entry, input_tokens=0),
            replace(entry, timestamp=entry.timestamp - timedelta(days=1)),
        ],
    )
    monkeypatch.setattr(muse_loader, "load_entries", lambda **kwargs: [])
    app = SimpleNamespace(
        mock=False,
        _history_entries_cache=None,
        _history_entries_cache_fingerprint=None,
        _history_load_error_key=None,
    )
    scan = menubar_state.HistorySourceScan((), (), ())
    fresh = menubar_state.app_load_history_entries(app, scan=scan)
    cached = menubar_state.app_load_history_entries(app, scan=scan)
    assert cached == fresh
    assert cached is not fresh
    state = menubar_state._empty_state()
    state.today_total, state.today_by_service = menubar_state._today_usage(entries=cached)
    assert state.today_total == menubar_state._today_total(entries=fresh)
    assert state.today_total == menubar_state.PeriodTotal(tokens=280_103_900, cost=0.03)
    today = cast(dict[str, Any], _state_payload(state)["footer"])["today"]
    assert sum(row["tokens"] for row in today["byService"]) == state.today_total.tokens
    assert today["byService"] == [
        {"card": "claude", "tokens": 280_100_000, "tokensText": "280.1M"},
        {"card": "codex", "tokens": 3_900, "tokensText": "3.9K"},
    ]


def test_mock_today_breakdown_sums_to_unchanged_total() -> None:
    total, services = menubar_state._today_usage(mock=True)
    assert total == menubar_state.PeriodTotal(tokens=50_193_442, cost=45.20)
    assert len(services) > 1
    assert sum(tokens for _, tokens in services) == total.tokens


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="requires time.tzset")
@pytest.mark.parametrize(
    ("now", "timestamp"),
    [
        ("2026-11-01T12:00:00-05:00", "2026-11-01T00:30:00-04:00"),
        ("2026-03-08T12:00:00-04:00", "2026-03-08T00:30:00-05:00"),
    ],
)
def test_project_rows_today_uses_dst_midnight(
    monkeypatch: pytest.MonkeyPatch, now: str, timestamp: str
) -> None:
    entry = UsageEntry(
        timestamp=datetime.fromisoformat(timestamp),
        session_id="session",
        message_id="message",
        request_id="request",
        model="test",
        input_tokens=100,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=1.0,
        project="today",
    )
    try:
        with monkeypatch.context() as local:
            local.setenv("TZ", "America/New_York")
            if hasattr(time, "tzset"):
                time.tzset()
            rows = menubar_state.project_rows_for_windows([entry], now=datetime.fromisoformat(now))
            assert rows[0] == [("today", 100, 1.0)]
            assert rows[1] == []
    finally:
        if hasattr(time, "tzset"):
            time.tzset()
