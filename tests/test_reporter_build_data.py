# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from functools import partial
from pathlib import Path
from typing import Any, Self

import pytest

from adapters import claude
from adapters.types import AgentInfo, UsageEntry
from analyzer import (
    claude_activity,
    ledger_legacy_backfill,
    persona_loader,
    reporter,
    subscription,
    usage_snapshot,
)
from analyzer.aggregator import aggregate_sessions
from analyzer.report_recent_hours import build_recent_hours
from loaders import codex_loader, history_loader
from usage_common import pricing
from usage_common.file_lock import LockTimeout

_LOAD_YEAR_DATA_CACHED = reporter._load_year_data_cached
_LOAD_PERSONA_FOR_PERIOD = reporter._load_persona_for_period


@pytest.mark.parametrize("mixed", [False, True])
def test_project_cost_known_requires_a_priced_model(
    monkeypatch: pytest.MonkeyPatch, mixed: bool
) -> None:
    from ui import html_report

    now = datetime(2026, 5, 21, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(now))
    entries = [
        _entry(
            when=now,
            session_id="one",
            model="unknown",
            project="worker-project",
            agent_id="antigravity",
            input_tokens=100,
        )
    ]
    if mixed:
        entries.append(
            _entry(
                when=now,
                session_id="two",
                model="priced",
                project="worker-project",
                agent_id="antigravity",
                input_tokens=100,
            )
        )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda _entry: 0.0)
    data = reporter.build_report_data([AgentInfo("antigravity", "Antigravity", "", True)], "today")
    assert data["by_project"][0]["cost_known"] is mixed
    rendered = html_report._render_project_section(data, "en")
    assert ("$0.00" in rendered) is mixed
    if not mixed:
        assert "—" in rendered


def _empty_year_payload() -> dict[str, Any]:
    return {
        "contribution": {
            "first_active_date": None,
            "weeks": [],
            "start": "2026-01-01",
            "end": "2026-01-01",
            "max_tokens": 0,
            "total_tokens": 0,
            "active_days": 0,
            "current_streak": 0,
            "longest_streak": 0,
            "busiest_day": None,
        },
        "wrapped": {
            "top_projects": [],
            "top_models": [],
            "unknown_project_pct": 0.0,
            "unknown_model_pct": 0.0,
            "year_label": "2026",
            "total_tokens": 0,
            "total_cost": 0.0,
            "active_days": 0,
            "total_sessions": 0,
            "top_model": None,
            "top_project": None,
            "busiest_day": None,
            "longest_streak": 0,
            "claude_tokens": 0,
            "codex_tokens": 0,
            "beast": None,
        },
    }


def _fixed_datetime(fixed: datetime) -> type:
    # build_report_data derives "today" via datetime.now().astimezone(); pin the
    # no-arg astimezone() to UTC so the pinned clock is machine-zone-proof
    # (Windows cannot pin the process zone through TZ + tzset).
    class _FixedLocalDateTime(datetime):
        def astimezone(self, tz: tzinfo | None = None) -> Self:
            return super().astimezone(tz if tz is not None else UTC)

    class _FixedDateTime:
        @staticmethod
        def now(tz: tzinfo | None = None) -> datetime:
            if tz:
                return fixed.astimezone(tz)
            return _FixedLocalDateTime.fromtimestamp(fixed.timestamp(), tz=UTC)

    return _FixedDateTime


def _entry(
    *,
    when: datetime,
    session_id: str,
    model: str,
    project: str,
    agent_id: str,
    input_tokens: int,
    output_tokens: int = 0,
    cache_creation_tokens: int = 0,
    cache_read_tokens: int = 0,
    cost_usd: float = 0.0,
    message_count: int = 1,
) -> UsageEntry:
    return UsageEntry(
        timestamp=when,
        session_id=session_id,
        message_id=f"{session_id}-{when.isoformat()}",
        request_id=f"req-{session_id}-{when.isoformat()}",
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_creation_tokens=cache_creation_tokens,
        cache_read_tokens=cache_read_tokens,
        cost_usd=cost_usd,
        project=project,
        agent_id=agent_id,
        message_count=message_count,
    )


@pytest.fixture(autouse=True)
def _sandbox_reporter_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[None]:
    original_tz = os.environ.get("TZ")
    os.environ["TZ"] = "UTC"
    if hasattr(time, "tzset"):
        time.tzset()

    # TZ + tzset only pins the local zone on POSIX — Windows has no tzset, so
    # entry dates and session start times would still be converted in the
    # machine's zone there. Pin the conversion points themselves to UTC as well.
    def _entry_date_utc(entry: UsageEntry) -> date:
        ts = entry.timestamp
        if ts.tzinfo:
            ts = ts.astimezone(UTC)
        return ts.date()

    def _session_start_text_utc(ts: datetime) -> str:
        if ts.tzinfo:
            ts = ts.astimezone(UTC)
        return ts.strftime("%Y-%m-%d %H:%M")

    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_session_start_text", _session_start_text_utc)
    monkeypatch.setattr(reporter, "build_recent_hours", partial(build_recent_hours, zone=UTC))

    monkeypatch.setattr(reporter, "YEAR_CACHE_PATH", tmp_path / ".usage" / "year_cache.json")
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", tmp_path / ".usage" / "year_ledger.json")
    monkeypatch.setattr(
        reporter, "_load_year_data_cached", lambda _agents, **_kwargs: _empty_year_payload()
    )
    monkeypatch.setattr(reporter, "_load_persona_for_period", lambda _period: (None, {}))
    monkeypatch.setattr(reporter, "is_model_priced", lambda model: model != "unknown")
    monkeypatch.setattr("analyzer.reporter.subscription.load_subscriptions", lambda: [])

    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", tmp_path / ".codex" / "sessions")
    monkeypatch.setattr(
        codex_loader,
        "ARCHIVED_SESSIONS_DIR",
        tmp_path / ".codex" / "archived_sessions",
    )
    monkeypatch.setattr(codex_loader, "STATE_DB", tmp_path / ".codex" / "state_5.sqlite")
    monkeypatch.setattr(codex_loader, "LOGS_DB", tmp_path / ".codex" / "logs_2.sqlite")
    monkeypatch.setattr(codex_loader, "JSONL_CACHE_PATH", tmp_path / ".usage" / "codex_cache.json")
    claude_projects = tmp_path / ".claude" / "projects"
    monkeypatch.setattr(history_loader, "_claude_projects_dirs", lambda: [claude_projects])
    monkeypatch.setattr(persona_loader, "_claude_projects_dirs", lambda: [claude_projects])
    monkeypatch.setattr(subscription, "_claude_config_path", lambda: tmp_path / ".claude.json")
    monkeypatch.setattr(subscription, "CODEX_AUTH", tmp_path / ".codex" / "auth.json")
    monkeypatch.setattr(pricing, "CACHE_PATH", tmp_path / ".usage" / "pricing_cache.json")
    monkeypatch.setattr(pricing, "LEGACY_CACHE_PATH", tmp_path / ".claude" / "pricing_cache.json")

    try:
        yield
    finally:
        if original_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = original_tz
        if hasattr(time, "tzset"):
            time.tzset()


@pytest.mark.parametrize("warm_cache", [False, True])
def test_report_uses_corrected_agy_day_in_both_details_and_year_cache(
    monkeypatch: pytest.MonkeyPatch, warm_cache: bool
) -> None:
    today = datetime(2026, 11, 18, 12, tzinfo=UTC)
    when = today - timedelta(days=6)
    agent = AgentInfo("antigravity", "Antigravity", "", True)
    old = _entry(
        when=when,
        session_id="agy",
        model="gemini-3-pro",
        project="work",
        agent_id=agent.id,
        input_tokens=80_000,
    )
    live = replace(old, input_tokens=20_000)
    saved = usage_snapshot.record_entries([old], entry_dates={id(old): when.date()})
    saved.pop("day_versions")
    usage_snapshot._write_snapshot(saved)
    days = reporter._aggregate_year_days([old])
    days[when.date().isoformat()].pop("agent_versions")
    reporter._write_year_ledger({"schema_version": reporter._YEAR_LEDGER_SCHEMA, "days": days})
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(today))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: [live])
    monkeypatch.setattr(reporter, "_load_year_data_cached", _LOAD_YEAR_DATA_CACHED)
    monkeypatch.setattr(claude_activity, "activity_dates", frozenset)
    if warm_cache:
        _LOAD_YEAR_DATA_CACHED([agent])

    for _ in range(2):
        data = reporter.build_report_data([agent], "all")
        assert data["summary"]["total_tokens"] == data["contribution"]["total_tokens"] == 20_000
        assert data["wrapped"]["total_tokens"] == 20_000
        assert data["wrapped"]["agent_tokens"] == {"antigravity": 20_000}

    cached = reporter._read_year_cache([agent])
    assert cached is not None and cached["wrapped"]["total_tokens"] == 20_000
    assert cached["wrapped"]["agent_tokens"] == {"antigravity": 20_000}


def test_year_report_timeout_merges_new_usage_without_caching(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    today = datetime(2026, 11, 18, 12, tzinfo=UTC)
    agent = AgentInfo("codex", "Codex", "", True)
    live = _entry(
        when=today,
        session_id="today",
        model="gpt-5",
        project="work",
        agent_id=agent.id,
        input_tokens=600,
    )
    yesterday = replace(
        live, timestamp=today - timedelta(days=1), session_id="yesterday", input_tokens=200
    )
    reporter.persist_year_entries([yesterday, replace(live, input_tokens=300)], today.date())
    ledger_bytes = reporter.YEAR_LEDGER_PATH.read_bytes()
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(today))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: [live])
    monkeypatch.setattr(claude_activity, "activity_dates", frozenset)

    @contextmanager
    def held(_path: Path) -> Iterator[None]:
        raise LockTimeout("ledger lock held")
        yield

    with monkeypatch.context() as locked:
        locked.setattr(reporter, "exclusive_file_lock", held)
        during = _LOAD_YEAR_DATA_CACHED([agent])
        assert during["wrapped"]["total_tokens"] == 800
        assert reporter.YEAR_LEDGER_PATH.read_bytes() == ledger_bytes
        assert not reporter.YEAR_CACHE_PATH.exists()

    assert _LOAD_YEAR_DATA_CACHED([agent]) == during
    assert reporter.YEAR_CACHE_PATH.exists()


