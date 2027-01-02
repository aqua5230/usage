# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Self, cast

import pytest

from adapters.types import AgentInfo, UsageEntry
from analyzer import persona_loader, reporter
from loaders import cache_quarantine, codex_loader, history_loader
from menubar import app as menubar
from usage_app import report

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _stub_persona_loader(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def fake_load_profile(days_back: int = 30) -> persona_loader.PersonaProfile:
        return persona_loader.PersonaProfile(
            hour_histogram=[0] * 24,
            top_projects=[],
            recent_titles=[],
            total_sessions=0,
            total_messages=0,
        )

    monkeypatch.setattr("analyzer.reporter.persona_loader.load_report_profile", fake_load_profile)
    monkeypatch.setattr(reporter, "YEAR_CACHE_PATH", tmp_path / "year_cache.json")
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", tmp_path / "year_ledger.json")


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
    # Pin no-arg astimezone() to UTC so tests remain deterministic across timezones and on Windows.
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


def _entry_date_utc(entry: UsageEntry) -> date:
    ts = entry.timestamp
    if ts.tzinfo:
        ts = ts.astimezone(UTC)
    return ts.date()


def test_all_languages_have_analyze_label() -> None:
    bundle = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))

    assert bundle["zh-TW"]["analyze_usage"] == "報告"
    assert bundle["zh-CN"]["analyze_usage"] == "报告"
    assert bundle["en"]["analyze_usage"] == "Report"
    assert bundle["ja"]["analyze_usage"] == "レポート"
    assert bundle["ko"]["analyze_usage"] == "리포트"
    for table in bundle.values():
        assert table["project_range_all"]


def test_all_languages_have_cli_statusline_labels() -> None:
    bundle = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))

    expected = {
        "zh-TW": "終端",
        "zh-CN": "终端",
        "en": "Terminal",
        "ja": "ターミナル",
        "ko": "터미널",
    }
    for lang, table in bundle.items():
        label = expected[lang]
        assert table["cli"] == label
        assert table["cli_disabled"] == label
        assert table["cli_enabled"] == f"{label} ✓"
        removed_statusline_message_keys = {
            "statusline_" + suffix for suffix in ("installed", "uninstalled")
        }
        assert removed_statusline_message_keys.isdisjoint(table)
        assert not any(key.startswith("cli_five_hour") for key in table)


def test_load_year_data_cached_writes_missing_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cache_path = tmp_path / ".usage" / "year_cache.json"
    agents = [AgentInfo("codex", "Codex", "~/.codex", True)]
    payload = _empty_year_payload()
    calls = 0

    def fake_build_year_data(received_agents: list[AgentInfo]) -> tuple[dict[str, Any], bool]:
        nonlocal calls
        calls += 1
        assert received_agents == agents
        return payload, True

    monkeypatch.setattr(reporter, "YEAR_CACHE_PATH", cache_path)
    monkeypatch.setattr(reporter, "_build_year_data", fake_build_year_data)

    assert reporter._load_year_data_cached(agents) == payload

    cache = json.loads(cache_path.read_text(encoding="utf-8"))
    assert calls == 1
    assert cache["schema_version"] == reporter._YEAR_CACHE_SCHEMA
    assert isinstance(cache["cached_at"], float)
    assert cache["data"] == payload


def test_load_year_data_cached_uses_fresh_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_path = reporter.YEAR_CACHE_PATH
    payload = _empty_year_payload()
    cache_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_CACHE_SCHEMA,
                "cached_at": time.time(),
                "scope": reporter._year_cache_scope([]),
                "data": payload,
            }
        ),
        encoding="utf-8",
    )

    def fail_build_year_data(_agents: list[AgentInfo]) -> dict[str, Any]:
        raise AssertionError("fresh year cache should not rebuild")

    monkeypatch.setattr(reporter, "_build_year_data", fail_build_year_data)

    assert reporter._load_year_data_cached([]) == payload


def test_load_year_data_cached_keeps_fresh_cache_while_agy_ledger_day_is_unverified(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A stale day may never be verified (deleted sessions, outside the lookback), so it
    # must not disable the year cache for good; lowering a day drops the cache instead.
    when = datetime(2026, 11, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(when))
    ledger = reporter._empty_year_ledger()
    day = reporter._new_year_day()
    day["total_tokens"] = 5000
    day["agent_tokens"] = {"antigravity": 5000}
    day["agent_versions"] = {"antigravity": 1}
    ledger["days"][when.date().isoformat()] = day
    reporter._write_year_ledger(ledger)
    payload = _empty_year_payload()
    reporter._write_year_cache(cast(reporter.YearReportData, payload), [])

    def fail_build_year_data(_agents: list[AgentInfo]) -> dict[str, Any]:
        raise AssertionError("an unverified stale ledger day should not bypass the year cache")

    monkeypatch.setattr(reporter, "_build_year_data", fail_build_year_data)

    assert reporter._load_year_data_cached([]) == payload


def test_load_year_data_cached_rebuilds_expired_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_path = reporter.YEAR_CACHE_PATH
    stale_payload = _empty_year_payload()
    fresh_payload = _empty_year_payload()
    fresh_payload["wrapped"] = {**fresh_payload["wrapped"], "total_tokens": 99}
    cache_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_CACHE_SCHEMA,
                "cached_at": time.time() - reporter.YEAR_CACHE_TTL_SECONDS - 1,
                "data": stale_payload,
            }
        ),
        encoding="utf-8",
    )
    calls = 0

    def fake_build_year_data(_agents: list[AgentInfo]) -> tuple[dict[str, Any], bool]:
        nonlocal calls
        calls += 1
        return fresh_payload, True

    monkeypatch.setattr(reporter, "_build_year_data", fake_build_year_data)

    assert reporter._load_year_data_cached([]) == fresh_payload
    assert calls == 1
    assert json.loads(cache_path.read_text(encoding="utf-8"))["data"] == fresh_payload


