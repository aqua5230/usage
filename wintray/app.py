# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import asyncio
import ctypes
import importlib
import json
import logging
import math
import os
import threading
import time
import webbrowser
from collections import deque
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import IntEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

import quota.agy_window_keeper as agy_window_keeper
import quota.codex_window_keeper as codex_window_keeper
import quota.window_keeper as window_keeper
from analyzer import diagnosis_snapshot, history_persist
from installer.setup_hook import _atomic_write_text
from installer.statusline_settings import _statusline_enabled, _toggle_statusline_settings
from loaders import codex_loader, codex_reset_credits, grok_loader, muse_loader
from loaders.claude_usage import ClaudeUsageClient
from loaders.history_loader import UsageEntry, load_entries
from menubar import agy as menubar_agy
from menubar import grok as menubar_grok
from menubar import manual_refresh, reset_notes, reset_notifications
from menubar import muse as menubar_muse
from menubar import refresh as menubar_refresh
from menubar import state as menubar_state
from menubar.prefs import (
    QUOTA_THRESHOLD_PRESETS,
    _auto_update_enabled,
    _hide_agy_enabled,
    _hide_claude_enabled,
    _hide_codex_enabled,
    _hide_grok_enabled,
    _hide_muse_enabled,
    _panel_flavor,
    _quota_card_order,
    _quota_notification_thresholds,
    _quota_notifications_enabled,
    _save_agy_quota_group,
    _save_panel_flavor,
    _save_quota_card_order,
    _window_keeper_enabled,
    toggle_quota_threshold,
    visible_notification_events,
)
from panels.activity import PanelActivity
from panels.catalog import PANEL_SPECS
from panels.dynamic_height import clamp_content_height, inject_content_height_script
from panels.football import BasketballRequests, FootballRequests, inject_score_preferences
from panels.panel_scale import MIN_PANEL_SCALE, fit_panel_size, fit_scale
from panels.payload import _load_panel_html, _state_payload, resolve_resource
from panels.picker_state import PANEL_BY_ID, PickerState
from quota import model_registry, quota_snapshot
from quota.burn_rate import BurnRateTracker
from quota.notifications import (
    NotificationEvent,
    QuotaNotifier,
    agy_notification_scope,
    quota_reading,
    should_send_quota_event,
)
from quota.usage_rate import UsageRateTracker
from updates import checker as update_checker
from updates import gate as update_gate
from updates import self_update
from usage_app import maintenance
from usage_common import service_status
from usage_common.app_version import current_version as _current_version
from usage_common.basketball_scores import (
    basketball_favorites,
    save_basketball_favorite,
    save_basketball_league,
)
from usage_common.football_scores import (
    SPORTSCORE_URL,
    football_favorites,
    save_football_favorite,
    save_football_league,
    save_football_projects_folded,
)
from usage_common.i18n import _t
from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences
from usage_common.pricing import calculate_cost
from usage_common.site_links import SPONSOR_URL, blog_url
from usage_common.usage_lang import (
    LANGUAGE_CHOICES,
    detect_lang,
    language_override,
    save_lang,
    saved_lang,
)
from wintray import login_item as win_login_item
from wintray import menu as wintray_menu
from wintray import update as wintray_update
from wintray.label_providers import (
    load_label_providers,
    provider_countdown,
    provider_percent,
    toggle_label_provider,
)
from wintray.page_calls import PageCalls
from wintray.panel_picker import PICKER_FILENAME, PanelPicker, configure_user32
from wintray.prefs import (
    TrayProvider,
    TrayValueMode,
    load_panel_background,
    load_tray_provider,
    load_tray_value_mode,
    save_panel_background,
    save_tray_provider,
    save_tray_value_mode,
)
from wintray.quota_label import TaskbarQuotaLabel, label_enabled, request_tray_menu
from wintray.taskbar_menu import install_tray_menu
from wintray.taskbar_obstacles import TaskbarObstacles
from wintray.watch import (
    WindowsFileEventChanges,
    WindowsUsageWatcher,
    setup_windows_watcher,
)

if TYPE_CHECKING:
    from PIL.Image import Image

logger = logging.getLogger(__name__)

# Private DLL objects keep signatures isolated from pywebview's ctypes functions.
_user32: Any = None
_kernel32: Any = None
if os.name == "nt":
    _win_dll: Any = getattr(ctypes, "WinDLL")  # noqa: B009
    _user32 = _win_dll("user32", use_last_error=True)
    _kernel32 = _win_dll("kernel32", use_last_error=True)
    if hasattr(_user32, "SetProcessDpiAwarenessContext"):
        _user32.SetProcessDpiAwarenessContext.argtypes = [wintypes.HANDLE]
        _user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
    _user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    _user32.GetDpiForWindow.restype = wintypes.UINT
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    configure_user32(_user32)
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL


def _foreground_window() -> tuple[int, bool]:
    """Return the window in front and whether it belongs to usage."""
    if _user32 is None:
        return 0, False
    hwnd = _user32.GetForegroundWindow() or 0
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, pid.value == os.getpid()


def _webview2_controller(native: Any) -> Any:
    """Best-effort access to pywebview's private WebView2 controller."""
    try:
        control = native.browser.webview
        if control is None:
            return None
        flags = importlib.import_module("System.Reflection").BindingFlags
        field = control.GetType().GetField(
            "_coreWebView2Controller", flags.NonPublic | flags.Instance
        )
        return field.GetValue(control) if field is not None else None
    except Exception:
        return None


def _tray_icon_class() -> type[Any]:
    import pystray

    if os.name != "nt":
        return pystray.Icon  # type: ignore[no-any-return]

    class _WindowsTrayIcon(pystray.Icon):  # type: ignore[misc]
        """Serialize native HICON access across refresh and tray message threads."""

        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self._native_icon_lock = threading.RLock()
            super().__init__(*args, **kwargs)

        def _show(self) -> None:
            with self._native_icon_lock:
                super()._show()

        def _hide(self) -> None:
            with self._native_icon_lock:
                super()._hide()

        def _update_icon(self) -> None:
            with self._native_icon_lock:
                super()._update_icon()

        def _update_title(self) -> None:
            with self._native_icon_lock:
                super()._update_title()

        def _release_icon(self) -> None:
            with self._native_icon_lock:
                super()._release_icon()

        def _on_display_change(self, wparam: Any, lparam: Any) -> None:
            with self._native_icon_lock:
                super()._on_display_change(wparam, lparam)

        def _on_taskbarcreated(self, wparam: Any, lparam: Any) -> None:
            with self._native_icon_lock:
                super()._on_taskbarcreated(wparam, lparam)

        def notify_with_result(self, message: str, title: str) -> bool:
            from pystray._util import win32

            # pystray's public notify() drops the Shell_NotifyIcon return value.
            with self._native_icon_lock:
                data = win32.NOTIFYICONDATAW(
                    cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW),
                    hWnd=self._hwnd,
                    hID=id(self),
                    uFlags=win32.NIF_INFO,
                    szInfo=message,
                    szInfoTitle=title or self.title or "",
                )
                return bool(win32.Shell_NotifyIcon(win32.NIM_MODIFY, data))

    return _WindowsTrayIcon


SLOW_POLL_INTERVAL_S = 300
HISTORY_SCAN_CACHE_SECONDS = 30.0
UPDATE_ALERT_BODY_LIMIT = 2000
# szTip is 128 WCHARs including the terminator; pystray raises ValueError past that.
TOOLTIP_MAX_LENGTH = 127
PANEL_WIDTH = 380
# After a display scale change the taskbar resizes a moment later than the panel.
WORK_AREA_RECHECK_SECONDS = 0.5
WORK_AREA_RECHECKS = 10
SCAN_STOP_SECONDS = 10.0
PAGE_CALL_SECONDS = 2.0
# Keep the Edge profile between launches so the panel's localStorage survives.
_WEBVIEW_STORAGE_DIR = Path.home() / ".usage" / "webview"
_TOAST_AUMID = "com.lollapalooza.usage"
_TOAST_OPEN_PANEL_ACTION = "open_panel"
WINDOWS_PANELS = tuple((spec.id, spec.i18n_key, spec.html_filename) for spec in PANEL_SPECS)
# Initial fallback heights until the WebView reports its actual content height.
# Most Windows installs have no Muse CLI, so the fallback leaves that card out.
PANEL_HEIGHTS = {spec.id: int(spec.height - spec.muse_card_height) for spec in PANEL_SPECS}

# Bright fills keep the dark numerals readable on both Windows taskbar themes.
TRAY_UNKNOWN_COLOR = (125, 211, 252, 255)
TRAY_NORMAL_COLOR = (45, 212, 191, 255)
TRAY_PAUSED_COLOR = (255, 196, 57, 255)
TRAY_ERROR_COLOR = (255, 69, 58, 255)


class TaskbarProgressState(IntEnum):
    """TBPFLAG values used by ITaskbarList3::SetProgressState."""

    NO_PROGRESS = 0x0
    NORMAL = 0x2
    ERROR = 0x4
    PAUSED = 0x8


class _GUID(ctypes.Structure):
    _fields_ = [
        ("data1", ctypes.c_uint32),
        ("data2", ctypes.c_ushort),
        ("data3", ctypes.c_ushort),
        ("data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_string(cls, value: str) -> _GUID:
        parsed = UUID(value)
        return cls(
            parsed.time_low,
            parsed.time_mid,
            parsed.time_hi_version,
            (ctypes.c_ubyte * 8)(*parsed.bytes[8:]),
        )


_CLSID_TASKBAR_LIST = _GUID.from_string("56FDF344-FD6D-11D0-958A-006097C9A090")
_IID_ITASKBAR_LIST3 = _GUID.from_string("EA1AFB91-9E28-4B86-90E9-9E9F8A5EEFAF")
_RPC_E_CHANGED_MODE = -2147417850

WINDOWS_BRIDGE = """
// The shared panels read this to hide what needs the macOS app, such as sharing.
window.usageHost = "windows";
window.webkit = window.webkit || {};
window.webkit.messageHandlers = window.webkit.messageHandlers || {};
window.webkit.messageHandlers.usage = {
  postMessage: function(message) {
    if (window !== window.top) return;
    var api = window.pywebview && window.pywebview.api;
    if (api && typeof api.postMessage === 'function') {
      return api.postMessage(message);
    }
    return new Promise(function(resolve, reject) {
      window.addEventListener('pywebviewready', function() {
        window.pywebview.api.postMessage(message).then(resolve, reject);
      }, { once: true });
    });
  }
};
""".strip()

JS_SHIM = (
    f"<script>\n{WINDOWS_BRIDGE}\n"
    + """
// The panel assets are shared with macOS.  On Windows, intercept their
// built-in switch button and provide the equivalent of the native menu here.
(function() {
  var menuRoot;
  var menuPath = [];
  var menuItems = [];

  function closeMenu() {
    if (menuRoot) {
      menuRoot.remove();
      menuRoot = null;
    }
    menuItems = [];
  }

  function post(action, extra) {
    var message = Object.assign({ action: action }, extra || {});
    return Promise.resolve(
      window.webkit.messageHandlers.usage.postMessage(JSON.stringify(message))
    );
  }

  function menuItem(item) {
    if (item.type === 'separator') {
      var separator = document.createElement('div');
      separator.className = 'usage-panel-menu-separator';
      separator.setAttribute('role', 'separator');
      return separator;
    }
    var check = document.createElement('span');
    check.className = 'usage-panel-menu-check';
    check.textContent = !item.children && item.checked ? '✓' : '';
    var label = document.createElement('span');
    label.className = 'usage-panel-menu-label';
    label.textContent = item.label;
    if (item.hint) {
      var hint = document.createElement('div');
      hint.className = 'usage-panel-menu-hint';
      hint.appendChild(check);
      hint.appendChild(label);
      return hint;
    }
    if (item.children) {
      var row = document.createElement('button');
      row.type = 'button';
      row.className = 'usage-panel-menu-item usage-panel-menu-parent';
      row.setAttribute('role', 'menuitem');
      row.setAttribute('aria-haspopup', 'menu');
      row.disabled = !!item.disabled;
      label.textContent = item.label + '  ›';
      row.appendChild(check);
      row.appendChild(label);
      row.addEventListener('click', function() {
        var menu = menuRoot && menuRoot.querySelector('.usage-panel-menu');
        if (!menu) return;
        menuPath.push(item.i18nKey);
        renderMenu(menu, menuItems);
        menu.scrollTop = 0;
      });
      return row;
    }
    var row = document.createElement('button');
    row.type = 'button';
    row.className = 'usage-panel-menu-item';
    var checkable = 'checked' in item;
    var role = item.radio ? 'menuitemradio' : checkable ? 'menuitemcheckbox' : 'menuitem';
    row.setAttribute('role', role);
    if (checkable) row.setAttribute('aria-checked', String(!!item.checked));
    row.appendChild(check);
    row.appendChild(label);
    row.disabled = !!item.disabled;
    if (item.tooltip) row.title = item.tooltip;
    row.addEventListener('click', function() {
      var extra = item.preferenceKey ? { preference_key: item.preferenceKey } :
        item.provider ? { provider: item.provider } :
        item.language ? { language: item.language } :
        item.team ? { team: item.team } :
        item.mode ? { mode: item.mode } :
        item.percent !== undefined ? { percent: item.percent } : undefined;
      if (item.keepOpen) {
        if (item.radio) {
          var siblings = row.parentNode
            ? row.parentNode.querySelectorAll('.usage-panel-menu-item')
            : [];
          for (var i = 0; i < siblings.length; i++) {
            var siblingCheck = siblings[i].querySelector('.usage-panel-menu-check');
            if (siblingCheck) siblingCheck.textContent = '';
            siblings[i].setAttribute('aria-checked', 'false');
          }
          check.textContent = '✓';
          row.setAttribute('aria-checked', 'true');
        } else {
          var nextChecked = check.textContent !== '✓';
          check.textContent = nextChecked ? '✓' : '';
          row.setAttribute('aria-checked', String(nextChecked));
        }
        var refreshMenu = function() {
          return post('open_menu').then(function(items) {
            if (menuRoot && Array.isArray(items)) {
              var menu = menuRoot.querySelector('.usage-panel-menu');
              var scrollTop = menu.scrollTop;
              renderMenu(menu, items);
              menu.scrollTop = scrollTop;
            }
          });
        };
        // Re-render from Python even when the action fails, undoing the optimistic tick.
        post(item.action, extra).then(refreshMenu, refreshMenu);
      } else {
        closeMenu();
        post(item.action, extra);
      }
    });
    return row;
  }

  function showMenu(items) {
    closeMenu();
    menuRoot = document.createElement('div');
    menuRoot.className = 'usage-panel-menu-backdrop';
    menuRoot.setAttribute('aria-hidden', 'false');
    var menu = document.createElement('div');
    menu.className = 'usage-panel-menu';
    menu.setAttribute('role', 'menu');
    renderMenu(menu, items);
    menuRoot.appendChild(menu);
    menuRoot.addEventListener('click', function(event) {
      if (event.target === menuRoot) closeMenu();
    });
    document.body.appendChild(menuRoot);
  }

  function renderMenu(menu, items) {
    menuItems = items;
    menu.textContent = '';
    var currentItems = items;
    var currentGroup = null;
    for (var i = 0; i < menuPath.length; i++) {
      var key = menuPath[i];
      var found = null;
      for (var j = 0; j < currentItems.length; j++) {
        var candidate = currentItems[j];
        if (candidate && candidate.i18nKey === key && candidate.children && !candidate.disabled) {
          found = candidate;
          break;
        }
      }
      if (!found) {
        menuPath = menuPath.slice(0, i);
        break;
      }
      currentGroup = found;
      currentItems = found.children;
    }
    if (currentGroup) {
      var back = document.createElement('button');
      back.type = 'button';
      back.className = 'usage-panel-menu-item usage-panel-menu-back';
      back.setAttribute('role', 'menuitem');
      back.textContent = '‹ ' + currentGroup.label;
      back.addEventListener('click', function() {
        menuPath.pop();
        renderMenu(menu, menuItems);
      });
      menu.appendChild(back);
      menu.appendChild(menuItem({ type: 'separator' }));
    }
    currentItems.forEach(function(item) {
      menu.appendChild(menuItem(item));
    });
  }

  document.addEventListener('click', function(event) {
    var button = event.target.closest && event.target.closest('[data-action="switch"]');
    if (!button) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    menuPath = [];
    post('open_menu').then(function(items) {
      if (Array.isArray(items)) showMenu(items);
    });
  }, true);
  document.addEventListener('keydown', function(event) {
    if (event.key === 'Escape') closeMenu();
  });
})();

// The panel's CSS height can stay the same when WebView2 changes its pixel ratio.
(function watchResolution() {
  if (!window.matchMedia) return;
  var media = window.matchMedia('(resolution: ' + window.devicePixelRatio + 'dppx)');
  media.addEventListener('change', function onResolutionChange() {
    media.removeEventListener('change', onResolutionChange);
    watchResolution();
    if (window.usageRequestContentHeight) window.usageRequestContentHeight();
  });
})();

// Panel assets register their card reorder handler in the bubbling phase. This
// earlier capture listener turns their empty card area into a native drag
// region without changing the shared macOS HTML.  Add the class only after
// excluding controls, so pywebview never treats a button click as a window drag.
document.addEventListener('pointerdown', function(event) {
  var target = event.target;
  var card = target && target.closest && target.closest(
    '[data-card="claude"], [data-card="codex"], [data-card="agy"], '
    + '[data-card="grok"], [data-card="muse"]'
  );
  var interactive = target && target.closest && target.closest(
    'button, a, input, select, textarea, label, summary, [contenteditable], '
    + '[role="button"], .codex-stale-info, .stale-info'
  );
  if (!card || event.button !== 0 || interactive) return;
  card.classList.add('pywebview-drag-region', 'usage-card-window-dragging');
  var clearDragRegion = function() {
    card.classList.remove('pywebview-drag-region', 'usage-card-window-dragging');
    document.removeEventListener('pointerup', clearDragRegion, true);
    document.removeEventListener('pointercancel', clearDragRegion, true);
  };
  document.addEventListener('pointerup', clearDragRegion, true);
  document.addEventListener('pointercancel', clearDragRegion, true);
  event.stopImmediatePropagation();
}, true);

// Keep the native drag target deliberately small so it remains distinct from
// normal panel interaction.
document.addEventListener('DOMContentLoaded', function() {
  var handle = document.createElement('div');
  handle.className = 'usage-window-drag-handle pywebview-drag-region';
  handle.setAttribute('aria-hidden', 'true');
  document.body.appendChild(handle);
});
</script>
<style>
.usage-window-drag-handle {
  position: fixed;
  top: 4px;
  left: 50%;
  z-index: 2147483647;
  width: 56px;
  height: 7px;
  margin-left: -28px;
  border-radius: 99px;
  background: rgba(127, 127, 127, .28);
  cursor: grab;
  opacity: .35;
  transition: opacity .15s ease, background .15s ease;
}
.usage-window-drag-handle:hover {
  background: rgba(127, 127, 127, .65);
  opacity: 1;
}
.usage-window-drag-handle:active,
.usage-card-window-dragging {
  cursor: grabbing;
}
.usage-panel-menu-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2147483646;
  background: rgba(0, 0, 0, .12);
}
.usage-panel-menu {
  position: absolute;
  top: 36px;
  right: 12px;
  min-width: 220px;
  max-width: calc(100vw - 24px);
  max-height: 80vh;
  overflow-y: auto;
  padding: 6px;
  border: 1px solid rgba(127, 127, 127, .55);
  border-radius: 9px;
  background: rgba(30, 32, 36, .96);
  color: #f5f5f5;
  box-shadow: 0 12px 32px rgba(0, 0, 0, .32);
  font: 13px/1.3 system-ui, sans-serif;
}
.usage-panel-menu-item {
  position: relative;
  display: block;
  width: 100%;
  padding: 7px 10px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: inherit;
  text-align: left;
  white-space: nowrap;
  cursor: pointer;
}
.usage-panel-menu-item:disabled {
  opacity: .5;
  cursor: default;
}
.usage-panel-menu-item:enabled:hover, .usage-panel-menu-item:focus {
  background: rgba(120, 160, 255, .32);
  outline: none;
}
.usage-panel-menu-check { display: inline-block; width: 1.3em; }
.usage-panel-menu-hint {
  padding: 4px 10px 6px;
  font-size: 12px;
  color: rgba(245, 245, 245, .55);
  white-space: nowrap;
}
.usage-panel-menu-back { font-weight: 700; }
.usage-panel-menu-separator { height: 1px; margin: 5px 4px; background: rgba(180, 180, 180, .35); }
</style>
""".strip()
)


def _winreg() -> Any:
    import winreg

    return winreg


def _register_toast_aumid(aumid: str = _TOAST_AUMID) -> None:
    """Register the unpackaged tray app as a Windows toast sender."""
    winreg = _winreg()
    key_path = rf"Software\Classes\AppUserModelId\{aumid}"
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "usage")


def _create_toast_backend(aumid: str = _TOAST_AUMID) -> Any:
    _register_toast_aumid(aumid)
    from windows_toasts import InteractableWindowsToaster

    return InteractableWindowsToaster("usage", notifierAUMID=aumid)


def _system_background_color() -> str:
    try:
        winreg = _winreg()
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _value_type = winreg.QueryValueEx(key, "AppsUseLightTheme")
        if value == 0:
            return "#080d12"
    except Exception:
        pass
    return "#eef2f7"


def _picker_background_color() -> str:
    return "#2c2c2c" if _system_background_color() == "#080d12" else "#f3f3f3"


def _system_accent_color() -> str | None:
    try:
        winreg = _winreg()
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\DWM",
        ) as key:
            value, value_type = winreg.QueryValueEx(key, "AccentColor")
        if (
            value_type != winreg.REG_DWORD
            or isinstance(value, bool)
            or not isinstance(value, int)
            or not 0 <= value <= 0xFFFFFFFF
        ):
            return None
    except Exception:
        return None
    return f"#{value & 0xFF:02x}{value >> 8 & 0xFF:02x}{value >> 16 & 0xFF:02x}"