def test_report_uses_live_usage_when_lock_parent_is_a_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    today = datetime(2026, 11, 18, 12, tzinfo=UTC)
    blocked = tmp_path / "blocked"
    blocked.write_text("unavailable directory", encoding="utf-8")
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", blocked / "year_ledger.json")
    monkeypatch.setattr(reporter, "_load_year_data_cached", _LOAD_YEAR_DATA_CACHED)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(today))
    monkeypatch.setattr(claude_activity, "activity_dates", frozenset)
    agent = AgentInfo("codex", "Codex", "", True)
    live = _entry(
        when=today,
        session_id="today",
        model="gpt-5",
        project="work",
        agent_id=agent.id,
        input_tokens=900,
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: [live])

    data = reporter.build_report_data([agent], "today")

    assert data["summary"]["total_tokens"] == data["contribution"]["total_tokens"] == 900


def test_build_report_data_calculates_each_entry_date_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 12, tzinfo=UTC)
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        _entry(
            when=datetime(2026, 5, 20, 12, tzinfo=UTC),
            session_id="current",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=100,
        ),
        _entry(
            when=datetime(2026, 4, 20, 12, tzinfo=UTC),
            session_id="previous",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=50,
        ),
    ]
    entry_date = reporter._entry_date
    calls = 0

    def count_entry_date(entry: UsageEntry) -> date:
        nonlocal calls
        calls += 1
        return entry_date(entry)

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours: entries)
    monkeypatch.setattr(reporter, "_entry_date", count_entry_date)

    reporter.build_report_data([agent], "month")

    assert calls == len(entries)


def test_build_report_data_week_window_includes_boundaries_and_zero_fill(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 12, tzinfo=UTC)
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        _entry(
            when=datetime(2026, 5, 11, 9, tzinfo=UTC),
            session_id="too-old",
            model="gpt-5-codex",
            project="old",
            agent_id="codex",
            input_tokens=999,
            cost_usd=9.99,
        ),
        _entry(
            when=datetime(2026, 5, 17, 23, 59, tzinfo=UTC),
            session_id="before-window",
            model="gpt-5-codex",
            project="old",
            agent_id="codex",
            input_tokens=40,
            cost_usd=0.4,
        ),
        _entry(
            when=datetime(2026, 5, 18, 0, 0, tzinfo=UTC),
            session_id="start-boundary",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=100,
            cost_usd=1.0,
        ),
        _entry(
            when=datetime(2026, 5, 20, 12, tzinfo=UTC),
            session_id="middle",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=50,
            cost_usd=0.5,
        ),
        _entry(
            when=datetime(2026, 5, 21, 23, 59, tzinfo=UTC),
            session_id="end-boundary",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=25,
            cost_usd=0.25,
        ),
        _entry(
            when=datetime(2026, 5, 22, 0, 0, tzinfo=UTC),
            session_id="future",
            model="gpt-5-codex",
            project="future",
            agent_id="codex",
            input_tokens=500,
            cost_usd=5.0,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)

    data = reporter.build_report_data([agent], "week")

    assert data["date_from"] == "2026-05-18"
    assert data["date_to"] == "2026-05-21"
    assert data["period_label"] == "2026-05-18 -> 2026-05-21"
    assert data["summary"]["total_tokens"] == 175
    assert data["summary"]["sessions"] == 3
    assert data["summary"]["active_days"] == 3
    assert data["summary"]["total_days"] == 4
    assert data["daily_trend"] == [
        {"date": "2026-05-18", "tokens": 100, "cost": 1.0},
        {"date": "2026-05-19", "tokens": 0, "cost": 0.0},
        {"date": "2026-05-20", "tokens": 50, "cost": 0.5},
        {"date": "2026-05-21", "tokens": 25, "cost": 0.25},
    ]


def test_build_report_data_sums_token_composition_for_summary_and_agents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 12, tzinfo=UTC)
    agents = [
        AgentInfo("claude-code", "Claude Code", "~/.claude", True),
        AgentInfo("codex", "Codex", "~/.codex", True),
    ]
    entries = [
        _entry(
            when=fixed_now,
            session_id="claude",
            model="claude",
            project="usage",
            agent_id="claude-code",
            input_tokens=10,
            output_tokens=20,
            cache_creation_tokens=30,
            cache_read_tokens=40,
        ),
        _entry(
            when=fixed_now,
            session_id="codex",
            model="gpt",
            project="usage",
            agent_id="codex",
            input_tokens=1,
            output_tokens=2,
            cache_creation_tokens=3,
            cache_read_tokens=4,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [entry for entry in entries if entry.agent_id == agent.id],
    )

    data = reporter.build_report_data(agents, "today")

    token_keys = (
        "input_tokens",
        "output_tokens",
        "cache_creation_tokens",
        "cache_read_tokens",
    )
    summary: Any = data["summary"]
    assert {key: summary[key] for key in token_keys} == {
        "input_tokens": 11,
        "output_tokens": 22,
        "cache_creation_tokens": 33,
        "cache_read_tokens": 44,
    }
    by_agent: list[Any] = list(data["by_agent"])
    assert [{key: agent[key] for key in ("id", *token_keys)} for agent in by_agent] == [
        {
            "id": "claude-code",
            "input_tokens": 10,
            "output_tokens": 20,
            "cache_creation_tokens": 30,
            "cache_read_tokens": 40,
        },
        {
            "id": "codex",
            "input_tokens": 1,
            "output_tokens": 2,
            "cache_creation_tokens": 3,
            "cache_read_tokens": 4,
        },
    ]


def test_build_report_data_month_comparison_uses_previous_full_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 12, tzinfo=UTC)
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        _entry(
            when=datetime(2026, 4, 9, 23, 59, tzinfo=UTC),
            session_id="ignored-prev",
            model="gpt-5-codex",
            project="ignore-me",
            agent_id="codex",
            input_tokens=999,
            cost_usd=9.99,
        ),
        _entry(
            when=datetime(2026, 4, 10, 0, 0, tzinfo=UTC),
            session_id="prev-start",
            model="gpt-5-mini",
            project="legacy",
            agent_id="codex",
            input_tokens=80,
            cost_usd=0.8,
        ),
        _entry(
            when=datetime(2026, 4, 30, 23, 59, tzinfo=UTC),
            session_id="prev-end",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=120,
            cost_usd=1.2,
        ),
        _entry(
            when=datetime(2026, 5, 1, 0, 0, tzinfo=UTC),
            session_id="cur-start",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=200,
            cost_usd=2.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 23, 59, tzinfo=UTC),
            session_id="cur-end",
            model="gpt-5-codex",
            project="ops",
            agent_id="codex",
            input_tokens=50,
            cost_usd=0.5,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)

    data = reporter.build_report_data([agent], "month")

    assert data["date_from"] == "2026-05-01"
    assert data["date_to"] == "2026-05-21"
    assert data["summary"]["total_tokens"] == 250
    assert data["comparison"] == {
        "period": "month",
        "has_prev": True,
        "prev_tokens": 200,
        "prev_cost": 2.0,
    }


def test_build_report_data_sorts_projects_and_sessions_by_tokens(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 18, tzinfo=UTC)
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        _entry(
            when=datetime(2026, 5, 21, 9, tzinfo=UTC),
            session_id="high-cost",
            model="gpt-5-codex",
            project="beta",
            agent_id="codex",
            input_tokens=80,
            cost_usd=9.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 11, tzinfo=UTC),
            session_id="high-token",
            model="gpt-5-codex",
            project="alpha",
            agent_id="codex",
            input_tokens=300,
            cost_usd=3.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 14, tzinfo=UTC),
            session_id="mid-cost",
            model="gpt-5-codex",
            project="alpha",
            agent_id="codex",
            input_tokens=100,
            cost_usd=6.0,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)

    data = reporter.build_report_data([agent], "today")

    assert [row["project"] for row in data["by_project"]] == ["alpha", "beta"]
    assert [row["tokens"] for row in data["by_project"]] == [400, 80]
    assert [row["project"] for row in data["top_sessions"]] == ["alpha", "alpha", "beta"]
    assert [row["cost"] for row in data["top_sessions"]] == [3.0, 6.0, 9.0]
    assert [row["tokens"] for row in data["top_sessions"]] == [300, 100, 80]


def test_build_report_data_aggregates_agent_and_model_totals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 20, tzinfo=UTC)
    agents = [
        AgentInfo("claude-code", "Claude Code", "~/.claude", True),
        AgentInfo("codex", "Codex", "~/.codex", True),
    ]
    all_entries = [
        _entry(
            when=datetime(2026, 5, 21, 8, tzinfo=UTC),
            session_id="codex-session",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=100,
            cost_usd=1.0,
            message_count=2,
        ),
        _entry(
            when=datetime(2026, 5, 21, 9, tzinfo=UTC),
            session_id="codex-session",
            model="gpt-5-codex",
            project="usage",
            agent_id="codex",
            input_tokens=50,
            cost_usd=0.5,
            message_count=1,
        ),
        _entry(
            when=datetime(2026, 5, 21, 10, tzinfo=UTC),
            session_id="claude-main",
            model="claude-sonnet-4",
            project="ops",
            agent_id="claude-code",
            input_tokens=200,
            cost_usd=4.0,
            message_count=3,
        ),
        _entry(
            when=datetime(2026, 5, 21, 11, tzinfo=UTC),
            session_id="claude-side",
            model="claude-sonnet-4",
            project="usage",
            agent_id="claude-code",
            input_tokens=20,
            cost_usd=0.2,
            message_count=1,
        ),
    ]

    def fake_load_agent_entries(
        received_agent: AgentInfo,
        _hours_back: int = 0,
    ) -> list[UsageEntry]:
        return [entry for entry in all_entries if entry.agent_id == received_agent.id]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", fake_load_agent_entries)

    data = reporter.build_report_data(agents, "today")

    assert data["summary"] == {
        "total_tokens": 370,
        "input_tokens": 370,
        "output_tokens": 0,
        "cache_creation_tokens": 0,
        "cache_read_tokens": 0,
        "cost_usd": 5.7,
        "sessions": 3,
        "messages": 7,
        "active_days": 1,
        "total_days": 1,
        "projects": 2,
    }
    assert data["by_agent"] == [
        {
            "id": "claude-code",
            "name": "Claude Code",
            "tokens": 220,
            "input_tokens": 220,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 4.2,
            "sessions": 2,
            "messages": 4,
            "pct": 59.5,
        },
        {
            "id": "codex",
            "name": "Codex",
            "tokens": 150,
            "input_tokens": 150,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 1.5,
            "sessions": 1,
            "messages": 3,
            "pct": 40.5,
        },
    ]
    assert data["by_model"] == [
        {
            "model": "claude-sonnet-4",
            "tokens": 220,
            "cost": 4.2,
            "cost_known": True,
            "pct": 59.5,
            "top_project": "ops",
        },
        {
            "model": "gpt-5-codex",
            "tokens": 150,
            "cost": 1.5,
            "cost_known": True,
            "pct": 40.5,
            "top_project": "usage",
        },
    ]


