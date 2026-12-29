# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest

from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from loaders.grok_quota_probe import GrokQuotaResult
from menubar import agy as menubar_agy
from menubar import app as menubar
from menubar import grok as menubar_grok
from panels.web_panel import UsageScriptBridge, _row_payload, _state_payload
from quota.burn_rate import BurnRateTracker
from usage_common import prefs
from usage_common.site_links import SPONSOR_URL


@pytest.mark.parametrize("reported_period", [None, "session"])
def test_state_payload_includes_agy_card_data(
    reported_period: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 1_767_225_600.0
    monkeypatch.setattr("panels.payload.time.time", lambda: now)
    quota = AgyQuotaResult(
        groups=[
            AgyQuotaGroup(
                name="GEMINI MODELS",
                models=["gemini"],
                five_hour=AgyQuotaWindow(
                    remaining_percent=75,
                    resets_in="1h",
                    resets_in_minutes=60,
                    resets_at="2026-01-01T01:00:30+00:00",
                    reported_period=reported_period,
                ),
                weekly=AgyQuotaWindow(
                    remaining_percent=50,
                    resets_in="1d",
                    resets_in_minutes=1440,
                ),
            )
        ],
        fetched_at="2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    projection = menubar_agy.project_quota(quota, "en", now=now)
    assert projection is not None
    state = menubar._empty_state("en")
    state.agy_session = projection.session
    state.agy_weekly = projection.weekly
    state.agy_group_name = projection.group_name
    state.agy_group_switchable = projection.group_switchable
    state.agy_stale = projection.stale
    state.hide_agy = False

    payload = _state_payload(state)

    assert payload["hideAgy"] is False
    assert payload["hideGrok"] is True
    assert payload["cardOrder"] == ["claude", "codex", "agy", "grok", "muse"]
    assert payload["projectsYesterday"] == []
    footer = cast(dict[str, object], payload["footer"])
    assert footer["totalsReady"] is False
    assert footer["serviceKnownCards"] == []
    assert footer["yesterday"] == {
        "tokensText": "0 tokens",
        "tokensCount": "0",
        "tokensUnit": "tokens",
        "costText": "$0.00",
    }
    assert payload["agy"] == {
        "session": {
            "percent": 25.0,
            "timePercent": None if reported_period is None else pytest.approx(79.8333333333),
            "percentText": "25% used",
            "percentTextCompact": "25%",
            "resetText": "Resets in 1h 0m",
            "resetTextCompact": "Resets in 1h 0m",
            "resetsAt": 1_767_229_230.0,
            "warning": False,
            "emptyText": None,
            "emptyAt": None,
            "available": True,
            "title": "Session",
            "titleNote": "",
            "titleNoteCompact": "",
            "titleNoteWarning": False,
            "resetNote": "",
            "resetNoteCompact": "",
        },
        "weekly": {
            "percent": 50.0,
            "timePercent": None,
            "percentText": "50% used",
            "percentTextCompact": "50%",
            "resetText": "Resets in 1d 0h",
            "resetTextCompact": "Resets in 1d 0h",
            "resetsAt": 1_767_312_000.0,
            "warning": False,
            "emptyText": None,
            "emptyAt": None,
            "available": True,
            "title": "Weekly",
            "titleNote": "",
            "titleNoteCompact": "",
            "titleNoteWarning": False,
            "resetNote": "",
            "resetNoteCompact": "",
        },
        "groupName": "GEMINI MODELS",
        "groupSwitchable": False,
        "availableGroups": ["gemini"],
        "weeklyOnly": False,
        "stale": None,
    }
    grok_payload = cast(dict[str, object], payload["grok"])
    grok_weekly = cast(dict[str, object], grok_payload["weekly"])
    assert grok_weekly["available"] is False


def test_state_payload_includes_available_grok_card_data() -> None:
    projection = menubar_grok.project_quota(
        GrokQuotaResult(
            used_percent=18.0,
            period_end="2026-09-01T15:50:08+00:00",
            fetched_at="2026-08-26T09:13:58+00:00",
            subscription_tier="SuperGrok Lite",
        ),
        "en",
        now=datetime(2026, 8, 26, 9, 13, 58, tzinfo=UTC).timestamp(),
    )
    assert projection is not None
    state = menubar._empty_state("en")
    state.grok_weekly = projection.weekly
    state.grok_stale = projection.stale
    state.hide_grok = False

    payload = _state_payload(state)

    grok_payload = cast(dict[str, object], payload["grok"])
    grok_weekly = cast(dict[str, object], grok_payload["weekly"])
    assert payload["hideGrok"] is False
    assert grok_weekly["available"] is True
    assert grok_weekly["percent"] == 18.0
    assert grok_weekly["timePercent"] is None
    assert grok_weekly.keys() == {
        "percent",
        "timePercent",
        "percentText",
        "percentTextCompact",
        "resetText",
        "resetTextCompact",
        "resetsAt",
        "warning",
        "emptyText",
        "emptyAt",
        "available",
        "title",
        "titleNote",
        "titleNoteCompact",
        "titleNoteWarning",
        "resetNote",
        "resetNoteCompact",
    }


def test_state_payload_names_the_cards_behind_service_alerts() -> None:
    state = menubar._empty_state("en")
    state.service_alerts = ("Codex: Major outage",)
    state.service_alert_cards = ("codex",)
    state.service_known_cards = ("claude", "codex")
    state.service_operational_cards = ("claude",)
    state.totals_ready = True

    footer = cast(dict[str, object], _state_payload(state)["footer"])

    assert footer["serviceAlerts"] == ["Codex: Major outage"]
    assert footer["serviceAlertCards"] == ["codex"]
    assert footer["serviceKnownCards"] == ["claude", "codex"]
    assert footer["serviceOperationalCards"] == ["claude"]
    assert footer["totalsReady"] is True


def test_row_payload_uses_full_reset_text_without_warning() -> None:
    state = menubar._empty_state("en")

    payload = _row_payload(state.claude_session)

    assert state.claude_session.reset_text_compact == ""
    assert payload["resetTextCompact"] == payload["resetText"]
    assert payload["emptyText"] is None
    assert payload["emptyAt"] is None


def test_row_payload_includes_expected_time_to_empty_with_warning() -> None:
    row = menubar._quota_row(
        "Session", 82.0, 4_000.0, 1_000.0, menubar.CLAUDE_COLOR, forecast_seconds=18 * 60
    )

    payload = _row_payload(row)

    assert payload["warning"] is True
    assert payload["emptyText"] == "18m"
    assert payload["emptyAt"] == 1800


@pytest.mark.parametrize(
    ("percent", "seconds_until_reset", "window_seconds", "expected"),
    [
        (82.0, 9_000, 5 * 3_600, 50.0),
        (82.0, 3 * 86_400, 7 * 86_400, 400 / 7),
        (0.0, 5 * 3_600, 5 * 3_600, 0.0),
        (82.0, None, 5 * 3_600, None),
        (82.0, -1, 5 * 3_600, None),
        (82.0, 0, 5 * 3_600, None),
        (82.0, 18_001, 5 * 3_600, None),
        (82.0, 9_000, None, None),
        (None, 9_000, 5 * 3_600, None),
    ],
)
def test_row_payload_time_percent(
    percent: float | None,
    seconds_until_reset: int | None,
    window_seconds: int | None,
    expected: float | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100_000.0
    monkeypatch.setattr("panels.payload.time.time", lambda: now)
    row = menubar._quota_row(
        "Quota",
        percent,
        None if seconds_until_reset is None else now + seconds_until_reset,
        now - 60,
        menubar.CLAUDE_COLOR,
        allow_unknown_reset=True,
        time_window_seconds=window_seconds,
    )

    payload = _row_payload(row)

    assert payload["timePercent"] == (None if expected is None else pytest.approx(expected))


def test_row_payload_rounds_empty_at_to_deduplicate_minor_forecast_drift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import state as menubar_state
    from panels.payload import _new_state_payload

    before = _row_payload(
        menubar_state._quota_row(
            "Weekly",
            80.0,
            300_000.0,
            1_000.0,
            menubar_state.CLAUDE_COLOR,
            forecast_seconds=20_000.0,
            window_seconds=7 * 86_400,
        )
    )
    after = _row_payload(
        menubar_state._quota_row(
            "Weekly",
            80.0,
            300_000.0,
            1_060.0,
            menubar_state.CLAUDE_COLOR,
            forecast_seconds=20_000.0,
            window_seconds=7 * 86_400,
        )
    )

    assert before["emptyAt"] == after["emptyAt"] == 77_400
    view = SimpleNamespace(_last_injected_payload=None)
    assert _new_state_payload(view, before) is not None
    assert _new_state_payload(view, after) is None

    monkeypatch.setattr("panels.payload.time.time", lambda: 1_000.0)
    fallback_row = menubar_state.QuotaRowState(
        title="Session",
        percent=82.0,
        percent_text="82% used",
        reset_text="warn",
        color=menubar_state.CLAUDE_COLOR,
        warning=True,
        empty_text="18m",
        empty_seconds=18 * 60,
    )
    assert _row_payload(fallback_row)["emptyAt"] == 1_800


def test_state_payload_includes_stale_grok_card_data() -> None:
    projection = menubar_grok.project_quota(
        GrokQuotaResult(
            used_percent=18.0,
            period_end="2026-09-01T15:50:08+00:00",
            fetched_at="2026-08-26T09:13:58+00:00",
            subscription_tier="SuperGrok Lite",
        ),
        "en",
        now=datetime(2026, 8, 26, 12, 13, 58, tzinfo=UTC).timestamp(),
    )
    assert projection is not None
    state = menubar._empty_state("en")
    state.grok_weekly = projection.weekly
    state.grok_stale = projection.stale
    state.hide_grok = False

    payload = _state_payload(state)

    grok_payload = cast(dict[str, object], payload["grok"])
    assert grok_payload["stale"] == {"ageText": "about 3 hours ago"}


def _script_message(body: str, *, main_frame: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        body=lambda: body, frameInfo=lambda: SimpleNamespace(isMainFrame=lambda: main_frame)
    )


def test_mac_bridge_opens_fixed_sponsor_url_from_classic(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr("panels.web_panel.webbrowser.open", opened.append)
    view = SimpleNamespace()
    delegate = SimpleNamespace(active_panel=SimpleNamespace(id="classic"))
    bridge = UsageScriptBridge.alloc().initWithDelegate_webView_(delegate, view)
    message = '{"action":"open_sponsor","url":"https://example.invalid"}'

    bridge.userContentController_didReceiveScriptMessage_(
        None, _script_message(message, main_frame=False)
    )
    assert not opened
    bridge.userContentController_didReceiveScriptMessage_(None, _script_message(message))
    assert opened == [SPONSOR_URL]


def test_bridge_saves_valid_card_order_and_ignores_invalid_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)
    bridge = UsageScriptBridge.alloc().init()

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_card_order","order":["agy","claude","codex"]}'),
    )

    assert prefs._load_preferences()["quota_card_order"] == [
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    ]

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_card_order","order":["agy","claude","claude"]}'),
    )

    assert prefs._load_preferences()["quota_card_order"] == [
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    ]


def test_bridge_saves_valid_panel_flavor_and_ignores_invalid_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)
    bridge = UsageScriptBridge.alloc().init()

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_panel_flavor","flavor":"macchiato"}'),
    )
    assert prefs._load_preferences()["panel_flavor"] == "macchiato"

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_panel_flavor","flavor":"latte "}'),
    )
    assert prefs._load_preferences()["panel_flavor"] == "macchiato"


