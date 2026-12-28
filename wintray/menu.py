# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Shared menu descriptors for the Windows panel and recovery tray menu."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from menubar.prefs import QUOTA_THRESHOLD_PRESETS
from usage_common import basketball_scores, football_scores
from usage_common.usage_lang import LANGUAGE_CHOICES

type MenuSurface = Literal["panel", "tray"]
type CheckKey = Literal[
    "tray_provider",
    "language",
    "tray_value_mode",
    "label_provider",
    "quota_label",
    "hide_claude",
    "hide_codex",
    "hide_agy",
    "hide_grok",
    "hide_muse",
    "launch_at_login",
    "quota_notifications",
    "window_keeper",
    "session_resume",
    "terse_mode",
    "claude_pane",
    "claude_beginner",
    "quota_aware",
    "statusline",
    "football_league",
    "basketball_league",
    "football_favorite",
    "basketball_favorite",
]

PANEL: MenuSurface = "panel"
TRAY: MenuSurface = "tray"
_PANEL_ONLY = frozenset({PANEL})
_TRAY_ONLY = frozenset({TRAY})
_BOTH = frozenset({PANEL, TRAY})


@dataclass(frozen=True, slots=True)
class MenuCommand:
    i18n_key: str
    action: str
    surfaces: frozenset[MenuSurface] = _PANEL_ONLY
    checked_by: CheckKey | None = None
    argument_name: str | None = None
    argument_value: str | None = None
    radio: bool = False
    threshold: int | None = None
    enabled: bool = True
    keep_menu_open: bool = False
    hint: bool = False
    # A name that is not translated through i18n_key, such as a team.
    title: str | None = None


@dataclass(frozen=True, slots=True)
class MenuGroup:
    i18n_key: str
    children: tuple[MenuEntry, ...]
    surfaces: frozenset[MenuSurface] = _PANEL_ONLY
    checked_by: CheckKey | None = None
    enabled_by: CheckKey | None = None


@dataclass(frozen=True, slots=True)
class MenuSeparator:
    surfaces: frozenset[MenuSurface]


type MenuEntry = MenuCommand | MenuGroup | MenuSeparator


