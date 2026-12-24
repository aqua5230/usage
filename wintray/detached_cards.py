# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 Mynoush

"""Manage independent floating desktop windows for each visible usage card."""

from __future__ import annotations

import contextlib
import ctypes
import importlib
import json
import logging
import os
import threading
from collections.abc import Callable
from ctypes import wintypes
from typing import TYPE_CHECKING, Any

from menubar.prefs import (
    _hide_agy_enabled,
    _hide_claude_enabled,
    _hide_codex_enabled,
    _hide_grok_enabled,
    _hide_muse_enabled,
)
from wintray.prefs import load_card_positions, save_card_position

if TYPE_CHECKING:
    from wintray.app import _WindowsTrayController

logger = logging.getLogger(__name__)

DETACHED_CARD_WIDTH = 380
_DEFAULT_CARD_HEIGHT = 240
_CASCADE_GAP = 12
_MIN_CARD_HEIGHT = 48
_MAX_CARD_HEIGHT = 1400
_SHOW_FALLBACK_SECONDS = 1.5
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_APPWINDOW = 0x00040000


def _parse_message_dict(message: object) -> dict[str, Any] | None:
    payload: object = message
    if isinstance(message, str) and message.startswith("{"):
        try:
            payload = json.loads(message)
        except ValueError:
            return None
    return payload if isinstance(payload, dict) else None


def _parse_action(message: object) -> str | None:
    payload = _parse_message_dict(message)
    if payload is None:
        return None
    action = payload.get("action")
    return action if isinstance(action, str) else None


def _apply_tool_window_style(native: Any, user32: Any) -> None:
    """Hide a detached WinForms Form from Alt+Tab and taskbar without recreating its HWND."""
    if os.name != "nt" or native is None or user32 is None:
        return
    try:
        hwnd = int(native.Handle.ToInt64())
    except Exception:
        return
    if not hwnd:
        return
    try:
        get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
        set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        set_long.restype = ctypes.c_ssize_t
        ex_style = int(get_long(hwnd, _GWL_EXSTYLE))
        new_style = (ex_style | _WS_EX_TOOLWINDOW) & ~_WS_EX_APPWINDOW
        if new_style != ex_style:
            set_long(hwnd, _GWL_EXSTYLE, new_style)
    except Exception:
        logger.debug("Unable to apply tool window style to detached card", exc_info=True)


class _DetachedCardApi:
    """Per-card JS bridge isolating height messages from the main panel window."""

    def __init__(self, manager: DetachedCardsManager, card_id: str) -> None:
        # Keep underscore-private so pywebview only exposes postMessage.
        self._manager = manager
        self._card_id = card_id

    def postMessage(self, message: object) -> list[dict[str, object]] | None:  # noqa: N802
        action = _parse_action(message)
        if action == "content_height":
            # Never let a single card resize the main panel window.
            return None
        if action == "detached_card_height":
            payload = _parse_message_dict(message)
            if payload is not None:
                self._manager.set_card_height(self._card_id, payload.get("height"))
            return None
        return self._manager._controller.handle_panel_message(message)


