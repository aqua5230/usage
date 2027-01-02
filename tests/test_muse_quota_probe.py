# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Literal
from unittest.mock import Mock

import pytest

from loaders import muse_loader
from loaders import muse_quota_probe as probe
from menubar import muse
from quota import notifications

# conftest stubs read_usage so no test launches real Muse; keep the original to test it.
_REAL_READ_USAGE = probe.read_usage


def quota(checked_at: float = 1000) -> probe.MuseQuotaResult:
    return {
        "checked_at": checked_at,
        "observed_at": checked_at,
        "window": {"used_percent": 25, "resets_at": 10000},
        "weekly": {"used_percent": 75, "resets_at": 20000},
    }


def event() -> dict[str, Any]:
    return {
        "payload_type": "run.usage",
        "payload": {
            "allowance": {
                "window": {"used_percent": 25, "resets_at_ms": 10000000},
                "weekly": {"used_percent": 75, "resets_at_ms": 20000000},
            }
        },
    }


def test_parse_jsonl_skips_noise_and_converts_milliseconds() -> None:
    stdout = "\n".join(["garbage", "[]", "{}", json.dumps(event())])
    assert probe.parse_muse_allowance(stdout, 1000) == quota()


@pytest.mark.parametrize("bad", [None, [], {}, {"checked_at": 1000}, {**quota(), "weekly": None}])
def test_read_invalid_cache_keeps_shared_file(bad: object) -> None:
    probe.CACHE_PATH.write_text(json.dumps(bad))
    assert probe.read_cache() is None
    assert json.loads(probe.CACHE_PATH.read_text()) == bad


def test_read_missing_corrupt_and_good_cache() -> None:
    assert probe.read_cache() is None
    probe.CACHE_PATH.write_bytes(b"\xff")
    assert probe.read_cache() is None
    assert probe.CACHE_PATH.read_bytes() == b"\xff"
    probe.CACHE_PATH.write_text("{")
    assert probe.read_cache() is None
    assert probe.CACHE_PATH.read_text() == "{"
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    assert probe.read_cache() == quota()


def test_read_legacy_cache_uses_checked_at_as_observation() -> None:
    legacy = dict(quota())
    del legacy["observed_at"]
    probe.CACHE_PATH.write_text(json.dumps(legacy))
    assert probe.read_cache() == quota()


@pytest.mark.parametrize("value", [True, None, "25", -1, float("nan"), float("inf"), 10**400])
def test_invalid_percent_rejected(value: object) -> None:
    raw = event()
    raw["payload"]["allowance"]["window"]["used_percent"] = value
    assert probe.parse_muse_allowance(json.dumps(raw), 1000) is None


@pytest.mark.parametrize("value", [100, 104, 105, 250])
def test_exhausted_window_past_100_is_kept(value: int) -> None:
    raw = event()
    raw["payload"]["allowance"]["window"]["used_percent"] = value
    result = probe.parse_muse_allowance(json.dumps(raw), 1000)
    assert result is not None and result["window"]["used_percent"] == value


# Captured from Muse Code 1.4.11 on 2026-10-21 while the 5-hour window was used up.
EXHAUSTED = json.dumps(
    {
        "payload_type": "run.terminal.failed",
        "payload": {
            "reason": "API error 429 [request_id=x]: Subscription quota exhausted. "
            "Your usage window resets at 2026-10-21T08:28:56Z. (rate_limit_error)"
        },
    }
)
EXHAUSTED_OBSERVED_AT = 1792571336.0 - 3600
EXHAUSTED_QUOTA = {
    **quota(EXHAUSTED_OBSERVED_AT),
    "window": {"used_percent": 100.0, "resets_at": 1792571336.0},
}


def test_exhausted_429_keeps_weekly_and_refreshes_snapshot_age() -> None:
    now = EXHAUSTED_OBSERVED_AT
    assert probe.parse_exhausted_window(EXHAUSTED, quota(), now) == EXHAUSTED_QUOTA
    assert probe.parse_exhausted_window(EXHAUSTED, None, now) is None
    assert probe.parse_exhausted_window(json.dumps(event()), quota(), now) is None


