# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import logging
import os
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

import panels
import quota.agy_window_keeper as agy_window_keeper
import quota.notifications as notifications
import quota.window_keeper as window_keeper
from installer import session_hooks, statusline_settings
from loaders import agy_loader, codex_loader, grok_loader, history_loader
from loaders.claude_usage import PollOutcome, PollState, UsageSnapshot
from menubar import actions as menubar_actions
from menubar import agy as menubar_agy
from menubar import app as menubar
from menubar import chrome as menubar_chrome
from menubar import grok as menubar_grok
from menubar import language as menubar_language
from menubar import menu as menubar_menu
from menubar import muse as menubar_muse
from menubar import popover as menubar_popover
from menubar import prefs as menubar_prefs
from menubar import refresh as menubar_refresh
from menubar import state as menubar_state
from menubar import title as menubar_title
from menubar import update as menubar_update
from panels import panel_window_state
from quota.burn_rate import BurnRateTracker
from updates.checker import ReleaseInfo
from updates.gate import AutoCheckSchedule
from usage_common import prefs
from usage_common.i18n import _t
from usage_common.service_status import ServiceStatus
from usage_common.usage_lang import save_lang, saved_lang


@pytest.fixture(autouse=True)
def _use_estimated_panel_height(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        panel_window_state,
        "load_panel_content_height",
        lambda panel_id, defaults=None: None,
    )


@pytest.fixture(autouse=True)
def _ignore_the_real_screen(monkeypatch: pytest.MonkeyPatch) -> None:
    # Drawing a menu row creates the shared NSApplication, and panels then shrink to fit
    # the screen running the tests.
    monkeypatch.setattr(menubar_popover, "NSApp", lambda: None)


class _FakeMenu:
    last: _FakeMenu | None = None
    instances: list[_FakeMenu] = []

    def __init__(self) -> None:
        self.items: list[_FakeMenuItem] = []
        _FakeMenu.last = self
        _FakeMenu.instances.append(self)

    @classmethod
    def alloc(cls) -> _FakeMenu:
        return cls()

    def initWithTitle_(self, title: str) -> _FakeMenu:
        self.title = title
        return self

    def setAutoenablesItems_(self, enabled: bool) -> None:
        self.autoenables = enabled

    def addItem_(self, item: _FakeMenuItem) -> None:
        self.items.append(item)

    def popUpMenuPositioningItem_atLocation_inView_(
        self,
        item: object,
        location: object,
        view: object,
    ) -> None:
        return None


class _FakeMenuItem:
    def __init__(self) -> None:
        self.title = ""
        self.state = 0
        self.target: object | None = None
        self.represented: object | None = None
        self.enabled = True
        self.indentation = 0
        self.action = ""
        self.submenu: object | None = None
        self.tooltip: str | None = None

    @classmethod
    def alloc(cls) -> _FakeMenuItem:
        return cls()

    @classmethod
    def separatorItem(cls) -> _FakeMenuItem:
        item = cls()
        item.title = "---"
        return item

    def initWithTitle_action_keyEquivalent_(
        self,
        title: str,
        action: str,
        key: str,
    ) -> _FakeMenuItem:
        self.title = title
        self.action = action
        self.key = key
        return self

    def setTitle_(self, title: str) -> None:
        self.title = title

    def setTarget_(self, target: object) -> None:
        self.target = target

    def setRepresentedObject_(self, value: object) -> None:
        self.represented = value

    def representedObject(self) -> object:
        return self.represented

    def setState_(self, state: int) -> None:
        self.state = state

    def setEnabled_(self, enabled: bool) -> None:
        self.enabled = enabled

    def setIndentationLevel_(self, level: int) -> None:
        self.indentation = level

    def setSubmenu_(self, submenu: object) -> None:
        self.submenu = submenu

    def setToolTip_(self, tooltip: str) -> None:
        self.tooltip = tooltip


def _codex_rows(
    delegate: menubar.AppDelegate,
) -> tuple[
    tuple[menubar_state.QuotaRowState, menubar_state.QuotaRowState],
    float | None,
    str,
    menubar_state.CodexStaleState | None,
    menubar_state.CodexCreditsState | None,
]:
    return menubar_state.codex_rows(
        mock=delegate.mock,
        language=delegate.language,
        burn_rate_trackers=delegate.burn_rate_trackers,
    )


def _build_popover_state(
    delegate: menubar.AppDelegate,
    outcome: PollOutcome,
    codex_rows: tuple[menubar_state.QuotaRowState, menubar_state.QuotaRowState],
    service_statuses: tuple[ServiceStatus, ...] = (),
    *,
    history_error: menubar_state.HistoryLoadErrorState | None = None,
) -> menubar_state.PopoverState:
    hide_claude = menubar._hide_claude_enabled()
    return menubar_state.build_popover_state(
        outcome=outcome,
        codex_rows=codex_rows,
        agy_rows=(
            menubar._missing_row("Session", menubar_state.AGY_COLOR),
            menubar._missing_row("Weekly", menubar_state.AGY_COLOR),
        ),
        agy_group_name="",
        grok_row=menubar._missing_row("Weekly", menubar_state.GROK_COLOR),
        projects=[],
        projects_yesterday=[],
        projects_7d=[],
        projects_30d=[],
        projects_all=[],
        language=delegate.language,
        group=delegate.tracker.group(),
        burn_rate_trackers=delegate.burn_rate_trackers,
        today_total=menubar._today_total(delegate.mock),
        yesterday_total=menubar_state._yesterday_total(delegate.mock),
        show_install_button=(
            not hide_claude
            and outcome.state == PollState.TOKEN_ERROR
            and delegate._statusline_setup_available()
        ),
        hide_claude=hide_claude,
        hide_codex=menubar._hide_codex_enabled(),
        hide_agy=True,
        hide_grok=True,
        codex_stale=None,
        agy_stale=None,
        grok_stale=None,
        history_error=history_error,
        service_statuses=service_statuses,
    )


@pytest.fixture
def _cached_state_delegate() -> menubar.AppDelegate:
    delegate: menubar.AppDelegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    return delegate


def _reset_state_delegate(delegate: menubar.AppDelegate) -> menubar.AppDelegate:
    delegate.language = menubar._detect_language()
    delegate.latest_state = menubar._empty_state(delegate.language)
    delegate.codex_5h_pct = None
    delegate.codex_model = "unknown"
    delegate.burn_rate_trackers = {
        "claude_session": BurnRateTracker(),
        "claude_weekly": BurnRateTracker(),
        "codex_session": BurnRateTracker(),
        "codex_weekly": BurnRateTracker(),
    }
    return delegate


@pytest.fixture
def state_delegate(_cached_state_delegate: menubar.AppDelegate) -> menubar.AppDelegate:
    return _reset_state_delegate(_cached_state_delegate)


def test_format_human_time_zero_and_negative() -> None:
    assert menubar.format_human_time(0) == "0m"
    assert menubar.format_human_time(-1) == "0m"


def test_format_human_time_sub_minute() -> None:
    assert menubar.format_human_time(30) == "0m"


def test_format_human_time_minutes_hours_and_days() -> None:
    assert menubar.format_human_time(90) == "1m"
    assert menubar.format_human_time(3700) == "1h 1m"
    assert menubar.format_human_time(90000) == "1d 1h"


def test_format_percent() -> None:
    assert menubar._format_percent(50.0) == "50"
    assert menubar._format_percent(50.5) == "50"
    assert menubar._format_percent(99.7) == "99"
    assert menubar._format_percent(0.0) == "0"


def test_apply_panel_scale_caches_only_after_successful_javascript(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, Any]] = []
    panel = SimpleNamespace(id="classic")
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, completion: calls.append(
            (script, completion)
        )
    )
    controller = menubar_popover.PopoverViewController.alloc().init()
    controller.latest_state = object()
    controller.panel = panel
    controller.panel_scales = {}
    controller.content_view = view

    monkeypatch.setattr(menubar_popover, "panel_scale", lambda state, active_panel: 0.7785)
    monkeypatch.setattr(
        panel_window_state,
        "resolve_panel_size",
        lambda state, active_panel: (320.0, 1000.0),
    )
    menubar_popover.PopoverViewController.applyPanelScale(controller)
    calls[-1][1](False, None)

    assert controller.panel_scales == {}

    menubar_popover.PopoverViewController.applyPanelScale(controller)
    calls[-1][1](True, None)

    assert controller.panel_scales == {"classic": (0.7785, 1000.0)}
    assert "usageApplyPanelZoom(0.7785, 1000.0)" in calls[-1][0]


def test_bar_color_thresholds() -> None:
    brand = (0.1, 0.2, 0.3)

    assert menubar._bar_color(80, brand) == menubar.DANGER_COLOR
    assert menubar._bar_color(60, brand) == menubar.WARN_COLOR
    assert menubar._bar_color(49, brand) == brand


def test_quota_row_returns_missing_when_percent_is_none() -> None:
    row = menubar._quota_row("Session", None, 1_100.0, 1_000.0, menubar.CODEX_COLOR)

    assert row.available is False
    assert row.percent is None
    assert row.percent_text == "--"


def test_quota_row_returns_missing_when_reset_is_none() -> None:
    row = menubar._quota_row("Session", 50.0, None, 1_000.0, menubar.CODEX_COLOR)

    assert row.available is False
    assert row.percent is None
    assert row.percent_text == "--"


def test_quota_row_formats_available_row() -> None:
    row = menubar._quota_row(
        "Session", 50.5, 1_090.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )

    assert row.available is True
    assert row.percent == 50.5
    assert row.percent_text == "50% 已用"
    assert row.reset_text.startswith("重置 ")
    assert row.warning is False
    assert row.color == menubar.WARN_COLOR


def test_quota_row_clamps_percent_to_range() -> None:
    high = menubar._quota_row(
        "Session", 150.0, 1_090.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )
    low = menubar._quota_row(
        "Session", -10.0, 1_090.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )

    assert high.percent == 100.0
    assert high.percent_text == "100% 已用"
    assert low.percent == 0.0
    assert low.percent_text == "0% 已用"


def test_quota_row_shows_imminent_reset_with_30_seconds_remaining() -> None:
    row = menubar._quota_row(
        "Session", 50.0, 1_030.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )

    assert row.reset_text == "即將重置"
    assert row.warning is False


def test_quota_row_shows_done_reset_at_zero_seconds() -> None:
    row = menubar._quota_row(
        "Session", 50.0, 1_000.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )

    assert row.reset_text == "已重置"
    assert row.display_percent == 0.0
    assert row.warning is False


def test_quota_row_shows_done_reset_after_reset_time() -> None:
    row = menubar._quota_row("Session", 50.0, 970.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW")

    assert row.reset_text == "已重置"
    assert row.display_percent == 0.0
    assert row.warning is False


def test_quota_row_keeps_reset_text_at_exactly_60_seconds() -> None:
    row = menubar._quota_row(
        "Session", 50.0, 1_060.0, 1_000.0, menubar.CODEX_COLOR, language="zh-TW"
    )

    assert row.reset_text == "重置 1分鐘"
    assert row.warning is False


def test_quota_row_imminent_reset_suppresses_burn_warning() -> None:
    row = menubar._quota_row(
        "Session",
        82.0,
        1_030.0,
        1_000.0,
        menubar.CODEX_COLOR,
        language="zh-TW",
        forecast_seconds=18.0,
    )

    assert row.reset_text == "即將重置"
    assert row.warning is False


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("zh-CN", "即将重置"),
        ("en", "Reset imminent"),
        ("ja", "まもなくリセット"),
        ("ko", "곧 초기화"),
    ],
)
def test_quota_row_imminent_reset_translations(language: str, expected: str) -> None:
    row = menubar._quota_row(
        "Session", 50.0, 1_030.0, 1_000.0, menubar.CODEX_COLOR, language=language
    )

    assert row.reset_text == expected


def test_missing_row() -> None:
    row = menubar._missing_row("Weekly", menubar.CLAUDE_COLOR, language="zh-TW")

    assert row.available is False
    assert row.percent is None
    assert row.percent_text == "--"
    assert row.reset_text == "重置 --"
    assert row.warning is False


def test_quota_row_uses_burn_warning_when_forecast_exceeds_risk_threshold() -> None:
    row = menubar._quota_row(
        "Session",
        82.0,
        1_000.0 + (51 * 60),
        1_000.0,
        menubar.CODEX_COLOR,
        language="zh-TW",
        forecast_seconds=18 * 60,
    )

    assert row.warning is True
    assert row.reset_text == "⚠ 照目前速度 18分鐘後用完 · 重置 51分鐘"
    assert row.reset_text_compact == "⚠ 18分鐘後用完"
    assert row.empty_text == "18分鐘"
    assert row.empty_seconds == 18 * 60
    assert row.empty_at == 1800


def test_quota_row_keeps_reset_text_when_forecast_is_not_before_reset() -> None:
    row = menubar._quota_row(
        "Session",
        82.0,
        1_000.0 + (18 * 60),
        1_000.0,
        menubar.CODEX_COLOR,
        language="zh-TW",
        forecast_seconds=51 * 60,
    )

    assert row.warning is False
    assert row.reset_text == "重置 18分鐘"
    assert row.reset_text_compact == ""
    assert row.empty_text is None
    assert row.empty_seconds is None


def test_quota_row_keeps_reset_text_when_forecast_exceeds_warning_max() -> None:
    row = menubar._quota_row(
        "Weekly",
        82.0,
        1_000.0 + (4 * 86400),
        1_000.0,
        menubar.CODEX_COLOR,
        language="zh-TW",
        forecast_seconds=25 * 3600,
        warning_max_seconds=24 * 3600,
    )

    assert row.warning is False
    assert row.reset_text == "重置 4天 0小時"


def test_weekly_quota_row_keeps_reset_text_when_whole_window_blocks_warning() -> None:
    row = menubar._quota_row(
        "Weekly",
        53.7,
        1_000.0 + (73 * 3600),
        1_000.0,
        menubar.CLAUDE_COLOR,
        language="zh-TW",
        forecast_seconds=47_040,
        warning_max_seconds=24 * 3600,
        window_seconds=7 * 86400,
    )

    assert row.warning is False
    assert row.reset_text == "重置 3天 1小時"


def test_weekly_quota_row_keeps_reset_text_when_warning_max_blocks_warning() -> None:
    row = menubar._quota_row(
        "Weekly",
        80.0,
        1_000.0 + (73 * 3600),
        1_000.0,
        menubar.CLAUDE_COLOR,
        language="zh-TW",
        forecast_seconds=25 * 3600,
        warning_max_seconds=24 * 3600,
        window_seconds=7 * 86400,
    )

    assert row.warning is False
    assert row.reset_text == "重置 3天 1小時"


def test_weekly_quota_row_warns_when_both_speeds_predict_exhaustion() -> None:
    row = menubar._quota_row(
        "Weekly",
        80.0,
        1_000.0 + (73 * 3600),
        1_000.0,
        menubar.CLAUDE_COLOR,
        language="zh-TW",
        forecast_seconds=10 * 3600,
        warning_max_seconds=24 * 3600,
        window_seconds=7 * 86400,
    )

    assert row.warning is True
    assert "照目前速度 23小時 45分鐘後用完" in row.reset_text
    assert row.empty_text == "23小時 45分鐘"
    assert row.empty_seconds == 23 * 3_600 + 45 * 60


def test_weekly_quota_row_omits_pace_for_invalid_time_or_small_delta() -> None:
    invalid_time = menubar._quota_row(
        "Weekly",
        50.0,
        1_000.0 + (8 * 86400),
        1_000.0,
        menubar.CLAUDE_COLOR,
        language="zh-TW",
        forecast_seconds=30 * 60,
        window_seconds=7 * 86400,
    )
    on_track = menubar._quota_row(
        "Weekly",
        43.0,
        1_000.0 + (4 * 86400),
        1_000.0,
        menubar.CLAUDE_COLOR,
        language="zh-TW",
        window_seconds=7 * 86400,
    )

    assert invalid_time.warning is True
    assert invalid_time.reset_text.startswith("⚠ 照目前速度")
    assert on_track.reset_text == "重置 4天 0小時"


def test_quota_row_keeps_reset_text_when_percent_is_below_warning_floor() -> None:
    row = menubar._quota_row(
        "Session",
        30.0,
        1_000.0 + (51 * 60),
        1_000.0,
        menubar.CODEX_COLOR,
        language="zh-TW",
        forecast_seconds=18 * 60,
    )

    assert row.warning is False
    assert row.reset_text == "重置 51分鐘"


def test_today_total_mock() -> None:
    assert menubar._today_total(mock=True) == menubar_state.PeriodTotal(
        tokens=50_193_442, cost=45.20
    )


def test_today_total_returns_zero_fallback_when_loaders_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        menubar_state,
        "load_entries",
        lambda *, hours_back=24: (_ for _ in ()).throw(OSError),
    )

    assert menubar._today_total(mock=False) == menubar_state.PeriodTotal()


