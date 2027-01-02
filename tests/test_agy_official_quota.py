# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from loaders import agy_quota_probe as probe
from menubar import agy, manual_refresh, state
from usage_hooks import usage_statusline_agy as hook

_REAL_PROBE = probe._probe_via_cli
_REAL_LOGIN_STATUS = probe._cli_login_status
_ACCOUNT = probe.account_hash("test@example.com")


def _snapshot(
    at: datetime, quota: dict[str, dict[str, object]], account: str | None = _ACCOUNT
) -> None:
    probe.STATUSLINE_PATH.parent.mkdir(exist_ok=True)
    probe.STATUSLINE_PATH.write_text(
        json.dumps({"fetched_at": at.isoformat(), "account": account, "quota": quota}),
        encoding="utf-8",
    )


def _bucket(remaining: float, reset: datetime) -> dict[str, object]:
    return {"remaining_fraction": remaining, "reset_time": reset.isoformat()}


def _seed(now: datetime, age: int = 10, *, resets: datetime | None = None) -> probe.AgyQuotaResult:
    resets = resets or now + timedelta(hours=3)
    groups: list[dict[str, object]] = [
        {
            "name": name,
            "buckets": [
                {"id": "5h", **_bucket(0.6, resets)},
                {"id": "weekly", **_bucket(0.5, resets + timedelta(days=1))},
            ],
        }
        for name in ("Gemini Models", "Claude and GPT Models")
    ]
    result = probe._build_result(groups)
    assert result is not None
    result = replace(
        result, fetched_at=(now - timedelta(minutes=age)).isoformat(), account=_ACCOUNT
    )
    probe._write_cache(result)
    return result


@pytest.mark.parametrize(
    ("minutes", "fraction", "accepted"),
    [(-200, 0.3, False), (-1, 0.3, False), (8, 0.9, False), (8, 0.3, True), (11, 0.9, True)],
)
def test_snapshot_checks_each_reset_and_remaining_independently(
    minutes: int, fraction: float, accepted: bool
) -> None:
    now = datetime.now(UTC)
    reset = now + timedelta(hours=3)
    cached = _seed(now, resets=reset)
    _snapshot(
        now,
        {
            "gemini-5h": _bucket(fraction, reset + timedelta(minutes=minutes)),
            "gemini-weekly": _bucket(0.2, reset + timedelta(days=1)),
        },
    )
    merged = probe.load_quota()
    assert merged is not None
    gemini, claude = merged.groups
    assert gemini.five_hour is not None and gemini.weekly is not None
    assert gemini.five_hour.remaining_percent == (fraction * 100 if accepted else 60)
    assert gemini.weekly.remaining_percent == 20
    assert claude == cached.groups[1]
    assert probe._read_cache() == merged


def test_old_snapshot_cannot_replace_cache_even_if_another_account() -> None:
    now = datetime.now(UTC)
    cached = _seed(now, age=1)
    _snapshot(
        now - timedelta(minutes=2),
        {
            "gemini-5h": _bucket(0.3, now + timedelta(hours=4)),
        },
        probe.account_hash("different@example.com"),
    )
    assert probe.load_quota() == cached


def test_new_account_uses_only_its_buckets() -> None:
    now = datetime.now(UTC)
    _seed(now)
    new_account = probe.account_hash("different@example.com")
    _snapshot(now, {"gemini-5h": _bucket(0.9, now + timedelta(hours=1))}, new_account)
    merged = probe.load_quota()
    assert merged is not None and merged.account == new_account
    assert [group.name for group in merged.groups] == ["GEMINI MODELS"]
    gemini = merged.groups[0]
    assert gemini.five_hour is not None and gemini.five_hour.remaining_percent == 90
    assert gemini.weekly is not None and gemini.weekly.remaining_percent == 100