def test_bridge_switches_agy_from_cached_quota(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    window = AgyQuotaWindow(remaining_percent=75, resets_in=None, resets_in_minutes=60)
    quota = AgyQuotaResult(
        groups=[
            AgyQuotaGroup("GEMINI MODELS", [], window, window),
            AgyQuotaGroup("CLAUDE AND GPT MODELS", [], window, window),
        ],
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    monkeypatch.setattr(menubar_agy, "load_quota", lambda: pytest.fail("switch probed quota"))
    state = menubar._empty_state("en")
    painted: list[object] = []
    delegate = SimpleNamespace(
        latest_state=state,
        burn_rate_trackers={"agy_session": BurnRateTracker(), "agy_weekly": BurnRateTracker()},
        popover_controller=SimpleNamespace(setState_=painted.append),
    )
    bridge = UsageScriptBridge.alloc().init()
    bridge.delegate = delegate

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_agy_quota_group","group":"claude_gpt"}'),
    )

    assert prefs._load_preferences()["agy_quota_group"] == "claude_gpt"
    assert state.agy_group_name == "CLAUDE AND GPT MODELS"
    assert painted == [state]
    agy_payload = cast(dict[str, object], _state_payload(state)["agy"])
    assert agy_payload["groupName"] == "CLAUDE AND GPT MODELS"
    assert agy_payload["groupSwitchable"] is True

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"set_agy_quota_group","group":"CLAUDE"}'),
    )
    assert prefs._load_preferences()["agy_quota_group"] == "claude_gpt"
    assert painted == [state]


