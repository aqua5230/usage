from __future__ import annotations

import json
import sys
import threading
import time
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest

from loaders import agy_desktop_quota, agy_quota_probe, codex_loader, codex_reset_credits
from loaders.claude_usage import PollOutcome, PollState
from menubar import state
from quota import codex_window_keeper, model_registry, quota_snapshot
from quota.burn_rate import BurnRateTracker


@pytest.fixture
def observations(monkeypatch: pytest.MonkeyPatch) -> tuple[int, codex_loader.CodexRateLimits, Any]:
    now = int(time.time())
    session_reset, weekly_reset = now + 14_400, now + 432_000
    local = codex_loader.CodexRateLimits(
        65,
        session_reset,
        36,
        weekly_reset,
        300,
        10080,
        "gpt-test",
        datetime.fromtimestamp(now - 7200, UTC).isoformat(),
    )
    response = {
        "limitId": "codex",
        "primary": {"usedPercent": 88, "windowDurationMins": 300, "resetsAt": session_reset},
        "secondary": {"usedPercent": 39, "windowDurationMins": 10080, "resetsAt": weekly_reset},
        "credits": {"hasCredits": True, "unlimited": False, "balance": "12.5"},
    }
    monkeypatch.setattr(codex_loader, "_load_sqlite_rate_limits", lambda: local)
    monkeypatch.setattr(
        codex_loader, "_load_jsonl_rate_limits_with_rejection", lambda **_: (None, {})
    )
    return now, local, response


def _write_reading(snapshot: object, now: float, monkeypatch: pytest.MonkeyPatch) -> None:
    reading = codex_reset_credits.parse_credits({"rateLimits": snapshot}, now)
    assert reading is not None
    monkeypatch.setattr(codex_reset_credits, "probe", lambda: reading)
    assert codex_reset_credits.load(force=True).current == reading


