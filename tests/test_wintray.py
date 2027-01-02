# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ctypes
import json
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

import panels
from installer import claude_pane, session_hooks
from loaders import codex_loader
from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from loaders.claude_usage import PollOutcome, PollState
from menubar import agy as menubar_agy
from menubar import prefs as menubar_prefs
from menubar import state as menubar_state
from panels.payload import _state_payload
from quota import model_registry, quota_snapshot
from quota.notifications import NotificationEvent
from updates import checker as update_checker
from usage_common import prefs, service_status
from usage_common.i18n import _t
from usage_common.usage_lang import LANGUAGE_CHOICES, save_lang, saved_lang
from wintray import app as wintray
from wintray import login_item as win_login_item
from wintray import menu as wintray_menu
from wintray import panel_picker as win_picker
from wintray import watch as windows_watch
from wintray.prefs import TrayProvider, load_tray_provider

_REAL_NATIVE_WORK_AREA = wintray._WindowsTrayController._native_work_area_for_point


@pytest.fixture(autouse=True)
def _isolate_webview_storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(wintray, "_WEBVIEW_STORAGE_DIR", tmp_path / ".usage" / "webview")


@pytest.fixture(autouse=True)
def _no_real_monitor_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep placement tests on their fake screens when CI runs on real Windows."""
    monkeypatch.setattr(
        wintray._WindowsTrayController, "_native_work_area_for_point", lambda _self, _point: None
    )


def _form(**attrs: Any) -> SimpleNamespace:
    """A created WinForms Form, already on its UI thread."""
    return SimpleNamespace(InvokeRequired=False, **attrs)


def _window(**attrs: Any) -> SimpleNamespace:
    """A pywebview Window double; real windows always expose native and evaluate_js."""
    attrs.setdefault("native", _form())
    attrs.setdefault("evaluate_js", lambda _code: True)
    return SimpleNamespace(**attrs)


class _Key:
    def __enter__(self) -> _Key:
        return self

    def __exit__(self, *args: object) -> None:
        return None


class FakeWinreg:
    HKEY_CURRENT_USER = object()
    REG_DWORD = 4

    def __init__(self, value: object = 1, error: Exception | None = None) -> None:
        self.value = value
        self.error = error

    def OpenKey(self, *args: object) -> _Key:  # noqa: N802 - winreg contract
        if self.error is not None:
            raise self.error
        return _Key()

    def QueryValueEx(self, key: object, name: str) -> tuple[object, int]:  # noqa: N802
        return (self.value, 4)


def _state() -> menubar_state.PopoverState:
    row = menubar_state.QuotaRowState(
        title="Session",
        percent=25.0,
        percent_text="25% used",
        reset_text="Resets in 1h",
        color=menubar_state.CLAUDE_COLOR,
    )
    weekly = menubar_state.QuotaRowState(
        title="Weekly",
        percent=60.0,
        percent_text="60% used",
        reset_text="Resets in 1d",
        color=menubar_state.CLAUDE_COLOR,
    )
    return menubar_state.PopoverState(
        language="en",
        claude_session=row,
        claude_weekly=weekly,
        codex_session=row,
        codex_weekly=weekly,
        agy_session=row,
        agy_weekly=weekly,
        agy_group_name="",
        grok_weekly=weekly,
        projects=[],
        projects_yesterday=[],
        projects_7d=[],
        projects_30d=[],
        projects_all=[],
        rate_text="",
        status_text="",
        today_total=menubar_state.PeriodTotal(),
        yesterday_total=menubar_state.PeriodTotal(),
    )


def test_panel_message_switches_agy_group_without_refresh(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    window = AgyQuotaWindow(remaining_percent=55, resets_in=None, resets_in_minutes=60)
    quota = AgyQuotaResult(
        groups=[
            AgyQuotaGroup("GEMINI MODELS", [], window, window),
            AgyQuotaGroup("CLAUDE AND GPT MODELS", [], window, window),
        ],
        fetched_at="2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    monkeypatch.setattr(menubar_agy, "load_quota", lambda: pytest.fail("switch probed quota"))
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(evaluate_js=lambda script: painted.append(script))
    painted: list[str] = []

    controller.handle_panel_message(
        json.dumps({"action": "set_agy_quota_group", "group": "claude_gpt"})
    )

    assert menubar_prefs._agy_quota_group() == "claude_gpt"
    assert controller.latest_state.agy_group_name == "CLAUDE AND GPT MODELS"
    assert controller.latest_state.agy_group_switchable is True
    assert len(painted) == 1


def test_agy_group_switch_updates_taskbar_label_immediately(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prefs._save_preferences({"quota_label_enabled": True, "quota_label_providers": ["agy"]})
    quota = AgyQuotaResult(
        [
            AgyQuotaGroup("GEMINI MODELS", [], None, AgyQuotaWindow(90, None, None)),
            AgyQuotaGroup("CLAUDE AND GPT MODELS", [], None, AgyQuotaWindow(15, None, None)),
        ],
        "2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller._native_ready = True
    projection = menubar_agy.project_quota(quota, "en")
    assert projection is not None
    controller.latest_state.agy_session = projection.session
    updates: list[str] = []
    monkeypatch.setattr(
        controller,
        "quota_label",
        SimpleNamespace(update=lambda text, *_args, **_kwargs: updates.append(text)),
    )
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())
    controller._sync_quota_label()

    controller.handle_panel_message({"action": "set_agy_quota_group", "group": "claude_gpt"})

    assert updates == ["Antigravity: 90% left", "Antigravity: 15% left"]


@pytest.mark.parametrize(
    ("used", "text", "color"),
    [
        (None, "--", (125, 211, 252, 255)),
        (0.0, "100", (45, 212, 191, 255)),
        (60.0, "40", (255, 196, 57, 255)),
        (95.0, "5", (255, 69, 58, 255)),
        (150.0, "0", (255, 69, 58, 255)),
    ],
)
def test_tray_icon_style(used: float | None, text: str, color: tuple[int, ...]) -> None:
    assert wintray.tray_icon_style(used) == (text, color)


@pytest.mark.parametrize(
    ("used", "state"),
    [
        (None, wintray.TaskbarProgressState.NO_PROGRESS),
        (0.0, wintray.TaskbarProgressState.NORMAL),
        (49.4, wintray.TaskbarProgressState.NORMAL),
        (49.5, wintray.TaskbarProgressState.PAUSED),
        (79.4, wintray.TaskbarProgressState.PAUSED),
        (79.5, wintray.TaskbarProgressState.ERROR),
        (150.0, wintray.TaskbarProgressState.ERROR),
    ],
)
def test_taskbar_progress_state(used: float | None, state: wintray.TaskbarProgressState) -> None:
    assert wintray.taskbar_progress_state(used) == state


@pytest.mark.parametrize(("show_in_taskbar", "expected"), [(True, 1234), (False, None)])
def test_taskbar_window_handle_requires_real_taskbar_button(
    show_in_taskbar: bool, expected: int | None
) -> None:
    window = SimpleNamespace(
        native=SimpleNamespace(
            ShowInTaskbar=show_in_taskbar,
            Handle=SimpleNamespace(ToInt64=lambda: 1234),
        )
    )

    assert wintray._taskbar_window_handle(window) == expected


@pytest.mark.skipif(sys.platform != "win32", reason="ITaskbarList3 is a Windows shell interface")
def test_taskbar_list3_interface_is_creatable() -> None:
    """Catch a wrong IID/CLSID, which every mocked taskbar test happily accepts.

    A transposed GUID digit still passes the seam-level tests above but makes
    CoCreateInstance return E_NOINTERFACE at runtime, silently disabling the
    progress bar. Only really asking the shell for the interface proves it.
    """
    import ctypes

    library_name = "WinDLL"
    win_dll: Any = getattr(ctypes, library_name)
    ole32: Any = win_dll("ole32", use_last_error=True)
    function_type_name = "WINFUNCTYPE"
    win_function_type: Any = getattr(ctypes, function_type_name)
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(wintray._GUID),
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(wintray._GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long

    initialize_result = int(ole32.CoInitializeEx(None, 0x2))
    taskbar = ctypes.c_void_p()
    try:
        result = int(
            ole32.CoCreateInstance(
                ctypes.byref(wintray._CLSID_TASKBAR_LIST),
                None,
                0x1,
                ctypes.byref(wintray._IID_ITASKBAR_LIST3),
                ctypes.byref(taskbar),
            )
        )
        assert result == 0, f"CoCreateInstance(ITaskbarList3) returned 0x{result & 0xFFFFFFFF:08X}"
        assert taskbar.value
    finally:
        if taskbar.value:
            vtable = ctypes.cast(taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            win_function_type(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])(taskbar)
        if initialize_result in {0, 1}:
            ole32.CoUninitialize()


def test_draw_tray_icon_and_tooltip(monkeypatch: pytest.MonkeyPatch) -> None:
    image = SimpleNamespace(size=(64, 64))
    draw = SimpleNamespace(
        rounded_rectangle=lambda *args, **kwargs: None,
        textbbox=lambda *args, **kwargs: (0, 0, 24, 12),
        text=lambda *args, **kwargs: None,
    )
    fake_pil = SimpleNamespace(
        Image=SimpleNamespace(new=lambda *args, **kwargs: image),
        ImageDraw=SimpleNamespace(Draw=lambda value: draw),
        ImageFont=SimpleNamespace(load_default=lambda **kwargs: object()),
    )
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)

    icon_image = wintray.draw_tray_icon(25.0)

    assert icon_image.size == (64, 64)
    assert wintray.build_tooltip(_state()).splitlines() == [
        "Claude Session: 25% · Weekly: 60%",
        "Codex Session: 25% · Weekly: 60%",
    ]


def test_tooltip_rounds_used_percent_down_like_taskbar_label() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.tray_value_mode = "used"
    state = controller.latest_state = _state()
    state.claude_session = replace(state.claude_session, percent=99.7)

    assert controller._label_cell("claude")[0] == "Claude Code: 99% used"
    assert wintray.build_tooltip(state).splitlines()[0] == "Claude Session: 99% · Weekly: 60%"


def test_build_tooltip_omits_hidden_sections_except_the_tray_source() -> None:
    state = replace(_state(), hide_claude=True, hide_codex=True)

    assert wintray.build_tooltip(state, "claude").splitlines() == [
        "Claude Session: 25% · Weekly: 60%",
    ]
    assert wintray.build_tooltip(state, "codex").splitlines() == [
        "Codex Session: 25% · Weekly: 60%",
    ]
    assert wintray.build_tooltip(replace(state, hide_codex=False), "claude").splitlines() == [
        "Claude Session: 25% · Weekly: 60%",
        "Codex Session: 25% · Weekly: 60%",
    ]
    assert wintray.build_tooltip(replace(state, hide_claude=False), "claude").splitlines() == [
        "Claude Session: 25% · Weekly: 60%",
    ]


def test_build_tooltip_includes_antigravity_when_visible() -> None:
    base_state = _state()
    state = replace(
        base_state,
        hide_agy=False,
        agy_session=replace(base_state.agy_session, percent=25.0),
        agy_weekly=replace(base_state.agy_weekly, percent=60.0),
    )

    assert wintray.build_tooltip(state).splitlines() == [
        "Claude Session: 25% · Weekly: 60%",
        "Codex Session: 25% · Weekly: 60%",
        "Antigravity Session: 25% · Weekly: 60%",
    ]
    assert "Antigravity" not in wintray.build_tooltip(_state())


def test_build_tooltip_is_safe_for_windows_sz_tip() -> None:
    base_state = _state()
    full_row = replace(base_state.claude_session, percent=100.0)
    state = replace(
        base_state,
        hide_agy=False,
        hide_grok=False,
        claude_session=full_row,
        claude_weekly=full_row,
        codex_session=full_row,
        codex_weekly=full_row,
        agy_session=full_row,
        agy_weekly=full_row,
        grok_weekly=full_row,
    )

    tooltip = wintray.build_tooltip(state)

    assert len(tooltip) <= 127
    assert tooltip.endswith("…")
    buffer = (ctypes.c_wchar * 128)()
    buffer.value = tooltip


def test_system_background_color_dark(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wintray, "_winreg", lambda: FakeWinreg(value=0))

    assert wintray._system_background_color() == "#080d12"


def test_system_background_color_light(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wintray, "_winreg", lambda: FakeWinreg(value=1))

    assert wintray._system_background_color() == "#eef2f7"


def test_system_background_color_falls_back_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        wintray,
        "_winreg",
        lambda: FakeWinreg(error=OSError("registry unavailable")),
    )

    assert wintray._system_background_color() == "#eef2f7"


def test_system_accent_color_reads_dwm_dword(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wintray, "_winreg", lambda: FakeWinreg(value=0xFFD77800))

    assert wintray._system_accent_color() == "#0078d7"


def test_system_accent_color_returns_none_for_missing_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        wintray,
        "_winreg",
        lambda: FakeWinreg(error=FileNotFoundError("missing DWM key")),
    )

    assert wintray._system_accent_color() is None


def test_system_accent_color_returns_none_for_malformed_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(wintray, "_winreg", lambda: FakeWinreg(value="not-a-dword"))

    assert wintray._system_accent_color() is None


def test_panel_html_installs_webkit_shim_without_changing_asset() -> None:
    html = wintray.panel_html("classic.html")

    assert "window.webkit.messageHandlers.usage" in html
    assert "window.pywebview.api.postMessage(message)" in html
    assert "pywebview-drag-region" in html
    assert "usage-window-drag-handle" in html
    assert "post('open_menu')" in html
    assert "usage-panel-menu-backdrop" in html
    assert "usage-panel-menu-back" in html
    assert "usage-panel-menu-grid" not in html
    assert "max-height: 80vh" in html
    assert "overflow-y: auto" in html
    assert "event.stopImmediatePropagation()" in html
    assert '[data-card="claude"]' in html
    assert "usage-card-window-dragging" in html
    assert "card.classList.add('pywebview-drag-region'" in html
    assert "button, a, input, select, textarea, label, summary" in html
    assert "cursor: grab" in html
    assert "cursor: grabbing" in html
    assert "usageApplyStateWithDynamicHeight" in html


def test_native_drag_region_covers_every_quota_card() -> None:
    """The Windows shim must offer the same drag area as the shared panel core."""
    html = wintray.panel_html("classic.html")
    shim = html.split("Panel assets register their card reorder handler")[1]

    for card in ("claude", "codex", "agy", "grok"):
        assert f'[data-card="{card}"]' in shim


def test_content_height_message_resizes_visible_panel_with_natural_height(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    controller.window = _window(x=0, y=0)
    calls: list[str] = []
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(
        controller, "_place_window_on_ui_thread", lambda **_kwargs: calls.append("place")
    )

    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 510.4}))
    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 5000}))

    assert controller.panel_height() == 4000
    assert calls == ["place", "place"]


def test_invalid_content_height_keeps_registered_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    fallback = wintray.PANEL_HEIGHTS[controller.active_panel_id]
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))

    controller.handle_panel_message(json.dumps({"action": "content_height", "height": "510"}))

    assert controller.panel_height() == fallback


def test_panel_position_is_clamped_and_persisted_on_hide(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 5000, "y": -100}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    moves: list[tuple[int, int]] = []
    window = _window(
        x=0,
        y=0,
        resize=lambda *args: None,
        move=lambda x, y: moves.append((x, y)),
        hide=lambda: None,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = window
    controller.visible = True
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 1080))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda point: (0, 0, 1000, 1080))

    controller._place_window()

    assert moves == [(634, 12)]
    window.x, window.y = 123, 234
    controller.show_panel()
    assert prefs._load_preferences()["usage.windowPosition"] == {"x": 123, "y": 234}


def test_windows_page_remeasures_on_pixel_ratio_changes() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is needed to run the Windows panel script")
    script = wintray.JS_SHIM.split("<script>", 1)[1].split("</script>", 1)[0]
    harness = """
const assert = require('node:assert/strict');
let listener, query;
const reports = [];
global.document = { addEventListener() {} };
global.window = {
  devicePixelRatio: 1,
  matchMedia(value) {
    query = value;
    return {
      addEventListener(event, callback) { assert.equal(event, 'change'); listener = callback; },
      removeEventListener() { listener = undefined; }
    };
  },
  usageRequestContentHeight() { reports.push(this.devicePixelRatio); }
};
eval(process.argv[1]);
assert.equal(query, '(resolution: 1dppx)');
for (const dpr of [1.25, 1]) {
  window.devicePixelRatio = dpr;
  listener();
  assert.equal(query, `(resolution: ${dpr}dppx)`);
}
assert.deepEqual(reports, [1.25, 1]);
"""
    subprocess.run([node, "-e", harness, script], check=True)


def test_panel_position_is_saved_as_native_physical_pixels(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        native=SimpleNamespace(Left=2520, Top=27), x=1120, y=12, hide=lambda: None
    )
    controller.visible = True
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.25)

    controller.show_panel()

    assert prefs._load_preferences()["usage.windowPosition"] == {"x": 2520, "y": 27}


def test_panel_position_falls_back_to_scaled_logical_pixels(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(x=1120, y=12, hide=lambda: None, native=None)
    controller.visible = True
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.25)

    controller.show_panel()

    assert prefs._load_preferences()["usage.windowPosition"] == {"x": 2520, "y": 27}


def test_physical_saved_position_returns_to_secondary_screen_after_restart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 2520, "y": 27}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1920,
            height=1080,
            frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=1040),
            scale=1.0,
        ),
        SimpleNamespace(
            x=1920,
            y=0,
            width=2560,
            height=1440,
            frame=SimpleNamespace(Left=1920, Top=0, Right=4480, Bottom=1258),
            scale=1.0,
        ),
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    moves: list[tuple[int, int]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0, y=0, resize=lambda *_args: None, move=lambda x, y: moves.append((x, y))
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.0)

    controller._place_window()

    assert moves == [(2520, 27)]


def test_physical_saved_position_uses_current_secondary_dpi_scale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 2520, "y": 27}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1920,
            height=1080,
            frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=1040),
            scale=1.0,
        ),
        SimpleNamespace(
            x=1920,
            y=0,
            width=2560,
            height=1440,
            frame=SimpleNamespace(Left=1920, Top=0, Right=4480, Bottom=1258),
            scale=1.0,
        ),
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    moves: list[tuple[int, int]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0, y=0, resize=lambda *_args: None, move=lambda x, y: moves.append((x, y))
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.25)

    controller._place_window()

    assert moves == [(1120, 12)]


def test_dpi_scaled_monitor_placement_uses_logical_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1536,
            height=864,
            frame=SimpleNamespace(Left=0, Top=0, Right=1536, Bottom=824),
            scale=1.25,
        ),
        SimpleNamespace(
            x=1536,
            y=0,
            width=1280,
            height=720,
            frame=SimpleNamespace(Left=1536, Top=0, Right=2816, Bottom=680),
            scale=1.5,
        ),
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    mutations: list[tuple[str, int, int]] = []
    window = _window(
        x=2700,
        y=600,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = window
    controller._content_height = 400
    controller._positioned_this_show = True

    controller._place_window()

    assert mutations == [("resize", 380, 400), ("move", 2424, 268)]


def test_hidden_panel_placement_uses_geometry_without_showing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mutations: list[tuple[object, ...]] = []

    def apply_geometry(width: int, height: int, x: int, y: int) -> bool:
        mutations.append(("SetWindowPos", width, height, x, y))
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=0,
        y=0,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller.visible = True
    controller._content_height = 400
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(
        controller,
        "_apply_geometry_without_showing",
        apply_geometry,
    )

    controller._place_window_on_ui_thread()

    assert mutations == [("SetWindowPos", 380, 400, 608, 388)]


def test_visible_panel_resize_does_not_take_focus(monkeypatch: pytest.MonkeyPatch) -> None:
    mutations: list[tuple[object, ...]] = []

    def apply_geometry(width: int, height: int, x: int, y: int) -> bool:
        mutations.append(("SetWindowPos", width, height, x, y))
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=0,
        y=0,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller.visible = True
    controller._positioned_this_show = True
    controller._content_height = 412
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_apply_geometry_without_showing", apply_geometry)

    controller._place_window_on_ui_thread()

    assert [mutation[0] for mutation in mutations] == ["SetWindowPos"]


def test_hidden_panel_placement_falls_back_when_geometry_application_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mutations: list[tuple[object, ...]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=0,
        y=0,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller.visible = True
    controller._content_height = 400
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_apply_geometry_without_showing", lambda *_args: False)

    controller._place_window_on_ui_thread()

    assert mutations == [("resize", 380, 400), ("move", 608, 388)]


@pytest.mark.parametrize("positioned_this_show", [False, True])
def test_panel_placement_skips_unchanged_native_geometry(
    monkeypatch: pytest.MonkeyPatch,
    positioned_this_show: bool,
) -> None:
    mutations: list[tuple[object, ...]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=608,
        y=388,
        native=SimpleNamespace(Left=608, Top=388, Width=380, Height=400),
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller._content_height = 400
    controller._positioned_this_show = positioned_this_show
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.0)
    monkeypatch.setattr(
        controller,
        "_apply_geometry_without_showing",
        lambda *_args: mutations.append(("SetWindowPos",)),
    )

    controller._place_window_on_ui_thread()

    assert mutations == []
    assert controller._positioned_this_show is True


@pytest.mark.parametrize(
    "native_geometry",
    [
        (607, 388, 380, 400),
        (608, 388, 379, 400),
    ],
)
def test_visible_panel_placement_applies_changed_native_geometry(
    monkeypatch: pytest.MonkeyPatch,
    native_geometry: tuple[int, int, int, int],
) -> None:
    mutations: list[tuple[object, ...]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=608,
        y=388,
        native=SimpleNamespace(
            Left=native_geometry[0],
            Top=native_geometry[1],
            Width=native_geometry[2],
            Height=native_geometry[3],
        ),
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.0)

    controller._place_window_on_ui_thread()

    assert mutations == [("resize", 380, 400), ("move", 608, 388)]


def _scaled_placement_controller(
    monkeypatch: pytest.MonkeyPatch, scale: float, x: int
) -> tuple[wintray._WindowsTrayController, SimpleNamespace]:
    """Controller whose window truncates positions the way pywebview's WinForms backend does."""
    native = SimpleNamespace(Left=int(x * scale), Top=int(12 * scale), Width=0, Height=0)

    class Window:
        def __init__(self) -> None:
            self.native = native

        @property
        def x(self) -> int:
            return int(native.Left / scale)

        @property
        def y(self) -> int:
            return int(native.Top / scale)

        def resize(self, width: int, height: int) -> None:
            native.Width, native.Height = int(width * scale), int(height * scale)

        def move(self, x: int, y: int) -> None:
            native.Left, native.Top = int(x * scale), int(y * scale)

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = Window()
    controller._positioned_this_show = True
    work_area = (0, 0, 1001, 800)
    monkeypatch.setattr(controller, "_working_area", lambda: work_area)
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: work_area)
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _point: None)
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: scale)
    return controller, native


@pytest.mark.parametrize("scale", [1.0, 1.25, 1.5, 1.75, 2.0])
def test_panel_returns_to_anchor_after_width_shrinks(
    monkeypatch: pytest.MonkeyPatch, scale: float
) -> None:
    controller, native = _scaled_placement_controller(monkeypatch, scale, 700)
    controller._content_height = 1200
    controller._place_window_on_ui_thread()
    before = native.Left

    for _ in range(3):
        controller._content_height = 400
        controller._place_window_on_ui_thread()
        assert native.Left == int(609 * scale)
        controller._content_height = 1200
        controller._place_window_on_ui_thread()
        assert native.Left == before


@pytest.mark.parametrize("scale", [1.0, 1.5])
def test_panel_placement_uses_user_drag_after_clamping(
    monkeypatch: pytest.MonkeyPatch, scale: float
) -> None:
    controller, native = _scaled_placement_controller(monkeypatch, scale, 700)
    controller._content_height = 400
    controller._place_window_on_ui_thread()
    native.Left = int(250 * scale)
    controller._content_height = 1200
    controller._place_window_on_ui_thread()

    assert native.Left == int(250 * scale)


