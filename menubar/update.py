# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Background-safe release-check scheduling and update-cache maintenance."""

from __future__ import annotations

import logging
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any, Protocol

from analyzer import diagnosis_snapshot, history_persist
from installer import claude_pane
from menubar.prefs import _auto_update_enabled
from updates import checker as update_checker
from updates import desktop, self_update
from updates import gate as update_gate
from updates.release_notes import alert_release_notes
from usage_app import maintenance
from usage_common.app_version import current_version as _current_version
from usage_common.i18n import _t
from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

logger = logging.getLogger(__name__)


class _UpdateApp(Protocol):
    language: str
    _auto_check_schedule: update_gate.AutoCheckSchedule

    def _check_update_in_background(self) -> bool: ...

    def _mark_switch_menu_action(self) -> None: ...


def toggleAutoUpdate_(app: _UpdateApp, sender: Any) -> None:
    """AppDelegate action for the update notification menu item."""
    app._mark_switch_menu_action()
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        enabled = not _auto_update_enabled(prefs)
        prefs["auto_update"] = enabled
        _save_preferences(prefs)
    if hasattr(sender, "setState_"):
        sender.setState_(1 if enabled else 0)


def clear_stale_update_cache() -> None:
    try:
        current_version = _current_version()
        with PREFERENCES_LOCK:
            prefs = _load_preferences()
            updated_cache = update_gate.stale_cache_reset(prefs, current_version)
            if updated_cache is not None:
                prefs["last_update_check"] = updated_cache
                _save_preferences(prefs)
    except Exception:
        pass


def maybe_check_update_in_background(app: _UpdateApp) -> None:
    diagnosis_snapshot.maybe_schedule_refresh()
    history_persist.maybe_schedule_refresh()
    try:
        with maintenance.background_write() as allowed:
            if allowed:
                claude_pane.refresh_claude_pane()
    except (OSError, SystemExit):
        logger.warning("Claude Code pane refresh failed", exc_info=True)
    if app._auto_check_schedule.try_begin(time.time()):
        _run_auto_check(app)


def _run_auto_check(app: _UpdateApp) -> None:
    failed = True
    try:
        failed = bool(app._check_update_in_background())
    finally:
        app._auto_check_schedule.finish(time.time(), failed=failed)


def on_poll_tick(app: _UpdateApp) -> None:
    clear_stale_update_cache()
    if app._auto_check_schedule.try_begin(time.time()):
        threading.Thread(target=_run_auto_check, args=(app,), daemon=True).start()


def checkForUpdate_(app: Any, sender: Any) -> None:
    app._mark_switch_menu_action()
    threading.Thread(
        target=check_update_in_background, args=(app,), kwargs={"manual": True}, daemon=True
    ).start()


def _schedule(delay: float, callback: Any) -> None:
    from PyObjCTools.AppHelper import callAfter, callLater

    if delay:
        callAfter(callLater, delay, callback)
    else:
        callAfter(callback)


def _busy(app: Any) -> bool:
    from AppKit import NSApp

    # The menu bar icon lives in a window of its own that is always visible.
    icon_window = type(app.status_item.button().window())
    return app._refresh_in_flight or any(
        window.isVisible() and type(window) is not icon_window for window in NSApp.windows()
    )


def check_update_in_background(app: _UpdateApp, *, manual: bool = False) -> bool:
    prefs = _load_preferences()
    if not manual and not update_gate.auto_check_is_due(prefs):
        return False

    target = self_update.installed_bundle()
    if (
        not manual
        and not (target and _auto_update_enabled(prefs))
        and update_gate.dismissed_recently(prefs)
    ):
        return False

    try:
        current_version = _current_version()
        check_result = update_checker.check_latest_release_result(current_version)
    except Exception:
        logger.warning("Update check failed", exc_info=True)
        return True

    release = check_result.release
    # Re-read: the network check can take seconds, and a toggle saved meanwhile must survive.
    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        if check_result.failed:
            logger.warning("Update check failed")
            return True
        auto_update = target is not None and _auto_update_enabled(prefs)
        # A pending release must remain checkable at the 24-hour boundary and
        # after an interrupted download.
        if not auto_update or release is None:
            prefs["last_update_check"] = update_gate.build_check_cache_entry(
                current_version, release
            )
            _save_preferences(prefs)

    if release is None:
        if manual:
            _schedule(0, lambda: _show_up_to_date(app.language))
        return False

    if target is not None and auto_update:
        return _prepare(app, target, current_version, release, manual=manual)
    _schedule(0, lambda: show_update_alert(app, release, target, current_version))
    return False


