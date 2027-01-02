"""Muse consumers read synthetic quota snapshots without scheduling a probe."""

from __future__ import annotations

import ast
import json
import sys
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Any

import pytest

from loaders import muse_quota_probe as probe
from quota import status_payload


@pytest.fixture
def muse_cache(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    data = {
        "checked_at": 1_000_000.5,
        "window": {"used_percent": 82.5, "resets_at": 1_003_600.75},
        "weekly": {"used_percent": 96, "resets_at": 1_604_800},
    }
    probe.CACHE_PATH.write_text(json.dumps(data))

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("Muse status must never schedule or run a probe")

    monkeypatch.setattr(probe, "load_quota_snapshot", forbidden)
    monkeypatch.setattr(probe, "_probe_worker", forbidden)
    monkeypatch.setattr(probe, "find_muse", forbidden)
    return data


def test_status_muse_snapshot_only(muse_cache: dict[str, Any]) -> None:
    status = status_payload._status_muse(1_000_100)
    assert status == {
        "available": True,
        "five_hour": {
            "used_percent": 82.5,
            "resets_at": 1_003_600,
            "resets_in_seconds": 3500,
        },
        "seven_day": {
            "used_percent": 96.0,
            "resets_at": 1_604_800,
            "resets_in_seconds": 604700,
        },
        "updated_at": "1970-01-12T13:46:40.500000Z",
        "age_seconds": 100,
    }
    assert status_payload._status_muse(2_000_000)["five_hour"]["resets_in_seconds"] == 0
    assert status_payload._status_payload()["agents"]["muse"]["available"] is True


@pytest.mark.parametrize("contents", [None, "broken", "{}", '{"checked_at":true}'])
def test_status_muse_missing_invalid(contents: str | None) -> None:
    if contents is not None:
        probe.CACHE_PATH.write_text(contents)
    assert status_payload._status_muse(100) == status_payload._status_agent(None, 100)


@pytest.mark.parametrize("failure", [OSError, ValueError, OverflowError])
def test_status_muse_error(monkeypatch: pytest.MonkeyPatch, failure: type[Exception]) -> None:
    def fail() -> Any:
        raise failure("synthetic failure")

    monkeypatch.setattr(probe, "read_cache", fail)
    assert status_payload._status_muse(100)["reason"] == "error"


def test_dashboard_muse_quota(muse_cache: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> FrozenDatetime:
            return cls.fromtimestamp(1_000_000, tz)

    monkeypatch.setattr(status_payload, "datetime", FrozenDatetime)
    limits = status_payload.RATE_LIMIT_LOADERS["muse"]()
    assert limits is not None
    assert limits.five_hour_pct == 82.5
    assert limits.seven_day_pct == 96
    assert limits.five_hour_resets_at == 1_003_600


def test_quota_hook_python39() -> None:
    source = Path("usage_hooks/usage_quota_aware.py").read_text(encoding="utf-8")
    ast.parse(source, feature_version=(3, 9))
    assert "timezone.utc" in source


@pytest.mark.skipif(sys.platform != "darwin", reason="make_panel_demo imports PyObjC")
def test_demo_shows_only_three_tools() -> None:
    import runpy

    demo = runpy.run_path("scripts/make_panel_demo.py")
    state = demo["_demo_state"]("en")
    assert state.hide_agy is False
    assert state.hide_grok is True
    assert state.hide_muse is True


def test_status_muse_uses_observation_time(muse_cache: dict[str, Any]) -> None:
    probe.CACHE_PATH.write_text(json.dumps({**muse_cache, "observed_at": 993_600.5}))
    status = status_payload._status_muse(1_000_100)
    assert status["updated_at"] == "1970-01-12T12:00:00.500000Z"
    assert status["age_seconds"] == 6500
    limits = status_payload._load_muse_rate_limits()
    assert limits is not None
    assert limits.updated_at == "1970-01-12T12:00:00.500000Z"
