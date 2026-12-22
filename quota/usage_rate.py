# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import logging
import os
import statistics
import time
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta, timezone
from typing import Protocol

from loaders import agy_loader, codex_loader, grok_loader, history_loader, muse_loader

logger = logging.getLogger(__name__)

# Fallback until there is enough history to compare against.
BURN_RATE_THRESH_ACTIVE = 2500.0  # tokens/min
BURN_RATE_THRESH_HEAVY = 6000.0

# The last 15 minutes are compared with the user's own 15-minute slots that had
# any usage in the last 30 days: below p50 is Normal, p50-p90 Active, p90 and up
# Heavy. No usage in the window is Idle. Both sides must cover the same length of
# time: averaging a session's first minutes against full hours made nearly half
# of every first half hour Heavy.
WINDOW_MINUTES = 15
BASELINE_HOURS = 30 * 24
BASELINE_MIN_SLOTS = 24 * 60 // WINDOW_MINUTES
BASELINE_TTL_SECONDS = 3600

GROUP_NAMES = ["Idle", "Normal", "Active", "Heavy"]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017 - keep timezone.utc explicit.


class RateEntry(Protocol):
    @property
    def timestamp(self) -> datetime: ...

    @property
    def active_tokens(self) -> int: ...


def _load(name: str, load: Callable[[int], Iterable[RateEntry]], hours: int) -> list[RateEntry]:
    try:
        return list(load(hours))
    except Exception:
        # One unreadable tool must not hide what the others are doing.
        logger.debug("rate: %s usage load failed", name, exc_info=True)
        return []


def _load_agy(hours_back: int) -> list[RateEntry]:
    return _load("agy", agy_loader.load_entries, hours_back)


def _load_all(hours_back: int) -> list[RateEntry]:
    return [
        *_load("claude", history_loader.load_entries, hours_back),
        *_load("codex", codex_loader.load_entries, hours_back),
        *_load("grok", grok_loader.load_entries, hours_back),
        *_load("muse", muse_loader.load_entries, hours_back),
        *_load_agy(hours_back),
    ]


def baseline_thresholds(entries: Iterable[RateEntry]) -> tuple[float, float]:
    tokens_by_slot: dict[int, int] = {}
    for entry in entries:
        slot = int(entry.timestamp.timestamp() // (WINDOW_MINUTES * 60))
        tokens_by_slot[slot] = tokens_by_slot.get(slot, 0) + entry.active_tokens
    rates = [tokens / WINDOW_MINUTES for tokens in tokens_by_slot.values() if tokens > 0]
    if len(rates) < BASELINE_MIN_SLOTS:
        return BURN_RATE_THRESH_ACTIVE, BURN_RATE_THRESH_HEAVY
    cuts = statistics.quantiles(rates, n=100, method="inclusive")
    return cuts[49], cuts[89]


class UsageRateTracker:
    def __init__(
        self,
        forced_group: int | None = None,
        mock: bool = False,
        load: Callable[[int], Iterable[RateEntry]] = _load_all,
    ) -> None:
        self.forced_group = forced_group
        self.mock = mock
        self._load = load
        self._cached_group: int | None = None
        self._cache_expires_at = 0.0
        self._thresholds: tuple[float, float] | None = None
        self._thresholds_expire_at = 0.0

    def group(self, history: Iterable[RateEntry] | None = None) -> int:
        """Return the current level, an index into GROUP_NAMES.

        ``history`` is the app's already loaded usage, which holds every tool but
        Antigravity; passing it saves reading the same files again.
        """
        forced_group = self._forced_group()
        if forced_group is not None:
            return forced_group
        if self.mock:
            return 0

        now = time.monotonic()
        if history is None and self._cached_group is not None and now < self._cache_expires_at:
            return self._cached_group

        utc_now = _utc_now()
        window_start = utc_now - timedelta(minutes=WINDOW_MINUTES)
        latest = utc_now + timedelta(seconds=60)
        tokens = sum(
            entry.active_tokens
            for entry in self._entries(1, history)
            if window_start <= entry.timestamp <= latest
        )
        if tokens <= 0:
            result = 0
        else:
            active, heavy = self._baseline(history, utc_now, latest)
            rate = tokens / WINDOW_MINUTES
            result = 1 + (rate >= active) + (rate >= heavy)

        self._cached_group = result
        self._cache_expires_at = time.monotonic() + 30
        return result

    def _entries(self, hours_back: int, history: Iterable[RateEntry] | None) -> Iterable[RateEntry]:
        if history is None:
            return self._load(hours_back)
        return [*history, *_load_agy(hours_back)]

    def _baseline(
        self, history: Iterable[RateEntry] | None, utc_now: datetime, latest: datetime
    ) -> tuple[float, float]:
        now = time.monotonic()
        if self._thresholds is None or now >= self._thresholds_expire_at:
            cutoff = utc_now - timedelta(hours=BASELINE_HOURS)
            self._thresholds = baseline_thresholds(
                entry
                for entry in self._entries(BASELINE_HOURS, history)
                if cutoff <= entry.timestamp <= latest
            )
            self._thresholds_expire_at = now + BASELINE_TTL_SECONDS
        return self._thresholds

    def _forced_group(self) -> int | None:
        if self.forced_group is not None:
            return self.forced_group

        raw_value = os.environ.get("USAGE_FORCE_GROUP")
        if raw_value is None:
            return None

        try:
            group = int(raw_value)
        except ValueError:
            return None

        if 0 <= group < len(GROUP_NAMES):
            return group
        return None