def _prepare(
    app: Any, target: Path, current: str, release: update_checker.ReleaseInfo, *, manual: bool
) -> bool:
    return desktop.prepare(
        target,
        current,
        release,
        manual=manual,
        schedule=_schedule,
        busy=lambda: _busy(app),
        quit_app=lambda: app.quitApp_(None),
        show_failure=lambda: _show_failure(app.language, release.html_url),
    )


def show_update_alert(
    app: _UpdateApp, release: update_checker.ReleaseInfo, target: Path | None, current: str
) -> None:
    if target is not None and _auto_update_enabled():
        return

    # AppKit stays out of module import: Windows tests import this module.
    from menubar import notice_panel
    from menubar.app import UPDATE_ALERT_BODY_LIMIT

    # An unanswered window outlives the 24-hour check, so never stack a second one.
    app_state: Any = app
    open_version, open_panel = getattr(app_state, "_open_update_notice", None) or (None, None)
    if open_version == release.version:
        return
    if open_panel is not None:
        notice_panel.dismiss(open_panel)
        app_state._open_update_notice = None

    def choose(result: int) -> None:
        app_state._open_update_notice = None
        if result < notice_panel.FIRST_BUTTON:
            with PREFERENCES_LOCK:
                prefs = _load_preferences()
                prefs["update_dismissed_at"] = time.time()
                _save_preferences(prefs)
        elif target is None:
            webbrowser.open(release.html_url)
        else:
            if result == notice_panel.FIRST_BUTTON:
                try:
                    desktop.enable_auto_update()
                except OSError:
                    logger.warning("Could not enable automatic updates", exc_info=True)
                    _show_failure(app.language, release.html_url)
                    return
            threading.Thread(
                target=_prepare,
                args=(app, target, current, release),
                kwargs={"manual": True},
                daemon=True,
            ).start()

    panel = notice_panel.present(
        _t(app.language, "update_alert_title", version=release.version),
        alert_release_notes(release.body, app.language, UPDATE_ALERT_BODY_LIMIT),
        [_t(app.language, "update_btn_auto"), _t(app.language, "update_btn_once")]
        if target is not None
        else [_t(app.language, "update_btn_download")],
        on_choice=choose,
        cancel=notice_panel.FIRST_BUTTON - 1,
    )
    app_state._open_update_notice = (release.version, panel)


def _show_up_to_date(language: str) -> None:
    from menubar import notice_panel

    notice_panel.present(_t(language, "update_no_new_version"), "", [_t(language, "whats_new_ok")])


def _show_failure(language: str, url: str) -> None:
    from menubar import notice_panel

    def choose(choice: int) -> None:
        if choice == notice_panel.FIRST_BUTTON:
            webbrowser.open(url)

    notice_panel.present(
        _t(language, "update_failed"),
        "",
        [_t(language, "update_btn_download")],
        on_choice=choose,
    )


def startup(app: Any, snapshot: Any) -> None:
    from menubar import whats_new

    version = _current_version()
    app._update_startup = desktop.start(
        version, lambda: whats_new.start(version, snapshot, app.language)
    )


def interface_ready(app: Any) -> None:
    startup_state = getattr(app, "_update_startup", desktop.Startup())
    if startup_state.job is None:
        app._request_notification_authorization()
    else:
        desktop.interface_ready(
            startup_state.job, _schedule, lambda: app.status_item.button() is not None
        )
    if startup_state.failure_url is not None:
        _show_failure(app.language, startup_state.failure_url)


panel_opened = desktop.panel_opened