def test_new_account_without_usable_buckets_removes_old_reading() -> None:
    now = datetime.now(UTC)
    _seed(now)
    account = probe.account_hash("different@example.com")
    _snapshot(now, {"gemini-weekly": {"disabled": True}}, account)
    result = probe.load_quota()
    assert result is not None and result.account == account and result.groups == []
    assert probe._read_cache() == result
    assert not probe._is_fresh(result, 5)


def test_statusline_only_card_uses_same_groups_and_models_as_cli(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = datetime.now(UTC)
    reset = now + timedelta(hours=3)
    expected = _seed(now, resets=reset)
    probe.CACHE_PATH.unlink()
    _snapshot(
        now,
        {
            "gemini-5h": {"remaining_fraction": 0.6, "reset_in_seconds": 3 * 3600},
            "gemini-weekly": _bucket(0.5, reset + timedelta(days=1)),
            "3p-5h": {"remaining_fraction": 0.01, "disabled": True},
            "3p-weekly": _bucket(0.5, reset + timedelta(days=1)),
        },
    )
    monkeypatch.setattr(agy, "find_agy", lambda: None)
    result = agy.load_refresh_result("en")
    assert result.quota is not None and not result.hide_agy
    assert [(g.name, g.models) for g in result.quota.groups] == [
        (g.name, g.models) for g in expected.groups
    ]
    gemini, claude = result.quota.groups
    assert gemini.five_hour and gemini.five_hour.resets_at == reset.isoformat()
    assert claude.five_hour and claude.five_hour.remaining_percent == 100


@pytest.mark.parametrize(
    ("status", "old", "allowed"),
    [(True, False, True), (False, True, False), (None, False, False), (None, True, True)],
)
def test_signout_gate_reads_legacy_marker(
    monkeypatch: pytest.MonkeyPatch, status: bool | None, old: bool, allowed: bool
) -> None:
    stamp = time.time() - (probe.CLI_SIGNED_OUT_RECHECK_SECONDS + 10 if old else 0)
    probe.CLI_SIGNED_OUT_PATH.write_text(
        json.dumps({"fingerprint": "old-fingerprint", "marked_at": stamp}), encoding="utf-8"
    )
    monkeypatch.setattr(probe, "_cli_login_status", lambda *args: (status, None))
    assert probe.agy_cli_signed_in("/fake/agy", 15) is allowed
    assert probe.not_signed_in() is (status is not True)


def test_newer_statusline_reading_clears_an_earlier_signout() -> None:
    now = datetime.now(UTC)
    _seed(now)
    probe.mark_cli_signed_out()
    probe.load_quota()
    assert probe.not_signed_in()
    _snapshot(now, {"gemini-5h": _bucket(0.3, now + timedelta(hours=3))})
    probe.load_quota()
    assert not probe.not_signed_in()


@pytest.fixture
def fake_agy(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []
    monkeypatch.setattr(probe, "_probe_via_cli", _REAL_PROBE)
    monkeypatch.setattr(probe, "_cli_login_status", _REAL_LOGIN_STATUS)
    monkeypatch.setattr(probe, "_cli_retry_after_monotonic", 0)
    monkeypatch.setattr(probe, "_supports_usage_subcommand", lambda _: True)
    monkeypatch.setattr(probe, "find_agy", lambda: "/fixture/agy")
    monkeypatch.setattr(agy, "find_agy", lambda: "/fixture/agy")

    def run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert command[0] == "/fixture/agy"
        calls.append(command[1:])
        if command[1:] == ["login", "--status"]:
            output = "Signed in as Test@EXAMPLE.com (Google OAuth)."
        else:
            assert command[-2:] == ["usage", "--json"]
            output = json.dumps(
                {
                    "command": {
                        "data": {
                            "groups": [
                                {
                                    "name": "Gemini",
                                    "buckets": [{"id": "5h", "remainingFraction": 0.4}],
                                }
                            ]
                        }
                    }
                }
            )
        return subprocess.CompletedProcess(command, 0, output, "")

    monkeypatch.setattr(subprocess, "run", run)
    return calls


@pytest.mark.parametrize(
    ("age", "manual", "cooldown", "expected"),
    [
        (2, False, False, 0),
        (6, False, False, 2),
        (6, False, True, 0),
        (0, True, False, 0),
        (2, True, True, 2),
    ],
)
def test_cli_age_thresholds_and_manual_cooldown(
    monkeypatch: pytest.MonkeyPatch,
    fake_agy: list[list[str]],
    age: int,
    manual: bool,
    cooldown: bool,
    expected: int,
) -> None:
    _seed(datetime.now(UTC), age=age)
    if cooldown:
        monkeypatch.setattr(probe, "_cli_retry_after_monotonic", time.monotonic() + 1800)
    result = probe.load_quota(allow_cli=True, manual_refresh=manual)
    assert result and result.account == hook.account_hash("TEST@example.COM") == _ACCOUNT
    assert len(fake_agy) == expected


@pytest.mark.skipif(sys.platform != "darwin", reason="PyObjC")
def test_mac_timer_panel_queue_and_manual(
    monkeypatch: pytest.MonkeyPatch,
    fake_agy: list[list[str]],
) -> None:
    from menubar import app

    workers: list[tuple[Any, tuple[bool, ...]]] = []
    monkeypatch.setattr(
        app,
        "threading",
        SimpleNamespace(
            Thread=lambda **kw: SimpleNamespace(
                start=lambda: workers.append((kw["target"], kw["args"]))
            )
        ),
    )
    monkeypatch.setattr("menubar.update.panel_opened", lambda _: None)

    class Delegate:
        latest_state = state._empty_state()
        _refresh_in_flight = False
        _refresh_queued = False
        _refresh = app.AppDelegate._refresh
        popover_controller = SimpleNamespace(startActivityPolling=lambda: None)

        def _panel_window_is_visible(self) -> bool:
            return False

        def _refresh_in_background(self, force_codex: bool, allow_cli: bool, manual: bool) -> None:
            agy.load_refresh_result("en", allow_cli=allow_cli, manual_refresh=manual)

    delegate = cast(Any, Delegate())
    now = datetime.now(UTC)
    _seed(now)
    delegate._refresh()
    app.AppDelegate._panel_window_did_show(delegate)  # Queued behind the timer refresh.
    timer_worker, timer_args = workers.pop(0)
    timer_worker(*timer_args)
    assert not fake_agy
    manual_refresh.fail_mac(delegate)  # Uses the same queue after the worker exits.
    panel_worker, panel_args = workers.pop(0)
    panel_worker(*panel_args)
    assert len(fake_agy) == 2
    manual_refresh.fail_mac(delegate)
    _seed(now, age=2)
    app.AppDelegate.refreshNow_(delegate, None)
    manual_worker, manual_args = workers.pop(0)
    manual_worker(*manual_args)
    assert len(fake_agy) == 4


def test_windows_timer_panel_queue_and_manual(
    monkeypatch: pytest.MonkeyPatch,
    fake_agy: list[list[str]],
) -> None:
    from wintray import app

    controller = app._WindowsTrayController(mock=False, interval=60)
    entered, resume = threading.Event(), threading.Event()
    readings: list[int] = []

    def build_state(*, force_codex: bool, allow_agy_cli: bool, **_: object) -> state.PopoverState:
        agy.load_refresh_result("en", allow_cli=allow_agy_cli, manual_refresh=force_codex)
        readings.append(len(fake_agy))
        if len(readings) == 1:
            entered.set()
            assert resume.wait(5)
        return state._empty_state()

    for name in (
        "_ensure_windows_watcher",
        "_process_quota_notifications",
        "_update_tray",
        "_place_window",
        "_dispatch_window_mutation",
        "_update_taskbar_progress",
        "inject_state",
        "_queue_reset_notifications",
    ):
        monkeypatch.setattr(controller, name, lambda *args, **kwargs: None)
    monkeypatch.setattr(controller, "_build_state", build_state)
    monkeypatch.setattr("quota.quota_snapshot.write_snapshot", lambda: None)
    monkeypatch.setattr("quota.model_registry.update", lambda **kwargs: None)
    now = datetime.now(UTC)
    _seed(now)
    controller.refresh()
    first = controller._refresh_thread
    assert first is not None
    try:
        assert entered.wait(5)
        assert not fake_agy
        controller.show_panel()
    finally:
        resume.set()
        first.join(5)
    assert not first.is_alive()
    assert readings == [0, 2]
    _seed(now, age=2)
    controller.refresh_manual()
    second = controller._refresh_thread
    if second is not None:
        second.join(5)
        assert not second.is_alive()
    assert readings == [0, 2, 4]


def test_hook_snapshots_quota_without_email_and_throttles_identical_input(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "usage" / "agy_statusline_quota.json"
    monkeypatch.setattr(hook, "STATUSLINE_QUOTA", str(path))
    hook._write_quota_snapshot({"email": "Test@example.COM"})
    assert not path.exists()
    data = {"email": "Test@example.COM", "quota": {"gemini-5h": {"remaining_fraction": 0.4}}}
    hook._write_quota_snapshot(data)
    contents = path.read_text()
    payload = json.loads(contents)
    assert payload["quota"] == data["quota"]
    assert payload["account"] == _ACCOUNT
    assert "Test@example.COM" not in contents
    assert datetime.fromisoformat(payload["fetched_at"]).tzinfo == UTC
    if os.name != "nt":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    hook._write_quota_snapshot(data)
    assert path.read_text() == contents
    old = datetime.now(UTC) - timedelta(seconds=61)
    path.write_text(json.dumps({**payload, "fetched_at": old.isoformat()}))
    hook._write_quota_snapshot(data)
    assert json.loads(path.read_text())["fetched_at"] != old.isoformat()


def test_hook_still_renders_on_atomic_replace_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "agy_statusline_quota.json"
    monkeypatch.setattr(hook, "STATUSLINE_QUOTA", str(path))
    monkeypatch.setattr(hook, "USAGE_AGY_CACHE", str(tmp_path / "no-cache"))
    data = {"quota": {"gemini-5h": {"remaining_fraction": 0.4}}, "model": {"id": "Gemini"}}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(data)))

    def fail(*args: object) -> None:
        raise OSError("disk unavailable")

    monkeypatch.setattr(os, "replace", fail)
    hook.main()
    assert capsys.readouterr().out == hook.render(data) + "\n"
    assert list(tmp_path.iterdir()) == []


def test_shipped_code_does_not_use_internal_antigravity_credentials_or_endpoints() -> None:
    root = Path(__file__).resolve().parent.parent
    forbidden = (
        "cloudcode-pa",
        "antigravity-oauth-token",
        "GOCSPX-",
        "oauth2.googleapis.com/token",
        "gemini:antigravity",
    )
    excluded = {"tests", "docs", "build", "dist", "release-win"}
    suffixes = {".py", ".js", ".ts", ".mjs", ".cjs", ".json", ".sh", ".ps1", ".swift", ".html"}
    matches: list[str] = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = [
            name
            for name in dirs
            if name not in excluded and (not name.startswith(".") or name == ".claude-plugin")
        ]
        for name in files:
            path = Path(directory) / name
            if path.suffix in suffixes:
                contents = path.read_text(encoding="utf-8")
                matches.extend(
                    f"{path.relative_to(root)}: {token}" for token in forbidden if token in contents
                )
    assert matches == []


def test_statusline_snapshot_is_watched_by_both_desktop_hosts(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from menubar import fsevents_watch
    from wintray import watch

    path = probe.STATUSLINE_PATH
    path.parent.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    assert path.parent in fsevents_watch.usage_watch_paths()
    spec = next(spec for spec in watch.usage_watch_specs() if spec.root == path.parent)
    assert spec.classify(path, 5).paths == frozenset({path})
    assert spec.classify(path.with_suffix(".tmp"), 5).paths == frozenset()
    assert spec.classify(path.parent / "agy_quota_cache.json", 5).paths == frozenset()
