# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from loaders import agy_quota_probe as probe
from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from menubar import agy as card
from quota import agy_window_keeper as keeper
from quota import keeper_outcome

_probe_via_cli = probe._probe_via_cli


@pytest.fixture(autouse=True)
def isolate_background(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    monkeypatch.setattr(probe, "_probe_via_cli", _probe_via_cli)
    monkeypatch.setattr(probe, "_cli_retry_after_monotonic", 0.0)
    monkeypatch.setattr(probe, "_group_seen_at", {})
    monkeypatch.setattr(probe, "BACKGROUND_AGY_LOCK", threading.Lock())
    monkeypatch.setattr(probe, "find_agy", lambda: "/fake/agy")
    monkeypatch.setattr(keeper, "_resolve_agy_bin", lambda: "/fake/agy")
    monkeypatch.setattr(keeper, "_ping_in_flight", False)
    monkeypatch.setattr(
        subprocess, "run", lambda *args, **kwargs: pytest.fail("unexpected subprocess")
    )
    yield
    assert not probe.BACKGROUND_AGY_LOCK.locked()


def _success(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
    buckets = [{"id": "weekly", "window": "weekly", "remaining_fraction": 0.5}]
    payload = {"command": {"data": {"groups": [{"name": "Gemini Models", "buckets": buckets}]}}}
    return subprocess.CompletedProcess(command, 0, json.dumps(payload).encode(), b"")


def _invoke(caller: str) -> object:
    if caller == "probe":
        return _probe_via_cli(15)
    try:
        return keeper._run_agy_ping("/fake/agy")
    except keeper._PingSkipped:
        return None


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_probe_marks_authentication_required(monkeypatch: pytest.MonkeyPatch, stream: str) -> None:
    result = subprocess.CompletedProcess(["/fake/agy"], 1, b"", b"")
    setattr(result, stream, b"Authentication required")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    assert _probe_via_cli(15) is None
    assert probe.CLI_SIGNED_OUT_PATH.exists()


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_probe_marks_authentication_required_in_timeout_output(
    monkeypatch: pytest.MonkeyPatch, stream: str
) -> None:
    error = subprocess.TimeoutExpired(["/fake/agy"], 15)
    setattr(error, stream, b"Authentication required")

    def run(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(subprocess, "run", run)
    assert _probe_via_cli(15) is None
    assert probe.CLI_SIGNED_OUT_PATH.exists()


@pytest.mark.parametrize("message", ["Authentication required", "authentication failed"])
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_keeper_marks_signout(monkeypatch: pytest.MonkeyPatch, message: str, stream: str) -> None:
    result = subprocess.CompletedProcess(["/fake/agy"], 1, "", "")
    setattr(result, stream, message)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: result)
    keeper._ping_worker(0)
    assert probe.CLI_SIGNED_OUT_PATH.exists()
    assert keeper_outcome.read_state(keeper.AGY_WINDOW_KEEPER_STATE_PATH)["last_result"] == "failed"


@pytest.mark.parametrize("caller", ["probe", "keeper"])
def test_recent_signout_with_unknown_status_never_launches(caller: str) -> None:
    probe.CLI_SIGNED_OUT_PATH.touch()
    assert _invoke(caller) is None
    assert probe.CLI_SIGNED_OUT_PATH.exists()
    assert probe._cli_retry_after_monotonic == 0


def test_keeper_signed_out_skip_leaves_dispatch_state_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe.CLI_SIGNED_OUT_PATH.touch()
    monkeypatch.setattr(keeper, "_agy_window_keeper_enabled", lambda: True)
    quota = _quota(datetime.now(UTC), None)
    projection = card.project_quota(quota, "en")
    keeper.maybe_ping(card.AgyRefreshResult(projection, False), mock=False)
    assert not keeper.AGY_WINDOW_KEEPER_STATE_PATH.exists()


@pytest.mark.parametrize("caller", ["probe", "keeper"])
def test_signin_removes_marker_and_launches(monkeypatch: pytest.MonkeyPatch, caller: str) -> None:
    probe.mark_cli_signed_out()
    monkeypatch.setattr(probe, "_cli_login_status", lambda *args: (True, None))

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert not probe.CLI_SIGNED_OUT_PATH.exists()
        return _success(command)

    monkeypatch.setattr(subprocess, "run", run)
    assert _invoke(caller) is not None
    assert not probe.CLI_SIGNED_OUT_PATH.exists()


@pytest.mark.parametrize("first", ["probe", "keeper"])
@pytest.mark.parametrize("second", ["probe", "keeper"])
def test_shared_lock_skips_second_concurrent_run(
    monkeypatch: pytest.MonkeyPatch, first: str, second: str
) -> None:
    entered, release = threading.Event(), threading.Event()
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(command)
        entered.set()
        assert release.wait(5)
        return _success(command)

    monkeypatch.setattr(subprocess, "run", run)
    results: list[object] = []
    thread = threading.Thread(target=lambda: results.append(_invoke(first)))
    thread.start()
    try:
        assert entered.wait(5)
        assert _invoke(second) is None
        assert len(calls) == 1
        assert probe._cli_retry_after_monotonic == 0
    finally:
        release.set()
        thread.join(5)
    assert not thread.is_alive()
    assert results[0] is not None


def test_keeper_worker_skip_preserves_outcome_and_allows_retry() -> None:
    path = keeper.AGY_WINDOW_KEEPER_STATE_PATH
    previous = {"last_result": "ok", "last_ping_at": 123, "retry_used": False}
    keeper_outcome.update_state(path, previous)
    probe.BACKGROUND_AGY_LOCK.acquire()
    try:
        keeper._ping_worker(123)
    finally:
        probe.BACKGROUND_AGY_LOCK.release()
    assert keeper_outcome.read_state(path) == previous | {"last_ping_at": None}
    assert not keeper._ping_in_flight


def _quota(at: datetime, weekly: AgyQuotaWindow | None) -> AgyQuotaResult:
    return AgyQuotaResult(
        [AgyQuotaGroup("GEMINI MODELS", [], weekly, AgyQuotaWindow(100, None, None))],
        at.isoformat(),
    )


@pytest.mark.parametrize("skipped", [False, True])
def test_weekly_survives_failed_or_skipped_cli_and_stays_stale(
    monkeypatch: pytest.MonkeyPatch, skipped: bool
) -> None:
    now = datetime.now(UTC)
    original_at = now - timedelta(minutes=21)
    cached = _quota(original_at, AgyQuotaWindow(42, "2h 0m", 120))
    probe._write_cache(replace(cached, account="fake-account"))
    if skipped:
        probe.CLI_SIGNED_OUT_PATH.touch()
    else:
        monkeypatch.setattr(
            subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess([], 1, b"", b"")
        )
    result = probe.load_quota(allow_cli=True)

    assert result is not None
    assert result.groups[0].weekly == cached.groups[0].weekly
    assert result.fetched_at == original_at.isoformat()
    assert probe._read_cache() == result
    projection = card.project_quota(result, "en", now=now.timestamp())
    assert projection is not None and projection.stale is not None
    assert projection.weekly.percent == 58


@pytest.mark.parametrize("elapsed", [120, 121])
def test_weekly_dropped_at_cached_reset(elapsed: int) -> None:
    now = datetime.now(UTC)
    cached = _quota(now, AgyQuotaWindow(42, "2h 0m", 120))
    result = probe._carry_missing_weekly(_quota(now + timedelta(minutes=elapsed), None), cached)
    assert result.groups[0].weekly is None
    assert result.groups[0].weekly_fetched_at is None


def test_expired_carried_weekly_dropped_even_from_fresh_cache() -> None:
    now = datetime.now(UTC)
    cached = _quota(now - timedelta(minutes=2), AgyQuotaWindow(42, "1m", 1))
    cached = replace(
        cached,
        groups=[
            replace(cached.groups[0], weekly_fetched_at=(now - timedelta(hours=1)).isoformat())
        ],
    )
    probe._write_cache(cached)
    result = probe.load_quota()
    assert result is not None
    assert result.groups[0].weekly is None
    assert result.groups[0].weekly_fetched_at is None


def test_missing_weekly_never_crosses_groups_or_overrides_fresh_window() -> None:
    now = datetime.now(UTC)
    cached = _quota(now, AgyQuotaWindow(42, "2h 0m", 120))
    fresh = _quota(now + timedelta(minutes=6), AgyQuotaWindow(20, "1h 54m", 114))
    assert probe._carry_missing_weekly(fresh, cached) == fresh
    other = replace(
        fresh, groups=[replace(fresh.groups[0], name="CLAUDE AND GPT MODELS", weekly=None)]
    )
    assert probe._carry_missing_weekly(other, cached) == other


def test_fresh_cli_replaces_carried_weekly_and_clears_staleness(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    original = _quota(now - timedelta(minutes=30), AgyQuotaWindow(42, "2h 0m", 120))
    carried = probe._carry_missing_weekly(_quota(now - timedelta(minutes=6), None), original)
    probe._write_cache(carried)
    monkeypatch.setattr(subprocess, "run", _success)
    result = probe.load_quota(allow_cli=True)
    assert result is not None
    assert result.groups[0].weekly_fetched_at is None
    projection = card.project_quota(result, "en")
    assert projection is not None
    assert projection.stale is None


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
@pytest.mark.parametrize(
    "message",
    [b"Authentication required", b"triggering interactive OAuth", "Authentication required"],
)
def test_keeper_timeout_with_signout_output_marks_signed_out(
    monkeypatch: pytest.MonkeyPatch, stream: str, message: bytes | str
) -> None:
    error = subprocess.TimeoutExpired(["/fake/agy", "-p", "ok"], keeper.PING_TIMEOUT_SECONDS)
    setattr(error, stream, message)

    def run(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(subprocess, "run", run)
    keeper._ping_worker(1.0)
    state = keeper_outcome.read_state(keeper.AGY_WINDOW_KEEPER_STATE_PATH)
    assert state["last_error_kind"] == "timeout"
    assert probe.CLI_SIGNED_OUT_PATH.exists()
    assert probe.agy_cli_signed_in("/fake/agy", keeper.PING_TIMEOUT_SECONDS) is False


def test_keeper_timeout_without_signout_output_keeps_gate_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    def run(command: list[str], **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(command, keeper.PING_TIMEOUT_SECONDS)

    monkeypatch.setattr(subprocess, "run", run)
    keeper._ping_worker(1.0)
    state = keeper_outcome.read_state(keeper.AGY_WINDOW_KEEPER_STATE_PATH)
    assert state["last_error_kind"] == "timeout"
    assert not probe.CLI_SIGNED_OUT_PATH.exists()
    assert probe.agy_cli_signed_in("/fake/agy", keeper.PING_TIMEOUT_SECONDS) is True


class _JsonSpy:
    """Record JSON texts parsed by agy_cli_signed_in while delegating other json attributes."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def loads(self, text: str, *args: Any, **kwargs: Any) -> Any:
        self.seen.append(text)
        return json.loads(text, *args, **kwargs)

    def __getattr__(self, name: str) -> object:
        return getattr(json, name)


def test_mark_cli_signed_out_atomic_concurrent_read_never_opens_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spy = _JsonSpy()
    monkeypatch.setattr(probe, "json", spy)
    probe.mark_cli_signed_out()
    assert probe.agy_cli_signed_in("/fake/agy", 180) is False

    stop = threading.Event()
    errors: list[BaseException] = []

    def writer() -> None:
        try:
            while not stop.is_set():
                probe.mark_cli_signed_out()
        except BaseException as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    thread = threading.Thread(target=writer)
    thread.start()
    reads = 0
    try:
        deadline = time.monotonic() + 0.3
        while time.monotonic() < deadline or reads < 50:
            spy.seen.clear()
            reads += 1
            assert probe.agy_cli_signed_in("/fake/agy", 180) is False
            # Windows may refuse the read mid-replace, so the parser can see nothing.
            assert all(text.endswith("}") for text in spy.seen)
    finally:
        stop.set()
        thread.join(timeout=5)
    assert not errors
    assert probe.CLI_SIGNED_OUT_PATH.exists()


def test_mark_cli_signed_out_cleans_temp_file_on_replace_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    def fail_replace(src: str, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", fail_replace)
    probe.mark_cli_signed_out()
    assert not probe.CLI_SIGNED_OUT_PATH.exists()
    leftovers = list(probe.CLI_SIGNED_OUT_PATH.parent.glob("*.tmp"))
    assert leftovers == []


def test_unreadable_signed_out_marker_keeps_gate_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    probe.mark_cli_signed_out()
    assert probe.CLI_SIGNED_OUT_PATH.exists()
    original = Path.read_text

    def refuse(self: Path, *args: object, **kwargs: object) -> str:
        if self == probe.CLI_SIGNED_OUT_PATH:
            raise PermissionError(13, "in use")
        return original(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", refuse)
    assert probe.agy_cli_signed_in("/fake/agy", 180) is False
    assert probe.CLI_SIGNED_OUT_PATH.exists()
