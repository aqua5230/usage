# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import contextlib
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from itertools import chain
import json
import logging
import math
import os
from pathlib import Path
import tempfile
import threading
import time
from typing import Any, NotRequired, TypedDict, cast

from loaders import agy_loader, cache_quarantine, codex_loader, history_loader
from loaders.claude_paths import claude_config_dirs
from analyzer import claude_activity, persona_loader
from analyzer import subscription
from adapters import agy, claude, codex, grok, muse
from adapters.types import AgentInfo, UsageEntry
from usage_common.file_lock import LockTimeout, exclusive_file_lock
from usage_common.pricing import calculate_cost, is_model_priced

from .aggregator import aggregate_sessions
from .report_recent_hours import RecentHours, build_recent_hours
from . import (
    diagnoser,
    dispatch_ledger,
    ledger_backfill,
    ledger_legacy_backfill,
    quota_projects,
    quota_usage,
    usage_snapshot,
)

logger = logging.getLogger(__name__)

AGENT_LOADERS = {
    "claude-code": claude,
    "codex": codex,
    "antigravity": agy,
    "grok": grok,
    "muse": muse,
}
AGENT_NAMES = {"claude-code": "Claude Code", "codex": "Codex"}
_YEAR_WEEKS = 53
YEAR_CACHE_PATH = Path(os.path.expanduser("~/.usage/year_cache.json"))
YEAR_LEDGER_PATH = YEAR_CACHE_PATH.with_name("year_ledger.json")
YEAR_CACHE_TTL_SECONDS = 6 * 3600
_YEAR_CACHE_SCHEMA = 16
_YEAR_LEDGER_SCHEMA = 1
_LEDGER_AGENT_VERSIONS: dict[str, int] = usage_snapshot.AGENT_VERSIONS
_year_ledger_lock = threading.RLock()
_year_ledger_lock_depth = 0
_YEAR_LEDGER_TRIM_BUFFER_DAYS = 60


class _YearDay(TypedDict):
    total_tokens: int
    cost: float
    model_tokens: dict[str, int]
    project_tokens: dict[str, int]
    agent_tokens: dict[str, int]
    sessions: int
    agent_versions: NotRequired[dict[str, int]]


class _YearLedger(TypedDict):
    schema_version: int
    days: dict[str, _YearDay]


class SummaryReportData(TypedDict):
    total_tokens: int
    input_tokens: int
    output_tokens: int
    cache_creation_tokens: int
    cache_read_tokens: int
    cost_usd: float
    sessions: int
    messages: int
    active_days: int
    total_days: int
    projects: int


class AgentReportRow(TypedDict):
    id: str
    name: str
    tokens: int
    input_tokens: int
    output_tokens: int
    cache_creation_tokens: int
    cache_read_tokens: int
    cost: float
    sessions: int
    messages: int
    pct: float


class ProjectReportRow(TypedDict):
    project: str
    tokens: int
    cost: float
    cost_known: bool
    sessions: int
    pct: float
    is_unattributed: NotRequired[bool]


class ModelReportRow(TypedDict):
    model: str
    tokens: int
    cost: float
    cost_known: bool
    pct: float
    top_project: str | None


class AgentModelReportRow(TypedDict):
    agent_id: str
    name: str
    tokens: int
    cost: float
    cost_known: bool
    pct: float
    models: list[ModelReportRow]


class DailyTrendPoint(TypedDict):
    date: str
    tokens: int
    cost: float


class TopSessionReportRow(TypedDict):
    start_time: str
    project: str
    model: str
    duration_min: float
    tokens: int
    cost: float
    title: NotRequired[str]
    dispatched: NotRequired[bool]


class CubeAgentData(TypedDict):
    id: str
    name: str


class CubeModelData(TypedDict):
    name: str
    cost_known: bool


class CubePrevData(TypedDict):
    period: str
    tokens: float
    cost: float
    usual_week: NotRequired[bool]


class CubeReportData(TypedDict):
    today: NotRequired[str]
    claude_activity_dates: NotRequired[list[str]]
    unknown_ledger_dates: NotRequired[list[str]]
    prev: NotRequired[CubePrevData]
    # First day of a fixed period; "dates" only lists days with records.
    date_from: NotRequired[str]
    dates: list[str]
    agents: list[CubeAgentData]
    models: list[CubeModelData]
    projects: list[str]
    rows: list[list[float]]


class SessionRowData(TypedDict):
    date_idx: int
    project_idx: int
    model_idx: int
    start_time: str
    duration_min: float
    tokens: int
    cost: float
    title: NotRequired[str]
    dispatched: NotRequired[bool]


class ComparisonReportData(TypedDict):
    period: str
    has_prev: bool
    prev_tokens: float
    prev_cost: float
    # Set when the baseline is an average week over the previous four, not the previous period.
    usual_week: NotRequired[bool]


class PersonaReportData(TypedDict):
    hour_histogram: list[int]
    recent_titles: list[str]
    top_projects: NotRequired[list[tuple[str, int]]]


class ContributionDay(TypedDict):
    date: str
    tokens: int
    level: int


class BusiestDay(TypedDict):
    date: str
    tokens: int


class ContributionReportData(TypedDict):
    first_active_date: str | None
    weeks: list[list[ContributionDay]]
    start: str
    end: str
    max_tokens: int
    total_tokens: int
    active_days: int
    current_streak: int
    longest_streak: int
    busiest_day: BusiestDay | None


class YearRank(TypedDict):
    name: str
    pct: float


class WrappedReportData(TypedDict):
    top_projects: list[YearRank]
    top_models: list[YearRank]
    unknown_project_pct: float
    unknown_model_pct: float
    cost_recorded_from: NotRequired[str | None]
    year_label: str
    weeks: int
    total_tokens: int
    agent_tokens: dict[str, int]
    total_cost: float
    active_days: int
    total_sessions: int
    top_model: str | None
    top_project: str | None
    busiest_day: BusiestDay | None
    longest_streak: int
    claude_tokens: int
    codex_tokens: int
    beast: str | None


class YearReportData(TypedDict):
    contribution: ContributionReportData
    wrapped: WrappedReportData


class _ReportDataRequired(TypedDict):
    period: str
    period_label: str
    date_from: str
    date_to: str
    summary: SummaryReportData
    by_agent: list[AgentReportRow]
    by_project: list[ProjectReportRow]
    by_model: list[ModelReportRow]
    daily_trend: list[DailyTrendPoint]
    top_sessions: list[TopSessionReportRow]
    comparison: ComparisonReportData
    subscriptions: list[dict[str, str | None]]
    persona: PersonaReportData | None
    contribution: ContributionReportData
    wrapped: WrappedReportData


class ReportData(_ReportDataRequired, total=False):
    claude_missing_days: int
    claude_missing_dates: list[str]
    by_agent_model: list[AgentModelReportRow]
    cube: CubeReportData
    sessions: list[SessionRowData]
    dispatch_ledger: dispatch_ledger.LedgerData
    quota_usage: quota_usage.QuotaUsage
    quota_projects: list[quota_projects.QuotaProjects]
    weekly_quotas: list[quota_projects.WeeklyQuota]
    recent_hours: RecentHours


@dataclass(frozen=True)
class _PeriodSpec:
    persona_days: int
    has_comparison: bool


