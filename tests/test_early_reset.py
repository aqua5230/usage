from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from loaders import (
    agy_quota_probe,
    cache_quarantine,
    claude_usage,
    codex_loader,
    codex_reset_credits,
)
from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow, _probe_via_cli
from loaders.claude_usage import PollOutcome, PollState, UsageSnapshot
from menubar import agy, grok, muse, refresh, reset_notes, reset_notifications, state
from panels.payload import _row_payload
from quota import (
    agy_window_keeper,
    codex_window_keeper,
    early_reset,
    keeper_outcome,
    model_registry,
    quota_snapshot,
    window_keeper,
)
from quota.burn_rate import BurnRateTracker
from usage_common import service_status
from wintray import app as wintray

NOW = 1_800_000_000
HOUR = 3600
DAY = 24 * HOUR
PREVIOUS = early_reset.WeeklyWindow(NOW + 2 * DAY)


def test_first_observation_only_sets_boundary() -> None:
    assert early_reset.observe(None, PREVIOUS.resets_at, NOW) == PREVIOUS


def test_unknown_account_keeps_identity_for_later_switch() -> None:
    previous = replace(PREVIOUS, account="a")
    unknown = early_reset.observe(previous, previous.resets_at + DAY, NOW)
    assert unknown is not None and unknown.account == "a"
    switched = early_reset.observe(unknown, unknown.resets_at + DAY, NOW, account="b")
    assert switched is not None and switched.event is None


@pytest.mark.parametrize("key", ["claude", "codex", "agy:Gemini"])
@pytest.mark.parametrize("change", [-DAY, 60, DAY])
def test_first_changed_observation_after_account_switch_only_confirms_baseline(
    key: str, change: int
) -> None:
    previous = replace(PREVIOUS, account="a")
    switched = early_reset.observe(
        previous, previous.resets_at, NOW, account="b", pending_on_account_change=True
    )
    assert switched is not None and switched.baseline_pending
    early_reset.save_windows({key: switched})
    confirmed = early_reset.observe(
        early_reset.load_windows()[key], previous.resets_at + change, NOW + 1, account="b"
    )
    assert confirmed is not None
    assert confirmed.resets_at == previous.resets_at + change
    assert not confirmed.baseline_pending
    assert confirmed.event is None
    current = early_reset.observe(confirmed, confirmed.resets_at + DAY, NOW + 2, account="b")
    assert current is not None and current.event == early_reset.ResetEvent("early_reset", NOW + 2)