def test_save_panel_position_uses_unclamped_anchor(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[dict[str, object]] = []
    controller, native = _scaled_placement_controller(monkeypatch, 1.5, 700)
    monkeypatch.setattr(wintray, "_load_preferences", lambda: {})
    monkeypatch.setattr(wintray, "_save_preferences", lambda value: saved.append(dict(value)))
    controller._content_height = 400
    controller._place_window_on_ui_thread()
    assert native.Left == int(609 * 1.5)

    controller._save_window_position()

    assert saved == [{"usage.windowPosition": {"x": 1050, "y": 18}}]


@pytest.fixture
def live_panel(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    native = _form(Left=0, Top=0, Width=0, Height=0)
    pending: list[Callable[[], None]] = []

    native.BeginInvoke = pending.append
    native.browser = SimpleNamespace(webview=SimpleNamespace(ExecuteScriptAsync=lambda _js: None))
    panel = SimpleNamespace(controller=controller, native=native, scale=1.0)
    controller.window = _window(native=native, load_url=lambda _url: None)
    controller.active_panel_id = "world_cup"
    controller._content_height = 650
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: panel.scale)
    monkeypatch.setattr(
        controller,
        "_native_work_area_for_point",
        lambda _point: (0, 0, round(1920 / panel.scale), round(1040 / panel.scale)),
    )

    def apply_geometry(width: int, height: int, x: int, y: int) -> bool:
        native.Left, native.Top, native.Width, native.Height = (
            round(value * panel.scale) for value in (x, y, width, height)
        )
        return True

    timers: list[Callable[[], None]] = []
    monkeypatch.setattr(
        threading,
        "Timer",
        lambda _delay, callback: SimpleNamespace(
            start=lambda: timers.append(callback), cancel=lambda: None, daemon=False
        ),
    )
    monkeypatch.setattr(controller, "_apply_geometry_without_showing", apply_geometry)
    panel.pending = pending
    panel.timers = timers
    return panel


def test_visible_panel_refits_when_the_page_reports_a_new_scale(
    live_panel: SimpleNamespace,
) -> None:
    controller, native = live_panel.controller, live_panel.native
    controller.on_loaded()
    controller.visible = True
    controller.handle_panel_message({"action": "content_height", "height": 650, "dpr": 1.0})
    original = (native.Left, native.Top, native.Width, native.Height)
    assert original == (1528, 378, 380, 650)

    for scale in (1.25, 1.0):
        live_panel.scale = scale
        controller.handle_panel_message({"action": "content_height", "height": 650, "dpr": scale})
        assert 0 <= native.Top < native.Top + native.Height <= 1040
        assert native.Width == round(380 * scale)
        assert native.Left + native.Width == 1920 - round(12 * scale)

    assert (native.Left, native.Top, native.Width, native.Height) == original


def test_panel_refits_once_the_taskbar_finishes_resizing_after_a_scale_change(
    live_panel: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    controller, native = live_panel.controller, live_panel.native
    work_bottom = 1040
    monkeypatch.setattr(
        controller,
        "_native_work_area_for_point",
        lambda _point: tuple(
            round(value / live_panel.scale) for value in (0, 0, 1920, work_bottom)
        ),
    )

    controller.on_loaded()
    controller.visible = True
    controller.handle_panel_message({"action": "content_height", "height": 841, "dpr": 1.0})
    original = (native.Left, native.Top, native.Width, native.Height)
    assert original == (1528, 187, 380, 841)
    assert not live_panel.timers, "nothing to wait for until the scale changes"

    for scale, settled_bottom in ((1.25, 1030), (1.5, 1020), (1.0, 1040)):
        previous_bottom = work_bottom
        live_panel.scale = scale
        controller.handle_panel_message({"action": "content_height", "height": 841, "dpr": scale})
        # Explorer resizes the taskbar after that, and can report the old size once more.
        for bottom in (settled_bottom, previous_bottom, settled_bottom):
            work_bottom = bottom
            live_panel.timers.pop(0)()
        assert abs(native.Top + native.Height - (settled_bottom - 12 * scale)) <= 1
        for _ in range(wintray.WORK_AREA_RECHECKS - 3):
            live_panel.timers.pop(0)()
        assert not live_panel.timers, "the work area must not be checked forever"

    assert (native.Left, native.Top, native.Width, native.Height) == original


def test_windows_pushing_the_panel_above_the_taskbar_is_not_a_drag(
    live_panel: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    controller, native = live_panel.controller, live_panel.native
    work_bottom = 1040
    monkeypatch.setattr(
        controller,
        "_native_work_area_for_point",
        lambda _point: tuple(
            round(value / live_panel.scale) for value in (0, 0, 1920, work_bottom)
        ),
    )

    def change_scale(scale: float, bottom: int) -> None:
        nonlocal work_bottom
        live_panel.scale = scale
        controller.handle_panel_message({"action": "content_height", "height": 1009, "dpr": scale})
        work_bottom = bottom
        # Windows keeps the window clear of a taskbar that just grew.
        native.Top = min(native.Top, work_bottom - native.Height)
        while live_panel.timers:
            live_panel.timers.pop(0)()

    controller.on_loaded()
    controller.visible = True
    controller.handle_panel_message({"action": "content_height", "height": 1009, "dpr": 1.0})
    original = (native.Left, native.Top, native.Width, native.Height)
    assert original == (1528, 19, 380, 1009)

    # The first push comes before the page reports its new scale.
    native.Top = 11
    change_scale(1.5, 1020)
    assert native.Left + native.Width == 1902
    change_scale(1.0, 1040)

    assert (native.Left, native.Top, native.Width, native.Height) == original


def test_work_area_recheck_leaves_a_dragged_or_hidden_panel_alone(
    live_panel: SimpleNamespace,
) -> None:
    controller, native = live_panel.controller, live_panel.native
    controller.on_loaded()
    controller.visible = True
    for scale in (1.0, 1.25):
        live_panel.scale = scale
        controller.handle_panel_message({"action": "content_height", "height": 650, "dpr": scale})
    native.Left, native.Top = 300, 40
    live_panel.timers.pop(0)()
    assert (native.Left, native.Top) == (300, 40)

    controller.visible = False
    controller._placed_work_area = None
    live_panel.timers.pop(0)()
    assert (native.Left, native.Top) == (300, 40)


@pytest.mark.parametrize("scale", [1.25, 1.5])
def test_switch_panel_holds_remembered_right_edge_through_repeated_switches(
    live_panel: SimpleNamespace, scale: float
) -> None:
    controller, native = live_panel.controller, live_panel.native
    live_panel.scale = scale
    prefs._save_preferences({"usage.windowPosition": {"x": 1300, "y": 50}})
    controller.visible = True
    controller._place_window()
    origin = (native.Left, native.Top)
    right = native.Left + native.Width
    wide = native.Width
    assert abs(origin[0] - 1300) <= 1  # An x/y-only preference still restores its left edge.

    for _ in range(3):
        controller.switch_panel("cloud_observation")
        controller.on_loaded()
        controller.handle_panel_message({"action": "content_height", "height": 1050})
        assert native.Width < wide
        assert native.Left + native.Width == right
        controller.switch_panel("world_cup")
        controller.on_loaded()
        controller.handle_panel_message({"action": "content_height", "height": 650})
        assert (native.Left, native.Top) == origin


def test_dragging_from_left_to_right_reanchors_the_next_switch(live_panel: SimpleNamespace) -> None:
    controller, native = live_panel.controller, live_panel.native
    prefs._save_preferences({"usage.windowPosition": {"x": 200, "y": 40}})
    controller.visible = True
    controller._place_window()

    controller.switch_panel("cloud_observation")
    controller.on_loaded()
    controller.handle_panel_message({"action": "content_height", "height": 1300})
    assert native.Left == 200
    native.Left = 1300  # Drag the narrower panel to the right side.
    right = native.Left + native.Width
    controller.switch_panel("world_cup")
    controller.on_loaded()
    controller.handle_panel_message({"action": "content_height", "height": 650})

    assert native.Left + native.Width == right


def test_saved_left_edge_stays_put_when_the_first_height_was_a_high_guess(
    live_panel: SimpleNamespace,
) -> None:
    controller, native = live_panel.controller, live_panel.native
    prefs._save_preferences({"usage.windowPosition": {"x": 1300, "y": 40}})
    controller.active_panel_id = "sketchbook"
    controller._content_height = None
    controller.visible = True
    controller._place_window()
    assert native.Width < 380  # The guessed height does not fit, so the panel starts narrow.

    controller.on_loaded()
    controller.handle_panel_message({"action": "content_height", "height": 650})
    assert (native.Left, native.Width) == (1300, 380)

    controller.handle_panel_message({"action": "content_height", "height": 1300})
    assert native.Left + native.Width == 1680


def test_saved_right_edge_survives_restart_at_a_new_dpi(live_panel: SimpleNamespace) -> None:
    controller, native = live_panel.controller, live_panel.native
    prefs._save_preferences({"usage.windowPosition": {"x": 1300, "y": 40}})
    controller._place_window()
    right = native.Left + native.Width
    controller._save_window_position()
    saved = prefs._load_preferences()["usage.windowPosition"]
    # An older build still reads usable physical left/top coordinates.
    assert (saved["x"], saved["y"]) == (1300, 40)

    live_panel.scale = 1.25
    controller._positioned_this_show = False
    controller._place_window()

    assert native.Width == 475
    assert native.Left + native.Width == right


def test_panel_placement_captures_content_scale_before_dpi_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    native = SimpleNamespace(Left=0, Top=0, Width=364, Height=400, scale=1.0)
    controller._content_height = 400
    monkeypatch.setattr(
        wintray, "_load_preferences", lambda: {"usage.windowPosition": {"x": 2000, "y": 100}}
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: native.scale)
    monkeypatch.setattr(
        controller,
        "_native_work_area_for_point",
        lambda _point: tuple(round(value / native.scale) for value in (1920, 0, 3200, 1080)),
    )

    def apply_geometry(width: int, height: int, x: int, y: int) -> bool:
        native.Left, native.Top, native.Width, native.Height = (
            round(value * native.scale) for value in (x, y, width, height)
        )
        native.scale = 1.5
        return True

    def resize(width: int, height: int) -> None:
        native.Width = round(width * native.scale)
        native.Height = round(height * native.scale)

    def move(x: int, y: int) -> None:
        native.Left = round(x * native.scale)
        native.Top = round(y * native.scale)

    controller.window = _window(native=native, resize=resize, move=move)
    monkeypatch.setattr(controller, "_apply_geometry_without_showing", apply_geometry)

    controller._place_window_on_ui_thread()
    assert (native.Left, native.Top) == (2000, 100)
    assert controller._unclamped_physical_position() == (2000, 100)

    controller._place_window_on_ui_thread()
    assert (native.Left, native.Top) == (2000, 100)


def test_hidden_panel_placement_without_native_geometry_still_applies(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mutations: list[tuple[object, ...]] = []

    def apply_geometry(width: int, height: int, x: int, y: int) -> bool:
        mutations.append(("SetWindowPos", width, height, x, y))
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        x=0,
        y=0,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(
        controller,
        "_apply_geometry_without_showing",
        apply_geometry,
    )

    controller._place_window_on_ui_thread()

    assert mutations == [("SetWindowPos", 380, 400, 608, 388)]


@pytest.mark.parametrize(
    ("scale", "expected"),
    [
        (1.0, (100, 20, 340, 400)),
        (2.5, (250, 50, 850, 1000)),
    ],
)
def test_geometry_without_showing_converts_logical_to_physical_pixels(
    monkeypatch: pytest.MonkeyPatch,
    scale: float,
    expected: tuple[int, int, int, int],
) -> None:
    calls: list[tuple[object, ...]] = []

    def set_window_pos(*args: object) -> bool:
        calls.append(args)
        return True

    user32 = SimpleNamespace(SetWindowPos=set_window_pos)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        native=SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 123))
    )
    monkeypatch.setattr(wintray, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(wintray, "_user32", user32)
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: scale)

    result = controller._apply_geometry_without_showing(340, 400, 100, 20)

    assert result is True
    assert calls == [(123, None, *expected, 0x0014)]


def test_physical_dpi_scaled_screens_are_converted_to_logical_coordinates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=3840,
            height=2160,
            frame=SimpleNamespace(Left=0, Top=0, Right=3840, Bottom=2040),
            scale=1.0,
        )
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    mutations: list[tuple[str, int, int]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0,
        y=0,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.5)

    controller._place_window()

    assert mutations == [("resize", 380, 400), ("move", 1144, 404)]


def test_physical_dpi_scaled_saved_position_is_clamped_to_logical_screen(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 3448, "y": 896}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=3840,
            height=2160,
            frame=SimpleNamespace(Left=0, Top=0, Right=3840, Bottom=2040),
            scale=1.0,
        )
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    moves: list[tuple[int, int]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0, y=0, resize=lambda *_args: None, move=lambda x, y: moves.append((x, y))
    )
    controller._content_height = 400
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.5)

    controller._place_window()

    assert moves == [(1144, 358)]


def test_physical_dpi_scaled_screens_use_logical_height_for_panel_zoom(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=3840,
            height=2160,
            frame=SimpleNamespace(Left=0, Top=0, Right=3840, Bottom=2040),
            scale=1.0,
        )
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    javascript: list[str] = []
    mutations: list[tuple[str, int, int]] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller._content_height = 1000
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.5)

    controller._place_window()

    assert "usageApplyPanelZoom(0.792, 1000)" in javascript[-1]
    assert mutations[0] == ("resize", 301, 792)


def test_short_high_dpi_panel_uses_native_work_area_and_keeps_footer_visible(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 1461, "y": 3}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    # A 1920x1080 screen at 125%, with a 48-physical-pixel taskbar.
    # A stale pywebview frame must not override the native work area.
    screen = SimpleNamespace(
        x=0,
        y=0,
        width=1920,
        height=1080,
        frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=1032),
        scale=1.25,
    )
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=[screen]))
    javascript: list[str] = []
    geometry: dict[str, int] = {}

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "newspaper"
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda width, height: geometry.update(width=width, height=height),
        move=lambda x, y: geometry.update(x=x, y=y),
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _point: (0, 0, 1536, 826))

    controller._place_window()

    assert "usageApplyPanelZoom(" in javascript[-1]
    assert geometry["y"] >= 12
    assert geometry["y"] + geometry["height"] <= 826 - 12
    assert round((geometry["y"] + geometry["height"]) * 1.25) <= 1032


def test_content_height_message_records_the_page_render_scale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))

    assert controller._content_scale() == 1.25

    controller.handle_panel_message(
        json.dumps({"action": "content_height", "height": 700, "dpr": 1.3625})
    )
    assert controller._content_scale() == 1.3625

    # A malformed or absurd ratio from the page never replaces a good one.
    for invalid in (True, "1.5", 0, -1, 0.1, 99, None, float("nan")):
        controller.handle_panel_message(
            json.dumps({"action": "content_height", "height": 701, "dpr": invalid})
        )
        assert controller._content_scale() == 1.3625


def test_text_size_scaling_sizes_the_window_by_the_rendered_scale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Windows "Text size" at 109% on a 125% display: WebView2 renders 1.3625
    # physical pixels per CSS pixel while GetDpiForWindow still reports 1.25.
    # Sized with 1.25 alone, the window is ~8% shorter than its content and
    # shows a scrollbar even though the screen has room to spare.
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    geometry: dict[str, int] = {}
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "newspaper"
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=lambda _code: True,
        resize=lambda width, height: geometry.update(width=width, height=height),
        move=lambda x, y: geometry.update(x=x, y=y),
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    # A 1920x1020 physical work area, expressed in CSS pixels at 1.3625.
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _point: (0, 0, 1409, 749))
    controller.handle_panel_message(
        json.dumps({"action": "content_height", "height": 600, "dpr": 1.3625})
    )

    controller._place_window()

    # pywebview multiplies what it is given by the display scale on its own.
    assert abs(geometry["height"] * 1.25 - 600 * 1.3625) <= 1
    assert abs(geometry["width"] * 1.25 - wintray.PANEL_WIDTH * 1.3625) <= 1


def test_pywebview_geometry_is_unchanged_without_a_page_render_scale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    geometry: dict[str, int] = {}
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "newspaper"
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=lambda _code: True,
        resize=lambda width, height: geometry.update(width=width, height=height),
        move=lambda x, y: geometry.update(x=x, y=y),
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _point: (0, 0, 1536, 816))
    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 600}))

    controller._place_window()

    assert geometry["height"] == 600
    assert geometry["width"] == wintray.PANEL_WIDTH


@pytest.mark.parametrize(
    ("page_scale", "expected"),
    [(None, (0, 0, 1536, 826)), (1.3625, (0, 0, 1409, 757))],
)
def test_native_work_area_converts_physical_pixels_to_logical(
    monkeypatch: pytest.MonkeyPatch,
    page_scale: float | None,
    expected: tuple[int, int, int, int],
) -> None:
    class FakeFunction:
        def __init__(self, result: object) -> None:
            self.result = result
            self.argtypes: object = None
            self.restype: object = None

        def __call__(self, *_args: object) -> object:
            return self.result(*_args) if callable(self.result) else self.result

    def get_monitor_info(_monitor: object, info: object) -> bool:
        structure = info._obj  # type: ignore[attr-defined]
        structure.work.left = 0
        structure.work.top = 0
        structure.work.right = 1920
        structure.work.bottom = 1032
        return True

    user32 = SimpleNamespace(
        MonitorFromPoint=FakeFunction(123),
        MonitorFromWindow=FakeFunction(123),
        GetMonitorInfoW=FakeFunction(get_monitor_info),
    )
    monkeypatch.setattr(wintray, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=user32), raising=False)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(native=SimpleNamespace(Handle=123))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    controller._apply_page_scale(page_scale)

    assert _REAL_NATIVE_WORK_AREA(controller, (1169, 2)) == expected


def test_panel_rechecks_native_work_area_before_final_move(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screen = SimpleNamespace(
        x=0,
        y=0,
        width=1920,
        height=1080,
        frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=1032),
        scale=1.25,
    )
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=[screen]))
    areas = iter([None, (0, 0, 1536, 826)])
    geometry: dict[str, int] = {}
    javascript: list[str] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "newspaper"
    controller.window = _window(
        x=0,
        y=0,
        native=_form(
            browser=SimpleNamespace(webview=SimpleNamespace(ExecuteScriptAsync=evaluate_js))
        ),
        evaluate_js=evaluate_js,
        resize=lambda width, height: geometry.update(width=width, height=height),
        move=lambda x, y: geometry.update(x=x, y=y),
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _point: next(areas))

    controller._place_window()

    assert len(javascript) == 2
    assert geometry["y"] + geometry["height"] <= 826 - 12


def test_panel_zoom_uses_saved_position_monitor_before_window_move(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 1461, "y": 3}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1536,
            height=864,
            frame=SimpleNamespace(Left=0, Top=0, Right=1536, Bottom=826),
            scale=1.25,
        ),
        SimpleNamespace(
            x=1536,
            y=0,
            width=1920,
            height=1400,
            frame=SimpleNamespace(Left=1536, Top=0, Right=3456, Bottom=1350),
            scale=1.25,
        ),
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    javascript: list[str] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "newspaper"
    controller.window = _window(
        x=1800,
        y=100,
        evaluate_js=evaluate_js,
        resize=lambda _width, _height: None,
        move=lambda _x, _y: None,
    )
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.25)

    controller._place_window()

    assert "usageApplyPanelZoom(0.6802374893977947, 1179)" in javascript[-1]


def test_panel_scrolls_only_when_minimum_scale_cannot_fit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screen = SimpleNamespace(
        x=0,
        y=0,
        width=1920,
        height=1080,
        frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=560),
        scale=1.0,
    )
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=[screen]))
    javascript: list[str] = []
    sizes: list[tuple[int, int]] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda width, height: sizes.append((width, height)),
        move=lambda _x, _y: None,
    )
    controller._content_height = 1064
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.0)

    controller._place_window()

    assert "usageApplyPanelZoom(0.6, 1064, true)" in javascript[-1]
    assert sizes[-1][1] == 536


def test_high_dpi_panel_zoom_can_fit_below_css_legibility_floor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=2560,
            height=1440,
            frame=SimpleNamespace(Left=0, Top=0, Right=2560, Bottom=1258),
            scale=1.0,
        )
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    javascript: list[str] = []
    mutations: list[tuple[str, int, int]] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda *_args: None,
    )
    controller._content_height = 1064
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 2.25)

    controller._place_window()

    assert "usageApplyPanelZoom(0.5028195488721805, 1064)" in javascript[-1]
    assert mutations[0] == ("resize", 191, 535)


def test_standard_dpi_panel_zoom_keeps_css_legibility_floor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1920,
            height=1080,
            frame=SimpleNamespace(Left=0, Top=0, Right=1920, Bottom=560),
            scale=1.0,
        )
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    javascript: list[str] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return True

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda *_args: None,
        move=lambda *_args: None,
    )
    controller._content_height = 1064
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: 1.0)

    controller._place_window()

    assert "usageApplyPanelZoom(0.6, 1064, true)" in javascript[-1]


def test_content_height_keeps_the_panels_natural_height(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    screens = [
        SimpleNamespace(
            x=0,
            y=0,
            width=1536,
            height=1080,
            frame=SimpleNamespace(Left=0, Top=0, Right=1536, Bottom=1040),
        ),
        SimpleNamespace(
            x=1536,
            y=0,
            width=1280,
            height=720,
            frame=SimpleNamespace(Left=1536, Top=0, Right=2816, Bottom=700),
        ),
    ]
    monkeypatch.setitem(sys.modules, "webview", SimpleNamespace(screens=screens))
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(x=1700, y=100)

    controller._apply_content_height(1000)

    assert controller.panel_height() == 1000


def test_failed_panel_zoom_does_not_resize_window_to_scaled_height(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mutations: list[tuple[str, int, int]] = []
    zoom_ready = False

    javascript: list[str] = []

    def evaluate_js(code: str) -> bool:
        javascript.append(code)
        return zoom_ready

    window = _window(
        x=0,
        y=0,
        evaluate_js=evaluate_js,
        resize=lambda width, height: mutations.append(("resize", width, height)),
        move=lambda x, y: mutations.append(("move", x, y)),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = window
    controller._content_height = 1000
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))

    controller._place_window()

    assert mutations == []
    assert "usageApplyPanelZoom(0.776, 1000)" in javascript[-1]

    zoom_ready = True
    controller._place_window()

    assert mutations == [("resize", 295, 776), ("move", 693, 12)]


def test_background_window_mutation_is_dispatched_to_ui_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    main_thread_id = threading.get_ident()
    mutation_threads: list[int] = []
    javascript_threads: list[int] = []
    scheduling_threads: list[int] = []
    scheduled_drains: list[Callable[[], None]] = []

    def begin_invoke(callback: Callable[[], None]) -> None:
        scheduling_threads.append(threading.get_ident())
        scheduled_drains.append(callback)

    def evaluate_js(_code: str) -> bool:
        javascript_threads.append(threading.get_ident())
        return True

    native = SimpleNamespace(InvokeRequired=True, BeginInvoke=begin_invoke)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = SimpleNamespace(
        native=native,
        evaluate_js=evaluate_js,
        resize=lambda _width, _height: mutation_threads.append(threading.get_ident()),
        move=lambda _x, _y: mutation_threads.append(threading.get_ident()),
    )
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    worker = threading.Thread(target=controller._place_window)
    worker.start()
    worker.join()

    assert mutation_threads == []
    assert javascript_threads == [worker.ident]
    assert len(scheduling_threads) == 1
    assert scheduling_threads[0] != main_thread_id
    scheduled_drains.pop()()
    assert mutation_threads == [main_thread_id, main_thread_id]
    assert javascript_threads == [worker.ident]


def test_load_preferences_non_utf8(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_bytes(b"\xff\xfe\x00bad")
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)

    assert prefs._load_preferences() == {}


def test_reset_panel_position_clears_preference_and_repositions_visible_window(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_path = tmp_path / "usage-preferences.json"
    preferences_path.write_text(
        json.dumps({"usage.windowPosition": {"x": 123, "y": 234}}), encoding="utf-8"
    )
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_path)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    calls: list[bool] = []
    monkeypatch.setattr(
        controller, "_place_window", lambda *, force_default=False: calls.append(force_default)
    )

    controller.reset_panel_position()

    assert "usage.windowPosition" not in prefs._load_preferences()
    assert calls == [True]


def test_switch_panel_keeps_dragged_position_before_new_height_is_measured(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Regression: switch_panel() used to reset _content_height to None, so
    # on_loaded() clamped the just-dragged position against PANEL_HEIGHTS'
    # near-fullscreen placeholder for the new panel before its real height
    # was measured, snapping a dragged window back up to the top of the
    # screen on every switch.
    moves: list[tuple[int, int]] = []
    window = _window(
        x=0,
        y=0,
        resize=lambda *args: None,
        move=lambda x, y: moves.append((x, y)),
        show=lambda: None,
        hide=lambda: None,
        load_url=lambda html: None,
        evaluate_js=lambda code: None,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    controller.window = window
    controller.visible = True
    controller.active_panel_id = "world_cup"
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1920, 1080))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda point: (0, 0, 1920, 1080))

    controller._place_window()
    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 700}))
    window.x, window.y = 300, 200  # simulates the user dragging the window here

    controller.switch_panel("cloud_observation")  # PANEL_HEIGHTS[...] == 1006
    controller.on_loaded()

    assert moves[-1] == (300, 200)

    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 650}))

    assert moves[-1] == (300, 200)


