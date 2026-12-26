# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Background workers behind the menu's hook, statusline and report actions."""

from __future__ import annotations

import contextlib
import io
import logging
import os
import subprocess
from typing import Any, Protocol

from Foundation import NSObject

from installer import login_item, session_hooks, setup_hook
from installer.statusline_settings import (
    _disable_statusline_settings,
    _enable_statusline_settings,
    _set_forwarder_mode_prompt_dismissed,
    _toggle_statusline_settings,
)
from menubar import notice_panel
from menubar.chrome import _make_alert
from menubar.new_badge import dismiss_badge
from usage_app.self_command import self_command_argv
from usage_common.i18n import _t
from usage_common.usage_lang import detect_lang

logger = logging.getLogger(__name__)


class _ActionApp(Protocol):
    language: str

    def performSelectorOnMainThread_withObject_waitUntilDone_(
        self, selector: str, obj: Any, wait: bool
    ) -> None: ...


def toggle_session_resume_in_background(app: _ActionApp) -> None:
    from installer import session_hooks

    output = io.StringIO()
    ok = True
    enabled = False
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if session_hooks.is_resume_enabled():
                session_hooks.disable_session_resume()
            else:
                ok = session_hooks.enable_session_resume() == 0
                enabled = ok
    except SystemExit as exc:
        if exc.code:
            ok = False
            print(exc.code, file=output)
    except Exception as exc:
        ok = False
        print(f"{type(exc).__name__}: {exc}", file=output)

    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishSessionResume:",
        {"ok": ok, "enabled": enabled, "output": output.getvalue().strip()},
        False,
    )


def toggle_terse_mode_in_background(app: _ActionApp) -> None:
    from installer import session_hooks

    output = io.StringIO()
    ok = True
    enabled = False
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if session_hooks.is_terse_mode_enabled():
                session_hooks.disable_terse_mode()
            else:
                ok = session_hooks.enable_terse_mode() == 0
                enabled = ok
    except SystemExit as exc:
        if exc.code:
            ok = False
            print(exc.code, file=output)
    except Exception as exc:
        ok = False
        print(f"{type(exc).__name__}: {exc}", file=output)

    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishTerseMode:",
        {"ok": ok, "enabled": enabled, "output": output.getvalue().strip()},
        False,
    )


def install_hook_in_background(app: _ActionApp) -> None:
    output = io.StringIO()
    exit_code = 1
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            from installer import session_hooks, setup_hook, statusline_settings

            exit_code = setup_hook.setup()
            if exit_code == 0:
                session_hooks._migrate_bundled_python_commands_if_needed()
                statusline_settings._sync_agy_statusline(True)
                statusline_settings._sync_grok_statusline(True)
                statusline_settings._sync_codex_provider(True)
    except SystemExit as exc:
        exit_code = exc.code if isinstance(exc.code, int) else 1
        if exc.code:
            print(exc.code, file=output)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=output)

    result = {
        "success": exit_code == 0,
        "message": output.getvalue().strip(),
    }
    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishHookInstall:",
        result,
        False,
    )


def statusline_action_in_background(app: _ActionApp, action: str) -> None:
    output = io.StringIO()
    ok = True
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if action == "toggle":
                _, exit_code = _toggle_statusline_settings()
            elif action == "uninstall":
                exit_code = _disable_statusline_settings()
            else:
                exit_code = _enable_statusline_settings()
            ok = exit_code == 0
    except SystemExit as exc:
        if exc.code:
            ok = False
            print(exc.code, file=output)
    except Exception as exc:
        ok = False
        print(f"{type(exc).__name__}: {exc}", file=output)

    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishStatuslineAction:",
        {"ok": ok, "action": action, "output": output.getvalue().strip()},
        False,
    )


class _ReportApp(_ActionApp, Protocol):
    active_panel: Any


def analyze_usage_in_background(app: _ReportApp, period: str) -> None:
    result: dict[str, str | bool]
    try:
        completed = subprocess.run(
            self_command_argv(
                "report",
                [
                    "--period",
                    "all",
                    "--default-range",
                    period,
                    "--language",
                    app.language,
                    "--panel",
                    app.active_panel.id,
                ],
            ),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=600,
        )
        completed.check_returncode()
        result = {"success": True, "message": (completed.stdout.strip().splitlines() or [""])[-1]}
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("analysis report failed", exc_info=True)
        message = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            message = exc.stderr.strip().splitlines()[-1] if exc.stderr.strip() else message
        result = {"success": False, "message": message}
    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishAnalyzeUsage:",
        result,
        False,
    )


