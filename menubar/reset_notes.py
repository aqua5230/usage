# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Observe weekly boundaries on the refresh worker and annotate panel rows."""

from __future__ import annotations

import time
from dataclasses import replace
from datetime import datetime

from loaders import codex_reset_credits
from loaders.claude_usage import UsageSnapshot
from menubar import reset_notifications
from menubar.agy import AgyRefreshResult
from menubar.state import PopoverState, QuotaRowState
from quota import early_reset
from usage_common.i18n import _t
from usage_common.time_utils import parse_iso8601_utc_or_raise

CREDIT_NOTE_PERCENT = 80.0
_agy_windows: dict[str, early_reset.WeeklyWindow] = {}


def note_row(
    row: QuotaRowState,
    window: early_reset.WeeklyWindow | None,
    language: str,
    now: float,
    credits: codex_reset_credits.ResetCredits | None = None,
    *,
    account: str | None = None,
    nearly_out: bool = True,
    resets_at: float | None = None,
    live: bool = False,
) -> QuotaRowState:
    event = (
        window.active_event(now, account=account, resets_at=resets_at, live=live)
        if window is not None
        else None
    )
    if event is not None:
        key = "weekly_note_" + event.kind
        return replace(
            row,
            title_note="",
            title_note_compact="",
            title_note_warning=False,
            reset_note=_t(language, key),
            reset_note_compact=_t(language, key + "_compact"),
        )
    if row.reset_note:
        row = replace(row, reset_note="", reset_note_compact="")

    expiries = credits.available(now) if credits is not None else ()
    if not expiries:
        if row.title_note or row.title_note_compact or row.title_note_warning:
            return replace(
                row,
                title_note="",
                title_note_compact="",
                title_note_warning=False,
            )
        return row
    first = min(expiries)
    expiring = first - now <= reset_notifications.EXPIRY_WARNING_SECONDS
    if not expiring and not nearly_out:
        # An unused reset is only worth a glance when it is about to expire or needed.
        if row.title_note or row.title_note_compact or row.title_note_warning:
            return replace(
                row,
                title_note="",
                title_note_compact="",
                title_note_warning=False,
            )
        return row
    if expiring:
        expiry = datetime.fromtimestamp(first)
        date = _t(language, "weekly_note_month_day", month=expiry.month, day=expiry.day)
        return replace(
            row,
            title_note=_t(language, "weekly_note_expiring", date=date),
            # Half-width cards have no room for the date beside the row's name.
            title_note_compact=_t(language, "weekly_note_credits_compact", n=len(expiries)),
            title_note_warning=True,
        )
    return replace(
        row,
        title_note=_t(language, "weekly_note_credits", n=len(expiries)),
        title_note_compact=_t(language, "weekly_note_credits_compact", n=len(expiries)),
        title_note_warning=False,
    )


