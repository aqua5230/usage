from __future__ import annotations

import pytest

from ui import html_report
from ui.report_daily_chart import (
    daily_usage,
    date_label_indices,
    nice_ticks,
    pricing_usage,
    render_daily_chart,
    render_pricing_body,
)


def _cube(rows: list[list[object]], dates: list[str] | None = None) -> dict[str, object]:
    return {
        "dates": dates if dates is not None else ["2026-05-01"],
        "agents": [{"id": "claude-code", "name": "Claude Code"}],
        "models": [
            {"name": "priced", "cost_known": True},
            {"name": "unknown", "cost_known": False},
        ],
        "rows": rows,
    }


def _t(key: str) -> str:
    return key


def _tokens(value: int) -> str:
    return str(value)


def _display_name(value: str) -> str:
    return "未知" if value == "unknown" else value


def test_daily_usage_handles_empty_and_single_day() -> None:
    assert daily_usage(_cube([], [])) == (
        [],
        [
            {
                "id": "claude-code",
                "name": "Claude Code",
                "color": "var(--tool-claude)",
                "tokens": [],
                "cost": [],
            }
        ],
    )
    dates, agents = daily_usage(_cube([[0, 0, 0, 0, 1, 2, 3, 4, 1.25, 1]]))
    assert dates == ["2026-05-01"]
    assert agents[0]["tokens"] == [10]
    assert agents[0]["cost"] == [1.25]


def test_daily_chart_empty_and_all_zero_are_empty_states() -> None:
    assert 'class="empty"' in render_daily_chart(_cube([], []), _t, _tokens, str)
    zero = _cube([[0, 0, 0, 0, 0, 0, 0, 0, 0, 1]])
    assert 'class="empty"' in render_daily_chart(zero, _t, _tokens, str)


def test_daily_chart_compacts_over_120_days_and_single_tool() -> None:
    dates = (
        [f"2026-01-{day:02d}" for day in range(1, 32)]
        + [f"2026-02-{day:02d}" for day in range(1, 32)]
        + [f"2026-03-{day:02d}" for day in range(1, 32)]
        + [f"2026-04-{day:02d}" for day in range(1, 31)]
    )
    cube = _cube([[index, 0, 0, 0, 1, 0, 0, 0, 0, 1] for index in range(len(dates))], dates)
    html = render_daily_chart(cube, _t, _tokens, str)
    assert html.count('class="daily-segment"') == len(dates)
    assert 'width="4.29"' in html
    # Rounding a bar this narrow would turn it into a pill.
    assert " rx=" not in html
    assert html.count("daily-legend-item") == 1


def test_daily_chart_centers_55_percent_bars_for_31_or_fewer_days() -> None:
    dates = [f"2026-05-{day:02d}" for day in range(1, 6)]
    cube = _cube([[index, 0, 0, 0, 1, 0, 0, 0, 0, 1] for index in range(5)], dates)

    html = render_daily_chart(cube, _t, _tokens, str)

    assert 'preserveAspectRatio="none"' in html
    assert html.count('vector-effect="non-scaling-stroke"') == 2
    assert "<text " not in html
    assert 'width="77.44"' in html
    assert 'x="79.68"' in html
    assert 'class="daily-chart-label daily-y-label"' in html


def test_pricing_usage_and_body_cover_priced_and_unpriced() -> None:
    priced = _cube([[0, 0, 0, 0, 2, 0, 0, 0, 1, 1]])
    assert pricing_usage(priced) == (2, 0, [])
    assert "pricing_all_priced" in render_pricing_body(2, 0, [], _t, _tokens, _display_name, "、")
    mixed = _cube(
        [
            [0, 0, 0, 0, 2, 0, 0, 0, 1, 1],
            [0, 0, 1, 0, 3, 0, 0, 0, 0, 1],
        ]
    )
    assert pricing_usage(mixed) == (2, 3, ["unknown"])
    body = render_pricing_body(2, 3, ["unknown"], _t, _tokens, _display_name, "、")
    assert "40.0%" in body and "60.0%" in body and "未知" in body
    assert 'class="pricing-bar-labels"' not in body
    assert '<span class="pricing-models">未知</span>' in body


