from __future__ import annotations

import shutil
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from adapters.types import UsageEntry
from analyzer.dispatch_ledger import QuotaWindow
from analyzer.quota_usage import build_quota_usage, credit_scratch_projects

NODE = shutil.which("node")
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)
WEEK = timedelta(days=7)
WINDOWS = {
    "claude-code": QuotaWindow(80.0, NOW + timedelta(days=2), WEEK),
    "codex": QuotaWindow(40.0, NOW + timedelta(days=4), WEEK),
}


def _entry(agent: str, session: str, project: str, tokens: int, days_ago: int = 0) -> UsageEntry:
    when = NOW - timedelta(days=days_ago)
    return UsageEntry(when, session, "", "", "model", tokens, 0, 0, 0, None, project, agent)


ENTRIES = [
    _entry("claude-code", "main", "app", 10),
    _entry("claude-code", "main", "app", 20, 1),
    _entry("claude-code", "other", "site", 10, 1),
    _entry("claude-code", "main", "app", 999, 6),  # before Claude's reset
    _entry("codex", "child", "A", 30),
    _entry("codex", "direct", "site", 10, 1),
]
OWNERS = {("codex", "child"): "main"}
PROJECTS = ["app", "site"]


def _usage(entries: list[UsageEntry] | None = None) -> Any:
    credited = credit_scratch_projects(entries or ENTRIES, OWNERS, {"app", "site"})
    return build_quota_usage(
        credited,
        WINDOWS,
        NOW,
        OWNERS,
        {"main": "Build <it>", "other": "Fix the site"},
        PROJECTS,
    )


def test_scratch_folders_are_credited_to_the_sender_but_real_projects_stay() -> None:
    entries = [
        _entry("claude-code", "main", "app", 10),
        _entry("codex", "child", "A", 5),
        _entry("codex", "child", "site", 5),
        _entry("codex", "unowned", "B", 5),
    ]

    credited = credit_scratch_projects(entries, OWNERS, {"app", "site"})

    assert [entry.project for entry in credited] == ["app", "app", "site", "B"]
    assert [entry.project for entry in entries] == ["app", "A", "site", "B"]


def test_rows_split_each_quota_by_day_and_add_up_to_the_used_share() -> None:
    usage = _usage()

    assert [quota["name"] for quota in usage["quotas"]] == ["Claude", "Codex"]
    totals = [0.0, 0.0]
    for _, _, quota, pct in usage["rows"]:
        totals[quota] += pct
    assert totals == pytest.approx([80.0, 40.0])
    # Use from before the reset is not part of this week.
    assert len({row[0] for row in usage["rows"]}) == 2
    # The handed-out Codex session belongs to the Claude conversation and its project.
    child = next(item for item in usage["sessions"] if item[2] == 1)
    assert usage["conversations"][child[0]]["title"] == "Build <it>"
    assert PROJECTS[child[1]] == "app"
    assert sum(item[2] for item in usage["sessions"]) == 1


def test_a_quota_past_its_reset_is_left_out() -> None:
    windows = {"codex": QuotaWindow(40.0, NOW - timedelta(minutes=1), WEEK)}

    usage = build_quota_usage(ENTRIES, windows, NOW, OWNERS, {}, ["app", "site"])

    assert usage["quotas"] == [] and usage["rows"] == []


def test_only_conversations_the_report_can_list_carry_a_title() -> None:
    entries = [_entry("claude-code", f"s{i:02}", "app", 100 - i) for i in range(14)]

    usage = build_quota_usage(
        entries, WINDOWS, NOW, {}, {f"s{i:02}": f"Title {i}" for i in range(14)}, ["app"]
    )

    assert [item["title"] for item in usage["conversations"]] == [
        *(f"Title {i}" for i in range(10)),
        *[""] * 4,
    ]


def test_quotas_used_elsewhere_or_unused_keep_their_readings() -> None:
    windows = {
        **WINDOWS,
        "muse": QuotaWindow(90.0, NOW + timedelta(days=3), WEEK),
        "antigravity:GEMINI MODELS": QuotaWindow(0.0, NOW + timedelta(days=3), WEEK),
    }

    usage = build_quota_usage(ENTRIES, windows, NOW, OWNERS, {}, ["app", "site"])
    alone = build_quota_usage([], windows, NOW, OWNERS, {}, [])

    assert [quota["name"] for quota in usage["quotas"]] == [
        "Muse",
        "Claude",
        "Codex",
        "Antigravity Gemini",
    ]
    assert {row[2] for row in usage["rows"]} == {1, 2}
    assert alone["rows"] == []
    assert alone["quotas"][-1]["used_pct"] == 0


def test_a_project_missing_from_the_report_period_keeps_its_name() -> None:
    usage = build_quota_usage(ENTRIES, WINDOWS, NOW, OWNERS, {}, ["today-only"])

    assert usage["projects"][0] == "today-only"
    assert {usage["projects"][item["project_idx"]] for item in usage["conversations"]} >= {
        "app",
        "site",
    }
