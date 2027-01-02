# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Background-safe refresh loading and popover-state construction."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any, Protocol

import quota.agy_window_keeper as agy_window_keeper
import quota.codex_window_keeper as codex_window_keeper
import quota.window_keeper as window_keeper
from loaders import codex_reset_credits
from loaders.claude_usage import PollOutcome, PollState
from loaders.history_loader import UsageEntry
from menubar import agy as menubar_agy
from menubar import grok as menubar_grok
from menubar import muse as menubar_muse
from menubar import reset_notes
from menubar import state as menubar_state
from menubar.prefs import (
    _hide_agy_enabled,
    _hide_claude_enabled,
    _hide_codex_enabled,
    _hide_grok_enabled,
    _hide_muse_enabled,
    _quota_card_order,
)
from menubar.reset_notifications import ResetNoticeBatch
from quota import model_registry, quota_snapshot
from quota.burn_rate import BurnRateTracker
from quota.usage_rate import UsageRateTracker
from usage_common import service_status
from usage_common.service_status import CLAUDE_STATUS, CODEX_STATUS, get_service_status

logger = logging.getLogger(__name__)

type ProjectRows = list[tuple[str, int, float | None]]


def statusline_setup_available() -> bool:
    try:
        from installer import setup_hook

        return setup_hook._claude_install_exists() or setup_hook.CODEX_CONFIG.exists()
    except Exception:
        return False


def should_show_install_button(
    hide_claude: bool,
    poll_state: PollState,
    setup_available: Callable[[], bool] = statusline_setup_available,
) -> bool:
    return not hide_claude and poll_state == PollState.TOKEN_ERROR and setup_available()


class _RefreshApp(Protocol):
    language: str
    mock: bool
    tracker: UsageRateTracker
    burn_rate_trackers: dict[str, BurnRateTracker]
    latest_state: menubar_state.PopoverState
    active_panel: Any
    _history_load_error_key: str | None

    def _fetch(self) -> Coroutine[Any, Any, PollOutcome]: ...

    def _load_codex_refresh_result(self) -> dict[str, Any]: ...

    def _load_history_entries(
        self, *, scan: menubar_state.HistorySourceScan | None = None
    ) -> list[UsageEntry]: ...

    def _project_rows(
        self, hours_back: int = 24, entries: list[UsageEntry] | None = None
    ) -> ProjectRows: ...

    def _statusline_setup_available(self) -> bool: ...


@dataclass(slots=True)
class RefreshSources:
    codex_result: dict[str, Any]
    history_scan: menubar_state.HistorySourceScan | None
    agy_result: menubar_agy.AgyRefreshResult
    agy_projection: menubar_agy.AgyQuotaProjection
    grok_result: menubar_grok.GrokRefreshResult
    grok_projection: menubar_grok.GrokQuotaProjection
    debug_timing: bool
    muse_result: menubar_muse.MuseRefreshResult
    muse_projection: menubar_muse.MuseQuotaProjection
    reset_notices: ResetNoticeBatch = field(default_factory=ResetNoticeBatch)
    force_codex: bool = False

    def measure(self, stage: str, started_at: float) -> None:
        if self.debug_timing:
            elapsed_ms = (time.monotonic() - started_at) * 1000
            logger.debug("refresh_timing stage=%s elapsed_ms=%.1f", stage, elapsed_ms)