def test_today_total_does_not_reload_codex_when_entries_are_provided(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = history_loader.UsageEntry(
        timestamp=datetime.now(tz=UTC),
        session_id="codex",
        message_id="m1",
        request_id="r1",
        model="gpt",
        input_tokens=100,
        output_tokens=50,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="usage",
    )
    monkeypatch.setattr(
        "menubar.app.codex_loader.load_entries",
        lambda *, hours_back=24: pytest.fail("Codex should already be included"),
    )

    assert menubar._today_total(mock=False, entries=[entry]) == menubar_state.PeriodTotal(
        tokens=150, cost=0.01
    )


def test_yesterday_total_uses_provided_entries() -> None:
    entry = history_loader.UsageEntry(
        timestamp=datetime.now(tz=UTC) - timedelta(days=1),
        session_id="codex",
        message_id="m1",
        request_id="r1",
        model="gpt",
        input_tokens=100,
        output_tokens=50,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="usage",
    )

    assert menubar_state._yesterday_total(False, entries=[entry]) == menubar_state.PeriodTotal(
        tokens=150, cost=0.01
    )


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="requires POSIX timezone control")
def test_yesterday_total_uses_dst_specific_day_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> FixedDateTime:
            value = cls(2026, 3, 9, 12)
            return value if tz is None else value.astimezone(tz)  # type: ignore[arg-type]

    def entry(timestamp: datetime) -> history_loader.UsageEntry:
        return history_loader.UsageEntry(
            timestamp=timestamp,
            session_id="session",
            message_id=timestamp.isoformat(),
            request_id="request",
            model="claude-sonnet",
            input_tokens=10,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.01,
            project="usage",
        )

    previous_tz = os.environ.get("TZ")
    try:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", "America/New_York")
            getattr(time, "tzset", lambda: None)()
            patch.setattr(menubar_state, "datetime", FixedDateTime)
            entries = [
                entry(datetime(2026, 3, 8, 4, 59, tzinfo=UTC)),
                entry(datetime(2026, 3, 8, 5, 0, tzinfo=UTC)),
                entry(datetime(2026, 3, 9, 4, 0, tzinfo=UTC)),
            ]

            assert menubar_state._yesterday_total(False, entries=entries) == (
                menubar_state.PeriodTotal(tokens=10, cost=0.01)
            )
    finally:
        if previous_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous_tz
        getattr(time, "tzset", lambda: None)()


def test_empty_state() -> None:
    state = menubar._empty_state()
    rows = (
        state.claude_session,
        state.claude_weekly,
        state.codex_session,
        state.codex_weekly,
    )

    assert all(row.available is False for row in rows)
    assert state.projects == []
    assert state.projects_yesterday == []
    assert state.projects_7d == []
    assert state.projects_30d == []
    assert state.projects_all == []
    assert state.show_install_button is False
    assert state.yesterday_total == menubar_state.PeriodTotal()
    assert state.totals_ready is False
    assert state.service_known_cards == ()


def test_language_override_disables_macos_language_menu(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    monkeypatch.setenv("USAGE_LANG", "en")
    monkeypatch.setattr(menubar_menu, "NSMenu", _FakeMenu)
    monkeypatch.setattr(menubar_menu, "NSMenuItem", _FakeMenuItem)
    save_lang("ko")
    app = SimpleNamespace(
        language="en",
        latest_state=SimpleNamespace(language="en"),
        _inject_web_language=lambda _language: None,
        _refresh=lambda **_kwargs: None,
    )

    item = menubar_menu.build_language_menu(app)
    assert item.enabled is False
    assert item.submenu is None

    menubar_language.apply_choice(app, "ja")
    assert saved_lang() == "ko"


def test_macos_language_choice_refreshes_terse_sidecar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.delenv("TT_LANG", raising=False)
    calls: list[str] = []
    monkeypatch.setattr(session_hooks, "refresh_terse_sidecar", lambda: calls.append("refresh"))
    app = SimpleNamespace(
        language="en",
        latest_state=SimpleNamespace(language="en"),
        _inject_web_language=lambda _language: None,
        _refresh=lambda **_kwargs: None,
    )

    menubar_language.apply_choice(app, "ja")

    assert calls == ["refresh"]


@pytest.mark.parametrize("quota_enabled", [True, False])
def test_switch_panel_menu_contains_update_items(
    monkeypatch: pytest.MonkeyPatch, quota_enabled: bool
) -> None:
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.delenv("TT_LANG", raising=False)
    # The delegate reads the active panel from NSUserDefaults; keep the test off the real one.
    monkeypatch.setattr(menubar, "load_active_panel_id", lambda: "classic")
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.language = "en"

    monkeypatch.setattr(menubar_menu, "NSMenu", _FakeMenu)
    monkeypatch.setattr(menubar_menu, "NSMenuItem", _FakeMenuItem)
    monkeypatch.setattr("menubar.menu.login_item.is_enabled", lambda: False)
    monkeypatch.setattr(
        menubar_prefs,
        "_load_preferences",
        lambda: {"hide_codex_section": True},
    )

    monkeypatch.setattr(session_hooks, "is_quota_aware_enabled", lambda: quota_enabled)
    _FakeMenu.instances = []
    menubar.AppDelegate.switchPanel_(delegate, object())

    (
        main_menu,
        hide_submenu,
        language_submenu,
        notification_submenu,
        claude_submenu,
    ) = _FakeMenu.instances
    main_titles = [item.title for item in main_menu.items]

    # The auto-update row is gone — update checks just stay on by default.
    assert "Automatically Check for Updates" not in main_titles
    assert "Usage Alert Notifications" in main_titles
    assert "AI Update Daily" not in main_titles
    blog_item = main_menu.items[0]
    assert blog_item.title == "Blog"
    assert blog_item.action == "openBlog:"

    (picker_item,) = [item for item in main_menu.items if item.title.startswith("Switch Panel")]
    assert picker_item.title == "Switch Panel…  6 new"
    assert picker_item.action == "openPanelPicker:"
    assert picker_item.submenu is None

    # Provider hide toggles are collapsed into one "Hide Sections" submenu, with
    # the checkmark reflecting the stored preference.
    assert "Hide Sections" in main_titles
    assert "Soccer Teams to Follow" not in main_titles
    assert [item.title for item in language_submenu.items][:1] == ["Follow System"]
    assert "---" in [item.title for item in language_submenu.items]
    assert [item.title for item in language_submenu.items][-1] == "한국어"
    assert [item.title for item in hide_submenu.items] == [
        "Claude Code",
        "Codex",
        "Antigravity",
        "Grok",
        "Muse",
    ]
    hide_parent = next(item for item in main_menu.items if item.submenu is hide_submenu)
    assert hide_parent.title == "Hide Sections"
    claude_item, codex_item, agy_item, grok_item, muse_item = hide_submenu.items
    assert claude_item.action == "toggleHideClaude:"
    assert claude_item.state == 0
    assert codex_item.action == "toggleHideCodex:"
    assert codex_item.state == 1
    assert agy_item.action == "toggleHideAgy:"
    assert agy_item.state == 0
    assert grok_item.action == "toggleHideGrok:"
    assert grok_item.state == 0
    assert muse_item.action == "toggleHideMuse:"
    assert muse_item.state == 0

    settings = main_menu.items[main_titles.index(_t("en", "launch_at_login")) :]
    assert [item.title for item in settings] == [
        _t("en", "launch_at_login"),
        _t("en", "quota_notifications_menu"),
        _t("en", "window_keeper_menu"),
        "---",
        _t("en", "project_butler"),
        _t("en", "terse_mode_menu"),
        "---",
        "Claude Code",
        "---",
        _t("en", "report_issue"),
        _t("en", "analyze_usage"),
        "---",
        _t("en", "quit_usage"),
    ]
    assert settings[1].submenu is notification_submenu
    assert settings[1].state == 1
    assert settings[7].submenu is claude_submenu
    assert settings[9].action == "reportIssue:"
    assert [item.title for item in claude_submenu.items] == [
        "Sync quota via status line",
        "Side pane",
        "Beginner Mode",
        "Quota-Aware Mode",
    ]
    statusline, pane, beginner, quota = claude_submenu.items
    assert statusline.action == "toggleStatusline:"
    assert statusline.tooltip == _t("en", "statusline_sync_tooltip")
    assert pane.title == _t("en", "claude_pane_section_menu")
    assert pane.action == "toggleClaudePane:"
    assert pane.tooltip == _t("en", "claude_pane_tooltip")

    # Resume Last Session keeps its action and tooltip.
    butler = next(item for item in main_menu.items if item.action == "toggleSessionResume:")
    assert butler.title == "Resume Last Session"
    assert butler.indentation == 0
    assert butler.tooltip
    terse = next(item for item in main_menu.items if item.action == "toggleTerseMode:")
    assert terse.title == "Clear Replies"
    assert terse.tooltip
    assert beginner.action == "toggleClaudeBeginner:"
    assert beginner.tooltip == _t("en", "claude_beginner_tooltip")
    assert beginner.state == 0
    assert beginner.target is delegate._beginner_menu_target
    assert quota.action == "toggleQuotaAware:"
    assert quota.state == int(quota_enabled)
    assert quota.tooltip == _t("en", "quota_aware_tooltip")
    assert quota.target is delegate._quota_aware_menu_target
    assert pane.target is delegate
    assert "Show in report" not in main_titles


def test_world_cup_menu_selects_and_refreshes_current_view(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import football

    scripts: list[str] = []
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, handler: scripts.append(script)
    )
    app = SimpleNamespace(
        language="en",
        mock=True,
        active_panel=SimpleNamespace(id="world_cup"),
        picker_state=SimpleNamespace(menu_title=lambda _: "Switch Panel"),
        popover=object(),
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        _panel_window_is_visible=lambda: True,
        _resync_popover_after_menu=lambda: None,
    )
    monkeypatch.setattr(football._requests, "teams", lambda _: [("arsenal", "Arsenal")])
    monkeypatch.setattr(football, "keep_menu_open", lambda item: None)
    entry, target = menubar_menu.build_score_menu(cast(Any, app), "world_cup")
    assert entry.title() == "Soccer Teams to Follow"
    assert [item.representedObject() for item in entry.submenu().itemArray()] == ["arsenal"]

    guards: list[Callable[[], bool]] = []
    monkeypatch.setattr(
        football._requests, "request", lambda dispatch, current, reply: guards.append(current)
    )
    football.handle_action(app, view, {"action": "football_scores"})
    assert guards[-1]()
    app._football_panel_generation = object()
    assert not guards[-1]()
    football.handle_action(app, view, {"action": "football_scores"})
    assert guards[-1]()
    app._football_terminating = True
    assert not guards[-1]()

    monkeypatch.setattr(menubar_menu, "NSMenu", _FakeMenu)
    monkeypatch.setattr(menubar_menu, "NSMenuItem", _FakeMenuItem)
    monkeypatch.setattr("menubar.menu.login_item.is_enabled", lambda: False)
    monkeypatch.setattr(menubar_menu, "build_score_menu", lambda *_: (entry, target))
    _FakeMenu.instances = []
    menubar_menu.build_switch_menu(cast(Any, app), object())
    items = cast(list[Any], _FakeMenu.instances[0].items)
    assert items[items.index(entry) - 1].title == "Hide Sections"
    report, separator, quit_item = items[-3:]
    assert (report.title, report.action, report.target) == ("Report", "analyzePanel:", app)
    assert separator.title == "---"
    assert (quit_item.title, quit_item.action, quit_item.target) == ("Quit usage", "quitApp:", app)


@pytest.mark.parametrize(
    ("value", "error", "expected"), [("7d", None, "7d"), (None, "error", "30d")]
)
def test_macos_settings_report_runs_analysis_with_the_panel_range(
    value: str | None, error: str | None, expected: str
) -> None:
    received: list[str] = []

    def evaluate(script: str, completion: Callable[[str | None, str | None], None]) -> None:
        assert "projectRange" in script
        completion(value, error)

    view = SimpleNamespace(evaluateJavaScript_completionHandler_=evaluate)
    app = SimpleNamespace(
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        analyzeUsage_=received.append,
    )
    menubar_menu.analyze_panel(app)
    assert received == [expected]


@pytest.mark.parametrize(
    ("language", "pane", "beginner", "original_pane"),
    [
        ("zh-TW", "側邊面板", "新手模式", "Claude Code 側邊面板"),
        ("zh-CN", "侧边面板", "新手模式", "Claude Code 侧边面板"),
        ("en", "Side pane", "Beginner Mode", "Claude Code side pane"),
        ("ja", "サイドペイン", "初心者モード", "Claude Code サイドパネル"),
        ("ko", "사이드 패널", "초보자 모드", "Claude Code 사이드 패널"),
    ],
)
def test_claude_code_section_translations(
    language: str, pane: str, beginner: str, original_pane: str
) -> None:
    assert _t(language, "claude_code_section") == "Claude Code"
    assert _t(language, "claude_pane_section_menu") == pane
    assert _t(language, "claude_beginner_menu") == beginner
    assert _t(language, "claude_pane_menu") == original_pane


def test_switch_panel_cancel_keeps_the_panel_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeController:
        def __init__(self) -> None:
            self.states: list[object] = []

        def setState_(self, state: object) -> None:
            self.states.append(state)

    class FakeButton:
        def bounds(self) -> str:
            return "button-bounds"

    class FakeStatusItem:
        def __init__(self) -> None:
            self._button = FakeButton()

        def button(self) -> FakeButton:
            return self._button

    class FakePopover:
        def __init__(self) -> None:
            self.closed = 0
            self.sizes: list[object] = []
            self.shown = 0

        def isVisible(self) -> bool:
            return True

        def close(self) -> None:
            self.closed += 1

        def setContentSizeKeepingTopLeft_(self, size: object) -> None:
            self.sizes.append(size)

        def makeKeyAndOrderFront_(self, sender: object) -> None:
            self.shown += 1

    class FakePanel:
        id = "classic"
        claude_card_height = 0.0
        codex_card_height = 0.0

        def preferred_size(self) -> tuple[float, float]:
            return (300.0, 400.0)

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.language = "en"
    delegate.latest_state = menubar._empty_state(language="en")
    delegate.active_panel = FakePanel()
    delegate.popover_controller = FakeController()
    delegate.popover = FakePopover()
    delegate.status_item = FakeStatusItem()

    monkeypatch.setattr(menubar_menu, "NSMenu", _FakeMenu)
    monkeypatch.setattr(menubar_menu, "NSMenuItem", _FakeMenuItem)
    monkeypatch.setattr(
        "panels.all_panels",
        lambda: [SimpleNamespace(id="classic", i18n_key="panel_default_name")],
    )
    monkeypatch.setattr("menubar.menu.login_item.is_enabled", lambda: False)

    menubar.AppDelegate.switchPanel_(delegate, object())

    assert delegate.popover.closed == 0
    assert delegate.popover_controller.states == [delegate.latest_state]
    assert len(delegate.popover.sizes) == 1
    assert delegate.popover.shown == 0


def test_update_check_keeps_preferences_saved_during_network_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import update as menubar_update

    stored: dict[str, object] = {}

    def save(data: dict[str, object]) -> None:
        stored.clear()
        stored.update(data)

    def check_while_user_hides_claude(current_version: str) -> object:
        _ = current_version
        stored["hide_claude_section"] = True
        return SimpleNamespace(failed=False, release=None)

    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: dict(stored))
    monkeypatch.setattr(menubar_update, "_save_preferences", save)
    monkeypatch.setattr(
        "menubar.app.update_checker.check_latest_release_result",
        check_while_user_hides_claude,
    )

    menubar.AppDelegate._check_update_in_background(
        cast(Any, object()),
    )

    assert stored["hide_claude_section"] is True
    assert "last_update_check" in stored


def test_fresh_auto_update_check_skips_network_request(monkeypatch: pytest.MonkeyPatch) -> None:
    called = False

    def fake_check_latest_release_result(current_version: str) -> object:
        nonlocal called
        _ = current_version
        called = True
        return SimpleNamespace(failed=False, release=None)

    monkeypatch.setattr(
        menubar_update,
        "_load_preferences",
        lambda: {"last_update_check": {"checked_at": 1.0}},
    )
    monkeypatch.setattr("menubar.app.update_gate.auto_check_is_due", lambda prefs: False)
    monkeypatch.setattr(
        "menubar.app.update_checker.check_latest_release_result",
        fake_check_latest_release_result,
    )

    menubar.AppDelegate._check_update_in_background(
        cast(Any, object()),
    )

    assert called is False


def test_background_daily_maintenance_schedules_diagnosis_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    monkeypatch.setattr(
        "menubar.update.diagnosis_snapshot.maybe_schedule_refresh",
        lambda: calls.append("snapshot"),
    )
    monkeypatch.setattr(
        "menubar.update.history_persist.maybe_schedule_refresh",
        lambda: calls.append("history"),
    )
    fake_self = SimpleNamespace(
        _check_update_in_background=lambda **kwargs: calls.append(kwargs),
        _auto_check_schedule=AutoCheckSchedule(),
    )

    menubar.AppDelegate._maybe_check_update_in_background(cast(Any, fake_self))

    assert calls == [
        "snapshot",
        "history",
        {},
    ]


def test_check_update_writes_cache_when_release_found(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict[str, Any]] = []
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_update, "_save_preferences", lambda d: saved.append(dict(d)))
    monkeypatch.setattr(menubar_update, "_current_version", lambda: "0.11.3")
    monkeypatch.setattr("updates.gate.time.time", lambda: 1700000000.0)
    fake_release = SimpleNamespace(version="0.12.0", html_url="https://x/v0.12.0", body="")
    monkeypatch.setattr(
        "menubar.update.update_checker.check_latest_release_result",
        lambda v: SimpleNamespace(failed=False, release=fake_release),
    )
    fake_self = SimpleNamespace(
        performSelectorOnMainThread_withObject_waitUntilDone_=lambda *a: None,
    )

    menubar.AppDelegate._check_update_in_background(
        cast(Any, fake_self),
    )

    assert saved
    cache = saved[-1]["last_update_check"]
    assert cache["current_version"] == "0.11.3"
    assert cache["latest_version"] == "0.12.0"
    assert cache["release_url"] == "https://x/v0.12.0"
    assert cache["checked_at"] == 1700000000.0


