from __future__ import annotations

from datetime import UTC, datetime, timedelta

from adapters.types import UsageEntry
from analyzer.dispatch_ledger import QuotaWindow
from analyzer.quota_projects import build_quota_outlook, build_quota_projects
from ui.report_quota_projects import render_quota_projects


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


def _split(quota: str, used: float, **shares: float) -> dict[str, object]:
    return {
        "quota": quota,
        "used_pct": used,
        "projects": [{"project": name, "pct": pct} for name, pct in shares.items()],
    }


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


def test_section_merges_the_rest_and_masks_every_project_name() -> None:
    html = render_quota_projects(
        {
            "quota_projects": [
                _split("Codex", 54.0, alpha=40.0, beta=6.0, gamma=4.0, delta=3.0, omega=1.0),
                _split("Claude", 43.0, alpha=43.0),
            ]
        },
        "en",
    )

    assert "is the biggest user of 2 quotas." in html
    assert "delta" not in html and "omega" not in html
    assert "Other <b>about 4%</b>" in html
    for name in ("alpha", "beta", "gamma"):
        assert html.count(name) == html.count(f"<span data-mask>{name}</span>")


def test_no_leader_sentence_when_projects_tie_or_top_only_one_quota() -> None:
    quotas = [_split("Codex", 54.0, alpha=54.0), _split("Claude", 43.0, beta=43.0)]

    assert "biggest user" not in render_quota_projects({"quota_projects": quotas}, "en")


def test_section_is_absent_without_data() -> None:
    assert render_quota_projects({}, "en") == ""
    assert render_quota_projects({"quota_projects": []}, "en") == ""


def test_outlook_names_a_run_out_date_only_when_the_pace_is_clearly_too_fast() -> None:
    now = datetime(2026, 12, 22, 12, tzinfo=UTC)
    week = timedelta(days=7)

    def runs_out(used: float, elapsed_days: float) -> str | None:
        window = QuotaWindow(used, now + week - timedelta(days=elapsed_days), week)
        return build_quota_outlook({"codex": window}, now)[0]["runs_out_at"]

    # 60% in two days leaves a third of that time.
    assert runs_out(60, 2) == (now + timedelta(days=2) * (40 / 60)).isoformat()
    assert runs_out(60, 5) is None
    # Under half used, or less than a day into the week, is too early to say.
    assert runs_out(49, 1.5) is None
    assert runs_out(80, 0.5) is None
    assert runs_out(100, 3) is None


def test_outlook_lists_live_quotas_most_used_first() -> None:
    now = datetime(2026, 12, 22, 12, tzinfo=UTC)
    week = timedelta(days=7)
    windows = {
        "claude-code": QuotaWindow(20, now + timedelta(days=3), week),
        "codex": QuotaWindow(30, now + timedelta(days=3), week),
        "muse": QuotaWindow(90, now - timedelta(minutes=1), week),
        "antigravity-model:gemini flash": QuotaWindow(99, now + timedelta(days=3), week),
        "antigravity:GEMINI MODELS": QuotaWindow(0, now + timedelta(days=3), week),
    }

    assert [item["quota"] for item in build_quota_outlook(windows, now)] == ["Codex", "Claude"]