WEEKLY_RESET = 1792972800.0  # 2026-10-26T00:00:00Z, seen in a 429 on 2026-10-22.
WEEKLY_EXHAUSTED = EXHAUSTED.replace("2026-10-21T08:28:56Z", "2026-10-26T00:00:00Z")


@pytest.mark.parametrize(
    "window_reset,expected_window",
    [
        (1_000, {"used_percent": 0.0, "resets_at": 2_000}),  # Lapsed: nothing ran since.
        (2_000 + 3600, {"used_percent": 25, "resets_at": 2_000 + 3600}),  # Still open.
        (WEEKLY_RESET, {"used_percent": 0.0, "resets_at": 2_000}),  # v0.34.5 misread.
    ],
)
def test_weekly_429_fills_weekly_and_refreshes_age(
    window_reset: float, expected_window: dict[str, float]
) -> None:
    now = 2_000.0
    cached = quota()
    cached["window"]["resets_at"] = window_reset
    assert probe.parse_exhausted_window(WEEKLY_EXHAUSTED, cached, now) == {
        "checked_at": now,
        "observed_at": now,
        "window": expected_window,
        "weekly": {"used_percent": 100.0, "resets_at": WEEKLY_RESET},
    }


def test_exhausted_probe_updates_session_window(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    monkeypatch.setattr(time, "time", lambda: EXHAUSTED_OBSERVED_AT)
    process = Mock(returncode=1)
    process.poll.return_value = 1
    process.communicate.return_value = (EXHAUSTED, "")
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    probe._probe_worker("/fake/muse")
    assert probe.read_cache() == EXHAUSTED_QUOTA
    assert probe._retry_after == 0.0


def test_five_hour_429_keeps_quota_fresh_and_defers_next_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = EXHAUSTED_OBSERVED_AT
    previous = quota(now - 7200)
    result = probe.parse_exhausted_window(EXHAUSTED, previous, now)
    assert result is not None
    probe.CACHE_PATH.write_text(json.dumps(result))
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: now + 60)
    monkeypatch.setattr(time, "time", lambda: now + 60)
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)

    actual, latest = probe.load_quota_snapshot()

    assert actual is not None
    assert actual["checked_at"] == actual["observed_at"] == now
    assert actual["weekly"] == previous["weekly"]
    assert actual["window"]["used_percent"] == 100.0
    shown = muse.project_quota(actual, "en", now + 60, latest_session=latest)
    assert shown is not None and shown.stale is None
    notifier = notifications.QuotaNotifier()
    notifier.update({"muse_session": (85.0, True)})
    reading = notifications.quota_reading(shown.session, shown.stale is None)
    assert any(event.kind == "depleted" for event in notifier.update({"muse_session": reading}))
    thread.assert_not_called()


def test_missing_weekly_is_rejected() -> None:
    raw = event()
    del raw["payload"]["allowance"]["weekly"]
    assert probe.parse_muse_allowance(json.dumps(raw), 1000) is None


@pytest.mark.parametrize(
    "installed,cached,latest,now,worker",
    [
        (False, None, 1001, 2801, None),
        (True, None, None, 2801, None),
        (True, None, 1001, 2801, "full"),
        (True, 1000, 1001, 1300, None),  # Exactly 5 minutes stays fresh.
        (True, 1000, 1001, 1301, "usage"),
        (True, 1000, 1001, 2800, "usage"),  # Exactly 30 minutes is too fresh for the paid probe.
        (True, 1000, 1001, 2801, "full"),
        (True, 1000, 1000, 2801, "usage"),
        (True, 1000, 999, 2801, "usage"),
        (True, 1000, None, 2801, None),
    ],
)
def test_probe_gates(
    monkeypatch: pytest.MonkeyPatch,
    installed: bool,
    cached: int | None,
    latest: int | None,
    now: int,
    worker: Literal["full", "usage"] | None,
) -> None:
    if cached is not None:
        probe.CACHE_PATH.write_text(json.dumps(quota(cached)))
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse" if installed else None)
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: latest)
    monkeypatch.setattr(time, "time", lambda: now)
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)
    result = probe.load_quota()
    assert result == (quota(cached) if installed and cached is not None else None)
    if worker is None:
        thread.assert_not_called()
    else:
        assert thread.call_args.kwargs["target"] is (
            probe._probe_worker if worker == "full" else probe._usage_check_worker
        )
        assert thread.call_args.kwargs["daemon"] is True
        thread.return_value.start.assert_called_once()