def test_check_update_writes_cache_when_no_release(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict[str, Any]] = []
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_update, "_save_preferences", lambda d: saved.append(dict(d)))
    monkeypatch.setattr(menubar_update, "_current_version", lambda: "0.11.3")
    monkeypatch.setattr("updates.gate.time.time", lambda: 1700000000.0)
    monkeypatch.setattr(
        "menubar.update.update_checker.check_latest_release_result",
        lambda v: SimpleNamespace(failed=False, release=None),
    )

    menubar.AppDelegate._check_update_in_background(
        cast(Any, object()),
    )

    assert saved
    cache = saved[-1]["last_update_check"]
    assert cache["latest_version"] == "0.11.3"
    assert cache["release_url"] is None


def test_check_update_skips_cache_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict[str, Any]] = []
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_update, "_save_preferences", lambda d: saved.append(dict(d)))
    monkeypatch.setattr(menubar_update, "_current_version", lambda: "0.11.3")
    monkeypatch.setattr(
        "menubar.app.update_checker.check_latest_release_result",
        lambda v: SimpleNamespace(failed=True, release=None),
    )

    menubar.AppDelegate._check_update_in_background(
        cast(Any, object()),
    )

    assert saved == []


def test_clear_stale_update_cache_clears_after_upgrade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved: list[dict[str, Any]] = []
    prefs = {
        "last_update_check": {
            "checked_at": 1700000000.0,
            "current_version": "0.14.3",
            "latest_version": "0.15.0",
            "release_url": "https://x/v0.15.0",
        }
    }
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: prefs)
    monkeypatch.setattr(menubar_update, "_save_preferences", lambda d: saved.append(dict(d)))
    monkeypatch.setattr(menubar_update, "_current_version", lambda: "0.15.0")

    menubar.AppDelegate._clear_stale_update_cache(cast(Any, object()))

    assert saved
    cache = saved[-1]["last_update_check"]
    assert cache["current_version"] == "0.15.0"
    assert cache["latest_version"] == "0.15.0"


def test_clear_stale_update_cache_keeps_pending_update(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved: list[dict[str, Any]] = []
    prefs = {
        "last_update_check": {
            "checked_at": 1700000000.0,
            "current_version": "0.15.0",
            "latest_version": "0.16.0",
            "release_url": "https://x/v0.16.0",
        }
    }
    monkeypatch.setattr(menubar, "_load_preferences", lambda: prefs)
    monkeypatch.setattr(menubar, "_save_preferences", lambda d: saved.append(dict(d)))
    monkeypatch.setattr(menubar_update, "_current_version", lambda: "0.15.0")

    menubar.AppDelegate._clear_stale_update_cache(cast(Any, object()))

    assert saved == []


@pytest.mark.parametrize("code", [1000, 1001, 1002])
def test_update_alert_choices(monkeypatch: pytest.MonkeyPatch, code: int) -> None:
    recorded: list[tuple[str, str, list[str], Any, int | None]] = []

    def fake_present(
        title: str,
        body: str,
        buttons: Any,
        on_choice: Any = None,
        cancel: int | None = None,
    ) -> None:
        recorded.append((title, body, list(buttons), on_choice, cancel))

    prefs: dict[str, Any] = {}
    save_calls = 0

    def save(data: dict[str, Any]) -> None:
        nonlocal save_calls
        save_calls += 1
        prefs.clear()
        prefs.update(data)

    opened: list[str] = []
    monkeypatch.setattr("menubar.notice_panel.present", fake_present)
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: dict(prefs))
    monkeypatch.setattr(menubar_update, "_save_preferences", save)
    monkeypatch.setattr("menubar.update.webbrowser.open", opened.append)

    release = ReleaseInfo("0.99.0", "https://example.test/releases/v0.99.0", "Notes")
    app = cast(Any, SimpleNamespace(language="en"))
    menubar_update.show_update_alert(app, release)

    assert len(recorded) == 1
    _title, _body, buttons, on_choice, cancel = recorded[0]
    assert len(buttons) == 3
    assert cancel == 1001

    on_choice(code)
    if code == 1000:
        assert opened == [release.html_url]
        assert save_calls == 0
        assert prefs == {}
    elif code == 1001:
        assert opened == []
        assert save_calls == 1
        assert isinstance(prefs.get("update_dismissed_at"), float)
    else:
        assert opened == []
        assert save_calls == 1
        assert prefs.get("update_skipped_version") == release.version


def test_update_alert_never_stacks_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakePanel:
        def __init__(self, controller: Any) -> None:
            self._controller = controller
            self.closed = False

        def close(self) -> None:
            if self.closed:
                return
            self.closed = True
            callback = self._controller.on_choice
            if callback is not None and self._controller.cancel is not None:
                callback(self._controller.cancel)

    shown: list[tuple[str, Any]] = []

    def fake_present(
        title: str,
        body: str,
        buttons: Any,
        on_choice: Any = None,
        cancel: int | None = None,
    ) -> Any:
        controller = SimpleNamespace(on_choice=on_choice, cancel=cancel, panel=None)
        controller.panel = FakePanel(controller)
        shown.append((title, controller))
        return controller

    prefs: dict[str, Any] = {}

    def save_prefs(data: dict[str, Any]) -> None:
        prefs.clear()
        prefs.update(data)

    monkeypatch.setattr("menubar.notice_panel.present", fake_present)
    monkeypatch.setattr(menubar_update, "_load_preferences", lambda: dict(prefs))
    monkeypatch.setattr(menubar_update, "_save_preferences", save_prefs)

    app = cast(Any, SimpleNamespace(language="en"))
    v99 = ReleaseInfo("99.0.0", "https://example.test/releases/v99.0.0", "Current")
    v100 = ReleaseInfo("100.0.0", "https://example.test/releases/v100.0.0", "Newer")

    menubar_update.show_update_alert(app, v99)
    assert len(shown) == 1
    first = shown[0][1]

    # A later check for the same version must not open a second window.
    menubar_update.show_update_alert(app, v99)
    assert len(shown) == 1

    # Newer version closes the old panel without writing update_dismissed_at, then opens a new one.
    menubar_update.show_update_alert(app, v100)
    assert len(shown) == 2
    assert first.panel.closed is True
    assert "update_dismissed_at" not in prefs
    second = shown[1][1]
    assert second.panel.closed is False

    # Closing via Skip persists the skipped version and clears the open-notice record.
    second.on_choice(1002)
    assert prefs.get("update_skipped_version") == "100.0.0"

    # Once closed, a later alert for the same version can open again.
    menubar_update.show_update_alert(app, v100)
    assert len(shown) == 3


def test_statusline_enabled_detects_usage_hook(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": "python3 usage-statusline.py"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)

    assert menubar._statusline_enabled() is True


@pytest.mark.parametrize("command", ["python3 custom-statusline.py", "python3 tt-statusline.py"])
def test_statusline_enabled_detects_external_hook(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: str,
) -> None:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": command}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)

    monkeypatch.setattr("installer.setup_hook.is_agy_setup", lambda: False)
    assert menubar._statusline_enabled() is False


def test_disable_statusline_keeps_external_claude_statusline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # With agy's status line installed the switch shows on; turning it off must
    # not stash a Claude status line that belongs to another tool.
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    external = {"type": "command", "command": "printf external"}
    settings.write_text(json.dumps({"statusLine": external}), encoding="utf-8")
    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(setup_hook, "_unsetup_agy", lambda: True)
    monkeypatch.setattr(setup_hook, "_unsetup_grok", lambda: True)

    assert menubar._disable_statusline_settings() == 0
    assert json.loads(settings.read_text(encoding="utf-8")) == {"statusLine": external}


def test_toggle_statusline_preserves_forwarder_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    original = {
        "env": {"KEEP": "1"},
        "statusLine": {
            "type": "command",
            "command": "python3 ~/.claude/usage-statusline-forwarder.py",
        },
    }
    settings.write_text(json.dumps(original, indent=2, ensure_ascii=False), encoding="utf-8")
    original_text = settings.read_text(encoding="utf-8")
    # The forwarder target must exist, or re-enabling falls through to a fresh setup().
    forwarder = claude_dir / "usage-statusline-forwarder.py"
    forwarder.write_text("", encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr("installer.setup_hook.is_agy_setup", lambda: False)

    action, exit_code = menubar._toggle_statusline_settings()

    assert (action, exit_code) == ("uninstall", 0)
    disabled = json.loads(settings.read_text(encoding="utf-8"))
    assert "statusLine" not in disabled
    assert disabled["usage"]["disabledStatusLine"] == original["statusLine"]

    action, exit_code = menubar._toggle_statusline_settings()

    assert (action, exit_code) == ("install", 0)
    assert settings.read_text(encoding="utf-8") == original_text


def test_forwarder_prompt_keep_sets_ack_once(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from installer import setup_hook

    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": "python3 ccusage.py"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings)
    calls = {"alerts": 0, "setup": 0}
    recorded: list[tuple[str, str, list[str], Any, int | None]] = []

    def fake_present(
        title: str,
        body: str,
        buttons: Any,
        on_choice: Any = None,
        cancel: int | None = None,
    ) -> None:
        calls["alerts"] += 1
        recorded.append((title, body, list(buttons), on_choice, cancel))
        if on_choice is not None:
            on_choice(1001)

    def fake_setup(*, force_forwarder: bool = False) -> int:
        calls["setup"] += 1
        return 0

    monkeypatch.setattr("menubar.notice_panel.present", fake_present)
    monkeypatch.setattr(
        "PyObjCTools.AppHelper.callAfter",
        lambda func, *args, **kwargs: func(*args, **kwargs),
    )
    monkeypatch.setattr(setup_hook, "setup", fake_setup)

    menubar.show_forwarder_mode_prompt_if_needed(language="en")
    menubar.show_forwarder_mode_prompt_if_needed(language="en")
    data = json.loads(settings.read_text(encoding="utf-8"))

    assert calls == {"alerts": 1, "setup": 0}
    assert len(recorded) == 1
    assert data["usage"]["forwarderModePromptDismissed"] is True


def test_forwarder_prompt_enable_calls_forwarder_setup(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from installer import setup_hook

    claude_dir = tmp_path / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": "python3 lord-kali.py"}}),
        encoding="utf-8",
    )
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings)
    calls: list[bool] = []
    recorded: list[tuple[str, str, list[str], Any, int | None]] = []

    def fake_present(
        title: str,
        body: str,
        buttons: Any,
        on_choice: Any = None,
        cancel: int | None = None,
    ) -> None:
        recorded.append((title, body, list(buttons), on_choice, cancel))
        if on_choice is not None:
            on_choice(1000)

    def fake_setup(*, force_forwarder: bool = False) -> int:
        calls.append(force_forwarder)
        return 0

    monkeypatch.setattr("menubar.notice_panel.present", fake_present)
    monkeypatch.setattr(
        "PyObjCTools.AppHelper.callAfter",
        lambda func, *args, **kwargs: func(*args, **kwargs),
    )
    monkeypatch.setattr(setup_hook, "setup", fake_setup)

    menubar.show_forwarder_mode_prompt_if_needed(language="en")
    data = json.loads(settings.read_text(encoding="utf-8"))

    assert len(recorded) == 1
    assert calls == [True]
    assert data["usage"]["forwarderModePromptDismissed"] is True


def test_make_alert_falls_back_when_nsalert_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeAlert:
        @classmethod
        def alloc(cls) -> type[FakeAlert]:
            return cls

        @classmethod
        def init(cls) -> None:
            return None

    monkeypatch.setattr(menubar_chrome, "NSAlert", FakeAlert)

    alert = menubar_chrome._make_alert()

    alert.setMessageText_("ignored")
    alert.setInformativeText_("ignored")
    alert.addButtonWithTitle_("ignored")
    assert alert.runModal() == 0


def test_make_alert_ignores_icon_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeAlert:
        @classmethod
        def alloc(cls) -> type[FakeAlert]:
            return cls

        @classmethod
        def init(cls) -> FakeAlert:
            return cls()

        def setIcon_(self, value: object) -> None:
            raise RuntimeError("icon failed")

    monkeypatch.setattr(menubar_chrome, "NSAlert", FakeAlert)
    monkeypatch.setattr(menubar_chrome, "_alert_icon", lambda: object())

    assert isinstance(menubar_chrome._make_alert(), FakeAlert)


@pytest.mark.parametrize("filename", ["claude_mono_menubar.png", "agy_mono_menubar.png"])
def test_menubar_brand_icon_follows_light_and_dark_menu_bar(filename: str) -> None:
    # Regression for #352: the attachment drew the black mark as-is on a dark menu bar.
    from AppKit import NSAppearance, NSBitmapImageRep, NSColor, NSImage, NSMakeRect, NSRectFill

    title = menubar_chrome._menubar_icon_attachment_string(
        menubar_chrome._load_menubar_brand_icon(filename)
    )

    def brightness(appearance: str) -> float:
        canvas = NSImage.alloc().initWithSize_((24, 24))

        def draw() -> None:
            canvas.lockFocus()
            NSColor.clearColor().set()
            NSRectFill(NSMakeRect(0, 0, 24, 24))
            title.drawAtPoint_((2, 6))
            canvas.unlockFocus()

        NSAppearance.appearanceNamed_(appearance).performAsCurrentDrawingAppearance_(draw)
        rep = NSBitmapImageRep.imageRepWithData_(canvas.TIFFRepresentation())
        pixels: list[float] = [
            color.brightnessComponent()
            for x in range(rep.pixelsWide())
            for y in range(rep.pixelsHigh())
            if (color := rep.colorAtX_y_(x, y)) is not None and color.alphaComponent() > 0.1
        ]
        assert pixels
        return sum(pixels) / len(pixels)

    assert brightness("NSAppearanceNameDarkAqua") > 0.75
    assert brightness("NSAppearanceNameAqua") < 0.25


def test_statusline_action_in_background_returns_failure_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    class Delegate:
        def performSelectorOnMainThread_withObject_waitUntilDone_(
            self, selector: str, result: dict[str, object], wait: bool
        ) -> None:
            captured["selector"] = selector
            captured["result"] = result
            captured["wait"] = wait

    monkeypatch.setattr(
        menubar_actions,
        "_enable_statusline_settings",
        lambda: (_ for _ in ()).throw(RuntimeError("setup failed")),
    )

    menubar.AppDelegate._statusline_action_in_background(cast(Any, Delegate()), "install")

    result = captured["result"]
    assert isinstance(result, dict)
    assert result["ok"] is False
    assert result["action"] == "install"
    assert "RuntimeError: setup failed" in str(result["output"])


def test_enable_statusline_ignores_missing_previous_command(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    missing_hook = tmp_path / "missing-statusline.py"
    settings.write_text(
        json.dumps(
            {
                "env": {"KEEP": "1"},
                "usage": {
                    "previousStatusLine": {
                        "type": "command",
                        "command": f"python3 {missing_hook}",
                    }
                },
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    setup_called = False

    def fake_setup() -> int:
        nonlocal setup_called
        setup_called = True
        return 0

    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(setup_hook, "setup", fake_setup)

    assert menubar._enable_statusline_settings() == 0
    assert setup_called is True
    updated = json.loads(settings.read_text(encoding="utf-8"))
    assert updated == {"env": {"KEEP": "1"}}


def test_statusline_switch_mirrors_onto_agy(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    settings.write_text(
        json.dumps({"statusLine": {"type": "command", "command": "python3 hook.py"}}),
        encoding="utf-8",
    )
    calls: list[str] = []

    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(setup_hook, "setup", lambda: 0)

    def setup_agy() -> bool:
        calls.append("setup")
        return True

    def unsetup_agy() -> bool:
        calls.append("unsetup")
        return True

    monkeypatch.setattr(setup_hook, "_setup_agy", setup_agy)
    monkeypatch.setattr(setup_hook, "_unsetup_agy", unsetup_agy)

    assert menubar._disable_statusline_settings() == 0
    assert menubar._enable_statusline_settings() == 0
    assert calls == ["unsetup", "setup"]


def test_statusline_switch_survives_agy_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A broken ~/.gemini config must not block Claude's own status line."""
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"env": {"KEEP": "1"}}), encoding="utf-8")

    def explode() -> bool:
        raise OSError("~/.gemini is unreadable")

    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(setup_hook, "setup", lambda: 0)
    monkeypatch.setattr(setup_hook, "_setup_agy", explode)

    assert menubar._enable_statusline_settings() == 0


def test_error_state_uses_message_and_mock_today_total() -> None:
    state = menubar._error_state("boom", mock=True, language="zh-TW")

    assert "boom" in state.status_text
    assert state.today_total == menubar_state.PeriodTotal(tokens=50_193_442, cost=45.20)


def test_popover_size_has_positive_dimensions() -> None:
    size = menubar_popover._popover_size(menubar._empty_state())

    assert size.width > 0
    assert size.height > 0


def test_restored_panel_window_size_invalidates_webview_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []
    panel = SimpleNamespace(id="classic", _content_height_reports_available=True)
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, completion: calls.append(
            (script, completion)
        )
    )
    delegate = SimpleNamespace(
        popover=SimpleNamespace(setContentSizeKeepingTopLeft_=lambda size: None),
        active_panel=panel,
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
    )
    monkeypatch.setattr(
        panel_window_state,
        "load_panel_content_height",
        lambda panel_id, defaults=None: 456.0,
    )

    menubar.AppDelegate._set_panel_window_size(
        cast(menubar.AppDelegate, delegate), object(), restored=True
    )

    assert calls == [
        (
            'typeof window.usageInvalidateContentHeight === "function" && '
            "window.usageInvalidateContentHeight()",
            None,
        )
    ]


def test_js_reported_content_height_does_not_invalidate_webview_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, completion: calls.append(
            (script, completion)
        )
    )
    panel = SimpleNamespace(
        id="classic",
        _content_height_reports_available=True,
        preferred_size=lambda: (400.0, 300.0),
    )
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.popover = SimpleNamespace(setContentSizeKeepingTopLeft_=lambda size: None)
    delegate.active_panel = panel
    delegate.popover_controller = SimpleNamespace(
        currentContentView=lambda: view,
        view=lambda: SimpleNamespace(setFrameSize_=lambda size: None),
        syncPanelFrames=lambda: None,
    )
    monkeypatch.setattr(menubar, "_popover_size", lambda state, panel: object())
    monkeypatch.setattr(panel_window_state, "save_panel_content_height", lambda *_: None)

    delegate.panelContentHeight_forView_(456.0, view)

    assert calls == []


def test_saved_content_height_invalidates_webview_measurement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []
    panel = SimpleNamespace(id="classic", _content_height_reports_available=True)
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, completion: calls.append(
            (script, completion)
        )
    )
    monkeypatch.setattr(
        panel_window_state,
        "load_panel_content_height",
        lambda panel_id, defaults=None: 456.0,
    )

    menubar._invalidate_restored_content_height(panel, view)

    assert calls == [
        (
            'typeof window.usageInvalidateContentHeight === "function" && '
            "window.usageInvalidateContentHeight()",
            None,
        )
    ]


def test_saved_content_height_skips_panels_without_measurements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []
    panel = SimpleNamespace(id="classic", _content_height_reports_available=False)
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, completion: calls.append(
            (script, completion)
        )
    )
    monkeypatch.setattr(
        panel_window_state,
        "load_panel_content_height",
        lambda panel_id, defaults=None: 456.0,
    )

    menubar._invalidate_restored_content_height(panel, view)

    assert calls == []


