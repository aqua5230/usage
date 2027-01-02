# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Install or remove usage's statusLine hook for Claude Code.

Claude Code calls the command configured in ~/.claude/settings.json statusLine
and sends session JSON on stdin whenever it refreshes the status line. The
installer copies usage_hooks/usage_statusline.py to ~/.claude/usage-statusline.py and points
statusLine at it, so the main app can read a local status file.

The previous statusLine is backed up under settings["usage"]["previousStatusLine"]
and restored by unsetup.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from ctypes import wintypes
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import Any, cast

from loaders.claude_paths import claude_home
from loaders.codex_paths import codex_home
from usage_common.i18n import t as _t
from usage_common.subprocess_utils import hidden_console_kwargs

HOOK_TARGET = Path(os.path.expanduser("~/.claude/usage-statusline.py"))
FORWARDER_TARGET = Path(os.path.expanduser("~/.claude/usage-statusline-forwarder.py"))
STATUS_FILE = Path(os.path.expanduser("~/.claude/usage-status.json"))
AGY_SETTINGS = Path(os.path.expanduser("~/.gemini/antigravity-cli/settings.json"))
AGY_HOOK_VERSION = "1.0.0"
AGY_HOOK_TARGET = Path(os.path.expanduser("~/.gemini/antigravity-cli/usage-statusline-agy.py"))
AGY_PREVIOUS_STATUSLINE = Path(
    os.path.expanduser("~/.gemini/antigravity-cli/usage-previous-statusline.json")
)
GROK_SETTINGS = Path(os.path.expanduser("~/.grok/config.toml"))
GROK_HOOK_TARGET = Path(os.path.expanduser("~/.grok/usage-statusline-grok.py"))
GROK_PREVIOUS_STATUSLINE = Path(os.path.expanduser("~/.grok/usage-previous-statusline-grok.json"))
CODEX_CONFIG = codex_home() / "config.toml"
CODEX_BACKUP = codex_home() / "usage-backup.json"
# LEGACY_TT_* / tokenTracker / tt-* below are MIGRATION-ONLY constants for users
# upgrading from the third-party tool stormzhang/token-tracker. They are NOT links
# to any in-repo module or external directory. Do not investigate or "go look" for
# a token-tracker source. It does not exist in this repository or on this machine.
LEGACY_CODEX_BACKUP = codex_home() / "tt-backup.json"
CODEX_STATUS_LINE = [
    "project",
    "git-branch",
    "five-hour-limit",
    "weekly-limit",
    "context-remaining",
    "used-tokens",
    "model-with-reasoning",
]
LEGACY_CODEX_STATUS_LINES: list[list[str]] = [
    [
        "project",
        "five-hour-limit",
        "weekly-limit",
        "context-remaining",
        "model-with-reasoning",
    ]
]
LEGACY_NAME = "usag"
LEGACY_HOOK_TARGET = Path(os.path.expanduser(f"~/.claude/{LEGACY_NAME}-statusline.py"))
LEGACY_STATUS_FILE = Path(os.path.expanduser(f"~/.claude/{LEGACY_NAME}-status.json"))
LEGACY_TT_HOOK_TARGET = Path(os.path.expanduser("~/.claude/tt-statusline.py"))
BACKUP_KEY = "usage"
LEGACY_TT_BACKUP_KEY = "tokenTracker"
LEGACY_BACKUP_KEY = LEGACY_NAME
PREV_SL_KEY = "previousStatusLine"
# Where the status-line switch parks the live statusLine while it is off, so it
# never overwrites the pre-install backup under PREV_SL_KEY.
DISABLED_SL_KEY = "disabledStatusLine"
HOOK_VERSION = "1.31"
FORWARDER_VERSION = "1.1"
# Antigravity's Go runner hands its status-line command to cmd.exe unquoted, so
# every character cmd.exe treats specially has to be kept out of the path.
_CMD_UNSAFE_CHARACTERS = '"&|^<>()'
_SL_REGEX = re.compile(r"(?m)^[ \t]*status_line\s*=\s*\[.*?\]", re.DOTALL)
_TABLE_REGEX = re.compile(r"(?m)^[ \t]*\[[^\]\n]+\][ \t]*(?:#.*)?$")


def _claude_settings_path() -> Path:
    return claude_home() / "settings.json"


def _claude_install_exists() -> bool:
    return _claude_settings_path().parent.exists() or Path(os.path.expanduser("~/.claude")).exists()


def _claude_settings_dir_exists() -> bool:
    return _claude_settings_path().parent.exists()


def configure_windows_utf8_output() -> None:
    """Prevent Windows legacy console encodings from rejecting CLI messages."""
    if os.name != "nt":
        return
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, OSError, ValueError):
            # Test runners and embedders may replace the TextIOWrapper streams.
            cast(Any, stream).reconfigure(encoding="utf-8")


def _resolve_hook_source() -> Path:
    # installer/ is one level below the repo root; hook sources live in usage_hooks/.
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_statusline.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_statusline.py",
    ]
    for path in paths:
        if path.exists():
            return path
    tried = ", ".join(str(path) for path in paths)
    raise SystemExit(_t("setup_hook_source_missing", tried=tried))


def _resolve_forwarder_source() -> Path:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_statusline_forwarder.py",
        (
            Path(sys.executable).resolve().parent.parent
            / "Resources"
            / "usage_statusline_forwarder.py"
        ),
    ]
    for path in paths:
        if path.exists():
            return path
    tried = ", ".join(str(path) for path in paths)
    raise SystemExit(_t("setup_forwarder_source_missing", tried=tried))


def _resolve_agy_hook_source() -> Path | None:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_statusline_agy.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_statusline_agy.py",
    ]
    return next((path for path in paths if path.exists()), None)