@pytest.mark.parametrize("source", ["claude", "codex", "agy"])
@pytest.mark.parametrize("account", ["b", None])
def test_old_account_event_is_hidden_without_new_weekly_time(
    monkeypatch: pytest.MonkeyPatch, source: str, account: str | None
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    event = early_reset.ResetEvent("early_reset", NOW - 1)
    key = "agy:Gemini" if source == "agy" else source
    early_reset.save_windows({key: replace(PREVIOUS, event=event, account="a")})
    panel = state._empty_state("en")
    pending = reset_notifications.ResetNoticeBatch()
    if source == "codex":
        expiry = codex_reset_credits.ResetCredit(NOW + DAY, "credit")
        current = codex_reset_credits.ResetCredits(NOW, (expiry,), account)
        monkeypatch.setattr(
            codex_reset_credits, "load", lambda **_: codex_reset_credits.CreditReading(current)
        )
        _, row = reset_notes.update_codex_rows(
            (panel.codex_session, replace(panel.codex_weekly, resets_at=None)),
            "en",
            stale=False,
            notices=pending,
        )
    else:
        panel.agy_group_name = "Gemini"
        quota = (
            AgyQuotaResult([AgyQuotaGroup("Gemini", [], None, None)], "", account=account)
            if source == "agy"
            else None
        )
        claude = (
            UsageSnapshot(None, None, 4, None, "", NOW, account_uuid=account)
            if source == "claude"
            else None
        )
        reset_notes.apply_other_notes(
            panel, claude, agy.AgyRefreshResult(None, False, quota), pending
        )
        row = panel.agy_weekly if source == "agy" else panel.claude_weekly
    assert row.reset_note == ""
    assert pending.ready() == []


@pytest.mark.parametrize("cache_tag", ["a", None, "missing"])
def test_claude_loader_passes_new_account_without_using_unverified_quota(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, cache_tag: str | None
) -> None:
    status_path = tmp_path / "status.json"
    config_path = tmp_path / "claude.json"
    monkeypatch.setattr(claude_usage, "STATUS_FILE", str(status_path))
    monkeypatch.setattr(claude_usage, "_claude_json_file", lambda: str(config_path))
    monkeypatch.setattr(claude_usage, "time", SimpleNamespace(time=lambda: NOW))
    status_path.write_text(
        json.dumps(
            {
                "_rate_limits_account_uuid": "a",
                "rate_limits": {"seven_day": {"used_percentage": 30, "resets_at": NOW + DAY}},
            }
        )
    )
    config: dict[str, object] = {"oauthAccount": {"accountUuid": "b"}}
    if cache_tag != "missing":
        config["cachedUsageUtilization"] = {
            "accountUuid": cache_tag,
            "fetchedAtMs": NOW * 1000,
            "utilization": {
                "seven_day": {
                    "utilization": 30,
                    "resets_at": datetime.fromtimestamp(NOW + DAY, UTC).isoformat(),
                }
            },
        }
    config_path.write_text(json.dumps(config))

    outcome = asyncio.run(claude_usage.ClaudeUsageClient().fetch_once())
    assert outcome.state == PollState.LOADING
    assert outcome.snapshot is None
    assert outcome.account == "b"


@pytest.mark.parametrize(
    ("change", "now", "stale", "expected_kind"),
    [
        (DAY, NOW, False, "early_reset"),
        (1801, NOW, False, "early_reset"),
        (1800, NOW, False, None),
        (1, NOW, False, None),
        (DAY, PREVIOUS.resets_at - 1800, False, None),
        (DAY, PREVIOUS.resets_at, False, None),
        (DAY, NOW, True, None),
        (0, NOW, False, None),
        (-DAY, NOW, False, None),
        (-3 * DAY, NOW, False, None),
        (DAY, PREVIOUS.resets_at + DAY, False, None),
    ],
)
def test_observation_rules(change: int, now: float, stale: bool, expected_kind: str | None) -> None:
    new_reset = PREVIOUS.resets_at + change
    current = early_reset.observe(PREVIOUS, new_reset, now, stale=stale)
    assert current is not None
    if expected_kind is not None:
        assert current.event == early_reset.ResetEvent("early_reset", now)
    else:
        assert current.event is None
    assert current.resets_at == (
        new_reset if not stale and new_reset > max(now, PREVIOUS.resets_at) else PREVIOUS.resets_at
    )


def test_old_session_does_not_rewind_boundary_or_replay_event() -> None:
    current = early_reset.observe(PREVIOUS, PREVIOUS.resets_at + DAY, NOW)
    assert current is not None
    assert early_reset.observe(current, PREVIOUS.resets_at, NOW + 1) == current
    assert early_reset.observe(current, current.resets_at, NOW + 2) == current
    assert current.active_event(NOW + DAY - 1) == current.event
    assert current.active_event(NOW + DAY) is None


def test_saved_events_and_boundaries_survive_reload() -> None:
    current = early_reset.observe(
        PREVIOUS, PREVIOUS.resets_at + DAY, NOW, account="one", credit_used=True
    )
    assert current == early_reset.WeeklyWindow(
        PREVIOUS.resets_at + DAY, early_reset.ResetEvent("credit_used", NOW), "one"
    )
    early_reset.save_windows({"codex": current, "claude": PREVIOUS})
    assert json.loads(early_reset.STATE_PATH.read_text())["schema_version"] == 1
    assert early_reset.load_windows() == {"codex": current, "claude": PREVIOUS}


def test_old_weekly_state_is_ignored_without_quarantine() -> None:
    early_reset.STATE_PATH.parent.mkdir()
    early_reset.STATE_PATH.write_text(
        json.dumps({"schema_version": 2, "windows": {"codex": {"resets_at": PREVIOUS.resets_at}}})
    )
    assert early_reset.load_windows() == {}
    assert early_reset.STATE_PATH.exists()
    assert not cache_quarantine.QUARANTINE_DIR.exists()


def test_codex_records_credit_id_disappearance_before_weekly_jump(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = NOW
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(
        codex_reset_credits, "time", SimpleNamespace(time=lambda: now, monotonic=lambda: now)
    )
    expiry = NOW + 5 * DAY
    first = codex_reset_credits.ResetCredit(expiry, "used")
    replacement = codex_reset_credits.ResetCredit(expiry, "new")
    readings = iter([(first,), (replacement,), (replacement,)])
    monkeypatch.setattr(
        codex_reset_credits,
        "probe",
        lambda: codex_reset_credits.ResetCredits(now, next(readings), "a"),
    )
    codex_reset_credits.load(force=True)  # Seed the cache with the last successful probe.
    panel = state._empty_state("en")
    weekly = replace(panel.codex_weekly, resets_at=PREVIOUS.resets_at)
    reset_notes.update_codex_rows((panel.codex_session, weekly), "en", stale=False)
    now += HOUR
    codex_reset_credits.load(force=True)  # A periodic probe sees the ID disappear.
    now += 60
    jittered = replace(weekly, resets_at=PREVIOUS.resets_at + 60)
    reset_notes.update_codex_rows((panel.codex_session, jittered), "en", stale=False)
    now += HOUR
    weekly = replace(weekly, resets_at=PREVIOUS.resets_at + DAY)
    _, noted = reset_notes.update_codex_rows((panel.codex_session, weekly), "en", stale=False)
    assert noted.reset_note == "Reset used"
    assert early_reset.load_windows()["codex"].event == early_reset.ResetEvent("credit_used", now)


@pytest.mark.parametrize(
    ("old_expiry", "next_account", "use_detected", "kind"),
    [
        (NOW + DAY, "a", NOW + 1, "credit_used"),
        (NOW + DAY, "a", NOW - 1, "credit_used"),
        (NOW + DAY, "a", NOW + HOUR - DAY, "credit_used"),
        (NOW + DAY, "a", NOW + HOUR - DAY - 1, "early_reset"),
        (NOW + 1, "a", NOW + 1, "early_reset"),
        (NOW + DAY, "b", NOW + 1, "early_reset"),
    ],
)
def test_codex_jump_only_counts_same_account_credits_spent_within_24_hours(
    monkeypatch: pytest.MonkeyPatch,
    old_expiry: int,
    next_account: str,
    use_detected: int,
    kind: str,
) -> None:
    now = use_detected
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(
        codex_reset_credits, "time", SimpleNamespace(time=lambda: now, monotonic=lambda: now)
    )
    early_reset.save_windows({"codex": replace(PREVIOUS, account="a")})
    readings = iter(
        [
            codex_reset_credits.ResetCredits(
                use_detected - 10, (codex_reset_credits.ResetCredit(old_expiry, "a"),), "a"
            ),
            codex_reset_credits.ResetCredits(use_detected, (), next_account),
            codex_reset_credits.ResetCredits(NOW + HOUR, (), "a"),
        ]
    )
    monkeypatch.setattr(codex_reset_credits, "probe", lambda: next(readings))
    codex_reset_credits.load(force=True)
    codex_reset_credits.load(force=True)
    now = NOW + HOUR
    base = state._empty_state("en")
    weekly = replace(base.codex_weekly, resets_at=PREVIOUS.resets_at + DAY)
    notices = reset_notifications.ResetNoticeBatch()
    session_result, weekly_result = reset_notes.update_codex_rows(
        (base.codex_session, weekly), "en", stale=False, notices=notices
    )
    event = early_reset.load_windows()["codex"].event
    assert event is not None and event.kind == kind
    assert session_result is base.codex_session
    assert weekly_result.reset_note == ("Reset used" if kind == "credit_used" else "Reset early")
    if kind == "credit_used":
        assert notices.ready() == []
    else:
        assert notices.ready() == [reset_notifications.EarlyResetNotice("codex", now, None)]


def test_codex_rollover_is_not_early_and_needs_no_read(monkeypatch: pytest.MonkeyPatch) -> None:
    at_reset = PREVIOUS.resets_at
    early_reset.save_windows({"codex": PREVIOUS})
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: at_reset))
    forced: list[bool] = []

    def read(*, force: bool) -> codex_reset_credits.CreditReading:
        forced.append(force)
        return codex_reset_credits.CreditReading(None)

    monkeypatch.setattr(codex_reset_credits, "load", read)
    base = state._empty_state("en")
    weekly = replace(base.codex_weekly, resets_at=at_reset + DAY)
    rows = (base.codex_session, weekly)
    assert reset_notes.update_codex_rows(rows, "en", stale=True) == rows
    assert early_reset.load_windows()["codex"] == PREVIOUS
    assert reset_notes.update_codex_rows(rows, "en", stale=False) == rows
    rolled = early_reset.load_windows()["codex"]
    assert rolled.event is None and not rolled.baseline_pending
    assert rolled.resets_at == at_reset + DAY
    # A window that ran its course needs no fresh read: it cannot have reset early.
    assert forced == [False, False]


def test_codex_account_switch_clears_event_and_rebases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    base = state._empty_state("en")
    start = PREVIOUS.resets_at
    forced: list[bool] = []
    account_id = "a"

    def read(*, force: bool) -> codex_reset_credits.CreditReading:
        forced.append(force)
        current = codex_reset_credits.ResetCredits(NOW, (), account_id)
        return codex_reset_credits.CreditReading(current, fresh=True)

    monkeypatch.setattr(codex_reset_credits, "load", read)
    for account_id, resets, note in [
        ("a", start, ""),
        ("a", start + DAY, "Reset early"),
        ("b", start + 2 * DAY, ""),
        ("a", start + DAY, ""),
        ("a", start + 2 * DAY, ""),
        ("a", start + 3 * DAY, "Reset early"),
    ]:
        weekly = replace(base.codex_weekly, resets_at=resets)
        _, noted = reset_notes.update_codex_rows((base.codex_session, weekly), "en", stale=False)
        current = early_reset.load_windows()["codex"]
        assert (current.account, current.resets_at, noted.reset_note) == (account_id, resets, note)
    assert forced == [False, True, True, True, False, True]


@pytest.mark.parametrize("cached_account", ["a", "b", None])
def test_codex_failed_forced_read_only_sets_pending_baseline(
    monkeypatch: pytest.MonkeyPatch, cached_account: str | None
) -> None:
    early_reset.save_windows({"codex": replace(PREVIOUS, account="a")})
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))

    def read(*, force: bool) -> codex_reset_credits.CreditReading:
        assert force
        cached = (
            codex_reset_credits.ResetCredits(NOW, (), cached_account)
            if cached_account is not None
            else None
        )
        return codex_reset_credits.CreditReading(cached)

    monkeypatch.setattr(codex_reset_credits, "load", read)
    base = state._empty_state("en")
    weekly = replace(base.codex_weekly, resets_at=PREVIOUS.resets_at + DAY)
    notices = reset_notifications.ResetNoticeBatch()
    _, noted = reset_notes.update_codex_rows(
        (base.codex_session, weekly), "en", stale=False, notices=notices
    )
    assert noted.reset_note == ""
    assert notices.ready() == []
    assert early_reset.load_windows()["codex"] == early_reset.WeeklyWindow(
        PREVIOUS.resets_at + DAY, account="a", baseline_pending=True, pending_at=NOW
    )


