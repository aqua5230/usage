# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from datetime import time as datetime_time
from itertools import islice
from pathlib import Path
from typing import TYPE_CHECKING, Any, NotRequired, Protocol, TypedDict, cast

from loaders import agy_loader, codex_loader, grok_loader, muse_loader
from loaders.claude_paths import claude_config_dirs
from loaders.claude_usage import PollOutcome, PollState
from loaders.codex_paths import codex_home
from loaders.codex_session_logs import is_compressed_session_log, session_log_paths
from loaders.history_loader import UsageEntry, load_entries
from menubar.prefs import _hide_claude_enabled, _hide_codex_enabled, _quota_card_order
from quota.burn_rate import (
    WARNING_PERCENT_FLOOR,
    WEEKLY_WINDOW_SECONDS,
    BurnRateTracker,
    assess_weekly_quota,
)
from quota.usage_rate import GROUP_NAMES
from usage_common.i18n import _t
from usage_common.pricing import calculate_cost
from usage_common.service_status import ServiceStatus
from usage_common.time_utils import parse_iso8601_utc_or_raise

if TYPE_CHECKING:
    from loaders.agy_quota_probe import AgyQuotaResult
    from panels.base import Panel as UsagePanel

FILE_EVENT_REFRESH_MIN_INTERVAL_S = 30.0
HISTORY_FULL_SCAN_INTERVAL_S = 15 * 60.0


@dataclass(frozen=True, slots=True)
class FileEventRefreshDecision:
    refresh_now: bool
    trailing_delay: float | None


def file_event_refresh_decision(
    now: float,
    last_refresh_started_at: float | None,
    trailing_scheduled: bool,
    *,
    min_interval: float = FILE_EVENT_REFRESH_MIN_INTERVAL_S,
) -> FileEventRefreshDecision:
    """Decide whether a file event refreshes now or joins one trailing refresh."""
    if last_refresh_started_at is None or now - last_refresh_started_at >= min_interval:
        return FileEventRefreshDecision(refresh_now=True, trailing_delay=None)
    if trailing_scheduled:
        return FileEventRefreshDecision(refresh_now=False, trailing_delay=None)
    return FileEventRefreshDecision(
        refresh_now=False,
        trailing_delay=max(0.0, min_interval - (now - last_refresh_started_at)),
    )


logger = logging.getLogger(__name__)

CLAUDE_COLOR = (244 / 255, 145 / 255, 100 / 255)
CODEX_COLOR = (88 / 255, 214 / 255, 230 / 255)
AGY_COLOR = (107 / 255, 154 / 255, 1.0)
GROK_COLOR = (138 / 255, 138 / 255, 144 / 255)
MUSE_COLOR = GROK_COLOR
WARN_COLOR = (255 / 255, 196 / 255, 57 / 255)
DANGER_COLOR = (255 / 255, 69 / 255, 58 / 255)
WEEKLY_FORECAST_WINDOW_SECONDS = 30 * 60
WEEKLY_FORECAST_MIN_SPAN_SECONDS = 30 * 60
SESSION_WINDOW_SECONDS = 5 * 3600
BUTTON_HEIGHT = 32.0
INSTALL_BUTTON_EXTRA_HEIGHT = BUTTON_HEIGHT + 10.0
SERVICE_ALERT_GAP = 4.0


def _bar_color(pct: float, brand: tuple[float, float, float]) -> tuple[float, float, float]:
    if pct >= 80:
        return DANGER_COLOR
    if pct >= 50:
        return WARN_COLOR
    return brand


@dataclass(slots=True, frozen=True)
class PeriodTotal:
    tokens: int = 0
    cost: float = 0.0
    day: date | None = field(default=None, compare=False)


@dataclass(slots=True)
class QuotaRowState:
    title: str
    percent: float | None
    percent_text: str
    reset_text: str
    color: tuple[float, float, float]
    warning: bool = False
    available: bool = True
    reset_text_compact: str = ""
    reset_done: bool = False
    resets_at: float | None = None
    empty_text: str | None = None
    empty_seconds: float | None = None
    empty_at: float | None = None
    title_note: str = ""
    title_note_compact: str = ""
    title_note_warning: bool = False
    # A note about the reset itself (an early reset, a redeemed usage reset) leads the reset
    # line, which then says when the next one is instead of repeating "Resets in".
    reset_note: str = ""
    reset_note_compact: str = ""
    paused_by_weekly: bool = field(default=False, kw_only=True)
    codex_limit_id: str = field(default="codex", kw_only=True)
    suppress_restored: bool = field(default=False, kw_only=True)
    time_window: tuple[float, float] | None = field(default=None, kw_only=True)  # (reset, duration)

    # Keep percent unchanged for quota notifications; renderers use display_percent.

    @property
    def display_percent(self) -> float | None:
        return 0.0 if self.reset_done else self.percent


class CodexStaleState(TypedDict):
    ageText: str


class AgyStaleState(TypedDict):
    ageText: str
    tooltip: NotRequired[str]


class GrokStaleState(TypedDict):
    ageText: str


class MuseStaleState(TypedDict):
    ageText: str


class HistoryLoadErrorState(TypedDict):
    reasonText: str


class CodexCreditsState(TypedDict):
    balance: str | None
    unlimited: bool


