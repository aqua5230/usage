# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Install, configure, and repair usage's session companion hooks."""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import shutil
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from installer import setup_hook
from installer.setup_hook import (
    BACKUP_KEY,
    FORWARDER_VERSION,
    HOOK_VERSION,
    _atomic_write_text,
    _copy_forwarder_script,
    _copy_hook_script,
    _detect_current_state,
    _ensure_table_line,
    _find_system_python,
    _forwarder_command,
    _installed_forwarder_version,
    _installed_hook_version,
    _load_settings,
    _read_codex_config,
    _save_settings,
    _shell_arg,
    _statusline_command,
    _statusline_command_target_exists,
    _uses_bundled_app_python,
    forwarder_needs_update,
    is_setup,
    needs_update,
    setup,
    update_forwarder,
    update_hook,
)
from loaders.codex_paths import codex_home
from usage_common.i18n import t as _t
from usage_common.usage_lang import detect_lang, saved_lang
from usage_hooks.usage_statusline import _exclusive_lock

CODEX_CONFIG = setup_hook.CODEX_CONFIG

# Ceiling C — opt-in SessionStart hook that injects "where you left off" into a new
# session. Off by default: enabled only via the menu toggle, never by self_heal.
RESUME_HOOK_TARGET = Path(os.path.expanduser("~/.claude/usage-session-resume.py"))
RESUME_PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-resume-prompt.json"))
RESUME_HOOK_VERSION = "1.23"
RESUME_MATCHER = "startup|clear|resume"
RESUME_LANGS = ("zh-TW", "zh-CN", "en", "ja", "ko")
_RESUME_MARKER = "usage-session-resume"
_RESUME_MARKERS = (_RESUME_MARKER, "usage_session_resume")
_RESUME_DIAGNOSIS_CAUSE_KEYS = (
    "repeated_reads",
    "polluter_dirs",
    "noisy_bash",
    "repeated_bash",
)
TERSE_HOOK_TARGET = Path(os.path.expanduser("~/.claude/usage-terse-mode.py"))
TERSE_PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-terse-prompt.json"))
TERSE_HOOK_VERSION = "1.17"
TERSE_MATCHER = "startup|clear"
TERSE_LANGS = ("zh-TW", "zh-CN", "en", "ja", "ko")
_TERSE_MARKER = "usage-terse-mode"
_TERSE_MARKERS = (_TERSE_MARKER, "usage_terse_mode")
# Codex CLI shares the same terse-mode script (its SessionStart hook I/O schema matches Claude
# Code's). Installed into the user-global ~/.codex so one toggle covers both tools.
CODEX_TERSE_HOOK_TARGET = codex_home() / "usage-terse-mode.py"
CODEX_HOOKS_JSON = codex_home() / "hooks.json"
CODEX_TERSE_MATCHER = "startup|resume|clear"
_FEATURES_HOOKS_REGEX = re.compile(r"(?m)^[ \t]*hooks\s*=\s*[A-Za-z0-9_]+")
# Per-message tail reminder — a UserPromptSubmit hook installed alongside the SessionStart
# terse hook. Re-injects a one-line nudge on every prompt so the terse style holds across a
# long conversation. Claude Code only — Codex CLI has no UserPromptSubmit equivalent.
TERSE_REMINDER_HOOK_TARGET = Path(os.path.expanduser("~/.claude/usage-terse-reminder.py"))
TERSE_REMINDER_HOOK_VERSION = "1.8"
TERSE_REMINDER_MATCHER = ""
_TERSE_REMINDER_MARKER = "usage-terse-reminder"
_TERSE_REMINDER_MARKERS = (_TERSE_REMINDER_MARKER, "usage_terse_reminder")
# Independent, opt-in Claude Code UserPromptSubmit hook.
QUOTA_AWARE_HOOK_TARGET = Path(os.path.expanduser("~/.claude/usage-quota-aware.py"))
QUOTA_AWARE_HOOK_VERSION = "1.21"
QUOTA_AWARE_MATCHER = ""
_QUOTA_AWARE_MARKER = "usage-quota-aware"
_QUOTA_AWARE_MARKERS = (_QUOTA_AWARE_MARKER, "usage_quota_aware")


def _migrate_bundled_python_commands_if_needed(
    settings: dict[str, Any] | None = None,
) -> None:
    data = _load_settings() if settings is None else settings
    changed = False
    details: list[str] = []

    sl = data.get("statusLine")
    if isinstance(sl, dict):
        command = sl.get("command")
        if isinstance(command, str) and _uses_bundled_app_python(command):
            if "usage-statusline-forwarder" in command:
                new_command = _forwarder_command()
                if command != new_command:
                    sl["command"] = new_command
                    changed = True
                    details.append("statusLine=forwarder")
            elif "usage-statusline" in command:
                new_command = _statusline_command()
                if command != new_command:
                    sl["command"] = new_command
                    changed = True
                    details.append("statusLine=direct")

    entries = _session_start_list(data)
    if entries:
        new_command = _resume_command()
        resume_changed = False
        for entry in entries:
            if not isinstance(entry, dict) or not _is_resume_entry(entry):
                continue
            hooks = entry.get("hooks")
            if not isinstance(hooks, list):
                continue
            for hook in hooks:
                if not isinstance(hook, dict):
                    continue
                command = hook.get("command")
                if not isinstance(command, str) or not _command_owns_script(
                    command, _RESUME_MARKERS
                ):
                    continue
                if command != new_command:
                    hook["command"] = new_command
                    changed = True
                    resume_changed = True
        if resume_changed:
            details.append("resume")

        new_command = _terse_command()
        terse_changed = False
        for entry in entries:
            if not isinstance(entry, dict) or not _is_terse_entry(entry):
                continue
            hooks = entry.get("hooks")
            if not isinstance(hooks, list):
                continue
            for hook in hooks:
                if not isinstance(hook, dict):
                    continue
                command = hook.get("command")
                if not isinstance(command, str) or not _command_owns_script(
                    command, _TERSE_MARKERS
                ):
                    continue
                if command != new_command:
                    hook["command"] = new_command
                    changed = True
                    terse_changed = True
        if terse_changed:
            details.append("terse")

    hooks_data = data.get("hooks")
    prompt_entries = hooks_data.get("UserPromptSubmit") if isinstance(hooks_data, dict) else None
    if isinstance(prompt_entries, list):
        new_command = _terse_reminder_command()
        reminder_changed = False
        for entry in prompt_entries:
            if not isinstance(entry, dict) or not _is_terse_reminder_entry(entry):
                continue
            hooks = entry.get("hooks")
            if not isinstance(hooks, list):
                continue
            for hook in hooks:
                if not isinstance(hook, dict):
                    continue
                command = hook.get("command")
                if not isinstance(command, str) or not _command_owns_script(
                    command, _TERSE_REMINDER_MARKERS
                ):
                    continue
                if command != new_command:
                    hook["command"] = new_command
                    changed = True
                    reminder_changed = True
        if reminder_changed:
            details.append("terse_reminder")

    if not changed:
        return
    _save_settings(data)
    _append_self_heal_log("migrate_bundled_python", ", ".join(details))