def test_full_agy_fallback_does_not_observe_sliding_weekly_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = NOW
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    monkeypatch.setattr(agy_quota_probe, "_weekly_reset_times", set())
    monkeypatch.setattr(agy_quota_probe, "_seconds_until", lambda _: 7 * DAY)
    panel = state._empty_state("en")

    def refresh(fraction: float) -> None:
        resets_at = datetime.fromtimestamp(now + 7 * DAY, UTC).isoformat()
        group = agy_quota_probe._gemini_group_from_models(
            {
                "models": {
                    "gemini-pro": {
                        "quotaInfo": {"remainingFraction": fraction, "resetTime": resets_at}
                    }
                }
            }
        )
        assert group is not None and group.weekly is not None
        panel.agy_group_name = group.name
        quota = AgyQuotaResult([group], "", account="a")
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(
            panel, None, agy.AgyRefreshResult(None, False, quota), notices
        )
        assert notices.ready() == []
        assert panel.agy_weekly.reset_note == ""

    refresh(1)
    assert early_reset.load_windows() == {}
    now += 31 * 60
    refresh(0.9)
    windows = early_reset.load_windows()
    assert windows[f"agy:{panel.agy_group_name}"].resets_at == now + 7 * DAY
    for _ in range(2):
        now += 31 * 60
        refresh(1)
        assert early_reset.load_windows() == windows


