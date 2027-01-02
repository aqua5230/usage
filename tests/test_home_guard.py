# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import contextlib
import os
import sqlite3
import sys
import threading
from collections.abc import Callable
from pathlib import Path

import pytest

from tests.home_guard import HomeGuard


@pytest.fixture(scope="module")
def guarded_home(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, HomeGuard]:
    home = tmp_path_factory.mktemp("home")
    guard = HomeGuard(home)
    sys.addaudithook(guard.audit)  # Cannot be removed, but only watches this fake home.
    return home, guard


@pytest.mark.parametrize(
    "touch",
    [
        lambda home: (home / ".claude.json").read_text(encoding="utf-8"),
        lambda home: (home / ".usage").mkdir(parents=True),
        lambda home: (home / ".codex" / "gone").unlink(),
        lambda home: list(os.scandir(home / ".claude" / "projects")),
        lambda home: os.replace(home / "missing", home / ".gemini" / "settings.json"),
        lambda home: sqlite3.connect(
            f"{(home / '.codex' / 'state.sqlite').as_uri()}?mode=ro", uri=True
        ),
    ],
)
def test_guard_sees_missing_files_and_swallowed_errors(
    guarded_home: tuple[Path, HomeGuard], touch: Callable[[Path], object]
) -> None:
    home, guard = guarded_home
    guard.take()
    with contextlib.suppress(OSError, sqlite3.Error):
        touch(home)
    assert len(guard.take()) == 1


def test_guard_sees_background_threads(guarded_home: tuple[Path, HomeGuard]) -> None:
    home, guard = guarded_home
    guard.take()

    def work() -> None:
        with contextlib.suppress(OSError):
            (home / ".claude" / "x").read_text(encoding="utf-8")

    thread = threading.Thread(target=work, name="late-worker")
    thread.start()
    thread.join()
    (seen,) = guard.take()
    assert "late-worker" in seen


def test_guard_allows_lookalikes_inside_home(guarded_home: tuple[Path, HomeGuard]) -> None:
    home, guard = guarded_home
    guard.take()
    for name in ("repo/.claude", "tmp/.usage", ".claude-plugin"):
        (home / name).mkdir(parents=True)
        (home / name / "x").write_text("", encoding="utf-8")
    assert guard.take() == []