def update_codex_rows(
    rows: tuple[QuotaRowState, QuotaRowState],
    language: str,
    *,
    stale: bool,
    notices: reset_notifications.ResetNoticeBatch | None = None,
    reading: codex_reset_credits.CreditReading | None = None,
) -> tuple[QuotaRowState, QuotaRowState]:
    weekly_title = _t(language, "weekly_label")
    session, weekly = rows
    row = weekly if weekly.title == weekly_title else session
    has_weekly = row.title == weekly_title
    windows = early_reset.load_windows()
    limit_id = row.codex_limit_id
    key = "codex" if limit_id == "codex" else f"codex:{limit_id}"
    resets_at = row.resets_at if has_weekly else None
    if resets_at is None:
        # An unavailable row has no pool ID. Keep retrying the last observed pool.
        for pool, window in windows.items():
            if _is_codex_pool(pool) and not window.inactive and window.pending_at is not None:
                key = pool
                limit_id = pool.partition(":")[2] or "codex"
                break
    stored = windows.get(key)
    previous = stored if stored is not None and not stored.inactive else None
    observed_at = time.time()
    pending_at = previous.pending_at if previous is not None else None
    if pending_at is not None and observed_at - pending_at >= early_reset.EVENT_SECONDS:
        assert previous is not None
        previous = replace(previous, baseline_pending=False, pending_at=None)
        pending_at = None
    force = pending_at is not None or (
        not stale
        and previous is not None
        and resets_at is not None
        and resets_at > observed_at
        and (
            resets_at < previous.resets_at
            or (
                not previous.baseline_pending
                and early_reset.jumped_forward(previous, resets_at, observed_at)
                and observed_at < previous.resets_at - early_reset.JUMP_SECONDS
            )
        )
    )
    if reading is None:
        reading = codex_reset_credits.load(force=force)
    now = time.time()
    credits = reading.current if not force or reading.fresh or reading.account_only_fresh else None
    account = credits.account_id if credits is not None else None
    expected_reset = (
        previous.resets_at if previous is not None and pending_at is not None else resets_at
    )
    reported_resets = credits.weekly_resets if credits is not None else None
    reported_reset = reported_resets.get(limit_id) if reported_resets is not None else None
    verified = (
        reading.fresh
        and account is not None
        and credits is not None
        and credits.credits is not None
        and (reported_reset is None or reported_reset == expected_reset)
    )
    if (
        previous is not None
        and previous.account is None
        and account is not None
        and (resets_at != previous.resets_at or pending_at is not None)
    ):
        # The first background lookup cannot identify a different week's log row.
        previous = None
    used_credit = None
    if verified and account is not None:
        credit_time = pending_at if pending_at is not None else observed_at
        consumed = {
            pair
            for pool, window in windows.items()
            if _is_codex_pool(pool)
            for pair in window.consumed_credits
        }
        match = min(
            (
                use
                for use in reading.used
                if use.account_id == account
                and (account, use.id) not in consumed
                and abs(use.detected_at - credit_time) <= early_reset.EVENT_SECONDS
            ),
            key=lambda use: abs(use.detected_at - credit_time),
            default=None,
        )
        if match is not None:
            used_credit = (account, match.id)
    current = early_reset.observe(
        previous,
        resets_at,
        observed_at,
        account=account,
        stale=stale,
        credit_used=used_credit is not None,
        verified=verified,
        # Codex rows can still come from the previous account's session log.
        pending_on_account_change=True,
    )
    if current is not None:
        consumed_credits = stored.consumed_credits if stored is not None else ()
        if (
            used_credit is not None
            and current.event is not None
            and current.event.kind == "credit_used"
            and (previous is None or current.event is not previous.event)
        ):
            consumed_credits = (*consumed_credits, used_credit)
        current = replace(current, consumed_credits=consumed_credits)
    if current is not None and current != stored:
        if previous is None:
            # Switching back also starts with a new baseline for the selected pool.
            for pool, window in windows.items():
                if pool != key and _is_codex_pool(pool):
                    windows[pool] = replace(window, inactive=True)
        windows[key] = current
        if not early_reset.save_windows(windows) and notices is not None:
            notices.windows_saved = False
    if current is not None and not current.matches_account(account):
        credits = None
    if notices is not None:
        with reset_notifications.ignore_errors("Codex early reset detection"):
            reset_notifications.collect_early_reset(
                notices, key, current, row.percent if has_weekly else None, now, account=account
            )
        with reset_notifications.ignore_errors("Codex credit detection"):
            reset_notifications.collect_credit_expiry(notices, credits, now)
    if not has_weekly:
        return rows
    if (
        credits is None
        or account is None
        or resets_at is None
        or credits.weekly_resets is None
        or credits.weekly_resets.get(row.codex_limit_id) != resets_at
    ):
        credits = None
    nearly_out = row.percent is not None and row.percent >= CREDIT_NOTE_PERCENT
    noted = note_row(row, current, language, now, credits, account=account, nearly_out=nearly_out)
    if current is not None and (
        _suppress_restored(stored, current, resets_at, now, account)
        or (stored is None and any(_is_codex_pool(pool) and pool != key for pool in windows))
        or (stored is not None and stored.inactive)
    ):
        noted = replace(noted, suppress_restored=True)
    return (session, noted) if row is weekly else (noted, weekly)


def _is_codex_pool(key: str) -> bool:
    return key == "codex" or key.startswith("codex:")


def _suppress_restored(
    previous: early_reset.WeeklyWindow | None,
    current: early_reset.WeeklyWindow,
    resets_at: float | None,
    now: float,
    account: str | None,
    *,
    live: bool = False,
) -> bool:
    if live:
        if not early_reset.same_window(current, resets_at):
            return False
        # An unconfirmed drop is announced as an early reset once the next reading agrees.
        if current.drop_read_at is not None and current.matches_live_account(account, resets_at):
            return True
        if current.active_event(now, account=account, resets_at=resets_at, live=True) is None:
            return False
        return (
            previous is None
            or early_reset.same_window(previous, current.resets_at)
            or current.event != previous.event
        )
    if current.resets_at != resets_at:
        return False
    if current.baseline_pending or (previous is not None and current.account != previous.account):
        return True
    return current.active_event(now, account=account) is not None and (
        previous is None
        or current.resets_at == previous.resets_at
        or current.event != previous.event
    )