def test_bridge_forwards_measured_content_height() -> None:
    calls: list[tuple[object, object]] = []
    web_view = object()
    delegate = SimpleNamespace(
        panelContentHeight_forView_=lambda height, view: calls.append((height, view))
    )
    bridge = UsageScriptBridge.alloc().init()
    bridge.delegate = delegate
    bridge.web_view = web_view

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"content_height","height":612.5}'),
    )

    assert calls == [(612.5, web_view)]


def test_bridge_forwards_window_drag() -> None:
    calls: list[object] = []
    web_view = object()
    delegate = SimpleNamespace(panelBeginWindowDrag_=lambda view: calls.append(view))
    bridge = UsageScriptBridge.alloc().init()
    bridge.delegate = delegate
    bridge.web_view = web_view

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"begin_window_drag"}'),
    )

    assert calls == [web_view]


def test_reset_row_payload_uses_display_value() -> None:
    row = menubar._quota_row("Weekly", 100.0, 999.0, 1000.0, menubar.CLAUDE_COLOR)
    payload = _row_payload(row)
    assert payload["percent"] == 0.0
    assert payload["percentText"] == "0% used"
    assert payload["resetText"] == payload["resetTextCompact"] == "Reset"
    assert payload["warning"] is False
    assert row.percent == 100.0


