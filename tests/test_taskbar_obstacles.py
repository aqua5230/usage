# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ctypes as C
import importlib
import threading
from collections.abc import Callable, Iterator
from dataclasses import replace
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest

from wintray import taskbar_obstacles as obstacles
from wintray.taskbar_overlay import TaskbarLayout


@pytest.fixture(autouse=True)
def clear_wts_api_cache() -> Iterator[None]:
    obstacles._wts_api.cache_clear()
    yield
    obstacles._wts_api.cache_clear()


def test_session_flags_offset() -> None:
    assert (
        obstacles._WTSINFOEXW.Data.offset + obstacles._WTSINFOEX_LEVEL1_W.SessionFlags.offset == 16
    )
    assert C.sizeof(obstacles._WTSINFOEXW) == 232


@pytest.mark.parametrize("flags, locked", [(0, True), (1, False), (-1, False)])
def test_session_locked_reads_buffer(
    monkeypatch: pytest.MonkeyPatch, flags: int, locked: bool
) -> None:
    info = obstacles._WTSINFOEXW(Level=1)
    info.Data.WTSInfoExLevel1.SessionFlags = flags

    def query(server: object, session: int, kind: int, buffer: Any, size: Any) -> int:
        assert (server, session, kind) == (None, 0xFFFFFFFF, 25)
        C.cast(buffer, C.POINTER(C.c_void_p))[0] = C.addressof(info)
        C.cast(size, C.POINTER(C.c_uint32))[0] = C.sizeof(info)
        return 1

    wts = SimpleNamespace(WTSQuerySessionInformationW=Mock(side_effect=query), WTSFreeMemory=Mock())
    load = Mock(return_value=wts)
    monkeypatch.setattr(C, "WinDLL", load, raising=False)

    assert obstacles._session_locked() is locked
    load.assert_called_once_with("wtsapi32", use_last_error=True)
    assert wts.WTSQuerySessionInformationW.restype is C.c_int
    assert len(wts.WTSQuerySessionInformationW.argtypes) == 5
    wts.WTSFreeMemory.assert_called_once()
    assert wts.WTSFreeMemory.call_args.args[0].value == C.addressof(info)


def test_session_locked_api_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    wts = SimpleNamespace(WTSQuerySessionInformationW=Mock(return_value=0), WTSFreeMemory=Mock())
    monkeypatch.setattr(C, "WinDLL", Mock(return_value=wts), raising=False)
    assert obstacles._session_locked() is False
    wts.WTSFreeMemory.assert_not_called()


