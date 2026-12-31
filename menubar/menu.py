# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from typing import Any, Protocol

from AppKit import NSMakePoint, NSMenu, NSMenuItem

from installer import claude_pane, login_item, session_hooks
from installer.statusline_settings import _statusline_enabled
from menubar import notify
from menubar.new_badge import apply_badge
from menubar.prefs import (
    QUOTA_THRESHOLD_PRESETS,
    _auto_update_enabled,
    _hide_agy_enabled,
    _hide_claude_enabled,
    _hide_codex_enabled,
    _hide_grok_enabled,
    _hide_muse_enabled,
    _quota_notification_thresholds,
    _quota_notifications_enabled,
    _window_keeper_enabled,
    toggle_quota_threshold,
)
from panels.picker_state import PickerState
from updates import self_update
from usage_common.i18n import _t


class _SwitchMenuApp(Protocol):
    language: str
    active_panel: Any
    picker_state: PickerState
    _switch_menu_action_taken: bool
    _beginner_menu_target: Any
    _quota_aware_menu_target: Any

    def _resync_popover_after_menu(self) -> None: ...

    def _panel_window_is_visible(self) -> bool: ...


def _warning(language: str, title_key: str) -> str | None:
    """Explain why an enabled switch is not working."""
    if title_key == "window_keeper_menu":
        from quota.keeper_outcome import failure_tooltip

        failures = failure_tooltip(language)
        return failures + "\n" + _t(language, "window_keeper_tooltip") if failures else None
    if title_key == "terse_mode_menu":
        from installer.codex_hook_trust import codex_terse_hook_trust

        trust = codex_terse_hook_trust()
        if trust in ("untrusted", "disabled"):
            return _t(language, f"terse_codex_hook_{trust}")
    return None


def build_menu_item(
    language: str,
    title_key: str,
    selector: str,
    *,
    target: Any,
    represented: Any | None = None,
    state: bool | None = None,
    tooltip_key: str | None = None,
) -> Any:
    item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        _t(language, title_key), selector, ""
    )
    item.setTarget_(target)
    if represented is not None:
        item.setRepresentedObject_(represented)
    if state is not None:
        item.setState_(1 if state else 0)
    if tooltip_key is not None:
        item.setToolTip_(_t(language, tooltip_key))
    warning = _warning(language, title_key) if state else None
    if warning is not None:
        item.setTitle_(_t(language, title_key) + " ⚠")
        item.setToolTip_(warning)
    return item


def _build_group(app: Any, title_key: str, warned: bool = False) -> tuple[Any, Any]:
    """Return an empty submenu and its parent, flagged when a switch inside needs attention."""
    title = _t(app.language, title_key)
    submenu = NSMenu.alloc().initWithTitle_(title)
    parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        title + " ⚠" if warned else title, "", ""
    )
    parent.setSubmenu_(submenu)
    return parent, submenu


def _build_header(language: str, title_key: str) -> Any:
    title = _t(language, title_key)
    if hasattr(NSMenuItem, "sectionHeaderWithTitle_"):  # macOS 14
        return NSMenuItem.sectionHeaderWithTitle_(title)
    header = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "", "")
    header.setEnabled_(False)
    return header


