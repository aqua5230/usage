from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, tzinfo
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from installer import session_hooks, setup_hook
from loaders import agy_quota_probe as probe
from loaders.agy_quota_probe import _probe_via_cli
from quota import quota_snapshot, status_payload
from usage_hooks import usage_quota_aware as hook

NOW = 1_800_000_000.0
RESET = NOW + 4800


@pytest.fixture(autouse=True)
def isolate_accounts(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    if "accounts" not in request.fixturenames:
        monkeypatch.setattr(hook, "_account_reminder", lambda *_args: ("", False, False))


@pytest.fixture
def accounts(paths: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Opt account tests into production behavior, using only temporary config files."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(paths))
    return paths / ".claude.json"


@pytest.fixture(autouse=True)
def isolate_overview(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    if "overview" not in request.fixturenames:
        monkeypatch.setattr(hook, "_overview_reminder", lambda *_args: ("", False))


@pytest.fixture
def overview(paths: Path) -> None:
    """Opt new overview tests into the production behavior with isolated files."""


@pytest.fixture
def paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(hook, "CLAUDE_STATUS", tmp_path / "claude.json")
    monkeypatch.setattr(hook, "QUOTA_SNAPSHOT", tmp_path / "snapshot.json")
    monkeypatch.setattr(hook, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(hook, "_local", lambda ts: datetime.fromtimestamp(ts, UTC))
    return tmp_path


def claude(five: float = 0, weekly: float = 0, reset: float = RESET) -> None:
    hook.CLAUDE_STATUS.write_text(
        json.dumps(
            {
                "rate_limits": {
                    "five_hour": {"used_percentage": five, "resets_at": reset},
                    "seven_day": {"used_percentage": weekly, "resets_at": reset},
                }
            }
        )
    )


def snapshot(age: float = 0) -> None:
    hook.QUOTA_SNAPSHOT.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": datetime.fromtimestamp(NOW - age, UTC).isoformat(),
                "agents": {
                    "codex": {
                        "available": True,
                        "five_hour": {
                            "used_percent": 91,
                            "resets_at": RESET,
                        },
                    },
                    "antigravity": {
                        "available": True,
                        "groups": [
                            {
                                "name": "Gemini",
                                "five_hour": {
                                    "used_percent": 82,
                                    "resets_in_seconds": 2400,
                                },
                            }
                        ],
                    },
                },
            }
        )
    )


ACCOUNT_LINE = (
    "Claude Code account changed since earlier in this conversation (/login). "
    "Earlier Claude Code quota notices no longer apply; "
    "notices follow the new account's quota after your next reply."
)


def account_config(path: Path, uuid: str) -> None:
    path.write_text(json.dumps({"oauthAccount": {"accountUuid": uuid}}), encoding="utf-8")


def test_first_account_is_recorded_silently(accounts: Path) -> None:
    account_config(accounts, "A")
    assert hook.reminder("one", NOW) == ""
    assert json.loads(hook.STATE_PATH.read_text()) == {
        "accounts": {"one": {"uuid": "A", "at": NOW}}
    }
    previous = hook.STATE_PATH.read_text()
    assert hook.reminder("one", NOW + 1) == ""
    assert hook.STATE_PATH.read_text() == previous


def test_account_switch_clears_only_own_claude_notices(accounts: Path) -> None:
    account_config(accounts, "A")
    claude(95, 95, reset=NOW + 1)
    snapshot()
    hook.reminder("one", NOW)
    hook.reminder("two", NOW)
    before = json.loads(hook.STATE_PATH.read_text())
    account_config(accounts, "B")

    assert hook.reminder("one", NOW + 1) == "[usage quota] " + ACCOUNT_LINE
    after = json.loads(hook.STATE_PATH.read_text())
    for window in ("five_hour", "seven_day"):
        assert json.dumps(["one", "Claude Code", window]) not in after
    for key, value in before.items():
        if key != "accounts" and not key.startswith('["one", "Claude Code",'):
            assert after[key] == value
    assert after["accounts"] == {
        "one": {
            "uuid": "B",
            "at": NOW + 1,
        },
        "two": {"uuid": "A", "at": NOW},
    }
    assert hook.reminder("one", NOW + 2) == ""


@pytest.mark.parametrize("received", [None, NOW - 1, NOW, NOW + 1, "later", True])
def test_account_switch_waits_for_new_status(accounts: Path, received: Any) -> None:
    account_config(accounts, "A")
    claude(95)
    hook.reminder("one", NOW)
    status = json.loads(hook.CLAUDE_STATUS.read_text())
    status.update({"_rate_limits_session_id": "one", "_received_at_ts": received})
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    account_config(accounts, "B")

    assert hook.reminder("one", NOW + 1) == "[usage quota] " + ACCOUNT_LINE
    assert hook.reminder("one", NOW + 2) == ""
    assert (
        json.loads(hook.STATE_PATH.read_text())["accounts"]["one"]["old_limits"]
        == status["rate_limits"]
    )
    status["_received_at_ts"] = NOW + 3
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    # A redraw re-stamps the old account's cached numbers; they still don't count.
    assert hook.reminder("one", NOW + 3) == ""
    assert (
        json.loads(hook.STATE_PATH.read_text())["accounts"]["one"]["old_limits"]
        == status["rate_limits"]
    )
    status["rate_limits"]["five_hour"]["used_percentage"] = 96
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    output = hook.reminder("one", NOW + 4)
    assert "Claude Code 5-hour quota: 96% used" in output
    assert ACCOUNT_LINE not in output
    assert json.loads(hook.STATE_PATH.read_text())["accounts"]["one"]["old_limits"] == {
        "seven_day": status["rate_limits"]["seven_day"]
    }
    assert hook.reminder("one", NOW + 5) == ""


@pytest.mark.parametrize(
    "payload",
    [None, "broken", "[]", "{}", '{"oauthAccount": null}', '{"oauthAccount": {}}']
    + [json.dumps({"oauthAccount": {"accountUuid": value}}) for value in ("", None, 1, True)],
)
def test_unknown_account_is_silent(accounts: Path, payload: str | None) -> None:
    if payload is not None:
        accounts.write_text(payload, encoding="utf-8")
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()
    hook.STATE_PATH.write_text(json.dumps({"accounts": {"one": {"uuid": "A", "at": NOW}}}))
    previous = hook.STATE_PATH.read_text()
    assert hook.reminder("one", NOW + 1) == ""
    assert hook.STATE_PATH.read_text() == previous


def test_account_switch_is_scoped_to_session(accounts: Path) -> None:
    account_config(accounts, "A")
    hook.reminder("one", NOW)
    account_config(accounts, "B")
    claude(95)
    assert ACCOUNT_LINE not in hook.reminder("two", NOW + 1)
    assert hook.reminder("one", NOW + 2) == "[usage quota] " + ACCOUNT_LINE
    assert "Claude Code 5-hour quota: 95% used" in hook.reminder("three", NOW + 3)
    assert hook.reminder("two", NOW + 3) == ""
    assert "old_limits" not in json.loads(hook.STATE_PATH.read_text())["accounts"]["two"]


def test_account_config_path_is_dynamic_and_uses_first_dir(
    accounts: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    account_config(accounts, "A")
    assert hook._account_uuid() == "A"
    second = accounts.parent / "second"
    second.mkdir()
    account_config(second / ".claude.json", "B")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", f" , {second} , {accounts.parent}, ")
    assert hook._account_uuid() == "B"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", f"{second / 'missing'},{accounts.parent}")
    assert hook._account_uuid() is None
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: accounts.parent))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR")
    assert hook._account_uuid() == "A"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", " , ")
    assert hook._account_uuid() == "A"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "~/second")
    monkeypatch.setenv("HOME", str(accounts.parent))
    monkeypatch.setenv("USERPROFILE", str(accounts.parent))
    assert hook._account_uuid() == "B"


def test_accounts_pruned_and_reserved_state_preserved(accounts: Path, overview: None) -> None:
    boundary = NOW - 7 * 86400
    state: dict[str, Any] = {
        "accounts": {
            "old": {"uuid": "A", "at": boundary - 1},
            "boundary": {"uuid": "B", "at": boundary},
            "one": {"uuid": "C", "at": NOW},
            "bad": {"uuid": "D", "at": "invalid"},
        },
        "services": {json.dumps(["one", "Codex"]): {"status": "major_outage", "at": NOW}},
        "overview": {"one": NOW},
        json.dumps(["other", "Claude Code", "five_hour"]): {"resets_at": RESET, "level": 95},
    }
    hook.STATE_PATH.write_text(json.dumps(state))
    assert hook.reminder("one", NOW) == ""
    del state["accounts"]["old"]
    del state["accounts"]["bad"]
    assert json.loads(hook.STATE_PATH.read_text()) == {
        **state,
        json.dumps(["other", "Claude Code", "five_hour"]): {
            "resets_at": RESET,
            "anchor_resets_at": RESET,
            "level": 95,
        },
    }


def test_account_line_precedes_resets_and_thresholds(accounts: Path) -> None:
    account_config(accounts, "A")
    hook.reminder("one", NOW)
    hook.STATE_PATH.write_text(
        json.dumps(
            {
                "accounts": {"one": {"uuid": "A", "at": NOW}},
                json.dumps(["one", "Muse", "five_hour"]): {"resets_at": NOW, "level": 95},
            }
        )
    )
    account_config(accounts, "B")
    snapshot()
    claude(95)
    output = hook.reminder("one", NOW + 1)
    assert output.startswith("[usage quota] " + ACCOUNT_LINE + "\nMuse 5-hour quota has reset")
    assert output.index("Muse 5-hour quota has reset") < output.index("Codex 5-hour quota:")
    assert "Claude Code 5-hour quota" not in output
    assert "Claude Code's own quota: unknown." in output
    assert "Before starting a large task" in output


def test_pending_account_excludes_claude_from_overview(accounts: Path, overview: None) -> None:
    account_config(accounts, "A")
    hook.reminder("one", NOW)
    account_config(accounts, "B")
    claude(95)
    assert hook.reminder("one", NOW + 1) == "[usage quota] " + ACCOUNT_LINE
    state = json.loads(hook.STATE_PATH.read_text())
    assert "one" not in state.get("overview", {})
    snapshot()
    output = hook.reminder("one", NOW + 2)
    overview_block = output.split("\n\n")[0]
    assert overview_block.startswith("[usage quota overview]")
    assert "Codex:" in overview_block
    assert "Claude Code:" not in overview_block


def test_low_quota_is_silent(paths: Path) -> None:
    claude(79, 94)
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()


def test_thresholds_and_sessions(paths: Path) -> None:
    claude(82)
    output = hook.reminder("one", NOW)
    assert "Claude Code 5-hour quota: 82% used, resets in 1h 20m (at 09:20 local time)." in output
    assert hook.reminder("one", NOW) == ""
    claude(91)
    assert "91% used" in hook.reminder("one", NOW)
    assert hook.reminder("one", NOW) == ""
    assert "91% used" in hook.reminder("two", NOW)
    claude(96)
    assert "96% used" in hook.reminder("one", NOW)
    claude(82)
    assert hook.reminder("one", NOW) == ""


def test_reset_and_current_clock_time(paths: Path) -> None:
    claude(91, reset=NOW + 20 * 3600)
    output = hook.reminder("one", NOW)
    assert "resets in 20h 0m (at Sat 04:00 local time)." in output
    assert "\nCurrent local time: Fri 08:00.\nClaude Code's own quota:" in output


def test_weekly_threshold(paths: Path) -> None:
    claude(0, 96)
    assert "weekly quota: 96% used" in hook.reminder("one", NOW)


def test_expired_window(paths: Path) -> None:
    claude(99, 99, NOW)
    assert hook.reminder("one", NOW) == ""