def test_popover_size_grows_with_service_alerts() -> None:
    one_state = menubar._empty_state()
    one_state.service_alerts = ("claude",)
    two_state = menubar._empty_state()
    two_state.service_alerts = ("claude", "codex")

    panel = panels.get_panel("matrix")
    base = menubar_popover._popover_size(menubar._empty_state(), panel)
    one = menubar_popover._popover_size(one_state, panel)
    two = menubar_popover._popover_size(two_state, panel)

    assert one.height - base.height == panel.service_alert_height
    assert two.height - base.height == (panel.service_alert_height * 2 + menubar.SERVICE_ALERT_GAP)


def test_hide_claude_enabled_reads_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        menubar_prefs,
        "_load_preferences",
        lambda: {"hide_claude_section": True},
    )

    assert menubar._hide_claude_enabled() is True
    assert menubar._hide_claude_enabled({"hide_claude_section": False}) is False
    assert menubar._hide_claude_enabled({}) is False


def test_hide_grok_enabled_reads_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        menubar_prefs,
        "_load_preferences",
        lambda: {"hide_grok_section": True},
    )

    assert menubar._hide_grok_enabled() is True
    assert menubar._hide_grok_enabled({"hide_grok_section": False}) is False
    assert menubar._hide_grok_enabled({}) is False


@pytest.mark.parametrize("provider", ["grok", "muse"])
def test_toggle_hide_grok_persists_preference_and_updates_state(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
) -> None:
    class FakeController:
        def __init__(self) -> None:
            self.states: list[menubar.PopoverState] = []

        def setState_(self, state: menubar.PopoverState) -> None:
            self.states.append(state)

    sender = _FakeMenuItem()
    preferences: dict[str, object] = {}
    saved: list[dict[str, object]] = []
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.latest_state = menubar._empty_state(language="en")
    delegate.popover_controller = FakeController()
    monkeypatch.setattr(menubar, "_load_preferences", lambda: preferences)
    monkeypatch.setattr(menubar, "_save_preferences", lambda value: saved.append(dict(value)))
    monkeypatch.setattr(menubar_title, "_set_button_title", lambda _app, _state: None)

    getattr(delegate, f"toggleHide{provider.title()}_")(sender)

    assert preferences == {f"hide_{provider}_section": True}
    assert saved == [preferences]
    assert sender.state == 1
    assert getattr(delegate.latest_state, f"hide_{provider}") is True
    assert delegate.popover_controller.states == [delegate.latest_state]


def test_popover_size_deducts_hidden_cards(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakePanel:
        id = "classic"
        i18n_key = "panel_default_name"
        claude_card_height = 100.0
        codex_card_height = 60.0
        agy_card_height = 40.0
        grok_card_height = 30.0
        muse_card_height = 40.0
        service_alert_height = 0.0

        def build_view(self, delegate: Any) -> Any:
            return object()

        def apply_state(self, view: Any, state: menubar_state.PopoverState) -> None:
            return None

        def preferred_size(self) -> tuple[float, float]:
            return (300.0, 540.0)

    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    state = menubar._empty_state()
    state.hide_agy = False
    state.hide_grok = False
    panel = FakePanel()

    state.hide_muse = False
    # Five visible cards replace the synthetic measured heights with 94px each.
    assert menubar_popover._popover_size(state, panel).height == 740.0
    state.hide_muse = True
    # Four visible cards replace the synthetic measured heights with 94px each.
    assert menubar_popover._popover_size(state, panel).height == 646.0
    state.hide_claude = True
    assert menubar_popover._popover_size(state, panel).height == 400.0
    state.hide_codex = True
    assert menubar_popover._popover_size(state, panel).height == 340.0
    state.hide_agy = True
    assert menubar_popover._popover_size(state, panel).height == 300.0
    state.hide_grok = True
    assert menubar_popover._popover_size(state, panel).height == 270.0


def test_popover_size_deducts_one_missing_codex_row(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: None)
    state = menubar._empty_state()
    panel = panels.get_panel("classic")
    full_height = menubar_popover._popover_size(state, panel).height

    state.codex_session.title = ""

    assert menubar_popover._popover_size(state, panel).height == full_height - 64.0


def test_popover_size_adds_status_wrap_height_only_where_meta_wraps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Panels lay the rate and status pills side by side, so a long status string
    # wraps and needs the extra height back. The 12px-font panels (aquarium and
    # friends) still fit on one line at 364pt wide, so they get nothing.
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: None)
    state = menubar._empty_state()
    classic = panels.get_panel("classic")
    matrix = panels.get_panel("matrix")
    aquarium = panels.get_panel("aquarium")

    state.status_long = False
    classic_short = menubar_popover._popover_size(state, classic).height
    matrix_short = menubar_popover._popover_size(state, matrix).height
    aquarium_short = menubar_popover._popover_size(state, aquarium).height
    state.status_long = True

    assert menubar_popover._popover_size(state, classic).height == classic_short + 30.0
    assert menubar_popover._popover_size(state, matrix).height == matrix_short + 32.0
    assert menubar_popover._popover_size(state, aquarium).height == aquarium_short


def test_empty_state_keeps_agy_card_visible_during_initial_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: "/usr/local/bin/agy")

    assert menubar._empty_state().hide_agy is False


def test_empty_state_hides_agy_card_when_cli_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar_agy, "find_agy", lambda: None)

    assert menubar._empty_state().hide_agy is True


def test_compose_title_hides_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.codex_5h_pct = 12.0
    state = menubar._empty_state()
    state.claude_session.percent = 50.0

    assert menubar_title._compose_title(delegate, state) == "50% · 12%"
    state.hide_claude = True
    assert menubar_title._compose_title(delegate, state) == "12%"
    state.hide_codex = True
    assert menubar_title._compose_title(delegate, state) == "usage"
    state.hide_claude = False
    assert menubar_title._compose_title(delegate, state) == "50%"


def test_compose_title_codex_placeholder_when_claude_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.codex_5h_pct = None
    state = menubar._empty_state()
    state.hide_claude = True

    assert menubar_title._compose_title(delegate, state) == "--"


def test_compose_title_hides_grok_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    state = menubar._empty_state()
    state.hide_claude = True
    state.hide_codex = True
    state.hide_agy = True
    state.grok_weekly.percent = 47.0

    assert menubar_title._compose_title(delegate, state) == "usage"


def test_compose_title_shows_grok_last(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.codex_5h_pct = None
    state = menubar._empty_state()
    state.claude_session.percent = 50.0
    state.agy_session.percent = 25.0
    state.grok_weekly.percent = 47.0
    # _empty_state() derives hide_agy from find_agy(), so a machine without
    # Antigravity installed would drop the middle segment.
    state.hide_agy = False
    state.hide_grok = False

    assert menubar_title._compose_title(delegate, state) == "50% · 25% · 47%"


def test_compose_title_keeps_three_highest_in_fixed_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.codex_5h_pct = 37.0
    state = menubar._empty_state()
    state.claude_session.percent = 2.0
    state.agy_session.percent = 10.0
    state.muse_session.percent = 12.0
    state.hide_agy = False
    state.hide_muse = False

    assert menubar_title._compose_title(delegate, state) == "37% · 10% · 12%"

    # A tie keeps the fixed order, so Claude wins over Antigravity.
    state.claude_session.percent = 20.0
    state.agy_session.percent = 20.0
    state.muse_session.percent = 50.0
    assert menubar_title._compose_title(delegate, state) == "20% · 37% · 50%"

    # An unknown "--" ranks below even 0%.
    state.claude_session.percent = None
    state.agy_session.percent = 0.0
    assert menubar_title._compose_title(delegate, state) == "37% · 0% · 50%"


def test_compose_title_omits_grok_without_percent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    state = menubar._empty_state()
    state.hide_claude = True
    state.hide_codex = True
    state.hide_agy = True
    state.hide_grok = False

    assert menubar_title._compose_title(delegate, state) == "usage"


def test_compose_title_grok_only_has_no_leading_separator(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    state = menubar._empty_state()
    state.hide_claude = True
    state.hide_codex = True
    state.hide_agy = True
    state.hide_grok = False
    state.grok_weekly.percent = 47.0

    assert menubar_title._compose_title(delegate, state) == "47%"


def test_project_rows_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    monkeypatch.setattr(menubar_state, "load_entries", lambda *, hours_back=24: [])

    assert delegate._project_rows(hours_back=24) == []


def test_load_history_entries_includes_codex_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    claude_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="claude",
        message_id="m1",
        request_id="r1",
        model="claude",
        input_tokens=1,
        output_tokens=2,
        cache_creation_tokens=3,
        cache_read_tokens=4,
        cost_usd=0.1,
        project="usage",
    )
    codex_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="codex",
        message_id="m2",
        request_id="r2",
        model="gpt",
        input_tokens=5,
        output_tokens=6,
        cache_creation_tokens=7,
        cache_read_tokens=8,
        cost_usd=0.2,
        project="usage",
    )

    scan = menubar_state.HistorySourceScan(
        fingerprint=(("same", 1, 1.0),),
        claude_paths=(),
        codex_paths=(),
    )
    monkeypatch.setattr(delegate, "_history_source_scan", lambda: scan)
    monkeypatch.setattr(
        menubar_state,
        "load_entries",
        lambda *, hours_back, jsonl_paths=None, read_failures=None: [claude_entry],
    )
    monkeypatch.setattr(
        "menubar.state.codex_loader.load_entries",
        lambda *, hours_back, jsonl_paths=None: [codex_entry],
    )
    monkeypatch.setattr(
        "menubar.state.grok_loader.load_entries",
        lambda hours_back=0: [],
    )

    assert delegate._load_history_entries() == [claude_entry, codex_entry]


def test_load_history_entries_includes_grok_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    claude_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="claude",
        message_id="m1",
        request_id="r1",
        model="claude",
        input_tokens=1,
        output_tokens=2,
        cache_creation_tokens=3,
        cache_read_tokens=4,
        cost_usd=0.1,
        project="usage",
    )
    codex_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="codex",
        message_id="m2",
        request_id="r2",
        model="gpt",
        input_tokens=5,
        output_tokens=6,
        cache_creation_tokens=7,
        cache_read_tokens=8,
        cost_usd=0.2,
        project="usage",
    )
    grok_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="grok",
        message_id="m3",
        request_id="r3",
        model="grok-4.6",
        input_tokens=9,
        output_tokens=10,
        cache_creation_tokens=0,
        cache_read_tokens=11,
        cost_usd=None,
        project="usage",
    )
    muse_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="muse",
        message_id="m4",
        request_id="r4",
        model="muse-spark-1.3",
        input_tokens=12,
        output_tokens=2,
        cache_creation_tokens=0,
        cache_read_tokens=8,
        cost_usd=None,
        project="usage",
    )

    scan = menubar_state.HistorySourceScan(
        fingerprint=(("same", 1, 1.0),),
        claude_paths=(),
        codex_paths=(),
    )
    monkeypatch.setattr(delegate, "_history_source_scan", lambda: scan)
    monkeypatch.setattr(
        menubar_state,
        "load_entries",
        lambda *, hours_back, jsonl_paths=None, read_failures=None: [claude_entry],
    )
    monkeypatch.setattr(
        "menubar.state.codex_loader.load_entries",
        lambda *, hours_back, jsonl_paths=None: [codex_entry],
    )
    monkeypatch.setattr(
        "menubar.state.grok_loader.load_entries",
        lambda hours_back=0: [grok_entry],
    )
    monkeypatch.setattr(
        "menubar.state.muse_loader.load_entries",
        lambda hours_back=0: [muse_entry],
    )

    assert delegate._load_history_entries() == [claude_entry, codex_entry, grok_entry, muse_entry]


def test_load_history_entries_reuses_cache_when_sources_do_not_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    claude_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="claude-session",
        message_id="claude-message",
        request_id="claude-request",
        model="claude",
        input_tokens=10,
        output_tokens=5,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="ClaudeProject",
    )
    codex_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 22, tzinfo=UTC),
        session_id="codex-session",
        message_id="codex-message",
        request_id="",
        model="gpt",
        input_tokens=20,
        output_tokens=7,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=None,
        project="CodexProject",
    )
    calls = {"claude": 0, "codex": 0}

    scan = menubar_state.HistorySourceScan(
        fingerprint=(("same", 1, 1.0),),
        claude_paths=(Path("/tmp/claude.jsonl"),),
        codex_paths=(Path("/tmp/codex.jsonl"),),
    )

    def fake_claude_entries(
        *,
        hours_back: int = 0,
        jsonl_paths: tuple[Path, ...] = (),
        read_failures: list[Path] | None = None,
    ) -> list[history_loader.UsageEntry]:
        calls["claude"] += 1
        assert hours_back == 0
        assert jsonl_paths == scan.claude_paths
        return [claude_entry]

    def fake_codex_entries(
        *,
        hours_back: int = 0,
        jsonl_paths: tuple[Path, ...] = (),
    ) -> list[history_loader.UsageEntry]:
        calls["codex"] += 1
        assert hours_back == 0
        assert jsonl_paths == scan.codex_paths
        return [codex_entry]

    monkeypatch.setattr(delegate, "_history_source_scan", lambda: scan)
    monkeypatch.setattr(menubar_state, "load_entries", fake_claude_entries)
    monkeypatch.setattr(codex_loader, "load_entries", fake_codex_entries)
    monkeypatch.setattr(grok_loader, "load_entries", lambda hours_back=0: [])

    first = delegate._load_history_entries()
    second = delegate._load_history_entries()

    assert first == [claude_entry, codex_entry]
    assert second == first
    assert calls == {"claude": 1, "codex": 1}


def test_load_history_entries_refreshes_cache_when_sources_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    entries = [
        history_loader.UsageEntry(
            timestamp=datetime(2026, 5, 22, tzinfo=UTC),
            session_id="codex-session",
            message_id="codex-message",
            request_id="",
            model="gpt",
            input_tokens=20,
            output_tokens=7,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=None,
            project="CodexProject",
        )
    ]
    calls = 0
    scans = iter(
        (
            menubar_state.HistorySourceScan((("old", 1, 1.0),), (), ()),
            menubar_state.HistorySourceScan((("new", 2, 2.0),), (), ()),
        )
    )

    def fake_codex_entries(
        *,
        hours_back: int = 0,
        jsonl_paths: tuple[Path, ...] = (),
    ) -> list[history_loader.UsageEntry]:
        nonlocal calls
        calls += 1
        assert hours_back == 0
        return entries

    monkeypatch.setattr(delegate, "_history_source_scan", lambda: next(scans))
    monkeypatch.setattr(menubar_state, "load_entries", lambda *, hours_back=0, jsonl_paths=None: [])
    monkeypatch.setattr(codex_loader, "load_entries", fake_codex_entries)
    monkeypatch.setattr(grok_loader, "load_entries", lambda hours_back=0: [])

    assert delegate._load_history_entries() == entries
    assert delegate._load_history_entries() == entries
    assert calls == 2


@pytest.mark.parametrize(
    ("exc", "expected_key"),
    [
        (OSError("boom"), "history_load_error_file"),
        (ValueError("bad json"), "history_load_error_parse"),
        (RuntimeError("other"), "history_load_error_unknown"),
    ],
)
def test_classify_history_load_error(exc: Exception, expected_key: str) -> None:
    assert menubar._classify_history_load_error(exc) == expected_key


def test_load_history_entries_records_error_key_on_failure_and_clears_on_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    scans = iter(
        (
            menubar_state.HistorySourceScan((("a", 1, 1.0),), (), ()),
            menubar_state.HistorySourceScan((("b", 2, 2.0),), (), ()),
        )
    )
    monkeypatch.setattr(delegate, "_history_source_scan", lambda: next(scans))
    monkeypatch.setattr(codex_loader, "load_entries", lambda *, hours_back=0, jsonl_paths=None: [])
    monkeypatch.setattr(grok_loader, "load_entries", lambda hours_back=0: [])

    def failing_load_entries(
        *,
        hours_back: int = 0,
        jsonl_paths: tuple[Path, ...] | None = None,
        read_failures: list[Path] | None = None,
    ) -> list[history_loader.UsageEntry]:
        raise OSError("cannot read jsonl")

    monkeypatch.setattr(menubar_state, "load_entries", failing_load_entries)
    delegate._load_history_entries()
    assert delegate._history_load_error_key == "history_load_error_file"

    monkeypatch.setattr(
        menubar_state,
        "load_entries",
        lambda *, hours_back=0, jsonl_paths=None, read_failures=None: [],
    )
    delegate._load_history_entries()
    assert delegate._history_load_error_key is None