def build_switch_menu(app: _SwitchMenuApp, sender: Any) -> None:
    menu = NSMenu.alloc().initWithTitle_(_t(app.language, "switch_panel"))
    picker = build_menu_item(app.language, "switch_panel", "openPanelPicker:", target=app)
    picker.setTitle_(app.picker_state.menu_title(app.language))
    menu.addItem_(picker)
    hide_submenu = NSMenu.alloc().initWithTitle_(_t(app.language, "hide_sections_menu"))
    hide_submenu.addItem_(
        build_menu_item(
            app.language,
            "claude_name",
            "toggleHideClaude:",
            target=app,
            state=_hide_claude_enabled(),
        )
    )
    hide_submenu.addItem_(
        build_menu_item(
            app.language,
            "codex_name",
            "toggleHideCodex:",
            target=app,
            state=_hide_codex_enabled(),
        )
    )
    hide_submenu.addItem_(
        build_menu_item(
            app.language,
            "agy_name",
            "toggleHideAgy:",
            target=app,
            state=_hide_agy_enabled(),
        )
    )
    hide_submenu.addItem_(
        build_menu_item(
            app.language,
            "grok_name",
            "toggleHideGrok:",
            target=app,
            state=_hide_grok_enabled(),
        )
    )
    hide_submenu.addItem_(
        build_menu_item(
            app.language,
            "muse_name",
            "toggleHideMuse:",
            target=app,
            state=_hide_muse_enabled(),
        )
    )
    hide_parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
        _t(app.language, "hide_sections_menu"), "", ""
    )
    hide_parent.setSubmenu_(hide_submenu)
    menu.addItem_(hide_parent)
    score_target = None
    panel_id = getattr(getattr(app, "active_panel", None), "id", None)
    if panel_id == "world_cup" or (panel_id == "basketball" and app._panel_window_is_visible()):
        score_parent, score_target = build_score_menu(app, panel_id)
        menu.addItem_(score_parent)
    menu.addItem_(NSMenuItem.separatorItem())
    menu.addItem_(build_reminders_menu(app))
    menu.addItem_(build_ai_tools_menu(app))
    menu.addItem_(build_general_menu(app))
    menu.addItem_(NSMenuItem.separatorItem())
    menu.addItem_(build_menu_item(app.language, "panel_blog", "openBlog:", target=app))
    menu.addItem_(build_menu_item(app.language, "report_issue", "reportIssue:", target=app))
    app._switch_menu_action_taken = False
    # Open at the panel's left edge, not at the button: the panel picker opens on that side,
    # so the pointer barely moves after “Switch Panel…”.
    menu.popUpMenuPositioningItem_atLocation_inView_(None, NSMakePoint(0, 0), sender)
    # Dismissing the menu without picking anything used to close the panel:
    # a transient popover was already gone by then, so closing it was just
    # cleanup. The floating window survives the menu, so the same call would
    # read as "cancelling the menu threw my panel away".
    app._resync_popover_after_menu()
    del score_target


def build_general_menu(app: Any) -> Any:
    parent, submenu = _build_group(app, "general_menu")
    submenu.addItem_(build_language_menu(app))
    submenu.addItem_(
        build_menu_item(
            app.language,
            "launch_at_login",
            "toggleLaunchAtLogin:",
            target=app,
            state=login_item.is_enabled(),
        )
    )
    # The update window offers the choice; the menu only lets people take it back.
    if _auto_update_enabled() and self_update.installed_bundle() is not None:
        submenu.addItem_(
            build_menu_item(
                app.language, "auto_update_toggle", "toggleAutoUpdate:", target=app, state=True
            )
        )
    return parent


def build_ai_tools_menu(app: Any) -> Any:
    from menubar.actions import BeginnerMenuTarget, QuotaAwareMenuTarget
    from menubar.app import _session_resume_enabled, _terse_mode_enabled

    terse = _terse_mode_enabled()
    parent, submenu = _build_group(
        app, "ai_tools_menu", terse and _warning(app.language, "terse_mode_menu") is not None
    )
    submenu.addItem_(
        build_menu_item(
            app.language,
            "project_butler",
            "toggleSessionResume:",
            target=app,
            state=_session_resume_enabled(),
            tooltip_key="project_butler_tooltip",
        )
    )
    submenu.addItem_(
        build_menu_item(
            app.language,
            "terse_mode_menu",
            "toggleTerseMode:",
            target=app,
            state=terse,
            tooltip_key="terse_mode_tooltip",
        )
    )
    submenu.addItem_(NSMenuItem.separatorItem())
    submenu.addItem_(_build_header(app.language, "claude_code_only_header"))
    submenu.addItem_(
        build_menu_item(
            app.language,
            "statusline_sync_menu",
            "toggleStatusline:",
            target=app,
            state=_statusline_enabled(),
            tooltip_key="statusline_sync_tooltip",
        )
    )
    claude_pane_item = build_menu_item(
        app.language,
        "claude_pane_section_menu",
        "toggleClaudePane:",
        target=app,
        state=claude_pane.is_claude_pane_enabled(),
        tooltip_key="claude_pane_tooltip",
    )
    apply_badge(claude_pane_item, app.language, "claude_pane")
    submenu.addItem_(claude_pane_item)
    beginner_target = BeginnerMenuTarget.alloc().init()
    beginner_target.app = app
    # NSMenuItem does not retain its target; hold it through background completion.
    app._beginner_menu_target = beginner_target
    beginner_item = build_menu_item(
        app.language,
        "claude_beginner_menu",
        "toggleClaudeBeginner:",
        target=beginner_target,
        state=claude_pane.is_claude_beginner_enabled(),
        tooltip_key="claude_beginner_tooltip",
    )
    submenu.addItem_(beginner_item)
    quota_target = QuotaAwareMenuTarget.alloc().init()
    quota_target.app = app
    app._quota_aware_menu_target = quota_target
    quota_item = build_menu_item(
        app.language,
        "quota_aware_menu",
        "toggleQuotaAware:",
        target=quota_target,
        state=session_hooks.is_quota_aware_enabled(),
        tooltip_key="quota_aware_tooltip",
    )
    submenu.addItem_(quota_item)
    return parent


