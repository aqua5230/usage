# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from panels.catalog import PANEL_SPECS
from panels.picker import handle_picker_message, picker_data, picker_frame
from panels.picker_state import SEEN_KEY, PickerState
from usage_common import prefs
from usage_common.i18n import _t


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "picker-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", path)
    return path


def test_picker_catalog_order_localization_and_new_flags(storage: Path) -> None:
    prefs._save_preferences(
        {SEEN_KEY: ["phoenix", "sun_moon_lake", "sky_lanterns", "unknown", 7], "keep": True}
    )
    state = PickerState("classic")
    data = picker_data(state, "classic", "ja")
    assert data.keys() == {"current", "language", "panels"}
    assert data["current"] == "classic"
    panels = cast(list[dict[str, object]], data["panels"])
    assert [panel["id"] for panel in panels] == [spec.id for spec in PANEL_SPECS]
    assert all(panel.keys() == {"id", "name", "isNew"} for panel in panels)
    assert panels[0]["name"] == _t("ja", PANEL_SPECS[0].i18n_key)
    assert [panel["id"] for panel in panels if panel["isNew"]] == [
        "christmas_eve",
        "shoji",
        "frosted_glass",
    ]
    assert state.menu_title("en") == "Switch Panel…  3 new"
    assert state.mark_seen("christmas_eve")
    assert not state.mark_seen("christmas_eve")
    assert state.mark_seen("shoji")
    assert state.mark_seen("frosted_glass")
    assert state.menu_title("en") == "Switch Panel…"
    assert prefs._load_preferences() == {
        SEEN_KEY: [
            "christmas_eve",
            "classic",
            "frosted_glass",
            "phoenix",
            "shoji",
            "sky_lanterns",
            "sun_moon_lake",
        ],
        "keep": True,
    }
    assert not PickerState("classic").is_new("christmas_eve")


def test_picker_state_never_replaces_unreadable_preferences(storage: Path) -> None:
    storage.write_text('{"language": "ja",', encoding="utf-8")
    state = PickerState("christmas_eve")
    assert storage.read_text(encoding="utf-8") == '{"language": "ja",'
    assert not state.is_new("christmas_eve")


def test_picker_state_survives_an_unwritable_preferences_file(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_data: object, _path: object = None) -> None:
        raise PermissionError("read-only")

    monkeypatch.setattr(prefs, "_save_preferences", refuse)
    state = PickerState("classic")
    assert state.mark_seen("christmas_eve")
    assert not state.is_new("christmas_eve")


def test_picker_message_validates_action_and_panel_id() -> None:
    applied: list[str] = []
    closed: list[bool] = []

    def post(action: str, panel_id: object = None) -> None:
        handle_picker_message(
            {"action": action, "panel_id": panel_id},
            apply=applied.append,
            close=lambda: closed.append(True),
        )

    for panel_id in ("unknown", "", None, ["matrix"]):
        post("picker_apply", panel_id)
    post("unknown", "matrix")
    assert not applied
    assert not closed
    post("picker_apply", "matrix")
    post("picker_close")
    assert applied == ["matrix"]
    assert closed == [True]


@pytest.mark.parametrize(
    ("panel", "visible", "height", "expected"),
    [
        ((350, 180, 300, 500), (0, 0, 1100, 900), 400, (170, 280, 172, 400)),
        ((100, 180, 300, 500), (0, 0, 1100, 900), 400, (408, 280, 172, 400)),
        ((170, 180, 370, 500), (0, 0, 700, 900), 400, (0, 280, 172, 400)),
        ((350, 80, 300, 300), (0, 40, 1100, 800), 450, (170, 40, 172, 450)),
        ((-1130, 370, 280, 500), (-1300, 240, 1300, 700), 900, (-842, 240, 172, 676)),
        ((350, 790, 300, 300), (0, 40, 1100, 800), 450, (170, 390, 172, 450)),
        ((0, 100, 160, 400), (0, 0, 160, 700), 400, (0, 100, 160, 400)),
    ],
    ids=("left", "right", "neither", "bottom", "second-screen-and-cap", "top", "narrow-screen"),
)
def test_picker_frame(
    panel: tuple[float, float, float, float],
    visible: tuple[float, float, float, float],
    height: float,
    expected: tuple[float, float, float, float],
) -> None:
    assert picker_frame(panel, visible, height) == expected
