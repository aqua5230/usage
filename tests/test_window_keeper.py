# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

import quota.window_keeper as window_keeper
from loaders import claude_usage


def test_run_claude_ping_skips_user_hooks(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    captured: dict[str, object] = {}
    settings_path = tmp_path / "keeper" / "claude_settings.json"

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(window_keeper, "KEEPER_CLAUDE_SETTINGS_PATH", settings_path)

    window_keeper._run_claude_ping("/fake/claude")

    assert captured["command"] == [
        "/fake/claude",
        "-p",
        "ok",
        "--model",
        "haiku",
        "--output-format",
        "stream-json",
        "--verbose",
        "--settings",
        str(settings_path),
        "--tools",
        "",
        "--strict-mcp-config",
        "--no-session-persistence",
    ]
    assert settings_path.is_file()
    assert json.loads(settings_path.read_text(encoding="utf-8")) == {"disableAllHooks": True}
    assert captured["stdin"] is subprocess.DEVNULL
    assert captured["capture_output"] is True
    assert captured["encoding"] == "utf-8"
    assert captured["timeout"] == window_keeper.PING_TIMEOUT_SECONDS


def _stream(*messages: dict[str, Any]) -> str:
    return "\n".join(json.dumps(message) for message in messages) + "\n"


def test_ping_worker_keeps_server_evidence(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    limit = {"status": "allowed", "resetsAt": 1797000000, "rateLimitType": "five_hour"}
    stdout = _stream(
        {"type": "system", "subtype": "init", "model": "claude-haiku", "apiKeySource": "none"},
        {"type": "rate_limit_event", "rate_limit_info": limit},
        {"type": "result", "is_error": False, "result": "ok", "modelUsage": {"claude-haiku": {}}},
    )
    monkeypatch.setattr(window_keeper, "_resolve_claude_bin", lambda: "/fake/claude")
    monkeypatch.setattr(
        window_keeper,
        "_run_claude_ping",
        lambda binary: subprocess.CompletedProcess([binary], 0, stdout, ""),
    )
    assert window_keeper._try_acquire()

    window_keeper._ping_worker(time.time())

    state = json.loads(isolated_state.read_text(encoding="utf-8"))
    assert state["last_result"] == "ok"
    evidence = state["last_ping_evidence"]
    assert evidence["rate_limits"] == [limit]
    assert evidence["model"] == "claude-haiku"
    assert evidence["api_key_source"] == "none"
    assert evidence["model_usage"] == {"claude-haiku": {}}


def test_ping_worker_failure_detail_is_reply_text(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    stdout = _stream({"type": "result", "is_error": True, "result": "Not logged in"})
    monkeypatch.setattr(window_keeper, "_resolve_claude_bin", lambda: "/fake/claude")
    monkeypatch.setattr(
        window_keeper,
        "_run_claude_ping",
        lambda binary: subprocess.CompletedProcess([binary], 1, stdout, ""),
    )
    assert window_keeper._try_acquire()

    window_keeper._ping_worker(time.time())

    state = json.loads(isolated_state.read_text(encoding="utf-8"))
    assert state["last_error_detail"] == "exit 1: Not logged in"
    assert state["last_ping_evidence"]["is_error"] is True


def test_resolve_claude_bin_uses_windows_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(os.path, "expanduser", lambda path: f"/fake/{Path(path).name}")
    monkeypatch.setattr(os.path, "isfile", lambda path: path == "/fake/claude.exe")
    monkeypatch.setattr(os, "access", lambda *_: True)

    assert window_keeper._resolve_claude_bin() == "/fake/claude.exe"


class _SyncThread:
    """Stand-in for threading.Thread that runs the target synchronously.

    Lets tests assert deterministically on what ``maybe_ping`` dispatched,
    without racing a real daemon thread.
    """

    instances: list[_SyncThread] = []

    def __init__(
        self,
        target: Any = None,
        args: tuple[Any, ...] = (),
        daemon: bool = False,
    ) -> None:
        self.target = target
        self.args = args
        self.daemon = daemon
        self.started = False
        _SyncThread.instances.append(self)

    def start(self) -> None:
        self.started = True
        if self.target is not None:
            self.target(*self.args)


@pytest.fixture
def isolated_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    state_path = tmp_path / "window_keeper.json"
    monkeypatch.setattr(window_keeper, "WINDOW_KEEPER_STATE_PATH", state_path)
    monkeypatch.setattr(window_keeper, "_ping_in_flight", False)
    _SyncThread.instances.clear()
    monkeypatch.setattr(threading, "Thread", _SyncThread)
    return state_path


# --- should_ping (pure gate) ---


EXPIRED = -(window_keeper.PING_EXPIRY_GRACE_SECONDS + 1)


def test_should_ping_disabled() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now + EXPIRED,
            enabled=False,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=0.0,
            data_source="hook",
        )
        is False
    )


def test_should_ping_window_still_running() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now + 3600,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=50.0,
            data_source="hook",
        )
        is False
    )