def test_load_year_data_cached_rebuilds_bad_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_path = reporter.YEAR_CACHE_PATH
    payload = _empty_year_payload()
    cache_path.write_text("{bad json", encoding="utf-8")
    calls = 0

    def fake_build_year_data(_agents: list[AgentInfo]) -> tuple[dict[str, Any], bool]:
        nonlocal calls
        calls += 1
        return payload, True

    monkeypatch.setattr(reporter, "_build_year_data", fake_build_year_data)

    assert reporter._load_year_data_cached([]) == payload
    assert calls == 1


def test_load_year_data_cached_rebuilds_schema_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_path = reporter.YEAR_CACHE_PATH
    stale_payload = _empty_year_payload()
    fresh_payload = _empty_year_payload()
    fresh_payload["wrapped"] = {**fresh_payload["wrapped"], "active_days": 3}
    cache_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_CACHE_SCHEMA + 1,
                "cached_at": time.time(),
                "data": stale_payload,
            }
        ),
        encoding="utf-8",
    )
    calls = 0

    def fake_build_year_data(_agents: list[AgentInfo]) -> tuple[dict[str, Any], bool]:
        nonlocal calls
        calls += 1
        return fresh_payload, True

    monkeypatch.setattr(reporter, "_build_year_data", fake_build_year_data)

    assert reporter._load_year_data_cached([]) == fresh_payload
    assert calls == 1


def test_html_panels_expose_analyze_action() -> None:
    import panels.payload as payload
    from panels.catalog import PANEL_SPECS

    panels_dir = ROOT / "assets" / "panels"
    # Card-based panels (aquarium/black_hole/classic/cloud_observation/lepidoptera/
    # matrix/migration/newspaper/origami/prism_arcade/stained_glass/win95) share
    # their data-binding logic via
    # panel_core.js, injected at load time through {{CORE_SCRIPT}}; their raw
    # source no longer contains these strings directly, so those must be checked
    # against the resolved (placeholder-substituted) markup instead.
    card_panel_filenames = {
        "aquarium.html",
        "black_hole.html",
        "catppuccin.html",
        "classic.html",
        "cloud_observation.html",
        "lepidoptera.html",
        "maple.html",
        "felt.html",
        "matrix.html",
        "migration.html",
        "sketchbook.html",
        "heart_monitor.html",
        "newspaper.html",
        "origami.html",
        "prism_arcade.html",
        "stained_glass.html",
        "skyline.html",
        "snow_village.html",
        "firefly_forest.html",
        "phoenix.html",
        "christmas_eve.html",
        "sun_moon_lake.html",
        "sky_lanterns.html",
        "shoji.html",
        "win95.html",
    }

    for spec in PANEL_SPECS:
        path = panels_dir / spec.html_filename
        html = (
            payload._load_panel_html(path.name)
            if path.name in card_panel_filenames
            else path.read_text(encoding="utf-8")
        )
        if path.name in card_panel_filenames:
            assert 'data-card="muse"' in html, path.name
            assert "renderMuse(state.muse)" in html, path.name
            assert "hideMuse: true" in html, path.name
        # Basketball Night has no Report: the other games replace its project card.
        has_report_button = path.name != "basketball.html"
        assert ('data-action="analyze"' in html) is has_report_button, path.name
        assert ('data-i18n="analyze_usage"' in html) is has_report_button, path.name
        assert "analyze_all" not in html, path.name
        # Basketball Night shows the other games where every other panel lists projects.
        assert ("projectsAll" in html) is (path.name != "basketball.html"), path.name
        assert 'data-action="toggle-statusline"' not in html, path.name