def test_daily_ticks_are_nice_and_cover_zero_and_large_values() -> None:
    assert nice_ticks(0) == [0]
    assert nice_ticks(1) == [0, 0.25, 0.5, 0.75, 1]
    assert nice_ticks(1, 1) == [0, 1]
    assert nice_ticks(1_040_000_000) == [i * 200_000_000 for i in range(7)]
    assert nice_ticks(900_000_000) == [i * 250_000_000 for i in range(5)]


def test_daily_date_labels_stay_even_and_always_name_the_last_day() -> None:
    from datetime import date, timedelta

    assert date_label_indices([]) == []
    assert date_label_indices(["2026-01-01"]) == [0]
    days = [(date(2026, 1, 31) + timedelta(days=i)).isoformat() for i in range(62)]
    assert date_label_indices(days) == [0, 29, 61]
    assert date_label_indices(["2026-01-31", "2026-02-01"]) == [0, 1]
    week = [f"2026-01-{day:02}" for day in range(1, 9)]
    assert date_label_indices(week[:7]) == list(range(7))
    # Up to a month, labels step back evenly from the last day and never crowd each other.
    assert date_label_indices(days[:15]) == list(range(0, 15, 2))
    assert date_label_indices(days[:30]) == list(range(2, 30, 3))
    rendered = render_daily_chart(_cube([[0, 0, 0, 0, 42, 0, 0, 0, 0, 1]]), _t, _tokens, str)
    assert '">42</span>' in rendered and "05/01</span>" in rendered
    assert rendered.count("daily-x-label") == 1


@pytest.mark.parametrize("agent_id", ["unknown", ""])
def test_daily_chart_legend_translates_unknown_agent(agent_id: str) -> None:
    cube = _cube([[0, 0, 0, 0, 5, 0, 0, 0, 0, 1]])
    cube["agents"] = [{"id": agent_id, "name": agent_id}]

    html = render_daily_chart(cube, lambda key: html_report._t("zh-TW", key), _tokens, str)

    assert "舊紀錄（只剩總數） <b>5</b>" in html
    assert "未知 <b>5</b>" not in html


def test_pricing_usage_counts_zero_cost_ledger_rows_as_unpriced() -> None:
    cube = _cube(
        [
            [0, 0, 0, 0, 10, 0, 0, 0, 0, 1, 1],
            [0, 0, 0, 0, 7, 0, 0, 0, 0.5, 1, 1],
            [0, 0, 0, 0, 3, 0, 0, 0, 0.1, 1],
        ]
    )

    assert pricing_usage(cube) == (10, 10, ["priced"])


def test_daily_chart_context_days_fade_background_and_limit_peak_and_legend() -> None:
    from datetime import date, timedelta

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(16)]
    cube = {
        "dates": dates,
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "codex", "name": "Codex"},
        ],
        "models": [{"name": "priced", "cost_known": True}],
        "rows": [
            [1, 1, 0, 0, 900, 0, 0, 0, 9.0, 1],
            [5, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
            [10, 0, 0, 0, 200, 0, 0, 0, 2.0, 1],
            [15, 0, 0, 0, 300, 0, 0, 0, 3.0, 1],
        ],
    }

    html = render_daily_chart(
        cube,
        _t,
        _tokens,
        str,
        date_from="2026-05-16",
        date_to="2026-05-16",
        usual_tokens=400.0,
    )

    assert 'class="daily-segment is-context"' in html
    assert 'class="daily-avg-line"' in html
    # Peak label must mark the selected day (05-16: 300), not the higher background day.
    assert ">300</span>" in html
    assert ">900</span>" not in html
    # The number sits over its bar unless that would push it off the page.
    assert (
        'daily-peak-label" style="left:clamp(calc(6.32% + 2.6em),95.86%,calc(100% - 2.6em));'
        in html
    )
    # Legend sums only the selected range, so Codex (active only in background) is omitted.
    assert "Claude Code <b>300</b>" in html
    assert "Codex" not in html