def test_persist_pools_and_prefer_newer_live_values(
    observations: tuple[int, codex_loader.CodexRateLimits, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    now, local, snapshot = observations
    response = {
        "rateLimits": {**snapshot, "limitId": "other"},
        "rateLimitsByLimitId": {"codex": snapshot},
    }
    reading = codex_reset_credits.parse_credits(response, now)
    assert reading is not None and reading.live_limits is not None
    assert set(reading.live_limits) == {"codex", "other"}
    duplicate = codex_reset_credits.parse_credits(
        {**response, "rateLimits": {**snapshot, "primary": None}}, now
    )
    assert duplicate is not None and duplicate.live_limits == {
        "codex": reading.live_limits["codex"]
    }
    monkeypatch.setattr(codex_reset_credits, "probe", lambda: reading)
    assert codex_reset_credits.load(force=True).current == reading
    assert codex_reset_credits.load().current == reading
    assert (
        json.loads(codex_reset_credits.CACHE_PATH.read_text())["live_limits"] == reading.live_limits
    )

    def unexpected_probe() -> None:
        pytest.fail("quota cache reader started a probe")

    monkeypatch.setattr(codex_reset_credits, "probe", unexpected_probe)
    assert (local.five_hour_pct, local.seven_day_pct) == (65, 36)
    live = codex_loader.load_rate_limits()
    assert live is not None
    assert (live.five_hour_pct, live.seven_day_pct) == (88, 39)
    assert live.updated_at == datetime.fromtimestamp(now, UTC).isoformat()
    assert live.model == local.model
    assert (live.five_hour_resets_at, live.seven_day_resets_at) == (
        local.five_hour_resets_at,
        local.seven_day_resets_at,
    )
    assert live.has_credits and not live.credits_unlimited and live.credit_balance == "12.5"


@pytest.mark.parametrize("case", ["older", "equal", "different", "missing", "invalid"])
def test_unusable_live_reading_keeps_original_result(
    case: str,
    observations: tuple[int, codex_loader.CodexRateLimits, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now, local, snapshot = observations
    if case in ("older", "equal"):
        _write_reading(snapshot, now - (7201 if case == "older" else 7200), monkeypatch)
    elif case == "different":
        local.limit_id = "another-pool"
        _write_reading(snapshot, now, monkeypatch)
    elif case == "invalid":
        _write_reading(snapshot, now, monkeypatch)
        path = codex_reset_credits.CACHE_PATH
        payload = json.loads(path.read_text())
        payload["live_limits"]["codex"]["primary"]["usedPercent"] = float("nan")
        path.write_text(json.dumps(payload), encoding="utf-8")
    assert codex_loader.load_rate_limits() is local


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("usedPercent", True),
        ("usedPercent", float("nan")),
        ("usedPercent", 101),
        ("windowDurationMins", 0),
        ("windowDurationMins", float("inf")),
        ("resetsAt", -1),
        ("resetsAt", 10**100),
    ],
)
def test_reject_invalid_window(
    key: str, value: object, observations: tuple[int, codex_loader.CodexRateLimits, Any]
) -> None:
    now, _, snapshot = observations
    snapshot["primary"][key] = value
    assert codex_reset_credits.parse_credits({"rateLimits": snapshot}, now) is None


@pytest.mark.parametrize("balance", ["Infinity", "NaN", "-1", 12])
def test_reject_invalid_credit_balance(
    balance: object, observations: tuple[int, codex_loader.CodexRateLimits, Any]
) -> None:
    now, _, snapshot = observations
    snapshot["credits"]["balance"] = balance
    assert codex_reset_credits.parse_credits({"rateLimits": snapshot}, now) is None
    assert codex_reset_credits.parse_credits({"rateLimits": snapshot}, float("nan")) is None


@pytest.mark.parametrize("one_window", [False, True])
def test_assign_slots_using_window_length(
    one_window: bool,
    observations: tuple[int, codex_loader.CodexRateLimits, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now, _, snapshot = observations
    snapshot["primary"], snapshot["secondary"] = snapshot["secondary"], snapshot["primary"]
    if one_window:
        snapshot["secondary"] = None
    _write_reading(snapshot, now, monkeypatch)
    live = codex_loader.load_rate_limits()
    assert live is not None
    assert (live.seven_day_pct, live.seven_day_window_minutes) == (39, 10080)
    assert (live.five_hour_pct, live.five_hour_window_minutes) == (
        (None, None) if one_window else (88, 300)
    )


@pytest.mark.parametrize(
    ("pool", "offset", "expected"), [("codex", -30, 100), ("other", -30, 88), ("codex", -90, 88)]
)
def test_local_rejection_without_local_percentages(
    pool: str,
    offset: int,
    expected: int,
    observations: tuple[int, codex_loader.CodexRateLimits, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now, _, snapshot = observations
    monkeypatch.setattr(codex_loader, "_load_sqlite_rate_limits", lambda: None)
    rejection = datetime.fromtimestamp(now + offset, UTC)
    monkeypatch.setattr(
        codex_loader,
        "_load_jsonl_rate_limits_with_rejection",
        lambda **_: (None, {pool: (rejection, rejection.isoformat())}),
    )
    _write_reading(snapshot, now - 60, monkeypatch)

    limits = codex_loader.load_rate_limits()
    assert limits is not None
    assert limits.five_hour_pct == expected
    assert limits.limit_reached_at == (rejection.isoformat() if expected == 100 else "")


def test_live_reading_supersedes_only_older_local_rejection(
    observations: tuple[int, codex_loader.CodexRateLimits, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    now, local, snapshot = observations
    local.limit_id = "codex"
    rejection = datetime.fromtimestamp(now - 30, UTC)
    monkeypatch.setattr(
        codex_loader,
        "_load_jsonl_rate_limits_with_rejection",
        lambda **_: (None, {"codex": (rejection, rejection.isoformat())}),
    )
    _write_reading(snapshot, now - 60, monkeypatch)
    rejected = codex_loader.load_rate_limits()
    assert rejected is not None
    assert rejected.five_hour_pct == 100
    assert rejected.updated_at == rejected.limit_reached_at == rejection.isoformat()

    _write_reading(snapshot, now, monkeypatch)
    live = codex_loader.load_rate_limits()
    assert live is not None
    assert (live.five_hour_pct, live.seven_day_pct, live.limit_reached_at) == (88, 39, "")


@pytest.mark.parametrize(
    "platform",
    [
        pytest.param("macos", marks=pytest.mark.skipif(sys.platform != "darwin", reason="PyObjC")),
        "windows",
    ],
)
def test_manual_refresh_probes_before_rebuilding_quota(
    platform: str,
    observations: tuple[int, codex_loader.CodexRateLimits, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import agy, grok, muse, refresh
    from usage_common import service_status

    now, _, snapshot = observations
    _write_reading(
        {**snapshot, "primary": {**snapshot["primary"], "usedPercent": 65}}, now - 60, monkeypatch
    )
    calls = []

    def probe() -> codex_reset_credits.ResetCredits | None:
        calls.append(threading.current_thread())
        return codex_reset_credits.parse_credits({"rateLimits": snapshot}, now)

    monkeypatch.setattr(codex_reset_credits, "probe", probe)
    monkeypatch.setattr(model_registry, "update", lambda **_: None)
    monkeypatch.setattr(agy, "load_refresh_result", lambda *_: agy.AgyRefreshResult(None, True))
    monkeypatch.setattr(grok, "load_refresh_result", lambda *_: grok.GrokRefreshResult(None, True))
    monkeypatch.setattr(
        muse, "load_refresh_result", lambda *_, **__: muse.MuseRefreshResult(None, True)
    )
    monkeypatch.setattr(agy_quota_probe, "find_agy", lambda: None)
    monkeypatch.setattr(agy_desktop_quota, "available", lambda: False)
    keeper_calls: list[bool] = []
    monkeypatch.setattr(codex_window_keeper, "maybe_ping", keeper_calls.append)

    def status(config: service_status.ServiceStatusConfig) -> service_status.ServiceStatus:
        return service_status.ServiceStatus(config.service_name, False, "operational", "", "cache")

    monkeypatch.setattr(service_status, "get_service_status", status)
    monkeypatch.setattr(refresh, "get_service_status", status)

    async def fetch() -> PollOutcome:
        return PollOutcome(PollState.CONNECTION_ERROR)

    threads: list[threading.Thread] = []
    if platform == "macos":
        from menubar import app

        def thread_factory(**kwargs: Any) -> threading.Thread:
            worker = threading.Thread(**kwargs)
            threads.append(worker)
            return worker

        result: list[state.PopoverState] = []

        class Delegate:
            mock = False
            language = "en"
            latest_state = state._empty_state()
            _refresh_in_flight = False
            _refresh_queued = False
            _history_load_error_key = None
            burn_rate_trackers = {
                name: BurnRateTracker() for name in ("codex_session", "codex_weekly")
            }

            _refresh = app.AppDelegate._refresh
            _refresh_in_background = app.AppDelegate._refresh_in_background

            def _panel_window_is_visible(self) -> bool:
                return False

            def _load_history_entries(self) -> list[object]:
                return []

            async def _fetch(self) -> PollOutcome:
                return await fetch()

            def _load_codex_refresh_result(self) -> dict[str, object]:
                rows, percent, model, stale, credits = state.codex_rows(
                    mock=False, language=self.language, burn_rate_trackers=self.burn_rate_trackers
                )
                return dict(
                    codex_rows=rows,
                    codex_5h_pct=percent,
                    codex_model=model,
                    codex_stale=stale,
                    codex_credits=credits,
                )

            def performSelectorOnMainThread_withObject_waitUntilDone_(
                self, selector: str, value: Any, wait: bool
            ) -> None:
                if selector == "_applyRefreshResult:":
                    result.append(value["state"])

        monkeypatch.setattr(app, "threading", SimpleNamespace(Thread=thread_factory))
        app.AppDelegate.refreshNow_(cast(Any, Delegate()), None)
        threads[0].join(timeout=5)
        assert not threads[0].is_alive()
        assert len(result) == 1
        shown = result[0]
    else:
        from wintray import app as wintray

        controller = wintray._WindowsTrayController(mock=False, interval=60)
        monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)
        monkeypatch.setattr(controller, "_process_quota_notifications", lambda _: None)
        monkeypatch.setattr(controller, "_update_tray", lambda: None)
        monkeypatch.setattr(controller, "_fetch", fetch)
        controller.refresh_manual()
        worker = controller._refresh_thread
        if worker is not None:
            worker.join(timeout=5)
            assert not worker.is_alive()
        shown = controller.latest_state

    assert len(calls) == 1 and calls[0] is not threading.current_thread()
    assert (shown.codex_session.percent, shown.codex_weekly.percent) == (88, 39)
    payload = json.loads(quota_snapshot.SNAPSHOT_PATH.read_text())
    assert payload["agents"]["codex"]["five_hour"]["used_percent"] == 88
    assert payload["agents"]["codex"]["seven_day"]["used_percent"] == 39
