# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

from collections.abc import Callable

from panels.catalog import PanelSpec
from panels.picker_state import PANEL_BY_ID, PickerState
from usage_common.i18n import _t

PICKER_WIDTH = 172
PICKER_GAP = 8


def _panel_name_data(state: PickerState, spec: PanelSpec, language: str) -> dict[str, object]:
    return {
        "id": spec.id,
        "name": _t(language, spec.i18n_key),
        "isNew": state.is_new(spec.id),
    }


def picker_data(state: PickerState, current: str, language: str) -> dict[str, object]:
    return {
        "language": language,
        "current": current,
        "panels": [_panel_name_data(state, spec, language) for spec in PANEL_BY_ID.values()],
    }


def picker_frame(
    panel: tuple[float, float, float, float],
    visible: tuple[float, float, float, float],
    content_height: float,
) -> tuple[float, float, float, float]:
    panel_x, panel_y, panel_width, panel_height = panel
    screen_x, screen_y, screen_width, screen_height = visible
    width = min(PICKER_WIDTH, screen_width)
    height = min(content_height, max(1.0, screen_height - 24))
    x = panel_x - PICKER_GAP - width
    right = panel_x + panel_width + PICKER_GAP
    screen_right = screen_x + screen_width
    if not screen_x <= x <= screen_right - width:
        x = right if screen_x <= right <= screen_right - width else screen_x
    top = min(panel_y + panel_height, screen_y + screen_height)
    return x, max(screen_y, top - height), width, height


def handle_picker_message(
    message: dict[str, object],
    *,
    apply: Callable[[str], object],
    close: Callable[[], object],
) -> None:
    action = message.get("action")
    if action == "picker_close":
        close()
    elif action == "picker_apply":
        panel_id = message.get("panel_id")
        if isinstance(panel_id, str) and panel_id in PANEL_BY_ID:
            apply(panel_id)
