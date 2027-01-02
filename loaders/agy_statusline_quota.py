# SPDX-License-Identifier: AGPL-3.0-only
"""Merge observations written by the Antigravity status line."""

from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from datetime import datetime, timedelta

from loaders import agy_quota_probe as probe

_BUCKETS = {
    "gemini": {"gemini-weekly": "weekly", "gemini-5h": "session"},
    "claude-gpt": {"3p-weekly": "weekly", "3p-5h": "session"},
}


def _reset(window: probe.AgyQuotaWindow, observed: datetime) -> datetime | None:
    if window.resets_at:
        return probe._parse_timestamp(window.resets_at)
    if window.resets_in_minutes is not None:
        return observed + timedelta(minutes=window.resets_in_minutes)
    return None


def _window(
    bucket: dict[str, object], period: str, observed: datetime
) -> probe.AgyQuotaWindow | None:
    absolute = probe._bucket_reset_time(bucket)
    seconds = probe._coerce_float(bucket.get("reset_in_seconds"))
    if absolute and probe._parse_timestamp(absolute) is None:
        return None
    if absolute is None and seconds is not None and math.isfinite(seconds):
        try:
            absolute = (observed + timedelta(seconds=seconds)).isoformat()
        except OverflowError:
            return None
    window = probe._bucket_to_window({**bucket, "reset_time": absolute}, observed_at=observed)
    if window is not None and window.resets_at is not None:
        return replace(window, reported_period=period)
    return window


def _accept(
    window: probe.AgyQuotaWindow,
    old: probe.AgyQuotaWindow | None,
    old_reset: datetime | None,
    observed: datetime,
    now: datetime,
) -> bool:
    reset = _reset(window, observed)
    if reset is not None and reset <= now:
        return False
    if old is None or old_reset is None:
        return True
    if reset is None:
        return window.remaining_percent <= old.remaining_percent
    if reset < old_reset:
        return False
    same_reset = (reset - old_reset).total_seconds() <= probe._WEEKLY_RESET_MATCH_TOLERANCE_SECONDS
    return not same_reset or window.remaining_percent <= old.remaining_percent


def _retime(
    window: probe.AgyQuotaWindow | None, cached_at: datetime, observed: datetime
) -> probe.AgyQuotaWindow | None:
    if window is None or window.resets_at is not None or window.resets_in_minutes is None:
        return window
    reset = cached_at + timedelta(minutes=window.resets_in_minutes)
    elapsed = int((observed - cached_at).total_seconds() // 60)
    aged = probe._age_window(window, elapsed)
    assert aged is not None
    return replace(aged, resets_at=reset.isoformat())


def _merge_groups(
    quota: dict[str, object],
    baseline: probe.AgyQuotaResult | None,
    observed: datetime,
    now: datetime,
) -> list[probe.AgyQuotaGroup] | None:
    incoming = {
        group_id: {
            period: _window(bucket, period, observed)
            for key, period in keys.items()
            if isinstance(bucket := quota.get(key), dict) and not probe._bucket_disabled(bucket)
        }
        for group_id, keys in _BUCKETS.items()
    }
    incoming = {group_id: slots for group_id, slots in incoming.items() if slots}
    groups = {group.name: group for group in baseline.groups} if baseline else {}
    cached_at = probe._parse_timestamp(baseline.fetched_at) if baseline else None
    if cached_at is not None:
        groups = {
            name: replace(
                group,
                five_hour=_retime(group.five_hour, cached_at, observed),
                weekly=_retime(group.weekly, cached_at, observed),
            )
            for name, group in groups.items()
        }
    accepted = False
    ordered = []
    for group, slots in zip(probe._assemble_groups(incoming), incoming.values(), strict=True):
        old = groups.pop(group.name, None)
        if old is not None:
            group = old
        for period in ("session", "weekly"):
            window = slots.get(period)
            previous = (
                None if old is None else (old.weekly if period == "weekly" else old.five_hour)
            )
            old_reset = _reset(previous, cached_at) if previous is not None and cached_at else None
            if period == "weekly" and old and old.weekly_resets_at:
                old_reset = probe._parse_timestamp(old.weekly_resets_at)
            if window is None or (
                baseline is not None and not _accept(window, previous, old_reset, observed, now)
            ):
                if old is not None or period not in slots:
                    continue
                window = None
                unknown = group.unknown_periods | {period}
            else:
                accepted = True
                unknown = group.unknown_periods - {period}
            if period == "weekly":
                group = replace(
                    group,
                    weekly=window,
                    weekly_fetched_at=None,
                    weekly_resets_at=None,
                    unknown_periods=unknown,
                )
            else:
                group = replace(group, five_hour=window, unknown_periods=unknown)
        ordered.append(group)
    if not accepted:
        return None
    order = {name: i for i, (_, name, _) in enumerate(probe._GROUP_LAYOUT)}
    return sorted([*ordered, *groups.values()], key=lambda group: order.get(group.name, len(order)))


def merge_snapshot(
    cached: probe.AgyQuotaResult | None, now: datetime
) -> probe.AgyQuotaResult | None:
    try:
        payload = json.loads(probe.STATUSLINE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return cached
    if not isinstance(payload, dict):
        return cached
    quota = payload.get("quota")
    if not isinstance(quota, dict) or not quota:
        return cached
    observed = probe._parse_timestamp(str(payload.get("fetched_at")))
    if observed is None or observed > now + timedelta(minutes=1):
        return cached
    cached_at = probe._parse_timestamp(cached.fetched_at) if cached else None
    if cached_at is not None and observed <= cached_at:
        return cached
    account = payload.get("account")
    if not isinstance(account, str) or not re.fullmatch(r"[0-9a-f]{64}", account):
        account = None
    switched = bool(cached and cached.account and account and cached.account != account)
    baseline = None if switched else cached
    groups = _merge_groups(quota, baseline, observed, now)
    if groups is None and not switched:
        return cached
    return probe.AgyQuotaResult(
        groups=groups or [],
        fetched_at=observed.isoformat(),
        carried_groups=baseline.carried_groups if baseline else frozenset(),
        account=account or (baseline.account if baseline else None),
    )
