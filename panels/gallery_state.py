# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import threading
from time import monotonic

from panels.catalog import PANEL_SPECS
from usage_common import prefs
from usage_common.i18n import _t

PANEL_BY_ID = {spec.id: spec for spec in PANEL_SPECS}
SECONDS_KEY = "usage.panelUsageSeconds"
SEEN_KEY = "usage.panelsSeen"
SAVE_INTERVAL = 60.0


class GalleryState:
    def __init__(self, current: str) -> None:
        self._lock = threading.RLock()
        data = prefs._load_preferences()
        seconds = data.get(SECONDS_KEY)
        self._seconds: dict[str, float] = (
            {
                key: float(value)
                for key, value in seconds.items()
                if key in PANEL_BY_ID and type(value) in (int, float) and 0 < value <= 2**53 - 1
            }
            if isinstance(seconds, dict)
            else {}
        )
        seen = data.get(SEEN_KEY)
        self._seen = (
            {key for key in seen if isinstance(key, str) and key in PANEL_BY_ID}
            if isinstance(seen, list)
            else set()
        )
        self._visible_panel: str | None = None
        self._last_update = self._last_save = monotonic()
        self._dirty = False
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

    def more_title(self, language: str) -> str:
        title = _t(language, "menu_panels_more")
        count = sum(self.is_new(panel_id) for panel_id in PANEL_BY_ID)
        if count:
            title += "  " + _t(language, "menu_panels_new_count", count=count)
        return title

    def _update(self, now: float) -> None:
        panel_id = self._visible_panel
        elapsed = now - self._last_update
        self._last_update = now
        if panel_id is not None and elapsed > 0:
            self._seconds[panel_id] = self._seconds.get(panel_id, 0.0) + elapsed
            self._dirty = True

    def _save(self, now: float) -> None:
        if self._dirty:
            data = prefs._load_preferences()
            data[SECONDS_KEY] = self._seconds
            prefs._save_preferences(data)
            self._dirty = False
            self._last_save = now

    def show(self, panel_id: str | None, *, flush: bool = False) -> None:
        """Switch the clock to the visible panel. Pass None when hidden or in the gallery."""
        with self._lock:
            now = monotonic()
            self._update(now)
            self._visible_panel = panel_id
            if flush or now - self._last_save >= SAVE_INTERVAL:
                self._save(now)

    def tick(self) -> None:
        with self._lock:
            self.show(self._visible_panel)

    def usage(self, current: str) -> tuple[list[str], dict[str, float]]:
        with self._lock:
            self._update(monotonic())
            ranked = sorted(self._seconds, key=self._seconds.__getitem__, reverse=True)
            return ranked[:3] or [current], self._seconds.copy()
