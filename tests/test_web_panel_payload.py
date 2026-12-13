# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from loaders.grok_quota_probe import GrokQuotaResult
from menubar import agy as menubar_agy
from menubar import app as menubar
from menubar import grok as menubar_grok
from panels.web_panel import UsageScriptBridge, _row_payload, _state_payload
from quota.burn_rate import BurnRateTracker
from usage_common import prefs


def test_state_payload_includes_agy_card_data(monkeypatch: pytest.MonkeyPatch) -> None:
    quota = AgyQuotaResult(
        groups=[
            AgyQuotaGroup(
                name="GEMINI MODELS",
                models=["gemini"],
                five_hour=AgyQuotaWindow(
                    remaining_percent=75,
                    resets_in="1h",
                    resets_in_minutes=60,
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
    projection = menubar_agy.project_quota(quota, "en", now=1_767_225_600.0)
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
            "percentText": "25% used",
            "percentTextCompact": "25%",
            "resetText": "Resets in 1h 0m",
            "resetTextCompact": "Resets in 1h 0m",
            "resetsAt": 1_767_229_200.0,
            "warning": False,
            "emptyText": None,
            "emptyAt": None,
            "available": True,
            "title": "Session",
            "titleNote": "",
            "titleNoteCompact": "",
            "titleNoteWarning": False,
            "titleNoteStandalone": False,
            "resetNote": "",
            "resetNoteCompact": "",
            "resetNextText": "",
        },
        "weekly": {
            "percent": 50.0,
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
            "titleNoteStandalone": False,
            "resetNote": "",
            "resetNoteCompact": "",
            "resetNextText": "",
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
    assert grok_weekly.keys() == {
        "percent",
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
        "titleNoteStandalone",
        "resetNote",
        "resetNoteCompact",
        "resetNextText",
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


def test_mac_gallery_bridge_routes_messages_and_filters_preview_frames(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from panels import gallery, web_panel
    from panels.gallery_state import SEEN_KEY, GalleryState

    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "gallery-prefs.json")
    monkeypatch.setattr(gallery, "build_preview_html", lambda panel_id: f"<html>{panel_id}</html>")
    state = GalleryState("classic")
    scripts: list[str] = []
    events: list[object] = []
    view = SimpleNamespace(
        _gallery_state=state,
        sendGalleryInit=lambda: events.append("init"),
        evaluateJavaScript_completionHandler_=lambda script, _callback: scripts.append(script),
    )
    controller = SimpleNamespace(
        currentContentView=lambda: view,
        closeGallery=lambda: events.append("close"),
    )
    delegate = SimpleNamespace(
        popover_controller=controller,
        gallery_state=state,
        active_panel=SimpleNamespace(id="classic"),
        language="en",
        _set_active_panel_id=events.append,
        panelContentHeight_forView_=lambda height, _view: events.append(height),
    )
    bridge = UsageScriptBridge.alloc().initWithDelegate_webView_(delegate, view)

    def post(action: str, main: bool = True, **data: object) -> None:
        message = json.dumps({"action": action, **data})
        bridge.userContentController_didReceiveScriptMessage_(
            None, _script_message(message, main_frame=main)
        )

    post("content_height", height=760)
    post("content_height", False, height=540)
    post("content_height", False, height="unsafe")
    post("gallery_apply", False, panel_id="phoenix")
    post("gallery_close", False)
    assert events == [760]
    assert len(scripts) == 1
    assert scripts[0].startswith('window.postMessage({usagePanelHeight: 540.0}, "*")')

    post("gallery_preview", panel_id="phoenix")
    assert scripts[1] == 'window.usageGalleryPreview("phoenix", "<html>phoenix</html>")'
    post("gallery_apply", panel_id="unknown")
    post("gallery_apply", panel_id="christmas_eve")
    post("gallery_close")
    assert events == [760, "init", "christmas_eve", "close"]
    assert set(prefs._load_preferences()[SEEN_KEY]) == {"classic", "phoenix", "christmas_eve"}

    view._ready = True
    view.delegate_ref = delegate
    gallery_view = cast(web_panel.WebPanelView, view)
    web_panel.WebPanelView.sendGalleryInit(gallery_view)
    assert scripts[-1].startswith("window.usageGalleryInit?.(")

    view._last_injected_payload = None
    web_panel.WebPanelView.injectState_(gallery_view, {"language": "en"})
    assert scripts[-1] == 'window.usageApplyState({"language":"en"})'
