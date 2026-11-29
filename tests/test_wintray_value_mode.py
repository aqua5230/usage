# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import json
from pathlib import Path

import pytest

from usage_common import prefs
from wintray import app as wintray
from wintray import menu as wintray_menu
from wintray.prefs import load_tray_value_mode, save_tray_value_mode


@pytest.fixture(autouse=True)
def _isolated_prefs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")


@pytest.mark.parametrize(
    ("used", "left_text", "used_text"),
    [
        (None, "--", "--"),
        (0.0, "100", "0"),
        (60.0, "40", "60"),
        (95.0, "5", "95"),
        (150.0, "0", "100"),
    ],
)
def test_used_mode_flips_the_number_but_keeps_the_color(
    used: float | None, left_text: str, used_text: str
) -> None:
    left = wintray.tray_icon_style(used, "left")
    shown_used = wintray.tray_icon_style(used, "used")
    assert left[0] == left_text
    assert shown_used[0] == used_text
    assert shown_used[1] == left[1]


def test_default_mode_is_left() -> None:
    assert load_tray_value_mode() == "left"
    assert wintray.tray_icon_style(30.0) == wintray.tray_icon_style(30.0, "left")


def test_mode_round_trips_and_rejects_junk() -> None:
    assert save_tray_value_mode("used") is True
    assert load_tray_value_mode() == "used"
    assert save_tray_value_mode("sideways") is False
    assert save_tray_value_mode(None) is False
    assert load_tray_value_mode() == "used"
    assert save_tray_value_mode("left") is True
    assert load_tray_value_mode() == "left"


def test_menu_offers_both_modes_on_both_surfaces() -> None:
    group = next(
        entry
        for entry in wintray_menu.windows_menu_model(())
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_value_menu"
    )
    values = [
        child.argument_value
        for child in group.children
        if isinstance(child, wintray_menu.MenuCommand)
    ]
    assert values == ["left", "used"]
    for surface in (wintray_menu.PANEL, wintray_menu.TRAY):
        assert group in wintray_menu.entries_for_surface((group,), surface)


def test_panel_message_switches_mode_and_redraws() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller._last_tray_percent = 42.0
    controller.handle_panel_message(json.dumps({"action": "set_tray_value_mode", "mode": "used"}))
    assert controller.tray_value_mode == "used"
    assert load_tray_value_mode() == "used"
    controller.handle_panel_message(json.dumps({"action": "set_tray_value_mode", "mode": "bad"}))
    assert controller.tray_value_mode == "used"
