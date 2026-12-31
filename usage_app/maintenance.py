# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Run periodic history work in a short-lived process.

Python keeps the memory this work needs, so doing it inside the app left the app
hundreds of MB larger until it was restarted.
"""

from __future__ import annotations

import subprocess
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

from usage_app.self_command import self_command_argv
from usage_common.subprocess_utils import hidden_console_kwargs

_TIMEOUT_SECONDS = 1800
_writers = 0
_paused_for_update = False
_write_lock = threading.Lock()


@contextmanager
def background_write() -> Iterator[bool]:
    global _writers
    with _write_lock:
        allowed = not _paused_for_update
        if allowed:
            _writers += 1
    try:
        yield allowed
    finally:
        if allowed:
            with _write_lock:
                _writers -= 1


def pause_for_update() -> bool:
    """Prevent new maintenance writes once existing workers have finished."""
    global _paused_for_update
    with _write_lock:
        if _writers or _paused_for_update:
            return False
        _paused_for_update = True
        return True


def resume_after_update() -> None:
    global _paused_for_update
    with _write_lock:
        _paused_for_update = False


def run_in_child(task: str) -> None:
    with background_write() as allowed:
        if not allowed:
            return
        completed = subprocess.run(
            self_command_argv("maintenance", [task]),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_TIMEOUT_SECONDS,
            **(hidden_console_kwargs() if getattr(sys, "frozen", False) else {}),
        )
        if completed.returncode:
            lines = completed.stderr.strip().splitlines()
            raise RuntimeError(lines[-1] if lines else f"{task} exited with {completed.returncode}")


def run_task(task: str) -> None:
    from analyzer import diagnosis_snapshot, history_persist
    from loaders import agy_loader, codex_loader, history_loader

    if task == "diagnosis":
        diagnosis_snapshot.refresh_snapshot()
    elif task == "history":
        history_persist.refresh_history()
    else:
        raise ValueError(f"unknown maintenance task: {task}")
    # The loaders save at most every few minutes, so without this the next run would
    # parse again what this process just parsed.
    for loader in (history_loader, codex_loader, agy_loader):
        loader.flush_caches_on_terminate()


def main(argv: list[str]) -> int:
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                cast(Any, stream).reconfigure(encoding="utf-8")
    try:
        run_task(*argv)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0