def load_sources(
    app: _RefreshApp,
    *,
    force_codex: bool = False,
    allow_agy_cli: bool = False,
    agy_manual: bool = False,
) -> RefreshSources:
    debug_timing = os.environ.get("USAGE_DEBUG") == "1"
    started_at = time.monotonic() if debug_timing else 0.0
    reading = codex_reset_credits.load(force=True) if force_codex and not app.mock else None
    codex_result = app._load_codex_refresh_result()
    reset_notices = ResetNoticeBatch()
    if not app.mock:
        try:
            codex_result["codex_rows"] = reset_notes.update_codex_rows(
                codex_result["codex_rows"],
                app.language,
                stale=codex_result.get("codex_stale") is not None,
                notices=reset_notices,
                reading=reading,
            )
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Codex reset notes refresh failed", exc_info=True)
    history_scan = codex_result.get("_history_scan")
    if debug_timing:
        elapsed_ms = (time.monotonic() - started_at) * 1000
        logger.debug("refresh_timing stage=%s elapsed_ms=%.1f", "codex_load", elapsed_ms)
    started_at = time.monotonic() if debug_timing else 0.0
    agy_result = menubar_agy.load_refresh_result(
        app.language,
        app.burn_rate_trackers,
        allow_cli=allow_agy_cli and not app.mock,
        manual_refresh=agy_manual and not app.mock,
    )
    if debug_timing:
        elapsed_ms = (time.monotonic() - started_at) * 1000
        logger.debug("refresh_timing stage=%s elapsed_ms=%.1f", "agy_load", elapsed_ms)
    agy_projection = agy_result.projection or menubar_agy.fallback_projection(app.language)
    started_at = time.monotonic() if debug_timing else 0.0
    grok_result = menubar_grok.load_refresh_result(app.language)
    if debug_timing:
        elapsed_ms = (time.monotonic() - started_at) * 1000
        logger.debug("refresh_timing stage=%s elapsed_ms=%.1f", "grok_load", elapsed_ms)
    grok_projection = grok_result.projection or menubar_grok.fallback_projection(app.language)
    muse_result = menubar_muse.load_refresh_result(
        app.language, allow_paid_probe=not _hide_muse_enabled()
    )
    muse_projection = muse_result.projection or menubar_muse.fallback_projection(app.language)
    return RefreshSources(
        codex_result=codex_result,
        history_scan=(
            history_scan if isinstance(history_scan, menubar_state.HistorySourceScan) else None
        ),
        agy_result=agy_result,
        agy_projection=agy_projection,
        grok_result=grok_result,
        muse_result=muse_result,
        muse_projection=muse_projection,
        grok_projection=grok_projection,
        debug_timing=debug_timing,
        reset_notices=reset_notices,
        force_codex=force_codex,
    )


