# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta, tzinfo
from pathlib import Path

import pytest

from loaders import agy_quota_probe, cache_quarantine
from loaders.agy_quota_probe import (
    AgyQuotaGroup,
    AgyQuotaResult,
    AgyQuotaWindow,
)
from loaders.agy_quota_probe import (
    find_agy as find_agy,
)

_DEFAULT_ACCOUNT = agy_quota_probe.account_hash("user@example.com")


@pytest.fixture(autouse=True)
def _reset_cli_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agy_quota_probe, "_cli_retry_after_monotonic", 0.0)
    monkeypatch.setattr(agy_quota_probe, "_group_seen_at", {})


# A reset time comfortably in the future so minute rounding never flips the sign
# during a test run; we only assert structure, not the exact countdown.
_FUTURE_RESET = (datetime.now(UTC) + timedelta(days=7)).isoformat()


# --- find_agy (unchanged behavior) -----------------------------------------


def test_find_agy_returns_path_from_which(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: "/custom/bin/agy")

    assert agy_quota_probe.find_agy() == "/custom/bin/agy"


def test_find_agy_falls_back_to_user_path(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    agy_path = tmp_path / ".local" / "bin" / "agy"
    agy_path.parent.mkdir(parents=True)
    agy_path.touch()
    agy_path.chmod(0o755)
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(
        os.path,
        "expanduser",
        lambda path: str(tmp_path / path.removeprefix("~/")),
    )

    assert agy_quota_probe.find_agy() == str(agy_path)


def test_find_agy_returns_none_when_all_paths_miss(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(
        os.path,
        "expanduser",
        lambda path: str(tmp_path / path.removeprefix("~/")),
    )

    assert agy_quota_probe.find_agy() is None


def test_find_agy_finds_the_windows_install(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    agy_path = tmp_path / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
    agy_path.parent.mkdir(parents=True)
    agy_path.touch()
    agy_path.chmod(0o755)
    monkeypatch.setattr(shutil, "which", lambda _: None)
    monkeypatch.setattr(
        os.path,
        "expanduser",
        lambda path: str(tmp_path / path.removeprefix("~/")),
    )

    found = agy_quota_probe.find_agy()

    assert found is not None
    assert Path(found) == agy_path


# --- token freshness + refresh --------------------------------------------


# --- HTTP 429 backoff ------------------------------------------------------


# --- response parsing ------------------------------------------------------


def _groups_payload(groups: list[dict[str, object]], *, wrap: str | None = None) -> object:
    body: dict[str, object] = {"groups": groups}
    if wrap is None:
        return body
    return {wrap: body}


def _bucket(
    *,
    bucket_id: str = "weekly",
    name: str | None = None,
    window: str = "WEEK",
    remaining: object,
    reset_time: str | None = _FUTURE_RESET,
    disabled: bool | None = None,
) -> dict[str, object]:
    if name is None:
        name = "Five Hour Limit" if bucket_id == "session" else "Weekly Limit"
    bucket: dict[str, object] = {
        "bucketId": bucket_id,
        "displayName": name,
        "window": window,
    }
    bucket.update(remaining if isinstance(remaining, dict) else {"remainingFraction": remaining})
    if reset_time is not None:
        bucket["resetTime"] = reset_time
    if disabled is not None:
        bucket["disabled"] = disabled
    return bucket


def _gemini_group(buckets: list[dict[str, object]]) -> dict[str, object]:
    return {"displayName": "Gemini Models", "buckets": buckets}


def test_extract_groups_finds_direct_response_summary_and_nested() -> None:
    group = _gemini_group([_bucket(remaining=0.83, bucket_id="weekly")])

    direct = agy_quota_probe._extract_groups(_groups_payload([group]))
    assert direct is not None and len(direct) == 1

    wrapped = agy_quota_probe._extract_groups(_groups_payload([group], wrap="response"))
    assert wrapped is not None and len(wrapped) == 1

    summary = agy_quota_probe._extract_groups(_groups_payload([group], wrap="summary"))
    assert summary is not None and len(summary) == 1


def test_build_result_parses_group_and_windows() -> None:
    groups_raw = [
        _gemini_group(
            [
                _bucket(remaining=0.8328, bucket_id="weekly", name="Weekly Limit"),
                _bucket(remaining=0.9527, bucket_id="session", name="Five Hour", window="5h"),
            ]
        )
    ]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    assert [group.name for group in result.groups] == ["GEMINI MODELS"]
    gemini = result.groups[0]
    assert gemini.models == ["Gemini Flash", "Gemini Pro"]
    assert gemini.weekly is not None
    assert gemini.weekly.remaining_percent == pytest.approx(83.28)
    assert gemini.weekly.resets_in_minutes is not None and gemini.weekly.resets_in_minutes > 0
    assert gemini.weekly.resets_in is not None and "h" in gemini.weekly.resets_in
    assert gemini.five_hour is not None
    assert gemini.five_hour.remaining_percent == pytest.approx(95.27)
    assert gemini.five_hour.resets_in is not None


def test_build_result_handles_remaining_fraction_three_shapes() -> None:
    for remaining in (
        {"remainingFraction": 0.5},
        {"remaining": {"remainingFraction": 0.5}},
        {"remaining": {"case": "remainingFraction", "value": 0.5}},
    ):
        groups_raw = [_gemini_group([_bucket(remaining=remaining, bucket_id="weekly")])]
        result = agy_quota_probe._build_result(groups_raw)
        assert result is not None
        assert result.groups[0].weekly is not None
        assert result.groups[0].weekly.remaining_percent == pytest.approx(50.0)


def test_build_result_full_bucket_without_reset_time_is_full_window() -> None:
    groups_raw = [_gemini_group([_bucket(remaining=1.0, bucket_id="weekly", reset_time=None)])]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    assert result.groups[0].weekly == AgyQuotaWindow(100.0, None, None)


def test_build_result_non_full_bucket_without_reset_time_has_no_countdown() -> None:
    groups_raw = [_gemini_group([_bucket(remaining=0.4, bucket_id="weekly", reset_time=None)])]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    window = result.groups[0].weekly
    assert window is not None
    assert window.remaining_percent == pytest.approx(40.0)
    assert window.resets_in is None
    assert window.resets_in_minutes is None


def test_build_result_skips_disabled_bucket_and_fills_missing_window_as_full() -> None:
    groups_raw = [
        _gemini_group(
            [
                _bucket(
                    remaining=0.1,
                    bucket_id="weekly",
                    disabled=True,
                ),
                _bucket(remaining=0.7, bucket_id="session", window="5h"),
            ]
        )
    ]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    gemini = result.groups[0]
    # Disabled weekly dropped; only the session bucket survived.
    assert gemini.weekly == AgyQuotaWindow(100.0, None, None)
    assert gemini.five_hour is not None
    assert gemini.five_hour.remaining_percent == pytest.approx(70.0)


def test_build_result_returns_none_when_no_known_group() -> None:
    groups_raw: list[dict[str, object]] = [{"displayName": "Unknown Tier", "buckets": []}]

    assert agy_quota_probe._build_result(groups_raw) is None


def test_build_result_splits_gemini_and_claude_gpt_groups() -> None:
    groups_raw: list[dict[str, object]] = [
        {"displayName": "Gemini Models", "buckets": [_bucket(remaining=0.9, bucket_id="weekly")]},
        {
            "displayName": "Claude and GPT Models",
            "buckets": [_bucket(remaining=0.2, bucket_id="session", window="5h")],
        },
    ]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    assert [group.name for group in result.groups] == [
        "GEMINI MODELS",
        "CLAUDE AND GPT MODELS",
    ]
    assert result.groups[1].models == ["Claude Opus", "Claude Sonnet"]


# --- probe_quota end-to-end (mocked HTTP) ----------------------------------


# --- load_quota + cache ----------------------------------------------------


def test_load_quota_returns_fresh_cache_without_probing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_path = tmp_path / "agy_quota_cache.json"
    cached = _result(datetime.now(UTC))
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    agy_quota_probe._write_cache(cached)
    monkeypatch.setattr(agy_quota_probe, "probe_quota", _unexpected_probe)

    assert agy_quota_probe.load_quota(allow_cli=True) == cached


def test_cache_written_before_the_clock_was_set_back_is_not_fresh() -> None:
    now = datetime.now(UTC)

    assert agy_quota_probe._is_fresh(_result(now + timedelta(days=1)), 5) is False
    assert agy_quota_probe._is_fresh(_result(now), 5) is True


@pytest.mark.parametrize(
    "contents,reason", [(b"\xff", "decode-error"), (b"{", "json-error"), (None, None)]
)
def test_load_quota_probes_after_corrupt_or_missing_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, contents: bytes | None, reason: str | None
) -> None:
    cache_path = tmp_path / "agy_quota_cache.json"
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", quarantine_dir)
    if contents is not None:
        cache_path.write_bytes(contents)
    calls: list[tuple[Path, str]] = []
    quarantine = cache_quarantine.quarantine

    def record_quarantine(path: Path, why: str, **kwargs: bytes) -> None:
        calls.append((path, why))
        quarantine(path, why, **kwargs)

    monkeypatch.setattr(agy_quota_probe, "quarantine", record_quarantine)
    fresh = _result(datetime.now(UTC))
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: fresh)

    assert agy_quota_probe.load_quota(allow_cli=True) == fresh
    assert calls == ([(cache_path, reason)] if reason is not None else [])
    backups = list(quarantine_dir.glob("*.bak"))
    assert [backup.read_bytes() for backup in backups] == ([contents] if contents else [])
    assert agy_quota_probe._read_cache() == fresh


def test_load_quota_probes_when_cache_is_stale(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_path = tmp_path / "agy_quota_cache.json"
    stale = _result(datetime.now(UTC) - timedelta(minutes=16))
    fresh = _result(datetime.now(UTC))
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    agy_quota_probe._write_cache(stale)
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: fresh)

    assert agy_quota_probe.load_quota(allow_cli=True, max_age_minutes=15) == fresh
    assert agy_quota_probe._read_cache() == fresh


def test_load_quota_returns_stale_cache_when_probe_fails(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_path = tmp_path / "agy_quota_cache.json"
    stale = _result(datetime.now(UTC) - timedelta(minutes=16))
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    agy_quota_probe._write_cache(stale)
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: None)

    assert agy_quota_probe.load_quota(allow_cli=True, max_age_minutes=15) == stale


def _result(fetched_at: datetime) -> AgyQuotaResult:
    window = AgyQuotaWindow(83.28, "2h 5m", 125)
    group = AgyQuotaGroup("TEST MODELS", ["Test One"], window, window)
    return AgyQuotaResult([group], fetched_at.isoformat())


def _unexpected_probe(**kwargs: object) -> AgyQuotaResult | None:
    raise AssertionError("fresh cache must not call probe_quota")


def _two_groups(fetched_at: datetime) -> AgyQuotaResult:
    window = AgyQuotaWindow(84.9, "126h 6m", 7566)
    gemini = AgyQuotaGroup("GEMINI MODELS", ["Gemini Flash"], window, window)
    claude = AgyQuotaGroup("CLAUDE AND GPT MODELS", ["Claude Opus"], window, window)
    return AgyQuotaResult([gemini, claude], fetched_at.isoformat())


def _only_claude(fetched_at: datetime) -> AgyQuotaResult:
    window = AgyQuotaWindow(0.0, "63h 51m", 3831)
    claude = AgyQuotaGroup("CLAUDE AND GPT MODELS", ["Claude Opus"], window, window)
    return AgyQuotaResult([claude], fetched_at.isoformat())


def test_carry_keeps_group_the_api_skipped_once() -> None:
    now = datetime.now(UTC)
    full = _two_groups(now)
    agy_quota_probe._carry_missing_groups(full, None)

    merged = agy_quota_probe._carry_missing_groups(_only_claude(now), full)

    assert [group.name for group in merged.groups] == ["GEMINI MODELS", "CLAUDE AND GPT MODELS"]
    assert merged.groups[0] == full.groups[0]
    assert merged.carried_groups == {"GEMINI MODELS"}
    payload = agy_quota_probe._result_to_payload(merged)
    assert agy_quota_probe._result_from_payload(payload) == merged
    assert merged.groups[1].weekly is not None
    assert merged.groups[1].weekly.remaining_percent == 0.0


def test_carry_drops_group_unseen_past_grace(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    full = _two_groups(now)
    agy_quota_probe._carry_missing_groups(full, None)
    agy_quota_probe._group_seen_at["GEMINI MODELS"] = now - timedelta(minutes=31)

    merged = agy_quota_probe._carry_missing_groups(_only_claude(now), full)

    assert [group.name for group in merged.groups] == ["CLAUDE AND GPT MODELS"]


def test_carry_does_not_revive_group_after_restart() -> None:
    now = datetime.now(UTC)

    merged = agy_quota_probe._carry_missing_groups(_only_claude(now), _two_groups(now))

    assert [group.name for group in merged.groups] == ["CLAUDE AND GPT MODELS"]


def test_load_quota_writes_carried_group_to_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    now = datetime.now(UTC)
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", tmp_path / "agy_quota_cache.json")
    full = _two_groups(now - timedelta(minutes=6))
    agy_quota_probe._carry_missing_groups(full, None)
    agy_quota_probe._write_cache(full)
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: _only_claude(now))

    loaded = agy_quota_probe.load_quota(allow_cli=True)

    assert loaded is not None
    assert [group.name for group in loaded.groups] == ["GEMINI MODELS", "CLAUDE AND GPT MODELS"]
    cached = agy_quota_probe._read_cache()
    assert cached is not None
    assert [group.name for group in cached.groups] == ["GEMINI MODELS", "CLAUDE AND GPT MODELS"]


@pytest.mark.parametrize("weekly", [True, False])
def test_cache_roundtrips_unreported_window(weekly: bool) -> None:
    window = AgyQuotaWindow(50, "1h 0m", 60)
    group = AgyQuotaGroup(
        "GEMINI MODELS", ["Gemini Flash"], window if weekly else None, None if weekly else window
    )
    result = AgyQuotaResult([group], datetime.now(UTC).isoformat())
    agy_quota_probe._write_cache(result)
    payload = json.loads(agy_quota_probe.CACHE_PATH.read_text())
    assert payload["groups"][0]["five_hour" if weekly else "weekly"] is None
    assert agy_quota_probe._read_cache() == result


# conftest disables the CLI probe for every test; keep the real one for these.
_real_probe_via_cli = agy_quota_probe._probe_via_cli


def _usage_command_output(now: datetime) -> bytes:
    """Shape of ``agy -p /usage --output-format json`` from agy 1.4.0."""

    def bucket(bucket_id: str, window: str, fraction: float, hours: float) -> dict[str, object]:
        reset = (now + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {
            "id": bucket_id,
            "window": window,
            "remaining_fraction": fraction,
            "reset_time": reset,
        }

    groups = [
        {
            "name": "Gemini Models",
            "buckets": [
                bucket("gemini-weekly", "weekly", 0.9342781901359558, 157),
                bucket("gemini-5h", "5h", 0.9983674883842468, 4),
            ],
        },
        {
            "name": "Claude and GPT models",
            "buckets": [
                bucket("3p-weekly", "weekly", 0, 49),
                {"id": "3p-5h", "window": "5h", "disabled": True, "remaining_fraction": 1},
            ],
        },
        {
            "name": "Gemini 4 Argon",
            "buckets": [bucket("gemini-argon-wtu-weekly", "weekly", 0, 160)],
        },
    ]
    payload = {"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": groups}}}
    return json.dumps(payload).encode()