@pytest.mark.parametrize("use_uuid", [True, False])
def test_claude_account_switch_clears_event_and_rebases(
    monkeypatch: pytest.MonkeyPatch, use_uuid: bool
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    base = state._empty_state("en")
    agy_result = agy.AgyRefreshResult(None, True)
    start = PREVIOUS.resets_at
    for account, resets, note in [
        ("a", start, ""),
        ("a", start + DAY, "Reset early"),
        ("b", start + 2 * DAY, ""),
        ("a", start + DAY, ""),
        ("a", start + 2 * DAY, "Reset early"),
    ]:
        snapshot = UsageSnapshot(
            None,
            None,
            10,
            resets,
            "",
            NOW,
            account_uuid=account if use_uuid else None,
            org="shared-org" if use_uuid else account,
        )
        reset_notes.apply_other_notes(base, snapshot, agy_result)
        current = early_reset.load_windows()["claude"]
        assert (current.account, current.resets_at, base.claude_weekly.reset_note) == (
            json.dumps([account, "shared-org"]) if use_uuid else account,
            resets,
            note,
        )


def test_agy_account_switch_clears_event_and_rebases(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    monkeypatch.setattr(agy_quota_probe, "find_agy", lambda: "/test/agy")
    monkeypatch.setattr(agy_quota_probe, "_probe_via_cli", _probe_via_cli)
    monkeypatch.setattr(agy_quota_probe, "_cli_retry_after_monotonic", 0.0)
    monkeypatch.setattr(agy_quota_probe, "_CLI_LOG_PATH", tmp_path / "agy.log")
    monkeypatch.setattr(
        agy_quota_probe, "_resolve_access_token", lambda _: pytest.fail("must use local credential")
    )
    base = state._empty_state("en")
    base.agy_group_name = "GEMINI MODELS"
    start = PREVIOUS.resets_at
    for index, (refresh_token, resets, note) in enumerate(
        [
            ("fake-refresh-a", start, ""),
            ("fake-refresh-a", start + DAY, "Reset early"),
            ("fake-refresh-b", start + 2 * DAY, ""),
            ("fake-refresh-a", start + DAY, ""),
            ("fake-refresh-a", start + 2 * DAY, "Reset early"),
        ]
    ):
        access_token = f"fake-access-{index}"
        fetched = datetime.fromtimestamp(NOW, UTC).isoformat()
        window = AgyQuotaWindow(60, "48h", 2880, datetime.fromtimestamp(resets, UTC).isoformat())
        result = AgyQuotaResult([AgyQuotaGroup(base.agy_group_name, [], window, None)], fetched)
        monkeypatch.setattr(
            agy_quota_probe,
            "_read_stored_token",
            lambda refresh_token=refresh_token, access_token=access_token: {
                "refresh_token": refresh_token,
                "access_token": access_token,
            },
        )
        monkeypatch.setattr(agy_quota_probe, "_run_usage_command", lambda *_, result=result: result)
        quota = agy_quota_probe.load_quota(max_age_minutes=-1)
        expected_account = sha256(refresh_token.encode()).hexdigest()[:16]
        assert quota is not None and quota.account == expected_account
        assert agy_quota_probe._read_cache() == quota
        assert refresh_token not in agy_quota_probe.CACHE_PATH.read_text()
        assert access_token not in agy_quota_probe.CACHE_PATH.read_text()
        reset_notes.apply_other_notes(base, None, agy.AgyRefreshResult(None, False, quota))
        current = early_reset.load_windows()["agy:GEMINI MODELS"]
        assert (current.account, current.resets_at, base.agy_weekly.reset_note) == (
            expected_account,
            resets,
            note,
        )


@pytest.mark.parametrize(
    "platform",
    [
        pytest.param(
            "macos", marks=pytest.mark.skipif(sys.platform != "darwin", reason="requires PyObjC")
        ),
        "windows",
    ],
)
@pytest.mark.parametrize("debug", ["0", "1"])
def test_reset_note_errors_leave_refresh_rows_intact(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, platform: str, debug: str
) -> None:
    monkeypatch.setenv("USAGE_DEBUG", debug)
    base = state._empty_state("en")
    codex_weekly = replace(base.codex_weekly, percent=25.0)
    agy_weekly = replace(base.agy_weekly, percent=60.0)
    rows = (base.codex_session, codex_weekly)
    projection = agy.AgyQuotaProjection("Gemini", base.agy_session, agy_weekly, None, None)
    monkeypatch.setattr(
        agy, "load_refresh_result", lambda *_: agy.AgyRefreshResult(projection, False)
    )
    monkeypatch.setattr(grok, "load_refresh_result", lambda *_: grok.GrokRefreshResult(None, True))
    monkeypatch.setattr(
        muse, "load_refresh_result", lambda *_, **__: muse.MuseRefreshResult(None, True)
    )
    monkeypatch.setattr(keeper_outcome, "notify_failures", lambda *_: None)
    for keeper in (window_keeper, agy_window_keeper, codex_window_keeper):
        monkeypatch.setattr(keeper, "maybe_ping", lambda *_: None)
    failures: list[str] = []

    def fail_codex(*args: object, **kwargs: object) -> None:
        failures.append("codex")
        raise RuntimeError("cannot annotate Codex")

    def fail_other(*args: object, **kwargs: object) -> None:
        failures.append("other")
        raise RuntimeError("cannot annotate Claude and agy")

    async def fetch() -> PollOutcome:
        return PollOutcome(PollState.SUCCESS, UsageSnapshot(None, None, 45, NOW + DAY, "", NOW))

    monkeypatch.setattr(reset_notes, "update_codex_rows", fail_codex)
    monkeypatch.setattr(reset_notes, "apply_other_notes", fail_other)
    if platform == "macos":
        monkeypatch.setattr(
            refresh,
            "get_service_status",
            lambda config: service_status.ServiceStatus(
                config.service_name, False, "operational", "", "cache"
            ),
        )
        monkeypatch.setattr(quota_snapshot, "write_snapshot", lambda: None)
        monkeypatch.setattr(model_registry, "update", lambda **_: None)
        delegate = SimpleNamespace(
            mock=False,
            language="en",
            latest_state=base,
            tracker=SimpleNamespace(group=lambda history: 0),
            burn_rate_trackers={
                "claude_session": BurnRateTracker(),
                "claude_weekly": BurnRateTracker(),
            },
            _history_load_error_key=None,
            _load_codex_refresh_result=lambda: {"codex_rows": rows, "codex_5h_pct": None},
            _load_history_entries=lambda: [],
            _fetch=fetch,
        )
        result = refresh.build_result(delegate, refresh.load_sources(delegate))["state"]
    else:
        controller = wintray._WindowsTrayController(mock=False, interval=60)
        controller.language = "en"
        monkeypatch.setattr(state, "codex_rows", lambda **_: (rows, None, "codex", None, None))
        monkeypatch.setattr(
            controller, "_history_source_scan", lambda: state.HistorySourceScan((), (), ())
        )
        monkeypatch.setattr(
            controller, "_load_entries", lambda _scan: wintray._RefreshData([], None)
        )
        monkeypatch.setattr(controller, "_fetch", fetch)
        monkeypatch.setattr(controller, "_service_statuses", lambda: ())
        result = controller._build_state()

    assert failures == ["codex", "other"]
    assert result.codex_weekly == codex_weekly
    assert result.agy_weekly == agy_weekly
    assert result.claude_weekly.percent == 45.0
    assert result.claude_weekly.reset_note == ""
    warnings = [
        record for record in caplog.records if "reset notes refresh failed" in record.message
    ]
    assert len(warnings) == (2 if debug == "1" else 0)
    assert all(record.exc_info for record in warnings)


def test_weekly_note_priority_and_payload() -> None:
    now = datetime(2026, 12, 24, 10).timestamp()
    soon = int(datetime(2026, 12, 26, 10).timestamp())
    later = int(now + 4 * DAY)
    credits = codex_reset_credits.ResetCredits(
        now, (codex_reset_credits.ResetCredit(later), codex_reset_credits.ResetCredit(soon))
    )
    row = state._empty_state("en").codex_weekly
    event = early_reset.WeeklyWindow(now + DAY, early_reset.ResetEvent("early_reset", now))

    def note_values(noted: state.QuotaRowState) -> list[object]:
        payload = _row_payload(noted)
        return [
            payload[key]
            for key in (
                "titleNote",
                "titleNoteCompact",
                "titleNoteWarning",
            )
        ]

    # An early reset is about the reset itself: it leads the reset line, not the title.
    early = reset_notes.note_row(
        replace(row, resets_at=now + 6 * DAY + 20 * 3600), event, "en", now
    )
    assert note_values(early) == ["", "", False]
    payload = _row_payload(early)
    assert [payload["resetNote"], payload["resetNoteCompact"]] == ["Reset early", "Early"]
    # Once the event is gone, a reused row drops the reset note again.
    cleared = _row_payload(reset_notes.note_row(early, None, "en", now))
    assert [cleared["resetNote"], cleared["resetNoteCompact"]] == ["", ""]
    assert note_values(reset_notes.note_row(row, event, "en", now, credits)) == [
        "",
        "",
        False,
    ]
    assert note_values(reset_notes.note_row(row, event, "en", now + DAY, credits)) == [
        "Usage reset expires 12/26",
        "Reset ×2",
        True,
    ]
    assert note_values(reset_notes.note_row(row, None, "en", soon, credits)) == [
        "Usage reset expires 12/28",
        "Reset ×1",
        True,
    ]
    assert note_values(
        reset_notes.note_row(
            row,
            None,
            "en",
            now,
            codex_reset_credits.ResetCredits(now, (codex_reset_credits.ResetCredit(later),)),
        )
    ) == ["Usage reset ×1", "Reset ×1", False]
    # Without usage near the limit, an unexpired reset is not worth a note.
    assert note_values(
        reset_notes.note_row(
            row,
            None,
            "en",
            now,
            codex_reset_credits.ResetCredits(now, (codex_reset_credits.ResetCredit(later),)),
            nearly_out=False,
        )
    ) == ["", "", False]
    assert note_values(
        reset_notes.note_row(row, None, "en", soon - DAY, credits, nearly_out=False)
    ) == ["Usage reset expires 12/26", "Reset ×2", True]
    assert note_values(reset_notes.note_row(row, None, "en", later, credits)) == [
        "",
        "",
        False,
    ]
    assert note_values(reset_notes.note_row(row, None, "en", now - DAY, credits)) == [
        "Usage reset expires 12/26",
        "Reset ×2",
        True,
    ]


def test_early_reset_wording_does_not_name_the_day() -> None:
    # Detection can lag the reset itself (20:59 reset, seen after midnight), and the note
    # lasts 24 hours, so it never says "today".
    detected = datetime(2026, 12, 24, 23, 50).timestamp()
    now = detected + 20 * 60
    row = state._empty_state("zh-TW").claude_weekly
    window = early_reset.WeeklyWindow(now + DAY, early_reset.ResetEvent("early_reset", detected))
    assert reset_notes.note_row(row, window, "zh-TW", detected).reset_note == "提早重置"
    assert reset_notes.note_row(row, window, "zh-TW", now).reset_note == "提早重置"


def test_agy_pools_independent_and_carried_samples_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def iso(timestamp: float) -> str:
        return datetime.fromtimestamp(timestamp, UTC).isoformat()

    def group(name: str, resets: float, *, carried: bool = False) -> AgyQuotaGroup:
        weekly = AgyQuotaWindow(60.0, "48h", 2880, resets_at=iso(resets))
        return AgyQuotaGroup(name, [], weekly, None, iso(NOW - HOUR) if carried else None)

    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(agy, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    base = state._empty_state("en")
    gems = "GEMINI MODELS"
    argon = "GEMINI 4 ARGON"
    claude_gpt = "CLAUDE AND GPT MODELS"
    base.agy_group_name = gems
    start = PREVIOUS.resets_at
    initial = AgyQuotaResult(
        [group(gems, start), group(argon, start + HOUR), group(claude_gpt, start)],
        iso(NOW),
        account="a",
    )
    claude_initial = UsageSnapshot(None, None, 10, start, "", NOW)
    reset_notes.apply_other_notes(base, claude_initial, agy.AgyRefreshResult(None, False, initial))
    assert len(early_reset.load_windows()) == 4
    assert base.agy_weekly.reset_note == ""
    assert base.claude_weekly.reset_note == ""

    updated = AgyQuotaResult(
        [
            group(gems, start + DAY),
            group(argon, start + DAY),
            group(claude_gpt, start + DAY, carried=True),
        ],
        iso(NOW),
        carried_groups=frozenset({argon}),
        account="a",
    )
    claude_stale = replace(claude_initial, weekly_reset_at=start + DAY, is_stale=True)
    reset_notes.apply_other_notes(base, claude_stale, agy.AgyRefreshResult(None, False, updated))
    assert base.claude_weekly.reset_note == ""
    assert base.agy_weekly.reset_note == "Reset early"
    assert base.agy_session.reset_note == ""
    windows = early_reset.load_windows()
    assert windows[f"agy:{claude_gpt}"] == replace(PREVIOUS, account="a", used_pct=40.0)
    assert windows[f"agy:{argon}"] == early_reset.WeeklyWindow(
        start + HOUR, account="a", used_pct=40.0
    )
    assert windows["claude"] == PREVIOUS

    monkeypatch.setattr(agy, "_last_quota", updated)
    monkeypatch.setattr(agy, "_agy_quota_group", lambda: "argon")
    projection = agy.reproject_cached_quota("en", {})
    assert projection is not None
    assert projection.weekly.reset_note == ""
    monkeypatch.setattr(agy, "_agy_quota_group", lambda: "gemini")
    projection = agy.reproject_cached_quota("en", {})
    assert projection is not None
    assert projection.weekly.reset_note == "Reset early"


def test_reliable_account_switch_needs_no_confirmation() -> None:
    """Claude and agy report the signed-in account, so its time is trusted at once."""
    previous = replace(PREVIOUS, account="a")
    switched = early_reset.observe(previous, previous.resets_at + DAY, NOW, account="b")
    assert switched is not None and not switched.baseline_pending and switched.event is None
    current = early_reset.observe(switched, switched.resets_at + DAY, NOW + 1, account="b")
    assert current is not None and current.event == early_reset.ResetEvent("early_reset", NOW + 1)


def test_codex_failed_read_at_rollover_does_not_swallow_next_early_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    at_reset = PREVIOUS.resets_at
    early_reset.save_windows({"codex": replace(PREVIOUS, account="a")})
    clock = {"now": at_reset}
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: clock["now"]))
    fresh = {"ok": False}

    def read(*, force: bool) -> codex_reset_credits.CreditReading:
        if not fresh["ok"]:
            return codex_reset_credits.CreditReading(None)
        current = codex_reset_credits.ResetCredits(clock["now"], (), "a")
        return codex_reset_credits.CreditReading(current, fresh=True)

    monkeypatch.setattr(codex_reset_credits, "load", read)
    base = state._empty_state("en")
    rolled = replace(base.codex_weekly, resets_at=at_reset + 7 * DAY)
    reset_notes.update_codex_rows((base.codex_session, rolled), "en", stale=False)
    assert not early_reset.load_windows()["codex"].baseline_pending
    clock["now"] = at_reset + DAY
    fresh["ok"] = True
    early = replace(base.codex_weekly, resets_at=at_reset + 9 * DAY)
    reset_notes.update_codex_rows((base.codex_session, early), "en", stale=False)
    event = early_reset.load_windows()["codex"].event
    assert event is not None and event.kind == "early_reset"


@pytest.mark.parametrize(
    ("session_percent", "weekly_percent", "account", "offset", "note"),
    [
        (10.0, 29.0, "a", 0, ""),
        (85.0, 29.0, "a", 0, ""),
        (10.0, 80.0, "a", 0, "Usage reset ×1"),
        (10.0, 80.0, None, 0, ""),
        (10.0, 80.0, "a", DAY, ""),
    ],
)
def test_codex_reset_note_only_near_the_limit(
    monkeypatch: pytest.MonkeyPatch,
    session_percent: float,
    weekly_percent: float,
    account: str | None,
    offset: int,
    note: str,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    credits = codex_reset_credits.parse_credits(
        {
            "accountId": account,
            "rateLimits": {
                "secondary": {
                    "windowDurationMins": 10080,
                    "resetsAt": int(PREVIOUS.resets_at) + offset,
                }
            },
            "rateLimitResetCredits": {
                "credits": [{"status": "available", "expiresAt": NOW + 10 * DAY}]
            },
        },
        NOW,
    )
    monkeypatch.setattr(
        codex_reset_credits,
        "load",
        lambda *, force: codex_reset_credits.CreditReading(credits, fresh=True),
    )
    base = state._empty_state("en")
    session = replace(base.codex_session, percent=session_percent)
    weekly = replace(base.codex_weekly, percent=weekly_percent, resets_at=PREVIOUS.resets_at)
    _, noted = reset_notes.update_codex_rows((session, weekly), "en", stale=False)
    assert noted.title_note == note


@pytest.fixture
def codex_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[
    dict[str, float],
    Callable[..., tuple[state.QuotaRowState, list[reset_notifications.ResetNotice]]],
]:
    clock: dict[str, float] = {"now": NOW}
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: clock["now"]))
    monkeypatch.setattr(
        codex_reset_credits,
        "time",
        SimpleNamespace(time=lambda: clock["now"], monotonic=lambda: clock["now"]),
    )
    panel = state._empty_state("en")

    def update(
        resets_at: float, percent: float = 10
    ) -> tuple[state.QuotaRowState, list[reset_notifications.ResetNotice]]:
        notices = reset_notifications.ResetNoticeBatch()
        weekly = replace(panel.codex_weekly, resets_at=resets_at, percent=percent)
        _, row = reset_notes.update_codex_rows(
            (panel.codex_session, weekly), "en", stale=False, notices=notices
        )
        return row, notices.ready()

    return clock, update


