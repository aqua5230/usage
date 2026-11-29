from __future__ import annotations

import time

from loaders import claude_usage
from quota import context_fill
from quota.context_fill import context_state
from usage_hooks import usage_statusline

NOW = 1_800_000_000.0


def test_thresholds_track_the_status_line_hook() -> None:
    assert context_fill.HEAVY_CONTEXT_PERCENT == usage_statusline.HEAVY_CONTEXT_PERCENT
    assert context_fill.CONTEXT_STALE_SECONDS == usage_statusline.CONTEXT_BURN_STALE_SECONDS


def test_light_context_shows_tokens_without_warning() -> None:
    state = context_state(25.0, 200_000, NOW - 60, NOW, "en")
    assert state == {"percent": 25.0, "text": "Context 25% · 50k / 200k", "warning": False}


def test_heavy_context_adds_the_clear_nudge() -> None:
    state = context_state(72.4, 200_000, NOW, NOW, "en")
    assert state is not None
    assert state["warning"] is True
    assert state["text"].startswith("Context 72% · 145k / 200k · ")
    assert "/clear" in state["text"]


def test_threshold_is_inclusive() -> None:
    state = context_state(context_fill.HEAVY_CONTEXT_PERCENT, None, NOW, NOW, "en")
    assert state is not None and state["warning"] is True


def test_unknown_window_size_shows_percent_only() -> None:
    state = context_state(10.0, None, NOW, NOW, "en")
    assert state is not None and state["text"] == "Context 10%"


def test_million_token_window_formats_as_m() -> None:
    state = context_state(50.0, 1_000_000, NOW, NOW, "en")
    assert state is not None and state["text"] == "Context 50% · 500k / 1M"


def test_stale_or_missing_data_hides_the_line() -> None:
    assert context_state(None, 200_000, NOW, NOW, "en") is None
    assert context_state(50.0, 200_000, None, NOW, "en") is None
    stale = NOW - context_fill.CONTEXT_STALE_SECONDS - 1
    assert context_state(50.0, 200_000, stale, NOW, "en") is None


def test_every_language_renders_the_line() -> None:
    for language in ("en", "zh-TW", "zh-CN", "ja", "ko"):
        state = context_state(80.0, 200_000, NOW, NOW, language)
        assert state is not None
        assert "/clear" in state["text"] and "{" not in state["text"]


def _hook_payload(**context: object) -> dict[str, object]:
    now = time.time()
    return {
        "rate_limits": {
            "five_hour": {"used_percentage": 10, "resets_at": now + 3600},
            "seven_day": {"used_percentage": 20, "resets_at": now + 86400},
        },
        "context_window": context,
        "_received_at_ts": now,
    }


def test_snapshot_reads_the_hook_context_window() -> None:
    snapshot = claude_usage._build_snapshot(
        _hook_payload(used_percentage=42.5, context_window_size=200000)
    )
    assert snapshot is not None
    assert snapshot.context_percent == 42.5
    assert snapshot.context_window_size == 200000
    assert snapshot.context_observed_at is not None


def test_snapshot_clamps_and_tolerates_bad_values() -> None:
    snapshot = claude_usage._build_snapshot(
        _hook_payload(used_percentage=140, context_window_size="huge")
    )
    assert snapshot is not None
    assert snapshot.context_percent == 100.0
    assert snapshot.context_window_size is None


def test_snapshot_without_context_window_leaves_fields_empty() -> None:
    data = _hook_payload()
    del data["context_window"]
    snapshot = claude_usage._build_snapshot(data)
    assert snapshot is not None
    assert snapshot.context_percent is None
    assert snapshot.context_observed_at is None
