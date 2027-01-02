# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Connect update handoff and startup confirmation to the Windows tray."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import webbrowser
from collections.abc import Callable
from ctypes import wintypes
from pathlib import Path
from typing import Any

from updates import desktop
from updates.checker import ReleaseInfo
from usage_common.i18n import _t

logger = logging.getLogger(__name__)

_MB_YESNO = 0x4
_IDYES = 6


def _later(delay: float, callback: Callable[[], None]) -> None:
    timer = threading.Timer(delay, callback)
    timer.daemon = True
    timer.start()


def _has_windows(overlay: int | None) -> bool:
    if sys.platform != "win32":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    visible = False

    def inspect(hwnd: int, _: int) -> bool:
        nonlocal visible
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == os.getpid() and hwnd != overlay and user32.IsWindowVisible(hwnd):
            visible = True
            return False
        return True

    completed = user32.EnumWindows(callback_type(inspect), 0)
    return visible or not completed


def _is_fullscreen() -> bool:
    if sys.platform != "win32":
        return False
    state = ctypes.c_int()
    result = ctypes.WinDLL("shell32").SHQueryUserNotificationState(ctypes.byref(state))
    # QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE
    return result != 0 or state.value in (2, 3, 4)


def _busy(controller: Any) -> bool:
    return (
        controller.stopping.is_set()
        or not controller._native_ready
        or controller.visible
        or controller.panel_picker.is_open
        or controller._refresh_thread is not None
        # Reopening after an update takes focus, which would interrupt a game or video.
        or _is_fullscreen()
        or _has_windows(controller.quota_label.hwnd if controller.quota_label is not None else None)
    )


def prepare(
    controller: Any, target: Path, current: str, release: ReleaseInfo, *, manual: bool
) -> bool:
    def schedule(delay: float, callback: Callable[[], None]) -> None:
        if delay:
            _later(delay, lambda: controller._dispatch_window_mutation(callback))
        else:
            controller._dispatch_window_mutation(callback)

    return desktop.prepare(
        target,
        current,
        release,
        manual=manual,
        schedule=schedule,
        busy=lambda: _busy(controller),
        quit_app=lambda: threading.Thread(target=controller.quit, daemon=True).start(),
        show_failure=lambda: _show_failure(controller, release.html_url, manual=True),
    )


def show_update_notification(
    controller: Any,
    release: ReleaseInfo,
    target: Path | None,
    current: str,
    *,
    manual: bool = False,
) -> None:
    language = controller.language
    title = _t(language, "update_alert_title", version=release.version)
    buttons = (
        ((_t(language, "update_btn_once"), "once"), (_t(language, "update_btn_auto"), "auto"))
        if target is not None
        else ((_t(language, "update_btn_download"), "download"),)
    )

    def activate(action: str | None) -> None:
        if action in (None, "", "download"):
            webbrowser.open(release.html_url)
        elif target is not None and action in ("once", "auto"):
            if action == "auto":
                try:
                    desktop.enable_auto_update()
                except OSError:
                    logger.warning("Could not enable automatic updates", exc_info=True)
                    _show_failure(controller, release.html_url, manual=True)
                    return
            threading.Thread(
                target=prepare,
                args=(controller, target, current, release),
                kwargs={"manual": True},
                daemon=True,
            ).start()

    def show_fallback() -> None:
        question = "update_ask_install" if target is not None else "update_ask_download"
        if controller._message_box(f"{title}\n{_t(language, question)}", style=_MB_YESNO) == _IDYES:
            activate("once" if target is not None else "download")

    _show_toast(
        controller,
        title,
        _t(language, "update_toast_body"),
        buttons,
        lambda event: activate(getattr(event, "arguments", None)),
        on_failed=_once(show_fallback) if manual else None,
    )


def _show_failure(controller: Any, url: str, *, manual: bool = False) -> None:
    def activated(_: Any) -> None:
        webbrowser.open(url)

    def show_fallback() -> None:
        text = f"{_t(controller.language, 'update_failed')}\n"
        text += _t(controller.language, "update_ask_download")
        if controller._message_box(text, style=_MB_YESNO) == _IDYES:
            webbrowser.open(url)

    fallback = _once(show_fallback) if manual else None

    _show_toast(
        controller,
        _t(controller.language, "update_failed"),
        "",
        ((_t(controller.language, "update_btn_download"), "download"),),
        activated,
        on_failed=fallback,
    )


def _once(action: Callable[[], None]) -> Callable[[], None]:
    """A toast can report its failure twice, so open the replacement dialog only once."""
    lock = threading.Lock()
    started = False

    def run() -> None:
        nonlocal started
        with lock:
            if started:
                return
            started = True
        threading.Thread(target=action, daemon=True).start()

    return run


def _show_toast(
    controller: Any,
    title: str,
    body: str,
    buttons: tuple[tuple[str, str], ...],
    activated: Callable[[Any], None],
    *,
    on_failed: Callable[[], None] | None = None,
) -> None:
    def failed(_error: Any = None) -> None:
        logger.warning("Windows update notification could not be sent")
        if on_failed is not None:
            on_failed()

    if not controller._show_interactive_toast(
        title,
        body,
        buttons=buttons,
        on_activated=activated,
        on_failed=failed,
    ):
        failed()


def startup(
    controller: Any, version: str, snapshot: dict[str, Any]
) -> Callable[[Any], None] | None:
    from wintray.whats_new import start as manual_notice

    state = desktop.start(version, lambda: manual_notice(version, snapshot, controller.language))
    controller._update_startup = state
    if state.job is None and state.failure_url is None:
        return None

    def setup(ready_icon: Any) -> None:
        ready_icon.visible = True
        if state.job is not None:
            desktop.interface_ready(
                state.job,
                _later,
                lambda: (
                    ready_icon.visible
                    and controller._native_ready
                    and not controller.stopping.is_set()
                ),
            )
        if state.failure_url is not None:
            _show_failure(controller, state.failure_url)

    return setup


panel_opened = desktop.panel_opened