def test_generate_analysis_report_uses_analyzer_pipeline(
    monkeypatch: Any,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agents = [AgentInfo("codex", "Codex", "~/.codex", True)]
    report_data: dict[str, object] = {"summary": {"total_tokens": 123}}
    calls: dict[str, object] = {}

    def fake_build_report_data(received_agents: list[AgentInfo], period: str) -> dict[str, object]:
        calls["agents"] = received_agents
        calls["period"] = period
        return report_data

    def fake_save_and_open(
        received_data: dict[str, object],
        *,
        language: str | None = None,
        default_range: str | None = None,
    ) -> str:
        calls["data"] = received_data
        calls["language"] = language
        calls["default_range"] = default_range
        return "~/.usage-reports/usage-report-test.html"

    monkeypatch.setattr(report, "detect_agents", lambda: agents)
    monkeypatch.setattr(report, "build_report_data", fake_build_report_data)
    monkeypatch.setattr(report, "save_and_open", fake_save_and_open)

    assert report.main(["--period", "all", "--default-range", "month"]) == 0
    assert capsys.readouterr().out.strip() == "~/.usage-reports/usage-report-test.html"
    assert calls == {
        "agents": agents,
        "period": "all",
        "data": report_data,
        "language": None,
        "default_range": "month",
    }


def test_generate_analysis_report_propagates_language(
    monkeypatch: Any,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agents = [AgentInfo("codex", "Codex", "~/.codex", True)]
    report_data: dict[str, object] = {"summary": {"total_tokens": 123}}
    calls: dict[str, object] = {}

    def fake_build_report_data(received_agents: list[AgentInfo], period: str) -> dict[str, object]:
        calls["agents"] = received_agents
        calls["period"] = period
        return report_data

    def fake_save_and_open(
        received_data: dict[str, object],
        *,
        language: str | None = None,
        default_range: str | None = None,
    ) -> str:
        calls["data"] = received_data
        calls["language"] = language
        calls["default_range"] = default_range
        return "~/.usage-reports/usage-report-test.html"

    monkeypatch.setattr(report, "detect_agents", lambda: agents)
    monkeypatch.setattr(report, "build_report_data", fake_build_report_data)
    monkeypatch.setattr(report, "save_and_open", fake_save_and_open)

    assert report.main(["--period", "all", "--default-range", "month", "--language", "zh-TW"]) == 0
    assert capsys.readouterr().out.strip() == "~/.usage-reports/usage-report-test.html"
    assert calls == {
        "agents": agents,
        "period": "all",
        "data": report_data,
        "language": "zh-TW",
        "default_range": "month",
    }


def test_app_analyze_uses_project_range_period(
    monkeypatch: Any,
) -> None:
    calls: list[str] = []

    class InlineThread:
        def __init__(
            self,
            *,
            target: Any,
            args: tuple[Any, ...] = (),
            daemon: bool = False,
        ) -> None:
            self.target = target
            self.args = args

        def start(self) -> None:
            self.target(*self.args)

    delegate = menubar.AppDelegate.alloc().initWithMock_interval_(False, 60)
    monkeypatch.setattr("menubar.app.threading.Thread", InlineThread)

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        # Source bootstrap embeds all report arguments in its final element.
        for period in ("last30", "all"):
            if f"'--default-range','{period}'" in argv[-1]:
                calls.append(period)
        return subprocess.CompletedProcess(argv, 0, stdout="~/.usage-reports/report.html\n")

    monkeypatch.setattr("menubar.actions.subprocess.run", fake_run)
    monkeypatch.setattr(
        delegate,
        "performSelectorOnMainThread_withObject_waitUntilDone_",
        lambda *args: None,
    )

    delegate.analyzeUsage_(None)
    delegate.analyzeUsage_("all")

    assert calls == ["last30", "all"]


def test_analysis_period_from_project_range() -> None:
    assert menubar._analysis_period_from_project_range("1d") == "today"
    assert menubar._analysis_period_from_project_range("yesterday") == "yesterday"
    assert menubar._analysis_period_from_project_range("7d") == "last7"
    assert menubar._analysis_period_from_project_range("30d") == "last30"
    assert menubar._analysis_period_from_project_range("all") == "all"


def test_report_codex_entries_use_shared_loader(monkeypatch: Any) -> None:
    source_entry = history_loader.UsageEntry(
        timestamp=datetime(2026, 5, 21, tzinfo=UTC),
        session_id="s1",
        message_id="m1",
        request_id="r1",
        model="gpt-test",
        input_tokens=1,
        output_tokens=2,
        cache_creation_tokens=3,
        cache_read_tokens=4,
        cost_usd=0.5,
        project="usage",
    )
    calls: dict[str, int] = {}

    def fake_load_entries(*, hours_back: int = 0) -> list[history_loader.UsageEntry]:
        calls["hours_back"] = hours_back
        return [source_entry]

    monkeypatch.setattr("analyzer.reporter.codex_loader.load_entries", fake_load_entries)

    entries = reporter._load_agent_entries(AgentInfo("codex", "Codex", "~/.codex", True), 24)

    assert calls == {"hours_back": 24}
    assert len(entries) == 1
    assert entries[0].agent_id == "codex"
    assert entries[0].total_tokens == source_entry.total_tokens


def test_report_today_uses_expected_codex_hours_back(monkeypatch: Any) -> None:
    today = datetime.now(tz=UTC)
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    recent_entry = history_loader.UsageEntry(
        timestamp=today,
        session_id="recent",
        message_id="recent",
        request_id="",
        model="gpt-test",
        input_tokens=1,
        output_tokens=2,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=0.01,
        project="usage",
    )
    calls: dict[str, int] = {}

    def fake_load_entries(*, hours_back: int = 0) -> list[history_loader.UsageEntry]:
        calls["hours_back"] = hours_back
        return [recent_entry]

    monkeypatch.setattr("analyzer.reporter.codex_loader.load_entries", fake_load_entries)
    monkeypatch.setattr(reporter, "_build_year_data", lambda _agents: (_empty_year_payload(), True))

    data = reporter.build_report_data([agent], "today")

    assert data["summary"]["total_tokens"] == 3
    assert data["comparison"]["has_prev"] is False
    assert calls == {"hours_back": 48}


def test_report_week_includes_previous_period_comparison(monkeypatch: Any) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 5, 14, tzinfo=UTC),
            session_id="prev-1",
            message_id="prev-1",
            request_id="",
            model="gpt-5-mini",
            input_tokens=100,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="old",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 15, tzinfo=UTC),
            session_id="prev-2",
            message_id="prev-2",
            request_id="",
            model="gpt-5-codex",
            input_tokens=300,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=3.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 18, tzinfo=UTC),
            session_id="cur-1",
            message_id="cur-1",
            request_id="",
            model="gpt-5-codex",
            input_tokens=600,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=6.0,
            project="usage",
            agent_id="codex",
        ),
    ]
    calls: dict[str, int] = {}

    def fake_load_agent_entries(
        received_agent: AgentInfo,
        hours_back: int = 0,
    ) -> list[UsageEntry]:
        assert received_agent == agent
        calls["hours_back"] = hours_back
        return entries

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 5, 21, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_load_agent_entries", fake_load_agent_entries)
    monkeypatch.setattr("analyzer.reporter.subscription.load_subscriptions", lambda: [])
    monkeypatch.setattr(reporter, "_build_year_data", lambda _agents: (_empty_year_payload(), True))

    data = reporter.build_report_data([agent], "week")

    assert calls == {"hours_back": 216}
    assert data["summary"]["total_tokens"] == 600
    assert data["comparison"] == {
        "period": "week",
        "has_prev": True,
        "prev_tokens": 400,
        "prev_cost": 4.0,
    }


