# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Preferences specific to the Windows tray."""

from __future__ import annotations

from typing import Literal

from usage_common.prefs import _load_preferences, _save_preferences

type TrayProvider = Literal["claude", "codex"]
# What the tray icon and taskbar label count: quota left (the default) or used.
type TrayValueMode = Literal["left", "used"]


def load_tray_provider() -> TrayProvider:
    return "codex" if _load_preferences().get("tray_provider") == "codex" else "claude"


def save_tray_provider(provider: object) -> bool:
    if not isinstance(provider, str) or provider not in ("claude", "codex"):
        return False
    preferences = _load_preferences()
    preferences["tray_provider"] = provider
    _save_preferences(preferences)
    return True


def load_tray_value_mode() -> TrayValueMode:
    return "used" if _load_preferences().get("tray_value_mode") == "used" else "left"


def save_tray_value_mode(mode: object) -> bool:
    if not isinstance(mode, str) or mode not in ("left", "used"):
        return False
    preferences = _load_preferences()
    preferences["tray_value_mode"] = mode
    _save_preferences(preferences)
    return True


def load_horizontal_layout() -> bool:
    return _load_preferences().get("usage.horizontalLayout") is True


def save_horizontal_layout(enabled: bool) -> None:
    preferences = _load_preferences()
    preferences["usage.horizontalLayout"] = bool(enabled)
    _save_preferences(preferences)


def load_detached_cards() -> bool:
    return _load_preferences().get("usage.detachedCards") is True


def save_detached_cards(enabled: bool) -> None:
    preferences = _load_preferences()
    preferences["usage.detachedCards"] = bool(enabled)
    _save_preferences(preferences)


def _is_coord(value: object) -> bool:
    return not isinstance(value, bool) and isinstance(value, int | float)


def load_card_positions() -> dict[str, dict[str, int]]:
    raw = _load_preferences().get("usage.cardPositions")
    if not isinstance(raw, dict):
        return {}
    result: dict[str, dict[str, int]] = {}
    for card_id, pos in raw.items():
        if (
            isinstance(card_id, str)
            and card_id
            and isinstance(pos, dict)
            and _is_coord(pos.get("x"))
            and _is_coord(pos.get("y"))
        ):
            result[card_id] = {"x": int(pos["x"]), "y": int(pos["y"])}
    return result


def save_card_position(card_id: str, x: int, y: int) -> None:
    if not isinstance(card_id, str) or not card_id:
        return
    preferences = _load_preferences()
    positions = preferences.get("usage.cardPositions")
    if not isinstance(positions, dict):
        positions = {}
    positions[card_id] = {"x": int(x), "y": int(y)}
    preferences["usage.cardPositions"] = positions
    _save_preferences(preferences)


def clear_card_positions() -> None:
    preferences = _load_preferences()
    preferences.pop("usage.cardPositions", None)
    _save_preferences(preferences)