def test_codex_first_background_read_does_not_bind_new_account_to_old_window(
    monkeypatch: pytest.MonkeyPatch, codex_refresh: tuple[dict[str, float], Callable[..., Any]]
) -> None:
    clock, update = codex_refresh
    account = "a"
    monkeypatch.setattr(
        codex_reset_credits,
        "probe",
        lambda: codex_reset_credits.ResetCredits(clock["now"], (), account),
    )
    update(NOW + 2 * DAY)
    assert codex_reset_credits._active_probe is not None
    assert codex_reset_credits._active_probe.result(timeout=2).current is not None

    account = "b"
    clock["now"] += 60
    row, notices = update(NOW + 4 * DAY)
    assert row.reset_note == ""
    assert notices == []
    window = early_reset.load_windows()["codex"]
    assert (window.account, window.resets_at) == ("b", NOW + 4 * DAY)


def test_codex_earlier_window_does_not_display_old_account_credits(
    monkeypatch: pytest.MonkeyPatch, codex_refresh: tuple[dict[str, float], Callable[..., Any]]
) -> None:
    clock, update = codex_refresh
    account = "a"
    monkeypatch.setattr(
        codex_reset_credits,
        "probe",
        lambda: codex_reset_credits.ResetCredits(
            clock["now"],
            (codex_reset_credits.ResetCredit(NOW + 10 * DAY, "a-credit"),)
            if account == "a"
            else (),
            account,
        ),
    )
    codex_reset_credits.load(force=True)
    update(NOW + 5 * DAY, 20)

    account = "b"
    clock["now"] += 60
    row, notices = update(NOW + 2 * DAY, 85)
    assert row.title_note == ""
    assert row.reset_note == ""
    assert notices == []
    assert early_reset.load_windows()["codex"].account == "b"


def test_codex_pool_switch_only_sets_that_pools_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC).timestamp()
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(
        codex_reset_credits,
        "load",
        lambda **_: codex_reset_credits.CreditReading(
            codex_reset_credits.ResetCredits(now, (), "a"), fresh=True
        ),
    )
    trackers = {name: BurnRateTracker() for name in ("codex_session", "codex_weekly")}
    for pool, days in [("codex_spark", 2), ("codex", 4), ("codex_spark", 5)]:
        event = {
            "type": "codex.rate_limits",
            "rate_limits": {
                "limit_id": pool,
                "secondary": {
                    "used_percent": 25,
                    "window_minutes": 10080,
                    "reset_at": now + days * DAY,
                },
            },
        }
        limits = codex_loader._parse_sqlite_rate_limits_row(
            int(now), f"websocket event: {json.dumps(event)}"
        )
        assert limits is not None and limits.limit_id == pool
        monkeypatch.setattr(codex_loader, "load_rate_limits", lambda limits=limits: limits)
        rows, _, _, stale, _ = state.codex_rows(
            mock=False, language="en", burn_rate_trackers=trackers
        )
        notices = reset_notifications.ResetNoticeBatch()
        updated = reset_notes.update_codex_rows(
            rows, "en", stale=stale is not None, notices=notices
        )
        assert all(not row.reset_note for row in updated)
        assert notices.ready() == []
    windows = early_reset.load_windows()
    assert {window.resets_at for window in windows.values()} == {now + 4 * DAY, now + 5 * DAY}