@pytest.mark.parametrize("include_gemini", [False, True])
def test_shared_payload_lists_available_agy_groups(
    monkeypatch: pytest.MonkeyPatch, include_gemini: bool
) -> None:
    names = ["CLAUDE AND GPT MODELS", "GEMINI 4 ARGON"]
    expected = ["claude_gpt", "argon"]
    if include_gemini:
        names.insert(0, "GEMINI MODELS")
        expected.insert(0, "gemini")
    quota = AgyQuotaResult(
        [AgyQuotaGroup(name, [], None, None) for name in reversed(names)],
        datetime.now(UTC).isoformat(),
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    agy = cast(dict[str, object], _state_payload(menubar._empty_state("en"))["agy"])
    assert agy["availableGroups"] == expected


def test_bridge_switch_updates_argon_weekly_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "preferences.json")
    window = AgyQuotaWindow(75, "60m", 60)
    quota = AgyQuotaResult(
        [
            AgyQuotaGroup("GEMINI MODELS", [], window, window),
            AgyQuotaGroup("GEMINI 4 ARGON", [], window, None),
        ],
        datetime.now(UTC).isoformat(),
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    state = menubar._empty_state("en")
    bridge = UsageScriptBridge.alloc().init()
    bridge.delegate = SimpleNamespace(
        latest_state=state,
        burn_rate_trackers={"agy_session": BurnRateTracker(), "agy_weekly": BurnRateTracker()},
        popover_controller=SimpleNamespace(setState_=lambda _state: None),
    )
    for group, expected in [("argon", True), ("gemini", False)]:
        message = json.dumps({"action": "set_agy_quota_group", "group": group})
        bridge.userContentController_didReceiveScriptMessage_(None, _script_message(message))
        assert state.agy_weekly_only is expected
        assert cast(dict[str, object], _state_payload(state)["agy"])["weeklyOnly"] is expected


@pytest.mark.parametrize(
    ("tokens", "count"),
    [
        (999, "999"),
        (567_641, "567,641"),
        (1_234_567_890, "1,234,567,890"),
    ],
)
def test_panel_tokens_keep_full_count_with_separate_unit(tokens: int, count: str) -> None:
    from panels.payload import _token_fields

    assert _token_fields(tokens, "en") == {
        "tokensText": f"{count} tokens",
        "tokensCount": count,
        "tokensUnit": "tokens",
    }


def test_bridge_hands_share_pal_card_to_the_share_module(monkeypatch: pytest.MonkeyPatch) -> None:
    import panels.web_panel as web_panel

    calls: list[dict[str, object]] = []
    monkeypatch.setattr(web_panel, "share_pal_card", lambda view, message: calls.append(message))
    bridge = UsageScriptBridge.alloc().init()

    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"share_pal_card","target":"copy","name":"zapi"}'),
    )

    assert calls == [{"action": "share_pal_card", "target": "copy", "name": "zapi"}]


