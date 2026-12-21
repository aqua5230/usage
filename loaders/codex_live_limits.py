# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Validate app-server quota and prefer it when it supersedes local logs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, TypedDict, TypeGuard

from usage_common.time_utils import parse_optional_iso8601_utc

if TYPE_CHECKING:
    from loaders.codex_loader import CodexRateLimits

MAX_TIMESTAMP = 253402214399  # Last UTC day supported with room for local offsets.
_MAX_WINDOW_MINUTES = 366 * 24 * 60


class LiveWindow(TypedDict):
    usedPercent: float
    windowDurationMins: int
    resetsAt: int


class LiveCredits(TypedDict):
    hasCredits: bool
    unlimited: bool
    balance: str | None


class LiveLimits(TypedDict):
    primary: LiveWindow | None
    secondary: LiveWindow | None
    credits: LiveCredits | None


def valid_timestamp(value: object) -> TypeGuard[int | float]:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and 0 <= value <= MAX_TIMESTAMP
    )


def _window(raw: object) -> LiveWindow | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid live window")
    percent = raw.get("usedPercent")
    minutes = raw.get("windowDurationMins")
    reset = raw.get("resetsAt")
    if (
        not isinstance(percent, (int, float))
        or isinstance(percent, bool)
        or not 0 <= percent <= 100
        or type(minutes) is not int
        or not 0 < minutes <= _MAX_WINDOW_MINUTES
        or not valid_timestamp(reset)
        or type(reset) is not int
    ):
        raise ValueError("invalid live window")
    return LiveWindow(usedPercent=percent, windowDurationMins=minutes, resetsAt=reset)


def _credits(raw: object) -> LiveCredits | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("invalid live credits")
    has_credits, unlimited, balance = (
        raw.get("hasCredits"),
        raw.get("unlimited"),
        raw.get("balance"),
    )
    if (
        type(has_credits) is not bool
        or type(unlimited) is not bool
        or (
            balance is not None
            and (not isinstance(balance, str) or not 0 <= float(balance) < float("inf"))
        )
    ):
        raise ValueError("invalid live credits")
    return LiveCredits(hasCredits=has_credits, unlimited=unlimited, balance=balance)


def parse_live_limits(raw: object) -> dict[str, LiveLimits]:
    if not isinstance(raw, dict):
        return {}
    limits = {}
    for limit_id, snapshot in raw.items():
        if not isinstance(limit_id, str) or not limit_id or not isinstance(snapshot, dict):
            continue
        try:
            primary = _window(snapshot.get("primary"))
            secondary = _window(snapshot.get("secondary"))
            credits = _credits(snapshot.get("credits"))
        except ValueError:
            continue
        if primary is not None or secondary is not None:
            limits[limit_id] = LiveLimits(primary=primary, secondary=secondary, credits=credits)
    return limits


def response_limits(result: dict[str, object]) -> dict[str, object]:
    by_limit = result.get("rateLimitsByLimitId")
    limits = by_limit.copy() if isinstance(by_limit, dict) else {}
    general = result.get("rateLimits")
    if isinstance(general, dict):
        limit_id = general.get("limitId")
        limits.setdefault(limit_id if isinstance(limit_id, str) and limit_id else "codex", general)
    return limits


def prefer_live(local: CodexRateLimits | None) -> CodexRateLimits | None:
    from loaders.codex_loader import _build_rate_limits
    from loaders.codex_reset_credits import read_cached_live

    limit_id = (local.limit_id if local is not None else "") or "codex"
    cached = read_cached_live(limit_id)
    if cached is None:
        return local
    fetched_at, snapshot = cached
    updated_at = datetime.fromtimestamp(fetched_at, UTC)
    if local is not None:
        local_at = parse_optional_iso8601_utc(local.updated_at)
        rejected_at = parse_optional_iso8601_utc(local.limit_reached_at)
        if any(at is not None and at >= updated_at for at in (local_at, rejected_at)):
            return local
    primary, secondary, credits = snapshot["primary"], snapshot["secondary"], snapshot["credits"]
    live = _build_rate_limits(
        primary_pct=primary["usedPercent"] if primary else None,
        primary_reset=primary["resetsAt"] if primary else None,
        primary_window_minutes=primary["windowDurationMins"] if primary else None,
        secondary_pct=secondary["usedPercent"] if secondary else None,
        secondary_reset=secondary["resetsAt"] if secondary else None,
        secondary_window_minutes=secondary["windowDurationMins"] if secondary else None,
        has_credits=credits["hasCredits"] if credits else False,
        credit_balance=credits["balance"] if credits else None,
        credits_unlimited=credits["unlimited"] if credits else False,
        model=(local.model if local is not None else None) or "unknown",
        updated_at=updated_at,
        limit_id=limit_id,
    )
    return live if live is not None else local
