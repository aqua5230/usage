# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Mynoush

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from usage_common import prefs as common_prefs
from wintray import app as wintray_app
from wintray import prefs as wintray_prefs


@pytest.fixture
def isolated_prefs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(common_prefs, "PREFERENCES_FILE", path)
    return path


def test_desktop_widget_mode_defaults_false_and_round_trips(isolated_prefs: Path) -> None:
    assert wintray_prefs.load_desktop_widget_mode() is False
    wintray_prefs.save_desktop_widget_mode(True)
    assert wintray_prefs.load_desktop_widget_mode() is True
    wintray_prefs.save_desktop_widget_mode(False)
    assert wintray_prefs.load_desktop_widget_mode() is False


def test_toggle_desktop_widget_mode_persists_dispatches_and_updates_menu(
    isolated_prefs: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller: Any = wintray_app._WindowsTrayController(mock=True, interval=60)
    controller.desktop_widget_mode = False
    controller.window = SimpleNamespace(native=object())
    controller.visible = False
    dispatched: list[tuple[bool, object]] = []
    activated: list[bool] = []
    menu_updates: list[bool] = []

    monkeypatch.setattr(
        wintray_app,
        "_apply_desktop_widget_style",
        lambda native, enabled: dispatched.append((enabled, native)),
    )
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda fn: fn())
    monkeypatch.setattr(controller, "_activate_panel", lambda: activated.append(True))
    controller.icon = SimpleNamespace(update_menu=lambda: menu_updates.append(True))

    controller.toggle_desktop_widget_mode()

    assert controller.desktop_widget_mode is True
    assert wintray_prefs.load_desktop_widget_mode() is True
    assert dispatched == [(True, controller.window.native)]
    assert activated == [True]
    assert menu_updates == [True]


def test_on_loaded_does_not_auto_show_when_widget_mode_disabled(
    isolated_prefs: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller: Any = wintray_app._WindowsTrayController(mock=True, interval=60)
    controller.desktop_widget_mode = False
    controller.visible = False
    activated: list[bool] = []
    monkeypatch.setattr(controller, "_dispatch_window_mutation", lambda _fn: None)
    monkeypatch.setattr(controller, "_activate_panel", lambda: activated.append(True))

    controller.on_loaded()

    assert activated == []
    assert controller._initial_desktop_show_done is False