def windows_menu_model(
    panel_id: str = "", teams: Sequence[tuple[str, str]] = ()
) -> tuple[MenuEntry, ...]:
    """Describe both Windows menus once; renderers select their own surface."""
    tray_providers: tuple[MenuEntry, ...] = tuple(
        MenuCommand(
            f"{provider}_name",
            "set_tray_provider",
            surfaces=_BOTH,
            checked_by="tray_provider",
            keep_menu_open=True,
            argument_name="provider",
            argument_value=provider,
            radio=True,
        )
        for provider in ("claude", "codex")
    )
    tray_value_modes: tuple[MenuEntry, ...] = tuple(
        MenuCommand(
            f"tray_value_{mode}",
            "set_tray_value_mode",
            surfaces=_BOTH,
            checked_by="tray_value_mode",
            keep_menu_open=True,
            argument_name="mode",
            argument_value=mode,
            radio=True,
        )
        for mode in ("left", "used")
    )
    label_providers: tuple[MenuEntry, ...] = tuple(
        MenuCommand(
            f"{provider}_name",
            "toggle_label_provider",
            surfaces=_BOTH,
            checked_by="label_provider",
            keep_menu_open=True,
            argument_name="provider",
            argument_value=provider,
        )
        for provider in ("claude", "codex", "agy", "grok", "muse")
    )
    label_providers += (
        MenuCommand("quota_label_providers_hint", "", surfaces=_BOTH, enabled=False, hint=True),
    )
    hidden_sections: tuple[MenuEntry, ...] = (
        MenuCommand(
            "claude_name",
            "toggle_hide_section",
            checked_by="hide_claude",
            keep_menu_open=True,
            argument_name="preferenceKey",
            argument_value="hide_claude_section",
        ),
        MenuCommand(
            "codex_name",
            "toggle_hide_section",
            checked_by="hide_codex",
            keep_menu_open=True,
            argument_name="preferenceKey",
            argument_value="hide_codex_section",
        ),
        MenuCommand(
            "agy_name",
            "toggle_hide_section",
            checked_by="hide_agy",
            keep_menu_open=True,
            argument_name="preferenceKey",
            argument_value="hide_agy_section",
        ),
        MenuCommand(
            "grok_name",
            "toggle_hide_section",
            checked_by="hide_grok",
            keep_menu_open=True,
            argument_name="preferenceKey",
            argument_value="hide_grok_section",
        ),
        MenuCommand(
            "muse_name",
            "toggle_hide_section",
            checked_by="hide_muse",
            keep_menu_open=True,
            argument_name="preferenceKey",
            argument_value="hide_muse_section",
        ),
    )
    language_choices: tuple[MenuEntry, ...] = tuple(
        MenuCommand(
            "language_auto" if code == "auto" else f"language_name_{code}",
            "set_language",
            surfaces=_BOTH,
            checked_by="language",
            keep_menu_open=True,
            argument_name="language",
            argument_value=code,
            radio=True,
        )
        for code in ("auto", *LANGUAGE_CHOICES)
    )
    score_menu: tuple[MenuEntry, ...] = ()
    if panel_id in ("world_cup", "basketball"):
        basketball = panel_id == "basketball"
        sport = "basketball" if basketball else "football"
        scores = basketball_scores if basketball else football_scores
        check: CheckKey = "basketball_league" if basketball else "football_league"
        choices: list[MenuEntry] = []
        for league in (*scores.LEAGUES, scores.OFF):
            if league == scores.OFF:
                choices.append(MenuSeparator(_PANEL_ONLY))
            choices.append(
                MenuCommand(
                    f"{sport}_league_{league.replace('-', '_')}",
                    f"set_{sport}_league",
                    checked_by=check,
                    argument_name="league",
                    argument_value=league,
                    radio=True,
                    keep_menu_open=True,
                )
            )
        if teams:
            favorite: CheckKey = "basketball_favorite" if basketball else "football_favorite"
            rows = tuple(
                MenuCommand(
                    "",
                    "set_score_favorite",
                    checked_by=favorite,
                    argument_name="team",
                    argument_value=slug,
                    keep_menu_open=True,
                    title=name,
                )
                for slug, name in teams
            )
            choices += (MenuSeparator(_PANEL_ONLY), MenuGroup("score_favorites_menu", rows))
        score_menu = (MenuGroup(f"{sport}_menu", tuple(choices)),)
    return (
        MenuCommand("panel_blog", "open_blog"),
        MenuSeparator(_PANEL_ONLY),
        MenuCommand("switch_panel", "open_panel_picker", surfaces=_BOTH),
        MenuGroup("hide_sections_menu", hidden_sections),
        *score_menu,
        MenuGroup(
            "tray_taskbar_menu",
            (
                MenuGroup("tray_provider_menu", tray_providers, surfaces=_BOTH),
                MenuGroup("tray_value_menu", tray_value_modes, surfaces=_BOTH),
                MenuSeparator(_BOTH),
                MenuCommand(
                    "quota_label_menu",
                    "toggle_quota_label",
                    surfaces=_BOTH,
                    checked_by="quota_label",
                    keep_menu_open=True,
                ),
                MenuGroup(
                    "quota_label_providers_menu",
                    label_providers,
                    surfaces=_BOTH,
                    enabled_by="quota_label",
                ),
            ),
            surfaces=_BOTH,
        ),
        MenuSeparator(_PANEL_ONLY),
        # Three groups (App settings / shared switches / Claude Code) match macOS c8f51beb.
        MenuGroup("language_menu", language_choices, surfaces=_BOTH),
        MenuCommand(
            "launch_at_login", "toggle_login", checked_by="launch_at_login", keep_menu_open=True
        ),
        MenuGroup(
            "quota_notifications_menu",
            (
                MenuCommand(
                    "quota_notifications_toggle",
                    "toggle_quota_notifications",
                    surfaces=_BOTH,
                    checked_by="quota_notifications",
                    keep_menu_open=True,
                ),
                MenuSeparator(_BOTH),
                MenuCommand(
                    "quota_threshold_header",
                    "",
                    surfaces=_BOTH,
                    enabled=False,
                    hint=True,
                ),
                *(
                    MenuCommand(
                        "quota_threshold_item",
                        "select_quota_threshold",
                        surfaces=_BOTH,
                        threshold=percent,
                        keep_menu_open=True,
                    )
                    for percent in QUOTA_THRESHOLD_PRESETS
                ),
            ),
            surfaces=_BOTH,
            checked_by="quota_notifications",
        ),
        MenuCommand(
            "window_keeper_menu",
            "toggle_window_keeper",
            checked_by="window_keeper",
            keep_menu_open=True,
        ),
        MenuSeparator(_PANEL_ONLY),
        MenuCommand(
            "project_butler",
            "toggle_session_resume",
            checked_by="session_resume",
            keep_menu_open=True,
        ),
        MenuCommand(
            "terse_mode_menu",
            "toggle_terse_mode",
            checked_by="terse_mode",
            keep_menu_open=True,
        ),
        MenuSeparator(_PANEL_ONLY),
        MenuGroup(
            "claude_code_section",
            (
                MenuCommand(
                    "statusline_sync_menu",
                    "toggle_statusline",
                    checked_by="statusline",
                    keep_menu_open=True,
                ),
                MenuCommand(
                    "claude_pane_section_menu",
                    "toggle_claude_pane",
                    checked_by="claude_pane",
                    keep_menu_open=True,
                ),
                MenuCommand(
                    "claude_beginner_menu",
                    "toggle_claude_beginner",
                    checked_by="claude_beginner",
                    keep_menu_open=True,
                ),
                MenuCommand(
                    "quota_aware_menu",
                    "toggle_quota_aware",
                    checked_by="quota_aware",
                    keep_menu_open=True,
                ),
            ),
        ),
        MenuSeparator(_PANEL_ONLY),
        MenuCommand("check_update", "check_update"),
        MenuCommand("report_issue", "report_issue", surfaces=_BOTH),
        MenuCommand(
            "reset_panel_position",
            "reset_panel_position",
            surfaces=_TRAY_ONLY,
        ),
        MenuSeparator(_TRAY_ONLY),
        MenuCommand("quit", "quit", surfaces=_TRAY_ONLY),
    )


def entries_for_surface(
    entries: tuple[MenuEntry, ...], surface: MenuSurface
) -> tuple[MenuEntry, ...]:
    """Select one renderer's entries while keeping separators well formed."""
    selected = [entry for entry in entries if surface in entry.surfaces]
    normalized: list[MenuEntry] = []
    for entry in selected:
        if isinstance(entry, MenuSeparator) and (
            not normalized or isinstance(normalized[-1], MenuSeparator)
        ):
            continue
        normalized.append(entry)
    if normalized and isinstance(normalized[-1], MenuSeparator):
        normalized.pop()
    return tuple(normalized)