def test_stale_snapshot_only_uses_claude(paths: Path) -> None:
    claude(82)
    snapshot(901)
    output = hook.reminder("one", NOW)
    assert "Claude Code" in output
    assert "Codex" not in output
    assert "Antigravity" not in output


def test_snapshot_and_agy_reset(paths: Path) -> None:
    snapshot()
    output = hook.reminder("one", NOW)
    assert "Codex 5-hour quota: 91% used" in output
    assert 'Antigravity CLI (agy) model group "Gemini": 5-hour quota: 82% used' in output
    assert (
        "resets in 40m (at 08:40 local time). Only limits work sent to agy with those models."
        in output
    )
    state = json.loads(hook.STATE_PATH.read_text(encoding="utf-8"))
    assert any(value["resets_at"] == NOW + 2400 for value in state.values())
    assert hook.reminder("one", NOW) == ""


@pytest.mark.parametrize("tool", ["codex", "muse", "antigravity"])
@pytest.mark.parametrize(
    ("updated_at", "hours"),
    [
        (datetime.fromtimestamp(NOW - 172800, UTC).isoformat(), 48),
        (datetime.fromtimestamp(NOW - 3600, UTC).isoformat(), 1),
        (datetime.fromtimestamp(NOW - 600, UTC).isoformat(), None),
        (None, None),
        ("invalid", None),
        ("2026-01-01T00:00:00", None),
    ],
)
def test_per_tool_observation_age(
    paths: Path, tool: str, updated_at: str | None, hours: int | None
) -> None:
    snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    agent: dict[str, Any] = {
        "available": True,
        "age_seconds": 0,
        "seven_day": {"used_percent": 96, "resets_at": RESET},
    }
    if updated_at is not None:
        agent["updated_at"] = updated_at
    if tool == "antigravity":
        agent["groups"] = [{"name": "Gemini", "seven_day": agent.pop("seven_day")}]
        agent["groups"][0]["updated_at"] = datetime.fromtimestamp(NOW, UTC).isoformat()
    data["agents"] = {tool: agent}
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    claude(96)

    output = hook.reminder("one", NOW)
    line = next(line for line in output.splitlines() if "weekly quota: 96%" in line)
    if hours is None:
        assert "last updated" not in output
    else:
        assert line.endswith(f" (last updated {hours}h ago; it may have reset since)")
        assert output.count("last updated") == 1
    assert "last updated" not in next(
        line for line in output.splitlines() if "Claude Code 5-hour quota" in line
    )
    assert hook.reminder("one", NOW) == ""


def agy_weekly() -> None:
    snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"].pop("codex")
    data["agents"]["antigravity"]["groups"] = [
        {
            "name": "CLAUDE AND GPT MODELS",
            "seven_day": {"used_percent": 100, "resets_in_seconds": 177300},
        }
    ]
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))


def test_agy_weekly_has_explicit_scope_and_own_quota(paths: Path) -> None:
    claude(3, 12)
    agy_weekly()
    output = hook.reminder("one", NOW)
    assert output.startswith(
        '[usage quota] Antigravity CLI (agy) model group "CLAUDE AND GPT MODELS": '
        "weekly quota: 100% used, resets in 49h 15m (at Sun 09:15 local time). "
        "Only limits work sent to agy with those models.\n"
    )
    assert output.endswith(
        "Claude Code's own quota: 5-hour 3% used, resets in 1h 20m (at 09:20 local time); "
        "weekly 12% used, resets in 1h 20m (at 09:20 local time). "
        "This Claude Code session runs on this quota."
    )
    assert hook.reminder("one", NOW) == ""


def test_spent_agy_group_names_groups_that_still_have_quota(paths: Path) -> None:
    claude(3, 12)
    agy_weekly()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["antigravity"]["groups"].append(
        {
            "name": "GEMINI MODELS",
            "five_hour": {"used_percent": 1, "resets_in_seconds": 9000},
            "seven_day": {"used_percent": 7.6, "resets_in_seconds": 500000},
        }
    )
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))

    output = hook.reminder("one", NOW)

    assert (
        'Other agy model groups still have quota: "GEMINI MODELS" 7.6% used. '
        "Work sent to agy with those models is unaffected, "
        "so Antigravity as a whole is not used up.\n"
    ) in output


def test_no_open_group_line_when_every_agy_group_is_spent(paths: Path) -> None:
    claude(3, 12)
    agy_weekly()
    assert "Other agy model groups" not in hook.reminder("one", NOW)


@pytest.mark.parametrize("status", [None, "broken", '{"rate_limits": {}}'])
def test_missing_own_quota_is_explicit(paths: Path, status: str | None) -> None:
    if status is not None:
        hook.CLAUDE_STATUS.write_text(status)
    agy_weekly()
    output = hook.reminder("one", NOW)
    assert output.endswith(
        "Claude Code's own quota: unknown. This Claude Code session runs on this quota."
    )


def test_own_quota_agrees_with_threshold_reminder(paths: Path) -> None:
    claude(96, 100)
    output = hook.reminder("one", NOW)
    assert "Claude Code 5-hour quota: 96% used, resets in 1h 20m (at 09:20 local time)." in output
    assert "Claude Code weekly quota: 100% used, resets in 1h 20m (at 09:20 local time)." in output
    assert output.count("Claude Code's own quota:") == 1
    assert output.endswith(
        "Claude Code's own quota: 5-hour 96% used, resets in 1h 20m (at 09:20 local time); "
        "weekly 100% used, resets in 1h 20m (at 09:20 local time). "
        "This Claude Code session runs on this quota."
    )
    assert "unknown" not in output


@pytest.mark.parametrize("used", [0, 100])
def test_own_quota_boundary_percentages(paths: Path, used: float) -> None:
    claude(used, used)
    agy_weekly()
    output = hook.reminder("one", NOW)
    assert f"Claude Code's own quota: 5-hour {used}% used" in output
    assert f"weekly {used}% used" in output


def test_expired_own_quota_is_unknown(paths: Path) -> None:
    claude(100, 100, NOW - 1)
    agy_weekly()
    output = hook.reminder("one", NOW)
    assert "Claude Code's own quota: unknown." in output
    assert "Claude Code 5-hour quota:" not in output


def test_partial_own_quota_keeps_missing_window_unknown(paths: Path) -> None:
    hook.CLAUDE_STATUS.write_text(
        json.dumps({"rate_limits": {"five_hour": {"used_percentage": 0, "resets_at": RESET}}})
    )
    agy_weekly()
    output = hook.reminder("one", NOW)
    assert "5-hour 0% used, resets in 1h 20m (at 09:20 local time); weekly unknown." in output


def test_empty_agy_groups(paths: Path) -> None:
    agy_weekly()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["antigravity"]["groups"] = []
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    claude(0, 0)
    assert hook.reminder("one", NOW) == ""
    claude(80, 0)
    output = hook.reminder("one", NOW)
    assert "Antigravity" not in output
    assert "Claude Code's own quota: 5-hour 80% used" in output


def test_agy_reset_drift_is_not_a_new_window(paths: Path) -> None:
    snapshot()
    assert "Antigravity" in hook.reminder("one", NOW)
    snapshot(-1)  # one second later: generated_at + resets_in_seconds lands a second off
    assert hook.reminder("one", NOW + 1) == ""


@pytest.mark.parametrize("path_name", ["QUOTA_SNAPSHOT", "STATE_PATH"])
def test_corrupt_files(paths: Path, path_name: str) -> None:
    claude(82)
    getattr(hook, path_name).write_text("broken")
    assert "82% used" in hook.reminder("one", NOW)


@pytest.mark.parametrize("stdin", ["broken", "[]", "null", "42", "{}", '{"session_id": 4}'])
def test_bad_stdin(
    paths: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], stdin: str
) -> None:
    claude(82)
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    hook.main()
    assert capsys.readouterr().out == ""


def test_exception_silent(
    paths: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "one"}'))

    def fail(*args: Any) -> str:
        raise OSError("state write failed")

    monkeypatch.setattr(hook, "reminder", fail)
    hook.main()
    assert capsys.readouterr().out == ""


def test_expired_state_pruned_and_new_reset(paths: Path) -> None:
    claude(95)
    hook.reminder("one", NOW)
    claude(82, reset=RESET + 7200)
    assert "82% used" in hook.reminder("one", RESET + 1)
    state = json.loads(hook.STATE_PATH.read_text(encoding="utf-8"))
    assert len(state) == 1
    assert not list(paths.glob("*.tmp"))


def test_install_remove_and_upgrade(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    settings_path = tmp_path / "claude/settings.json"
    settings_path.parent.mkdir()
    target = settings_path.parent / "usage-quota-aware.py"
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings_path)
    monkeypatch.setattr(session_hooks, "QUOTA_AWARE_HOOK_TARGET", target)
    monkeypatch.setattr(setup_hook, "_claude_settings_dir_exists", lambda: True)
    monkeypatch.setattr(session_hooks, "_append_self_heal_log", lambda *args: None)
    existing = {"matcher": "", "hooks": [{"type": "command", "command": "echo other"}]}
    settings_path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [existing]}}))
    assert not session_hooks.is_quota_aware_enabled()
    session_hooks._self_heal_quota_aware()
    assert not target.exists()
    assert session_hooks.enable_quota_aware() == 0
    assert session_hooks.enable_quota_aware() == 0
    assert session_hooks.is_quota_aware_enabled()
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    assert len(settings["hooks"]["UserPromptSubmit"]) == 2
    assert settings["hooks"]["UserPromptSubmit"][0] == existing
    target.write_text('__version__ = "0.1"')
    session_hooks._self_heal_quota_aware()
    assert session_hooks._installed_quota_aware_version() == session_hooks.QUOTA_AWARE_HOOK_VERSION
    target.write_text('__version__ = "99.0"')
    session_hooks._self_heal_quota_aware()
    assert session_hooks._installed_quota_aware_version() == "99.0"
    target.unlink()
    session_hooks._self_heal_quota_aware()
    assert target.exists()
    assert session_hooks.disable_quota_aware() == 0
    assert not target.exists()
    assert not session_hooks.is_quota_aware_enabled()
    assert json.loads(settings_path.read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"] == [
        existing
    ]


