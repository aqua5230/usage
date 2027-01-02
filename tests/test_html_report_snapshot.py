# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import base64
import csv
import io
import os
import re
import sys
import time
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any

import pytest

from analyzer.reporter import ContributionDay, DailyTrendPoint
from ui import html_report, report_year
from ui.report_charts import format_percent
from ui.report_filter import REPORT_FILTER_JS

SNAPSHOT_DIR = Path(__file__).resolve().parent / "fixtures" / "html_report_snapshots"


class _FixedLocalDateTime(datetime):
    # generate_html renders "now" as .astimezone().strftime("... %Z"), and the
    # local timezone varies by machine (CST locally, UTC on CI). Pinning it via
    # TZ + time.tzset() is not portable — Windows has no tzset — so pin the
    # astimezone() result itself to a fixed UTC instant.
    # The override intentionally collapses every zone to a fixed plain-datetime
    # instant, so it narrows typeshed's `-> Self`.
    def astimezone(self, tz: tzinfo | None = None) -> datetime:  # type: ignore[override]
        del tz
        return datetime(2026, 5, 24, 10, 30, 45, tzinfo=UTC)


class _FixedDateTime:
    @staticmethod
    def fromisoformat(value: str) -> datetime:
        return datetime.fromisoformat(value)

    @staticmethod
    def now(tz: tzinfo | None = None) -> datetime:
        fixed = datetime(2026, 5, 24, 10, 30, 45, tzinfo=UTC)
        if tz:
            return fixed.astimezone(tz)
        return _FixedLocalDateTime(2026, 5, 24, 10, 30, 45)