def test_latest_session_ignores_disappeared_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    session = tmp_path / "session.jsonl"
    session.touch()
    os.utime(session, (5000, 5000))
    monkeypatch.setattr(muse_loader, "session_paths", lambda: (session, tmp_path / "missing"))
    assert probe.latest_session_mtime() == 5000


def test_probe_hides_windows_console(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe, "hidden_console_kwargs", lambda: {"creationflags": 0x08000000})
    process = Mock(returncode=0)
    process.poll.return_value = 0
    process.communicate.return_value = (json.dumps(event()), "")
    popen = Mock(return_value=process)
    monkeypatch.setattr(subprocess, "Popen", popen)
    probe._probe_worker("/fake/muse")
    assert popen.call_args.kwargs["creationflags"] == 0x08000000


@pytest.mark.parametrize("failure", ["timeout", "exit", "invalid", "write"])
def test_failure_cools_down_for_30_minutes(monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    latest = [1001]
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: latest[0])
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    process = Mock(returncode=1 if failure == "exit" else 0)
    process.poll.return_value = process.returncode
    process.communicate.return_value = ("{}" if failure == "invalid" else json.dumps(event()), "")
    if failure == "timeout":
        process.communicate.side_effect = [subprocess.TimeoutExpired("fake", 120), ("", "")]
    if failure == "write":
        monkeypatch.setattr(probe, "_write_cache", Mock(side_effect=OSError("disk full")))
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)
    probe.load_quota()
    thread.assert_called_once_with(target=probe._probe_worker, args=("/fake/muse",), daemon=True)
    probe._probe_worker("/fake/muse")
    assert probe._retry_after == 1900
    thread.reset_mock()
    latest[0] = 1002
    clock[0] = 1899.999
    probe.load_quota()
    # Only the model-free check may run before the paid probe's cooldown ends.
    thread.assert_called_once_with(
        target=probe._usage_check_worker, args=("/fake/muse", 1002), daemon=True
    )
    probe._usage_check_worker("/fake/muse", 1002)
    thread.reset_mock()
    clock[0] = 1900
    probe.load_quota()
    thread.assert_called_once_with(target=probe._probe_worker, args=("/fake/muse",), daemon=True)
    thread.return_value.start.assert_called_once()


def test_hidden_card_runs_only_the_free_check(monkeypatch: pytest.MonkeyPatch) -> None:
    # A hidden card keeps Claude's quota hints current without ever spending Muse quota.
    probe.CACHE_PATH.write_text(json.dumps(quota(0)))
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: 1001)
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)

    assert probe.load_quota_snapshot(allow_paid_probe=False) == (probe.read_cache(), 1001)
    thread.assert_called_once_with(
        target=probe._usage_check_worker, args=("/fake/muse", 1001), daemon=True
    )
    thread.return_value.start.assert_called_once()


def test_ended_plan_waits_for_a_new_session(monkeypatch: pytest.MonkeyPatch) -> None:
    # After no_allowance, nothing polls Muse again until it writes a newer session.
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "read_usage", lambda _executable: probe.NO_ALLOWANCE)
    latest = [1001]
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: latest[0])
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)

    probe.load_quota_snapshot(allow_paid_probe=False)
    probe._usage_check_worker("/fake/muse", 1001)
    thread.reset_mock()
    clock[0] += probe.USAGE_RECHECK_SECONDS + 1
    probe.load_quota_snapshot(allow_paid_probe=False)
    probe.load_quota_snapshot()
    thread.assert_not_called()

    latest[0] = 1002
    probe.load_quota_snapshot(allow_paid_probe=False)
    thread.assert_called_once_with(
        target=probe._usage_check_worker, args=("/fake/muse", 1002), daemon=True
    )


