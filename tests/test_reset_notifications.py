from __future__ import annotations

import json
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from loaders import cache_quarantine
from loaders import codex_reset_credits as credits
from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from loaders.claude_usage import UsageSnapshot
from menubar import agy, reset_notes, state
from menubar import reset_notifications as notifications
from quota import early_reset, model_registry, quota_snapshot
from usage_common.i18n import _t
from usage_common.prefs import _save_preferences
from wintray import app as wintray

NOW = 1_800_000_000
DAY = 86400


def test_weekly_notifications_cover_inactive_agy_pools_and_deduplicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(reset_notes, "_agy_windows", {})
    monkeypatch.setattr(
        credits,
        "load",
        lambda **_: credits.CreditReading(credits.ResetCredits(NOW, (), "a"), fresh=True),
    )
    panel = state._empty_state("en")
    panel.agy_group_name = "Gemini"
    panel.claude_weekly = replace(panel.claude_weekly, percent=4)

    def refresh(resets_at: int) -> list[notifications.ResetNotice]:
        notices = notifications.ResetNoticeBatch()
        snapshot = UsageSnapshot(None, None, 4, resets_at, "", NOW)
        window = AgyQuotaWindow(97, "", None, datetime.fromtimestamp(resets_at, UTC).isoformat())
        quota = AgyQuotaResult(
            [AgyQuotaGroup(name, [], window, None) for name in ("Gemini", "Argon")],
            "",
            account="a",
        )
        reset_notes.apply_other_notes(
            panel, snapshot, agy.AgyRefreshResult(None, False, quota), notices
        )
        weekly = replace(panel.codex_weekly, resets_at=resets_at, percent=5)
        reset_notes.update_codex_rows(
            (panel.codex_session, weekly), "en", stale=False, notices=notices
        )
        return notices.ready()

    assert refresh(NOW + 2 * DAY) == []
    notices = refresh(NOW + 3 * DAY)
    assert notices == [
        notifications.EarlyResetNotice("claude", NOW, 4),
        notifications.EarlyResetNotice("agy:Gemini", NOW, 3),
        notifications.EarlyResetNotice("agy:Argon", NOW, 3),
        notifications.EarlyResetNotice("codex", NOW, 5),
    ]
    sent: list[str] = []
    notifications.deliver(notices, "en", lambda _, body: sent.append(body))
    assert sent == [
        "Claude Weekly reset early. Now 4% used.",
        "Antigravity Gemini Weekly reset early. Now 3% used.",
        "Antigravity Argon Weekly reset early. Now 3% used.",
        "Codex Weekly reset early. Now 5% used.",
    ]

    # The next update reloads the observation state. Replaying a queued batch
    # also reloads the persisted delivery state and cannot send duplicates.
    assert refresh(NOW + 3 * DAY) == []
    notifications.deliver(notices, "en", lambda *_: pytest.fail("duplicate notification"))
    notifications.deliver(
        [notifications.EarlyResetNotice("codex", NOW + 1, 7)],
        "en",
        lambda _, body: sent.append(body),
    )
    assert len(sent) == 5


def test_credit_expiry_reminds_once_per_earliest_credit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    panel = state._empty_state("en")
    sent: list[str] = []
    expired = credits.ResetCredit(NOW, "expired")
    first = credits.ResetCredit(NOW + 3 * DAY, "first")
    next_credit = credits.ResetCredit(NOW + 3 * DAY, "next")
    first = replace(first, expires_at=NOW + DAY)
    later = credits.ResetCredit(NOW + 3 * DAY + 1, "later")

    def refresh(*available: credits.ResetCredit) -> None:
        reading = credits.CreditReading(credits.ResetCredits(NOW, available))
        monkeypatch.setattr(credits, "load", lambda **_: reading)
        notices = notifications.ResetNoticeBatch()
        # Expiry warnings still work when the weekly quota display is missing.
        rows = (panel.codex_session, panel.codex_session)
        reset_notes.update_codex_rows(rows, "en", stale=False, notices=notices)
        notifications.deliver(notices.ready(), "en", lambda _, body: sent.append(body))

    refresh(expired, later)
    assert sent == []
    refresh(next_credit, first, expired)
    assert len(sent) == 1
    expiry = datetime.fromtimestamp(first.expires_at)
    date = _t("en", "weekly_note_month_day", month=expiry.month, day=expiry.day)
    expected = _t("en", "notif_credit_expiring_body", n=2, date=date)
    assert sent[0] == expected
    refresh(first, next_credit)
    refresh(first, next_credit)
    assert len(sent) == 2
    second_expiry = datetime.fromtimestamp(next_credit.expires_at)
    second_date = _t(
        "en", "weekly_note_month_day", month=second_expiry.month, day=second_expiry.day
    )
    assert sent[1] == _t("en", "notif_credit_expiring_body", n=2, date=second_date)
    assert json.loads(notifications.STATE_PATH.read_text())["credit_ids"] == ["first", "next"]


