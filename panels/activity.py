# SPDX-License-Identifier: AGPL-3.0-only
"""Poll local AI activity while a panel is visible and publish on its UI thread."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable

from usage_common.ai_activity import read_activity

_INTERVAL_SECONDS = 1.5


class PanelActivity:
    def __init__(
        self, dispatch: Callable[[Callable[[], None]], None], push: Callable[[str], None]
    ) -> None:
        self._dispatch = dispatch
        self._push = push
        self._current = dict.fromkeys(("claude", "codex", "agy"), False)
        self._lock = threading.Lock()
        self._active: threading.Event | None = None
        self._timer: threading.Timer | None = None

    def start(self) -> None:
        with self._lock:
            if self._active is None:
                self._active = threading.Event()
                self._schedule(self._active, delay=0)

    def stop(self) -> None:
        with self._lock:
            if self._active is not None:
                self._active.set()
                self._active = None
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None

    def replay(self) -> None:
        self._push(
            f"window.usageSetActivity && window.usageSetActivity({json.dumps(self._current)})"
        )

    def _schedule(self, active: threading.Event, *, delay: float) -> None:
        self._timer = threading.Timer(delay, self._poll, args=(active, self._current))
        self._timer.daemon = True
        self._timer.start()

    def _poll(self, active: threading.Event, previous: dict[str, bool]) -> None:
        if active.is_set():
            return
        activity = read_activity(previous)

        def publish() -> None:
            with self._lock:
                if active.is_set():
                    return
                changed = activity != self._current
                self._current = activity
                self._schedule(active, delay=_INTERVAL_SECONDS)
                if changed:
                    self.replay()

        self._dispatch(publish)
