# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from adapters import rate_limits
from loaders import claude_usage


def _write_status(path: Path, body: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


@pytest.mark.parametrize("window", [None, ["invalid"], {}, {"used_percentage": "nan"}])
def test_malformed_window_uses_fallback(monkeypatch: pytest.MonkeyPatch, window: object) -> None:
    data = {
        "rate_limits": {
            "five_hour": window,
            "seven_day": {"used_percentage": 42, "resets_at": 9_999_999_999},
        }
    }
    assert claude_usage._has_rate_limits(data) is (window is None)
    monkeypatch.setattr(rate_limits, "_read_status", lambda: data)
    calls = []
    fallback = claude_usage.UsageSnapshot(10, None, 20, None, "", 1_800_000_000)

    def read_fallback(*_args: object) -> claude_usage.UsageSnapshot:
        calls.append(True)
        return fallback

    monkeypatch.setattr(claude_usage, "read_quota_fallback", read_fallback)
    result = rate_limits.load_rate_limits()
    assert result is not None
    assert result.five_hour_pct == (None if window is None else 10)
    assert calls == ([] if window is None else [True])
    # Missing fallback must also tolerate malformed windows without .get errors.
    monkeypatch.setattr(claude_usage, "read_quota_fallback", lambda *_: None)
    result = rate_limits.load_rate_limits()
    assert result is not None
    assert result.five_hour_pct is None
    assert result.seven_day_pct == 42


def test_weekly_only_ultra_remains_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    data = {"rate_limits": {"seven_day": {"used_percentage": 42}}}
    assert claude_usage._has_rate_limits(data) is True
    monkeypatch.setattr(rate_limits, "_read_status", lambda: data)
    result = rate_limits.load_rate_limits()
    assert result is not None
    assert result.five_hour_pct is None
    assert result.seven_day_pct == 42


def test_load_rate_limits_skips_bad_utf8_status_without_crashing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    status_path = tmp_path / "usage-status.json"
    status_path.write_bytes(b"\xff\xfe not utf-8\n")
    monkeypatch.setattr(rate_limits, "STATUS_FILE", str(status_path))
    monkeypatch.setattr(rate_limits, "LEGACY_STATUS_FILE", str(tmp_path / "missing-legacy.json"))
    monkeypatch.setattr(rate_limits, "TT_STATUS_FILE", str(tmp_path / "missing-tt.json"))

    assert rate_limits.load_rate_limits() is None


def test_load_rate_limits_accepts_numeric_string_fields(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    status_path = tmp_path / "usage-status.json"
    _write_status(
        status_path,
        {
            "rate_limits": {
                "five_hour": {"used_percentage": "25", "resets_at": "9999999999"},
                "seven_day": {"used_percentage": "70.0", "resets_at": "9999999998"},
            },
            "model": {"display_name": "Claude Test"},
            "_received_at": "2026-05-31T00:00:00Z",
        },
    )
    monkeypatch.setattr(rate_limits, "STATUS_FILE", str(status_path))
    monkeypatch.setattr(rate_limits, "LEGACY_STATUS_FILE", str(tmp_path / "missing-legacy.json"))
    monkeypatch.setattr(rate_limits, "TT_STATUS_FILE", str(tmp_path / "missing-tt.json"))

    result = rate_limits.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 25.0
    assert result.five_hour_resets_at == 9999999999
    assert result.seven_day_pct == 70.0
    assert result.seven_day_resets_at == 9999999998
    assert result.model == "Claude Test"
    assert result.updated_at == "2026-05-31T00:00:00Z"


def test_load_rate_limits_clears_expired_percentage(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    status_path = tmp_path / "usage-status.json"
    now_ts = datetime.now(UTC).timestamp()
    _write_status(
        status_path,
        {
            "rate_limits": {
                "five_hour": {"used_percentage": "25", "resets_at": str(now_ts - 60)},
                "seven_day": {"used_percentage": "70", "resets_at": str(now_ts + 60)},
            }
        },
    )
    monkeypatch.setattr(rate_limits, "STATUS_FILE", str(status_path))
    monkeypatch.setattr(rate_limits, "LEGACY_STATUS_FILE", str(tmp_path / "missing-legacy.json"))
    monkeypatch.setattr(rate_limits, "TT_STATUS_FILE", str(tmp_path / "missing-tt.json"))

    result = rate_limits.load_rate_limits()

    assert result is not None
    assert result.five_hour_pct == 0.0
    assert result.five_hour_resets_at == int(now_ts - 60)
    assert result.seven_day_pct == 70.0


def test_non_object_status_uses_legacy_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    status = tmp_path / "usage-status.json"
    legacy = tmp_path / "usag-status.json"
    status.write_text("[]", encoding="utf-8")
    _write_status(legacy, {"rate_limits": {"seven_day": {"used_percentage": 42}}})
    monkeypatch.setattr(rate_limits, "STATUS_FILE", str(status))
    monkeypatch.setattr(rate_limits, "LEGACY_STATUS_FILE", str(legacy))
    monkeypatch.setattr(rate_limits, "TT_STATUS_FILE", str(tmp_path / "tt-status.json"))

    result = rate_limits.load_rate_limits()

    assert result is not None
    assert result.seven_day_pct == 42


@pytest.mark.parametrize("snapshot_account", [None, "old", "current"])
def test_account_mismatch_uses_only_verified_cache(
    monkeypatch: pytest.MonkeyPatch, snapshot_account: str | None
) -> None:
    snapshot = claude_usage.UsageSnapshot(88, None, 92, None, "", 1_800_000_000)
    config = claude_usage._ClaudeJson(
        account="current", snapshot=snapshot, snapshot_account=snapshot_account
    )
    monkeypatch.setattr(claude_usage, "_read_claude_json", lambda: config)
    monkeypatch.setattr(rate_limits, "_read_status", lambda: {"_rate_limits_account_uuid": "old"})
    result = rate_limits.load_rate_limits()
    if snapshot_account == "current":
        assert result is not None and result.five_hour_pct == 88
    else:
        assert result is None