def test_project_rows_top3(monkeypatch: pytest.MonkeyPatch) -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    now = datetime.now(tz=UTC)

    entries = [
        history_loader.UsageEntry(
            timestamp=now,
            session_id="s1",
            message_id="m1",
            request_id="r1",
            model="claude",
            input_tokens=4_000_000,
            output_tokens=1_000_000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=2.0,
            project="usage",
        ),
        history_loader.UsageEntry(
            timestamp=now,
            session_id="s2",
            message_id="m2",
            request_id="r2",
            model="claude",
            input_tokens=2_000_000,
            output_tokens=500_000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="FinMind",
        ),
        history_loader.UsageEntry(
            timestamp=now,
            session_id="s3",
            message_id="m3",
            request_id="r3",
            model="claude",
            input_tokens=1_000_000,
            output_tokens=300_000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.5,
            project="AI客服",
        ),
        history_loader.UsageEntry(
            timestamp=now,
            session_id="s4",
            message_id="m4",
            request_id="r4",
            model="claude",
            input_tokens=600_000,
            output_tokens=100_000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.2,
            project="sidecar",
        ),
        history_loader.UsageEntry(
            timestamp=now,
            session_id="s5",
            message_id="m5",
            request_id="r5",
            model="claude",
            input_tokens=500_000,
            output_tokens=100_000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=None,
            project="ops",
        ),
    ]

    monkeypatch.setattr(menubar_state, "load_entries", lambda *, hours_back=24: entries)

    rows = delegate._project_rows(hours_back=24)

    assert len(rows) == 3
    assert rows[0] == ("usage", 5_000_000, 2.0)
    assert rows[1][0] == "FinMind"
    assert rows[2][0] == "AI客服"


def test_project_rows_today_uses_calendar_day() -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    today_entry = history_loader.UsageEntry(
        timestamp=datetime.now(tz=UTC),
        session_id="today",
        message_id="today-msg",
        request_id="today-req",
        model="claude",
        input_tokens=100,
        output_tokens=50,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="TodayProject",
    )
    old_entry = history_loader.UsageEntry(
        timestamp=datetime.now(tz=UTC) - timedelta(days=1),
        session_id="old",
        message_id="old-msg",
        request_id="old-req",
        model="claude",
        input_tokens=10_000,
        output_tokens=5_000,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=1.0,
        project="OldProject",
    )

    assert delegate._project_rows(hours_back=24, entries=[today_entry, old_entry]) == [
        ("TodayProject", 150, 0.01)
    ]


def test_project_rows_7d_mock() -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)

    rows = delegate._project_rows(hours_back=168)

    assert len(rows) == 3
    assert rows[0][1] == 78_400_000


def test_project_rows_30d_mock() -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)

    rows = delegate._project_rows(hours_back=720)

    assert len(rows) == 3
    assert rows[0][1] == 312_000_000


def test_apply_refresh_result_pushes_state_only_when_popover_is_shown() -> None:
    class FakeController:
        def __init__(self) -> None:
            self.calls: list[menubar.PopoverState] = []
            self.content_view = object()

        def setState_(self, state: menubar.PopoverState) -> None:
            self.calls.append(state)

        def currentContentView(self) -> object:
            return self.content_view

    class FakePopover:
        def __init__(self, shown: bool) -> None:
            self.shown = shown
            self.sizes: list[object] = []

        def isVisible(self) -> bool:
            return self.shown

        def setContentSizeKeepingTopLeft_(self, size: object) -> None:
            self.sizes.append(size)

    class FakeButton:
        def __init__(self) -> None:
            self.titles: list[str] = []

        def setTitle_(self, title: str) -> None:
            self.titles.append(title)

        def setAttributedTitle_(self, value: object) -> None:
            pass

    class FakeStatusItem:
        def __init__(self, button: FakeButton) -> None:
            self._button = button

        def button(self) -> FakeButton:
            return self._button

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    state = menubar._empty_state(language="en")
    button = FakeButton()
    controller = FakeController()

    delegate.popover_controller = controller
    delegate.popover = FakePopover(shown=True)
    delegate.status_item = FakeStatusItem(button)
    delegate._refresh_in_flight = True
    delegate._refresh_queued = False

    delegate._applyRefreshResult_({"state": state, "codex_5h_pct": 12})

    assert controller.calls == [state]
    assert delegate.latest_state == state
    assert delegate.codex_5h_pct == 12
    assert delegate._refresh_in_flight is False
    assert button.titles

    controller.calls.clear()
    delegate.popover = FakePopover(shown=False)
    delegate._refresh_in_flight = True
    delegate._refresh_queued = False

    delegate._applyRefreshResult_({"state": state, "codex_5h_pct": 34})

    assert controller.calls == []
    assert delegate.latest_state == state
    assert delegate.codex_5h_pct == 34
    assert delegate._refresh_in_flight is False


def test_set_button_title_skips_unchanged_visible_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeButton:
        def __init__(self) -> None:
            self.titles: list[str] = []
            self.attributed_titles: list[object] = []

        def setTitle_(self, title: str) -> None:
            self.titles.append(title)

        def setAttributedTitle_(self, value: object) -> None:
            self.attributed_titles.append(value)

    class FakeStatusItem:
        def __init__(self, button: FakeButton) -> None:
            self._button = button

        def button(self) -> FakeButton:
            return self._button

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)
    state = menubar._empty_state(language="en")
    button = FakeButton()
    delegate.status_item = FakeStatusItem(button)
    delegate.codex_5h_pct = 12
    monkeypatch.setattr(menubar_title, "_menubar_attributed_title", lambda app, current: object())

    intervals: list[float] = []
    monkeypatch.setattr(delegate, "_panel_window_is_visible", lambda: False)
    monkeypatch.setattr(delegate, "_reschedule_poll_timer", intervals.append)
    menubar_title._set_button_title(delegate, state)
    menubar_title._set_button_title(delegate, state)

    assert intervals == [300.0, 300.0]
    assert len(button.titles) == 1
    assert len(button.attributed_titles) == 1

    delegate.codex_5h_pct = 13
    menubar_title._set_button_title(delegate, state)

    assert len(button.titles) == 2
    assert len(button.attributed_titles) == 2


def test_apply_codex_refresh_result_updates_quota_before_full_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeController:
        def __init__(self) -> None:
            self.calls: list[menubar.PopoverState] = []
            self.content_view = object()

        def setState_(self, state: menubar.PopoverState) -> None:
            self.calls.append(state)

    class FakePopover:
        def __init__(self) -> None:
            self.sizes: list[object] = []

        def isVisible(self) -> bool:
            return True

        def setContentSizeKeepingTopLeft_(self, size: object) -> None:
            self.sizes.append(size)

    class FakeButton:
        def __init__(self) -> None:
            self.titles: list[str] = []

        def setTitle_(self, title: str) -> None:
            self.titles.append(title)

        def setAttributedTitle_(self, value: object) -> None:
            pass

    class FakeStatusItem:
        def __init__(self, button: FakeButton) -> None:
            self._button = button

        def button(self) -> FakeButton:
            return self._button

    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    controller = FakeController()
    button = FakeButton()
    session = menubar_state.QuotaRowState(
        title="Session",
        percent=18.5,
        percent_text="18.5% used",
        reset_text="Resets in 2h",
        color=menubar.CODEX_COLOR,
    )
    weekly = menubar_state.QuotaRowState(
        title="Weekly",
        percent=34.0,
        percent_text="34% used",
        reset_text="Resets in 6d",
        color=menubar.CODEX_COLOR,
    )
    delegate.popover_controller = controller
    delegate.popover = FakePopover()
    delegate.status_item = FakeStatusItem(button)

    delegate._applyCodexRefreshResult_(
        {
            "codex_rows": (session, weekly),
            "codex_5h_pct": 18.5,
            "codex_model": "gpt-test",
            "codex_stale": None,
        }
    )

    assert delegate.latest_state.codex_session == session
    assert delegate.latest_state.codex_weekly == weekly
    assert delegate.codex_5h_pct == 18.5
    assert delegate.codex_model == "gpt-test"
    assert controller.calls == [delegate.latest_state]
    assert button.titles[-1].endswith("18%")