def test_should_ping_missing_reset_at() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            None,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=0.0,
            data_source="hook",
        )
        is False
    )


def test_should_ping_rejects_already_handled_boundary() -> None:
    now = time.time()
    reset_at = now + EXPIRED
    assert (
        window_keeper.should_ping(
            now,
            reset_at,
            enabled=True,
            last_pinged_reset_at=reset_at,
            last_ping_at=now - 60,
            current_percent=0.0,
            data_source="hook",
        )
        is False
    )


def test_should_ping_fires_for_new_boundary_despite_recent_ping() -> None:
    now = time.time()
    previous_reset_at = now - 10 * 60
    assert (
        window_keeper.should_ping(
            now,
            now + EXPIRED,
            enabled=True,
            last_pinged_reset_at=previous_reset_at,
            last_ping_at=now - 60,
            current_percent=0.0,
            data_source="hook",
        )
        is True
    )


def test_should_ping_fires_with_no_prior_ping() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now + EXPIRED,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=0.0,
            data_source="hook",
        )
        is True
    )


def test_should_ping_within_grace_period_not_yet_expired() -> None:
    # A resets_at only a few seconds in the past looks like it could be the
    # "default to now" placeholder a fallback data source emits — must not fire.
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now - 5,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=0.0,
            data_source="hook",
        )
        is False
    )


def test_should_ping_ignores_non_hook_source() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now + EXPIRED,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=0.0,
            data_source="claude-json",
        )
        is False
    )


def test_should_ping_missing_percent() -> None:
    now = time.time()
    assert (
        window_keeper.should_ping(
            now,
            now + EXPIRED,
            enabled=True,
            last_pinged_reset_at=None,
            last_ping_at=None,
            current_percent=None,
            data_source="hook",
        )
        is False
    )


def test_should_ping_stale_boundary_after_cooldown() -> None:
    now = time.time()
    reset_at = now + EXPIRED
    assert (
        window_keeper.should_ping(
            now,
            reset_at,
            enabled=True,
            last_pinged_reset_at=reset_at,
            last_ping_at=now - window_keeper.PING_COOLDOWN_SECONDS,
            current_percent=0.0,
            data_source="hook",
        )
        is True
    )


# --- state file read/write ---


def test_load_ping_state_missing_file(isolated_state: Path) -> None:
    assert window_keeper._load_ping_state() == (None, None)


def test_save_and_load_ping_state_roundtrip(isolated_state: Path) -> None:
    window_keeper._save_ping_state(12345.5, 12346.5)
    assert window_keeper._load_ping_state() == (12345.5, 12346.5)
    payload = json.loads(isolated_state.read_text(encoding="utf-8"))
    assert payload == {
        "last_pinged_reset_at": 12345.5,
        "last_ping_at": 12346.5,
    }


def test_save_ping_state_cleans_temp_file_when_replace_fails(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    def fail_replace(*_: object) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", fail_replace)
    window_keeper._save_ping_state(12345.5, 12346.5)

    assert isolated_state.exists() is False
    assert list(isolated_state.parent.glob("*.tmp")) == []


def test_load_ping_state_corrupt_json(isolated_state: Path) -> None:
    isolated_state.write_text("not json at all", encoding="utf-8")
    assert window_keeper._load_ping_state() == (None, None)


def test_load_ping_state_non_utf8(isolated_state: Path) -> None:
    isolated_state.write_bytes(b"\xff\xfe\x00bad")
    assert window_keeper._load_ping_state() == (None, None)


def test_load_ping_state_rejects_non_numeric(isolated_state: Path) -> None:
    isolated_state.write_text(json.dumps({"last_pinged_reset_at": "soon"}), encoding="utf-8")
    assert window_keeper._load_ping_state() == (None, None)


def test_load_ping_state_accepts_legacy_last_ping_at(isolated_state: Path) -> None:
    isolated_state.write_text(json.dumps({"last_ping_at": 12345.5}), encoding="utf-8")
    assert window_keeper._load_ping_state() == (None, 12345.5)


def test_load_ping_state_accepts_old_reset_only_state(isolated_state: Path) -> None:
    isolated_state.write_text(json.dumps({"last_pinged_reset_at": 12345.5}), encoding="utf-8")
    assert window_keeper._load_ping_state() == (12345.5, None)


# --- maybe_ping (integration) ---


def _arm_successful_ping(monkeypatch: pytest.MonkeyPatch, *, enabled: bool = True) -> list[str]:
    """Wire every I/O collaborator to fakes so maybe_ping runs hermetically."""
    calls: list[str] = []
    monkeypatch.setattr(window_keeper, "_window_keeper_enabled", lambda: enabled)
    monkeypatch.setattr(window_keeper, "_resolve_claude_bin", lambda: "/fake/claude")

    def fake_run(claude_bin: str) -> None:
        calls.append(claude_bin)

    monkeypatch.setattr(window_keeper, "_run_claude_ping", fake_run)
    return calls


def test_maybe_ping_fires_when_conditions_met(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    # Expired window, no prior ping on disk.
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED, current_percent=0.0, data_source="hook", mock=False
    )

    assert calls == ["/fake/claude"]
    # The expired reset boundary is stamped at dispatch even though subprocess
    # "ran" synchronously.
    saved_reset_at, saved_ping_at = window_keeper._load_ping_state()
    assert saved_reset_at == now + EXPIRED
    assert saved_ping_at == pytest.approx(now)
    assert len(_SyncThread.instances) == 1
    assert _SyncThread.instances[0].started is True


def test_maybe_ping_mock_is_noop(monkeypatch: pytest.MonkeyPatch, isolated_state: Path) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED, current_percent=0.0, data_source="hook", mock=True
    )

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