def test_claude_same_user_switching_organizations_only_rebases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    panel = state._empty_state("en")
    for org, days in [("org-a", 2), ("org-b", 4)]:
        snapshot = UsageSnapshot(
            None, None, 25, NOW + days * DAY, "", NOW, account_uuid="same-user", org=org
        )
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(panel, snapshot, agy.AgyRefreshResult(None, True), notices)
        assert panel.claude_weekly.reset_note == ""
        assert notices.ready() == []
    assert early_reset.load_windows()["claude"].resets_at == NOW + 4 * DAY


@pytest.mark.parametrize("elapsed", [60, DAY - 1, DAY])
def test_codex_retries_pending_jump_until_24_hours(
    monkeypatch: pytest.MonkeyPatch,
    codex_refresh: tuple[dict[str, float], Callable[..., Any]],
    elapsed: int,
) -> None:
    clock, update = codex_refresh
    early_reset.save_windows({"codex": replace(PREVIOUS, account="a")})
    forced: list[bool] = []
    failures = 2

    def read(*, force: bool) -> codex_reset_credits.CreditReading:
        nonlocal failures
        forced.append(force)
        if failures:
            failures -= 1
            return codex_reset_credits.CreditReading(None)
        return codex_reset_credits.CreditReading(
            codex_reset_credits.ResetCredits(clock["now"], (), "a"), fresh=force
        )

    monkeypatch.setattr(codex_reset_credits, "load", read)
    resets_at = NOW + 6 * DAY
    for seconds in (0, 1):
        clock["now"] = NOW + seconds
        row, notices = update(resets_at)
        assert (row.reset_note, notices) == ("", [])
    clock["now"] = NOW + elapsed
    row, notices = update(resets_at)
    if elapsed < DAY:
        assert row.reset_note == "Reset early"
        assert notices == [reset_notifications.EarlyResetNotice("codex", NOW, 10)]
    else:
        assert (row.reset_note, notices) == ("", [])
    assert forced == [True, True, elapsed < DAY]
    assert not early_reset.load_windows()["codex"].baseline_pending


def test_codex_account_only_read_waits_for_credit_list(
    monkeypatch: pytest.MonkeyPatch, codex_refresh: tuple[dict[str, float], Callable[..., Any]]
) -> None:
    clock, update = codex_refresh
    expiry = NOW + 5 * DAY
    responses: Iterator[object] = iter(
        (
            {
                "accountId": "a",
                "rateLimitResetCredits": {
                    "credits": [{"id": "redeemed", "status": "available", "expiresAt": expiry}]
                },
            },
            {"accountId": "a"},
            {"accountId": "a", "rateLimitResetCredits": {"credits": []}},
        )
    )
    monkeypatch.setattr(
        codex_reset_credits,
        "probe",
        lambda: codex_reset_credits.parse_credits(next(responses), clock["now"]),
    )
    codex_reset_credits.load(force=True)
    update(NOW + 2 * DAY, 88)

    clock["now"] += 60
    row, notices = update(NOW + 4 * DAY)
    assert (row.reset_note, notices) == ("", [])
    clock["now"] += 60
    row, notices = update(NOW + 4 * DAY)
    assert (row.reset_note, notices) == ("Reset used", [])


def test_codex_redemption_can_explain_only_one_jump(
    monkeypatch: pytest.MonkeyPatch, codex_refresh: tuple[dict[str, float], Callable[..., Any]]
) -> None:
    clock, update = codex_refresh
    early_reset.save_windows({"codex": replace(PREVIOUS, account="a")})
    uses = (codex_reset_credits.CreditUse("redeemed", NOW, "a"),)
    monkeypatch.setattr(
        codex_reset_credits,
        "load",
        lambda *, force: codex_reset_credits.CreditReading(
            codex_reset_credits.ResetCredits(clock["now"], (), "a"), fresh=force, used=uses
        ),
    )
    row, notices = update(NOW + 4 * DAY)
    assert (row.reset_note, notices) == ("Reset used", [])

    for hour in (1, 2):
        clock["now"] = NOW + hour * HOUR
        row, notices = update(NOW + 4 * DAY + 2 * hour * HOUR)
        assert row.reset_note == "Reset early"
        assert notices == [reset_notifications.EarlyResetNotice("codex", clock["now"], 10)]