def test_report_last7_includes_previous_period_comparison(monkeypatch: Any) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 5, 8, tzinfo=UTC),
            session_id="prev-1",
            message_id="prev-1",
            request_id="",
            model="gpt-5-mini",
            input_tokens=100,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="old",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 14, tzinfo=UTC),
            session_id="prev-2",
            message_id="prev-2",
            request_id="",
            model="gpt-5-codex",
            input_tokens=300,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=3.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 15, tzinfo=UTC),
            session_id="cur-1",
            message_id="cur-1",
            request_id="",
            model="gpt-5-codex",
            input_tokens=600,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=6.0,
            project="usage",
            agent_id="codex",
        ),
    ]
    calls: dict[str, int] = {}

    def fake_load_agent_entries(
        received_agent: AgentInfo,
        hours_back: int = 0,
    ) -> list[UsageEntry]:
        assert received_agent == agent
        calls["hours_back"] = hours_back
        return entries

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 5, 21, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_load_agent_entries", fake_load_agent_entries)
    monkeypatch.setattr("analyzer.reporter.subscription.load_subscriptions", lambda: [])
    monkeypatch.setattr(reporter, "_build_year_data", lambda _agents: (_empty_year_payload(), True))

    data = reporter.build_report_data([agent], "last7")

    # Loads four earlier weeks, but falls back to the previous week when they have no records.
    assert calls == {"hours_back": 864}
    assert data["summary"]["total_tokens"] == 600
    assert data["comparison"] == {
        "period": "last7",
        "has_prev": True,
        "prev_tokens": 400,
        "prev_cost": 4.0,
    }


def test_build_report_data_includes_serialized_persona(monkeypatch: Any) -> None:
    histogram = [0] * 24
    histogram[9] = 3
    calls: list[int] = []

    def fake_load_profile(days_back: int = 30) -> persona_loader.PersonaProfile:
        calls.append(days_back)
        return persona_loader.PersonaProfile(
            hour_histogram=histogram,
            top_projects=[("do-not-render-here", 9)],
            recent_titles=["Ship HTML report"],
            total_sessions=2,
            total_messages=3,
        )

    monkeypatch.setattr("analyzer.reporter.persona_loader.load_report_profile", fake_load_profile)
    monkeypatch.setattr("analyzer.reporter.subscription.load_subscriptions", lambda: [])

    data = reporter.build_report_data([], "last7")

    assert calls == [365]
    assert data["persona"] == {
        "hour_histogram": histogram,
        "recent_titles": ["Ship HTML report"],
    }
    assert len(data["persona"]["hour_histogram"]) == 24
    assert isinstance(data["persona"]["recent_titles"], list)


def test_report_today_uses_codex_token_count_deltas(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    codex_loader._jsonl_cache.clear()
    sessions_dir = tmp_path / "sessions"
    monkeypatch.setattr(codex_loader, "SESSIONS_DIR", sessions_dir)
    monkeypatch.setattr(codex_loader, "LOGS_DB", tmp_path / "missing-logs.sqlite")
    monkeypatch.setattr(codex_loader, "_load_thread_models", lambda: {"session-1": "gpt-test"})
    now = datetime.now().astimezone()
    yesterday = now - timedelta(days=1)
    lines = [
        {
            "type": "session_meta",
            "payload": {
                "id": "session-1",
                "timestamp": yesterday.isoformat(),
                "cwd": "/tmp/usage",
            },
        },
        {
            "type": "event_msg",
            "timestamp": yesterday.isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 100,
                        "cached_input_tokens": 10,
                        "output_tokens": 20,
                    }
                },
            },
        },
        {
            "type": "event_msg",
            "timestamp": now.isoformat(),
            "payload": {
                "type": "token_count",
                "info": {
                    "total_token_usage": {
                        "input_tokens": 150,
                        "cached_input_tokens": 15,
                        "output_tokens": 35,
                    }
                },
            },
        },
    ]
    path = sessions_dir / "session-1.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")

    data = reporter.build_report_data(
        [AgentInfo("codex", "Codex", "~/.codex", True)],
        "today",
    )

    assert data["summary"]["total_tokens"] == 65