def test_maybe_ping_disabled_is_noop(monkeypatch: pytest.MonkeyPatch, isolated_state: Path) -> None:
    # Opt-in switch is OFF — must not read/write state, must not spawn a thread.
    calls = _arm_successful_ping(monkeypatch, enabled=False)
    monkeypatch.setattr(
        window_keeper,
        "_load_ping_state",
        lambda: pytest.fail("disabled keeper read its state file"),
    )
    now = time.time()
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED, current_percent=0.0, data_source="hook", mock=False
    )

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


def test_maybe_ping_skips_when_window_still_running(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    window_keeper.maybe_ping(
        current_reset_at=now + 3600, current_percent=50.0, data_source="hook", mock=False
    )

    assert calls == []
    assert json.loads(isolated_state.read_text(encoding="utf-8")) == {
        "last_seen_reset_at": now + 3600
    }
    assert _SyncThread.instances == []


def test_maybe_ping_recalls_window_dropped_after_expiry(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    # Claude Code stops sending five_hour once it expires; the hook drops the
    # cached copy, so the reader reports no window at all.
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    reset_at = now + EXPIRED
    isolated_state.write_text(json.dumps({"last_seen_reset_at": reset_at}), encoding="utf-8")
    # The reader stamps a missing reset with parse time.
    window_keeper.maybe_ping(
        current_reset_at=time.time(), current_percent=None, data_source="hook", mock=False
    )

    assert calls == ["/fake/claude"]
    assert window_keeper._load_ping_state()[0] == reset_at


def test_maybe_ping_never_reported_window_stays_unarmed(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    # Plans without a 5-hour limit never report a reset to remember.
    calls = _arm_successful_ping(monkeypatch)
    # The reader stamps a missing reset with parse time.
    window_keeper.maybe_ping(
        current_reset_at=time.time(), current_percent=None, data_source="hook", mock=False
    )

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


@pytest.mark.parametrize(
    "reset_fields",
    [
        {},
        {"resets_at": None},
        {"resets_at": "invalid"},
        {"resets_at": float("nan")},
        {"resets_at": float("inf")},
    ],
)
def test_missing_original_reset_never_arms_keeper(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path, reset_fields: dict[str, object]
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = 1_800_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    snapshot = claude_usage._build_snapshot(
        {"rate_limits": {"five_hour": {"used_percentage": 25, **reset_fields}}}
    )
    assert snapshot is not None
    assert snapshot.current_percent == 25
    assert snapshot.current_reset_at is None
    window_keeper.maybe_ping(
        snapshot.current_reset_at, snapshot.current_percent, snapshot.data_source, False
    )
    assert not isolated_state.exists()

    monkeypatch.setattr(time, "time", lambda: now + 180)
    absent = claude_usage._build_snapshot(
        {"rate_limits": {"seven_day": {"used_percentage": 20, "resets_at": now + 86400}}}
    )
    assert absent is not None
    reset_at, percent = window_keeper._recall_expired_window(
        {}, absent.current_reset_at, absent.current_percent, absent.data_source
    )
    assert not window_keeper.should_ping(now + 180, reset_at, True, None, None, percent, "hook")
    window_keeper.maybe_ping(reset_at, percent, "hook", False)
    assert calls == []
    assert _SyncThread.instances == []
    assert not isolated_state.exists()


def test_maybe_ping_deduplicates_same_boundary(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    reset_at = now + EXPIRED
    window_keeper._save_ping_state(reset_at, now - 60)
    window_keeper.maybe_ping(
        current_reset_at=reset_at, current_percent=0.0, data_source="hook", mock=False
    )

    assert calls == []
    # State file untouched beyond the seed we wrote.
    assert window_keeper._load_ping_state() == (reset_at, now - 60)
    assert _SyncThread.instances == []


def test_maybe_ping_new_boundary_ignores_dispatch_time_drift(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    new_reset_at = now + EXPIRED
    previous_reset_at = new_reset_at - 5 * 3600
    # Even if the previous ping was dispatched late, deduplication is tied to
    # its true boundary, so this newly expired boundary must still fire.
    window_keeper._save_ping_state(previous_reset_at, now - 60)

    window_keeper.maybe_ping(
        current_reset_at=new_reset_at,
        current_percent=0.0,
        data_source="hook",
        mock=False,
    )

    assert calls == ["/fake/claude"]
    saved_reset_at, saved_ping_at = window_keeper._load_ping_state()
    assert saved_reset_at == new_reset_at
    assert saved_ping_at == pytest.approx(now)
    assert len(_SyncThread.instances) == 1


def test_maybe_ping_old_reset_only_state_allows_same_boundary(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    reset_at = now + EXPIRED
    isolated_state.write_text(json.dumps({"last_pinged_reset_at": reset_at}), encoding="utf-8")

    window_keeper.maybe_ping(
        current_reset_at=reset_at,
        current_percent=0.0,
        data_source="hook",
        mock=False,
    )

    assert calls == ["/fake/claude"]
    saved_reset_at, saved_ping_at = window_keeper._load_ping_state()
    assert saved_reset_at == reset_at
    assert saved_ping_at == pytest.approx(now)


def test_maybe_ping_inflight_guard_prevents_double_spawn(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    # Simulate a ping already running.
    monkeypatch.setattr(window_keeper, "_ping_in_flight", True)
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED, current_percent=0.0, data_source="hook", mock=False
    )

    assert calls == []
    # Must not have stamped a new ping or spawned another worker.
    assert window_keeper._load_ping_state() == (None, None)
    assert _SyncThread.instances == []


def test_maybe_ping_does_not_crash_when_claude_missing(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_successful_ping(monkeypatch)
    monkeypatch.setattr(window_keeper, "_resolve_claude_bin", lambda: None)
    now = time.time()
    # Should return cleanly, not raise — app must never crash on this path.
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED, current_percent=0.0, data_source="hook", mock=False
    )
    # The worker ran (and released the in-flight flag) but fired no subprocess.
    assert calls == []
    assert len(_SyncThread.instances) == 1
    assert _SyncThread.instances[0].started is True
    saved_reset_at, saved_ping_at = window_keeper._load_ping_state()
    assert saved_reset_at == now + EXPIRED
    assert saved_ping_at == pytest.approx(now)
    assert window_keeper._ping_in_flight is False


def test_maybe_ping_ignores_non_hook_source(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    # claude-json / tt-fallback sources may default a missing resets_at to
    # parse time — must not be trusted as a real expiry signal.
    calls = _arm_successful_ping(monkeypatch)
    now = time.time()
    window_keeper.maybe_ping(
        current_reset_at=now + EXPIRED,
        current_percent=0.0,
        data_source="claude-json",
        mock=False,
    )

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


_original_nvm_lookup = window_keeper._resolve_claude_bin


@pytest.mark.skipif(sys.platform == "win32", reason="Unix version managers")
def test_window_keeper_finds_nvm_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("shutil.which", lambda _: None)
    binary = tmp_path / ".nvm/versions/node/v22.3.0/bin/claude"
    binary.parent.mkdir(parents=True)
    binary.touch()
    binary.chmod(0o755)
    original_isfile = os.path.isfile
    monkeypatch.setattr(
        os.path, "isfile", lambda path: str(path) == str(binary) and original_isfile(path)
    )
    assert _original_nvm_lookup() == str(binary)


def test_ping_worker_failure_detail_falls_back_to_errors(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    stdout = _stream(
        {
            "type": "result",
            "subtype": "error_during_execution",
            "is_error": True,
            "errors": ["boom"],
        }
    )
    monkeypatch.setattr(window_keeper, "_resolve_claude_bin", lambda: "/fake/claude")
    monkeypatch.setattr(
        window_keeper,
        "_run_claude_ping",
        lambda binary: subprocess.CompletedProcess([binary], 1, stdout, ""),
    )
    assert window_keeper._try_acquire()

    window_keeper._ping_worker(time.time())

    state = json.loads(isolated_state.read_text(encoding="utf-8"))
    assert state["last_error_detail"] == "exit 1: boom"