def test_retry_early_reset_after_notification_state_write_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    panel = state._empty_state("en")

    def refresh(resets_at: int) -> list[notifications.ResetNotice]:
        pending = notifications.ResetNoticeBatch()
        snapshot = UsageSnapshot(None, None, 4, resets_at, "", NOW)
        reset_notes.apply_other_notes(panel, snapshot, agy.AgyRefreshResult(None, True), pending)
        return pending.ready()

    assert refresh(NOW + 2 * DAY) == []
    pending = refresh(NOW + 3 * DAY)
    with monkeypatch.context() as patch:
        patch.setattr(notifications, "write_atomic_json", lambda *_: False)
        notifications.deliver(pending, "en", lambda *_: pytest.fail("sent before saving"))
    retried = refresh(NOW + 3 * DAY)
    assert retried == [notifications.EarlyResetNotice("claude", NOW, None)]
    sent: list[str] = []
    notifications.deliver(retried, "en", lambda title, _: sent.append(title))
    assert sent == [_t("en", "notif_early_reset_title")]
    assert refresh(NOW + 3 * DAY) == []


def test_weekly_state_write_failure_keeps_note_and_suppresses_all_early_notices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(credits, "load", lambda **_: credits.CreditReading(None))
    event = early_reset.ResetEvent("early_reset", NOW - 1)
    early_reset.save_windows(
        {
            "codex": early_reset.WeeklyWindow(NOW + 2 * DAY, event),
            "claude": early_reset.WeeklyWindow(NOW + 2 * DAY),
        }
    )
    monkeypatch.setattr(early_reset, "write_atomic_json", lambda *_: False)
    panel = state._empty_state("en")
    pending = notifications.ResetNoticeBatch()
    codex = replace(panel.codex_weekly, resets_at=NOW + 2 * DAY)
    _, noted = reset_notes.update_codex_rows(
        (panel.codex_session, codex), "en", stale=False, notices=pending
    )
    assert noted.reset_note == "Reset early"
    snapshot = UsageSnapshot(None, None, 4, NOW + 3 * DAY, "", NOW)
    reset_notes.apply_other_notes(panel, snapshot, agy.AgyRefreshResult(None, True), pending)
    assert panel.claude_weekly.reset_note == "Reset early"
    assert pending.ready() == []
    assert early_reset.load_windows()["claude"].event is None


@pytest.mark.parametrize(
    ("raw", "quarantined"),
    [
        ("{", True),
        ('{"schema_version": 1, "windows": {"claude": false}, "credit_ids": []}', True),
        ('{"schema_version": 99}', False),
    ],
)
def test_bad_notification_state_recovers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, raw: str, quarantined: bool
) -> None:
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / "quarantine")
    notifications.STATE_PATH.parent.mkdir()
    notifications.STATE_PATH.write_text(raw, encoding="utf-8")
    pending: list[notifications.ResetNotice] = [
        notifications.EarlyResetNotice("claude", NOW, 1),
        notifications.CreditExpiryNotice("credit", NOW + DAY, 1),
    ]
    sent: list[str] = []
    notifications.deliver(pending, "en", lambda title, _: sent.append(title))
    notifications.deliver(pending, "en", lambda *_: pytest.fail("duplicate notification"))
    assert len(sent) == 2
    backups = list(cache_quarantine.QUARANTINE_DIR.glob("*.bak"))
    assert len(backups) == int(quarantined)
    if quarantined:
        assert backups[0].read_text(encoding="utf-8") == raw


def test_notification_isolation_rechecks_file_before_moving_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = notifications.STATE_PATH
    path.parent.mkdir()
    path.write_text("{", encoding="utf-8")
    read_text = Path.read_text
    persisted = {"schema_version": 1, "windows": {"claude": [NOW]}, "credit_ids": []}

    def read_then_replace(self: Path, *args: Any, **kwargs: Any) -> str:
        raw = read_text(self, *args, **kwargs)
        if self == path and raw == "{":
            path.write_text(json.dumps(persisted), encoding="utf-8")
        return raw

    monkeypatch.setattr(Path, "read_text", read_then_replace)
    notice = notifications.EarlyResetNotice("claude", NOW, 1)
    notifications.deliver([notice], "en", lambda *_: pytest.fail("duplicate notification"))
    assert json.loads(path.read_text()) == persisted
    assert not cache_quarantine.QUARANTINE_DIR.exists()