def test_shared_entry_preserved(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    monkeypatch.setattr(setup_hook, "_claude_settings_path", lambda: settings_path)
    monkeypatch.setattr(session_hooks, "QUOTA_AWARE_HOOK_TARGET", tmp_path / "hook.py")
    other = {"type": "command", "command": "echo other"}
    settings_path.write_text(
        json.dumps(
            {
                "hooks": {
                    "UserPromptSubmit": [
                        {
                            "matcher": "",
                            "hooks": [
                                other,
                                {
                                    "type": "command",
                                    "command": "/usr/bin/python3 /tmp/usage-quota-aware.py",
                                },
                            ],
                        }
                    ]
                }
            }
        )
    )
    session_hooks.disable_quota_aware()
    assert json.loads(settings_path.read_text(encoding="utf-8"))["hooks"]["UserPromptSubmit"][0][
        "hooks"
    ] == [other]


def test_snapshot_atomic_and_local(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from loaders import agy_quota_probe
    from quota import status_payload

    monkeypatch.setattr(quota_snapshot, "SNAPSHOT_PATH", tmp_path / "quota.json")
    monkeypatch.setattr(
        status_payload, "RATE_LIMIT_LOADERS", {"claude-code": lambda: None, "codex": lambda: None}
    )
    monkeypatch.setattr(status_payload, "_status_grok", lambda now: {"available": False})

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network quota loader must not be called")

    monkeypatch.setattr(agy_quota_probe, "load_quota", fail)
    quota_snapshot.write_snapshot()
    payload = json.loads(quota_snapshot.SNAPSHOT_PATH.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["generated_at"]
    assert set(payload["agents"]) == {"claude-code", "codex", "antigravity", "grok", "muse"}
    assert not list(tmp_path.glob("*.tmp"))


def test_muse_reminder_scope_threshold_and_dedup(paths: Path) -> None:
    snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["muse"] = {
        "available": True,
        "five_hour": {"used_percent": 82, "resets_at": RESET},
        "seven_day": {"used_percent": 96, "resets_at": RESET + 86400},
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    output = hook.reminder("muse", NOW)
    assert "Muse 5-hour quota: 82% used" in output
    assert "Muse weekly quota: 96% used" in output
    assert "Only limits work sent to Muse." in output
    assert hook.reminder("muse", NOW) == ""
    data["agents"]["muse"]["five_hour"]["used_percent"] = 91
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    assert "Muse 5-hour quota: 91% used" in hook.reminder("muse", NOW)


@pytest.mark.parametrize(
    "available,reset,age", [(False, RESET, 0), (True, NOW, 0), (True, RESET, 901)]
)
def test_muse_reminder_ignores_unavailable_expired_stale(
    paths: Path, available: bool, reset: float, age: float
) -> None:
    snapshot(age)
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"] = {
        "muse": {"available": available, "five_hour": {"used_percent": 99, "resets_at": reset}}
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    assert hook.reminder("muse", NOW) == ""


def test_quota_carried_from_another_session_is_not_this_accounts(paths: Path) -> None:
    claude(95, 99)
    status = json.loads(hook.CLAUDE_STATUS.read_text())
    status["_rate_limits_session_id"] = "before-login-switch"
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    assert hook.reminder("one", NOW) == ""
    status["_rate_limits_session_id"] = "one"
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    assert "Claude Code 5-hour quota: 95% used" in hook.reminder("one", NOW)


def test_reset_drift_within_a_window_is_announced_once(paths: Path) -> None:
    claude(91, reset=NOW + 4800 - 31)
    assert "91% used" in hook.reminder("one", NOW)
    claude(91, reset=NOW + 4800 + 29)
    assert hook.reminder("one", NOW) == ""
    claude(91, reset=NOW + 4800 + 3600)
    assert hook.reminder("one", NOW) == ""


def service_snapshot(
    *,
    name: str = "Codex",
    status: str = "partial_outage",
    abnormal: Any = True,
    source: str = "fetched",
    age: float = 0,
) -> None:
    hook.SERVICE_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    hook.SERVICE_SNAPSHOT.write_text(
        json.dumps(
            {
                "generated_at": datetime.fromtimestamp(NOW - age, UTC).isoformat(),
                "services": [
                    {
                        "service_name": name,
                        "is_abnormal": abnormal,
                        "status": status,
                        "description": "Elevated errors",
                        "source": source,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def test_service_incident_changes_and_recovers_once_per_session(paths: Path) -> None:
    service_snapshot()
    assert hook.reminder("one", NOW) == (
        "[usage service status] Codex API official status: partial_outage (Elevated errors). "
        "If a codex exec dispatch fails or hangs, suspect this incident first: "
        "don't retry repeatedly or debug the task brief; switch to another agent "
        "or tell the user. If you are not sending work to Codex, don't mention it."
    )
    assert hook.reminder("one", NOW + 1) == ""
    assert "Codex API official status: partial_outage" in hook.reminder("two", NOW + 1)
    service_snapshot(status="major_outage", source="cache")
    assert "official status: major_outage" in hook.reminder("one", NOW + 2)
    assert hook.reminder("one", NOW + 3) == ""
    service_snapshot(status="operational", abnormal=False)
    assert hook.reminder("one", NOW + 4) == (
        "[usage service status] Codex API official status is back to operational; "
        "the earlier incident notice no longer applies."
    )
    assert hook.reminder("one", NOW + 5) == ""
    records = json.loads(hook.STATE_PATH.read_text())["services"]
    assert json.dumps(["one", "Codex"]) not in records
    assert json.dumps(["two", "Codex"]) in records
    assert "back to operational" in hook.reminder("two", NOW + 5)


def test_suppressed_service_alert_is_not_called_recovered(paths: Path) -> None:
    service_snapshot(status="degraded_performance")
    assert "official status: degraded_performance" in hook.reminder("one", NOW)
    service_snapshot(status="degraded_performance", abnormal=False)
    assert hook.reminder("one", NOW + 1) == (
        "[usage service status] Codex API official status is still degraded_performance, "
        "but it looks like a long-running minor issue; treat the service as usable and the "
        "earlier incident notice as no longer applying."
    )
    assert hook.reminder("one", NOW + 2) == ""


@pytest.mark.parametrize("status", ["unknown", "under_maintenance"])
def test_unrecognized_service_status_neither_announces_nor_recovers(
    paths: Path, status: str
) -> None:
    service_snapshot()
    assert "official status: partial_outage" in hook.reminder("one", NOW)
    service_snapshot(status=status, abnormal=status != "unknown")
    assert hook.reminder("one", NOW + 1) == ""
    assert json.dumps(["one", "Codex"]) in json.loads(hook.STATE_PATH.read_text())["services"]


@pytest.mark.parametrize("name,label", [("Claude", "Claude Code / Claude API"), ("Other", "Other")])
def test_service_claude_and_unknown_wording(paths: Path, name: str, label: str) -> None:
    service_snapshot(name=name)
    assert hook.reminder("one", NOW) == (
        f"[usage service status] {label} official status: partial_outage (Elevated errors). "
        "Slow responses, API errors, or failed subagents in this session may come "
        "from this incident, not from the code; say so if it happens. "
        "Otherwise don't mention it."
    )
    service_snapshot(name=name, status="operational", abnormal=False)
    assert f"{label} official status is back to operational" in hook.reminder("one", NOW)


@pytest.mark.parametrize("source", ["stale", "fallback", "unknown"])
@pytest.mark.parametrize("abnormal", [True, False, "false", 0, 1, None])
def test_untrusted_service_does_not_announce_or_recover(
    paths: Path, source: str, abnormal: Any
) -> None:
    service_snapshot(source=source, abnormal=abnormal)
    assert hook.reminder("one", NOW) == ""
    service_snapshot()
    hook.reminder("one", NOW)
    previous = hook.STATE_PATH.read_text()
    service_snapshot(source=source, abnormal=abnormal)
    assert hook.reminder("one", NOW) == ""
    assert hook.STATE_PATH.read_text() == previous


@pytest.mark.parametrize("abnormal", ["true", "false", 0, 1, None])
def test_service_requires_boolean_abnormal(paths: Path, abnormal: Any) -> None:
    service_snapshot(abnormal=abnormal)
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()


@pytest.mark.parametrize("generated", [None, "invalid", "2026-01-01T00:00:00", "old"])
@pytest.mark.parametrize("abnormal", [True, False])
def test_invalid_or_expired_service_snapshot_does_not_recover(
    paths: Path, generated: Any, abnormal: bool
) -> None:
    service_snapshot()
    hook.reminder("one", NOW)
    previous = hook.STATE_PATH.read_text()
    service_snapshot(abnormal=abnormal, age=901)
    data = json.loads(hook.SERVICE_SNAPSHOT.read_text())
    if generated != "old":
        data["generated_at"] = generated
    hook.SERVICE_SNAPSHOT.write_text(json.dumps(data))
    assert hook.reminder("one", NOW) == ""
    assert hook.reminder("new-session", NOW) == ""
    assert hook.STATE_PATH.read_text() == previous


@pytest.mark.parametrize("payload", ["broken", "[]", '{"services": []}'])
def test_bad_service_snapshot_does_not_block_quota(paths: Path, payload: str) -> None:
    hook.SERVICE_SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    hook.SERVICE_SNAPSHOT.write_text(payload)
    claude(82)
    assert hook.reminder("one", NOW).startswith("[usage quota] Claude Code 5-hour quota:")


def test_service_snapshot_boundary_and_malformed_entries(paths: Path) -> None:
    service_snapshot(age=900)
    data = json.loads(hook.SERVICE_SNAPSHOT.read_text())
    data["services"] += [None, "broken", {}, {"source": "cache", "is_abnormal": True}]
    hook.SERVICE_SNAPSHOT.write_text(json.dumps(data))
    output = hook.reminder("one", NOW)
    assert output.startswith("[usage service status] Codex API official status:")
    assert "[usage quota]" not in output
    assert "Before starting a large task" not in output
    assert "Claude Code's own quota" not in output


def test_quota_only_unchanged_and_both_blocks_ordered(paths: Path) -> None:
    claude(82)
    quota = hook.reminder("quota-only", NOW)
    assert quota == (
        "[usage quota] Claude Code 5-hour quota: 82% used, resets in 1h 20m "
        "(at 09:20 local time). Only limits work run in Claude Code.\n"
        "Quotas for other tools or model groups do not limit this Claude Code session. "
        "Before starting a large task (many files, long runs, subagents) that will use one "
        "of these quotas, tell the user the remaining quota and reset time, and ask whether "
        "to do a smaller part now or wait for the reset. Otherwise, just proceed and don't "
        "mention quota.\nCurrent local time: Fri 08:00.\n"
        "Claude Code's own quota: 5-hour 82% used, resets in 1h 20m "
        "(at 09:20 local time); weekly 0% used, resets in 1h 20m "
        "(at 09:20 local time). This Claude Code session runs on this quota."
    )
    service_snapshot()
    both = hook.reminder("both", NOW)
    assert both.startswith(quota + "\n\n[usage service status] ")
    assert hook.reminder("both", NOW) == ""
    service_snapshot(status="major_outage")
    assert hook.reminder("both", NOW).startswith("[usage service status] ")
    state = json.loads(hook.STATE_PATH.read_text())
    assert state[json.dumps(["both", "Claude Code", "five_hour"])] == {
        "resets_at": RESET,
        "anchor_resets_at": RESET,
        "level": 80,
    }
    assert state["services"][json.dumps(["both", "Codex"])] == {
        "status": "major_outage",
        "at": NOW,
    }
    claude(91)
    assert hook.reminder("both", NOW).startswith("[usage quota] ")
    assert hook.reminder("both", NOW) == ""


def test_service_records_pruned_and_saved_without_notices(paths: Path) -> None:
    expired = json.dumps(["old", "Codex"])
    current = json.dumps(["other", "Claude"])
    quota_key = json.dumps(["one", "Claude Code", "five_hour"])
    quota_record = {"resets_at": RESET, "level": 80}
    hook.STATE_PATH.write_text(
        json.dumps(
            {
                quota_key: quota_record,
                "services": {
                    expired: {"status": "partial_outage", "at": NOW - 7 * 86400 - 1},
                    current: {"status": "major_outage", "at": NOW - 7 * 86400},
                    "bad": {"status": "partial_outage", "at": "invalid"},
                },
            }
        )
    )
    assert hook.reminder("one", NOW) == ""
    state = json.loads(hook.STATE_PATH.read_text())
    assert state[quota_key] == {**quota_record, "anchor_resets_at": RESET}
    assert state["services"] == {current: {"status": "major_outage", "at": NOW - 7 * 86400}}
    assert not list(paths.glob("*.tmp"))


def test_service_normal_without_record_is_silent(paths: Path) -> None:
    service_snapshot(status="operational", abnormal=False)
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()


def test_service_hook_versions_match() -> None:
    assert hook.__version__ == session_hooks.QUOTA_AWARE_HOOK_VERSION == "1.21"


@pytest.mark.parametrize("window,label", [("five_hour", "5-hour"), ("seven_day", "weekly")])
@pytest.mark.parametrize("visible", [False, True])
def test_warned_quota_resets_once(paths: Path, window: str, label: str, visible: bool) -> None:
    claude(95 if window == "five_hour" else 0, 95 if window == "seven_day" else 0)
    assert f"Claude Code {label} quota: 95% used" in hook.reminder("one", NOW)
    if visible:
        claude(20, 20, reset=RESET + 5 * 3600)
    usage = " (now 20% used)" if visible else ""
    assert hook.reminder("one", RESET) == (
        f"[usage quota] Claude Code {label} quota has reset{usage}. "
        f"The earlier Claude Code {label} quota notice no longer applies."
    )
    assert json.loads(hook.STATE_PATH.read_text()) == {}
    assert hook.reminder("one", RESET + 1) == ""


@pytest.mark.parametrize("difference", [599, 600, 7200, -7200])
def test_early_codex_reset(paths: Path, difference: float) -> None:
    snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"] = {
        "codex": {
            "available": True,
            "five_hour": {"used_percent": 95, "resets_at": NOW + 3 * 3600},
        }
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    assert "Codex 5-hour quota: 95% used" in hook.reminder("one", NOW)
    data["agents"]["codex"]["five_hour"] = {
        "used_percent": 10,
        "resets_at": NOW + 3 * 3600 + difference,
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    previous = hook.STATE_PATH.read_text()
    output = hook.reminder("one", NOW)
    if difference >= 600:
        assert output == (
            "[usage quota] Codex 5-hour quota has reset (now 10% used). "
            "The earlier Codex 5-hour quota notice no longer applies."
        )
        assert json.loads(hook.STATE_PATH.read_text()) == {}
    else:
        assert output == ""
        if abs(difference) < 600:
            state = json.loads(hook.STATE_PATH.read_text())
            key = json.dumps(["one", "Codex", "five_hour"])
            expected = json.loads(previous)[key]
            expected["resets_at"] = NOW + 3 * 3600 + difference
            assert state[key] == expected
        else:
            assert hook.STATE_PATH.read_text() == previous
    assert hook.reminder("one", NOW) == ""


@pytest.mark.parametrize("difference", [600, 7200])
@pytest.mark.parametrize("used", [95, 99])
@pytest.mark.parametrize("at", [NOW, RESET])
def test_later_reset_estimate_keeps_announced_level_and_anchor(
    paths: Path, difference: float, used: float, at: float
) -> None:
    claude(95)
    assert "5-hour quota: 95% used" in hook.reminder("one", NOW)
    claude(used, reset=RESET + difference)
    assert hook.reminder("one", at) == ""
    key = json.dumps(["one", "Claude Code", "five_hour"])
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": RESET + difference,
        "anchor_resets_at": RESET,
        "level": 95,
    }


def test_f1_real_loader_cli_rounding_then_fallback_source(
    paths: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = [NOW]
    launches: list[float] = []

    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Clock:
            return cls.fromtimestamp(at[0], tz)

    monkeypatch.setattr(probe, "datetime", Clock)
    monkeypatch.setattr(probe, "time", SimpleNamespace(monotonic=lambda: at[0]))
    monkeypatch.setattr(probe, "_probe_via_cli", _probe_via_cli)
    monkeypatch.setattr(probe, "find_agy", lambda: "/fake/agy")
    monkeypatch.setattr(probe, "_CLI_LOG_PATH", paths / "cli.log")
    monkeypatch.setattr(probe, "_cli_retry_after_monotonic", 0.0)
    monkeypatch.setattr(probe, "_rate_limit_until_monotonic", 0.0)
    monkeypatch.setattr(probe, "_group_seen_at", {})
    monkeypatch.setattr(probe, "_weekly_reset_times", set())
    monkeypatch.setattr(probe, "BACKGROUND_AGY_LOCK", threading.Lock())
    monkeypatch.setattr(probe, "_token_cache", {})
    probe._TOKEN_PATH.write_text(
        json.dumps(
            {"token": {"access_token": "fake-access-token", "expiry": "2030-01-01T00:00:00+00:00"}}
        )
    )

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert command[0] == "/fake/agy"
        launches.append(at[0])
        if len(launches) == 3:
            return subprocess.CompletedProcess(command, 1, b"", b"offline CLI")
        payload = {
            "command": {
                "data": {
                    "groups": [
                        {
                            "name": "Gemini models",
                            "buckets": [
                                {
                                    "bucketId": "session",
                                    "remainingFraction": 0.05,
                                    "resetTime": datetime.fromtimestamp(
                                        NOW + 18059, UTC
                                    ).isoformat(),
                                }
                            ],
                        }
                    ]
                }
            }
        }
        return subprocess.CompletedProcess(command, 0, json.dumps(payload).encode(), b"")

    def post(url: str, *args: object) -> object:
        if url == probe._QUOTA_URL:
            return {"groups": [{"name": "Claude and GPT models", "buckets": []}]}
        assert url == probe._MODELS_URL
        return {
            "models": {
                "gemini-flash": {
                    "quotaInfo": {
                        "remainingFraction": 0.05,
                        "resetTime": datetime.fromtimestamp(NOW + 18659, UTC).isoformat(),
                    }
                }
            }
        }

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(probe, "_post_json", post)
    outputs = []
    reset_offsets = []
    for elapsed in (0, 330, 660):
        at[0] = NOW + elapsed
        assert probe.load_quota(max_age_minutes=0) is not None
        agent = status_payload._status_antigravity(int(at[0]))
        window = agent["groups"][0]["five_hour"]
        assert window["used_percent"] == 95
        reset_offsets.append(elapsed + window["resets_in_seconds"])
        hook.QUOTA_SNAPSHOT.write_text(
            json.dumps(
                {
                    "generated_at": datetime.fromtimestamp(at[0], UTC).isoformat(),
                    "agents": {"antigravity": agent},
                }
            )
        )
        outputs.append(hook.reminder("one", at[0]))
    assert launches == [NOW, NOW + 330, NOW + 660]
    assert reset_offsets == [18059, 18059, 18659]
    assert "5-hour quota: 95% used" in outputs[0]
    assert outputs[1:] == ["", ""]
    key = json.dumps(["one", "Antigravity (GEMINI MODELS)", "five_hour"])
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": NOW + 18659,
        "anchor_resets_at": NOW + 18059,
        "level": 95,
    }


@pytest.mark.parametrize("drift", [60, 599])
def test_agy_reset_within_tolerance_keeps_notice(paths: Path, drift: float) -> None:
    agy_weekly()
    assert "weekly quota: 100% used" in hook.reminder("one", NOW)
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["antigravity"]["groups"][0]["seven_day"]["resets_in_seconds"] += drift
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    previous = hook.STATE_PATH.read_text()
    assert hook.reminder("one", NOW) == ""
    state = json.loads(hook.STATE_PATH.read_text())
    key = json.dumps(["one", "Antigravity (CLAUDE AND GPT MODELS)", "seven_day"])
    expected = json.loads(previous)[key]
    expected["resets_at"] += drift
    assert state[key] == expected


def test_agy_reset_uses_group_name_without_current_window(paths: Path) -> None:
    agy_weekly()
    hook.reminder("one", NOW)
    assert hook.reminder("one", NOW + 177300) == (
        '[usage quota] Antigravity CLI (agy) model group "CLAUDE AND GPT MODELS" '
        "weekly quota has reset. "
        'The earlier Antigravity CLI (agy) model group "CLAUDE AND GPT MODELS" '
        "weekly quota notice no longer applies."
    )
    assert hook.reminder("one", NOW + 177301) == ""


def test_never_warned_reset_is_silent(paths: Path) -> None:
    claude(79, 94)
    assert hook.reminder("one", NOW) == ""
    assert hook.reminder("one", RESET) == ""
    claude(20, 20, reset=RESET + 5 * 3600)
    assert hook.reminder("one", RESET + 1) == ""
    assert not hook.STATE_PATH.exists()


def test_reset_waits_for_own_session(paths: Path) -> None:
    claude(95)
    hook.reminder("one", NOW)
    previous = hook.STATE_PATH.read_text()
    assert hook.reminder("two", RESET) == ""
    assert hook.STATE_PATH.read_text() == previous
    assert hook.reminder("one", RESET + 1) == (
        "[usage quota] Claude Code 5-hour quota has reset. "
        "The earlier Claude Code 5-hour quota notice no longer applies."
    )
    assert hook.reminder("one", RESET + 2) == ""


def test_quota_pruning_is_saved_without_notices(paths: Path) -> None:
    old = json.dumps(["old", "Codex", "five_hour"])
    boundary = json.dumps(["boundary", "Muse", "seven_day"])
    current = json.dumps(["other", "Claude Code", "five_hour"])
    records = {
        old: {"resets_at": NOW - 7 * 86400 - 1, "level": 95},
        boundary: {"resets_at": NOW - 7 * 86400, "level": 95},
        current: {"resets_at": RESET, "level": 80},
    }
    hook.STATE_PATH.write_text(json.dumps(records))
    assert hook.reminder("one", NOW) == ""
    records.pop(old)
    assert json.loads(hook.STATE_PATH.read_text()) == {
        key: {**record, "anchor_resets_at": record["resets_at"]} for key, record in records.items()
    }
    assert hook.reminder("boundary", NOW) == (
        "[usage quota] Muse weekly quota has reset. "
        "The earlier Muse weekly quota notice no longer applies."
    )
    assert json.loads(hook.STATE_PATH.read_text()) == {
        current: {**records[current], "anchor_resets_at": RESET}
    }


def test_reset_before_new_threshold_and_record(paths: Path) -> None:
    claude(95)
    hook.reminder("one", NOW)
    claude(82, reset=RESET + 5 * 3600)
    output = hook.reminder("one", RESET)
    assert output.startswith(
        "[usage quota] Claude Code 5-hour quota has reset (now 82% used). "
        "The earlier Claude Code 5-hour quota notice no longer applies.\n"
        "Claude Code 5-hour quota: 82% used, "
    )
    assert "Before starting a large task" in output
    assert "Current local time:" in output
    assert "Claude Code's own quota:" in output
    assert json.loads(hook.STATE_PATH.read_text()) == {
        json.dumps(["one", "Claude Code", "five_hour"]): {
            "resets_at": RESET + 5 * 3600,
            "anchor_resets_at": RESET + 5 * 3600,
            "level": 80,
        }
    }
    assert hook.reminder("one", RESET + 1) == ""


def test_reset_only_and_service_blocks_ordered(paths: Path) -> None:
    claude(95, reset=NOW + 1)
    hook.reminder("one", NOW)
    service_snapshot()
    service = hook.reminder("service-only", NOW + 1)
    assert service.startswith("[usage service status] Codex API official status:")
    assert hook.reminder("one", NOW + 1) == (
        "[usage quota] Claude Code 5-hour quota has reset. "
        "The earlier Claude Code 5-hour quota notice no longer applies.\n\n" + service
    )
    assert hook.reminder("one", NOW + 2) == ""


def overview_snapshot() -> None:
    hook.QUOTA_SNAPSHOT.write_text(
        json.dumps(
            {
                "generated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                "agents": {
                    "codex": {
                        "available": True,
                        "updated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                        "five_hour": {"used_percent": 5, "resets_at": RESET},
                        "seven_day": {"used_percent": 20, "resets_at": RESET},
                    },
                    "muse": {
                        "available": True,
                        "updated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                        "five_hour": {"used_percent": 9, "resets_at": RESET},
                    },
                    "antigravity": {
                        "available": True,
                        "updated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                        "groups": [
                            {
                                "name": "GEMINI 4 ARGON",
                                "seven_day": {"used_percent": 75.6, "resets_in_seconds": 4800},
                            }
                        ],
                    },
                },
            }
        )
    )


def test_overview_exact_text_and_once_per_session(overview: None) -> None:
    claude(3, 12)
    overview_snapshot()
    assert hook.reminder("one", NOW) == (
        "[usage quota overview] Quota at the start of this conversation:\n"
        "Claude Code: 5-hour 3% used, resets in 1h 20m (at 09:20 local time); "
        "weekly 12% used, resets in 1h 20m (at 09:20 local time).\n"
        "Codex: 5-hour 5% used, resets in 1h 20m (at 09:20 local time); "
        "weekly 20% used, resets in 1h 20m (at 09:20 local time).\n"
        "Muse: 5-hour 9% used, resets in 1h 20m (at 09:20 local time).\n"
        'Antigravity CLI (agy) model group "GEMINI 4 ARGON": '
        "weekly 75.6% used, resets in 1h 20m (at 09:20 local time).\n"
        "Current local time: Fri 08:00.\n"
        "Use this only to choose which tool or agent to send work to and whether to wait "
        "for a reset; plenty of quota is not a reason to do more than the user asked. "
        "Don't mention it unless the user asks or it changes a decision."
    )
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW}}
    assert hook.reminder("one", NOW + 1) == ""
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW}}


def test_overview_waits_until_claude_quota_belongs_to_session(overview: None) -> None:
    claude(3, 12)
    status = json.loads(hook.CLAUDE_STATUS.read_text())
    status["_rate_limits_session_id"] = "previous"
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    overview_snapshot()
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()
    status["_rate_limits_session_id"] = "one"
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    assert "\nClaude Code: 5-hour 3% used" in hook.reminder("one", NOW + 1)


def test_overview_each_session_gets_its_own(overview: None) -> None:
    claude(0, 0)
    assert hook.reminder("one", NOW).startswith("[usage quota overview] ")
    assert hook.reminder("two", NOW + 1).startswith("[usage quota overview] ")
    assert hook.reminder("one", NOW + 2) == ""
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW, "two": NOW + 1}}


@pytest.mark.parametrize(
    "tool,label", [("codex", "Codex:"), ("muse", "Muse:"), ("antigravity", "Antigravity CLI")]
)
def test_overview_excludes_stale_tool(overview: None, tool: str, label: str) -> None:
    claude(3, 12)
    overview_snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"][tool]["updated_at"] = datetime.fromtimestamp(NOW - 3600, UTC).isoformat()
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    output = hook.reminder("one", NOW)
    assert output.startswith("[usage quota overview] ")
    assert "Claude Code: 5-hour 3% used" in output
    assert label not in output
    assert "last updated" not in output
    assert json.loads(hook.STATE_PATH.read_text())["overview"] == {"one": NOW}


@pytest.mark.parametrize("data_kind", ["missing", "stale", "expired_snapshot"])
def test_overview_waits_for_usable_data(overview: None, data_kind: str) -> None:
    if data_kind != "missing":
        overview_snapshot()
        data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
        if data_kind == "stale":
            for agent in data["agents"].values():
                agent["updated_at"] = datetime.fromtimestamp(NOW - 3600, UTC).isoformat()
        else:
            data["generated_at"] = datetime.fromtimestamp(NOW - 901, UTC).isoformat()
        hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()
    overview_snapshot()
    assert hook.reminder("one", NOW + 1).startswith("[usage quota overview] ")
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW + 1}}