@dataclass(slots=True)
class PopoverState:
    language: str
    claude_session: QuotaRowState
    claude_weekly: QuotaRowState
    codex_session: QuotaRowState
    codex_weekly: QuotaRowState
    agy_session: QuotaRowState
    agy_weekly: QuotaRowState
    agy_group_name: str
    agy_group_switchable: bool = field(default=False, kw_only=True)
    agy_weekly_only: bool = field(default=False, kw_only=True)
    grok_weekly: QuotaRowState
    projects: list[tuple[str, int, float | None]]
    projects_yesterday: list[tuple[str, int, float | None]]
    projects_7d: list[tuple[str, int, float | None]]
    projects_30d: list[tuple[str, int, float | None]]
    projects_all: list[tuple[str, int, float | None]]
    rate_text: str
    status_text: str
    today_total: PeriodTotal
    yesterday_total: PeriodTotal
    today_by_service: tuple[tuple[str, int], ...] = field(default=(), kw_only=True)
    today_share_agy_tokens: int | None = field(default=None, kw_only=True)
    service_alerts: tuple[str, ...] = ()
    # Card ids ("claude", "codex") behind service_alerts, for panels that react per card.
    service_alert_cards: tuple[str, ...] = ()
    status_warning: bool = False
    show_install_button: bool = False
    status_long: bool = False
    hide_claude: bool = False
    hide_codex: bool = False
    hide_agy: bool = True
    hide_muse: bool = True
    muse_session: QuotaRowState = field(
        default_factory=lambda: _missing_row(_t("en", "session_label"), MUSE_COLOR)
    )
    muse_weekly: QuotaRowState = field(
        default_factory=lambda: _missing_row(_t("en", "weekly_label"), MUSE_COLOR)
    )
    muse_stale: MuseStaleState | None = None
    hide_grok: bool = True
    codex_stale: CodexStaleState | None = None
    codex_credits: CodexCreditsState | None = None
    agy_stale: AgyStaleState | None = None
    grok_stale: GrokStaleState | None = None
    card_order: tuple[str, ...] = ("claude", "codex", "agy", "grok", "muse")
    history_error: HistoryLoadErrorState | None = None
    refresh_status: tuple[str, bool] | None = None
    refresh_queued: bool = False
    refresh_agy_manual: bool = False
    refresh_phase: str = "idle"
    service_known_cards: tuple[str, ...] = ()
    service_operational_cards: tuple[str, ...] = ()
    totals_ready: bool = True
    claude_account: str = ""
    agy_quota: AgyQuotaResult | None = None


@dataclass(frozen=True, slots=True)
class HistorySourceScan:
    fingerprint: tuple[tuple[str, int, float], ...]
    claude_paths: tuple[Path, ...]
    codex_paths: tuple[Path, ...]
    codex_rate_limit_candidates: tuple[tuple[Path, float], ...] = ()


@dataclass(slots=True)
class HistorySourceIndex:
    file_stats: dict[Path, tuple[int, int]]
    last_full_scan_at: float


class HistorySourceTracker:
    """Maintain the history source index without depending on PyObjC."""

    def __init__(self, *, incremental_enabled: bool = False) -> None:
        self._incremental_enabled = incremental_enabled
        self._index: HistorySourceIndex | None = None
        self._dirty_paths: set[Path] = set()
        self._needs_full_scan = False
        self._lock = threading.Lock()

    def set_incremental_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._incremental_enabled = enabled

    def record_changes(
        self,
        paths: set[Path] | frozenset[Path],
        *,
        needs_full_scan: bool = False,
    ) -> None:
        with self._lock:
            self._dirty_paths.update(paths)
            self._needs_full_scan = self._needs_full_scan or needs_full_scan

    def scan(self, *, now: float | None = None) -> HistorySourceScan:
        current_time = time.monotonic() if now is None else now
        with self._lock:
            incremental_enabled = self._incremental_enabled
            dirty_paths = set(self._dirty_paths)
            needs_full_scan = self._needs_full_scan
            self._dirty_paths.difference_update(dirty_paths)
            if needs_full_scan:
                self._needs_full_scan = False
            index = self._index

        if (
            not incremental_enabled
            or index is None
            or needs_full_scan
            or current_time - index.last_full_scan_at >= HISTORY_FULL_SCAN_INTERVAL_S
        ):
            index = _build_history_source_index(current_time)
        else:
            # The sqlite sources live outside the FSEvents-watched directories,
            # so re-stat them every scan to keep their fingerprint fresh.
            index = _update_history_source_index(
                index,
                dirty_paths | set(_history_file_sources()),
            )

        with self._lock:
            self._index = index
        return _history_scan_from_index(index)


def history_cache_needs_reload(
    previous_fingerprint: tuple[tuple[str, int, float], ...] | None,
    current_fingerprint: tuple[tuple[str, int, float], ...],
    *,
    has_cached_result: bool,
) -> bool:
    """Decide whether Windows history projections need to be rebuilt."""
    return not has_cached_result or previous_fingerprint != current_fingerprint


def _jsonl_paths(root: Path, *, codex: bool) -> tuple[Path, ...]:
    if not root.exists():
        return ()
    try:
        return tuple(session_log_paths(root) if codex else root.rglob("*.jsonl"))
    except OSError:
        return ()


def _history_directory_sources() -> tuple[Path, ...]:
    return (
        *(path / "projects" for path in claude_config_dirs()),
        codex_loader.SESSIONS_DIR,
        codex_loader.ARCHIVED_SESSIONS_DIR,
    )


def _history_file_sources() -> tuple[Path, ...]:
    codex_dir = codex_home()
    return (
        codex_loader.LOGS_DB,
        codex_dir / "logs_2.sqlite-wal",
        codex_loader.STATE_DB,
        codex_dir / "state_5.sqlite-wal",
        grok_loader.GROK_LOG_PATH,
        *muse_loader.session_paths(),
    )


def _stat_index_entry(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size)


def _build_history_source_index(now: float) -> HistorySourceIndex:
    file_stats: dict[Path, tuple[int, int]] = {}
    *claude_roots, sessions_root, archived_root = _history_directory_sources()
    codex_roots = (sessions_root, archived_root)
    for root in (*claude_roots, *codex_roots):
        for path in _jsonl_paths(root, codex=root in codex_roots):
            entry = _stat_index_entry(path)
            if entry is not None:
                file_stats[path] = entry
    for path in _history_file_sources():
        entry = _stat_index_entry(path)
        if entry is not None:
            file_stats[path] = entry
    return HistorySourceIndex(file_stats=file_stats, last_full_scan_at=now)


def _is_indexed_history_path(
    path: Path, file_sources: set[Path], directory_sources: tuple[Path, ...]
) -> bool:
    if path in file_sources:
        return True
    if is_compressed_session_log(path):
        directory_sources = directory_sources[-2:]
    elif path.suffix != ".jsonl":
        return False
    return any(path == root or root in path.parents for root in directory_sources)


def _update_history_source_index(
    index: HistorySourceIndex,
    dirty_paths: set[Path],
) -> HistorySourceIndex:
    file_stats = dict(index.file_stats)
    file_sources = set(_history_file_sources())
    directory_sources = _history_directory_sources()
    for path in dirty_paths:
        if not _is_indexed_history_path(path, file_sources, directory_sources):
            continue
        entry = _stat_index_entry(path)
        if entry is None:
            file_stats.pop(path, None)
        else:
            file_stats[path] = entry
    return HistorySourceIndex(file_stats, index.last_full_scan_at)