def _resolve_resume_source() -> Path:
    # installer/ is one level below the repo root; hook sources live in usage_hooks/.
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_session_resume.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_session_resume.py",
    ]
    for path in paths:
        if path.exists():
            return path
    tried = ", ".join(str(path) for path in paths)
    raise SystemExit(_t("setup_resume_source_missing", tried=tried))


def _resolve_terse_source() -> Path:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_terse_mode.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_terse_mode.py",
    ]
    for path in paths:
        if path.exists():
            return path
    tried = ", ".join(str(path) for path in paths)
    raise SystemExit(_t("setup_terse_source_missing", tried=tried))


def _resolve_terse_reminder_source() -> Path:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_terse_reminder.py",
        (Path(sys.executable).resolve().parent.parent / "Resources" / "usage_terse_reminder.py"),
    ]
    for path in paths:
        if path.exists():
            return path
    tried = ", ".join(str(path) for path in paths)
    raise SystemExit(_t("setup_terse_source_missing", tried=tried))


def _resume_command() -> str:
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(RESUME_HOOK_TARGET))}"


def _terse_command() -> str:
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(TERSE_HOOK_TARGET))}"


def _terse_reminder_command() -> str:
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(TERSE_REMINDER_HOOK_TARGET))}"


def _copy_resume_script() -> None:
    source = _resolve_resume_source()
    RESUME_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, RESUME_HOOK_TARGET)
    RESUME_HOOK_TARGET.chmod(
        RESUME_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def _copy_terse_script() -> None:
    source = _resolve_terse_source()
    TERSE_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, TERSE_HOOK_TARGET)
    TERSE_HOOK_TARGET.chmod(
        TERSE_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def _copy_terse_reminder_script() -> None:
    source = _resolve_terse_reminder_source()
    TERSE_REMINDER_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, TERSE_REMINDER_HOOK_TARGET)
    TERSE_REMINDER_HOOK_TARGET.chmod(
        TERSE_REMINDER_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def _write_resume_sidecar() -> None:
    """Mirror i18n.json's rw_prompt/rw_none into a sidecar the stdlib hook can read,
    so the injected wording stays single-sourced and the hook needs no app imports."""
    from usage_common.i18n import I18N_PATH

    try:
        bundle = json.loads(I18N_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(bundle, dict):
        return
    en_raw = bundle.get("en")
    en: dict[str, Any] = en_raw if isinstance(en_raw, dict) else {}
    out: dict[str, str | dict[str, Any]] = {"system_lang": detect_lang()}
    chosen = saved_lang()
    if chosen is not None:
        out["lang"] = chosen
    for lang in RESUME_LANGS:
        table_raw = bundle.get(lang)
        table: dict[str, Any] = table_raw if isinstance(table_raw, dict) else {}
        prompt = table.get("report_rw_prompt") or en.get("report_rw_prompt")
        none_label = table.get("report_rw_none") or en.get("report_rw_none")
        lead = table.get("report_rw_inject_lead") or en.get("report_rw_inject_lead") or ""
        empty = table.get("report_rw_empty") or en.get("report_rw_empty") or ""
        uncommitted = table.get("report_rw_uncommitted") or en.get("report_rw_uncommitted") or ""
        summary = table.get("report_rw_summary") or en.get("report_rw_summary") or ""
        last_reply = table.get("report_rw_last_reply") or en.get("report_rw_last_reply") or ""
        resume_cost = table.get("report_rw_resume_cost") or en.get("report_rw_resume_cost") or ""
        diagnosis_reminder = (
            table.get("report_rw_diagnosis_reminder")
            or en.get("report_rw_diagnosis_reminder")
            or ""
        )
        diagnosis_reminder_explain = (
            table.get("report_rw_diagnosis_reminder_explain")
            or en.get("report_rw_diagnosis_reminder_explain")
            or ""
        )
        diagnosis_default_cause = (
            table.get("report_rw_diagnosis_cause_default")
            or en.get("report_rw_diagnosis_cause_default")
            or ""
        )
        if isinstance(prompt, str) and isinstance(none_label, str):
            diagnosis_causes = {
                key: (
                    table.get(f"report_rw_diagnosis_cause_{key}")
                    or en.get(f"report_rw_diagnosis_cause_{key}")
                    or diagnosis_default_cause
                )
                for key in _RESUME_DIAGNOSIS_CAUSE_KEYS
            }
            out[lang] = {
                "prompt": prompt,
                "none": none_label,
                "lead": lead,
                "empty": empty,
                "uncommitted": uncommitted,
                "summary": summary,
                "last_reply": last_reply,
                "resume_cost": resume_cost,
                "diagnosis_reminder": diagnosis_reminder,
                "diagnosis_reminder_explain": diagnosis_reminder_explain,
                "diagnosis_default_cause": diagnosis_default_cause,
                "diagnosis_causes": diagnosis_causes,
            }
    if out:
        RESUME_PROMPT_SIDECAR.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(
            RESUME_PROMPT_SIDECAR, json.dumps(out, ensure_ascii=False, indent=2) + "\n"
        )


def _write_terse_sidecar() -> None:
    from usage_common.i18n import I18N_PATH

    try:
        bundle = json.loads(I18N_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if not isinstance(bundle, dict):
        return
    en_raw = bundle.get("en")
    en: dict[str, Any] = en_raw if isinstance(en_raw, dict) else {}
    out: dict[str, str | dict[str, str]] = {"system_lang": detect_lang()}
    chosen = saved_lang()
    if chosen is not None:
        out["lang"] = chosen
    for lang in TERSE_LANGS:
        table_raw = bundle.get(lang)
        table: dict[str, Any] = table_raw if isinstance(table_raw, dict) else {}
        instruction = table.get("terse_mode_instruction") or en.get("terse_mode_instruction")
        reminder = table.get("terse_reminder_instruction") or en.get("terse_reminder_instruction")
        if isinstance(instruction, str) and instruction:
            entry = {"instruction": instruction}
            if isinstance(reminder, str) and reminder:
                entry["reminder"] = reminder
            out[lang] = entry
    if out:
        TERSE_PROMPT_SIDECAR.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(
            TERSE_PROMPT_SIDECAR, json.dumps(out, ensure_ascii=False, indent=2) + "\n"
        )


def refresh_terse_sidecar() -> None:
    """Rewrite an installed prompt sidecar so its "lang" follows a menu language change."""
    if not TERSE_PROMPT_SIDECAR.exists():
        return
    try:
        _write_terse_sidecar()
    except OSError:
        logging.getLogger(__name__).warning(
            "could not refresh %s", TERSE_PROMPT_SIDECAR, exc_info=True
        )


def refresh_resume_sidecar() -> None:
    if not RESUME_PROMPT_SIDECAR.exists():
        return
    try:
        _write_resume_sidecar()
    except OSError:
        logging.getLogger(__name__).warning(
            "could not refresh %s", RESUME_PROMPT_SIDECAR, exc_info=True
        )


def _is_hook_entry(entry: object, markers: tuple[str, ...]) -> bool:
    if not isinstance(entry, dict):
        return False
    hooks = entry.get("hooks")
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(h, dict)
        and isinstance(h.get("command"), str)
        and any(marker in h["command"] for marker in markers)
        for h in hooks
    )


def _command_owns_script(command: str, markers: tuple[str, ...]) -> bool:
    escaped = "|".join(re.escape(marker) for marker in markers)
    pattern = re.compile(r"""(?:^|[\\/"'\s])(?:""" + escaped + r""")\.py(?:["'\s]|$)""")
    return bool(pattern.search(command))


def _strip_hook_entries(entry: object, markers: tuple[str, ...]) -> object | None:
    if not isinstance(entry, dict):
        return entry
    hooks = entry.get("hooks")
    if not isinstance(hooks, list):
        return entry
    kept = [
        h
        for h in hooks
        if not (
            isinstance(h, dict)
            and isinstance(h.get("command"), str)
            and _command_owns_script(h["command"], markers)
        )
    ]
    if len(kept) == len(hooks):
        return entry
    if not kept:
        return None
    return {**entry, "hooks": kept}


def _is_resume_entry(entry: object) -> bool:
    return _is_hook_entry(entry, _RESUME_MARKERS)


def _strip_resume_hooks(entry: object) -> object | None:
    """Return ``entry`` with usage-owned resume hooks removed.

    Removes only the resume hook *item*, not the whole entry, so a user who put their
    own hook in the same SessionStart entry doesn't lose it when we disable. Returns
    ``None`` when nothing but our hook was in the entry, ``entry`` unchanged when it
    held no resume hook.
    """
    return _strip_hook_entries(entry, _RESUME_MARKERS)


def _is_terse_entry(entry: object) -> bool:
    return _is_hook_entry(entry, _TERSE_MARKERS)


def _strip_terse_hooks(entry: object) -> object | None:
    return _strip_hook_entries(entry, _TERSE_MARKERS)


def _user_prompt_submit_list(settings: dict[str, Any]) -> list[Any] | None:
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return None
    ups = hooks.get("UserPromptSubmit")
    return ups if isinstance(ups, list) else None


def _is_terse_reminder_entry(entry: object) -> bool:
    return _is_hook_entry(entry, _TERSE_REMINDER_MARKERS)


def _strip_terse_reminder_hooks(entry: object) -> object | None:
    return _strip_hook_entries(entry, _TERSE_REMINDER_MARKERS)


def _register_terse_reminder(settings: dict[str, Any]) -> None:
    """Idempotently add the per-message UserPromptSubmit reminder entry to ``settings``
    (in memory — caller persists). Strips any prior reminder entry first so a repeat
    enable never duplicates it."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        settings["hooks"] = hooks
    ups = hooks.get("UserPromptSubmit")
    if not isinstance(ups, list):
        ups = []
        hooks["UserPromptSubmit"] = ups
    ups[:] = [e for e in (_strip_terse_reminder_hooks(e) for e in ups) if e is not None]
    ups.append(
        {
            "matcher": TERSE_REMINDER_MATCHER,
            "hooks": [{"type": "command", "command": _terse_reminder_command()}],
        }
    )


def _codex_terse_command() -> str:
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(CODEX_TERSE_HOOK_TARGET))}"


def _load_codex_hooks() -> dict[str, Any] | None:
    if not CODEX_HOOKS_JSON.exists():
        return {}
    try:
        data = json.loads(CODEX_HOOKS_JSON.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _save_codex_hooks(data: dict[str, Any]) -> None:
    _atomic_write_text(CODEX_HOOKS_JSON, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def _codex_session_start_list(data: dict[str, Any]) -> list[Any] | None:
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return None
    session_start = hooks.get("SessionStart")
    return session_start if isinstance(session_start, list) else None


def _is_codex_terse_installed() -> bool:
    data = _load_codex_hooks()
    if data is None:
        return False
    entries = _codex_session_start_list(data)
    if not entries:
        return False
    return any(_is_terse_entry(e) for e in entries)


def _copy_codex_terse_script() -> None:
    source = _resolve_terse_source()
    CODEX_TERSE_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, CODEX_TERSE_HOOK_TARGET)
    CODEX_TERSE_HOOK_TARGET.chmod(
        CODEX_TERSE_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def _setup_codex_terse(*, copy_script: bool = True, register_entry: bool = True) -> None:
    """Install the terse hook into the user-global ~/.codex. No-op when config.toml can't be
    read — the [features] hooks flag is the gate, so without a readable config the hook
    wouldn't fire anyway. Stays silent: Codex is an opt-in add-on to the Claude toggle."""
    result = _read_codex_config()
    if result is None:
        return
    content, parsed = result
    data = _load_codex_hooks()
    if data is None:
        print(_t("terse_codex_hooks_unreadable"))
        return
    if copy_script:
        _copy_codex_terse_script()

    features = parsed.get("features")
    if not (isinstance(features, dict) and features.get("hooks") is True):
        new_content = _ensure_table_line(content, "features", _FEATURES_HOOKS_REGEX, "hooks = true")
        if new_content != content:
            _atomic_write_text(CODEX_CONFIG, new_content)
        else:
            logging.getLogger(__name__).warning(
                "Could not enable Codex hooks in %s: config update failed TOML validation",
                CODEX_CONFIG,
            )

    if not register_entry:
        return
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    session_start = hooks.get("SessionStart")
    if not isinstance(session_start, list):
        session_start = []
        hooks["SessionStart"] = session_start
    new_handler = {"type": "command", "command": _codex_terse_command(), "timeout": 5}
    replaced = False
    updated_entries: list[Any] = []
    for entry in session_start:
        if not replaced and isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
            new_hooks: list[Any] = []
            for handler in entry["hooks"]:
                is_ours = (
                    isinstance(handler, dict)
                    and isinstance(handler.get("command"), str)
                    and _command_owns_script(handler["command"], _TERSE_MARKERS)
                )
                if is_ours and not replaced:
                    new_hooks.append(new_handler)
                    replaced = True
                elif not is_ours:
                    new_hooks.append(handler)
            updated_entries.append({**entry, "hooks": new_hooks})
        else:
            stripped = _strip_terse_hooks(entry)
            if stripped is not None:
                updated_entries.append(stripped)
    if not replaced:
        updated_entries.append({"matcher": CODEX_TERSE_MATCHER, "hooks": [new_handler]})
    session_start[:] = updated_entries
    _save_codex_hooks(data)


def _teardown_codex_terse() -> None:
    """Remove only usage's own Codex SessionStart entry; leave ``[features] hooks = true``
    and any user-installed Codex hooks intact. Deletes hooks.json when nothing remains."""
    data = _load_codex_hooks()
    if data is not None:
        entries = _codex_session_start_list(data)
        if entries is not None:
            kept = [e for e in (_strip_terse_hooks(e) for e in entries) if e is not None]
            hooks = data.get("hooks")
            if isinstance(hooks, dict):
                if kept:
                    hooks["SessionStart"] = kept
                else:
                    hooks.pop("SessionStart", None)
                if not hooks:
                    data.pop("hooks", None)
            if data:
                _save_codex_hooks(data)
            else:
                CODEX_HOOKS_JSON.unlink(missing_ok=True)
    CODEX_TERSE_HOOK_TARGET.unlink(missing_ok=True)


def _installed_codex_terse_version() -> str | None:
    try:
        with CODEX_TERSE_HOOK_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    _, sep, value = line.partition("=")
                    if not sep:
                        return None
                    return value.strip().strip("\"'")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _self_heal_codex_terse() -> None:
    """Restore the Codex side of terse mode — but only when Claude's side is already on and
    Codex is installed. Re-runs the idempotent installer for any missing/stale artifact."""
    if not CODEX_CONFIG.exists():
        return
    result = _read_codex_config()
    if result is None:
        return
    _, parsed = result
    features = parsed.get("features")
    hooks_enabled = isinstance(features, dict) and features.get("hooks") is True

    script_missing = not CODEX_TERSE_HOOK_TARGET.exists()
    entry_missing = not _is_codex_terse_installed()
    old_version = _installed_codex_terse_version()
    replace_script = script_missing or setup_hook.is_older(old_version, TERSE_HOOK_VERSION)

    if not (replace_script or entry_missing or not hooks_enabled):
        return

    _setup_codex_terse(copy_script=replace_script, register_entry=entry_missing or replace_script)
    if script_missing or entry_missing or not hooks_enabled:
        parts: list[str] = []
        if script_missing:
            parts.append("script")
        if entry_missing:
            parts.append("hooks_entry")
        if not hooks_enabled:
            parts.append("features_flag")
        _append_self_heal_log("restore_terse_hook_codex", f"missing={','.join(parts)}")
    else:
        _append_self_heal_log(
            "update_terse_hook_codex", f"{old_version or 'unknown'} -> {TERSE_HOOK_VERSION}"
        )


def _session_start_list(settings: dict[str, Any]) -> list[Any] | None:
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return None
    session_start = hooks.get("SessionStart")
    return session_start if isinstance(session_start, list) else None


def is_resume_enabled() -> bool:
    try:
        settings = _load_settings()
    except SystemExit:
        return False
    entries = _session_start_list(settings)
    if not entries:
        return False
    return any(_is_resume_entry(e) for e in entries)


def is_terse_mode_enabled() -> bool:
    try:
        settings = _load_settings()
    except SystemExit:
        return False
    entries = _session_start_list(settings)
    if not entries:
        return False
    return any(_is_terse_entry(e) for e in entries)


def is_terse_reminder_enabled() -> bool:
    try:
        settings = _load_settings()
    except SystemExit:
        return False
    entries = _user_prompt_submit_list(settings)
    if not entries:
        return False
    return any(_is_terse_reminder_entry(e) for e in entries)


def enable_session_resume() -> int:
    setup_hook.configure_windows_utf8_output()
    if not setup_hook._claude_settings_dir_exists():
        print(_t("setup_no_claude_code"), file=sys.stderr)
        return 1
    _copy_resume_script()
    _write_resume_sidecar()
    settings = _load_settings()
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        settings["hooks"] = hooks
    session_start = hooks.get("SessionStart")
    if not isinstance(session_start, list):
        session_start = []
        hooks["SessionStart"] = session_start
    session_start[:] = [e for e in (_strip_resume_hooks(e) for e in session_start) if e is not None]
    session_start.append(
        {"matcher": RESUME_MATCHER, "hooks": [{"type": "command", "command": _resume_command()}]}
    )
    _save_settings(settings)
    print(_t("setup_resume_enabled", path=_resolve_resume_source()))
    print(_t("setup_claude_restart_required"))
    return 0


def enable_terse_mode() -> int:
    setup_hook.configure_windows_utf8_output()
    if not setup_hook._claude_settings_dir_exists():
        print(_t("setup_no_claude_code"), file=sys.stderr)
        return 1
    _copy_terse_script()
    _copy_terse_reminder_script()
    _write_terse_sidecar()
    settings = _load_settings()
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        settings["hooks"] = hooks
    session_start = hooks.get("SessionStart")
    if not isinstance(session_start, list):
        session_start = []
        hooks["SessionStart"] = session_start
    session_start[:] = [e for e in (_strip_terse_hooks(e) for e in session_start) if e is not None]
    session_start.append(
        {"matcher": TERSE_MATCHER, "hooks": [{"type": "command", "command": _terse_command()}]}
    )
    _register_terse_reminder(settings)
    _save_settings(settings)
    if CODEX_CONFIG.exists():
        _setup_codex_terse()
    print(_t("terse_mode_enabled_msg"))
    print(_t("setup_claude_restart_required"))
    return 0


def disable_session_resume() -> int:
    setup_hook.configure_windows_utf8_output()
    if setup_hook._claude_install_exists():
        settings = _load_settings()
        session_start = _session_start_list(settings)
        if session_start is not None:
            kept = [e for e in (_strip_resume_hooks(e) for e in session_start) if e is not None]
            if kept != session_start:
                hooks = settings["hooks"]
                if kept:
                    hooks["SessionStart"] = kept
                else:
                    hooks.pop("SessionStart", None)
                if not hooks:
                    settings.pop("hooks", None)
                _save_settings(settings)
                print(_t("setup_resume_disabled"))
    for path in (RESUME_HOOK_TARGET, RESUME_PROMPT_SIDECAR):
        if path.exists():
            path.unlink()
    return 0


def disable_terse_mode() -> int:
    setup_hook.configure_windows_utf8_output()
    if setup_hook._claude_install_exists():
        settings = _load_settings()
        changed = False

        session_start = _session_start_list(settings)
        if session_start is not None:
            kept = [e for e in (_strip_terse_hooks(e) for e in session_start) if e is not None]
            if kept != session_start:
                hooks = settings["hooks"]
                if kept:
                    hooks["SessionStart"] = kept
                else:
                    hooks.pop("SessionStart", None)
                changed = True

        ups = _user_prompt_submit_list(settings)
        if ups is not None:
            kept_ups = [e for e in (_strip_terse_reminder_hooks(e) for e in ups) if e is not None]
            if kept_ups != ups:
                hooks = settings["hooks"]
                if kept_ups:
                    hooks["UserPromptSubmit"] = kept_ups
                else:
                    hooks.pop("UserPromptSubmit", None)
                changed = True

        if changed:
            hooks = settings.get("hooks")
            if isinstance(hooks, dict) and not hooks:
                settings.pop("hooks", None)
            _save_settings(settings)
            print(_t("terse_mode_disabled_msg"))
    for path in (TERSE_HOOK_TARGET, TERSE_REMINDER_HOOK_TARGET, TERSE_PROMPT_SIDECAR):
        if path.exists():
            path.unlink()
    _teardown_codex_terse()
    return 0


def _installed_resume_version() -> str | None:
    try:
        with RESUME_HOOK_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    _, sep, value = line.partition("=")
                    if not sep:
                        return None
                    return value.strip().strip("\"'")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _installed_terse_version() -> str | None:
    try:
        with TERSE_HOOK_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    _, sep, value = line.partition("=")
                    if not sep:
                        return None
                    return value.strip().strip("\"'")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _installed_terse_reminder_version() -> str | None:
    try:
        with TERSE_REMINDER_HOOK_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    _, sep, value = line.partition("=")
                    if not sep:
                        return None
                    return value.strip().strip("\"'")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def _self_heal_resume() -> None:
    """Keep the opt-in resume hook healthy *only if already enabled* — restore a missing
    script/sidecar and update a stale script. Never enables it on its own."""
    if not is_resume_enabled():
        return
    _migrate_resume_matcher_if_needed()
    _migrate_resume_command_if_needed()
    missing = _missing_resume_artifacts()
    detail = _resume_restore_context(missing) if missing else ""
    old = _installed_resume_version()
    replace_script = "script" in missing or setup_hook.is_older(old, RESUME_HOOK_VERSION)
    if replace_script:
        _copy_resume_script()
    if replace_script or "sidecar" in missing:
        _write_resume_sidecar()
    if missing:
        _append_self_heal_log("restore_resume_hook", detail)
    elif replace_script:
        _append_self_heal_log("update_resume_hook", f"{old or 'unknown'} -> {RESUME_HOOK_VERSION}")


def _terse_sidecar_is_valid() -> bool:
    try:
        data = json.loads(TERSE_PROMPT_SIDECAR.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    if not isinstance(data, dict):
        return False
    en = data.get("en")
    return isinstance(en, dict) and bool(en.get("instruction"))


def _missing_terse_artifacts(*, validate_sidecar: bool = True) -> list[str]:
    missing: list[str] = []
    if not TERSE_HOOK_TARGET.exists():
        missing.append("script")
    if not TERSE_PROMPT_SIDECAR.exists() or (validate_sidecar and not _terse_sidecar_is_valid()):
        missing.append("sidecar")
    return missing


def _self_heal_terse_mode() -> None:
    if not is_terse_mode_enabled():
        return
    old = _installed_terse_version()
    stale = setup_hook.is_older(old, TERSE_HOOK_VERSION)
    newer = not stale and old is not None and setup_hook.is_older(TERSE_HOOK_VERSION, old)
    # A newer hook may use a sidecar schema this installer cannot validate.
    missing = _missing_terse_artifacts(validate_sidecar=not newer)
    replace_script = "script" in missing or stale
    if replace_script:
        _copy_terse_script()
    if replace_script or "sidecar" in missing:
        _write_terse_sidecar()
    if missing:
        _append_self_heal_log("restore_terse_hook", f"missing={','.join(missing)}")
    elif replace_script:
        _append_self_heal_log("update_terse_hook", f"{old or 'unknown'} -> {TERSE_HOOK_VERSION}")
    _self_heal_terse_reminder()
    _self_heal_codex_terse()


def _self_heal_terse_reminder() -> None:
    """Backfill the per-message reminder hook when terse mode is on but the
    UserPromptSubmit entry or its script is missing — e.g. a user who enabled terse
    mode before this hook existed upgrades and self-heal installs it. A script that is
    present but stale is replaced too, the same way the SessionStart hook is kept current."""
    script_missing = not TERSE_REMINDER_HOOK_TARGET.exists()
    entry_missing = not is_terse_reminder_enabled()
    old = _installed_terse_reminder_version()
    replace_script = script_missing or setup_hook.is_older(old, TERSE_REMINDER_HOOK_VERSION)
    if replace_script:
        _copy_terse_reminder_script()
    if entry_missing:
        settings = _load_settings()
        _register_terse_reminder(settings)
        _save_settings(settings)
    if script_missing or entry_missing:
        parts: list[str] = []
        if script_missing:
            parts.append("script")
        if entry_missing:
            parts.append("entry")
        _append_self_heal_log("restore_terse_reminder_hook", f"missing={','.join(parts)}")
    elif replace_script:
        _append_self_heal_log(
            "update_terse_reminder_hook",
            f"{old or 'unknown'} -> {TERSE_REMINDER_HOOK_VERSION}",
        )


def _migrate_resume_matcher_if_needed() -> None:
    settings = _load_settings()
    entries = _session_start_list(settings)
    if not entries:
        return
    changed = False
    updated: list[Any] = []
    for entry in entries:
        if not isinstance(entry, dict) or not _is_resume_entry(entry):
            updated.append(entry)
            continue
        if entry.get("matcher") == RESUME_MATCHER:
            updated.append(entry)
            continue
        hooks = entry.get("hooks")
        if not isinstance(hooks, list):
            updated.append(entry)
            continue
        ours = [
            hook
            for hook in hooks
            if isinstance(hook, dict)
            and isinstance(hook.get("command"), str)
            and _command_owns_script(hook["command"], _RESUME_MARKERS)
        ]
        others = [hook for hook in hooks if hook not in ours]
        if others:
            updated.append({**entry, "hooks": others})
        updated.append({**entry, "matcher": RESUME_MATCHER, "hooks": ours})
        changed = True
    if changed:
        settings["hooks"]["SessionStart"] = updated
        _save_settings(settings)


def _migrate_resume_command_if_needed() -> None:
    settings = _load_settings()
    entries = _session_start_list(settings)
    if not entries:
        return
    new_command = _resume_command()
    changed = False
    for entry in entries:
        if not isinstance(entry, dict) or not _is_resume_entry(entry):
            continue
        hooks = entry.get("hooks")
        if not isinstance(hooks, list):
            continue
        for hook in hooks:
            if not isinstance(hook, dict):
                continue
            command = hook.get("command")
            if (
                not isinstance(command, str)
                or not _command_owns_script(command, _RESUME_MARKERS)
                or command == new_command
            ):
                continue
            hook["command"] = new_command
            changed = True
    if not changed:
        return
    _save_settings(settings)
    _append_self_heal_log(
        "migrate_resume_command",
        f"{_resolve_resume_source()} -> {RESUME_HOOK_TARGET}",
    )


def _missing_resume_artifacts() -> list[str]:
    missing: list[str] = []
    if not RESUME_HOOK_TARGET.exists():
        missing.append("script")
    if not RESUME_PROMPT_SIDECAR.exists():
        missing.append("sidecar")
    return missing


def _resume_restore_context(missing: list[str]) -> str:
    parts = [f"missing={','.join(missing)}"]
    elapsed = _seconds_since_last_self_heal("restore_resume_hook")
    if elapsed is not None:
        parts.append(f"seconds_since_previous_restore={elapsed}")
    command = _installed_resume_command()
    if command:
        source = _resolve_resume_source().as_posix()
        target = RESUME_HOOK_TARGET.as_posix()
        if source in command:
            parts.append("registered=source")
        elif target in command:
            parts.append("registered=target")
        else:
            parts.append("registered=other")
    recent = _recent_claude_dir_changes()
    if recent:
        parts.append(f"recent_claude_entries={recent}")
    return "; ".join(parts)


def _seconds_since_last_self_heal(action: str) -> int | None:
    try:
        settings = _load_settings()
    except SystemExit:
        return None
    usage_settings = settings.get(BACKUP_KEY)
    if not isinstance(usage_settings, dict):
        return None
    log = usage_settings.get("selfHealLog")
    if not isinstance(log, list):
        return None
    for entry in reversed(log):
        if not isinstance(entry, dict) or entry.get("action") != action:
            continue
        timestamp = entry.get("timestamp")
        if not isinstance(timestamp, str):
            continue
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError:
            continue
        return max(0, int((datetime.now(UTC) - parsed).total_seconds()))
    return None


def _installed_resume_command() -> str:
    try:
        settings = _load_settings()
    except SystemExit:
        return ""
    entries = _session_start_list(settings)
    if not entries:
        return ""
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        hooks = entry.get("hooks")
        if not isinstance(hooks, list):
            continue
        for hook in hooks:
            if not isinstance(hook, dict):
                continue
            command = hook.get("command")
            if isinstance(command, str) and any(marker in command for marker in _RESUME_MARKERS):
                return command
    return ""


def _recent_claude_dir_changes(limit: int = 6) -> str:
    root = RESUME_HOOK_TARGET.parent
    try:
        entries = sorted(
            (entry for entry in root.iterdir()),
            key=lambda entry: entry.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return ""
    result: list[str] = []
    now = datetime.now(UTC).timestamp()
    for entry in entries[:limit]:
        try:
            stat_result = entry.stat()
        except OSError:
            continue
        age = max(0, int(now - stat_result.st_mtime))
        kind = "dir" if entry.is_dir() else "file"
        result.append(f"{entry.name}:{kind}:{age}s")
    return ",".join(result)


def _append_self_heal_log(action: str, detail: str) -> None:
    target_dir = RESUME_HOOK_TARGET.parent
    # Not usage-status.lock: that one guards the high-frequency statusline
    # writes to a different file, and sharing it would serialize them here.
    lock_file = target_dir / "usage-settings.lock"
    target_dir.mkdir(parents=True, exist_ok=True)
    lock_fd = os.open(lock_file, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        with _exclusive_lock(lock_fd):
            settings = _load_settings()
            usage_settings = settings.get(BACKUP_KEY)
            if not isinstance(usage_settings, dict):
                usage_settings = {}
                settings[BACKUP_KEY] = usage_settings
            log = usage_settings.get("selfHealLog")
            if not isinstance(log, list):
                log = []
            log.append(
                {
                    "timestamp": (
                        datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                    ),
                    "action": action,
                    "detail": detail,
                }
            )
            usage_settings["selfHealLog"] = log[-20:]
            _save_settings(settings)
    finally:
        os.close(lock_fd)


def _run_quietly(func: Any, *args: Any, **kwargs: Any) -> Any:
    if os.environ.get("USAGE_DEBUG") == "1":
        return func(*args, **kwargs)
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        return func(*args, **kwargs)


def _debug_self_heal_failure(action: str, exc: BaseException) -> None:
    if os.environ.get("USAGE_DEBUG") == "1":
        print(f"usage self-heal {action} failed: {type(exc).__name__}: {exc}", file=sys.stderr)


def _self_heal_codex_provider(*, selected_only: bool) -> None:
    try:
        from installer import codex_statusline, statusline_settings

        wanted = (
            codex_statusline.is_selected()
            if selected_only
            else setup_hook.CODEX_CONFIG.is_file() and statusline_settings._statusline_enabled()
        )
        if (
            wanted
            and (not codex_statusline.is_setup() or codex_statusline.script_is_stale())
            and codex_statusline.setup()
        ):
            _append_self_heal_log("setup_codex_provider", "installed or updated Codex provider")
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("setup_codex_provider", exc)


def _self_heal_statuslines() -> None:
    """Best-effort startup repair for usage-owned status lines."""
    # The Claude checks below can return early; an existing Codex provider is separate.
    _self_heal_codex_provider(selected_only=True)
    try:
        settings = _load_settings()
        state = _detect_current_state(settings)
        if state in {"external", "legacy-tt"}:
            return
        _migrate_bundled_python_commands_if_needed(settings)
        setup_hook._migrate_windows_statusline_command_if_needed(settings)
        usage_settings = settings.get(BACKUP_KEY)
        statusline_disabled = (
            isinstance(usage_settings, dict) and setup_hook.DISABLED_SL_KEY in usage_settings
        )
        if not is_setup() and "statusLine" not in settings and not statusline_disabled:
            exit_code = _run_quietly(setup)
            if exit_code == 0:
                _append_self_heal_log("install_hook", "initial setup")
            return
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("install_hook", exc)

    try:
        state = _detect_current_state()
        if state in {"external", "legacy-tt"}:
            return
        old_version = _installed_hook_version()
        if needs_update():
            _run_quietly(update_hook)
            detail = f"{old_version or 'not installed'} -> {HOOK_VERSION}"
            _append_self_heal_log("update_hook", detail)
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("update_hook", exc)

    try:
        state = _detect_current_state()
        if state in {"external", "legacy-tt"}:
            return
        old_version = _installed_forwarder_version()
        if forwarder_needs_update():
            _run_quietly(update_forwarder)
            detail = f"{old_version or 'unknown'} -> {FORWARDER_VERSION}"
            _append_self_heal_log("update_forwarder", detail)
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("update_forwarder", exc)

    try:
        state = _detect_current_state()
        if state in {"external", "legacy-tt"}:
            return
        if not _statusline_command_target_exists() and state in {"us-direct", "us-forwarder"}:
            _copy_hook_script()
            _copy_forwarder_script()
            _append_self_heal_log("restore_hook_scripts", "statusLine command target missing")
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("restore_hook_scripts", exc)

    try:
        from installer import statusline_settings

        if (
            setup_hook.AGY_SETTINGS.is_file()
            and statusline_settings._statusline_enabled()
            and (not setup_hook.is_agy_setup() or setup_hook._agy_hook_script_is_stale())
            and setup_hook._setup_agy()
        ):
            _append_self_heal_log("setup_agy", "installed or updated Antigravity status line")
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("setup_agy", exc)

    try:
        from installer import statusline_settings

        if (
            setup_hook.GROK_SETTINGS.is_file()
            and statusline_settings._statusline_enabled()
            and (not setup_hook.is_grok_setup() or setup_hook._grok_hook_script_is_stale())
            and setup_hook._setup_grok()
        ):
            _append_self_heal_log("setup_grok", "installed or updated Grok status line")
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("setup_grok", exc)

    try:
        result = _read_codex_config() if setup_hook.CODEX_CONFIG.is_file() else None
        if (
            result is not None
            and setup_hook._codex_status_line(result[1]) in setup_hook.LEGACY_CODEX_STATUS_LINES
        ):
            setup_hook._setup_codex()
            result = _read_codex_config()
            if (
                result is not None
                and setup_hook._codex_status_line(result[1]) == setup_hook.CODEX_STATUS_LINE
            ):
                _append_self_heal_log("setup_codex", "upgraded Codex status line segments")
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("setup_codex", exc)

    _self_heal_codex_provider(selected_only=False)


def self_heal() -> None:
    """Repair status lines and independently repair opt-in session hooks."""
    _self_heal_statuslines()

    try:
        _self_heal_resume()
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("resume_hook", exc)

    try:
        _self_heal_quota_aware()
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("quota_aware_hook", exc)

    try:
        _self_heal_terse_mode()
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            raise
        _debug_self_heal_failure("terse_hook", exc)


def _resolve_quota_aware_source() -> Path:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_quota_aware.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_quota_aware.py",
    ]
    for path in paths:
        if path.exists():
            return path
    raise SystemExit(_t("setup_hook_source_missing", tried=", ".join(map(str, paths))))


def _quota_aware_command() -> str:
    return f"{_shell_arg(_find_system_python())} {_shell_arg(str(QUOTA_AWARE_HOOK_TARGET))}"


def _copy_quota_aware_script() -> None:
    QUOTA_AWARE_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(_resolve_quota_aware_source(), QUOTA_AWARE_HOOK_TARGET)
    QUOTA_AWARE_HOOK_TARGET.chmod(
        QUOTA_AWARE_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def is_quota_aware_enabled() -> bool:
    try:
        entries = _user_prompt_submit_list(_load_settings())
    except SystemExit:
        return False
    return any(_is_hook_entry(entry, _QUOTA_AWARE_MARKERS) for entry in entries or [])


def enable_quota_aware() -> int:
    if not setup_hook._claude_settings_dir_exists():
        print(_t("setup_no_claude_code"), file=sys.stderr)
        return 1
    _copy_quota_aware_script()
    settings = _load_settings()
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        settings["hooks"] = hooks
    entries = _user_prompt_submit_list(settings) or []
    hooks["UserPromptSubmit"] = [
        kept
        for entry in entries
        if (kept := _strip_hook_entries(entry, _QUOTA_AWARE_MARKERS)) is not None
    ] + [
        {
            "matcher": QUOTA_AWARE_MATCHER,
            "hooks": [{"type": "command", "command": _quota_aware_command()}],
        }
    ]
    _save_settings(settings)
    print(_t("quota_aware_enabled_msg"))
    print(_t("setup_claude_restart_required"))
    return 0


def disable_quota_aware() -> int:
    settings = _load_settings()
    entries = _user_prompt_submit_list(settings)
    if entries is not None:
        kept = [
            item
            for entry in entries
            if (item := _strip_hook_entries(entry, _QUOTA_AWARE_MARKERS)) is not None
        ]
        if kept != entries:
            hooks = settings["hooks"]
            if kept:
                hooks["UserPromptSubmit"] = kept
            else:
                hooks.pop("UserPromptSubmit", None)
            if not hooks:
                settings.pop("hooks", None)
            _save_settings(settings)
    if QUOTA_AWARE_HOOK_TARGET.exists():
        QUOTA_AWARE_HOOK_TARGET.unlink()
    print(_t("quota_aware_disabled_msg"))
    return 0


def _installed_quota_aware_version() -> str | None:
    try:
        for line in QUOTA_AWARE_HOOK_TARGET.read_text(encoding="utf-8").splitlines():
            if line.startswith("__version__"):
                return line.partition("=")[2].strip().strip("\"'")
    except (OSError, UnicodeError):
        pass
    return None


def _self_heal_quota_aware() -> None:
    if not is_quota_aware_enabled():
        return
    old = _installed_quota_aware_version()
    if setup_hook.is_older(old, QUOTA_AWARE_HOOK_VERSION):
        _copy_quota_aware_script()
        _append_self_heal_log(
            "update_quota_aware_hook", f"{old or 'unknown'} -> {QUOTA_AWARE_HOOK_VERSION}"
        )
    if sys.platform != "win32":
        return
    settings = _load_settings()
    stale_hooks = []
    for entry in _user_prompt_submit_list(settings) or []:
        hooks = entry.get("hooks") if isinstance(entry, dict) else None
        for hook in hooks if isinstance(hooks, list) else []:
            command = hook.get("command") if isinstance(hook, dict) else None
            if (
                isinstance(command, str)
                and _command_owns_script(command, _QUOTA_AWARE_MARKERS)
                and setup_hook._windows_command_python_missing(command)
            ):
                stale_hooks.append(hook)
    if not stale_hooks:
        return
    try:
        new_command = _quota_aware_command()
    except SystemExit:
        return
    if all(hook["command"] == new_command for hook in stale_hooks):
        return
    for hook in stale_hooks:
        hook["command"] = new_command
    _save_settings(settings)
    _append_self_heal_log("migrate_windows_quota_aware", "Python interpreter path no longer exists")