def _fake_cli(
    monkeypatch: pytest.MonkeyPatch, stdout: bytes, returncode: int = 0
) -> list[list[str]]:
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: object) -> object:
        calls.append(command)
        return type("Completed", (), {"returncode": returncode, "stdout": stdout})()

    monkeypatch.setattr(agy_quota_probe, "find_agy", lambda: "/bin/agy")
    monkeypatch.setattr(agy_quota_probe, "google_auth_reachable", lambda: True)
    monkeypatch.setattr("loaders.agy_quota_probe.subprocess.run", run)
    return calls


def test_cli_probe_is_skipped_while_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    # Offline, the CLI treats a failed token refresh as "not logged in" and opens a
    # browser sign-in page, so the probe must not launch it at all.
    calls = _fake_cli(monkeypatch, _usage_command_output(datetime.now(UTC)))
    monkeypatch.setattr(agy_quota_probe, "google_auth_reachable", lambda: False)

    assert _real_probe_via_cli(15) is None
    assert calls == []
    assert agy_quota_probe._cli_retry_after_monotonic == 0.0


def test_cli_failure_cooldown_and_success_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    calls = _fake_cli(monkeypatch, b"{}", returncode=1)
    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe._cli_retry_after_monotonic == 1900.0
    with monkeypatch.context() as patch:
        patch.setattr(time, "monotonic", lambda: 1899.0)
        patch.setattr(
            agy_quota_probe, "google_auth_reachable", lambda: pytest.fail("must not probe network")
        )
        assert _real_probe_via_cli(15) is None
    assert len(calls) == 1

    monkeypatch.setattr(time, "monotonic", lambda: 1901.0)
    assert _real_probe_via_cli(15) is None
    assert len(calls) == 2
    assert agy_quota_probe._cli_retry_after_monotonic == 3701.0

    monkeypatch.setattr(time, "monotonic", lambda: 3702.0)
    calls = _fake_cli(monkeypatch, _usage_command_output(datetime.now(UTC)))
    assert _real_probe_via_cli(15) is not None
    assert agy_quota_probe._cli_retry_after_monotonic == 0.0
    assert _real_probe_via_cli(15) is not None
    assert len(calls) == 2

    calls = _fake_cli(monkeypatch, b"{}", returncode=1)
    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe._cli_retry_after_monotonic == 5502.0
    assert _real_probe_via_cli(15) is None
    assert len(calls) == 1