def test_overview_threshold_and_service_blocks_ordered(
    overview: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    claude(82)
    service_snapshot()
    output = hook.reminder("one", NOW)
    blocks = output.split("\n\n")
    assert len(blocks) == 3
    assert blocks[0].startswith("[usage quota overview] ")
    assert blocks[1].startswith("[usage quota] Claude Code 5-hour quota: 82% used")
    assert blocks[2].startswith("[usage service status] Codex API official status:")
    monkeypatch.setattr(hook, "_overview_reminder", lambda *_args: ("", False))
    assert "\n\n".join(blocks[1:]) == hook.reminder("without-overview", NOW)
    state = json.loads(hook.STATE_PATH.read_text())
    assert state["overview"] == {"one": NOW}
    assert state[json.dumps(["one", "Claude Code", "five_hour"])] == {
        "resets_at": RESET,
        "anchor_resets_at": RESET,
        "level": 80,
    }


def test_overview_prunes_its_records_and_preserves_quota_records(overview: None) -> None:
    quota_key = json.dumps(["other", "Codex", "five_hour"])
    quota_record = {"resets_at": RESET, "level": 80}
    records = {
        "one": NOW,
        "boundary": NOW - 7 * 86400,
        "expired": NOW - 7 * 86400 - 1,
        "invalid": "bad",
        "boolean": True,
    }
    hook.STATE_PATH.write_text(json.dumps({"overview": records, quota_key: quota_record}))
    claude(3, 12)
    assert hook.reminder("one", NOW) == ""
    assert json.loads(hook.STATE_PATH.read_text()) == {
        "overview": {"one": NOW, "boundary": NOW - 7 * 86400},
        quota_key: {**quota_record, "anchor_resets_at": RESET},
    }
    assert hook.reminder("expired", NOW).startswith("[usage quota overview] ")
    assert json.loads(hook.STATE_PATH.read_text())[quota_key] == {
        **quota_record,
        "anchor_resets_at": RESET,
    }
    output = hook.reminder("other", RESET)
    assert output == (
        "[usage quota] Codex 5-hour quota has reset. "
        "The earlier Codex 5-hour quota notice no longer applies."
    )
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW, "expired": NOW}}


