# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from installer import session_hooks, setup_hook, statusline_settings
from usage_hooks import usage_statusline_agy

FIXTURE = Path(__file__).parent / "fixtures" / "agy_statusline_input.json"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (999, "999"),
        (1_000, "1k"),
        (999_499, "999k"),
        (999_500, "1.0M"),
        (999_999, "1.0M"),
        (1_000_000, "1.0M"),
        (1_500_000, "1.5M"),
        (999_949_999, "999.9M"),
        (999_950_000, "1.0B"),
        (1_500_000_000, "1.5B"),
        (0, "0"),
        (-5, "-5"),
    ],
)
def test_fmt_tokens_handles_unit_rounding_boundaries(value: int, expected: str) -> None:
    assert usage_statusline_agy.fmt_tokens(value) == expected


def test_statusline_detect_lang_ignores_lang_on_windows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")

    assert usage_statusline_agy._statusline_detect_lang({"LANG": "zh_TW.UTF-8"}) == "en"
    assert (
        usage_statusline_agy._statusline_detect_lang({"USAGE_LANG": "ja", "LANG": "zh_TW.UTF-8"})
        == "ja"
    )


@pytest.fixture(autouse=True)
def _isolate_usage_agy_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(usage_statusline_agy, "USAGE_AGY_CACHE", str(tmp_path / "agy_cache.json"))


def _fixture_data() -> dict[str, Any]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _write_usage_cache(age: timedelta) -> None:
    fetched_at = datetime.now(UTC) - age
    cache = {
        "fetched_at": fetched_at.isoformat(),
        "groups": [
            {
                "name": "GEMINI MODELS",
                "weekly": {"remaining_percent": 85.0, "resets_in_minutes": 600},
                "five_hour": {"remaining_percent": 100.0, "resets_in_minutes": None},
            }
        ],
    }
    Path(usage_statusline_agy.USAGE_AGY_CACHE).write_text(json.dumps(cache), encoding="utf-8")