def test_build_report_data_groups_same_model_by_entry_agent_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 20, tzinfo=UTC)
    agents = [
        AgentInfo("tool-a", "Tool A", "~/.tool-a", True),
        AgentInfo("tool-b", "Tool B", "~/.tool-b", True),
    ]
    entries = [
        _entry(
            when=fixed_now,
            session_id="a",
            model="shared-model",
            project="alpha",
            agent_id="tool-a",
            input_tokens=200,
            cost_usd=2.0,
        ),
        _entry(
            when=fixed_now,
            session_id="b",
            model="shared-model",
            project="beta",
            agent_id="tool-b",
            input_tokens=100,
            cost_usd=1.0,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [entry for entry in entries if entry.agent_id == agent.id],
    )

    data = reporter.build_report_data(agents, "today")

    assert len(data["by_model"]) == 1
    assert data["by_model"][0]["model"] == "shared-model"
    assert data["by_model"][0]["tokens"] == 300
    assert [group["agent_id"] for group in data["by_agent_model"]] == [
        "tool-a",
        "tool-b",
    ]
    assert [group["tokens"] for group in data["by_agent_model"]] == [200, 100]
    assert [group["models"][0]["model"] for group in data["by_agent_model"]] == [
        "shared-model",
        "shared-model",
    ]


def test_build_report_data_agent_model_edge_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 20, tzinfo=UTC)
    agent = AgentInfo("custom-tool", "Custom Tool", "~/.custom-tool", True)
    entries: list[UsageEntry] = []

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)

    empty = reporter.build_report_data([agent], "today")
    assert empty["by_agent_model"] == []

    entries.extend(
        [
            _entry(
                when=fixed_now,
                session_id="first",
                model="unpriced-a",
                project="alpha",
                agent_id="custom-tool",
                input_tokens=75,
                cost_usd=0.0,
            ),
            _entry(
                when=fixed_now,
                session_id="second",
                model="unpriced-b",
                project="beta",
                agent_id="custom-tool",
                input_tokens=25,
                cost_usd=0.0,
            ),
        ]
    )
    monkeypatch.setattr(reporter, "is_model_priced", lambda _model: False)

    one_agent = reporter.build_report_data([agent], "today")
    assert len(one_agent["by_agent_model"]) == 1
    assert one_agent["by_agent_model"][0]["tokens"] == 100
    assert one_agent["by_agent_model"][0]["cost_known"] is False
    assert [model["tokens"] for model in one_agent["by_agent_model"][0]["models"]] == [
        75,
        25,
    ]


def test_cube_reconciles_with_existing_report_totals_and_sessions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 20, tzinfo=UTC)
    agents = [
        AgentInfo("tool-a", "Tool A", "~/.tool-a", True),
        AgentInfo("tool-b", "Tool B", "~/.tool-b", True),
    ]
    entries = [
        _entry(
            when=datetime(2026, 5, 20, 8, tzinfo=UTC),
            session_id="a",
            model="model-a",
            project="alpha",
            agent_id="tool-a",
            input_tokens=100,
            output_tokens=20,
            cache_creation_tokens=10,
            cache_read_tokens=5,
            cost_usd=6.0,
            message_count=2,
        ),
        _entry(
            when=datetime(2026, 5, 20, 8, 30, tzinfo=UTC),
            session_id="a",
            model="model-a",
            project="alpha",
            agent_id="tool-a",
            input_tokens=30,
            cost_usd=0.5,
        ),
        _entry(
            when=datetime(2026, 5, 20, 9, tzinfo=UTC),
            session_id="b",
            model="model-b",
            project="beta",
            agent_id="tool-b",
            input_tokens=90,
            cost_usd=5.0,
        ),
        _entry(
            when=datetime(2026, 5, 20, 10, tzinfo=UTC),
            session_id="c",
            model="model-a",
            project="beta",
            agent_id="tool-a",
            input_tokens=80,
            cost_usd=4.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 11, tzinfo=UTC),
            session_id="d",
            model="model-b",
            project="alpha",
            agent_id="tool-b",
            input_tokens=70,
            cost_usd=3.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 12, tzinfo=UTC),
            session_id="e",
            model="model-a",
            project="gamma",
            agent_id="tool-a",
            input_tokens=60,
            cost_usd=2.0,
        ),
        _entry(
            when=datetime(2026, 5, 21, 13, tzinfo=UTC),
            session_id="f",
            model="model-b",
            project="gamma",
            agent_id="tool-b",
            input_tokens=50,
            cost_usd=1.0,
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [entry for entry in entries if entry.agent_id == agent.id],
    )

    data = reporter.build_report_data(agents, "last7")
    cube = data["cube"]
    totals: dict[str, dict[str, list[float]]] = {
        "agent": {},
        "model": {},
        "project": {},
        "date": {},
        "agent_model": {},
    }

    def add(dimension: str, key: str, row: list[float]) -> None:
        value = totals[dimension].setdefault(key, [0.0, 0.0, 0.0])
        value[0] += sum(row[4:8])
        value[1] += row[8]
        value[2] += row[9]

    for cube_row in cube["rows"]:
        agent_id = cube["agents"][int(cube_row[1])]["id"]
        model = cube["models"][int(cube_row[2])]["name"]
        project = cube["projects"][int(cube_row[3])]
        day = cube["dates"][int(cube_row[0])]
        add("agent", agent_id, cube_row)
        add("model", model, cube_row)
        add("project", project, cube_row)
        add("date", day, cube_row)
        add("agent_model", f"{agent_id}\0{model}", cube_row)

    assert sum(value[0] for value in totals["agent"].values()) == data["summary"]["total_tokens"]
    assert (
        round(sum(value[1] for value in totals["agent"].values()), 4) == data["summary"]["cost_usd"]
    )
    assert sum(value[2] for value in totals["agent"].values()) == data["summary"]["messages"]
    for agent_row in data["by_agent"]:
        cube_total = totals["agent"][agent_row["id"]]
        assert cube_total[0] == agent_row["tokens"]
        assert round(cube_total[1], 4) == agent_row["cost"]
        assert cube_total[2] == agent_row["messages"]
    for project_row in data["by_project"]:
        cube_total = totals["project"][project_row["project"]]
        assert cube_total[0] == project_row["tokens"]
        assert round(cube_total[1], 4) == project_row["cost"]
    for model_row in data["by_model"]:
        cube_total = totals["model"][model_row["model"]]
        assert cube_total[0] == model_row["tokens"]
        assert round(cube_total[1], 4) == model_row["cost"]
    for group in data["by_agent_model"]:
        for grouped_model_row in group["models"]:
            cube_total = totals["agent_model"][f"{group['agent_id']}\0{grouped_model_row['model']}"]
            assert cube_total[0] == grouped_model_row["tokens"]
            assert round(cube_total[1], 4) == grouped_model_row["cost"]
    for daily_row in data["daily_trend"]:
        cube_total = totals["date"].get(daily_row["date"], [0.0, 0.0, 0.0])
        assert cube_total[0] == daily_row["tokens"]
        assert round(cube_total[1], 4) == daily_row["cost"]

    assert len(data["sessions"]) == len(aggregate_sessions(entries))
    indexed_sessions = sorted(data["sessions"], key=lambda row: row["cost"], reverse=True)[:5]
    decoded_sessions = [
        {
            "start_time": row["start_time"],
            "project": cube["projects"][row["project_idx"]],
            "model": cube["models"][row["model_idx"]]["name"],
            "duration_min": row["duration_min"],
            "tokens": row["tokens"],
            "cost": row["cost"],
            **{key: row[key] for key in ("title", "dispatched") if key in row},
        }
        for row in indexed_sessions
    ]
    assert decoded_sessions == data["top_sessions"]


def test_cube_boundary_values_do_not_create_empty_indexes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 5, 21, 20, tzinfo=UTC)
    agent = AgentInfo("single-tool", "Single Tool", "~/.single-tool", True)
    entries: list[UsageEntry] = []

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)
    monkeypatch.setattr(reporter, "is_model_priced", lambda _model: False)

    empty = reporter.build_report_data([agent], "today")
    expected_cube: reporter.CubeReportData = {
        "today": "2026-05-21",
        "date_from": "2026-05-21",
        "claude_activity_dates": [],
        "unknown_ledger_dates": [],
        "dates": [],
        "agents": [],
        "models": [],
        "projects": [],
        "rows": [],
    }
    assert empty["cube"] == expected_cube
    assert empty["sessions"] == []

    entries.append(
        _entry(
            when=fixed_now,
            session_id="only",
            model="unpriced-model",
            project="",
            agent_id="single-tool",
            input_tokens=10,
            cost_usd=0.0,
        )
    )
    result = reporter.build_report_data([agent], "today")

    assert result["cube"]["agents"] == [{"id": "single-tool", "name": "Single Tool"}]
    assert result["cube"]["models"] == [{"name": "unpriced-model", "cost_known": False}]
    assert result["cube"]["projects"] == ["unknown"]
    assert result["cube"]["rows"] == [[0, 0, 0, 0, 10, 0, 0, 0, 0.0, 1]]
    assert result["sessions"][0]["project_idx"] == 0


