"""Let scripts sent to the panel finish before its window closes."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any


class PageCalls:
    """Stand in for ``window.evaluate_js`` and count the calls still running.

    pywebview answers every panel message through ``evaluate_js`` on a daemon thread. A call
    that is inside .NET when the window closes returns after Python.NET has shut down, which
    crashes the process, so quitting drains these calls while the window can still answer.
    """

    def __init__(self, evaluate: Callable[..., Any]) -> None:
        self._evaluate = evaluate
        self._idle = threading.Condition()
        self._running = 0
        self._closed = False

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        with self._idle:
            if self._closed:
                return None
            self._running += 1
        try:
            return self._evaluate(*args, **kwargs)
        finally:
            with self._idle:
                self._running -= 1
                self._idle.notify_all()

    def close(self, timeout: float) -> bool:
        """Refuse new calls and wait for running ones; False if some are still running."""
        with self._idle:
            self._closed = True
            return self._idle.wait_for(lambda: not self._running, timeout)