@pytest.mark.parametrize(
    ("age_minutes", "expected", "absent"), [(1, "15%", "20%"), (20, "20%", "15%")]
)
def test_render_prefers_fresh_usage_cache_over_cli_quota(
    monkeypatch: pytest.MonkeyPatch, age_minutes: int, expected: str, absent: str
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _write_usage_cache(timedelta(minutes=age_minutes))
    data = _fixture_data()
    data["terminal_width"] = 300
    data["model"]["id"] = "Gemini 3.6 Flash"
    data["quota"] = {"gemini-weekly": {"remaining_fraction": 0.8}}

    output = re.sub(r"\x1b\[[0-9;]*m", "", usage_statusline_agy.render(data))

    assert expected in output
    assert absent not in output


def test_usage_cache_argon_group_does_not_overwrite_gemini() -> None:
    _write_usage_cache(timedelta(minutes=1))
    path = Path(usage_statusline_agy.USAGE_AGY_CACHE)
    cache = json.loads(path.read_text(encoding="utf-8"))
    argon_weekly = {"remaining_percent": 0.0, "resets_in_minutes": 9000}
    cache["groups"].append({"name": "GEMINI 4 ARGON", "weekly": argon_weekly, "five_hour": None})
    path.write_text(json.dumps(cache), encoding="utf-8")

    quota = usage_statusline_agy._usage_cached_quota()

    assert quota["gemini-weekly"]["remaining_fraction"] == pytest.approx(0.85)
    assert quota["argon-weekly"]["remaining_fraction"] == 0.0
    assert "argon-5h" not in quota


def test_render_fixture_contains_expected_status(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")

    output = usage_statusline_agy.render(_fixture_data())

    assert "project" in output
    assert "1%" in output
    assert "60%" in output
    assert "Context:" in output
    assert "0%" in output
    assert "Gemini 3.6 Flash/Quick" in output
    first, second = output.split("\n")
    assert "project" in first and "60%" in first
    assert "Context:" in second and "Gemini 3.6 Flash/Quick" in second


@pytest.mark.parametrize(
    ("model_id", "expected_five", "expected_weekly"),
    [
        ("Gemini 3.6 Flash", "10%", "20%"),
        ("Orchestrator (Neon)", "10%", "20%"),
        ("Orchestrator (Carbon)", "10%", "20%"),
        ("Claude Opus 4.5", "70%", "80%"),
        ("Orchestrator (Argon)", "40%", "50%"),
        ("Gemini 4 Argon", "40%", "50%"),
    ],
)
def test_render_selects_quota_bucket_for_model(
    monkeypatch: pytest.MonkeyPatch,
    model_id: str,
    expected_five: str,
    expected_weekly: str,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["terminal_width"] = 300
    data["model"]["id"] = model_id
    data["quota"] = {
        "gemini-5h": {"remaining_fraction": 0.9},
        "gemini-weekly": {"remaining_fraction": 0.8},
        "3p-5h": {"remaining_fraction": 0.3},
        "3p-weekly": {"remaining_fraction": 0.2},
        "argon-5h": {"remaining_fraction": 0.6},
        "argon-weekly": {"remaining_fraction": 0.5},
    }

    output = usage_statusline_agy.render(data)

    assert expected_five in output
    assert expected_weekly in output


@pytest.mark.parametrize(
    ("bucket", "expected_five", "expected_weekly"),
    [
        ("3p-weekly", "70%", "80%"),
        ("3p-5h", "70%", "80%"),
        ("unknown-shape", "10%", "20%"),
    ],
)
def test_render_prefers_cli_quota_bucket(
    monkeypatch: pytest.MonkeyPatch,
    bucket: str,
    expected_five: str,
    expected_weekly: str,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["terminal_width"] = 300
    # The name says Gemini; the CLI's bucket wins when it has the <pool>-<window> shape.
    data["model"]["id"] = "Gemini 3.6 Flash"
    data["model"]["quota_bucket"] = bucket
    data["quota"] = {
        "gemini-5h": {"remaining_fraction": 0.9},
        "gemini-weekly": {"remaining_fraction": 0.8},
        "3p-5h": {"remaining_fraction": 0.3},
        "3p-weekly": {"remaining_fraction": 0.2},
    }

    output = usage_statusline_agy.render(data)

    assert expected_five in output
    assert expected_weekly in output


def test_render_argon_falls_back_to_shared_gemini_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["terminal_width"] = 300
    data["model"]["id"] = "Gemini 4 Argon"
    data["quota"] = {
        "gemini-5h": {"remaining_fraction": 0.9},
        "gemini-weekly": {"remaining_fraction": 0.8},
    }

    output = usage_statusline_agy.render(data)

    assert "10%" in output
    assert "20%" in output


def test_render_degrades_when_quota_and_context_are_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["quota"] = {}
    data["context_window"] = None

    output = usage_statusline_agy.render(data)

    assert "project" in output
    assert "Gemini 3.6 Flash/Quick" in output


def _patch_agy_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path, Path]:
    settings = tmp_path / ".gemini" / "antigravity-cli" / "settings.json"
    target = settings.parent / "usage-statusline-agy.py"
    previous = settings.parent / "usage-previous-statusline.json"
    settings.parent.mkdir(parents=True)
    monkeypatch.setattr(setup_hook, "AGY_SETTINGS", settings)
    monkeypatch.setattr(setup_hook, "AGY_HOOK_TARGET", target)
    monkeypatch.setattr(setup_hook, "AGY_PREVIOUS_STATUSLINE", previous)
    return settings, target, previous


def test_setup_and_unsetup_agy_on_macos_preserve_settings_and_restore_statusline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    monkeypatch.setattr("installer.setup_hook.sys.platform", "darwin")
    original_statusline = {"type": "command", "command": "echo original", "enabled": True}
    original = {
        "permissions": {"allow": ["read"]},
        "trustedWorkspaces": ["/tmp/project"],
        "model": "Gemini 3.6 Flash",
        "toolPermission": "ask",
        "statusLine": original_statusline,
    }
    settings.write_text(json.dumps(original), encoding="utf-8")

    assert setup_hook._setup_agy()
    installed = json.loads(settings.read_text(encoding="utf-8"))
    assert {key: installed[key] for key in original if key != "statusLine"} == {
        key: value for key, value in original.items() if key != "statusLine"
    }
    assert installed["statusLine"] == {
        "type": "command",
        "command": f"/usr/bin/python3 {setup_hook._shell_arg(str(target))}",
        "enabled": True,
    }
    assert json.loads(previous.read_text(encoding="utf-8")) == original_statusline
    source = Path(setup_hook.__file__).parent.parent / "usage_hooks" / "usage_statusline_agy.py"
    assert target.read_bytes() == source.read_bytes()
    assert setup_hook.is_agy_setup()

    assert setup_hook._unsetup_agy()
    restored = json.loads(settings.read_text(encoding="utf-8"))
    assert restored == original
    # The script stays on disk so a CLI launching mid-toggle never reads a
    # settings file that points at a file that was just deleted.
    assert target.exists()
    assert not previous.exists()
    assert not setup_hook.is_agy_setup()


def test_setup_and_unsetup_agy_on_windows_use_discovered_python_and_sidecar(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    original_statusline = {"type": "command", "command": "echo original", "enabled": True}
    original = {
        "permissions": {"allow": ["read"]},
        "trustedWorkspaces": [r"C:\project"],
        "model": "Gemini 3.6 Flash",
        "toolPermission": "ask",
        "statusLine": original_statusline,
    }
    python = r"C:\Program Files\Python\python.exe"
    short_python = r"C:\PROGRA~1\Python\python.exe"
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: python)
    monkeypatch.setattr("installer.setup_hook.shutil.which", lambda _name: None)
    monkeypatch.setattr(
        setup_hook,
        "_get_windows_short_path",
        lambda value: short_python if value == python else value,
    )
    settings.write_text(json.dumps(original), encoding="utf-8")

    assert setup_hook._setup_agy()
    installed = json.loads(settings.read_text(encoding="utf-8"))
    assert {key: installed[key] for key in original if key != "statusLine"} == {
        key: value for key, value in original.items() if key != "statusLine"
    }
    # The command is built for cmd.exe, so the hook path is emitted with native
    # backslashes. On Windows tmp_path already uses them and this is a no-op; on
    # the macOS CI runner it is what makes the expectation platform-independent.
    expected_target = str(target).replace("/", "\\")
    assert installed["statusLine"] == {
        "type": "command",
        "command": f"{short_python} {expected_target}",
        "enabled": True,
    }
    assert '"' not in installed["statusLine"]["command"]
    assert json.loads(previous.read_text(encoding="utf-8")) == original_statusline
    source = Path(setup_hook.__file__).parent.parent / "usage_hooks" / "usage_statusline_agy.py"
    assert target.read_bytes() == source.read_bytes()
    assert setup_hook.is_agy_setup()

    assert setup_hook._unsetup_agy()
    assert json.loads(settings.read_text(encoding="utf-8")) == original
    assert target.exists()
    assert not previous.exists()
    assert not setup_hook.is_agy_setup()


def test_agy_windows_command_shortens_both_spaced_paths_without_quotes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    python = r"C:\Program Files\Python311\python.EXE"
    target = Path(r"C:\Users\Test User\.gemini\usage-statusline-agy.py")
    short_paths = {
        python: r"C:\PROGRA~1\PYTHON~1\python.EXE",
        str(target): r"C:\Users\TESTUS~1\.gemini\usage-statusline-agy.py",
    }
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: python)
    monkeypatch.setattr("installer.setup_hook.shutil.which", lambda _name: None)
    monkeypatch.setattr(setup_hook, "AGY_HOOK_TARGET", target)
    monkeypatch.setattr(setup_hook, "_get_windows_short_path", lambda value: short_paths[value])

    command = setup_hook._agy_statusline_command()

    assert command == (
        r"C:\PROGRA~1\PYTHON~1\python.EXE "
        r"C:\Users\TESTUS~1\.gemini\usage-statusline-agy.py"
    )
    assert '"' not in command


def test_agy_windows_command_prefers_working_space_free_interpreter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    python = r"C:\Program Files\Python311\python.EXE"
    launcher = r"C:\Windows\py.exe"
    target = Path(r"C:\Users\test\.gemini\usage-statusline-agy.py")
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: python)
    monkeypatch.setattr(
        "installer.setup_hook.shutil.which", lambda name: launcher if name == "py" else None
    )
    monkeypatch.setattr(setup_hook, "_is_working_python", lambda value: value == launcher)
    monkeypatch.setattr(setup_hook, "AGY_HOOK_TARGET", target)

    command = setup_hook._agy_statusline_command()

    assert command == rf"{launcher} {target}"
    assert '"' not in command


def test_agy_windows_command_rejects_unchanged_spaced_short_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    python = r"C:\Program Files\Python311\python.EXE"
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: python)
    monkeypatch.setattr("installer.setup_hook.shutil.which", lambda _name: None)
    monkeypatch.setattr(setup_hook, "_get_windows_short_path", lambda value: value)

    with pytest.raises(RuntimeError, match=r"no usable 8\.3 short path") as exc_info:
        setup_hook._agy_statusline_command()

    message = str(exc_info.value)
    assert "Enable or create 8.3 short names" in message
    assert "path without spaces" in message