@pytest.mark.parametrize("period", ["all", "month"])
def test_deleted_raw_history_recovered_from_ledger(
    monkeypatch: pytest.MonkeyPatch, period: str
) -> None:
    import json
    from datetime import timedelta

    fixed_now = datetime(2026, 8, 12, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [])
    days = {}
    for index in range(7):
        day = (date(2026, 8, 6) + timedelta(days=index)).isoformat()
        tokens = (index + 1) * 100_000_000
        days[day] = {
            "total_tokens": tokens,
            "cost": (index + 1) * 10.0,
            "agent_tokens": {"claude-code": tokens},
            "model_tokens": {"claude-sonnet-4": tokens},
            "project_tokens": {"archived-project": tokens},
            "sessions": 3,
        }
    reporter.YEAR_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    reporter.YEAR_LEDGER_PATH.write_text(json.dumps({"schema_version": 1, "days": days}))

    data = reporter.build_report_data([], period)

    daily = {row["date"]: row["tokens"] for row in data["daily_trend"] if row["tokens"]}
    assert daily == {day: value["total_tokens"] for day, value in days.items()}
    assert data["summary"]["sessions"] == 0
    assert data["top_sessions"] == []
    assert data["sessions"] == []
    assert all(row["sessions"] == 0 for row in data["by_agent"])
    assert all(row["sessions"] == 0 for row in data["by_project"])
    assert data["summary"]["input_tokens"] == 0
    assert data["summary"]["total_tokens"] == 2_800_000_000
    assert data["summary"]["cost_usd"] == 280.0
    assert data["by_agent"][0]["tokens"] == 2_800_000_000
    assert data["by_project"][0]["tokens"] == 2_800_000_000
    cube = data["cube"]
    cube_daily = {cube["dates"][int(row[0])]: int(sum(row[4:8])) for row in cube["rows"]}
    assert cube_daily == daily
    assert sum(row[8] for row in cube["rows"]) == 280.0
    again = reporter.build_report_data([], period)
    assert again["summary"]["total_tokens"] == data["summary"]["total_tokens"]
    print(f"ledger-only build_report_data({period}): {daily}")


def test_ledger_gap_preserves_composition_sessions_and_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    from analyzer import usage_snapshot
    from ui.html_report import _cache_hit_rate, _render_composition_section

    fixed_now = datetime(2026, 8, 12, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    live = _entry(
        when=fixed_now,
        session_id="real-session",
        model="claude-sonnet-4",
        project="project",
        agent_id="claude-code",
        input_tokens=50,
        output_tokens=10,
        cache_creation_tokens=20,
        cache_read_tokens=120,
        cost_usd=1,
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [live])
    monkeypatch.setattr(
        reporter, "_load_year_data_cached", lambda _agents, **_kwargs: _empty_year_payload()
    )
    agents = [AgentInfo(id="claude-code", name="Claude Code", installed=True, data_dir="")]
    baseline = reporter.build_report_data(agents)
    days = reporter._aggregate_year_days([live])
    for value in days.values():
        value["total_tokens"] = 1000
        value["cost"] = 5.0
        value["agent_tokens"] = {"claude-code": 1000}
        value["model_tokens"] = {"claude-sonnet-4": 1000}
        value["project_tokens"] = {"project": 1000}
    reporter.YEAR_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    reporter.YEAR_LEDGER_PATH.write_text(json.dumps({"schema_version": 1, "days": days}))
    data = reporter.build_report_data(agents)
    again = reporter.build_report_data(agents)

    assert data == again
    assert data["summary"]["total_tokens"] == 1000
    assert data["summary"]["cost_usd"] == 5.0
    for key in (
        "input_tokens",
        "output_tokens",
        "cache_creation_tokens",
        "cache_read_tokens",
        "sessions",
    ):
        assert data["summary"][key] == baseline["summary"][key]
    assert data["summary"]["sessions"] == 1
    assert data["top_sessions"] == baseline["top_sessions"]
    assert data["sessions"] == baseline["sessions"]
    assert data["dispatch_ledger"] == baseline["dispatch_ledger"]
    assert data["by_agent"][0]["sessions"] == 1
    assert data["by_project"][0]["sessions"] == 1
    assert _cache_hit_rate(data["by_agent"][0]) == _cache_hit_rate(baseline["by_agent"][0])
    rendered = _render_composition_section(data, "en")
    assert "Another 800 tokens have no input/output breakdown." in rendered
    import re

    assert re.sub(r"<p[^>]*data-composition-missing.*?</p>", "", rendered) == re.sub(
        r"<p[^>]*data-composition-missing.*?</p>", "", _render_composition_section(baseline, "en")
    )
    real_cube = [row for row in data["cube"]["rows"] if len(row) < 11 or not row[10]]
    assert real_cube == baseline["cube"]["rows"]
    assert sum(sum(row[4:8]) for row in data["cube"]["rows"]) == 1000
    snapshot = json.loads(usage_snapshot.SNAPSHOT_PATH.read_text())
    assert all(not row["session_id"].startswith("usage-ledger:") for row in snapshot["rows"])
    assert all(not key.startswith("usage-ledger:") for key in snapshot["sessions"])


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="requires time.tzset")
def test_snapshot_report_survives_timezone_change(monkeypatch: pytest.MonkeyPatch) -> None:
    from analyzer import usage_snapshot

    entry = _entry(
        when=datetime(2026, 9, 1, 16, 30, tzinfo=UTC),
        session_id="snapshot-only",
        model="gpt-demo",
        project="demo",
        agent_id="codex",
        input_tokens=100,
    )
    with monkeypatch.context() as zone_patch:
        zone_patch.setenv("TZ", "Asia/Taipei")
        if hasattr(time, "tzset"):
            time.tzset()
        usage_snapshot.record_entries([entry])
    if hasattr(time, "tzset"):
        time.tzset()
    assert usage_snapshot.read_snapshot()["rows"][0]["date"] == "2026-09-02"
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(datetime(2026, 9, 8, tzinfo=UTC)))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [])

    data = reporter.build_report_data([AgentInfo("codex", "Codex", "unused", True)], "month")

    assert data["cube"]["dates"] == ["2026-09-02"]
    assert data["sessions"][0]["date_idx"] == 0
    assert data["summary"]["total_tokens"] == 100


@pytest.mark.parametrize("period", ["today", "last7", "last30", "month", "all"])
def test_report_cube_uses_generation_date(monkeypatch: pytest.MonkeyPatch, period: str) -> None:
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(datetime(2026, 11, 4, tzinfo=UTC)))
    entry = _entry(
        when=datetime(2026, 10, 30, 12, tzinfo=UTC),
        session_id="old",
        model="gpt-demo",
        project="demo",
        agent_id="codex",
        input_tokens=100,
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [entry])
    data = reporter.build_report_data([AgentInfo("codex", "Codex", "unused", True)], period)

    assert data["cube"]["today"] == "2026-11-04"
    assert data["cube"].get("date_from") == (None if period == "all" else data["date_from"])
    assert data["date_to"] == "2026-11-04"
    if period in ("today", "month"):
        assert data["date_from"] == ("2026-11-04" if period == "today" else "2026-11-01")
        assert data["summary"]["total_tokens"] == 0
        assert all(point["tokens"] == 0 for point in data["daily_trend"])


def _write_year_ledger_days(days: dict[str, dict[str, Any]]) -> None:
    import json

    reporter.YEAR_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    reporter.YEAR_LEDGER_PATH.write_text(
        json.dumps({"schema_version": 1, "days": days}),
        encoding="utf-8",
    )


def _ledger_day_payload(
    *,
    total_tokens: int,
    cost: float,
    agent_tokens: dict[str, int],
    model_tokens: dict[str, int],
    project_tokens: dict[str, int],
    sessions: int,
    agent_versions: dict[str, int] | None = None,
) -> dict[str, Any]:
    day: dict[str, Any] = {
        "total_tokens": total_tokens,
        "cost": cost,
        "agent_tokens": agent_tokens,
        "model_tokens": model_tokens,
        "project_tokens": project_tokens,
        "sessions": sessions,
    }
    if agent_versions is not None:
        day["agent_versions"] = agent_versions
    return day


@pytest.mark.parametrize("old_versions", [None, {"antigravity": 1}])
def test_merge_year_ledger_keeps_old_agy_day_when_session_ids_unavailable(
    old_versions: dict[str, int] | None,
) -> None:
    import json

    day_key = "2026-11-01"
    _write_year_ledger_days(
        {
            day_key: _ledger_day_payload(
                total_tokens=6000,
                cost=9.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"old-proj": 6000},
                sessions=3,
                agent_versions=old_versions,
            )
        }
    )

    current_day: reporter._YearDay = {
        "total_tokens": 4000,
        "cost": 4.5,
        "agent_tokens": {"antigravity": 3000, "codex": 1000},
        "model_tokens": {"gemini-3-pro": 3000, "gpt-5-codex": 1000},
        "project_tokens": {"new-proj": 4000},
        "sessions": 3,
    }
    merged = reporter._merge_year_ledger({day_key: current_day}, trim_before=date(2026, 1, 1))

    assert "agent_versions" not in current_day
    saved = json.loads(reporter.YEAR_LEDGER_PATH.read_text(encoding="utf-8"))
    for result in (merged, saved):
        day = result["days"][day_key]
        assert day["total_tokens"] == 6000
        assert day["cost"] == 9.0
        assert day["agent_tokens"] == {"antigravity": 5000, "codex": 1000}
        assert day["project_tokens"] == {"old-proj": 6000}
        assert day["sessions"] == 3
        assert day.get("agent_versions") == old_versions