@pytest.fixture(autouse=True)
def _pin_nondeterministic_report_values(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[None]:
    original_tz = os.environ.get("TZ")
    monkeypatch.setenv("TZ", "UTC")
    if hasattr(time, "tzset"):
        time.tzset()
    monkeypatch.setattr(html_report, "datetime", _FixedDateTime)
    monkeypatch.setattr(html_report, "_version", lambda: "0.15.8")
    yield
    if hasattr(time, "tzset"):
        if original_tz is None:
            monkeypatch.delenv("TZ", raising=False)
        else:
            monkeypatch.setenv("TZ", original_tz)
        time.tzset()


def _full_report_data() -> dict[str, Any]:
    histogram = [0] * 24
    histogram[9] = 2
    histogram[14] = 7
    histogram[21] = 5
    contribution_weeks: list[list[ContributionDay]] = [
        [
            {"date": "2026-04-26", "tokens": 0, "level": 0},
            {"date": "2026-04-27", "tokens": 0, "level": 0},
            {"date": "2026-04-28", "tokens": 12000, "level": 1},
            {"date": "2026-04-29", "tokens": 0, "level": 0},
            {"date": "2026-04-30", "tokens": 25000, "level": 2},
            {"date": "2026-05-01", "tokens": 40000, "level": 2},
            {"date": "2026-05-02", "tokens": 0, "level": 0},
        ],
        [
            {"date": "2026-05-03", "tokens": 60000, "level": 3},
            {"date": "2026-05-04", "tokens": 120000, "level": 3},
            {"date": "2026-05-05", "tokens": 180000, "level": 3},
            {"date": "2026-05-06", "tokens": 0, "level": 0},
            {"date": "2026-05-07", "tokens": 90000, "level": 3},
            {"date": "2026-05-08", "tokens": 0, "level": 0},
            {"date": "2026-05-09", "tokens": 0, "level": 0},
        ],
        [
            {"date": "2026-05-10", "tokens": 70000, "level": 3},
            {"date": "2026-05-11", "tokens": 110000, "level": 3},
            {"date": "2026-05-12", "tokens": 260000, "level": 4},
            {"date": "2026-05-13", "tokens": 300000, "level": 4},
            {"date": "2026-05-14", "tokens": 150000, "level": 3},
            {"date": "2026-05-15", "tokens": 0, "level": 0},
            {"date": "2026-05-16", "tokens": 0, "level": 0},
        ],
        [
            {"date": "2026-05-17", "tokens": 50000, "level": 2},
            {"date": "2026-05-18", "tokens": 0, "level": 0},
            {"date": "2026-05-19", "tokens": 0, "level": 0},
            {"date": "2026-05-20", "tokens": 140000, "level": 3},
            {"date": "2026-05-21", "tokens": 80000, "level": 3},
            {"date": "2026-05-22", "tokens": 95000, "level": 3},
            {"date": "2026-05-23", "tokens": 100000, "level": 3},
        ],
    ]
    year_start = date.fromisoformat(contribution_weeks[0][0]["date"]) - timedelta(weeks=49)
    empty_weeks: list[list[ContributionDay]] = [
        [
            {
                "date": (year_start + timedelta(days=week * 7 + day)).isoformat(),
                "tokens": 0,
                "level": 0,
            }
            for day in range(7)
        ]
        for week in range(49)
    ]
    contribution_weeks = empty_weeks + contribution_weeks
    data = {
        "date_from": "2026-05-01",
        "date_to": "2026-05-24",
        "period_label": "2026-05-01 -> 2026-05-23",
        "summary": {
            "total_tokens": 2345678,
            "input_tokens": 250000,
            "output_tokens": 45678,
            "cache_creation_tokens": 50000,
            "cache_read_tokens": 2000000,
            "cost_usd": 45.6789,
            "sessions": 252,
            "messages": 314,
            "active_days": 18,
            "total_days": 23,
        },
        "by_agent": [
            {
                "id": "claude-code",
                "name": "Claude",
                "pct": 62.5,
                "tokens": 1466049,
                "cost": 28.55,
                "input_tokens": 150000,
                "output_tokens": 26049,
                "cache_creation_tokens": 40000,
                "cache_read_tokens": 1250000,
            },
            {
                "id": "codex",
                "name": "Codex",
                "pct": 37.5,
                "tokens": 879629,
                "cost": 17.13,
                "input_tokens": 100000,
                "output_tokens": 19629,
                "cache_creation_tokens": 10000,
                "cache_read_tokens": 750000,
            },
        ],
        "subscriptions": [
            {"agent": "Claude", "plan": "Max", "since": "2026-01-15"},
            {"agent": "Codex", "plan": "Plus", "since": "2026-03-02"},
            {"agent": "Gemini", "plan": "Pro", "since": "2026-04-10"},
        ],
        "by_project": [
            {"project": "usage", "pct": 70.2, "tokens": 1646859, "cost": 32.07},
            {"project": "client<portal>", "pct": 20.1, "tokens": 471482, "cost": 9.18},
            {"project": "unknown", "pct": 9.7, "tokens": 227337, "cost": 4.43},
        ],
        "by_model": [
            {"model": "claude-sonnet-4", "pct": 52.4, "tokens": 1229345, "cost": 23.91},
            {"model": "gpt-5-codex", "pct": 36.6, "tokens": 858918, "cost": 16.70},
            {"model": "unknown", "pct": 11.0, "tokens": 258415, "cost": 5.07},
        ],
        "by_agent_model": [
            {
                "agent_id": "claude-code",
                "name": "Claude Code",
                "pct": 52.4,
                "tokens": 1229345,
                "cost": 23.91,
                "cost_known": True,
                "models": [
                    {"model": "claude-sonnet-4", "pct": 52.4, "tokens": 1229345, "cost": 23.91},
                ],
            },
            {
                "agent_id": "codex",
                "name": "Codex",
                "pct": 36.6,
                "tokens": 858918,
                "cost": 16.70,
                "cost_known": True,
                "models": [
                    {"model": "gpt-5-codex", "pct": 36.6, "tokens": 858918, "cost": 16.70},
                ],
            },
            {
                "agent_id": "grok",
                "name": "Grok",
                "pct": 11.0,
                "tokens": 258415,
                "cost": 0.0,
                "cost_known": False,
                "models": [
                    {
                        "model": "unknown",
                        "pct": 11.0,
                        "tokens": 258415,
                        "cost": 0.0,
                        "cost_known": False,
                    },
                ],
            },
        ],
        "daily_trend": [
            {"date": "2026-05-04", "tokens": 120000, "cost": 2.34},
            {"date": "2026-05-05", "tokens": 180000, "cost": 3.45},
            {"date": "2026-05-12", "tokens": 260000, "cost": 5.12},
            {"date": "2026-05-13", "tokens": 300000, "cost": 6.01},
            {"date": "2026-05-20", "tokens": 140000, "cost": 2.87},
        ],
        "comparison": {
            "period": "month",
            "has_prev": True,
            "prev_tokens": 1500000,
            "prev_cost": 30.0,
        },
        "persona": {
            "hour_histogram": histogram,
            "recent_titles": ["Ship HTML report", "Ignore in current renderer"],
        },
        "top_sessions": [
            {
                "start_time": "2026-05-20 09:15",
                "project": "usage",
                "model": "claude-sonnet-4",
                "duration_min": 125.5,
                "tokens": 98765,
                "cost": 8.91,
            },
            {
                "start_time": "2026-05-21 21:05",
                "project": "client<portal>",
                "model": "gpt-5-codex",
                "duration_min": 35.0,
                "tokens": 45678,
                "cost": 4.56,
            },
        ],
        "ai_updates": [
            {
                "id": "claude_code",
                "name": "Claude Code",
                "versions": [
                    {
                        "version": "2.1.183",
                        "period": "2026-06-17 ~ 2026-06-19",
                        "items": [
                            {
                                "title": {
                                    "zh-TW": "改設定不再怕手滑",
                                    "en": "Settings are easier to keep",
                                },
                                "body": {
                                    "zh-TW": "Esc 會存檔後關閉。",
                                    "en": "Esc now saves and closes.",
                                },
                                "original": "Changed /config toggle behavior.",
                            },
                            {
                                "title": {
                                    "zh-TW": "更安全：自動執行時攔下危險指令",
                                    "en": "Safer auto mode: blocks destructive commands",
                                },
                                "body": {
                                    "zh-TW": "自動模式會先擋掉危險指令。",
                                    "en": "Auto mode now blocks destructive commands first.",
                                },
                                "original": "Improved auto mode safety.",
                            },
                        ],
                    },
                    {
                        "version": "2.1.182",
                        "period": "2026-06-10 ~ 2026-06-16",
                        "items": [
                            {
                                "title": {
                                    "zh-TW": "舊版設定面板更穩",
                                    "en": "The older settings panel is steadier",
                                },
                                "body": {
                                    "zh-TW": "切換主題時不再跳動。",
                                    "en": "Theme switching no longer flickers.",
                                },
                                "original": "Stabilized the settings panel.",
                            }
                        ],
                    },
                ],
            },
            {
                "id": "codex",
                "name": "Codex",
                "versions": [
                    {
                        "version": "0.141.0",
                        "period": "2026-06-18",
                        "items": [
                            {
                                "title": {"en": "Remote work keeps the remote machine's shell."},
                                "body": {"en": "Native directories and shells are preserved."},
                                "original": (
                                    "Cross-platform remote execution now preserves "
                                    "executor-native working directories and shells, "
                                    "including filesystem permission paths across "
                                    "app-server and exec-server boundaries."
                                ),
                            }
                        ],
                    },
                    {
                        "version": "0.140.9",
                        "period": "2026-06-12",
                        "items": [
                            {
                                "title": {"en": "Remote sessions reconnect more reliably."},
                                "body": {"en": "Recovery is smoother after transient disconnects."},
                                "original": "Improved reconnect handling.",
                            }
                        ],
                    },
                ],
            },
            {
                "id": "agy",
                "name": "Antigravity",
                "versions": [
                    {
                        "version": "1.0.10",
                        "period": "2026-06-13 ~ 2026-06-19",
                        "items": [
                            {
                                "title": {"en": "Built-in guides are one ask away."},
                                "body": {
                                    "en": "The antigravity_guide skill opens docs in context."
                                },
                                "original": (
                                    "Added antigravity_guide builtin skill to provide "
                                    "instant, in-context reference guides for the "
                                    "Antigravity 2.0, CLI, IDE, and SDK."
                                ),
                            }
                        ],
                    },
                    {
                        "version": "1.0.9",
                        "period": "2026-06-06 ~ 2026-06-12",
                        "items": [
                            {
                                "title": {"en": "Task drawer opens faster."},
                                "body": {"en": "Background task details render with less lag."},
                                "original": "Optimized task drawer rendering.",
                            }
                        ],
                    },
                ],
            },
        ],
        "contribution": {
            "weeks": contribution_weeks,
            "first_active_date": "2026-04-28",
            "start": year_start.isoformat(),
            "end": "2026-05-23",
            "max_tokens": 300000,
            "total_tokens": 1842000,
            "active_days": 15,
            "current_streak": 4,
            "longest_streak": 5,
            "busiest_day": {"date": "2026-05-13", "tokens": 300000},
        },
        "wrapped": {
            "year_label": "2026",
            "total_tokens": 2345678,
            "agent_tokens": {"claude-code": 1466049, "codex": 879629},
            "total_cost": 45.6789,
            "cost_recorded_from": "2026-05-20",
            "top_projects": [{"name": "usage", "pct": 27}, {"name": "docs", "pct": 16}],
            "top_models": [{"name": "claude-sonnet-4", "pct": 29}, {"name": "gpt-5", "pct": 11}],
            "unknown_project_pct": 18,
            "unknown_model_pct": 14,
            "active_days": 118,
            "total_sessions": 252,
            "top_model": "claude-sonnet-4",
            "top_project": "usage",
            "busiest_day": {"date": "2026-05-13", "tokens": 300000},
            "longest_streak": 11,
            "claude_tokens": 1466049,
            "codex_tokens": 879629,
            "beast": "phoenix",
        },
    }
    data["cube"] = {
        "dates": ["2026-05-04", "2026-05-05", "2026-05-12", "2026-05-13", "2026-05-20"],
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "codex", "name": "Codex"},
            {"id": "grok", "name": "Grok"},
        ],
        "models": [
            {"name": "claude-sonnet-4", "cost_known": True},
            {"name": "gpt-5-codex", "cost_known": True},
            {"name": "unknown", "cost_known": False},
        ],
        "projects": ["usage"],
        "rows": [
            [0, 0, 0, 0, 60000, 10000, 10000, 20000, 2.34, 1],
            [0, 1, 1, 0, 10000, 20000, 0, 0, 0.0, 1],
            [1, 0, 0, 0, 80000, 20000, 10000, 30000, 3.45, 1],
            [1, 1, 1, 0, 20000, 20000, 0, 0, 0.0, 1],
            [2, 1, 1, 0, 120000, 30000, 10000, 40000, 5.12, 1],
            [2, 2, 2, 0, 10000, 10000, 0, 10000, 0.0, 1],
            [3, 0, 0, 0, 140000, 40000, 20000, 50000, 6.01, 1],
            [3, 2, 2, 0, 20000, 10000, 0, 20000, 0.0, 1],
            [4, 1, 1, 0, 60000, 30000, 10000, 40000, 2.87, 1],
        ],
    }
    return data