def test_missing_cli_does_not_start_cooldown(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _fake_cli(monkeypatch, b"{}")
    monkeypatch.setattr(agy_quota_probe, "find_agy", lambda: None)

    assert _real_probe_via_cli(15) is None
    assert calls == []
    assert agy_quota_probe._cli_retry_after_monotonic == 0.0


@pytest.mark.parametrize("error", [OSError("failed"), subprocess.TimeoutExpired("agy", 15)])
def test_cli_launch_error_starts_cooldown(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    _fake_cli(monkeypatch, b"{}")
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)

    def fail(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(subprocess, "run", fail)
    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe._cli_retry_after_monotonic == 1900.0


def test_cli_unbuildable_result_starts_cooldown(monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_cli(monkeypatch, _usage_command_output(datetime.now(UTC)))
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(agy_quota_probe, "_build_result", lambda groups, **kwargs: None)

    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe._cli_retry_after_monotonic == 1900.0


def test_cli_probe_reads_three_groups_with_argon_weekly_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fake_cli(monkeypatch, _usage_command_output(datetime.now(UTC)))

    result = _real_probe_via_cli(15)

    assert result is not None
    assert calls[0][:5] == ["/bin/agy", "-p", "/usage", "--output-format", "json"]
    gemini, claude, argon = result.groups
    assert gemini.name == "GEMINI MODELS"
    assert gemini.weekly is not None and gemini.weekly.remaining_percent == pytest.approx(
        93.43, abs=0.01
    )
    assert gemini.five_hour is not None and gemini.five_hour.remaining_percent == pytest.approx(
        99.84, abs=0.01
    )
    assert claude.name == "CLAUDE AND GPT MODELS"
    assert claude.weekly is not None and claude.weekly.remaining_percent == 0
    assert claude.five_hour == AgyQuotaWindow(100.0, None, None)
    assert argon.name == "GEMINI 4 ARGON"
    assert argon.models == ["Gemini 4 Argon"]
    assert argon.five_hour is None
    assert argon.weekly is not None and argon.weekly.remaining_percent == 0


@pytest.mark.parametrize(
    ("stdout", "returncode"),
    [
        (b"{}", 1),
        (b"not json", 0),
        (b'{"status": "SUCCESS", "response": "unknown command"}', 0),
    ],
)
def test_cli_probe_returns_none_on_unusable_output(
    monkeypatch: pytest.MonkeyPatch, stdout: bytes, returncode: int
) -> None:
    _fake_cli(monkeypatch, stdout, returncode)
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe._cli_retry_after_monotonic == 1900.0


@pytest.mark.parametrize(
    ("name", "expected"),
    [("", None), ("gemini 4 argon", "argon"), ("GEMINI MODELS", "gemini")],
)
def test_group_id_argon_boundaries(name: str, expected: str | None) -> None:
    assert agy_quota_probe._group_id({"name": name}) == expected


def test_assemble_groups_argon_missing_windows() -> None:
    assert agy_quota_probe._assemble_groups({}) == []
    groups = agy_quota_probe._assemble_groups({"argon": {}})
    assert len(groups) == 1
    assert groups[0].name == "GEMINI 4 ARGON"
    assert groups[0].weekly == AgyQuotaWindow(100.0, None, None)
    assert groups[0].five_hour is None


@pytest.mark.parametrize("minutes, expected", [(5, 0), (25, 15)])
def test_carry_ages_both_reset_countdowns(minutes: int, expected: int) -> None:
    fetched = datetime(2026, 1, 1, 11, 50, tzinfo=UTC)
    window = AgyQuotaWindow(20, f"{minutes}m", minutes)
    cached = AgyQuotaResult(
        [AgyQuotaGroup("GEMINI MODELS", [], window, window)], fetched.isoformat()
    )
    agy_quota_probe._carry_missing_groups(cached, None)
    merged = agy_quota_probe._carry_missing_groups(
        _only_claude(fetched + timedelta(minutes=10)), cached
    )
    group = next(group for group in merged.groups if group.name == "GEMINI MODELS")
    for carried in (group.weekly, group.five_hour):
        assert carried is not None
        assert carried.resets_in_minutes == expected
        assert carried.resets_in == f"{expected}m"
    assert cached.groups[0].weekly == window
    if expected:
        # A future reset keeps the same absolute time after rebasing.
        assert datetime.fromisoformat(merged.fetched_at) + timedelta(minutes=expected) == (
            fetched + timedelta(minutes=minutes)
        )
    else:
        from menubar.agy import project_quota

        projection = project_quota(
            merged, "en", now=datetime.fromisoformat(merged.fetched_at).timestamp()
        )
        assert projection is not None
        assert projection.weekly.reset_done
        assert projection.session.reset_done


_original_nvm_lookup = agy_quota_probe.find_agy


@pytest.mark.skipif(sys.platform == "win32", reason="Unix version managers")
def test_agy_quota_probe_finds_nvm_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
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


def test_carried_weekly_repeated_partial_minutes_keep_original_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    start = datetime(2026, 11, 12, tzinfo=UTC)

    def quota(at: datetime, weekly: AgyQuotaWindow | None = None) -> AgyQuotaResult:
        return AgyQuotaResult([AgyQuotaGroup("GEMINI MODELS", [], weekly, None)], at.isoformat())

    result = quota(start, AgyQuotaWindow(0, "30m", 30))
    reset = start + timedelta(minutes=30)
    for i, minutes in enumerate([25, 19, 14, 8, 3], start=1):
        result = agy_quota_probe._carry_missing_weekly(
            quota(start + timedelta(seconds=i * 330)), result
        )
        group = result.groups[0]
        assert group.weekly is not None
        assert group.weekly.resets_in_minutes == minutes
        assert group.weekly_fetched_at == start.isoformat()
        assert group.weekly_resets_at == reset.isoformat()
        assert (
            agy_quota_probe._result_from_payload(agy_quota_probe._result_to_payload(result))
            == result
        )
    agy_quota_probe._write_cache(result)

    class Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> Clock:
            return cls.fromtimestamp(reset.timestamp(), tz)

    monkeypatch.setattr(agy_quota_probe, "datetime", Clock)
    cached = agy_quota_probe._read_cache()
    assert cached is not None
    assert cached.groups[0].weekly is None
    assert cached.groups[0].weekly_fetched_at is None
    assert cached.groups[0].weekly_resets_at is None
    assert agy_quota_probe._carry_missing_weekly(quota(reset), result).groups[0].weekly is None


@pytest.mark.parametrize("value", ["invalid", 42, ""])
def test_invalid_weekly_absolute_reset_rejects_group(value: object) -> None:
    payload = {
        "name": "GEMINI",
        "models": [],
        "weekly": None,
        "five_hour": None,
        "weekly_resets_at": value,
    }
    assert agy_quota_probe._group_from_payload(payload) is None


def test_missing_group_preserves_absolute_weekly_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(UTC)
    original = AgyQuotaResult(
        [AgyQuotaGroup("GEMINI", [], AgyQuotaWindow(0, "30m", 30), None)], now.isoformat()
    )
    partial = AgyQuotaResult(
        [AgyQuotaGroup("GEMINI", [], None, None)], (now + timedelta(seconds=330)).isoformat()
    )
    carried = agy_quota_probe._carry_missing_weekly(partial, original)
    monkeypatch.setattr(agy_quota_probe, "_group_seen_at", {"GEMINI": now})
    missing = AgyQuotaResult(
        [AgyQuotaGroup("OTHER", [], None, None)], (now + timedelta(seconds=660)).isoformat()
    )
    group = next(
        g
        for g in agy_quota_probe._carry_missing_groups(missing, carried).groups
        if g.name == "GEMINI"
    )
    assert group.weekly_fetched_at == now.isoformat()
    assert group.weekly_resets_at == (now + timedelta(minutes=30)).isoformat()
    fresh = agy_quota_probe._carry_missing_weekly(original, carried).groups[0]
    assert fresh.weekly_fetched_at is None
    assert fresh.weekly_resets_at is None


@pytest.mark.parametrize(
    ("cached_account", "probed_account"),
    [(_DEFAULT_ACCOUNT, None), (None, _DEFAULT_ACCOUNT), (None, None)],
)
def test_load_quota_does_not_carry_weekly_with_unknown_account(
    monkeypatch: pytest.MonkeyPatch, cached_account: str | None, probed_account: str | None
) -> None:
    now = datetime.now(UTC)
    weekly = AgyQuotaWindow(15, "48h", 2880)
    session = AgyQuotaWindow(55, "1h", 60)
    cached = AgyQuotaResult(
        [
            AgyQuotaGroup("GEMINI MODELS", [], weekly, session),
            AgyQuotaGroup("CLAUDE AND GPT MODELS", [], weekly, session),
        ],
        (now - timedelta(minutes=1)).isoformat(),
        account=cached_account,
    )
    agy_quota_probe._write_cache(cached)
    monkeypatch.setattr(agy_quota_probe, "_group_seen_at", {"CLAUDE AND GPT MODELS": now})
    partial = AgyQuotaResult(
        [AgyQuotaGroup("GEMINI MODELS", [], None, session)], now.isoformat(), account=probed_account
    )
    monkeypatch.setattr(agy_quota_probe, "probe_quota", lambda **_: partial)

    result = agy_quota_probe.load_quota(allow_cli=True, max_age_minutes=-1)

    assert result is not None and result.account == probed_account
    assert result.groups[0].five_hour == session
    assert result.carried_groups == {"CLAUDE AND GPT MODELS"}
    assert result.groups[1].five_hour is not None
    assert all(
        group.weekly is None and group.weekly_fetched_at is None and group.weekly_resets_at is None
        for group in result.groups
    )
    assert agy_quota_probe._read_cache() == result


def test_build_result_epoch_reset_time_is_unset() -> None:
    # agy reports an unset reset time as the Unix epoch on an unused pool.
    groups_raw = [
        _gemini_group(
            [_bucket(remaining=1.0, bucket_id="weekly", reset_time="1970-01-01T00:00:00Z")]
        )
    ]

    result = agy_quota_probe._build_result(groups_raw)

    assert result is not None
    assert result.groups[0].weekly == AgyQuotaWindow(100.0, None, None)


def test_cli_probe_runs_usage_subcommand_when_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _fake_cli(monkeypatch, _usage_command_output(datetime.now(UTC)))
    monkeypatch.setattr(agy_quota_probe, "_supports_usage_subcommand", lambda agy: True)

    result = _real_probe_via_cli(15)

    assert result is not None
    assert calls[0] == [
        "/bin/agy",
        "--log-file",
        os.devnull,
        "usage",
        "--json",
    ]


@pytest.mark.parametrize(
    ("stdout", "returncode", "expected", "expected_calls"),
    [
        ("1.5.30\n", 0, True, 1),
        ("1.5.22\n", 0, True, 1),
        ("1.5.21\n", 0, False, 1),
        ("agy version unknown\n", 0, False, 2),
        ("1.5.30\n", 1, False, 2),
    ],
)
def test_usage_subcommand_support_follows_version(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    stdout: str,
    returncode: int,
    expected: bool,
    expected_calls: int,
) -> None:
    agy = tmp_path / "agy"
    agy.write_text("")
    calls: list[list[str]] = []

    def run(command: list[str], **kwargs: object) -> object:
        calls.append(command)
        return type("Completed", (), {"returncode": returncode, "stdout": stdout})()

    monkeypatch.setattr(agy_quota_probe, "_usage_subcommand_support", {})
    monkeypatch.setattr("loaders.agy_quota_probe.subprocess.run", run)

    assert agy_quota_probe._supports_usage_subcommand(str(agy)) is expected
    assert agy_quota_probe._supports_usage_subcommand(str(agy)) is expected
    assert calls == [[str(agy), "--version"]] * expected_calls


def test_usage_subcommand_support_uses_no_browser_env_and_does_not_cache_failures(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    agy_dir = tmp_path / "nvm-bin"
    agy_dir.mkdir()
    agy = agy_dir / "agy"
    agy.write_text("")
    calls: list[str] = []
    outcomes = iter([(127, ""), (0, "1.5.30\n")])

    def run(command: list[str], **kwargs: object) -> object:
        env = kwargs.get("env")
        assert isinstance(env, dict)
        if sys.platform != "win32":  # cli_env prepends the CLI directory on Unix only
            assert str(agy_dir) in env.get("PATH", "").split(os.pathsep)
        calls.append(command[1])
        returncode, stdout = next(outcomes)
        return type("Completed", (), {"returncode": returncode, "stdout": stdout})()

    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setattr(agy_quota_probe, "_usage_subcommand_support", {})
    monkeypatch.setattr("loaders.agy_quota_probe.subprocess.run", run)

    assert agy_quota_probe._supports_usage_subcommand(str(agy)) is False
    assert agy_quota_probe._usage_subcommand_support == {}
    assert agy_quota_probe._supports_usage_subcommand(str(agy)) is True
    assert agy_quota_probe._supports_usage_subcommand(str(agy)) is True
    assert calls == ["--version", "--version"]


def test_usage_subcommand_support_is_false_without_executable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(agy_quota_probe, "_usage_subcommand_support", {})

    assert agy_quota_probe._supports_usage_subcommand(str(tmp_path / "missing")) is False


_real_cli_login_status = agy_quota_probe._cli_login_status


@pytest.mark.parametrize(
    ("returncode", "stdout", "stderr", "expected"),
    [
        (0, "Signed in as user@example.com (Google OAuth).\n", "", True),
        (1, "", "Error: not signed in; run 'agy login' to sign in\n", False),
        (1, "Error: not signed in; run 'agy login' to sign in\n", "", False),
        (1, "", "flag provided but not defined: -status\n", None),
        (2, "", "Error: not signed in\n", None),
    ],
)
def test_cli_login_status_parses_outcomes(
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    stdout: str,
    stderr: str,
    expected: bool | None,
) -> None:
    seen: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append((command, kwargs))
        return subprocess.CompletedProcess(command, returncode, stdout, stderr)

    monkeypatch.setattr(subprocess, "run", fake_run)

    status, account = _real_cli_login_status("/bin/agy", 15.0)
    assert status is expected
    assert account == (_DEFAULT_ACCOUNT if expected else None)
    assert seen[0][0] == ["/bin/agy", "login", "--status"]
    assert seen[0][1]["timeout"] == 5.0
    assert seen[0][1]["encoding"] == "utf-8"


@pytest.mark.parametrize(
    "error",
    [subprocess.TimeoutExpired(["/bin/agy", "login", "--status"], 5.0), OSError("missing")],
)
def test_cli_login_status_returns_none_on_subprocess_errors(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def fail(*args: object, **kwargs: object) -> object:
        raise error

    monkeypatch.setattr(subprocess, "run", fail)

    assert _real_cli_login_status("/bin/agy", 2.0) == (None, None)


@pytest.mark.parametrize(
    ("status", "initially_marked", "expected_marked"),
    [(False, False, True), (True, True, False), (None, True, True), (None, False, False)],
)
def test_probe_quota_failure_updates_not_signed_in_marker(
    monkeypatch: pytest.MonkeyPatch,
    status: bool | None,
    initially_marked: bool,
    expected_marked: bool,
) -> None:
    if initially_marked:
        agy_quota_probe.mark_cli_signed_out()
    _fake_cli(monkeypatch, b"", returncode=2)
    monkeypatch.setattr(agy_quota_probe, "_cli_login_status", lambda *args: (status, None))
    assert _real_probe_via_cli(15) is None
    assert agy_quota_probe.not_signed_in() is expected_marked


def test_probe_quota_failure_without_agy_skips_login_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agy_quota_probe, "_probe_via_cli", _real_probe_via_cli)
    monkeypatch.setattr(agy_quota_probe, "find_agy", lambda: None)
    monkeypatch.setattr(
        agy_quota_probe,
        "_cli_login_status",
        lambda agy, timeout: pytest.fail("must not check login status without agy"),
    )

    assert agy_quota_probe.probe_quota() is None
    assert not agy_quota_probe.not_signed_in()


def test_enabled_buckets_without_ratios_stay_unknown_after_cache_round_trip() -> None:
    from menubar import agy
    from quota import agy_window_keeper
    from quota.notifications import QuotaNotifier, quota_reading

    result = agy_quota_probe._build_result(
        [
            {
                "displayName": "Gemini Models",
                "buckets": [{"window": "5h"}, {"window": "weekly", "remainingFraction": "?"}],
            }
        ]
    )
    assert result is not None
    cached = agy_quota_probe._result_from_payload(agy_quota_probe._result_to_payload(result))
    assert cached == result
    assert cached is not None
    assert cached.groups[0].five_hour is None
    assert cached.groups[0].weekly is None
    assert cached.groups[0].unknown_periods == {"session", "weekly"}
    previous_window = agy_quota_probe.AgyQuotaWindow(100.0, "6d", 8640)
    previous = agy_quota_probe.AgyQuotaResult(
        [agy_quota_probe.AgyQuotaGroup(cached.groups[0].name, [], previous_window, None)],
        cached.fetched_at,
    )
    assert agy_quota_probe._carry_missing_weekly(cached, previous) == cached
    projection = agy.project_quota(cached, "en")
    assert projection is not None and projection.stale is None
    assert projection.session.percent_text == projection.weekly.percent_text == "--"
    assert not QuotaNotifier().update(
        {
            "agy_session": quota_reading(projection.session),
            "agy_weekly": quota_reading(projection.weekly),
        }
    )
    session = projection.gemini_five_hour
    assert not agy_window_keeper.should_ping(
        0,
        True,
        None,
        session.remaining_percent if session else None,
        None,
        False,
    )


def test_corrupt_quota_cache_does_not_quarantine_replacement(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_path = tmp_path / "quota.json"
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", quarantine_dir)
    cache_path.write_bytes(b"{")
    fresh = _result(datetime.now(UTC))
    quarantine = cache_quarantine.quarantine

    def replace_then_quarantine(path: Path, reason: str, **kwargs: bytes) -> None:
        agy_quota_probe._write_cache(fresh)
        quarantine(path, reason, **kwargs)

    with monkeypatch.context() as reader:
        reader.setattr(agy_quota_probe, "quarantine", replace_then_quarantine)
        assert agy_quota_probe._read_cache() is None

    assert agy_quota_probe._read_cache() == fresh
    assert not list(quarantine_dir.glob("*.bak"))


def test_corrupt_quota_cache_too_large_to_quarantine_is_removed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache_path = tmp_path / "quota.json"
    monkeypatch.setattr(agy_quota_probe, "CACHE_PATH", cache_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", tmp_path / "quarantine")
    monkeypatch.setattr(cache_quarantine, "_MAX_FILE_SIZE", 0)
    cache_path.write_bytes(b"{")

    assert agy_quota_probe._read_cache() is None
    assert not cache_path.exists()


def test_empty_and_disabled_groups_are_not_reported() -> None:
    empty = _gemini_group([])
    disabled = _gemini_group([_bucket(remaining=0.1, bucket_id="weekly", disabled=True)])
    assert agy_quota_probe._build_result([empty]) is None
    assert agy_quota_probe._build_result([disabled]) is None
    normal: dict[str, object] = {
        "displayName": "Claude and GPT Models",
        "buckets": [_bucket(remaining=0.2, bucket_id="session", window="5h")],
    }
    result = agy_quota_probe._build_result([disabled, normal])
    assert result is not None
    assert len(result.groups) == 1
    assert result.groups[0].name == "CLAUDE AND GPT MODELS"


@pytest.mark.parametrize(
    "bucket",
    [
        {"id": "gemini-weekly", "window": "weekly"},
        {"id": "gemini-weekly", "window": "weekly", "disabled": True, "remaining_fraction": 1},
    ],
)
def test_cli_without_usable_quota_returns_none(
    monkeypatch: pytest.MonkeyPatch, bucket: dict[str, object]
) -> None:
    group = {"name": "Gemini Models", "buckets": [bucket]}
    _fake_cli(monkeypatch, json.dumps({"command": {"data": {"groups": [group]}}}).encode())
    monkeypatch.setattr(agy_quota_probe, "_probe_via_cli", _real_probe_via_cli)
    assert agy_quota_probe.probe_quota() is None


def test_group_without_any_number_does_not_invent_a_full_window() -> None:
    unreadable = _gemini_group([_bucket(remaining=None, bucket_id="weekly")])
    normal: dict[str, object] = {
        "displayName": "Claude and GPT Models",
        "buckets": [_bucket(remaining=0.2, bucket_id="session", window="5h")],
    }

    result = agy_quota_probe._build_result([unreadable, normal])

    assert result is not None
    gemini, claude = result.groups
    assert gemini.weekly is None and gemini.five_hour is None
    assert gemini.unknown_periods == {"weekly", "session"}
    assert claude.weekly == AgyQuotaWindow(100.0, None, None)