def _history_scan_from_index(index: HistorySourceIndex) -> HistorySourceScan:
    directory_sources = _history_directory_sources()
    file_sources = _history_file_sources()
    root_parts = {root: root.parts for root in directory_sources}
    paths_by_root: dict[Path, list[Path]] = {root: [] for root in directory_sources}
    for path in index.file_stats:
        path_parts = path.parts
        for root, parts in root_parts.items():
            if path_parts[: len(parts)] == parts:
                paths_by_root[root].append(path)

    source_fingerprint_items: list[tuple[str, int, float]] = []
    for source in (*directory_sources, *file_sources):
        if source in file_sources:
            entry = index.file_stats.get(source)
            source_fingerprint_items.append(
                (str(source), int(entry is not None), 0.0 if entry is None else entry[0] / 1e9)
            )
        else:
            mtimes = [index.file_stats[path][0] for path in paths_by_root[source]]
            source_fingerprint_items.append(
                (str(source), len(mtimes), max(mtimes, default=0) / 1e9)
            )
    source_fingerprint = tuple(source_fingerprint_items)
    file_fingerprint = tuple(
        (str(path), entry[1], entry[0] / 1e9)
        for path, entry in sorted(index.file_stats.items(), key=lambda item: str(item[0]))
    )
    fingerprint = source_fingerprint + file_fingerprint
    # CLAUDE_CONFIG_DIR may list several directories, so only the Codex roots are fixed.
    *claude_roots, sessions_root, archived_root = directory_sources
    claude_paths = tuple(
        dict.fromkeys(
            path for root in claude_roots for path in paths_by_root[root] if path.suffix == ".jsonl"
        )
    )
    codex_paths = tuple(
        path
        for path in index.file_stats
        if (path.suffix == ".jsonl" or is_compressed_session_log(path))
        and any(
            path.parts[: len(root_parts[root])] == root_parts[root]
            for root in (sessions_root, archived_root)
        )
    )
    codex_rate_limit_candidates = tuple(
        (path, index.file_stats[path][0] / 1e9)
        for path in codex_paths
        if all(
            not part.startswith(".")
            for root in (sessions_root, archived_root)
            if path.parts[: len(root_parts[root])] == root_parts[root]
            for part in path.parts[len(root_parts[root]) :]
        )
    )
    return HistorySourceScan(
        fingerprint,
        claude_paths,
        codex_paths,
        codex_rate_limit_candidates,
    )


def history_source_scan() -> HistorySourceScan:
    return _history_scan_from_index(_build_history_source_index(time.monotonic()))


class _HistoryApp(Protocol):
    mock: bool
    _history_source_tracker: Any
    _history_entries_cache: list[UsageEntry] | None
    _history_entries_cache_fingerprint: tuple[tuple[str, int, float], ...] | None
    _history_load_error_key: str | None

    def _history_source_scan(self) -> HistorySourceScan: ...


def app_history_sources_fingerprint(app: _HistoryApp) -> tuple[tuple[str, int, float], ...]:
    return app._history_source_scan().fingerprint


def app_history_source_scan(app: _HistoryApp) -> HistorySourceScan:
    return cast(HistorySourceScan, app._history_source_tracker.scan())


class _HistoryEntries(list[UsageEntry]):
    """Keep loader boundaries alongside the flat list shared by history consumers."""

    def __init__(
        self, entries: Iterable[UsageEntry] = (), source_ends: tuple[tuple[str, int], ...] = ()
    ) -> None:
        super().__init__(entries)
        self.source_ends = source_ends

    def extend_source(self, card: str, entries: Iterable[UsageEntry]) -> None:
        self.extend(entries)
        self.source_ends += ((card, len(self)),)


def app_load_history_entries(
    app: _HistoryApp,
    *,
    scan: HistorySourceScan | None = None,
) -> list[UsageEntry]:
    if app.mock:
        return []
    if scan is None:
        scan = app._history_source_scan()
    fingerprint = scan.fingerprint
    if (
        app._history_entries_cache is not None
        and app._history_entries_cache_fingerprint == fingerprint
    ):
        cached = app._history_entries_cache
        if isinstance(cached, _HistoryEntries):
            return _HistoryEntries(cached, cached.source_ends)
        return list(cached)

    entries = _HistoryEntries()
    error_key: str | None = None
    read_failures: list[Path] = []
    try:
        entries.extend_source(
            "claude",
            load_entries(hours_back=0, jsonl_paths=scan.claude_paths, read_failures=read_failures),
        )
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("Claude project usage load failed", exc_info=True)
        error_key = _classify_history_load_error(exc)
    try:
        entries.extend_source(
            "codex", codex_loader.load_entries(hours_back=0, jsonl_paths=scan.codex_paths)
        )
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("Codex project usage load failed", exc_info=True)
        error_key = _classify_history_load_error(exc)
    try:
        entries.extend_source("grok", grok_loader.load_entries(hours_back=0))
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("Grok project usage load failed", exc_info=True)
        error_key = _classify_history_load_error(exc)
    try:
        entries.extend_source("muse", muse_loader.load_entries(hours_back=0))
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("Muse project usage load failed", exc_info=True)
        error_key = _classify_history_load_error(exc)
    app._history_load_error_key = error_key
    if error_key is None and not read_failures:
        app._history_entries_cache = _HistoryEntries(entries, entries.source_ends)
        app._history_entries_cache_fingerprint = fingerprint
    return entries


def app_project_rows(
    app: _HistoryApp,
    hours_back: int = 24,
    entries: list[UsageEntry] | None = None,
) -> list[tuple[str, int, float | None]]:
    if app.mock:
        if hours_back <= 0:
            return [
                ("usage", 624_000_000, 361.00),
                ("FinMind", 172_800_000, 100.24),
                ("AI客服", 44_000_000, 26.40),
            ]
        if hours_back <= 24:
            return [
                ("usage", 11_200_000, 6.47),
                ("FinMind", 3_100_000, 1.82),
                ("AI客服", 800_000, 0.48),
            ]
        if hours_back <= 168:
            return [
                ("usage", 78_400_000, 45.20),
                ("FinMind", 21_700_000, 12.74),
                ("AI客服", 5_600_000, 3.36),
            ]
        return [
            ("usage", 312_000_000, 180.50),
            ("FinMind", 86_400_000, 50.12),
            ("AI客服", 22_000_000, 13.20),
        ]

    if entries is None:
        try:
            resolved = load_entries(hours_back=hours_back)
        except Exception:
            if os.environ.get("USAGE_DEBUG") == "1":
                logger.warning("project usage load failed", exc_info=True)
            return []
    else:
        if hours_back == 24:
            today = datetime.now().astimezone().date()
            resolved = [e for e in entries if e.timestamp.astimezone().date() == today]
        elif hours_back > 0:
            cutoff = datetime.now(tz=UTC) - timedelta(hours=hours_back)
            resolved = [e for e in entries if e.timestamp >= cutoff]
        else:
            resolved = entries
    return project_rows(resolved)