def _empty_report_data() -> dict[str, Any]:
    return {
        "date_from": "2026-05-18",
        "date_to": "2026-05-24",
        "period_label": "empty-window",
        "summary": {
            "total_tokens": 0,
            "cost_usd": 0.0,
            "sessions": 0,
            "messages": 0,
            "active_days": 0,
            "total_days": 7,
        },
        "by_agent": [],
        "subscriptions": [],
        "by_project": [],
        "by_model": [],
        "daily_trend": [],
        "comparison": {"period": "week", "has_prev": False},
        "persona": {"hour_histogram": []},
        "top_sessions": [],
        "contribution": {
            "weeks": [],
            "start": "2026-05-18",
            "end": "2026-05-24",
            "max_tokens": 0,
            "total_tokens": 0,
            "active_days": 0,
            "current_streak": 0,
            "longest_streak": 0,
            "busiest_day": None,
        },
        "wrapped": {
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


@pytest.mark.parametrize(
    ("name", "data", "language"),
    [
        ("full_zh_tw", _full_report_data(), "zh-TW"),
        ("full_en", _full_report_data(), "en"),
        ("empty_zh_tw", _empty_report_data(), "zh-TW"),
    ],
)
def test_generate_html_matches_golden_snapshot(
    name: str,
    data: dict[str, Any],
    language: str,
) -> None:
    expected = (SNAPSHOT_DIR / f"{name}.html").read_text(encoding="utf-8")

    result = html_report.generate_html(data, language=language)
    assert 'data-picture-uri="' not in result
    assert 'name="share-picture"' not in result
    assert 'data-share-file="png"' in result
    assert result == expected


def test_generate_html_omits_unpriced_cost_note_when_all_models_are_priced() -> None:
    data = _full_report_data()
    for model in data["by_model"]:
        model["cost_known"] = True
    for model in data["cube"]["models"]:
        model["cost_known"] = True

    html = html_report.generate_html(data, language="zh-TW")

    assert "全部用量都有公開價格。" in html
    assert '<div class="pricing-bar"' not in html


def test_generate_html_shows_formatted_unpriced_cost_note() -> None:
    data = _full_report_data()
    # Without a cube the card falls back to by_model; the cube path is in the snapshots.
    data.pop("cube", None)
    data["by_model"].append(
        {
            "model": "grok-4",
            "pct": 0.0,
            "tokens": 1234567,
            "cost": 0.0,
            "cost_known": False,
        }
    )

    html = html_report.generate_html(data, language="zh-TW")

    share = format_percent(1234567 / data["summary"]["total_tokens"] * 100, 0)
    assert f"{share} 的用量查不到價格" in html
    assert "另有 1234567 tokens 無公開價格" not in html


def test_generate_html_contains_snake_easter_egg() -> None:
    html = html_report.generate_html(_empty_report_data(), language="en")

    assert "snake-head" in html
    assert "snake-body" in html
    assert "querySelector('.year-activity-title')" in html
    assert "snakeClickTimes" in html


def test_masked_html_export_removes_unmasked_csv_data() -> None:
    data = _full_report_data()
    html = html_report.generate_html(data, language="en")
    unmasked_node = html.split('<script type="application/json" id="usage-csv-data">', 1)[1]
    unmasked_data, remainder = unmasked_node.split("</script>", 1)
    masked_data = remainder.split('<script type="application/json" id="usage-masked-csv-data">', 1)[
        1
    ].split("</script>", 1)[0]

    assert "project,usage" in unmasked_data
    assert "project,usage" not in masked_data
    assert (
        "const csvData = csvDataNode ? JSON.parse(csvDataNode.textContent) : maskedCsvData;" in html
    )
    assert "dataNode.remove();" in html


def test_generate_html_embeds_compact_cube_and_session_json() -> None:
    data = _empty_report_data()
    data["cube"] = {
        "dates": ["2026-05-21"],
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt-test", "cost_known": False}],
        "projects": ["client</script>portal"],
        "rows": [[0, 0, 0, 0, 10, 2, 0, 0, 0.25, 1]],
    }
    data["sessions"] = [
        {
            "date_idx": 0,
            "project_idx": 0,
            "model_idx": 0,
            "start_time": "2026-05-21 10:00",
            "duration_min": 2.0,
            "tokens": 12,
            "cost": 0.25,
        }
    ]

    html = html_report.generate_html(data, language="en")

    assert '<script type="application/json" id="usage-cube-data">' in html
    assert '<script type="application/json" id="usage-session-data">' in html
    assert "client\\u003c/script>portal" in html
    assert '"dates":["2026-05-21"],"agents"' in html


def test_generate_html_omits_optional_cube_and_session_nodes() -> None:
    html = html_report.generate_html(_empty_report_data(), language="en")

    assert 'id="usage-cube-data"' not in html
    assert 'id="usage-session-data"' not in html
    assert 'data-agent-id="' not in html
    assert 'data-project-index="' not in html
    assert '<div class="date-filter" data-date-filter>' not in html
    assert '<div class="card" data-card="' not in html
    assert '<div class="chapter">' not in html


def test_generate_html_wires_cube_rows_to_report_filter_script() -> None:
    data = _full_report_data()
    data["cube"] = {
        "dates": ["2026-05-21"],
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "codex", "name": "Codex"},
            {"id": "grok", "name": "Grok"},
        ],
        "models": [
            {"name": "claude-sonnet-4", "cost_known": True},
            {"name": "gpt-5-codex", "cost_known": True},
            {"name": "unknown", "cost_known": False},
        ],
        "projects": ["client<portal>", "usage"],
        "rows": [
            [0, 0, 0, 1, 10, 20, 30, 40, 1.25, 1],
            [0, 1, 1, 1, 20, 30, 40, 50, 2.5, 1],
            [0, 2, 2, 0, 1, 2, 3, 4, 0.0, 1],
        ],
    }

    html = html_report.generate_html(data, language="en")

    assert html.count('class="tool-row model-group"') == 2
    assert html.count('class="rank-line model-child"') == 2
    assert 'class="section model-section"' not in html
    assert "donut-wrap" not in html
    assert 'data-agent-id="claude-code"' in html
    assert 'data-project-index="1"' in html
    assert 'data-project-index="0"' in html
    assert (
        '<div class="rank-line"><div class="hlabel"><span class="arrow">→</span>'
        '<span class="name">No project recorded</span>'
        '</div><div class="hlane"'
    ) in html
    assert "window.usageReportFilter = {cube, aggregateRows, displayName, normalizeBounds" in html
    assert REPORT_FILTER_JS in html


