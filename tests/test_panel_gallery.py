# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import base64
from pathlib import Path
from typing import cast

import pytest

from panels import gallery_state
from panels.catalog import PANEL_SPECS, PanelSpec
from panels.gallery import (
    CATEGORIES,
    build_preview_html,
    gallery_data,
    handle_gallery_message,
    picker_data,
    picker_frame,
)
from panels.gallery_state import SECONDS_KEY, SEEN_KEY, GalleryState
from usage_common import prefs

THUMBS = Path(__file__).resolve().parents[1] / "assets" / "panels" / "thumbs"


@pytest.mark.parametrize("panel", PANEL_SPECS, ids=lambda panel: panel.id)
def test_every_panel_has_a_category_and_two_thumbnails(panel: PanelSpec) -> None:
    assert panel.category in CATEGORIES
    assert (THUMBS / f"{panel.id}.webp").is_file()
    assert (THUMBS / f"{panel.id}.en.webp").is_file()


@pytest.fixture
def storage(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    path = tmp_path / "gallery-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", path)
    return path


def test_usage_only_counts_visible_time_and_throttles_writes(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 1000.0
    monkeypatch.setattr(gallery_state, "monotonic", lambda: now)
    prefs._save_preferences({SEEN_KEY: ["classic"], "keep": True})
    state = GalleryState("classic")
    assert state.usage("classic") == (["classic"], {})

    state.show("classic")
    now += 59
    state.tick()
    assert SECONDS_KEY not in prefs._load_preferences()

    now += 1
    state.tick()
    assert prefs._load_preferences()[SECONDS_KEY] == {"classic": 60}
    state.show("matrix")
    now += 2
    state.show(None)
    assert prefs._load_preferences()[SECONDS_KEY] == {"classic": 60}

    now += 300
    state.show("matrix")
    now += 3
    state.show(None, flush=True)
    assert prefs._load_preferences() == {
        SEEN_KEY: ["classic"],
        "keep": True,
        SECONDS_KEY: {"classic": 60, "matrix": 5},
    }
    assert state.usage("matrix") == (["classic", "matrix"], {"classic": 60, "matrix": 5})


def test_gallery_order_localization_and_new_flags(storage: Path) -> None:
    prefs._save_preferences(
        {
            SECONDS_KEY: {
                "classic": 3,
                "matrix": 9.5,
                "felt": 7,
                "maple": 5,
                "unknown": 99,
                "win95": 0,
            },
            SEEN_KEY: ["phoenix", "unknown", 7],
        }
    )
    state = GalleryState("classic")
    data = gallery_data(state, "classic", "zh-CN")
    assert data["often"] == ["matrix", "felt", "maple"]
    categories = cast(list[dict[str, object]], data["categories"])
    assert [category["id"] for category in categories] == list(CATEGORIES)
    assert categories[0]["name"] == "经典"
    panels = cast(list[dict[str, object]], data["panels"])
    assert [panel["id"] for panel in panels] == [spec.id for spec in PANEL_SPECS]
    assert [panel["id"] for panel in panels if panel["isNew"]] == ["christmas_eve"]
    assert panels[1]["usedSeconds"] == 9
    assert panels[1]["englishName"] == "Matrix"
    assert panels[2]["usedSeconds"] == 0
    assert panels[2]["thumb"] == (
        "data:image/webp;base64," + base64.b64encode((THUMBS / "win95.webp").read_bytes()).decode()
    )
    japanese = cast(list[dict[str, object]], gallery_data(state, "classic", "ja")["panels"])
    assert japanese[2]["thumb"] == (
        "data:image/webp;base64,"
        + base64.b64encode((THUMBS / "win95.en.webp").read_bytes()).decode()
    )
    assert state.more_title("en") == "More Panels…  1 new"
    assert state.mark_seen("christmas_eve")
    assert not state.mark_seen("christmas_eve")
    assert state.more_title("en") == "More Panels…"
    assert set(prefs._load_preferences()[SEEN_KEY]) == {"classic", "phoenix", "christmas_eve"}


def test_gallery_boundaries(storage: Path) -> None:
    prefs._save_preferences({SECONDS_KEY: {"classic": 0, "matrix": -1}})
    state = GalleryState("phoenix")
    initial = gallery_data(state, "phoenix", "en")
    assert initial["often"] == ["phoenix"]
    assert not state.is_new("phoenix")
    assert all(
        panel["usedSeconds"] == 0 for panel in cast(list[dict[str, object]], initial["panels"])
    )
    before = storage.read_bytes()

    def unexpected(*_args: object) -> None:
        pytest.fail("invalid gallery action should have no effect")

    for panel_id in ("unknown", "", None, ["matrix"]):
        handle_gallery_message(
            {"action": "gallery_apply", "panel_id": panel_id},
            state,
            send=unexpected,
            update=unexpected,
            apply=unexpected,
            close=unexpected,
        )
    assert storage.read_bytes() == before


def test_preview_html_installs_shim_before_panel_code(storage: Path) -> None:
    prefs._save_preferences({"panel_flavor": "macchiato"})
    html = build_preview_html("catppuccin")
    assert "<head>\n<script>\nwindow.usagePreviewMode = true;" in html
    assert 'parent.postMessage({ usagePanelHeight: message.height }, "*")' in html
    assert html.index("window.usagePreviewMode") < html.index("usageApplyStateWithDynamicHeight")
    assert "macchiato" in html
    assert "{{PANEL_FLAVOR}}" not in html
    assert "html, body { overscroll-behavior: auto !important; }" in html


def test_picker_data_keeps_catalog_order_and_skips_thumbnail_loading(
    storage: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from panels import gallery
    from usage_common.i18n import _t

    def unexpected(*_args: object) -> str:
        pytest.fail("the picker should not load any thumbnails")

    monkeypatch.setattr(gallery, "_thumbnail", unexpected)
    state = GalleryState("classic")
    data = picker_data(state, "matrix", "ja", often=["classic"])
    assert data["current"] == "matrix"
    assert data["often"] == ["classic"]
    panels = cast(list[dict[str, object]], data["panels"])
    assert [panel["id"] for panel in panels] == [spec.id for spec in PANEL_SPECS]
    assert all(panel.keys() == {"id", "name", "isNew"} for panel in panels)
    assert panels[0]["name"] == _t("ja", PANEL_SPECS[0].i18n_key)
    assert any(panel["isNew"] for panel in panels)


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