def project_rows(entries: list[UsageEntry]) -> list[tuple[str, int, float | None]]:
    aggregates: dict[str, list[float]] = {}
    for entry in entries:
        bucket = aggregates.setdefault(entry.project, [0.0, 0.0])
        bucket[0] += entry.total_tokens
        bucket[1] += calculate_cost(entry)

    ranked = sorted(
        aggregates.items(),
        key=lambda item: (int(item[1][0]), item[0]),
        reverse=True,
    )
    rows: list[tuple[str, int, float | None]] = []
    for project, (tokens, cost) in ranked[:3]:
        rows.append(
            (
                project,
                int(tokens),
                cost,
            )
        )
    return rows


def project_rows_for_windows(
    entries: list[UsageEntry],
    *,
    now: datetime | None = None,
) -> tuple[
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
    list[tuple[str, int, float | None]],
]:
    """Aggregate the five project windows in one pass over the history."""
    current_time = datetime.now(UTC) if now is None else now
    local_now = current_time.astimezone()
    local_today = local_now.date()
    today_start = datetime.combine(local_today, datetime_time.min).astimezone(UTC)
    tomorrow_start = datetime.combine(
        local_today + timedelta(days=1), datetime_time.min
    ).astimezone(UTC)
    yesterday_start = datetime.combine(
        local_today - timedelta(days=1), datetime_time.min
    ).astimezone(UTC)
    cutoff_7d = current_time - timedelta(hours=168)
    cutoff_30d = current_time - timedelta(hours=720)
    aggregates_24h: dict[str, list[float]] = {}
    aggregates_yesterday: dict[str, list[float]] = {}
    aggregates_7d: dict[str, list[float]] = {}
    aggregates_30d: dict[str, list[float]] = {}
    aggregates_all: dict[str, list[float]] = {}

    for entry in entries:
        tokens = entry.total_tokens
        cost = calculate_cost(entry)
        _add_project_usage(aggregates_all, entry.project, tokens, cost)
        if entry.timestamp >= cutoff_30d:
            _add_project_usage(aggregates_30d, entry.project, tokens, cost)
        if entry.timestamp >= cutoff_7d:
            _add_project_usage(aggregates_7d, entry.project, tokens, cost)
        if today_start <= entry.timestamp < tomorrow_start:
            _add_project_usage(aggregates_24h, entry.project, tokens, cost)
        elif yesterday_start <= entry.timestamp < today_start:
            _add_project_usage(aggregates_yesterday, entry.project, tokens, cost)

    return (
        _rank_project_rows(aggregates_24h),
        _rank_project_rows(aggregates_yesterday),
        _rank_project_rows(aggregates_7d),
        _rank_project_rows(aggregates_30d),
        _rank_project_rows(aggregates_all),
    )


def _add_project_usage(
    aggregates: dict[str, list[float]], project: str, tokens: int, cost: float
) -> None:
    bucket = aggregates.setdefault(project, [0.0, 0.0])
    bucket[0] += tokens
    bucket[1] += cost


def _rank_project_rows(
    aggregates: dict[str, list[float]],
) -> list[tuple[str, int, float | None]]:
    ranked = sorted(
        aggregates.items(),
        key=lambda item: (int(item[1][0]), item[0]),
        reverse=True,
    )
    return [(project, int(tokens), cost) for project, (tokens, cost) in ranked[:3]]


def _group_name(group: int, language: str) -> str:
    return _t(language, f"group_{GROUP_NAMES[group].lower()}")


def _status_message_value(outcome: PollOutcome, fallback_key: str, language: str) -> str:
    if outcome.message == "awaiting_rate_limits":
        return _t(language, "awaiting_rate_limits")
    if outcome.message in {"hook_broken_not_installed", "hook_broken_restart"}:
        return _t(language, outcome.message)
    return outcome.message or _t(language, fallback_key)