@pytest.mark.parametrize("previous", [None, [], "invalid", {"invalid": {"at": NOW}}])
def test_overview_malformed_state_does_not_block_output(overview: None, previous: Any) -> None:
    hook.STATE_PATH.write_text(json.dumps({"overview": previous}))
    claude(0, 0)
    assert hook.reminder("one", NOW).startswith("[usage quota overview] ")
    assert json.loads(hook.STATE_PATH.read_text()) == {"overview": {"one": NOW}}


def test_parallel_prompts_preserve_all_records(
    accounts: Path, overview: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    account_config(accounts, "A")
    overview_snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["codex"]["five_hour"]["used_percent"] = 91
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    service_snapshot()
    read = hook._read
    start = threading.Barrier(2)

    def slow_read(path: Path) -> dict[str, Any]:
        result = read(path)
        if path == hook.STATE_PATH:
            # Leave enough overlap to expose an unlocked read-decide-write.
            time.sleep(0.05)
        return result

    def prompt(session: str) -> str:
        start.wait(timeout=5)
        return hook.reminder(session, NOW)

    with monkeypatch.context() as patch:
        patch.setattr(hook, "_read", slow_read)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(prompt, session) for session in ("one", "two")]
            assert all("[usage quota overview]" in future.result(timeout=5) for future in futures)
    state = read(hook.STATE_PATH)
    assert set(state["accounts"]) == set(state["overview"]) == {"one", "two"}
    for session in ("one", "two"):
        assert json.dumps([session, "Codex"]) in state["services"]
        assert json.dumps([session, "Codex", "five_hour"]) in state
        assert hook.reminder(session, NOW) == ""
    if sys.platform != "win32":
        assert hook.STATE_PATH.with_suffix(".lock").stat().st_mode & 0o777 == 0o600


def test_parallel_prompts_same_session_warn_once(paths: Path) -> None:
    claude(95)
    start = threading.Barrier(2)

    def prompt() -> str:
        start.wait(timeout=5)
        return hook.reminder("one", NOW)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(prompt) for _ in range(2)]
        outputs = [future.result(timeout=5) for future in futures]
    assert sum("Claude Code 5-hour quota: 95% used" in output for output in outputs) == 1
    assert outputs.count("") == 1


@pytest.mark.parametrize("backend", ["posix", "windows"])
@pytest.mark.parametrize("contended", [False, True])
def test_lock_errors_and_deadline_allow_prompt(
    paths: Path, monkeypatch: pytest.MonkeyPatch, backend: str, contended: bool
) -> None:
    import errno
    from types import SimpleNamespace

    attempts = []

    def unavailable(*args: Any) -> None:
        attempts.append(args)
        raise OSError(errno.EACCES if contended else errno.EBADF, "lock unavailable")

    native = SimpleNamespace(flock=unavailable, LOCK_EX=2, LOCK_NB=4, LOCK_UN=8)
    windows = SimpleNamespace(locking=unavailable, LK_NBLCK=2, LK_UNLCK=0)
    monkeypatch.setattr(hook, "_fcntl", native if backend == "posix" else None)
    monkeypatch.setattr(hook, "_msvcrt", windows if backend == "windows" else None)
    clock = iter([0.0, 0.1, 0.6])
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(time, "sleep", lambda _: None)
    claude(95)
    assert "Claude Code 5-hour quota: 95% used" in hook.reminder("one", NOW)
    assert len(attempts) == (2 if contended else 1)
    assert hook._LOCK_TIMEOUT_S <= 1