def build_result(app: _RefreshApp, sources: RefreshSources) -> dict[str, Any]:
    codex_result = sources.codex_result
    agy_result = sources.agy_result
    agy_projection = sources.agy_projection
    grok_result = sources.grok_result
    grok_projection = sources.grok_projection
    muse_projection = sources.muse_projection
    hide_muse = sources.muse_result.hide_muse or _hide_muse_enabled()
    fallback_state = getattr(app, "latest_state", menubar_state._empty_state(app.language))
    project_rows = list(fallback_state.projects)
    project_rows_yesterday = list(fallback_state.projects_yesterday)
    project_rows_7d = list(fallback_state.projects_7d)
    project_rows_30d = list(fallback_state.projects_30d)
    project_rows_all = list(fallback_state.projects_all)
    today_total = fallback_state.today_total
    today_by_service = fallback_state.today_by_service
    today_share_agy_tokens = None
    yesterday_total = fallback_state.yesterday_total
    hide_claude = fallback_state.hide_claude
    hide_codex = fallback_state.hide_codex
    hide_agy = agy_result.hide_agy or _hide_agy_enabled()
    hide_grok = grok_result.hide_grok or _hide_grok_enabled()
    card_order = _quota_card_order()
    all_entries: list[UsageEntry] | None = None
    try:
        started_at = time.monotonic() if sources.debug_timing else 0.0
        if sources.history_scan is not None:
            all_entries = app._load_history_entries(scan=sources.history_scan)
        else:
            all_entries = app._load_history_entries()
        sources.measure("history_load", started_at)
        started_at = time.monotonic() if sources.debug_timing else 0.0
        if app.mock:
            project_rows = app._project_rows(hours_back=24, entries=all_entries)
            project_rows_yesterday = project_rows
            project_rows_7d = app._project_rows(hours_back=168, entries=all_entries)
            project_rows_30d = app._project_rows(hours_back=720, entries=all_entries)
            project_rows_all = app._project_rows(hours_back=0, entries=all_entries)
        else:
            (
                project_rows,
                project_rows_yesterday,
                project_rows_7d,
                project_rows_30d,
                project_rows_all,
            ) = menubar_state.project_rows_for_windows(all_entries)
        sources.measure("project_rows_windows", started_at)
        today_total, today_by_service = menubar_state._today_usage(app.mock, entries=all_entries)
        yesterday_total = menubar_state._yesterday_total(app.mock, entries=all_entries)
        hide_claude = _hide_claude_enabled()
        hide_codex = _hide_codex_enabled()
        hide_agy = agy_result.hide_agy or _hide_agy_enabled()
        hide_grok = grok_result.hide_grok or _hide_grok_enabled()
        today_share_agy_tokens = menubar_state._today_share_agy_tokens(
            today_total.day, mock=app.mock
        )
    except Exception:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("local usage refresh failed", exc_info=True)
    outcome: PollOutcome | None = None
    try:
        started_at = time.monotonic() if sources.debug_timing else 0.0
        outcome = asyncio.run(app._fetch())
        sources.measure("fetch", started_at)
        codex_rows = codex_result["codex_rows"]
        codex_5h_pct = codex_result["codex_5h_pct"]
        codex_model = codex_result.get("codex_model", "unknown")
        codex_stale = codex_result.get("codex_stale")
        codex_credits = codex_result.get("codex_credits")
        show_install_button = should_show_install_button(
            hide_claude, outcome.state, lambda: app._statusline_setup_available()
        )
        service_statuses = (
            get_service_status(CLAUDE_STATUS),
            get_service_status(CODEX_STATUS),
        )
        if not app.mock:
            service_status.write_snapshot(service_statuses)
        group = int(app.tracker.group(all_entries))
        state = menubar_state.build_popover_state(
            outcome=outcome,
            codex_rows=codex_rows,
            agy_rows=(agy_projection.session, agy_projection.weekly),
            agy_group_name=agy_projection.group_name,
            agy_group_switchable=agy_projection.group_switchable,
            agy_weekly_only=agy_projection.weekly_only,
            grok_row=grok_projection.weekly,
            muse_rows=(muse_projection.session, muse_projection.weekly),
            muse_stale=muse_projection.stale,
            hide_muse=hide_muse,
            projects=project_rows,
            projects_yesterday=project_rows_yesterday,
            projects_7d=project_rows_7d,
            projects_30d=project_rows_30d,
            projects_all=project_rows_all,
            language=app.language,
            group=group,
            burn_rate_trackers=app.burn_rate_trackers,
            today_total=today_total,
            yesterday_total=yesterday_total,
            today_by_service=today_by_service,
            show_install_button=show_install_button,
            hide_claude=hide_claude,
            hide_codex=hide_codex,
            hide_agy=hide_agy,
            hide_grok=hide_grok,
            codex_stale=codex_stale,
            codex_credits=codex_credits,
            agy_stale=agy_projection.stale,
            grok_stale=grok_projection.stale,
            card_order=card_order,
            history_error=menubar_state.history_load_error_state(
                app._history_load_error_key, app.language
            ),
            service_statuses=service_statuses,
        )
        if outcome.snapshot is not None:
            window_keeper.maybe_ping(
                outcome.snapshot.current_reset_at,
                outcome.snapshot.current_percent,
                outcome.snapshot.data_source,
                app.mock,
            )
        agy_window_keeper.maybe_ping(agy_result, app.mock)
        codex_window_keeper.maybe_ping(app.mock)
        from menubar.notify import send_simple_notification
        from menubar.prefs import _quota_notifications_enabled
        from quota.keeper_outcome import notify_failures

        notify_failures(
            app.language, _quota_notifications_enabled(), app.mock, send_simple_notification
        )
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("refresh failed", exc_info=True)
        codex_rows = codex_result["codex_rows"]
        codex_5h_pct = codex_result["codex_5h_pct"]
        codex_model = codex_result.get("codex_model", "unknown")
        state = menubar_state._error_state(type(exc).__name__, app.mock, app.language)
        state.codex_session = codex_rows[0]
        state.codex_weekly = codex_rows[1]
        state.codex_stale = codex_result.get("codex_stale")
        state.agy_session = agy_projection.session
        state.agy_weekly = agy_projection.weekly
        state.agy_group_name = agy_projection.group_name
        state.agy_group_switchable = agy_projection.group_switchable
        state.agy_weekly_only = agy_projection.weekly_only
        state.agy_stale = agy_projection.stale
        state.grok_weekly = grok_projection.weekly
        state.grok_stale = grok_projection.stale
        state.muse_session = muse_projection.session
        state.muse_weekly = muse_projection.weekly
        state.muse_stale = muse_projection.stale
        state.hide_muse = hide_muse
        state.history_error = menubar_state.history_load_error_state(
            app._history_load_error_key, app.language
        )
        state.projects = project_rows
        state.projects_yesterday = project_rows_yesterday
        state.projects_7d = project_rows_7d
        state.projects_30d = project_rows_30d
        state.projects_all = project_rows_all
        state.today_total = today_total
        state.today_by_service = today_by_service
        state.yesterday_total = yesterday_total
        state.hide_claude = hide_claude
        state.hide_codex = hide_codex
        state.hide_agy = hide_agy
        state.hide_grok = hide_grok
        state.card_order = card_order

    state.today_share_agy_tokens = today_share_agy_tokens
    state.agy_quota = agy_result.quota
    if not app.mock:
        try:
            reset_notes.apply_other_notes(
                state,
                outcome.snapshot if outcome else None,
                agy_result,
                sources.reset_notices,
                claude_account=outcome.account if outcome else None,
            )
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("Claude and agy reset notes refresh failed", exc_info=True)
        quota_snapshot.write_snapshot()
        model_registry.update(entries=all_entries)
    return {
        "state": state,
        "codex_5h_pct": codex_5h_pct,
        "codex_model": codex_model,
        "reset_notices": sources.reset_notices.ready(),
    }