def test_refresh_error_preserves_codex_quota(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    calls: list[tuple[str, bool]] = []
    session = menubar_state.QuotaRowState(
        title="Session",
        percent=1.0,
        percent_text="1% used",
        reset_text="Resets in 4h",
        color=menubar.CODEX_COLOR,
    )
    weekly = menubar_state.QuotaRowState(
        title="Weekly",
        percent=37.0,
        percent_text="37% used",
        reset_text="Resets in 5d",
        color=menubar.CODEX_COLOR,
    )
    monkeypatch.setattr(
        menubar_agy,
        "load_refresh_result",
        lambda _, __: menubar_agy.AgyRefreshResult(projection=None, hide_agy=True),
    )

    class Delegate:
        mock = False
        language = "en"
        burn_rate_trackers: dict[str, BurnRateTracker] = {}
        _history_load_error_key = None

        def _load_codex_refresh_result(self) -> dict[str, object]:
            return {
                "codex_rows": (session, weekly),
                "codex_5h_pct": 1.0,
                "codex_model": "gpt-test",
                "codex_stale": None,
            }

        def performSelectorOnMainThread_withObject_waitUntilDone_(
            self, selector: str, result: dict[str, object], wait: bool
        ) -> None:
            calls.append((selector, wait))
            captured["selector"] = selector
            captured["result"] = result
            captured["wait"] = wait

        async def _fetch(self) -> PollOutcome:
            raise RuntimeError("fetch failed")

    menubar.AppDelegate._refresh_in_background(cast(Any, Delegate()))

    result = captured["result"]
    assert isinstance(result, dict)
    state = result["state"]
    assert isinstance(state, menubar_state.PopoverState)
    assert state.codex_session == session
    assert state.codex_weekly == weekly
    assert result["codex_5h_pct"] == 1.0
    assert result["codex_model"] == "gpt-test"
    assert calls == [
        ("_applyCodexRefreshResult:", True),
        ("_applyRefreshResult:", False),
    ]


def test_refresh_worker_logs_unexpected_error(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[str] = []

    def fail(app: object, *, force_codex: bool) -> object:
        raise RuntimeError("source exploded")

    monkeypatch.setattr("menubar.refresh.load_sources", fail)

    class Delegate:
        def performSelectorOnMainThread_withObject_waitUntilDone_(
            self, selector: str, result: object, wait: bool
        ) -> None:
            calls.append(selector)

    with caplog.at_level(logging.ERROR, logger="menubar.app"):
        menubar.AppDelegate._refresh_in_background(cast(Any, Delegate()))

    assert calls == ["_clearRefreshInFlight:"]
    assert "Background refresh failed" in caplog.text
    assert "source exploded" in caplog.text


def test_refresh_error_preserves_project_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}
    session = menubar_state.QuotaRowState(
        title="Session",
        percent=1.0,
        percent_text="1% used",
        reset_text="Resets in 4h",
        color=menubar.CODEX_COLOR,
    )
    weekly = menubar_state.QuotaRowState(
        title="Weekly",
        percent=37.0,
        percent_text="37% used",
        reset_text="Resets in 5d",
        color=menubar.CODEX_COLOR,
    )
    entries = [
        history_loader.UsageEntry(
            timestamp=datetime.now(tz=UTC),
            session_id="session",
            message_id="message",
            request_id="request",
            model="gpt-5-codex",
            input_tokens=100,
            output_tokens=50,
            cache_creation_tokens=10,
            cache_read_tokens=5,
            cost_usd=0.01,
            project="Eric-Tools",
        )
    ]
    monkeypatch.setattr(
        menubar_agy,
        "load_refresh_result",
        lambda _, __: menubar_agy.AgyRefreshResult(projection=None, hide_agy=True),
    )

    class Delegate:
        mock = False
        language = "en"
        burn_rate_trackers: dict[str, BurnRateTracker] = {}
        latest_state = menubar._empty_state(language="en")
        _history_load_error_key = None

        def _load_codex_refresh_result(self) -> dict[str, object]:
            return {
                "codex_rows": (session, weekly),
                "codex_5h_pct": 1.0,
                "codex_model": "gpt-test",
                "codex_stale": None,
            }

        def _load_history_entries(self) -> list[history_loader.UsageEntry]:
            return entries

        def _project_rows(
            self,
            hours_back: int = 24,
            entries: list[history_loader.UsageEntry] | None = None,
        ) -> list[tuple[str, int, float | None]]:
            return menubar.AppDelegate._project_rows(
                cast(Any, self),
                hours_back=hours_back,
                entries=entries,
            )

        def performSelectorOnMainThread_withObject_waitUntilDone_(
            self, selector: str, result: dict[str, object], wait: bool
        ) -> None:
            captured["selector"] = selector
            captured["result"] = result
            captured["wait"] = wait

        async def _fetch(self) -> PollOutcome:
            raise RuntimeError("fetch failed")

    menubar.AppDelegate._refresh_in_background(cast(Any, Delegate()))

    result = captured["result"]
    assert isinstance(result, dict)
    state = result["state"]
    assert isinstance(state, menubar_state.PopoverState)
    assert state.projects == [("Eric-Tools", 165, 0.01)]
    assert state.projects_yesterday == []
    assert state.projects_7d == [("Eric-Tools", 165, 0.01)]
    assert state.projects_30d == [("Eric-Tools", 165, 0.01)]
    assert state.projects_all == [("Eric-Tools", 165, 0.01)]
    assert state.today_total.tokens == 165
    assert state.today_by_service == (("codex", 165),)


@pytest.mark.parametrize("agy_only", [False, True])
def test_refresh_success_builds_popover_state_and_pings_window_keeper(
    monkeypatch: pytest.MonkeyPatch,
    agy_only: bool,
) -> None:
    from panels.payload import _state_payload

    session = menubar_state.QuotaRowState(
        title="Session",
        percent=18.5,
        percent_text="18.5% used",
        reset_text="Resets in 2h",
        color=menubar.CODEX_COLOR,
    )
    weekly = menubar_state.QuotaRowState(
        title="Weekly",
        percent=34.0,
        percent_text="34% used",
        reset_text="Resets in 6d",
        color=menubar.CODEX_COLOR,
    )
    entries = [
        history_loader.UsageEntry(
            timestamp=datetime.now(tz=UTC),
            session_id="session",
            message_id="message",
            request_id="request",
            model="gpt-5-codex",
            input_tokens=100,
            output_tokens=50,
            cache_creation_tokens=10,
            cache_read_tokens=5,
            cost_usd=0.01,
            project="Eric-Tools",
        )
    ]
    now = entries[0].timestamp
    agy_entries = [
        agy_loader.AgyUsageEntry(now, "claude-sonnet", 4500, 200, 200, 100, "one", "agy"),
        agy_loader.AgyUsageEntry(now - timedelta(days=1), "gemini", 900, 0, 0, 0, "two", "agy"),
    ]
    monkeypatch.setattr(agy_loader, "load_entries", lambda **kwargs: agy_entries)
    pings: list[tuple[float, int | None, str, bool]] = []
    monkeypatch.setattr(menubar_refresh, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(menubar_refresh, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(menubar_refresh, "_hide_agy_enabled", lambda: True)
    monkeypatch.setattr(menubar_refresh, "_hide_grok_enabled", lambda: True)
    monkeypatch.setattr(menubar_refresh, "_quota_card_order", lambda: ("claude", "codex", "agy"))
    monkeypatch.setattr(
        menubar_refresh,
        "get_service_status",
        lambda config: ServiceStatus(config.service_name, False, "operational", "", "cache"),
    )
    monkeypatch.setattr(
        window_keeper,
        "maybe_ping",
        lambda reset_at, percent, source, mock: pings.append((reset_at, percent, source, mock)),
    )
    monkeypatch.setattr(agy_window_keeper, "maybe_ping", lambda *args: None)

    class Delegate:
        mock = False
        language = "en"
        latest_state = menubar_state._empty_state(language="en")
        tracker = SimpleNamespace(group=lambda history: 2)
        burn_rate_trackers = {
            "claude_session": BurnRateTracker(),
            "claude_weekly": BurnRateTracker(),
            "codex_session": BurnRateTracker(),
            "codex_weekly": BurnRateTracker(),
        }
        _history_load_error_key = None
        active_panel = None

        def _load_history_entries(
            self, *, scan: menubar_state.HistorySourceScan | None = None
        ) -> list[history_loader.UsageEntry]:
            assert scan is None
            return [] if agy_only else entries

        def _statusline_setup_available(self) -> bool:
            return False

        async def _fetch(self) -> PollOutcome:
            return PollOutcome(
                PollState.SUCCESS,
                UsageSnapshot(
                    current_percent=12,
                    current_reset_at=2_000_000_000.0,
                    weekly_percent=34,
                    weekly_reset_at=2_000_100_000.0,
                    current_status="active",
                    polled_at=1_999_990_000.0,
                ),
            )

    agy_result = menubar_agy.AgyRefreshResult(projection=None, hide_agy=True)
    grok_result = menubar_grok.GrokRefreshResult(projection=None, hide_grok=False)
    sources = menubar_refresh.RefreshSources(
        codex_result={
            "codex_rows": (session, weekly),
            "codex_5h_pct": 18.5,
            "codex_model": "gpt-test",
            "codex_stale": None,
        },
        history_scan=None,
        agy_result=agy_result,
        agy_projection=menubar_agy.fallback_projection("en"),
        grok_result=grok_result,
        grok_projection=menubar_grok.fallback_projection("en"),
        muse_result=menubar_muse.MuseRefreshResult(projection=None, hide_muse=True),
        muse_projection=menubar_muse.fallback_projection("en"),
        debug_timing=False,
    )

    result = menubar_refresh.build_result(cast(Any, Delegate()), sources)

    state = result["state"]
    assert isinstance(state, menubar_state.PopoverState)
    assert state.claude_session.percent == 12.0
    assert state.codex_session == session
    assert state.projects == ([] if agy_only else [("Eric-Tools", 165, 0.01)])
    assert state.today_total.tokens == (0 if agy_only else 165)
    assert state.yesterday_total.tokens == 0
    today = result["state"].today_total.day
    assert today == now.astimezone().date()
    payload = cast(dict[str, Any], _state_payload(state)["footer"])["today"]
    assert payload["day"] == today.isoformat()
    assert payload["shareTokensCount"] == ("5,000" if agy_only else "5,165")
    assert {row["card"]: row["tokens"] for row in payload["byService"]} == (
        {"agy": 5000} if agy_only else {"codex": 165, "agy": 5000}
    )
    assert result["codex_5h_pct"] == 18.5
    assert result["codex_model"] == "gpt-test"
    assert state.hide_grok is True
    assert pings == [(2_000_000_000.0, 12, "hook", False)]


def test_refresh_now_queues_when_refresh_is_busy() -> None:
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate._refresh_in_flight = True
    delegate._refresh_queued = False

    delegate.popover = SimpleNamespace(isVisible=lambda: False)
    delegate.refreshNow_(None)

    assert delegate._refresh_queued is True
    assert delegate.latest_state.status_text == _t(
        delegate.language, "status_text", value=_t(delegate.language, "status_refreshing")
    )


def test_apply_refresh_result_clears_busy_flag_when_ui_update_fails() -> None:
    class FailingPopover:
        def isVisible(self) -> bool:
            return False

        def setContentSizeKeepingTopLeft_(self, size: object) -> None:
            raise RuntimeError("size failed")

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.popover = FailingPopover()
    delegate._refresh_in_flight = True
    delegate._refresh_queued = False

    with pytest.raises(RuntimeError, match="size failed"):
        delegate._applyRefreshResult_({"state": menubar._empty_state(), "codex_5h_pct": None})

    assert delegate._refresh_in_flight is False
    assert delegate._refresh_queued is False


def test_switching_visible_panel_reuses_popover(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeController:
        def __init__(self) -> None:
            self.switched: list[str] = []
            self.states: list[menubar.PopoverState] = []
            self._view = SimpleNamespace(window=lambda: FakeWindow())

        def switchToPanel_(self, panel: Any) -> None:
            self.switched.append(panel.id)

        def setState_(self, state: menubar.PopoverState) -> None:
            self.states.append(state)

        def view(self) -> object:
            return self._view

    class FakeWindow:
        def __init__(self) -> None:
            self.behavior = 0

        def collectionBehavior(self) -> int:
            return self.behavior

        def setCollectionBehavior_(self, behavior: int) -> None:
            self.behavior = behavior

        def orderFront_(self, sender: object) -> None:
            pass

    class FakeButton:
        def bounds(self) -> str:
            return "button-bounds"

    class FakeStatusItem:
        def __init__(self) -> None:
            self._button = FakeButton()

        def button(self) -> FakeButton:
            return self._button

    class FakePopover:
        def __init__(self) -> None:
            self.closed = 0
            self.shown = 0
            self.sizes: list[object] = []

        def isVisible(self) -> bool:
            return True

        def close(self) -> None:
            self.closed += 1

        def setContentSizeKeepingTopLeft_(self, size: object) -> None:
            self.sizes.append(size)

        def makeKeyAndOrderFront_(self, sender: object) -> None:
            self.shown += 1

    saved: list[str] = []
    monkeypatch.setattr(menubar, "save_active_panel_id", lambda panel_id: saved.append(panel_id))

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.latest_state = menubar._empty_state(language="en")
    delegate.popover_controller = FakeController()
    delegate.popover = FakePopover()
    delegate.status_item = FakeStatusItem()

    delegate._set_active_panel_id("matrix")

    assert saved == ["matrix"]
    assert delegate.active_panel.id == "matrix"
    assert delegate.popover_controller.switched == ["matrix"]
    assert delegate.popover_controller.states == []
    assert delegate.popover.closed == 0
    assert len(delegate.popover.sizes) == 1
    assert delegate.popover.shown == 0


@pytest.mark.parametrize(
    ("action", "url"),
    [
        ("openBlog_", "https://getusage.app/zh-TW/blog/"),
    ],
)
def test_menu_link_closes_popover_then_opens_browser(
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    url: str,
) -> None:
    events: list[str] = []
    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(True, 60)
    delegate.language = "zh-CN"
    delegate.popover = SimpleNamespace(
        isVisible=lambda: True,
        close=lambda: events.append("close"),
    )
    monkeypatch.setattr("menubar.app.webbrowser.open", lambda url: events.append(url))

    getattr(delegate, action)(object())

    assert events == ["close", url]
    assert delegate._switch_menu_action_taken is True


def test_state_from_outcome_replaces_claude_reset_with_warning(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "zh-TW"
    monkeypatch.setattr("time.time", lambda: 1_600.0)
    delegate.burn_rate_trackers["claude_session"].record(1_000.0, 72.0)
    delegate.burn_rate_trackers["claude_session"].record(1_150.0, 74.5)
    delegate.burn_rate_trackers["claude_session"].record(1_300.0, 77.0)
    delegate.burn_rate_trackers["claude_session"].record(1_450.0, 79.5)
    delegate.burn_rate_trackers["claude_session"].record(1_600.0, 82.0)

    outcome = PollOutcome(
        state=PollState.SUCCESS,
        snapshot=UsageSnapshot(
            current_percent=82,
            current_reset_at=1_600.0 + (51 * 60),
            weekly_percent=20,
            weekly_reset_at=1_600.0 + (2 * 86400),
            current_status="ok",
            polled_at=1_600.0,
        ),
    )

    state = _build_popover_state(delegate, outcome, _codex_rows(delegate)[0])

    assert state.claude_session.warning is True
    assert state.claude_session.reset_text == "⚠ 照目前速度 18分鐘後用完 · 重置 51分鐘"


def test_codex_rows_ignores_invalid_stale_timestamp(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    monkeypatch.setattr("time.time", lambda: 1_700_000_000.0)
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=12.0,
            five_hour_resets_at=1_700_003_600.0,
            seven_day_pct=34.0,
            seven_day_resets_at=1_700_086_400.0,
            model="gpt-test",
            updated_at="not-a-timestamp",
        ),
    )

    rows, codex_5h_pct, model, stale, _credits = _codex_rows(delegate)

    assert rows[0].available is True
    assert codex_5h_pct == 12
    assert model == "gpt-test"
    assert stale is None


def test_codex_window_label_key_maps_window_to_label() -> None:
    assert menubar_state._codex_window_label_key(300.0) == "session_label"
    assert menubar_state._codex_window_label_key(10080.0) == "weekly_label"
    assert menubar_state._codex_window_label_key(43200.0) == "monthly_label"
    assert menubar_state._codex_window_label_key(None) is None


def test_codex_rows_free_plan_labels_window_as_monthly(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "en"
    monkeypatch.setattr("time.time", lambda: 1_700_000_000.0)
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=100.0,
            five_hour_resets_at=1_702_000_000.0,
            seven_day_pct=None,
            seven_day_resets_at=None,
            five_hour_window_minutes=43200.0,
            seven_day_window_minutes=None,
            model="gpt-5",
            updated_at="2026-06-23T15:16:48+00:00",
        ),
    )

    rows, _codex_5h_pct, _model, _stale, _credits = _codex_rows(delegate)

    # 30-day window must read as "Monthly", not the hard-coded "Session".
    assert rows[0].title == "Monthly"
    assert rows[0].available is True
    # Free plan has no weekly window — second row stays blank, not "Weekly".
    assert rows[1].title == ""
    assert rows[1].available is False


def test_codex_rows_show_expired_windows_as_reset(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "en"
    monkeypatch.setattr("time.time", lambda: 1_700_000_000.0)
    # codex_loader reports a window past its reset as 0% with no reset time.
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=0.0,
            five_hour_resets_at=None,
            seven_day_pct=0.0,
            seven_day_resets_at=None,
            five_hour_window_minutes=300.0,
            seven_day_window_minutes=10080.0,
            model="gpt-5",
            updated_at="2026-06-23T15:16:48+00:00",
        ),
    )

    rows, _codex_5h_pct, _model, _stale, _credits = _codex_rows(delegate)

    for row in rows:
        assert row.available is True
        assert row.reset_done is True
        assert row.display_percent == 0.0
        assert row.percent_text == _t("en", "percent_used", value="0")
        assert row.reset_text == _t("en", "reset_done")
    assert notifications.quota_reading(rows[0]) == (None, True)


def test_codex_rows_keep_unknown_nonzero_window_missing(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "en"
    monkeypatch.setattr("time.time", lambda: 1_700_000_000.0)
    monkeypatch.setattr(
        codex_loader,
        "load_rate_limits",
        lambda: codex_loader.CodexRateLimits(
            five_hour_pct=40.0,
            five_hour_resets_at=None,
            seven_day_pct=12.0,
            seven_day_resets_at=1_700_100_000.0,
            five_hour_window_minutes=300.0,
            seven_day_window_minutes=10080.0,
            model="gpt-5",
            updated_at="2026-06-23T15:16:48+00:00",
        ),
    )

    rows, _codex_5h_pct, _model, _stale, _credits = _codex_rows(delegate)

    # Only the loader's expired-window marker (0% with no reset) reads as reset.
    assert rows[0].available is False
    assert rows[0].reset_done is False
    assert rows[1].reset_done is False


def test_state_from_outcome_keeps_reset_when_burn_rate_is_not_positive(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "zh-TW"
    monkeypatch.setattr("time.time", lambda: 1_600.0)
    delegate.burn_rate_trackers["claude_session"].record(1_000.0, 82.0)
    delegate.burn_rate_trackers["claude_session"].record(1_150.0, 79.0)
    delegate.burn_rate_trackers["claude_session"].record(1_300.0, 76.0)
    delegate.burn_rate_trackers["claude_session"].record(1_450.0, 73.0)
    delegate.burn_rate_trackers["claude_session"].record(1_600.0, 70.0)

    outcome = PollOutcome(
        state=PollState.SUCCESS,
        snapshot=UsageSnapshot(
            current_percent=70,
            current_reset_at=1_600.0 + (51 * 60),
            weekly_percent=20,
            weekly_reset_at=1_600.0 + (2 * 86400),
            current_status="ok",
            polled_at=1_600.0,
        ),
    )

    state = _build_popover_state(delegate, outcome, _codex_rows(delegate)[0])

    assert state.claude_session.warning is False
    assert state.claude_session.reset_text == "重置 51分鐘"


def test_state_from_outcome_translates_awaiting_rate_limits_message(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "zh-TW"
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)

    state = _build_popover_state(
        delegate,
        PollOutcome(state=PollState.LOADING, message="awaiting_rate_limits"),
        _codex_rows(delegate)[0],
    )

    assert state.status_text == "狀態：請對 Claude Code 發送一句訊息以同步配額"


def test_popover_state_only_knows_services_with_a_status(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)
    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        (
            ServiceStatus("Claude", False, "unknown", "", "fetched"),
            ServiceStatus("Codex", False, "operational", "", "fetched"),
        ),
    )

    assert state.service_alerts == ()
    assert state.service_alert_cards == ()
    assert state.service_known_cards == ("codex",)
    assert state.service_operational_cards == ("codex",)


def test_popover_state_excludes_suppressed_degraded_service_from_operational_cards(
    monkeypatch: pytest.MonkeyPatch, state_delegate: menubar.AppDelegate
) -> None:
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)
    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        (
            ServiceStatus("Claude", False, "degraded_performance", "suppressed", "cache"),
            ServiceStatus("Codex", False, "operational", "", "fetched"),
        ),
    )

    assert state.service_alerts == ()
    assert state.service_alert_cards == ()
    assert state.service_known_cards == ("claude", "codex")
    assert state.service_operational_cards == ("codex",)


def test_popover_state_excludes_hidden_operational_service_from_operational_cards(
    monkeypatch: pytest.MonkeyPatch, state_delegate: menubar.AppDelegate
) -> None:
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: True)
    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)
    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        (
            ServiceStatus("Claude", False, "operational", "", "fetched"),
            ServiceStatus("Codex", False, "operational", "", "fetched"),
        ),
    )

    assert state.service_operational_cards == ("codex",)


@pytest.mark.parametrize("history_error", [None, {"reasonText": "Can't read history"}])
def test_popover_state_marks_totals_ready_only_without_history_error(
    state_delegate: menubar.AppDelegate,
    history_error: menubar_state.HistoryLoadErrorState | None,
) -> None:
    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        history_error=history_error,
    )

    assert state.totals_ready is (history_error is None)


def test_popover_state_translates_multiple_service_alerts(
    state_delegate: menubar.AppDelegate,
) -> None:
    state_delegate.language = "en"
    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        (
            ServiceStatus(
                service_name="Claude",
                is_abnormal=True,
                status="degraded_performance",
                description="for logs only",
                source="fetched",
            ),
            ServiceStatus(
                service_name="Codex",
                is_abnormal=True,
                status="partial_outage",
                description="for logs only",
                source="fetched",
            ),
        ),
    )

    assert state.service_alerts == (
        "⚠ Claude service issue: Degraded performance",
        "⚠ Codex service issue: Partial outage",
    )
    assert state.service_alert_cards == ("claude", "codex")
    assert state.service_known_cards == ("claude", "codex")


def test_popover_state_hides_service_alert_for_hidden_tool(
    monkeypatch: pytest.MonkeyPatch, state_delegate: menubar.AppDelegate
) -> None:
    state_delegate.language = "en"
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: True)
    monkeypatch.setattr(menubar, "_hide_codex_enabled", lambda: False)

    state = _build_popover_state(
        state_delegate,
        PollOutcome(state=PollState.LOADING),
        _codex_rows(state_delegate)[0],
        (
            ServiceStatus("Claude", True, "major_outage", "for logs only", "fetched"),
            ServiceStatus("Codex", True, "major_outage", "for logs only", "fetched"),
        ),
    )

    assert state.service_alerts == ("⚠ Codex service issue: Major outage",)
    assert state.service_alert_cards == ("codex",)
    assert state.service_known_cards == ("codex",)


def test_state_from_outcome_translates_hook_broken_message(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "en"
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)

    state = _build_popover_state(
        delegate,
        PollOutcome(
            state=PollState.SUCCESS,
            message="hook_broken_restart",
            snapshot=UsageSnapshot(
                current_percent=70,
                current_reset_at=1_600.0 + (51 * 60),
                weekly_percent=20,
                weekly_reset_at=1_600.0 + (2 * 86400),
                current_status="ok",
                polled_at=1_600.0,
            ),
        ),
        _codex_rows(delegate)[0],
    )

    assert (
        state.status_text == "Status: ⚠ Status line hook is not running. Restart Claude Code once."
    )
    assert state.status_long is True


def test_state_from_normal_hook_success_has_short_status(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)

    state = _build_popover_state(
        delegate,
        PollOutcome(
            state=PollState.SUCCESS,
            snapshot=UsageSnapshot(
                current_percent=70,
                current_reset_at=1_600.0 + (51 * 60),
                weekly_percent=20,
                weekly_reset_at=1_600.0 + (2 * 86400),
                current_status="ok",
                polled_at=1_600.0,
                data_source="hook",
            ),
        ),
        _codex_rows(delegate)[0],
    )

    assert state.status_long is False


