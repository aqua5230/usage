from __future__ import annotations

from datetime import UTC, datetime, timedelta

from adapters.types import UsageEntry
from analyzer.dispatch_ledger import QuotaWindow
from analyzer.quota_projects import build_quota_projects, build_weekly_quotas
from analyzer.quota_usage import build_quota_usage


def _entry(agent: str, session: str, project: str, tokens: int) -> UsageEntry:
    return UsageEntry(
        datetime(2026, 12, 22, tzinfo=UTC),
        session,
        "",
        "",
        "model",
        tokens,
        0,
        0,
        0,
        None,
        project,
        agent,
    )


def test_shares_are_grouped_by_the_session_main_project() -> None:
    entries = [
        _entry("codex", "a", "alpha", 10),
        _entry("codex", "a", "beta", 90),
        _entry("codex", "b", "beta", 5),
        _entry("codex", "c", "alpha", 5),
    ]
    estimates = {
        ("codex", "a", "codex"): 30.0,
        ("codex", "b", "codex"): 5.0,
        ("codex", "c", "codex"): 10.0,
        ("codex", "gone", "codex"): 1.0,
    }

    assert build_quota_projects(estimates, {"codex": 46.0}, entries) == [
        {
            "quota": "Codex",
            "used_pct": 46.0,
            "projects": [
                {"project": "beta", "pct": 35.0},
                {"project": "alpha", "pct": 10.0},
                {"project": "unknown", "pct": 1.0},
            ],
        }
    ]


def test_a_quota_that_already_reset_is_left_out() -> None:
    entries = [_entry("codex", "a", "alpha", 10)]

    assert build_quota_projects({("codex", "a", "codex"): 30.0}, {}, entries) == []


def test_the_small_antigravity_quota_is_listed_last_even_when_fullest() -> None:
    now = datetime(2026, 12, 22, tzinfo=UTC)
    week = timedelta(days=7)
    windows = {
        "antigravity:CLAUDE AND GPT MODELS": QuotaWindow(54.0, now + week, week),
        "codex": QuotaWindow(27.0, now + week, week),
        "antigravity:GEMINI MODELS": QuotaWindow(47.0, now + week, week),
    }
    expected = ["Antigravity Gemini", "Codex", "Antigravity Claude/GPT"]

    assert [item["quota"] for item in build_weekly_quotas(windows, now)] == expected
    usage = build_quota_usage([], windows, now, {}, {}, {})
    assert [item["name"] for item in usage["quotas"]] == expected


def test_lists_live_quotas_most_used_first() -> None:
    now = datetime(2026, 12, 22, 12, tzinfo=UTC)
    week = timedelta(days=7)
    windows = {
        "claude-code": QuotaWindow(20, now + timedelta(days=3), week),
        "codex": QuotaWindow(30, now + timedelta(days=3), week),
        "muse": QuotaWindow(90, now - timedelta(minutes=1), week),
        "antigravity-model:gemini flash": QuotaWindow(99, now + timedelta(days=3), week),
        "antigravity:GEMINI MODELS": QuotaWindow(0, now + timedelta(days=3), week),
    }

    assert [item["quota"] for item in build_weekly_quotas(windows, now)] == ["Codex", "Claude"]