def apply_other_notes(
    state: PopoverState,
    claude: UsageSnapshot | None,
    agy_result: AgyRefreshResult,
    notices: reset_notifications.ResetNoticeBatch | None = None,
    *,
    claude_account: str | None = None,
) -> None:
    global _agy_windows
    now = time.time()
    windows = early_reset.load_windows()
    original = windows.copy()

    if claude is not None:
        claude_account = claude.quota_account or claude_account
        previous = windows.get("claude")
        if previous is not None and previous.account is None and claude_account is not None:
            previous = None
        weekly = early_reset.observe(
            previous,
            claude.weekly_reset_at,
            now,
            account=claude_account,
            stale=claude.is_stale,
        )
        if weekly is not None:
            windows["claude"] = weekly

    quota = agy_result.quota
    agy_account = quota.account if quota is not None else None
    selected_key = _agy_key(state.agy_group_name)
    group_resets: dict[str, float] = {}
    unknown_weekly = {
        _agy_key(group.name)
        for group in (quota.groups if quota is not None else ())
        if "weekly" in group.unknown_periods
    }
    if quota is not None:
        for group in quota.groups:
            key = _agy_key(group.name)
            window = group.weekly
            if (
                group.name in quota.carried_groups
                or group.weekly_fetched_at is not None
                or window is None
                or window.resets_at is None
            ):
                continue
            resets_at = parse_iso8601_utc_or_raise(window.resets_at).timestamp()
            group_resets[key] = resets_at
            if state.agy_stale is not None:
                continue
            previous = windows.get(key)
            if window.remaining_percent >= 100 and (
                previous is None
                or not early_reset.same_window(previous, resets_at)
                or not previous.matches_live_account(agy_account, resets_at)
            ):
                continue
            weekly = early_reset.observe_live(
                previous,
                resets_at,
                100.0 - max(0.0, min(100.0, window.remaining_percent)),
                quota.fetched_at,
                now,
                account=agy_account,
            )
            if weekly is not None:
                windows[key] = weekly

    if windows != original and not early_reset.save_windows(windows) and notices is not None:
        notices.windows_saved = False
    claude_window = windows.get("claude")
    if claude_window is not None and claude_window.account != claude_account:
        claude_window = None
    claude_row = note_row(
        state.claude_weekly, claude_window, state.language, now, account=claude_account
    )
    if claude is not None and claude_window is not None:
        suppressed = _suppress_restored(
            original.get("claude"), claude_window, claude.weekly_reset_at, now, claude_account
        )
        claude_row = replace(claude_row, suppress_restored=suppressed)
    selected_reset = group_resets.get(selected_key)
    agy_window = windows.get(selected_key) if selected_key not in unknown_weekly else None
    agy_row = note_row(
        state.agy_weekly,
        agy_window,
        state.language,
        now,
        account=agy_account,
        resets_at=selected_reset,
        live=True,
    )
    if agy_window is not None:
        suppressed = _suppress_restored(
            original.get(selected_key),
            agy_window,
            selected_reset,
            now,
            agy_account,
            live=True,
        )
        agy_row = replace(agy_row, suppress_restored=suppressed)
    _agy_windows = windows
    state.claude_weekly = claude_row
    state.agy_weekly = agy_row
    if notices is None:
        return
    with reset_notifications.ignore_errors("Claude early reset detection"):
        reset_notifications.collect_early_reset(
            notices,
            "claude",
            claude_window,
            claude_row.percent,
            now,
            account=claude_account,
        )
    used = {
        _agy_key(group.name): 100.0 - max(0.0, min(100.0, group.weekly.remaining_percent))
        for group in (quota.groups if quota is not None else ())
        if group.weekly is not None
    }
    for key, weekly in windows.items():
        if key.startswith("agy:") and key not in unknown_weekly:
            with reset_notifications.ignore_errors("Antigravity early reset detection"):
                reset_notifications.collect_early_reset(
                    notices,
                    key,
                    weekly,
                    used.get(key),
                    now,
                    account=agy_account,
                    resets_at=group_resets.get(key),
                    live=True,
                )


def _agy_key(group_name: str) -> str:
    return f"agy:{group_name}"


def agy_note(
    row: QuotaRowState, group_name: str, language: str, now: float, *, account: str | None
) -> QuotaRowState:
    window = _agy_windows.get(_agy_key(group_name))
    if not row.available:
        return row
    noted = note_row(
        row, window, language, now, account=account, resets_at=row.resets_at, live=True
    )
    if window is not None and _suppress_restored(
        window, window, row.resets_at, now, account, live=True
    ):
        return replace(noted, suppress_restored=True)
    return noted