def test_state_from_outcome_hides_setup_button_when_no_statusline_target_exists(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    monkeypatch.setattr(delegate, "_statusline_setup_available", lambda: False)

    state = _build_popover_state(
        delegate,
        PollOutcome(state=PollState.TOKEN_ERROR, message="missing"),
        _codex_rows(delegate)[0],
    )

    assert state.show_install_button is False


def test_state_from_outcome_hides_claude_error_and_setup_button(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    delegate.language = "zh-TW"
    monkeypatch.setattr(delegate, "_statusline_setup_available", lambda: True)
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: True)

    state = _build_popover_state(
        delegate,
        PollOutcome(state=PollState.TOKEN_ERROR, message="missing"),
        _codex_rows(delegate)[0],
    )

    assert state.show_install_button is False
    assert "--setup" not in state.status_text
    assert state.status_text == "狀態：✓ 已同步"


def test_state_from_outcome_shows_setup_button_for_codex_only(
    monkeypatch: pytest.MonkeyPatch,
    state_delegate: menubar.AppDelegate,
) -> None:
    delegate = state_delegate
    monkeypatch.setattr(delegate, "_statusline_setup_available", lambda: True)
    monkeypatch.setattr(menubar, "_hide_claude_enabled", lambda: False)

    state = _build_popover_state(
        delegate,
        PollOutcome(state=PollState.TOKEN_ERROR, message="missing"),
        _codex_rows(delegate)[0],
    )

    assert state.show_install_button is True


def test_reset_title_keeps_notification_values(monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    state = menubar._empty_state("en")
    row = menubar._quota_row("Session", 100.0, 999.0, 1000.0, menubar.CLAUDE_COLOR)
    state.claude_session = state.codex_session = state.agy_session = state.grok_weekly = row
    state.hide_claude = state.hide_codex = state.hide_agy = state.hide_grok = False
    app = SimpleNamespace(codex_5h_pct=100.0, _menubar_text_cache={})
    assert menubar_title._compose_title(app, state) == "0% · 0% · 0%"
    texts: list[str] = []
    original_text_string = menubar_title._menubar_text_string

    def record_text(app: Any, text: str) -> Any:
        texts.append(text)
        return original_text_string(app, text)

    monkeypatch.setattr(menubar_title, "_menubar_text_string", record_text)
    menubar_title._menubar_attributed_title(app, state)
    assert texts.count(" 0%") == 3
    state.claude_session = menubar._missing_row("Session", menubar.CLAUDE_COLOR)
    state.codex_session = menubar._missing_row("", menubar.CODEX_COLOR)
    state.codex_weekly = row
    state.hide_claude = state.hide_agy = state.hide_grok = True
    assert menubar_title._compose_title(app, state) == "0%"
    assert row.percent == 100.0


@pytest.mark.skipif(sys.platform != "darwin", reason="update app requires AppKit")
@pytest.mark.parametrize("outcome", [False, True, RuntimeError("failed")])
def test_poll_tick_rechecks_without_startup_maintenance(
    monkeypatch: pytest.MonkeyPatch, outcome: bool | Exception
) -> None:
    now = [100.0]
    calls: list[dict[str, bool]] = []
    cleared: list[bool] = []

    def check(**kwargs: bool) -> bool:
        calls.append(kwargs)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def start(target: Any, args: tuple[Any, ...]) -> None:
        with suppress(RuntimeError):
            target(*args)

    app = SimpleNamespace(
        _auto_check_schedule=AutoCheckSchedule(), _check_update_in_background=check
    )
    monkeypatch.setattr("menubar.update.time.time", lambda: now[0])
    monkeypatch.setattr(menubar_update, "clear_stale_update_cache", lambda: cleared.append(True))
    monkeypatch.setattr(
        menubar_update,
        "maybe_check_update_in_background",
        lambda *a: pytest.fail("poll must not run startup maintenance"),
    )
    monkeypatch.setattr(
        "menubar.update.threading.Thread",
        lambda *, target, args, daemon: SimpleNamespace(start=lambda: start(target, args)),
    )
    menubar_update.on_poll_tick(cast(Any, app))
    now[0] += 3599
    menubar_update.on_poll_tick(cast(Any, app))
    assert len(calls) == 1
    now[0] += 1
    menubar_update.on_poll_tick(cast(Any, app))
    assert calls == [{}] * 2
    assert len(cleared) == 3
    assert app._auto_check_schedule._failures == (0 if outcome is False else 2)


@pytest.mark.parametrize(
    ("ok", "enabled", "key"),
    [
        (True, True, "quota_aware_enabled_msg"),
        (True, False, "quota_aware_disabled_msg"),
        (False, False, "quota_aware_action_failed"),
    ],
)
def test_quota_aware_completion_alert(
    monkeypatch: pytest.MonkeyPatch, ok: bool, enabled: bool, key: str
) -> None:
    messages: list[str] = []
    details: list[str] = []
    completed: list[str] = []
    alert = SimpleNamespace(
        setMessageText_=messages.append,
        setInformativeText_=details.append,
        runModal=lambda: completed.append("alert"),
    )
    monkeypatch.setattr(menubar_actions, "_make_alert", lambda: alert)
    target = menubar_actions.QuotaAwareMenuTarget.alloc().init()
    target.app = cast(
        Any, SimpleNamespace(language="en", _refresh=lambda: completed.append("refresh"))
    )
    target._finishQuotaAware_({"ok": ok, "enabled": enabled, "output": "failure details"})
    assert messages == [_t("en", key)]
    assert details == ([] if ok else ["failure details"])
    assert completed == ["alert", "refresh"]


def test_hiding_panel_evicts_inactive_views_via_existing_teardown() -> None:
    from unittest.mock import Mock

    controller = menubar_popover.PopoverViewController.alloc().init()
    controller.panel = SimpleNamespace(id="current")
    views = {name: Mock() for name in ("current", "old", "older")}
    overlays = {name: Mock() for name in views}
    controller.panel_views = dict(views)
    controller.panel_lru = list(views)
    controller.panel_scales = {name: (1.0, 100.0) for name in views}
    controller.transition_overlays = dict(overlays)
    controller.pending_panel_evictions = {"old"}
    controller.evictInactivePanelViews()
    assert controller.panel_views == {"current": views["current"]}
    assert controller.panel_lru == ["current"]
    assert controller.panel_scales == {"current": (1.0, 100.0)}
    assert controller.transition_overlays == {"current": overlays["current"]}
    assert controller.pending_panel_evictions == set()
    for name in ("old", "older"):
        views[name].teardown.assert_called_once_with()
        views[name].removeFromSuperview.assert_called_once_with()
        overlays[name].removeFromSuperview.assert_called_once_with()
    views["current"].teardown.assert_not_called()
    views["current"].removeFromSuperview.assert_not_called()
    # An already scheduled eviction and a second close must be harmless.
    controller.evictPanelViewForId_("old")
    controller.evictInactivePanelViews()
    views["old"].teardown.assert_called_once_with()


def test_panel_window_hide_prunes_cache_and_keeps_slow_poll() -> None:
    from unittest.mock import Mock

    controller = SimpleNamespace(evictInactivePanelViews=Mock(), activity=Mock())
    reschedule = Mock()
    delegate = SimpleNamespace(
        popover_controller=controller,
        interval=60,
        _reschedule_poll_timer=reschedule,
        _panel_window_is_visible=lambda: False,
        latest_state=menubar._empty_state(),
        codex_5h_pct=None,
    )
    menubar.AppDelegate._panel_window_did_hide(cast(Any, delegate))
    controller.activity.stop.assert_called_once_with()
    controller.evictInactivePanelViews.assert_called_once_with()
    reschedule.assert_called_once_with(300.0)


@pytest.mark.parametrize(
    "hidden,percent,reset,expected",
    [
        (False, 31.0, False, "47% · 31%"),
        (True, 31.0, False, "47%"),
        (False, None, False, "47%"),
        (False, 31.0, True, "47% · 0%"),
    ],
)
def test_muse_menubar_title_and_icon_follow_grok(
    monkeypatch: pytest.MonkeyPatch,
    hidden: bool,
    percent: float | None,
    reset: bool,
    expected: str,
) -> None:
    state = menubar._empty_state("en")
    state.hide_claude = state.hide_codex = state.hide_agy = True
    state.hide_grok = False
    state.grok_weekly.percent = 47
    state.hide_muse = hidden
    state.muse_session.percent = percent
    state.muse_session.reset_done = reset
    app = SimpleNamespace(codex_5h_pct=None, _menubar_text_cache={})
    assert menubar_title._compose_title(app, state) == expected
    icons: list[str] = []

    def icon(name: str) -> Any:
        icons.append(name)
        return None

    monkeypatch.setattr(menubar_title, "_grok_menubar_icon", lambda: icon("grok"))
    monkeypatch.setattr(menubar_title, "_muse_menubar_icon", lambda: icon("muse"))
    menubar_title._menubar_attributed_title(app, state)
    assert icons == (["grok", "muse"] if not hidden and percent is not None else ["grok"])


@pytest.mark.parametrize("fetch_fails", [False, True])
@pytest.mark.parametrize("hide_preference", [False, True])
def test_refresh_preserves_muse_on_success_and_fetch_error(
    monkeypatch: pytest.MonkeyPatch,
    fetch_fails: bool,
    hide_preference: bool,
) -> None:
    from types import SimpleNamespace

    from loaders.claude_usage import PollOutcome, PollState
    from menubar import agy, grok, muse, refresh, state
    from tests.test_muse_quota_probe import quota

    projection = muse.project_quota(quota(), "en", 2801, latest_session=1001)
    assert projection is not None
    monkeypatch.setattr(refresh, "_hide_muse_enabled", lambda: hide_preference)
    monkeypatch.setattr(
        refresh,
        "get_service_status",
        lambda config: ServiceStatus(config.service_name, False, "operational", "", "cache"),
    )
    monkeypatch.setattr("quota.codex_window_keeper.maybe_ping", lambda _mock: None)
    monkeypatch.setattr("quota.agy_window_keeper.maybe_ping", lambda *_args: None)

    async def fetch() -> PollOutcome:
        if fetch_fails:
            raise OSError("fetch failed")
        return PollOutcome(PollState.LOADING)

    missing = state._missing_row("Session", state.CODEX_COLOR)
    app = SimpleNamespace(
        language="en",
        mock=True,
        latest_state=state._empty_state("en"),
        _load_history_entries=lambda: [],
        _project_rows=lambda **_kwargs: [],
        _fetch=fetch,
        _statusline_setup_available=lambda: False,
        tracker=SimpleNamespace(group=lambda history: 0),
        burn_rate_trackers={},
        _history_load_error_key=None,
    )
    sources = refresh.RefreshSources(
        codex_result={"codex_rows": (missing, missing), "codex_5h_pct": None},
        history_scan=None,
        agy_result=agy.AgyRefreshResult(None, True),
        agy_projection=agy.fallback_projection("en"),
        grok_result=grok.GrokRefreshResult(None, True),
        grok_projection=grok.fallback_projection("en"),
        debug_timing=False,
        muse_result=muse.MuseRefreshResult(projection, False),
        muse_projection=projection,
    )
    result = refresh.build_result(app, sources)["state"]
    assert result.muse_session == projection.session
    assert result.muse_weekly == projection.weekly
    assert result.muse_stale == projection.stale
    assert result.hide_muse is hide_preference

    if fetch_fails:
        assert "OSError" in result.status_text
    else:
        assert result.status_text == _t("en", "status_text", value=_t("en", "status_no_data"))


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0m"),
        (59, "1m"),
        (60, "1m"),
        (3599, "1h0m"),
        (3600, "1h0m"),
        (10500, "2h55m"),
        (86400, "1d0h"),
        (273000, "3d3h"),
        (274200, "3d4h"),
    ],
)
def test_menubar_countdown_format(seconds: float, expected: str) -> None:
    assert menubar_title._format_countdown(seconds) == expected


@pytest.mark.parametrize("tool", ["claude", "codex", "agy", "grok", "muse"])
@pytest.mark.parametrize(
    ("session_pct", "session_reset", "weekly_pct", "weekly_reset", "expected"),
    [
        (100, 10500, 30, None, "2h55m"),
        (30, None, 100, 274200, "3d4h"),
        (100, 10500, 100, 274200, "3d4h"),
        (100, None, 30, None, "100%"),
        (100, 0, 30, None, "100%"),
        (100, -60, 30, None, "100%"),
        (100, 10500, 100, None, "100%"),
        (100, 10500, 100, 0, "100%"),
        (30, None, 99, 10500, "30%"),
    ],
)
def test_menubar_tool_countdown(
    monkeypatch: pytest.MonkeyPatch,
    tool: str,
    session_pct: float,
    session_reset: float | None,
    weekly_pct: float,
    weekly_reset: float | None,
    expected: str,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    state = menubar._empty_state()
    for name in ("claude", "codex", "agy", "grok", "muse"):
        setattr(state, f"hide_{name}", name != tool)
    now = 1000000.0
    if tool == "grok":
        # Grok has only a weekly row; exercise the session cases on that row.
        rows = [(state.grok_weekly, session_pct, session_reset)]
        expected = "2h55m" if session_pct >= 100 and session_reset == 10500 else f"{session_pct}%"
    else:
        rows = [
            (getattr(state, f"{tool}_session"), session_pct, session_reset),
            (getattr(state, f"{tool}_weekly"), weekly_pct, weekly_reset),
        ]
    for row, percent, reset in rows:
        row.percent = percent
        row.reset_done = False
        row.resets_at = None if reset is None else now + reset
    app = cast(Any, SimpleNamespace(codex_5h_pct=session_pct))
    assert [text for _icon, text in menubar_title._menubar_items(app, state, now)] == [expected]


@pytest.mark.parametrize(
    ("visible", "reset", "interval", "expected"),
    [
        (False, 10500, 60, 60),
        (False, None, 60, 300),
        (False, 0, 60, 300),
        (True, None, 60, 60),
        (False, None, 600, 600),
    ],
)
def test_menubar_poll_interval(
    monkeypatch: pytest.MonkeyPatch,
    visible: bool,
    reset: float | None,
    interval: float,
    expected: float,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    monkeypatch.setattr(time, "time", lambda: 1000000.0)
    state = menubar._empty_state()
    state.claude_session.percent = 100
    state.claude_session.resets_at = None if reset is None else 1000000.0 + reset
    app = cast(
        Any,
        SimpleNamespace(
            codex_5h_pct=None,
            interval=interval,
            _panel_window_is_visible=lambda: visible,
        ),
    )
    assert menubar_title.menubar_poll_interval(app, state) == expected
    state.hide_claude = True
    if not visible:
        assert menubar_title.menubar_poll_interval(app, state) == max(interval, 300)


@pytest.mark.parametrize("age_minutes", [0, 10])
def test_agy_projection_shows_recovery_countdown_and_short_poll(
    monkeypatch: pytest.MonkeyPatch, age_minutes: int
) -> None:
    from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow

    now = 1_800_000_000.0
    monkeypatch.setattr(time, "time", lambda: now)
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    quota = AgyQuotaResult(
        groups=[
            AgyQuotaGroup(
                name="GEMINI MODELS",
                models=["gemini"],
                five_hour=AgyQuotaWindow(0, None, 90 + age_minutes),
                weekly=AgyQuotaWindow(90, None, 1440),
            )
        ],
        fetched_at=datetime.fromtimestamp(now - age_minutes * 60, UTC).isoformat(),
    )
    projection = menubar_agy.project_quota(quota, "en", now=now)
    assert projection is not None
    state = menubar._empty_state()
    for tool in ("claude", "codex", "grok", "muse"):
        setattr(state, f"hide_{tool}", True)
    state.hide_agy = False
    state.agy_session = projection.session
    state.agy_weekly = projection.weekly
    app = cast(
        Any,
        SimpleNamespace(codex_5h_pct=None, interval=60, _panel_window_is_visible=lambda: False),
    )
    assert projection.session.resets_at == now + 5400
    assert [text for _icon, text in menubar_title._menubar_items(app, state, now)] == ["1h30m"]
    assert menubar_title.menubar_poll_interval(app, state) == 60


@pytest.mark.parametrize(("weekly_pct", "expected"), [(42.0, "42%"), (None, "--")])
def test_menubar_claude_weekly_only_plan_shows_the_weekly_quota(
    monkeypatch: pytest.MonkeyPatch, weekly_pct: float | None, expected: str
) -> None:
    # Weekly-only plans have no 5-hour window; show the weekly row as Codex does.
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    state = menubar._empty_state()
    state.hide_codex = True
    state.claude_session.percent = None
    state.claude_weekly.percent = weekly_pct
    app = cast(Any, SimpleNamespace(codex_5h_pct=None))
    assert [text for _icon, text in menubar_title._menubar_items(app, state, 1000000)] == [expected]


def test_menubar_countdown_ranks_as_full_and_preserves_codex_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(menubar, "_load_preferences", lambda: {})
    state = menubar._empty_state()
    state.claude_session.percent = 30
    state.claude_weekly.percent = 100
    state.claude_weekly.resets_at = 1010500.0
    state.codex_session.percent = 80
    state.agy_session.percent = 60
    state.muse_session.percent = 50
    state.hide_agy = state.hide_muse = False
    app = cast(Any, SimpleNamespace(codex_5h_pct=40))
    assert [text for _icon, text in menubar_title._menubar_items(app, state, 1000000)] == [
        "2h55m",
        "60%",
        "50%",
    ]
    state.hide_agy = state.hide_muse = True
    assert [text for _icon, text in menubar_title._menubar_items(app, state, 1000000)] == [
        "2h55m",
        "40%",
    ]


@pytest.mark.parametrize("content", ["{broken JSON", "[]"])
@pytest.mark.parametrize("debug", ["0", "1"])
def test_forwarder_prompt_skips_invalid_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    content: str,
    debug: str,
) -> None:
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    settings.write_text(content)
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings)
    monkeypatch.setenv("USAGE_DEBUG", debug)

    def unexpected_present(*args: Any, **kwargs: Any) -> None:
        pytest.fail("invalid settings must skip the prompt")

    monkeypatch.setattr("menubar.notice_panel.present", unexpected_present)
    monkeypatch.setattr(
        "PyObjCTools.AppHelper.callAfter",
        lambda func, *args, **kwargs: func(*args, **kwargs),
    )
    menubar_actions.show_forwarder_mode_prompt_if_needed("en")

    assert settings.read_text() == content
    assert ("forwarder prompt check failed" in caplog.text) == (debug == "1")


@pytest.mark.parametrize("content", ["{broken JSON", "[]"])
def test_main_reaches_menubar_with_invalid_claude_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    content: str,
) -> None:
    import main
    from installer import setup_hook
    from usage_common import usage_dir_sweeper

    settings = tmp_path / "settings.json"
    settings.write_text(content)
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(main, "PREFERENCES_FILE", tmp_path / "preferences.json")
    monkeypatch.setattr(usage_dir_sweeper, "sweep_stale_temp_files", lambda: None)
    monkeypatch.setattr(sys, "argv", ["usage"])
    calls: list[dict[str, object]] = []
    fake_menubar = SimpleNamespace(
        show_forwarder_mode_prompt_if_needed=menubar_actions.show_forwarder_mode_prompt_if_needed,
        run_app=lambda **kwargs: calls.append(kwargs),
    )
    monkeypatch.setattr(main, "_import_module_with_oserror_retry", lambda name: fake_menubar)

    main.main()

    assert len(calls) == 1
    assert settings.read_text() == content


