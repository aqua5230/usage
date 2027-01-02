# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from loaders import agy_loader, codex_loader
from panels import activity as panel_activity
from usage_common import ai_activity

NOW = 1_798_000_000.0


@pytest.fixture(autouse=True)
def session_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(ai_activity, "CLAUDE_SESSIONS_DIR", tmp_path / "claude")
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / "codex")
    monkeypatch.setattr(agy_loader, "AGY_SESSIONS_DIR", tmp_path / "agy")
    monkeypatch.setattr(agy_loader, "AGY_APP_SESSIONS_DIR", tmp_path / "agy-app")
    monkeypatch.setattr(ai_activity, "time", SimpleNamespace(time=lambda: NOW))


def test_missing_sources_clear_previous_activity() -> None:
    previous = dict.fromkeys(("claude", "codex", "agy"), True)
    assert ai_activity.read_activity(previous) == dict.fromkeys(previous, False)


@pytest.mark.parametrize(
    ("status", "live", "expected"),
    [("busy", True, True), ("busy", False, False), ("waiting", True, False)],
)
def test_claude_activity(
    monkeypatch: pytest.MonkeyPatch, status: str, live: bool, expected: bool
) -> None:
    monkeypatch.setattr(ai_activity, "sys", SimpleNamespace(platform="darwin"))
    kill = Mock(side_effect=None if live else ProcessLookupError)
    monkeypatch.setattr(os, "kill", kill)
    directory = ai_activity.CLAUDE_SESSIONS_DIR
    directory.mkdir()
    (directory / "42.key").write_text("ignored", encoding="utf-8")
    (directory / "42.json").write_text(json.dumps({"pid": 42, "status": status}), encoding="utf-8")
    assert ai_activity.read_activity({"claude": True})["claude"] is expected
    if status == "busy":
        kill.assert_called_once_with(42, 0)
    else:
        kill.assert_not_called()


def test_claude_bad_json_keeps_previous_activity() -> None:
    directory = ai_activity.CLAUDE_SESSIONS_DIR
    directory.mkdir()
    (directory / "42.json").write_text("{", encoding="utf-8")
    assert ai_activity.read_activity({"claude": True})["claude"] is True
    assert ai_activity.read_activity({"claude": False})["claude"] is False


def test_claude_bad_file_does_not_hide_a_busy_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ai_activity, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(os, "kill", Mock())
    directory = ai_activity.CLAUDE_SESSIONS_DIR
    directory.mkdir()
    (directory / "1.json").write_text("{", encoding="utf-8")
    (directory / "2.json").write_text(json.dumps({"pid": 2, "status": "busy"}), encoding="utf-8")
    assert ai_activity.read_activity({"claude": False})["claude"] is True


@pytest.mark.parametrize(("age", "expected"), [(30, True), (1801, False)])
def test_claude_windows_uses_recent_status(
    monkeypatch: pytest.MonkeyPatch, age: int, expected: bool
) -> None:
    monkeypatch.setattr(ai_activity, "sys", SimpleNamespace(platform="win32"))
    kill = Mock()
    monkeypatch.setattr(os, "kill", kill)
    directory = ai_activity.CLAUDE_SESSIONS_DIR
    directory.mkdir()
    (directory / "42.json").write_text(
        json.dumps({"pid": 42, "status": "busy", "statusUpdatedAt": (NOW - age) * 1000}),
        encoding="utf-8",
    )
    assert ai_activity.read_activity({})["claude"] is expected
    kill.assert_not_called()


def _event(kind: str) -> bytes:
    return json.dumps({"type": "event_msg", "payload": {"type": kind}}).encode() + b"\n"


@pytest.mark.parametrize(
    ("days_ago", "age", "events", "expected"),
    [
        (0, 0, ("task_started",), True),
        (1, 0, ("task_started",), True),
        (2, 0, ("task_started",), False),
        (0, 1801, ("task_started",), False),
        (0, 0, ("task_started", "task_complete"), False),
        (0, 0, ("task_started", "turn_aborted"), False),
        (0, 0, ("task_started", "task_complete", "task_started"), True),
    ],
)
def test_codex_activity(days_ago: int, age: int, events: tuple[str, ...], expected: bool) -> None:
    day = date.fromtimestamp(NOW) - timedelta(days=days_ago)
    directory = codex_loader.SESSIONS_DIR / f"{day:%Y/%m/%d}"
    directory.mkdir(parents=True)
    path = directory / "rollout.jsonl"
    path.write_bytes(b"x" * (300 * 1024) + b"\n" + b"".join(map(_event, events)))
    os.utime(path, (NOW - age, NOW - age))
    (directory / "ignored.jsonl.zst").write_bytes(_event("task_started"))
    assert ai_activity.read_activity({"codex": not expected})["codex"] is expected


