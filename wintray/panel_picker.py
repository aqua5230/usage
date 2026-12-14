# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import ctypes
import importlib
import json
import logging
import os
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import TYPE_CHECKING, Any

from panels.dynamic_height import clamp_content_height
from panels.picker import PICKER_WIDTH, handle_picker_message, picker_data, picker_frame

if TYPE_CHECKING:
    from wintray.app import _WindowsTrayController

PICKER_FILENAME = "picker.html"
_INITIAL_HEIGHT = 360
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000
_WS_EX_NOACTIVATE = 0x08000000
_VK_LBUTTON, _VK_RBUTTON = 0x01, 0x02
_DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND = 33, 2
logger = logging.getLogger(__name__)


def _debug(message: str, *args: object, exc_info: bool = False) -> None:
    if os.environ.get("USAGE_DEBUG") == "1":
        logger.debug(message, *args, exc_info=exc_info)


def _handle(form: Any) -> int:
    return int(form.Handle.ToInt64())


def frame_for_windows(
    panel: tuple[int, int, int, int],
    work_area: tuple[int, int, int, int],
    content_height: float,
    scale: float,
) -> tuple[int, int, int, int]:
    """Convert a physical WinForms frame to shared picker coordinates and back."""
    x, y, width, height = (value / scale for value in panel)
    left, top, right, bottom = work_area
    frame = picker_frame(
        (x, -y - height, width, height),
        (left, -bottom, right - left, bottom - top),
        content_height,
    )
    px, py, pw, ph = frame
    return (round(px * scale), round((-py - ph) * scale), round(pw * scale), round(ph * scale))


def _round_corners(hwnd: int) -> None:
    try:
        # Use the same typed Win32 wrapper that pywebview uses for its own attributes.
        winforms = importlib.import_module("webview.platforms.winforms")
        winforms.DwmSetWindowAttribute(hwnd, _DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND)
    except Exception:
        _debug("Unable to set Windows picker corners", exc_info=True)


class _PickerApi:
    def __init__(self, picker: PanelPicker) -> None:
        self._picker = picker

    def postMessage(self, raw: object) -> None:  # noqa: N802 - JavaScript contract
        self._picker.receive(raw)


