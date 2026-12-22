# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

import quota.usage_rate as usage_rate
from loaders import agy_loader
from loaders.history_loader import UsageEntry

START_TIME = datetime(2026, 1, 1, tzinfo=UTC)


def _entry(
    input_tokens: int,
    *,
    timestamp: datetime = START_TIME,
    cache_creation_tokens: int = 0,
) -> UsageEntry:
    return UsageEntry(
        timestamp=timestamp,
        session_id="session",
        message_id="message",
        request_id="request",
        model="claude-sonnet",
        input_tokens=input_tokens,
        output_tokens=0,
        cache_creation_tokens=cache_creation_tokens,
        cache_read_tokens=0,
        cost_usd=None,
        project="project",
    )


def _freeze_utc_now(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(usage_rate, "_utc_now", lambda: now)


def test_group_returns_forced_group() -> None:
    assert usage_rate.UsageRateTracker(forced_group=2).group() == 2


def test_group_returns_idle_for_mock() -> None:
    assert usage_rate.UsageRateTracker(mock=True).group() == 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0", 0),
        ("3", 3),
        ("bad", 0),
        ("4", 0),
        ("-1", 0),
    ],
)
def test_group_reads_force_group_env(
    monkeypatch: pytest.MonkeyPatch,
    value: str,
    expected: int,
) -> None:
    monkeypatch.setenv("USAGE_FORCE_GROUP", value)
    tracker = usage_rate.UsageRateTracker(load=lambda hours_back: [])

    assert tracker.group() == expected


@pytest.mark.parametrize(
    ("rate", "expected_group"),
    [(1, 1), (2_499, 1), (2_500, 2), (5_999, 2), (6_000, 3)],
)
def test_group_uses_fixed_limits_without_history(
    monkeypatch: pytest.MonkeyPatch, rate: int, expected_group: int
) -> None:
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))
    entries = [_entry(rate * 15)]

    assert usage_rate.UsageRateTracker(load=lambda hours_back: entries).group() == expected_group


def test_group_counts_cache_creation_but_not_cache_reads(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))
    read = replace(_entry(0), cache_read_tokens=5_000_000)
    created = _entry(0, cache_creation_tokens=2_500 * 15)

    assert usage_rate.UsageRateTracker(load=lambda hours_back: [read]).group() == 0
    assert usage_rate.UsageRateTracker(load=lambda hours_back: [read, created]).group() == 2


def test_group_is_idle_fifteen_minutes_after_usage_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    entries = [_entry(1_000_000)]
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=14))
    assert usage_rate.UsageRateTracker(load=lambda hours_back: entries).group() == 3

    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=16))
    assert usage_rate.UsageRateTracker(load=lambda hours_back: entries).group() == 0


def test_group_does_not_overrate_the_start_of_a_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two minutes in, a typical slot's worth of tokens is still typical, not Heavy."""
    history = _slots([rate * 100 for rate in range(1, 101)])
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=2))
    entries = [*history, _entry(4_000 * 15)]

    assert usage_rate.UsageRateTracker(load=lambda hours_back: entries).group() == 1


def test_group_levels_follow_the_users_own_history(monkeypatch: pytest.MonkeyPatch) -> None:
    history = _slots([rate * 1_000 for rate in range(1, 101)])
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))

    def group(rate: int) -> int:
        entries = [*history, _entry(rate * 15)]
        return usage_rate.UsageRateTracker(load=lambda hours_back: entries).group()

    # 30,000/min is Heavy on the fixed limits.
    assert [group(rate) for rate in (30_000, 70_000, 99_000)] == [1, 2, 3]


def test_group_counts_every_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))
    loaders = {
        name: getattr(usage_rate, f"{name}_loader")
        for name in ("history", "codex", "grok", "muse", "agy")
    }
    for active in loaders:
        for name, module in loaders.items():
            entries = [_entry(6_000 * 15)] if name == active else []
            monkeypatch.setattr(module, "load_entries", lambda hours_back, found=entries: found)
        assert usage_rate.UsageRateTracker().group() == 3, active


def test_group_survives_one_unreadable_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))

    def broken(hours_back: int) -> list[UsageEntry]:
        raise OSError("locked")

    monkeypatch.setattr(agy_loader, "load_entries", broken)

    assert usage_rate.UsageRateTracker().group([_entry(6_000 * 15)]) == 3


def test_group_reuses_loaded_history_and_adds_antigravity(monkeypatch: pytest.MonkeyPatch) -> None:
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))
    monkeypatch.setattr(agy_loader, "load_entries", lambda hours_back: [_entry(3_000 * 15)])
    tracker = usage_rate.UsageRateTracker(
        load=lambda hours_back: pytest.fail("loaded history must be reused")
    )

    assert tracker.group([]) == 2
    # New history counts at once instead of waiting for the 30-second cache.
    assert tracker.group([_entry(3_000 * 15)]) == 3


def test_group_caches_level_and_baseline(monkeypatch: pytest.MonkeyPatch) -> None:
    loads: list[int] = []

    def load(hours_back: int) -> list[UsageEntry]:
        loads.append(hours_back)
        return [_entry(2_500)]

    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))
    tracker = usage_rate.UsageRateTracker(load=load)
    assert tracker.group() == tracker.group() == 1
    assert loads == [1, usage_rate.BASELINE_HOURS]

    tracker._cache_expires_at = 0.0
    tracker.group()
    assert loads == [1, usage_rate.BASELINE_HOURS, 1]


def test_baseline_ignores_history_older_than_thirty_days(monkeypatch: pytest.MonkeyPatch) -> None:
    old = [
        replace(entry, timestamp=entry.timestamp - timedelta(days=40))
        for entry in _slots([100_000] * 100)
    ]
    _freeze_utc_now(monkeypatch, START_TIME + timedelta(minutes=5))

    assert usage_rate.UsageRateTracker().group([*old, _entry(6_000 * 15)]) == 3


def _slots(rates: list[int]) -> list[UsageEntry]:
    return [
        _entry(rate * 15, timestamp=START_TIME - timedelta(minutes=15 * (index + 1)))
        for index, rate in enumerate(rates)
    ]


def test_baseline_uses_own_percentiles() -> None:
    assert usage_rate.baseline_thresholds(_slots(list(range(1, 101)))) == (50.5, 90.1)


def test_baseline_sums_a_slot_and_skips_empty_ones() -> None:
    entries = [
        *_slots([100] * 95),
        _entry(750),
        _entry(750, timestamp=START_TIME + timedelta(minutes=14)),
        _entry(0, timestamp=START_TIME + timedelta(minutes=15)),
    ]

    assert usage_rate.baseline_thresholds(entries) == (100.0, 100.0)


def test_baseline_falls_back_without_enough_history() -> None:
    assert usage_rate.baseline_thresholds(_slots([10_000] * 95)) == (2500.0, 6000.0)


def test_group_uses_one_clock_read_and_excludes_future_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock_reads = 0

    def now() -> datetime:
        nonlocal clock_reads
        clock_reads += 1
        return START_TIME

    monkeypatch.setattr(usage_rate, "_utc_now", now)
    allowed = _entry(15_000, timestamp=START_TIME + timedelta(seconds=60))
    future = _entry(150_000, timestamp=START_TIME + timedelta(seconds=61))

    def thresholds(entries: Iterable[usage_rate.RateEntry]) -> tuple[float, float]:
        assert list(entries) == [allowed]
        return 2500, 6000

    monkeypatch.setattr(usage_rate, "baseline_thresholds", thresholds)
    assert usage_rate.UsageRateTracker(load=lambda _: [allowed, future]).group() == 1
    assert clock_reads == 1