def _agy_hook_script_is_stale() -> bool:
    """Return whether the deployed Antigravity hook differs from its source."""
    source = _resolve_agy_hook_source()
    if source is None:
        return False
    if not AGY_HOOK_TARGET.is_file():
        return True
    return AGY_HOOK_TARGET.read_bytes() != source.read_bytes()


def _resolve_grok_hook_source() -> Path | None:
    paths = [
        Path(__file__).resolve().parent.parent / "usage_hooks" / "usage_statusline_grok.py",
        Path(sys.executable).resolve().parent.parent / "Resources" / "usage_statusline_grok.py",
    ]
    return next((path for path in paths if path.exists()), None)


def _grok_hook_script_is_stale() -> bool:
    """Return whether the deployed Grok hook differs from its source."""
    source = _resolve_grok_hook_source()
    if source is None:
        return False
    if not GROK_HOOK_TARGET.is_file():
        return True
    return GROK_HOOK_TARGET.read_bytes() != source.read_bytes()


def _statusline_command() -> str:
    # Prefer a standalone system python, not a venv; the hook is stdlib-only.
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(HOOK_TARGET))}"


def _statusline_command_target_exists() -> bool:
    settings = _load_settings()
    sl = settings.get("statusLine")
    if not isinstance(sl, dict):
        return True
    command = sl.get("command")
    if not isinstance(command, str):
        return True
    try:
        parts = shlex.split(command, posix=sys.platform != "win32")
    except ValueError:
        return True
    for part in parts:
        part = part.strip('"')
        if "statusline" not in part or not part.endswith(".py"):
            continue
        return Path(os.path.expanduser(part)).exists()
    return True