@pytest.mark.parametrize("operation", ["read", "merge"])
def test_year_ledger_timeout_uses_saved_data_without_writing(
    monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    import errno
    from types import SimpleNamespace

    from usage_common import file_lock

    day = date(2026, 11, 1)
    day_key = day.isoformat()
    saved_day = _ledger_day_payload(
        total_tokens=100,
        cost=0.0,
        agent_tokens={"codex": 100},
        model_tokens={"gpt-5-codex": 100},
        project_tokens={"proj": 100},
        sessions=1,
    )
    _write_year_ledger_days({day_key: saved_day})

    def held(*_args: object) -> None:
        raise OSError(errno.EAGAIN, "lock is held")

    monkeypatch.setattr(file_lock, "fcntl", SimpleNamespace(flock=held, LOCK_EX=2, LOCK_NB=4))
    monkeypatch.setattr(
        reporter, "exclusive_file_lock", lambda path: file_lock.exclusive_file_lock(path, 0)
    )
    writes: list[reporter._YearLedger] = []
    monkeypatch.setattr(reporter, "_write_year_ledger", writes.append)
    monkeypatch.setattr(ledger_legacy_backfill, "backfill_days", lambda _: True)

    if operation == "read":
        monkeypatch.setattr(
            reporter, "datetime", _fixed_datetime(datetime(2026, 11, 1, 12, tzinfo=UTC))
        )
        data = reporter.build_report_data([], "today")
        assert data["summary"]["total_tokens"] == 100
    else:
        current = reporter._aggregate_year_days(
            [
                _entry(
                    when=datetime(2026, 11, 2, 12, tzinfo=UTC),
                    session_id="new",
                    model="gpt-5-codex",
                    project="proj",
                    agent_id="codex",
                    input_tokens=200,
                )
            ]
        )
        # The background writer must see the timeout so it does not record a success.
        with pytest.raises(file_lock.LockTimeout):
            reporter._merge_year_ledger(current, trim_before=day)
        # The year view merges the available entries without writing the ledger.
        shown: list[dict[str, Any]] = []
        monkeypatch.setattr(reporter, "_aggregate_year_days", lambda _entries: current)
        monkeypatch.setattr(
            reporter,
            "_build_year_output_from_ledger",
            lambda ledger, **_kwargs: shown.append(ledger["days"]),
        )
        reporter.build_year_data([])
        assert shown == [{day_key: saved_day, **current}]
    assert not writes


def test_report_uses_year_ledger_when_lock_file_cannot_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    when = datetime(2026, 11, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))
    _write_year_ledger_days(
        {
            when.date().isoformat(): _ledger_day_payload(
                total_tokens=100,
                cost=0.0,
                agent_tokens={"codex": 100},
                model_tokens={"gpt-5-codex": 100},
                project_tokens={"proj": 100},
                sessions=1,
            )
        }
    )
    real_open = os.open
    lock_path = reporter.YEAR_LEDGER_PATH.with_suffix(".json.lock")

    def open_file(path: Any, *args: Any, **kwargs: Any) -> int:
        if path == lock_path:
            raise PermissionError("lock file is read-only")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_file)
    assert reporter.build_report_data([], "today")["summary"]["total_tokens"] == 100


def test_report_does_not_backfill_corrected_agy_tokens_from_stale_ledger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from analyzer import usage_snapshot

    when = datetime(2026, 11, 1, 12, tzinfo=UTC)
    day = when.date()
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))

    def agy(tokens: int) -> UsageEntry:
        return _entry(
            when=when,
            session_id="agy-1",
            model="gemini-3-pro",
            project="proj",
            agent_id="antigravity",
            input_tokens=tokens,
        )

    old = agy(5000)
    monkeypatch.setattr(usage_snapshot, "AGENT_VERSIONS", {"antigravity": 1})
    usage_snapshot.record_entries([old], entry_dates={id(old): day})
    monkeypatch.setattr(usage_snapshot, "AGENT_VERSIONS", {"antigravity": 2})
    _write_year_ledger_days(
        {
            day.isoformat(): _ledger_day_payload(
                total_tokens=5000,
                cost=0.0,
                agent_tokens={"antigravity": 5000},
                model_tokens={"gemini-3-pro": 5000},
                project_tokens={old.project or "unknown": 5000},
                sessions=1,
                agent_versions={"antigravity": 1},
            )
        }
    )
    live = agy(3000)
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [live])
    data = reporter.build_report_data([AgentInfo("antigravity", "Antigravity", "", True)], "today")
    assert (
        usage_snapshot.period_totals(usage_snapshot.read_snapshot(), day, day).total_tokens == 3000
    )
    assert data["summary"]["total_tokens"] == 3000


def test_all_report_yearly_part_adds_up_to_its_own_total(monkeypatch: pytest.MonkeyPatch) -> None:
    when = datetime(2026, 11, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))
    # An outdated Antigravity count, which the report leaves out of its totals.
    _write_year_ledger_days(
        {
            "2026-10-30": _ledger_day_payload(
                total_tokens=6000,
                cost=0.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"proj": 6000},
                sessions=2,
            )
        }
    )

    def live(tokens: int) -> list[UsageEntry]:
        return [
            _entry(
                when=when,
                session_id="today",
                model="gpt-5-codex",
                project="usage",
                agent_id="codex",
                input_tokens=tokens,
                cost_usd=2.0,
            )
        ]

    agents = [AgentInfo("codex", "Codex", "", True)]
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: live(300))
    reporter.build_report_data(agents, "all")
    # The yearly cache is still fresh here, but the report must not show its older count.
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: live(4000))
    data = reporter.build_report_data(agents, "all")

    assert data["summary"]["total_tokens"] == 5000
    assert data["contribution"]["total_tokens"] == 5000
    assert data["wrapped"]["total_tokens"] == 5000
    assert data["wrapped"]["total_cost"] == data["summary"]["cost_usd"]
    assert data["wrapped"]["top_project"] == "usage"
    grid = {day["date"]: day["tokens"] for week in data["contribution"]["weeks"] for day in week}
    trend = {point["date"]: point["tokens"] for point in data["daily_trend"]}
    assert {day: grid[day] for day in trend} == trend


def test_report_omits_quota_readings_from_a_finished_week(monkeypatch: pytest.MonkeyPatch) -> None:
    from analyzer import dispatch_ledger

    when = datetime(2026, 11, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))
    entry = _entry(
        when=when,
        session_id="today",
        model="gpt-5-codex",
        project="usage",
        agent_id="codex",
        input_tokens=100,
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [entry])
    week = timedelta(days=7)
    monkeypatch.setattr(
        dispatch_ledger,
        "load_windows",
        lambda: {
            "claude-code": dispatch_ledger.QuotaWindow(96.0, when - timedelta(minutes=1), week),
            "codex": dispatch_ledger.QuotaWindow(51.0, when + timedelta(days=2), week),
        },
    )

    data = reporter.build_report_data([AgentInfo("codex", "Codex", "", True)], "today")

    assert data["dispatch_ledger"]["used_pct"] == {"codex": 51.0}


def test_merge_year_ledger_keeps_old_agy_day_when_other_agent_missing() -> None:
    day_key = "2026-11-01"
    _write_year_ledger_days(
        {
            day_key: _ledger_day_payload(
                total_tokens=6000,
                cost=9.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"proj": 6000},
                sessions=3,
            )
        }
    )

    current_day = reporter._aggregate_year_days(
        [
            _entry(
                when=datetime(2026, 11, 1, 10, tzinfo=UTC),
                session_id="agy-1",
                model="gemini-3-pro",
                project="proj",
                agent_id="antigravity",
                input_tokens=3000,
                cost_usd=3.0,
            )
        ]
    )
    current_day[day_key]["sessions"] = 3

    merged = reporter._merge_year_ledger(current_day, trim_before=date(2026, 1, 1))
    day = merged["days"][day_key]
    assert day["total_tokens"] == 6000
    assert day["agent_tokens"] == {"antigravity": 5000, "codex": 1000}
    assert "agent_versions" not in day


def test_merge_year_ledger_keeps_old_agy_day_when_current_agy_is_zero() -> None:
    day_key = "2026-11-01"
    _write_year_ledger_days(
        {
            day_key: _ledger_day_payload(
                total_tokens=6000,
                cost=9.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"proj": 6000},
                sessions=3,
            )
        }
    )

    current_day: reporter._YearDay = {
        "total_tokens": 1000,
        "cost": 1.0,
        "agent_tokens": {"codex": 1000},
        "model_tokens": {"gpt-5-codex": 1000},
        "project_tokens": {"proj": 1000},
        "sessions": 3,
    }
    merged = reporter._merge_year_ledger({day_key: current_day}, trim_before=date(2026, 1, 1))
    day = merged["days"][day_key]
    assert day["total_tokens"] == 6000
    assert day["agent_tokens"] == {"antigravity": 5000, "codex": 1000}
    assert "agent_versions" not in day


def test_merge_year_ledger_keeps_current_version_day_when_total_shrinks() -> None:
    day_key = "2026-11-01"
    _write_year_ledger_days(
        {
            day_key: _ledger_day_payload(
                total_tokens=4000,
                cost=5.0,
                agent_tokens={"antigravity": 3000, "codex": 1000},
                model_tokens={"gemini-3-pro": 3000, "gpt-5-codex": 1000},
                project_tokens={"proj": 4000},
                sessions=3,
                agent_versions={"antigravity": 2},
            )
        }
    )

    current_day: reporter._YearDay = {
        "total_tokens": 3500,
        "cost": 4.0,
        "agent_tokens": {"antigravity": 2500, "codex": 1000},
        "model_tokens": {"gemini-3-pro": 2500, "gpt-5-codex": 1000},
        "project_tokens": {"proj": 3500},
        "sessions": 3,
    }
    merged = reporter._merge_year_ledger({day_key: current_day}, trim_before=date(2026, 1, 1))
    day = merged["days"][day_key]
    assert day["total_tokens"] == 4000
    assert day["agent_tokens"] == {"antigravity": 3000, "codex": 1000}
    assert day["agent_versions"] == {"antigravity": 2}