def test_notification_delivery_waits_for_background_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = notifications.STATE_PATH
    path.parent.mkdir()
    path.write_text("{", encoding="utf-8")
    read_text = Path.read_text
    read, release, delivering = (threading.Event() for _ in range(3))
    notice = notifications.EarlyResetNotice("claude", NOW, 1)
    window = early_reset.WeeklyWindow(NOW + DAY, early_reset.ResetEvent("early_reset", NOW))
    pending = notifications.ResetNoticeBatch()
    sent: list[str] = []

    def pause_first_read(self: Path, *args: Any, **kwargs: Any) -> str:
        raw = read_text(self, *args, **kwargs)
        if self == path and raw == "{" and not read.is_set():
            read.set()
            assert release.wait(2)
        return raw

    def deliver() -> None:
        delivering.set()
        notifications.deliver([notice], "en", lambda title, _: sent.append(title))

    monkeypatch.setattr(Path, "read_text", pause_first_read)
    with ThreadPoolExecutor(max_workers=2) as pool:
        collection = pool.submit(
            notifications.collect_early_reset, pending, "claude", window, 1, NOW, account=None
        )
        try:
            assert read.wait(2)
            delivery = pool.submit(deliver)
            assert delivering.wait(2)
            with pytest.raises(TimeoutError):
                delivery.result(timeout=0.05)
        finally:
            release.set()
        collection.result(timeout=2)
        delivery.result(timeout=2)
    notifications.deliver(pending.ready(), "en", lambda *_: pytest.fail("duplicate notification"))
    assert sent == [_t("en", "notif_early_reset_title")]
    assert json.loads(path.read_text())["windows"] == {"claude": [NOW]}


@pytest.mark.parametrize(
    ("pref", "value", "expected_titles"),
    [
        # The per-kind switches were removed; a value saved by an older build is ignored.
        (
            "quota_notify_early_reset",
            False,
            ["notif_early_reset_title", "notif_credit_expiring_title"],
        ),
        ("quota_notifications", False, []),
        ("hide_codex_section", True, []),
    ],
)
def test_delivery_respects_current_preferences(
    pref: str, value: bool, expected_titles: list[str]
) -> None:
    notices: list[notifications.ResetNotice] = [
        notifications.EarlyResetNotice("codex", NOW, 1),
        notifications.CreditExpiryNotice("credit", NOW + DAY, 1),
    ]
    _save_preferences({pref: value})
    sent: list[str] = []
    notifications.deliver(notices, "en", lambda title, _: sent.append(title))
    assert sent == [_t("en", key) for key in expected_titles]
    _save_preferences({})
    notifications.deliver(notices, "en", lambda title, _: sent.append(title))
    assert len(sent) == len(notices)


@pytest.mark.parametrize("debug", ["0", "1"])
def test_windows_dispatches_to_ui_and_panel_refresh_survives_notification_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, debug: str
) -> None:
    monkeypatch.setenv("USAGE_DEBUG", debug)
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    panel = state._empty_state("en")
    panel.status_text = "Refreshed"
    ui: list[Callable[[], None]] = []
    sent: list[str] = []
    rendered: list[str] = []

    def build(*, notices: notifications.ResetNoticeBatch, **_: object) -> state.PopoverState:
        notices.items.extend(
            [
                notifications.EarlyResetNotice("claude", NOW, 1),
                notifications.CreditExpiryNotice("credit", NOW + DAY, 1),
            ]
        )
        return panel

    def toast(title: str, _body: str, **_: object) -> bool:
        sent.append(title)
        if len(sent) == 1:
            raise RuntimeError("test notification failure")
        return True

    monkeypatch.setattr(controller, "_build_state", build)
    monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)
    monkeypatch.setattr(controller, "_process_quota_notifications", lambda _: None)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", ui.append)
    monkeypatch.setattr(controller, "_show_interactive_toast", toast)
    monkeypatch.setattr(controller, "_update_tray", lambda: rendered.append(panel.status_text))
    monkeypatch.setattr(quota_snapshot, "write_snapshot", lambda: None)
    monkeypatch.setattr(model_registry, "update", lambda **_: None)

    controller._refresh_worker()
    assert controller.latest_state is panel
    assert rendered == ["Refreshed"]
    assert not sent
    assert len(ui) == 1
    ui[0]()
    assert len(sent) == 2
    warnings = [
        record for record in caplog.records if "Reset notification delivery" in record.message
    ]
    assert len(warnings) == (1 if debug == "1" else 0)