def test_lock_open_failure_allows_prompt(paths: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    open_file = os.open

    def unavailable(path: Any, *args: Any, **kwargs: Any) -> int:
        if path == hook.STATE_PATH.with_suffix(".lock"):
            raise OSError("lock file unavailable")
        return open_file(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", unavailable)
    claude(95)
    assert "Claude Code 5-hour quota: 95% used" in hook.reminder("one", NOW)


@pytest.fixture
def status_writer(paths: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from usage_hooks import usage_statusline

    monkeypatch.setattr(usage_statusline, "STATUS_FILE", str(hook.CLAUDE_STATUS))
    monkeypatch.setattr(usage_statusline, "LOCK_FILE", str(paths / "status.lock"))
    return usage_statusline.save


@pytest.mark.parametrize("complete", [True, False])
def test_claude_redraw_preserves_quota_observation_age(
    accounts: Path, overview: None, status_writer: Any, complete: bool
) -> None:
    account_config(accounts, "A")
    observed = NOW - 7200
    limits = {"five_hour": {"used_percentage": 95, "resets_at": RESET}}
    if complete:
        limits["seven_day"] = {"used_percentage": 10, "resets_at": RESET}
    status_writer(
        {"session_id": "one", "rate_limits": limits}, datetime.fromtimestamp(observed, UTC)
    )
    status_writer({"session_id": "one"}, datetime.fromtimestamp(NOW, UTC))

    saved = hook._read(hook.CLAUDE_STATUS)
    assert saved["_received_at_ts"] == NOW
    expected = {"five_hour": observed}
    if complete:
        expected["seven_day"] = observed
    assert saved["_rate_limits_observed_at"] == expected
    output = hook.reminder("one", NOW)
    assert "[usage quota overview]" not in output
    assert "last updated 2h ago" in output


@pytest.mark.parametrize("fresh_window", ["five_hour", "seven_day"])
def test_claude_quota_reminder_uses_each_windows_observation_age(
    accounts: Path, status_writer: Any, fresh_window: str
) -> None:
    account_config(accounts, "A")
    labels = {"five_hour": "5-hour", "seven_day": "weekly"}
    cached_window = next(window for window in labels if window != fresh_window)
    claude(96, 96)
    status = hook._read(hook.CLAUDE_STATUS)
    status.update({"_rate_limits_account_uuid": "A", "_rate_limits_observed_at": NOW - 7200})
    hook.CLAUDE_STATUS.write_text(json.dumps(status), encoding="utf-8")
    legacy_windows = hook._windows("one", NOW, {})
    assert {window[1] for window in legacy_windows} == set(labels)
    assert all("last updated 2h ago" in window[-1] for window in legacy_windows)
    status_writer(
        {"session_id": "one", "rate_limits": {fresh_window: status["rate_limits"][fresh_window]}},
        datetime.fromtimestamp(NOW, UTC),
    )

    lines = hook.reminder("one", NOW).splitlines()
    fresh = next(line for line in lines if f"{labels[fresh_window]} quota: 96% used" in line)
    cached = next(line for line in lines if f"{labels[cached_window]} quota: 96% used" in line)
    assert "last updated" not in fresh
    assert "last updated 2h ago" in cached


def test_claude_own_quota_footer_keeps_each_windows_observation_age(paths: Path) -> None:
    claude(75, 60)
    status = hook._read(hook.CLAUDE_STATUS)
    status["_rate_limits_observed_at"] = {"five_hour": NOW - 4 * 3600, "seven_day": NOW}
    hook.CLAUDE_STATUS.write_text(json.dumps(status), encoding="utf-8")
    snapshot()

    output = hook.reminder("one", NOW)

    assert "Codex 5-hour quota: 91% used" in output
    footer = next(
        line for line in output.splitlines() if line.startswith("Claude Code's own quota:")
    )
    assert "5-hour 75% used" in footer
    assert " (last updated 4h ago; it may have reset since); weekly 60% used" in footer
    assert footer.count("last updated") == 1


@pytest.mark.parametrize("new_session", ["one", "two"])
def test_weekly_only_account_does_not_inherit_previous_accounts_five_hour(
    accounts: Path, status_writer: Any, new_session: str
) -> None:
    from usage_hooks import usage_statusline

    account_config(accounts, "A")
    status_writer(
        {
            "session_id": "one",
            "rate_limits": {
                "five_hour": {"used_percentage": 99, "resets_at": RESET},
                "seven_day": {"used_percentage": 50, "resets_at": RESET + 86400},
            },
        },
        datetime.fromtimestamp(NOW, UTC),
    )
    hook.reminder("one", NOW)
    account_config(accounts, "B")
    hook.reminder(new_session, NOW + 1)
    weekly = {"used_percentage": 3, "resets_at": RESET + 100000}
    data = {"session_id": new_session, "rate_limits": {"seven_day": weekly}}
    status_writer(data, datetime.fromtimestamp(NOW + 2, UTC))

    assert hook._read(hook.CLAUDE_STATUS)["rate_limits"] == {"seven_day": weekly}
    assert "99%" not in usage_statusline.render(data, datetime.fromtimestamp(NOW + 2, UTC))
    assert "5-hour quota: 99%" not in hook.reminder(new_session, NOW + 3)


def test_own_session_status_from_previous_account_is_not_reused(accounts: Path) -> None:
    account_config(accounts, "B")
    claude(99)
    status = hook._read(hook.CLAUDE_STATUS)
    status.update({"_rate_limits_session_id": "one", "_rate_limits_account_uuid": "A"})
    hook.CLAUDE_STATUS.write_text(json.dumps(status))

    assert hook.reminder("one", NOW) == ""


@pytest.mark.parametrize("fresh", ["five_hour", "seven_day"])
def test_account_switch_filters_each_cached_window(
    accounts: Path, overview: None, status_writer: Any, fresh: str
) -> None:
    account_config(accounts, "A")
    old = {
        "five_hour": {"used_percentage": 95, "resets_at": RESET},
        "seven_day": {"used_percentage": 96, "resets_at": NOW + 86400},
    }
    status_writer({"session_id": "one", "rate_limits": old}, datetime.fromtimestamp(NOW, UTC))
    hook.reminder("one", NOW)
    account_config(accounts, "B")
    assert ACCOUNT_LINE in hook.reminder("one", NOW + 1)
    status_writer(
        {"session_id": "one", "rate_limits": {fresh: {**old[fresh], "used_percentage": 3}}},
        datetime.fromtimestamp(NOW + 2, UTC),
    )
    cached = "seven_day" if fresh == "five_hour" else "five_hour"
    assert cached not in hook._read(hook.CLAUDE_STATUS)["rate_limits"]
    # Force a new overview and a quota warning to check both descriptions.
    state = hook._read(hook.STATE_PATH)
    state.pop("overview")
    hook._save(state)
    snapshot()
    output = hook.reminder("one", NOW + 3)
    label = "weekly" if fresh == "seven_day" else "5-hour"
    stale_label = "5-hour" if fresh == "seven_day" else "weekly"
    assert f"Claude Code: {label} 3% used" in output
    assert f"{stale_label} unknown" in output
    assert "95% used" not in output and "96% used" not in output
    assert "Claude Code " + stale_label + " quota has reset" not in output
    assert "old_limits" not in hook._read(hook.STATE_PATH)["accounts"]["one"]
    status_writer(
        {"session_id": "one", "rate_limits": {cached: {**old[cached], "used_percentage": 97}}},
        datetime.fromtimestamp(NOW + 4, UTC),
    )
    assert f"Claude Code {stale_label} quota: 97% used" in hook.reminder("one", NOW + 4)
    assert "old_limits" not in hook._read(hook.STATE_PATH)["accounts"]["one"]


def test_account_switch_drops_expired_cached_windows(accounts: Path) -> None:
    account_config(accounts, "A")
    claude(95, 96, reset=NOW + 2)
    hook.reminder("one", NOW)
    account_config(accounts, "B")
    assert ACCOUNT_LINE in hook.reminder("one", NOW + 1)
    assert hook.reminder("one", NOW + 2) == ""
    assert "old_limits" not in hook._read(hook.STATE_PATH)["accounts"]["one"]


@pytest.mark.parametrize("tool", ["Claude Code", "Codex", "Antigravity (GEMINI)"])
@pytest.mark.parametrize("used", [10, 95])
def test_same_window_drift_keeps_level_and_does_not_reset(
    paths: Path, tool: str, used: float
) -> None:
    def observation(at: float, reset: float, percentage: float) -> None:
        window = {"used_percent": percentage, "resets_at": reset}
        agents: dict[str, Any] = {}
        if tool == "Claude Code":
            claude(percentage, reset=reset)
        elif tool == "Codex":
            agents["codex"] = {"available": True, "five_hour": window}
        else:
            window.pop("resets_at")
            window["resets_in_seconds"] = reset - at
            agents["antigravity"] = {
                "available": True,
                "groups": [{"name": "GEMINI", "five_hour": window}],
            }
        hook.QUOTA_SNAPSHOT.write_text(
            json.dumps(
                {"generated_at": datetime.fromtimestamp(at, UTC).isoformat(), "agents": agents}
            )
        )

    observation(NOW, NOW + 60, 95)
    assert "5-hour quota: 95% used" in hook.reminder("one", NOW)
    observation(NOW + 30, NOW + 120, used)
    assert hook.reminder("one", NOW + 30) == ""
    assert hook.reminder("one", NOW + 60) == ""
    key = json.dumps(["one", tool, "five_hour"])
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": NOW + 120,
        "anchor_resets_at": NOW + 60,
        "level": 95,
    }
    observation(NOW + 61, NOW + 120, 95)
    assert hook.reminder("one", NOW + 61) == ""
    assert "5-hour quota has reset" in hook.reminder("one", NOW + 120)
    assert hook.reminder("one", NOW + 121) == ""


def test_expired_record_with_same_window_observation_does_not_reset(paths: Path) -> None:
    key = json.dumps(["one", "Claude Code", "five_hour"])
    hook.STATE_PATH.write_text(json.dumps({key: {"resets_at": NOW - 1, "level": 95}}))
    claude(95, reset=NOW + 598)
    assert hook.reminder("one", NOW) == ""
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": NOW + 598,
        "anchor_resets_at": NOW - 1,
        "level": 95,
    }


@pytest.mark.parametrize("owner", [None, "missing", "previous"])
@pytest.mark.parametrize("oauth", [False, True])
def test_overview_owner_null_waits_only_for_known_oauth(
    accounts: Path, overview: None, status_writer: Any, owner: Any, oauth: bool
) -> None:
    if oauth:
        account_config(accounts, "A")
    overview_snapshot()
    status_writer({"session_id": "one"}, datetime.fromtimestamp(NOW, UTC))
    status = hook._read(hook.CLAUDE_STATUS)
    assert status["_rate_limits_session_id"] is None
    if owner == "missing":
        status.pop("_rate_limits_session_id")
    else:
        status["_rate_limits_session_id"] = owner
    hook.CLAUDE_STATUS.write_text(json.dumps(status))
    pending = owner == "previous" or (owner is None and oauth)
    first = hook.reminder("one", NOW)
    assert ("[usage quota overview]" not in first) == pending
    assert ("one" not in hook._read(hook.STATE_PATH).get("overview", {})) == pending
    status_writer(
        {
            "session_id": "one",
            "rate_limits": {
                "five_hour": {"used_percentage": 3, "resets_at": RESET},
                "seven_day": {"used_percentage": 12, "resets_at": RESET},
            },
        },
        datetime.fromtimestamp(NOW + 1, UTC),
    )
    second = hook.reminder("one", NOW + 2)
    if pending:
        assert "Claude Code: 5-hour 3% used" in second and "weekly 12% used" in second
    else:
        assert second == ""
    assert hook.reminder("one", NOW + 3) == ""


@pytest.mark.parametrize("backend", ["posix", "windows"])
def test_lock_retries_then_releases(
    paths: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    import errno
    from types import SimpleNamespace

    calls = []

    def native_lock(fd: int, operation: int, *args: Any) -> None:
        calls.append(operation)
        if len(calls) == 1:
            raise OSError(errno.EACCES, "contended")
        if backend == "windows":
            assert os.lseek(fd, 0, os.SEEK_CUR) == 0
        if operation == 8:
            raise OSError("unlock failed")

    monkeypatch.setattr(
        hook,
        "_fcntl",
        SimpleNamespace(flock=native_lock, LOCK_EX=2, LOCK_NB=4, LOCK_UN=8)
        if backend == "posix"
        else None,
    )
    monkeypatch.setattr(
        hook,
        "_msvcrt",
        SimpleNamespace(locking=native_lock, LK_NBLCK=6, LK_UNLCK=8)
        if backend == "windows"
        else None,
    )
    claude(95)
    assert "Claude Code 5-hour quota: 95% used" in hook.reminder("one", NOW)
    assert calls == [6, 6, 8]


@pytest.mark.parametrize("freshness", ["updated_at", "age_seconds", "both"])
def test_carried_weekly_omitted_from_overview_and_notice_marks_age(
    overview: None, freshness: str
) -> None:
    weekly: dict[str, Any] = {"used_percent": 98, "resets_in_seconds": 3600}
    if freshness in ("updated_at", "both"):
        weekly["updated_at"] = datetime.fromtimestamp(NOW - 7200, UTC).isoformat()
    if freshness in ("age_seconds", "both"):
        weekly["age_seconds"] = 7200
    hook.QUOTA_SNAPSHOT.write_text(
        json.dumps(
            {
                "generated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                "agents": {
                    "antigravity": {
                        "available": True,
                        "updated_at": datetime.fromtimestamp(NOW, UTC).isoformat(),
                        "age_seconds": 0,
                        "groups": [
                            {
                                "name": "GEMINI",
                                "five_hour": {"used_percent": 10, "resets_in_seconds": 18000},
                                "seven_day": weekly,
                            }
                        ],
                    }
                },
            }
        )
    )
    output = hook.reminder("one", NOW + 60)
    overview_block, notice = output.split("\n\n")
    assert "5-hour 10% used" in overview_block
    assert "weekly" not in overview_block
    assert "weekly quota: 98% used, resets in 59m" in notice
    assert "last updated 2h ago" in notice


@pytest.mark.parametrize("tool", ["Claude Code", "Codex", "Antigravity (GEMINI)"])
def test_drift_walk_uses_fixed_anchor_across_real_reset(paths: Path, tool: str) -> None:
    def observe(at: float, reset: float, used: float) -> str:
        window = {"used_percent": used, "resets_at": reset}
        agents: dict[str, Any] = {}
        if tool == "Claude Code":
            claude(used, reset=reset)
        elif tool == "Codex":
            agents["codex"] = {"available": True, "five_hour": window}
        else:
            window.pop("resets_at")
            window["resets_in_seconds"] = reset - at
            agents["antigravity"] = {
                "available": True,
                "groups": [{"name": "GEMINI", "five_hour": window}],
            }
        hook.QUOTA_SNAPSHOT.write_text(
            json.dumps(
                {
                    "generated_at": datetime.fromtimestamp(at, UTC).isoformat(),
                    "agents": agents,
                }
            )
        )
        return hook.reminder("one", at)

    assert "95% used" in observe(NOW, NOW + 18000, 95)
    key = json.dumps(["one", tool, "five_hour"])
    for i in range(1, 34):
        assert observe(NOW + i * 540, NOW + 18000 + i * 540, 95) == ""
        record = hook._read(hook.STATE_PATH)[key]
        assert record["resets_at"] == NOW + 18000 + i * 540
        assert record["anchor_resets_at"] == NOW + 18000
        assert record["level"] == 95
    assert "5-hour quota has reset (now 1% used)" in observe(NOW + 18000, NOW + 36000, 1)
    assert "5-hour quota: 95% used" in observe(NOW + 18100, NOW + 36000, 95)
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": NOW + 36000,
        "anchor_resets_at": NOW + 36000,
        "level": 95,
    }