class PanelPicker:
    def __init__(
        self,
        app: _WindowsTrayController,
        panel_url: Callable[[str], str],
        background_color: Callable[[], str],
        user32: Any,
    ) -> None:
        self._app = app
        self._panel_url = panel_url
        self._background_color = background_color
        self._user32 = user32
        self._window: Any = None
        self._ready = False
        self._shown = False
        self._dismiss_pending = False
        self._height: float | None = None
        self._session: int | None = None
        self._next_session = 0
        self._completed_request = 0
        self._timeout: threading.Timer | None = None

    @property
    def is_open(self) -> bool:
        return self._session is not None

    def open(self) -> None:
        """Run on the main form's GUI thread, outside the panel action lock."""
        if not self._app.visible or self._app.stopping.is_set():
            return
        if self.is_open:
            if not self._dismiss_pending:
                return
            self.close(restore_panel=False)
        try:
            if self._window is None:
                self._create()
            self._next_session += 1
            self._height = None
            self._completed_request = 0
            self._session = self._next_session
            self._start_timeout(self._next_session)
            self.update()
            _debug("Windows picker opened session %s; waiting for height", self._session)
        except Exception:
            _debug("Unable to open Windows picker", exc_info=True)
            self.close()

    def _create(self) -> None:
        webview = importlib.import_module("webview")
        api = _PickerApi(self)
        try:
            window = webview.create_window(
                "usage",
                url=self._panel_url(PICKER_FILENAME),
                js_api=api,
                width=PICKER_WIDTH,
                height=_INITIAL_HEIGHT,
                min_size=(1, 1),
                resizable=False,
                frameless=True,
                easy_drag=False,
                on_top=True,
                hidden=True,
                focus=False,
                background_color=self._background_color(),
            )
            if window is None or window.native is None:
                raise RuntimeError("pywebview did not create the picker form")
            child = window.native
            main = self._app.window.native
            hwnd = _handle(child)
            # The library briefly shows the hidden form at zero opacity when
            # creating it. Enable activation only after that step.
            # ShowInTaskbar recreates the HWND and aborts WebView2 initialization.
            style = self._user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
            style = (style & ~_WS_EX_NOACTIVATE & ~_WS_EX_APPWINDOW) | _WS_EX_TOOLWINDOW
            self._user32.SetWindowLongW(hwnd, _GWL_EXSTYLE, style)
            window.focus = True
            _round_corners(hwnd)
            main.LocationChanged += self._on_main_geometry_changed
            main.SizeChanged += self._on_main_geometry_changed
            if hasattr(main, "DpiChanged"):
                main.DpiChanged += self._on_main_geometry_changed
            main.FormClosing += self._on_main_closing
            child.Deactivate += self._on_deactivate
            child.FormClosing += self._on_child_closing
            child.FormClosed += self._on_child_closed
            self._window = window

            def loaded() -> None:
                self._app._dispatch_window_mutation(lambda: self._on_loaded(window))

            window.events.loaded += loaded
            if window.events.loaded.is_set():
                self._on_loaded(window)
            _debug("Created Windows picker form hwnd=%s", hwnd)
        except Exception:
            # create_window appends before attempting native construction.
            self._discard_failed_window(webview, api)
            raise

    def _discard_failed_window(self, webview: Any, api: _PickerApi) -> None:
        window = next((w for w in webview.windows if w._js_api is api), None)
        if window is None:
            return
        try:
            winforms = importlib.import_module("webview.platforms.winforms")
            if window.uid in winforms.BrowserView.instances:
                window.native.Close()
            elif window.native is not None:
                window.native.Dispose()
        except Exception:
            _debug("Unable to dispose failed Windows picker", exc_info=True)
        finally:
            if window in webview.windows:
                webview.windows.remove(window)

    def _on_loaded(self, window: Any) -> None:
        if window is self._window and not self._ready:
            self._ready = True
            self.update()

    def _start_timeout(self, session: int) -> None:
        self._cancel_timeout()

        def timed_out() -> None:
            def check() -> None:
                if self._session == session and (not self._shown or self._dismiss_pending):
                    _debug("Windows picker timed out in session %s", session)
                    self.close()

            self._app._dispatch_window_mutation(check)

        self._timeout = threading.Timer(5.0, timed_out)
        self._timeout.daemon = True
        self._timeout.start()

    def _cancel_timeout(self) -> None:
        if self._timeout is not None:
            self._timeout.cancel()
            self._timeout = None

    def _execute(self, script: str) -> None:
        # pywebview's synchronous evaluate_js waits for a continuation on
        # this GUI thread. Use the WinForms WebView2 control asynchronously.
        self._window.native.browser.webview.ExecuteScriptAsync(script)

    def update(self) -> None:
        if not self.is_open or not self._ready or self._dismiss_pending:
            return
        try:
            data = picker_data(
                self._app.picker_state,
                self._app.active_panel_id,
                self._app.language,
            )
            data.update(session=self._session, request=self._completed_request)
            self._execute(f"window.usagePickerInit?.({json.dumps(data, ensure_ascii=False)})")
        except Exception:
            _debug("Unable to update Windows picker", exc_info=True)
            self.close()

    def receive(self, raw: object) -> None:
        if not isinstance(raw, str) or len(raw) > 512:
            return
        try:
            message = json.loads(raw)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        session = message.get("session")
        if type(session) is not int or session != self._session:
            return
        action = message.get("action")
        if action == "content_height":
            try:
                height = clamp_content_height(message.get("height"))
            except OverflowError:
                return
            if height is not None:
                self._app._dispatch_window_mutation(lambda: self._apply_height(session, height))
            return

        def apply(panel_id: str) -> None:
            request = message.get("request")
            if type(request) is int and 0 < request < 2**53:
                self._schedule_switch(panel_id, session, request)

        def close() -> None:
            self._app._dispatch_window_mutation(
                lambda: self.close() if session == self._session else None
            )

        handle_picker_message(message, apply=apply, close=close)

    def _schedule_switch(self, panel_id: str, session: int, request: int) -> None:
        def switch() -> None:
            try:
                self._app.switch_panel(panel_id)
                _debug("Windows picker applied %s (request %s)", panel_id, request)
            except Exception:
                _debug("Unable to switch to Windows picker panel %s", panel_id, exc_info=True)
            finally:
                self._app._dispatch_window_mutation(lambda: self._complete_switch(session, request))

        self._app._schedule_panel_navigation(switch, keep_latest=True)

    def _complete_switch(self, session: int, request: int) -> None:
        if session == self._session:
            self._completed_request = request
        self.update()

    def _apply_height(self, session: int, height: float) -> None:
        if self._session != session or self._dismiss_pending:
            return
        self._height = height
        try:
            if not self._place():
                self.close()
                return
            if not self._shown:
                foreground = self._user32.GetForegroundWindow()
                if foreground not in (
                    _handle(self._app.window.native),
                    _handle(self._window.native),
                ):
                    _debug("Windows picker lost foreground before showing: hwnd=%s", foreground)
                    self.close()
                    return
                self._shown = True
                self._window.show()
                self._window.native.browser.webview.Focus()
                self._cancel_timeout()
                _debug("Windows picker shown at measured height %s", height)
        except Exception:
            _debug("Unable to show Windows picker", exc_info=True)
            self.close()

    def _place(self) -> bool:
        scale = self._app._content_scale() or 1.0
        work_area = self._app._native_work_area_for_point(None)
        if work_area is None or self._height is None:
            _debug("Windows picker has no monitor work area or measured height")
            return False
        main = self._app.window.native
        child = self._window.native
        frame = frame_for_windows(
            (main.Left, main.Top, main.Width, main.Height), work_area, self._height, scale
        )
        if (child.Left, child.Top, child.Width, child.Height) != frame:
            _debug("Placing Windows picker frame=%s scale=%s work_area=%s", frame, scale, work_area)
            # Changing monitors can synchronously apply a WM_DPICHANGED
            # suggested rectangle. Apply the measured frame again if it did.
            for _ in range(2):
                if not self._user32.SetWindowPos(
                    _handle(child), None, *frame, _SWP_NOZORDER | _SWP_NOACTIVATE
                ):
                    _debug("SetWindowPos failed for Windows picker")
                    return False
                if (child.Left, child.Top, child.Width, child.Height) == frame:
                    break
        return True

    def reposition(self) -> None:
        if not self._shown or self._dismiss_pending:
            return
        try:
            if not self._place():
                self.close()
        except Exception:
            _debug("Unable to reposition Windows picker", exc_info=True)
            self.close()

    def _on_main_geometry_changed(self, _sender: Any, _args: Any) -> None:
        self.reposition()

    def _on_deactivate(self, _sender: Any, _args: Any) -> None:
        if not self._shown or self._dismiss_pending:
            return
        session = self._session
        try:
            mouse_down = any(
                self._user32.GetAsyncKeyState(key) & 0x8000 for key in (_VK_LBUTTON, _VK_RBUTTON)
            )

            def check_foreground() -> None:
                if self._session == session and self._shown and not self._dismiss_pending:
                    self._after_deactivate(mouse_down)

            # WinForms can raise Deactivate before the new foreground window
            # has finished activating. Sample the buttons now, the HWND next.
            system = importlib.import_module("System")
            self._window.native.BeginInvoke(system.Action(check_foreground))
        except Exception:
            _debug("Unable to check Windows picker focus", exc_info=True)
            self.close()

    def _after_deactivate(self, mouse_down: bool) -> None:
        try:
            if (
                self._app.visible
                and not self._app.stopping.is_set()
                and self._user32.GetForegroundWindow() == _handle(self._app.window.native)
                and not mouse_down
            ):
                _debug("Restoring Windows picker focus after main panel activation")
                self._window.native.Activate()
                self._window.native.browser.webview.Focus()
                return
            _debug("Dismissing Windows picker after focus change; mouse_down=%s", mouse_down)
            self._dismiss_pending = True
            self._window.native.Hide()
            # As on Mac, let the page send any pending arrow selection before it closes.
            if self._session is not None:
                self._start_timeout(self._session)
                self._execute("window.usagePickerClose?.()")
        except Exception:
            _debug("Unable to dismiss Windows picker after focus change", exc_info=True)
            self.close()

    def close(self, *, restore_panel: bool = True) -> None:
        if not self.is_open:
            return
        self._cancel_timeout()
        was_shown = self._shown and not self._dismiss_pending
        self._shown = False
        self._dismiss_pending = False
        self._session = None
        try:
            child = self._window.native
            restore_focus = (
                was_shown
                and restore_panel
                and self._app.visible
                and not self._app.stopping.is_set()
                and self._user32.GetForegroundWindow() == _handle(child)
            )
            child.Hide()
            if restore_focus:
                self._app.window.native.Activate()
        except Exception:
            _debug("Unable to hide Windows picker", exc_info=True)
        _debug("Windows picker closed")

    def _on_main_closing(self, _sender: Any, _args: Any) -> None:
        if self._window is not None:
            child = self._window.native
            self.close(restore_panel=False)
            child.FormClosing -= self._on_child_closing
            child.Close()

    def _on_child_closing(self, _sender: Any, args: Any) -> None:
        if str(args.CloseReason) == "UserClosing":
            args.Cancel = True
            self.close()

    def _on_child_closed(self, _sender: Any, _args: Any) -> None:
        self.close(restore_panel=False)
        self._window = None
        self._ready = False
        main = self._app.window.native
        main.FormClosing -= self._on_main_closing
        main.LocationChanged -= self._on_main_geometry_changed
        main.SizeChanged -= self._on_main_geometry_changed
        if hasattr(main, "DpiChanged"):
            main.DpiChanged -= self._on_main_geometry_changed


def configure_user32(user32: Any) -> None:
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    user32.SetWindowLongW.restype = ctypes.c_long