def test_build_year_data_computes_streaks_across_month_boundary(monkeypatch: Any) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 5, 29, 12, tzinfo=UTC),
            session_id="s1",
            message_id="m1",
            request_id="",
            model="gpt-5-codex",
            input_tokens=20,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 30, 12, tzinfo=UTC),
            session_id="s2",
            message_id="m2",
            request_id="",
            model="gpt-5-codex",
            input_tokens=30,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 5, 31, 12, tzinfo=UTC),
            session_id="s3",
            message_id="m3",
            request_id="",
            model="gpt-5-codex",
            input_tokens=40,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 1, 12, tzinfo=UTC),
            session_id="s4",
            message_id="m4",
            request_id="",
            model="gpt-5-codex",
            input_tokens=50,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="usage",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 3, 12, tzinfo=UTC),
            session_id="s5",
            message_id="m5",
            request_id="",
            model="gpt-5-codex",
            input_tokens=90,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="usage",
            agent_id="codex",
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", _fixed_datetime(datetime(2026, 6, 3, 9, tzinfo=UTC)))
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda entry: float(entry.input_tokens) / 10)

    data = reporter.build_year_data([agent])

    assert data["contribution"]["active_days"] == 5
    assert data["contribution"]["current_streak"] == 1
    assert data["contribution"]["longest_streak"] == 4
    assert data["contribution"]["busiest_day"] == {"date": "2026-06-03", "tokens": 90}
    assert data["wrapped"]["longest_streak"] == 4


def test_build_year_data_keeps_ledger_days_missing_from_current_entries(
    monkeypatch: Any,
    tmp_path: Path,
) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    first_day = UsageEntry(
        timestamp=datetime(2026, 6, 17, 10, tzinfo=UTC),
        session_id="a",
        message_id="a",
        request_id="",
        model="gpt-5-codex",
        input_tokens=100,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=1.0,
        project="usage",
        agent_id="codex",
    )
    second_day = UsageEntry(
        timestamp=datetime(2026, 6, 18, 10, tzinfo=UTC),
        session_id="b",
        message_id="b",
        request_id="",
        model="gpt-5-codex",
        input_tokens=200,
        output_tokens=0,
        cache_creation_tokens=0,
        cache_read_tokens=0,
        cost_usd=2.0,
        project="usage",
        agent_id="codex",
    )
    entry_batches = [[first_day, second_day], [second_day]]

    def fake_load_agent_entries(
        received_agent: AgentInfo,
        hours_back: int = 0,
    ) -> list[UsageEntry]:
        assert received_agent == agent
        assert hours_back > 0
        return entry_batches.pop(0)

    ledger_path = tmp_path / ".usage" / "year_ledger.json"
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    fixed_now = _fixed_datetime(datetime(2026, 6, 21, 12, tzinfo=UTC))
    monkeypatch.setattr(reporter, "datetime", fixed_now)
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_load_agent_entries", fake_load_agent_entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda entry: float(entry.cost_usd or 0.0))

    reporter.build_year_data([agent])
    data = reporter.build_year_data([agent])

    cells = {cell["date"]: cell for week in data["contribution"]["weeks"] for cell in week}
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))

    assert cells["2026-06-17"]["tokens"] == 100
    assert cells["2026-06-18"]["tokens"] == 200
    assert data["wrapped"]["total_tokens"] == 300
    assert data["wrapped"]["active_days"] == 2
    assert ledger["days"]["2026-06-17"]["total_tokens"] == 100