def test_generate_html_restructures_report_into_tools_and_collapsed_appendix() -> None:
    html = html_report.generate_html(_full_report_data(), language="zh-TW")
    ordered = (
        "trend-section",
        "tools-section",
        "project-section",
        "session-section",
        "report-appendix",
        "composition-section",
        "pricing-section",
        "year-heatmap",
        "year-hero",
        "year-hours",
        "year-rankings",
        "year-banner",
        "report-footer",
    )

    positions = [
        html.index(f'class="section {name}"')
        if name.endswith("section")
        else html.index(f'class="{name}"')
        for name in ordered
    ]
    assert positions == sorted(positions)
    assert '<details class="report-appendix">' in html
    assert '<details class="report-appendix" open>' not in html
    assert "recent-titles-section" not in html
    assert "report_model_section" not in html
    assert "model-section" not in html
    assert "donut-wrap" not in html


def test_generate_html_adds_date_filter_cards_and_year_chapter_note_for_cube() -> None:
    data = _full_report_data()
    data["cube"] = {
        "dates": ["2026-05-01", "2026-05-24"],
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt-test", "cost_known": True}],
        "projects": ["usage"],
        "rows": [[1, 0, 0, 0, 10, 20, 30, 40, 1.25, 2]],
    }

    html = html_report.generate_html(data, language="en", default_range="last7")

    assert '<body data-default-range="last7">' in html
    assert "data-date-filter" in html
    assert 'min="2026-05-01" max="2026-05-24"' in html
    assert re.findall(r'data-range="(\w+)"', html) == ["today", "last7", "last30", "all"]
    assert [
        match.group(1) for match in re.finditer(r'<div class="card" data-card="([^"]+)"', html)
    ] == ["tokens", "cost", "active"]
    assert (
        '<h2 id="report-year-title">Your year</h2>'
        '<p class="year-note">Always shows the past year, regardless of the date filter above.'
    ) in html
    assert (
        '<div class="chapter"><h2>Usage details</h2>'
        "<p>Measured in tokens, so these shares differ from the quotas above</p></div>"
    ) in html
    del data["cube"]
    html = html_report.generate_html(data, language="en")
    assert '<h2 id="report-year-title">Your year</h2>' in html
    assert "Token counts include repeated cache reads" in html
    assert (
        "<summary><span>[usage]&gt;</span> How the numbers are calculated"
        '<span class="appendix-desc">Token composition · '
        "API price conversion</span>" in html
    )


def test_generate_html_without_cube_keeps_python_rendered_filter_sections() -> None:
    data = _full_report_data()
    data.pop("cube")
    html = html_report.generate_html(data, language="en")

    assert '<div class="date-filter" data-date-filter>' not in html
    assert 'id="usage-cube-data"' not in html
    assert 'id="usage-session-data"' not in html
    assert '<span class="week">05/04–05/10</span>' in html
    assert "Cache read" in html
    assert "2026-05-20 09:15" in html
    assert 'class="section trend-section"' in html
    assert 'class="section composition-section"' in html
    assert 'class="section session-section"' in html
    assert '"trendCompareFirst"' not in html


def test_report_filter_script_uses_safe_dom_construction_and_separate_model_name() -> None:
    assert "innerHTML" not in REPORT_FILTER_JS
    assert "document.createElement" in REPORT_FILTER_JS
    assert "nameClass: 'model-name'" in REPORT_FILTER_JS
    assert (
        "row.querySelector('.model-name').className = 'model-name child-model-name'"
        in REPORT_FILTER_JS
    )
    assert "appendTextSpan(row, 'name model-name', modelName)" not in REPORT_FILTER_JS


def test_masked_share_covers_both_project_lists_and_private_data_nodes() -> None:
    html = html_report.generate_html(_full_report_data(), language="en")

    assert ".project-section .rank-line .name" in html
    assert ".project-section .lg-name" in html
    assert (
        "['#usage-csv-data', '#usage-cube-data', '#usage-session-data', '#usage-quota-data']"
        in html
    )
    assert "detached.slice().reverse().forEach" in html


def test_save_and_open_sets_private_permissions_for_custom_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    path = tmp_path / "reports" / "report.html"

    assert html_report.save_and_open(_empty_report_data(), out_path=str(path), panel="felt") == str(
        path
    )
    rendered = path.read_text(encoding="utf-8")
    assert (tmp_path / ".usage-reports" / "share-pictures").resolve().as_uri() in rendered
    assert 'value="felt_quilt"' in rendered
    if sys.platform != "win32":  # POSIX file modes; Windows chmod only flips read-only
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize(
    ("filename", "mime"),
    [("critters/phoenix/wrapped.png", "png"), ("report-art/cup.webp", "webp")],
)
def test_year_asset_reads_py2app_resourcepath_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    filename: str,
    mime: str,
) -> None:
    path = tmp_path / filename
    path.parent.mkdir(parents=True)
    path.write_bytes(b"bundle asset")
    monkeypatch.setenv("RESOURCEPATH", str(tmp_path))
    report_year._asset_uri.cache_clear()
    try:
        data_uri = report_year._asset_uri(filename, mime)
    finally:
        report_year._asset_uri.cache_clear()
    prefix = f"data:image/{mime};base64,"
    assert data_uri.startswith(prefix)
    assert base64.b64decode(data_uri.removeprefix(prefix)) == b"bundle asset"


def test_footer_uses_embedded_art_and_localized_dev_version() -> None:
    footer = report_year.render_report_footer("zh-TW", "dev")
    assert "usage 開發版" in footer
    assert footer.count('src="data:image/webp;base64,') == 2
    assert 'href="https://ko-fi.com/lollapalooza"' in footer
    assert 'href="https://github.com/aqua5230/usage"' in footer