def test_merge_year_ledger_keeps_old_agy_day_when_sessions_decrease() -> None:
    day_key = "2026-11-01"
    _write_year_ledger_days(
        {
            day_key: _ledger_day_payload(
                total_tokens=6000,
                cost=9.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"proj": 6000},
                sessions=3,
            )
        }
    )

    current_day: reporter._YearDay = {
        "total_tokens": 4000,
        "cost": 4.5,
        "agent_tokens": {"antigravity": 3000, "codex": 1000},
        "model_tokens": {"gemini-3-pro": 3000, "gpt-5-codex": 1000},
        "project_tokens": {"proj": 4000},
        "sessions": 2,
    }
    merged = reporter._merge_year_ledger({day_key: current_day}, trim_before=date(2026, 1, 1))
    day = merged["days"][day_key]
    assert day["total_tokens"] == 6000
    assert day["sessions"] == 3
    assert "agent_versions" not in day


def test_read_year_ledger_accepts_days_without_agent_versions_and_persists_new_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    _write_year_ledger_days(
        {
            "2026-10-30": _ledger_day_payload(
                total_tokens=200,
                cost=0.5,
                agent_tokens={"codex": 200},
                model_tokens={"gpt-5-codex": 200},
                project_tokens={"proj": 200},
                sessions=1,
            ),
            "2026-11-01": _ledger_day_payload(
                total_tokens=6000,
                cost=9.0,
                agent_tokens={"antigravity": 5000, "codex": 1000},
                model_tokens={"gemini-3-pro": 5000, "gpt-5-codex": 1000},
                project_tokens={"proj": 6000},
                sessions=2,
            ),
        }
    )

    loaded = reporter._read_year_ledger()
    assert loaded["schema_version"] == 1
    assert set(loaded["days"]) == {"2026-10-30", "2026-11-01"}
    assert "agent_versions" not in loaded["days"]["2026-10-30"]

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 11, 2, 12, tzinfo=UTC))
    )
    entries = [
        _entry(
            when=datetime(2026, 11, 1, 9, tzinfo=UTC),
            session_id="agy-1",
            model="gemini-3-pro",
            project="proj",
            agent_id="antigravity",
            input_tokens=3000,
            cost_usd=3.0,
        ),
        _entry(
            when=datetime(2026, 11, 1, 10, tzinfo=UTC),
            session_id="codex-1",
            model="gpt-5-codex",
            project="proj",
            agent_id="codex",
            input_tokens=1000,
            cost_usd=1.0,
        ),
        _entry(
            when=datetime(2026, 11, 2, 11, tzinfo=UTC),
            session_id="agy-2",
            model="gemini-3-pro",
            project="proj",
            agent_id="antigravity",
            input_tokens=500,
            cost_usd=0.5,
        ),
    ]
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [entry for entry in entries if entry.agent_id == agent.id],
    )
    monkeypatch.setattr(reporter, "calculate_cost", lambda entry: float(entry.cost_usd or 0.0))

    year_data = reporter.build_year_data(
        [
            AgentInfo("antigravity", "Antigravity", "~/.gemini", True),
            AgentInfo("codex", "Codex", "~/.codex", True),
        ]
    )
    assert year_data["wrapped"]["total_tokens"] == 6700
    assert reporter._YEAR_LEDGER_SCHEMA == 1
    assert reporter._YEAR_CACHE_SCHEMA == 16

    persisted = json.loads(reporter.YEAR_LEDGER_PATH.read_text(encoding="utf-8"))
    assert "agent_versions" not in persisted["days"]["2026-11-01"]
    assert persisted["days"]["2026-11-02"]["agent_versions"] == {"antigravity": 3}
    assert "agent_versions" not in reporter._read_year_ledger()["days"]["2026-11-01"]


@pytest.mark.parametrize("coverage", ["none", "claude-code", "unknown", "codex"])
def test_report_claude_activity_preserves_usage_and_bounds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, coverage: str
) -> None:
    import json

    from loaders import claude_paths

    config = tmp_path / "activity"
    config.mkdir()
    monkeypatch.setattr(claude_paths, "claude_config_dirs", lambda: [config])
    activity_file = config / "stats-cache.json"
    activity_file.write_text(
        json.dumps(
            {
                "dailyActivity": [
                    {"date": day, "messageCount": 290}
                    for day in ["2026-04-01", "2026-04-27", "2026-04-28", "2026-05-01"]
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 4, 28, 12, tzinfo=UTC))
    )
    entries = [
        _entry(
            when=datetime(2026, 4, 26, 12, tzinfo=UTC),
            session_id="codex",
            model="priced",
            project="proj",
            agent_id="codex",
            input_tokens=100,
            cost_usd=1.0,
        )
    ]
    if coverage in {"claude-code", "codex"}:
        entries.append(
            _entry(
                when=datetime(2026, 4, 27, 12, tzinfo=UTC),
                session_id="covered",
                model="priced",
                project="proj",
                agent_id=coverage,
                input_tokens=50,
                cost_usd=0.5,
            )
        )
    if coverage == "unknown":
        _write_year_ledger_days(
            {
                "2026-04-27": _ledger_day_payload(
                    total_tokens=50,
                    cost=0.5,
                    agent_tokens={"unknown": 50},
                    model_tokens={"unknown": 50},
                    project_tokens={"unknown": 50},
                    sessions=0,
                )
            }
        )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda entry: float(entry.cost_usd or 0.0))
    agents = [AgentInfo("codex", "Codex", "", True)]
    data = reporter.build_report_data(agents, "all")
    assert data["summary"]["active_days"] == 4
    expected_missing = ["2026-04-01"]
    if coverage not in {"claude-code", "unknown"}:
        expected_missing.append("2026-04-27")
    expected_missing.append("2026-04-28")
    assert data["claude_missing_dates"] == expected_missing
    assert data["claude_missing_days"] == len(expected_missing)
    assert data["date_from"] == "2026-04-01"
    assert data["date_to"] == "2026-04-28"
    assert data["cube"]["claude_activity_dates"] == ["2026-04-01", "2026-04-27", "2026-04-28"]
    # Removing the activity source shortens the range and preserves recorded usage.
    activity_file.write_text("{}", encoding="utf-8")
    baseline = reporter.build_report_data(agents, "all")
    for key in ["by_agent", "by_model", "by_project", "comparison"]:
        assert dict(data)[key] == dict(baseline)[key]
    assert baseline["date_from"] == "2026-04-26"
    assert data["daily_trend"][25:] == baseline["daily_trend"]
    assert data["summary"]["total_days"] == 28
    for key in data["summary"]:
        if key not in {"active_days", "total_days"}:
            assert dict(data["summary"])[key] == dict(baseline["summary"])[key]
    for row, baseline_row in zip(data["cube"]["rows"], baseline["cube"]["rows"], strict=True):
        assert data["cube"]["dates"][int(row[0])] == baseline["cube"]["dates"][int(baseline_row[0])]
        assert row[1:] == baseline_row[1:]
    for session, baseline_session in zip(data["sessions"], baseline["sessions"], strict=True):
        assert (
            data["cube"]["dates"][session["date_idx"]]
            == baseline["cube"]["dates"][baseline_session["date_idx"]]
        )
        assert dict(session, date_idx=baseline_session["date_idx"]) == baseline_session


def test_report_zero_token_messages_do_not_count_as_active(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 4, 28, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda *_args: [
            _entry(
                when=datetime(2026, 4, 28, 12, tzinfo=UTC),
                session_id="empty",
                model="priced",
                project="proj",
                agent_id="codex",
                input_tokens=0,
            )
        ],
    )
    data = reporter.build_report_data([AgentInfo("codex", "Codex", "", True)], "today")
    assert data["summary"]["active_days"] == 0


def test_report_activity_only_day_has_no_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    from analyzer import claude_activity

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 4, 27, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [])
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset({date(2026, 4, 27)}))
    data = reporter.build_report_data([], "today")
    assert data["summary"]["active_days"] == 1
    assert data["claude_missing_dates"] == ["2026-04-27"]
    assert data["claude_missing_days"] == 1
    assert data["summary"]["total_tokens"] == 0
    assert data["summary"]["cost_usd"] == 0
    assert data["daily_trend"] == [{"date": "2026-04-27", "tokens": 0, "cost": 0.0}]
    assert data["cube"]["rows"] == []


@pytest.mark.parametrize("has_usage", [False, True])
def test_all_report_starts_at_earlier_claude_activity(
    monkeypatch: pytest.MonkeyPatch, has_usage: bool
) -> None:
    from analyzer import claude_activity
    from ui import html_report

    today = datetime(2026, 4, 28, 12, tzinfo=UTC)
    activity_day = date(2026, 4, 26)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(today))
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset({activity_day}))
    entry = _entry(
        when=today,
        session_id="codex",
        model="priced",
        project="proj",
        agent_id="codex",
        input_tokens=100,
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [entry])
    agents = [AgentInfo("codex", "Codex", "", True)] if has_usage else []

    data = reporter.build_report_data(agents, "all")

    assert data["date_from"] == activity_day.isoformat()
    assert data["claude_missing_dates"] == [activity_day.isoformat()]
    assert data["summary"]["active_days"] == 1 + has_usage
    assert data["summary"]["total_tokens"] == (100 if has_usage else 0)
    assert data["cube"]["dates"][0] == activity_day.isoformat()
    html = html_report.generate_html(data, language="en")
    assert 'data-date-from min="2026-04-26" max="2026-04-28"' in html


