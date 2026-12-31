# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import contextlib
import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

from installer.setup_hook import _atomic_write_text
from loaders.claude_paths import claude_home


def _claude_settings_path() -> Path:
    return claude_home() / "settings.json"


def _load_claude_settings() -> dict[str, Any]:
    settings_path = _claude_settings_path()
    if not settings_path.exists():
        return {}
    with settings_path.open(encoding="utf-8-sig") as file:
        settings = json.load(file)
    if not isinstance(settings, dict):
        raise ValueError(f"{settings_path} must be a JSON object")
    return settings


def _save_claude_settings(settings: dict[str, Any]) -> None:
    settings_path = _claude_settings_path()
    trailing_newline = True
    with contextlib.suppress(OSError):
        trailing_newline = settings_path.read_bytes().endswith(b"\n")
    content = json.dumps(settings, indent=2, ensure_ascii=False)
    if trailing_newline:
        content += "\n"
    _atomic_write_text(settings_path, content)


def _statusline_command_target_exists(statusline: object) -> bool:
    if not isinstance(statusline, dict):
        return True
    command = statusline.get("command")
    if not isinstance(command, str):
        return True
    try:
        parts = shlex.split(command)
    except ValueError:
        return True
    for part in parts:
        if "statusline" not in part or not part.endswith(".py"):
            continue
        return Path(os.path.expanduser(part)).exists()
    return True


def _set_forwarder_mode_prompt_dismissed() -> None:
    from installer import setup_hook

    settings = setup_hook._load_settings()
    usage_settings = settings.get(setup_hook.BACKUP_KEY)
    if not isinstance(usage_settings, dict):
        usage_settings = {}
        settings[setup_hook.BACKUP_KEY] = usage_settings
    usage_settings["forwarderModePromptDismissed"] = True
    setup_hook._save_settings(settings)


def _sync_agy_statusline(enable: bool) -> None:
    """Mirror the switch onto Antigravity's status line when its CLI is installed.

    Antigravity is a side effect of the one switch the panel shows, so a missing
    or unwritable ~/.gemini config must never stop Claude's own status line from
    being toggled.
    """
    if sys.platform not in {"darwin", "win32"}:
        return
    from installer import setup_hook

    with contextlib.suppress(Exception):
        if enable:
            setup_hook._setup_agy()
        else:
            setup_hook._unsetup_agy()


def _sync_grok_statusline(enable: bool) -> None:
    """Mirror the switch onto Grok's status line when its CLI is installed."""
    if sys.platform not in {"darwin", "win32"}:
        return
    from installer import setup_hook

    with contextlib.suppress(Exception):
        if enable:
            setup_hook._setup_grok()
        else:
            setup_hook._unsetup_grok()


def _sync_codex_provider(enable: bool) -> bool:
    """Mirror the switch onto Codex's MCP status line provider (Codex 0.172+, macOS and Windows)."""
    from installer import codex_statusline

    with contextlib.suppress(Exception):
        if enable:
            return codex_statusline.setup()
        return codex_statusline.unsetup()
    return False


def _has_claude_status_line(settings: dict[str, Any]) -> bool:
    """Whether Claude Code has a status line, in use or parked by the switch."""
    from installer import setup_hook

    usage_settings = settings.get("usage")
    return "statusLine" in settings or (
        isinstance(usage_settings, dict) and setup_hook.DISABLED_SL_KEY in usage_settings
    )


def _disable_statusline_settings() -> int:
    from installer import setup_hook

    _sync_agy_statusline(False)
    _sync_grok_statusline(False)
    provider_removed = _sync_codex_provider(False)
    settings = _load_claude_settings()
    # The switch can be on for agy alone; a user's own Claude status line is not ours to stash.
    claude_is_ours = (
        "statusLine" in settings and setup_hook._detect_current_state(settings) != "external"
    )
    # Switching back on from the stash does not run setup, so with a Codex too old for the
    # provider, a restored list would never become ours again.
    if provider_removed or not claude_is_ours:
        with contextlib.suppress(Exception):
            setup_hook._unsetup_codex(
                restore_only=provider_removed or _has_claude_status_line(settings)
            )
    if not claude_is_ours:
        return 0
    usage_settings = settings.setdefault("usage", {})
    if not isinstance(usage_settings, dict):
        usage_settings = {}
        settings["usage"] = usage_settings
    usage_settings[setup_hook.DISABLED_SL_KEY] = settings["statusLine"]
    del settings["statusLine"]
    _save_claude_settings(settings)
    return 0


def _enable_statusline_settings() -> int:
    from installer import setup_hook

    _sync_agy_statusline(True)
    _sync_grok_statusline(True)
    provider_installed = _sync_codex_provider(True)

    def install() -> int:
        if provider_installed:
            return setup_hook.setup(install_codex=False)
        return setup_hook.setup()

    settings = _load_claude_settings()
    if "statusLine" in settings:
        if setup_hook._detect_current_state(settings) in {"us-direct", "us-forwarder"}:
            return 0
        return install()
    raw_usage_settings = settings.get("usage")
    usage_settings = raw_usage_settings if isinstance(raw_usage_settings, dict) else None
    # Older versions parked the switch's statusLine under previousStatusLine.
    stash_key = setup_hook.DISABLED_SL_KEY
    if usage_settings is not None and stash_key not in usage_settings:
        stash_key = setup_hook.PREV_SL_KEY
    previous = usage_settings.get(stash_key) if usage_settings is not None else None
    if previous:
        assert usage_settings is not None
        if not _statusline_command_target_exists(previous):
            del usage_settings[stash_key]
            if not usage_settings:
                del settings["usage"]
            _save_claude_settings(settings)
            return install()
        if stash_key == setup_hook.PREV_SL_KEY and not (
            setup_hook._is_usage_hook(previous) or setup_hook._is_legacy_tt_hook(previous)
        ):
            # The user's own status line from before usage; unsetup still needs this backup.
            return install()
        settings["statusLine"] = previous
        del usage_settings[stash_key]
        if not usage_settings:
            del settings["usage"]
        _save_claude_settings(settings)
        return 0

    exit_code = install()
    if exit_code != 0 and (setup_hook.is_agy_setup() or setup_hook.is_grok_setup()):
        return 0
    if exit_code != 0:
        from installer import codex_statusline

        with contextlib.suppress(Exception):
            if codex_statusline.is_setup():
                return 0
    return exit_code


def _toggle_statusline_settings() -> tuple[str, int]:
    if _statusline_enabled():
        return "uninstall", _disable_statusline_settings()
    return "install", _enable_statusline_settings()


def _statusline_enabled() -> bool:
    try:
        settings = _load_claude_settings()
    except (OSError, ValueError, json.JSONDecodeError):
        return False
    from installer import setup_hook

    if setup_hook._detect_current_state(settings) in {"us-direct", "us-forwarder"}:
        return True
    if sys.platform not in {"darwin", "win32"}:
        return False
    with contextlib.suppress(Exception):
        from installer import codex_statusline, setup_hook

        return (
            setup_hook.is_agy_setup()
            or setup_hook.is_grok_setup()
            or codex_statusline.is_selected()
            or (
                (
                    setup_hook.CODEX_BACKUP.exists()
                    or setup_hook.LEGACY_CODEX_BACKUP.exists()
                    # Without a list of their own to back up, Codex-only users have no backup.
                    or not _has_claude_status_line(settings)
                )
                and (result := setup_hook._read_codex_config()) is not None
                and setup_hook._codex_status_line(result[1]) == setup_hook.CODEX_STATUS_LINE
            )
        )
    return False