@pytest.mark.parametrize("success", [True, False, None])
def test_bridge_tells_the_page_whether_saving_succeeded(
    monkeypatch: pytest.MonkeyPatch, success: bool | None
) -> None:
    import panels.web_panel as web_panel

    def share(_view: object, _message: object) -> bool:
        if success is None:
            raise FileNotFoundError("Downloads")
        return success

    monkeypatch.setattr(web_panel, "share_pal_card", share)
    scripts: list[str] = []
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, callback: scripts.append(script)
    )
    bridge = UsageScriptBridge.alloc().initWithDelegate_webView_(None, view)
    bridge.userContentController_didReceiveScriptMessage_(
        None,
        _script_message('{"action":"share_pal_card","target":"save","requestId":42}'),
    )
    assert len(scripts) == 1
    assert scripts[0].startswith("window.usageShareCardResult?.(")
    assert json.loads(scripts[0].split("(", 1)[1][:-1]) == {
        "requestId": 42,
        "success": success is True,
    }


def test_mac_bridge_ignores_subframes_in_panel_and_picker() -> None:
    events: list[str] = []
    delegate = SimpleNamespace(refreshNow_=lambda _sender: events.append("refresh"))
    bridge = UsageScriptBridge.alloc().initWithDelegate_webView_(delegate, None)
    bridge.userContentController_didReceiveScriptMessage_(
        None, _script_message("refresh", main_frame=False)
    )
    bridge.web_view = SimpleNamespace(handle_script_message=events.append)
    for raw in (
        '{"action":"content_height","height":540}',
        '{"action":"picker_apply","panel_id":"phoenix"}',
        '{"action":"picker_close"}',
    ):
        bridge.userContentController_didReceiveScriptMessage_(
            None, _script_message(raw, main_frame=False)
        )
    assert not events
    bridge.userContentController_didReceiveScriptMessage_(None, _script_message("picker"))
    assert events == ["picker"]


def test_mac_picker_switches_updates_language_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import language, panel_picker
    from panels.picker_state import SEEN_KEY, PickerState

    state = PickerState("classic")

    events: list[object] = []
    scripts: list[str] = []
    app = SimpleNamespace(
        picker_state=state,
        active_panel=SimpleNamespace(id="classic"),
        language="en",
        _panel_window_is_visible=lambda: True,
    )
    picker = panel_picker.PanelPicker(app)
    app.panel_picker = picker
    app.popover = SimpleNamespace(
        isVisible=lambda: True,
        removeChildWindow_=lambda window: events.append(("remove", window)),
        makeKeyAndOrderFront_=lambda _sender: events.append("focus panel"),
    )
    view = SimpleNamespace(
        _ready=True,
        teardown=lambda: events.append("teardown"),
        evaluateJavaScript_completionHandler_=lambda script, _callback: scripts.append(script),
    )
    picker.view = cast(panel_picker.PickerWebView, view)
    picker.window = SimpleNamespace(
        isKeyWindow=lambda: True,
        close=lambda: events.append("close"),
    )
    picker.click_monitor = None
    picker.attached = True
    monkeypatch.setattr(picker, "reposition", lambda: events.append(picker.height))

    def set_panel(panel_id: str) -> None:
        events.append(panel_id)
        app.active_panel.id = panel_id
        state.mark_seen(panel_id)
        panel_picker.update_picker(app)

    app._set_active_panel_id = set_panel

    def post(action: str, **data: object) -> None:
        picker.handle_message(json.dumps({"action": action, **data}), picker.view)

    post("content_height", height=540)
    post("content_height", height="unsafe")
    post("quit", panel_id="phoenix")
    post("picker_apply", panel_id="unknown")
    post("picker_apply", panel_id="christmas_eve")
    assert events == [540.0, "christmas_eve"]
    assert set(prefs._load_preferences()[SEEN_KEY]) == {"classic", "christmas_eve"}
    assert scripts[-1].startswith("window.usagePickerInit?.(")

    app._mark_switch_menu_action = Mock()
    monkeypatch.setattr(
        language, "apply_choice", lambda delegate, choice: setattr(delegate, "language", choice)
    )
    menubar.AppDelegate.selectLanguage_(
        cast(menubar.AppDelegate, app), SimpleNamespace(representedObject=lambda: "ja")
    )
    data = json.loads(scripts[-1].split("(", 1)[1][:-1])
    assert (data["current"], data["language"]) == ("christmas_eve", "ja")
    assert not next(panel["isNew"] for panel in data["panels"] if panel["id"] == "christmas_eve")

    post("picker_close")
    assert app.panel_picker is None
    assert events[-4:] == [("remove", picker.window), "teardown", "close", "focus panel"]
    post("picker_apply", panel_id="phoenix")
    assert app.active_panel.id == "christmas_eve"


