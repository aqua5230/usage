# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Per-file disk cache of the hours and conversation titles the HTML report reads."""

from __future__ import annotations

import logging
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from loaders.disk_cache_common import _encoded_payload, _load_payload, _write_if_changed

logger = logging.getLogger(__name__)

HABITS_CACHE_PATH = Path(os.path.expanduser("~/.usage/report_habits_cache.json"))
_HABITS_CACHE_SCHEMA = 2
# Every UTC offset in use is a multiple of 15 minutes, so a slot never spans two local hours.
SLOT_SECONDS = 900


@dataclass(slots=True)
class FileHabits:
    """One Claude log: messages per 15-minute slot, and each session's title and last message."""

    mtime: float
    size: int
    slots: dict[str, int] = field(default_factory=dict)
    titles: dict[str, str] = field(default_factory=dict)
    last_message_at: dict[str, str] = field(default_factory=dict)

    def add_message(self, timestamp: datetime, session_id: str) -> None:
        slot = str(int(timestamp.timestamp() // SLOT_SECONDS))
        self.slots[slot] = self.slots.get(slot, 0) + 1
        if session_id:
            last = self.last_message_at.get(session_id)
            if last is None or timestamp > datetime.fromisoformat(last):
                self.last_message_at[session_id] = timestamp.isoformat()


def load() -> dict[str, FileHabits]:
    payload = _load_payload(HABITS_CACHE_PATH, _HABITS_CACHE_SCHEMA)
    files = payload.get("files") if payload is not None else None
    if not isinstance(files, dict):
        return {}
    loaded: dict[str, FileHabits] = {}
    for path, data in files.items():
        habits = _from_json(data)
        if habits is not None:
            loaded[path] = habits
    return loaded


def save(files: dict[str, FileHabits]) -> None:
    payload = {
        "schema_version": _HABITS_CACHE_SCHEMA,
        "files": {path: asdict(habits) for path, habits in files.items()},
    }
    try:
        _write_if_changed(HABITS_CACHE_PATH, _encoded_payload(payload))
    except (OSError, UnicodeEncodeError) as exc:
        logger.warning("failed to write report habits cache: %s", exc)


def _from_json(data: Any) -> FileHabits | None:
    try:
        habits = FileHabits(**data)
        for slot, count in habits.slots.items():
            int(slot)
            if type(count) is not int:
                return None
        for last in habits.last_message_at.values():
            if datetime.fromisoformat(last).tzinfo is None:
                return None
        if not all(isinstance(title, str) for title in habits.titles.values()):
            return None
    except (AttributeError, TypeError, ValueError):
        return None
    return habits
