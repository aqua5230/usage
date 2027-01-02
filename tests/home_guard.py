# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Fail any test that touches the developer's real agent or usage files.

Audit events fire even when the file is missing or the caller swallows the error,
so this also works on a clean CI machine. ``os.stat`` raises no event: a test that
only checks whether a real file exists is not caught.
"""

from __future__ import annotations

import os
import sys
import threading
import traceback
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

_EVENTS = {
    "open": 1,
    "sqlite3.connect": 1,
    "os.listdir": 1,
    "os.mkdir": 1,
    "os.remove": 1,
    "os.rename": 2,
    "os.scandir": 1,
}
_PRIVATE = (
    ".claude",
    ".claude.json",
    ".codex",
    ".usage",
    ".usage-reports",
    ".gemini",
    ".grok",
    ".config/claude",
    ".config/Claude",
    ".local/share/muse",
    "Library/Logs/usage",
    "Library/Application Support/Claude",
    "Library/LaunchAgents/com.lollapalooza.usage.plist",
    "AppData/Roaming/Claude",
)


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


class HomeGuard:
    def __init__(self, home: Path) -> None:
        # Resolved now: tests change HOME later.
        bases = {home, home.resolve()}
        self._roots = {_key(str(base / name)) for base in bases for name in _PRIVATE}
        self._prefixes = tuple(root + os.sep for root in self._roots)
        self._seen: list[str] = []

    def audit(self, event: str, args: tuple[object, ...]) -> None:
        for value in args[: _EVENTS.get(event, 0)]:
            if not isinstance(value, (str, bytes, os.PathLike)):
                continue
            path = os.fsdecode(value)
            if path.startswith("file:"):
                path = url2pathname(urlsplit(path).path)
            key = _key(path)
            if key in self._roots or key.startswith(self._prefixes):
                stack = "".join(traceback.format_stack(sys._getframe(1), limit=8))
                name = threading.current_thread().name
                self._seen.append(f"{event} {path} (thread {name})\n{stack}")

    def take(self) -> list[str]:
        seen, self._seen = self._seen, []
        return seen