def test_mac_picker_attaches_once_and_detaches_when_panel_hides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from AppKit import NSMakeRect, NSWindowAbove

    from menubar import panel_picker, popover
    from panels.picker_state import PickerState

    app = SimpleNamespace(
        panel_picker=None,
        active_panel=SimpleNamespace(id="classic"),
        picker_state=PickerState("classic"),
        popover_controller=Mock(),
        _panel_window_is_visible=Mock(side_effect=[False, True]),
        togglePopover_=Mock(),
        popover=Mock(),
    )
    app.popover.screen().visibleFrame.return_value = NSMakeRect(0, 0, 1000, 900)
    app.popover.frame.return_value = NSMakeRect(300, 400, 364, 400)
    view = Mock()
    window = Mock()
    view.frame.return_value = window.frame.return_value = NSMakeRect(0, 0, 172, 360)
    build = Mock(return_value=view)
    monkeypatch.setattr(panel_picker.PickerPanel, "build_view", build)
    window_type = Mock()
    window_type.alloc().initWithContentRect_.return_value = window
    monkeypatch.setattr(panel_picker, "PickerWindow", window_type)

    panel_picker.open_picker(app, "menu")
    app.popover.addChildWindow_ordered_.assert_not_called()
    app.panel_picker.handle_message('{"action":"content_height","height":500}', view)
    panel_picker.open_picker(app, "menu")
    app.togglePopover_.assert_called_once_with("menu")
    build.assert_called_once_with(app.panel_picker)
    app.popover.addChildWindow_ordered_.assert_called_once_with(window, NSWindowAbove)
    assert window.setFrame_display_.call_args.args == (NSMakeRect(120, 300, 172, 500), True)
    window.makeFirstResponder_.assert_called_once_with(view)
    assert window.makeKeyAndOrderFront_.call_count == 2

    def resize_main_panel(_size: object) -> None:
        app.popover.frame.return_value = NSMakeRect(300, 250, 364, 550)
        window.frame.return_value = NSMakeRect(120, 150, 172, 500)

    window.setFrame_display_.reset_mock()
    app.popover.setContentSizeKeepingTopLeft_.side_effect = resize_main_panel
    popover.resize_panel_window(app, object(), restored=False)
    window.setFrame_display_.assert_called_once_with(NSMakeRect(120, 300, 172, 500), True)

    popover.panel_window_hidden(app)
    assert app.panel_picker is None
    app.popover.removeChildWindow_.assert_called_once_with(window)
    app.popover.makeKeyAndOrderFront_.assert_not_called()
    view.teardown.assert_called_once_with()
    window.close.assert_called_once_with()


def test_mac_picker_closes_on_outside_click_without_taking_focus_back() -> None:
    from menubar import panel_picker

    app = SimpleNamespace(
        active_panel=SimpleNamespace(id="classic"),
        picker_state=Mock(),
        popover=Mock(),
        _set_active_panel_id=Mock(),
    )
    picker = app.panel_picker = panel_picker.PanelPicker(app)
    picker.view = Mock()
    picker.window = Mock()
    picker.window.isKeyWindow.return_value = False
    picker.click_monitor = None
    picker.attached = True
    picker.handle_message('{"action":"picker_close"}', picker.view)
    assert app.panel_picker is None
    picker.window.close.assert_called_once_with()
    app.popover.makeKeyAndOrderFront_.assert_not_called()


def test_mac_picker_does_not_attach_error_view(monkeypatch: pytest.MonkeyPatch) -> None:
    from menubar import panel_picker
    from panels.web_panel import ErrorPanelView

    app = SimpleNamespace(
        panel_picker=None,
        picker_state=Mock(),
        popover=Mock(),
        _panel_window_is_visible=lambda: True,
    )
    monkeypatch.setattr(
        panel_picker.PickerPanel,
        "build_view",
        Mock(return_value=Mock(spec=ErrorPanelView)),
    )
    panel_picker.open_picker(app, None)
    assert app.panel_picker is None
    app.popover.addChildWindow_ordered_.assert_not_called()
