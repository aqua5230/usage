# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Background-safe Antigravity quota projection for the menu-bar panel."""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from typing import cast

import quota.burn_rate as burn_rate
from loaders import agy_desktop_quota
from loaders.agy_quota_probe import (
    AgyQuotaGroup,
    AgyQuotaResult,
    AgyQuotaWindow,
    auth_expired,
    load_quota,
    not_signed_in,
)
from loaders.agy_quota_probe import (
    find_agy as find_agy,
)
from menubar.prefs import _agy_quota_group
from menubar.state import (
    AGY_COLOR,
    SESSION_WINDOW_SECONDS,
    AgyStaleState,
    PopoverState,
    QuotaRowState,
    _bar_color,
    _format_percent,
    format_human_time,
)
from quota.burn_rate import (
    WARNING_PERCENT_FLOOR,
    WEEKLY_WINDOW_SECONDS,
    BurnRateTracker,
    assess_weekly_quota,
)
from usage_common.i18n import _t
from usage_common.time_utils import parse_iso8601_utc_or_raise, parse_optional_iso8601_utc

AGY_STALE_SECONDS = 20 * 60
AGY_SESSION_FORECAST_MIN_SPAN_SECONDS = 15 * 60
AGY_WEEKLY_FORECAST_MIN_SPAN_SECONDS = 30 * 60
AGY_WEEKLY_WARNING_MAX_SECONDS = 24 * 3600
_last_quota: AgyQuotaResult | None = None
_tracked_group: str | None = None  # the group the burn-rate trackers hold samples for


@dataclass(slots=True)
class _AgyQuotaRow(QuotaRowState):
    carried: bool = False


@dataclass(frozen=True, slots=True)
class AgyQuotaProjection:
    """Panel-ready data for Antigravity's Gemini group by default."""

    group_name: str
    session: QuotaRowState
    weekly: QuotaRowState
    stale: AgyStaleState | None
    five_hour: AgyQuotaWindow | None
    group_switchable: bool = False
    weekly_only: bool = False
    gemini_five_hour: AgyQuotaWindow | None = None
    gemini_weekly: AgyQuotaWindow | None = None


@dataclass(frozen=True, slots=True)
class AgyRefreshResult:
    """One background probe/load outcome, including card visibility."""

    projection: AgyQuotaProjection | None
    hide_agy: bool
    quota: AgyQuotaResult | None = None