def test_report_unknown_ledger_excludes_missing_even_without_synthetic_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from analyzer import claude_activity

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 4, 27, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset({date(2026, 4, 27)}))
    _write_year_ledger_days(
        {
            "2026-04-27": _ledger_day_payload(
                total_tokens=50,
                cost=0.5,
                agent_tokens={"unknown": 50},
                model_tokens={"unknown": 50},
                project_tokens={"unknown": 50},
                sessions=0,
            )
        }
    )
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda *_args: [
            _entry(
                when=datetime(2026, 4, 27, 12, tzinfo=UTC),
                session_id="codex",
                model="priced",
                project="proj",
                agent_id="codex",
                input_tokens=100,
            )
        ],
    )
    data = reporter.build_report_data([AgentInfo("codex", "Codex", "", True)], "today")
    assert data["claude_missing_dates"] == []
    assert data["claude_missing_days"] == 0
    assert data["cube"]["unknown_ledger_dates"] == ["2026-04-27"]
    assert all(len(row) == 10 for row in data["cube"]["rows"])


@pytest.mark.parametrize("inactive_gap", [False, True])
def test_year_streaks_include_activity_only_days(
    monkeypatch: pytest.MonkeyPatch, inactive_gap: bool
) -> None:
    from analyzer import claude_activity

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 5, 11, 12, tzinfo=UTC))
    )
    dates = [date(2026, 4, 26) + timedelta(days=index) for index in range(16)]
    holes = {date(2026, 4, 27), date(2026, 5, 9), date(2026, 5, 11)}
    entries = [
        _entry(
            when=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
            session_id=day.isoformat(),
            model="priced",
            project="proj",
            agent_id="codex",
            input_tokens=100,
            cost_usd=0.5,
        )
        for day in dates
        if day not in holes and (not inactive_gap or day != date(2026, 5, 1))
    ]
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda entry: entry.cost_usd)
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset())
    agents = [AgentInfo("codex", "Codex", "", True)]
    baseline = reporter.build_year_data(agents)
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset(holes))
    data = reporter.build_year_data(agents)
    expected = 10 if inactive_gap else 16
    assert data["contribution"]["first_active_date"] == "2026-04-26"
    assert data["contribution"]["current_streak"] == expected
    assert data["contribution"]["longest_streak"] == expected
    assert data["wrapped"]["longest_streak"] == expected
    assert (
        data["contribution"]["active_days"]
        == data["wrapped"]["active_days"]
        == len(dates) - inactive_gap
    )
    for actual, original, allowed in [
        (
            dict(data["contribution"]),
            dict(baseline["contribution"]),
            {"active_days", "current_streak", "longest_streak", "weeks"},
        ),
        (dict(data["wrapped"]), dict(baseline["wrapped"]), {"active_days", "longest_streak"}),
    ]:
        assert {k: v for k, v in actual.items() if k not in allowed} == {
            k: v for k, v in original.items() if k not in allowed
        }
    assert [cell["tokens"] for week in data["contribution"]["weeks"] for cell in week] == [
        cell["tokens"] for week in baseline["contribution"]["weeks"] for cell in week
    ]


def test_year_activity_colors_preserve_tokens_and_tooltips(monkeypatch: pytest.MonkeyPatch) -> None:
    from analyzer import claude_activity
    from ui.report_year import render_year_heatmap

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 5, 11, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(
        claude_activity,
        "activity_dates",
        lambda: frozenset(
            {
                date(2020, 1, 1),
                date(2026, 5, 9),
                date(2026, 5, 11),
                date(2026, 5, 12),
            }
        ),
    )
    data = reporter.build_year_data([])
    cells = {cell["date"]: cell for week in data["contribution"]["weeks"] for cell in week}
    assert cells["2026-05-09"] == {"date": "2026-05-09", "tokens": 0, "level": 1}
    assert cells["2026-05-11"] == {"date": "2026-05-11", "tokens": 0, "level": 1}
    assert cells["2026-05-08"]["level"] == cells["2026-05-12"]["level"] == 0
    assert data["contribution"]["active_days"] == 2
    assert data["contribution"]["current_streak"] == 1
    assert data["wrapped"]["total_tokens"] == data["wrapped"]["total_cost"] == 0
    assert data["contribution"]["first_active_date"] == "2026-05-09"
    rendered = render_year_heatmap(data, "en")
    assert 'title="5/9, 0 tokens" aria-label="5/9, 0 tokens"' in rendered
    assert 'data-year-value="5/9, 0"' in rendered
    assert 'data-year-value="5/8, no record"' in rendered