def test_build_csv_data_contains_projects_and_models() -> None:
    csv_text = html_report._build_csv_data(_full_report_data(), "en")

    assert "type,name,share_pct,tokens,cost_usd\r\n" in csv_text
    assert "project,usage,70.2,1646859,32.07\r\n" in csv_text
    assert "project,client<portal>,20.1,471482,9.18\r\n" in csv_text
    assert "model,claude-sonnet-4,52.4,1229345,23.91\r\n" in csv_text


@pytest.mark.parametrize("name", ["=1+1", "-cmd", "+cmd", "@cmd", "\tcmd", "\rcmd", '=1,"x"'])
def test_build_csv_data_escapes_formula_names_only(name: str) -> None:
    data = {
        "by_project": [{"project": name, "pct": -1.5, "tokens": -2, "cost": -3.0}],
        "by_model": [{"model": name, "pct": -1.5, "tokens": -2, "cost": -3.0}],
    }

    rows = list(csv.reader(io.StringIO(html_report._build_csv_data(data, "en"))))

    assert rows[1] == ["project", "'" + name, "-1.5", "-2", "-3.00"]
    assert rows[2] == ["model", "'" + name, "-1.5", "-2", "-3.00"]


def test_build_csv_data_masks_project_names() -> None:
    csv_text = html_report._build_csv_data(_full_report_data(), "en", mask_projects=True)

    assert "project,Project 1,70.2,1646859,32.07\r\n" in csv_text
    assert "project,Project 2,20.1,471482,9.18\r\n" in csv_text
    assert "model,claude-sonnet-4,52.4,1229345,23.91\r\n" in csv_text
    assert "project,usage,70.2,1646859,32.07\r\n" not in csv_text


def test_fmt_cost_returns_dash_for_none() -> None:
    """_fmt_cost returns '—' for None (unpriced models)."""
    assert html_report._fmt_cost(None) == "—"
    assert html_report._fmt_cost(0.0) == "$0.00"
    assert html_report._fmt_cost(0.001) == "$0.0010"
    assert html_report._fmt_cost(1.5) == "$1.50"


def test_csv_cost_returns_dash_for_none() -> None:
    """_csv_cost returns '—' for None (unpriced models in CSV)."""
    assert html_report._csv_cost(None) == "—"
    assert html_report._csv_cost(0.0) == "0.00"
    assert html_report._csv_cost(0.001) == "0.0010"
    assert html_report._csv_cost(1.5) == "1.50"


def test_build_csv_data_shows_dash_for_unpriced_models() -> None:
    """_build_csv_data shows '—' for models with cost_known=False."""
    data = {
        "by_model": [
            {
                "model": "claude-opus-4-8",
                "tokens": 100000,
                "cost": 1.5,
                "cost_known": True,
                "pct": 60.0,
            },
            {
                "model": "glm-5.2",
                "tokens": 50000,
                "cost": 0.0,
                "cost_known": False,
                "pct": 40.0,
            },
        ]
    }
    csv_text = html_report._build_csv_data(data, "en")

    assert "model,claude-opus-4-8,60.0,100000,1.50\r\n" in csv_text
    assert "model,glm-5.2,40.0,50000,—\r\n" in csv_text


@pytest.mark.parametrize("mask_projects", [False, True])
def test_build_csv_data_distinguishes_unpriced_projects_from_zero_cost(
    mask_projects: bool,
) -> None:
    data = {
        "summary": {"total_tokens": 200},
        "by_project": [
            {"project": "unpriced", "tokens": 100, "cost": 0.0, "cost_known": False},
            {"project": "free", "tokens": 100, "cost": 0.0, "cost_known": True},
        ],
    }

    raw = html_report._build_csv_data(data, "en", mask_projects=mask_projects)

    rows = list(csv.DictReader(io.StringIO(raw)))
    assert [(row["name"], row["cost_usd"]) for row in rows] == [
        ("Project 1" if mask_projects else "unpriced", "—"),
        ("Project 2" if mask_projects else "free", "0.00"),
    ]


def test_trend_ascii_marks_an_unfinished_final_week_without_a_delta() -> None:
    daily: list[DailyTrendPoint] = [
        {"date": "2026-08-17", "tokens": 100, "cost": 0.0},
        {"date": "2026-08-24", "tokens": 200, "cost": 0.0},
        {"date": "2026-08-31", "tokens": 3, "cost": 0.0},
    ]

    html = html_report._trend_ascii(daily, "en", date(2026, 8, 31))

    last_row = html.split('<span class="week">08/31–08/31</span>', 1)[1].split(
        '</div><div class="trend-summary">', 1
    )[0]
    assert "in progress" in last_row
    assert "↘" not in last_row
    assert '<span class="delta flat">in progress</span>' in last_row


def test_trend_ascii_adds_week_range_tokens_and_cost_tooltip() -> None:
    daily: list[DailyTrendPoint] = [
        {"date": "2026-09-01", "tokens": 1_200_000, "cost": 3.45},
        {"date": "2026-09-07", "tokens": 100_000, "cost": 1.0},
        {"date": "2026-09-14", "tokens": 200_000, "cost": 2.0},
    ]

    html = html_report._trend_ascii(daily, "en", date(2026, 9, 20))

    assert (
        'class="trend-row weekly-column partial" '
        'title="2026-09-01 – 2026-09-06 · only 6 days · 1.2M · $3.45"'
    ) in html


def test_trend_ascii_tooltip_clamps_an_unfinished_final_week_to_the_report_range() -> None:
    daily: list[DailyTrendPoint] = [
        {"date": "2026-08-24", "tokens": 100_000, "cost": 1.0},
        {"date": "2026-08-31", "tokens": 200_000, "cost": 2.0},
        {"date": "2026-09-07", "tokens": 100_000, "cost": 1.0},
        {"date": "2026-09-09", "tokens": 200_000, "cost": 2.0},
    ]

    html = html_report._trend_ascii(daily, "en", date(2026, 9, 9))

    assert 'title="2026-09-07 – 2026-09-09 · 300.0K · $3.00 · in progress"' in html


def test_trend_ascii_shows_delta_when_final_week_ends_on_sunday() -> None:
    daily: list[DailyTrendPoint] = [
        {"date": "2026-08-17", "tokens": 100, "cost": 0.0},
        {"date": "2026-08-24", "tokens": 200, "cost": 0.0},
        {"date": "2026-08-31", "tokens": 3, "cost": 0.0},
    ]

    html = html_report._trend_ascii(daily, "en", date(2026, 9, 6))

    assert '<span class="delta down">↘ -99%</span>' in html