@pytest.mark.parametrize("previous_account", [None, "account-a"])
def test_agy_rebases_unknown_account_or_suppresses_duplicate_restored(
    monkeypatch: pytest.MonkeyPatch, previous_account: str | None
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    base = state._empty_state("en")
    base.agy_group_name = "GEMINI MODELS"
    key = "agy:GEMINI MODELS"
    assert early_reset.save_windows({key: replace(PREVIOUS, account=previous_account)})
    resets_at = PREVIOUS.resets_at + DAY
    window = AgyQuotaWindow(95, "72h", 4320, datetime.fromtimestamp(resets_at, UTC).isoformat())
    quota = AgyQuotaResult(
        [AgyQuotaGroup(base.agy_group_name, [], window, None)],
        datetime.fromtimestamp(NOW, UTC).isoformat(),
        account="account-a",
    )
    base.agy_weekly = replace(base.agy_weekly, available=True, percent=5, resets_at=resets_at)
    notices = reset_notifications.ResetNoticeBatch()
    reset_notes.apply_other_notes(base, None, agy.AgyRefreshResult(None, False, quota), notices)

    if previous_account is None:
        assert not notices.ready()
        assert base.agy_weekly.reset_note == ""
        assert early_reset.load_windows()[key] == early_reset.WeeklyWindow(
            resets_at, account="account-a", used_pct=5.0
        )
    else:
        assert len(notices.ready()) == 1
        assert base.agy_weekly.reset_note == "Reset early"
        assert base.agy_weekly.suppress_restored


def test_unreadable_weekly_state_survives_even_if_read_recovers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert early_reset.save_windows({"claude": PREVIOUS})
    original = early_reset.STATE_PATH.read_bytes()
    with monkeypatch.context() as patch:

        def denied(*args: object, **kwargs: object) -> str:
            raise PermissionError("busy")

        patch.setattr(Path, "read_text", denied)
        windows = early_reset.load_windows()

    windows["codex"] = PREVIOUS
    assert not early_reset.save_windows(windows)
    assert early_reset.STATE_PATH.read_bytes() == original


def _agy_iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat()


@pytest.mark.parametrize(
    ("saved_account", "read_account", "offset", "expect_same_account", "expect_event"),
    [
        ("a", "a", 60, True, True),
        ("a", "a", -60, True, True),
        ("a", "a", DAY, True, True),
        ("a", "a", -DAY, True, True),
        ("a", "b", 60, False, False),
        ("a", "b", DAY, False, False),
        ("a", "b", -DAY, False, False),
        ("a", None, 60, True, True),
        ("a", None, DAY, False, False),
        ("a", None, -DAY, False, False),
        (None, "a", 60, True, True),
        (None, "a", DAY, False, False),
        (None, "a", -DAY, False, False),
        (None, None, 60, True, True),
        (None, None, DAY, False, False),
        (None, None, -DAY, False, False),
    ],
)
def test_observe_live_account_window_matrix(
    saved_account: str | None,
    read_account: str | None,
    offset: int,
    expect_same_account: bool,
    expect_event: bool,
) -> None:
    existing_event = early_reset.ResetEvent("early_reset", NOW - 60)
    saved = early_reset.WeeklyWindow(
        PREVIOUS.resets_at,
        event=existing_event,
        account=saved_account,
        used_pct=69.0,
    )
    assert early_reset.save_windows({"agy:GEMINI MODELS": saved})
    loaded = early_reset.load_windows()["agy:GEMINI MODELS"]
    new_reset = PREVIOUS.resets_at + offset

    # Same-window cells preserve the existing event and compare usage; A->A forward jumps trigger.
    first = early_reset.observe_live(
        loaded, new_reset, 69.0, _agy_iso(NOW + 1), NOW + 1, account=read_account
    )
    assert first is not None
    expected_account = (
        read_account
        if read_account is not None
        else (saved_account if expect_same_account else None)
    )
    assert first.account == expected_account
    if expect_event:
        assert first.event is not None
    else:
        assert first.event is None
    if saved_account == "a" and read_account == "a" and offset < -120:
        assert first.resets_at == PREVIOUS.resets_at
        assert first.event == existing_event
    else:
        assert first.resets_at == new_reset


def test_observe_live_near_expiry_rollover_exception_for_same_account() -> None:
    saved = early_reset.WeeklyWindow(PREVIOUS.resets_at, account="a", used_pct=80.0)
    near_expiry = PREVIOUS.resets_at - 100
    rolled = early_reset.observe_live(
        saved,
        PREVIOUS.resets_at + 7 * DAY,
        1.0,
        _agy_iso(near_expiry),
        near_expiry,
        account="a",
    )
    assert rolled is not None
    assert rolled.event is None
    assert rolled.resets_at == PREVIOUS.resets_at + 7 * DAY
    assert rolled.used_pct == 1.0


def test_observe_live_usage_drop_rules_and_reload() -> None:
    t0 = NOW
    w = early_reset.observe_live(None, PREVIOUS.resets_at, 69.0, _agy_iso(t0), t0)
    assert w is not None and w.used_pct == 69.0 and w.event is None

    # Drop < 10 points only updates used_pct.
    w = early_reset.observe_live(w, PREVIOUS.resets_at, 60.0, _agy_iso(t0 + 60), t0 + 60)
    assert w is not None and w.used_pct == 60.0 and w.drop_read_at is None and w.event is None

    # First reading >= 10 points lower records drop_read_at without triggering.
    drop_t = _agy_iso(t0 + 120)
    w = early_reset.observe_live(w, PREVIOUS.resets_at, 1.0, drop_t, t0 + 120)
    assert w is not None and w.used_pct == 60.0 and w.drop_read_at == drop_t and w.event is None

    # Reapplying the exact same fetched_at does not confirm.
    w = early_reset.observe_live(w, PREVIOUS.resets_at, 1.0, drop_t, t0 + 130)
    assert w is not None and w.used_pct == 60.0 and w.drop_read_at == drop_t and w.event is None

    # Returning to a high number cancels the pending drop.
    w = early_reset.observe_live(w, PREVIOUS.resets_at, 55.0, _agy_iso(t0 + 180), t0 + 180)
    assert w is not None and w.used_pct == 55.0 and w.drop_read_at is None and w.event is None

    # A fresh two-reading drop across save/load confirms once and ignores repeat cache.
    first_low = _agy_iso(t0 + 240)
    w = early_reset.observe_live(w, PREVIOUS.resets_at, 1.0, first_low, t0 + 240)
    assert w is not None
    assert early_reset.save_windows({"agy:Gemini": w})
    reloaded = early_reset.load_windows()["agy:Gemini"]
    assert reloaded.drop_read_at == first_low

    second_low = _agy_iso(t0 + 300)
    confirmed = early_reset.observe_live(reloaded, PREVIOUS.resets_at, 1.0, second_low, t0 + 300)
    assert confirmed is not None
    assert confirmed.event == early_reset.ResetEvent("early_reset", t0 + 300)
    assert confirmed.used_pct == 1.0 and confirmed.drop_read_at is None

    # Reapplying the confirming cache does not retrigger.
    reapplied = early_reset.observe_live(confirmed, PREVIOUS.resets_at, 1.0, second_low, t0 + 360)
    assert reapplied == confirmed


@pytest.mark.parametrize("saved_account", ["a", None])
def test_observe_live_ignores_legacy_save_without_new_fields_or_with_pending_at(
    saved_account: str | None,
) -> None:
    early_reset.STATE_PATH.parent.mkdir(exist_ok=True)
    early_reset.STATE_PATH.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "windows": {
                    "agy:Gemini": {
                        "resets_at": PREVIOUS.resets_at,
                        "event": None,
                        "account": saved_account,
                        "baseline_pending": True,
                        "inactive": False,
                        "pending_at": NOW - 60,
                        "consumed_credits": [],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    loaded = early_reset.load_windows()["agy:Gemini"]
    assert loaded.used_pct is None and loaded.drop_read_at is None
    assert loaded.pending_at == NOW - 60

    observed = early_reset.observe_live(
        loaded, PREVIOUS.resets_at, 50.0, _agy_iso(NOW), NOW, account=saved_account
    )
    assert observed is not None
    assert observed.event is None
    assert observed.pending_at is None
    assert not observed.baseline_pending
    assert observed.used_pct == 50.0

    # A subsequent drop is not blocked by legacy pending_at.
    w1 = early_reset.observe_live(
        observed, PREVIOUS.resets_at, 1.0, _agy_iso(NOW + 60), NOW + 60, account=saved_account
    )
    w2 = early_reset.observe_live(
        w1, PREVIOUS.resets_at, 1.0, _agy_iso(NOW + 120), NOW + 120, account=saved_account
    )
    assert w2 is not None and w2.event == early_reset.ResetEvent("early_reset", NOW + 120)


@pytest.mark.parametrize(
    ("saved_account", "read_account", "offset", "expect_active"),
    [
        ("a", "a", 30, True),
        ("a", "a", DAY, True),
        ("a", "b", 30, False),
        ("a", "b", DAY, False),
        ("a", None, 30, True),
        ("a", None, DAY, False),
        (None, "a", 30, True),
        (None, "a", DAY, False),
        (None, None, 30, True),
        (None, None, DAY, False),
    ],
)
def test_agy_notes_notices_and_suppress_restored_match_same_account_rule(
    monkeypatch: pytest.MonkeyPatch,
    saved_account: str | None,
    read_account: str | None,
    offset: int,
    expect_active: bool,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    key = "agy:GEMINI MODELS"
    event = early_reset.ResetEvent("early_reset", NOW - 30)
    saved = early_reset.WeeklyWindow(
        PREVIOUS.resets_at, event=event, account=saved_account, used_pct=69.0
    )
    assert early_reset.save_windows({key: saved})

    resets_at = PREVIOUS.resets_at + offset
    window = AgyQuotaWindow(99, "72h", 4320, _agy_iso(resets_at))
    quota = AgyQuotaResult(
        [AgyQuotaGroup("GEMINI MODELS", [], window, None)],
        _agy_iso(NOW),
        account=read_account,
    )
    panel = state._empty_state("en")
    panel.agy_group_name = "GEMINI MODELS"
    panel.agy_weekly = replace(panel.agy_weekly, available=True, percent=1.0, resets_at=resets_at)
    notices = reset_notifications.ResetNoticeBatch()
    reset_notes.apply_other_notes(panel, None, agy.AgyRefreshResult(None, False, quota), notices)

    assert panel.agy_weekly.reset_note == ("Reset early" if expect_active else "")
    assert panel.agy_weekly.suppress_restored is expect_active
    assert len(notices.ready()) == (1 if expect_active else 0)

    # Also test agy_note directly against the pre-transition saved window (e.g. group toggle).
    monkeypatch.setattr(reset_notes, "_agy_windows", {key: saved})
    row = replace(
        state._empty_state("en").agy_weekly, available=True, percent=1.0, resets_at=resets_at
    )
    noted = reset_notes.agy_note(row, "GEMINI MODELS", "en", NOW, account=read_account)
    assert noted.reset_note == ("Reset early" if expect_active else "")
    expect_suppress = expect_active and abs(offset) <= early_reset.SAME_WINDOW_SECONDS
    assert noted.suppress_restored is expect_suppress


def test_agy_scenario_a_account_switching_with_unknown_accounts_never_notes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": NOW}
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: clock["now"]))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    panel = state._empty_state("en")
    panel.agy_group_name = "GEMINI MODELS"
    win_a = PREVIOUS.resets_at
    win_b = PREVIOUS.resets_at + 2 * DAY

    for resets_at, remaining in [
        (win_a, 31.0),
        (win_b, 85.0),
        (win_a, 31.0),
        (win_b, 99.0),
        (win_a, 31.0),
    ]:
        clock["now"] += 60
        window = AgyQuotaWindow(remaining, "72h", 4320, _agy_iso(resets_at))
        quota = AgyQuotaResult(
            [AgyQuotaGroup("GEMINI MODELS", [], window, None)],
            _agy_iso(clock["now"]),
            account=None,
        )
        panel.agy_weekly = replace(
            panel.agy_weekly, available=True, percent=100.0 - remaining, resets_at=resets_at
        )
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(
            panel, None, agy.AgyRefreshResult(None, False, quota), notices
        )
        assert panel.agy_weekly.reset_note == ""
        assert not panel.agy_weekly.suppress_restored
        assert notices.ready() == []


def test_agy_scenario_b_same_window_drop_with_unknown_account_notes_and_notifies_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": NOW}
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: clock["now"]))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    panel = state._empty_state("en")
    panel.agy_group_name = "GEMINI MODELS"
    resets_at = PREVIOUS.resets_at

    def refresh(remaining: float, fetched_at: str) -> list[reset_notifications.ResetNotice]:
        window = AgyQuotaWindow(remaining, "72h", 4320, _agy_iso(resets_at))
        quota = AgyQuotaResult(
            [AgyQuotaGroup("GEMINI MODELS", [], window, None)], fetched_at, account=None
        )
        panel.agy_weekly = replace(
            panel.agy_weekly, available=True, percent=100.0 - remaining, resets_at=resets_at
        )
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(
            panel, None, agy.AgyRefreshResult(None, False, quota), notices
        )
        return notices.ready()

    assert refresh(31.0, _agy_iso(NOW)) == []
    assert panel.agy_weekly.reset_note == ""

    clock["now"] += 300
    t_drop = _agy_iso(clock["now"])
    assert refresh(99.0, t_drop) == []
    assert panel.agy_weekly.reset_note == ""

    # Reapplying the same cached reading must not confirm.
    clock["now"] += 30
    assert refresh(99.0, t_drop) == []
    assert panel.agy_weekly.reset_note == ""

    # Second reading with a new fetched_at confirms once and notifies once.
    clock["now"] += 300
    notices = refresh(99.0, _agy_iso(clock["now"]))
    assert panel.agy_weekly.reset_note == "Reset early"
    assert panel.agy_weekly.suppress_restored
    assert notices == [reset_notifications.EarlyResetNotice("agy:GEMINI MODELS", clock["now"], 1.0)]
    reset_notifications.deliver(notices, "en", lambda *_: True)

    # Following reading keeps the note without sending a second notification.
    clock["now"] += 300
    assert refresh(99.0, _agy_iso(clock["now"])) == []
    assert panel.agy_weekly.reset_note == "Reset early"