def tray_icon_style(
    used_percent: float | None, mode: TrayValueMode = "left"
) -> tuple[str, tuple[int, int, int, int]]:
    """The tray number and its color. The color always follows quota left, so
    showing "used" never changes what red means."""
    if used_percent is None:
        return ("--", TRAY_UNKNOWN_COLOR)
    remaining = max(0, min(100, round(100.0 - used_percent)))
    if remaining <= 20:
        color = TRAY_ERROR_COLOR
    elif remaining <= 50:
        color = TRAY_PAUSED_COLOR
    else:
        color = TRAY_NORMAL_COLOR
    value = math.floor(max(0, min(100, used_percent))) if mode == "used" else remaining
    return (str(value), color)


def taskbar_progress_state(used_percent: float | None) -> TaskbarProgressState:
    """Map the tray icon's existing quota color tier to a taskbar progress state."""
    if used_percent is None:
        return TaskbarProgressState.NO_PROGRESS
    _text, color = tray_icon_style(used_percent)
    if color == TRAY_ERROR_COLOR:
        return TaskbarProgressState.ERROR
    if color == TRAY_PAUSED_COLOR:
        return TaskbarProgressState.PAUSED
    return TaskbarProgressState.NORMAL


def _taskbar_window_handle(window: Any) -> int | None:
    """Return the pywebview WinForms HWND only when it owns a taskbar button."""
    try:
        native = window.native
        if not native.ShowInTaskbar:
            return None
        handle = native.Handle
        to_int64 = getattr(handle, "ToInt64", None)
        value = to_int64() if callable(to_int64) else handle
        hwnd = int(value)
        return hwnd or None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def _raise_for_hresult(result: int, operation: str) -> None:
    if result < 0:
        code = result & 0xFFFFFFFF
        raise OSError(f"{operation} failed with HRESULT 0x{code:08X}")