def format_human_time(seconds: float, language: str = "en") -> str:
    if seconds <= 0:
        return _t(language, "duration_minutes", minutes=0)
    days, remainder = divmod(int(seconds), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, _ = divmod(remainder, 60)

    if days > 0:
        return _t(language, "duration_days", days=days, hours=hours)
    if hours > 0:
        return _t(language, "duration_hours", hours=hours, minutes=minutes)
    return _t(language, "duration_minutes", minutes=minutes)


def codex_stale_state(updated_at: str, now: float, language: str) -> CodexStaleState | None:
    if not updated_at:
        return None
    timestamp = parse_iso8601_utc_or_raise(updated_at)
    age_seconds = now - timestamp.timestamp()
    if age_seconds <= 900:
        return None
    if age_seconds < 3600:
        minutes = max(1, int(age_seconds // 60))
        return {"ageText": _t(language, "codex_stale_minutes", minutes=minutes)}
    hours = max(1, int(age_seconds // 3600))
    return {"ageText": _t(language, "codex_stale_hours", hours=hours)}


def history_load_error_state(reason_key: str | None, language: str) -> HistoryLoadErrorState | None:
    if reason_key is None:
        return None
    return {"reasonText": _t(language, reason_key)}


# Codex reports each quota slot's window length in minutes. Map it to a label so
# the row name follows the plan instead of being hard-coded: ~300m → Session,
# ~10080m → Weekly, ~43200m → Monthly (free plan). Thresholds are generous so
# minor drift in Codex's reported minutes still lands on the right label.
_CODEX_SESSION_MAX_MINUTES = 600.0  # ≤10h counts as the 5-hour session window
_CODEX_WEEKLY_MAX_MINUTES = 20160.0  # ≤14d counts as the weekly window


def _codex_window_label_key(window_minutes: float | None) -> str | None:
    if window_minutes is None:
        return None
    if window_minutes <= _CODEX_SESSION_MAX_MINUTES:
        return "session_label"
    if window_minutes <= _CODEX_WEEKLY_MAX_MINUTES:
        return "weekly_label"
    return "monthly_label"


def _codex_window_title(
    window_minutes: float | None,
    slot_default_key: str,
    language: str,
) -> str:
    # Fall back to the slot's historical label when Codex omits window_minutes,
    # so older logs / header-only sources keep their previous behaviour.
    key = _codex_window_label_key(window_minutes) or slot_default_key
    return _t(language, key)


def _expired_codex_row(title: str, language: str) -> QuotaRowState:
    """codex_loader zeroes a window whose reset has passed and clears its reset time."""
    return QuotaRowState(
        title=title,
        percent=0.0,
        percent_text=_t(language, "percent_used", value=_format_percent(0.0)),
        reset_text=_t(language, "reset_done"),
        color=_bar_color(0.0, CODEX_COLOR),
        reset_done=True,
    )


def codex_rows(
    *,
    mock: bool,
    language: str,
    burn_rate_trackers: dict[str, BurnRateTracker],
    jsonl_candidates: tuple[tuple[Path, float], ...] | None = None,
) -> tuple[
    tuple[QuotaRowState, QuotaRowState],
    float | None,
    str,
    CodexStaleState | None,
    CodexCreditsState | None,
]:
    if mock:
        now = time.time()
        burn_rate_trackers["codex_session"].record(now, 12.0)
        burn_rate_trackers["codex_weekly"].record(now, 28.0)
        rows = (
            _quota_row(
                _t(language, "session_label"),
                12.0,
                now + (4 * 3600) + (15 * 60),
                now,
                CODEX_COLOR,
                language,
                forecast_seconds=burn_rate_trackers["codex_session"].forecast_seconds(),
                time_window_seconds=SESSION_WINDOW_SECONDS,
            ),
            _quota_row(
                _t(language, "weekly_label"),
                28.0,
                now + (4 * 86400),
                now,
                CODEX_COLOR,
                language,
                forecast_seconds=burn_rate_trackers["codex_weekly"].forecast_seconds(),
                warning_max_seconds=24 * 3600,
                window_seconds=WEEKLY_WINDOW_SECONDS,
                time_window_seconds=WEEKLY_WINDOW_SECONDS,
            ),
        )
        return rows, 12, "gpt-5", None, None

    try:
        rate_limits = (
            codex_loader.load_rate_limits()
            if jsonl_candidates is None
            else codex_loader.load_rate_limits(jsonl_candidates=jsonl_candidates)
        )
    except Exception:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("codex rate limits load failed", exc_info=True)
        rate_limits = None

    if rate_limits is None:
        rows = (
            _missing_row(_t(language, "session_label"), CODEX_COLOR, language),
            _missing_row(_t(language, "weekly_label"), CODEX_COLOR, language),
        )
        return rows, None, "unknown", None, None
    model = rate_limits.model or "unknown"

    now = time.time()
    try:
        codex_stale = codex_stale_state(
            rate_limits.updated_at,
            now,
            language,
        )
    except Exception:
        codex_stale = None
    codex_5h_pct = (
        rate_limits.five_hour_pct
        if rate_limits.five_hour_pct is not None
        else rate_limits.seven_day_pct
    )
    if rate_limits.five_hour_pct is not None:
        burn_rate_trackers["codex_session"].record(now, rate_limits.five_hour_pct)
    if rate_limits.seven_day_pct is not None:
        burn_rate_trackers["codex_weekly"].record(now, rate_limits.seven_day_pct)
    session_absent = (
        rate_limits.five_hour_pct is None and rate_limits.five_hour_window_minutes is None
    )
    session_title = (
        ""
        if session_absent
        else _codex_window_title(rate_limits.five_hour_window_minutes, "session_label", language)
    )
    # A slot with neither usage nor a window is absent (the free plan has no
    # weekly window) — leave its label blank rather than mislabel it "Weekly".
    weekly_absent = (
        rate_limits.seven_day_pct is None and rate_limits.seven_day_window_minutes is None
    )
    weekly_title = (
        ""
        if weekly_absent
        else _codex_window_title(rate_limits.seven_day_window_minutes, "weekly_label", language)
    )
    session_minutes = rate_limits.five_hour_window_minutes
    weekly_minutes = rate_limits.seven_day_window_minutes
    rows = (
        _expired_codex_row(session_title, language)
        if rate_limits.five_hour_pct == 0.0 and rate_limits.five_hour_resets_at is None
        else _quota_row(
            session_title,
            rate_limits.five_hour_pct,
            rate_limits.five_hour_resets_at,
            now,
            CODEX_COLOR,
            language,
            forecast_seconds=burn_rate_trackers["codex_session"].forecast_seconds(),
            time_window_seconds=None if session_minutes is None else session_minutes * 60,
        ),
        _expired_codex_row(weekly_title, language)
        if rate_limits.seven_day_pct == 0.0 and rate_limits.seven_day_resets_at is None
        else _quota_row(
            weekly_title,
            rate_limits.seven_day_pct,
            rate_limits.seven_day_resets_at,
            now,
            CODEX_COLOR,
            language,
            forecast_seconds=burn_rate_trackers["codex_weekly"].forecast_seconds(
                window_seconds=WEEKLY_FORECAST_WINDOW_SECONDS,
                min_span_seconds=WEEKLY_FORECAST_MIN_SPAN_SECONDS,
            ),
            warning_max_seconds=24 * 3600,
            window_seconds=(
                rate_limits.seven_day_window_minutes * 60
                if rate_limits.seven_day_window_minutes is not None
                else WEEKLY_WINDOW_SECONDS
            ),
            time_window_seconds=None if weekly_minutes is None else weekly_minutes * 60,
        ),
    )
    credits: CodexCreditsState | None = (
        {
            "balance": rate_limits.credit_balance,
            "unlimited": rate_limits.credits_unlimited,
        }
        if rate_limits.has_credits
        else None
    )
    if rate_limits.limit_id and rate_limits.limit_id != "codex":
        session, weekly = rows
        rows = (
            replace(session, codex_limit_id=rate_limits.limit_id),
            replace(weekly, codex_limit_id=rate_limits.limit_id),
        )
    return rows, codex_5h_pct, model, codex_stale, credits


def build_popover_state(
    *,
    outcome: PollOutcome,
    codex_rows: tuple[QuotaRowState, QuotaRowState],
    agy_rows: tuple[QuotaRowState, QuotaRowState],
    agy_group_name: str,
    agy_group_switchable: bool = False,
    agy_weekly_only: bool = False,
    grok_row: QuotaRowState,
    muse_rows: tuple[QuotaRowState, QuotaRowState] | None = None,
    muse_stale: MuseStaleState | None = None,
    hide_muse: bool = True,
    projects: list[tuple[str, int, float | None]],
    projects_yesterday: list[tuple[str, int, float | None]],
    projects_7d: list[tuple[str, int, float | None]],
    projects_30d: list[tuple[str, int, float | None]],
    projects_all: list[tuple[str, int, float | None]],
    language: str,
    group: int,
    burn_rate_trackers: dict[str, BurnRateTracker],
    today_total: PeriodTotal,
    yesterday_total: PeriodTotal,
    today_by_service: tuple[tuple[str, int], ...] = (),
    show_install_button: bool,
    hide_claude: bool,
    hide_codex: bool,
    hide_agy: bool,
    hide_grok: bool,
    codex_stale: CodexStaleState | None,
    codex_credits: CodexCreditsState | None = None,
    agy_stale: AgyStaleState | None,
    grok_stale: GrokStaleState | None,
    card_order: tuple[str, ...] = ("claude", "codex", "agy", "grok", "muse"),
    history_error: HistoryLoadErrorState | None = None,
    service_statuses: tuple[ServiceStatus, ...] = (),
) -> PopoverState:
    now = time.time()
    group_name = _group_name(group, language)
    status_text = _t(
        language,
        "status_text",
        value=_status_message_value(outcome, "status_loading", language),
    )

    claude_account = ""
    if outcome.state == PollState.SUCCESS and outcome.snapshot is not None:
        snapshot = outcome.snapshot
        claude_account = snapshot.quota_account or ""
        if snapshot.current_percent is not None:
            burn_rate_trackers["claude_session"].record(
                snapshot.polled_at,
                float(snapshot.current_percent),
            )
        if snapshot.weekly_percent is not None:
            burn_rate_trackers["claude_weekly"].record(
                snapshot.polled_at,
                float(snapshot.weekly_percent),
            )
        claude_session = _quota_row(
            _t(language, "session_label"),
            float(snapshot.current_percent) if snapshot.current_percent is not None else None,
            snapshot.current_reset_at,
            now,
            CLAUDE_COLOR,
            language,
            forecast_seconds=burn_rate_trackers["claude_session"].forecast_seconds(),
            # The hook reader leaves a missing five_hour resets_at unknown.
            allow_unknown_reset=True,
            time_window_seconds=SESSION_WINDOW_SECONDS,
        )
        claude_weekly = _quota_row(
            _t(language, "weekly_label"),
            float(snapshot.weekly_percent) if snapshot.weekly_percent is not None else None,
            snapshot.weekly_reset_at,
            now,
            CLAUDE_COLOR,
            language,
            forecast_seconds=burn_rate_trackers["claude_weekly"].forecast_seconds(
                window_seconds=WEEKLY_FORECAST_WINDOW_SECONDS,
                min_span_seconds=WEEKLY_FORECAST_MIN_SPAN_SECONDS,
            ),
            warning_max_seconds=24 * 3600,
            window_seconds=WEEKLY_WINDOW_SECONDS,
            allow_unknown_reset=snapshot.data_source == "claude-desktop",
            time_window_seconds=WEEKLY_WINDOW_SECONDS,
        )
        status_value = _status_message_value(outcome, "status_synced", language)
        if snapshot.is_stale or snapshot.data_source != "hook":
            status_value = _status_message_value(outcome, "data_stale_hint", language)
        status_text = _t(
            language,
            "status_text",
            value=status_value,
        )
        status_long = bool(outcome.message) or snapshot.is_stale or snapshot.data_source != "hook"
        status_warning = not hide_claude and status_long
    else:
        claude_session = _missing_row(_t(language, "session_label"), CLAUDE_COLOR, language)
        claude_weekly = _missing_row(_t(language, "weekly_label"), CLAUDE_COLOR, language)
        if hide_claude:
            status_value = _t(language, "status_synced")
        else:
            status_value = _status_message_value(outcome, "status_no_data", language)
        status_text = _t(language, "status_text", value=status_value)
        status_long = not hide_claude and bool(outcome.message)
        status_warning = not hide_claude and (
            outcome.state != PollState.LOADING or show_install_button
        )

    service_alert_keys = {
        "degraded_performance": "service_degraded",
        "partial_outage": "service_partial_outage",
        "major_outage": "service_major_outage",
    }
    hidden_services = {
        "Claude": hide_claude,
        "Codex": hide_codex,
    }
    service_alerts = tuple(
        _t(
            language,
            "service_alert",
            tool=service_status.service_name,
            status=_t(language, service_alert_key),
        )
        for service_status in service_statuses
        if service_status.is_abnormal
        and not hidden_services.get(service_status.service_name, False)
        and (service_alert_key := service_alert_keys.get(service_status.status)) is not None
    )
    service_alert_cards = tuple(
        service_status.service_name.lower()
        for service_status in service_statuses
        if service_status.is_abnormal
        and not hidden_services.get(service_status.service_name, False)
        and service_status.status in service_alert_keys
    )
    service_known_cards = tuple(
        service_status.service_name.lower()
        for service_status in service_statuses
        if service_status.status != "unknown"
        and not hidden_services.get(service_status.service_name, False)
    )
    service_operational_cards = tuple(
        service_status.service_name.lower()
        for service_status in service_statuses
        if service_status.status == "operational"
        and not hidden_services.get(service_status.service_name, False)
    )

    return PopoverState(
        language=language,
        claude_session=claude_session,
        claude_weekly=claude_weekly,
        claude_account=claude_account,
        codex_session=codex_rows[0],
        codex_weekly=codex_rows[1],
        agy_session=agy_rows[0],
        agy_weekly=agy_rows[1],
        agy_group_name=agy_group_name,
        agy_group_switchable=agy_group_switchable,
        agy_weekly_only=agy_weekly_only,
        grok_weekly=grok_row,
        muse_session=(
            muse_rows[0]
            if muse_rows
            else _missing_row(_t(language, "session_label"), MUSE_COLOR, language)
        ),
        muse_weekly=(
            muse_rows[1]
            if muse_rows
            else _missing_row(_t(language, "weekly_label"), MUSE_COLOR, language)
        ),
        muse_stale=muse_stale,
        hide_muse=hide_muse,
        projects=projects,
        projects_yesterday=projects_yesterday,
        projects_7d=projects_7d,
        projects_30d=projects_30d,
        projects_all=projects_all,
        rate_text=_t(language, "rate_text", value=group_name),
        status_text=status_text,
        today_total=today_total,
        yesterday_total=yesterday_total,
        today_by_service=today_by_service,
        totals_ready=history_error is None,
        service_alerts=service_alerts,
        service_alert_cards=service_alert_cards,
        service_known_cards=service_known_cards,
        service_operational_cards=service_operational_cards,
        show_install_button=show_install_button,
        status_long=status_long,
        status_warning=status_warning,
        hide_claude=hide_claude,
        hide_codex=hide_codex,
        hide_agy=hide_agy,
        hide_grok=hide_grok,
        codex_stale=codex_stale,
        codex_credits=codex_credits,
        agy_stale=agy_stale,
        grok_stale=grok_stale,
        card_order=card_order,
        history_error=history_error,
    )


def _quota_row(
    title: str,
    pct: float | None,
    resets_at: float | None,
    now: float,
    color: tuple[float, float, float],
    language: str = "en",
    forecast_seconds: float | None = None,
    warning_max_seconds: float | None = None,
    *,
    window_seconds: float | None = None,
    allow_unknown_reset: bool = False,
    time_window_seconds: float | None = None,
) -> QuotaRowState:
    if pct is None or (resets_at is None and not allow_unknown_reset):
        return _missing_row(title, color, language)
    pct = max(0.0, min(100.0, float(pct)))
    if resets_at is None:
        return QuotaRowState(
            title=title,
            percent=pct,
            percent_text=_t(language, "percent_used", value=_format_percent(pct)),
            reset_text=_t(language, "reset_placeholder"),
            color=_bar_color(pct, color),
        )
    time_to_reset = resets_at - now
    empty_text: str | None = None
    warning_seconds: float | None = None
    if time_to_reset <= 0:
        reset_text = _t(language, "reset_done")
    elif time_to_reset < 60:
        reset_text = _t(language, "reset_imminent")
    else:
        if window_seconds is None:
            if (
                forecast_seconds is not None
                and 0 < forecast_seconds < time_to_reset
                and (warning_max_seconds is None or forecast_seconds < warning_max_seconds)
                and pct >= WARNING_PERCENT_FLOOR
            ):
                warning_seconds = forecast_seconds
        else:
            warning_seconds = assess_weekly_quota(
                pct,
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
    row = QuotaRowState(
        title=title,
        percent=pct,
        percent_text=_t(
            language, "percent_used", value=_format_percent(0.0 if time_to_reset <= 0 else pct)
        ),
        reset_text=reset_text,
        color=_bar_color(0.0 if time_to_reset <= 0 else pct, color),
        warning=empty_text is not None,
        available=True,
        reset_done=time_to_reset <= 0,
        resets_at=resets_at,
        empty_text=empty_text,
        empty_seconds=warning_seconds,
        empty_at=(
            round((now + warning_seconds) / 600) * 600 if warning_seconds is not None else None
        ),
        time_window=None if time_window_seconds is None else (resets_at, time_window_seconds),
    )
    if empty_text is not None:
        row.reset_text_compact = _t(language, "burn_warning_compact", empty=empty_text)
    return row


def _missing_row(
    title: str,
    color: tuple[float, float, float],
    language: str = "en",
) -> QuotaRowState:
    return QuotaRowState(
        title=title,
        percent=None,
        percent_text="--",
        reset_text=_t(language, "reset_placeholder"),
        color=color,
        available=False,
    )


def _format_percent(value: float) -> str:
    # Whole numbers only, rounded down so 99.7% never reads as an exhausted 100%.
    return str(int(value))


def popover_dimensions(state: PopoverState, panel: UsagePanel | None = None) -> tuple[float, float]:
    # Imported here, not at module scope: panels pulls in PyObjC, and this
    # module stays importable without the ObjC runtime so the projections
    # above remain unit-testable.
    import panels

    active_panel = panel if panel is not None else panels.get_panel("classic")
    width, base_height = active_panel.preferred_size()
    claude_deduct = active_panel.claude_card_height if state.hide_claude else 0.0
    codex_deduct = active_panel.codex_card_height if state.hide_codex else 0.0
    codex_missing_rows = sum(not row.title for row in (state.codex_session, state.codex_weekly))
    codex_row_deduct = (
        getattr(active_panel, "codex_row_height", 0.0) * codex_missing_rows
        if not state.hide_codex and active_panel.codex_card_height > 0
        else 0.0
    )
    agy_card_height = getattr(active_panel, "agy_card_height", 0.0)
    agy_deduct = agy_card_height if state.hide_agy else 0.0
    grok_card_height = getattr(active_panel, "grok_card_height", 0.0)
    grok_deduct = grok_card_height if state.hide_grok else 0.0
    # Muse mirrors Agy's two-row geometry; HTMLPanel does not expose the new field yet.
    muse_card_height = getattr(active_panel, "muse_card_height", 0.0)
    muse_deduct = muse_card_height if state.hide_muse else 0.0
    card_heights = (
        active_panel.claude_card_height,
        active_panel.codex_card_height,
        agy_card_height,
        grok_card_height,
        muse_card_height,
    )
    visible_card_heights = [
        height
        for hidden, height in zip(
            (state.hide_claude, state.hide_codex, state.hide_agy, state.hide_grok, state.hide_muse),
            card_heights,
            strict=True,
        )
        if not hidden and height > 0
    ]
    compact_deduct = 0.0
    if len(visible_card_heights) >= 4:
        # B layout: 19px padding + 26px header + 7px gap + 42px quota row.
        # Keep PanelSpec's original measurements; replace only card estimates.
        compact_deduct = sum(height - 94.0 for height in visible_card_heights)
        # A card left with one row spans it across the card at the same height.
        codex_row_deduct = 42.0 if not state.hide_codex and codex_missing_rows == 2 else 0.0
    install_extra = INSTALL_BUTTON_EXTRA_HEIGHT if state.show_install_button else 0.0
    status_extra = (
        getattr(active_panel, "status_wrap_extra_height", 0.0) if state.status_long else 0.0
    )
    codex_credits_extra = (
        24.0
        if (
            active_panel.codex_card_height > 0
            and state.codex_credits is not None
            and not state.hide_codex
        )
        else 0.0
    )
    service_alert_height = getattr(active_panel, "service_alert_height", 0.0)
    alert_count = len(state.service_alerts) if service_alert_height else 0
    service_alert_extra = service_alert_height * alert_count + SERVICE_ALERT_GAP * max(
        alert_count - 1, 0
    )
    height = (
        base_height
        + install_extra
        + status_extra
        + codex_credits_extra
        + service_alert_extra
        - compact_deduct
        - claude_deduct
        - codex_deduct
        - codex_row_deduct
        - agy_deduct
        - grok_deduct
        - muse_deduct
    )
    return width, height


def _classify_history_load_error(exc: Exception) -> str:
    if isinstance(exc, OSError):
        return "history_load_error_file"
    if isinstance(exc, (ValueError, KeyError, TypeError)):
        return "history_load_error_parse"
    return "history_load_error_unknown"


def _empty_state(language: str = "en") -> PopoverState:
    from menubar import agy as menubar_agy

    return PopoverState(
        language=language,
        claude_session=_missing_row(_t(language, "session_label"), CLAUDE_COLOR, language),
        claude_weekly=_missing_row(_t(language, "weekly_label"), CLAUDE_COLOR, language),
        codex_session=_missing_row(_t(language, "session_label"), CODEX_COLOR, language),
        codex_weekly=_missing_row(_t(language, "weekly_label"), CODEX_COLOR, language),
        agy_session=_missing_row(_t(language, "session_label"), AGY_COLOR, language),
        agy_weekly=_missing_row(_t(language, "weekly_label"), AGY_COLOR, language),
        agy_group_name="",
        agy_group_switchable=False,
        grok_weekly=_missing_row(_t(language, "weekly_label"), GROK_COLOR, language),
        projects=[],
        projects_yesterday=[],
        projects_7d=[],
        projects_30d=[],
        projects_all=[],
        rate_text=_t(language, "rate_text", value="--"),
        status_text=_t(language, "status_text", value=_t(language, "status_loading")),
        today_total=PeriodTotal(),
        yesterday_total=PeriodTotal(),
        totals_ready=False,
        service_alerts=(),
        show_install_button=False,
        hide_claude=_hide_claude_enabled(),
        hide_codex=_hide_codex_enabled(),
        # Keep the card mounted while the first background probe is running.
        # Otherwise startup shows the shorter layout until agy finishes, which
        # looks like the integration never loaded even though the child process
        # is already active.
        hide_agy=not menubar_agy.quota_source_available(),
        hide_grok=True,
        muse_session=_missing_row(_t(language, "session_label"), MUSE_COLOR, language),
        muse_weekly=_missing_row(_t(language, "weekly_label"), MUSE_COLOR, language),
        card_order=_quota_card_order(),
    )


def _error_state(message: str, mock: bool, language: str = "en") -> PopoverState:
    state = _empty_state(language)
    state.status_text = _t(
        language,
        "status_text",
        value=_t(language, "status_error", message=message),
    )
    state.today_total, state.today_by_service = _today_usage(mock)
    state.yesterday_total = _yesterday_total(mock)
    state.show_install_button = False
    state.status_warning = True
    return state


def _today_total(
    mock: bool = False,
    entries: list[UsageEntry] | None = None,
) -> PeriodTotal:
    return _today_usage(mock, entries)[0]


def _history_entries_with_source(
    entries: list[UsageEntry],
) -> Iterator[tuple[UsageEntry, str]]:
    if isinstance(entries, _HistoryEntries):
        remaining = iter(entries)
        start = 0
        for card, end in entries.source_ends:
            for entry in islice(remaining, end - start):
                yield entry, card
            start = end
        return

    for entry in entries:
        model = entry.model.rsplit("/", 1)[-1].lower()
        if model.startswith(("gpt-", "codex")):
            yield entry, "codex"
        elif model.startswith("gemini"):
            yield entry, "agy"
        else:
            service = model.split("-", 1)[0]
            yield entry, service if service in ("claude", "grok", "muse") else ""


def _today_usage(
    mock: bool = False,
    entries: list[UsageEntry] | None = None,
) -> tuple[PeriodTotal, tuple[tuple[str, int], ...]]:
    today = datetime.now().astimezone().date()
    if mock:
        return PeriodTotal(tokens=50_193_442, cost=45.20, day=today), (
            ("claude", 34_865_000),
            ("codex", 12_528_442),
            ("agy", 2_800_000),
        )

    try:
        start = datetime.combine(today, datetime_time.min).astimezone(UTC)
        end = datetime.combine(today + timedelta(days=1), datetime_time.min).astimezone(UTC)
        total_tokens = 0
        total_cost = 0.0
        service_tokens: dict[str, int] = {}

        if entries is None:
            fallback = _HistoryEntries()
            fallback.extend_source("claude", load_entries(hours_back=24))
            fallback.extend_source("codex", codex_loader.load_entries(hours_back=24))
            entries = fallback
        for entry, card in _history_entries_with_source(entries):
            if not start <= entry.timestamp < end:
                continue
            tokens = entry.total_tokens
            total_tokens += tokens
            total_cost += calculate_cost(entry)
            if card:
                service_tokens[card] = service_tokens.get(card, 0) + tokens
    except Exception:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("today totals load failed", exc_info=True)
        return PeriodTotal(), ()

    breakdown = tuple((card, tokens) for card, tokens in service_tokens.items() if tokens > 0)
    # An unclassified entry still counts toward the total, so omit an incomplete breakdown.
    if sum(tokens for _, tokens in breakdown) != total_tokens:
        breakdown = ()
    return PeriodTotal(tokens=total_tokens, cost=total_cost, day=today), breakdown


def _today_share_agy_tokens(day: date | None, *, mock: bool) -> int | None:
    if day is None:
        return None
    if mock:
        return 0  # Mock totals already include Antigravity.
    return sum(
        entry.total_tokens
        for entry in agy_loader.load_entries(hours_back=48)
        if entry.timestamp.astimezone().date() == day
    )


def _yesterday_total(
    mock: bool = False,
    entries: list[UsageEntry] | None = None,
) -> PeriodTotal:
    if mock:
        return PeriodTotal(tokens=48_200_000, cost=41.10)

    try:
        yesterday = datetime.now().astimezone().date() - timedelta(days=1)
        start = datetime.combine(yesterday, datetime_time.min).astimezone(UTC)
        end = datetime.combine(yesterday + timedelta(days=1), datetime_time.min).astimezone(UTC)
        all_entries = (
            entries
            if entries is not None
            else list(load_entries(hours_back=48)) + codex_loader.load_entries(hours_back=48)
        )
        selected = [entry for entry in all_entries if start <= entry.timestamp < end]
        total_tokens = sum(entry.total_tokens for entry in selected)
        total_cost = sum(calculate_cost(entry) for entry in selected)
    except Exception:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("yesterday totals load failed", exc_info=True)
        return PeriodTotal()

    return PeriodTotal(tokens=total_tokens, cost=total_cost)