def test_read_year_ledger_preserves_days_from_older_schema(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "days": {
                    "2026-06-17": {
                        "total_tokens": 100,
                        "cost": 1.5,
                        "model_tokens": {"gpt-5": 100},
                        "project_tokens": {"usage": 100},
                        "agent_tokens": {"codex": 100},
                        "sessions": 2,
                    },
                    "2026-06-18": {
                        "total_tokens": 200,
                        "cost": 2.5,
                        "model_tokens": {"claude-sonnet": 200},
                        "project_tokens": {"usage": 200},
                        "agent_tokens": {"claude-code": 200},
                        "sessions": 3,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    monkeypatch.setattr(reporter, "_YEAR_LEDGER_SCHEMA", 2)

    ledger = reporter._read_year_ledger()

    assert ledger["schema_version"] == 2
    assert set(ledger["days"]) == {"2026-06-17", "2026-06-18"}
    assert ledger["days"]["2026-06-17"]["agent_tokens"] == {"codex": 100}
    assert ledger["days"]["2026-06-18"]["total_tokens"] == 200


def test_read_year_ledger_preserves_older_days_without_model_tokens(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "days": {
                    "2026-06-17": {
                        "total_tokens": 100,
                        "cost": 1.5,
                        "sessions": 2,
                    },
                    "2026-06-18": {
                        "total_tokens": 200,
                        "cost": 2.5,
                        "model_tokens": {"claude-sonnet": 200},
                        "sessions": 3,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    monkeypatch.setattr(reporter, "_YEAR_LEDGER_SCHEMA", 2)

    ledger = reporter._read_year_ledger()

    assert set(ledger["days"]) == {"2026-06-17", "2026-06-18"}
    assert ledger["days"]["2026-06-17"]["model_tokens"] == {}


def test_read_year_ledger_merges_git_project_names(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_LEDGER_SCHEMA,
                "days": {
                    "2026-06-17": {
                        "total_tokens": 150,
                        "cost": 1.5,
                        "model_tokens": {"model.git": 150},
                        "project_tokens": {"my-project": 100, "my-project.git": 50},
                        "agent_tokens": {"agent.git": 150},
                        "sessions": 2,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)

    ledger = reporter._read_year_ledger()

    assert ledger["days"]["2026-06-17"]["project_tokens"] == {"my-project": 150}
    assert ledger["days"]["2026-06-17"]["model_tokens"] == {"model.git": 150}
    assert ledger["days"]["2026-06-17"]["agent_tokens"] == {"agent.git": 150}


def test_read_year_ledger_merges_raw_agy_model_names(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_LEDGER_SCHEMA,
                "days": {
                    "2026-10-01": {
                        "total_tokens": 100,
                        "cost": 0.0,
                        "model_tokens": {
                            "gemini-3.8-flash-n": 40,
                            "gemini-3.8-flash": 30,
                            "claude-sonnet-5-5-medium": 20,
                            "gpt-5.6-sol": 10,
                        },
                        "sessions": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)

    ledger = reporter._read_year_ledger()

    assert ledger["days"]["2026-10-01"]["model_tokens"] == {
        "gemini-3.8-flash": 70,
        "claude-sonnet-5-5": 20,
        "gpt-5.6-sol": 10,
    }


def test_read_year_ledger_preserves_dot_git_project_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_LEDGER_SCHEMA,
                "days": {
                    "2026-06-17": {
                        "total_tokens": 10,
                        "cost": 0.0,
                        "project_tokens": {".git": 10},
                        "sessions": 1,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)

    ledger = reporter._read_year_ledger()

    assert ledger["days"]["2026-06-17"]["project_tokens"] == {".git": 10}


def test_read_year_ledger_quarantines_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text("{not-json", encoding="utf-8")
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", quarantine_dir)
    quarantine_calls: list[tuple[Path, str]] = []
    quarantine = cache_quarantine.quarantine

    def tracked_quarantine(path: Path, reason: str) -> None:
        quarantine_calls.append((path, reason))
        quarantine(path, reason)

    monkeypatch.setattr(cache_quarantine, "quarantine", tracked_quarantine)

    ledger = reporter._read_year_ledger()

    assert ledger == reporter._empty_year_ledger()
    assert quarantine_calls == [(ledger_path, "year ledger unreadable")]


def test_read_year_ledger_quarantines_non_dict_days(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps({"schema_version": reporter._YEAR_LEDGER_SCHEMA, "days": []}),
        encoding="utf-8",
    )
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", quarantine_dir)
    quarantine_calls: list[tuple[Path, str]] = []
    quarantine = cache_quarantine.quarantine

    def tracked_quarantine(path: Path, reason: str) -> None:
        quarantine_calls.append((path, reason))
        quarantine(path, reason)

    monkeypatch.setattr(cache_quarantine, "quarantine", tracked_quarantine)

    ledger = reporter._read_year_ledger()

    assert ledger == reporter._empty_year_ledger()
    assert quarantine_calls == [(ledger_path, "year ledger schema unreadable")]


def test_read_year_ledger_quarantines_when_all_days_are_unparseable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    ledger_path = tmp_path / "year_ledger.json"
    ledger_path.write_text(
        json.dumps(
            {
                "schema_version": reporter._YEAR_LEDGER_SCHEMA,
                "days": {
                    "not-a-date": {
                        "total_tokens": 100,
                        "cost": 1.5,
                        "sessions": 2,
                    },
                    "2026-06-18": {"total_tokens": "invalid"},
                },
            }
        ),
        encoding="utf-8",
    )
    quarantine_dir = tmp_path / "quarantine"
    monkeypatch.setattr(reporter, "YEAR_LEDGER_PATH", ledger_path)
    monkeypatch.setattr(cache_quarantine, "QUARANTINE_DIR", quarantine_dir)
    quarantine_calls: list[tuple[Path, str]] = []
    quarantine = cache_quarantine.quarantine

    def tracked_quarantine(path: Path, reason: str) -> None:
        quarantine_calls.append((path, reason))
        quarantine(path, reason)

    monkeypatch.setattr(cache_quarantine, "quarantine", tracked_quarantine)

    ledger = reporter._read_year_ledger()

    assert ledger == reporter._empty_year_ledger()
    assert quarantine_calls == [(ledger_path, "year ledger days unparseable")]


def test_contribution_level_uses_quantile_thresholds_for_edges() -> None:
    assert reporter._contribution_thresholds([]) == []
    assert reporter._contribution_level(0, []) == 0

    one_day_thresholds = reporter._contribution_thresholds([100])
    assert one_day_thresholds == [100, 100, 100, 100]
    assert reporter._contribution_level(100, one_day_thresholds) == 1

    same_thresholds = reporter._contribution_thresholds([50, 50, 50])
    assert same_thresholds == [50, 50, 50, 50]
    assert [reporter._contribution_level(50, same_thresholds) for _ in range(3)] == [1, 1, 1]

    sparse_thresholds = reporter._contribution_thresholds([10, 20, 30])
    assert sparse_thresholds == [10, 20, 30, 30]
    sparse_levels = [
        reporter._contribution_level(tokens, sparse_thresholds) for tokens in [10, 20, 30]
    ]
    assert sparse_levels == [1, 2, 3]


def test_build_year_data_uses_quantile_levels_and_selects_dragon(monkeypatch: Any) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 6, 15, 10, tzinfo=UTC),
            session_id="s1",
            message_id="m1",
            request_id="",
            model="gpt-5-codex",
            input_tokens=1000,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.1,
            project="tiny",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 16, 10, tzinfo=UTC),
            session_id="s2",
            message_id="m2",
            request_id="",
            model="gpt-5-codex",
            input_tokens=2000,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.1,
            project="small",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 17, 10, tzinfo=UTC),
            session_id="s3",
            message_id="m3",
            request_id="",
            model="gpt-5-codex",
            input_tokens=3000,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.1,
            project="medium",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 18, 10, tzinfo=UTC),
            session_id="s4",
            message_id="m4",
            request_id="",
            model="gpt-5-codex",
            input_tokens=4000,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.1,
            project="huge",
            agent_id="codex",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 18, 11, tzinfo=UTC),
            session_id="c1",
            message_id="c1",
            request_id="",
            model="claude-sonnet-4",
            input_tokens=500,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.1,
            project="claude-side",
            agent_id="claude-code",
        ),
    ]

    fixed_now = _fixed_datetime(datetime(2026, 6, 21, 12, tzinfo=UTC))
    monkeypatch.setattr(reporter, "datetime", fixed_now)
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda _agent, _hours_back=0: entries)
    monkeypatch.setattr(reporter, "calculate_cost", lambda _entry: 0.25)

    data = reporter.build_year_data([agent])
    levels = {
        cell["date"]: cell["level"]
        for week in data["contribution"]["weeks"]
        for cell in week
        if cell["tokens"] > 0
    }

    assert levels["2026-06-15"] == 1
    assert levels["2026-06-16"] == 2
    assert levels["2026-06-17"] == 3
    assert levels["2026-06-18"] == 4
    assert data["wrapped"]["beast"] == "dragon"
    assert data["wrapped"]["top_project"] == "huge"


def test_build_year_data_prefers_phoenix_on_tie(monkeypatch: Any) -> None:
    class FixedDateTime:
        @staticmethod
        def now() -> datetime:
            return datetime(2026, 6, 21, 12, tzinfo=UTC)

    agents = [
        AgentInfo("claude-code", "Claude Code", "~/.claude", True),
        AgentInfo("codex", "Codex", "~/.codex", True),
    ]
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 6, 20, 10, tzinfo=UTC),
            session_id="claude",
            message_id="claude",
            request_id="",
            model="claude-sonnet-4",
            input_tokens=100,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="shared",
            agent_id="claude-code",
        ),
        UsageEntry(
            timestamp=datetime(2026, 6, 20, 11, tzinfo=UTC),
            session_id="codex",
            message_id="codex",
            request_id="",
            model="gpt-5-codex",
            input_tokens=100,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=1.0,
            project="shared",
            agent_id="codex",
        ),
    ]

    monkeypatch.setattr(reporter, "datetime", FixedDateTime)
    monkeypatch.setattr(
        reporter,
        "_load_agent_entries",
        lambda agent, _hours_back=0: [entry for entry in entries if entry.agent_id == agent.id],
    )
    monkeypatch.setattr(reporter, "calculate_cost", lambda _entry: 1.0)

    data = reporter.build_year_data(agents)

    assert data["wrapped"]["beast"] == "phoenix"
    assert data["wrapped"]["claude_tokens"] == 100
    assert data["wrapped"]["codex_tokens"] == 100


