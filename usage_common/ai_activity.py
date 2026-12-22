# SPDX-License-Identifier: AGPL-3.0-only
"""Read local AI session activity without changing the session data."""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import closing, suppress
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from loaders import agy_loader, codex_loader

CLAUDE_SESSIONS_DIR = Path.home() / ".claude" / "sessions"
_RECENT_SECONDS = 30 * 60
_CODEX_TAIL_BYTES = 256 * 1024
# Observed 2026-12-21: a running step has status 8 and a finished one 3. A finished
# tool step (type 132) or user turn (type 14) is followed ~2 s later by the model's
# next step, so only a finished model reply (type 15) means agy is done. The
# 10-minute mtime limit expires a crashed or interrupted conversation.
_AGY_FINISHED = 3
_AGY_MODEL_REPLY = 15
_AGY_RECENT_SECONDS = 10 * 60


def _session_files(directory: Path, suffix: str) -> Iterator[Path]:
    try:
        paths = list(directory.iterdir())
    except FileNotFoundError:
        return
    yield from (path for path in paths if path.suffix == suffix)


def _json_object(data: str | bytes) -> dict[str, Any]:
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def _claude_pid_is_alive(session: dict[str, Any], now: float) -> bool:
    pid = session.get("pid")
    if type(pid) is not int or pid <= 0:
        raise ValueError("Invalid Claude session PID")
    if sys.platform == "win32":
        updated = session.get("statusUpdatedAt")
        if not isinstance(updated, int | float) or isinstance(updated, bool):
            raise ValueError("Invalid Claude session timestamp")
        return 0 <= now - updated / 1000 <= _RECENT_SECONDS
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _claude_busy(now: float) -> bool:
    # A file that stays unreadable must not freeze the answer, so it is skipped;
    # it only falls back to the previous answer when no other session is busy.
    failed: Exception | None = None
    for path in _session_files(CLAUDE_SESSIONS_DIR, ".json"):
        try:
            session = _json_object(path.read_text(encoding="utf-8"))
            if session.get("status") == "busy" and _claude_pid_is_alive(session, now):
                return True
        except (OSError, ValueError, OverflowError, RecursionError) as exc:
            failed = exc
    if failed is not None:
        raise failed
    return False


def _codex_session_busy(path: Path) -> bool:
    with path.open("rb") as handle:
        start = max(0, handle.seek(0, os.SEEK_END) - _CODEX_TAIL_BYTES)
        if start:
            handle.seek(start - 1)
            starts_mid_line = handle.read(1) != b"\n"
        else:
            handle.seek(0)
            starts_mid_line = False
        tail = handle.read(_CODEX_TAIL_BYTES)
    if starts_mid_line:
        _, _, tail = tail.partition(b"\n")
    # task_complete is always the last line of a finished task, so a long file whose
    # tail holds no task event at all is still in the middle of one.
    busy = start > 0
    for line in tail.splitlines():
        if not line.strip():
            continue
        event = _json_object(line)
        if event.get("type") != "event_msg":
            continue
        payload = event.get("payload")
        kind = payload.get("type") if isinstance(payload, dict) else None
        if not isinstance(kind, str):
            continue
        if kind == "task_started":
            busy = True
        elif kind == "task_complete" or "abort" in kind:
            busy = False
    return busy


# path -> (mtime_ns, size, busy): an unchanged rollout is not re-read every poll.
_codex_seen: dict[Path, tuple[int, int, bool]] = {}


def _codex_busy(now: float) -> bool:
    failed: Exception | None = None
    seen: dict[Path, tuple[int, int, bool]] = {}
    today = date.fromtimestamp(now)
    for day in (today, today - timedelta(days=1)):
        directory = codex_loader.SESSIONS_DIR / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}"
        for path in _session_files(directory, ".jsonl"):
            try:
                stat = path.stat()
                if stat.st_mtime < now - _RECENT_SECONDS:
                    continue
                cached = _codex_seen.get(path)
                if cached is not None and cached[:2] == (stat.st_mtime_ns, stat.st_size):
                    seen[path] = cached
                else:
                    seen[path] = (stat.st_mtime_ns, stat.st_size, _codex_session_busy(path))
            except (OSError, ValueError, OverflowError, RecursionError) as exc:
                failed = exc
    _codex_seen.clear()
    _codex_seen.update(seen)
    if not seen and failed is not None:
        raise failed
    return any(result[2] for result in seen.values())


def _agy_busy(now: float) -> bool:
    busy = False
    for directory in agy_loader.session_dirs():
        for path in _session_files(directory, ".db"):
            modified = path.stat().st_mtime
            with suppress(FileNotFoundError):
                # Merely opening a conversation (as usage's own loaders do) recreates an
                # empty WAL and bumps its mtime; only a WAL holding writes means activity.
                wal = path.with_suffix(".db-wal").stat()
                if wal.st_size > 0:
                    modified = max(modified, wal.st_mtime)
            if modified < now - _AGY_RECENT_SECONDS:
                continue
            with closing(
                sqlite3.connect(agy_loader._readonly_sqlite_uri(path), uri=True, timeout=0)
            ) as connection:
                row = connection.execute(
                    "SELECT step_type, status FROM steps ORDER BY idx DESC LIMIT 1"
                ).fetchone()
            busy |= row is not None and tuple(row) != (_AGY_MODEL_REPLY, _AGY_FINISHED)
    return busy


_CHECKS: dict[str, Callable[[float], bool]] = {
    "claude": _claude_busy,
    "codex": _codex_busy,
    "agy": _agy_busy,
}


def read_activity(previous: dict[str, bool]) -> dict[str, bool]:
    now = time.time()
    activity = {}
    for provider, check in _CHECKS.items():
        try:
            activity[provider] = check(now)
        except (OSError, ValueError, OverflowError, RecursionError, sqlite3.Error):
            activity[provider] = previous.get(provider, False)
    return activity