def test_trend_summary_excludes_an_unfinished_final_week() -> None:
    weekly = [
        {"year": 2026, "week": 34, "tokens": 100, "cost": 0.0},
        {"year": 2026, "week": 35, "tokens": 200, "cost": 0.0},
        {"year": 2026, "week": 36, "tokens": 3, "cost": 0.0},
    ]

    assert html_report._trend_summary(weekly, "en", date(2026, 8, 31)) == (
        "→ Usage in the week of 08/24 was 2.0 times the previous week's."
    )


def test_trend_summary_returns_first_week_copy_without_two_completed_weeks() -> None:
    weekly = [
        {"year": 2026, "week": 35, "tokens": 200, "cost": 0.0},
        {"year": 2026, "week": 36, "tokens": 3, "cost": 0.0},
    ]

    assert html_report._trend_summary(weekly, "en", date(2026, 8, 31)) == (
        "→ Fewer than two complete weeks to compare."
    )


def test_project_share_bars_use_one_color_per_project() -> None:
    data = {
        "summary": {"total_tokens": 300},
        "by_project": [
            {"project": "alpha", "pct": 66.7, "tokens": 200, "cost": 1.0},
            {"project": "beta", "pct": 33.3, "tokens": 100, "cost": 0.5},
        ],
    }

    html = html_report._render_project_section(data, "en")

    for name, pct, color in (
        ("alpha", "66.7", ";background:var(--project-1)"),
        ("beta", "33.3", ";background:var(--project-2)"),
    ):
        assert f'<span class="name">{name}</span></div><div class="hlane"' in html
        assert f'<div class="hbar" aria-hidden="true" style="width:{pct}%{color}"></div>' in html
    assert 'class="rank-head"' not in html
    assert html.count('class="haxis"') == 1
    assert "share-bar" not in html
    assert 'class="pct"' in html
    assert "Other projects" not in html


def test_rank_line_gauge_boundaries() -> None:
    zero = html_report._rank_line("empty", 0.0, 0, None, "en", "#5abfa0")
    full = html_report._rank_line("full", 100.0, 1_000, 1.0, "en", "#e0885a")
    over = html_report._rank_line("over", 150.0, 1, None, "en")
    negative = html_report._rank_line("under", -5.0, 1, 0.0, "en", "#8f86c9")

    assert 'style="width:0.0%;background:#5abfa0"' in zero
    assert ">—" in zero
    assert 'class="pct">0.0%</span>' in zero
    assert "share-bar" not in zero
    assert 'style="width:100.0%;background:#e0885a"' in full
    assert ">$1.00<" in full
    assert 'style="width:100.0%"' in over
    assert ">—" in over
    assert 'style="width:0.0%;background:#8f86c9"' in negative
    assert ">$0.00<" in negative


def test_projects_include_remainder_share_and_cost_without_mutating_input() -> None:
    data: dict[str, Any] = {
        "summary": {"total_tokens": 100, "cost_usd": 4.0},
        "by_project": [{"project": "alpha", "tokens": 75, "cost": 3.0, "pct": 75}],
    }
    rendered = html_report._render_project_section(data, "en")
    assert 'data-project-other="true"' in rendered
    assert '<span class="name">Other projects</span>' in rendered
    assert 'class="pct">25.0%</span>' in rendered
    assert "width:25.0%;background:var(--color-rest)" in rendered
    assert 'data-label="Tokens">25</span>' in rendered
    assert 'data-label="API equivalent">$1.00</span>' in rendered
    assert len(data["by_project"]) == 1
    data["summary"]["total_tokens"] = 75
    assert "Other projects" not in html_report._render_project_section(data, "en")
    data["summary"]["total_tokens"] = 0
    assert "Other projects" not in html_report._render_project_section(data, "en")


def test_week_delta_warns_only_at_actual_doubling() -> None:
    assert html_report._trend_delta(1999, 1000, "en") == ("up", "↗ +100%")
    assert html_report._trend_delta(2000, 1000, "en") == ("surge", "↗ +100%")
    assert html_report._trend_delta(50, 100, "en") == ("down", "↘ -50%")
    assert html_report._trend_delta(100, 0, "en") == ("up", "↗ new")


def test_date_inputs_allow_generation_date_after_last_usage() -> None:
    html = html_report._date_filter(
        {"cube": {"dates": ["2026-10-01", "2026-10-30"], "today": "2026-11-04"}},
        "en",
    )
    assert html.count('max="2026-11-04"') == 2


@pytest.mark.parametrize("lang", ["zh-TW", "zh-CN", "en", "ja", "ko"])
@pytest.mark.parametrize("has_missing", [False, True])
def test_missing_usage_moves_from_token_card_to_appendix(lang: str, has_missing: bool) -> None:
    import html as html_module
    import json

    dates = (
        [
            "2026-04-21",
            "2026-04-22",
            "2026-04-23",
            "2026-04-24",
            "2026-05-05",
            "2026-08-01",
            "2026-08-02",
            "2026-08-03",
            "2026-08-04",
            "2026-08-05",
        ]
        if has_missing
        else []
    )
    data = _full_report_data()
    data["claude_missing_dates"] = list(reversed(dates))
    data["claude_missing_days"] = len(dates)
    rendered = html_report.generate_html(data, language=lang)
    cards = re.search(r'<section class="cards">(.*?)</section>', rendered, re.S)
    assert cards
    token_card = cards.group(1).split("</div>", 1)[0]
    assert "2,345,678" in token_card
    assert "Claude Code" not in token_card
    titles = {
        "zh-TW": "數字怎麼算的",
        "zh-CN": "数字怎么算的",
        "en": "How the numbers are calculated",
        "ja": "数字の計算方法",
        "ko": "숫자가 계산되는 방식",
    }
    assert titles[lang] in rendered
    config = json.loads(html_report._share_config_json(lang, interactive=True))
    assert "claudeMissing" not in config
    assert config["missingUsageTitle"] == html_report._t(lang, "missing_usage_title")
    separator = "、" if lang in {"zh-TW", "zh-CN", "ja"} else ", "
    ranges = separator.join(["2026-04-21–2026-04-24", "2026-05-05", "2026-08-01–2026-08-05"])
    body = html_report._t(lang, "missing_usage_body", days=len(dates), ranges=ranges)
    assert (
        config["missingUsageBody"].replace("{days}", str(len(dates))).replace("{ranges}", ranges)
        == body
    )
    assert "30" in body
    appendix = re.search(r'<details class="report-appendix">(.*?)</details>', rendered, re.S)
    assert appendix
    assert ('class="section missing-usage-section"' in appendix.group(1)) is has_missing
    if has_missing:
        assert html_module.escape(body) in appendix.group(1)
        assert appendix.group(1).index('class="section pricing-section"') < appendix.group(1).index(
            'class="section missing-usage-section"'
        )
    else:
        assert 'class="section missing-usage-section"' not in rendered