def project_quota(
    quota: AgyQuotaResult | None,
    language: str,
    now: float | None = None,
    burn_rate_trackers: dict[str, BurnRateTracker] | None = None,
    group_preference: str = "gemini",
) -> AgyQuotaProjection | None:
    """Select and convert the preferred quota group without I/O."""
    if quota is None or not quota.groups:
        return None
    selected = _select_group(quota, group_preference)
    current_time = time.time() if now is None else now
    age_minutes = _cache_age_minutes(quota.fetched_at, current_time)
    stale = _stale_state(quota.fetched_at, current_time, language)
    weekly_stale = _stale_state(
        selected.weekly_fetched_at or quota.fetched_at,
        current_time,
        language,
        force=selected.weekly_fetched_at is not None,
    )
    session_forecast: float | None = None
    weekly_forecast: float | None = None
    if stale is None and burn_rate_trackers is not None:
        try:
            sample_ts = parse_iso8601_utc_or_raise(quota.fetched_at).timestamp()
        except (TypeError, ValueError):
            pass
        else:
            global _tracked_group
            if selected.name != _tracked_group:
                # Another pool's samples would read as a sudden burn (e.g. after Argon merged
                # into the Gemini pool and an "argon" preference fell back to Gemini).
                burn_rate_trackers["agy_session"] = BurnRateTracker()
                burn_rate_trackers["agy_weekly"] = BurnRateTracker()
                _tracked_group = selected.name
            session_tracker = burn_rate_trackers["agy_session"]
            weekly_tracker = burn_rate_trackers["agy_weekly"]
            if selected.five_hour is not None and (
                session_tracker.last_timestamp is None or sample_ts > session_tracker.last_timestamp
            ):
                session_tracker.record(sample_ts, 100.0 - _remaining_percent(selected.five_hour))
            if (
                weekly_stale is None
                and selected.weekly is not None
                and (
                    weekly_tracker.last_timestamp is None
                    or sample_ts > weekly_tracker.last_timestamp
                )
            ):
                weekly_tracker.record(sample_ts, 100.0 - _remaining_percent(selected.weekly))
            # agy samples arrive every 5 minutes, so the default 10-minute window
            # cannot collect MIN_FORECAST_SAMPLES; this wider window reacts more slowly.
            session_forecast = session_tracker.forecast_seconds(
                window_seconds=burn_rate.ROLLING_WINDOW_SECONDS,
                min_span_seconds=AGY_SESSION_FORECAST_MIN_SPAN_SECONDS,
            )
            if weekly_stale is None:
                weekly_forecast = weekly_tracker.forecast_seconds(
                    window_seconds=burn_rate.ROLLING_WINDOW_SECONDS,
                    min_span_seconds=AGY_WEEKLY_FORECAST_MIN_SPAN_SECONDS,
                )
    session = _window_row(
        _t(language, "session_label"),
        selected.five_hour,
        language,
        age_minutes,
        forecast_seconds=session_forecast,
        now=current_time,
    )
    weekly = _window_row(
        _t(language, "weekly_label"),
        selected.weekly,
        language,
        age_minutes,
        absolute_reset=selected.weekly_resets_at,
        forecast_seconds=weekly_forecast,
        warning_max_seconds=AGY_WEEKLY_WARNING_MAX_SECONDS,
        window_seconds=WEEKLY_WINDOW_SECONDS,
        now=current_time,
    )
    if selected.weekly_fetched_at is not None and weekly_stale is not None:
        weekly = replace(
            weekly,
            carried=True,
            reset_text=f"{weekly.reset_text} · {weekly_stale['ageText']}",
        )
    # Google pauses the 5-hour bucket once the weekly one is spent; showing it
    # as "full" reads as usable, so say it is paused instead.
    if (
        "session" not in selected.unknown_periods
        and selected.weekly is not None
        and _remaining_percent(selected.weekly) == 0.0
        and not weekly.reset_done
    ):
        session = replace(
            session,
            paused_by_weekly=True,
            percent_text=_t(language, "agy_session_paused"),
            reset_text=_t(language, "agy_session_paused_detail"),
        )
    if _matches_group(selected.name, "argon"):
        session = replace(
            session,
            percent_text="--",
            reset_text=_t(language, "agy_argon_weekly_only"),
        )
    return AgyQuotaProjection(
        group_name=selected.name,
        group_switchable=len(quota.groups) >= 2,
        weekly_only=_matches_group(selected.name, "argon"),
        session=session,
        weekly=weekly,
        stale=stale,
        five_hour=selected.five_hour,
        gemini_five_hour=next(
            (group.five_hour for group in quota.groups if _matches_group(group.name, "gemini")),
            None,
        ),
        gemini_weekly=next(
            (group.weekly for group in quota.groups if _matches_group(group.name, "gemini")),
            None,
        ),
    )


def _select_group(quota: AgyQuotaResult, preference: str) -> AgyQuotaGroup:
    for key in (preference, "gemini"):
        group = next((group for group in quota.groups if _matches_group(group.name, key)), None)
        if group is not None:
            return group
    fallback_groups = [group for group in quota.groups if not _matches_group(group.name, "argon")]
    return min(fallback_groups or quota.groups, key=_group_remaining_percent)


def reselect_refresh_group(
    state: PopoverState, burn_rate_trackers: dict[str, BurnRateTracker]
) -> None:
    """Apply the current group preference to the snapshot returned by the worker."""
    quota = state.agy_quota
    if quota is None or not quota.groups:
        return
    preference = _agy_quota_group()
    if _select_group(quota, preference).name == state.agy_group_name:
        return
    now = time.time()
    projection = project_quota(quota, state.language, now, burn_rate_trackers, preference)
    assert projection is not None
    from menubar.reset_notes import agy_note

    state.agy_session = projection.session
    state.agy_weekly = agy_note(
        projection.weekly, projection.group_name, state.language, now, account=quota.account
    )
    state.agy_group_name = projection.group_name
    state.agy_group_switchable = projection.group_switchable
    state.agy_weekly_only = projection.weekly_only
    state.agy_stale = projection.stale


