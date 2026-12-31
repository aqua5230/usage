# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Detect early resets from successive observations of each weekly window."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Literal

from usage_common.atomic_json import write_atomic_json

STATE_PATH = Path.home() / ".usage" / "early_reset_state.json"
_SCHEMA_VERSION = 1
JUMP_SECONDS = 30 * 60
EVENT_SECONDS = 24 * 3600
type EventKind = Literal["early_reset", "credit_used"]


@dataclass(frozen=True, slots=True)
class ResetEvent:
    kind: EventKind
    detected_at: float


@dataclass(frozen=True, slots=True)
class WeeklyWindow:
    resets_at: float
    event: ResetEvent | None = None
    account: str | None = None
    baseline_pending: bool = False
    inactive: bool = False
    pending_at: float | None = None
    consumed_credits: tuple[tuple[str, str], ...] = ()

    def matches_account(self, account: str | None) -> bool:
        return self.account is None or self.account == account

    def active_event(self, now: float, *, account: str | None = None) -> ResetEvent | None:
        if (
            self.event is not None
            and self.matches_account(account)
            and 0 <= now - self.event.detected_at < EVENT_SECONDS
        ):
            return self.event
        return None


def _is_future(resets_at: float | None, now: float) -> bool:
    return resets_at is not None and isfinite(resets_at) and resets_at > now


def jumped_forward(previous: WeeklyWindow | None, resets_at: float | None, now: float) -> bool:
    return (
        previous is not None
        and resets_at is not None
        and _is_future(resets_at, now)
        and resets_at - previous.resets_at > JUMP_SECONDS
    )


def observe(
    previous: WeeklyWindow | None,
    resets_at: float | None,
    now: float,
    *,
    account: str | None = None,
    stale: bool = False,
    credit_used: bool = False,
    verified: bool = True,
    pending_on_account_change: bool = False,
) -> WeeklyWindow | None:
    if previous is not None and (pending_at := previous.pending_at) is not None:
        if now - pending_at >= EVENT_SECONDS:
            previous = replace(previous, baseline_pending=False, pending_at=None)
        elif account is None or account == previous.account:
            if not verified or account is None:
                return previous
            confirmed = ResetEvent("credit_used" if credit_used else "early_reset", pending_at)
            return replace(previous, event=confirmed, baseline_pending=False, pending_at=None)
    if stale or resets_at is None or not _is_future(resets_at, now):
        return previous
    if previous is None:
        return WeeklyWindow(resets_at, account=account)
    same_account = previous.matches_account(account)
    if account is not None and not same_account:
        return WeeklyWindow(resets_at, account=account, baseline_pending=pending_on_account_change)
    recorded_account = account if account is not None else previous.account
    if resets_at == previous.resets_at:
        return replace(previous, account=recorded_account)
    if previous.baseline_pending:
        return WeeklyWindow(resets_at, account=recorded_account)
    if resets_at < previous.resets_at:
        return previous
    event = previous.event
    if jumped_forward(previous, resets_at, now):
        if now >= previous.resets_at - JUMP_SECONDS:
            # A window that ran its course cannot have reset early.
            return WeeklyWindow(resets_at, event, recorded_account)
        if not verified or not same_account:
            return WeeklyWindow(
                resets_at, account=recorded_account, baseline_pending=True, pending_at=now
            )
        event = ResetEvent("credit_used" if credit_used else "early_reset", now)
    return WeeklyWindow(resets_at, event, recorded_account)


class _UnreadableWindows(dict[str, WeeklyWindow]):
    """Keep observations usable in memory after a failed state read."""


def load_windows() -> dict[str, WeeklyWindow]:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, RecursionError):
        return {}
    except OSError:
        return _UnreadableWindows()
    if not isinstance(data, dict):
        return {}
    version = data.get("schema_version")
    if type(version) is not int or version != _SCHEMA_VERSION:
        return {}
    raw_windows = data.get("windows")
    if not isinstance(raw_windows, dict):
        return {}
    windows = {}
    for key, raw in raw_windows.items():
        if not isinstance(raw, dict):
            continue
        resets_at = _epoch(raw.get("resets_at"))
        baseline_pending = raw.get("baseline_pending")
        if resets_at is None or not isinstance(baseline_pending, bool):
            continue
        event = None
        raw_event = raw.get("event")
        if isinstance(raw_event, dict):
            kind = raw_event.get("kind")
            detected_at = _epoch(raw_event.get("detected_at"))
            if kind in ("early_reset", "credit_used") and detected_at is not None:
                event = ResetEvent(kind, detected_at)
        account = raw.get("account")
        consumed = raw.get("consumed_credits", [])
        windows[key] = WeeklyWindow(
            resets_at,
            event,
            account if isinstance(account, str) else None,
            baseline_pending,
            raw.get("inactive") is True,
            _epoch(raw.get("pending_at")),
            tuple(
                (pair[0], pair[1])
                for pair in consumed
                if isinstance(pair, list)
                and len(pair) == 2
                and isinstance(pair[0], str)
                and isinstance(pair[1], str)
            )
            if isinstance(consumed, list)
            else (),
        )
    return windows


def _epoch(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 < value <= 253402214399 else None


def save_windows(windows: dict[str, WeeklyWindow]) -> bool:
    if isinstance(windows, _UnreadableWindows):
        return False
    return write_atomic_json(
        STATE_PATH,
        {
            "schema_version": _SCHEMA_VERSION,
            "windows": {key: asdict(window) for key, window in windows.items()},
        },
    )