def test_agy_scenario_c_gemini_reset_leaves_claude_gpt_group_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = {"now": NOW}
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: clock["now"]))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    panel = state._empty_state("en")
    panel.agy_group_name = "GEMINI MODELS"
    resets_at = PREVIOUS.resets_at

    def refresh(gemini_remaining: float, claude_remaining: float, fetched_at: str) -> list[Any]:
        quota = AgyQuotaResult(
            [
                AgyQuotaGroup(
                    "GEMINI MODELS",
                    [],
                    AgyQuotaWindow(gemini_remaining, "72h", 4320, _agy_iso(resets_at)),
                    None,
                ),
                AgyQuotaGroup(
                    "CLAUDE AND GPT MODELS",
                    [],
                    AgyQuotaWindow(claude_remaining, "72h", 4320, _agy_iso(resets_at)),
                    None,
                ),
            ],
            fetched_at,
            account=None,
        )
        panel.agy_weekly = replace(
            panel.agy_weekly,
            available=True,
            percent=100.0 - gemini_remaining,
            resets_at=resets_at,
        )
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(
            panel, None, agy.AgyRefreshResult(None, False, quota), notices
        )
        return notices.ready()

    assert refresh(31.0, 50.0, _agy_iso(NOW)) == []
    clock["now"] += 300
    assert refresh(99.0, 50.0, _agy_iso(clock["now"])) == []
    clock["now"] += 300
    notices = refresh(99.0, 50.0, _agy_iso(clock["now"]))
    assert notices == [reset_notifications.EarlyResetNotice("agy:GEMINI MODELS", clock["now"], 1.0)]
    assert panel.agy_weekly.reset_note == "Reset early"

    claude_row = replace(
        state._empty_state("en").agy_weekly, available=True, percent=50.0, resets_at=resets_at
    )
    switched = reset_notes.agy_note(
        claude_row, "CLAUDE AND GPT MODELS", "en", clock["now"], account=None
    )
    assert switched.reset_note == ""
    assert not switched.suppress_restored


def test_agy_first_reading_of_an_early_refill_does_not_announce_a_restore(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    suppressed = []
    notified = []
    for step, remaining in enumerate([0.0, 100.0, 100.0]):
        now = NOW + step * 300
        monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda now=now: now))
        panel = state._empty_state("en")
        panel.agy_group_name = "GEMINI MODELS"
        window = AgyQuotaWindow(remaining, "72h", 4320, _agy_iso(PREVIOUS.resets_at))
        quota = AgyQuotaResult(
            [AgyQuotaGroup("GEMINI MODELS", [], window, None)], _agy_iso(now), account="a"
        )
        panel.agy_weekly = replace(
            panel.agy_weekly,
            available=True,
            percent=100.0 - remaining,
            resets_at=PREVIOUS.resets_at,
        )
        notices = reset_notifications.ResetNoticeBatch()
        reset_notes.apply_other_notes(
            panel, None, agy.AgyRefreshResult(None, False, quota), notices
        )
        suppressed.append(panel.agy_weekly.suppress_restored)
        notified.append(len(notices.ready()))

    assert suppressed == [False, True, True]
    assert notified == [0, 0, 1]