def build_score_menu(app: _SwitchMenuApp, panel_id: str) -> tuple[Any, Any]:
    from menubar.football import BasketballMenuTarget, FootballMenuTarget

    basketball = panel_id == "basketball"
    sport = "basketball" if basketball else "football"
    target = (BasketballMenuTarget if basketball else FootballMenuTarget).alloc().init()
    title = _t(app.language, f"{sport}_favorites_menu")
    parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "", "")
    parent.setSubmenu_(NSMenu.alloc().initWithTitle_(title))
    target.app = app
    target.team_parent = parent
    target.updateTeams()
    return parent, target


def build_language_menu(app: Any) -> Any:
    """Language submenu: follow the system, or pin one of the shipped languages."""
    from usage_common.usage_lang import LANGUAGE_CHOICES, language_override, saved_lang

    title = _t(app.language, "language_menu")
    parent = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, "", "")
    if language_override() is not None:
        parent.setEnabled_(False)
        return parent

    chosen = saved_lang()
    submenu = NSMenu.alloc().initWithTitle_(title)
    auto_item = build_menu_item(
        app.language,
        "language_auto",
        "selectLanguage:",
        target=app,
        represented="auto",
        state=chosen is None,
    )
    submenu.addItem_(auto_item)
    submenu.addItem_(NSMenuItem.separatorItem())
    for code in LANGUAGE_CHOICES:
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            _t(app.language, f"language_name_{code}"), "selectLanguage:", ""
        )
        item.setTarget_(app)
        item.setRepresentedObject_(code)
        item.setState_(1 if chosen == code else 0)
        submenu.addItem_(item)
    parent.setSubmenu_(submenu)
    return parent


def build_reminders_menu(app: Any) -> Any:
    from UserNotifications import UNAuthorizationStatusDenied

    notify.refresh_notification_permission(app)
    enabled = _quota_notifications_enabled()
    keeper = _window_keeper_enabled()
    parent, submenu = _build_group(
        app, "reminders_menu", keeper and _warning(app.language, "window_keeper_menu") is not None
    )
    submenu.setAutoenablesItems_(False)
    submenu.addItem_(
        build_menu_item(
            app.language,
            "window_keeper_menu",
            "toggleWindowKeeper:",
            target=app,
            state=keeper,
            tooltip_key="window_keeper_tooltip",
        )
    )
    submenu.addItem_(NSMenuItem.separatorItem())
    submenu.addItem_(
        build_menu_item(
            app.language,
            "quota_notifications_menu",
            "toggleQuotaNotifications:",
            target=app,
            state=enabled,
        )
    )
    if enabled and getattr(app, "_notification_authorization_status", None) == int(
        UNAuthorizationStatusDenied
    ):
        item = build_menu_item(
            app.language,
            "quota_notifications_permission_denied",
            "openNotificationSettings:",
            target=app,
        )
        item.setEnabled_(True)
        submenu.addItem_(item)
    thresholds = _quota_notification_thresholds()
    for percent in QUOTA_THRESHOLD_PRESETS:
        item = build_menu_item(
            app.language,
            "quota_threshold_item",
            "selectQuotaThreshold:",
            target=app,
            represented=percent,
            state=percent in thresholds,
        )
        item.setTitle_(_t(app.language, "quota_threshold_item", percent=percent))
        item.setEnabled_(enabled)
        submenu.addItem_(item)
    return parent


def select_quota_threshold(app: Any, sender: Any) -> None:
    app._mark_switch_menu_action()
    if toggle_quota_threshold(sender.representedObject(), app._quota_notifier):
        sender.setState_(1 if sender.representedObject() in app._quota_notifier.thresholds else 0)