def test_report_last30_uses_expected_codex_hours_back(monkeypatch: Any) -> None:
    agent = AgentInfo("codex", "Codex", "~/.codex", True)
    calls: dict[str, int] = {}

    def fake_full(*, hours_back: int = 0) -> list[history_loader.UsageEntry]:
        calls["full_hours_back"] = hours_back
        return []

    monkeypatch.setattr("analyzer.reporter.codex_loader.load_entries", fake_full)
    monkeypatch.setattr(reporter, "_build_year_data", lambda _agents: (_empty_year_payload(), True))

    reporter.build_report_data([agent], "last30")

    assert calls == {"full_hours_back": 744}


def test_build_report_data_by_model_includes_cost_known(monkeypatch: Any) -> None:
    """by_model entries include cost_known field for pricing availability."""
    from datetime import UTC, datetime

    from adapters.types import UsageEntry

    # Mix of priced and unpriced models
    fixed_date = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
    entries = [
        UsageEntry(
            timestamp=fixed_date,
            session_id="s1",
            message_id="m1",
            request_id="r1",
            model="claude-opus-4-8",
            input_tokens=1000,
            output_tokens=500,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=None,
            project="test",
            agent_id="claude-code",
            message_count=1,
        ),
        UsageEntry(
            timestamp=fixed_date.replace(hour=13),
            session_id="s2",
            message_id="m2",
            request_id="r2",
            model="glm-5.2",  # Unpriced model
            input_tokens=2000,
            output_tokens=1000,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=None,
            project="test",
            agent_id="claude-code",
            message_count=1,
        ),
    ]

    # Mock _load_agent_entries directly to avoid loading real data
    monkeypatch.setattr("analyzer.reporter._load_agent_entries", lambda agent, hours_back: entries)
    monkeypatch.setattr("analyzer.reporter.subscription.load_subscriptions", lambda: [])
    monkeypatch.setattr("analyzer.reporter._load_persona_for_period", lambda period: (None, {}))
    # cost_known must not depend on real LiteLLM pricing (offline CI has none)
    monkeypatch.setattr(
        "analyzer.reporter.is_model_priced",
        lambda model: model == "claude-opus-4-8",
    )
    monkeypatch.setattr("analyzer.reporter.datetime", _fixed_datetime(fixed_date))
    monkeypatch.setattr(reporter, "_entry_date", _entry_date_utc)

    agent = AgentInfo("claude-code", "Claude Code", "~/.claude", True)
    data = reporter.build_report_data([agent], "today")

    by_model = data.get("by_model", [])
    assert len(by_model) == 2

    # Find the priced model (claude-opus-4-8)
    priced_model = next((m for m in by_model if m["model"] == "claude-opus-4-8"), None)
    assert priced_model is not None
    assert priced_model.get("cost_known") is True

    # Find the unpriced model (glm-5.2)
    unpriced_model = next((m for m in by_model if m["model"] == "glm-5.2"), None)
    assert unpriced_model is not None
    assert unpriced_model.get("cost_known") is False