def test_legacy_quota_record_anchor_is_saved_on_first_load(paths: Path) -> None:
    key = json.dumps(["one", "Claude Code", "five_hour"])
    hook.STATE_PATH.write_text(json.dumps({key: {"resets_at": RESET, "level": 95}}))
    claude(95)
    assert hook.reminder("one", NOW) == ""
    assert hook._read(hook.STATE_PATH)[key] == {
        "resets_at": RESET,
        "anchor_resets_at": RESET,
        "level": 95,
    }
    claude(95, reset=RESET + 540)
    assert hook.reminder("one", NOW + 1) == ""
    record = hook._read(hook.STATE_PATH)[key]
    assert record["anchor_resets_at"] == RESET
    assert record["resets_at"] == RESET + 540


def test_main_reads_utf8_stdin_under_cp1252_stream(
    paths: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    claude(82)
    raw = json.dumps(
        {"session_id": "one", "prompt": "額度測試 日本語 한국어"}, ensure_ascii=False
    ).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw), encoding="cp1252"))
    hook.main()
    assert "Claude Code 5-hour quota: 82% used" in capsys.readouterr().out

    invalid = b'{"session_id": "two", "prompt": "' + b"\xff" + b'"}'
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(invalid), encoding="cp1252"))
    hook.main()
    assert "Claude Code 5-hour quota: 82% used" in capsys.readouterr().out


def test_main_reconfigures_cp1252_stdout_to_utf8(
    paths: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"] = {
        "antigravity": {
            "available": True,
            "groups": [
                {
                    "name": "中文模型組",
                    "seven_day": {"used_percent": 96, "resets_in_seconds": 3600},
                }
            ],
        }
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    buf = io.BytesIO()
    stdout = io.TextIOWrapper(buf, encoding="cp1252")
    monkeypatch.setattr(sys, "stdin", io.StringIO('{"session_id": "one"}'))
    monkeypatch.setattr(sys, "stdout", stdout)
    hook.main()
    stdout.flush()
    printed = buf.getvalue().decode("utf-8")
    assert 'Antigravity CLI (agy) model group "中文模型組": weekly quota: 96% used' in printed
    assert json.dumps(["one", "Antigravity (中文模型組)", "seven_day"]) in hook._read(
        hook.STATE_PATH
    )


@pytest.mark.parametrize("target", ["dump", "replace"])
def test_save_cleans_up_temp_file_on_failure(
    paths: Path, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    def fail(*_args: Any, **_kwargs: Any) -> None:
        raise OSError("disk full")

    if target == "dump":
        monkeypatch.setattr(json, "dump", fail)
    else:
        monkeypatch.setattr(os, "replace", fail)

    with pytest.raises(OSError, match="disk full"):
        hook._save({"session": 1})
    assert not list(paths.glob("*.tmp"))
    assert not hook.STATE_PATH.exists()


def test_open_agy_groups_omitted_when_turn_has_no_agy_message(paths: Path) -> None:
    agy_weekly()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["antigravity"]["groups"].extend(
        [
            {
                "name": "GEMINI MODELS",
                "seven_day": {"used_percent": 7.6, "resets_in_seconds": 500000},
            },
            {
                "name": "THIRD MODELS",
                "five_hour": {"used_percent": 82, "resets_in_seconds": 9000},
            },
        ]
    )
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    first = hook.reminder("one", NOW)
    assert 'Other agy model groups still have quota: "GEMINI MODELS" 7.6% used.' in first

    data["agents"]["codex"] = {
        "available": True,
        "five_hour": {"used_percent": 91, "resets_at": RESET},
    }
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    second = hook.reminder("one", NOW + 1)
    assert "Codex 5-hour quota: 91% used" in second
    assert "Antigravity" not in second
    assert "Other agy model groups" not in second

    data["agents"]["antigravity"]["groups"][2]["five_hour"]["used_percent"] = 91
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))
    third = hook.reminder("one", NOW + 2)
    assert 'Antigravity CLI (agy) model group "THIRD MODELS": 5-hour quota: 91% used' in third
    assert 'Other agy model groups still have quota: "GEMINI MODELS" 7.6% used.' in third
    assert "CLAUDE AND GPT MODELS" not in third