@pytest.mark.parametrize("platform", ["windows", "macos"])
@pytest.mark.parametrize("scenario", ["early", "credit", "pending", "normal"])
def test_codex_depleted_recovery_only_notifies_for_the_classified_reset(
    monkeypatch: pytest.MonkeyPatch, scenario: str, platform: str
) -> None:
    now = NOW
    monkeypatch.setattr(reset_notes, "time", SimpleNamespace(time=lambda: now))

    def read(*, force: bool) -> credits.CreditReading:
        used = (credits.CreditUse("used", now, "a"),) if scenario == "credit" else ()
        return credits.CreditReading(
            credits.ResetCredits(now, (), "a"), fresh=force and scenario != "pending", used=used
        )

    monkeypatch.setattr(credits, "load", read)
    controller: Any
    if platform == "macos":
        if sys.platform != "darwin":
            pytest.skip("macOS notification code requires PyObjC")
        from menubar import app

        controller = app.AppDelegate.alloc().initWithMock_interval_(False, 60)
        monkeypatch.setattr(app, "_quota_notifications_enabled", lambda: True)
    else:
        controller = wintray._WindowsTrayController(mock=False, interval=60)
        monkeypatch.setattr(wintray, "_quota_notifications_enabled", lambda: True)
    sent: list[str] = []
    monkeypatch.setattr(
        controller, "_send_quota_notification", lambda event, _: sent.append(event.kind)
    )
    panel = state._empty_state("en")
    weekly = panel.codex_weekly
    first_at = NOW + 2 * DAY

    def update(percent: float, resets_at: float) -> None:
        batch = notifications.ResetNoticeBatch()
        panel.codex_session, panel.codex_weekly = reset_notes.update_codex_rows(
            (
                panel.codex_session,
                replace(weekly, percent=percent, resets_at=resets_at, available=True),
            ),
            "en",
            stale=False,
            notices=batch,
        )
        controller._process_quota_notifications(panel)
        notifications.deliver(batch.ready(), "en", lambda title, _: sent.append(title))

    update(100, first_at)
    assert sent == ["depleted"]
    sent.clear()
    now = first_at if scenario == "normal" else NOW + 60
    update(1, NOW + 7 * DAY)
    expected = {
        "early": [_t("en", "notif_early_reset_title")],
        "credit": [],
        "pending": [],
        "normal": ["restored"],
    }
    assert sent == expected[scenario]


@pytest.mark.parametrize(
    "notice",
    [
        notifications.CreditExpiryNotice("credit", NOW + DAY, 1),
        notifications.EarlyResetNotice("codex", NOW, 1),
    ],
)
@pytest.mark.parametrize("raise_error", [True, False])
def test_windows_failed_reset_notification_retries_until_accepted(
    monkeypatch: pytest.MonkeyPatch, notice: notifications.ResetNotice, raise_error: bool
) -> None:
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    monkeypatch.setattr(controller, "_show_interactive_toast", lambda *_, **__: False)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())
    accepted: list[str] = []
    accepting = False

    def notify(_message: str, title: str) -> bool:
        if not accepting:
            if raise_error:
                raise OSError("test Windows notification rejected")
            return False
        accepted.append(title)
        return True

    controller.icon = SimpleNamespace(notify=notify)
    controller._queue_reset_notifications([notice])
    assert notifications._load_sent() == ({}, [])
    accepting = True
    controller._queue_reset_notifications([notice])
    controller._queue_reset_notifications([notice])
    assert len(accepted) == 1


def test_windows_toast_failure_callback_reopens_reset_notice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shown: list[Any] = []
    monkeypatch.setitem(
        sys.modules,
        "windows_toasts",
        SimpleNamespace(
            Toast=lambda **_: SimpleNamespace(AddAction=lambda _: None),
            ToastButton=lambda **_: None,
        ),
    )
    monkeypatch.setattr(
        wintray, "_create_toast_backend", lambda: SimpleNamespace(show_toast=shown.append)
    )
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())
    notice = notifications.EarlyResetNotice("codex", NOW, 1)
    controller._queue_reset_notifications([notice])
    assert len(shown) == 1
    assert callable(getattr(shown[0], "on_failed", None))
    shown[0].on_failed(SimpleNamespace(error_code=1))
    assert notifications._load_sent() == ({}, [])

    controller._queue_reset_notifications([notice])
    assert len(shown) == 2
    shown[0].on_failed(SimpleNamespace(error_code=1))
    controller._queue_reset_notifications([notice])
    assert len(shown) == 2