def test_agy_windows_command_reports_short_path_lookup_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    python = r"C:\Missing Python\python.exe"
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: python)
    monkeypatch.setattr("installer.setup_hook.shutil.which", lambda _name: None)

    def fail_short_path(_value: str) -> str:
        raise OSError(2, "file not found")

    monkeypatch.setattr(setup_hook, "_get_windows_short_path", fail_short_path)

    with pytest.raises(RuntimeError, match=r"could not obtain an 8\.3 short path") as exc_info:
        setup_hook._agy_statusline_command()

    assert "Ensure the file exists" in str(exc_info.value)


def test_setup_agy_on_windows_preserves_existing_sidecar_backup(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, _target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    saved_statusline = {"type": "command", "command": "echo saved", "enabled": True}
    replacement_statusline = {
        "type": "command",
        "command": "echo replacement",
        "enabled": True,
    }
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: r"C:\Python\python.exe")
    settings.write_text(json.dumps({"statusLine": replacement_statusline}), encoding="utf-8")
    previous.write_text(json.dumps(saved_statusline), encoding="utf-8")

    assert setup_hook._setup_agy()
    assert json.loads(previous.read_text(encoding="utf-8")) == saved_statusline
    assert setup_hook._unsetup_agy()
    restored = json.loads(settings.read_text(encoding="utf-8"))
    assert restored["statusLine"] == saved_statusline