def test_same_account_quota_notice_shared_when_other_session_redrew_last(
    accounts: Path, status_writer: Any
) -> None:
    account_config(accounts, "X")
    status_writer(
        {
            "session_id": "A",
            "rate_limits": {
                "five_hour": {"used_percentage": 20, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 60, UTC),
    )
    assert hook.reminder("A", NOW - 30) == ""
    assert hook.reminder("B", NOW - 20) == ""
    status_writer(
        {
            "session_id": "B",
            "rate_limits": {
                "five_hour": {"used_percentage": 96, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 5, UTC),
    )
    assert hook._read(hook.CLAUDE_STATUS)["_rate_limits_session_id"] == "B"
    out = hook.reminder("A", NOW)
    assert "Claude Code 5-hour quota: 96% used" in out


def test_same_account_new_session_overview_not_delayed_by_other_session_redraw(
    accounts: Path, overview: None, status_writer: Any
) -> None:
    account_config(accounts, "X")
    overview_snapshot()
    assert "Codex:" in hook.reminder("B", NOW - 20)
    status_writer(
        {
            "session_id": "B",
            "rate_limits": {
                "five_hour": {"used_percentage": 20, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 5, UTC),
    )
    out = hook.reminder("C", NOW)
    assert out.startswith("[usage quota overview]")
    assert "Claude Code: 5-hour 20% used" in out
    assert "Codex: 5-hour 5% used" in out


@pytest.mark.parametrize("a_used", [50, 96])
def test_account_switch_in_other_session_does_not_record_old_limits(
    accounts: Path, status_writer: Any, a_used: float
) -> None:
    account_config(accounts, "X")
    assert hook.reminder("A", NOW - 3600) == ""
    assert hook.reminder("B", NOW - 3600) == ""

    account_config(accounts, "Y")
    assert ACCOUNT_LINE in hook.reminder("A", NOW - 400)
    status_writer(
        {
            "session_id": "A",
            "rate_limits": {
                "five_hour": {"used_percentage": a_used, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 300, UTC),
    )

    out_b1 = hook.reminder("B", NOW - 200)
    assert ACCOUNT_LINE in out_b1
    assert "old_limits" not in hook._read(hook.STATE_PATH)["accounts"]["B"]
    if a_used == 96:
        assert "Claude Code 5-hour quota: 96% used" in out_b1

    status_writer(
        {
            "session_id": "B",
            "rate_limits": {
                "five_hour": {"used_percentage": 96, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 100, UTC),
    )
    out_b2 = hook.reminder("B", NOW)
    assert "old_limits" not in hook._read(hook.STATE_PATH)["accounts"]["B"]
    if a_used == 50:
        assert "Claude Code 5-hour quota: 96% used" in out_b2
    else:
        assert out_b2 == ""


def test_different_account_or_missing_current_account_does_not_share_status(
    accounts: Path, overview: None, status_writer: Any
) -> None:
    account_config(accounts, "X")
    overview_snapshot()
    assert "[usage quota overview]" in hook.reminder("A", NOW - 100)
    assert "[usage quota overview]" in hook.reminder("D", NOW - 90)
    status_writer(
        {
            "session_id": "A",
            "rate_limits": {
                "five_hour": {"used_percentage": 96, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 50, UTC),
    )

    account_config(accounts, "Y")
    assert hook.reminder("B", NOW) == ""
    assert hook.reminder("B", NOW + 1) == ""
    state = hook._read(hook.STATE_PATH)
    assert state["accounts"]["A"]["uuid"] == "X"
    assert state["accounts"]["B"]["uuid"] == "Y"
    assert "B" not in state.get("overview", {})

    # Even when D's stored uuid matches A's, missing current oauthAccount disables sharing.
    accounts.unlink()
    assert hook.reminder("D", NOW + 2) == ""
    account_config(accounts, "X")
    assert "Claude Code 5-hour quota: 96% used" in hook.reminder("D", NOW + 3)


def test_unrecorded_owner_falls_back_to_owner_only(
    accounts: Path, overview: None, status_writer: Any
) -> None:
    account_config(accounts, "X")
    overview_snapshot()
    status_writer(
        {
            "session_id": "unseen",
            "rate_limits": {
                "five_hour": {"used_percentage": 96, "resets_at": RESET},
                "seven_day": {"used_percentage": 10, "resets_at": RESET + 100000},
            },
        },
        datetime.fromtimestamp(NOW - 10, UTC),
    )
    assert hook.reminder("B", NOW) == ""
    out = hook.reminder("unseen", NOW + 1)
    assert "[usage quota overview]" in out
    assert "Claude Code 5-hour quota: 96% used" in out


def test_missing_owner_field_keeps_legacy_behavior(accounts: Path, overview: None) -> None:
    account_config(accounts, "X")
    overview_snapshot()
    claude(96, 10)
    out = hook.reminder("B", NOW)
    assert "[usage quota overview]" in out
    assert "Claude Code: 5-hour 96% used" in out
    assert "Claude Code 5-hour quota: 96% used" in out


def model_registry(items: dict[str, Any], *, schema_version: Any = 1) -> None:
    hook.MODEL_REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    hook.MODEL_REGISTRY.write_text(
        json.dumps(
            {
                "schema_version": schema_version,
                "codex_identity": "acct-1",
                "items": items,
            }
        ),
        encoding="utf-8",
    )


def _ts(offset: float = 0) -> str:
    return datetime.fromtimestamp(NOW + offset, UTC).isoformat()


def test_missing_model_registry_is_silent(paths: Path) -> None:
    assert not hook.MODEL_REGISTRY.exists()
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()


@pytest.mark.parametrize(
    "raw",
    [
        "broken",
        "[]",
        "{}",
        json.dumps({"schema_version": 2, "items": {"a": {}}}),
        json.dumps({"schema_version": "1", "items": {"a": {}}}),
        json.dumps({"schema_version": True, "items": {"a": {}}}),
        json.dumps({"schema_version": None, "items": {"a": {}}}),
        json.dumps({"schema_version": 1, "items": []}),
    ],
)
def test_bad_model_registry_is_silent_without_exception(paths: Path, raw: str) -> None:
    hook.MODEL_REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    hook.MODEL_REGISTRY.write_text(raw, encoding="utf-8")
    assert hook.reminder("one", NOW) == ""
    assert not hook.STATE_PATH.exists()


def test_baseline_and_old_models_are_ignored_with_inclusive_boundary(paths: Path) -> None:
    model_registry(
        {
            "codex_catalog:base": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-base",
                "first_seen": _ts(0),
                "baseline": True,
                "priced": True,
            },
            "codex_catalog:too-old": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-old",
                "first_seen": _ts(-7 * 86400 - 1),
                "baseline": False,
                "priced": True,
            },
            "codex_catalog:boundary": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-boundary",
                "first_seen": _ts(-7 * 86400),
                "baseline": False,
                "priced": True,
            },
            "codex_catalog:missing-baseline": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-missing-baseline",
                "first_seen": _ts(0),
                "priced": True,
            },
        }
    )
    output = hook.reminder("one", NOW)
    assert output == (
        '[usage models] New in the last 7 days: Codex model "gpt-boundary". '
        "Background only: bring it up when it affects the current task, "
        "such as choosing a model or agent, or when the user asks."
    )


def test_model_sources_and_pricing_note_formats(paths: Path) -> None:
    model_registry(
        {
            "codex_catalog:gpt-6.2-pro": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-6.2-pro",
                "first_seen": _ts(0),
                "baseline": False,
                "priced": False,
            },
            "agy_group:gemini 4 argon": {
                "source": "agy_group",
                "agent": "antigravity",
                "name": "GEMINI 4 ARGON",
                "models": ["Gemini 4 Argon"],
                "first_seen": _ts(-10),
                "baseline": False,
                "priced": None,
            },
            "agy_group:empty": {
                "source": "agy_group",
                "agent": "antigravity",
                "name": "EMPTY GROUP",
                "models": [],
                "first_seen": _ts(-20),
                "baseline": False,
                "priced": None,
            },
            "usage_log:claude-fable-5-2": {
                "source": "usage_log",
                "agent": "unknown",
                "name": "claude-fable-5-2",
                "first_seen": _ts(-30),
                "baseline": False,
                "priced": True,
            },
            "usage_log:unpriced-log": {
                "source": "usage_log",
                "agent": "claude",
                "name": "mystery-model",
                "first_seen": _ts(-40),
                "baseline": False,
                "priced": False,
            },
        }
    )
    assert hook.reminder("one", NOW) == (
        "[usage models] New in the last 7 days: "
        'Codex model "gpt-6.2-pro" (usage\'s price table does not know it yet); '
        'Antigravity quota group "GEMINI 4 ARGON" (models: Gemini 4 Argon); '
        'Antigravity quota group "EMPTY GROUP"; '
        'model "claude-fable-5-2" first seen in local usage logs; '
        'model "mystery-model" first seen in local usage logs '
        "(usage's price table does not know it yet). "
        "Background only: bring it up when it affects the current task, "
        "such as choosing a model or agent, or when the user asks."
    )


def test_models_reminder_names_antigravity_log_models(paths: Path) -> None:
    model_registry(
        {
            "agy_log:gemini-5-neon": {
                "source": "agy_log",
                "agent": "antigravity",
                "name": "gemini-5-neon",
                "first_seen": _ts(-10),
                "baseline": False,
                "priced": False,
            }
        }
    )
    assert (
        'Antigravity model "gemini-5-neon" first seen in local Antigravity conversations '
        "(usage's price table does not know it yet)"
    ) in hook.reminder("one", NOW)


def test_models_announced_once_per_session_and_incremental_updates(paths: Path) -> None:
    items: dict[str, Any] = {
        "codex_catalog:gpt-6.2-pro": {
            "source": "codex_catalog",
            "agent": "codex",
            "name": "gpt-6.2-pro",
            "first_seen": _ts(-10),
            "baseline": False,
            "priced": True,
        }
    }
    model_registry(items)
    first = hook.reminder("one", NOW)
    assert 'Codex model "gpt-6.2-pro"' in first
    assert hook.reminder("one", NOW + 1) == ""

    items["usage_log:claude-fable-5-2"] = {
        "source": "usage_log",
        "agent": "claude",
        "name": "claude-fable-5-2",
        "first_seen": _ts(2),
        "baseline": False,
        "priced": False,
    }
    model_registry(items)
    second = hook.reminder("one", NOW + 3)
    assert "gpt-6.2-pro" not in second
    assert 'model "claude-fable-5-2" first seen in local usage logs' in second
    assert hook.reminder("one", NOW + 4) == ""

    other = hook.reminder("two", NOW + 5)
    assert 'Codex model "gpt-6.2-pro"' in other
    assert 'model "claude-fable-5-2" first seen in local usage logs' in other
    assert hook.reminder("two", NOW + 6) == ""


def test_models_capped_at_five_newest_first_with_and_more(paths: Path) -> None:
    items = {
        f"codex_catalog:m{i}": {
            "source": "codex_catalog",
            "agent": "codex",
            "name": f"m{i}",
            "first_seen": _ts(i * 10),
            "baseline": False,
            "priced": True,
        }
        for i in range(7)
    }
    model_registry(items)
    output = hook.reminder("one", NOW + 100)
    assert output == (
        "[usage models] New in the last 7 days: "
        'Codex model "m6"; Codex model "m5"; Codex model "m4"; '
        'Codex model "m3"; Codex model "m2"; and 2 more. '
        "Background only: bring it up when it affects the current task, "
        "such as choosing a model or agent, or when the user asks."
    )
    assert hook.reminder("one", NOW + 101) == ""


def test_model_names_sanitized_and_truncated(paths: Path) -> None:
    long_name = 'x"a\nb\rc\x00' + ("z" * 80)
    long_member = 'm"1\n' + ("y" * 70)
    model_registry(
        {
            "codex_catalog:dirty": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": long_name,
                "first_seen": _ts(10),
                "baseline": False,
                "priced": True,
            },
            "agy_group:dirty": {
                "source": "agy_group",
                "agent": "antigravity",
                "name": 'group"\nname',
                "models": [long_member, '""\n'],
                "first_seen": _ts(0),
                "baseline": False,
                "priced": None,
            },
            "usage_log:empty-after-clean": {
                "source": "usage_log",
                "agent": "unknown",
                "name": '"\n\t\r"',
                "first_seen": _ts(5),
                "baseline": False,
                "priced": True,
            },
        }
    )
    output = hook.reminder("one", NOW)
    assert "\n" not in output
    expected_name = ("xabc" + ("z" * 80))[:60]
    expected_member = ("m1" + ("y" * 70))[:60]
    assert f'Codex model "{expected_name}"' in output
    assert f'Antigravity quota group "groupname" (models: {expected_member})' in output
    assert '""' not in output


def test_model_records_pruned_after_seven_days_preserving_other_state(
    accounts: Path, overview: None
) -> None:
    expired = NOW - 7 * 86400 - 1
    boundary = NOW - 7 * 86400
    quota_key = json.dumps(["other", "Claude Code", "five_hour"])
    quota_record = {"resets_at": RESET, "anchor_resets_at": RESET, "level": 80}
    hook.STATE_PATH.write_text(
        json.dumps(
            {
                quota_key: quota_record,
                "overview": {"one": NOW},
                "models": {
                    "expired": {"keys": ["codex_catalog:old"], "at": expired},
                    "boundary": {"keys": ["codex_catalog:keep"], "at": boundary},
                    "bad": {"keys": "not-a-list", "at": NOW},
                },
            }
        ),
        encoding="utf-8",
    )
    assert hook.reminder("one", NOW) == ""
    state = json.loads(hook.STATE_PATH.read_text(encoding="utf-8"))
    assert state["models"] == {"boundary": {"keys": ["codex_catalog:keep"], "at": boundary}}
    assert state[quota_key] == quota_record
    assert state["overview"] == {"one": NOW}
    assert not list(accounts.parent.glob("*.tmp"))


def test_models_block_alone_and_ordered_after_existing_three_blocks(overview: None) -> None:
    model_registry(
        {
            "codex_catalog:gpt-6.2-pro": {
                "source": "codex_catalog",
                "agent": "codex",
                "name": "gpt-6.2-pro",
                "first_seen": _ts(0),
                "baseline": False,
                "priced": False,
            }
        }
    )
    only_models = hook.reminder("only", NOW)
    assert only_models == (
        '[usage models] New in the last 7 days: Codex model "gpt-6.2-pro" '
        "(usage's price table does not know it yet). "
        "Background only: bring it up when it affects the current task, "
        "such as choosing a model or agent, or when the user asks."
    )

    claude(82)
    service_snapshot()
    combined = hook.reminder("all-four", NOW)
    blocks = combined.split("\n\n")
    assert len(blocks) == 4
    assert blocks[0].startswith("[usage quota overview] ")
    assert blocks[1].startswith("[usage quota] ")
    assert blocks[2].startswith("[usage service status] ")
    assert blocks[3] == only_models


@pytest.mark.parametrize("tool", ["Codex", "Antigravity (GEMINI)"])
def test_earlier_reset_estimate_is_same_window(paths: Path, tool: str) -> None:
    def observation(at: float, reset: float) -> None:
        window: dict[str, Any] = {"used_percent": 85, "resets_at": reset}
        agents: dict[str, Any] = {}
        if tool == "Codex":
            agents["codex"] = {"available": True, "five_hour": window}
        else:
            window.pop("resets_at")
            window["resets_in_seconds"] = reset - at
            agents["antigravity"] = {
                "available": True,
                "groups": [{"name": "GEMINI", "five_hour": window}],
            }
        hook.QUOTA_SNAPSHOT.write_text(
            json.dumps(
                {"generated_at": datetime.fromtimestamp(at, UTC).isoformat(), "agents": agents}
            )
        )

    observation(NOW, NOW + 3600)
    assert "5-hour quota: 85% used" in hook.reminder("one", NOW)
    observation(NOW + 60, NOW + 2400)
    assert hook.reminder("one", NOW + 60) == ""


def test_account_switch_is_noticed_in_a_conversation_older_than_a_week(accounts: Path) -> None:
    account_config(accounts, "A")
    for day in range(8):
        assert hook.reminder("one", NOW + day * 86400) == ""
    account_config(accounts, "B")

    assert "account changed" in hook.reminder("one", NOW + 7.5 * 86400)


def test_overview_is_shown_once_in_a_conversation_older_than_a_week(
    paths: Path, overview: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "_claude_pending", lambda *_args: False)
    windows = [("Codex", "five_hour", 20.0, NOW + 30 * 86400, "")]
    state: dict[str, Any] = {}
    shown = [
        bool(hook._overview_reminder("one", NOW + day * 86400, state, windows)[0])
        for day in range(10)
    ]

    assert shown == [True] + [False] * 9


def test_recovery_is_announced_after_an_incident_longer_than_a_week(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entry = {
        "service_name": "Codex",
        "status": "major_outage",
        "description": "Major outage",
        "is_abnormal": True,
    }
    monkeypatch.setattr(hook, "_services", lambda _now: [entry])
    state: dict[str, Any] = {}
    counts = [len(hook._service_reminders("one", NOW + d * 86400, state)[0]) for d in range(9)]
    entry.update(status="operational", is_abnormal=False)

    messages, _ = hook._service_reminders("one", NOW + 9 * 86400, state)

    assert counts == [1] + [0] * 8
    assert "back to operational" in messages[0]


def test_unused_agy_group_without_a_reset_time_is_named_as_open(paths: Path) -> None:
    agy_weekly()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    unused = {"used_percent": 0, "resets_in_seconds": None}
    groups = data["agents"]["antigravity"]["groups"]
    groups.append({"name": "GEMINI MODELS", "five_hour": unused, "seven_day": unused})
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))

    assert '"GEMINI MODELS" 0% used' in hook.reminder("one", NOW)


def test_spent_agy_window_without_a_reset_time_is_not_open(paths: Path) -> None:
    agy_weekly()
    data = json.loads(hook.QUOTA_SNAPSHOT.read_text())
    data["agents"]["antigravity"]["groups"].append(
        {
            "name": "GEMINI MODELS",
            "five_hour": {"used_percent": 1, "resets_in_seconds": 3600},
            "seven_day": {"used_percent": 100, "resets_in_seconds": None},
        }
    )
    hook.QUOTA_SNAPSHOT.write_text(json.dumps(data))

    assert "Other agy model groups" not in hook.reminder("one", NOW)