# 每個時間範圍的所有屬性集中在這一張表 —— 加新範圍只改這裡，
# 不再散落到多個函式各維護一份名單（那正是 last30 漏掉前期比較的根因）。
PERIOD_SPECS: dict[str, _PeriodSpec] = {
    "today": _PeriodSpec(persona_days=1, has_comparison=False),
    "week": _PeriodSpec(persona_days=7, has_comparison=True),
    "last7": _PeriodSpec(persona_days=7, has_comparison=True),
    "month": _PeriodSpec(persona_days=30, has_comparison=True),
    # last30 刻意不做前期比較：它是預設/最常開的報告，做比較要多載一倍歷史
    # （v0.11.6「faster Codex reports」的效能取捨，由 test_report_last30_uses_expected_codex_hours_back 守護）。
    "last30": _PeriodSpec(persona_days=30, has_comparison=False),
    "all": _PeriodSpec(persona_days=3650, has_comparison=False),
}
# 未知 period 的保底：與收斂前各名單對未列出 period 的行為一致。
_USUAL_WEEKS = 4
_DEFAULT_PERIOD_SPEC = _PeriodSpec(persona_days=30, has_comparison=False)


def _period_spec(period: str) -> _PeriodSpec:
    return PERIOD_SPECS.get(period, _DEFAULT_PERIOD_SPEC)


def _entry_date(entry: UsageEntry) -> date:
    ts = entry.timestamp
    if ts.tzinfo:
        ts = ts.astimezone()
    return ts.date()


def _session_start_text(ts: datetime) -> str:
    if ts.tzinfo:
        ts = ts.astimezone()
    return ts.strftime("%Y-%m-%d %H:%M")


def _period_bounds(period: str, today: date) -> tuple[date | None, date]:
    if period == "today":
        return today, today
    if period == "week":
        return today - timedelta(days=today.weekday()), today
    if period == "last7":
        return today - timedelta(days=6), today
    if period == "month":
        return today.replace(day=1), today
    if period == "all":
        return None, today
    if period == "last30":
        return today - timedelta(days=29), today
    return today.replace(day=1), today


def _load_agent_entries(
    agent: AgentInfo,
    hours_back: int = 0,
) -> list[UsageEntry]:
    if agent.id == "claude-code":
        return _load_claude_entries(hours_back)
    if agent.id == "codex":
        return _load_codex_entries(hours_back)
    loader = AGENT_LOADERS.get(agent.id)
    if loader is None:
        return []
    entries: list[UsageEntry] = loader.load_entries(hours_back=hours_back)
    for entry in entries:
        entry.agent_id = agent.id
    return entries


def load_history_entries(
    agents: list[AgentInfo], date_from: date, date_to: date
) -> list[UsageEntry]:
    hours_back = ((date_to - date_from).days + 2) * 24
    return [
        entry
        for agent in agents
        for entry in _load_agent_entries(agent, hours_back)
        if date_from <= _entry_date(entry) <= date_to and not ledger_backfill.is_ledger_entry(entry)
    ]


def _load_claude_entries(hours_back: int) -> list[UsageEntry]:
    """Read through history_loader's disk cache; a full parse takes 20+ seconds on big logs."""
    entries: list[Any] = [
        claude.UsageEntry(
            timestamp=entry.timestamp,
            session_id=entry.session_id,
            message_id=entry.message_id,
            request_id=entry.request_id,
            model=entry.model,
            input_tokens=entry.input_tokens,
            output_tokens=entry.output_tokens,
            cache_creation_tokens=entry.cache_creation_tokens,
            cache_read_tokens=entry.cache_read_tokens,
            cost_usd=entry.cost_usd,
            project=entry.project,
            agent_id="claude-code",
            cache_creation_1h_tokens=entry.cache_creation_1h_tokens,
        )
        for entry in history_loader.load_entries(hours_back=hours_back)
    ]
    # With CLAUDE_CONFIG_DIR set, history_loader skips the default folders the report also covers.
    cached_dirs = {path / "projects" for path in claude_config_dirs()}
    extra_dirs = {Path(path) for path in claude.get_claude_dirs()} - cached_dirs
    seen = {entry.dedup_key for entry in entries}
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours_back) if hours_back > 0 else None
    for base in extra_dirs:
        for path in base.rglob("*.jsonl"):
            with contextlib.suppress(OSError):
                if cutoff is None or path.stat().st_mtime >= cutoff.timestamp():
                    project = claude.extract_project_from_dir(path, base)
                    claude.parse_jsonl(path, project, entries, seen, cutoff, projects_dir=base)
    entries.sort(key=lambda entry: entry.timestamp)
    return entries


def _load_codex_entries(hours_back: int) -> list[UsageEntry]:
    return [
        UsageEntry(
            timestamp=entry.timestamp,
            session_id=entry.session_id,
            message_id=entry.message_id,
            request_id=entry.request_id,
            model=entry.model,
            input_tokens=entry.input_tokens,
            output_tokens=entry.output_tokens,
            cache_creation_tokens=entry.cache_creation_tokens,
            cache_read_tokens=entry.cache_read_tokens,
            cost_usd=entry.cost_usd,
            project=entry.project,
            agent_id="codex",
            message_count=getattr(entry, "message_count", 1),
        )
        for entry in codex_loader.load_entries(hours_back=hours_back)
    ]


def _pct(value: int, total: int) -> float:
    return math.floor(value / total * 100 * 10 + 0.5) / 10 if total else 0.0


def _round_cost(value: float) -> float:
    return round(value, 4)


def _load_persona_for_period(period: str) -> tuple[PersonaReportData | None, dict[str, str]]:
    """Return the persona and every conversation title found in the same pass."""
    # Busy hours describe the past year, even when the report covers a shorter period.
    days_back = max(_period_spec(period).persona_days, persona_loader.HOURS_DAYS)
    try:
        profile = persona_loader.load_report_profile(days_back)
    except Exception:
        return None, {}
    return {
        "hour_histogram": list(profile.hour_histogram),
        "recent_titles": list(profile.recent_titles),
    }, profile.titles_by_session


def _empty_comparison(period: str) -> ComparisonReportData:
    return {
        "period": period,
        "has_prev": False,
        "prev_tokens": 0,
        "prev_cost": 0.0,
    }


def _comparison_days(period: str, date_from: date, date_to: date) -> int:
    """Return how many days before ``date_from`` the comparison may need."""
    return 7 * _USUAL_WEEKS if period == "last7" else (date_to - date_from).days + 1


def _build_comparison(
    raw_entries: list[UsageEntry],
    entry_dates: dict[int, date],
    period: str,
    date_from: date,
    date_to: date,
    first_recorded: date | None = None,
) -> ComparisonReportData:
    if not _period_spec(period).has_comparison:
        return _empty_comparison(period)

    total_days = (date_to - date_from).days + 1
    prev_date_to = date_from - timedelta(days=1)
    prev_date_from = prev_date_to - timedelta(days=total_days - 1)
    # One week swings too much to be a baseline, so 7 days compare with the four before them.
    usual_from = date_from - timedelta(days=_comparison_days(period, date_from, date_to))
    usual_week = period == "last7" and first_recorded is not None and first_recorded <= usual_from
    weeks = 1
    if usual_week:
        prev_date_from, weeks = usual_from, _USUAL_WEEKS
    prev_entries = [
        entry for entry in raw_entries if prev_date_from <= entry_dates[id(entry)] <= prev_date_to
    ]

    prev_tokens = sum(entry.total_tokens for entry in prev_entries)
    prev_cost = sum(calculate_cost(entry) for entry in prev_entries)

    result: ComparisonReportData = {
        "period": period,
        "has_prev": bool(prev_entries),
        "prev_tokens": prev_tokens / weeks if usual_week else prev_tokens,
        "prev_cost": _round_cost(prev_cost / weeks),
    }
    if usual_week:
        result["usual_week"] = True
    return result


def _top_project(project_tokens: dict[str, int]) -> str | None:
    named = {name: tokens for name, tokens in project_tokens.items() if name != "unknown"}
    if not named:
        return None
    return max(named.items(), key=lambda item: item[1])[0]


