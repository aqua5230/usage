# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
import time
from contextlib import suppress
from pathlib import Path
from typing import Any

PREFERENCES_FILE = Path(os.path.expanduser("~/.claude/usage-preferences.json"))
PREFERENCES_LOCK = threading.RLock()
logger = logging.getLogger(__name__)


class _UnreadPreferences(dict[str, Any]):
    """Stands in for a file that exists but could not be read; never saved over it."""


def _load_preferences(path: Path | None = None) -> dict[str, Any]:
    preferences_file = PREFERENCES_FILE if path is None else path
    retries = 10 if sys.platform == "win32" else 0
    for attempt in range(retries + 1):
        try:
            data = json.loads(preferences_file.read_text(encoding="utf-8"))
        except PermissionError:
            if attempt < retries:
                time.sleep(0.01)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return {}
        else:
            return data if isinstance(data, dict) else {}
    return _UnreadPreferences()


def _replace(source: str, target: Path) -> None:
    # Windows refuses to replace a file another thread has open, e.g. while it loads preferences.
    for _ in range(9 if sys.platform == "win32" else 0):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(source, target)


def _save_preferences(data: dict[str, Any], path: Path | None = None) -> None:
    if isinstance(data, _UnreadPreferences):
        logger.warning("Preferences could not be read; this change was not saved")
        return
    preferences_file = PREFERENCES_FILE if path is None else path
    preferences_file.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=preferences_file.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(payload)
        _replace(tmp_path, preferences_file)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with suppress(OSError):
                os.unlink(tmp_path)