def test_year_activity_is_fresh_and_kept_out_of_disk_cache(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from copy import deepcopy

    from loaders import claude_paths

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 4, 28, 12, tzinfo=UTC))
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: [])
    monkeypatch.setattr(claude_paths, "claude_config_dirs", lambda: [tmp_path])
    activity_file = tmp_path / "stats-cache.json"
    activity_file.write_text(
        json.dumps(
            {
                "dailyActivity": [
                    {"date": day, "messageCount": 290}
                    for day in ["2020-01-01", "2026-04-27", "2026-04-29"]
                ]
            }
        ),
        encoding="utf-8",
    )
    data = reporter._load_year_data_cached([])
    assert data["contribution"]["active_days"] == data["wrapped"]["active_days"] == 1
    cached_bytes = reporter.YEAR_CACHE_PATH.read_bytes()
    cached = json.loads(cached_bytes)
    assert cached["data"]["contribution"]["active_days"] == 0
    assert cached["data"]["wrapped"]["active_days"] == 0
    assert set(cached["data"]) == {"contribution", "wrapped"}
    assert cached["schema_version"] == 16
    assert all(day["tokens"] == 0 for week in data["contribution"]["weeks"] for day in week)
    assert data["wrapped"]["total_tokens"] == data["wrapped"]["total_cost"] == 0
    activity_file.write_text(
        json.dumps(
            {
                "dailyActivity": [
                    {"date": day, "messageCount": 1} for day in ["2026-04-27", "2026-04-28"]
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(reporter, "_build_year_data", lambda _: pytest.fail("must use year cache"))
    warm = reporter._load_year_data_cached([])
    assert warm["contribution"]["active_days"] == warm["wrapped"]["active_days"] == 2
    activity_file.write_text("{}", encoding="utf-8")
    empty = reporter._load_year_data_cached([])
    assert empty["contribution"]["active_days"] == empty["wrapped"]["active_days"] == 0
    unchanged = deepcopy(data)
    unchanged["contribution"]["active_days"] = 0
    unchanged["contribution"]["first_active_date"] = None
    unchanged["wrapped"]["active_days"] = 0
    unchanged["contribution"]["current_streak"] = 0
    unchanged["contribution"]["longest_streak"] = 0
    unchanged["wrapped"]["longest_streak"] = 0
    for week in unchanged["contribution"]["weeks"]:
        for cell in week:
            cell["level"] = 0
    assert empty == unchanged
    assert reporter.YEAR_CACHE_PATH.read_bytes() == cached_bytes


def test_year_cache_hit_refreshes_activity_streaks_and_colors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json
    from copy import deepcopy

    from analyzer import claude_activity

    monkeypatch.setattr(
        reporter, "datetime", _fixed_datetime(datetime(2026, 5, 11, 12, tzinfo=UTC))
    )
    entries = [
        UsageEntry(
            timestamp=datetime(2026, 5, day, 12, tzinfo=UTC),
            session_id=str(day),
            message_id=str(day),
            request_id="",
            model="priced",
            project="proj",
            agent_id="codex",
            input_tokens=100,
            output_tokens=0,
            cache_creation_tokens=0,
            cache_read_tokens=0,
            cost_usd=0.0,
        )
        for day in [8, 10]
    ]
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_: entries)
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset())
    agents = [AgentInfo("codex", "Codex", "", True)]
    baseline = reporter._load_year_data_cached(agents)
    cache_bytes = reporter.YEAR_CACHE_PATH.read_bytes()
    monkeypatch.setattr(
        claude_activity, "activity_dates", lambda: frozenset({date(2026, 5, 9), date(2026, 5, 11)})
    )
    fresh = reporter.build_year_data(agents)
    monkeypatch.setattr(reporter, "_build_year_data", lambda _: pytest.fail("must use year cache"))
    cached = reporter._load_year_data_cached(agents)
    assert cached["contribution"]["current_streak"] == 4
    assert cached["contribution"]["longest_streak"] == cached["wrapped"]["longest_streak"] == 4
    assert cached == fresh
    assert reporter.YEAR_CACHE_PATH.read_bytes() == cache_bytes
    original = deepcopy(fresh)
    reporter._write_year_cache(fresh, agents)
    assert fresh == original
    assert json.loads(reporter.YEAR_CACHE_PATH.read_text())["data"] == baseline
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset())
    assert reporter._load_year_data_cached(agents) == baseline
    assert reporter._year_with_activity(fresh, frozenset()) == baseline
