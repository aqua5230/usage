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
from menubar.state import PopoverState, QuotaRowState, format_human_time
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
) -> QuotaRowState:
    event = window.active_event(now, account=account) if window is not None else None
    if event is not None:
        key = "weekly_note_" + event.kind
        time_to_reset = None if row.resets_at is None else row.resets_at - now
        return replace(
            row,
            title_note="",
            title_note_compact="",
            title_note_warning=False,
            title_note_standalone=False,
            reset_note=_t(language, key),
            reset_note_compact=_t(language, key + "_compact"),
            reset_next_text=(
                _t(language, "reset_next", time=format_human_time(time_to_reset, language))
                if time_to_reset is not None and time_to_reset >= 60
                else ""
            ),
        )
    if row.reset_note:
        row = replace(row, reset_note="", reset_note_compact="", reset_next_text="")

    expiries = credits.available(now) if credits is not None else ()
    if not expiries:
        if row.title_note or row.title_note_compact or row.title_note_warning:
            return replace(
                row,
                title_note="",
                title_note_compact="",
                title_note_warning=False,
                title_note_standalone=False,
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
                title_note_standalone=False,
            )
        return row
    if expiring:
        expiry = datetime.fromtimestamp(first)
        date = _t(language, "weekly_note_month_day", month=expiry.month, day=expiry.day)
        return replace(
            row,
            title_note=_t(language, "weekly_note_expiring", date=date),
            # Compact cards only fit a numeric date in every language.
            title_note_compact=_t(
                language, "weekly_note_expiring_compact", date=f"{expiry.month}/{expiry.day}"
            ),
            title_note_warning=True,
            title_note_standalone=True,
        )
    return replace(
        row,
        title_note=_t(language, "weekly_note_credits", n=len(expiries)),
        title_note_compact=_t(language, "weekly_note_credits_compact", n=len(expiries)),
        title_note_warning=False,
        title_note_standalone=True,
    )


def update_codex_rows(
    rows: tuple[QuotaRowState, QuotaRowState],
    language: str,
    *,
    stale: bool,
    notices: reset_notifications.ResetNoticeBatch | None = None,
) -> tuple[QuotaRowState, QuotaRowState]:
    weekly_title = _t(language, "weekly_label")
    session, weekly = rows
    row = weekly if weekly.title == weekly_title else session
    has_weekly = row.title == weekly_title
    windows = early_reset.load_windows()
    previous = windows.get("codex")
    resets_at = row.resets_at if has_weekly else None
    observed_at = time.time()
    force = (
        not stale
        and previous is not None
        and not previous.baseline_pending
        and early_reset.jumped_forward(previous, resets_at, observed_at)
        and observed_at < previous.resets_at - early_reset.JUMP_SECONDS
    )
    reading = codex_reset_credits.load(force=force)
    now = time.time()
    verified = not force or (reading.fresh and reading.current is not None)
    credits = reading.current if verified else None
    account = credits.account_id if credits is not None else None
    credit_used = (
        force
        and verified
        and any(
            abs(use.detected_at - observed_at) <= early_reset.EVENT_SECONDS
            and use.account_id == account
            for use in reading.used
        )
    )
    current = early_reset.observe(
        previous,
        resets_at,
        now,
        account=account,
        stale=stale,
        credit_used=credit_used,
        verified=verified,
        # Codex rows can still come from the previous account's session log.
        pending_on_account_change=True,
    )
    if current is not None and current != previous:
        windows["codex"] = current
        if not early_reset.save_windows(windows) and notices is not None:
            notices.windows_saved = False
    if current is not None and not current.matches_account(account):
        credits = None
    if notices is not None:
        with reset_notifications.ignore_errors("Codex early reset detection"):
            reset_notifications.collect_early_reset(
                notices, "codex", current, row.percent if has_weekly else None, now, account=account
            )
        with reset_notifications.ignore_errors("Codex credit detection"):
            reset_notifications.collect_credit_expiry(notices, credits, now)
    if not has_weekly:
        return rows
    nearly_out = row.percent is not None and row.percent >= CREDIT_NOTE_PERCENT
    noted = note_row(row, current, language, now, credits, account=account, nearly_out=nearly_out)
    return (session, noted) if row is weekly else (noted, weekly)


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
        claude_account = claude.account_uuid or claude.org or claude_account
        weekly = early_reset.observe(
            windows.get("claude"),
            claude.weekly_reset_at,
            now,
            account=claude_account,
            stale=claude.is_stale,
        )
        if weekly is not None:
            windows["claude"] = weekly

    quota = agy_result.quota
    agy_account = quota.account if quota is not None else None
    if quota is not None and state.agy_stale is None:
        for group in quota.groups:
            window = group.weekly
            if (
                group.name in quota.carried_groups
                or group.weekly_fetched_at is not None
                or window is None
                or window.resets_at is None
                or window.remaining_percent >= 100
            ):
                continue
            resets_at = parse_iso8601_utc_or_raise(window.resets_at).timestamp()
            key = _agy_key(group.name)
            weekly = early_reset.observe(windows.get(key), resets_at, now, account=quota.account)
            if weekly is not None:
                windows[key] = weekly

    if windows != original and not early_reset.save_windows(windows) and notices is not None:
        notices.windows_saved = False
    claude_row = note_row(
        state.claude_weekly, windows.get("claude"), state.language, now, account=claude_account
    )
    agy_row = note_row(
        state.agy_weekly,
        windows.get(_agy_key(state.agy_group_name)),
        state.language,
        now,
        account=agy_account,
    )
    _agy_windows = windows
    state.claude_weekly = claude_row
    state.agy_weekly = agy_row
    if notices is None:
        return
    with reset_notifications.ignore_errors("Claude early reset detection"):
        reset_notifications.collect_early_reset(
            notices,
            "claude",
            windows.get("claude"),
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
        if key.startswith("agy:"):
            with reset_notifications.ignore_errors("Antigravity early reset detection"):
                reset_notifications.collect_early_reset(
                    notices, key, weekly, used.get(key), now, account=agy_account
                )


def _agy_key(group_name: str) -> str:
    return f"agy:{group_name}"


def agy_note(
    row: QuotaRowState, group_name: str, language: str, now: float, *, account: str | None
) -> QuotaRowState:
    return note_row(row, _agy_windows.get(_agy_key(group_name)), language, now, account=account)