def quota_source_available() -> bool:
    """Check whether the CLI is installed or the desktop app has run here."""
    return find_agy() is not None or agy_desktop_quota.available()


def load_refresh_result(
    language: str,
    burn_rate_trackers: dict[str, BurnRateTracker] | None = None,
) -> AgyRefreshResult:
    """Load/probe quota for a worker thread; never call this on the main thread."""
    if not quota_source_available():
        global _last_quota
        _last_quota = None
        return AgyRefreshResult(projection=None, hide_agy=True)
    try:
        _last_quota = load_quota()
        projection = project_quota(
            _last_quota,
            language,
            burn_rate_trackers=burn_rate_trackers,
            group_preference=_agy_quota_group(),
        )
    except Exception:
        _last_quota = None
        projection = None
    return AgyRefreshResult(projection=projection, hide_agy=projection is None, quota=_last_quota)


def reproject_cached_quota(
    language: str, burn_rate_trackers: dict[str, BurnRateTracker]
) -> AgyQuotaProjection | None:
    """Change groups from the last loaded snapshot without probing the network."""
    burn_rate_trackers["agy_session"] = BurnRateTracker()
    burn_rate_trackers["agy_weekly"] = BurnRateTracker()
    quota = _last_quota
    projection = project_quota(
        quota,
        language,
        burn_rate_trackers=burn_rate_trackers,
        group_preference=_agy_quota_group(),
    )
    if projection is None:
        return None
    from menubar.reset_notes import agy_note

    return replace(
        projection,
        weekly=agy_note(
            projection.weekly,
            projection.group_name,
            language,
            time.time(),
            account=quota.account if quota is not None else None,
        ),
    )


def quota_group_keys() -> list[str]:
    """Available toggle targets from the last quota, shared by both panel hosts."""
    quota = _last_quota
    return [
        key
        for key in ("gemini", "claude_gpt", "argon")
        if quota is not None and any(_matches_group(group.name, key) for group in quota.groups)
    ]


def _matches_group(name: str, preference: str) -> bool:
    normalized = name.lower()
    if preference == "claude_gpt":
        return "claude" in normalized and "gpt" in normalized
    if preference == "argon":
        return "argon" in normalized
    return "gemini" in normalized and "argon" not in normalized


def fallback_projection(language: str) -> AgyQuotaProjection:
    """Return inert rows while the card is hidden after an unavailable probe."""
    return AgyQuotaProjection(
        group_name="",
        group_switchable=False,
        session=QuotaRowState(
            title=_t(language, "session_label"),
            percent=None,
            percent_text="--",
            reset_text=_t(language, "reset_placeholder"),
            color=AGY_COLOR,
            available=False,
        ),
        weekly=QuotaRowState(
            title=_t(language, "weekly_label"),
            percent=None,
            percent_text="--",
            reset_text=_t(language, "reset_placeholder"),
            color=AGY_COLOR,
            available=False,
        ),
        stale=None,
        five_hour=None,
    )


def _group_remaining_percent(group: AgyQuotaGroup) -> float:
    return min(
        (
            _remaining_percent(window)
            for window in (group.five_hour, group.weekly)
            if window is not None
        ),
        default=float("inf"),
    )


def _remaining_percent(window: AgyQuotaWindow) -> float:
    return max(0.0, min(100.0, float(window.remaining_percent)))


def _cache_age_minutes(fetched_at: str, now: float) -> float:
    """Minutes since the cached snapshot was taken (never negative)."""
    try:
        age_seconds = now - parse_iso8601_utc_or_raise(fetched_at).timestamp()
    except (TypeError, ValueError):
        return 0
    return max(0.0, age_seconds / 60)