def _is_working_python(path: str) -> bool:
    """Return whether ``path`` can run as a Python interpreter."""
    try:
        result = subprocess.run(
            [path, "--version"],
            capture_output=True,
            timeout=3,
            stdin=subprocess.DEVNULL,
            **hidden_console_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def _find_system_python() -> str:
    if sys.platform == "win32":
        executable = sys.executable
        if executable and not getattr(sys, "frozen", False) and _is_ascii_path(executable):
            return executable
        # Claude Code can fail to spawn a command containing non-ASCII paths
        # on Windows.  The hook is stdlib-only, so an ASCII-path Python from
        # PATH (or the Windows launcher) is preferable to this app's venv.
        for candidate in (shutil.which("python"), shutil.which("py")):
            if candidate and _is_ascii_path(candidate) and _is_working_python(candidate):
                return candidate
        raise SystemExit(_t("setup_windows_python_missing"))
    if os.path.exists("/usr/bin/python3"):
        return "/usr/bin/python3"
    executable = sys.executable
    if ".app/Contents" not in executable:
        return executable
    return shutil.which("python3") or "python3"


def _is_ascii_path(value: str) -> bool:
    return value.isascii()


def _shell_arg(value: str) -> str:
    if sys.platform == "win32":
        # Claude Code runs statusLine commands through Git Bash when it is
        # installed.  Backslashes are escape characters there, while forward
        # slashes also work in PowerShell, so emit the portable Windows form.
        value = value.replace("\\", "/")
        if not _is_ascii_path(value):
            raise SystemExit(_t("setup_windows_non_ascii_command_path", path=value))
        return subprocess.list2cmdline([value])
    return shlex.quote(value)


def _get_windows_short_path(value: str) -> str:
    """Return ``value`` in its existing Win32 8.3 short-path form."""
    library_name = "WinDLL"
    win_dll: Any = getattr(ctypes, library_name)
    get_short_path_name = win_dll("kernel32", use_last_error=True).GetShortPathNameW
    get_short_path_name.argtypes = (
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
    )
    get_short_path_name.restype = wintypes.DWORD

    size = 260
    while True:
        buffer = ctypes.create_unicode_buffer(size)
        written = get_short_path_name(value, buffer, size)
        if written == 0:
            function_name = "get_last_error"
            get_last_error: Any = getattr(ctypes, function_name)
            error_code = get_last_error()
            raise OSError(
                error_code,
                f"GetShortPathNameW failed for {value!r}",
                value,
            )
        if written < size:
            return buffer.value
        size = written + 1


def _cmd_unsafe_reason(value: str) -> str | None:
    """Say why ``value`` cannot sit unquoted in a cmd.exe command line."""
    problems = []
    if " " in value:
        problems.append("spaces")
    unsafe = sorted({char for char in value if char in _CMD_UNSAFE_CHARACTERS})
    if unsafe:
        problems.append("unsafe cmd.exe characters " + ", ".join(repr(char) for char in unsafe))
    return " and ".join(problems) or None


def _agy_windows_command_path(value: str, description: str) -> str:
    """Make a path safe for Antigravity's cmd.exe status-line runner."""
    value = value.replace("/", "\\")
    reason = _cmd_unsafe_reason(value)
    if reason is None:
        return value

    try:
        short_path = _get_windows_short_path(value).replace("/", "\\")
    except OSError as exc:
        raise RuntimeError(
            f"Antigravity cannot use the {description} because its path contains {reason} "
            f"and Windows could not obtain an 8.3 short path for {value!r}. Ensure the "
            "file exists and enable or create 8.3 short names for this volume/path, or "
            "move it to a path without spaces or unsafe cmd.exe characters, then retry."
        ) from exc

    short_reason = _cmd_unsafe_reason(short_path)
    if short_reason is not None:
        raise RuntimeError(
            f"Antigravity cannot use the {description} because its path contains {reason} "
            f"and Windows returned no usable 8.3 short path: {short_path!r} still contains "
            f"{short_reason}. Enable or create 8.3 short names for this volume/path, or "
            "move it to a path without spaces or unsafe cmd.exe characters, then retry."
        )
    return short_path


def _find_agy_python() -> str:
    """Prefer a working space-free interpreter for Antigravity on Windows."""
    python = _find_system_python()
    if sys.platform != "win32" or " " not in python:
        return python
    for name in ("python", "py"):
        candidate = shutil.which(name)
        if (
            candidate
            and " " not in candidate
            and _is_ascii_path(candidate)
            and _is_working_python(candidate)
        ):
            return candidate
    return python


def _find_grok_python() -> str:
    """Prefer a working space-free interpreter for Grok on Windows."""
    return _find_agy_python()


def _forwarder_command() -> str:
    python = _find_system_python()
    return f"{_shell_arg(python)} {_shell_arg(str(FORWARDER_TARGET))}"


def _uses_bundled_app_python(command: str) -> bool:
    return ".app/Contents" in command


def _windows_command_python_missing(command: str) -> bool:
    try:
        args = shlex.split(command, posix=False)
    except ValueError:
        return False
    if not args:
        return False
    python = args[0].strip("\"'")
    path = Path(python)
    return (PureWindowsPath(python).is_absolute() or path.is_absolute()) and not path.exists()


def _migrate_windows_statusline_command_if_needed(
    settings: dict[str, Any] | None = None,
) -> None:
    """Repair Windows usage commands with missing Python or incompatible paths."""
    if sys.platform != "win32":
        return
    data = _load_settings() if settings is None else settings
    sl = data.get("statusLine")
    if not isinstance(sl, dict):
        return
    command = sl.get("command")
    if not isinstance(command, str):
        return
    missing_python = _windows_command_python_missing(command)
    if not missing_python and "\\" not in command and command.isascii():
        return
    if _command_references(command, FORWARDER_TARGET.name):
        make_command = _forwarder_command
    elif _command_references(command, HOOK_TARGET.name):
        make_command = _statusline_command
    else:
        return
    try:
        new_command = make_command()
    except SystemExit:
        return
    if command == new_command:
        return
    sl["command"] = new_command
    _save_settings(data)
    detail = (
        "Python interpreter path no longer exists"
        if missing_python
        else "backslash/non-ASCII paths -> ASCII forward-slash command"
    )
    _append_hook_repair_log("migrate_windows_statusline", detail)


def _append_hook_repair_log(action: str, detail: str) -> None:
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
            if _command_references(command, FORWARDER_TARGET.name):
                new_command = _forwarder_command()
                if command != new_command:
                    sl["command"] = new_command
                    changed = True
                    details.append("statusLine=forwarder")
            elif _command_references(command, HOOK_TARGET.name):
                new_command = _statusline_command()
                if command != new_command:
                    sl["command"] = new_command
                    changed = True
                    details.append("statusLine=direct")

    if not changed:
        return
    _save_settings(data)
    _append_hook_repair_log("migrate_bundled_python", ", ".join(details))


def _command_references(command: str, filename: str) -> bool:
    return bool(re.search(rf"(?:^|[\s/\\'\"]){re.escape(filename)}(?=$|[\s'\"])", command))


def _is_usage_hook(sl: object) -> bool:
    if not isinstance(sl, dict):
        return False
    cmd = sl.get("command")
    return isinstance(cmd, str) and (
        _command_references(cmd, FORWARDER_TARGET.name)
        or _command_references(cmd, HOOK_TARGET.name)
    )


def _is_legacy_tt_hook(sl: object) -> bool:
    if not isinstance(sl, dict):
        return False
    cmd = sl.get("command")
    return isinstance(cmd, str) and _command_references(cmd, LEGACY_TT_HOOK_TARGET.name)


def _detect_current_state(settings: dict[str, Any] | None = None) -> str:
    """Return 'none' | 'us-direct' | 'us-forwarder' | 'legacy-tt' | 'external'."""
    data = _load_settings() if settings is None else settings
    sl = data.get("statusLine")
    if not isinstance(sl, dict):
        return "none"
    cmd = sl.get("command")
    if not isinstance(cmd, str) or not cmd.strip():
        return "none"
    if _command_references(cmd, FORWARDER_TARGET.name):
        return "us-forwarder"
    if _command_references(cmd, HOOK_TARGET.name):
        return "us-direct"
    if _command_references(cmd, LEGACY_TT_HOOK_TARGET.name):
        return "legacy-tt"
    return "external"


def current_hook_state() -> str:
    """Return the installed Claude statusLine hook state."""
    return _detect_current_state()


def _migrate_from_legacy_usage() -> None:
    changed = False
    claude_settings = _claude_settings_path()

    for path in (LEGACY_HOOK_TARGET, LEGACY_STATUS_FILE):
        try:
            if path.exists():
                path.unlink()
                changed = True
        except OSError as exc:
            print(_t("setup_legacy_file_remove_failed", path=path, error=exc))

    settings: dict[str, Any] | None = None
    try:
        if claude_settings.exists():
            with claude_settings.open(encoding="utf-8-sig") as f:
                data = json.load(f)
            if isinstance(data, dict):
                settings = data
            else:
                print(_t("setup_legacy_settings_not_object", path=claude_settings))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(_t("setup_legacy_settings_read_failed", error=exc))

    if settings is not None:
        try:
            sl = settings.get("statusLine")
            cmd = sl.get("command") if isinstance(sl, dict) else None
            if (
                isinstance(cmd, str)
                and f"{LEGACY_NAME}-statusline" in cmd
                and not _command_references(cmd, HOOK_TARGET.name)
            ):
                settings.pop("statusLine", None)
                changed = True
        except Exception as exc:
            print(_t("setup_legacy_statusline_cleanup_failed", error=exc))

        try:
            legacy_backup = settings.pop(LEGACY_BACKUP_KEY, None)
            legacy_tt_backup = settings.pop(LEGACY_TT_BACKUP_KEY, None)
            current_backup = settings.get(BACKUP_KEY)
            merged: dict[str, Any] = {}
            if isinstance(legacy_backup, dict):
                merged.update(legacy_backup)
            if isinstance(legacy_tt_backup, dict):
                merged.update(legacy_tt_backup)
            if isinstance(merged, dict) and merged:
                if isinstance(current_backup, dict):
                    settings[BACKUP_KEY] = {**merged, **current_backup}
                else:
                    settings[BACKUP_KEY] = merged
                changed = True
            elif legacy_backup is not None or legacy_tt_backup is not None:
                changed = True
        except Exception as exc:
            print(_t("setup_legacy_backup_migrate_failed", error=exc))

        if changed:
            try:
                _save_settings(settings)
            except Exception as exc:
                print(_t("setup_legacy_settings_write_failed", error=exc))

    if changed:
        print(_t("setup_legacy_migrated", name=LEGACY_NAME))


def _load_settings() -> dict[str, Any]:
    claude_settings = _claude_settings_path()
    if not claude_settings.exists():
        return {}
    try:
        with claude_settings.open(encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(_t("setup_settings_read_failed", path=claude_settings, error=exc)) from exc
    if not isinstance(data, dict):
        raise SystemExit(_t("setup_settings_not_object", path=claude_settings))
    return data


def _atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    resolved_path = path.resolve()
    resolved_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(dir=resolved_path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding=encoding) as f:
            f.write(content)
        os.replace(tmp_path, resolved_path)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)


def _save_settings(data: dict[str, Any]) -> None:
    payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(_claude_settings_path(), payload)


def _agy_statusline_command() -> str:
    python = _find_agy_python() if sys.platform == "win32" else "/usr/bin/python3"
    if sys.platform == "win32":
        python = _agy_windows_command_path(python, "Python interpreter")
        hook_target = _agy_windows_command_path(str(AGY_HOOK_TARGET), "status-line hook")
        return f"{python} {hook_target}"
    return f"{_shell_arg(python)} {_shell_arg(str(AGY_HOOK_TARGET))}"


def _is_agy_usage_hook(status_line: object) -> bool:
    if not isinstance(status_line, dict):
        return False
    command = status_line.get("command")
    return isinstance(command, str) and "usage-statusline-agy.py" in command


def _load_agy_json(path: Path) -> object | None:
    try:
        return cast(object, json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _setup_agy() -> bool:
    """Install Antigravity's status line without creating an absent settings file."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    if not AGY_SETTINGS.is_file():
        return False
    settings = _load_agy_json(AGY_SETTINGS)
    if not isinstance(settings, dict):
        return False
    source = _resolve_agy_hook_source()
    if source is None:
        return False

    existing = settings.get("statusLine")
    if AGY_PREVIOUS_STATUSLINE.exists():
        if _load_agy_json(AGY_PREVIOUS_STATUSLINE) is None:
            return False
    elif existing is not None and not _is_agy_usage_hook(existing):
        try:
            _atomic_write_text(
                AGY_PREVIOUS_STATUSLINE,
                json.dumps(existing, indent=2, ensure_ascii=False) + "\n",
            )
        except OSError:
            return False

    try:
        AGY_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, AGY_HOOK_TARGET)
        AGY_HOOK_TARGET.chmod(
            AGY_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )
        settings["statusLine"] = {
            "type": "command",
            "command": _agy_statusline_command(),
            "enabled": True,
        }
        _atomic_write_text(
            AGY_SETTINGS,
            json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
        )
    except OSError:
        return False
    return True


def _unsetup_agy() -> bool:
    """Remove usage's Antigravity status line and restore its sidecar backup."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    if not AGY_SETTINGS.is_file():
        return False
    settings = _load_agy_json(AGY_SETTINGS)
    if not isinstance(settings, dict):
        return False
    if not _is_agy_usage_hook(settings.get("statusLine")):
        return False

    previous: object | None = None
    if AGY_PREVIOUS_STATUSLINE.exists():
        previous = _load_agy_json(AGY_PREVIOUS_STATUSLINE)
        if previous is None:
            return False
        settings["statusLine"] = previous
    else:
        settings.pop("statusLine", None)

    try:
        _atomic_write_text(
            AGY_SETTINGS,
            json.dumps(settings, indent=2, ensure_ascii=False) + "\n",
        )
        AGY_PREVIOUS_STATUSLINE.unlink(missing_ok=True)
    except OSError:
        return False
    # AGY_HOOK_TARGET is deliberately left in place. Antigravity reads its
    # settings once at startup, so deleting the script races with any CLI that
    # is launching, and that session shows "Statusline Error: No such file"
    # for its whole lifetime. An unreferenced copy costs nothing.
    return True


def is_agy_setup() -> bool:
    """Return whether usage's Antigravity status line is fully installed."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    if not AGY_SETTINGS.is_file() or not AGY_HOOK_TARGET.is_file():
        return False
    settings = _load_agy_json(AGY_SETTINGS)
    if not isinstance(settings, dict):
        return False
    status_line = settings.get("statusLine")
    return (
        isinstance(status_line, dict)
        and status_line.get("type") == "command"
        and status_line.get("command") == _agy_statusline_command()
        and status_line.get("enabled") is True
    )


def _grok_windows_wrapper() -> Path:
    # Grok on Windows runs the whole command string as one program path, so the
    # interpreter and the script cannot be two words; a .cmd wrapper joins them.
    return GROK_HOOK_TARGET.with_suffix(".cmd")


def _grok_windows_wrapper_bytes() -> bytes:
    return f'@"{_find_grok_python()}" "%~dp0{GROK_HOOK_TARGET.name}"\r\n'.encode("ascii")


def _grok_statusline_command() -> str:
    if sys.platform == "win32":
        return _agy_windows_command_path(str(_grok_windows_wrapper()), "status-line wrapper")
    return f"{_shell_arg('/usr/bin/python3')} {_shell_arg(str(GROK_HOOK_TARGET))}"


def _read_grok_config() -> tuple[str, dict[str, Any]] | None:
    try:
        content = GROK_SETTINGS.read_text(encoding="utf-8")
        parsed = tomllib.loads(content)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return content, parsed


def _grok_status_line_table(content: str) -> tuple[int, int] | None:
    table = _find_table(content, "ui.status_line")
    if table is None:
        return None
    _body_start, section_end = _table_section(content, table)
    return table.start(), section_end


def _grok_status_line(parsed: dict[str, Any]) -> object:
    ui = parsed.get("ui")
    return ui.get("status_line") if isinstance(ui, dict) else None


def _is_grok_current_hook(status_line: object) -> bool:
    if not isinstance(status_line, dict):
        return False
    return (
        status_line.get("type") == "command"
        and status_line.get("command") == _grok_statusline_command()
    )


def _is_grok_usage_hook(status_line: object) -> bool:
    """Recognize usage's row, including one written for another interpreter or format."""
    if not isinstance(status_line, dict) or status_line.get("type") != "command":
        return False
    command = status_line.get("command")
    if isinstance(command, str) and (
        _command_references(command, GROK_HOOK_TARGET.name)
        or _command_references(command, _grok_windows_wrapper().name)
    ):
        return True
    try:
        return _is_grok_current_hook(status_line)
    except RuntimeError:
        return False


def _grok_status_line_toml() -> str:
    return (
        "[ui.status_line]\n"
        'type = "command"\n'
        f"command = {json.dumps(_grok_statusline_command(), ensure_ascii=False)}\n"
    )


def _read_grok_previous_statusline() -> str | None:
    try:
        return GROK_PREVIOUS_STATUSLINE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _grok_previous_is_usage_row(previous: str) -> bool:
    # Older setups compared the exact command, so a row usage wrote for another
    # interpreter could be saved as the user's own; restoring it would bring back usage.
    try:
        return _is_grok_usage_hook(_grok_status_line(tomllib.loads(previous)))
    except tomllib.TOMLDecodeError:
        return False


def _grok_windows_wrapper_is_current() -> bool:
    try:
        return _grok_windows_wrapper().read_bytes() == _grok_windows_wrapper_bytes()
    except OSError:
        return False


def _replace_grok_status_line(content: str, replacement: str) -> str | None:
    section = _grok_status_line_table(content)
    if section is None:
        separator = "\n" if content else ""
        candidate = content + separator + replacement
    else:
        start, end = section
        candidate = content[:start] + replacement + content[end:]
    if _validated_table_edit(content, candidate, "ui", "status_line") != candidate:
        return None
    return candidate


def _setup_grok() -> bool:
    """Install Grok's status line without creating an absent config file."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    result = _read_grok_config()
    if result is None:
        return False
    content, parsed = result
    source = _resolve_grok_hook_source()
    if source is None:
        return False

    section = _grok_status_line_table(content)
    existing = _grok_status_line(parsed)
    if GROK_PREVIOUS_STATUSLINE.exists():
        if _read_grok_previous_statusline() is None:
            return False
    elif section is not None and not _is_grok_usage_hook(existing):
        start, end = section
        try:
            _atomic_write_text(GROK_PREVIOUS_STATUSLINE, content[start:end])
        except OSError:
            return False

    try:
        GROK_HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, GROK_HOOK_TARGET)
        GROK_HOOK_TARGET.chmod(
            GROK_HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        )
        if sys.platform == "win32":
            # Written before the command: an 8.3 short path needs the file to exist.
            _grok_windows_wrapper().write_bytes(_grok_windows_wrapper_bytes())
    except OSError:
        return False
    replacement = _replace_grok_status_line(content, _grok_status_line_toml())
    if replacement is None:
        return False
    try:
        _atomic_write_text(GROK_SETTINGS, replacement)
    except OSError:
        return False
    return True


def _unsetup_grok() -> bool:
    """Remove usage's Grok status line and restore its raw TOML section."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    result = _read_grok_config()
    if result is None:
        return False
    content, parsed = result
    section = _grok_status_line_table(content)
    if section is None or not _is_grok_usage_hook(_grok_status_line(parsed)):
        return False

    start, end = section
    previous = None
    if GROK_PREVIOUS_STATUSLINE.exists():
        previous = _read_grok_previous_statusline()
        if previous is None:
            return False
    if previous is not None and not _grok_previous_is_usage_row(previous):
        restored = content[:start] + previous + content[end:]
    else:
        restored = content[:start] + content[end:]
        if start > 0 and restored[:start].endswith("\n"):
            restored = restored[: start - 1] + restored[start:]
    if _validated_table_edit(content, restored, "ui", "status_line") != restored:
        return False
    try:
        _atomic_write_text(GROK_SETTINGS, restored)
        GROK_PREVIOUS_STATUSLINE.unlink(missing_ok=True)
    except (OSError, tomllib.TOMLDecodeError):
        return False
    # GROK_HOOK_TARGET is deliberately left in place. Grok reads config.toml at
    # startup, so deleting it races with a CLI that is launching.
    return True


def is_grok_setup() -> bool:
    """Return whether usage's Grok status line is fully installed."""
    if sys.platform not in {"darwin", "win32"}:
        return False
    if not GROK_SETTINGS.is_file() or not GROK_HOOK_TARGET.is_file():
        return False
    if sys.platform == "win32" and not _grok_windows_wrapper_is_current():
        return False
    result = _read_grok_config()
    return result is not None and _is_grok_current_hook(_grok_status_line(result[1]))


def _copy_hook_script() -> None:
    hook_source = _resolve_hook_source()
    HOOK_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(hook_source, HOOK_TARGET)
    HOOK_TARGET.chmod(HOOK_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _copy_forwarder_script() -> None:
    forwarder_source = _resolve_forwarder_source()
    FORWARDER_TARGET.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(forwarder_source, FORWARDER_TARGET)
    FORWARDER_TARGET.chmod(
        FORWARDER_TARGET.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
    )


def _backup_existing_statusline(settings: dict[str, Any]) -> None:
    existing = settings.get("statusLine")
    if not existing or _is_usage_hook(existing):
        return
    backup = settings.get(BACKUP_KEY)
    if not isinstance(backup, dict):
        backup = {}
        settings[BACKUP_KEY] = backup
    if PREV_SL_KEY not in backup:
        backup[PREV_SL_KEY] = existing
        print(_t("setup_statusline_backed_up", backup_key=BACKUP_KEY, prev_key=PREV_SL_KEY))


def _status_line_toml(items: list[str]) -> str:
    if not items:
        return "status_line = []"
    body = ",\n".join(f"  {json.dumps(item, ensure_ascii=False)}" for item in items)
    return f"status_line = [\n{body},\n]"


def _find_table(content: str, name: str) -> re.Match[str] | None:
    return re.compile(rf"(?m)^[ \t]*\[{re.escape(name)}\][ \t]*(?:#.*)?$").search(content)


def _table_section(content: str, table: re.Match[str]) -> tuple[int, int]:
    """Return (start, end) offsets of ``table``'s body — from end of its header line up to
    (not including) the next top-level table header, or EOF."""
    next_table = _TABLE_REGEX.search(content[table.end() :])
    section_end = len(content) if next_table is None else table.end() + next_table.start()
    return table.end(), section_end


def _find_top_level_dotted_line(
    content: str, name: str, line_regex: re.Pattern[str]
) -> re.Match[str] | None:
    """Find ``name.<key>`` before the first TOML table header."""
    first_table = _TABLE_REGEX.search(content)
    top_level_end = len(content) if first_table is None else first_table.start()
    line_pattern = line_regex.pattern.removeprefix("(?m)").removeprefix(r"^[ \t]*")
    dotted_line = re.compile(rf"^[ \t]*{re.escape(name)}\.{line_pattern}", line_regex.flags)
    return dotted_line.search(content, 0, top_level_end)


def _validated_table_edit(content: str, candidate: str, name: str, key: str) -> str:
    """Reject edits that change anything except the requested TOML key."""
    try:
        before, after = tomllib.loads(content), tomllib.loads(candidate)
    except tomllib.TOMLDecodeError:
        return content

    def without_target(table: dict[str, Any], path: list[str]) -> None:
        part = path[0]
        if len(path) == 1:
            table.pop(part, None)
        elif isinstance(child := table.get(part), dict):
            without_target(child, path[1:])
            if not child:
                table.pop(part)

    path = [*name.split("."), key]
    without_target(before, path)
    without_target(after, path)
    return candidate if before == after else content


def _insert_table_line(content: str, name: str, line: str) -> str:
    def validated(candidate: str) -> str:
        return _validated_table_edit(content, candidate, name, next(iter(tomllib.loads(line))))

    table = _find_table(content, name)
    if table is None:
        subtable = re.compile(rf"(?m)^[ \t]*\[{re.escape(name)}\.").search(content)
        new_table = f"[{name}]\n{line}\n"
        if subtable is not None:
            candidate = content[: subtable.start()] + new_table + "\n" + content[subtable.start() :]
            return validated(candidate)

        first_table = _TABLE_REGEX.search(content)
        top_level_end = len(content) if first_table is None else first_table.start()
        dotted_key = re.compile(
            rf"(?m)^[ \t]*{re.escape(name)}\.[A-Za-z0-9_-]+[ \t]*=[^\n]*(?:\n|$)"
        )
        dotted_keys = list(dotted_key.finditer(content, 0, top_level_end))
        if dotted_keys:
            last_key = dotted_keys[-1]
            try:
                tomllib.loads(last_key.group().strip())
            except tomllib.TOMLDecodeError:
                return content
            separator = "" if content[: last_key.end()].endswith("\n") else "\n"
            dotted_line = f"{name}.{line}"
            candidate = (
                content[: last_key.end()]
                + separator
                + dotted_line
                + "\n"
                + content[last_key.end() :]
            )
            return validated(candidate)
        candidate = content.rstrip() + f"\n\n{new_table}"
        return validated(candidate)
    candidate = content[: table.end()] + f"\n{line}" + content[table.end() :]
    return validated(candidate)


def _replace_table_line(
    content: str, name: str, line_regex: re.Pattern[str], replacement: str
) -> str:
    def validated(candidate: str) -> str:
        return _validated_table_edit(
            content, candidate, name, next(iter(tomllib.loads(replacement)))
        )

    table = _find_table(content, name)
    if table is None:
        dotted_line = _find_top_level_dotted_line(content, name, line_regex)
        if dotted_line is None:
            return content
        matched = dotted_line.group()
        indent = matched[: len(matched) - len(matched.lstrip(" \t"))]
        candidate = (
            content[: dotted_line.start()]
            + f"{indent}{name}.{replacement}"
            + content[dotted_line.end() :]
        )
        return validated(candidate)
    start, end = _table_section(content, table)
    section = content[start:end]
    candidate = content[:start] + line_regex.sub(replacement, section, count=1) + content[end:]
    return validated(candidate)


def _remove_table_line(content: str, name: str, line_regex: re.Pattern[str], key: str) -> str:
    def validated(candidate: str) -> str:
        return _validated_table_edit(content, candidate, name, key)

    table = _find_table(content, name)
    if table is None:
        dotted_line = _find_top_level_dotted_line(content, name, line_regex)
        if dotted_line is None:
            return content
        line_end = dotted_line.end()
        if line_end < len(content) and content[line_end] == "\n":
            line_end += 1
        candidate = content[: dotted_line.start()] + content[line_end:]
        return validated(candidate)
    start, end = _table_section(content, table)
    section = content[start:end]
    candidate = content[:start] + line_regex.sub("", section, count=1) + content[end:]
    return validated(candidate)


def _ensure_table_line(content: str, name: str, line_regex: re.Pattern[str], line: str) -> str:
    """Make sure ``line`` is in table ``name``: replace an existing ``line_regex`` match if
    present, else insert ``line`` fresh. Appends a new ``[name]`` table at EOF when the table
    itself is absent."""

    def validated(candidate: str) -> str:
        return _validated_table_edit(content, candidate, name, next(iter(tomllib.loads(line))))

    table = _find_table(content, name)
    if table is None:
        return validated(content.rstrip() + f"\n\n[{name}]\n{line}\n")
    start, end = _table_section(content, table)
    section = content[start:end]
    if line_regex.search(section):
        return validated(content[:start] + line_regex.sub(line, section, count=1) + content[end:])
    return validated(content[:start] + f"\n{line}" + content[start:])


def _insert_tui_status_line(content: str, replacement: str) -> str:
    return _insert_table_line(content, "tui", replacement)


def _replace_tui_status_line(content: str, replacement: str) -> str:
    return _replace_table_line(content, "tui", _SL_REGEX, replacement)


def _remove_tui_status_line(content: str) -> str:
    return _remove_table_line(content, "tui", _SL_REGEX, "status_line")


def _read_codex_config() -> tuple[str, dict[str, Any]] | None:
    try:
        content = CODEX_CONFIG.read_text(encoding="utf-8")
        parsed = tomllib.loads(content)
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        return None
    return content, parsed


def _codex_status_line(parsed: dict[str, Any]) -> object:
    tui = parsed.get("tui")
    return tui.get("status_line") if isinstance(tui, dict) else None


def _is_our_codex_status_line(value: object) -> bool:
    return value == CODEX_STATUS_LINE or value in LEGACY_CODEX_STATUS_LINES


def _setup_codex() -> None:
    result = _read_codex_config()
    if not result:
        if CODEX_CONFIG.exists():
            print(_t("setup_codex_config_unreadable"))
        return
    content, parsed = result
    original_content = content

    old = _codex_status_line(parsed)
    if old == CODEX_STATUS_LINE:
        print(_t("setup_codex_already_configured"))
        return

    if old in LEGACY_CODEX_STATUS_LINES:
        content = _replace_tui_status_line(content, _status_line_toml(CODEX_STATUS_LINE))
    elif old is not None:
        CODEX_BACKUP.parent.mkdir(parents=True, exist_ok=True)
        CODEX_BACKUP.write_text(
            json.dumps({"status_line": old}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        content = _replace_tui_status_line(content, _status_line_toml(CODEX_STATUS_LINE))
    elif isinstance(parsed.get("tui"), dict):
        content = _insert_tui_status_line(content, _status_line_toml(CODEX_STATUS_LINE))
    else:
        content += f"\n[tui]\n{_status_line_toml(CODEX_STATUS_LINE)}\n"

    if content == original_content:
        print(_t("setup_codex_config_unmodifiable"))
        return
    _atomic_write_text(CODEX_CONFIG, content)
    written = _read_codex_config()
    if written is None or _codex_status_line(written[1]) != CODEX_STATUS_LINE:
        print(_t("setup_codex_config_unmodifiable"))
        return
    print(_t("setup_codex_configured"))
    if old is not None and old not in LEGACY_CODEX_STATUS_LINES:
        print(_t("setup_codex_backup_written", path=CODEX_BACKUP))
    print(_t("setup_codex_restart_required"))


def _unsetup_codex(*, restore_only: bool = False) -> None:
    result = _read_codex_config()
    if not result:
        return
    content, parsed = result
    original_content = content

    current = _codex_status_line(parsed)
    if not _is_our_codex_status_line(current) or (restore_only and current != CODEX_STATUS_LINE):
        if not restore_only:
            print(_t("setup_codex_unsetup_foreign"))
        return

    backup_path = CODEX_BACKUP if CODEX_BACKUP.exists() else LEGACY_CODEX_BACKUP
    if backup_path.exists():
        try:
            old_items = json.loads(backup_path.read_text(encoding="utf-8")).get("status_line")
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            print(_t("setup_codex_backup_invalid"))
            return
        if not isinstance(old_items, list):
            print(_t("setup_codex_backup_invalid"))
            return
        content = _replace_tui_status_line(content, _status_line_toml(old_items))
        if content == original_content:
            print(_t("setup_codex_config_unmodifiable"))
            return
        # Write the restored config before deleting the backup: if the write fails, the
        # backup must survive so a later retry can still recover the original status line.
        _atomic_write_text(CODEX_CONFIG, content)
        backup_path.unlink(missing_ok=True)
        print(_t("setup_codex_restored"))
    elif not restore_only:
        content = _remove_tui_status_line(content)
        if content == original_content:
            print(_t("setup_codex_config_unmodifiable"))
            return
        _atomic_write_text(CODEX_CONFIG, content)
        print(_t("setup_codex_removed"))


def _installed_hook_version() -> str | None:
    try:
        with HOOK_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    return line.split("=", 1)[1].strip().strip("\"'")
    except OSError:
        pass
    return None


def _installed_forwarder_version() -> str | None:
    try:
        with FORWARDER_TARGET.open(encoding="utf-8") as f:
            for line in f:
                if line.startswith("__version__"):
                    _, sep, value = line.partition("=")
                    if not sep:
                        return None
                    return value.strip().strip("\"'")
    except (OSError, UnicodeDecodeError):
        pass
    return None


def is_older(installed: str | None, current: str) -> bool:
    """True when an installed hook should be replaced: missing, unreadable, or older.

    Never downgrade: an older usage build would otherwise swap back a hook that a newer
    build installed, and the two would keep replacing each other on every self-heal.
    """
    if installed is None:
        return True
    try:
        return tuple(map(int, installed.split("."))) < tuple(map(int, current.split(".")))
    except ValueError:
        return True


def needs_update() -> bool:
    if not HOOK_TARGET.parent.exists():
        return False
    return is_older(_installed_hook_version(), HOOK_VERSION)


def forwarder_needs_update() -> bool:
    if not FORWARDER_TARGET.exists():
        return False
    return is_older(_installed_forwarder_version(), FORWARDER_VERSION)


def update_hook() -> None:
    if not HOOK_TARGET.parent.exists():
        return
    _copy_hook_script()


def update_forwarder() -> None:
    _copy_forwarder_script()


def is_setup() -> bool:
    has_claude = _claude_install_exists()
    has_codex = CODEX_CONFIG.exists()
    if not has_claude and not has_codex:
        return False

    if has_claude and _detect_current_state() not in {"us-direct", "us-forwarder"}:
        return False

    if has_codex:
        result = _read_codex_config()
        if not result:
            return False
        _, parsed = result
        if not _is_our_codex_status_line(_codex_status_line(parsed)):
            return False

    return True


def is_claude_setup() -> bool:
    """Check only whether the Claude hook is installed."""
    if not _claude_install_exists():
        return True
    return _detect_current_state() in {"us-direct", "us-forwarder"}


def is_codex_setup() -> bool:
    """Check only whether the Codex hook is installed."""
    if not CODEX_CONFIG.exists():
        return True
    result = _read_codex_config()
    if not result:
        return False
    _, parsed = result
    return _is_our_codex_status_line(_codex_status_line(parsed))


def _install_forwarder(settings: dict[str, Any]) -> None:
    """Copy usage_hooks/usage_statusline_forwarder.py to ~/.claude/ and update settings.json."""
    _copy_hook_script()
    _copy_forwarder_script()
    _backup_existing_statusline(settings)
    settings["statusLine"] = {"type": "command", "command": _forwarder_command()}
    _save_settings(settings)


def setup(force_forwarder: bool = False, *, install_codex: bool = True) -> int:
    configure_windows_utf8_output()
    _migrate_from_legacy_usage()
    has_claude = _claude_install_exists()
    can_write_claude_settings = _claude_settings_dir_exists()
    has_codex = CODEX_CONFIG.exists()
    if not can_write_claude_settings and not has_codex:
        print(_t("setup_no_agents"), file=sys.stderr)
        return 1

    if has_claude and can_write_claude_settings:
        settings = _load_settings()
        _migrate_bundled_python_commands_if_needed(settings)
        _migrate_windows_statusline_command_if_needed(settings)
        state = _detect_current_state(settings)

        if force_forwarder or state in {"external", "legacy-tt"}:
            _install_forwarder(settings)
            print(_t("setup_forwarder_installed", path=FORWARDER_TARGET))
            print(_t("setup_hook_installed", path=HOOK_TARGET))
            print(_t("setup_settings_updated", path=_claude_settings_path()))
            print(_t("setup_claude_restart_required"))
        else:
            _copy_hook_script()
            if state == "none":
                settings["statusLine"] = {"type": "command", "command": _statusline_command()}
                _save_settings(settings)
            elif state in {"us-direct", "us-forwarder"}:
                print(_t("setup_statusline_already_usage"))

            print(_t("setup_hook_installed", path=HOOK_TARGET))
            print(_t("setup_settings_updated", path=_claude_settings_path()))
            print(_t("setup_claude_restart_required"))

    if has_codex and install_codex:
        _setup_codex()

    return 0


def unsetup() -> int:
    configure_windows_utf8_output()
    if _claude_install_exists():
        settings = _load_settings()
        sl = settings.get("statusLine")
        backup = settings.get(BACKUP_KEY)
        parked = backup.get(DISABLED_SL_KEY) if isinstance(backup, dict) else None

        if _is_usage_hook(sl) or _is_legacy_tt_hook(sl) or (sl is None and parked is not None):
            legacy_backup = settings.get(LEGACY_TT_BACKUP_KEY)
            prev = backup.get(PREV_SL_KEY) if isinstance(backup, dict) else None
            if not isinstance(prev, dict) and isinstance(legacy_backup, dict):
                prev = legacy_backup.get(PREV_SL_KEY)
            if (
                not isinstance(prev, dict)
                and isinstance(parked, dict)
                and not _is_usage_hook(parked)
                and not _is_legacy_tt_hook(parked)
            ):
                prev = parked

            if isinstance(prev, dict):
                settings["statusLine"] = prev
                print(_t("setup_claude_statusline_restored"))
            else:
                settings.pop("statusLine", None)
                print(_t("setup_claude_statusline_removed"))

            if isinstance(backup, dict):
                backup.pop(PREV_SL_KEY, None)
                backup.pop(DISABLED_SL_KEY, None)
                if not backup:
                    del settings[BACKUP_KEY]
            if isinstance(legacy_backup, dict):
                legacy_backup.pop(PREV_SL_KEY, None)
                if not legacy_backup:
                    del settings[LEGACY_TT_BACKUP_KEY]

            _save_settings(settings)
        else:
            print(_t("setup_statusline_not_usage"))

        for path in (HOOK_TARGET, FORWARDER_TARGET, LEGACY_TT_HOOK_TARGET):
            if path.exists():
                path.unlink()
                print(_t("setup_hook_deleted", path=path))

        if STATUS_FILE.exists():
            STATUS_FILE.unlink()
            print(_t("setup_status_file_deleted", path=STATUS_FILE))

    if CODEX_CONFIG.exists():
        _unsetup_codex()
        from installer import codex_statusline

        codex_statusline.unsetup()

    if AGY_SETTINGS.exists():
        _unsetup_agy()

    if GROK_SETTINGS.exists():
        _unsetup_grok()

    return 0