@pytest.mark.parametrize("lang", ["zh-TW", "zh-CN", "en", "ja", "ko"])
def test_activity_only_report_still_shows_missing_usage_appendix(lang: str) -> None:
    import html

    data = _empty_report_data()
    data["claude_missing_dates"] = ["2026-05-20"]
    data["claude_missing_days"] = 1
    rendered = html_report.generate_html(data, language=lang)
    assert '<details class="report-appendix">' in rendered
    assert 'class="section missing-usage-section"' in rendered
    assert (
        html.escape(html_report._t(lang, "missing_usage_body", days=1, ranges="2026-05-20"))
        in rendered
    )
    assert 'class="section trend-section"' not in rendered


def test_build_csv_data_recovers_tenth_project_and_appends_unattributed() -> None:
    data: dict[str, Any] = {
        "date_from": "2026-08-01",
        "date_to": "2026-08-02",
        "summary": {"total_tokens": 1750, "cost_usd": 10.0},
        "by_project": [
            {
                "project": "unknown",
                "tokens": 500,
                "cost": 0.0,
                "cost_known": False,
                "is_unattributed": True,
            },
            *[
                {
                    "project": f"project-{i:02d}",
                    "tokens": 200 - i * 10,
                    "cost": 1.0,
                    "cost_known": True,
                }
                for i in range(1, 10)
            ],
        ],
        "by_model": [],
        "cube": {
            "dates": ["2026-08-01", "2026-08-02"],
            "agents": [{"id": "unknown", "name": "unknown"}, {"id": "codex", "name": "Codex"}],
            "models": [
                {"name": "unknown", "cost_known": False},
                {"name": "gpt-6-sol", "cost_known": True},
            ],
            "projects": ["unknown", *[f"project-{i:02d}" for i in range(1, 11)]],
            "rows": [
                [0, 0, 0, 0, 500, 0, 0, 0, 0.0, 0, 1],
                *[[1, 1, 1, i, 200 - i * 10, 0, 0, 0, 1.0, 1] for i in range(1, 11)],
            ],
        },
    }
    rows = list(csv.DictReader(io.StringIO(html_report._build_csv_data(data, "en"))))
    project_rows = [row for row in rows if row["type"] == "project"]
    assert [row["name"] for row in project_rows] == [
        *[f"project-{i:02d}" for i in range(1, 11)],
        "No project recorded",
    ]
    assert project_rows[-1]["cost_usd"] == "—"


def test_appendix_renders_when_only_composition_exists() -> None:
    data = _empty_report_data()
    data["summary"] = {
        "total_tokens": 100,
        "input_tokens": 80,
        "output_tokens": 20,
        "cache_creation_tokens": 0,
        "cache_read_tokens": 0,
        "cost_usd": 0.0,
        "sessions": 1,
        "messages": 1,
        "active_days": 1,
        "total_days": 7,
    }
    html = html_report.generate_html(data, language="en")

    assert '<details class="report-appendix">' in html
    assert 'class="section composition-section"' in html
    assert 'class="section pricing-section"' not in html
    assert 'class="section missing-usage-section"' not in html


def test_session_title_escapes_html_special_characters() -> None:
    rendered = html_report._render_session_section(
        {
            "top_sessions": [
                {
                    "start_time": "2026-12-22 10:00",
                    "project": "a<b&c>",
                    "model": "claude-sonnet-4",
                    "duration_min": 5.0,
                    "tokens": 100,
                    "cost": 0.1,
                    "title": 'Fix <script> & "quote"',
                }
            ]
        },
        "en",
    )
    assert "<script>" not in rendered
    assert 'title="Fix &lt;script&gt; &amp; &quot;quote&quot;"' in rendered
    assert ">Fix &lt;script&gt; &amp; &quot;quote&quot;</strong>" in rendered
    assert '<span class="name">a&lt;b&amp;c&gt;</span>' in rendered


