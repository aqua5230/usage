# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
import logging
import threading
from typing import Any

from panels.catalog import PANEL_SPECS
from usage_common import prefs
from usage_common.i18n import _t

PANEL_BY_ID = {spec.id: spec for spec in PANEL_SPECS}
SEEN_KEY = "usage.panelsSeen"
logger = logging.getLogger(__name__)


def _preferences_for_update() -> dict[str, Any] | None:
    # prefs._load_preferences() returns {} for an unreadable file too; never overwrite one.
    try:
        data = json.loads(prefs.PREFERENCES_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


class PickerState:
    def __init__(self, current: str) -> None:
        self._lock = threading.Lock()
        data = prefs._load_preferences()
        seen = data.get(SEEN_KEY)
        self._seen = (
            {key for key in seen if isinstance(key, str) and key in PANEL_BY_ID}
            if isinstance(seen, list)
            else set()
        )
        self.mark_seen(current)

    def mark_seen(self, panel_id: str) -> bool:
        with self._lock:
            if panel_id not in PANEL_BY_ID or panel_id in self._seen:
                return False
            seen = self._seen | {panel_id}
            self._seen = seen
            with prefs.PREFERENCES_LOCK:
                data = _preferences_for_update()
                if data is None:
                    logger.warning("Cannot read preferences; panel seen marks stay in memory")
                    return True
                data[SEEN_KEY] = sorted(seen)
                try:
                    prefs._save_preferences(data)
                except OSError:
                    logger.warning("Cannot save panel seen marks", exc_info=True)
            return True

    def is_new(self, panel_id: str) -> bool:
        return PANEL_BY_ID[panel_id].recent and panel_id not in self._seen

    def menu_title(self, language: str) -> str:
        title = _t(language, "switch_panel")
        count = sum(self.is_new(panel_id) for panel_id in PANEL_BY_ID)
        if count:
            title += "  " + _t(language, "menu_panels_new_count", count=count)
        return title