def test_single_background_probe_returns_old_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota(0)))
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: 1)
    entered, release = threading.Event(), threading.Event()
    calls: list[dict[str, Any]] = []

    def popen(command: list[str], **kwargs: Any) -> Mock:
        calls.append({"command": command, **kwargs})
        process = Mock(returncode=0)
        process.poll.return_value = 0

        def communicate(*, timeout: int) -> tuple[str, str]:
            calls[-1]["timeout"] = timeout
            assert probe._probe_process is process
            entered.set()
            assert release.wait(5)
            return json.dumps(event()), ""

        process.communicate.side_effect = communicate
        return process

    monkeypatch.setattr(subprocess, "Popen", popen)
    new_thread = threading.Thread
    threads: list[threading.Thread] = []

    def tracked_thread(**kwargs: Any) -> threading.Thread:
        thread = new_thread(**kwargs)
        threads.append(thread)
        return thread

    monkeypatch.setattr(threading, "Thread", tracked_thread)
    try:
        assert probe.load_quota() == quota(0)
        assert entered.wait(5)
        for _ in range(10):
            assert probe.load_quota() == quota(0)
        assert len(calls) == 1
        assert probe._probe_running
    finally:
        release.set()
        for thread in threads:
            thread.join()
    assert not probe._probe_running
    assert probe.read_cache() != quota(0)
    assert probe.load_quota() == probe.read_cache()
    call = calls[0]
    assert call["command"] == [
        "/fake/muse",
        "exec",
        "--model",
        probe.MUSE_MODEL,
        "--reasoning-effort",
        "low",
        "--trust-workspace",
        "--disable-web-tools",
        "--no-session-log",
        "--json",
        "Reply with OK only.",
    ]
    assert call["stdin"] == subprocess.DEVNULL
    assert call["cwd"] == probe.PROBE_DIR
    assert call["timeout"] == 120
    assert call["encoding"] == "utf-8"
    assert list(probe.CACHE_PATH.parent.glob("*.tmp")) == []


def test_atomic_cache_replace_preserves_old_until_complete(monkeypatch: pytest.MonkeyPatch) -> None:
    old, new = quota(1000), quota(3000)
    probe.CACHE_PATH.write_text(json.dumps(old))
    replace = os.replace

    def checked_replace(source: str, destination: Path) -> None:
        assert Path(source).parent == destination.parent
        assert probe.read_cache() == old
        assert json.loads(Path(source).read_text(encoding="utf-8")) == new
        replace(source, destination)

    monkeypatch.setattr(os, "replace", checked_replace)
    probe._write_cache(new)
    assert probe.read_cache() == new