def show_forwarder_mode_prompt_if_needed(language: str | None = None) -> None:
    try:
        settings = setup_hook._load_settings()
        usage_settings = settings.get(setup_hook.BACKUP_KEY)
        dismissed = (
            isinstance(usage_settings, dict)
            and usage_settings.get("forwarderModePromptDismissed") is True
        )
        if dismissed or setup_hook._detect_current_state(settings) != "external":
            return
    except (Exception, SystemExit):
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("forwarder prompt check failed", exc_info=True)
        return

    lang = language or detect_lang()
    # Recording first means a prompt nobody answers does not return on every launch (#457).
    try:
        _set_forwarder_mode_prompt_dismissed()
    except (Exception, SystemExit):
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("forwarder prompt dismissal failed", exc_info=True)

    def choose(result: int) -> None:
        if result != notice_panel.FIRST_BUTTON:
            return
        try:
            setup_hook.setup(force_forwarder=True)
            session_hooks._migrate_bundled_python_commands_if_needed()
        except (Exception, SystemExit):
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("forwarder setup failed", exc_info=True)

    from PyObjCTools.AppHelper import callAfter

    callAfter(
        notice_panel.present,
        _t(lang, "alert_forwarder_title"),
        _t(lang, "alert_forwarder_body"),
        [_t(lang, "alert_forwarder_enable"), _t(lang, "alert_forwarder_keep")],
        choose,
    )


class _PaneApp(_ActionApp, Protocol):
    def _mark_switch_menu_action(self) -> None: ...
    def _refresh(self) -> None: ...


def toggle_claude_pane(app: _PaneApp) -> None:
    import threading

    dismiss_badge("claude_pane")
    app._mark_switch_menu_action()
    threading.Thread(target=toggle_claude_pane_in_background, args=(app,), daemon=True).start()


def toggle_claude_pane_in_background(app: _ActionApp, *, beginner: bool = False) -> None:
    from installer import claude_pane

    output = io.StringIO()
    ok = False
    enabled = False
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if beginner:
                enabled = not claude_pane.is_claude_beginner_enabled()
                action = (
                    claude_pane.enable_claude_beginner
                    if enabled
                    else claude_pane.disable_claude_beginner
                )
            else:
                enabled = not claude_pane.is_claude_pane_enabled()
                action = (
                    claude_pane.enable_claude_pane if enabled else claude_pane.disable_claude_pane
                )
            ok = action() == 0
    except SystemExit as exc:
        print(exc.code, file=output)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}", file=output)
    app.performSelectorOnMainThread_withObject_waitUntilDone_(
        "_finishClaudePane:",
        {"ok": ok, "enabled": enabled, "output": output.getvalue().strip()},
        False,
    )


def finish_claude_pane(app: _PaneApp, result: dict[str, Any], *, beginner: bool = False) -> None:
    prefix = "claude_beginner" if beginner else "claude_pane"
    alert = _make_alert()
    if result.get("ok"):
        key = f"{prefix}_enabled_msg" if result.get("enabled") else f"{prefix}_disabled_msg"
        alert.setMessageText_(_t(app.language, key))
    else:
        alert.setMessageText_(_t(app.language, f"{prefix}_action_failed"))
        alert.setInformativeText_(str(result.get("output") or ""))
    alert.runModal()
    app._refresh()


class BeginnerMenuTarget(NSObject):  # type: ignore[misc]
    """Keep Objective-C callbacks in this leaf, without adding app selectors."""

    app: _PaneApp

    @property
    def language(self) -> str:
        return self.app.language

    def toggleClaudeBeginner_(self, sender: Any) -> None:
        import threading

        self.app._mark_switch_menu_action()
        threading.Thread(
            target=toggle_claude_pane_in_background,
            args=(self,),
            kwargs={"beginner": True},
            daemon=True,
        ).start()

    def _finishClaudePane_(self, result: dict[str, Any]) -> None:
        finish_claude_pane(self.app, result, beginner=True)


class QuotaAwareMenuTarget(NSObject):  # type: ignore[misc]
    """Own the quota toggle and its main-thread completion callback."""

    app: _PaneApp

    def toggleQuotaAware_(self, sender: Any) -> None:
        import threading

        self.app._mark_switch_menu_action()
        threading.Thread(target=self._toggle_in_background, daemon=True).start()

    def _toggle_in_background(self) -> None:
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
        self.performSelectorOnMainThread_withObject_waitUntilDone_(
            "_finishQuotaAware:",
            {"ok": ok, "enabled": enabled, "output": output.getvalue().strip()},
            False,
        )

    def _finishQuotaAware_(self, result: dict[str, Any]) -> None:
        alert = _make_alert()
        if result.get("ok"):
            key = "quota_aware_enabled_msg" if result.get("enabled") else "quota_aware_disabled_msg"
            alert.setMessageText_(_t(self.app.language, key))
        else:
            alert.setMessageText_(_t(self.app.language, "quota_aware_action_failed"))
            alert.setInformativeText_(str(result.get("output") or ""))
        alert.runModal()
        self.app._refresh()


def open_report_issue(app: Any) -> None:
    from usage_common.issue_report import open_issue_report

    panel = getattr(app, "active_panel", None)
    open_issue_report(app.language, str(getattr(panel, "id", "unknown")))


def toggle_launch_at_login(app: Any) -> None:
    app._mark_switch_menu_action()
    try:
        if login_item.is_enabled():
            login_item.disable()
        else:
            login_item.enable()
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("toggle launch at login failed", exc_info=True)
        alert = _make_alert()
        alert.setMessageText_(_t(app.language, "launch_at_login_failed", error=str(exc)))
        alert.runModal()