@pytest.mark.parametrize("content", [None, "{broken", "[]"])
def test_setup_agy_refuses_missing_or_invalid_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    content: str | None,
) -> None:
    settings, target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    if content is not None:
        settings.write_text(content, encoding="utf-8")

    assert not setup_hook._setup_agy()
    if content is None:
        assert not settings.exists()
    else:
        assert settings.read_text(encoding="utf-8") == content
    assert not target.exists()
    assert not previous.exists()


def test_agy_install_paths_are_noops_on_unsupported_platforms(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """self_heal calls _setup_agy directly, so the guard cannot live in its caller."""
    settings, target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    original = json.dumps({"statusLine": {"type": "command", "command": "own.py"}})
    settings.write_text(original, encoding="utf-8")
    monkeypatch.setattr("installer.setup_hook.sys.platform", "linux")

    assert not setup_hook._setup_agy()
    assert not setup_hook._unsetup_agy()
    assert not setup_hook.is_agy_setup()
    assert settings.read_text(encoding="utf-8") == original
    assert not target.exists()
    assert not previous.exists()


def test_agy_hook_script_staleness_detects_missing_and_changed_target(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _settings, target, _previous = _patch_agy_paths(monkeypatch, tmp_path)
    source = tmp_path / "usage_statusline_agy.py"
    source.write_bytes(b"new hook\n")
    monkeypatch.setattr(setup_hook, "_resolve_agy_hook_source", lambda: source)

    assert setup_hook._agy_hook_script_is_stale()
    target.write_bytes(b"old hook\n")
    assert setup_hook._agy_hook_script_is_stale()
    target.write_bytes(b"new hook\n")
    assert not setup_hook._agy_hook_script_is_stale()


def test_self_heal_updates_stale_agy_statusline_on_windows(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, target, _previous = _patch_agy_paths(monkeypatch, tmp_path)
    settings.write_text("{}", encoding="utf-8")
    source = tmp_path / "usage_statusline_agy.py"
    source.write_bytes(b"new hook\n")
    target.write_bytes(b"old hook\n")
    logs: list[tuple[str, str]] = []
    _patch_claude_self_heal(monkeypatch)
    monkeypatch.setattr("installer.setup_hook.sys.platform", "win32")
    monkeypatch.setattr(setup_hook, "_find_system_python", lambda: r"C:\Python\python.exe")
    monkeypatch.setattr(setup_hook, "_resolve_agy_hook_source", lambda: source)
    monkeypatch.setattr(statusline_settings, "_statusline_enabled", lambda: True)
    monkeypatch.setattr(
        session_hooks, "_append_self_heal_log", lambda action, detail: logs.append((action, detail))
    )

    session_hooks.self_heal()

    assert target.read_bytes() == source.read_bytes()
    assert setup_hook.is_agy_setup()
    assert logs == [("setup_agy", "installed or updated Antigravity status line")]


def _patch_claude_self_heal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_hooks, "_load_settings", lambda: {"statusLine": {}})
    monkeypatch.setattr(session_hooks, "_detect_current_state", lambda *args: "us-direct")
    monkeypatch.setattr(session_hooks, "is_setup", lambda: True)
    monkeypatch.setattr(session_hooks, "needs_update", lambda: False)
    monkeypatch.setattr(session_hooks, "_statusline_command_target_exists", lambda: True)
    monkeypatch.setattr(session_hooks, "_self_heal_resume", lambda: None)
    monkeypatch.setattr(session_hooks, "_self_heal_terse_mode", lambda: None)


def test_self_heal_installs_and_updates_agy_statusline(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, target, _previous = _patch_agy_paths(monkeypatch, tmp_path)
    settings.write_text("{}", encoding="utf-8")
    source = tmp_path / "usage_statusline_agy.py"
    source.write_bytes(b"new hook\n")
    logs: list[tuple[str, str]] = []
    _patch_claude_self_heal(monkeypatch)
    monkeypatch.setattr("installer.setup_hook.sys.platform", "darwin")
    monkeypatch.setattr(setup_hook, "_resolve_agy_hook_source", lambda: source)
    monkeypatch.setattr(statusline_settings, "_statusline_enabled", lambda: True)
    monkeypatch.setattr(
        session_hooks, "_append_self_heal_log", lambda action, detail: logs.append((action, detail))
    )

    session_hooks.self_heal()

    assert setup_hook.is_agy_setup()
    assert target.read_bytes() == source.read_bytes()
    assert logs == [("setup_agy", "installed or updated Antigravity status line")]

    source.write_bytes(b"updated hook\n")
    session_hooks.self_heal()

    assert target.read_bytes() == source.read_bytes()
    assert logs[-1] == ("setup_agy", "installed or updated Antigravity status line")


def test_self_heal_agy_does_nothing_without_cli_settings(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, target, previous = _patch_agy_paths(monkeypatch, tmp_path)
    calls: list[None] = []
    _patch_claude_self_heal(monkeypatch)
    monkeypatch.setattr("installer.setup_hook.sys.platform", "darwin")
    monkeypatch.setattr(statusline_settings, "_statusline_enabled", lambda: True)

    def setup_agy() -> bool:
        calls.append(None)
        return True

    monkeypatch.setattr(setup_hook, "_setup_agy", setup_agy)

    session_hooks.self_heal()

    assert calls == []
    assert not settings.exists()
    assert not target.exists()
    assert not previous.exists()


def test_self_heal_agy_stays_disabled_and_failure_does_not_block_resume(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    settings, _target, _previous = _patch_agy_paths(monkeypatch, tmp_path)
    settings.write_text("{}", encoding="utf-8")
    calls: list[str] = []
    _patch_claude_self_heal(monkeypatch)
    monkeypatch.setattr("installer.setup_hook.sys.platform", "darwin")
    monkeypatch.setattr(statusline_settings, "_statusline_enabled", lambda: False)

    def setup_agy() -> bool:
        calls.append("setup")
        return True

    monkeypatch.setattr(setup_hook, "_setup_agy", setup_agy)
    monkeypatch.setattr(session_hooks, "_self_heal_resume", lambda: calls.append("resume"))

    session_hooks.self_heal()

    assert calls == ["resume"]

    monkeypatch.setattr(statusline_settings, "_statusline_enabled", lambda: True)
    monkeypatch.setattr(setup_hook, "is_agy_setup", lambda: False)

    def fail_setup() -> bool:
        calls.append("setup")
        raise OSError("broken agy")

    monkeypatch.setattr(setup_hook, "_setup_agy", fail_setup)
    session_hooks.self_heal()

    assert calls == ["resume", "setup", "resume"]


@pytest.mark.parametrize("platform", ["darwin", "win32"])
def test_agy_only_statusline_toggle_is_enabled_and_removable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    platform: str,
) -> None:
    state = {"enabled": False}
    monkeypatch.setattr("installer.statusline_settings.sys.platform", platform)
    monkeypatch.setattr(
        statusline_settings, "_claude_settings_path", lambda: tmp_path / "settings.json"
    )
    monkeypatch.setattr(setup_hook, "setup", lambda: 1)
    monkeypatch.setattr(setup_hook, "_setup_agy", lambda: _set_agy_enabled(state, True))
    monkeypatch.setattr(setup_hook, "_unsetup_agy", lambda: _set_agy_enabled(state, False))
    monkeypatch.setattr(setup_hook, "is_agy_setup", lambda: state["enabled"])

    assert statusline_settings._toggle_statusline_settings() == ("install", 0)
    assert statusline_settings._statusline_enabled()
    assert statusline_settings._toggle_statusline_settings() == ("uninstall", 0)
    assert not statusline_settings._statusline_enabled()


def test_agy_sync_and_state_are_noops_on_unsupported_platforms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr("installer.statusline_settings.sys.platform", "linux")

    def setup_agy() -> bool:
        calls.append("setup")
        return True

    def is_agy_setup() -> bool:
        calls.append("check")
        return True

    monkeypatch.setattr(setup_hook, "_setup_agy", setup_agy)
    monkeypatch.setattr(setup_hook, "is_agy_setup", is_agy_setup)
    monkeypatch.setattr(statusline_settings, "_load_claude_settings", lambda: {})

    statusline_settings._sync_agy_statusline(True)

    assert calls == []
    assert not statusline_settings._statusline_enabled()


def test_agy_failure_does_not_hide_claude_statusline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        statusline_settings,
        "_load_claude_settings",
        lambda: {"statusLine": {"type": "command", "command": "python3 usage-statusline.py"}},
    )

    def fail_agy() -> bool:
        raise OSError("agy settings unreadable")

    monkeypatch.setattr(setup_hook, "is_agy_setup", fail_agy)

    assert statusline_settings._statusline_enabled()


def _set_agy_enabled(state: dict[str, bool], enabled: bool) -> bool:
    state["enabled"] = enabled
    return True


def test_fresh_cache_does_not_mix_cli_weekly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    _write_usage_cache(timedelta(minutes=1))
    path = Path(usage_statusline_agy.USAGE_AGY_CACHE)
    cache = json.loads(path.read_text(encoding="utf-8"))
    cache["groups"][0]["weekly"] = None
    path.write_text(json.dumps(cache), encoding="utf-8")
    data = _fixture_data()
    data["model"] = {"id": "gemini-pro"}
    data["quota"] = {"gemini-weekly": {"remaining_fraction": 0.1}}
    quota = usage_statusline_agy._usage_cached_quota()
    assert "gemini-weekly" not in quota
    parts = usage_statusline_agy._quota_parts(data, 4)
    assert len(parts) == 1
    assert "Weekly" not in parts[0][0]


@pytest.mark.parametrize(
    ("lang", "expected_five", "expected_weekly"),
    [
        ("zh-TW", "14:40(剩2h", "11/14 18:00(剩4d"),
        ("en", "14:40(2h", "11/14 18:00(4d"),
    ],
)
def test_render_shows_reset_clock_like_claude_statusline(
    monkeypatch: pytest.MonkeyPatch, lang: str, expected_five: str, expected_weekly: str
) -> None:
    fixed_now = datetime(2026, 11, 10, 11, 56)

    class _FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> Any:
            return fixed_now if tz is None else fixed_now.astimezone(tz)

    monkeypatch.setattr(usage_statusline_agy, "datetime", _FixedDatetime)
    monkeypatch.setenv("USAGE_LANG", lang)
    data = _fixture_data()
    data["terminal_width"] = 300
    data["model"]["id"] = "Gemini 3.6 Flash"
    data["quota"] = {
        "gemini-5h": {"remaining_fraction": 0.6, "reset_in_seconds": 2 * 3600 + 44 * 60},
        "gemini-weekly": {
            "remaining_fraction": 0.7,
            "reset_in_seconds": 4 * 86400 + 6 * 3600 + 4 * 60,
        },
    }

    output = re.sub(r"\x1b\[[0-9;]*m", "", usage_statusline_agy.render(data))

    assert expected_five in output
    assert expected_weekly in output


@pytest.mark.parametrize("age", [60, 7200])
def test_carried_weekly_cache_age_gate_keeps_five_hour(age: int) -> None:
    now = datetime.now(UTC)
    _write_usage_cache(timedelta(minutes=1))
    path = Path(usage_statusline_agy.USAGE_AGY_CACHE)
    cache = json.loads(path.read_text(encoding="utf-8"))
    cache["groups"][0]["weekly_fetched_at"] = (now - timedelta(seconds=age)).isoformat()
    path.write_text(json.dumps(cache), encoding="utf-8")
    quota = usage_statusline_agy._usage_cached_quota(now)
    assert "gemini-5h" in quota
    assert ("gemini-weekly" in quota) == (age == 60)


@pytest.mark.parametrize("effort", ["xhigh", None])
def test_render_labels_xhigh_effort(monkeypatch: pytest.MonkeyPatch, effort: str | None) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["model"]["display_name"] = "Gemini 4 Hydrogen (XHigh)"
    if effort is None:
        data["model"].pop("effort")
    else:
        data["model"]["effort"] = effort

    output = usage_statusline_agy.render(data)

    assert "Gemini 4 Hydrogen/Extended" in output
    assert "(XHigh)" not in output


@pytest.mark.parametrize(
    ("current_usage", "expected", "absent"),
    [
        # agy 1.5.30 measures used_percentage against the auto-compaction ceiling; the bar is
        # labelled with the full window, so it shows tokens / context_window_size instead.
        ({"input_tokens": 6_000, "cache_read_input_tokens": 80_000}, "9%", "18%"),
        (None, "18%", "9%"),
    ],
)
def test_render_context_bar_matches_full_window_label(
    monkeypatch: pytest.MonkeyPatch,
    current_usage: dict[str, int] | None,
    expected: str,
    absent: str,
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["quota"] = {}
    data["context_window"] = {
        "context_window_size": 1_000_000,
        "used_percentage": 18,
        "current_usage": current_usage,
    }

    output = usage_statusline_agy.render(data)

    assert expected in output
    assert absent not in output


@pytest.mark.parametrize("current_usage", [{}, {"input_tokens": "unknown"}, {"input_tokens": 0}])
def test_render_uses_upstream_context_when_current_usage_has_no_tokens(
    monkeypatch: pytest.MonkeyPatch, current_usage: dict[str, object]
) -> None:
    monkeypatch.setenv("USAGE_LANG", "en")
    data = _fixture_data()
    data["context_window"] = {
        "context_window_size": 200_000,
        "used_percentage": 85,
        "current_usage": None,
    }
    expected = usage_statusline_agy.render(data)
    data["context_window"]["current_usage"] = current_usage

    assert "85%" in expected
    assert usage_statusline_agy.render(data) == expected


def test_all_unknown_cached_buckets_do_not_fall_back_to_cli_full() -> None:
    from loaders import agy_quota_probe

    result = agy_quota_probe._build_result(
        [{"displayName": "Gemini Models", "buckets": [{"window": "5h"}, {"window": "weekly"}]}]
    )
    assert result is not None
    Path(usage_statusline_agy.USAGE_AGY_CACHE).write_text(
        json.dumps(agy_quota_probe._result_to_payload(result)), encoding="utf-8"
    )
    data = _fixture_data()
    data["model"] = {"id": "gemini-pro"}
    data["quota"] = {"gemini-5h": {"remaining_fraction": 1}}
    parts = usage_statusline_agy._quota_parts(data, 4)
    assert len(parts) == 2
    assert all("--" in part[0] for part in parts)


def test_quota_parts_shows_a_disabled_window_as_unused_like_the_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # agy keeps the last fraction on the 5-hour bucket after the weekly limit runs out.
    monkeypatch.setenv("USAGE_LANG", "en")
    data = {
        "model": {"id": "gemini-4-hydrogen-high"},
        "quota": {
            "gemini-5h": {"disabled": True, "remaining_fraction": 0.72, "reset_in_seconds": 1500},
            "gemini-weekly": {"remaining_fraction": 0, "reset_in_seconds": 9000},
        },
    }

    five_hour, weekly = usage_statusline_agy._quota_parts(data, 4)

    assert "0%" in five_hour[2] and "28%" not in five_hour[2]
    assert five_hour[0] == five_hour[1]  # no reset time for a window that does not apply
    assert "100%" in weekly[2]