def _window_row(
    title: str,
    window: AgyQuotaWindow | None,
    language: str,
    age_minutes: float = 0,
    forecast_seconds: float | None = None,
    warning_max_seconds: float | None = None,
    *,
    window_seconds: float | None = None,
    absolute_reset: str | None = None,
    now: float | None = None,
) -> _AgyQuotaRow:
    if window is None:
        return _AgyQuotaRow(
            title=title,
            available=False,
            percent=None,
            percent_text="--",
            reset_text=_t(language, "agy_window_not_reported"),
            color=AGY_COLOR,
        )
    remaining = _remaining_percent(window)
    used = 100.0 - remaining
    empty_text: str | None = None
    warning_seconds: float | None = None
    current_time = time.time() if now is None else now
    reset = parse_optional_iso8601_utc(absolute_reset or window.resets_at)
    time_to_reset = None
    if reset is not None:
        time_to_reset = reset.timestamp() - current_time
    elif window.resets_in_minutes is not None:
        time_to_reset = (window.resets_in_minutes - max(0, age_minutes)) * 60
    reset_done = time_to_reset is not None and time_to_reset <= 0
    if reset_done:
        used = 0.0
        reset_text = _t(language, "reset_done")
    elif remaining == 100.0:
        reset_text = _t(language, "agy_quota_full")
    elif time_to_reset is None:
        reset_text = _t(language, "reset_placeholder")
    elif time_to_reset < 60:
        reset_text = _t(language, "reset_imminent")
    else:
        if reset is None:
            assert window.resets_in_minutes is not None
            time_to_reset = (window.resets_in_minutes - int(max(0, age_minutes))) * 60
        if window_seconds is None:
            if (
                forecast_seconds is not None
                and 0 < forecast_seconds < time_to_reset
                and (warning_max_seconds is None or forecast_seconds < warning_max_seconds)
                and used >= WARNING_PERCENT_FLOOR
            ):
                warning_seconds = forecast_seconds
        else:
            warning_seconds = assess_weekly_quota(
                used,
                time_to_reset,
                window_seconds,
                forecast_seconds,
                warning_max_seconds,
            )
        if warning_seconds is not None:
            empty_text = format_human_time(warning_seconds, language)
            reset_text = _t(
                language,
                "burn_warning",
                empty=empty_text,
                reset=format_human_time(time_to_reset, language),
            )
        else:
            reset_text = _t(
                language,
                "reset_in",
                time=format_human_time(time_to_reset, language),
            )
    duration = {"session": SESSION_WINDOW_SECONDS, "weekly": WEEKLY_WINDOW_SECONDS}.get(
        window.reported_period or ""
    )
    return _AgyQuotaRow(
        title=title,
        percent=100.0 - remaining,
        percent_text=_t(language, "percent_used", value=_format_percent(used)),
        reset_text=reset_text,
        color=_bar_color(used, AGY_COLOR),
        warning=empty_text is not None,
        available=True,
        reset_done=reset_done,
        resets_at=(
            reset.timestamp()
            if reset is not None
            else current_time + (window.resets_in_minutes - max(0, age_minutes)) * 60
            if window.resets_in_minutes is not None
            else None
        ),
        empty_text=empty_text,
        empty_seconds=warning_seconds,
        time_window=(
            (reset.timestamp(), duration) if duration is not None and reset is not None else None
        ),
    )


def _stale_state(
    fetched_at: str, now: float, language: str, *, force: bool = False
) -> AgyStaleState | None:
    if not_signed_in():
        return {
            "ageText": _t(language, "agy_not_signed_in"),
            "tooltip": _t(language, "agy_not_signed_in_tooltip"),
        }
    if auth_expired():
        return {
            "ageText": _t(language, "agy_signin_expired"),
            "tooltip": _t(language, "agy_signin_expired_tooltip"),
        }
    try:
        age_seconds = now - parse_iso8601_utc_or_raise(fetched_at).timestamp()
    except (TypeError, ValueError):
        return None
    if age_seconds <= AGY_STALE_SECONDS and not force:
        return None
    if age_seconds < 3600:
        return cast(
            AgyStaleState,
            {
                "ageText": _t(
                    language,
                    "agy_stale_minutes",
                    minutes=max(1, int(age_seconds // 60)),
                )
            },
        )
    return cast(
        AgyStaleState,
        {"ageText": _t(language, "agy_stale_hours", hours=max(1, int(age_seconds // 3600)))},
    )