def test_python_single_day_narrative_and_cards_match_usual_day_rules() -> None:
    from datetime import timedelta

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(16)]
    base_rows = [
        [1, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
        [5, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
        [10, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
    ]

    def make_data(today_tokens: int, *, is_today: bool = True, cache_read: int = 0) -> Any:
        rows = [*base_rows]
        if today_tokens > 0:
            rows.append([15, 0, 0, 0, today_tokens - cache_read, 0, 0, cache_read, 2.0, 1])
        return {
            "date_from": "2026-05-16",
            "date_to": "2026-05-16",
            "summary": {
                "total_tokens": today_tokens,
                "input_tokens": max(0, today_tokens - cache_read),
                "output_tokens": 0,
                "cache_creation_tokens": 0,
                "cache_read_tokens": cache_read,
                "cost_usd": 2.0 if today_tokens else 0.0,
                "total_days": 1,
                "active_days": 1 if today_tokens else 0,
            },
            "by_model": [{"model": "claude-sonnet", "tokens": today_tokens, "cost_known": True}],
            "by_project": [
                {"project": "unknown", "tokens": today_tokens},
                {"project": "demo", "tokens": today_tokens},
            ],
            "comparison": {
                "period": "today",
                "has_prev": True,
                "prev_tokens": 50,
                "prev_cost": 0.5,
            },
            "cube": {
                "today": "2026-05-16" if is_today else "2026-05-20",
                "dates": dates,
                "agents": [{"id": "claude-code", "name": "Claude Code"}],
                "models": [{"name": "claude-sonnet", "cost_known": True}],
                "projects": ["demo"],
                "rows": rows,
            },
        }

    assert html_report._narrative(make_data(0), "en", False) == "No usage in this period."
    assert (
        html_report._narrative(make_data(115), "en", False)
        == "Today so far is 1.2× a usual day. Biggest project: demo."
    )
    assert (
        html_report._narrative(make_data(85), "en", False)
        == "Today so far is about a usual day. Biggest project: demo."
    )
    assert (
        html_report._narrative(make_data(84, is_today=False), "en", False)
        == "05/16 is 84% of a usual day. Biggest project: demo."
    )
    # A day kept only by the ledger has no recorded cost, which is not the same as $0.00.
    unrecorded = make_data(0)
    unrecorded["summary"]["total_tokens"] = 100
    unrecorded["cube"]["rows"].append([15, 0, 0, 0, 100, 0, 0, 0, 0, 1, 1])
    assert html_report._summary_cards(unrecorded, "en")[1][2:4] == (
        "—",
        html_report._t("en", "kpi_cost_unpriced", pct="100"),
    )
    cards = html_report._summary_cards(make_data(115, cache_read=23), "en")
    assert [c[0] for c in cards] == ["tokens", "cost"]
    assert cards[0][3] == "usual day: about 100"
    assert cards[0][4] == "115"
    assert cards[1][3] == "usual day: about $1.00"


@pytest.mark.parametrize(("previous", "labels"), [(500, 1), (90, 2)])
def test_trend_drops_the_latest_label_when_a_taller_week_would_be_covered(
    previous: int, labels: int
) -> None:
    start = date(2026, 1, 5)
    weeks = [100, 900, *[100] * 17, previous, 200]
    daily: Any = [
        {"date": (start + timedelta(days=i)).isoformat(), "tokens": weeks[i // 7], "cost": 0.0}
        for i in range(len(weeks) * 7)
    ]
    html = html_report._trend_ascii(daily, "en", start + timedelta(days=len(daily) - 1))

    assert html.count("<strong>") == labels


@pytest.mark.parametrize(
    "streak,total,line",
    [
        (6, 50_100_000_000, "<span>這一年燒掉 501 億 tokens，</span><span>有 15 天在用</span>"),
        (7, 50_100_000_000, "<span>這一年燒掉 501 億 tokens，</span><span>連續 7 天沒斷過</span>"),
        (7, 0, ""),
    ],
)
def test_year_banner(streak: int, total: int, line: str) -> None:
    data = _full_report_data()
    data["contribution"]["current_streak"] = streak
    data["wrapped"]["total_tokens"] = total
    html = html_report.generate_html(data, language="zh-TW")
    banner = re.search(r'<div class="year-banner">.*?</button>', html)
    if not line:
        assert banner is None
        return
    assert banner is not None
    assert f"<p>{line}</p>" in banner[0]
    assert 'data-share-open aria-haspopup="dialog">做一張分享圖</button>' in banner[0]
    assert 'class="year-thumbs"' not in banner[0]
    assert html.index('class="year-heatmap"') < banner.start() < html.index('class="report-footer"')


@pytest.mark.parametrize(
    "parts",
    [
        ("contribution", "persona", "wrapped"),
        ("persona", "wrapped"),
        ("contribution", "wrapped"),
        ("contribution", "persona"),
        ("contribution",),
        ("persona",),
        ("wrapped",),
        (),
    ],
)
def test_year_card_renders_available_parts(parts: tuple[str, ...]) -> None:
    data = _full_report_data()
    rendered = report_year.render_year({part: data[part] for part in parts}, "en")
    assert bool(rendered) == bool(parts)
    assert ('class="year-heatmap"' in rendered) == ("contribution" in parts)
    assert ('class="year-hours"' in rendered) == ("persona" in parts)
    assert ('class="year-hero"' in rendered) == ("wrapped" in parts)
    assert ('class="year-row"' in rendered) == bool({"persona", "wrapped"}.intersection(parts))
    assert ('class="year-rankings"' in rendered) == ("wrapped" in parts)
    assert ('<b data-mask="project">usage</b>' in rendered) == ("wrapped" in parts)


@pytest.mark.parametrize(
    "lang,year,detail,cta",
    [
        ("zh-TW", "這一年", "用量明細", "做一張分享圖"),
        ("en", "Your year", "Usage details", "Make a share image"),
        ("zh-CN", "这一年", "用量明细", "制作分享图"),
        ("ja", "この1年", "使用量の内訳", "シェア画像を作る"),
        ("ko", "지난 1년", "사용량 상세", "공유 이미지 만들기"),
    ],
)
def test_year_layout_in_all_languages(lang: str, year: str, detail: str, cta: str) -> None:
    data = _full_report_data()
    html = html_report.generate_html(data, language=lang)
    assert f'<h2 id="report-year-title">{year}</h2><p class="year-note">' in html
    assert f"<h2>{detail}</h2><p>" in html
    assert f'data-share-open aria-haspopup="dialog">{cta}</button>' in html
    for streak in (6, 7):
        data["contribution"]["current_streak"] = streak
        banner = report_year.render_year_banner(data, lang, (), None)
        assert banner.count("<span>") == 2
        assert not re.search(r"report_year_|\{(?:tokens|days)\}", banner)


def test_year_banner_centers_the_current_panel_thumbnail() -> None:
    from ui.report_picture import PictureOption

    options = tuple(
        PictureOption(id, id, f"data:image/webp;base64,{id}") for id in ("matrix", "maple", "shoji")
    )
    data = _full_report_data()
    html = html_report.generate_html(
        data, picture_uri="file:///example", picture_options=options, panel="shoji"
    )
    previews = re.search(r'<div class="year-thumbs"[^>]*>(.*?)</div>', html)
    assert previews is not None
    assert re.findall(
        r'<img class="([^"]+)" src="data:image/webp;base64,([^"]+)"', previews[1]
    ) == [
        ("year-thumb-side", "matrix"),
        ("year-thumb-current", "shoji"),
        ("year-thumb-side", "maple"),
    ]
    assert html.count('type="button" data-share-open') == 2
    dialog_at = html.index("data-share-dialog")
    preview_at = html.index("data-share-preview", dialog_at)
    assert "data-share-preview" not in html[html.index('<main class="wrap">') : dialog_at]
    assert preview_at < html.index("</dialog>", dialog_at)


def test_estimate_labels_distinguish_billing_and_explain_unpriced_usage() -> None:
    data = _full_report_data()
    data["wrapped"]["cost_recorded_from"] = "2026-05-20"
    rankings = report_year.render_year_rankings(data, "en")
    assert "Usage since 5/20 comes to about $46 at public API rates" in rankings
    assert "This estimate excludes usage without a known price" in rankings
    assert "does not reflect what you paid" in rankings
    report = html_report.generate_html(data, language="en")
    assert "<span>API estimate, not billed</span>" in report
    assert 'data-label="API equivalent"' in report


def test_desktop_work_table_reallocates_width_to_project_column() -> None:
    from ui.report_layout import REPORT_LAYOUT_CSS

    assert "minmax(0,1fr) 150px 80px 160px 168px 54px" in REPORT_LAYOUT_CSS
    assert "minmax(0,1fr) 140px 50px 80px 158px 168px 50px" in REPORT_LAYOUT_CSS


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("claude-opus-5-5", "Claude Opus 5.5"),
        ("claude-fable-5", "Claude Fable 5"),
        ("claude-haiku-4-5-20251001", "Claude Haiku 4.5"),
        ("claude-sonnet-4-20250514", "Claude Sonnet 4"),
        ("claude-3-5-sonnet-20241022", "Claude 3.5 Sonnet 20241022"),
        ("gpt-6.2-sol", "GPT 6.2 Sol"),
        ("gemini-3-8-flash", "Gemini 3.8 Flash"),
    ],
)
def test_year_card_spells_out_model_names(model: str, expected: str) -> None:
    assert report_year._nice_model(model) == expected


@pytest.mark.parametrize("with_tokens", [True, False])
def test_heatmap_shows_once_in_the_year_section(with_tokens: bool) -> None:
    data = _full_report_data()
    if not with_tokens:
        data["wrapped"]["total_tokens"] = 0
    result = html_report.generate_html(data, language="zh-TW")
    heatmap = result.index('class="contribution-grid"')
    assert result.count('class="contribution-grid"') == 1
    assert result.index('class="date-filter"') < heatmap < result.index('class="report-footer"')
    assert (result.find('class="year-banner"') > heatmap) is with_tokens
