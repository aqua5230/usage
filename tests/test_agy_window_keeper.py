# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import pytest

import quota.agy_window_keeper as agy_window_keeper
from loaders.agy_quota_probe import AgyQuotaGroup, AgyQuotaResult, AgyQuotaWindow
from menubar import agy as menubar_agy
from menubar.state import AgyStaleState, QuotaRowState
from quota import keeper_outcome
from usage_common import no_browser


class _SyncThread:
    instances: list[_SyncThread] = []

    def __init__(
        self,
        target: Any = None,
        args: tuple[Any, ...] = (),
        daemon: bool = False,
    ) -> None:
        self.target = target
        self.args = args
        self.daemon = daemon
        self.started = False
        self.instances.append(self)

    def start(self) -> None:
        self.started = True
        if self.target is not None:
            self.target(*self.args)


@pytest.fixture
def isolated_state(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    state_path = tmp_path / "agy_window_keeper.json"
    monkeypatch.setattr(agy_window_keeper, "AGY_WINDOW_KEEPER_STATE_PATH", state_path)
    monkeypatch.setattr(agy_window_keeper, "_ping_in_flight", False)
    _SyncThread.instances.clear()
    monkeypatch.setattr(threading, "Thread", _SyncThread)
    return state_path


def _gate(**overrides: object) -> bool:
    values: dict[str, object] = {
        "now": 20_000.0,
        "enabled": True,
        "last_ping_at": None,
        "remaining_percent": 100.0,
        "reset_at": None,
        "mock": False,
    }
    values.update(overrides)
    return agy_window_keeper.should_ping(
        now=cast(float, values["now"]),
        enabled=cast(bool, values["enabled"]),
        last_ping_at=cast(float | None, values["last_ping_at"]),
        remaining_percent=cast(float | None, values["remaining_percent"]),
        reset_at=cast(float | None, values["reset_at"]),
        mock=cast(bool, values["mock"]),
    )


def test_should_ping_disabled() -> None:
    assert _gate(enabled=False) is False


def test_should_ping_allows_expired_window() -> None:
    assert _gate(remaining_percent=50, reset_at=19_999.0) is True


def test_should_ping_rejects_fallback_projection() -> None:
    projection = menubar_agy.fallback_projection("en")
    assert projection.gemini_five_hour is None
    assert _gate(remaining_percent=None) is False


def test_should_ping_rejects_mock_mode() -> None:
    assert _gate(mock=True) is False


def test_should_ping_rejects_missing_window() -> None:
    assert _gate(remaining_percent=None) is False


def test_should_ping_rejects_running_window() -> None:
    assert _gate(remaining_percent=99.9) is False


def test_should_ping_allows_full_window_with_sliding_countdown() -> None:
    assert _gate() is True


def test_should_ping_rejects_cooldown() -> None:
    assert _gate(last_ping_at=19_999.0) is False


def test_should_ping_allows_no_prior_ping() -> None:
    assert _gate() is True


def test_should_ping_allows_after_cooldown() -> None:
    assert _gate(last_ping_at=20_000.0 - agy_window_keeper.PING_COOLDOWN_SECONDS) is True


def test_should_ping_waits_past_the_window_the_last_ping_opened() -> None:
    assert _gate(last_ping_at=20_000.0 - 5 * 3600) is False


@pytest.mark.parametrize("path", ["/opt/homebrew/bin/agy", "/usr/local/bin/agy"])
def test_keeper_looks_where_the_quota_card_finds_agy(path: str) -> None:
    assert path in agy_window_keeper._AGY_BIN_FALLBACKS


def test_load_last_ping_missing_file(isolated_state: Path) -> None:
    assert agy_window_keeper._load_last_ping() is None


def test_save_and_load_last_ping_roundtrip(isolated_state: Path) -> None:
    keeper_outcome.update_state(isolated_state, {"last_ping_at": 12345.5})
    assert agy_window_keeper._load_last_ping() == 12345.5
    assert json.loads(isolated_state.read_text(encoding="utf-8")) == {"last_ping_at": 12345.5}


def test_load_last_ping_tolerates_corrupt_json(isolated_state: Path) -> None:
    isolated_state.write_text("not json", encoding="utf-8")
    assert agy_window_keeper._load_last_ping() is None


def test_load_last_ping_non_utf8(isolated_state: Path) -> None:
    isolated_state.write_bytes(b"\xff\xfe\x00bad")
    assert agy_window_keeper._load_last_ping() is None


@pytest.mark.parametrize("value", [True, "soon", None, []])
def test_load_last_ping_rejects_invalid_values(isolated_state: Path, value: object) -> None:
    isolated_state.write_text(json.dumps({"last_ping_at": value}), encoding="utf-8")
    assert agy_window_keeper._load_last_ping() is None


def _refresh_result(
    *,
    remaining: float = 100.0,
    resets_in_minutes: int | None = None,
    stale: AgyStaleState | None = None,
) -> menubar_agy.AgyRefreshResult:
    row = QuotaRowState(
        title="Session",
        percent=100.0 - remaining,
        percent_text="",
        reset_text="",
        color=(1.0, 1.0, 1.0),
    )
    projection = menubar_agy.AgyQuotaProjection(
        group_name="GEMINI MODELS",
        session=row,
        weekly=row,
        stale=stale,
        five_hour=AgyQuotaWindow(remaining, None, resets_in_minutes),
        gemini_five_hour=AgyQuotaWindow(remaining, None, resets_in_minutes),
    )
    return menubar_agy.AgyRefreshResult(projection=projection, hide_agy=False)


def _arm_ping(monkeypatch: pytest.MonkeyPatch, *, enabled: bool = True) -> list[str]:
    calls: list[str] = []
    monkeypatch.setattr(agy_window_keeper, "_agy_window_keeper_enabled", lambda: enabled)
    monkeypatch.setattr(agy_window_keeper, "_resolve_agy_bin", lambda: "/fake/agy")
    monkeypatch.setattr(agy_window_keeper, "_run_agy_ping", calls.append)
    monkeypatch.setattr(agy_window_keeper, "google_auth_reachable", lambda: True)
    return calls


def test_maybe_ping_waits_while_offline_and_leaves_state_untouched(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_ping(monkeypatch)
    monkeypatch.setattr(agy_window_keeper, "google_auth_reachable", lambda: False)

    agy_window_keeper.maybe_ping(_refresh_result(), mock=False)

    assert calls == []
    assert agy_window_keeper._load_last_ping() is None
    assert _SyncThread.instances == []


def test_maybe_ping_fires_and_stamps_dispatch(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_ping(monkeypatch)

    agy_window_keeper.maybe_ping(_refresh_result(stale={"ageText": "3 days old"}), mock=False)

    assert calls == ["/fake/agy"]
    assert agy_window_keeper._load_last_ping() is not None
    assert len(_SyncThread.instances) == 1
    assert _SyncThread.instances[0].daemon is True


@pytest.mark.parametrize("preference", ["claude_gpt", "argon"])
@pytest.mark.parametrize("gemini_remaining", [None, 45.0, 100.0])
def test_maybe_ping_uses_gemini_window_regardless_of_display(
    monkeypatch: pytest.MonkeyPatch,
    isolated_state: Path,
    preference: str,
    gemini_remaining: float | None,
) -> None:
    calls = _arm_ping(monkeypatch)
    displayed = AgyQuotaWindow(100.0 if gemini_remaining != 100.0 else 45.0, None, 120)
    groups = [
        AgyQuotaGroup("CLAUDE AND GPT MODELS", [], None, displayed),
        AgyQuotaGroup("GEMINI 4 ARGON", [], displayed, None),
    ]
    if gemini_remaining is not None:
        groups.insert(
            0,
            AgyQuotaGroup("GEMINI MODELS", [], None, AgyQuotaWindow(gemini_remaining, None, 120)),
        )
    quota = AgyQuotaResult(groups, datetime.now(UTC).isoformat())
    projection = menubar_agy.project_quota(quota, "en", group_preference=preference)
    assert projection is not None
    assert projection.group_name == groups[-1 if preference == "argon" else -2].name
    assert projection.five_hour == (None if preference == "argon" else displayed)

    agy_window_keeper.maybe_ping(
        menubar_agy.AgyRefreshResult(projection=projection, hide_agy=False), mock=False
    )

    assert calls == (["/fake/agy"] if gemini_remaining == 100.0 else [])


def test_maybe_ping_disabled_has_no_side_effects(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_ping(monkeypatch, enabled=False)

    agy_window_keeper.maybe_ping(_refresh_result(), mock=False)

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


def test_maybe_ping_mock_has_no_side_effects(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    monkeypatch.setattr(
        agy_window_keeper,
        "_agy_window_keeper_enabled",
        lambda: pytest.fail("preferences must not be read in mock mode"),
    )

    agy_window_keeper.maybe_ping(_refresh_result(), mock=True)

    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


def test_maybe_ping_fallback_has_no_side_effects(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_ping(monkeypatch)
    result = menubar_agy.AgyRefreshResult(projection=None, hide_agy=True)

    agy_window_keeper.maybe_ping(result, mock=False)

    assert calls == []
    assert isolated_state.exists() is False


def test_maybe_ping_inflight_guard_prevents_double_spawn(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    calls = _arm_ping(monkeypatch)
    monkeypatch.setattr(agy_window_keeper, "_ping_in_flight", True)

    agy_window_keeper.maybe_ping(_refresh_result(), mock=False)

    assert calls == []
    assert isolated_state.exists() is False
    assert _SyncThread.instances == []


def test_worker_releases_guard_when_agy_is_missing(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    _arm_ping(monkeypatch)
    monkeypatch.setattr(agy_window_keeper, "_resolve_agy_bin", lambda: None)

    agy_window_keeper.maybe_ping(_refresh_result(), mock=False)

    assert agy_window_keeper._ping_in_flight is False


def test_resolve_agy_bin_uses_local_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(os.path, "expanduser", lambda _: "/fake/agy")
    monkeypatch.setattr(os.path, "isfile", lambda _: True)
    monkeypatch.setattr(os, "access", lambda *_: True)

    assert agy_window_keeper._resolve_agy_bin() == "/fake/agy"


def test_resolve_agy_bin_uses_windows_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(os.path, "expanduser", lambda path: f"/fake/{Path(path).name}")
    monkeypatch.setattr(os.path, "isfile", lambda path: path == "/fake/agy.exe")
    monkeypatch.setattr(os, "access", lambda *_: True)

    assert agy_window_keeper._resolve_agy_bin() == "/fake/agy.exe"


def test_run_agy_ping_uses_verified_noninteractive_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured["command"] = command
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, "ok", "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    agy_window_keeper._run_agy_ping("/fake/agy")

    assert captured["command"] == [
        "/fake/agy",
        "-p",
        "ok",
        "--model",
        "gemini-4-hydrogen-low",
        "--log-file",
        os.devnull,
    ]
    assert captured["stdin"] is subprocess.DEVNULL
    assert captured["capture_output"] is True
    assert captured["encoding"] == "utf-8"
    assert captured["timeout"] == agy_window_keeper.PING_TIMEOUT_SECONDS


_original_nvm_lookup = agy_window_keeper._resolve_agy_bin


@pytest.mark.skipif(sys.platform == "win32", reason="Unix version managers")
def test_agy_window_keeper_finds_nvm_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setattr("shutil.which", lambda _: None)
    binary = tmp_path / ".nvm/versions/node/v22.3.0/bin/agy"
    binary.parent.mkdir(parents=True)
    binary.touch()
    binary.chmod(0o755)
    original_isfile = os.path.isfile
    monkeypatch.setattr(
        os.path, "isfile", lambda path: str(path) == str(binary) and original_isfile(path)
    )
    assert _original_nvm_lookup() == str(binary)


@pytest.mark.skipif(sys.platform == "win32", reason="Unix PATH")
def test_ping_passes_cli_bin_in_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("KEEP", "value")
    binary = tmp_path / ".nvm/versions/node/v22.3.0/bin/agy"
    binary.parent.mkdir(parents=True)
    binary.touch()
    binary.chmod(0o755)
    captured: dict[str, object] = {}

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.update(kwargs)
        return subprocess.CompletedProcess(command, 0, "ok", "")

    monkeypatch.setattr("quota.agy_window_keeper.subprocess.run", fake_run)
    agy_window_keeper._run_agy_ping(str(binary))
    env = captured["env"]
    assert isinstance(env, dict)
    shim_dir = str(no_browser.NO_BROWSER_DIR)
    assert env["PATH"] == os.pathsep.join([shim_dir, str(binary.parent), "/usr/bin:/bin"])
    assert env["KEEP"] == "value"


def test_maybe_ping_waits_while_the_weekly_quota_is_spent(
    monkeypatch: pytest.MonkeyPatch, isolated_state: Path
) -> None:
    _arm_ping(monkeypatch)
    result = _refresh_result()
    assert result.projection is not None
    spent = replace(result.projection, gemini_weekly=AgyQuotaWindow(0.0, None, 600))

    agy_window_keeper.maybe_ping(replace(result, projection=spent), mock=False)

    assert agy_window_keeper._load_last_ping() is None