def test_failed_cache_replace_keeps_shared_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    monkeypatch.setattr(os, "replace", Mock(side_effect=OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        probe._write_cache(quota(3000))
    assert probe.read_cache() == quota()
    assert list(probe.CACHE_PATH.parent.glob("*.tmp")) == []


def test_thread_start_failure_cools_down(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: 1001)
    monkeypatch.setattr(time, "monotonic", lambda: 100)
    thread = Mock()
    thread.return_value.start.side_effect = RuntimeError("cannot start thread")
    monkeypatch.setattr(threading, "Thread", thread)
    assert probe.load_quota() is None
    assert not probe._probe_running
    assert probe._retry_after == 1900
    probe.load_quota()
    assert thread.call_count == 1


_original_nvm_lookup = probe.find_muse


@pytest.mark.skipif(sys.platform == "win32", reason="Unix version managers")
def test_muse_quota_probe_finds_nvm_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("shutil.which", lambda _: None)
    binary = tmp_path / ".nvm/versions/node/v22.3.0/bin/muse"
    binary.parent.mkdir(parents=True)
    binary.touch()
    binary.chmod(0o755)
    original_isfile = os.path.isfile
    monkeypatch.setattr(
        os.path, "isfile", lambda path: str(path) == str(binary) and original_isfile(path)
    )
    assert _original_nvm_lookup() == str(binary)


USAGE = json.dumps(
    {
        "schemaVersion": 1,
        "allowance": {
            "tier": "Muse Code Everyday Usage",
            "window": {"usedPercent": 25, "resetsAtMs": 10000000},
            "weekly": {"usedPercent": 75, "resetsAtMs": 20000000},
            "asOfMs": 999000,
            "source": "mint",
        },
        "reason": None,
        "hint": None,
    }
)
NO_ALLOWANCE_USAGE = '{"schemaVersion":1,"allowance":null,"reason":"no_allowance","hint":null}'


def test_parse_muse_usage_converts_camel_case() -> None:
    assert probe.parse_muse_usage(USAGE, 1000) == {**quota(), "observed_at": 999}


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"asOfMs": 998000, "observedAtMs": 999000}, 998),
        ({"observedAtMs": 999000}, 999),
        ({}, 1000),
        ({"asOfMs": 1001000}, 1000),
        ({"asOfMs": "999000"}, 1000),
        ({"observedAtMs": True}, 1000),
        ({"asOfMs": float("nan")}, 1000),
    ],
)
def test_parse_muse_usage_observation_fallback(fields: dict[str, object], expected: float) -> None:
    raw = json.loads(USAGE)
    del raw["allowance"]["asOfMs"]
    raw["allowance"].update(fields)
    assert probe.parse_muse_usage(json.dumps(raw), 1000) == {**quota(), "observed_at": expected}


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        '{"schemaVersion":1,"allowance":null,"reason":"server_sent_no_usage","hint":null}',
        '{"schemaVersion":1,"allowance":null,"reason":"api_key","hint":null}',
        '{"reason":"no_allowance"}',
        '[{"allowance":null,"reason":"no_allowance"}]',
        '{"allowance":{},"reason":"no_allowance"}',
        USAGE.replace('"resetsAtMs": 10000000', '"resetsAtMs": true'),
        USAGE.replace('"weekly"', '"other"'),
    ],
)
def test_parse_muse_usage_rejects_missing_allowance(stdout: str) -> None:
    assert probe.parse_muse_usage(stdout, 1000) is None


def test_read_usage_runs_without_model(monkeypatch: pytest.MonkeyPatch) -> None:
    process = Mock(returncode=0)
    process.poll.return_value = 0
    process.communicate.return_value = (USAGE, "")
    popen = Mock(return_value=process)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(time, "time", lambda: 1000)
    assert _REAL_READ_USAGE("/fake/muse") == {**quota(), "observed_at": 999}
    assert popen.call_args.args[0] == ["/fake/muse", "usage", "--json"]
    process.returncode = 2
    process.communicate.return_value = ("", "unknown command")
    assert _REAL_READ_USAGE("/fake/muse") is None


@pytest.mark.parametrize("returncode", [0, 2])
def test_read_usage_recognizes_no_allowance(
    monkeypatch: pytest.MonkeyPatch, returncode: int
) -> None:
    process = Mock(returncode=returncode)
    process.communicate.return_value = (NO_ALLOWANCE_USAGE, "")
    monkeypatch.setattr(probe, "_spawn", Mock(return_value=process))
    assert _REAL_READ_USAGE("/fake/muse") is probe.NO_ALLOWANCE


def test_full_probe_removes_cache_when_subscription_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    process = Mock(returncode=2)
    process.communicate.return_value = (NO_ALLOWANCE_USAGE, "")
    spawn = Mock(return_value=process)
    monkeypatch.setattr(probe, "_spawn", spawn)
    monkeypatch.setattr(probe, "read_usage", _REAL_READ_USAGE)

    probe._probe_worker("/fake/muse")

    assert not probe.CACHE_PATH.exists()
    assert probe.read_cache() is None
    spawn.assert_called_once_with(["/fake/muse", "usage", "--json"])


