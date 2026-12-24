# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Mynoush

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from usage_common import prefs as common_prefs
from wintray import app as wintray_app
from wintray import detached_cards
from wintray import prefs as wintray_prefs


@pytest.fixture
def isolated_prefs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(common_prefs, "PREFERENCES_FILE", path)
    return path


def test_layout_and_detached_prefs_round_trip(isolated_prefs: Path) -> None:
    assert wintray_prefs.load_horizontal_layout() is False
    assert wintray_prefs.load_detached_cards() is False
    assert wintray_prefs.load_card_positions() == {}

    wintray_prefs.save_horizontal_layout(True)
    wintray_prefs.save_detached_cards(True)
    assert wintray_prefs.load_horizontal_layout() is True
    assert wintray_prefs.load_detached_cards() is True

    wintray_prefs.save_card_position("claude", 120, 45)
    wintray_prefs.save_card_position("agy", 520.9, 60.2)
    assert wintray_prefs.load_card_positions() == {
        "claude": {"x": 120, "y": 45},
        "agy": {"x": 520, "y": 60},
    }

    wintray_prefs.clear_card_positions()
    assert wintray_prefs.load_card_positions() == {}


def test_load_card_positions_rejects_booleans_and_malformed_entries(
    isolated_prefs: Path,
) -> None:
    isolated_prefs.write_text(
        json.dumps(
            {
                "usage.cardPositions": {
                    "bool_x": {"x": True, "y": 10},
                    "bool_y": {"x": 10, "y": False},
                    "str_coord": {"x": "10", "y": 20},
                    "not_dict": [1, 2],
                    "": {"x": 1, "y": 2},
                    "valid": {"x": 300, "y": 150},
                }
            }
        ),
        encoding="utf-8",
    )
    assert wintray_prefs.load_card_positions() == {"valid": {"x": 300, "y": 150}}


def test_visible_card_ids_respects_hide_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(detached_cards, "_hide_claude_enabled", lambda: False)
    monkeypatch.setattr(detached_cards, "_hide_codex_enabled", lambda: True)
    monkeypatch.setattr(detached_cards, "_hide_agy_enabled", lambda: False)
    monkeypatch.setattr(detached_cards, "_hide_grok_enabled", lambda: True)
    monkeypatch.setattr(detached_cards, "_hide_muse_enabled", lambda: True)

    class DummyController:
        stopping = threading.Event()

    manager = detached_cards.DetachedCardsManager(
        DummyController(),  # type: ignore[arg-type]
        lambda name: f"file:///{name}",
        lambda: "#000000",
        None,
    )
    assert manager.visible_card_ids() == ["claude", "agy", "projects", "footer"]


def test_detached_card_api_isolates_height_messages() -> None:
    height_calls: list[tuple[str, object]] = []
    forwarded: list[object] = []

    class DummyController:
        stopping = threading.Event()

        def handle_panel_message(self, message: object) -> list[dict[str, object]] | None:
            forwarded.append(message)
            return [{"action": "ok"}]

    class DummyManager:
        _controller = DummyController()

        def set_card_height(self, card_id: str, height: object) -> None:
            height_calls.append((card_id, height))

    api = detached_cards._DetachedCardApi(DummyManager(), "projects")  # type: ignore[arg-type]

    assert api.postMessage(json.dumps({"action": "content_height", "height": 500})) is None
    assert forwarded == []
    assert height_calls == []

    assert api.postMessage(json.dumps({"action": "detached_card_height", "height": 312})) is None
    assert height_calls == [("projects", 312)]
    assert forwarded == []

    result = api.postMessage(json.dumps({"action": "refresh"}))
    assert result == [{"action": "ok"}]
    assert len(forwarded) == 1


def test_card_url_uses_hash_fragment() -> None:
    url = detached_cards.DetachedCardsManager._card_url(
        "file:///C:/Users/test/.usage/usage-panels/usage-classic.html#old",
        "claude",
    )
    assert url == "file:///C:/Users/test/.usage/usage-panels/usage-classic.html#card=claude"


def test_effective_panel_width_vertical_horizontal_and_clamped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    controller: Any = wintray_app._WindowsTrayController(mock=True, interval=60)
    monkeypatch.setattr(
        controller.detached_manager,
        "visible_card_ids",
        lambda: ["claude", "agy", "projects", "footer"],
    )

    controller.horizontal_layout = False
    assert controller._effective_panel_width((0, 0, 1920, 1080)) == wintray_app.PANEL_WIDTH

    controller.horizontal_layout = True
    # 275 + 275 + 360 + 280 + 14*3 + 32 = 1264
    assert controller._effective_panel_width((0, 0, 1920, 1080)) == 1264
    # Clamped to work area width - 32
    assert controller._effective_panel_width((0, 0, 1000, 720)) == 968
