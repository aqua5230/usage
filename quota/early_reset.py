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
# The same weekly window can be reported a few seconds apart.
SAME_WINDOW_SECONDS = 2 * 60
# Use within one window only grows, but Antigravity sometimes gives back a few points.
DROP_POINTS = 10.0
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
    used_pct: float | None = None
    # When the reading was fetched that first showed much less use in the same window.
    drop_read_at: str | None = None

    def matches_account(self, account: str | None) -> bool:
        return self.account is None or self.account == account

    def matches_live_account(self, account: str | None, resets_at: float | None) -> bool:
        if self.account is not None and account is not None:
            return self.account == account
        return same_window(self, resets_at)

    def active_event(
        self,
        now: float,
        *,
        account: str | None = None,
        resets_at: float | None = None,
        live: bool = False,
    ) -> ResetEvent | None:
        matched = (
            self.matches_live_account(account, resets_at) if live else self.matches_account(account)
        )
        if self.event is not None and matched and 0 <= now - self.event.detected_at < EVENT_SECONDS:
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


def same_window(previous: WeeklyWindow | None, resets_at: float | None) -> bool:
    return (
        previous is not None
        and resets_at is not None
        and abs(resets_at - previous.resets_at) <= SAME_WINDOW_SECONDS
    )


def observe_live(
    previous: WeeklyWindow | None,
    resets_at: float,
    used_pct: float,
    read_at: str,
    now: float,
    *,
    account: str | None = None,
) -> WeeklyWindow | None:
    """Observe a source that always reports the current window together with its use.

    Google can hand the quota back without moving the reset time, so a large drop in use
    within one window is an early reset too, once a second reading agrees.
    """
    if not _is_future(resets_at, now):
        return previous
    if previous is None:
        return WeeklyWindow(resets_at, account=account, used_pct=used_pct)
    # Live sources never use deferred credit-check baselines; ignore legacy pending_at.
    previous = replace(previous, baseline_pending=False, pending_at=None)
    if not previous.matches_live_account(account, resets_at):
        return WeeklyWindow(resets_at, account=account, used_pct=used_pct)
    if same_window(previous, resets_at):
        current = replace(
            previous,
            resets_at=resets_at,
            account=account if account is not None else previous.account,
        )
        if previous.used_pct is None or previous.used_pct - used_pct < DROP_POINTS:
            return replace(current, used_pct=used_pct, drop_read_at=None)
        if previous.drop_read_at is None or previous.drop_read_at == read_at:
            return replace(current, drop_read_at=read_at)
        event = ResetEvent("early_reset", now)
        return replace(current, event=event, used_pct=used_pct, drop_read_at=None)
    current_window = observe(previous, resets_at, now, account=account)
    if current_window is None or not same_window(current_window, resets_at):
        return current_window
    return replace(current_window, used_pct=used_pct, drop_read_at=None)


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
        drop_read_at = raw.get("drop_read_at")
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
            _percent(raw.get("used_pct")),
            drop_read_at if isinstance(drop_read_at, str) else None,
        )
    return windows


def _epoch(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 < value <= 253402214399 else None


def _percent(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if 0 <= value <= 100 else None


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