def _streaks(
    active_dates: set[date],
    start: date,
    end: date,
) -> tuple[int, int]:
    current_streak = 0
    cursor = end
    while cursor >= start and cursor in active_dates:
        current_streak += 1
        cursor -= timedelta(days=1)

    longest_streak = 0
    streak = 0
    cursor = start
    while cursor <= end:
        if cursor in active_dates:
            streak += 1
            longest_streak = max(longest_streak, streak)
        else:
            streak = 0
        cursor += timedelta(days=1)
    return current_streak, longest_streak


def _contribution_thresholds(active_tokens: list[int]) -> list[int]:
    sorted_tokens = sorted(tokens for tokens in active_tokens if tokens > 0)
    if not sorted_tokens:
        return []

    last_index = len(sorted_tokens) - 1
    return [
        sorted_tokens[min(last_index, (len(sorted_tokens) * quartile - 1) // 4)]
        for quartile in range(1, 5)
    ]


def _contribution_level(tokens: int, thresholds: list[int]) -> int:
    if tokens <= 0 or not thresholds:
        return 0
    for level, threshold in enumerate(thresholds, start=1):
        if tokens <= threshold:
            return level
    return 4


def _empty_year_ledger() -> _YearLedger:
    return {
        "schema_version": _YEAR_LEDGER_SCHEMA,
        "days": {},
    }


def _token_map(value: object) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    tokens: dict[str, int] = {}
    for key, raw_tokens in value.items():
        if (
            isinstance(key, str)
            and isinstance(raw_tokens, int)
            and not isinstance(raw_tokens, bool)
        ):
            tokens[key] = raw_tokens
    return tokens


def _normalize_project_tokens(tokens: dict[str, int]) -> dict[str, int]:
    normalized: dict[str, int] = {}
    for key, count in tokens.items():
        project = key.removesuffix(".git") or key
        normalized[project] = normalized.get(project, 0) + count
    return normalized


def _normalize_model_tokens(tokens: dict[str, int]) -> dict[str, int]:
    # Ledger days written before agy names were normalized keep raw IDs such as
    # gemini-3.8-flash-n; fold them into the priced name live entries use.
    normalized: dict[str, int] = {}
    for key, count in tokens.items():
        model = agy._normalize_model(key)
        normalized[model] = normalized.get(model, 0) + count
    return normalized


def _year_day_from_json(value: object) -> _YearDay | None:
    if not isinstance(value, dict):
        return None
    total_tokens = value.get("total_tokens")
    cost = value.get("cost")
    sessions = value.get("sessions")
    if (
        not isinstance(total_tokens, int)
        or isinstance(total_tokens, bool)
        or not isinstance(cost, int | float)
        or isinstance(cost, bool)
        or not isinstance(sessions, int)
        or isinstance(sessions, bool)
    ):
        return None
    agent_tokens = _token_map(value.get("agent_tokens"))
    model_tokens = _token_map(value.get("model_tokens"))
    # The earliest days did not record agents.
    if not agent_tokens or agent_tokens.get("antigravity", 0) > 0:
        model_tokens = _normalize_model_tokens(model_tokens)
    day: _YearDay = {
        "total_tokens": total_tokens,
        "cost": float(cost),
        "model_tokens": model_tokens,
        "project_tokens": _normalize_project_tokens(_token_map(value.get("project_tokens"))),
        "agent_tokens": agent_tokens,
        "sessions": sessions,
    }
    if "agent_versions" in value:
        day["agent_versions"] = _token_map(value.get("agent_versions"))
    if (
        day["agent_tokens"].get("antigravity", 0) > 0
        and day.get("agent_versions", {}).get("antigravity", 0)
        < _LEDGER_AGENT_VERSIONS["antigravity"]
    ):
        projects = day["project_tokens"]
        remaining = day["agent_tokens"]["antigravity"]
        for name in sorted(agy_loader.LEGACY_FALSE_PROJECTS):
            moved = min(projects.get(name, 0), remaining)
            if moved <= 0:
                continue
            remaining -= moved
            projects[name] -= moved
            if not projects[name]:
                del projects[name]
            projects["unknown"] = projects.get("unknown", 0) + moved
    return day


@contextlib.contextmanager
def _year_ledger_guard() -> Iterator[None]:
    """Serialize year ledger read/merge/write across threads and processes."""
    global _year_ledger_lock_depth
    with _year_ledger_lock:
        if _year_ledger_lock_depth > 0:
            _year_ledger_lock_depth += 1
            try:
                yield
            finally:
                _year_ledger_lock_depth -= 1
            return
        lock_path = YEAR_LEDGER_PATH.with_name(f"{YEAR_LEDGER_PATH.name}.lock")
        with exclusive_file_lock(lock_path):
            _year_ledger_lock_depth += 1
            try:
                yield
            finally:
                _year_ledger_lock_depth -= 1


def _read_year_ledger(*, strict: bool = False) -> _YearLedger:
    """Read the ledger; strict raises when it exists but cannot be read right now."""
    try:
        with _year_ledger_guard():
            ledger = _read_year_ledger_unlocked()
            if ledger_legacy_backfill.backfill_days(ledger["days"]):
                _write_year_ledger(ledger)
            return ledger
    except LockTimeout:
        return _read_year_ledger_unlocked(quarantine_bad_file=False)
    except OSError:
        if strict:
            raise
        return _empty_year_ledger()


def _read_year_ledger_unlocked(*, quarantine_bad_file: bool = True) -> _YearLedger:
    try:
        with YEAR_LEDGER_PATH.open(encoding="utf-8") as file:
            ledger = json.load(file)
    except FileNotFoundError:
        return _empty_year_ledger()
    except OSError:
        if quarantine_bad_file:
            raise
        return _empty_year_ledger()
    except (UnicodeDecodeError, json.JSONDecodeError):
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning(
                "failed to read year ledger %s",
                YEAR_LEDGER_PATH,
                exc_info=True,
            )
        if quarantine_bad_file:
            cache_quarantine.quarantine(YEAR_LEDGER_PATH, "year ledger unreadable")
        return _empty_year_ledger()

    if not isinstance(ledger, dict):
        if quarantine_bad_file:
            cache_quarantine.quarantine(YEAR_LEDGER_PATH, "year ledger schema unreadable")
        return _empty_year_ledger()
    if ledger.get("schema_version") != _YEAR_LEDGER_SCHEMA:
        logger.warning(
            "year ledger schema mismatch in %s: expected %s, got %s; salvaging days",
            YEAR_LEDGER_PATH,
            _YEAR_LEDGER_SCHEMA,
            ledger.get("schema_version"),
        )
    raw_days = ledger.get("days")
    if not isinstance(raw_days, dict):
        if quarantine_bad_file:
            cache_quarantine.quarantine(YEAR_LEDGER_PATH, "year ledger schema unreadable")
        return _empty_year_ledger()

    days: dict[str, _YearDay] = {}
    for day_key, raw_day in raw_days.items():
        if not isinstance(day_key, str):
            continue
        try:
            date.fromisoformat(day_key)
        except ValueError:
            continue
        day = _year_day_from_json(raw_day)
        if day is not None:
            days[day_key] = day
    if quarantine_bad_file and raw_days and not days:
        cache_quarantine.quarantine(YEAR_LEDGER_PATH, "year ledger days unparseable")
        return _empty_year_ledger()
    return {
        "schema_version": _YEAR_LEDGER_SCHEMA,
        "days": days,
    }


def _write_year_ledger(ledger: _YearLedger) -> None:
    tmp_path: str | None = None
    try:
        YEAR_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=YEAR_LEDGER_PATH.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(ledger, file, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp_path, YEAR_LEDGER_PATH)
        tmp_path = None
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("failed to write year ledger %s: %s", YEAR_LEDGER_PATH, exc)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)


def _new_year_day() -> _YearDay:
    return {
        "total_tokens": 0,
        "cost": 0.0,
        "model_tokens": {},
        "project_tokens": {},
        "agent_tokens": {},
        "sessions": 0,
        "agent_versions": dict(_LEDGER_AGENT_VERSIONS),
    }


def _aggregate_year_days(
    entries: list[UsageEntry], entry_dates: Mapping[int, date] | None = None
) -> dict[str, _YearDay]:
    days: dict[str, _YearDay] = {}
    session_ids: dict[str, set[str]] = defaultdict(set)
    for entry in entries:
        day = _entry_date(entry) if entry_dates is None else entry_dates[id(entry)]
        day_key = day.isoformat()
        totals = days.setdefault(day_key, _new_year_day())
        entry_tokens = entry.total_tokens
        totals["total_tokens"] += entry_tokens
        totals["cost"] += calculate_cost(entry)
        totals["model_tokens"][entry.model or "unknown"] = (
            totals["model_tokens"].get(entry.model or "unknown", 0) + entry_tokens
        )
        totals["project_tokens"][entry.project or "unknown"] = (
            totals["project_tokens"].get(entry.project or "unknown", 0) + entry_tokens
        )
        totals["agent_tokens"][entry.agent_id or "unknown"] = (
            totals["agent_tokens"].get(entry.agent_id or "unknown", 0) + entry_tokens
        )
        session_ids[day_key].add(entry.session_id)

    for day_key, ids in session_ids.items():
        days[day_key]["sessions"] = len(ids)
    return days


def _with_current_agent_versions(day: _YearDay) -> _YearDay:
    return {
        "total_tokens": day["total_tokens"],
        "cost": day["cost"],
        "model_tokens": day["model_tokens"],
        "project_tokens": day["project_tokens"],
        "agent_tokens": day["agent_tokens"],
        "sessions": day["sessions"],
        "agent_versions": dict(_LEDGER_AGENT_VERSIONS),
    }


def _merge_year_days(days: dict[str, _YearDay], current_days: dict[str, _YearDay]) -> bool:
    snapshot_agent_tokens: dict[str, dict[str, int]] | None = None
    lowered = False
    for day_key, current_day in current_days.items():
        ledger_day = days.get(day_key)
        if ledger_day is None or current_day["total_tokens"] >= ledger_day["total_tokens"]:
            days[day_key] = _with_current_agent_versions(current_day)
        elif ledger_backfill.has_stale_agent_version(ledger_day):
            # The ledger has no session IDs, so trust a matching current snapshot.
            if snapshot_agent_tokens is None:
                snapshot_agent_tokens = usage_snapshot.current_day_agent_tokens(
                    usage_snapshot.read_snapshot()
                )
            if snapshot_agent_tokens.get(day_key) == current_day["agent_tokens"]:
                days[day_key] = _with_current_agent_versions(current_day)
                lowered = True
    return lowered


def _merge_year_ledger(
    current_days: dict[str, _YearDay],
    *,
    trim_before: date,
) -> _YearLedger:
    with _year_ledger_guard():
        # Writing after a failed read would replace the saved history.
        ledger = _read_year_ledger(strict=True)
        days = ledger["days"]
        lowered = _merge_year_days(days, current_days)

        ledger["days"] = {
            day_key: day
            for day_key, day in days.items()
            if date.fromisoformat(day_key) >= trim_before
        }
        _write_year_ledger(ledger)
        if lowered:
            # The year cache still holds the old totals; drop it so the next read rebuilds.
            with contextlib.suppress(OSError):
                YEAR_CACHE_PATH.unlink(missing_ok=True)
        return ledger


def _year_rank(bucket: Mapping[str, int], total: int) -> tuple[list[YearRank], float]:
    named = sorted(
        (
            (name, count)
            for name, count in bucket.items()
            if name not in {"", "unknown"} and count > 0
        ),
        key=lambda item: (-item[1], item[0]),
    )
    if total <= 0:
        return [], 0.0
    return (
        [{"name": name, "pct": count / total * 100} for name, count in named[:3]],
        max(0, total - sum(count for _, count in named)) / total * 100,
    )


def _build_year_output_from_ledger(
    ledger: _YearLedger,
    *,
    grid_start: date,
    grid_end: date,
    today: date,
) -> YearReportData:
    daily_tokens: dict[date, int] = {}
    model_tokens: dict[str, int] = defaultdict(int)
    project_tokens: dict[str, int] = defaultdict(int)
    agent_tokens: dict[str, int] = defaultdict(int)
    total_tokens = 0
    total_cost = 0.0
    total_sessions = 0

    for day_key, day in ledger["days"].items():
        day_date = date.fromisoformat(day_key)
        if not grid_start <= day_date <= today:
            continue
        daily_tokens[day_date] = day["total_tokens"]
        total_tokens += day["total_tokens"]
        total_cost += day["cost"]
        total_sessions += day["sessions"]
        for model, tokens in day["model_tokens"].items():
            model_tokens[model] += tokens
        for project, tokens in day["project_tokens"].items():
            project_tokens[project] += tokens
        for agent_id, tokens in day["agent_tokens"].items():
            agent_tokens[agent_id] += tokens

    active_dates = {day for day, tokens in daily_tokens.items() if tokens > 0} | {
        day for day in claude_activity.activity_dates() if grid_start <= day <= today
    }
    active_days = len(active_dates)
    contribution_thresholds = _contribution_thresholds(list(daily_tokens.values()))
    max_tokens = max(daily_tokens.values(), default=0)
    busiest_day: BusiestDay | None = None
    if max_tokens > 0:
        busiest_date = min(day for day, tokens in daily_tokens.items() if tokens == max_tokens)
        busiest_day = {
            "date": busiest_date.isoformat(),
            "tokens": max_tokens,
        }

    current_streak, longest_streak = _streaks(active_dates, grid_start, today)

    weeks: list[list[ContributionDay]] = []
    cursor = grid_start
    while cursor <= grid_end:
        week: list[ContributionDay] = []
        for _ in range(7):
            tokens = daily_tokens.get(cursor, 0) if cursor <= today else 0
            week.append(
                {
                    "date": cursor.isoformat(),
                    "tokens": tokens,
                    "level": _contribution_level(tokens, contribution_thresholds)
                    or int(cursor in active_dates),
                }
            )
            cursor += timedelta(days=1)
        weeks.append(week)

    claude_tokens = agent_tokens.get("claude-code", 0)
    codex_tokens = agent_tokens.get("codex", 0)
    beast = None
    if claude_tokens or codex_tokens:
        beast = "phoenix" if claude_tokens >= codex_tokens else "dragon"

    first_active = min(active_dates, default=None)
    contribution: ContributionReportData = {
        "first_active_date": first_active.isoformat() if first_active else None,
        "weeks": weeks,
        "start": grid_start.isoformat(),
        "end": today.isoformat(),
        "max_tokens": max_tokens,
        "total_tokens": total_tokens,
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "busiest_day": busiest_day,
    }
    top_projects, unknown_project_pct = _year_rank(project_tokens, total_tokens)
    top_models, unknown_model_pct = _year_rank(model_tokens, total_tokens)
    wrapped: WrappedReportData = {
        "top_projects": top_projects,
        "top_models": top_models,
        "unknown_project_pct": unknown_project_pct,
        "unknown_model_pct": unknown_model_pct,
        "cost_recorded_from": min(
            (
                key
                for key, day in ledger["days"].items()
                if grid_start <= date.fromisoformat(key) <= today and day["cost"] > 0
            ),
            default=None,
        ),
        "year_label": str(today.year),
        "weeks": len(weeks),
        "total_tokens": total_tokens,
        "agent_tokens": dict(agent_tokens),
        "total_cost": _round_cost(total_cost),
        "active_days": active_days,
        "total_sessions": total_sessions,
        "top_model": top_models[0]["name"] if top_models else None,
        "top_project": top_projects[0]["name"] if top_projects else None,
        "busiest_day": busiest_day,
        "longest_streak": longest_streak,
        "claude_tokens": claude_tokens,
        "codex_tokens": codex_tokens,
        "beast": beast,
    }
    return {
        "contribution": contribution,
        "wrapped": wrapped,
    }


def _year_grid_bounds(today: date) -> tuple[date, date]:
    grid_end = today + timedelta(days=(5 - today.weekday()) % 7)
    grid_start = grid_end - timedelta(days=_YEAR_WEEKS * 7 - 1)
    return grid_start, grid_end


def build_year_data(agents: list[AgentInfo]) -> YearReportData:
    data, _ = _build_year_data(agents)
    return data


def _build_year_data(agents: list[AgentInfo]) -> tuple[YearReportData, bool]:
    """Return the year report and whether the ledger merge finished without a timeout."""
    today = datetime.now().astimezone().date()
    grid_start, grid_end = _year_grid_bounds(today)
    hours_back = ((today - grid_start).days + 2) * 24

    raw_entries: list[UsageEntry] = []
    for agent in agents:
        raw_entries.extend(_load_agent_entries(agent, hours_back))

    entries = [entry for entry in raw_entries if grid_start <= _entry_date(entry) <= today]

    current_days = _aggregate_year_days(entries)
    cacheable = True
    try:
        ledger = _merge_year_ledger(
            current_days,
            trim_before=grid_start - timedelta(days=_YEAR_LEDGER_TRIM_BUFFER_DAYS),
        )
    except (LockTimeout, OSError):
        ledger = _read_year_ledger_unlocked(quarantine_bad_file=False)
        _merge_year_days(ledger["days"], current_days)
        cacheable = False
    data = _build_year_output_from_ledger(
        ledger,
        grid_start=grid_start,
        grid_end=grid_end,
        today=today,
    )
    return data, cacheable


def persist_year_entries(entries: list[UsageEntry], today: date) -> _YearLedger:
    grid_start, _ = _year_grid_bounds(today)
    return _merge_year_ledger(
        _aggregate_year_days(entries),
        trim_before=grid_start - timedelta(days=_YEAR_LEDGER_TRIM_BUFFER_DAYS),
    )


def _load_year_data_cached(agents: list[AgentInfo], *, refresh: bool = False) -> YearReportData:
    cached = None if refresh else _read_year_cache(agents)
    if cached is not None:
        return _year_with_activity(cast(YearReportData, cached), claude_activity.activity_dates())

    data, cacheable = _build_year_data(agents)
    if cacheable:
        _write_year_cache(data, agents)
    return data


def _has_verified_year_recount(
    snapshot: usage_snapshot.UsageSnapshot,
    ledger_days: Mapping[str, _YearDay],
    entries: Sequence[UsageEntry],
    entry_dates: Mapping[int, date],
    today: date,
) -> bool:
    """Check whether this report's live data can lower a stale year ledger day."""
    grid_start, _ = _year_grid_bounds(today)
    start_key, end_key = grid_start.isoformat(), today.isoformat()
    stale_days = {
        key
        for key, day in ledger_days.items()
        if start_key <= key <= end_key and ledger_backfill.has_stale_agent_version(day)
    }
    if not stale_days:
        return False

    verified_days = usage_snapshot.current_day_agent_tokens(snapshot)
    live_days = {
        entry_dates[id(entry)].isoformat()
        for entry in entries
        if not usage_snapshot.is_replayed_entry(entry)
    }
    return any(
        sum(verified_days[key].values()) < ledger_days[key]["total_tokens"]
        for key in stale_days & live_days & verified_days.keys()
    )


def _year_with_activity(data: YearReportData, dates: frozenset[date]) -> YearReportData:
    """Recount activity from the fixed grid without changing its token values."""
    contribution = data["contribution"]
    start, end = contribution["start"], contribution["end"]
    active = {
        date.fromisoformat(day["date"])
        for week in contribution["weeks"]
        for day in week
        if start <= day["date"] <= end and day["tokens"] > 0
    }
    active.update(day for day in dates if start <= day.isoformat() <= end)
    current_streak, longest_streak = _streaks(
        active, date.fromisoformat(start), date.fromisoformat(end)
    )
    first_active = min(active, default=None)
    weeks: list[list[ContributionDay]] = [
        [
            {
                **day,
                "level": day["level"]
                if day["tokens"] > 0
                else int(date.fromisoformat(day["date"]) in active),
            }
            for day in week
        ]
        for week in contribution["weeks"]
    ]
    return {
        "contribution": {
            **contribution,
            "first_active_date": first_active.isoformat() if first_active else None,
            "weeks": weeks,
            "active_days": len(active),
            "current_streak": current_streak,
            "longest_streak": longest_streak,
        },
        "wrapped": {
            **data["wrapped"],
            "active_days": len(active),
            "longest_streak": longest_streak,
        },
    }


def _year_cache_scope(agents: list[AgentInfo]) -> dict[str, Any]:
    """The day and agents a cached year covers; a change in either needs a rebuild."""
    return {
        "today": datetime.now().astimezone().date().isoformat(),
        "agents": sorted(agent.id for agent in agents),
    }


def _read_year_cache(agents: list[AgentInfo]) -> dict[str, Any] | None:
    try:
        with YEAR_CACHE_PATH.open(encoding="utf-8") as file:
            cache = json.load(file)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("failed to read year cache %s", YEAR_CACHE_PATH, exc_info=True)
        return None

    if not isinstance(cache, dict):
        return None
    if cache.get("schema_version") != _YEAR_CACHE_SCHEMA:
        return None

    if cache.get("scope") != _year_cache_scope(agents):
        return None

    cached_at = cache.get("cached_at")
    if not isinstance(cached_at, int | float):
        return None
    if (time.time() - float(cached_at)) > YEAR_CACHE_TTL_SECONDS:
        return None

    data = cache.get("data")
    return data if isinstance(data, dict) else None


def _write_year_cache(data: YearReportData, agents: list[AgentInfo]) -> None:
    tmp_path: str | None = None
    try:
        YEAR_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=YEAR_CACHE_PATH.parent, suffix=".tmp")
        payload = {
            "schema_version": _YEAR_CACHE_SCHEMA,
            "cached_at": time.time(),
            "scope": _year_cache_scope(agents),
            # Activity is read afresh per report, so disk retains token-only counts, streaks and levels.
            "data": _year_with_activity(data, frozenset()),
        }
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(tmp_path, YEAR_CACHE_PATH)
        tmp_path = None
    except Exception as exc:
        if os.environ.get("USAGE_DEBUG") == "1":
            logger.warning("failed to write year cache %s: %s", YEAR_CACHE_PATH, exc)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.unlink(tmp_path)