def test_switch_panel_ignores_empty_document_height(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    moves: list[tuple[int, int]] = []
    scripts: list[str] = []

    def evaluate_js(code: str) -> bool:
        scripts.append(code)
        return True

    window = _window(
        x=0,
        y=0,
        resize=lambda *args: None,
        move=lambda x, y: moves.append((x, y)),
        load_url=lambda url: None,
        evaluate_js=evaluate_js,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    controller.window = window
    controller.visible = True
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda point: (0, 0, 1000, 800))

    controller._place_window()
    controller.handle_panel_message({"action": "content_height", "height": 1000})
    window.x, window.y = 680, 0
    controller.switch_panel("cloud_observation")
    moves.clear()
    controller.handle_panel_message({"action": "content_height", "height": 500})

    assert controller._content_height == 1000
    assert moves == []
    controller.on_loaded()
    assert moves[-1][0] == 680
    state_index = next(i for i, code in enumerate(scripts) if "usageApplyState" in code)
    invalidate_index = next(
        i for i, code in enumerate(scripts) if "usageInvalidateContentHeight" in code
    )
    assert state_index < invalidate_index
    controller.handle_panel_message({"action": "content_height", "height": 950})
    assert controller._content_height == 950


def test_hidden_switch_injects_state_and_accepts_new_height(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mutations: list[str] = []
    scripts: list[str] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    controller.window = _window(
        resize=lambda *args: mutations.append("resize"),
        move=lambda *args: mutations.append("move"),
        show=lambda: mutations.append("show"),
        load_url=lambda url: None,
        evaluate_js=lambda code: scripts.append(code),
    )

    controller.switch_panel("cloud_observation")
    controller.on_loaded()

    assert mutations == []
    assert len(scripts) == 3
    assert "backgroundColor" in scripts[0]
    assert "usageApplyState" in scripts[1]
    assert "usageInvalidateContentHeight" in scripts[2]
    controller.handle_panel_message({"action": "content_height", "height": 950})
    assert controller._content_height == 950
    assert mutations == []


def test_late_loaded_handler_keeps_ignoring_the_next_panels_empty_height(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    switches = ["matrix"]

    def evaluate_js(code: str) -> None:
        # The next switch starts while the previous document is still handled.
        if "usageApplyState" in code and switches:
            controller.switch_panel(switches.pop())

    controller.window = _window(load_url=lambda url: None, evaluate_js=evaluate_js)
    controller._content_height = 1000

    controller.switch_panel("cloud_observation")
    controller.on_loaded()
    controller.handle_panel_message({"action": "content_height", "height": 500})
    assert controller._content_height == 1000

    controller.on_loaded()
    controller.handle_panel_message({"action": "content_height", "height": 950})
    assert controller._content_height == 950


def test_switch_panel_keeps_dragged_position_on_secondary_monitor(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Regression: _working_area() only ever reports the *primary* monitor's
    # work area (that's what SPI_GETWORKAREA returns). Clamping a dragged
    # window against it snapped the window back onto the primary monitor on
    # every panel switch, even when the user deliberately dragged it onto a
    # secondary display.
    primary = (0, 0, 1920, 1080)
    secondary = (1920, 0, 4480, 1400)  # a monitor to the right of the primary

    def work_area_for_point(point: tuple[int, int] | None) -> tuple[int, int, int, int]:
        if point is not None and point[0] >= 1920:
            return secondary
        return primary

    moves: list[tuple[int, int]] = []
    window = _window(
        x=0,
        y=0,
        resize=lambda *args: None,
        move=lambda x, y: moves.append((x, y)),
        show=lambda: None,
        hide=lambda: None,
        load_url=lambda html: None,
        evaluate_js=lambda code: None,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    controller.window = window
    controller.visible = True
    controller.active_panel_id = "world_cup"
    monkeypatch.setattr(controller, "_working_area", lambda: primary)
    monkeypatch.setattr(controller, "_work_area_for_point", work_area_for_point)

    controller._place_window()
    controller.handle_panel_message(json.dumps({"action": "content_height", "height": 700}))
    window.x, window.y = 2200, 300  # simulates dragging the window onto the secondary monitor

    controller.switch_panel("cloud_observation")
    controller.on_loaded()

    assert moves[-1] == (2200, 300)


def test_js_api_forwards_panel_message() -> None:
    received: list[object] = []
    controller = SimpleNamespace(handle_panel_message=received.append)

    wintray._JSApi(controller).postMessage("refresh")  # type: ignore[arg-type]

    assert received == ["refresh"]


def test_js_api_returns_panel_menu_data() -> None:
    menu = [{"label": "Menu"}]
    controller = SimpleNamespace(handle_panel_message=lambda _message: menu)

    result = wintray._JSApi(controller).postMessage("open_menu")  # type: ignore[arg-type]

    assert result == menu


def test_switch_panel_message_returns_menu_instead_of_cycling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    switched_to: list[str] = []
    monkeypatch.setattr(controller, "switch_panel", switched_to.append)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: True)

    menu = controller.handle_panel_message("switch")

    assert isinstance(menu, list)
    assert any(entry.get("i18nKey") == "switch_panel" for entry in menu)
    assert switched_to == []


def test_selected_panel_switch_waits_for_bridge_promise_and_debounces(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scheduled: list[FakeTimer] = []

    class FakeTimer:
        def __init__(self, delay: float, callback: object) -> None:
            self.delay = delay
            self.callback = callback
            scheduled.append(self)

        def start(self) -> None:
            return None

        def fire(self) -> None:
            assert callable(self.callback)
            self.callback()

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    switched_to: list[str] = []
    monkeypatch.setattr(controller, "switch_panel", switched_to.append)
    monkeypatch.setattr(threading, "Timer", FakeTimer)

    controller.handle_panel_message(json.dumps({"action": "switch_panel", "panel_id": "matrix"}))
    controller.handle_panel_message(json.dumps({"action": "switch_panel", "panel_id": "win95"}))

    assert len(scheduled) == 1
    assert scheduled[0].delay == 0.05
    scheduled[0].fire()

    assert switched_to == ["matrix"]


def test_settings_menu_commands_keep_menu_open() -> None:
    commands: list[wintray_menu.MenuCommand] = []

    def walk(entries: tuple[wintray_menu.MenuEntry, ...]) -> None:
        for entry in entries:
            if isinstance(entry, wintray_menu.MenuGroup):
                walk(entry.children)
            elif isinstance(entry, wintray_menu.MenuCommand):
                commands.append(entry)

    walk(wintray_menu.windows_menu_model())
    assert sum(command.action == "toggle_label_provider" for command in commands) == 5
    assert sum(command.action == "toggle_hide_section" for command in commands) == 5
    # Once in the panel menu, once in the tray menu.
    assert sum(command.action == "toggle_quota_notifications" for command in commands) == 2
    assert sum(command.action == "select_quota_threshold" for command in commands) == 10
    stay_open = [
        command
        for command in commands
        if command.checked_by is not None or command.threshold is not None
    ]
    close_after = [command for command in commands if command not in stay_open]
    assert stay_open
    assert all(command.keep_menu_open for command in stay_open)
    assert all(not command.keep_menu_open for command in close_after)
    assert {"open_panel_picker", "open_blog", "check_update", "report_issue"}.issubset(
        {command.action for command in close_after}
    )


def test_panel_menu_settings_commands_have_keep_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    commands: list[dict[str, object]] = []

    def walk(entries: list[dict[str, object]]) -> None:
        for entry in entries:
            if "children" in entry:
                walk(cast(list[dict[str, object]], entry["children"]))
            elif "action" in entry:
                commands.append(entry)

    walk(controller._panel_menu_data())
    keep_open_counts = {
        "set_tray_provider": 2,
        "set_tray_value_mode": 2,
        "toggle_label_provider": 5,
        "toggle_quota_label": 1,
        "toggle_hide_section": 5,
        "set_language": 1 + len(LANGUAGE_CHOICES),
        "toggle_login": 1,
        "toggle_quota_notifications": 1,
        "select_quota_threshold": 5,
        "toggle_window_keeper": 1,
        "toggle_session_resume": 1,
        "toggle_terse_mode": 1,
        "toggle_statusline": 1,
        "toggle_claude_pane": 1,
        "toggle_claude_beginner": 1,
        "toggle_quota_aware": 1,
    }
    for action, count in keep_open_counts.items():
        items = [item for item in commands if item["action"] == action]
        assert len(items) == count
        assert all(item["keepOpen"] is True for item in items)
    close_actions = {
        str(item["action"]) for item in commands if item["action"] not in keep_open_counts
    }
    assert {"open_panel_picker", "open_blog", "check_update", "report_issue"} <= close_actions
    for item in commands:
        if item["action"] not in keep_open_counts:
            assert "keepOpen" not in item
    assert any(item["action"] == "set_tray_value_mode" for item in commands)
    assert any(item["action"] == "toggle_quota_label" for item in commands)


def test_panel_menu_script_refreshes_multiselect_without_closing() -> None:
    html = wintray.panel_html("classic.html")

    assert "if (item.keepOpen) {" in html
    assert "return post('open_menu').then(function(items) {" in html
    assert "post(item.action, extra).then(refreshMenu, refreshMenu);" in html
    assert "if (menuRoot && Array.isArray(items))" in html
    assert "var scrollTop = menu.scrollTop;" in html
    assert "renderMenu(menu, items);" in html
    assert "menu.scrollTop = scrollTop;" in html
    assert "menuPath = [];\n    post('open_menu')" in html
    assert "} else {\n        closeMenu();\n        post(item.action, extra);" in html
    assert "usage-panel-menu-back" in html
    assert "menuPath.pop();" in html
    assert "menuPath.push(item.i18nKey);" in html
    assert "usage-panel-menu-grid" not in html
    assert "expandedGroups" not in html
    assert "usage-panel-menu-submenu" not in html


def test_panel_menu_script_sends_back_every_argument_in_the_model() -> None:
    def arguments(entries: Iterable[wintray_menu.MenuEntry]) -> set[str]:
        names: set[str] = set()
        for entry in entries:
            if isinstance(entry, wintray_menu.MenuGroup):
                names |= arguments(entry.children)
            elif isinstance(entry, wintray_menu.MenuCommand) and entry.argument_name:
                names.add(entry.argument_name)
        return names

    model = wintray_menu.windows_menu_model("basketball", [("orlando-magic", "ORL  Magic")])
    names = arguments(wintray_menu.entries_for_surface(model, wintray_menu.PANEL))
    assert "team" in names
    assert "league" not in names
    html = wintray.panel_html("classic.html")
    assert [name for name in names if f": item.{name} }}" not in html] == []


def test_panel_menu_script_toggles_check_immediately_for_keep_open_items() -> None:
    html = wintray.panel_html("classic.html")
    keep_open_block = html.split("      if (item.keepOpen) {", 1)[1].split(
        "        post(item.action, extra)", 1
    )[0]

    assert "if (item.radio) {" in keep_open_block
    assert "row.parentNode.querySelectorAll('.usage-panel-menu-item')" in keep_open_block
    assert "querySelector('.usage-panel-menu-check')" in keep_open_block
    assert "setAttribute('aria-checked', 'false')" in keep_open_block
    assert "check.textContent = '✓';" in keep_open_block
    assert "row.setAttribute('aria-checked', 'true');" in keep_open_block
    assert "var nextChecked = check.textContent !== '✓';" in keep_open_block
    assert "check.textContent = nextChecked ? '✓' : '';" in keep_open_block
    assert "row.setAttribute('aria-checked', String(nextChecked));" in keep_open_block


def test_football_menu_and_actions_follow_current_windows_document(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from usage_common import football_scores

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.active_panel_id = "classic"
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    assert not any(
        item.get("i18nKey") == "football_favorites_menu" for item in controller._panel_menu_data()
    )
    controller.active_panel_id = "world_cup"
    controller.visible = True
    scripts: list[str] = []
    webview = SimpleNamespace(ExecuteScriptAsync=scripts.append)
    controller.window = SimpleNamespace(
        native=SimpleNamespace(browser=SimpleNamespace(webview=webview))
    )
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())

    monkeypatch.setattr(controller._football_requests, "teams", lambda _: [("arsenal", "Arsenal")])
    items = controller._panel_menu_data()
    index = next(
        i for i, item in enumerate(items) if item.get("i18nKey") == "football_favorites_menu"
    )
    assert items[index - 1]["i18nKey"] == "hide_sections_menu"
    choices = cast(list[dict[str, Any]], items[index]["children"])
    assert [(row["action"], row["team"]) for row in choices] == [("set_score_favorite", "arsenal")]
    tray_entries = wintray_menu.entries_for_surface(
        wintray_menu.windows_menu_model("world_cup"), wintray_menu.TRAY
    )
    assert not any(
        getattr(entry, "i18n_key", None) == "football_favorites_menu" for entry in tray_entries
    )

    controller.handle_panel_message('{"action":"set_world_cup_folded","folded":"true"}')
    assert football_scores.football_projects_folded() is False
    controller.handle_panel_message('{"action":"set_world_cup_folded","folded":true}')
    assert football_scores.football_projects_folded() is True
    monkeypatch.setattr(wintray, "_load_panel_html", lambda _: "<head>{{WORLD_CUP_FOLDED}}</head>")
    assert "1</head>" in wintray.panel_html("world_cup.html")
    opened: list[str] = []
    monkeypatch.setattr("wintray.app.webbrowser.open", opened.append)
    controller.handle_panel_message('{"action":"open_sportscore","url":"https://example.invalid"}')
    assert opened == ["https://sportscore.com/"]

    guards: list[Callable[[], bool]] = []
    replies: list[Callable[[str], None]] = []

    def request(
        _dispatch: Callable[[Callable[[], None]], None],
        current: Callable[[], bool],
        reply: Callable[[str], None],
    ) -> None:
        guards.append(current)
        if current():
            replies.append(reply)

    monkeypatch.setattr(controller._football_requests, "request", request)
    for league in ("off", "unknown", ["bundesliga"]):
        controller.handle_panel_message(
            json.dumps({"action": "set_score_league", "league": league})
        )
    assert football_scores.football_league() == football_scores.DEFAULT_LEAGUE
    assert not guards
    controller.handle_panel_message('{"action":"set_score_league","league":"bundesliga"}')
    assert football_scores.football_league() == "bundesliga"
    assert guards[0]()
    assert len(replies) == 1
    replies[0]("score response")
    assert scripts == ["score response"]
    controller._football_panel_generation = object()
    replies[0]("stale response")
    assert scripts == ["score response"]
    controller.visible = False
    controller.handle_panel_message('{"action":"football_scores"}')
    assert len(replies) == 1

    assert not guards[0]()
    controller.visible = True
    controller.handle_panel_message('{"action":"football_scores"}')
    assert guards[-1]()
    controller.stopping.set()
    assert not guards[-1]()


def _panel_menu_row(controller: wintray._WindowsTrayController, key: str) -> dict[str, object]:
    pending = list(controller._panel_menu_data())
    while pending:
        row = pending.pop(0)
        if row.get("i18nKey") == key:
            return row
        pending.extend(cast(list[dict[str, object]], row.get("children", [])))
    raise AssertionError(f"{key} is not in the panel menu")


def test_panel_menu_data_is_localized_and_reads_current_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.active_panel_id = "matrix"
    monkeypatch.setattr(wintray, "_hide_claude_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_agy_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_hide_grok_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_muse_enabled", lambda: True)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_quota_notifications_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_window_keeper_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_session_resume_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_terse_mode_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_claude_pane_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_claude_beginner_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_quota_aware_enabled", lambda: True)

    menu = controller._panel_menu_data()

    assert menu[-2] == {"i18nKey": "panel_blog", "label": "Blog", "action": "open_blog"}
    assert [entry.get("i18nKey", entry.get("type")) for entry in menu] == [
        "switch_panel",
        "hide_sections_menu",
        "tray_taskbar_menu",
        "separator",
        "reminders_menu",
        "ai_tools_menu",
        "general_menu",
        "separator",
        "panel_blog",
        "report_issue",
    ]
    assert menu[0] == {
        "i18nKey": "switch_panel",
        "label": "Switch Panel…  6 new",
        "action": "open_panel_picker",
    }
    hidden_sections = cast(list[dict[str, object]], menu[1]["children"])
    assert [item["checked"] for item in hidden_sections] == [True, False, True, False, True]
    tray_taskbar = cast(list[dict[str, object]], menu[2]["children"])
    assert tray_taskbar[3]["checked"] is False
    reminders = cast(list[dict[str, object]], menu[4]["children"])
    assert [item.get("i18nKey", item.get("type")) for item in reminders[:3]] == [
        "window_keeper_menu",
        "separator",
        "quota_notifications_menu",
    ]
    assert reminders[0]["checked"] is True
    assert reminders[2]["checked"] is False
    general = cast(list[dict[str, object]], menu[6]["children"])
    assert [item["i18nKey"] for item in general] == [
        "language_menu",
        "launch_at_login",
        "check_update",
    ]
    assert general[1]["checked"] is True
    ai_tools = cast(list[dict[str, object]], menu[5]["children"])
    assert ai_tools[0]["checked"] is True
    assert ai_tools[1]["checked"] is False
    assert ai_tools[2] == {"type": "separator"}
    assert ai_tools[3]["hint"] is True
    claude_code = ai_tools[4:]
    assert [item.get("i18nKey", item.get("type")) for item in claude_code] == [
        "statusline_sync_menu",
        "claude_pane_section_menu",
        "claude_beginner_menu",
        "quota_aware_menu",
    ]
    assert claude_code[0]["action"] == "toggle_statusline"
    assert [item["checked"] for item in claude_code[1:]] == [True, False, True]


def test_tray_taskbar_menu_contains_panel_entries_in_order() -> None:
    panel_model = wintray_menu.entries_for_surface(
        wintray_menu.windows_menu_model(), wintray_menu.PANEL
    )
    group = next(
        entry
        for entry in panel_model
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_taskbar_menu"
    )
    assert [
        "separator" if isinstance(entry, wintray_menu.MenuSeparator) else entry.i18n_key
        for entry in wintray_menu.entries_for_surface(group.children, wintray_menu.PANEL)
    ] == [
        "tray_provider_menu",
        "tray_value_menu",
        "separator",
        "quota_label_menu",
        "quota_label_providers_menu",
    ]


def test_taskbar_services_hint_and_enabled_state() -> None:
    taskbar_group = next(
        entry
        for entry in wintray_menu.windows_menu_model()
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_taskbar_menu"
    )
    services = next(
        entry
        for entry in taskbar_group.children
        if isinstance(entry, wintray_menu.MenuGroup)
        and entry.i18n_key == "quota_label_providers_menu"
    )
    assert services.enabled_by == "quota_label"
    hint = services.children[-1]
    assert isinstance(hint, wintray_menu.MenuCommand)
    assert hint.i18n_key == "quota_label_providers_hint"
    assert hint.enabled is False
    assert hint.hint is True
    assert hint.action == ""
    assert hint.surfaces == frozenset({wintray_menu.PANEL, wintray_menu.TRAY})
    for surface in (wintray_menu.PANEL, wintray_menu.TRAY):
        assert wintray_menu.entries_for_surface(services.children, surface)[-1] is hint

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    pystray = SimpleNamespace(Menu=lambda *items: items, MenuItem=lambda *_args, **kw: kw)
    tray_item = wintray._tray_menu_entry(pystray, controller, services)
    for enabled in (False, True, False):
        controller.quota_label_enabled = enabled
        panel_item = wintray._panel_menu_entry(controller, services)
        if enabled:
            assert "disabled" not in panel_item
        else:
            assert panel_item["disabled"] is True
        assert tray_item["enabled"](None) is enabled
    assert wintray._panel_menu_entry(controller, hint) == {
        "i18nKey": "quota_label_providers_hint",
        "label": "Pick 1 to 4",
        "hint": True,
    }
    assert wintray._tray_menu_entry(pystray, controller, hint)["enabled"] is False


def test_native_taskbar_services_enabled_updates_live() -> None:
    pystray = pytest.importorskip("pystray", reason="pystray is a Windows-only extra")
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    taskbar_group = next(
        entry
        for entry in wintray_menu.windows_menu_model()
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_taskbar_menu"
    )
    services = next(
        entry
        for entry in taskbar_group.children
        if isinstance(entry, wintray_menu.MenuGroup)
        and entry.i18n_key == "quota_label_providers_menu"
    )
    item = wintray._tray_menu_entry(pystray, controller, services)
    for enabled in (False, True, False):
        controller.quota_label_enabled = enabled
        assert item.enabled is enabled
    hint = tuple(item.submenu)[-1]
    assert hint.text == "Pick 1 to 4"
    assert hint.enabled is False


def test_panel_menu_rows_use_aligned_dom_labels_and_noninteractive_hints() -> None:
    html = wintray.panel_html("classic.html")
    script = html.split("  function menuItem(item) {", 1)[1].split("  function showMenu", 1)[0]
    assert "innerHTML" not in script
    assert "check.className = 'usage-panel-menu-check';" in script
    assert "check.textContent = !item.children && item.checked ? '✓' : '';" in script
    assert "label.className = 'usage-panel-menu-label';" in script
    assert script.count("row.appendChild(check);") == 2
    assert script.count("row.appendChild(label);") == 2
    assert "row.textContent" not in script
    hint_script = script.split("    if (item.hint) {", 1)[1].split("    if (item.children)", 1)[0]
    assert "document.createElement('div')" in hint_script
    assert "hint.className = 'usage-panel-menu-hint';" in hint_script
    assert "hint.appendChild(check);" in hint_script
    assert "hint.appendChild(label);" in hint_script
    assert "return hint;" in hint_script
    assert "addEventListener" not in hint_script
    assert "tabIndex" not in hint_script
    assert "row.disabled = !!item.disabled;" in script
    assert "label.textContent = item.label + '  ›';" in script
    assert "width: 1.3em;" in html


def test_panel_and_tray_menus_render_the_shared_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeMenuItem:
        def __init__(self, label: str, action: object, **kwargs: object) -> None:
            self.label = label
            self.action = action
            self.kwargs = kwargs

    class FakeMenu:
        SEPARATOR = object()

        def __init__(self, *items: object) -> None:
            self.items = items

    fake_pystray = SimpleNamespace(Menu=FakeMenu, MenuItem=FakeMenuItem)
    monkeypatch.setitem(sys.modules, "pystray", fake_pystray)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    quit_calls: list[str] = []
    monkeypatch.setattr(controller, "quit", lambda *_args: quit_calls.append("quit"))
    # The panel payload resolves every check eagerly (it is serialized JSON, not
    # a callback), so building it reaches win_login_item -> winreg. Stub it the
    # way the other panel-menu test does, or this cannot run on the macOS CI.
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: True)

    model = wintray_menu.windows_menu_model()
    panel_model = wintray_menu.entries_for_surface(model, wintray_menu.PANEL)
    tray_model = wintray_menu.entries_for_surface(model, wintray_menu.TRAY)
    panel_payload = controller._panel_menu_data()
    tray_menu = wintray._menu(controller)

    def model_keys(entries: tuple[wintray_menu.MenuEntry, ...]) -> list[str]:
        return [
            "separator" if isinstance(entry, wintray_menu.MenuSeparator) else entry.i18n_key
            for entry in entries
        ]

    assert [entry.get("i18nKey", entry.get("type")) for entry in panel_payload] == model_keys(
        panel_model
    )
    assert [
        "separator" if item is FakeMenu.SEPARATOR else item.label for item in tray_menu.items[1:]
    ] == [
        "Switch Panel…  6 new",
        *[
            "separator"
            if isinstance(entry, wintray_menu.MenuSeparator)
            else wintray._without_power_glyph(_t("en", entry.i18n_key))
            for entry in tray_model[1:]
        ],
    ]
    assert model_keys(tray_model) == [
        "switch_panel",
        "tray_taskbar_menu",
        "language_menu",
        "quota_notifications_menu",
        "report_issue",
        "reset_panel_position",
        "separator",
        "quit",
    ]
    assert tray_menu.items[0].kwargs == {"default": True, "visible": False}
    assert tray_menu.items[1].action == controller.open_panel_picker
    tray_menu.items[-1].action(None, None)
    assert quit_calls == ["quit"]


@pytest.mark.parametrize("_panel_id,_key,filename", wintray.WINDOWS_PANELS)
def test_panel_body_keeps_refresh_and_quit_escape_controls(
    _panel_id: str, _key: str, filename: str
) -> None:
    html = wintray.panel_html(filename)

    assert 'data-action="refresh"' in html
    assert 'data-action="quit"' in html


def test_windows_picker_uses_the_shared_page_and_its_own_bridge() -> None:
    html = wintray.panel_html("picker.html")
    assert 'window.usageHost = "windows"' in html
    assert "window.webkit.messageHandlers.usage" in html
    assert "pywebviewready" in html
    assert "{{I18N_BUNDLE}}" not in html
    assert "usageApplyStateWithDynamicHeight" not in html


@pytest.mark.parametrize("_panel_id,_key,filename", wintray.WINDOWS_PANELS)
def test_panel_html_removes_the_power_glyph(_panel_id: str, _key: str, filename: str) -> None:
    html = wintray.panel_html(filename)

    assert "⏻" not in html
    assert '"quit": "結束"' in html
    assert '"quit": "⏻ 結束"' not in html


def test_tray_quit_label_removes_the_power_glyph() -> None:
    class FakeMenuItem:
        def __init__(self, label: str, action: object, **kwargs: object) -> None:
            self.label = label

    class FakeMenu:
        SEPARATOR = object()

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "zh-TW"
    entry = wintray_menu.MenuCommand("quit", "quit", surfaces=frozenset({wintray_menu.TRAY}))
    item = wintray._tray_menu_entry(
        SimpleNamespace(Menu=FakeMenu, MenuItem=FakeMenuItem), controller, entry
    )

    assert "⏻" not in item.label
    assert item.label == item.label.lstrip()


@pytest.mark.parametrize(
    ("payload", "method", "expected"),
    [
        ({"action": "open_blog"}, "open_blog", ()),
        ({"action": "set_tray_provider", "provider": "codex"}, "set_tray_provider", ("codex",)),
        ({"action": "set_tray_value_mode", "mode": "used"}, "set_tray_value_mode", ("used",)),
        ({"action": "toggle_quota_label"}, "toggle_quota_label", ()),
        ({"action": "reset_panel_position"}, "reset_panel_position", ()),
        ({"action": "switch_panel", "panel_id": "matrix"}, "_schedule_panel_switch", ("matrix",)),
        (
            {"action": "toggle_hide_section", "preference_key": "hide_codex_section"},
            "toggle_hide_section",
            ("hide_codex_section",),
        ),
        (
            {"action": "toggle_hide_section", "preference_key": "hide_grok_section"},
            "toggle_hide_section",
            ("hide_grok_section",),
        ),
        ({"action": "refresh"}, "refresh", ()),
        ({"action": "toggle_login"}, "toggle_login", ()),
        ({"action": "toggle_quota_notifications"}, "toggle_quota_notifications", ()),
        ({"action": "toggle_window_keeper"}, "toggle_window_keeper", ()),
        ({"action": "toggle_session_resume"}, "_toggle_session_resume_in_background", ()),
        ({"action": "toggle_terse_mode"}, "_toggle_terse_mode_in_background", ()),
        ({"action": "toggle_claude_pane"}, "_toggle_claude_pane_in_background", ()),
        ({"action": "toggle_claude_beginner"}, "_toggle_claude_beginner_in_background", ()),
        ({"action": "toggle_quota_aware"}, "_toggle_quota_aware_in_background", ()),
        ({"action": "toggle_statusline"}, "_toggle_statusline", ()),
        ({"action": "check_update"}, "check_update", ()),
        ({"action": "quit"}, "quit", ()),
    ],
)
def test_panel_menu_actions_dispatch_to_controller_methods(
    monkeypatch: pytest.MonkeyPatch,
    payload: dict[str, str],
    method: str,
    expected: tuple[str, ...],
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(controller, method, lambda *args: calls.append(args))

    controller.handle_panel_message(json.dumps(payload))

    assert calls == [expected]


def test_switching_to_the_current_panel_does_not_reload_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "matrix"
    calls: list[str] = []
    monkeypatch.setattr(controller, "_schedule_panel_switch", calls.append)

    controller.handle_panel_message(json.dumps({"action": "switch_panel", "panel_id": "matrix"}))

    assert calls == []


@pytest.mark.parametrize(
    ("action", "method"),
    [
        ("toggle_session_resume", "_toggle_session_resume_in_background"),
        ("toggle_terse_mode", "_toggle_terse_mode_in_background"),
        ("toggle_claude_pane", "_toggle_claude_pane_in_background"),
        ("toggle_claude_beginner", "_toggle_claude_beginner_in_background"),
        ("toggle_quota_aware", "_toggle_quota_aware_in_background"),
        ("toggle_statusline", "_toggle_statusline"),
    ],
)
def test_handle_panel_message_runs_background_toggles_synchronously(
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    method: str,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    caller_thread = threading.current_thread()
    seen_threads: list[threading.Thread] = []

    monkeypatch.setattr(
        threading,
        "Thread",
        lambda *_args, **_kwargs: pytest.fail("panel toggle must not spawn a background thread"),
    )
    monkeypatch.setattr(controller, method, lambda: seen_threads.append(threading.current_thread()))

    controller.handle_panel_message(json.dumps({"action": action}))

    assert seen_threads == [caller_thread]


@pytest.mark.parametrize("panel_id", ["matrix", "aquarium", "win95"])
def test_card_order_persists_into_the_next_loaded_panel(
    monkeypatch: pytest.MonkeyPatch,
    panel_id: str,
) -> None:
    preferences: dict[str, object] = {}
    injected: list[str] = []
    loaded: list[str] = []
    window = _window(
        evaluate_js=injected.append,
        load_url=loaded.append,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = window
    controller.visible = True
    order = ["muse", "codex", "claude", "agy", "grok"]

    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences.copy())
    monkeypatch.setattr(menubar_prefs, "_load_preferences", lambda: preferences.copy())
    monkeypatch.setattr(
        menubar_prefs,
        "_save_preferences",
        lambda updated: preferences.update(updated),
    )
    monkeypatch.setattr(controller, "_place_window", lambda: None)

    controller.handle_panel_message(json.dumps({"action": "set_card_order", "order": order}))
    controller.switch_panel(panel_id)
    controller.on_loaded()

    assert preferences["quota_card_order"] == order
    assert controller.latest_state.card_order == tuple(order)
    assert len(loaded) == 1
    state_index = next(
        index
        for index in range(len(injected) - 1, -1, -1)
        if injected[index].startswith("window.usageApplyState(")
    )
    payload = injected[state_index].removeprefix("window.usageApplyState(").removesuffix(")")
    assert json.loads(payload)["cardOrder"] == order
    assert (
        "window.usageInvalidateContentHeight && window.usageInvalidateContentHeight()"
        in injected[state_index + 1 :]
    )


@pytest.mark.parametrize("quitting", [False, True])
def test_run_app_wires_pystray_and_pywebview(
    monkeypatch: pytest.MonkeyPatch,
    quitting: bool,
) -> None:
    events: list[object] = []
    destroy_entered = threading.Event()
    finish_destroy = threading.Event()
    worker: threading.Thread | None = None
    controller: wintray._WindowsTrayController

    class FakeMenuItem:
        def __init__(self, *args: object, **kwargs: object) -> None:
            self.args = args

    class FakeMenu:
        def __init__(self, *items: object) -> None:
            self.items = items

    class FakeIcon:
        def __init__(self, *args: object) -> None:
            events.append(("icon", args[0]))

        def run_detached(self) -> None:
            events.append("run_detached")

    class Event:
        def __iadd__(self, callback: object) -> Event:
            events.append("loaded_handler")
            return self

    window = SimpleNamespace(events=SimpleNamespace(loaded=Event()))

    def destroy() -> None:
        destroy_entered.set()
        if finish_destroy.wait(5):
            events.append("destroy_returned")

    window.destroy = destroy

    def attach(app: wintray._WindowsTrayController, _icon: object, view: object) -> None:
        nonlocal controller
        controller = app
        app.window = view
        app._page_calls = cast(
            Any, SimpleNamespace(close=lambda timeout: events.append(("drain", timeout)))
        )
        app.quota_label = cast(
            Any,
            SimpleNamespace(
                close=lambda: events.append("close_label"),
                obstacles=SimpleNamespace(
                    close=lambda: events.append("close_scan"),
                    join=lambda timeout: events.append(("join", timeout)),
                ),
            ),
        )

    def start(**kwargs: Any) -> None:
        nonlocal worker
        events.append(("start", kwargs["gui"], kwargs["storage_path"], kwargs["private_mode"]))
        if quitting:
            wait_for_quit = controller._quit_finished.wait

            def wait(timeout: float) -> bool:
                events.append(("wait_for_quit", timeout))
                finish_destroy.set()
                return wait_for_quit(timeout)

            monkeypatch.setattr(controller._quit_finished, "wait", wait)
            worker = threading.Thread(target=controller.quit)
            worker.start()
            assert destroy_entered.wait(3)

    def create_window(*args: object, **kwargs: object) -> object:
        events.append(("window", args[0], kwargs["hidden"], kwargs["background_color"]))
        assert "html" not in kwargs
        felt = wintray._WEBVIEW_STORAGE_DIR.parent / "usage-panels" / "usage-felt.html"
        assert kwargs["url"] == felt.as_uri()
        assert felt.stat().st_size > 2 * 1024 * 1024
        return window

    FakeMenu.SEPARATOR = object()  # type: ignore[attr-defined]
    fake_pystray = SimpleNamespace(Icon=FakeIcon, Menu=FakeMenu, MenuItem=FakeMenuItem)
    fake_webview = SimpleNamespace(
        create_window=create_window,
        start=start,
    )
    monkeypatch.setitem(sys.modules, "pystray", fake_pystray)
    monkeypatch.setitem(sys.modules, "webview", fake_webview)
    monkeypatch.setattr(wintray, "draw_tray_icon", lambda value, mode="left": object())
    monkeypatch.setattr(wintray, "_system_background_color", lambda: "#eef2f7")
    monkeypatch.setattr(wintray, "install_tray_menu", lambda icon: events.append("tray_menu"))
    monkeypatch.setattr(wintray._WindowsTrayController, "attach", attach)
    # A tray may genuinely be running on the machine executing the tests.
    monkeypatch.setattr(wintray, "_acquire_single_instance_lock", lambda: True)
    monkeypatch.setattr(wintray, "_release_single_instance_lock", lambda: events.append("release"))
    monkeypatch.setattr(wintray, "_active_panel_id", lambda: "felt")
    monkeypatch.setattr(
        wintray,
        "_user32",
        SimpleNamespace(
            SetProcessDpiAwarenessContext=lambda context: events.append(("dpi", context))
        ),
    )

    try:
        wintray.run_app(mock=True, interval=60)
    finally:
        if worker is not None:
            finish_destroy.set()
            worker.join(3)

    assert wintray._WEBVIEW_STORAGE_DIR.name == "webview"
    assert events == [
        ("dpi", -4),
        ("window", "usage", True, "#eef2f7"),
        "loaded_handler",
        ("icon", "usage"),
        "tray_menu",
        "run_detached",
        ("start", "edgechromium", str(wintray._WEBVIEW_STORAGE_DIR), False),
        *(["close_label", ("drain", 2.0)] if quitting else [("drain", 2.0), "close_scan"]),
        *([("wait_for_quit", 3.0), "destroy_returned"] if quitting else []),
        "release",
        ("join", 10.0),
    ]


def test_felt_file_url_stays_stable_across_panel_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    loaded: list[str] = []
    controller.window = _window(load_url=loaded.append)
    monkeypatch.setattr(wintray, "_save_active_panel_id", lambda _panel: None)
    for panel in ("felt", "classic", "felt"):
        controller.switch_panel(panel)

    directory = wintray._WEBVIEW_STORAGE_DIR.parent / "usage-panels"
    felt = directory / "usage-felt.html"
    assert loaded == [felt.as_uri(), (directory / "usage-classic.html").as_uri(), felt.as_uri()]
    assert felt.stat().st_size > 2 * 1024 * 1024
    html = felt.read_text(encoding="utf-8")
    assert 'window.usageHost = "windows"' in html
    assert "data:image/webp;base64," in html
    assert "usageApplyState" in html


def test_switch_panel_keeps_previous_selection_when_page_cannot_be_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "classic"
    controller.window = _window(load_url=lambda url: pytest.fail(f"unexpected navigation: {url}"))
    monkeypatch.setattr(
        wintray, "_save_active_panel_id", lambda panel: pytest.fail(f"unexpected save: {panel}")
    )

    def fail(_path: Path, _html: str) -> None:
        raise PermissionError("panel directory")

    monkeypatch.setattr(wintray, "_atomic_write_text", fail)
    with pytest.raises(PermissionError, match="panel directory"):
        controller.switch_panel("felt")
    assert controller.active_panel_id == "classic"


def test_on_loaded_does_not_place_hidden_window() -> None:
    # Regression: pywebview's resize()/move() call SetWindowPos with
    # SWP_SHOWWINDOW, so placing the window at document load dragged the bare
    # unrendered panel onto the screen at every launch.
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[str] = []
    controller.window = SimpleNamespace(
        resize=lambda *args: calls.append("resize"),
        move=lambda *args: calls.append("move"),
        show=lambda: calls.append("show"),
        evaluate_js=lambda code: calls.append("evaluate_js"),
        native=None,
    )

    controller.on_loaded()

    assert calls == ["evaluate_js"]


@pytest.mark.parametrize(
    ("background", "switched", "expected"),
    [("#240d19", False, "#240d19"), (None, False, "#eef2f7"), ("#240d19", True, None)],
)
def test_on_loaded_sets_background_for_the_current_panel(
    monkeypatch: pytest.MonkeyPatch, background: str | None, switched: bool, expected: str | None
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "basketball"
    control = SimpleNamespace(DefaultBackgroundColor=None)
    native = _form(BackColor=None, browser=SimpleNamespace(webview=control))
    native_colors = SimpleNamespace(ColorTranslator=SimpleNamespace(FromHtml=lambda value: value))
    monkeypatch.setitem(sys.modules, "System.Drawing", native_colors)
    monkeypatch.setattr(wintray, "_system_background_color", lambda: "#eef2f7")
    monkeypatch.setattr(controller, "_sync_webview2_visibility", lambda: None)
    mutations: list[Callable[[], None]] = []
    monkeypatch.setattr(controller, "_dispatch_window_mutation", mutations.append)
    controller.window = _window(native=native, evaluate_js=lambda _: background)

    controller.on_loaded()
    if switched:
        controller.active_panel_id = "classic"
    assert native.BackColor is None and control.DefaultBackgroundColor is None
    for mutation in mutations:
        mutation()
    assert native.BackColor == control.DefaultBackgroundColor == expected


def test_show_panel_places_window_before_showing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[str] = []
    monkeypatch.setattr(controller, "_place_window", lambda: calls.append("place"))
    monkeypatch.setattr(
        controller, "inject_state", lambda *, force=False: calls.append(f"inject:{force}")
    )
    monkeypatch.setattr(controller, "refresh", lambda **_: calls.append("refresh"))
    controller.window = _window(
        show=lambda: calls.append("show"), hide=lambda: calls.append("hide")
    )

    controller.show_panel()

    assert controller.visible is True
    assert calls == ["place", "show", "inject:True", "refresh"]


def test_window_mutation_waits_until_native_form_exists() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[str] = []
    controller.window = _window(native=None)

    controller._dispatch_window_mutation(lambda: calls.append("first"))

    assert calls == []
    controller.window.native = _form()
    controller._dispatch_window_mutation(lambda: calls.append("second"))
    assert calls == ["first", "second"]


def test_panel_zoom_reports_failure_when_page_script_raises() -> None:
    def evaluate_js(_code: str) -> bool:
        raise RuntimeError("page is reloading")

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(evaluate_js=evaluate_js)

    assert controller._apply_panel_zoom(1.0) is False


def test_show_panel_queues_show_after_placement_on_ui_thread(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    callbacks: list[Callable[[], None]] = []
    calls: list[str] = []
    native = SimpleNamespace(
        Handle=SimpleNamespace(ToInt32=lambda: 1),
        InvokeRequired=True,
        BeginInvoke=lambda callback: callbacks.append(callback),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        native=native,
        x=0,
        y=0,
        resize=lambda *_args: calls.append("resize"),
        move=lambda *_args: calls.append("move"),
        show=lambda: calls.append("show"),
    )
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: None)
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)

    controller.show_panel()

    assert calls == []
    callbacks.pop()()
    assert calls == ["resize", "move", "show"]


def test_queued_show_panel_does_not_show_after_being_hidden(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    callbacks: list[Callable[[], None]] = []
    calls: list[str] = []
    native = SimpleNamespace(
        Handle=SimpleNamespace(ToInt32=lambda: 1),
        InvokeRequired=True,
        BeginInvoke=lambda callback: callbacks.append(callback),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        native=native,
        x=0,
        y=0,
        resize=lambda *_args: calls.append("resize"),
        move=lambda *_args: calls.append("move"),
        show=lambda: calls.append("show"),
    )
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    monkeypatch.setattr(controller, "_window_dpi_scale", lambda: None)
    monkeypatch.setattr(controller, "_working_area", lambda: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "_work_area_for_point", lambda _point: (0, 0, 1000, 800))
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)

    controller.show_panel()
    controller.visible = False
    callbacks.pop()()

    assert calls == ["resize", "move"]


@pytest.fixture
def webview2_native(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    controller = SimpleNamespace(IsVisible=True)
    control = SimpleNamespace()

    def get_value(value: object) -> SimpleNamespace:
        assert value is control
        return controller

    field = SimpleNamespace(GetValue=get_value)

    def get_field(name: str, flags: int) -> SimpleNamespace:
        assert name == "_coreWebView2Controller"
        assert flags == 3
        return field

    control.GetType = lambda: SimpleNamespace(GetField=get_field)
    monkeypatch.setitem(
        sys.modules,
        "System.Reflection",
        SimpleNamespace(BindingFlags=SimpleNamespace(NonPublic=1, Instance=2)),
    )
    return _form(browser=SimpleNamespace(webview=control), controller=controller)


def test_webview2_controller_reflects_private_field(webview2_native: SimpleNamespace) -> None:
    assert wintray._webview2_controller(webview2_native) is webview2_native.controller


@pytest.mark.parametrize(
    "failure",
    [
        "native_none",
        "missing_browser",
        "browser_none",
        "missing_webview",
        "webview_none",
        "missing_type",
        "field_none",
        "value_none",
        "get_type_raises",
        "get_field_raises",
        "get_value_raises",
    ],
)
def test_webview2_controller_unavailable_is_harmless(
    failure: str, webview2_native: SimpleNamespace
) -> None:
    native = webview2_native
    control = native.browser.webview

    def fail(*_args: object) -> None:
        raise RuntimeError("WebView2 is unavailable")

    if failure == "missing_browser":
        del native.browser
    elif failure == "browser_none":
        native.browser = None
    elif failure == "missing_webview":
        del native.browser.webview
    elif failure == "webview_none":
        native.browser.webview = None
    elif failure == "missing_type":
        del control.GetType
    elif failure == "field_none":
        control.GetType = lambda: SimpleNamespace(GetField=lambda *_args: None)
    elif failure == "value_none":
        control.GetType = lambda: SimpleNamespace(
            GetField=lambda *_args: SimpleNamespace(GetValue=lambda _control: None)
        )
    elif failure == "get_type_raises":
        control.GetType = fail
    elif failure == "get_field_raises":
        control.GetType = lambda: SimpleNamespace(GetField=fail)
    elif failure == "get_value_raises":
        control.GetType = lambda: SimpleNamespace(
            GetField=lambda *_args: SimpleNamespace(GetValue=fail)
        )

    tested_native = None if failure == "native_none" else native
    assert wintray._webview2_controller(tested_native) is None
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(native=tested_native)
    controller._sync_webview2_visibility()
    assert native.controller.IsVisible is True


def test_webview2_controller_missing_reflection_import_is_harmless(
    monkeypatch: pytest.MonkeyPatch, webview2_native: SimpleNamespace
) -> None:
    # A None entry forces importlib to raise ModuleNotFoundError even on Windows.
    monkeypatch.setitem(sys.modules, "System.Reflection", None)
    assert wintray._webview2_controller(webview2_native) is None
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(native=webview2_native)
    controller._sync_webview2_visibility()
    assert webview2_native.controller.IsVisible is True


def test_show_panel_synchronizes_webview2_visibility(
    monkeypatch: pytest.MonkeyPatch, webview2_native: SimpleNamespace
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[str] = []

    def show() -> None:
        assert webview2_native.controller.IsVisible is True
        calls.append("show")

    def hide() -> None:
        assert webview2_native.controller.IsVisible is True
        calls.append("hide")

    controller.window = _window(native=webview2_native, show=show, hide=hide)
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "_save_window_position", lambda: None)
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)
    controller.visible = True

    controller.show_panel()
    assert webview2_native.controller.IsVisible is False
    controller.show_panel()
    assert webview2_native.controller.IsVisible is True
    assert calls == ["hide", "show"]


def test_queued_webview2_visibility_reads_latest_state(
    monkeypatch: pytest.MonkeyPatch, webview2_native: SimpleNamespace
) -> None:
    callbacks: list[Callable[[], None]] = []
    calls: list[str] = []
    webview2_native.InvokeRequired = True
    webview2_native.BeginInvoke = callbacks.append
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        native=webview2_native,
        show=lambda: calls.append("show"),
        hide=lambda: calls.append("hide"),
    )
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "_save_window_position", lambda: None)
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)

    controller.show_panel()
    # Queue a sync while visible, then hide before either queued operation runs.
    controller._dispatch_window_mutation(controller._sync_webview2_visibility)
    controller.show_panel()
    assert webview2_native.controller.IsVisible is True
    assert len(callbacks) == 1
    callbacks.pop()()
    assert webview2_native.controller.IsVisible is False
    assert calls == ["hide"]


@pytest.mark.parametrize("visible", [False, True])
def test_on_loaded_synchronizes_only_hidden_webview2(
    visible: bool, monkeypatch: pytest.MonkeyPatch, webview2_native: SimpleNamespace
) -> None:
    callbacks: list[Callable[[], None]] = []
    webview2_native.InvokeRequired = True
    webview2_native.BeginInvoke = callbacks.append
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(native=webview2_native)
    controller.visible = visible
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)

    controller.on_loaded()
    assert webview2_native.controller.IsVisible is True
    assert len(callbacks) == 1
    for callback in callbacks:
        callback()
    assert webview2_native.controller.IsVisible is visible


def test_sync_webview2_visibility_without_window_is_harmless() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = None
    controller._sync_webview2_visibility()


def test_sync_webview2_visibility_setter_failure_is_harmless(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class UnavailableController:
        @property
        def IsVisible(self) -> bool:  # noqa: N802 - WebView2 contract
            return True

        @IsVisible.setter
        def IsVisible(self, _visible: bool) -> None:  # noqa: N802
            raise RuntimeError("WebView2 controller disposed")

    monkeypatch.setattr(wintray, "_webview2_controller", lambda _native: UnavailableController())
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window()
    controller._sync_webview2_visibility()


def test_attach_schedules_startup_maintenance_after_tray_is_visible(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    events: list[object] = []
    threads: list[SimpleNamespace] = []

    class FakeThread:
        def __init__(
            self,
            *,
            target: object,
            daemon: bool,
            kwargs: dict[str, object] | None = None,
        ) -> None:
            self.target = target
            self.kwargs = kwargs or {}
            self.daemon = daemon
            threads.append(cast(SimpleNamespace, self))

        def start(self) -> None:
            target = cast(Callable[..., object], self.target)
            events.append(("thread", target.__name__, self.daemon))

    monkeypatch.setattr("wintray.app.threading.Thread", FakeThread)
    monkeypatch.setattr(controller, "_update_tray", lambda: events.append("tray"))
    monkeypatch.setattr(controller, "refresh", lambda **_: events.append("refresh"))
    monkeypatch.setattr(
        "wintray.app.diagnosis_snapshot.maybe_schedule_refresh",
        lambda: events.append("diagnosis"),
    )
    monkeypatch.setattr(
        "wintray.app.history_persist.maybe_schedule_refresh",
        lambda: events.append("history"),
    )
    monkeypatch.setattr(claude_pane, "refresh_claude_pane", lambda: events.append("claude-pane"))
    monkeypatch.setattr(
        controller,
        "_clear_stale_update_cache",
        lambda: events.append("clear-update-cache"),
    )
    monkeypatch.setattr(
        controller,
        "_check_update_in_background",
        lambda **kwargs: events.append(("update", kwargs)),
    )

    controller.attach(SimpleNamespace(), _window())

    assert events == [
        "tray",
        ("thread", "_startup_maintenance", True),
        ("thread", "_poll_loop", True),
        "refresh",
    ]
    startup = next(thread for thread in threads if thread.target == controller._startup_maintenance)
    startup.target(**startup.kwargs)
    assert events[-5:] == [
        "claude-pane",
        "diagnosis",
        "history",
        "clear-update-cache",
        (
            "update",
            {"manual": False},
        ),
    ]


def test_claude_pane_menu_check_and_toggle_results(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    entry = wintray_menu.MenuCommand(
        "claude_pane_menu", "toggle_claude_pane", checked_by="claude_pane"
    )
    messages: list[str] = []
    monkeypatch.setattr(claude_pane, "is_claude_pane_enabled", lambda: False)
    monkeypatch.setattr(claude_pane, "enable_claude_pane", lambda: 0)
    monkeypatch.setattr(claude_pane, "is_fullscreen_layout", lambda: True)
    monkeypatch.setattr(controller, "_notify", messages.append)

    assert wintray._menu_checked(controller, entry) is False
    controller._toggle_claude_pane_in_background()

    assert messages == [_t("en", "claude_pane_enabled_msg")]


def test_claude_pane_toggle_enables_fullscreen_and_reports_note(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    messages: list[str] = []
    calls: list[str] = []
    monkeypatch.setattr(claude_pane, "is_claude_pane_enabled", lambda: False)
    monkeypatch.setattr(claude_pane, "enable_claude_pane", lambda: 0)
    monkeypatch.setattr(claude_pane, "is_fullscreen_layout", lambda: False)
    monkeypatch.setattr(claude_pane, "enable_fullscreen_layout", lambda: calls.append("fullscreen"))

    monkeypatch.setattr(controller, "_notify", messages.append)

    controller._toggle_claude_pane_in_background()

    assert calls == ["fullscreen"]
    assert messages == [
        f"{_t('en', 'claude_pane_enabled_msg')}\n\n"
        f"{_t('en', 'claude_pane_fullscreen_enabled_note')}"
    ]


def test_claude_pane_toggle_fullscreen_failure_reports_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    messages: list[str] = []
    monkeypatch.setattr(claude_pane, "is_claude_pane_enabled", lambda: False)
    monkeypatch.setattr(claude_pane, "enable_claude_pane", lambda: 0)
    monkeypatch.setattr(claude_pane, "is_fullscreen_layout", lambda: False)

    def fail() -> None:
        raise OSError("fullscreen failure")

    monkeypatch.setattr(claude_pane, "enable_fullscreen_layout", fail)
    monkeypatch.setattr(controller, "_notify", messages.append)

    controller._toggle_claude_pane_in_background()

    assert messages == [f"{_t('en', 'claude_pane_action_failed')}\n\nfullscreen failure"]


def test_claude_pane_toggle_failure_reports_output(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    messages: list[str] = []
    monkeypatch.setattr(claude_pane, "is_claude_pane_enabled", lambda: False)

    def fail() -> int:
        print("pane failure")
        return 1

    monkeypatch.setattr(claude_pane, "enable_claude_pane", fail)
    monkeypatch.setattr(controller, "_notify", messages.append)

    controller._toggle_claude_pane_in_background()

    assert messages == [f"{_t('en', 'claude_pane_action_failed')}\n\npane failure"]


def test_claude_beginner_toggle_enables_without_fullscreen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    messages: list[str] = []
    fullscreen_calls: list[str] = []
    monkeypatch.setattr(claude_pane, "is_claude_beginner_enabled", lambda: False)
    monkeypatch.setattr(claude_pane, "enable_claude_beginner", lambda: 0)
    monkeypatch.setattr(
        claude_pane, "enable_fullscreen_layout", lambda: fullscreen_calls.append("fullscreen")
    )
    monkeypatch.setattr(controller, "_notify", messages.append)

    controller._toggle_claude_beginner_in_background()

    assert messages == [_t("en", "claude_beginner_enabled_msg")]
    assert fullscreen_calls == []


def test_quota_aware_toggle_reports_enabled_and_disabled_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    messages: list[str] = []
    enabled = False

    def is_enabled() -> bool:
        return enabled

    def enable() -> int:
        nonlocal enabled
        enabled = True
        return 0

    def disable() -> int:
        nonlocal enabled
        enabled = False
        return 0

    monkeypatch.setattr(session_hooks, "is_quota_aware_enabled", is_enabled)
    monkeypatch.setattr(session_hooks, "enable_quota_aware", enable)
    monkeypatch.setattr(session_hooks, "disable_quota_aware", disable)
    monkeypatch.setattr(controller, "_notify", messages.append)

    controller._toggle_quota_aware_in_background()
    controller._toggle_quota_aware_in_background()

    assert messages == [
        _t("en", "quota_aware_enabled_msg"),
        _t("en", "quota_aware_disabled_msg"),
    ]


@pytest.mark.parametrize(("mock", "expected_writes"), [(False, 1), (True, 0)])
def test_refresh_writes_quota_snapshot_only_outside_mock_mode(
    monkeypatch: pytest.MonkeyPatch, mock: bool, expected_writes: int
) -> None:
    controller = wintray._WindowsTrayController(mock=mock, interval=60)
    writes: list[str] = []
    monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)
    monkeypatch.setattr(controller, "_build_state", lambda **_kwargs: _state())
    monkeypatch.setattr(controller, "_process_quota_notifications", lambda _state: None)
    monkeypatch.setattr(controller, "_update_tray", lambda: None)
    monkeypatch.setattr(quota_snapshot, "write_snapshot", lambda: writes.append("write"))

    controller._refresh_worker()

    assert len(writes) == expected_writes


def test_refresh_feeds_cached_history_entries_to_model_registry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    entries: list[Any] = [object()]
    calls: list[object] = []
    monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)

    def build_state(**_kwargs: object) -> menubar_state.PopoverState:
        controller._cached_history = wintray._RefreshData(entries, None)
        return _state()

    monkeypatch.setattr(controller, "_build_state", build_state)
    monkeypatch.setattr(controller, "_process_quota_notifications", lambda _state: None)
    monkeypatch.setattr(controller, "_update_tray", lambda: None)
    monkeypatch.setattr(quota_snapshot, "write_snapshot", lambda: None)
    monkeypatch.setattr(model_registry, "update", lambda entries: calls.append(entries))

    controller._refresh_worker()

    assert calls == [entries]


def test_refresh_requested_while_busy_runs_once_after_current_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    first_started = threading.Event()
    release_first = threading.Event()
    second_finished = threading.Event()
    calls = 0

    def build_state(**_kwargs: object) -> menubar_state.PopoverState:
        nonlocal calls
        calls += 1
        if calls == 1:
            first_started.set()
            assert release_first.wait(2)
        elif calls == 2:
            second_finished.set()
        return _state()

    monkeypatch.setattr(controller, "_build_state", build_state)
    monkeypatch.setattr(controller, "_process_quota_notifications", lambda _state: None)
    monkeypatch.setattr(controller, "_update_tray", lambda: None)

    controller.refresh()
    assert first_started.wait(2)
    controller.refresh()
    controller.refresh()
    controller.refresh()
    release_first.set()

    assert second_finished.wait(2)
    for _ in range(200):
        with controller.refresh_lock:
            if not controller._refresh_in_flight:
                break
        time.sleep(0.01)

    assert calls == 2
    assert controller._refresh_in_flight is False
    assert controller._refresh_queued is False


def test_windows_usage_watch_specs_are_limited_to_usage_sources(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    claude_root = tmp_path / ".claude"
    claude_projects = claude_root / "projects"
    sessions = tmp_path / ".codex" / "sessions"
    archived = tmp_path / ".codex" / "archived_sessions"
    for path in (claude_projects, sessions, archived):
        path.mkdir(parents=True)
    monkeypatch.setattr(
        "wintray.watch.rate_limits.STATUS_FILE",
        str(claude_root / "usage-status.json"),
    )
    monkeypatch.setattr(
        "wintray.watch.rate_limits.LEGACY_STATUS_FILE",
        str(claude_root / "usag-status.json"),
    )
    monkeypatch.setattr(
        "wintray.watch.rate_limits.TT_STATUS_FILE",
        str(claude_root / "tt-status.json"),
    )
    monkeypatch.setattr("wintray.watch.claude_config_dirs", lambda: [claude_root])
    monkeypatch.setattr("wintray.watch.codex_loader.SESSIONS_DIR", sessions)
    monkeypatch.setattr("wintray.watch.codex_loader.ARCHIVED_SESSIONS_DIR", archived)

    specs = windows_watch.usage_watch_specs()

    assert [spec.root for spec in specs] == [
        claude_root,
        claude_projects,
        sessions,
        archived,
    ]
    assert specs[0].recursive is False
    assert specs[0].filenames == frozenset(
        {"usage-status.json", "usag-status.json", "tt-status.json"}
    )
    assert all(spec.recursive and spec.history_jsonl for spec in specs[1:])


@pytest.mark.skipif(sys.platform != "win32", reason="requires ReadDirectoryChangesW")
def test_windows_watcher_observes_real_filesystem_change_and_refreshes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sessions = tmp_path / "sessions"
    nested = sessions / "2026" / "08" / "13"
    nested.mkdir(parents=True)
    target = nested / "session.jsonl"
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    received: list[windows_watch.WindowsFileEventChanges] = []
    changed = threading.Event()
    refreshed = threading.Event()

    monkeypatch.setattr(controller, "refresh", refreshed.set)

    def on_change(changes: windows_watch.WindowsFileEventChanges) -> None:
        received.append(changes)
        controller._refresh_from_file_event(changes)
        if target in changes.paths:
            changed.set()

    watcher = windows_watch.setup_windows_watcher(
        on_change,
        specs=[
            windows_watch.WindowsWatchSpec(
                sessions,
                recursive=True,
                history_jsonl=True,
            )
        ],
    )
    assert watcher is not None
    try:
        target.write_text('{"type":"event"}\n', encoding="utf-8")
        assert changed.wait(5.0)
        assert refreshed.wait(5.0)
    finally:
        watcher.stop()
        controller.quit()

    assert any(target in changes.paths for changes in received)
    assert all(
        runtime.thread is None or not runtime.thread.is_alive() for runtime in watcher._runtimes
    )


def test_file_event_storm_coalesces_to_one_trailing_refresh(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    refreshes: list[str] = []
    timers: list[FakeTimer] = []
    dirty = tmp_path / ".codex" / "sessions" / "session.jsonl"

    class FakeTimer:
        def __init__(self, delay: float, callback: object) -> None:
            self.delay = delay
            self.callback = cast(Any, callback)
            self.daemon = False
            self.started = False
            self.cancelled = False
            timers.append(self)

        def start(self) -> None:
            self.started = True

        def cancel(self) -> None:
            self.cancelled = True

    monkeypatch.setattr("wintray.app.threading.Timer", FakeTimer)
    monkeypatch.setattr("wintray.app.time.monotonic", lambda: 100.0)
    monkeypatch.setattr(controller, "refresh", lambda: refreshes.append("refresh"))
    changes = windows_watch.WindowsFileEventChanges(frozenset({dirty}))

    controller._refresh_from_file_event(changes)
    for _ in range(50):
        controller._refresh_from_file_event(changes)

    assert refreshes == ["refresh"]
    assert len(timers) == 1
    assert timers[0].started is True
    assert timers[0].delay == menubar_state.FILE_EVENT_REFRESH_MIN_INTERVAL_S

    timers[0].callback()

    assert refreshes == ["refresh", "refresh"]
    assert controller._file_event_refresh_timer is None


def test_windows_history_watcher_uses_dirty_paths_and_full_scan_fallback(
    tmp_path: Path,
) -> None:
    spec = windows_watch.WindowsWatchSpec(
        tmp_path / "sessions",
        recursive=True,
        history_jsonl=True,
    )
    dirty = spec.root / "nested" / "session.jsonl"

    file_action_modified = 3  # Win32 FILE_ACTION_MODIFIED
    changed = spec.classify(dirty, file_action_modified)
    removed_directory = spec.classify(
        spec.root / "removed-directory",
        windows_watch._FILE_ACTION_REMOVED,
    )

    assert changed == windows_watch.WindowsFileEventChanges(frozenset({dirty}))
    assert removed_directory == windows_watch.WindowsFileEventChanges(
        frozenset(),
        needs_full_scan=True,
    )


def test_windows_codex_history_watcher_recognizes_compression(tmp_path: Path) -> None:
    spec = windows_watch.WindowsWatchSpec(
        tmp_path, recursive=True, history_jsonl=True, compressed_history=True
    )
    compressed = tmp_path / "session.jsonl.zst"

    assert spec.classify(compressed, 5) == windows_watch.WindowsFileEventChanges(
        frozenset({compressed})
    )


def test_quit_cancels_file_timer_stops_watcher_and_joins_workers() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[str] = []
    controller._file_event_refresh_timer = cast(
        Any,
        SimpleNamespace(cancel=lambda: calls.append("cancel_timer")),
    )
    controller._windows_watcher = cast(
        Any,
        SimpleNamespace(stop=lambda: calls.append("stop_watcher")),
    )
    controller._poll_thread = cast(
        Any,
        SimpleNamespace(join=lambda timeout: calls.append(f"join_poll:{timeout}")),
    )
    controller._refresh_thread = cast(
        Any,
        SimpleNamespace(join=lambda timeout: calls.append(f"join_refresh:{timeout}")),
    )
    controller.icon = SimpleNamespace(stop=lambda: calls.append("stop_icon"))
    controller.window = SimpleNamespace(destroy=lambda: calls.append("destroy_window"))

    controller.quit()

    assert controller.stopping.is_set()
    assert calls == [
        "cancel_timer",
        "stop_watcher",
        "join_poll:3.0",
        "join_refresh:3.0",
        "stop_icon",
        "destroy_window",
    ]


@pytest.mark.parametrize("saved", [None, "unknown", "", 1, [], {}, "claude"])
def test_tray_provider_defaults_to_claude_for_invalid_preferences(saved: object) -> None:
    prefs._save_preferences({"tray_provider": saved})
    assert load_tray_provider() == "claude"


@pytest.mark.parametrize("provider", [None, "unknown", "", 1, [], {}])
def test_invalid_tray_provider_does_not_change_saved_selection(provider: object) -> None:
    prefs._save_preferences({"tray_provider": "codex", "usage.activePanelId": "matrix"})
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    before = prefs._load_preferences()
    controller.handle_panel_message({"action": "set_tray_provider", "provider": provider})
    assert controller.tray_provider == "codex"
    assert prefs._load_preferences() == before


def test_tray_provider_switch_updates_immediately_and_survives_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prefs._save_preferences({"usage.activePanelId": "matrix"})
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = replace(
        _state(), codex_session=replace(_state().codex_session, percent=82.0)
    )
    images: list[float | None] = []
    progress: list[float | None] = []
    menu_updates: list[bool] = []
    controller.icon = SimpleNamespace(
        icon=None, title=None, update_menu=lambda: menu_updates.append(True)
    )
    monkeypatch.setattr(
        wintray, "draw_tray_icon", lambda percent, mode="left": images.append(percent)
    )
    monkeypatch.setattr(controller, "_update_taskbar_progress", progress.append)

    controller._update_tray()
    controller.handle_panel_message('{"action":"set_tray_provider","provider":"codex"}')
    assert images == [25.0, 82.0]
    assert progress == [25.0, 82.0]
    assert controller.icon.title.startswith("Codex Session: 82%")
    assert menu_updates == [True]
    assert prefs._load_preferences()["usage.activePanelId"] == "matrix"
    restarted = wintray._WindowsTrayController(mock=True, interval=60)
    assert restarted.tray_provider == "codex"

    controller.set_tray_provider("claude")
    assert images[-1] == 25.0
    assert controller.icon.title.startswith("Claude Session: 25%")
    assert load_tray_provider() == "claude"


@pytest.mark.parametrize(("percent", "available"), [(None, True), (82.0, False)])
def test_selected_codex_without_quota_never_falls_back_to_claude(
    monkeypatch: pytest.MonkeyPatch, percent: float | None, available: bool
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = replace(
        _state(),
        codex_session=replace(_state().codex_session, percent=percent, available=available),
    )
    drawn: list[float | None] = []
    controller.icon = SimpleNamespace(icon=None, title=None, update_menu=lambda: None)
    monkeypatch.setattr(
        wintray, "draw_tray_icon", lambda percent, mode="left": drawn.append(percent)
    )
    controller.set_tray_provider("codex")
    assert drawn == [None]
    assert wintray.tray_icon_style(drawn[0])[0] == "--"


def test_provider_switch_with_equal_percent_still_updates_tooltip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = _state()
    controller.icon = SimpleNamespace(icon=None, title=None, update_menu=lambda: None)
    monkeypatch.setattr(wintray, "draw_tray_icon", lambda percent, mode="left": object())
    controller._update_tray()
    assert controller.icon.title.startswith("Claude")
    controller.set_tray_provider("codex")
    assert controller.icon.title.startswith("Codex")
    assert "Claude" in controller.icon.title
    assert len(controller.icon.title) <= wintray.TOOLTIP_MAX_LENGTH


@pytest.mark.parametrize("weekly_percent", [8.0, None])
def test_codex_with_only_weekly_window_uses_weekly_quota(
    monkeypatch: pytest.MonkeyPatch, weekly_percent: float | None
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = replace(
        _state(),
        codex_session=replace(_state().codex_session, title="", percent=None),
        codex_weekly=replace(_state().codex_weekly, percent=weekly_percent),
    )
    drawn: list[float | None] = []
    progress: list[float | None] = []
    controller.icon = SimpleNamespace(icon=None, title=None, update_menu=lambda: None)
    monkeypatch.setattr(
        wintray, "draw_tray_icon", lambda percent, mode="left": drawn.append(percent)
    )
    monkeypatch.setattr(controller, "_update_taskbar_progress", progress.append)
    controller.set_tray_provider("codex")
    assert drawn == progress == [weekly_percent]
    expected = "--" if weekly_percent is None else "92"
    assert wintray.tray_icon_style(drawn[0])[0] == expected
    assert controller.icon.title.startswith("Codex Weekly:")
    assert "Codex :" not in controller.icon.title


@pytest.mark.parametrize("weekly_percent", [42.0, None])
def test_claude_weekly_only_plan_uses_weekly_quota(
    monkeypatch: pytest.MonkeyPatch, weekly_percent: float | None
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = replace(
        _state(),
        claude_session=replace(_state().claude_session, percent=None),
        claude_weekly=replace(_state().claude_weekly, percent=weekly_percent),
    )
    drawn: list[float | None] = []
    progress: list[float | None] = []
    controller.icon = SimpleNamespace(icon=None, title=None, update_menu=lambda: None)
    monkeypatch.setattr(
        wintray, "draw_tray_icon", lambda percent, mode="left": drawn.append(percent)
    )
    monkeypatch.setattr(controller, "_update_taskbar_progress", progress.append)
    controller.set_tray_provider("claude")
    assert drawn == progress == [weekly_percent]


def test_selected_provider_is_used_when_showing_and_reloading_panel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    prefs._save_preferences({"tray_provider": "codex"})
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = replace(
        _state(), codex_session=replace(_state().codex_session, percent=82.0)
    )
    progress: list[float | None] = []
    monkeypatch.setattr(controller, "_update_taskbar_progress", progress.append)
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: None)
    monkeypatch.setattr(controller, "inject_state", lambda **kwargs: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)
    controller.show_panel()
    controller.on_loaded()
    assert progress == [82.0, 82.0]


def test_native_provider_menu_switches_and_panel_menu_reflects_selection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pytest.importorskip("pystray")
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    menu = wintray._menu(controller)
    tray_taskbar = next(
        item.submenu for item in menu if item.text == _t(controller.language, "tray_taskbar_menu")
    )
    providers = tuple(
        next(
            item.submenu
            for item in tray_taskbar
            if item.text == _t(controller.language, "tray_provider_menu")
        )
    )
    assert [item.checked for item in providers] == [True, False]
    assert all(item.radio for item in providers)
    providers[1](None)
    assert controller.tray_provider == "codex"
    assert [item.checked for item in providers] == [False, True]
    tray_taskbar_group = next(
        item for item in controller._panel_menu_data() if item.get("i18nKey") == "tray_taskbar_menu"
    )
    group = next(
        item
        for item in cast(list[dict[str, object]], tray_taskbar_group["children"])
        if item.get("i18nKey") == "tray_provider_menu"
    )
    choices = cast(list[dict[str, object]], group["children"])
    assert [item["checked"] for item in choices] == [False, True]
    assert [item["provider"] for item in choices] == ["claude", "codex"]
    assert all(item["radio"] for item in choices)


def test_tray_update_skips_unchanged_values(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = _state()
    icon = SimpleNamespace(icon=None, title=None)
    controller.icon = icon
    images: list[float | None] = []

    def fake_draw_tray_icon(percent: float | None, mode: str = "left") -> object:
        images.append(percent)
        return object()

    monkeypatch.setattr(wintray, "draw_tray_icon", fake_draw_tray_icon)

    controller._update_tray()
    first_image = icon.icon
    controller._update_tray()
    controller.latest_state.claude_session.percent = 26.0
    controller._update_tray()

    assert images == [25.0, 26.0]
    assert icon.icon is not first_image


def test_tray_update_passes_same_percent_to_taskbar_seam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = _state()
    controller.icon = SimpleNamespace(icon=None, title=None)
    controller.visible = True
    controller.window = SimpleNamespace(
        native=SimpleNamespace(
            ShowInTaskbar=True,
            Handle=SimpleNamespace(ToInt64=lambda: 4321),
        )
    )
    calls: list[tuple[int, int, int, wintray.TaskbarProgressState]] = []
    monkeypatch.setattr(wintray, "draw_tray_icon", lambda percent, mode="left": object())
    monkeypatch.setattr(
        wintray,
        "_set_taskbar_progress",
        lambda hwnd, completed, total, state: calls.append((hwnd, completed, total, state)),
    )

    controller._update_tray()

    assert calls == [(4321, 25, 100, wintray.TaskbarProgressState.NORMAL)]


def test_taskbar_progress_failure_is_nonfatal(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    controller.window = SimpleNamespace(
        native=SimpleNamespace(
            ShowInTaskbar=True,
            Handle=SimpleNamespace(ToInt64=lambda: 4321),
        )
    )
    monkeypatch.delenv("USAGE_DEBUG", raising=False)

    def fail(*args: object) -> None:
        raise OSError("taskbar unavailable")

    monkeypatch.setattr(wintray, "_set_taskbar_progress", fail)

    controller._update_taskbar_progress(60.0)


def test_inject_state_skips_duplicate_but_forces_after_panel_reopens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    injected: list[str] = []
    controller.window = _window(
        evaluate_js=injected.append,
        show=lambda: None,
        hide=lambda: None,
    )
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)
    monkeypatch.setattr(wintray, "_system_accent_color", lambda: "#0078d7")

    controller.inject_state()
    controller.inject_state()
    controller.show_panel()
    controller.on_loaded()
    controller.show_panel()
    controller.show_panel()

    assert sum(script.startswith("window.usageApplyState(") for script in injected) == 4
    assert '"system_accent_color":"#0078d7"' in injected[0]


def test_build_state_reuses_history_until_fingerprint_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    fingerprints = iter([(("history", 1, 10.0),), (("history", 2, 11.0),)])
    monkeypatch.setattr(
        menubar_state,
        "history_source_scan",
        lambda: menubar_state.HistorySourceScan(next(fingerprints), (), ()),
    )
    calls: list[int] = []
    original = controller._load_entries

    def counting_load_entries(scan: menubar_state.HistorySourceScan) -> wintray._RefreshData:
        calls.append(1)
        return original(scan)

    monkeypatch.setattr(controller, "_load_entries", counting_load_entries)
    monkeypatch.setattr(
        service_status,
        "get_service_status",
        lambda config: service_status.ServiceStatus(
            config.service_name,
            False,
            "operational",
            "Relevant components are operational.",
            "cache",
        ),
    )
    now = 100.0
    monkeypatch.setattr("wintray.app.time.monotonic", lambda: now)

    controller._build_state()
    controller._build_state()
    now += wintray.HISTORY_SCAN_CACHE_SECONDS
    controller._build_state()

    assert calls == [1, 1]


def test_load_entries_includes_grok_entries(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    scan = menubar_state.HistorySourceScan((), (), ())
    claude_entry = SimpleNamespace(source="claude")
    codex_entry = SimpleNamespace(source="codex")
    grok_entry = SimpleNamespace(source="grok")
    monkeypatch.setattr(wintray, "load_entries", lambda **_kwargs: [claude_entry])
    monkeypatch.setattr(codex_loader, "load_entries", lambda **_kwargs: [codex_entry])
    monkeypatch.setattr("wintray.app.grok_loader.load_entries", lambda **_kwargs: [grok_entry])

    result = controller._load_entries(scan)

    assert result.entries == [claude_entry, codex_entry, grok_entry]
    assert result.history_error_key is None


@pytest.mark.parametrize(
    ("error", "expected_error_key"),
    [
        (OSError("Grok log unavailable"), "history_load_error_file"),
        (ValueError("Grok log malformed"), "history_load_error_parse"),
    ],
)
def test_load_entries_keeps_other_entries_when_grok_load_fails(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    expected_error_key: str,
) -> None:
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    scan = menubar_state.HistorySourceScan((), (), ())
    claude_entry = SimpleNamespace(source="claude")
    codex_entry = SimpleNamespace(source="codex")
    monkeypatch.setattr(wintray, "load_entries", lambda **_kwargs: [claude_entry])
    monkeypatch.setattr(codex_loader, "load_entries", lambda **_kwargs: [codex_entry])

    def fail_grok_load(**_kwargs: object) -> list[object]:
        raise error

    monkeypatch.setattr("wintray.app.grok_loader.load_entries", fail_grok_load)

    result = controller._load_entries(scan)

    assert result.entries == [claude_entry, codex_entry]
    assert result.history_error_key == expected_error_key


def test_build_state_reloads_cached_projects_when_local_date_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    scan = menubar_state.HistorySourceScan((("history", 1, 10.0),), (), ())
    calls: list[int] = []
    original = controller._load_entries

    def counting_load_entries(scan: menubar_state.HistorySourceScan) -> wintray._RefreshData:
        calls.append(1)
        return original(scan)

    monkeypatch.setattr(controller, "_history_source_scan", lambda: scan)
    monkeypatch.setattr(controller, "_load_entries", counting_load_entries)
    monkeypatch.setattr(
        service_status,
        "get_service_status",
        lambda config: service_status.ServiceStatus(
            config.service_name,
            False,
            "operational",
            "Relevant components are operational.",
            "cache",
        ),
    )

    controller._build_state()
    assert controller._history_cache_date is not None
    controller._history_cache_date -= timedelta(days=1)
    controller._build_state()

    assert calls == [1, 1]


def test_build_state_reuses_history_scan_for_codex_rate_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    candidates = ((Path("C:/codex/sessions/session.jsonl"), 123.0),)
    scan = menubar_state.HistorySourceScan(
        (("history", 1, 10.0),),
        (),
        (),
        candidates,
    )
    history_scan_calls = 0
    rate_limit_scans: list[tuple[tuple[Path, float], ...] | None] = []

    def history_source_scan() -> menubar_state.HistorySourceScan:
        nonlocal history_scan_calls
        history_scan_calls += 1
        return scan

    def recent_jsonl_files(
        *, jsonl_candidates: tuple[tuple[Path, float], ...] | None = None
    ) -> list[Path]:
        rate_limit_scans.append(jsonl_candidates)
        return []

    async def fetch() -> PollOutcome:
        return PollOutcome(state=PollState.LOADING)

    monkeypatch.setattr(controller, "_history_source_scan", history_source_scan)
    monkeypatch.setattr(controller, "_load_entries", lambda _scan: wintray._RefreshData([], None))
    monkeypatch.setattr(controller, "_fetch", fetch)
    monkeypatch.setattr(codex_loader, "_load_sqlite_rate_limits", lambda: None)
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {})
    monkeypatch.setattr(codex_loader, "_recent_jsonl_files", recent_jsonl_files)
    monkeypatch.setattr(
        menubar_agy,
        "load_refresh_result",
        lambda _language, _trackers, **_kwargs: menubar_agy.AgyRefreshResult(None, True),
    )
    monkeypatch.setattr("wintray.app.agy_window_keeper.maybe_ping", lambda *_args: None)

    controller._build_state()

    assert history_scan_calls == 1
    assert rate_limit_scans == [candidates]


@pytest.mark.parametrize("weekly_only", [False, True])
def test_build_state_fetches_relevant_service_feeds_and_builds_banner(
    monkeypatch: pytest.MonkeyPatch,
    weekly_only: bool,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    row = _state().codex_session
    projection = menubar_agy.AgyQuotaProjection(
        group_name="GEMINI 4 ARGON" if weekly_only else "Gemini",
        weekly_only=weekly_only,
        session=row,
        weekly=row,
        stale=None,
        five_hour=None,
    )
    calls: list[service_status.ServiceStatusConfig] = []

    def fake_status(
        config: service_status.ServiceStatusConfig,
    ) -> service_status.ServiceStatus:
        calls.append(config)
        return service_status.ServiceStatus(
            config.service_name,
            config.service_name == "Claude",
            "major_outage" if config.service_name == "Claude" else "operational",
            "test",
            "fetched",
        )

    monkeypatch.setattr(
        menubar_state,
        "codex_rows",
        lambda **kwargs: ((row, row), 25.0, "codex", None, None),
    )
    monkeypatch.setattr(
        menubar_agy,
        "load_refresh_result",
        lambda language, _trackers, **_kwargs: menubar_agy.AgyRefreshResult(projection, False),
    )
    monkeypatch.setattr(
        controller,
        "_history_source_scan",
        lambda: menubar_state.HistorySourceScan((), (), ()),
    )
    monkeypatch.setattr(
        controller,
        "_load_entries",
        lambda scan: wintray._RefreshData([], None),
    )
    monkeypatch.setattr("wintray.app.window_keeper.maybe_ping", lambda *args: None)
    monkeypatch.setattr("wintray.app.agy_window_keeper.maybe_ping", lambda *args: None)
    monkeypatch.setattr(service_status, "get_service_status", fake_status)
    monkeypatch.setattr(wintray, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_codex_enabled", lambda: False)

    state = controller._build_state()

    assert calls == [
        service_status.CLAUDE_STATUS,
        service_status.CODEX_STATUS,
    ]
    # components.json, not summary.json — the summary payload is truncated to the
    # first 25 components and silently omits Codex API. See test_service_status.py.
    assert calls[0].status_url == "https://status.claude.com/api/v2/components.json"
    assert calls[0].component_names == ("Claude Code", "Claude API (api.anthropic.com)")
    assert calls[1].status_url == "https://status.openai.com/api/v2/components.json"
    assert calls[1].component_names == ("Codex API",)
    assert state.agy_weekly_only is weekly_only
    assert state.service_alerts == ("⚠ Claude service issue: Major outage",)


@pytest.mark.parametrize(
    ("hide_claude", "setup_available", "expected"),
    [
        (True, True, False),
        (False, False, False),
        (False, True, True),
    ],
)
def test_build_state_install_button_matches_macos_conditions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    hide_claude: bool,
    setup_available: bool,
    expected: bool,
) -> None:
    from installer import setup_hook
    from loaders.claude_usage import PollOutcome, PollState
    from menubar import grok as menubar_grok
    from menubar import muse as menubar_muse

    controller = wintray._WindowsTrayController(mock=False, interval=60)
    controller.language = "zh-TW"
    row = _state().codex_session

    async def fake_fetch() -> PollOutcome:
        return PollOutcome(state=PollState.TOKEN_ERROR, message="missing")

    monkeypatch.setattr(controller, "_fetch", fake_fetch)
    monkeypatch.setattr(
        controller, "_history_source_scan", lambda: menubar_state.HistorySourceScan((), (), ())
    )
    monkeypatch.setattr(controller, "_load_entries", lambda _scan: wintray._RefreshData([], None))
    monkeypatch.setattr(controller, "_service_statuses", lambda: ())
    monkeypatch.setattr(
        menubar_state, "codex_rows", lambda **_kwargs: ((row, row), None, "unknown", None, None)
    )
    monkeypatch.setattr(
        menubar_agy,
        "load_refresh_result",
        lambda *_args, **_kwargs: menubar_agy.AgyRefreshResult(None, True),
    )
    monkeypatch.setattr(
        menubar_grok,
        "load_refresh_result",
        lambda *_args: menubar_grok.GrokRefreshResult(None, True),
    )
    monkeypatch.setattr(
        menubar_muse,
        "load_refresh_result",
        lambda *_args, **_kwargs: menubar_muse.MuseRefreshResult(None, True),
    )
    monkeypatch.setattr("wintray.app.window_keeper.maybe_ping", lambda *args: None)
    monkeypatch.setattr("wintray.app.agy_window_keeper.maybe_ping", lambda *args: None)
    monkeypatch.setattr("wintray.app.codex_window_keeper.maybe_ping", lambda *args: None)
    monkeypatch.setattr("wintray.app.reset_notes.apply_other_notes", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        "wintray.app.reset_notes.update_codex_rows",
        lambda rows, *_args, **_kwargs: rows,
    )
    monkeypatch.setattr(wintray, "_hide_claude_enabled", lambda: hide_claude)
    monkeypatch.setattr(setup_hook, "_claude_install_exists", lambda: setup_available)
    monkeypatch.setattr(setup_hook, "CODEX_CONFIG", tmp_path / "missing-config.toml")

    state = controller._build_state()

    assert state.hide_claude is hide_claude
    assert state.show_install_button is expected


def test_history_source_scan_is_cached_between_tray_ticks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    scan = menubar_state.HistorySourceScan((("history", 1, 10.0),), (), ())
    calls: list[int] = []
    now = 100.0
    monkeypatch.setattr("wintray.app.time.monotonic", lambda: now)

    def scan_history() -> menubar_state.HistorySourceScan:
        calls.append(1)
        return scan

    monkeypatch.setattr(
        menubar_state,
        "history_source_scan",
        scan_history,
    )

    assert controller._history_source_scan() is scan
    assert controller._history_source_scan() is scan
    now += wintray.HISTORY_SCAN_CACHE_SECONDS
    assert controller._history_source_scan() is scan

    assert calls == [1, 1]


def test_hide_section_updates_preferences_and_visible_panel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preferences: dict[str, object] = {}
    saved: list[dict[str, object]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    injected: list[str] = []
    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences)
    monkeypatch.setattr(wintray, "_save_preferences", lambda value: saved.append(dict(value)))
    monkeypatch.setattr(wintray, "_hide_claude_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_agy_enabled", lambda: False)
    monkeypatch.setattr(controller, "inject_state", lambda: injected.append("state"))

    controller.toggle_hide_section("hide_claude_section")

    assert preferences == {"hide_claude_section": True}
    assert saved == [preferences]
    assert controller.latest_state.hide_claude is True
    assert injected == ["state"]


def test_hide_grok_section_updates_preferences_and_visible_panel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preferences: dict[str, object] = {}
    saved: list[dict[str, object]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    injected: list[str] = []
    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences)
    monkeypatch.setattr(wintray, "_save_preferences", lambda value: saved.append(dict(value)))
    monkeypatch.setattr(wintray, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_codex_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_hide_agy_enabled", lambda: False)
    monkeypatch.setattr(
        wintray,
        "_hide_grok_enabled",
        lambda: preferences.get("hide_grok_section") is True,
    )
    monkeypatch.setattr(controller, "inject_state", lambda: injected.append("state"))

    controller.toggle_hide_section("hide_grok_section")

    assert preferences == {"hide_grok_section": True}
    assert saved == [preferences]
    assert controller.latest_state.hide_grok is True
    assert injected == ["state"]


@pytest.mark.parametrize(
    ("event", "expected_title", "expected_body"),
    [
        (
            NotificationEvent("warn", "claude_session", 90.0),
            "🐾 Almost out",
            "Claude Session is 25% used. Time to wrap up?",
        ),
        (
            NotificationEvent("depleted", "codex_weekly", None),
            "🐾 Quota is empty",
            "Codex Weekly quota is drained. Back after Resets in 1d",
        ),
        (
            NotificationEvent("restored", "claude_weekly", None),
            "🐾 Quota is back",
            "Claude Weekly is ready to go again 🚀",
        ),
    ],
)
def test_quota_notifications_use_interactive_toast_and_existing_i18n(
    monkeypatch: pytest.MonkeyPatch,
    event: NotificationEvent,
    expected_title: str,
    expected_body: str,
) -> None:
    class FakeToast:
        def __init__(self, *, text_fields: list[str]) -> None:
            self.text_fields = text_fields
            self.actions: list[object] = []
            self.on_activated: object | None = None

        def AddAction(self, action: object) -> None:  # noqa: N802 - library contract
            self.actions.append(action)

    class FakeToastButton:
        def __init__(self, *, content: str, arguments: str) -> None:
            self.content = content
            self.arguments = arguments

    shown: list[FakeToast] = []
    fake_toaster = SimpleNamespace(show_toast=shown.append)
    monkeypatch.setitem(
        sys.modules,
        "windows_toasts",
        SimpleNamespace(Toast=FakeToast, ToastButton=FakeToastButton),
    )
    monkeypatch.setattr(wintray, "_create_toast_backend", lambda: fake_toaster)
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    controller.language = "en"
    controller.icon = SimpleNamespace(notify=lambda *_args: pytest.fail("unexpected fallback"))

    controller._send_quota_notification(event, _state())

    assert len(shown) == 1
    assert shown[0].text_fields == [expected_title, expected_body]
    assert len(shown[0].actions) == 1
    action = cast(FakeToastButton, shown[0].actions[0])
    assert action.content == "Usage"
    assert action.arguments == wintray._TOAST_OPEN_PANEL_ACTION


def test_quota_toast_action_activates_panel(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeToast:
        def __init__(self, *, text_fields: list[str]) -> None:
            self.text_fields = text_fields
            self.on_activated: object | None = None

        def AddAction(self, action: object) -> None:  # noqa: N802 - library contract
            return None

    shown: list[FakeToast] = []
    fake_module = SimpleNamespace(
        Toast=FakeToast,
        ToastButton=lambda **kwargs: SimpleNamespace(**kwargs),
    )
    monkeypatch.setitem(sys.modules, "windows_toasts", fake_module)
    monkeypatch.setattr(
        wintray,
        "_create_toast_backend",
        lambda: SimpleNamespace(show_toast=shown.append),
    )
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    activated: list[str] = []
    monkeypatch.setattr(controller, "_activate_panel", lambda: activated.append("panel"))

    controller._send_quota_notification(NotificationEvent("warn", "claude_session", 90.0), _state())
    callback = shown[0].on_activated
    assert callable(callback)
    callback(SimpleNamespace(arguments=wintray._TOAST_OPEN_PANEL_ACTION))

    assert activated == ["panel"]


def test_quota_notification_falls_back_to_pystray_when_toast_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable() -> object:
        raise ModuleNotFoundError("windows_toasts")

    monkeypatch.setattr(wintray, "_create_toast_backend", unavailable)
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    controller.language = "en"
    notices: list[tuple[str, str]] = []
    controller.icon = SimpleNamespace(
        notify=lambda message, title: notices.append((message, title))
    )
    state = _state()

    controller._send_quota_notification(NotificationEvent("warn", "claude_session", 90.0), state)

    assert notices == [("Claude Session is 25% used. Time to wrap up?", "🐾 Almost out")]


def test_quota_notification_falls_back_when_toast_show_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeToast:
        def __init__(self, *, text_fields: list[str]) -> None:
            self.text_fields = text_fields

        def AddAction(self, action: object) -> None:  # noqa: N802 - library contract
            return None

    def show_toast(_toast: object) -> None:
        raise OSError("toast delivery failed")

    monkeypatch.setitem(
        sys.modules,
        "windows_toasts",
        SimpleNamespace(Toast=FakeToast, ToastButton=lambda **kwargs: SimpleNamespace(**kwargs)),
    )
    monkeypatch.setattr(
        wintray,
        "_create_toast_backend",
        lambda: SimpleNamespace(show_toast=show_toast),
    )
    controller = wintray._WindowsTrayController(mock=False, interval=60)
    controller.language = "en"
    notices: list[tuple[str, str]] = []
    controller.icon = SimpleNamespace(
        notify=lambda message, title: notices.append((message, title))
    )

    controller._send_quota_notification(NotificationEvent("warn", "claude_session", 90.0), _state())

    assert notices == [("Claude Session is 25% used. Time to wrap up?", "🐾 Almost out")]
    assert controller._toast_backend is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows toast registration and WinRT")
def test_real_windows_toast_backend_registers_aumid_and_creates_notifier() -> None:
    import uuid
    import winreg

    pytest.importorskip("windows_toasts", reason="Windows toast extra is not installed")
    aumid = f"com.lollapalooza.usage.pytest.{uuid.uuid4().hex}"
    key_path = rf"Software\Classes\AppUserModelId\{aumid}"
    key_name = "HKEY_CURRENT_USER"
    hkey_current_user: Any = getattr(winreg, key_name)
    open_key_name = "OpenKey"
    open_key: Any = getattr(winreg, open_key_name)
    query_value_name = "QueryValueEx"
    query_value: Any = getattr(winreg, query_value_name)
    delete_key_name = "DeleteKey"
    delete_key: Any = getattr(winreg, delete_key_name)
    try:
        backend = wintray._create_toast_backend(aumid)
        with open_key(hkey_current_user, key_path) as key:
            display_name, _value_type = query_value(key, "DisplayName")

        assert display_name == "usage"
        assert backend.notifierAUMID == aumid
        assert backend.toastNotifier is not None
    finally:
        with suppress(FileNotFoundError):
            delete_key(hkey_current_user, key_path)


@pytest.mark.parametrize(
    "preferences",
    [
        {"last_update_check": {"checked_at": 2_000_000_000.0}},
        {"update_dismissed_at": 2_000_000_000.0},
    ],
)
def test_automatic_update_check_honors_cache_and_cooldown(
    monkeypatch: pytest.MonkeyPatch,
    preferences: dict[str, object],
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences.copy())
    monkeypatch.setattr("wintray.app.update_gate.time.time", lambda: 2_000_000_000.0)
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda version: pytest.fail("automatic update gate must skip the network"),
    )

    controller._check_update_in_background(
        manual=False,
    )


def test_automatic_update_check_keeps_preferences_saved_during_network_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stored: dict[str, object] = {}
    controller = wintray._WindowsTrayController(mock=True, interval=60)

    def save(data: dict[str, object]) -> None:
        stored.clear()
        stored.update(data)

    def check_while_user_hides_claude(version: str) -> object:
        _ = version
        stored["hide_claude_section"] = True
        return SimpleNamespace(failed=False, release=None)

    monkeypatch.setattr(wintray, "_current_version", lambda: "1.0.0")
    monkeypatch.setattr(wintray, "_load_preferences", lambda: dict(stored))
    monkeypatch.setattr(wintray, "_save_preferences", save)
    monkeypatch.setattr(
        update_checker, "check_latest_release_result", check_while_user_hides_claude
    )

    controller._check_update_in_background(
        manual=False,
    )

    assert stored["hide_claude_section"] is True
    assert "last_update_check" in stored


@pytest.mark.parametrize(
    ("packaged", "argument"),
    [
        (False, "download"),
        (True, ""),
        (True, "once"),
        (True, "auto"),
    ],
)
def test_automatic_update_sends_interactive_notification(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, packaged: bool, argument: str
) -> None:
    from wintray import update

    class FakeToast:
        def __init__(self, *, text_fields: list[str]) -> None:
            self.text_fields = text_fields
            self.actions: list[SimpleNamespace] = []
            self.on_activated: Callable[[Any], None]

        def AddAction(self, action: SimpleNamespace) -> None:  # noqa: N802 - library contract
            self.actions.append(action)

    release = update_checker.ReleaseInfo("99.0.0", "https://example.test/release", "Notes")
    prefs._save_preferences({"update_skipped_version": release.version})
    shown: list[FakeToast] = []
    opened: list[str] = []
    prepared: list[tuple[object, bool, object]] = []
    monkeypatch.setitem(
        sys.modules, "windows_toasts", SimpleNamespace(Toast=FakeToast, ToastButton=SimpleNamespace)
    )
    monkeypatch.setattr(
        wintray, "_create_toast_backend", lambda: SimpleNamespace(show_toast=shown.append)
    )
    monkeypatch.setattr("wintray.update.webbrowser.open", opened.append)
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda _: update_checker.ReleaseCheckResult(release),
    )
    monkeypatch.setattr(
        "wintray.app.self_update.installed_bundle", lambda: tmp_path if packaged else None
    )
    monkeypatch.setattr(
        "wintray.update.threading.Thread",
        lambda *, target, args, kwargs, daemon: SimpleNamespace(
            start=lambda: target(*args, **kwargs)
        ),
    )
    monkeypatch.setattr(
        update,
        "prepare",
        lambda app, target, current, release, *, manual: prepared.append(
            (release, manual, prefs._load_preferences().get("auto_update"))
        ),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    monkeypatch.setattr(
        controller, "_message_box", lambda *_: pytest.fail("automatic check used a dialog")
    )

    assert not controller._check_update_in_background(manual=False)
    (toast,) = shown
    assert toast.text_fields == [
        _t("en", "update_alert_title", version=release.version),
        _t("en", "update_toast_body"),
    ]
    expected = ["once", "auto"] if packaged else ["download"]
    assert [button.content for button in toast.actions] == [
        _t("en", "update_btn_" + action) for action in expected
    ]
    assert [button.arguments for button in toast.actions] == expected
    toast.on_activated(SimpleNamespace(arguments=argument))
    assert opened == ([release.html_url] if argument in {"", "download"} else [])
    assert prepared == (
        [(release, True, True if argument == "auto" else None)]
        if argument in {"once", "auto"}
        else []
    )


def test_ignored_windows_update_reminds_again_tomorrow(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from wintray import update

    release = update_checker.ReleaseInfo("99.0.0", "https://example.test/release", "Notes")
    now = [2_000_000_000.0]
    reminders: list[object] = []
    monkeypatch.setattr("wintray.app.time.time", lambda: now[0])
    monkeypatch.setattr("wintray.app.self_update.installed_bundle", lambda: tmp_path)
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda _: update_checker.ReleaseCheckResult(release),
    )
    monkeypatch.setattr(
        update, "show_update_notification", lambda *args, manual: reminders.append(manual)
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller._check_update_in_background(manual=False)
    now[0] += 86399
    controller._check_update_in_background(manual=False)
    assert len(reminders) == 1
    now[0] += 1
    controller._check_update_in_background(manual=False)
    assert reminders == [False, False]


@pytest.mark.parametrize("toast_failure_callback", [True, False])
def test_update_toast_failure_never_opens_a_dialog(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, toast_failure_callback: bool
) -> None:
    from wintray import update

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    release = update_checker.ReleaseInfo("99.0.0", "https://example.test/release", "")

    def send_toast(*_args: Any, on_failed: Callable[[Any], None], **_kwargs: Any) -> bool:
        if toast_failure_callback:
            on_failed(None)
        return toast_failure_callback

    monkeypatch.setattr(controller, "_show_interactive_toast", send_toast)
    monkeypatch.setattr(
        controller, "_message_box", lambda *_: pytest.fail("fallback used a dialog")
    )
    update.show_update_notification(controller, release, None, "1.0.0")
    assert "Windows update notification could not be sent" in caplog.text


@pytest.mark.parametrize("toast_sent", [False, True], ids=["return-false", "failed-callback"])
@pytest.mark.parametrize("packaged", [False, True], ids=["download", "install"])
@pytest.mark.parametrize("answer", [6, 7], ids=["yes", "no"])
def test_manual_update_toast_failure_offers_fallback(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, toast_sent: bool, packaged: bool, answer: int
) -> None:
    from wintray import update

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    release = update_checker.ReleaseInfo("99.0.0", "https://example.test/release", "")
    target = tmp_path if packaged else None
    callbacks: list[Callable[[Any], None]] = []
    jobs: list[Callable[[], None]] = []
    dialogs: list[tuple[str, int]] = []
    prepared: list[tuple[object, Path, str, update_checker.ReleaseInfo, bool]] = []
    opened: list[str] = []

    def send_toast(*_args: Any, on_failed: Callable[[Any], None], **_kwargs: Any) -> bool:
        callbacks.append(on_failed)
        return toast_sent

    def queue_thread(
        *,
        target: Callable[..., None],
        daemon: bool,
        args: tuple[Any, ...] = (),
        kwargs: dict[str, Any] | None = None,
    ) -> SimpleNamespace:
        assert daemon
        return SimpleNamespace(start=lambda: jobs.append(lambda: target(*args, **(kwargs or {}))))

    def message_box(message: str, *, style: int) -> int:
        dialogs.append((message, style))
        return answer

    monkeypatch.setattr(controller, "_show_interactive_toast", send_toast)
    monkeypatch.setattr(controller, "_message_box", message_box)
    monkeypatch.setattr(
        update, "threading", SimpleNamespace(Lock=threading.Lock, Thread=queue_thread)
    )
    monkeypatch.setattr("wintray.update.webbrowser.open", opened.append)
    monkeypatch.setattr(
        update,
        "prepare",
        lambda app, path, current, latest, *, manual: prepared.append(
            (app, path, current, latest, manual)
        ),
    )
    monkeypatch.setattr(
        "wintray.update.desktop.enable_auto_update", lambda: pytest.fail("enabled auto-update")
    )

    update.show_update_notification(controller, release, target, "1.0.0", manual=True)
    assert len(jobs) == (0 if toast_sent else 1)
    (on_failed,) = callbacks
    on_failed(None)
    on_failed(None)
    assert not dialogs
    assert len(jobs) == 1
    while jobs:
        jobs.pop(0)()

    title = _t("en", "update_alert_title", version=release.version)
    question = _t("en", "update_ask_install" if packaged else "update_ask_download")
    assert dialogs == [(f"{title}\n{question}", 0x4)]
    assert prepared == (
        [(controller, target, "1.0.0", release, True)] if packaged and answer == 6 else []
    )
    assert opened == ([release.html_url] if not packaged and answer == 6 else [])


def test_windows_failed_update_toast_offers_download(monkeypatch: pytest.MonkeyPatch) -> None:
    from wintray import update

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    delivered: list[tuple[tuple[str, str], ...]] = []
    opened: list[str] = []

    def send(title: str, body: str, *, buttons: Any, on_activated: Any, on_failed: Any) -> bool:
        assert title == _t("en", "update_failed")
        assert body == ""
        delivered.append(buttons)
        on_activated(SimpleNamespace(arguments="download"))
        return True

    monkeypatch.setattr(controller, "_show_interactive_toast", send)
    monkeypatch.setattr("wintray.update.webbrowser.open", opened.append)
    update._show_failure(controller, "https://example.test/release")
    assert delivered == [((_t("en", "update_btn_download"), "download"),)]
    assert opened == ["https://example.test/release"]


@pytest.mark.parametrize("manual", [True, False])
def test_update_failure_uses_a_dialog_when_notifications_are_off(
    monkeypatch: pytest.MonkeyPatch, manual: bool
) -> None:
    from wintray import update

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    asked = threading.Event()
    opened: list[str] = []

    def toast(*_: Any, on_failed: Any, **__: Any) -> bool:
        on_failed()
        return False

    def message_box(text: str, style: int = 0) -> int:
        assert _t("en", "update_failed") in text and not asked.is_set()
        asked.set()
        return 7

    monkeypatch.setattr(controller, "_show_interactive_toast", toast)
    monkeypatch.setattr(controller, "_message_box", message_box)
    monkeypatch.setattr("wintray.update.webbrowser.open", opened.append)
    update._show_failure(controller, "https://example.test/release", manual=manual)
    assert asked.wait(2 if manual else 0.1) is manual
    assert not opened


@pytest.mark.parametrize(
    ("result", "state", "expected"),
    [(0, 2, True), (0, 3, True), (0, 4, True), (0, 1, False), (0, 5, False), (-1, 0, True)],
    ids=["fullscreen", "exclusive-game", "presentation", "locked", "normal", "query-failed"],
)
def test_automatic_update_waits_while_an_app_is_fullscreen(
    monkeypatch: pytest.MonkeyPatch, result: int, state: int, expected: bool
) -> None:
    from wintray import update

    def query(pointer: Any) -> int:
        pointer._obj.value = state
        return result

    monkeypatch.setattr("wintray.update.sys.platform", "win32")
    monkeypatch.setattr(
        "wintray.update.ctypes.WinDLL",
        lambda _name: SimpleNamespace(SHQueryUserNotificationState=query),
        raising=False,
    )
    monkeypatch.setattr(update, "_has_windows", lambda _overlay: False)
    controller = SimpleNamespace(
        stopping=threading.Event(),
        _native_ready=True,
        visible=False,
        panel_picker=SimpleNamespace(is_open=False),
        _refresh_thread=None,
        quota_label=None,
    )

    assert update._busy(controller) is expected


def test_panel_offers_auto_update_only_to_turn_it_off(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)

    def update_rows() -> list[dict[str, object]]:
        return [
            row
            for row in cast(
                list[dict[str, object]], _panel_menu_row(controller, "general_menu")["children"]
            )
            if row.get("i18nKey") == "auto_update_toggle"
        ]

    prefs._save_preferences({"auto_update": True})
    assert not update_rows()
    monkeypatch.setattr("wintray.app.self_update.installed_bundle", lambda: tmp_path)
    (row,) = update_rows()
    assert row["checked"] is True
    controller.handle_panel_message(json.dumps({"action": row["action"]}))
    assert prefs._load_preferences()["auto_update"] is False
    assert not update_rows()


def test_manual_update_check_bypasses_gates_and_sends_a_notification_for_unbundled_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wintray import update

    release = update_checker.ReleaseInfo(
        version="99.0.0",
        html_url="https://github.com/aqua5230/usage/releases/tag/v99.0.0",
        body="release notes",
    )
    preferences: dict[str, object] = {
        "auto_update": False,
        "update_skipped_version": release.version,
        "update_dismissed_at": 2_000_000_000.0,
        "last_update_check": {"checked_at": 2_000_000_000.0},
    }
    saved: list[dict[str, object]] = []
    notifications: list[tuple[update_checker.ReleaseInfo, Path | None, bool]] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    monkeypatch.setattr(wintray, "_current_version", lambda: "1.0.0")
    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences.copy())
    monkeypatch.setattr(wintray, "_save_preferences", lambda data: saved.append(dict(data)))
    monkeypatch.setattr("wintray.app.update_gate.time.time", lambda: 2_000_000_000.0)
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda version: update_checker.ReleaseCheckResult(release),
    )

    monkeypatch.setattr(controller, "_message_box", lambda *_: pytest.fail("unexpected dialog"))
    monkeypatch.setattr(
        update,
        "show_update_notification",
        lambda controller, release, target, current, *, manual: notifications.append(
            (release, target, manual)
        ),
    )

    controller._check_update_in_background(
        manual=True,
    )

    assert saved[-1]["last_update_check"] == {
        "checked_at": 2_000_000_000.0,
        "current_version": "1.0.0",
        "latest_version": "99.0.0",
        "release_url": release.html_url,
    }
    assert notifications == [(release, None, True)]


@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("manual", [False, True])
def test_packaged_windows_opt_in_routes_release_or_logs_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, failed: bool, manual: bool
) -> None:
    from updates import self_update
    from wintray import update

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    release = update_checker.ReleaseInfo("2.0.0", "https://example.test", "")
    monkeypatch.setattr(self_update, "installed_bundle", lambda: tmp_path)
    monkeypatch.setattr(wintray, "_current_version", lambda: "1.0.0")
    monkeypatch.setattr(wintray, "_load_preferences", lambda: {"auto_update": True})
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda _: update_checker.ReleaseCheckResult(
            None if failed else release, failed, "offline" if failed else None
        ),
    )
    dialogs: list[str] = []

    def message_box(text: str, style: int = 0) -> int:
        dialogs.append(text)
        return 0

    monkeypatch.setattr(controller, "_message_box", message_box)
    monkeypatch.setattr(
        update, "show_update_notification", lambda *_: pytest.fail("unexpected reminder")
    )
    prepared: list[object] = []

    def prepare(_: Any, target: Path, current: str, latest: Any, *, manual: bool) -> bool:
        prepared.append((target, current, latest, manual))
        return False

    monkeypatch.setattr(update, "prepare", prepare)
    assert controller._check_update_in_background(manual=manual) is failed
    assert prepared == ([] if failed else [(tmp_path, "1.0.0", release, manual)])
    # Someone who asked gets an answer; the automatic check stays quiet.
    assert len(dialogs) == (1 if failed and manual else 0)


def test_session_hook_toggles_run_in_background_helpers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def record(name: str) -> int:
        calls.append(name)
        return 0

    hooks = SimpleNamespace(
        is_resume_enabled=lambda: False,
        enable_session_resume=lambda: record("enable_resume"),
        disable_session_resume=lambda: record("disable_resume"),
        is_terse_mode_enabled=lambda: True,
        enable_terse_mode=lambda: record("enable_terse"),
        disable_terse_mode=lambda: record("disable_terse"),
    )
    monkeypatch.setitem(sys.modules, "installer.session_hooks", hooks)
    monkeypatch.setattr("installer.session_hooks", hooks)
    controller = wintray._WindowsTrayController(mock=True, interval=60)

    controller._toggle_session_resume_in_background()
    controller._toggle_terse_mode_in_background()

    assert calls == ["enable_resume", "disable_terse"]


def test_run_app_bails_out_when_another_instance_holds_the_lock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Regression: a second tray instance used to fight the first over the
    # WebView2 user-data directory and linger as a bare white window.
    notices: list[str] = []
    monkeypatch.setattr(wintray, "_acquire_single_instance_lock", lambda: False)
    monkeypatch.setattr(wintray, "_show_already_running_notice", lambda: notices.append("shown"))
    fake_webview = SimpleNamespace(
        create_window=lambda *args, **kwargs: pytest.fail("window must not be created"),
        start=lambda **kwargs: pytest.fail("webview must not start"),
    )
    monkeypatch.setitem(sys.modules, "webview", fake_webview)

    wintray.run_app(mock=True, interval=60)

    assert notices == ["shown"]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows named mutex")
def test_single_instance_lock_blocks_second_acquire_until_released(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Use a test-specific mutex name so a real tray running on this machine
    # cannot interfere.
    monkeypatch.setattr(wintray, "_SINGLE_INSTANCE_MUTEX", "usage-tray-single-instance-pytest")
    assert wintray._acquire_single_instance_lock() is True
    try:
        assert wintray._acquire_single_instance_lock() is False
    finally:
        wintray._release_single_instance_lock()
    assert wintray._acquire_single_instance_lock() is True
    wintray._release_single_instance_lock()


def test_menu_actions_pass_real_pystray_signature_validation() -> None:
    # Regression: pystray validates every action's co_argcount when a MenuItem
    # is constructed, and the panel-switch lambda used to carry a third
    # defaulted positional parameter, raising ValueError before the tray icon
    # ever appeared. Build the menu against the real pystray to catch that.
    pytest.importorskip("pystray", reason="pystray is a Windows-only extra")
    controller = SimpleNamespace(
        language="en",
        picker_state=SimpleNamespace(menu_title=lambda _language: "Switch Panel…"),
        open_panel_picker=lambda: None,
        active_panel_id="classic",
        tray_provider="claude",
        quota_label_enabled=False,
        toggle_quota_label=lambda: None,
        set_tray_provider=lambda provider: None,
        set_language=lambda language: None,
        set_tray_value_mode=lambda mode: None,
        toggle_label_provider=lambda provider: None,
        switch_panel=lambda panel_id: None,
        show_panel=lambda: None,
        reset_panel_position=lambda: None,
        refresh=lambda: None,
        toggle_login=lambda: None,
        toggle_hide_section=lambda key: None,
        toggle_quota_notifications=lambda: None,
        select_quota_threshold=lambda percent: None,
        toggle_window_keeper=lambda: None,
        toggle_session_resume=lambda: None,
        toggle_terse_mode=lambda: None,
        check_update=lambda: None,
        report_issue=lambda: None,
        quit=lambda: None,
    )

    menu = wintray._menu(controller)  # type: ignore[arg-type]

    assert menu is not None


def test_language_choice_refreshes_native_tray_labels(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pytest.importorskip("pystray", reason="pystray is a Windows-only extra")
    from pystray._base import Icon

    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.delenv("TT_LANG", raising=False)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    monkeypatch.setattr(controller, "inject_state", lambda **_kwargs: None)
    monkeypatch.setattr(controller, "refresh", lambda: None)

    rendered_labels: list[str] = []

    class TestIcon(Icon):  # type: ignore[misc]
        def _update_menu(self) -> None:
            picker, _taskbar, language, *_ = self.menu
            rendered_labels.extend((picker.text, language.text))

    controller.icon = TestIcon("usage-test", menu=wintray._menu(controller))
    language_menu = next(
        item for item in controller.icon.menu if item.text == _t("en", "language_menu")
    )
    assert language_menu.text == _t("en", "language_menu")
    japanese = next(item for item in language_menu.submenu if item.text == "日本語")
    japanese(controller.icon)

    assert controller.latest_state.language == "ja"
    assert rendered_labels == [controller.picker_state.menu_title("ja"), _t("ja", "language_menu")]


def test_language_override_disables_windows_language_menu(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    monkeypatch.setenv("USAGE_LANG", "en")
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    save_lang("ko")
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(controller, "inject_state", lambda **_kwargs: None)
    monkeypatch.setattr(controller, "refresh", lambda: None)

    panel_item = _panel_menu_row(controller, "language_menu")
    assert panel_item.get("disabled") is True
    language_group = next(
        entry
        for entry in wintray_menu.windows_menu_model()
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "language_menu"
    )
    pystray = SimpleNamespace(Menu=lambda *items: items, MenuItem=lambda *_args, **kw: kw)
    tray_item = wintray._tray_menu_entry(pystray, controller, language_group)
    assert tray_item.get("enabled") is False

    controller.set_language("ja")
    assert saved_lang() == "ko"
    assert controller.language == "en"


def test_windows_language_choice_refreshes_terse_sidecar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")
    monkeypatch.delenv("USAGE_LANG", raising=False)
    monkeypatch.delenv("TT_LANG", raising=False)
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    resume = tmp_path / "usage-resume-prompt.json"
    resume.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(session_hooks, "RESUME_PROMPT_SIDECAR", resume)
    calls: list[str] = []
    monkeypatch.setattr(session_hooks, "refresh_terse_sidecar", lambda: calls.append("refresh"))
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(controller, "inject_state", lambda **_kwargs: None)
    monkeypatch.setattr(controller, "refresh", lambda: None)

    controller.set_language("ja")

    assert calls == ["refresh"]
    sidecar = json.loads(resume.read_text(encoding="utf-8"))
    assert sidecar["lang"] == sidecar["system_lang"] == "ja"
    assert controller.language == "ja"


@pytest.mark.skipif(
    sys.platform != "darwin",
    reason="panels.panel_ids() lazily imports the PyObjC-backed HTMLPanel",
)
def test_windows_panel_registry_stays_in_sync_with_macos() -> None:
    # Regression: stained_glass and origami landed in panels/__init__.py
    # without being added here, so Windows users couldn't select them and
    # PANEL_HEIGHTS[panel_id] would have raised KeyError on first use.
    mac_ids = set(panels.panel_ids())
    assert {panel[0] for panel in wintray.WINDOWS_PANELS} == mac_ids
    assert set(wintray.PANEL_HEIGHTS) == mac_ids


def test_reset_tray_uses_display_value(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state = _state()
    row = menubar_state._quota_row("Session", 100.0, 999.0, 1000.0, menubar_state.CLAUDE_COLOR)
    controller.latest_state.claude_session = row
    controller.icon = SimpleNamespace(icon=None, title=None)
    calls: list[float | None] = []
    taskbar: list[float | None] = []

    def draw(percent: float | None, mode: str = "left") -> object:
        calls.append(percent)
        return object()

    monkeypatch.setattr(wintray, "draw_tray_icon", draw)
    monkeypatch.setattr(
        controller, "_update_taskbar_progress", lambda percent: taskbar.append(percent)
    )
    controller._update_tray()
    assert calls == taskbar == [0.0]
    assert "Claude Session: 0%" in controller.icon.title
    assert row.percent == 100.0


@pytest.mark.parametrize("panel", ["classic", "basketball"])
@pytest.mark.parametrize("manual", [False, True])
def test_refresh_chip_only_shows_during_manual_refresh(
    monkeypatch: pytest.MonkeyPatch, manual: bool, panel: str
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state.language = controller.language = "en"
    controller.active_panel_id = panel
    controller.visible = True
    started, release = threading.Event(), threading.Event()
    pushed: list[dict[str, object]] = []
    state = _state()
    state.status_text = "Status: ✓ Synced"

    def build_state(**_kwargs: object) -> menubar_state.PopoverState:
        started.set()
        assert release.wait(2)
        return state

    monkeypatch.setattr(controller, "_build_state", build_state)
    monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)
    monkeypatch.setattr(controller, "_process_quota_notifications", lambda _state: None)
    monkeypatch.setattr(controller, "_update_tray", lambda: None)
    monkeypatch.setattr(
        controller,
        "inject_state",
        lambda: pushed.append(
            cast(dict[str, object], _state_payload(controller.latest_state)["footer"])
        ),
    )
    if manual:
        controller.handle_panel_message({"action": "refresh"})
    else:
        controller.refresh()
    try:
        assert started.wait(2)
        refreshing = _t(
            controller.language, "status_text", value=_t(controller.language, "status_refreshing")
        )
        assert (controller.latest_state.status_text == refreshing) is manual
        assert bool(pushed) is (manual or panel == "basketball")
        assert all(footer["refreshing"] and not footer["statusSynced"] for footer in pushed)
        assert all((footer["status"] == refreshing) is manual for footer in pushed)
    finally:
        release.set()
        thread = controller._refresh_thread
        if thread is not None:
            thread.join(2)
    assert controller._refresh_in_flight is False
    assert controller.latest_state.status_text == "Status: ✓ Synced"
    assert pushed[-1]["refreshing"] is False
    assert pushed[-1]["statusSynced"] is True
    assert pushed[-1]["status"] == "Status: ✓ Synced"


@pytest.mark.parametrize("reason", [None, "offline", "rate_limited", "server", "bad_response"])
def test_windows_update_failure_retries(
    monkeypatch: pytest.MonkeyPatch, reason: str | None
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    calls: list[tuple[str, int]] = []
    retries: list[bool] = []

    def message(text: str, *, style: int) -> int:
        calls.append((text, style))
        return 4

    monkeypatch.setattr(controller, "_message_box", message)
    monkeypatch.setattr(controller, "check_update", lambda: retries.append(True))
    monkeypatch.setattr(wintray, "_load_preferences", lambda: {})
    monkeypatch.setattr(wintray, "_current_version", lambda: "1.0.0")
    monkeypatch.setattr(
        update_checker,
        "check_latest_release_result",
        lambda version: update_checker.ReleaseCheckResult(None, True, reason),
    )
    assert controller._check_update_in_background(manual=True)
    expected = _t("en", "update_check_failed")
    if reason is not None:
        expected += "\n" + _t("en", "update_check_failed_" + reason)
    assert calls == [(expected, 0x35)]
    assert retries == [True]


@pytest.mark.parametrize("failed", [True, False])
def test_windows_auto_check_schedule_finishes(
    monkeypatch: pytest.MonkeyPatch, failed: bool
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    calls: list[dict[str, bool]] = []

    def check(**kwargs: bool) -> bool:
        calls.append(kwargs)
        return failed

    monkeypatch.setattr(controller, "_check_update_in_background", check)
    monkeypatch.setattr("wintray.app.time.time", lambda: 100.0)
    assert controller._auto_check_schedule.try_begin(100)
    controller._run_auto_update_check()
    assert calls == [{"manual": False}]
    assert controller._auto_check_schedule._failures == int(failed)
    assert not controller._auto_check_schedule.try_begin(3699)
    assert controller._auto_check_schedule.try_begin(3700)


def test_windows_poll_loop_rechecks_each_hour(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = True
    now = [0.0]
    ticks = iter([100.0, 3699.0, 3700.0])
    refreshes: list[float] = []
    checks: list[dict[str, bool]] = []
    clears: list[float] = []

    def wait(interval: float) -> bool:
        value = next(ticks, None)
        if value is None:
            return True
        now[0] = value
        return False

    def check(**kwargs: bool) -> bool:
        checks.append(kwargs)
        return False

    monkeypatch.setattr(controller.stopping, "wait", wait)
    monkeypatch.setattr("wintray.app.time.time", lambda: now[0])
    monkeypatch.setattr(controller, "refresh", lambda: refreshes.append(now[0]))
    monkeypatch.setattr(controller, "_clear_stale_update_cache", lambda: clears.append(now[0]))
    monkeypatch.setattr(controller, "_check_update_in_background", check)
    monkeypatch.setattr(
        "wintray.app.threading.Thread", lambda *, target, daemon: SimpleNamespace(start=target)
    )
    controller._poll_loop()
    assert refreshes == clears == [100, 3699, 3700]
    assert checks == [{"manual": False}] * 2
    assert controller._poll_thread is None


@pytest.mark.parametrize("trust", ["untrusted", "disabled", "trusted", "unknown", "not_installed"])
def test_keeper_and_terse_menu_warnings(monkeypatch: pytest.MonkeyPatch, trust: str) -> None:
    from installer import codex_hook_trust
    from quota import keeper_outcome, window_keeper

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_session_resume_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_claude_pane_enabled", lambda: False)
    monkeypatch.setattr(wintray, "_window_keeper_enabled", lambda: True)
    monkeypatch.setattr(wintray, "_terse_mode_enabled", lambda: True)
    monkeypatch.setattr(codex_hook_trust, "codex_terse_hook_trust", lambda: trust)
    keeper_outcome.record_result(
        window_keeper.WINDOW_KEEPER_STATE_PATH,
        {
            "last_result": "failed",
            "last_error_kind": "not_found",
            "last_result_at": 1000,
        },
    )
    keeper = _panel_menu_row(controller, "window_keeper_menu")
    terse = _panel_menu_row(controller, "terse_mode_menu")
    # The warning also shows on the closed group.
    assert _panel_menu_row(controller, "reminders_menu")["label"] == "Alerts & Timers ⚠"
    assert str(_panel_menu_row(controller, "ai_tools_menu")["label"]).endswith(" ⚠") is (
        trust in ("untrusted", "disabled")
    )
    assert str(keeper["label"]).endswith(" ⚠")
    assert "Claude" in str(keeper["tooltip"])
    assert str(terse["label"]).endswith(" ⚠") is (trust in ("untrusted", "disabled"))
    if trust in ("untrusted", "disabled"):
        assert "/hooks" in str(terse["tooltip"])
    keeper_outcome.record_result(
        window_keeper.WINDOW_KEEPER_STATE_PATH,
        keeper_outcome.classify(subprocess.CompletedProcess([], 0)),
    )
    keeper = _panel_menu_row(controller, "window_keeper_menu")
    assert not str(keeper["label"]).endswith(" ⚠")
    assert _panel_menu_row(controller, "reminders_menu")["label"] == "Alerts & Timers"


_NATIVE_ICON_METHODS = (
    "_show",
    "_hide",
    "_update_icon",
    "_update_title",
    "_release_icon",
    "_on_display_change",
    "_on_taskbarcreated",
)


@pytest.mark.parametrize("method", _NATIVE_ICON_METHODS)
def test_native_icon_methods_share_reentrant_lock(
    monkeypatch: pytest.MonkeyPatch,
    method: str,
) -> None:
    entered = threading.Event()
    release = threading.Event()
    attempted = threading.Event()
    displayed = threading.Event()
    calls: list[str] = []

    def native_call(self: Any, *args: object) -> None:
        # Message arguments of zero/None are forwarded unchanged.
        if args:
            assert args == (0, None)
        calls.append(method)
        if method == "_update_icon":
            self._release_icon()  # Must allow the backend's nested call.
        entered.set()
        assert release.wait(3)

    def display(self: Any, *args: object) -> None:
        displayed.set()

    base: Any = type("FakeIcon", (), {name: native_call for name in _NATIVE_ICON_METHODS})
    # Keep the nested release non-blocking; it must still acquire the same lock.
    if method == "_update_icon":
        base._release_icon = lambda self: calls.append("nested_release")
    monkeypatch.setitem(sys.modules, "pystray", SimpleNamespace(Icon=base))
    monkeypatch.setattr(wintray, "os", SimpleNamespace(name="nt"))
    icon = wintray._tray_icon_class()()
    args = (0, None) if method.startswith("_on_") else ()
    first = threading.Thread(target=getattr(icon, method), args=args)
    first.start()
    try:
        assert entered.wait(3)
        # Swap the base handler only after the first thread has entered it.
        base._on_display_change = display

        def other_thread() -> None:
            attempted.set()
            icon._on_display_change(0, None)

        second = threading.Thread(target=other_thread)
        second.start()
        assert attempted.wait(3)
        assert not displayed.wait(0.05)
    finally:
        release.set()
        first.join(3)
    second.join(3)
    assert not first.is_alive() and not second.is_alive()
    assert displayed.is_set()
    assert calls == ([method, "nested_release"] if method == "_update_icon" else [method])


def test_native_icon_factory_non_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pystray", SimpleNamespace(Icon=object))
    monkeypatch.setattr(wintray, "os", SimpleNamespace(name="posix"))
    assert wintray._tray_icon_class() is object


@pytest.mark.parametrize("handle", [None, 0, 0x1234567887654321])
@pytest.mark.parametrize("error", [0, 183])
def test_native_mutex_handle_boundaries(
    monkeypatch: pytest.MonkeyPatch,
    handle: int | None,
    error: int,
) -> None:
    closed: list[int] = []
    monkeypatch.setattr(
        wintray,
        "_kernel32",
        SimpleNamespace(
            CreateMutexW=lambda *_args: handle,
            CloseHandle=closed.append,
        ),
    )
    monkeypatch.setattr(ctypes, "get_last_error", lambda: error, raising=False)
    monkeypatch.setattr(wintray, "_single_instance_handle", None)
    assert wintray._acquire_single_instance_lock() is (not handle or error != 183)
    wintray._release_single_instance_lock()
    wintray._release_single_instance_lock()
    assert closed == ([handle] if handle else [])
    assert wintray._single_instance_handle is None


@pytest.mark.parametrize("handle", [None, 0, 0x1234567887654321])
@pytest.mark.parametrize("dpi", [0, 96])
def test_native_geometry_handle_boundaries(
    monkeypatch: pytest.MonkeyPatch,
    handle: int | None,
    dpi: int,
) -> None:
    received: list[object] = []

    def get_dpi(hwnd: object) -> int:
        received.append(hwnd)
        return dpi

    def set_pos(*args: object) -> bool:
        received.append(args)
        return False

    monkeypatch.setattr(wintray, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(
        wintray,
        "_user32",
        SimpleNamespace(
            GetDpiForWindow=get_dpi,
            SetWindowPos=set_pos,
        ),
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.window = _window(
        native=SimpleNamespace(
            Handle=SimpleNamespace(ToInt64=lambda: handle),
        )
    )
    assert controller._window_dpi_scale() == (1.0 if dpi else None)
    assert received == [handle]
    monkeypatch.setattr(controller, "_content_scale", lambda: 1.0)
    assert controller._apply_geometry_without_showing(0, 0, 0, 0) is False
    assert received[-1] == (handle, None, 0, 0, 0, 0, 0x0014)


@pytest.mark.parametrize(
    "mode",
    [
        "incomplete_stop",
        "incomplete_complete",
        "wait_failed",
        "wait_exception",
        "result_exception",
        "stop",
        "zero_bytes",
        "submit_error_zero",
        "result_error_zero",
    ],
)
def test_native_watcher_pending_lifetime(
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
    tmp_path: Path,
) -> None:
    calls: list[object] = []
    last_error = 0
    reads = 0
    waits = 0
    results = 0
    changes: list[windows_watch.WindowsFileEventChanges] = []

    def set_error(value: int) -> None:
        nonlocal last_error
        last_error = value

    def read(*args: object) -> bool:
        nonlocal reads
        reads += 1
        calls.append("read")
        set_error(0 if mode == "submit_error_zero" else 997)
        return False

    def wait(*args: object) -> int:
        nonlocal waits
        waits += 1
        calls.append("wait")
        if mode == "wait_exception":
            raise RuntimeError("wait")
        if mode == "wait_failed":
            return windows_watch._WAIT_FAILED
        if mode == "stop" or waits > (2 if mode == "incomplete_complete" else 1):
            return 0
        return 1

    def result(directory: object, overlapped: object, transferred: object, block: bool) -> bool:
        nonlocal results
        calls.append(("result", block))
        if block:
            set_error(995)  # Cancellation completes with an aborted operation.
            return False
        results += 1
        if mode == "result_exception":
            raise RuntimeError("result")
        if mode.startswith("incomplete") and results == 1:
            set_error(996)
            return False
        if mode == "result_error_zero":
            set_error(0)
            return False
        # DWORD defaults to zero: overflow requires a full scan.
        return True

    fake = SimpleNamespace(
        ResetEvent=lambda *_args: calls.append("reset"),
        ReadDirectoryChangesW=read,
        WaitForMultipleObjects=wait,
        GetOverlappedResult=result,
        CancelIoEx=lambda *_args: calls.append("cancel"),
        CloseHandle=lambda handle: calls.append(("close", handle)),
    )
    monkeypatch.setattr(windows_watch, "_kernel32", fake)
    monkeypatch.setattr(ctypes, "set_last_error", set_error, raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: last_error, raising=False)
    spec = windows_watch.WindowsWatchSpec(tmp_path, recursive=True)
    runtime = windows_watch._WatchRuntime(spec, 11, 12, threading.Event())
    watcher = windows_watch.WindowsUsageWatcher([spec], changes.append)
    watcher._stop_handle = 10
    if mode in ("wait_exception", "result_exception"):
        with pytest.raises(RuntimeError):
            watcher._watch_directory(runtime)
    else:
        watcher._watch_directory(runtime)
    assert runtime.ready.is_set()
    assert calls[-2:] == [("close", 12), ("close", 11)]
    if mode == "submit_error_zero":
        assert "cancel" not in calls
        assert reads == 1
    else:
        assert calls[-4:] == ["cancel", ("result", True), ("close", 12), ("close", 11)]
        assert calls.count("cancel") == 1
        assert reads == (
            2
            if mode
            in (
                "zero_bytes",
                "incomplete_complete",
                "result_error_zero",
            )
            else 1
        )
    if mode in ("zero_bytes", "incomplete_complete", "result_error_zero"):
        assert changes == [windows_watch.WindowsFileEventChanges(frozenset(), True)]
    else:
        assert changes == []


def test_native_run_app_rejects_missing_window(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wintray, "_acquire_single_instance_lock", lambda: True)
    monkeypatch.setattr(wintray, "_user32", None)
    monkeypatch.setattr(wintray, "panel_html", lambda _filename: "")
    monkeypatch.setattr(wintray, "_system_background_color", lambda: "#ffffff")
    monkeypatch.setitem(
        sys.modules,
        "webview",
        SimpleNamespace(
            create_window=lambda *_args, **_kwargs: None,
        ),
    )
    with pytest.raises(RuntimeError, match="pywebview did not create a window"):
        wintray.run_app(mock=True, preferences_snapshot={})


@pytest.mark.skipif(sys.platform != "win32", reason="private Windows DLL signatures")
def test_native_dll_signatures_are_private_and_pointer_sized() -> None:
    from ctypes import wintypes

    windll: Any = getattr(ctypes, "windll")  # noqa: B009
    assert wintray._user32 is not windll.user32
    assert wintray._kernel32 is not windll.kernel32
    assert wintray._kernel32.CreateMutexW.argtypes == [
        wintypes.LPVOID,
        wintypes.BOOL,
        wintypes.LPCWSTR,
    ]
    assert wintray._kernel32.CreateMutexW.restype is wintypes.HANDLE
    assert wintray._kernel32.CloseHandle.argtypes == [wintypes.HANDLE]
    assert wintray._kernel32.CloseHandle.restype is wintypes.BOOL
    assert wintray._user32.GetDpiForWindow.argtypes == [wintypes.HWND]
    assert wintray._user32.GetDpiForWindow.restype is wintypes.UINT
    assert wintray._user32.SetWindowPos.argtypes == [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    assert wintray._user32.SetWindowPos.restype is wintypes.BOOL
    value = 0x1234567887654321 if ctypes.sizeof(wintypes.HANDLE) == 8 else 0x12345678
    assert wintypes.HANDLE(value).value == value


def test_muse_tooltip_and_notification_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    state = _state()
    state.hide_muse = False
    state.muse_session = replace(state.claude_session, percent=91.0)
    state.muse_weekly = replace(state.claude_weekly, percent=96.0)
    assert "Muse Session: 91% · Weekly: 96%" in wintray.build_tooltip(state)
    state.hide_muse = True
    assert "Muse" not in wintray.build_tooltip(state)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    channels: dict[str, tuple[float | None, bool]] = {}
    monkeypatch.setattr(
        controller._quota_notifier,
        "update",
        lambda values, _scopes=None: channels.update(values) or [],
    )
    controller._process_quota_notifications(state)
    assert channels["muse_session"] == (91.0, True)
    assert channels["muse_weekly"] == (96.0, True)
    state.muse_stale = {"ageText": "1h ago"}
    controller._process_quota_notifications(state)
    assert channels["muse_session"] == (91.0, False)


def test_muse_notification_uses_muse_name(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    state = _state()
    state.muse_session = replace(state.claude_session, percent=91.0)
    shown: list[str] = []

    def show_toast(title: str, body: str) -> bool:
        shown.append(body)
        return True

    monkeypatch.setattr(controller, "_show_interactive_toast", show_toast)
    controller._send_quota_notification(NotificationEvent("warn", "muse_session", 90.0), state)
    assert "Muse" in shown[0]
    assert "91%" in shown[0]


def test_panel_switch_updates_argon_weekly_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "preferences.json")
    window = AgyQuotaWindow(75, "60m", 60)
    quota = AgyQuotaResult(
        [
            AgyQuotaGroup("GEMINI MODELS", [], window, window),
            AgyQuotaGroup("GEMINI 4 ARGON", [], window, None),
        ],
        "2026-01-01T00:00:00+00:00",
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    for group, expected in [("argon", True), ("gemini", False)]:
        controller.handle_panel_message(
            json.dumps({"action": "set_agy_quota_group", "group": group})
        )
        assert controller.latest_state.agy_weekly_only is expected
        agy = cast(dict[str, object], _state_payload(controller.latest_state)["agy"])
        assert agy["weeklyOnly"] is expected
        assert agy["availableGroups"] == ["gemini", "argon"]


def test_launch_at_login_failure_shows_message(monkeypatch: pytest.MonkeyPatch) -> None:
    messages: list[str] = []
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)

    def fail() -> None:
        raise PermissionError("access denied")

    monkeypatch.setattr(win_login_item, "enable", fail)
    controller = SimpleNamespace(language="zh-TW", _notify=messages.append)
    wintray._WindowsTrayController.toggle_login(cast(Any, controller))
    assert messages == [_t("zh-TW", "launch_at_login_failed", error="access denied")]


def test_panel_action_and_tray_show_finish_while_notification_is_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    opened = threading.Event()
    close_message = threading.Event()
    panel_done = threading.Event()
    tray_done = threading.Event()
    message_threads: list[threading.Thread] = []

    def message_box(_text: str) -> None:
        message_threads.append(threading.current_thread())
        opened.set()
        close_message.wait(10)

    def run_panel_action() -> None:
        controller.handle_panel_message({"action": "toggle_window_keeper"})
        panel_done.set()

    def run_tray_action() -> None:
        controller.show_panel()
        tray_done.set()

    monkeypatch.setattr(controller, "_message_box", message_box)
    toggled = threading.Event()
    monkeypatch.setattr(controller, "_toggle_panel_visibility", toggled.set)
    monkeypatch.setattr(sys, "platform", "win32")
    panel_thread = threading.Thread(target=run_panel_action, daemon=True)
    tray_thread = threading.Thread(target=run_tray_action, daemon=True)
    panel_thread.start()
    try:
        assert opened.wait(5)
        tray_thread.start()
        assert panel_done.wait(3)
        assert tray_done.wait(3)
        assert toggled.is_set()
        assert message_threads[0] is not panel_thread
        assert message_threads[0].daemon
    finally:
        close_message.set()
        panel_thread.join(5)
        if tray_thread.ident is not None:
            tray_thread.join(5)
        if message_threads:
            message_threads[0].join(5)


def test_notifications_open_one_at_a_time_and_stop_on_quit(monkeypatch: pytest.MonkeyPatch) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    opened = threading.Semaphore(0)
    close = threading.Semaphore(0)
    shown: list[str] = []

    def message_box(text: str) -> None:
        shown.append(text)
        opened.release()
        close.acquire(timeout=5)

    monkeypatch.setattr(controller, "_message_box", message_box)
    controller._notify("first")
    assert opened.acquire(timeout=5)
    controller._notify("second")
    assert not opened.acquire(timeout=0.2)
    close.release()
    assert opened.acquire(timeout=5)
    controller._notify("third")
    controller.stopping.set()
    close.release()
    assert not opened.acquire(timeout=0.2)
    assert shown == ["first", "second"]


@pytest.mark.parametrize("style", [0x40, 0x5 | 0x30])
def test_message_box_is_topmost_and_in_foreground(
    monkeypatch: pytest.MonkeyPatch, style: int
) -> None:
    calls: list[tuple[int, str, str, int]] = []

    def message_box(owner: int, text: str, title: str, flags: int) -> int:
        calls.append((owner, text, title, flags))
        return 4

    monkeypatch.setattr(
        ctypes,
        "windll",
        SimpleNamespace(user32=SimpleNamespace(MessageBoxW=message_box)),
        raising=False,
    )
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    assert controller._message_box("message", style=style) == 4
    assert calls == [(0, "message", "usage", style | 0x40000 | 0x10000)]


@pytest.mark.parametrize("code", [0, 1])
def test_install_hook_also_sets_up_agy_and_grok_status_lines(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    from installer import setup_hook, statusline_settings

    calls: list[str] = []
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
    controller = SimpleNamespace(refresh=lambda: calls.append("refresh"))
    wintray._WindowsTrayController._install_hook(cast(Any, controller))
    expected = ["migrate", "agy:True", "grok:True"] if code == 0 else []
    assert calls == [*expected, "refresh"]


@pytest.mark.parametrize("raises", [False, True])
def test_statusline_toggle_failure_shows_message(
    monkeypatch: pytest.MonkeyPatch, raises: bool
) -> None:
    messages: list[str] = []
    refreshed = []

    def fail() -> tuple[str, int]:
        if raises:
            raise OSError("access denied")
        return "install", 1

    monkeypatch.setattr(wintray, "_toggle_statusline_settings", fail)
    controller = SimpleNamespace(
        language="zh-TW", _notify=messages.append, refresh=lambda: refreshed.append(True)
    )
    wintray._WindowsTrayController._toggle_statusline(cast(Any, controller))
    assert len(messages) == 1
    assert _t("zh-TW", "statusline_action_failed") in messages[0]
    assert refreshed == [True]


@pytest.mark.parametrize("action", ["_toggle_statusline", "_install_hook"])
@pytest.mark.parametrize("code", [0, "Windows Python missing"])
def test_hook_action_handles_system_exit(
    monkeypatch: pytest.MonkeyPatch, action: str, code: int | str
) -> None:
    from installer import setup_hook

    def fail() -> None:
        raise SystemExit(code)

    monkeypatch.setattr(wintray, "_toggle_statusline_settings", fail)
    monkeypatch.setattr(setup_hook, "setup", fail)
    messages: list[str] = []
    refreshed: list[bool] = []
    controller = SimpleNamespace(
        language="en",
        _message_box=messages.append,
        _notify=messages.append,
        refresh=lambda: refreshed.append(True),
    )
    getattr(wintray._WindowsTrayController, action)(controller)
    assert refreshed == [True]
    assert len(messages) == (0 if code == 0 else 1)
    if code:
        assert str(code) in messages[0]


@pytest.mark.parametrize(
    "channel",
    [
        "claude_session",
        "claude_weekly",
        "codex_session",
        "codex_weekly",
        "agy_session",
        "agy_weekly",
    ],
)
def test_expired_quota_notification_window_ends_silently(
    monkeypatch: pytest.MonkeyPatch, channel: str
) -> None:
    from quota.notifications import QuotaNotifier

    monkeypatch.setattr(wintray, "_quota_notifications_enabled", lambda: True)
    state = menubar_state._empty_state()
    events: list[str] = []
    controller = SimpleNamespace(
        _quota_notifier=QuotaNotifier(),
        mock=False,
        _send_quota_notification=lambda event, _state: events.append(event.kind),
    )

    def observe(percent: float, reset: float, now: float) -> list[str]:
        events.clear()
        setattr(
            state,
            channel,
            menubar_state._quota_row("", percent, reset, now, menubar_state.CLAUDE_COLOR, "en"),
        )
        wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
        return events

    assert observe(100.0, 999.0, 1000.0) == []
    assert observe(100.0, 1600.0, 1000.0) == ["depleted"]
    assert observe(100.0, 1600.0, 1700.0) == []
    assert observe(96.0, 20000.0, 2200.0) == ["warn"]


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(
    "reset,expected_text,expected_percent",
    [(11500.0, "2h55m", 100.0), (None, "75%", 25.0), (999.0, "75%", 25.0)],
)
def test_taskbar_label_weekly_full_countdown(
    monkeypatch: pytest.MonkeyPatch,
    provider: TrayProvider,
    reset: float | None,
    expected_text: str,
    expected_percent: float,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.tray_provider = provider
    controller.quota_label_enabled = True
    state = _state()
    # Only the selected provider is full; its session remains at 25%.
    weekly = replace(state.claude_weekly, percent=100, resets_at=reset)
    controller.latest_state = replace(
        state,
        claude_weekly=weekly if provider == "claude" else state.claude_weekly,
        codex_weekly=weekly if provider == "codex" else state.codex_weekly,
    )
    updates: list[tuple[str, float | None, str]] = []
    monkeypatch.setattr(
        wintray,
        "TaskbarQuotaLabel",
        lambda *_: SimpleNamespace(update=lambda *args: updates.append(args)),
    )
    monkeypatch.setattr("wintray.app.time.time", lambda: 1000.0)

    controller._update_quota_label_on_ui_thread()

    assert updates == [
        (
            f"{'Claude Code' if provider == 'claude' else 'Codex'}: {expected_text}"
            + (" left" if expected_text.endswith("%") else ""),
            expected_percent,
            wintray.build_tooltip(controller.latest_state, provider),
        )
    ]


@pytest.mark.parametrize("provider", ["claude", "codex"])
@pytest.mark.parametrize(
    "enabled,full,reset,expected_wait",
    [
        (True, True, 11500.0, 60),
        (False, True, 11500.0, 300),
        (True, False, 11500.0, 300),
        (True, True, None, 300),
        (True, True, 999.0, 300),
    ],
)
def test_hidden_poll_interval_with_quota_countdown(
    monkeypatch: pytest.MonkeyPatch,
    provider: TrayProvider,
    enabled: bool,
    full: bool,
    reset: float | None,
    expected_wait: int,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = False
    controller.tray_provider = provider
    controller.quota_label_enabled = enabled
    state = _state()
    # A full unselected provider must not keep hidden polling fast.
    weekly = replace(state.claude_weekly, percent=100, resets_at=reset)
    controller.latest_state = replace(
        state,
        claude_weekly=state.claude_weekly if provider == "claude" and not full else weekly,
        codex_weekly=state.codex_weekly if provider == "codex" and not full else weekly,
    )
    waits: list[float] = []

    def wait(interval: float) -> bool:
        if controller.stopping.is_set():
            return True
        waits.append(interval)
        return False

    def refresh() -> None:
        controller.stopping.set()

    monkeypatch.setattr(controller.stopping, "wait", wait)
    monkeypatch.setattr(controller, "refresh", refresh)
    monkeypatch.setattr(controller, "_clear_stale_update_cache", lambda: None)
    monkeypatch.setattr(controller._auto_check_schedule, "try_begin", lambda _now: False)
    monkeypatch.setattr("wintray.app.time.time", lambda: 1000.0 + sum(waits))
    controller._poll_loop()

    assert sum(waits) == expected_wait
    assert controller._poll_thread is None


def test_hidden_poll_refreshes_once_after_countdown_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = False
    controller.tray_provider = "claude"
    controller.quota_label_enabled = True
    state = _state()
    full = replace(state.claude_weekly, percent=100, resets_at=11500.0)
    controller.latest_state = replace(state, claude_weekly=full)
    waits: list[float] = []

    def wait(interval: float) -> bool:
        if controller.stopping.is_set():
            return True
        waits.append(interval)
        if len(waits) == 1:
            # The quota resets mid-wait, so the countdown is gone on the next wake.
            controller.latest_state = state
        return False

    def refresh() -> None:
        controller.stopping.set()

    monkeypatch.setattr(controller.stopping, "wait", wait)
    monkeypatch.setattr(controller, "refresh", refresh)
    monkeypatch.setattr(controller, "_clear_stale_update_cache", lambda: None)
    monkeypatch.setattr(controller._auto_check_schedule, "try_begin", lambda _now: False)
    monkeypatch.setattr("wintray.app.time.time", lambda: 1000.0)
    controller._poll_loop()

    assert waits == [60]


def test_hidden_poll_refreshes_soon_after_countdown_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = False
    controller.tray_provider = "claude"
    controller.quota_label_enabled = True
    state = _state()
    controller.latest_state = state
    waits: list[float] = []

    def wait(interval: float) -> bool:
        if controller.stopping.is_set():
            return True
        waits.append(interval)
        if len(waits) == 1:
            # A file event fills the weekly quota while the hidden loop is waiting.
            full = replace(state.claude_weekly, percent=100, resets_at=11500.0)
            controller.latest_state = replace(state, claude_weekly=full)
        return False

    def refresh() -> None:
        controller.stopping.set()

    monkeypatch.setattr(controller.stopping, "wait", wait)
    monkeypatch.setattr(controller, "refresh", refresh)
    monkeypatch.setattr(controller, "_clear_stale_update_cache", lambda: None)
    monkeypatch.setattr(controller._auto_check_schedule, "try_begin", lambda _now: False)
    monkeypatch.setattr("wintray.app.time.time", lambda: 1000.0)
    controller._poll_loop()

    assert waits == [60]


def test_windows_empty_state_marks_totals_not_ready() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)

    state = controller._empty_state()

    assert state.totals_ready is False


def test_shim_marks_windows_before_panel_scripts_run() -> None:
    # The felt panel decides at load whether to offer sharing; window.pywebview arrives later.
    html = wintray.panel_html("felt.html")
    marker = html.index('window.usageHost = "windows";')
    assert marker < html.index("const canShare")


def test_windows_hidden_provider_suppresses_notifications_while_visible_sends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from quota.notifications import QuotaNotifier
    from usage_common import prefs as common_prefs

    common_prefs._save_preferences({"hide_claude_section": True})
    monkeypatch.setattr(wintray, "_quota_notifications_enabled", lambda: True)
    state = menubar_state._empty_state()
    sent: list[tuple[str, str, float | None]] = []
    controller = SimpleNamespace(
        _quota_notifier=QuotaNotifier(),
        mock=False,
        _send_quota_notification=lambda event, _state: sent.append(
            (event.channel, event.kind, event.threshold)
        ),
    )

    state.claude_session = replace(state.claude_session, percent=80.0, available=True)
    state.codex_session = replace(state.codex_session, percent=80.0, available=True)
    wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
    assert sent == []

    state.claude_session = replace(state.claude_session, percent=95.0, available=True)
    state.codex_session = replace(state.codex_session, percent=95.0, available=True)
    wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
    assert sent == [("codex_session", "warn", 90.0)]


def test_windows_unhiding_provider_does_not_replay_old_notifications(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from quota.notifications import QuotaNotifier
    from usage_common import prefs as common_prefs

    common_prefs._save_preferences({"hide_muse_section": True})
    monkeypatch.setattr(wintray, "_quota_notifications_enabled", lambda: True)
    state = menubar_state._empty_state()
    sent: list[tuple[str, str, float | None]] = []
    controller = SimpleNamespace(
        _quota_notifier=QuotaNotifier(),
        mock=False,
        _send_quota_notification=lambda event, _state: sent.append(
            (event.channel, event.kind, event.threshold)
        ),
    )

    for pct in (80.0, 95.0, 100.0, 5.0):
        state.muse_weekly = replace(state.muse_weekly, percent=pct, available=True)
        wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
    assert sent == []

    common_prefs._save_preferences({"hide_muse_section": False})
    state.muse_weekly = replace(state.muse_weekly, percent=10.0, available=True)
    wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
    assert sent == []

    state.muse_weekly = replace(state.muse_weekly, percent=92.0, available=True)
    wintray._WindowsTrayController._process_quota_notifications(cast(Any, controller), state)
    assert sent == [("muse_weekly", "warn", 90.0)]


@pytest.mark.parametrize(
    ("panel", "work_area", "height", "scale", "expected"),
    [
        ((350, 220, 300, 500), (0, 0, 1100, 900), 400, 1, (170, 220, 172, 400)),
        ((100, 220, 300, 500), (0, 0, 1100, 900), 400, 1, (408, 220, 172, 400)),
        (
            (-1695, -405, 420, 750),
            (-1300, -333, 0, 367),
            900,
            1.5,
            (-1263, -464, 258, 1014),
        ),
    ],
    ids=("left", "right", "high-dpi-negative-monitor"),
)
def test_windows_picker_frame_converts_top_left_origin(
    panel: tuple[int, int, int, int],
    work_area: tuple[int, int, int, int],
    height: float,
    scale: float,
    expected: tuple[int, int, int, int],
) -> None:
    assert win_picker.frame_for_windows(panel, work_area, height, scale) == expected


class _PickerEvent:
    def __init__(self, *, loaded: bool = False) -> None:
        self.callbacks: list[Callable[..., None]] = []
        self.loaded = loaded

    def __iadd__(self, callback: Callable[..., None]) -> _PickerEvent:
        self.callbacks.append(callback)
        return self

    def __isub__(self, callback: Callable[..., None]) -> _PickerEvent:
        self.callbacks.remove(callback)
        return self

    def fire(self, *args: object) -> None:
        self.loaded = True
        for callback in self.callbacks.copy():
            callback(*args)

    def is_set(self) -> bool:
        return self.loaded


@pytest.fixture
def windows_picker(
    monkeypatch: pytest.MonkeyPatch,
) -> SimpleNamespace:
    from unittest.mock import Mock

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.visible = True
    main = _form(
        Handle=SimpleNamespace(ToInt64=lambda: 11),
        Left=600,
        Top=200,
        Width=364,
        Height=400,
        FormClosing=_PickerEvent(),
        LocationChanged=_PickerEvent(),
        SizeChanged=_PickerEvent(),
        DpiChanged=_PickerEvent(),
    )
    controller.window = _window(native=main, hide=Mock(), show=Mock(), load_url=Mock())
    monkeypatch.setattr(controller, "_content_scale", lambda: 1.0)
    monkeypatch.setattr(controller, "_native_work_area_for_point", lambda _: (0, 0, 1200, 900))
    child = _form(
        Handle=SimpleNamespace(ToInt64=lambda: 22),
        Left=0,
        Top=0,
        Width=0,
        Height=0,
        ShowInTaskbar=True,
        FormClosed=_PickerEvent(),
        FormClosing=_PickerEvent(),
        Deactivate=_PickerEvent(),
        BeginInvoke=lambda callback: callback(),
        Activate=Mock(),
        Hide=Mock(),
        browser=SimpleNamespace(webview=SimpleNamespace(ExecuteScriptAsync=Mock(), Focus=Mock())),
    )
    child.Close = Mock(side_effect=lambda: child.FormClosed.fire(child, None))
    window = _window(native=child, show=Mock(), events=SimpleNamespace(loaded=_PickerEvent()))
    placement: list[tuple[int, int, int, int]] = []

    def set_position(
        hwnd: int, _after: object, x: int, y: int, width: int, height: int, flags: int
    ) -> bool:
        assert hwnd == 22 and flags == 0x0014
        placement.append((x, y, width, height))
        child.Left, child.Top, child.Width, child.Height = placement[-1]
        return True

    foreground = Mock(return_value=11)
    keys = Mock(return_value=0)
    user32 = SimpleNamespace(
        GetForegroundWindow=foreground,
        GetAsyncKeyState=keys,
        GetWindowLongW=Mock(return_value=0x08000000 | 0x00040000),
        SetWindowLongW=Mock(),
        SetWindowPos=set_position,
    )
    monkeypatch.setattr(controller.panel_picker, "_user32", user32)
    monkeypatch.setattr(win_picker, "_round_corners", Mock())
    monkeypatch.setattr(controller.panel_picker, "_start_timeout", Mock())
    create_window = Mock(return_value=window)
    monkeypatch.setitem(
        sys.modules, "webview", SimpleNamespace(create_window=create_window, windows=[])
    )
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda callback: callback))

    def open_picker(*, show: bool = True) -> None:
        controller.handle_panel_message(json.dumps({"action": "open_panel_picker"}))
        if show:
            window.events.loaded.fire()
            post("content_height", height=480)

    def post(action: str, **data: object) -> None:
        api = create_window.call_args.kwargs["js_api"]
        api.postMessage(
            json.dumps({"action": action, "session": controller.panel_picker._session, **data})
        )

    return SimpleNamespace(
        controller=controller,
        picker=controller.panel_picker,
        create=create_window,
        child=child,
        window=window,
        main=main,
        foreground=foreground,
        keys=keys,
        placement=placement,
        open=open_picker,
        post=post,
    )


def test_windows_picker_measures_before_showing_and_reuses_the_window(
    windows_picker: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    test = windows_picker
    monkeypatch.setattr(wintray, "_system_background_color", lambda: "#080d12")
    test.open(show=False)
    assert test.picker.is_open
    test.window.show.assert_not_called()
    create = test.create.call_args.kwargs
    assert create["url"].endswith("/usage-picker.html")
    assert create["background_color"] == "#2c2c2c"
    assert create["hidden"] and create["frameless"] and create["on_top"]
    assert not create["easy_drag"]
    assert test.child.ShowInTaskbar is True
    test.picker._user32.SetWindowLongW.assert_called_once_with(22, -20, 0x00000080)
    test.controller.window.load_url.assert_not_called()
    test.window.events.loaded.fire()
    test.window.show.assert_not_called()
    test.post("content_height", height="invalid")
    test.window.show.assert_not_called()
    test.post("content_height", height=480)
    assert test.placement == [(420, 200, 172, 480)]
    test.window.show.assert_called_once_with()

    test.main.Left = 100
    test.main.LocationChanged.fire(test.main, None)
    assert test.placement[-1] == (472, 200, 172, 480)

    test.post("picker_close")
    assert not test.picker.is_open
    test.open()
    test.create.assert_called_once()
    assert test.window.show.call_count == 2

    test.main.FormClosing.fire(test.main, None)
    test.child.Close.assert_called_once_with()
    assert not test.picker.is_open


@pytest.mark.parametrize(
    ("foreground", "pressed_key", "restore"),
    [(11, None, True), (11, 2, False), (77, None, False)],
    ids=("main-takes-focus", "click-main", "other-app"),
)
def test_windows_picker_deactivate(
    windows_picker: SimpleNamespace, foreground: int, pressed_key: int | None, restore: bool
) -> None:
    test = windows_picker
    test.open()
    test.foreground.return_value = foreground
    test.keys.side_effect = lambda key: -32768 if key == pressed_key else 0

    test.child.Deactivate.fire(test.child, None)

    if restore:
        test.child.Activate.assert_called_once_with()
        test.child.Hide.assert_not_called()
        assert test.picker.is_open
    else:
        test.child.Activate.assert_not_called()
        test.child.Hide.assert_called_once_with()
        assert test.child.browser.webview.ExecuteScriptAsync.call_args.args == (
            "window.usagePickerClose?.()",
        )
        test.post("picker_close")
        assert not test.picker.is_open


def test_tray_opens_the_picker_after_showing_a_hidden_panel(
    windows_picker: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    test = windows_picker
    controller = test.controller
    controller.visible = False
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "inject_state", lambda **_kwargs: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)
    test.foreground.return_value = 99  # Native tray menu owner.
    test.controller.window.show.side_effect = lambda: setattr(test.foreground, "return_value", 11)

    controller.open_panel_picker(None, None)
    assert controller.visible
    controller.window.show.assert_called_once_with()
    test.window.events.loaded.fire()
    test.post("content_height", height=480)
    test.window.show.assert_called_once_with()


def test_windows_picker_switches_to_the_latest_request(
    windows_picker: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    from panels import picker_state

    test = windows_picker
    controller = test.controller
    timers: list[Callable[[], None]] = []
    monkeypatch.setattr(
        threading,
        "Timer",
        lambda _delay, run: SimpleNamespace(start=lambda: timers.append(run)),
    )
    test.open()
    start_session = test.picker._session

    def load(url: str) -> None:
        if url.endswith("/usage-matrix.html"):
            test.post("picker_apply", panel_id="phoenix", request=2)
            test.post("picker_apply", panel_id="christmas_eve", request=3)

    controller.window.load_url.side_effect = load
    test.post("quit")
    test.post("picker_apply", panel_id="unknown", request=1)
    test.post("picker_apply", panel_id="matrix", request=1, session=start_session - 1)
    assert not timers
    test.post("picker_apply", panel_id="matrix", request=1)
    assert len(timers) == 1
    timers.pop()()
    assert [call.args[0].split("/")[-1] for call in controller.window.load_url.call_args_list] == [
        "usage-matrix.html",
        "usage-christmas_eve.html",
    ]
    assert controller.active_panel_id == "christmas_eve"
    assert prefs._load_preferences()["usage.activePanelId"] == "christmas_eve"
    assert set(prefs._load_preferences()[picker_state.SEEN_KEY]) == {
        "classic",
        "matrix",
        "christmas_eve",
    }
    assert test.picker.is_open
    test.post("picker_apply", panel_id="christmas_eve", request=4)
    timers.pop()()
    assert controller.window.load_url.call_count == 2

    monkeypatch.setattr(wintray, "detect_lang", lambda: "ja")
    monkeypatch.setattr(controller, "refresh", lambda: None)
    controller.handle_panel_message({"action": "set_language", "language": "ja"})
    script = test.child.browser.webview.ExecuteScriptAsync.call_args.args[0]
    data = json.loads(script.removeprefix("window.usagePickerInit?.(").removesuffix(")"))
    assert data["language"] == "ja"
    assert (data["current"], data["request"]) == ("christmas_eve", 4)
    test.post("picker_close")
    assert not test.picker.is_open


def test_hiding_main_panel_closes_windows_picker(windows_picker: SimpleNamespace) -> None:
    test = windows_picker
    test.open()
    test.controller.show_panel()
    assert not test.controller.visible
    assert not test.picker.is_open
    test.child.Hide.assert_called_once_with()
    test.controller.window.hide.assert_called_once_with()


def test_windows_picker_creation_failure_leaves_main_panel_usable(
    windows_picker: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    test = windows_picker
    monkeypatch.setenv("USAGE_DEBUG", "1")
    test.create.side_effect = OSError("WebView2 initialization failed")
    with caplog.at_level("DEBUG", logger=win_picker.__name__):
        test.open(show=False)
    assert "Unable to open Windows picker" in caplog.text
    assert not test.picker.is_open
    assert test.controller.visible
    test.controller.window.load_url.assert_not_called()
    test.controller.switch_panel("matrix")
    test.controller.window.load_url.assert_called_once()


def test_refresh_worker_keeps_agy_group_selected_during_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    quota = AgyQuotaResult(
        [
            AgyQuotaGroup("GEMINI MODELS", [], None, AgyQuotaWindow(25, None, None)),
            AgyQuotaGroup("CLAUDE AND GPT MODELS", [], None, AgyQuotaWindow(85, None, None)),
        ],
        "2026-12-22T00:00:00+00:00",
    )
    monkeypatch.setattr(menubar_agy, "_last_quota", quota)
    monkeypatch.setattr(menubar_agy, "load_quota", lambda: pytest.fail("unexpected quota probe"))
    monkeypatch.setattr(controller, "_ensure_windows_watcher", lambda: None)
    monkeypatch.setattr(controller, "_update_tray", lambda: None)
    monkeypatch.setattr(controller, "inject_state", lambda **_: None)
    seen: list[str] = []
    monkeypatch.setattr(
        controller, "_process_quota_notifications", lambda panel: seen.append(panel.agy_group_name)
    )

    def build_state(**_: object) -> menubar_state.PopoverState:
        result = _state()
        result.agy_quota = quota
        result.agy_group_name = "GEMINI MODELS"
        controller.handle_panel_message('{"action":"set_agy_quota_group","group":"claude_gpt"}')
        return result

    monkeypatch.setattr(controller, "_build_state", build_state)
    controller._refresh_worker()

    assert seen == ["CLAUDE AND GPT MODELS"]
    assert controller.latest_state.agy_session.percent == 15
    assert not controller._refresh_queued


@pytest.mark.parametrize("panel_id", ["basketball", "world_cup"])
def test_team_menu_toggles_the_followed_team(
    monkeypatch: pytest.MonkeyPatch, panel_id: str
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "zh-TW"
    controller.active_panel_id = panel_id
    controller.visible = True
    controller.window = SimpleNamespace()
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())
    basketball = panel_id == "basketball"
    requests: Any = controller._basketball_requests if basketball else controller._football_requests
    refreshed: list[bool] = []
    monkeypatch.setattr(requests, "refresh", lambda *_, **__: refreshed.append(True))

    def group() -> dict[str, Any] | None:
        key = "basketball_favorites_menu" if basketball else "football_favorites_menu"
        return next(
            (item for item in controller._panel_menu_data() if item.get("i18nKey") == key), None
        )

    if not basketball:
        # The table has not arrived yet.
        assert group() is None
        monkeypatch.setattr(
            requests.feed, "ranked_teams", lambda _: ["liverpool", "arsenal", "new-club"]
        )
    entry = group()
    assert entry is not None and entry["label"] == ("籃球愛隊" if basketball else "足球愛隊")
    rows = entry["children"]
    if basketball:
        assert len(rows) == 30
        team = next(row for row in rows if row["team"] == "los-angeles-lakers")
        assert team["label"] == "LAL  湖人"
    else:
        assert [row["label"] for row in rows] == ["利物浦", "兵工廠", "New Club"]
        team = rows[1]
    assert not any(row.get("checked") for row in rows) and team["keepOpen"] is True
    message = json.dumps({"action": team["action"], "team": team["team"]})
    for expected in ([team["team"]], []):
        controller.handle_panel_message(message)
        entry = group()
        assert entry is not None
        assert [row["team"] for row in entry["children"] if row.get("checked")] == expected
    assert refreshed == [True, True]


def test_windows_bridge_opens_fixed_sponsor_url_from_classic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from usage_common.site_links import SPONSOR_URL

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.active_panel_id = "classic"
    opened: list[str] = []
    monkeypatch.setattr("wintray.app.webbrowser.open", opened.append)

    controller.handle_panel_message('{"action":"open_sponsor","url":"https://example.invalid"}')

    assert opened == [SPONSOR_URL]


def test_basketball_menu_and_scores_cancel_on_hide_and_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from usage_common import basketball_scores

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "ja"
    controller.active_panel_id = "classic"
    controller.visible = True
    scripts: list[str] = []
    urls: list[str] = []
    webview = SimpleNamespace(ExecuteScriptAsync=scripts.append)
    controller.window = SimpleNamespace(
        native=SimpleNamespace(browser=SimpleNamespace(webview=webview)),
        load_url=urls.append,
        hide=lambda: None,
    )
    monkeypatch.setattr(win_login_item, "is_enabled", lambda: False)
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())
    monkeypatch.setattr(controller, "_save_window_position", lambda: None)
    monkeypatch.setattr(controller, "_sync_webview2_visibility", lambda: None)
    monkeypatch.setattr(wintray, "_panel_url", lambda filename: f"file:///usage-{filename}")
    assert not any(
        item.get("i18nKey") == "basketball_favorites_menu" for item in controller._panel_menu_data()
    )

    controller.switch_panel("basketball")
    assert urls[-1] == "file:///usage-basketball.html"
    entry = next(
        item
        for item in controller._panel_menu_data()
        if item.get("i18nKey") == "basketball_favorites_menu"
    )
    choices = cast(list[dict[str, Any]], entry["children"])
    assert len(choices) == 30
    assert all(row["action"] == "set_score_favorite" and "team" in row for row in choices)
    tray = wintray_menu.entries_for_surface(
        wintray_menu.windows_menu_model("basketball"), wintray_menu.TRAY
    )
    assert not any(
        getattr(entry, "i18n_key", None) == "basketball_favorites_menu" for entry in tray
    )

    opened: list[str] = []
    monkeypatch.setattr("wintray.app.webbrowser.open", opened.append)
    controller.handle_panel_message('{"action":"open_sportscore"}')
    assert opened == ["https://sportscore.com/"]

    replies: list[Callable[[str], None]] = []
    cancelled: list[bool] = []

    def request(
        _dispatch: Callable[[Callable[[], None]], None],
        current: Callable[[], bool],
        reply: Callable[[str], None],
        *,
        language: str,
        game: str | None = None,
    ) -> None:
        assert current() and language == "ja"
        assert game is None
        replies.append(reply)

    monkeypatch.setattr(controller._basketball_requests, "request", request)
    monkeypatch.setattr(controller._basketball_requests, "cancel", lambda: cancelled.append(True))
    controller.handle_panel_message('{"action":"set_score_league","league":"unknown"}')
    assert not replies
    controller.handle_panel_message(
        '{"action":"set_score_league","league":"chinese-basketball-association"}'
    )
    assert basketball_scores.basketball_league() == basketball_scores.LEAGUES[1]
    assert 'initialBasketballLeague = "chinese-basketball-association"' in wintray.panel_html(
        "basketball.html"
    )
    replies[0]("current scores")
    controller.show_panel()
    assert cancelled == [True]
    controller.visible = True
    replies[0]("before hide")
    controller.handle_panel_message('{"action":"basketball_scores"}')
    controller.switch_panel("classic")
    assert cancelled == [True, True]
    replies[1]("before switch")
    controller.handle_panel_message('{"action":"set_score_league","league":"off"}')
    assert basketball_scores.basketball_league() == basketball_scores.LEAGUES[1]
    assert scripts == ["current scores"]


def test_windows_score_actions_validate_game_and_reply_after_saving_favorite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from usage_common import basketball_scores, football_scores

    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.language = "ko"
    controller.visible = True
    scripts: list[str] = []
    webview = SimpleNamespace(ExecuteScriptAsync=scripts.append)
    controller.window = SimpleNamespace(
        native=SimpleNamespace(browser=SimpleNamespace(webview=webview))
    )
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda callback: callback())

    def refresh(dispatch: Any, current: Any, reply: Any, *, language: str) -> None:
        assert current()
        basketball = controller.active_panel_id == "basketball"
        favorites = (
            basketball_scores.basketball_favorites
            if basketball
            else football_scores.football_favorites
        )
        callback = "usageBasketballScores" if basketball else "usageFootballScores"
        reply(f"window.{callback}?.(" + json.dumps({"favorites": favorites()}) + ")")

    monkeypatch.setattr(controller._basketball_requests, "refresh", refresh)
    monkeypatch.setattr(controller._football_requests, "refresh", refresh)
    for panel, callback in (
        ("basketball", "usageBasketballScores"),
        ("world_cup", "usageFootballScores"),
    ):
        controller.active_panel_id = panel
        controller.handle_panel_message('{"action":"set_score_favorite","team":7,"on":true}')
        controller.handle_panel_message('{"action":"set_score_favorite","team":"team","on":"true"}')
        assert not scripts
        controller.handle_panel_message(
            json.dumps({"action": "set_score_favorite", "team": "team", "on": True})
        )
        assert len(scripts) == 1
        assert json.loads(scripts.pop().removeprefix(f"window.{callback}?.(")[:-1])[
            "favorites"
        ] == ["team"]
    assert basketball_scores.basketball_favorites() == ["team"]
    assert football_scores.football_favorites() == ["team"]
    controller.handle_panel_message('{"action":"set_score_favorite","team":"team","on":false}')
    assert (
        json.loads(scripts.pop().removeprefix("window.usageFootballScores?.(")[:-1])["favorites"]
        == []
    )
    assert basketball_scores.basketball_favorites() == ["team"]

    games: list[tuple[str, str | None]] = []
    monkeypatch.setattr(
        controller._basketball_requests,
        "request",
        lambda dispatch, current, reply, *, language, game: games.append((language, game)),
    )
    controller.active_panel_id = "basketball"
    controller.handle_panel_message('{"action":"basketball_scores","game":{}}')
    controller.handle_panel_message('{"action":"basketball_scores","game":null}')
    controller.handle_panel_message('{"action":"basketball_scores","game":"/g/|time"}')
    controller.handle_panel_message('{"action":"basketball_scores"}')
    assert games == [("ko", "/g/|time"), ("ko", None)]


def test_hide_section_preserves_other_providers_and_refreshes_tray(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.latest_state.hide_agy = True
    controller.latest_state.hide_grok = True
    controller.latest_state.hide_muse = True
    preferences = {"hide_agy_section": True}
    calls: list[str] = []
    monkeypatch.setattr(wintray, "_load_preferences", lambda: preferences)
    monkeypatch.setattr(wintray, "_save_preferences", lambda _: None)
    monkeypatch.setattr(controller, "refresh", lambda: calls.append("refresh"))
    monkeypatch.setattr(controller, "_update_tray", lambda: calls.append("tray"))
    monkeypatch.setattr(controller, "inject_state", lambda: None)

    controller.toggle_hide_section("hide_claude_section")
    assert controller.latest_state.hide_claude is True
    assert controller.latest_state.hide_agy is True
    assert controller.latest_state.hide_grok is True
    assert controller.latest_state.hide_muse is True
    assert calls == ["tray"]

    controller.toggle_hide_section("hide_agy_section")
    assert preferences["hide_agy_section"] is False
    assert controller.latest_state.hide_agy is True
    assert calls == ["tray", "tray", "refresh"]


def test_hidden_poll_refreshes_after_sleep_and_clock_rollback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller.visible = controller.quota_label_enabled = False
    now = 1000.0
    ticks = iter([22600.0, 100.0, 160.0, 400.0])
    refreshes: list[float] = []

    def wait(_interval: float) -> bool:
        nonlocal now
        tick = next(ticks, None)
        if tick is None:
            return True
        now = tick
        return False

    monkeypatch.setattr(controller.stopping, "wait", wait)
    monkeypatch.setattr("wintray.app.time.time", lambda: now)
    monkeypatch.setattr(controller, "refresh", lambda: refreshes.append(now))
    monkeypatch.setattr(controller, "_clear_stale_update_cache", lambda: None)
    monkeypatch.setattr(controller._auto_check_schedule, "try_begin", lambda _: False)

    controller._poll_loop()

    assert refreshes == [22600.0, 100.0, 400.0]


@pytest.mark.parametrize("locked", [True, False])
def test_foreground_is_unlocked_only_after_the_hidden_panel_was_shown(
    monkeypatch: pytest.MonkeyPatch, locked: bool
) -> None:
    calls: list[int] = []
    queued: list[Callable[[], object]] = []
    handlers: list[Callable[[], None]] = []

    def lock(code: int) -> bool:
        calls.append(code)
        return locked

    class Event:
        def __iadd__(self, handler: Callable[[], None]) -> Event:
            handlers.append(handler)
            return self

    monkeypatch.setattr(wintray, "_user32", SimpleNamespace(LockSetForegroundWindow=lock))
    monkeypatch.setitem(sys.modules, "System", SimpleNamespace(Action=lambda action: action))
    window = SimpleNamespace(
        events=SimpleNamespace(before_show=Event()),
        native=SimpleNamespace(BeginInvoke=queued.append),
    )

    wintray._keep_foreground_while_creating(window)
    assert calls == [1]
    if not locked:
        assert handlers == []
        return
    handlers[0]()
    assert calls == [1]
    queued[0]()
    assert calls == [1, 2]


@pytest.mark.parametrize(
    ("at_open", "at_close", "usable", "expected"),
    [
        (7, 1, True, [7]),
        (7, 8, True, []),  # The user moved on to another app.
        (7, 1, False, []),  # The previous window is closed, hidden or minimized.
        (1, 1, True, []),  # Opened from usage's own menu.
    ],
)
def test_closing_the_panel_returns_focus_to_the_previous_app(
    monkeypatch: pytest.MonkeyPatch,
    at_open: int,
    at_close: int,
    usable: bool,
    expected: list[int],
) -> None:
    usage_window = 1
    front = [at_open]
    focused: list[int] = []
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(wintray, "_foreground_window", lambda: (front[0], front[0] == usage_window))
    monkeypatch.setattr(
        wintray,
        "_user32",
        SimpleNamespace(
            IsWindowVisible=lambda _hwnd: usable,
            IsIconic=lambda _hwnd: False,
            SetForegroundWindow=focused.append,
        ),
    )
    monkeypatch.setattr(controller, "_place_window", lambda: None)
    monkeypatch.setattr(controller, "_save_window_position", lambda: None)
    monkeypatch.setattr(controller, "_update_taskbar_progress", lambda _percent: None)
    monkeypatch.setattr(controller, "inject_state", lambda *, force=False: None)
    monkeypatch.setattr(controller, "refresh", lambda **_: None)
    hidden_after: list[list[int]] = []
    controller.window = _window(show=lambda: None, hide=lambda: hidden_after.append(focused[:]))

    controller.show_panel()
    front[0] = at_close
    controller.show_panel()

    assert focused == expected
    assert hidden_after == [expected]