def _set_taskbar_progress(
    hwnd: int,
    completed: int,
    total: int,
    state: TaskbarProgressState,
) -> None:
    """Apply taskbar progress with a thread-local, short-lived ITaskbarList3."""
    if os.name != "nt":
        return

    # WinDLL leaves HRESULT handling to us, including RPC_E_CHANGED_MODE;
    # OleDLL would raise before we could safely reuse an existing apartment.
    library_name = "WinDLL"
    win_dll: Any = getattr(ctypes, library_name)
    ole32: Any = win_dll("ole32", use_last_error=True)
    function_type_name = "WINFUNCTYPE"
    win_function_type: Any = getattr(ctypes, function_type_name)
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoCreateInstance.argtypes = [
        ctypes.POINTER(_GUID),
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(_GUID),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    ole32.CoCreateInstance.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None

    initialize_result = int(ole32.CoInitializeEx(None, 0x2))  # COINIT_APARTMENTTHREADED
    initialized_here = initialize_result in {0, 1}  # S_OK or S_FALSE
    if initialize_result < 0 and initialize_result != _RPC_E_CHANGED_MODE:
        _raise_for_hresult(initialize_result, "CoInitializeEx")

    taskbar = ctypes.c_void_p()
    try:
        result = int(
            ole32.CoCreateInstance(
                ctypes.byref(_CLSID_TASKBAR_LIST),
                None,
                0x1,  # CLSCTX_INPROC_SERVER
                ctypes.byref(_IID_ITASKBAR_LIST3),
                ctypes.byref(taskbar),
            )
        )
        _raise_for_hresult(result, "CoCreateInstance(CLSID_TaskbarList)")

        vtable = ctypes.cast(taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        hresult_method = win_function_type(ctypes.c_long, ctypes.c_void_p)
        set_progress_value_method = win_function_type(
            ctypes.c_long,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_ulonglong,
            ctypes.c_ulonglong,
        )
        set_progress_state_method = win_function_type(
            ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int
        )
        release_method = win_function_type(ctypes.c_ulong, ctypes.c_void_p)

        _raise_for_hresult(int(hresult_method(vtable[3])(taskbar)), "ITaskbarList3.HrInit")
        if state != TaskbarProgressState.NO_PROGRESS:
            _raise_for_hresult(
                int(
                    set_progress_value_method(vtable[9])(
                        taskbar,
                        ctypes.c_void_p(hwnd),
                        completed,
                        total,
                    )
                ),
                "ITaskbarList3.SetProgressValue",
            )
        _raise_for_hresult(
            int(set_progress_state_method(vtable[10])(taskbar, ctypes.c_void_p(hwnd), int(state))),
            "ITaskbarList3.SetProgressState",
        )
    finally:
        if taskbar.value:
            vtable = ctypes.cast(taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            release_method = win_function_type(ctypes.c_ulong, ctypes.c_void_p)
            release_method(vtable[2])(taskbar)
        if initialized_here:
            ole32.CoUninitialize()


def build_tooltip(state: menubar_state.PopoverState, provider: TrayProvider = "claude") -> str:
    def line(name: str, row: menubar_state.QuotaRowState) -> str:
        used = (
            "--"
            if row.display_percent is None
            else menubar_state._format_percent(min(100, max(0, row.display_percent)))
        )
        return f"{name} {row.title}: {used}%"

    claude_line = (
        f"{line('Claude', state.claude_session)} · "
        f"{line('Claude', state.claude_weekly).removeprefix('Claude ')}"
    )
    codex_line = (
        f"{line('Codex', state.codex_session)} · "
        f"{line('Codex', state.codex_weekly).removeprefix('Codex ')}"
    )
    if not state.codex_session.title and state.codex_session.percent is None:
        codex_line = line("Codex", state.codex_weekly)
    # A hidden section drops its line, except the tray source: the icon shows that number.
    lines = []
    if not state.hide_claude or provider == "claude":
        lines.append(claude_line)
    if not state.hide_codex or provider == "codex":
        lines.append(codex_line)
    if provider == "codex":
        lines.reverse()
    if not state.hide_agy:
        lines.append(
            f"{line('Antigravity', state.agy_session)} · "
            f"{line('Antigravity', state.agy_weekly).removeprefix('Antigravity ')}"
        )
    if not state.hide_grok:
        lines.append(line("Grok", state.grok_weekly))
    if not state.hide_muse:
        lines.append(
            f"{line(_t(state.language, 'muse_name'), state.muse_session)} · "
            f"{line('', state.muse_weekly).strip()}"
        )
    text = "\n".join(lines)
    return text if len(text) <= TOOLTIP_MAX_LENGTH else text[:126] + "…"


def draw_app_icon() -> Image:
    from PIL import Image

    with Image.open(resolve_resource("usage.ico")) as image:
        return image.convert("RGBA").resize((64, 64))


def draw_tray_icon(used_percent: float | None, mode: TrayValueMode = "left") -> Image:
    from PIL import Image, ImageDraw, ImageFont

    text, color = tray_icon_style(used_percent, mode)
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((2, 2, 62, 62), radius=14, fill=color)
    font = ImageFont.load_default(size=24)
    box = draw.textbbox((0, 0), text, font=font)
    draw.text(
        ((64 - (box[2] - box[0])) / 2, (64 - (box[3] - box[1])) / 2 - box[1]),
        text,
        font=font,
        fill=(10, 15, 20, 255),
    )
    return image


def _without_power_glyph(text: str) -> str:
    """Windows fonts lack U+23FB."""
    return text.replace("⏻ ", "")


def panel_html(filename: str) -> str:
    html = _load_panel_html(filename)
    if filename == PICKER_FILENAME:
        return html.replace("<head>", f"<head>\n<script>\n{WINDOWS_BRIDGE}\n</script>", 1)
    html = html.replace("{{PANEL_FLAVOR}}", _panel_flavor())
    html = inject_score_preferences(html)
    html = inject_content_height_script(html)
    marker = "<head>"
    return _without_power_glyph(html.replace(marker, f"{marker}\n{JS_SHIM}", 1))


def _panel_url(filename: str) -> str:
    # NavigateToString is limited to 2 MB. WebView2 scopes localStorage for
    # file URLs to the document, so keep a stable path for each theme.
    path = _WEBVIEW_STORAGE_DIR.parent / "usage-panels" / f"usage-{filename}"
    _atomic_write_text(path, panel_html(filename))
    return path.as_uri()


def _active_panel_id() -> str:
    panel_ids = {panel[0] for panel in WINDOWS_PANELS}
    value = _load_preferences().get("usage.activePanelId", "classic")
    return str(value) if value in panel_ids else "classic"


def _save_active_panel_id(panel_id: str) -> None:
    with PREFERENCES_LOCK:
        preferences = _load_preferences()
        preferences["usage.activePanelId"] = panel_id
        _save_preferences(preferences)


def _today_total(entries: list[UsageEntry]) -> menubar_state.PeriodTotal:
    today = datetime.now().astimezone().date()
    selected = [entry for entry in entries if entry.timestamp.astimezone().date() == today]
    return menubar_state.PeriodTotal(
        tokens=sum(entry.total_tokens for entry in selected),
        cost=sum(calculate_cost(entry) for entry in selected),
    )


def _yesterday_total(entries: list[UsageEntry]) -> menubar_state.PeriodTotal:
    yesterday = datetime.now().astimezone().date() - timedelta(days=1)
    selected = [entry for entry in entries if entry.timestamp.astimezone().date() == yesterday]
    return menubar_state.PeriodTotal(
        tokens=sum(entry.total_tokens for entry in selected),
        cost=sum(calculate_cost(entry) for entry in selected),
    )


def _mock_projects() -> tuple[
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
]:
    return (
        [("usage", 11_200_000, 6.47), ("FinMind", 3_100_000, 1.82), ("AI客服", 800_000, 0.48)],
        [("usage", 10_800_000, 6.21), ("FinMind", 2_900_000, 1.70)],
        [("usage", 78_400_000, 45.20), ("FinMind", 21_700_000, 12.74), ("AI客服", 5_600_000, 3.36)],
        [
            ("usage", 312_000_000, 180.50),
            ("FinMind", 86_400_000, 50.12),
            ("AI客服", 22_000_000, 13.20),
        ],
        [
            ("usage", 624_000_000, 361.00),
            ("FinMind", 172_800_000, 100.24),
            ("AI客服", 44_000_000, 26.40),
        ],
    )


@dataclass(slots=True)
class _RefreshData:
    entries: list[UsageEntry]
    history_error_key: str | None


class _JSApi:
    def __init__(self, controller: _WindowsTrayController) -> None:
        # Underscore-private: pywebview serializes every public attribute of a
        # js_api object into the JS bridge, and walking the controller (and its
        # WinForms window graph) recurses forever.
        self._controller = controller

    def postMessage(  # noqa: N802 - JavaScript contract
        self, message: object
    ) -> list[dict[str, object]] | None:
        return self._controller.handle_panel_message(message)


def _panel_action(message: object) -> object:
    if isinstance(message, str) and message.startswith("{"):
        try:
            message = json.loads(message)
        except ValueError:
            return None
    return message.get("action") if isinstance(message, dict) else None


class _WindowsTrayController:
    def __init__(self, mock: bool, interval: int) -> None:
        self.mock = mock
        self.interval = max(30, interval)
        self.language = detect_lang()
        self.active_panel_id = _active_panel_id()
        self._football_requests = FootballRequests()
        self._basketball_requests = BasketballRequests()
        self._football_panel_generation = object()
        self.picker_state = PickerState(self.active_panel_id)
        self.panel_picker = PanelPicker(self, _panel_url, _picker_background_color, _user32)
        self.tray_provider = load_tray_provider()
        self.tray_value_mode: TrayValueMode = load_tray_value_mode()
        self.quota_label_enabled = label_enabled()
        self.quota_label: TaskbarQuotaLabel | None = None
        self._native_ready = False
        self._activity_ready = False
        self._panel_activity = PanelActivity(
            self._dispatch_window_mutation, self._push_activity_script
        )
        self._switch_pending = False
        self._next_panel_navigation: Callable[[], None] | None = None
        self._panel_navigation_lock = threading.Lock()
        self.latest_state = self._empty_state()
        self.tracker = UsageRateTracker(mock=mock)
        self.burn_rate_trackers = {
            "claude_session": BurnRateTracker(),
            "claude_weekly": BurnRateTracker(),
            "codex_session": BurnRateTracker(),
            "codex_weekly": BurnRateTracker(),
            "agy_session": BurnRateTracker(),
            "agy_weekly": BurnRateTracker(),
        }
        self.icon: Any = None
        self.window: Any = None
        self.visible = False
        self._previous_foreground = 0
        self._positioned_this_show = False
        # Physical pixels: pywebview truncates logical positions at fractional scales.
        self._pre_clamp_anchor: tuple[int, int] | None = None
        self._placed_position: tuple[int, int] | None = None
        self._right_edge: int | None = None
        self._right_edge_pending = False
        self._placed_work_area: tuple[int, int, int, int] | None = None
        self._scale_settles_at = 0.0
        self.stopping = threading.Event()
        self._notify_lock = threading.Lock()
        self._shutdown_lock = threading.Lock()
        self._quit_finished = threading.Event()
        self._page_calls: PageCalls | None = None
        self._closing_scan: TaskbarObstacles | None = None
        self.refresh_lock = threading.Lock()
        self._refresh_in_flight = False
        self._refresh_queued = False
        self._agy_cli_requested = False
        self._refresh_thread: threading.Thread | None = None
        self._poll_thread: threading.Thread | None = None
        self._watcher_lock = threading.Lock()
        self._windows_watcher: WindowsUsageWatcher | None = None
        self._file_event_lock = threading.Lock()
        self._file_event_refresh_timer: threading.Timer | None = None
        self._last_file_event_refresh_started_at: float | None = None
        self._history_source_tracker = menubar_state.HistorySourceTracker()
        self._auto_check_schedule = update_gate.AutoCheckSchedule()
        self._quota_notifier = QuotaNotifier(_quota_notification_thresholds())
        self.usage_client = ClaudeUsageClient(mock=mock)
        self._last_tray_percent: float | None = None
        self._last_tray_tooltip: str | None = None
        self._last_injected_state: str | None = None
        self._toast_backend: Any = None
        self._toast_backend_attempted = False
        self._history_fingerprint: tuple[tuple[str, int, float], ...] | None = None
        self._history_cache_date: date | None = None
        self._cached_history: _RefreshData | None = None
        self._cached_projects: tuple[list[tuple[str, int, float | None]], ...] | None = None
        self._history_scan: menubar_state.HistorySourceScan | None = None
        self._history_scan_at: float | None = None
        self._content_height: int | None = None
        self._awaiting_panel_state = False
        self._page_scale: tuple[float, float | None] | None = None
        self._window_mutations: deque[Callable[[], None]] = deque()
        self._window_mutation_lock = threading.Lock()
        self._window_mutation_scheduled = False
        self._panel_action_lock = threading.RLock()

    def _empty_state(self) -> menubar_state.PopoverState:
        missing = menubar_state._missing_row
        return menubar_state.PopoverState(
            language=self.language,
            claude_session=missing(
                _t(self.language, "session_label"), menubar_state.CLAUDE_COLOR, self.language
            ),
            claude_weekly=missing(
                _t(self.language, "weekly_label"), menubar_state.CLAUDE_COLOR, self.language
            ),
            codex_session=missing(
                _t(self.language, "session_label"), menubar_state.CODEX_COLOR, self.language
            ),
            codex_weekly=missing(
                _t(self.language, "weekly_label"), menubar_state.CODEX_COLOR, self.language
            ),
            agy_session=missing(
                _t(self.language, "session_label"), menubar_state.AGY_COLOR, self.language
            ),
            agy_weekly=missing(
                _t(self.language, "weekly_label"), menubar_state.AGY_COLOR, self.language
            ),
            agy_group_name="",
            agy_group_switchable=False,
            grok_weekly=missing(
                _t(self.language, "weekly_label"), menubar_state.GROK_COLOR, self.language
            ),
            projects=[],
            projects_yesterday=[],
            projects_7d=[],
            projects_30d=[],
            projects_all=[],
            rate_text=_t(self.language, "rate_text", value="--"),
            status_text=_t(self.language, "status_text", value=_t(self.language, "status_loading")),
            today_total=menubar_state.PeriodTotal(),
            yesterday_total=menubar_state.PeriodTotal(),
            totals_ready=False,
            hide_claude=_hide_claude_enabled(),
            hide_codex=_hide_codex_enabled(),
            hide_agy=_hide_agy_enabled(),
            hide_grok=True,
            card_order=_quota_card_order(),
        )

    def panel_filename(self, panel_id: str | None = None) -> str:
        selected = self.active_panel_id if panel_id is None else panel_id
        return next(item[2] for item in WINDOWS_PANELS if item[0] == selected)

    def panel_height(self) -> int:
        return self._content_height or PANEL_HEIGHTS[self.active_panel_id]

    def _apply_content_height(self, value: object) -> None:
        self._apply_content_height_now(value)

    def _apply_content_height_now(self, value: object) -> None:
        if self.stopping.is_set():
            return
        # The new document measures its empty layout before it has state.
        if self._awaiting_panel_state:
            return
        height = clamp_content_height(value)
        if height is None:
            return
        rounded = int(round(height))
        if rounded == self._content_height:
            # A newly loaded panel can have the same natural height as the
            # previous one. Its first placement may have arrived before the
            # page installed usageApplyPanelZoom, so give that document one
            # more chance to converge when it reports its own height.
            if self.visible:
                self._place_window()
            return
        self._content_height = rounded
        if self.visible:
            self._place_window()

    def _apply_panel_zoom(
        self, scale: float, *, scroll: bool = False, on_ui_thread: bool = False
    ) -> bool:
        if self.window is None:
            return False
        script = (
            "typeof window.usageApplyPanelZoom === 'function' && "
            f"window.usageApplyPanelZoom({scale}, {self.panel_height()}"
            f"{', true' if scroll else ''})"
        )
        try:
            if on_ui_thread:
                # WebView2's synchronous pywebview wrapper waits for the GUI thread.
                self.window.native.browser.webview.ExecuteScriptAsync(script)
                return True
            return self.window.evaluate_js(script) is True
        except Exception:
            logger.exception("Unable to apply panel zoom")
        return False

    def attach(self, icon: Any, window: Any) -> None:
        self.icon = icon
        self.window = window
        self._page_calls = window.evaluate_js = PageCalls(window.evaluate_js)
        self._update_tray()
        threading.Thread(target=self._startup_maintenance, daemon=True).start()
        threading.Thread(target=self._poll_loop, daemon=True).start()
        self.refresh(allow_agy_cli=True)

    def _startup_maintenance(self) -> None:
        from installer import claude_pane

        try:
            with maintenance.background_write() as allowed:
                if allowed:
                    claude_pane.refresh_claude_pane()
        except (OSError, SystemExit):
            logger.warning("Claude Code pane refresh failed", exc_info=True)
        diagnosis_snapshot.maybe_schedule_refresh()
        history_persist.maybe_schedule_refresh()
        self._clear_stale_update_cache()
        if self._auto_check_schedule.try_begin(time.time()):
            self._run_auto_update_check()

    def on_loaded(self) -> None:
        loaded_panel_id = self.active_panel_id
        self._native_ready = True
        if not self.mock:
            self._dispatch_window_mutation(lambda: self._replay_activity(loaded_panel_id))
        self._sync_quota_label()
        if not self.visible:
            self._dispatch_window_mutation(self._sync_webview2_visibility)
        self._sync_panel_background(loaded_panel_id)
        # pywebview's resize()/move() call SetWindowPos with SWP_SHOWWINDOW,
        # so placing the window while it is hidden would drag the bare panel
        # onto the screen. Placement happens in show_panel() instead; here it
        # only re-applies after a visible panel switch reloads the document.
        if self.visible and not self.stopping.is_set():
            self._place_window()
            self.inject_state(force=True)
            if self._awaiting_panel_state:
                self._invalidate_switched_panel_height(loaded_panel_id)
            # A panel reload can recreate its taskbar button. Reapply the
            # latest value once the visible native window has loaded.
            self._update_taskbar_progress(self._tray_percent())
        elif self._awaiting_panel_state:
            self.inject_state(force=True)
            self._invalidate_switched_panel_height(loaded_panel_id)

    def _sync_panel_background(self, loaded_panel_id: str) -> None:
        try:
            background = self.window.evaluate_js(
                r"""(() => {
                    const body = getComputedStyle(document.body);
                    const html = getComputedStyle(document.documentElement);
                    const rgb = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/;
                    const match = rgb.exec(body.backgroundColor) || rgb.exec(html.backgroundColor)
                        || rgb.exec(body.backgroundImage.match(/rgb\([^)]*\)/g)?.at(-1) ?? "");
                    return match ? "#" + match.slice(1).map(
                        value => Number(value).toString(16).padStart(2, "0")
                    ).join("") : null;
                })()"""
            )
        except Exception:
            logger.debug("Unable to read panel background", exc_info=True)
            background = None

        def apply() -> None:
            if loaded_panel_id != self.active_panel_id:
                return
            try:
                drawing = importlib.import_module("System.Drawing")
                native = self.window.native
                color = drawing.ColorTranslator.FromHtml(background or _system_background_color())
                native.BackColor = color
                native.browser.webview.DefaultBackgroundColor = color
            except Exception:
                logger.debug("Unable to set panel background", exc_info=True)

        self._dispatch_window_mutation(apply)
        save_panel_background(loaded_panel_id, background)

    def _invalidate_switched_panel_height(self, loaded_panel_id: str) -> None:
        # pywebview runs this handler on its own thread, so the next switch can
        # start before it ends. That switch's own load event clears the flag.
        if self.active_panel_id != loaded_panel_id:
            return
        self._awaiting_panel_state = False
        self.window.evaluate_js(
            "window.usageInvalidateContentHeight && window.usageInvalidateContentHeight()"
        )

    @staticmethod
    def _screen_rectangle(value: object) -> tuple[int, int, int, int] | None:
        """Return a pywebview/WinForms rectangle as logical left/top/right/bottom."""
        left = getattr(value, "Left", getattr(value, "x", None))
        top = getattr(value, "Top", getattr(value, "y", None))
        right = getattr(value, "Right", None)
        bottom = getattr(value, "Bottom", None)
        if right is None:
            width = getattr(value, "Width", getattr(value, "width", None))
            right = (
                left + width
                if isinstance(left, int | float) and isinstance(width, int | float)
                else None
            )
        if bottom is None:
            height = getattr(value, "Height", getattr(value, "height", None))
            bottom = (
                top + height
                if isinstance(top, int | float) and isinstance(height, int | float)
                else None
            )
        coordinates = (left, top, right, bottom)
        if any(isinstance(item, bool) or not isinstance(item, int | float) for item in coordinates):
            return None
        assert isinstance(left, int | float)
        assert isinstance(top, int | float)
        assert isinstance(right, int | float)
        assert isinstance(bottom, int | float)
        return (int(left), int(top), int(right), int(bottom))

    def _logical_screens(
        self,
    ) -> list[tuple[tuple[int, int, int, int], tuple[int, int, int, int]]]:
        """Return pywebview screen bounds and work areas, all in logical pixels."""
        try:
            webview = importlib.import_module("webview")
            screens = webview.screens
        except Exception:
            return []

        result = []
        for screen in screens:
            bounds = self._screen_rectangle(screen)
            work_area = self._screen_rectangle(getattr(screen, "frame", None)) or bounds
            if bounds is not None and work_area is not None:
                result.append((bounds, work_area, getattr(screen, "scale", None)))

        primary = next(
            (
                screen
                for screen in result
                if screen[0][0] <= 0 < screen[0][2] and screen[0][1] <= 0 < screen[0][3]
            ),
            result[0] if result else None,
        )
        window_scale = self._content_scale()
        if (
            primary is not None
            and primary[2] == 1.0
            and window_scale is not None
            and window_scale != 1.0
        ):
            # pywebview 6.2.1 WinForms reports physical pixels while labeling scale as 1.
            def scale_rectangle(
                rectangle: tuple[int, int, int, int],
            ) -> tuple[int, int, int, int]:
                return (
                    int(round(rectangle[0] / window_scale)),
                    int(round(rectangle[1] / window_scale)),
                    int(round(rectangle[2] / window_scale)),
                    int(round(rectangle[3] / window_scale)),
                )

            return [
                (
                    scale_rectangle(bounds),
                    scale_rectangle(work_area),
                )
                for bounds, work_area, _scale in result
            ]
        return [(bounds, work_area) for bounds, work_area, _scale in result]

    def _window_dpi_scale(self) -> float | None:
        if os.name != "nt":
            return None
        try:
            user32 = _user32
            native = self.window.native
            handle = native.Handle
            to_int64 = getattr(handle, "ToInt64", None)
            hwnd = to_int64() if callable(to_int64) else int(handle)
            dpi = int(user32.GetDpiForWindow(hwnd))
        except Exception:
            try:
                dpi = int(user32.GetDpiForSystem())
            except Exception:
                return None
        return dpi / 96.0 if dpi > 0 else None

    def _content_scale(self) -> float | None:
        """Physical pixels per CSS pixel that the panel page is really rendered at.

        Windows' "Text size" accessibility setting multiplies WebView2's device
        pixel ratio on top of the display scale (125% x 109% = 1.3625), and
        GetDpiForWindow does not include it. A window sized with the display
        scale alone ends up shorter than its content and shows a scrollbar, so
        every CSS <-> physical conversion uses the ratio the page reports and
        falls back to the display scale until it has reported one.
        """
        display_scale = self._window_dpi_scale()
        if self._page_scale is None:
            return display_scale
        page_scale, reported_display_scale = self._page_scale
        # The display scale can change before WebView2 reports its new DPR.
        if reported_display_scale and display_scale:
            return page_scale * display_scale / reported_display_scale
        return page_scale

    def _apply_page_scale(self, value: object) -> None:
        if isinstance(value, bool) or not isinstance(value, int | float):
            return
        scale = float(value)
        if math.isfinite(scale) and 0.5 <= scale <= 8.0:
            changed = self._page_scale is not None and self._page_scale[0] != scale
            self._page_scale = scale, self._window_dpi_scale()
            if changed:
                self._scale_settles_at = (
                    time.monotonic() + WORK_AREA_RECHECK_SECONDS * WORK_AREA_RECHECKS
                )
                self._recheck_work_area()

    def _recheck_work_area(self, checks: int = WORK_AREA_RECHECKS) -> None:
        """Place the panel again if the taskbar resizes after the page changed scale."""

        def check() -> None:
            if self.stopping.is_set():
                return
            if self.visible:
                target = self._placement_target(False, self._content_scale() or 1.0)
                if target is not None and target[1] != self._placed_work_area:
                    self._place_window()
            if checks > 1:
                self._recheck_work_area(checks - 1)

        timer = threading.Timer(WORK_AREA_RECHECK_SECONDS, check)
        timer.daemon = True
        timer.start()

    def _pywebview_scale_ratio(self) -> float:
        """Correction for pywebview's resize()/move(), which apply the display scale."""
        content = self._content_scale()
        display = self._window_dpi_scale()
        if content is None or display is None or display <= 0:
            return 1.0
        return content / display

    def _apply_geometry_without_showing(self, width: int, height: int, x: float, y: float) -> bool:
        if os.name != "nt" or self.window is None:
            return False
        scale = self._content_scale()
        if scale is None:
            return False
        try:
            user32 = _user32
            native = self.window.native
            handle = native.Handle
            to_int64 = getattr(handle, "ToInt64", None)
            hwnd = to_int64() if callable(to_int64) else int(handle)
            return bool(
                user32.SetWindowPos(
                    hwnd,
                    None,
                    int(round(x * scale)),
                    int(round(y * scale)),
                    int(round(width * scale)),
                    int(round(height * scale)),
                    0x0014,
                )
            )
        except Exception:
            return False

    def _working_area(self) -> tuple[int, int, int, int] | None:
        """Return the primary monitor work area in pywebview logical pixels."""
        screens = self._logical_screens()
        for bounds, work_area in screens:
            left, top, right, bottom = bounds
            if left <= 0 < right and top <= 0 < bottom:
                return work_area
        return screens[0][1] if screens else None

    def _native_work_area_for_point(
        self, point: tuple[int, int] | None
    ) -> tuple[int, int, int, int] | None:
        """Read the target monitor's physical work area independently of pywebview."""
        if os.name != "nt" or self.window is None:
            return None
        scale = self._content_scale()
        if scale is None:
            return None

        class _Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class _Rect(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        class _MonitorInfo(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_ulong),
                ("monitor", _Rect),
                ("work", _Rect),
                ("flags", ctypes.c_ulong),
            ]

        try:
            library_name = "windll"
            windll: Any = getattr(ctypes, library_name)
            user32 = windll.user32
            user32.MonitorFromPoint.argtypes = [_Point, ctypes.c_uint]
            user32.MonitorFromPoint.restype = ctypes.c_void_p
            user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.MonitorFromWindow.restype = ctypes.c_void_p
            user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_MonitorInfo)]
            if point is None:
                handle = self.window.native.Handle
                to_int64 = getattr(handle, "ToInt64", None)
                hwnd = to_int64() if callable(to_int64) else int(handle)
                monitor = user32.MonitorFromWindow(hwnd, 2)
            else:
                physical = _Point(int(round(point[0] * scale)), int(round(point[1] * scale)))
                monitor = user32.MonitorFromPoint(physical, 2)
            info = _MonitorInfo()
            info.size = ctypes.sizeof(info)
            if not monitor or not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return None
            work = info.work
            return (
                int(round(work.left / scale)),
                int(round(work.top / scale)),
                int(round(work.right / scale)),
                int(round(work.bottom / scale)),
            )
        except Exception:
            logger.debug("Unable to read native monitor work area", exc_info=True)
            return None

    def _work_area_for_point(
        self, point: tuple[int, int] | None
    ) -> tuple[int, int, int, int] | None:
        """Logical work area of the pywebview monitor nearest ``point``."""
        if point is None:
            return self._working_area()
        screens = self._logical_screens()
        if not screens:
            return None
        for bounds, work_area in screens:
            left, top, right, bottom = bounds
            if left <= point[0] < right and top <= point[1] < bottom:
                return work_area

        def distance(bounds: tuple[int, int, int, int]) -> int:
            left, top, right, bottom = bounds
            dx = max(left - point[0], 0, point[0] - (right - 1))
            dy = max(top - point[1], 0, point[1] - (bottom - 1))
            return dx * dx + dy * dy

        return min(screens, key=lambda screen: distance(screen[0]))[1]

    def _saved_window_position(self) -> tuple[tuple[int, int] | None, int | None]:
        value = _load_preferences().get("usage.windowPosition")
        if not isinstance(value, dict):
            return None, None
        x, y, right = value.get("x"), value.get("y"), value.get("right")
        if isinstance(x, bool) or isinstance(y, bool):
            return None, None
        if not isinstance(x, int | float) or not isinstance(y, int | float):
            return None, None
        if not math.isfinite(x) or not math.isfinite(y):
            return None, None
        if type(right) is not int or right <= x:
            right = None
        return (round(x), round(y)), right

    def _current_window_position(self) -> tuple[int, int] | None:
        if self.window is None:
            return None
        try:
            x, y = self.window.x, self.window.y
        except (AttributeError, TypeError, ValueError):
            return None
        if isinstance(x, bool) or isinstance(y, bool):
            return None
        if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
            return None
        return (int(x), int(y))

    def _physical_window_position(self) -> tuple[int, int] | None:
        if self.window is None:
            return None
        try:
            native = self.window.native
            x, y = native.Left, native.Top
        except Exception:
            x = y = None
        if (
            not isinstance(x, bool)
            and not isinstance(y, bool)
            and isinstance(x, int | float)
            and isinstance(y, int | float)
        ):
            return (int(round(x)), int(round(y)))
        position = self._current_window_position()
        if position is None:
            return None
        scale = self._content_scale() or 1.0
        return (int(round(position[0] * scale)), int(round(position[1] * scale)))

    @staticmethod
    def _clamp_window_position(
        position: tuple[float, int], work_area: tuple[int, int, int, int], width: float, height: int
    ) -> tuple[float, float]:
        left, top, right, bottom = work_area
        return (
            min(max(position[0], left + 12), max(left + 12, right - width - 12)),
            min(max(position[1], top + 12), max(top + 12, bottom - height - 12)),
        )

    @staticmethod
    def _default_window_position(
        work_area: tuple[int, int, int, int], width: int, height: int
    ) -> tuple[int, int]:
        left, top, right, bottom = work_area
        return (max(left + 12, right - width - 12), max(top + 12, bottom - height - 12))

    def _placement_work_area(
        self, point: tuple[int, int] | None
    ) -> tuple[int, int, int, int] | None:
        return (
            self._native_work_area_for_point(point)
            or self._work_area_for_point(point)
            or self._working_area()
        )

    def _dragged_right_edge(
        self, position: tuple[int, int], work_area: tuple[int, int, int, int], scale: float
    ) -> int | None:
        width = getattr(getattr(self.window, "native", None), "Width", 0)
        if type(width) is int and width > 0:
            return self._nearer_right_edge(position[0], width, work_area, scale)
        return None

    @staticmethod
    def _nearer_right_edge(
        x: int, width: int, work_area: tuple[int, int, int, int], scale: float
    ) -> int | None:
        right_edge = x + width
        if round(work_area[2] * scale) - right_edge < x - round(work_area[0] * scale):
            return right_edge
        return None

    def _placement_target(
        self, force_default: bool, scale: float
    ) -> tuple[tuple[int, int] | None, tuple[int, int, int, int], int | None] | None:
        dragged = False
        if force_default:
            anchor, right_edge = None, None
        elif self._positioned_this_show:
            # Keep the desired anchor so a temporary clamp does not cause drift.
            anchor, right_edge = self._unclamped_physical_position(), self._right_edge
            if anchor is None:
                anchor, right_edge = self._physical_window_position(), None
                dragged = True
        else:
            anchor, right_edge = self._saved_window_position()
        monitor_position = (
            self._placed_position if self._positioned_this_show and not dragged else anchor
        )
        point = (
            (round(monitor_position[0] / scale), round(monitor_position[1] / scale))
            if not force_default and monitor_position is not None
            else None
        )
        work_area = self._placement_work_area(point)
        if work_area is None:
            return None
        if dragged and anchor is not None:
            right_edge = self._dragged_right_edge(anchor, work_area, scale)
        return anchor, work_area, right_edge

    def _place_window(self, *, force_default: bool = False) -> None:
        placement_scale = self._content_scale() or 1.0
        placement = self._placement_target(force_default, placement_scale)
        work_area = placement[1] if placement is not None else None
        maximum = (
            float(work_area[3] - work_area[1] - 24)
            if work_area is not None
            else float(PANEL_HEIGHTS[self.active_panel_id])
        )
        natural_height = self.panel_height()
        # Legibility is measured in physical pixels: CSS zoom times the rendered scale.
        minimum_scale = MIN_PANEL_SCALE / placement_scale
        scale = fit_scale(natural_height, maximum, minimum_scale)
        scroll = natural_height * minimum_scale > maximum
        zoom_applied = self._apply_panel_zoom(scale, scroll=scroll)
        if scale < 1.0 and not zoom_applied:
            return

        def place() -> None:
            self._place_window_on_ui_thread(
                force_default=force_default, zoom_work_area=work_area, zoom_scale=placement_scale
            )

        self._dispatch_window_mutation(place)

    def _place_window_on_ui_thread(
        self,
        *,
        force_default: bool = False,
        zoom_work_area: tuple[int, int, int, int] | None = None,
        zoom_scale: float | None = None,
    ) -> None:
        if self.window is None or self.stopping.is_set():
            return
        content_scale = self._content_scale()
        placement_scale = content_scale or 1.0
        placement = self._placement_target(force_default, placement_scale)
        if placement is None:
            return
        anchor, work_area, right_edge = placement
        self._placed_work_area = work_area
        _, top, right, bottom = work_area
        maximum = float(bottom - top - 24)
        natural_height = self.panel_height()
        minimum_scale = MIN_PANEL_SCALE / placement_scale
        fitted_width, fitted_height, scale = fit_panel_size(
            PANEL_WIDTH, natural_height, maximum, minimum_scale
        )
        if zoom_scale is not None and (
            zoom_work_area != work_area or zoom_scale != placement_scale
        ):
            scroll = natural_height * minimum_scale > maximum
            if not self._apply_panel_zoom(scale, scroll=scroll, on_ui_thread=True) and scale < 1.0:
                return
        width = min(round(fitted_width), max(0, right - work_area[0] - 24))
        height = min(int(round(fitted_height)), max(0, bottom - top - 24))
        physical_width = round(width * placement_scale)
        if anchor is None:
            default_x, default_y = self._default_window_position(work_area, width, height)
            anchor = (round(default_x * placement_scale), round(default_y * placement_scale))
            right_edge = round((right - 12) * placement_scale)
        elif right_edge is None and (not self._positioned_this_show or self._right_edge_pending):
            # Legacy preferences only have the physical left/top saved. Use the
            # first fitted width to choose an edge while restoring those coordinates.
            # Until the page reports its height, that width comes from a high guess.
            self._right_edge_pending = self._content_height is None
            if not self._right_edge_pending:
                right_edge = self._nearer_right_edge(
                    anchor[0], physical_width, work_area, placement_scale
                )
        if right_edge is not None:
            anchor = (right_edge - physical_width, anchor[1])
        x, y = self._clamp_window_position(
            (anchor[0] / placement_scale, round(anchor[1] / placement_scale)),
            work_area,
            physical_width / placement_scale,
            height,
        )
        logger.debug(
            "Panel placement work_area=%s content_scale=%s display_scale=%s "
            "natural_height=%s fit_scale=%s x=%s y=%s width=%s height=%s",
            work_area,
            content_scale,
            self._window_dpi_scale(),
            natural_height,
            scale,
            x,
            y,
            width,
            height,
        )
        try:
            native = self.window.native
            current_geometry = (native.Left, native.Top, native.Width, native.Height)
        except Exception:
            current_geometry = None
        if (
            current_geometry is not None
            and all(
                not isinstance(value, bool) and isinstance(value, int | float)
                for value in current_geometry
            )
            and content_scale is not None
        ):
            target_geometry = tuple(
                int(round(value * content_scale)) for value in (x, y, width, height)
            )
            if tuple(int(round(value)) for value in current_geometry) == target_geometry:
                self._positioned_this_show = True
                self._remember_placement(anchor, right_edge)
                self.panel_picker.reposition()
                return
        # pywebview's resize()/move() activate the window. The page then reports focus
        # while another app is in front, and its idle timer never starts.
        if not self._apply_geometry_without_showing(width, height, x, y):
            # pywebview multiplies by the display scale itself; pass values that
            # land on the same physical pixels the page is rendered at.
            ratio = self._pywebview_scale_ratio()
            self.window.resize(int(round(width * ratio)), int(round(height * ratio)))
            self.window.move(int(round(x * ratio)), int(round(y * ratio)))
        self._positioned_this_show = True
        self._remember_placement(anchor, right_edge)
        self.panel_picker.reposition()

    def _remember_placement(self, position: tuple[int, int], right_edge: int | None) -> None:
        """Record where the panel was wanted and where the window really landed."""
        self._pre_clamp_anchor = position
        self._right_edge = right_edge
        self._placed_position = self._physical_window_position()

    def _unclamped_physical_position(self) -> tuple[int, int] | None:
        """The wanted position, unless the window has moved since it was placed."""
        if self._placed_position is None:
            return None
        position = self._physical_window_position()
        if position != self._placed_position and not self._pushed_by_taskbar(position):
            return None
        return self._pre_clamp_anchor

    def _pushed_by_taskbar(self, position: tuple[int, int] | None) -> bool:
        """Windows lifts the panel straight up when the taskbar grows after a scale change."""
        return (
            position is not None
            and self._placed_position is not None
            and time.monotonic() < self._scale_settles_at
            and position[0] == self._placed_position[0]
            and position[1] < self._placed_position[1]
        )

    def _dispatch_window_mutation(self, mutation: Callable[[], None]) -> None:
        """Serialize geometry mutations onto the native WinForms UI thread."""
        if self.stopping.is_set():
            return
        with self._window_mutation_lock:
            self._window_mutations.append(mutation)
            if self._window_mutation_scheduled:
                return
            self._window_mutation_scheduled = True

        if self._schedule_window_mutation_drain():
            return
        with self._window_mutation_lock:
            self._window_mutation_scheduled = False

    def _schedule_window_mutation_drain(self) -> bool:
        window = self.window
        if window is None:
            return False
        native = window.native
        if native is None:
            # The tray can receive a click before pywebview has created its Form.
            # Leave the work queued; on_loaded() will schedule another drain.
            return False
        try:
            if native.InvokeRequired:
                system = importlib.import_module("System")
                native.BeginInvoke(system.Action(self._drain_window_mutations))
            else:
                self._drain_window_mutations()
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Failed to dispatch window mutation", exc_info=True)
            return False
        return True

    def _drain_window_mutations(self) -> None:
        while True:
            with self._window_mutation_lock:
                if self.stopping.is_set():
                    self._window_mutations.clear()
                    self._window_mutation_scheduled = False
                    return
                if not self._window_mutations:
                    self._window_mutation_scheduled = False
                    return
                mutation = self._window_mutations.popleft()
            try:
                mutation()
            except Exception:
                if os.environ.get("USAGE_DEBUG") == "1":
                    logger.warning("Window mutation failed", exc_info=True)

    def _save_window_position(self) -> None:
        position = self._unclamped_physical_position()
        right_edge = self._right_edge
        if position is None:
            position = self._physical_window_position()
            if position is None:
                return
            scale = self._content_scale() or 1.0
            point = (round(position[0] / scale), round(position[1] / scale))
            area = self._placement_work_area(point)
            right_edge = self._dragged_right_edge(position, area, scale) if area else None
        saved = {"x": position[0], "y": position[1]}
        if right_edge is not None:
            saved["right"] = right_edge
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            preferences["usage.windowPosition"] = saved
            _save_preferences(preferences)

    def reset_panel_position(self, _icon: Any = None, _item: Any = None) -> None:
        if self.stopping.is_set():
            return
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            preferences.pop("usage.windowPosition", None)
            _save_preferences(preferences)
        if self.visible:
            self._place_window(force_default=True)

    def _poll_loop(self) -> None:
        current_thread = threading.current_thread()
        self._poll_thread = current_thread
        last_refresh = time.time()
        fast = self._poll_fast()
        try:
            # Wake every interval even while hidden, so a countdown or panel that
            # appears mid-wait refreshes promptly instead of after the slow interval.
            # A countdown that just ended still gets one refresh to clear its label.
            while not self.stopping.wait(self.interval):
                now = time.time()
                was_fast, fast = fast, self._poll_fast()
                if not (fast or was_fast) and 0 <= now - last_refresh < SLOW_POLL_INTERVAL_S:
                    continue
                last_refresh = now
                self.refresh()
                self._clear_stale_update_cache()
                if self._auto_check_schedule.try_begin(time.time()):
                    threading.Thread(target=self._run_auto_update_check, daemon=True).start()
        finally:
            if self._poll_thread is current_thread:
                self._poll_thread = None

    def _poll_fast(self) -> bool:
        if self.visible:
            return True
        if not self.quota_label_enabled:
            return False
        now = time.time()
        state = self.latest_state
        return any(
            provider_countdown(state, provider, now) is not None
            for provider in load_label_providers(self.tray_provider)
        )

    def _ensure_windows_watcher(self) -> None:
        if self.mock or self.stopping.is_set():
            return
        with self._watcher_lock:
            if self._windows_watcher is not None or self.stopping.is_set():
                return
            watcher = setup_windows_watcher(self._refresh_from_file_event)
            if watcher is not None:
                self._windows_watcher = watcher
                self._history_source_tracker.set_incremental_enabled(True)

    def _refresh_from_file_event(self, changes: WindowsFileEventChanges) -> None:
        self._history_source_tracker.record_changes(
            set(changes.paths),
            needs_full_scan=changes.needs_full_scan,
        )
        refresh_now = False
        timer_to_start: threading.Timer | None = None
        with self._file_event_lock:
            if self.stopping.is_set():
                return
            now = time.monotonic()
            decision = menubar_state.file_event_refresh_decision(
                now,
                self._last_file_event_refresh_started_at,
                self._file_event_refresh_timer is not None,
            )
            if decision.refresh_now:
                self._last_file_event_refresh_started_at = now
                refresh_now = True
            elif decision.trailing_delay is not None:
                timer_to_start = threading.Timer(
                    decision.trailing_delay,
                    self._refresh_from_trailing_file_event,
                )
                timer_to_start.daemon = True
                self._file_event_refresh_timer = timer_to_start
        if timer_to_start is not None:
            timer_to_start.start()
        if refresh_now:
            self.refresh()

    def _refresh_from_trailing_file_event(self) -> None:
        with self._file_event_lock:
            self._file_event_refresh_timer = None
            if self.stopping.is_set():
                return
            self._last_file_event_refresh_started_at = time.monotonic()
        self.refresh()

    def refresh_manual(self) -> None:
        with self.refresh_lock:
            if self.stopping.is_set():
                return
            queued = self._refresh_in_flight
            manual_refresh.begin(self.latest_state, queued=queued)
            if queued:
                self._refresh_queued = True
        try:
            if self.visible:
                self.inject_state()
        finally:
            if not queued:
                self.refresh()

    def refresh(self, *, allow_agy_cli: bool = False) -> None:
        with self.refresh_lock:
            if self.stopping.is_set():
                return
            self._agy_cli_requested |= allow_agy_cli
            if self._refresh_in_flight:
                self._refresh_queued = True
                return
            self._refresh_in_flight = True
            self._refresh_thread = threading.Thread(
                target=self._refresh_worker,
                name="usage-refresh",
                daemon=True,
            )
            self._refresh_thread.start()

    def _refresh_worker(self) -> None:
        self._ensure_windows_watcher()
        debug_timing = os.environ.get("USAGE_DEBUG") == "1"

        def measure(stage: str, started_at: float) -> None:
            if debug_timing:
                elapsed_ms = (time.monotonic() - started_at) * 1000
                logger.debug("refresh_timing stage=%s elapsed_ms=%.1f", stage, elapsed_ms)

        while True:
            try:
                with self.refresh_lock:
                    self.latest_state.refresh_phase = "refreshing"
                    force_codex = manual_refresh.codex_probe_due(self.latest_state)
                    allow_agy_cli, self._agy_cli_requested = self._agy_cli_requested, False
                if self.visible and self.active_panel_id == "basketball":
                    try:
                        self.inject_state()
                    except Exception:
                        logger.warning("Windows tray refresh status update failed", exc_info=True)
                notices = reset_notifications.ResetNoticeBatch()
                state = self._build_state(
                    measure=measure,
                    debug_timing=debug_timing,
                    notices=notices,
                    force_codex=force_codex,
                    allow_agy_cli=allow_agy_cli,
                )
                with self.refresh_lock:
                    menubar_agy.reselect_refresh_group(state, self.burn_rate_trackers)
                    self.latest_state = manual_refresh.finish(
                        self.latest_state, state, queued=self._refresh_queued
                    )
                if not self.mock:
                    quota_snapshot.write_snapshot()
                    history = self._cached_history
                    model_registry.update(entries=history.entries if history else None)
                self._process_quota_notifications(self.latest_state)
                self._queue_reset_notifications(notices.ready())
                started_at = time.monotonic() if debug_timing else 0.0
                self._update_tray()
                measure("update_tray", started_at)
                if self.visible:
                    started_at = time.monotonic() if debug_timing else 0.0
                    self.inject_state()
                    measure("inject_state", started_at)
            except Exception:
                with self.refresh_lock:
                    manual_refresh.finish(
                        self.latest_state, self.latest_state, queued=self._refresh_queued
                    )
                if self.visible:
                    try:
                        self.inject_state()
                    except Exception:
                        logger.warning("Windows tray refresh status update failed", exc_info=True)
                if os.environ.get("USAGE_DEBUG") == "1":
                    logger.warning("Windows tray refresh failed", exc_info=True)

            with self.refresh_lock:
                if self._refresh_queued and not self.stopping.is_set():
                    self._refresh_queued = False
                    continue
                self._refresh_queued = False
                self._refresh_in_flight = False
                self._refresh_thread = None
                return

    def _queue_reset_notifications(self, notices: list[reset_notifications.ResetNotice]) -> None:
        if notices:
            with reset_notifications.ignore_errors("Windows dispatch"):
                self._dispatch_window_mutation(
                    lambda: reset_notifications.deliver_with_result(
                        notices, self.language, self._send_reset_quota_message
                    )
                )

    def _load_entries(self, scan: menubar_state.HistorySourceScan) -> _RefreshData:
        if self.mock:
            return _RefreshData([], None)
        entries: list[UsageEntry] = []
        error_key = None
        try:
            entries.extend(load_entries(hours_back=0, jsonl_paths=scan.claude_paths))
        except OSError:
            error_key = "history_load_error_file"
        except (ValueError, KeyError, TypeError):
            error_key = "history_load_error_parse"
        try:
            entries.extend(codex_loader.load_entries(hours_back=0, jsonl_paths=scan.codex_paths))
        except OSError:
            error_key = "history_load_error_file"
        except (ValueError, KeyError, TypeError):
            error_key = "history_load_error_parse"
        try:
            entries.extend(grok_loader.load_entries(hours_back=0))
            entries.extend(muse_loader.load_entries(hours_back=0))
        except OSError:
            error_key = "history_load_error_file"
        except (ValueError, KeyError, TypeError):
            error_key = "history_load_error_parse"
        return _RefreshData(entries, error_key)

    def _history_source_scan(self) -> menubar_state.HistorySourceScan:
        """Avoid recursively statting every session JSONL on each tray tick."""
        if self._windows_watcher is not None:
            return self._history_source_tracker.scan()
        now = time.monotonic()
        if (
            self._history_scan is not None
            and self._history_scan_at is not None
            and now - self._history_scan_at < HISTORY_SCAN_CACHE_SECONDS
        ):
            return self._history_scan
        self._history_scan = menubar_state.history_source_scan()
        self._history_scan_at = now
        return self._history_scan

    def _build_state(
        self,
        *,
        measure: Any = lambda _stage, _started_at: None,
        debug_timing: bool = False,
        notices: reset_notifications.ResetNoticeBatch | None = None,
        force_codex: bool = False,
        allow_agy_cli: bool = False,
    ) -> menubar_state.PopoverState:
        started_at = time.monotonic() if debug_timing else 0.0
        reading = codex_reset_credits.load(force=True) if force_codex and not self.mock else None
        scan = self._history_source_scan()
        codex_rows, _codex_pct, _model, codex_stale, codex_credits = menubar_state.codex_rows(
            mock=self.mock,
            language=self.language,
            burn_rate_trackers=self.burn_rate_trackers,
            jsonl_candidates=scan.codex_rate_limit_candidates,
        )
        if not self.mock:
            try:
                codex_rows = reset_notes.update_codex_rows(
                    codex_rows,
                    self.language,
                    stale=codex_stale is not None,
                    notices=notices,
                    reading=reading,
                )
            except Exception:
                if os.environ.get("USAGE_DEBUG") == "1":
                    logger.warning("Codex reset notes refresh failed", exc_info=True)
        measure("codex_load", started_at)
        started_at = time.monotonic() if debug_timing else 0.0
        agy_result = menubar_agy.load_refresh_result(
            self.language,
            self.burn_rate_trackers,
            allow_cli=allow_agy_cli and not self.mock,
            manual_refresh=force_codex and not self.mock,
        )
        agy = agy_result.projection or menubar_agy.fallback_projection(self.language)
        measure("agy_load", started_at)
        started_at = time.monotonic() if debug_timing else 0.0
        grok_result = menubar_grok.load_refresh_result(self.language)
        grok = grok_result.projection or menubar_grok.fallback_projection(self.language)
        measure("grok_load", started_at)
        muse_result = menubar_muse.load_refresh_result(
            self.language, allow_paid_probe=not _hide_muse_enabled()
        )
        muse = muse_result.projection or menubar_muse.fallback_projection(self.language)
        started_at = time.monotonic() if debug_timing else 0.0
        local_date = datetime.now().astimezone().date()
        if self._history_cache_date != local_date or menubar_state.history_cache_needs_reload(
            self._history_fingerprint,
            scan.fingerprint,
            has_cached_result=(
                self._cached_history is not None and self._cached_projects is not None
            ),
        ):
            self._cached_history = self._load_entries(scan)
            self._cached_projects = (
                _mock_projects()
                if self.mock
                else menubar_state.project_rows_for_windows(self._cached_history.entries)
            )
            # A load error may be transient (e.g. a file locked mid-write); keep the
            # fingerprint unset so the next poll retries instead of pinning the error.
            self._history_fingerprint = (
                scan.fingerprint if self._cached_history.history_error_key is None else None
            )
            self._history_cache_date = local_date
        history = self._cached_history
        projects = self._cached_projects
        assert history is not None and projects is not None
        measure("history_load", started_at)
        started_at = time.monotonic() if debug_timing else 0.0
        outcome = asyncio.run(self._fetch())
        measure("fetch", started_at)
        service_statuses = self._service_statuses()
        if outcome.snapshot is not None:
            window_keeper.maybe_ping(
                outcome.snapshot.current_reset_at,
                outcome.snapshot.current_percent,
                outcome.snapshot.data_source,
                self.mock,
            )
        agy_window_keeper.maybe_ping(agy_result, self.mock)
        codex_window_keeper.maybe_ping(self.mock)
        from quota.keeper_outcome import notify_failures

        def send_keeper_notification(title: str, body: str) -> None:
            if self.icon is not None:
                self.icon.notify(body, title)

        notify_failures(
            self.language, _quota_notifications_enabled(), self.mock, send_keeper_notification
        )
        hide_claude = _hide_claude_enabled()
        state = menubar_state.build_popover_state(
            outcome=outcome,
            codex_rows=codex_rows,
            agy_rows=(agy.session, agy.weekly),
            agy_group_name=agy.group_name,
            agy_group_switchable=agy.group_switchable,
            agy_weekly_only=agy.weekly_only,
            grok_row=grok.weekly,
            muse_rows=(muse.session, muse.weekly),
            muse_stale=muse.stale,
            hide_muse=muse_result.hide_muse or _hide_muse_enabled(),
            projects=projects[0],
            projects_yesterday=projects[1],
            projects_7d=projects[2],
            projects_30d=projects[3],
            projects_all=projects[4],
            language=self.language,
            group=self.tracker.group(history.entries),
            burn_rate_trackers=self.burn_rate_trackers,
            today_total=(
                menubar_state.PeriodTotal(tokens=50_193_442, cost=45.20)
                if self.mock
                else _today_total(history.entries)
            ),
            yesterday_total=(
                menubar_state.PeriodTotal(tokens=48_200_000, cost=41.10)
                if self.mock
                else _yesterday_total(history.entries)
            ),
            show_install_button=menubar_refresh.should_show_install_button(
                hide_claude, outcome.state
            ),
            hide_claude=hide_claude,
            hide_codex=_hide_codex_enabled(),
            hide_agy=agy_result.hide_agy or _hide_agy_enabled(),
            hide_grok=grok_result.hide_grok or _hide_grok_enabled(),
            codex_stale=codex_stale,
            codex_credits=codex_credits,
            agy_stale=agy.stale,
            grok_stale=grok.stale,
            card_order=_quota_card_order(),
            history_error=menubar_state.history_load_error_state(
                history.history_error_key, self.language
            ),
            service_statuses=service_statuses,
        )
        state.agy_quota = agy_result.quota
        if not self.mock:
            try:
                reset_notes.apply_other_notes(
                    state, outcome.snapshot, agy_result, notices, claude_account=outcome.account
                )
            except Exception:
                if os.environ.get("USAGE_DEBUG") == "1":
                    logger.warning("Claude and agy reset notes refresh failed", exc_info=True)
        return state

    def _service_statuses(self) -> tuple[service_status.ServiceStatus, ...]:
        statuses: list[service_status.ServiceStatus] = []
        for config in (service_status.CLAUDE_STATUS, service_status.CODEX_STATUS):
            try:
                statuses.append(service_status.get_service_status(config))
            except Exception:
                if os.environ.get("USAGE_DEBUG") == "1":
                    logger.warning(
                        "Windows %s service status refresh failed",
                        config.service_name,
                        exc_info=True,
                    )
        if not self.mock:
            service_status.write_snapshot(statuses)
        return tuple(statuses)

    async def _fetch(self) -> Any:
        return await self.usage_client.fetch_once()

    def _tray_percent(self) -> float | None:
        return provider_percent(self.latest_state, self.tray_provider)

    def _label_cell(self, provider: str) -> tuple[str, float | None]:
        percent = provider_percent(self.latest_state, provider)
        text, _color = tray_icon_style(percent, self.tray_value_mode)
        key = (
            "quota_label_unknown"
            if percent is None
            else "quota_label_used_format"
            if self.tray_value_mode == "used"
            else "quota_label_format"
        )
        countdown = provider_countdown(self.latest_state, provider, time.time())
        if countdown is not None:
            text, percent, key = countdown, 100.0, "quota_label_countdown"
        name = _t(self.language, f"{provider}_name")
        return _t(self.language, key, provider=name, value=text), percent

    def _update_tray(self) -> None:
        percent = self._tray_percent()
        self._update_taskbar_progress(percent)
        self._sync_quota_label()
        if self.icon is None:
            return
        tooltip = build_tooltip(self.latest_state, self.tray_provider)
        if percent == self._last_tray_percent and tooltip == self._last_tray_tooltip:
            return
        self.icon.icon = (
            draw_app_icon()
            if self.quota_label_enabled
            else draw_tray_icon(percent, self.tray_value_mode)
        )
        self.icon.title = tooltip
        self._last_tray_percent = percent
        self._last_tray_tooltip = tooltip

    def _sync_quota_label(self) -> None:
        if self._native_ready and (self.quota_label_enabled or self.quota_label is not None):
            self._dispatch_window_mutation(self._update_quota_label_on_ui_thread)

    def _update_quota_label_on_ui_thread(self) -> None:
        if self.stopping.is_set():
            return
        if not self.quota_label_enabled:
            if self.quota_label is not None:
                self.quota_label.close()
                self._closing_scan = self.quota_label.obstacles
                self.quota_label = None
            return
        if self.quota_label is None:
            self.quota_label = TaskbarQuotaLabel(self.show_panel, self.show_tray_menu)
        # With no saved selection the label follows Tray Display Source, as before.
        providers = load_label_providers(self.tray_provider)
        first, *more = (self._label_cell(provider) for provider in providers)
        self.quota_label.language = self.language
        self.quota_label.update(
            first[0], first[1], build_tooltip(self.latest_state, self.tray_provider), *more
        )

    def show_tray_menu(self) -> None:
        if not self.stopping.is_set():
            request_tray_menu(self.icon)

    def toggle_quota_label(self, _icon: Any = None, _item: Any = None) -> None:
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            self.quota_label_enabled = not self.quota_label_enabled
            preferences["quota_label_enabled"] = self.quota_label_enabled
            _save_preferences(preferences)
        self._last_tray_tooltip = ""
        self._update_tray()
        if self.icon is not None:
            self.icon.update_menu()

    def _update_taskbar_progress(self, used_percent: float | None) -> None:
        # ITaskbarList3 targets a window's taskbar button, not the pystray icon.
        # This popover has such a button only while its WinForms Form is visible.
        if not self.visible or self.window is None:
            return
        hwnd = _taskbar_window_handle(self.window)
        if hwnd is None:
            return
        completed = 0 if used_percent is None else max(0, min(100, round(used_percent)))
        try:
            _set_taskbar_progress(
                hwnd,
                completed,
                100,
                taskbar_progress_state(used_percent),
            )
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows taskbar progress update failed", exc_info=True)

    def inject_state(self, *, force: bool = False) -> None:
        if self.window is None:
            return
        encoded = json.dumps(
            _state_payload(
                self.latest_state,
                system_accent_color=_system_accent_color(),
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        if not force and encoded == self._last_injected_state:
            return
        self.window.evaluate_js(f"window.usageApplyState({encoded})")
        self._last_injected_state = encoded

    def _replay_activity(self, loaded_panel_id: str) -> None:
        if loaded_panel_id == self.active_panel_id:
            self._activity_ready = True
            self._panel_activity.replay()

    def _push_activity_script(self, script: str) -> None:
        if self._activity_ready and not self.stopping.is_set():
            # Use the asynchronous WebView2 call on the WinForms UI thread.
            self.window.native.browser.webview.ExecuteScriptAsync(script)

    def show_panel(self, _icon: Any = None, _item: Any = None) -> None:
        with self._panel_action_lock:
            self._toggle_panel_visibility()

    def _toggle_panel_visibility(self) -> None:
        if self.stopping.is_set():
            return
        if self.visible:
            self._save_window_position()
            self.visible = False
            self._football_panel_generation = object()
            self._cancel_score_requests()
            self._panel_activity.stop()
            self._positioned_this_show = False
            if self.panel_picker.is_open:
                self._dispatch_window_mutation(self.panel_picker.close)
            self._dispatch_window_mutation(self._return_foreground)
            self.window.hide()
            self._dispatch_window_mutation(self._sync_webview2_visibility)
            return
        self.visible = True
        self._place_window()
        self._dispatch_window_mutation(self._show_panel_on_ui_thread)
        self._update_taskbar_progress(self._tray_percent())
        self.inject_state(force=True)
        self.refresh(allow_agy_cli=True)

    def _sync_webview2_visibility(self) -> None:
        """Run on the UI thread, using the latest requested panel visibility."""
        if not self.visible:
            self._panel_activity.stop()
        if self.window is None:
            return
        try:
            controller = _webview2_controller(self.window.native)
            if controller is not None:
                controller.IsVisible = self.visible
        except Exception:
            logger.debug("Unable to synchronize WebView2 visibility", exc_info=True)

    def _show_panel_on_ui_thread(self) -> None:
        if self.visible and not self.stopping.is_set() and self.window is not None:
            self._sync_webview2_visibility()
            hwnd, own = _foreground_window()
            self._previous_foreground = 0 if own else hwnd
            self.window.show()
            wintray_update.panel_opened(self)
            if not self.mock:
                self._panel_activity.start()

    def _return_foreground(self) -> None:
        """Hiding the active panel would leave the focus on the taskbar label."""
        hwnd, self._previous_foreground = self._previous_foreground, 0
        if (
            hwnd
            and _foreground_window()[1]
            and _user32.IsWindowVisible(hwnd)
            and not _user32.IsIconic(hwnd)
        ):
            _user32.SetForegroundWindow(hwnd)

    def _activate_panel(self) -> None:
        """Show or foreground the existing tray panel without toggling it closed."""
        if self.window is None:
            return
        if not self.visible:
            self.show_panel()
            return
        self.window.show()

    def open_panel_picker(self, _icon: Any = None, _item: Any = None) -> None:
        """Open from the tray after its native menu has dismissed."""
        if self.window is not None and not self.stopping.is_set():
            self._activate_panel()
            self._dispatch_window_mutation(self.panel_picker.open)

    def switch_panel(self, panel_id: str) -> None:
        if panel_id == self.active_panel_id:
            return
        url = _panel_url(self.panel_filename(panel_id))
        self._activity_ready = False
        self._football_panel_generation = object()
        self._cancel_score_requests()
        self.active_panel_id = panel_id
        # Deliberately keep the previous panel's measured height instead of
        # resetting to None: on_loaded() clamps the window to fit before the
        # new panel reports its real height, and PANEL_HEIGHTS' fallback
        # values are near-fullscreen placeholders that would clamp a dragged
        # window's Y position back up to the top of the screen every switch.
        _save_active_panel_id(panel_id)
        first_seen = self.picker_state.mark_seen(panel_id)
        # A panel reload is initialized from ``latest_state`` in ``on_loaded``.
        # Card order is changed directly by the JS bridge, outside the refresh
        # worker, so refresh this field from the shared preferences before the
        # next theme receives that state.
        self.latest_state.card_order = _quota_card_order()
        self._awaiting_panel_state = True
        self.window.load_url(url)
        if first_seen and PANEL_BY_ID[panel_id].recent and self.icon is not None:
            self.icon.menu = _menu(self)

    def _schedule_panel_navigation(
        self, navigate: Callable[[], None], *, keep_latest: bool = False
    ) -> None:
        with self._panel_navigation_lock:
            if self._switch_pending:
                if keep_latest:
                    self._next_panel_navigation = navigate
                return
            self._switch_pending = True

        def run() -> None:
            current: Callable[[], None] | None = navigate
            while current is not None:
                try:
                    with self._panel_action_lock:
                        previous_panel = self.active_panel_id
                        if not self.stopping.is_set():
                            current()
                    if self.active_panel_id != previous_panel and not self.stopping.is_set():
                        # load_url only starts navigation. Let this document
                        # finish installing its bridge before replacing it.
                        events = getattr(self.window, "events", None)
                        loaded = getattr(events, "loaded", None)
                        if (
                            loaded is not None
                            and not loaded.wait(5)
                            and os.environ.get("USAGE_DEBUG") == "1"
                        ):
                            logger.debug(
                                "Timed out waiting for panel %s to load", self.active_panel_id
                            )
                except Exception:
                    if os.environ.get("USAGE_DEBUG") == "1":
                        logger.debug("Panel navigation failed", exc_info=True)
                finally:
                    with self._panel_navigation_lock:
                        current = self._next_panel_navigation
                        self._next_panel_navigation = None
                        self._switch_pending = current is not None

        # Let the pywebview promise resolve before replacing its document.
        timer = threading.Timer(0.05, run)
        timer.daemon = True
        timer.start()

    def _schedule_panel_switch(self, panel_id: str) -> None:
        if panel_id in PANEL_BY_ID:

            def switch() -> None:
                self.switch_panel(panel_id)
                if self.panel_picker.is_open:
                    self._dispatch_window_mutation(self.panel_picker.update)

            self._schedule_panel_navigation(switch)

    def _panel_menu_data(self) -> list[dict[str, object]]:
        """Return fresh, localized data for the HTML panel menu."""
        panel_id = self.active_panel_id
        teams: list[tuple[str, str]] = []
        if panel_id == "basketball":
            teams = self._basketball_requests.teams(self.language)
        elif panel_id == "world_cup":
            teams = self._football_requests.teams(self.language)
        entries = wintray_menu.entries_for_surface(
            wintray_menu.windows_menu_model(
                panel_id,
                teams,
                auto_updating=_auto_update_enabled() and self_update.installed_bundle() is not None,
            ),
            wintray_menu.PANEL,
        )
        return [_panel_menu_entry(self, entry) for entry in entries]

    def toggle_login(self, _icon: Any = None, _item: Any = None) -> None:
        try:
            win_login_item.disable() if win_login_item.is_enabled() else win_login_item.enable()
        except OSError as exc:
            self._notify(_t(self.language, "launch_at_login_failed", error=str(exc)))

    def open_blog(self, _icon: Any = None, _item: Any = None) -> None:
        webbrowser.open(blog_url(self.language))

    def report_issue(self, _icon: Any = None, _item: Any = None) -> None:
        from usage_common.issue_report import open_issue_report

        open_issue_report(self.language, self.active_panel_id)

    def toggle_hide_section(self, preference_key: str) -> None:
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            hidden = preferences.get(preference_key) is not True
            preferences[preference_key] = hidden
            _save_preferences(preferences)
        field = preference_key.removesuffix("_section")
        if not hidden and field in {"hide_agy", "hide_grok", "hide_muse"}:
            self._update_tray()
            self.refresh()
            return
        setattr(self.latest_state, field, hidden)
        self._update_tray()
        if self.visible:
            self.inject_state()

    def set_tray_provider(self, provider: object) -> None:
        if not save_tray_provider(provider):
            return
        self.tray_provider = load_tray_provider()
        self._update_tray()
        if self.icon is not None:
            self.icon.update_menu()

    def set_language(self, choice: object) -> None:
        if language_override() is not None or (choice != "auto" and choice not in LANGUAGE_CHOICES):
            return
        save_lang(None if choice == "auto" else str(choice))
        self.language = detect_lang()
        from installer.session_hooks import refresh_resume_sidecar, refresh_terse_sidecar

        refresh_terse_sidecar()
        refresh_resume_sidecar()
        self.latest_state.language = self.language
        if self.panel_picker.is_open:
            self._dispatch_window_mutation(self.panel_picker.update)
        self._sync_quota_label()
        self.inject_state(force=True)
        if self.active_panel_id == "basketball":
            self._handle_score_action("basketball_scores", {})
        self.refresh()
        if self.icon is not None:
            self.icon.menu = _menu(self)

    def toggle_label_provider(self, provider: object) -> None:
        if not toggle_label_provider(provider, self.tray_provider):
            return
        self._sync_quota_label()
        if self.icon is not None:
            self.icon.update_menu()

    def set_tray_value_mode(self, mode: object) -> None:
        if not save_tray_value_mode(mode):
            return
        self.tray_value_mode = load_tray_value_mode()
        # The percent itself is unchanged, so force the icon to redraw.
        self._last_tray_percent = None
        self._last_tray_tooltip = None
        self._update_tray()
        if self.icon is not None:
            self.icon.update_menu()

    def select_quota_threshold(self, percent: int) -> None:
        if toggle_quota_threshold(percent, self._quota_notifier) and self.icon is not None:
            self.icon.update_menu()

    def toggle_quota_notifications(self, _icon: Any = None, _item: Any = None) -> None:
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            preferences["quota_notifications"] = not _quota_notifications_enabled(preferences)
            _save_preferences(preferences)
        if self.icon is not None:
            self.icon.update_menu()

    def toggle_auto_update(self) -> None:
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            preferences["auto_update"] = not _auto_update_enabled(preferences)
            _save_preferences(preferences)

    def toggle_window_keeper(self, _icon: Any = None, _item: Any = None) -> None:
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            enabled = not _window_keeper_enabled(preferences)
            preferences["window_keeper"] = enabled
            preferences.pop("agy_window_keeper", None)
            _save_preferences(preferences)
        if enabled:
            self._notify(
                f"{_t(self.language, 'window_keeper_sleep_title')}\n\n"
                f"{_t(self.language, 'window_keeper_sleep_body_windows')}"
            )

    def toggle_session_resume(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(target=self._toggle_session_resume_in_background, daemon=True).start()

    def _toggle_session_resume_in_background(self) -> None:
        from installer import session_hooks

        try:
            if session_hooks.is_resume_enabled():
                session_hooks.disable_session_resume()
            else:
                session_hooks.enable_session_resume()
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("toggle session resume failed", exc_info=True)

    def toggle_terse_mode(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(target=self._toggle_terse_mode_in_background, daemon=True).start()

    def _toggle_terse_mode_in_background(self) -> None:
        from installer import session_hooks

        try:
            if session_hooks.is_terse_mode_enabled():
                session_hooks.disable_terse_mode()
            else:
                session_hooks.enable_terse_mode()
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("toggle terse mode failed", exc_info=True)

    def toggle_claude_pane(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(target=self._toggle_claude_pane_in_background, daemon=True).start()

    def _toggle_claude_pane_in_background(self) -> None:
        import contextlib
        import io

        from installer import claude_pane

        output = io.StringIO()
        ok = False
        enabled = False
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                enabled = not claude_pane.is_claude_pane_enabled()
                action = (
                    claude_pane.enable_claude_pane if enabled else claude_pane.disable_claude_pane
                )
                ok = action() == 0
        except SystemExit as exc:
            print(exc.code, file=output)
        except Exception as exc:
            print(f"{type(exc).__name__}: {exc}", file=output)

        if ok:
            if enabled and not claude_pane.is_fullscreen_layout():
                try:
                    claude_pane.enable_fullscreen_layout()
                except (OSError, SystemExit) as exc:
                    self._notify(f"{_t(self.language, 'claude_pane_action_failed')}\n\n{exc}")
                else:
                    self._notify(
                        f"{_t(self.language, 'claude_pane_enabled_msg')}\n\n"
                        f"{_t(self.language, 'claude_pane_fullscreen_enabled_note')}"
                    )
            else:
                key = "claude_pane_enabled_msg" if enabled else "claude_pane_disabled_msg"
                self._notify(_t(self.language, key))
        else:
            self._notify(
                f"{_t(self.language, 'claude_pane_action_failed')}\n\n{output.getvalue().strip()}"
            )

    def toggle_claude_beginner(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(target=self._toggle_claude_beginner_in_background, daemon=True).start()

    def _toggle_claude_beginner_in_background(self) -> None:
        import contextlib
        import io

        from installer import claude_pane

        output = io.StringIO()
        ok = False
        enabled = False
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                enabled = not claude_pane.is_claude_beginner_enabled()
                action = (
                    claude_pane.enable_claude_beginner
                    if enabled
                    else claude_pane.disable_claude_beginner
                )
                ok = action() == 0
        except SystemExit as exc:
            print(exc.code, file=output)
        except Exception as exc:
            print(f"{type(exc).__name__}: {exc}", file=output)

        if ok:
            key = "claude_beginner_enabled_msg" if enabled else "claude_beginner_disabled_msg"
            self._notify(_t(self.language, key))
        else:
            self._notify(
                f"{_t(self.language, 'claude_beginner_action_failed')}\n\n"
                f"{output.getvalue().strip()}"
            )

    def toggle_quota_aware(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(target=self._toggle_quota_aware_in_background, daemon=True).start()

    def _toggle_quota_aware_in_background(self) -> None:
        import contextlib
        import io

        from installer import session_hooks

        output = io.StringIO()
        ok = False
        enabled = False
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                enabled = not session_hooks.is_quota_aware_enabled()
                action = (
                    session_hooks.enable_quota_aware
                    if enabled
                    else session_hooks.disable_quota_aware
                )
                ok = action() == 0
        except SystemExit as exc:
            print(exc.code, file=output)
        except Exception as exc:
            print(f"{type(exc).__name__}: {exc}", file=output)

        if ok:
            key = "quota_aware_enabled_msg" if enabled else "quota_aware_disabled_msg"
            self._notify(_t(self.language, key))
        else:
            self._notify(
                f"{_t(self.language, 'quota_aware_action_failed')}\n\n{output.getvalue().strip()}"
            )

    def _process_quota_notifications(self, state: menubar_state.PopoverState) -> None:
        try:
            agy_scope = agy_notification_scope(state)
            events = self._quota_notifier.update(
                {
                    "claude_session": quota_reading(state.claude_session),
                    "claude_weekly": quota_reading(state.claude_weekly),
                    "codex_session": quota_reading(state.codex_session),
                    "codex_weekly": quota_reading(state.codex_weekly),
                    "agy_session": quota_reading(state.agy_session, state.agy_stale is None),
                    "agy_weekly": quota_reading(state.agy_weekly, state.agy_stale is None),
                    "muse_session": quota_reading(state.muse_session, state.muse_stale is None),
                    "muse_weekly": quota_reading(state.muse_weekly, state.muse_stale is None),
                },
                {
                    "claude_session": state.claude_account,
                    "claude_weekly": state.claude_account,
                    "agy_session": agy_scope,
                    "agy_weekly": agy_scope,
                },
            )
            if _quota_notifications_enabled() and not self.mock:
                for event in visible_notification_events(events):
                    if should_send_quota_event(event, state):
                        self._send_quota_notification(event, state)
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows quota notification processing failed", exc_info=True)

    def _send_quota_notification(
        self, event: NotificationEvent, state: menubar_state.PopoverState
    ) -> None:
        rows = {
            "claude_session": state.claude_session,
            "claude_weekly": state.claude_weekly,
            "codex_session": state.codex_session,
            "codex_weekly": state.codex_weekly,
            "agy_session": state.agy_session,
            "agy_weekly": state.agy_weekly,
            "muse_session": state.muse_session,
            "muse_weekly": state.muse_weekly,
        }
        row = rows[event.channel]
        scope = row.title or _t(
            self.language, "session_label" if event.channel.endswith("_session") else "weekly_label"
        )
        tool = (
            "Claude"
            if event.channel.startswith("claude_")
            else "Antigravity"
            if event.channel.startswith("agy_")
            else _t(self.language, "muse_name")
            if event.channel.startswith("muse_")
            else "Codex"
        )
        message = _t(
            self.language,
            f"notif_{event.kind}_body",
            tool=tool,
            scope=scope,
            pct=f"{round(row.percent or event.threshold or 0.0):g}",
            reset=row.reset_text,
        )
        title = _t(self.language, f"notif_{event.kind}_title")
        self._send_quota_message(title, message)

    def _send_quota_message(self, title: str, message: str) -> bool:
        return self._show_interactive_toast(title, message) or self._show_balloon_notification(
            title, message
        )

    def _send_reset_quota_message(
        self, title: str, message: str, completed: reset_notifications.DeliveryResult
    ) -> None:
        toast_failed = threading.Event()
        toast_accepted = False

        def failed(_error: Any) -> None:
            toast_failed.set()
            if toast_accepted:
                completed(False)

        toast_accepted = self._show_interactive_toast(title, message, on_failed=failed)
        if toast_accepted:
            completed(not toast_failed.is_set())
        else:
            completed(self._show_balloon_notification(title, message))

    def _toast_toaster(self) -> Any:
        if self._toast_backend_attempted:
            return self._toast_backend
        self._toast_backend_attempted = True
        try:
            self._toast_backend = _create_toast_backend()
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows interactive toast backend unavailable", exc_info=True)
        return self._toast_backend

    def _show_interactive_toast(
        self,
        title: str,
        message: str,
        *,
        buttons: tuple[tuple[str, str], ...] | None = None,
        on_activated: Callable[[Any], None] | None = None,
        on_failed: Callable[[Any], None] | None = None,
    ) -> bool:
        toaster = self._toast_toaster()
        if toaster is None:
            return False
        try:
            from windows_toasts import Toast, ToastButton

            toast = Toast(text_fields=[title, message] if message else [title])
            if buttons is None:
                buttons = ((_t(self.language, "usage_title"), _TOAST_OPEN_PANEL_ACTION),)
            for label, arguments in buttons:
                toast.AddAction(ToastButton(content=label, arguments=arguments))
            toast.on_activated = on_activated or self._on_toast_activated
            if on_failed is not None:
                toast.on_failed = on_failed
            return toaster.show_toast(toast) is not False
        except Exception:
            self._toast_backend = None
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows interactive toast failed", exc_info=True)
            return False

    def _on_toast_activated(self, event_args: Any) -> None:
        if getattr(event_args, "arguments", None) != _TOAST_OPEN_PANEL_ACTION:
            return
        try:
            self._activate_panel()
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows toast panel activation failed", exc_info=True)

    def _show_balloon_notification(self, title: str, message: str) -> bool:
        if self.icon is None or not hasattr(self.icon, "notify"):
            return False
        try:
            send = getattr(self.icon, "notify_with_result", self.icon.notify)
            return send(message, title) is not False
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows balloon notification failed", exc_info=True)
            return False

    def check_update(self, _icon: Any = None, _item: Any = None) -> None:
        threading.Thread(
            target=self._check_update_in_background,
            kwargs={"manual": True},
            daemon=True,
        ).start()

    def _clear_stale_update_cache(self) -> None:
        try:
            current_version = _current_version()
            with PREFERENCES_LOCK:
                preferences = _load_preferences()
                updated_cache = update_gate.stale_cache_reset(preferences, current_version)
                if updated_cache is not None:
                    preferences["last_update_check"] = updated_cache
                    _save_preferences(preferences)
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Windows stale update cache reset failed", exc_info=True)

    def _check_update_in_background(self, *, manual: bool) -> bool:
        preferences = _load_preferences()
        if not manual and not update_gate.auto_check_is_due(preferences):
            return False
        target = self_update.installed_bundle()
        if (
            not manual
            and not (target and _auto_update_enabled(preferences))
            and update_gate.dismissed_recently(preferences)
        ):
            return False

        try:
            current_version = _current_version()
            result = update_checker.check_latest_release_result(current_version)
        except Exception:
            logger.warning("Windows update check failed", exc_info=True)
            if manual:
                self._show_update_check_failed(None)
            return True

        if result.failed:
            logger.warning("Windows update check failed: %s", result.failure_reason)
            if manual:
                self._show_update_check_failed(result.failure_reason)
            return True

        release = result.release
        with PREFERENCES_LOCK:
            preferences = _load_preferences()
            auto_update = target is not None and _auto_update_enabled(preferences)
            if not auto_update or release is None:
                preferences["last_update_check"] = update_gate.build_check_cache_entry(
                    current_version, release
                )
                _save_preferences(preferences)

        if release is None:
            if manual:
                self._message_box(_t(self.language, "update_no_new_version"))
            return False
        if target is not None and auto_update:
            return wintray_update.prepare(self, target, current_version, release, manual=manual)
        wintray_update.show_update_notification(
            self, release, target, current_version, manual=manual
        )
        return False

    def _run_auto_update_check(self) -> None:
        failed = True
        try:
            failed = self._check_update_in_background(manual=False)
        finally:
            self._auto_check_schedule.finish(time.time(), failed=failed)

    def _show_update_check_failed(self, reason: str | None) -> None:
        text = _t(self.language, "update_check_failed")
        if reason is not None:
            text += "\n" + _t(self.language, "update_check_failed_" + reason)
        if self._message_box(text, style=0x5 | 0x30) == 4:
            self.check_update()

    def _notify(self, text: str) -> None:
        def show() -> None:
            with self._notify_lock:  # one box at a time, however fast the menu is clicked
                if not self.stopping.is_set():
                    self._message_box(text)

        threading.Thread(target=show, daemon=True).start()

    def _message_box(self, text: str, *, style: int = 0x40) -> int:
        import ctypes

        library_name = "windll"
        windll: Any = getattr(ctypes, library_name)
        return int(windll.user32.MessageBoxW(0, text, "usage", style | 0x40000 | 0x10000))

    def handle_panel_message(self, message: object) -> list[dict[str, object]] | None:
        # pywebview runs each JS call on its own worker thread and the panel menu stays
        # open, so two quick clicks would each load, change and save the preferences, and
        # the later save would drop the earlier change. Actions run one at a time; opening
        # the menu and reporting the height never write, so they skip the queue.
        if _panel_action(message) in ("open_menu", "content_height", "open_panel_picker"):
            return self._handle_panel_message_now(message)
        with self._panel_action_lock:
            return self._handle_panel_message_now(message)

    def _cancel_score_requests(self) -> None:
        self._football_requests.cancel()
        self._basketball_requests.cancel()

    def _handle_score_action(self, action: str, payload: dict[str, Any]) -> None:
        panel_id = self.active_panel_id
        if panel_id not in ("world_cup", "basketball"):
            return
        window = self.window
        generation = self._football_panel_generation

        def current() -> bool:
            return (
                window is not None
                and window is self.window
                and self.visible
                and self.active_panel_id == panel_id
                and generation is self._football_panel_generation
                and not self.stopping.is_set()
            )

        def reply(script: str) -> None:
            if current():
                # Synchronous evaluate_js waits for this GUI thread. Submit directly
                # to WebView2 so navigation and window teardown stay serialized.
                window.native.browser.webview.ExecuteScriptAsync(script)

        if not current():
            return
        if action == "open_sportscore":
            webbrowser.open(SPORTSCORE_URL)
            return
        if action == "set_score_favorite":
            basketball = panel_id == "basketball"
            save_favorite = save_basketball_favorite if basketball else save_football_favorite
            favorites = basketball_favorites() if basketball else football_favorites()
            team = payload.get("team")
            # The settings menu only names the team, so it flips the current choice.
            if save_favorite(team, payload.get("on", team not in favorites)):
                requests = (
                    self._basketball_requests
                    if panel_id == "basketball"
                    else self._football_requests
                )
                self._dispatch_window_mutation(
                    lambda: requests.refresh(
                        self._dispatch_window_mutation,
                        current,
                        reply,
                        language=self.language if panel_id == "basketball" else "en",
                    )
                )
            return
        if panel_id == "basketball":
            game = payload.get("game") if action == "basketball_scores" else None
            if action == "basketball_scores" and "game" in payload and not isinstance(game, str):
                return
            if action == "basketball_scores" or (
                action == "set_score_league" and save_basketball_league(payload.get("league"))
            ):
                self._dispatch_window_mutation(
                    lambda: self._basketball_requests.request(
                        self._dispatch_window_mutation,
                        current,
                        reply,
                        language=self.language,
                        game=game,
                    )
                )
        elif action == "football_scores" or (
            action == "set_score_league" and save_football_league(payload.get("league"))
        ):
            self._dispatch_window_mutation(
                lambda: self._football_requests.request(
                    self._dispatch_window_mutation, current, reply
                )
            )
        elif action == "set_world_cup_folded":
            save_football_projects_folded(payload.get("folded"))

    def _handle_panel_message_now(self, message: object) -> list[dict[str, object]] | None:
        if self.stopping.is_set():
            return None
        payload: object = message
        if isinstance(message, str) and message.startswith("{"):
            try:
                payload = json.loads(message)
            except ValueError:
                return None
        if isinstance(payload, dict):
            action = payload.get("action")
            if action == "open_panel_picker":
                self._dispatch_window_mutation(self.panel_picker.open)
                return None
            if action == "open_menu":
                return self._panel_menu_data()
            if action == "content_height":
                # The scale first: applying the height re-places the window.
                self._apply_page_scale(payload.get("dpr"))
                self._apply_content_height(payload.get("height"))
                return None
            if action in (
                "football_scores",
                "set_world_cup_folded",
                "open_sportscore",
                "basketball_scores",
                "set_score_league",
                "set_score_favorite",
            ):
                self._handle_score_action(action, payload)
                return None
            if action == "set_card_order":
                # Shared with macOS: drops invalid orders and appends missing cards.
                _save_quota_card_order(payload.get("order"))
            elif action == "set_panel_flavor":
                _save_panel_flavor(payload.get("flavor"))
            elif action == "set_agy_quota_group":
                with self.refresh_lock:
                    if not _save_agy_quota_group(payload.get("group")):
                        return None
                    projection = menubar_agy.reproject_cached_quota(
                        self.language, self.burn_rate_trackers
                    )
                    if projection is not None:
                        self.latest_state.agy_session = projection.session
                        self.latest_state.agy_weekly = projection.weekly
                        self.latest_state.agy_group_name = projection.group_name
                        self.latest_state.agy_group_switchable = projection.group_switchable
                        self.latest_state.agy_weekly_only = projection.weekly_only
                        self.latest_state.agy_stale = projection.stale
                if projection is not None:
                    self._sync_quota_label()
                self.inject_state(force=True)
            elif action == "switch_panel":
                panel_id = payload.get("panel_id")
                # Reloading the same URL leaves pywebview waiting for a load event that never comes,
                # and every later bridge call hangs; the panel is already showing, so skip it.
                if isinstance(panel_id, str) and panel_id != self.active_panel_id:
                    self._schedule_panel_switch(panel_id)
            elif action == "set_language":
                self.set_language(payload.get("language"))
            elif action == "set_tray_provider":
                self.set_tray_provider(payload.get("provider"))
            elif action == "toggle_label_provider":
                self.toggle_label_provider(payload.get("provider"))
            elif action == "set_tray_value_mode":
                self.set_tray_value_mode(payload.get("mode"))
            elif action == "toggle_quota_label":
                self.toggle_quota_label()
            elif action == "toggle_hide_section":
                preference_key = payload.get("preference_key")
                if preference_key in {
                    "hide_claude_section",
                    "hide_codex_section",
                    "hide_agy_section",
                    "hide_grok_section",
                    "hide_muse_section",
                }:
                    self.toggle_hide_section(preference_key)
            elif action == "open_sponsor":
                webbrowser.open(SPONSOR_URL)
            elif action == "open_blog":
                self.open_blog()
            elif action == "reset_panel_position":
                self.reset_panel_position()
            elif action == "refresh":
                self.refresh_manual()
            elif action == "toggle_login":
                self.toggle_login()
            elif action == "toggle_quota_notifications":
                self.toggle_quota_notifications()
            elif action == "select_quota_threshold":
                percent = payload.get("percent")
                if type(percent) is int and percent in QUOTA_THRESHOLD_PRESETS:
                    self.select_quota_threshold(percent)
            elif action == "toggle_window_keeper":
                self.toggle_window_keeper()
            # pywebview runs JS API calls on a worker thread; run sync so menu refresh sees updates.
            elif action == "toggle_session_resume":
                self._toggle_session_resume_in_background()
            elif action == "toggle_terse_mode":
                self._toggle_terse_mode_in_background()
            elif action == "toggle_claude_pane":
                self._toggle_claude_pane_in_background()
            elif action == "toggle_claude_beginner":
                self._toggle_claude_beginner_in_background()
            elif action == "toggle_quota_aware":
                self._toggle_quota_aware_in_background()
            elif action == "toggle_statusline":
                self._toggle_statusline()
            elif action == "check_update":
                self.check_update()
            elif action == "toggle_auto_update":
                self.toggle_auto_update()
            elif action == "report_issue":
                self.report_issue()
            elif action == "quit":
                self.quit()
            return None
        action = str(payload)
        if action == "refresh":
            self.refresh_manual()
        elif action == "quit":
            self.quit()
        elif action == "switch":
            # Older panel assets post this action directly. Return menu data
            # instead of cycling themes so the bridge remains forwards-safe.
            return self._panel_menu_data()
        elif action in {"toggle_statusline", "toggle-statusline"}:
            threading.Thread(target=self._toggle_statusline, daemon=True).start()
        elif action == "install":
            threading.Thread(target=self._install_hook, daemon=True).start()
        elif action == "analyze":
            project_range = self.window.evaluate_js(
                "typeof projectRange === 'string' ? projectRange : '30d'"
            )
            threading.Thread(
                target=self._analyze_usage,
                args=(str(project_range or "30d"),),
                daemon=True,
            ).start()
        return None

    def _toggle_statusline(self) -> None:
        try:
            _, exit_code = _toggle_statusline_settings()
        except (SystemExit, Exception) as exc:
            if not isinstance(exc, SystemExit) or exc.code:
                self._notify(f"{_t(self.language, 'statusline_action_failed')}\n\n{exc}")
        else:
            if exit_code != 0:
                self._notify(_t(self.language, "statusline_action_failed"))
        self.refresh()

    def _install_hook(self) -> None:
        from installer import session_hooks, setup_hook, statusline_settings

        try:
            if setup_hook.setup() == 0:
                session_hooks._migrate_bundled_python_commands_if_needed()
                statusline_settings._sync_agy_statusline(True)
                statusline_settings._sync_grok_statusline(True)
                statusline_settings._sync_codex_provider(True)
        except (SystemExit, Exception) as exc:
            if not isinstance(exc, SystemExit) or exc.code:
                self._message_box(f"{_t(self.language, 'statusline_action_failed')}\n\n{exc}")
        self.refresh()

    def _analyze_usage(self, project_range: str) -> None:
        import subprocess
        import sys

        from usage_app.self_command import self_command_argv
        from usage_common.subprocess_utils import hidden_console_kwargs

        periods = {
            "1d": "today",
            "yesterday": "yesterday",
            "7d": "last7",
            "30d": "last30",
            "all": "all",
        }
        period = periods.get(project_range, "month")
        try:
            completed = subprocess.run(
                # The date buttons filter inside the page, so the page needs every day.
                self_command_argv(
                    "report",
                    [
                        "--period",
                        "all",
                        "--default-range",
                        period,
                        "--language",
                        self.language,
                        "--panel",
                        self.active_panel_id,
                    ],
                ),
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=600,
                **(hidden_console_kwargs() if getattr(sys, "frozen", False) else {}),
            )
            if completed.returncode:
                if completed.stderr.strip():
                    raise RuntimeError(completed.stderr.strip().splitlines()[-1])
                completed.check_returncode()
        except Exception as exc:
            logger.warning("Windows analysis report failed", exc_info=True)
            if not self.stopping.is_set():
                self._message_box(f"{_t(self.language, 'analysis_failed')}\n\n{exc}")

    def _begin_shutdown(self) -> bool:
        with self._shutdown_lock:
            if self.stopping.is_set():
                return False
            self.stopping.set()
            return True

    def quit(self, _icon: Any = None, _item: Any = None) -> None:
        if not self._begin_shutdown():
            return
        try:
            self._quit()
        finally:
            self._quit_finished.set()

    def _quit(self) -> None:
        self._cancel_score_requests()
        self._panel_activity.stop()
        label = self.quota_label
        if label is not None:
            label.close()
            self._closing_scan = label.obstacles
            self.quota_label = None
        with self._file_event_lock:
            timer = self._file_event_refresh_timer
            self._file_event_refresh_timer = None
        if timer is not None:
            timer.cancel()
        with self._watcher_lock:
            watcher = self._windows_watcher
            self._windows_watcher = None
        if watcher is not None:
            watcher.stop()

        current_thread = threading.current_thread()
        with self.refresh_lock:
            refresh_thread = self._refresh_thread
        for worker in (self._poll_thread, refresh_thread):
            if worker is not None and worker is not current_thread:
                worker.join(3.0)
        if self.icon is not None:
            self.icon.stop()
        if self._page_calls is not None:
            self._page_calls.close(PAGE_CALL_SECONDS)
        if self.window is not None:
            self.window.destroy()


def _menu(controller: _WindowsTrayController) -> Any:
    import pystray

    entries = wintray_menu.entries_for_surface(wintray_menu.windows_menu_model(), wintray_menu.TRAY)
    recovery_items = tuple(_tray_menu_entry(pystray, controller, entry) for entry in entries)
    return pystray.Menu(
        pystray.MenuItem("Open", controller.show_panel, default=True, visible=False),
        *recovery_items,
    )


def _menu_checked(
    controller: _WindowsTrayController, entry: wintray_menu.MenuCommand | wintray_menu.MenuGroup
) -> bool:
    argument = entry.argument_value if isinstance(entry, wintray_menu.MenuCommand) else None
    return _menu_check_value(controller, entry.checked_by, argument)


def _menu_check_value(
    controller: _WindowsTrayController,
    key: wintray_menu.CheckKey | None,
    argument: str | None = None,
) -> bool:
    checks = {
        "tray_provider": lambda: controller.tray_provider == argument,
        "football_favorite": lambda: argument in football_favorites(),
        "basketball_favorite": lambda: argument in basketball_favorites(),
        "language": lambda: (saved_lang() or "auto") == argument,
        "tray_value_mode": lambda: controller.tray_value_mode == argument,
        "label_provider": lambda: argument in load_label_providers(controller.tray_provider),
        "quota_label": lambda: controller.quota_label_enabled,
        "hide_claude": _hide_claude_enabled,
        "hide_codex": _hide_codex_enabled,
        "hide_agy": _hide_agy_enabled,
        "hide_grok": _hide_grok_enabled,
        "hide_muse": _hide_muse_enabled,
        "launch_at_login": win_login_item.is_enabled,
        "quota_notifications": _quota_notifications_enabled,
        "auto_update": _auto_update_enabled,
        "window_keeper": _window_keeper_enabled,
        "session_resume": _session_resume_enabled,
        "terse_mode": _terse_mode_enabled,
        "claude_pane": _claude_pane_enabled,
        "claude_beginner": _claude_beginner_enabled,
        "quota_aware": _quota_aware_enabled,
        "statusline": _statusline_enabled,
    }
    return checks[key]() if key is not None else False


def _panel_menu_entry(
    controller: _WindowsTrayController, entry: wintray_menu.MenuEntry
) -> dict[str, object]:
    if isinstance(entry, wintray_menu.MenuSeparator):
        return {"type": "separator"}
    if isinstance(entry, wintray_menu.MenuCommand) and entry.threshold is not None:
        percent = entry.threshold
        data: dict[str, object] = {
            "i18nKey": entry.i18n_key,
            "label": _t(controller.language, entry.i18n_key, percent=percent),
            "action": entry.action,
            "percent": percent,
            "checked": percent in _quota_notification_thresholds(),
        }
        if entry.keep_menu_open:
            data["keepOpen"] = True
        if not _quota_notifications_enabled():
            data["disabled"] = True
        return data
    data = {
        "i18nKey": entry.i18n_key,
        "label": getattr(entry, "title", None) or _t(controller.language, entry.i18n_key),
    }
    if entry.i18n_key == "switch_panel":
        data["label"] = controller.picker_state.menu_title(controller.language)
    if entry.i18n_key == "window_keeper_menu" and _window_keeper_enabled():
        from quota.keeper_outcome import failure_tooltip

        failures = failure_tooltip(controller.language)
        if failures:
            data["label"] = _t(controller.language, entry.i18n_key) + " ⚠"
            data["tooltip"] = failures + "\n" + _t(controller.language, "window_keeper_tooltip")
    if entry.i18n_key == "terse_mode_menu" and _terse_mode_enabled():
        from installer.codex_hook_trust import codex_terse_hook_trust

        trust = codex_terse_hook_trust()
        if trust in ("untrusted", "disabled"):
            data["label"] = _t(controller.language, entry.i18n_key) + " ⚠"
            data["tooltip"] = _t(controller.language, f"terse_codex_hook_{trust}")
    if isinstance(entry, wintray_menu.MenuGroup):
        data["action"] = ""
        children = [_panel_menu_entry(controller, child) for child in entry.children]
        data["children"] = children
        # A warning inside a closed group would otherwise go unseen.
        if any(str(child.get("label")).endswith(" ⚠") for child in children):
            data["label"] = f"{data['label']} ⚠"
        if entry.enabled_by is not None and not _menu_check_value(controller, entry.enabled_by):
            data["disabled"] = True
        if entry.i18n_key == "language_menu" and language_override() is not None:
            data["disabled"] = True
        return data
    if entry.hint:
        data["hint"] = True
        return data
    data["action"] = entry.action
    if entry.keep_menu_open:
        data["keepOpen"] = True
    if entry.radio:
        data["radio"] = True
    if entry.checked_by is not None:
        data["checked"] = _menu_checked(controller, entry)
    if entry.argument_name is not None:
        data[entry.argument_name] = entry.argument_value
    return data


def _tray_menu_entry(
    pystray: Any,
    controller: _WindowsTrayController,
    entry: wintray_menu.MenuEntry,
) -> Any:
    if isinstance(entry, wintray_menu.MenuSeparator):
        return pystray.Menu.SEPARATOR
    if isinstance(entry, wintray_menu.MenuGroup):
        children = tuple(_tray_menu_entry(pystray, controller, child) for child in entry.children)
        return pystray.MenuItem(
            _without_power_glyph(_t(controller.language, entry.i18n_key)),
            pystray.Menu(*children),
            enabled=(lambda _item: _menu_check_value(controller, entry.enabled_by))
            if entry.enabled_by is not None
            else entry.i18n_key != "language_menu" or language_override() is None,
            checked=(lambda _item: _menu_checked(controller, entry))
            if entry.checked_by is not None
            else None,
        )
    if entry.i18n_key == "switch_panel":
        return pystray.MenuItem(
            controller.picker_state.menu_title(controller.language), controller.open_panel_picker
        )
    action = getattr(controller, entry.action) if entry.action else lambda _icon, _item: None
    kwargs: dict[str, object] = {"radio": entry.radio, "enabled": entry.enabled}
    if entry.threshold is not None:
        percent = entry.threshold
        return pystray.MenuItem(
            _t(controller.language, entry.i18n_key, percent=percent),
            lambda _icon, _item: controller.select_quota_threshold(percent),
            checked=lambda _item: percent in _quota_notification_thresholds(),
            enabled=lambda _item: _quota_notifications_enabled(),
        )
    if entry.checked_by is not None:
        kwargs["checked"] = lambda _item: _menu_checked(controller, entry)
    if entry.argument_value is not None:
        value = entry.argument_value

        def action(_icon: Any, _item: Any, *, value: str = value) -> Any:
            return getattr(controller, entry.action)(value)

    return pystray.MenuItem(
        _without_power_glyph(_t(controller.language, entry.i18n_key)), action, **kwargs
    )


def _session_resume_enabled() -> bool:
    try:
        from installer import session_hooks

        return session_hooks.is_resume_enabled()
    except Exception:
        return False


def _terse_mode_enabled() -> bool:
    try:
        from installer import session_hooks

        return session_hooks.is_terse_mode_enabled()
    except Exception:
        return False


def _claude_pane_enabled() -> bool:
    try:
        from installer import claude_pane

        return claude_pane.is_claude_pane_enabled()
    except Exception:
        return False


def _claude_beginner_enabled() -> bool:
    try:
        from installer import claude_pane

        return claude_pane.is_claude_beginner_enabled()
    except Exception:
        return False


def _quota_aware_enabled() -> bool:
    try:
        from installer import session_hooks

        return session_hooks.is_quota_aware_enabled()
    except Exception:
        return False


_SINGLE_INSTANCE_MUTEX = "usage-windows-tray-single-instance"
_ERROR_ALREADY_EXISTS = 183
_single_instance_handle: int | None = None


def _acquire_single_instance_lock() -> bool:
    """Hold a named mutex for the process lifetime; False if another tray owns it.

    Two tray instances fight over the same WebView2 user-data directory: the
    loser's panel fails to initialize and lingers as a bare white window.
    """
    global _single_instance_handle
    handle = _kernel32.CreateMutexW(None, False, _SINGLE_INSTANCE_MUTEX)
    if not handle:
        return True
    get_last_error: Any = getattr(ctypes, "get_last_error")  # noqa: B009
    if get_last_error() == _ERROR_ALREADY_EXISTS:
        _kernel32.CloseHandle(handle)
        return False
    _single_instance_handle = handle
    return True


def _release_single_instance_lock() -> None:
    global _single_instance_handle
    if _single_instance_handle is None:
        return
    _kernel32.CloseHandle(_single_instance_handle)
    _single_instance_handle = None


def _show_already_running_notice() -> None:
    import ctypes

    library_name = "windll"
    windll: Any = getattr(ctypes, library_name)
    windll.user32.MessageBoxW(0, _t(detect_lang(), "wintray_already_running"), "usage", 0x40)


def _keep_foreground_while_creating(window: Any) -> None:
    """Stop the hidden panel from taking focus from the app in front at startup.

    pywebview sets MinimumSize and TopMost on the new form, and WinForms activates
    it both times. Without foreground rights the lock fails, but then Windows does
    not let the form take focus either. A click or Alt also releases the lock.
    """
    if not hasattr(_user32, "LockSetForegroundWindow"):
        return
    if not _user32.LockSetForegroundWindow(1):  # LSFW_LOCK
        return

    def unlock_after_creation() -> None:
        # before_show fires ahead of pywebview's own Show() and Hide(); queue the
        # unlock so that it runs after both.
        system = importlib.import_module("System")
        window.native.BeginInvoke(
            system.Action(lambda: _user32.LockSetForegroundWindow(2))  # LSFW_UNLOCK
        )

    window.events.before_show += unlock_after_creation


def run_app(
    mock: bool = False,
    interval: int = 60,
    preferences_snapshot: dict[str, Any] | None = None,
) -> None:
    snapshot = _load_preferences() if preferences_snapshot is None else preferences_snapshot
    if not _acquire_single_instance_lock():
        _show_already_running_notice()
        return

    # pywebview's system-DPI default does not opt in to live per-monitor changes.
    if hasattr(_user32, "SetProcessDpiAwarenessContext"):
        _user32.SetProcessDpiAwarenessContext(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2

    from wintray.unblock import unblock_bundled_dlls

    unblock_bundled_dlls()
    import webview

    controller = _WindowsTrayController(mock, interval)
    window = webview.create_window(
        "usage",
        url=_panel_url(controller.panel_filename()),
        js_api=_JSApi(controller),
        width=PANEL_WIDTH,
        height=controller.panel_height(),
        frameless=True,
        easy_drag=False,
        on_top=True,
        hidden=True,
        # A hidden WebView2 can first show in the color it was created with, whatever
        # it is given later, so start from the color this panel had last time.
        background_color=load_panel_background(controller.active_panel_id)
        or _system_background_color(),
    )
    if window is None:
        raise RuntimeError("pywebview did not create a window")
    window.events.loaded += controller.on_loaded
    icon_image = draw_app_icon() if controller.quota_label_enabled else draw_tray_icon(None)
    icon = _tray_icon_class()("usage", icon_image, "usage", _menu(controller))
    install_tray_menu(icon)
    controller.attach(icon, window)
    setup = wintray_update.startup(controller, _current_version(), snapshot)
    if setup is None:
        icon.run_detached()
    else:
        icon.run_detached(setup=setup)
    _keep_foreground_while_creating(window)
    try:
        webview.start(
            gui="edgechromium",
            debug=os.environ.get("USAGE_DEBUG") == "1",
            private_mode=False,
            storage_path=str(_WEBVIEW_STORAGE_DIR),
        )
    finally:
        try:
            if controller._begin_shutdown():
                controller._cancel_score_requests()
                controller._panel_activity.stop()
                if controller._page_calls is not None:
                    controller._page_calls.close(PAGE_CALL_SECONDS)
            else:
                # quit() can still be returning from .NET on a daemon thread.
                controller._quit_finished.wait(3.0)
            if controller.quota_label is not None:
                # The label's window died with the UI thread; only its scan is left to stop.
                controller._closing_scan = controller.quota_label.obstacles
                controller._closing_scan.close()
        finally:
            _release_single_instance_lock()
        if controller._closing_scan is not None:
            # Python.NET shuts down with the interpreter; a scan still inside .NET would crash it.
            # Nothing is on screen and usage can already be reopened, so a slow taskbar can take
            # its time here.
            controller._closing_scan.join(SCAN_STOP_SECONDS)
