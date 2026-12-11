from __future__ import annotations

import json
import shutil
import subprocess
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
from menubar.prefs import RESET_NOTIFICATION_KEYS
from quota import early_reset, model_registry, quota_snapshot
from usage_common.i18n import _t
from usage_common.prefs import _load_preferences, _save_preferences
from wintray import app as wintray
from wintray import login_item as win_login_item
from wintray import menu as wintray_menu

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
        lambda **_: credits.CreditReading(credits.ResetCredits(NOW, ()), fresh=True),
    )
    panel = state._empty_state("en")
    panel.agy_group_name = "Gemini"
    panel.claude_weekly = replace(panel.claude_weekly, percent=4)

    def refresh(resets_at: int) -> list[notifications.ResetNotice]:
        notices = notifications.ResetNoticeBatch()
        snapshot = UsageSnapshot(None, None, 4, resets_at, "", NOW)
        window = AgyQuotaWindow(97, "", None, datetime.fromtimestamp(resets_at, UTC).isoformat())
        quota = AgyQuotaResult(
            [AgyQuotaGroup(name, [], window, None) for name in ("Gemini", "Argon")], ""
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
    assert sent[1] == expected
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
    assert noted.title_note == "Reset early"
    snapshot = UsageSnapshot(None, None, 4, NOW + 3 * DAY, "", NOW)
    reset_notes.apply_other_notes(panel, snapshot, agy.AgyRefreshResult(None, True), pending)
    assert panel.claude_weekly.title_note == "Reset early"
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
        (RESET_NOTIFICATION_KEYS[0], False, ["notif_credit_expiring_title"]),
        (RESET_NOTIFICATION_KEYS[1], False, ["notif_early_reset_title"]),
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

    def toast(title: str, _body: str) -> bool:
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


def test_windows_reset_menu_items_save_and_reload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    group = next(
        entry
        for entry in wintray._menu_model()
        if isinstance(entry, wintray_menu.MenuGroup)
        and entry.i18n_key == "quota_notifications_menu"
    )
    commands = [
        entry
        for entry in group.children
        if isinstance(entry, wintray_menu.MenuCommand)
        and entry.action == "toggle_reset_notification"
    ]
    assert tuple(command.i18n_key for command in commands) == RESET_NOTIFICATION_KEYS

    def fake_item(label: str, action: Any, **kwargs: Any) -> SimpleNamespace:
        return SimpleNamespace(label=label, action=action, **kwargs)

    for command in commands:
        key = command.i18n_key
        assert wintray_menu.TRAY in command.surfaces and wintray_menu.PANEL in command.surfaces
        item = wintray._tray_menu_entry(SimpleNamespace(MenuItem=fake_item), controller, command)
        assert item.label == _t("en", key)
        assert item.checked(None) is True
        assert wintray._panel_menu_entry(controller, command)["checked"] is True
        controller.handle_panel_message({"action": command.action, "key": key})
        assert _load_preferences()[key] is False
        assert wintray._panel_menu_entry(controller, command)["checked"] is False
        assert item.checked(None) is False
        item.action(None, None)
        assert _load_preferences()[key] is True


def test_windows_shim_clicks_change_both_reset_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is required to run the Windows panel JavaScript")
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    menu_data = controller._panel_menu_data()
    group = next(item for item in menu_data if item.get("i18nKey") == "quota_notifications_menu")
    children = group["children"]
    assert isinstance(children, list)
    labels = [
        item["label"] for item in children if item.get("action") == "toggle_reset_notification"
    ]
    script = r"""
const vm = require('node:vm');
const [shim, items, labels] = process.argv.slice(1).map(JSON.parse);
const messages = [];
const listeners = {};
function element() {
  return {
    children: [], handlers: {},
    set textContent(value) { this.text = value; this.children = []; },
    get textContent() { return this.text; },
    appendChild(child) { this.children.push(child); },
    querySelector() { return this.children[0]; },
    setAttribute() {},
    addEventListener(event, handler) { this.handlers[event] = handler; },
  };
}
const body = element();
const document = {
  body, createElement: element,
  addEventListener(event, handler) { listeners[event] = handler; },
};
const window = {pywebview: {api: {postMessage(raw) {
  const message = JSON.parse(raw);
  if (message.action === 'open_menu') return items;
  messages.push(message);
}}}};
vm.runInNewContext(shim, {window, document});
listeners.click({
  target: {closest: () => ({})}, preventDefault() {}, stopImmediatePropagation() {},
});
setImmediate(() => {
  const menu = body.children[0].children[0];
  const group = items.find(item => item.i18nKey === 'quota_notifications_menu');
  const button = label => menu.children.find(
    row => row.children.some(child => child.textContent === label)
  );
  button(group.label + '  ›').handlers.click();
  for (const label of labels) button(label).handlers.click();
  console.log(JSON.stringify(messages));
});
"""
    shim = wintray.JS_SHIM.split("<script>", 1)[1].split("</script>", 1)[0]
    result = subprocess.run(
        [node, "-e", script, json.dumps(shim), json.dumps(menu_data), json.dumps(labels)],
        capture_output=True,
        text=True,
        check=True,
    )
    messages = json.loads(result.stdout)
    assert len(messages) == len(RESET_NOTIFICATION_KEYS)
    for message, key in zip(messages, RESET_NOTIFICATION_KEYS, strict=True):
        assert _load_preferences().get(key, True) is True
        controller.handle_panel_message(message)
        assert _load_preferences().get(key) is False
