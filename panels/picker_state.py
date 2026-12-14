# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import threading

from panels.catalog import PANEL_SPECS
from usage_common import prefs
from usage_common.i18n import _t

PANEL_BY_ID = {spec.id: spec for spec in PANEL_SPECS}
SEEN_KEY = "usage.panelsSeen"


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
            data = prefs._load_preferences()
            seen = self._seen | {panel_id}
            data[SEEN_KEY] = sorted(seen)
            prefs._save_preferences(data)
            self._seen = seen
            return True

    def is_new(self, panel_id: str) -> bool:
        return PANEL_BY_ID[panel_id].recent and panel_id not in self._seen

    def menu_title(self, language: str) -> str:
        title = _t(language, "switch_panel")
        count = sum(self.is_new(panel_id) for panel_id in PANEL_BY_ID)
        if count:
            title += "  " + _t(language, "menu_panels_new_count", count=count)
        return title