def serialize_diagnosis(
    result: diagnoser.DiagnosisResult,
    *,
    total_corpus_tokens: int,
) -> dict[str, Any]:
    waste_pct = (
        result.total_waste_tokens / total_corpus_tokens * 100 if total_corpus_tokens else 0.0
    )
    fixable_pct = (
        result.fixable_waste_tokens / total_corpus_tokens * 100 if total_corpus_tokens else 0.0
    )
    return {
        "has_data": result.has_data,
        "total_waste_usd": _round_cost(result.total_waste_usd),
        "monthly_savings_estimate_usd": _round_cost(result.monthly_savings_estimate_usd),
        "total_waste_tokens": int(result.total_waste_tokens),
        "fixable_waste_tokens": int(result.fixable_waste_tokens),
        "total_corpus_tokens": int(total_corpus_tokens),
        "waste_pct": round(waste_pct, 1),
        "fixable_pct": round(fixable_pct, 1),
        "findings": [
            {
                "severity": finding.severity,
                "kind": finding.kind,
                "headline_plain": finding.headline_plain,
                "headline_detail": finding.headline_detail,
                "estimated_waste_usd": _round_cost(finding.estimated_waste_usd),
                "estimated_waste_tokens": int(finding.estimated_waste_tokens),
                "items": finding.items,
            }
            for finding in result.findings
        ],
        "suggested_claudeignore": result.suggested_claudeignore,
    }