@pytest.mark.parametrize("result", [1000, 1001])
def test_forwarder_prompt_survives_settings_corrupted_during_alert(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    result: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from installer import setup_hook

    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo external"}}))
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings)
    monkeypatch.setattr(setup_hook, "_migrate_from_legacy_usage", lambda: None)
    monkeypatch.setenv("USAGE_DEBUG", "1")

    recorded: list[tuple[str, str, list[str], Any, int | None]] = []
    dismissed_before_corrupt: list[bool] = []

    def fake_present(
        title: str,
        body: str,
        buttons: Any,
        on_choice: Any = None,
        cancel: int | None = None,
    ) -> None:
        recorded.append((title, body, list(buttons), on_choice, cancel))
        before = json.loads(settings.read_text(encoding="utf-8"))
        dismissed_before_corrupt.append(
            before.get(setup_hook.BACKUP_KEY, {}).get("forwarderModePromptDismissed") is True
        )
        settings.write_text("{broken JSON")
        if on_choice is not None:
            on_choice(result)

    monkeypatch.setattr("menubar.notice_panel.present", fake_present)
    monkeypatch.setattr(
        "PyObjCTools.AppHelper.callAfter",
        lambda func, *args, **kwargs: func(*args, **kwargs),
    )

    menubar_actions.show_forwarder_mode_prompt_if_needed("en")

    assert len(recorded) == 1
    assert dismissed_before_corrupt == [True]
    assert settings.read_text() == "{broken JSON"
    assert ("forwarder setup failed" in caplog.text) == (result == 1000)


def test_button_title_refreshes_icons_when_top_providers_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from dataclasses import replace

    def quota(percent: int) -> menubar_state.QuotaRowState:
        return menubar_state._quota_row(
            "Session", percent, time.time() + 3600, time.time(), menubar_state.CLAUDE_COLOR
        )

    state = replace(
        menubar._empty_state(language="en"),
        hide_claude=False,
        hide_codex=False,
        hide_agy=False,
        hide_grok=False,
        hide_muse=True,
        claude_session=quota(50),
        codex_session=quota(40),
        agy_session=quota(30),
        grok_weekly=quota(20),
    )
    plain: list[str] = []
    drawn: list[object] = []
    button = SimpleNamespace(setTitle_=plain.append, setAttributedTitle_=drawn.append)
    app = SimpleNamespace(
        interval=60,
        codex_5h_pct=40,
        _last_button_title_key=None,
        _last_plain_title_key=None,
        status_item=SimpleNamespace(button=lambda: button),
        _panel_window_is_visible=lambda: False,
        _reschedule_poll_timer=lambda interval: None,
    )
    monkeypatch.setattr(
        menubar_title,
        "_menubar_attributed_title",
        lambda app, state: menubar_title._menubar_items(app, state),
    )
    menubar_title._set_button_title(app, state)
    state = replace(state, agy_session=quota(0), grok_weekly=quota(30))
    menubar_title._set_button_title(app, state)
    menubar_title._set_button_title(app, state)

    assert plain == ["50% · 40% · 30%"]
    assert len(drawn) == 2
    assert drawn[0] == [
        (menubar_chrome._claude_menubar_icon, "50%"),
        (menubar_chrome._codex_menubar_icon, "40%"),
        (menubar_chrome._agy_menubar_icon, "30%"),
    ]
    assert drawn[1] == [
        (menubar_chrome._claude_menubar_icon, "50%"),
        (menubar_chrome._codex_menubar_icon, "40%"),
        (menubar_chrome._grok_menubar_icon, "30%"),
    ]


@pytest.mark.parametrize("has_backup", [False, True])
def test_external_statusline_toggle_installs_without_losing_backup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, has_backup: bool
) -> None:
    from installer import setup_hook

    settings_path = tmp_path / "settings.json"
    external = {"type": "command", "command": "custom-command"}
    backup = {"type": "command", "command": "older-command"}
    settings: dict[str, Any] = {"statusLine": external}
    if has_backup:
        settings["usage"] = {"previousStatusLine": backup}
    settings_path.write_text(json.dumps(settings), encoding="utf-8")
    monkeypatch.setattr(statusline_settings, "_claude_settings_path", lambda: settings_path)
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings_path)
    monkeypatch.setattr(statusline_settings, "_sync_agy_statusline", lambda enable: None)
    monkeypatch.setattr(statusline_settings, "_sync_grok_statusline", lambda enable: None)
    monkeypatch.setattr(setup_hook, "is_agy_setup", lambda: False)
    monkeypatch.setattr(setup_hook, "_copy_hook_script", lambda: None)
    monkeypatch.setattr(setup_hook, "_copy_forwarder_script", lambda: None)
    calls = []

    def install() -> int:
        calls.append("install")
        setup_hook._install_forwarder(setup_hook._load_settings())
        return 0

    monkeypatch.setattr(setup_hook, "setup", install)
    assert statusline_settings._toggle_statusline_settings() == ("install", 0)
    assert calls == ["install"]
    saved = json.loads(settings_path.read_text(encoding="utf-8"))
    assert saved["usage"]["previousStatusLine"] == (backup if has_backup else external)
    assert setup_hook._detect_current_state(saved) == "us-forwarder"
    assert statusline_settings._statusline_enabled() is True


@pytest.mark.parametrize("action", ["install", "toggle", "uninstall"])
@pytest.mark.parametrize("code", [0, 1])
def test_statusline_action_reports_return_code(
    monkeypatch: pytest.MonkeyPatch, action: str, code: int
) -> None:
    results = []
    delegate = SimpleNamespace(
        performSelectorOnMainThread_withObject_waitUntilDone_=lambda *args: results.append(args)
    )
    monkeypatch.setattr(menubar_actions, "_enable_statusline_settings", lambda: code)
    monkeypatch.setattr(menubar_actions, "_disable_statusline_settings", lambda: code)
    monkeypatch.setattr(menubar_actions, "_toggle_statusline_settings", lambda: ("install", code))
    menubar_actions.statusline_action_in_background(delegate, action)
    assert results[0][0] == "_finishStatuslineAction:"
    assert results[0][1]["ok"] is (code == 0)


@pytest.mark.parametrize("code", [0, 1])
def test_install_hook_also_sets_up_agy_and_grok_status_lines(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    from installer import session_hooks, setup_hook, statusline_settings

    calls: list[str] = []
    results = []
    delegate = SimpleNamespace(
        performSelectorOnMainThread_withObject_waitUntilDone_=lambda *args: results.append(args)
    )
    monkeypatch.setattr(setup_hook, "setup", lambda: code)
    monkeypatch.setattr(
        session_hooks, "_migrate_bundled_python_commands_if_needed", lambda: calls.append("migrate")
    )
    monkeypatch.setattr(
        statusline_settings, "_sync_agy_statusline", lambda enable: calls.append(f"agy:{enable}")
    )
    monkeypatch.setattr(
        statusline_settings, "_sync_grok_statusline", lambda enable: calls.append(f"grok:{enable}")
    )
    monkeypatch.setattr(
        statusline_settings, "_sync_codex_provider", lambda enable: calls.append(f"codex:{enable}")
    )
    menubar_actions.install_hook_in_background(delegate)
    assert calls == (["migrate", "agy:True", "grok:True", "codex:True"] if code == 0 else [])
    assert results[0][0] == "_finishHookInstall:"
    assert results[0][1]["success"] is (code == 0)


def test_statusline_failure_shows_existing_alert(monkeypatch: pytest.MonkeyPatch) -> None:
    messages: list[str] = []
    alert = SimpleNamespace(
        setMessageText_=messages.append,
        setInformativeText_=lambda text: None,
        runModal=lambda: messages.append("shown"),
    )
    monkeypatch.setattr(menubar, "_make_alert", lambda: alert)
    delegate = menubar.AppDelegate.alloc().init()
    delegate.language = "zh-TW"
    monkeypatch.setattr(delegate, "_refresh", lambda: None)
    menubar.AppDelegate._finishStatuslineAction_(
        delegate, {"ok": False, "action": "install", "output": ""}
    )
    assert messages == [_t("zh-TW", "statusline_action_failed"), "shown"]


def test_launch_at_login_failure_shows_alert_and_keeps_plist(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import subprocess

    from installer import login_item

    plist = tmp_path / "LaunchAgents" / "usage.plist"
    monkeypatch.setattr(login_item, "PLIST_PATH", plist)
    monkeypatch.setattr(login_item, "_LOG_DIR", tmp_path / "logs")
    monkeypatch.setattr(login_item, "_plist_text", lambda: "plist")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(args, 5, stderr="permission denied"),
    )
    messages: list[str] = []
    alert = SimpleNamespace(
        setMessageText_=messages.append, runModal=lambda: messages.append("shown")
    )
    monkeypatch.setattr(menubar_actions, "_make_alert", lambda: alert)
    delegate = menubar.AppDelegate.alloc().init()
    delegate.language = "zh-TW"
    monkeypatch.setattr(delegate, "_mark_switch_menu_action", lambda: None)
    menubar.AppDelegate.toggleLaunchAtLogin_(delegate, None)
    assert messages == [_t("zh-TW", "launch_at_login_failed", error="permission denied"), "shown"]
    assert plist.read_text(encoding="utf-8") == "plist"
    assert login_item.is_enabled() is True


def test_basketball_menu_refreshes_and_closing_cancels_scores(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import football
    from usage_common import basketball_scores

    scripts: list[str] = []
    closed: list[Any] = []
    cancelled: list[bool] = []
    visible = True
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, handler: scripts.append(script)
    )
    app = SimpleNamespace(
        language="en",
        mock=True,
        active_panel=SimpleNamespace(id="basketball"),
        picker_state=SimpleNamespace(menu_title=lambda _: "Switch Panel"),
        popover=object(),
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        _panel_window_is_visible=lambda: visible,
        _resync_popover_after_menu=lambda: None,
    )
    observer = SimpleNamespace(
        addObserverForName_object_queue_usingBlock_=lambda name, window, queue, callback: (
            closed.append(callback)
        )
    )
    monkeypatch.setattr(
        football, "NSNotificationCenter", SimpleNamespace(defaultCenter=lambda: observer)
    )
    monkeypatch.setattr(football._basketball_requests, "cancel", lambda: cancelled.append(True))

    monkeypatch.setattr(football, "keep_menu_open", lambda item: None)
    entry, target = menubar_menu.build_score_menu(cast(Any, app), "basketball")
    assert entry.title() == "Basketball Teams to Follow"
    teams = entry.submenu().itemArray()
    assert len(teams) == 30 and not any(item.state() for item in teams)
    lakers = next(item for item in teams if item.title() == "LAL  Lakers")
    states = [lakers.state()]
    sender = SimpleNamespace(
        representedObject=lakers.representedObject,
        state=lambda: states[-1],
        setState_=states.append,
    )
    refreshed: list[bool] = []
    monkeypatch.setattr(
        football._basketball_requests, "refresh", lambda *_, **__: refreshed.append(True)
    )
    for expected in (["los-angeles-lakers"], []):
        target.toggleFavoriteTeam_(sender)
        assert basketball_scores.basketball_favorites() == expected
        assert states[-1] == bool(expected)
    assert refreshed == [True, True]
    requests: list[bool] = []
    monkeypatch.setattr(
        football._basketball_requests, "request", lambda *_, **__: requests.append(True)
    )
    assert football.handle_action(app, view, {"action": "set_score_league", "league": "unknown"})
    assert not requests
    assert football.handle_action(
        app, view, {"action": "set_score_league", "league": basketball_scores.LEAGUES[1]}
    )
    assert basketball_scores.basketball_league() == basketball_scores.LEAGUES[1]
    assert requests == [True]
    entry, target = menubar_menu.build_score_menu(cast(Any, app), "basketball")
    cba_teams = [item.title() for item in entry.submenu().itemArray()]
    assert cba_teams and "LAL  Lakers" not in cba_teams

    cancelled.clear()
    closed[0](None)
    assert cancelled == [True]
    monkeypatch.setattr(menubar_menu, "NSMenu", _FakeMenu)
    monkeypatch.setattr(menubar_menu, "NSMenuItem", _FakeMenuItem)
    monkeypatch.setattr("menubar.menu.login_item.is_enabled", lambda: False)
    monkeypatch.setattr(menubar_menu, "build_score_menu", lambda *_: (entry, target))
    for visible in (True, False):
        _FakeMenu.instances = []
        menubar_menu.build_switch_menu(cast(Any, app), object())
        assert (entry in cast(list[Any], _FakeMenu.instances[0].items)) is visible


def test_macos_score_actions_validate_game_and_reply_after_saving_favorite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import football
    from panels.football import BasketballRequests, FootballRequests
    from usage_common import basketball_scores, football_scores

    scripts: list[str] = []
    view = SimpleNamespace(
        evaluateJavaScript_completionHandler_=lambda script, handler: scripts.append(script)
    )
    window = object()
    app = SimpleNamespace(
        language="ja",
        active_panel=SimpleNamespace(id="basketball"),
        popover=window,
        _football_observed_window=window,
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        _panel_window_is_visible=lambda: True,
    )
    monkeypatch.setattr(football, "_basketball_requests", BasketballRequests())
    monkeypatch.setattr(football, "_requests", FootballRequests())

    def refresh(dispatch: Any, current: Any, reply: Any, *, language: str) -> None:
        assert current()
        basketball = app.active_panel.id == "basketball"
        favorites = (
            basketball_scores.basketball_favorites
            if basketball
            else football_scores.football_favorites
        )
        callback = "usageBasketballScores" if basketball else "usageFootballScores"
        reply(f"window.{callback}?.(" + json.dumps({"favorites": favorites()}) + ")")

    monkeypatch.setattr(football._basketball_requests, "refresh", refresh)
    monkeypatch.setattr(football._requests, "refresh", refresh)
    for panel, callback, team in (
        ("basketball", "usageBasketballScores", "celtics"),
        ("world_cup", "usageFootballScores", "arsenal"),
    ):
        app.active_panel.id = panel
        invalid = {"action": "set_score_favorite", "team": ["team"], "on": True}
        assert football.handle_action(app, view, invalid)
        assert not scripts
        favorite = {"action": "set_score_favorite", "team": team, "on": True}
        assert football.handle_action(app, object(), favorite)
        assert not scripts
        assert football.handle_action(app, view, favorite)
        assert len(scripts) == 1
        assert json.loads(scripts.pop().removeprefix(f"window.{callback}?.(")[:-1])[
            "favorites"
        ] == [team]
    assert basketball_scores.basketball_favorites() == ["celtics"]
    assert football_scores.football_favorites() == ["arsenal"]

    games: list[tuple[str, str | None]] = []
    monkeypatch.setattr(
        football._basketball_requests,
        "request",
        lambda dispatch, current, reply, *, language, game: games.append((language, game)),
    )
    app.active_panel.id = "basketball"
    assert football.handle_action(app, view, {"action": "basketball_scores", "game": 1})
    assert football.handle_action(app, view, {"action": "basketball_scores", "game": None})
    assert football.handle_action(app, view, {"action": "basketball_scores", "game": "/g/|time"})
    assert football.handle_action(app, view, {"action": "basketball_scores"})
    assert games == [("ja", "/g/|time"), ("ja", None)]


def test_soccer_menu_fills_in_teams_when_the_new_league_arrives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from menubar import football
    from usage_common import football_scores

    view = SimpleNamespace(evaluateJavaScript_completionHandler_=lambda script, handler: None)
    window = object()
    app = SimpleNamespace(
        language="en",
        active_panel=SimpleNamespace(id="world_cup"),
        popover=window,
        popover_controller=SimpleNamespace(currentContentView=lambda: view),
        _panel_window_is_visible=lambda: True,
        _football_observed_window=window,
    )
    teams: list[tuple[str, str]] = []
    replies: list[Any] = []
    monkeypatch.setattr(football._requests, "teams", lambda _: teams)
    monkeypatch.setattr(
        football._requests, "request", lambda dispatch, current, reply: replies.append(reply)
    )
    monkeypatch.setattr(football, "keep_menu_open", lambda item: None)
    entry, _target = menubar_menu.build_score_menu(cast(Any, app), "world_cup")
    assert entry.isHidden()

    for league in ("off", "unknown", ["italian-serie-a"]):
        assert football.handle_action(app, view, {"action": "set_score_league", "league": league})
    assert football_scores.football_league() == football_scores.DEFAULT_LEAGUE
    assert not replies
    action = {"action": "set_score_league", "league": "italian-serie-a"}
    assert football.handle_action(app, object(), action)
    assert not replies
    assert football.handle_action(app, view, action)
    assert football_scores.football_league() == "italian-serie-a"
    assert len(replies) == 1

    teams.append(("inter-milan", "Inter"))
    replies[0]("script")
    entry, _target = menubar_menu.build_score_menu(cast(Any, app), "world_cup")
    assert not entry.isHidden()
    assert [item.title() for item in entry.submenu().itemArray()] == ["Inter"]

    opened: list[str] = []
    monkeypatch.setattr("menubar.football.webbrowser.open", opened.append)
    sponsor = {"action": "open_sponsor", "url": "https://example.invalid"}
    assert football.handle_action(app, view, sponsor)
    assert not opened
    app.active_panel.id = "basketball"
    assert football.handle_action(app, object(), sponsor)
    assert not opened
    assert football.handle_action(app, view, sponsor)
    assert opened == ["https://ko-fi.com/lollapalooza"]