def test_year_ledger_cross_process_lock_preserves_backfill_and_new_day(tmp_path: Path) -> None:
    import json
    import sqlite3
    import subprocess
    import sys
    import threading
    from contextlib import closing

    legacy_day = "2026-11-15"
    new_day = "2026-11-16"
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "days": {
                    legacy_day: {
                        "total_tokens": 100,
                        "cost": 0.0,
                        "agent_tokens": {},
                        "model_tokens": {},
                        "project_tokens": {},
                        "sessions": 1,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    db_path = tmp_path / "state_5.sqlite"
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute(
            "CREATE TABLE threads (created_at INTEGER, tokens_used INTEGER, model TEXT, cwd TEXT)"
        )
        db.execute(
            "INSERT INTO threads VALUES (?, ?, ?, ?)",
            (datetime.fromisoformat(f"{legacy_day}T12:00:00").timestamp(), 100, "gpt-demo", ""),
        )

    child_code = """
import sys
from pathlib import Path
from unittest.mock import patch
from analyzer import reporter
from loaders import codex_loader

root = Path(sys.argv[1])
real_write = reporter._write_year_ledger

def paused_write(ledger):
    print("ready", flush=True)
    assert sys.stdin.readline().strip() == "continue"
    real_write(ledger)

with (
    patch.object(reporter, "YEAR_LEDGER_PATH", root / "year_ledger.json"),
    patch.object(codex_loader, "STATE_DB", root / "state_5.sqlite"),
    patch.object(reporter, "_write_year_ledger", paused_write),
):
    reporter._read_year_ledger()
"""
    writer_code = """
import sys
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from adapters.types import UsageEntry
from analyzer import reporter
from loaders import codex_loader

root = Path(sys.argv[1])
entry = UsageEntry(
    timestamp=datetime.fromisoformat("2026-11-16T12:00:00").astimezone(),
    session_id="new-session",
    message_id="new-message",
    request_id="",
    model="gpt-demo",
    input_tokens=50,
    output_tokens=0,
    cache_creation_tokens=0,
    cache_read_tokens=0,
    cost_usd=0.0,
    project="example",
    agent_id="codex",
)
with (
    patch.object(reporter, "YEAR_LEDGER_PATH", root / "year_ledger.json"),
    patch.object(codex_loader, "STATE_DB", root / "state_5.sqlite"),
):
    reporter.persist_year_entries([entry], date(2026, 11, 16))
"""
    reader = subprocess.Popen(
        [sys.executable, "-B", "-c", child_code, str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    assert reader.stdin is not None and reader.stdout is not None
    writer: subprocess.Popen[str] | None = None
    try:
        assert reader.stdout.readline().strip() == "ready"
        writer = subprocess.Popen(
            [sys.executable, "-B", "-c", writer_code, str(tmp_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        # While reader holds the file lock, writer must block instead of racing.
        wait_done = threading.Event()

        def _watch_writer() -> None:
            assert writer is not None
            writer.wait()
            wait_done.set()

        watcher = threading.Thread(target=_watch_writer, daemon=True)
        watcher.start()
        assert not wait_done.wait(0.25)

        reader.stdin.write("continue\n")
        reader.stdin.flush()
        assert reader.wait(timeout=5) == 0
        assert wait_done.wait(5)
        assert writer.returncode == 0, writer.stderr.read() if writer.stderr else ""
    finally:
        if reader.poll() is None:
            reader.kill()
        if writer is not None and writer.poll() is None:
            writer.kill()

    saved = json.loads(ledger_path.read_text(encoding="utf-8"))["days"]
    assert saved[legacy_day]["agent_tokens"] == {"codex": 100}
    assert saved[new_day]["total_tokens"] == 50


def test_build_report_data_session_titles_dispatch_and_largest_quota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from analyzer import dispatch_ledger

    fixed_now = datetime(2026, 9, 26, 18, tzinfo=UTC)
    agents = [
        AgentInfo("claude-code", "Claude Code", "~/.claude", True),
        AgentInfo("codex", "Codex", "~/.codex", True),
        AgentInfo("antigravity", "Antigravity", "~/.gemini", True),
    ]
    entries: list[UsageEntry] = []
    # Day 1 (2026-09-25): 7 Claude sessions; only top 5 by (tokens, cost) keep title.
    day1 = datetime(2026, 9, 25, 10, tzinfo=UTC)
    for idx, (tokens, cost) in enumerate(
        [(500, 1.0), (500, 5.0), (400, 2.0), (300, 3.0), (200, 4.0), (100, 9.0), (50, 9.0)]
    ):
        entries.append(
            _entry(
                when=day1 + timedelta(minutes=idx),
                session_id=f"c-{idx}",
                model="claude-sonnet-4",
                project="proj",
                agent_id="claude-code",
                input_tokens=tokens,
                cost_usd=cost,
            )
        )
    # Day 2 (2026-09-26): dispatched Codex and dispatched AGY (fallback title).
    day2 = datetime(2026, 9, 26, 10, tzinfo=UTC)
    entries.extend(
        [
            _entry(
                when=day2,
                session_id="codex-child",
                model="gpt-5-codex",
                project="proj",
                agent_id="codex",
                input_tokens=800,
                cost_usd=8.0,
            ),
            _entry(
                when=day2 + timedelta(minutes=5),
                session_id="agy-child",
                model="gemini-3-flash",
                project="proj",
                agent_id="antigravity",
                input_tokens=700,
                cost_usd=7.0,
            ),
        ]
    )

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(fixed_now))
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [e for e in entries if e.agent_id == agent.id],
    )
    monkeypatch.setattr(reporter, "_load_persona_for_period", _LOAD_PERSONA_FOR_PERIOD)
    monkeypatch.setattr(
        persona_loader,
        "load_report_profile",
        lambda _days: persona_loader.ReportProfile(
            hour_histogram=[0] * 24,
            recent_titles=[],
            titles_by_session={
                **{f"c-{i}": f"Claude Title {i}" for i in range(7)},
                "owner-claude": "Owner AI Title",
            },
        ),
    )
    monkeypatch.setattr(
        dispatch_ledger,
        "load_windows",
        lambda: {
            "codex": dispatch_ledger.QuotaWindow(
                40.0, fixed_now + timedelta(days=1), timedelta(days=7)
            ),
        },
    )
    monkeypatch.setattr(
        dispatch_ledger,
        "estimate_sessions",
        lambda *_args: (
            {
                ("codex", "codex-child", "codex"): 12.345,
                ("antigravity", "agy-child", "antigravity:GEMINI MODELS"): 4.0,
                ("antigravity", "agy-child", "antigravity:CLAUDE AND GPT MODELS"): 18.765,
                ("claude-code", "c-0", "claude-code"): 0.0,
            },
            set(),
        ),
    )
    monkeypatch.setattr(
        dispatch_ledger,
        "build_ledger",
        lambda *_args: {
            "rows": [],
            "unowned_codex": 0,
            "unowned_agy": 0,
            "used_pct": {"codex": 40.0},
            "owners": {
                ("codex", "codex-child"): "owner-claude",
                ("antigravity", "agy-child"): "owner-fallback",
            },
            "owner_titles": {"owner-fallback": "Fallback User Prompt"},
        },
    )

    data = reporter.build_report_data(agents, "last7")

    by_tokens_day1 = [row for row in data["sessions"] if row["start_time"].startswith("2026-09-25")]
    by_tokens_day1.sort(key=lambda r: (r["tokens"], r["cost"]), reverse=True)
    # Top 5 on day 1 have titles; 6th and 7th (100 and 50 tokens) must omit title.
    assert [row.get("title") for row in by_tokens_day1] == [
        "Claude Title 1",
        "Claude Title 0",
        "Claude Title 2",
        "Claude Title 3",
        "Claude Title 4",
        None,
        None,
    ]
    assert all("title" not in row for row in by_tokens_day1[5:])

    codex_row = next(row for row in data["sessions"] if row["tokens"] == 800)
    assert codex_row["title"] == "Owner AI Title"
    assert codex_row["dispatched"] is True

    agy_row = next(row for row in data["sessions"] if row["tokens"] == 700)
    assert agy_row["title"] == "Fallback User Prompt"
    assert agy_row["dispatched"] is True

    c0_row = next(row for row in data["sessions"] if row["tokens"] == 500 and row["cost"] == 1.0)
    assert "dispatched" not in c0_row


def test_handed_out_work_counts_toward_its_project_but_is_saved_as_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from analyzer import dispatch_ledger, usage_snapshot

    now = datetime(2026, 9, 25, 12, tzinfo=UTC)

    def entry(agent: str, session: str, project: str, tokens: int) -> UsageEntry:
        return _entry(
            when=now,
            session_id=session,
            model="model",
            project=project,
            agent_id=agent,
            input_tokens=tokens,
        )

    entries = [
        entry("claude-code", "main", "app", 100),
        entry("codex", "child", "v5", 40),
        entry("codex", "own", "site", 7),
    ]
    saved: list[UsageEntry] = []
    record = usage_snapshot.record_entries

    def spy(items: list[UsageEntry], **kwargs: Any) -> Any:
        saved.extend(items)
        return record(items, **kwargs)

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(now))
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: entries)
    monkeypatch.setattr(usage_snapshot, "record_entries", spy)
    monkeypatch.setattr(
        dispatch_ledger,
        "build_ledger",
        lambda *_args: {
            "rows": [],
            "unowned_codex": 0,
            "unowned_agy": 0,
            "used_pct": {},
            "owners": {("codex", "child"): "main"},
            "owner_titles": {},
        },
    )

    data = reporter.build_report_data([AgentInfo("all", "All", "", True)], "last7")

    assert {row["project"]: row["tokens"] for row in data["by_project"]} == {"app": 140, "site": 7}
    assert data["summary"]["total_tokens"] == 147
    assert sorted(item.project for item in saved) == ["app", "site", "v5"]


def test_short_report_keeps_a_project_claude_used_earlier_in_the_week(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from analyzer import dispatch_ledger

    now = datetime(2026, 9, 25, 12, tzinfo=UTC)

    def entry(agent: str, session: str, project: str, days_ago: int) -> UsageEntry:
        return _entry(
            when=now - timedelta(days=days_ago),
            session_id=session,
            model="model",
            project=project,
            agent_id=agent,
            input_tokens=10,
        )

    entries = [
        entry("claude-code", "old", "realrepo", 5),
        entry("claude-code", "main", "mainrepo", 0),
        entry("codex", "child", "realrepo", 0),
    ]

    def load(_agent: AgentInfo, hours_back: int = 0) -> list[UsageEntry]:
        since = now - timedelta(hours=hours_back)
        return [item for item in entries if not hours_back or item.timestamp >= since]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(now))
    monkeypatch.setattr(reporter, "_load_agent_entries", load)
    monkeypatch.setattr(
        dispatch_ledger,
        "build_ledger",
        lambda *_args: {
            "rows": [],
            "unowned_codex": 0,
            "unowned_agy": 0,
            "used_pct": {},
            "owners": {("codex", "child"): "main"},
            "owner_titles": {},
        },
    )

    data = reporter.build_report_data([AgentInfo("all", "All", "", True)], "today")

    assert {row["project"]: row["tokens"] for row in data["by_project"]} == {
        "mainrepo": 10,
        "realrepo": 10,
    }


@pytest.mark.parametrize("hours_back", [0, 48])
def test_claude_entries_match_a_full_parse_and_skip_unchanged_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, hours_back: int
) -> None:
    config = tmp_path / "custom"
    default = tmp_path / "default" / "projects"
    now = datetime.now(UTC)

    def write(path: Path, rows: list[tuple[str, datetime]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            {
                "type": "assistant",
                "timestamp": timestamp.isoformat(),
                "sessionId": path.stem,
                "requestId": f"request-{message_id}",
                "cwd": str(tmp_path / "demo"),
                "message": {
                    "id": message_id,
                    "model": "claude-opus-4-6",
                    "usage": {
                        "input_tokens": 10,
                        "output_tokens": 3,
                        "cache_creation_input_tokens": 7,
                        "cache_creation": {"ephemeral_1h_input_tokens": 5},
                    },
                },
            }
            for message_id, timestamp in rows
        ]
        path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")

    write(config / "projects" / "a" / "a.jsonl", [("m1", now), ("m2", now - timedelta(days=9))])
    write(default / "b" / "b.jsonl", [("m1", now), ("m3", now)])
    monkeypatch.setattr(reporter, "claude_config_dirs", lambda: [config])
    monkeypatch.setattr(history_loader, "_claude_projects_dirs", lambda: [config / "projects"])
    # Windows spells the same folder with either slash; it must not count as an extra one.
    same_folder = (config / "projects").as_posix()
    monkeypatch.setattr(claude, "get_claude_dirs", lambda: [same_folder, str(default)])
    agent = AgentInfo("claude-code", "Claude Code", str(config), True)

    entries: list[Any] = reporter._load_agent_entries(agent, hours_back)

    assert entries == claude.load_entries(hours_back)
    assert len(entries) == (3 if hours_back == 0 else 2)
    assert {entry.cache_creation_1h_tokens for entry in entries} == {5}

    def fail(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("unchanged Claude logs must come from the cache")

    monkeypatch.setattr(history_loader, "_parse_line", fail)
    monkeypatch.setattr(claude, "_parse_assistant_entry", fail)
    assert reporter._load_agent_entries(agent, hours_back) == entries


def test_year_ranks_use_the_full_year_as_denominator(monkeypatch: pytest.MonkeyPatch) -> None:
    from analyzer import claude_activity

    monkeypatch.setattr(claude_activity, "activity_dates", lambda: {date(2026, 5, 4)})
    ledger = reporter._empty_year_ledger()
    day = reporter._new_year_day()
    day["total_tokens"] = 1000
    day["project_tokens"] = {"unknown": 250, "top": 400, "b": 100, "a": 100, "fourth": 50}
    day["model_tokens"] = {"unknown": 150, "known": 850}
    ledger["days"]["2026-05-05"] = day
    year = reporter._build_year_output_from_ledger(
        ledger, grid_start=date(2026, 5, 3), grid_end=date(2026, 5, 9), today=date(2026, 5, 9)
    )
    assert year["contribution"]["first_active_date"] == "2026-05-04"
    assert year["wrapped"]["top_projects"] == [
        {"name": "top", "pct": 40},
        {"name": "a", "pct": 10},
        {"name": "b", "pct": 10},
    ]
    assert year["wrapped"]["unknown_project_pct"] == 35
    assert year["wrapped"]["top_models"] == [{"name": "known", "pct": 85}]
    assert year["wrapped"]["unknown_model_pct"] == 15


def test_a_short_report_loads_all_fourteen_recent_days(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    when = datetime(2026, 11, 18, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))
    agent = AgentInfo("codex", "Codex", "", True)
    old = _entry(
        when=when - timedelta(days=6),
        session_id="old",
        model="gpt-5",
        project="work",
        agent_id=agent.id,
        input_tokens=100,
    )
    # Early on the first day: a load of exactly 13 days would start later and miss it.
    first_day = when - timedelta(days=13, hours=11)
    oldest = replace(old, timestamp=first_day, session_id="oldest", input_tokens=50)
    recent = replace(old, timestamp=when, session_id="recent", input_tokens=200)
    calls = []

    def load(_agent: AgentInfo, hours_back: int) -> list[UsageEntry]:
        calls.append(hours_back)
        return [oldest, old, recent] if hours_back == 16 * 24 else [recent]

    monkeypatch.setattr(reporter, "_load_agent_entries", load)
    data = reporter.build_report_data([agent], "today")
    matrix = data["recent_hours"]["agents"][0]["hours"]
    assert calls == [16 * 24, 2 * 24]
    assert data["summary"]["total_tokens"] == 200
    assert data["recent_hours"]["covers_from"] == "2026-11-05"
    assert matrix[0][1] == 50
    assert matrix[7][12] == 100
    assert matrix[-1][12] == 200
    assert sum(map(sum, matrix)) == 350