def build_report_data(agents: list[AgentInfo], period: str = "month") -> ReportData:
    """
    period: "today" | "week" | "last7" | "month" | "all"
    回傳 dict，包含：
      period_label: str
      date_from: str
      date_to: str
      summary: dict
      by_agent: list[dict]
      by_project: list[dict]
      by_model: list[dict]
      daily_trend: list[dict]
      top_sessions: list[dict]
    """
    local_now = datetime.now().astimezone()
    today = local_now.date()
    now = local_now.astimezone(timezone.utc)
    date_from, date_to = _period_bounds(period, today)
    fixed_period = date_from is not None
    hours_back = 0 if date_from is None else ((date_to - date_from).days + 2) * 24
    if date_from is not None and _period_spec(period).has_comparison:
        prev_date_from = date_from - timedelta(days=_comparison_days(period, date_from, date_to))
        hours_back = ((date_to - prev_date_from).days + 2) * 24

    # The report always compares the last 14 days, however short its own period is.
    # Loading goes back a few more, so the first of those days is never cut short.
    preload_hours = 16 * 24 if 0 < hours_back < 16 * 24 else 8 * 24 if not hours_back else 0
    preloaded = (
        [entry for agent in agents for entry in _load_agent_entries(agent, preload_hours)]
        if preload_hours
        else []
    )
    week_start = now - timedelta(days=8)
    weekly_preloaded = (
        [entry for entry in preloaded if entry.timestamp.astimezone(timezone.utc) >= week_start]
        if hours_back < 8 * 24
        else None
    )
    raw_entries: list[UsageEntry] = []
    for agent in agents:
        raw_entries.extend(_load_agent_entries(agent, hours_back))
    entry_dates = {id(entry): _entry_date(entry) for entry in raw_entries}

    recent_hours = build_recent_hours(
        chain(raw_entries, preloaded),
        AGENT_NAMES | {agent.id: agent.name for agent in agents},
        local_now,
    )

    ledger_days = _read_year_ledger()["days"]
    activity_dates = claude_activity.activity_dates()
    earliest_live = min(entry_dates.values()) if entry_dates else None
    earliest_snap = usage_snapshot.earliest_date()
    earliest_ledger = min(
        (
            date.fromisoformat(day)
            for day, value in ledger_days.items()
            if any(tokens > 0 for tokens in value["agent_tokens"].values())
        ),
        default=None,
    )
    earliest_candidates = [
        day for day in (earliest_live, earliest_snap, earliest_ledger) if day is not None
    ]
    first_recorded = min(earliest_candidates, default=None)
    if date_from is None:
        earliest_activity = min((day for day in activity_dates if day <= date_to), default=None)
        if earliest_activity is not None:
            earliest_candidates.append(earliest_activity)
        date_from = min(earliest_candidates) if earliest_candidates else date_to

    span_from = date_from
    if _period_spec(period).has_comparison:
        span_from = date_from - timedelta(days=_comparison_days(period, date_from, date_to))
    span_to = date_to
    if entry_dates:
        span_from = min(span_from, min(entry_dates.values()))
        span_to = max(span_to, max(entry_dates.values()))
    raw_entries, entry_dates = usage_snapshot.merge_live_with_snapshot(
        raw_entries, entry_dates, span_from, span_to
    )
    raw_entries, entry_dates = ledger_backfill.merge_with_ledger(
        raw_entries, entry_dates, ledger_days, span_from, span_to
    )

    weekly_entries = raw_entries if weekly_preloaded is None else weekly_preloaded
    weekly_entries = [
        entry for entry in weekly_entries if not ledger_backfill.is_ledger_entry(entry)
    ]
    windows = dispatch_ledger.load_windows()
    group_estimates, reset_sessions = dispatch_ledger.estimate_sessions(
        weekly_entries, windows, now
    )
    # A reading from before the last reset describes a week that is already over.
    used_pct = {key: window.used_pct for key, window in windows.items() if window.resets_at > now}
    ledger_data = dispatch_ledger.build_ledger(group_estimates, now, reset_sessions, used_pct)
    ledger_owners = ledger_data.get("owners", {})
    ledger_titles = ledger_data.get("owner_titles", {})
    # A short report must still see the folders Claude worked in earlier in the week.
    claude_projects = {
        entry.project
        for entry in (*raw_entries, *weekly_entries)
        if entry.agent_id == "claude-code"
    }
    quota_entries = quota_usage.credit_scratch_projects(
        weekly_entries, ledger_owners, claude_projects
    )
    # The snapshot keeps the folder names as recorded; only this report credits the sender.
    recorded_entries = raw_entries
    raw_entries = quota_usage.credit_scratch_projects(
        recorded_entries, ledger_owners, claude_projects
    )
    entry_dates |= {
        id(credited): entry_dates[id(recorded)]
        for recorded, credited in zip(recorded_entries, raw_entries, strict=True)
    }

    entries = [entry for entry in raw_entries if date_from <= entry_dates[id(entry)] <= date_to]

    real_entries = [entry for entry in entries if not ledger_backfill.is_ledger_entry(entry)]
    total_tokens = sum(entry.total_tokens for entry in entries)
    total_cost = 0.0
    session_ids = {entry.session_id for entry in real_entries}
    claude_dates = frozenset(day for day in activity_dates if date_from <= day <= date_to)
    active_dates = {
        entry_dates[id(entry)] for entry in entries if entry.total_tokens > 0
    } | claude_dates
    claude_token_dates = {
        entry_dates[id(entry)]
        for entry in entries
        if entry.agent_id == "claude-code" and entry.total_tokens > 0
    }
    unknown_ledger_dates = {
        day
        for day, value in ledger_days.items()
        if date_from.isoformat() <= day <= date_to.isoformat()
        and value["agent_tokens"].get("unknown", 0) > 0
    }
    claude_missing_dates = sorted(
        day.isoformat()
        for day in claude_dates
        if day not in claude_token_dates and day.isoformat() not in unknown_ledger_dates
    )
    claude_missing_days = len(claude_missing_dates)
    total_days = (date_to - date_from).days + 1
    comparison = _build_comparison(
        raw_entries, entry_dates, period, date_from, date_to, first_recorded
    )

    by_agent_totals: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 0.0,
            "sessions": set(),
            "messages": 0,
        }
    )
    by_project_totals: dict[tuple[str, bool], dict[str, Any]] = defaultdict(
        lambda: {"tokens": 0, "cost": 0.0, "cost_known": False, "sessions": set()}
    )
    by_model_totals: dict[str, dict[str, Any]] = defaultdict(lambda: {"tokens": 0, "cost": 0.0})
    by_model_project: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    by_agent_model_totals: dict[str, dict[str, dict[str, Any]]] = defaultdict(
        lambda: defaultdict(lambda: {"tokens": 0, "cost": 0.0})
    )
    by_agent_model_project: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(int))
    )
    daily_totals: dict[date, dict[str, Any]] = defaultdict(lambda: {"tokens": 0, "cost": 0.0})
    cube_totals: dict[tuple[date, str, str, str, bool], dict[str, int | float]] = defaultdict(
        lambda: {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 0.0,
            "message_count": 0,
        }
    )

    for entry in entries:
        cost = calculate_cost(entry)
        total_cost += cost
        agent_totals = by_agent_totals[entry.agent_id or "unknown"]
        agent_totals["tokens"] += entry.total_tokens
        if not ledger_backfill.is_ledger_entry(entry):
            agent_totals["input_tokens"] += entry.input_tokens
            agent_totals["output_tokens"] += entry.output_tokens
            agent_totals["cache_creation_tokens"] += entry.cache_creation_tokens
            agent_totals["cache_read_tokens"] += entry.cache_read_tokens
            agent_totals["sessions"].add(entry.session_id)
        agent_totals["cost"] += cost
        agent_totals["messages"] += entry.message_count

        project_name = entry.project or "unknown"
        project = by_project_totals[(project_name, project_name == "unknown")]
        project["tokens"] += entry.total_tokens
        project["cost"] += cost
        project["cost_known"] = project["cost_known"] or is_model_priced(entry.model)
        if not ledger_backfill.is_ledger_entry(entry):
            project["sessions"].add(entry.session_id)

        model = by_model_totals[entry.model or "unknown"]
        model["tokens"] += entry.total_tokens
        model["cost"] += cost
        by_model_project[entry.model or "unknown"][entry.project or "unknown"] += entry.total_tokens

        agent_key = entry.agent_id or "unknown"
        agent_model = by_agent_model_totals[agent_key][entry.model or "unknown"]
        agent_model["tokens"] += entry.total_tokens
        agent_model["cost"] += cost
        by_agent_model_project[agent_key][entry.model or "unknown"][entry.project or "unknown"] += (
            entry.total_tokens
        )

        day = daily_totals[entry_dates[id(entry)]]
        day["tokens"] += entry.total_tokens
        day["cost"] += cost

        cube_row = cube_totals[
            (
                entry_dates[id(entry)],
                entry.agent_id or "unknown",
                entry.model or "unknown",
                entry.project or "unknown",
                ledger_backfill.is_ledger_entry(entry),
            )
        ]
        cube_row["input_tokens"] += entry.input_tokens
        cube_row["output_tokens"] += entry.output_tokens
        cube_row["cache_creation_tokens"] += entry.cache_creation_tokens
        cube_row["cache_read_tokens"] += entry.cache_read_tokens
        cube_row["cost"] += cost
        cube_row["message_count"] += entry.message_count

    agent_names = {agent.id: agent.name for agent in agents}
    by_agent: list[AgentReportRow] = [
        {
            "id": agent_id,
            "name": agent_names.get(agent_id, AGENT_NAMES.get(agent_id, agent_id)),
            "tokens": data["tokens"],
            "input_tokens": data["input_tokens"],
            "output_tokens": data["output_tokens"],
            "cache_creation_tokens": data["cache_creation_tokens"],
            "cache_read_tokens": data["cache_read_tokens"],
            "cost": _round_cost(data["cost"]),
            "sessions": len(data["sessions"]),
            "messages": data["messages"],
            "pct": _pct(data["tokens"], total_tokens),
        }
        for agent_id, data in by_agent_totals.items()
    ]
    by_agent.sort(key=lambda item: item["tokens"], reverse=True)

    by_project: list[ProjectReportRow] = []
    for (project_name_key, unattributed), proj_data in by_project_totals.items():
        row: ProjectReportRow = {
            "project": project_name_key,
            "tokens": proj_data["tokens"],
            "cost": _round_cost(proj_data["cost"]),
            "cost_known": proj_data["cost_known"],
            "sessions": len(proj_data["sessions"]),
            "pct": _pct(proj_data["tokens"], total_tokens),
        }
        if unattributed:
            row["is_unattributed"] = True
        by_project.append(row)
    by_project.sort(key=lambda item: item["tokens"], reverse=True)

    by_model: list[ModelReportRow] = [
        {
            "model": model,
            "tokens": data["tokens"],
            "cost": _round_cost(data["cost"]),
            "cost_known": is_model_priced(model),
            "pct": _pct(data["tokens"], total_tokens),
            "top_project": _top_project(by_model_project.get(model, {})),
        }
        for model, data in by_model_totals.items()
    ]
    by_model.sort(key=lambda item: item["tokens"], reverse=True)

    by_agent_model: list[AgentModelReportRow] = []
    for agent_id, model_totals in by_agent_model_totals.items():
        models: list[ModelReportRow] = [
            {
                "model": model,
                "tokens": model_data["tokens"],
                "cost": _round_cost(model_data["cost"]),
                "cost_known": is_model_priced(model),
                "pct": _pct(model_data["tokens"], total_tokens),
                "top_project": _top_project(by_agent_model_project[agent_id].get(model, {})),
            }
            for model, model_data in model_totals.items()
        ]
        models.sort(key=lambda item: item["tokens"], reverse=True)
        group_tokens = sum(model["tokens"] for model in models)
        group_cost = sum(model_data["cost"] for model_data in model_totals.values())
        by_agent_model.append(
            {
                "agent_id": agent_id,
                "name": agent_names.get(agent_id, AGENT_NAMES.get(agent_id, agent_id)),
                "tokens": group_tokens,
                "cost": _round_cost(group_cost),
                "cost_known": any(model["cost_known"] for model in models),
                "pct": _pct(group_tokens, total_tokens),
                "models": models,
            }
        )
    by_agent_model.sort(key=lambda item: item["tokens"], reverse=True)

    cube_dimension_tokens: dict[str, dict[str, int]] = {
        "agents": defaultdict(int),
        "models": defaultdict(int),
        "projects": defaultdict(int),
    }
    for (
        _cube_day,
        cube_agent_id,
        cube_model_name,
        cube_project_name,
        _cube_is_ledger,
    ), values in cube_totals.items():
        row_tokens = (
            int(values["input_tokens"])
            + int(values["output_tokens"])
            + int(values["cache_creation_tokens"])
            + int(values["cache_read_tokens"])
        )
        cube_dimension_tokens["agents"][cube_agent_id] += row_tokens
        cube_dimension_tokens["models"][cube_model_name] += row_tokens
        cube_dimension_tokens["projects"][cube_project_name] += row_tokens

    cube_days = {day for day, *_rest in cube_totals}
    if period == "all":
        # The HTML date picker uses this date index for its range.
        cube_days.update(claude_dates)
    cube_dates = sorted(day.isoformat() for day in cube_days)
    cube_agent_ids = sorted(
        cube_dimension_tokens["agents"],
        key=lambda value: (-cube_dimension_tokens["agents"][value], value),
    )
    cube_model_names = sorted(
        cube_dimension_tokens["models"],
        key=lambda value: (-cube_dimension_tokens["models"][value], value),
    )
    cube_projects = sorted(
        cube_dimension_tokens["projects"],
        key=lambda value: (-cube_dimension_tokens["projects"][value], value),
    )
    cube_agents: list[CubeAgentData] = [
        {
            "id": agent_id,
            "name": agent_names.get(agent_id, AGENT_NAMES.get(agent_id, agent_id)),
        }
        for agent_id in cube_agent_ids
    ]
    cube_models: list[CubeModelData] = [
        {"name": model, "cost_known": is_model_priced(model)} for model in cube_model_names
    ]
    date_indices = {value: index for index, value in enumerate(cube_dates)}
    agent_indices = {value: index for index, value in enumerate(cube_agent_ids)}
    model_indices = {value: index for index, value in enumerate(cube_model_names)}
    project_indices = {value: index for index, value in enumerate(cube_projects)}
    cube_rows: list[list[float]] = []
    for (
        cube_day,
        cube_agent_id,
        cube_model_name,
        cube_project_name,
        cube_is_ledger,
    ), values in cube_totals.items():
        cube_rows.append(
            [
                date_indices[cube_day.isoformat()],
                agent_indices[cube_agent_id],
                model_indices[cube_model_name],
                project_indices[cube_project_name],
                int(values["input_tokens"]),
                int(values["output_tokens"]),
                int(values["cache_creation_tokens"]),
                int(values["cache_read_tokens"]),
                _round_cost(float(values["cost"])),
                int(values["message_count"]),
                # Optional index 10 marks ledger totals; legacy real rows stay unchanged.
                *([1] if cube_is_ledger else []),
            ]
        )
    cube_rows.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    cube: CubeReportData = {
        "today": today.isoformat(),
        "claude_activity_dates": sorted(day.isoformat() for day in claude_dates),
        "unknown_ledger_dates": sorted(unknown_ledger_dates),
        "dates": cube_dates,
        "agents": cube_agents,
        "models": cube_models,
        "projects": cube_projects,
        "rows": cube_rows,
    }
    if fixed_period:
        cube["date_from"] = date_from.isoformat()
    if comparison["has_prev"]:
        cube["prev"] = {
            "period": comparison["period"],
            "tokens": comparison["prev_tokens"],
            "cost": comparison["prev_cost"],
        }
        if comparison.get("usual_week"):
            cube["prev"]["usual_week"] = True

    daily_trend: list[DailyTrendPoint] = []
    cursor = date_from
    while cursor <= date_to:
        day = daily_totals[cursor]
        daily_trend.append(
            {
                "date": cursor.isoformat(),
                "tokens": day["tokens"],
                "cost": _round_cost(day["cost"]),
            }
        )
        cursor += timedelta(days=1)

    top_sessions: list[TopSessionReportRow] = []
    persona_data, titles_by_session = _load_persona_for_period(period)

    sessions_by_cost = sorted(
        aggregate_sessions(real_entries), key=lambda session: session.cost_usd, reverse=True
    )
    sessions_by_tokens = sorted(
        sessions_by_cost, key=lambda session: session.total_tokens, reverse=True
    )
    # Only the top 5 sessions per day can ever appear in any filtered top-5 table;
    # keep titles out of the rest so shareable HTML doesn't leak thousands of unseen titles.
    day_counts: dict[int, int] = defaultdict(int)
    top5_per_day: set[int] = set()
    session_date_indices: dict[int, tuple[str, int]] = {}
    for session in sessions_by_tokens:
        start_time = _session_start_text(session.start_time)
        date_idx = max(0, bisect_right(cube_dates, start_time[:10]) - 1)
        session_date_indices[id(session)] = (start_time, date_idx)
        day_counts[date_idx] += 1
        if day_counts[date_idx] <= 5:
            top5_per_day.add(id(session))

    def _session_title_and_dispatch(session: Any, include_title: bool) -> tuple[str, bool]:
        owner = ledger_owners.get((session.agent_id, session.session_id))
        if owner:
            if not include_title:
                return "", True
            raw = titles_by_session.get(owner) or ledger_titles.get(owner, "")
            return raw.strip(), True
        if include_title and session.agent_id == "claude-code":
            return titles_by_session.get(session.session_id, "").strip(), False
        return "", False

    def _attach_session_extras(
        row: TopSessionReportRow | SessionRowData, session: Any, *, include_title: bool
    ) -> None:
        title, dispatched = _session_title_and_dispatch(session, include_title)
        if title:
            row["title"] = title
        if dispatched:
            row["dispatched"] = True

    for session in sessions_by_tokens[:5]:
        session_row: TopSessionReportRow = {
            "start_time": session_date_indices[id(session)][0],
            "project": session.project or "unknown",
            "model": session.model or "unknown",
            "duration_min": session.duration_minutes,
            "tokens": session.total_tokens,
            "cost": _round_cost(session.cost_usd),
        }
        _attach_session_extras(session_row, session, include_title=True)
        top_sessions.append(session_row)

    session_rows: list[SessionRowData] = []
    for session in sessions_by_cost:
        start_time, date_idx = session_date_indices[id(session)]
        row_data: SessionRowData = {
            "date_idx": date_idx,
            "project_idx": project_indices[session.project or "unknown"],
            "model_idx": model_indices[session.model or "unknown"],
            "start_time": start_time,
            "duration_min": session.duration_minutes,
            "tokens": session.total_tokens,
            "cost": _round_cost(session.cost_usd),
        }
        _attach_session_extras(row_data, session, include_title=id(session) in top5_per_day)
        session_rows.append(row_data)

    recorded_entries = [
        entry
        for entry in recorded_entries
        if date_from <= entry_dates[id(entry)] <= date_to
        and not ledger_backfill.is_ledger_entry(entry)
    ]
    snapshot = usage_snapshot.record_entries(recorded_entries, entry_dates=entry_dates)
    year_data = _load_year_data_cached(
        agents,
        refresh=_has_verified_year_recount(
            snapshot, ledger_days, recorded_entries, entry_dates, today
        ),
    )
    if period == "all":
        # This report already holds every day, so its yearly part must add up to the totals
        # above instead of coming from a cache that lags behind and keeps retired counts.
        grid_start, grid_end = _year_grid_bounds(today)
        year_data = _build_year_output_from_ledger(
            {
                "schema_version": _YEAR_LEDGER_SCHEMA,
                "days": _aggregate_year_days(entries, entry_dates),
            },
            grid_start=grid_start,
            grid_end=grid_end,
            today=today,
        )

    return {
        "period": period,
        "period_label": f"{date_from.isoformat()} -> {date_to.isoformat()}",
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "claude_missing_days": claude_missing_days,
        "claude_missing_dates": claude_missing_dates,
        "summary": {
            "total_tokens": total_tokens,
            "input_tokens": sum(entry.input_tokens for entry in real_entries),
            "output_tokens": sum(entry.output_tokens for entry in real_entries),
            "cache_creation_tokens": sum(entry.cache_creation_tokens for entry in real_entries),
            "cache_read_tokens": sum(entry.cache_read_tokens for entry in real_entries),
            "cost_usd": _round_cost(total_cost),
            "sessions": len(session_ids),
            # by_project 只留前 10 名，敘述句要報真實專案數就得另外帶
            "projects": len({project for project, _ in by_project_totals}),
            "messages": sum(entry.message_count for entry in entries),
            "active_days": len(active_dates),
            "total_days": total_days,
        },
        "by_agent": by_agent,
        "by_project": by_project[:10],
        "by_model": by_model,
        "by_agent_model": by_agent_model,
        "cube": cube,
        "sessions": session_rows,
        "daily_trend": daily_trend,
        "top_sessions": top_sessions,
        "dispatch_ledger": ledger_data,
        "recent_hours": recent_hours,
        "quota_usage": quota_usage.build_quota_usage(
            quota_entries,
            windows,
            now,
            ledger_owners,
            {**ledger_titles, **titles_by_session},
            cube_projects,
        ),
        "weekly_quotas": quota_projects.build_weekly_quotas(windows, now),
        "quota_projects": quota_projects.build_quota_projects(
            group_estimates, used_pct, quota_entries
        ),
        "comparison": comparison,
        "subscriptions": subscription.load_subscriptions(),
        "persona": persona_data,
        "contribution": year_data["contribution"],
        "wrapped": year_data["wrapped"],
    }