class DetachedCardsManager:
    """Create, update, hide, and destroy per-card frameless WebView2 windows."""

    def __init__(
        self,
        controller: _WindowsTrayController,
        panel_url: Callable[[str], str],
        background_color: Callable[[], str],
        user32: Any,
    ) -> None:
        self._controller = controller
        self._panel_url = panel_url
        self._background_color = background_color
        self._user32 = user32
        self._lock = threading.RLock()
        self._windows: dict[str, Any] = {}
        self._ready: set[str] = set()
        self._shown: set[str] = set()
        self._visible = False
        self._save_timers: dict[str, threading.Timer] = {}
        self._show_timers: dict[str, threading.Timer] = {}
        self._position_write_lock = threading.Lock()
        self._location_handlers: dict[str, tuple[Any, Any]] = {}
        self._last_encoded_state: str | None = None
        self._generation = 0

    @property
    def is_open(self) -> bool:
        with self._lock:
            return bool(self._windows)

    @property
    def is_visible(self) -> bool:
        with self._lock:
            return self._visible and bool(self._windows)

    def visible_card_ids(self) -> list[str]:
        cards: list[str] = []
        if not _hide_claude_enabled():
            cards.append("claude")
        if not _hide_codex_enabled():
            cards.append("codex")
        if not _hide_agy_enabled():
            cards.append("agy")
        if not _hide_grok_enabled():
            cards.append("grok")
        if not _hide_muse_enabled():
            cards.append("muse")
        cards.append("projects")
        cards.append("footer")
        return cards

    def _run_on_ui(self, fn: Callable[[], None]) -> None:
        self._controller._dispatch_window_mutation(fn)

    @staticmethod
    def _exec(win: Any, script: str) -> None:
        """Run JavaScript asynchronously on WebView2 (never blocks the GUI thread)."""
        try:
            native = win.native
            browser = getattr(native, "browser", None)
            webview = getattr(browser, "webview", None)
            if webview is not None:
                webview.ExecuteScriptAsync(script)
        except Exception:
            logger.debug("Unable to execute async script on detached card", exc_info=True)

    @staticmethod
    def _card_url(base_url: str, card_id: str) -> str:
        return f"{base_url.split('#', 1)[0]}#card={card_id}"

    def _default_origin(self) -> tuple[int, int]:
        try:
            native = self._controller.window.native if self._controller.window is not None else None
            if native is not None:
                return int(native.Left), int(native.Top)
        except Exception:
            pass
        return 120, 40

    def _show_card_on_ui(self, card_id: str, win: Any, generation: int) -> None:
        if win is None:
            return
        with self._lock:
            if (
                generation != self._generation
                or self._controller.stopping.is_set()
                or not self._visible
                or self._windows.get(card_id) is not win
            ):
                return
            timer = self._show_timers.pop(card_id, None)
            already_shown = card_id in self._shown
            self._shown.add(card_id)
        if timer is not None:
            timer.cancel()
        assert win is not None
        try:
            native = win.native
            _apply_tool_window_style(native, self._user32)
            if not already_shown:
                win.show()
            else:
                native.Show()
            _apply_tool_window_style(native, self._user32)
        except Exception:
            logger.debug("Unable to show detached card %s", card_id, exc_info=True)

    def open_all(self, latest_encoded_state: str | None = None) -> None:
        """Open (or show) detached card windows. Runs creation on the WinForms UI thread."""
        with self._lock:
            if latest_encoded_state is not None:
                self._last_encoded_state = latest_encoded_state
            if self._windows:
                self._visible = True
                self._run_on_ui(self._show_all_on_ui)
                if latest_encoded_state is not None:
                    self.broadcast_state(latest_encoded_state)
                return
            self._generation += 1
            generation = self._generation
            self._visible = True
            card_ids = self.visible_card_ids()

        def create_all() -> None:
            self._open_all_on_ui(card_ids, generation)

        self._run_on_ui(create_all)

    def _open_all_on_ui(self, card_ids: list[str], generation: int) -> None:
        webview = importlib.import_module("webview")
        saved_positions = load_card_positions()
        base_x, base_y = self._default_origin()
        cursor_y = base_y
        base_url = self._panel_url(self._controller.panel_filename())
        bg = self._background_color()

        for card_id in card_ids:
            with self._lock:
                if generation != self._generation or self._controller.stopping.is_set():
                    return
            saved = saved_positions.get(card_id)
            start_x = saved["x"] if saved is not None else base_x
            start_y = saved["y"] if saved is not None else cursor_y
            cursor_y += _DEFAULT_CARD_HEIGHT + _CASCADE_GAP

            api = _DetachedCardApi(self, card_id)
            try:
                win = webview.create_window(
                    f"usage-{card_id}",
                    url=self._card_url(base_url, card_id),
                    js_api=api,
                    width=DETACHED_CARD_WIDTH,
                    height=_DEFAULT_CARD_HEIGHT,
                    x=start_x,
                    y=start_y,
                    frameless=True,
                    easy_drag=False,
                    on_top=True,
                    hidden=True,
                    background_color=bg,
                )
            except Exception:
                logger.exception("Failed to create detached window for card %s", card_id)
                continue
            if win is None or win.native is None:
                continue

            with self._lock:
                if generation != self._generation:
                    self._close_window_on_ui(win)
                    return
                self._windows[card_id] = win

            native = win.native
            # Apply WS_EX_TOOLWINDOW without touching ShowInTaskbar (which
            # recreates the HWND and aborts WebView2 initialization).
            _apply_tool_window_style(native, self._user32)

            def _make_location_handler(cid: str, form: Any, gen: int) -> Callable[..., None]:
                def _on_location_changed(_sender: Any, _args: Any) -> None:
                    try:
                        x, y = int(form.Left), int(form.Top)
                    except Exception:
                        return
                    self._on_card_moved(cid, x, y, gen)

                return _on_location_changed

            loc_handler = _make_location_handler(card_id, native, generation)
            try:
                native.LocationChanged += loc_handler
                with self._lock:
                    self._location_handlers[card_id] = (native, loc_handler)
            except Exception:
                logger.debug("Unable to hook LocationChanged for card %s", card_id, exc_info=True)

            def _make_loaded_handler(cid: str, window: Any, gen: int) -> Callable[[], None]:
                def _on_loaded() -> None:
                    self._run_on_ui(lambda: self._on_card_loaded_on_ui(cid, window, gen))

                return _on_loaded

            win.events.loaded += _make_loaded_handler(card_id, win, generation)
            try:
                if win.events.loaded.is_set():
                    self._on_card_loaded_on_ui(card_id, win, generation)
            except Exception:
                pass

    def _on_card_loaded_on_ui(self, card_id: str, win: Any, generation: int) -> None:
        if win is None:
            return
        with self._lock:
            if (
                generation != self._generation
                or self._controller.stopping.is_set()
                or self._windows.get(card_id) is not win
            ):
                return
            self._ready.add(card_id)
            encoded = self._last_encoded_state
            visible = self._visible
            old_timer = self._show_timers.pop(card_id, None)
        if old_timer is not None:
            old_timer.cancel()

        assert win is not None
        _apply_tool_window_style(win.native, self._user32)
        logger.debug("Detached card %s loaded (gen=%s visible=%s)", card_id, generation, visible)
        if encoded is not None:
            self._exec(win, f"window.usageApplyState && window.usageApplyState({encoded});")
        self._exec(win, "window.__usageScheduleCardHeight && window.__usageScheduleCardHeight();")

        if visible:
            # Show once the card reports its measured height, or after a short fallback.
            def _fallback_show() -> None:
                self._run_on_ui(lambda: self._show_card_on_ui(card_id, win, generation))

            timer = threading.Timer(_SHOW_FALLBACK_SECONDS, _fallback_show)
            timer.daemon = True
            with self._lock:
                if generation == self._generation and card_id not in self._shown:
                    self._show_timers[card_id] = timer
                    timer.start()

    def set_card_height(self, card_id: object, height: object) -> None:
        if not isinstance(card_id, str) or isinstance(height, bool):
            return
        if not isinstance(height, int | float):
            return
        clamped = max(_MIN_CARD_HEIGHT, min(_MAX_CARD_HEIGHT, int(round(height))))
        with self._lock:
            generation = self._generation
            win = self._windows.get(card_id)
        if win is None:
            return

        def apply() -> None:
            self._apply_card_height_on_ui(card_id, win, clamped, generation)

        self._run_on_ui(apply)

    def _apply_card_height_on_ui(
        self, card_id: str, win: Any, logical_height: int, generation: int
    ) -> None:
        if win is None:
            return
        with self._lock:
            if (
                generation != self._generation
                or self._controller.stopping.is_set()
                or self._windows.get(card_id) is not win
            ):
                return
            visible = self._visible
            needs_show = visible and card_id not in self._shown
        assert win is not None
        try:
            native = win.native
            scale = self._controller._content_scale() or 1.0
            target_h = int(round(logical_height * scale))
            current_w = (
                int(native.Width)
                if int(native.Width) > 0
                else int(round(DETACHED_CARD_WIDTH * scale))
            )
            if abs(int(native.Height) - target_h) > 1:
                drawing = importlib.import_module("System.Drawing")
                native.Size = drawing.Size(current_w, target_h)
            logger.debug(
                "Detached card %s resized logical=%s scale=%s size=%sx%s",
                card_id,
                logical_height,
                scale,
                current_w,
                target_h,
            )
            _apply_tool_window_style(native, self._user32)
        except Exception:
            logger.debug("Unable to resize detached card %s", card_id, exc_info=True)
        if needs_show:
            self._show_card_on_ui(card_id, win, generation)

    def _on_card_moved(self, card_id: str, x: int, y: int, generation: int) -> None:
        with self._lock:
            if generation != self._generation or card_id not in self._shown:
                return
            old = self._save_timers.pop(card_id, None)
            if old is not None:
                old.cancel()

            def _flush() -> None:
                with self._position_write_lock:
                    save_card_position(card_id, int(x), int(y))

            timer = threading.Timer(0.25, _flush)
            timer.daemon = True
            self._save_timers[card_id] = timer
            timer.start()

    def broadcast_state(self, encoded: str) -> None:
        with self._lock:
            self._last_encoded_state = encoded
            targets = list(self._windows.items())
            ready = set(self._ready)
        if not targets:
            return

        def push() -> None:
            for cid, win in targets:
                if cid not in ready:
                    continue
                self._exec(win, f"window.usageApplyState && window.usageApplyState({encoded});")
                self._exec(
                    win,
                    "window.__usageScheduleCardHeight && window.__usageScheduleCardHeight();",
                )

        self._run_on_ui(push)

    def show_all(self) -> None:
        with self._lock:
            self._visible = True
        self._run_on_ui(self._show_all_on_ui)

    def _show_all_on_ui(self) -> None:
        with self._lock:
            if not self._visible:
                return
            generation = self._generation
            targets = list(self._windows.items())
        for cid, win in targets:
            self._show_card_on_ui(cid, win, generation)

    def hide_all(self) -> None:
        with self._lock:
            self._visible = False
        self._run_on_ui(self._hide_all_on_ui)

    def _hide_all_on_ui(self) -> None:
        with self._lock:
            targets = list(self._windows.values())
        for win in targets:
            try:
                win.hide()
            except Exception:
                logger.debug("Unable to hide detached card window", exc_info=True)

    def reload_panel(self, url: str) -> None:
        with self._lock:
            self._ready.clear()
            self._shown.clear()
            targets = list(self._windows.items())
        if not targets:
            return

        def reload() -> None:
            for cid, win in targets:
                try:
                    win.load_url(self._card_url(url, cid))
                except Exception:
                    logger.debug("Unable to reload detached card window %s", cid, exc_info=True)

        self._run_on_ui(reload)

    def sync_visible_cards(self, latest_encoded_state: str | None = None) -> None:
        with self._lock:
            was_open = bool(self._windows)
        if not was_open:
            return
        self.close_all()
        self.open_all(latest_encoded_state)

    def close_all(self) -> None:
        with self._lock:
            self._generation += 1
            self._visible = False
            self._ready.clear()
            self._shown.clear()
            timers = list(self._save_timers.values()) + list(self._show_timers.values())
            self._save_timers.clear()
            self._show_timers.clear()
            handlers = list(self._location_handlers.values())
            self._location_handlers.clear()
            windows = list(self._windows.values())
            self._windows.clear()
        for timer in timers:
            timer.cancel()
        if not windows and not handlers:
            return

        def destroy_all() -> None:
            for native, handler in handlers:
                with contextlib.suppress(Exception):
                    native.LocationChanged -= handler
            for win in windows:
                self._close_window_on_ui(win)

        if self._controller.stopping.is_set():
            destroy_all()
        else:
            self._run_on_ui(destroy_all)

    @staticmethod
    def _close_window_on_ui(win: Any) -> None:
        try:
            native = win.native
            if native is not None and not getattr(native, "IsDisposed", False):
                native.Close()
                return
        except Exception:
            pass
        try:
            win.destroy()
        except Exception:
            logger.debug("Unable to destroy detached card window", exc_info=True)