@pytest.mark.parametrize(
    "stdout,expected",
    [
        ('{"allowance":null,"reason":"server_sent_no_usage"}', quota()),
        (USAGE, {**quota(2801), "observed_at": 999}),
        (NO_ALLOWANCE_USAGE, None),
    ],
)
def test_usage_check_refreshes_old_session_without_model_call(
    monkeypatch: pytest.MonkeyPatch, stdout: str, expected: probe.MuseQuotaResult | None
) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    monkeypatch.setattr(time, "time", lambda: 2801)
    monkeypatch.setattr(time, "monotonic", lambda: 0)
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: 1000)
    monkeypatch.setattr(probe, "read_usage", _REAL_READ_USAGE)
    process = Mock(returncode=0)
    process.communicate.return_value = (stdout, "")
    spawn = Mock(return_value=process)
    thread = Mock()
    monkeypatch.setattr(probe, "_spawn", spawn)
    monkeypatch.setattr(threading, "Thread", thread)

    assert probe.load_quota_snapshot() == (quota(), 1000)
    assert probe.load_quota_snapshot() == (quota(), 1000)
    thread.assert_called_once_with(
        target=probe._usage_check_worker, args=("/fake/muse", 1000), daemon=True
    )
    thread.return_value.start.assert_called_once()
    # Run the scheduled worker in this test before the temporary paths are restored.
    probe._usage_check_worker("/fake/muse", 1000)

    assert probe.read_cache() == expected
    assert probe.CACHE_PATH.exists() is (expected is not None)
    assert probe.load_quota_snapshot() == (expected, 1000)
    thread.return_value.start.assert_called_once()
    spawn.assert_called_once_with(["/fake/muse", "usage", "--json"])


def test_usage_check_waits_past_recheck_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.CACHE_PATH.write_text(json.dumps(quota()))
    clock = [0]
    monkeypatch.setattr(time, "time", lambda: 2801)
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(probe, "find_muse", lambda: "/fake/muse")
    monkeypatch.setattr(probe, "latest_session_mtime", lambda: 1000)
    thread = Mock()
    monkeypatch.setattr(threading, "Thread", thread)

    probe.load_quota_snapshot()
    probe._usage_check_worker("/fake/muse", 1000)
    clock[0] = probe.USAGE_RECHECK_SECONDS
    probe.load_quota_snapshot()
    thread.return_value.start.assert_called_once()

    clock[0] += 1
    probe.load_quota_snapshot()
    assert thread.return_value.start.call_count == 2
    assert [call.kwargs["target"] for call in thread.call_args_list] == [
        probe._usage_check_worker,
        probe._usage_check_worker,
    ]


def test_read_usage_is_stoppable_at_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    process = Mock(returncode=0)
    process.poll.return_value = None

    def communicate(*, timeout: int) -> tuple[str, str]:
        assert probe._probe_process is process
        raise subprocess.TimeoutExpired("muse", timeout)

    process.communicate.side_effect = communicate
    popen = Mock(return_value=process)
    monkeypatch.setattr(subprocess, "Popen", popen)
    assert _REAL_READ_USAGE("/fake/muse") is None
    process.terminate.assert_called_once()
    monkeypatch.setattr(probe, "_probe_shutdown", True)
    popen.reset_mock()
    assert _REAL_READ_USAGE("/fake/muse") is None
    popen.assert_not_called()


def test_worker_skips_model_probe_when_usage_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(probe, "read_usage", lambda _executable: quota())
    popen = Mock()
    monkeypatch.setattr(subprocess, "Popen", popen)
    probe._probe_worker("/fake/muse")
    popen.assert_not_called()
    assert probe.read_cache() == quota()
    assert probe._retry_after == 0.0