@pytest.mark.parametrize(
    ("event", "previous", "expected"),
    [("task_started", False, True), ("task_complete", True, False), (None, True, True)],
)
def test_codex_bad_file_preserves_other_activity_results(
    event: str | None, previous: bool, expected: bool
) -> None:
    directory = codex_loader.SESSIONS_DIR / f"{date.fromtimestamp(NOW):%Y/%m/%d}"
    directory.mkdir(parents=True)
    broken = directory / "broken.jsonl"
    broken.write_bytes(b'{"type":')
    os.utime(broken, (NOW, NOW))
    if event is not None:
        valid = directory / "valid.jsonl"
        valid.write_bytes(_event(event))
        os.utime(valid, (NOW, NOW))
    assert ai_activity.read_activity({"codex": previous})["codex"] is expected


@pytest.mark.parametrize(("padding", "expected"), [(300 * 1024, True), (0, False)])
def test_codex_long_task_without_events_in_tail(padding: int, expected: bool) -> None:
    # task_complete is always the last line, so a big tail with no task event is mid-task.
    day = date.fromtimestamp(NOW)
    directory = codex_loader.SESSIONS_DIR / f"{day:%Y/%m/%d}"
    directory.mkdir(parents=True)
    path = directory / "rollout.jsonl"
    other = json.dumps({"type": "response_item", "payload": {"type": "message"}}) + "\n"
    path.write_text(other * (padding // len(other) + 1), encoding="utf-8")
    os.utime(path, (NOW, NOW))
    assert ai_activity.read_activity({"codex": not expected})["codex"] is expected


def test_codex_unchanged_rollout_is_not_reread(monkeypatch: pytest.MonkeyPatch) -> None:
    day = date.fromtimestamp(NOW)
    directory = codex_loader.SESSIONS_DIR / f"{day:%Y/%m/%d}"
    directory.mkdir(parents=True)
    path = directory / "rollout.jsonl"
    path.write_bytes(_event("task_started"))
    os.utime(path, (NOW, NOW))
    read = Mock(wraps=ai_activity._codex_session_busy)
    monkeypatch.setattr(ai_activity, "_codex_session_busy", read)
    assert ai_activity.read_activity({})["codex"] is True
    assert ai_activity.read_activity({})["codex"] is True
    assert read.call_count == 1
    path.write_bytes(_event("task_started") + _event("task_complete"))
    os.utime(path, (NOW, NOW))
    assert ai_activity.read_activity({})["codex"] is False
    assert read.call_count == 2


def _make_steps(connection: sqlite3.Connection, status: int, step_type: int = 15) -> None:
    connection.execute("CREATE TABLE steps (idx INTEGER, step_type INTEGER, status INTEGER)")
    connection.executemany(
        "INSERT INTO steps VALUES (?, ?, ?)", [(1, step_type, status), (0, 14, 3)]
    )
    connection.commit()


@pytest.mark.parametrize(
    ("status", "step_type", "age", "expected"),
    [
        (8, 15, 0, True),
        (3, 15, 0, False),
        (8, 15, 601, False),
        # A finished tool step or user turn is followed by the model's next step.
        (3, 132, 0, True),
        (3, 14, 0, True),
    ],
)
def test_agy_activity(status: int, step_type: int, age: int, expected: bool) -> None:
    directory = agy_loader.AGY_APP_SESSIONS_DIR
    directory.mkdir()
    path = directory / "session.db"
    with closing(sqlite3.connect(path)) as connection:
        _make_steps(connection, status, step_type)
    os.utime(path, (NOW - age, NOW - age))
    if age:
        shm = path.with_suffix(".db-shm")
        shm.touch()
        os.utime(shm, (NOW, NOW))
    assert ai_activity.read_activity({"agy": not expected})["agy"] is expected


def test_agy_reads_latest_step_from_wal(monkeypatch: pytest.MonkeyPatch) -> None:
    directory = agy_loader.AGY_SESSIONS_DIR
    directory.mkdir()
    path = directory / "session.db"
    connect = sqlite3.connect
    with closing(connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        _make_steps(writer, 3)
        writer.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        writer.execute("INSERT INTO steps VALUES (2, 15, 8)")
        writer.commit()
        os.utime(path, (NOW - 601, NOW - 601))
        os.utime(path.with_suffix(".db-wal"), (NOW, NOW))
        reader = Mock(side_effect=connect)
        monkeypatch.setattr(sqlite3, "connect", reader)
        assert ai_activity.read_activity({})["agy"] is True
        reader.assert_called_once_with(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=0)


def test_agy_ignores_empty_wal_touched_by_readers() -> None:
    # Opening a conversation recreates an empty WAL with a fresh mtime; an old
    # interrupted conversation must not look busy because of that.
    directory = agy_loader.AGY_SESSIONS_DIR
    directory.mkdir()
    path = directory / "session.db"
    with closing(sqlite3.connect(path)) as connection:
        _make_steps(connection, 3, 132)
    os.utime(path, (NOW - 601, NOW - 601))
    wal = path.with_suffix(".db-wal")
    wal.touch()
    os.utime(wal, (NOW, NOW))
    assert ai_activity.read_activity({"agy": True})["agy"] is False


def test_agy_open_failure_keeps_previous_activity(monkeypatch: pytest.MonkeyPatch) -> None:
    directory = agy_loader.AGY_SESSIONS_DIR
    directory.mkdir()
    path = directory / "session.db"
    with closing(sqlite3.connect(path)) as connection:
        _make_steps(connection, 8)
    os.utime(path, (NOW, NOW))
    connect = Mock(side_effect=sqlite3.OperationalError("unable to open database file"))
    monkeypatch.setattr(sqlite3, "connect", connect)
    assert ai_activity.read_activity({"agy": True})["agy"] is True
    assert ai_activity.read_activity({"agy": False})["agy"] is False
    assert connect.call_count == 2


def test_polling_pushes_changes_and_replays_on_request(monkeypatch: pytest.MonkeyPatch) -> None:
    timers: list[Mock] = []
    ui_queue: list[Callable[[], None]] = []

    def timer(delay: float, run: Callable[..., None], args: tuple[object, ...]) -> Mock:
        pending = Mock(delay=delay, run=lambda: run(*args))
        timers.append(pending)
        return pending

    monkeypatch.setattr(threading, "Timer", timer)
    idle = dict.fromkeys(("claude", "codex", "agy"), False)
    busy = {**idle, "claude": True}
    scan = Mock(side_effect=[idle, busy, busy, idle, busy])
    monkeypatch.setattr(panel_activity, "read_activity", scan)
    push = Mock()
    poller = panel_activity.PanelActivity(ui_queue.append, push)

    poller.start()
    assert timers[0].delay == 0
    for expected_push_count in (0, 1, 1):
        before = push.call_count
        timers[-1].run()
        assert push.call_count == before
        ui_queue.pop(0)()
        assert push.call_count == expected_push_count
        assert timers[-1].delay == 1.5

    busy_script = f"window.usageSetActivity && window.usageSetActivity({json.dumps(busy)})"
    push.assert_called_once_with(busy_script)
    poller.replay()
    assert push.call_args.args == (busy_script,)
    timers[-1].run()
    ui_queue.pop(0)()
    assert push.call_args.args == (
        f"window.usageSetActivity && window.usageSetActivity({json.dumps(idle)})",
    )
    timers[-1].run()
    poller.stop()
    timers[-1].cancel.assert_called_once_with()
    ui_queue.pop(0)()
    assert push.call_count == 3
    timers[-1].run()
    assert scan.call_count == 5


def test_panel_core_sets_and_clears_activity(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    panels = Path(__file__).resolve().parents[1] / "assets" / "panels"
    core = (panels / "panel_core.js").read_text(encoding="utf-8")
    start = core.index("const activityStyle")
    end = core.index("\n    };", core.index("window.usageSetActivity", start)) + len("\n    };")
    script = tmp_path / "panel_activity.cjs"
    script.write_text(
        r"""
const assert = require('node:assert/strict');
const styles = [];
function card() {
  const attributes = new Map();
  return {
    attributes,
    setAttribute(name, value) { attributes.set(name, value); },
    removeAttribute(name) { attributes.delete(name); },
  };
}
const claude = [card(), card()];
const codex = [card()];
const cards = { claude, codex };
const window = {};
const document = {
  createElement: () => ({}),
  head: { appendChild: style => styles.push(style.textContent) },
  querySelectorAll: selector => cards[selector.match(/data-card="(\w+)"/)[1]] || [],
};
"""
        + core[start:end]
        + r"""
window.usageSetActivity({ claude: true, codex: false, agy: true });
for (const card of claude) assert.equal(card.attributes.get('data-activity'), 'busy');
assert.equal(codex[0].attributes.has('data-activity'), false);
window.usageSetActivity({ claude: false, codex: true });
for (const card of claude) assert.equal(card.attributes.has('data-activity'), false);
assert.equal(codex[0].attributes.get('data-activity'), 'busy');
assert.equal(styles.length, 1);
assert.match(styles[0], /html\.usage-idle[\s\S]*animation-play-state: running !important/);
assert.match(styles[0], /prefers-reduced-motion: reduce[\s\S]*animation: none/);
""",
        encoding="utf-8",
    )
    subprocess.run(
        [node, str(script)], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    templates = [
        path
        for path in panels.glob("*.html")
        if "{{CORE_SCRIPT}}" in path.read_text(encoding="utf-8")
    ]
    assert len(templates) == 25