@pytest.mark.parametrize("error", [OSError("unavailable"), AttributeError("WinDLL")])
def test_session_locked_unavailable(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    monkeypatch.setattr(C, "WinDLL", Mock(side_effect=error), raising=False)
    assert obstacles._session_locked() is False


LAYOUT = TaskbarLayout(
    123,
    (0, 1040, 1920, 1080),
    (1600, 1040, 1920, 1080),
    (0, 0, 1920, 1040),
    (0, 0, 1920, 1080),
    1.5,
    True,
)


class _Taskbar:
    """Run the watch loop on this thread; each wait takes the next scripted step."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.left = 1.2
        self.scanned: list[int] = []
        self.waits: list[float | None] = []
        self.steps: list[Callable[[], None]] = []
        self.locked = False
        self.broken = False
        modules = {
            "clr": SimpleNamespace(AddReference=Mock()),
            "System.Runtime.InteropServices": SimpleNamespace(
                RuntimeEnvironment=SimpleNamespace(GetRuntimeDirectory=lambda: "/framework")
            ),
            "System.Windows.Automation": SimpleNamespace(
                AutomationElement=SimpleNamespace(
                    ControlTypeProperty="control", FromHandle=self._from_handle
                ),
                OrCondition=Mock(),
                PropertyCondition=Mock(),
                ControlType=SimpleNamespace(Button="button", ListItem="item"),
                TreeScope=SimpleNamespace(Descendants="descendants"),
            ),
            "System": SimpleNamespace(IntPtr=lambda hwnd: hwnd),
        }
        monkeypatch.setattr(importlib, "import_module", lambda name: modules[name])
        monkeypatch.setattr(obstacles, "_session_locked", lambda: self.locked)
        self.worker = obstacles.TaskbarObstacles.__new__(obstacles.TaskbarObstacles)
        self.worker.target = LAYOUT
        self.worker.snapshot = (0, 0.0, ())
        self.worker._stop = threading.Event()
        self.worker._wake = threading.Event()
        monkeypatch.setattr(self.worker._wake, "wait", self._wait)

    def _from_handle(self, hwnd: int) -> object:
        self.scanned.append(hwnd)
        if self.broken:
            raise OSError("Explorer is restarting")
        bounds = SimpleNamespace(Left=self.left, Top=2.3, Right=30.4, Bottom=40.5, IsEmpty=False)
        button = SimpleNamespace(
            Current=SimpleNamespace(BoundingRectangle=bounds, IsOffscreen=False)
        )
        return SimpleNamespace(FindAll=lambda _scope, _condition: [button])

    def _wait(self, timeout: float | None = None) -> bool:
        self.waits.append(timeout)
        if self.steps:
            self.steps.pop(0)()
        else:
            self.worker.close()
        woken = self.worker._wake.is_set()
        assert woken or timeout is not None, "would sleep forever"
        return woken

    def run(self, *steps: Callable[[], None]) -> None:
        self.steps = list(steps)
        self.worker._watch()


def _nothing() -> None:
    pass


def test_watch_preserves_snapshot_while_locked_then_refreshes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskbar = _Taskbar(monkeypatch)
    old = taskbar.worker.snapshot = (123, 1.5, ((5, 6, 7, 8),))
    taskbar.locked = True

    def unlock() -> None:
        assert taskbar.scanned == []
        assert taskbar.worker.snapshot == old
        taskbar.locked = False

    taskbar.run(_nothing, unlock)
    assert taskbar.waits == [2, 2, 2]
    assert taskbar.worker.snapshot == (123, 1.5, ((1, 2, 30, 40),))


def test_watch_slows_down_until_a_button_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    taskbar = _Taskbar(monkeypatch)

    def move() -> None:
        taskbar.left = 9

    taskbar.run(_nothing, _nothing, _nothing, move, _nothing)
    assert taskbar.waits == [2, 4, 8, 8, 2, 4]
    assert taskbar.worker.snapshot == (123, 1.5, ((9, 2, 30, 40),))


def test_watch_keeps_retrying_quickly_while_explorer_restarts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskbar = _Taskbar(monkeypatch)
    taskbar.broken = True
    taskbar.run(_nothing, _nothing)
    assert taskbar.waits == [2, 2, 2]
    assert taskbar.worker.snapshot == (0, 0.0, ())


@pytest.mark.parametrize(
    "changed",
    [replace(LAYOUT, hwnd=456), replace(LAYOUT, scale=2.0), replace(LAYOUT, tray=LAYOUT.rect)],
    ids=["explorer-restart", "dpi", "tray-resized"],
)
def test_watch_rescans_a_changed_taskbar_at_once(
    monkeypatch: pytest.MonkeyPatch, changed: TaskbarLayout
) -> None:
    taskbar = _Taskbar(monkeypatch)
    taskbar.run(_nothing, _nothing, lambda: taskbar.worker.watch(changed))
    assert taskbar.scanned == [123, 123, 123, changed.hwnd]
    assert taskbar.waits[2] == 8
    assert taskbar.waits[3] <= 4  # type: ignore[operator]
    assert taskbar.worker.snapshot[:2] == (changed.hwnd, changed.scale)


def test_watch_pauses_without_a_target_and_resumes_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    taskbar = _Taskbar(monkeypatch)
    taskbar.run(
        lambda: taskbar.worker.watch(None),
        lambda: taskbar.worker.watch(LAYOUT),
        lambda: taskbar.worker.watch(LAYOUT),  # the same taskbar must not wake it
    )
    assert taskbar.waits[1] is None
    assert taskbar.scanned == [123, 123, 123]


def test_close_ends_a_paused_watch(monkeypatch: pytest.MonkeyPatch) -> None:
    taskbar = _Taskbar(monkeypatch)
    taskbar.worker.target = None
    taskbar.run()
    assert taskbar.waits == [None]
    assert taskbar.scanned == []
