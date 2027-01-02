from __future__ import annotations

import json
import re
import subprocess
from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from analyzer.reporter import DailyTrendPoint
from tests.test_html_report_snapshot import _full_report_data
from tests.test_report_filter_js import NODE, NODE_HARNESS
from ui import html_report, report_year
from ui.report_charts import script_json
from ui.report_daily_chart import REPORT_DAILY_CHART_JS
from ui.report_filter import REPORT_FILTER_JS
from ui.report_scripts import REPORT_JS_TEMPLATE
from ui.report_share import spoken_tokens
from ui.report_styles import REPORT_CSS


class Texts(HTMLParser):
    """Read the actual emitted text, including nested legend spans."""

    def __init__(self, source: str, target: str) -> None:
        super().__init__()
        self.target = target
        self.depth = 0
        self.values: list[str] = []
        self.feed(source)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.depth:
            self.depth += 1
        elif self.target in (dict(attrs).get("class") or "").split():
            self.depth = 1
            self.values.append("")

    def handle_endtag(self, tag: str) -> None:
        if self.depth:
            self.depth -= 1

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.values[-1] += data


def heading(kind: str, **data: Any) -> str:
    return html_report._report_heading(data, "zh-TW", kind)[0]


@pytest.mark.parametrize(
    ("agents", "expected"),
    [
        (
            [{"name": "Codex", "tokens": 129}, {"name": "Claude Code", "tokens": 71}],
            "Codex 用得最多，佔 65%",
        ),
        (
            [{"name": "Codex", "tokens": 200}, {"name": "Claude Code", "tokens": 0}],
            "全部用量來自 Codex",
        ),
        ([{"name": "Codex", "tokens": 0}], html_report._t("zh-TW", "tools_section")),
    ],
)
def test_tools_title_branches_and_half_up(agents: list[dict[str, Any]], expected: str) -> None:
    assert heading("tools", summary={"total_tokens": 200}, by_agent=agents) == expected


@pytest.mark.parametrize("count", [0, 2, 3])
def test_project_title_threshold_and_other_denominator(count: int) -> None:
    projects = [{"project": f"private-{i}", "tokens": 43} for i in range(count)]
    projects.append({"project": "Other projects", "tokens": 71, "is_other": True})
    actual = heading("projects", summary={"total_tokens": 200}, by_project=projects)
    expected = (
        "前 3 個專案佔了 65% 的用量" if count == 3 else html_report._t("zh-TW", "project_section")
    )
    assert actual == expected


@pytest.mark.parametrize("unknown", ["unknown", ""])
def test_unattributed_project_title_excludes_unknown_from_top_three(unknown: str) -> None:
    projects = [
        {"project": unknown, "tokens": 500},
        *(
            {"project": f"private-{i}", "tokens": tokens}
            for i, tokens in enumerate([200, 150, 70, 80])
        ),
    ]
    assert heading("projects", summary={"total_tokens": 1000}, by_project=projects) == (
        "前 3 個專案佔了 43% 的用量"
    )
    assert heading("projects", summary={"total_tokens": 1000}, by_project=projects[:3]) == (
        html_report._t("zh-TW", "project_section")
    )


@pytest.mark.parametrize("known_count", [0, 1, 2])
def test_unattributed_tools_do_not_lead_title_or_source(known_count: int) -> None:
    agents = [
        {"id": "unknown", "name": "unknown", "tokens": 800},
        *[
            {"id": name.lower(), "name": name, "tokens": 129 if i == 0 else 71}
            for i, name in enumerate(["Codex", "Claude Code"][:known_count])
        ],
    ]
    title, _, source = html_report._report_heading(
        {"summary": {"total_tokens": 1000}, "by_agent": agents}, "zh-TW", "tools"
    )
    assert title == (
        html_report._t("zh-TW", "tools_section") if not known_count else "Codex 用得最多，佔 13%"
    )
    assert "unknown" not in source and "未知" not in source
    for kind in ("projects", "trend", "composition"):
        assert "未知" not in html_report._report_heading({"by_agent": agents}, "zh-TW", kind)[2]


@pytest.mark.parametrize("days", [0, 1, 7, 14])
def test_trend_title_names_the_day_until_two_weeks_are_complete(days: int) -> None:
    start = date(2026, 8, 3)
    daily: list[DailyTrendPoint] = [
        {"date": (start + timedelta(days=i)).isoformat(), "tokens": 1 if i < 7 else 2, "cost": 0}
        for i in range(days)
    ]
    end = start + timedelta(days=max(0, days - 1))
    actual = heading(
        "trend", daily_trend=daily, date_from=start.isoformat(), date_to=end.isoformat()
    )
    assert actual == {
        7: "08/03 用量最高",
        14: "08/10 那週用量最高",
    }.get(days, html_report._t("zh-TW", "trend_section"))


def test_partial_weeks_cannot_win_the_weekly_title() -> None:
    daily: list[DailyTrendPoint] = [
        {
            "date": (date(2026, 8, 1) + timedelta(days=i)).isoformat(),
            "tokens": 999 if i < 2 or i >= 16 else 1,
            "cost": 0,
        }
        for i in range(19)
    ]
    assert (
        heading("trend", daily_trend=daily, date_from="2026-08-01", date_to="2026-08-19")
        == "08/03 那週用量最高"
    )


@pytest.mark.parametrize(("end", "weekly"), [("2026-10-01", False), ("2026-10-02", True)])
def test_trend_shows_days_up_to_62_days_and_weeks_after_that(end: str, weekly: bool) -> None:
    data = range_data(sample_cube(), "2026-08-01", end)
    rendered = html_report._render_trend_section(data, "zh-TW", date.fromisoformat(end))
    assert ('class="weekly-chart"' in rendered) is weekly
    assert ('class="daily-chart-wrap"' in rendered) is not weekly
    assert Texts(rendered, "report-subtitle").values == [
        "每週 token 用量" if weekly else "每日 token 用量"
    ]
    assert ("那週用量最高" in Texts(rendered, "prompt-title").values[0]) is weekly


@pytest.mark.parametrize(
    "summary", [{}, {"total_tokens": 200}, {"input_tokens": 129, "cache_read_tokens": 71}]
)
def test_composition_title_branches(summary: dict[str, int]) -> None:
    expected = (
        "65% 的 token 是" + html_report._t("zh-TW", "composition_input")
        if summary.get("input_tokens")
        else html_report._t("zh-TW", "composition_section")
    )
    assert heading("composition", summary=summary) == expected


def test_cache_read_dominance_uses_reread_heading() -> None:
    assert heading("composition", summary={"input_tokens": 71, "cache_read_tokens": 129}) == (
        "65% 的 token，是 AI 在重看舊內容"
    )


@pytest.mark.parametrize(
    "counts, title, peaks",
    [
        ({0: 4, 9: 4, 13: 5}, "這一年你最常在下午和深夜用 AI", ["00", "13"]),
        ({13: 5}, "這一年你最常在下午用 AI", ["13"]),
        ({}, "", []),
    ],
)
def test_persona_heading_and_dark_bars_use_the_same_peak_hours(
    counts: dict[int, int], title: str, peaks: list[str]
) -> None:
    html = report_year.render_year_hours(
        {"persona": {"hour_histogram": [counts.get(hour, 0) for hour in range(24)]}}, "zh-TW"
    )
    assert (f"<h3>{title}</h3>" in html) if title else html == ""
    assert Texts(html, "is-peak").values == peaks
    assert "13:00–14:00" not in html
    assert html.count('class="persona-hour"') + html.count('class="persona-hour is-peak"') == (
        24 if counts else 0
    )


def test_every_hour_has_a_time_of_day_in_every_language() -> None:
    names = [report_year._time_of_day(hour) for hour in range(24)]
    assert [names.index(name) for name in dict.fromkeys(names)] == [0, 4, 8, 12, 18]
    assert names[22] == names[3] == "persona_late_night"


@pytest.mark.parametrize(
    "lang, labels",
    [
        ("zh-TW", "一三五"),
        ("zh-CN", "一三五"),
        ("ja", "月水金"),
        ("ko", "월수금"),
        ("en", "MonWedFri"),
    ],
)
def test_heatmap_weekday_labels_are_localized(lang: str, labels: str) -> None:
    rendered = report_year.render_year_heatmap(_full_report_data(), lang)
    assert Texts(rendered, "contribution-days").values == [labels]


@pytest.mark.parametrize("sessions", [[], [{"tokens": 4_000_000_000}]])
def test_session_title_branches(sessions: list[dict[str, int]]) -> None:
    assert heading("sessions", top_sessions=sessions) == (
        "最大的一段對話用了 40 億 tokens"
        if sessions
        else html_report._t("zh-TW", "session_section")
    )


@pytest.mark.parametrize(
    ("active", "expected"),
    [(20, "每天都在用 AI"), (18, "只有 2 天沒用 AI"), (17, "有 17 天在用 AI")],
)
def test_year_heading_describes_days_since_first_activity(active: int, expected: str) -> None:
    data = _full_report_data()
    data["contribution"]["first_active_date"] = "2026-05-04"
    data["contribution"]["active_days"] = active
    title = Texts(report_year.render_year_heatmap(data, "zh-TW"), "year-activity-title").values[0]
    assert title == f"從 5/4 到今天 20 天，{expected}"


@pytest.mark.parametrize(
    ("value", "expected"),
    [(4_000_000_000, "4B"), (500_000_000, "500M"), (750_000_000, "750M"), (1_500_000_000, "1.5B")],
)
def test_axis_format(value: int, expected: str) -> None:
    assert spoken_tokens(value, "en") == expected


def test_axis_and_legend_emitted_text() -> None:
    daily: list[DailyTrendPoint] = [
        {"date": "2026-08-03", "tokens": 3_680_000_000, "cost": 0},
        {"date": "2026-08-10", "tokens": 1_000_000_000, "cost": 0},
    ]
    chart = html_report._trend_ascii(daily, "en", date(2026, 8, 16))
    assert Texts(chart, "weekly-grid").values == ["0", "1B", "2B", "3B", "4B"]
    rendered = html_report._render_composition_section(
        {"summary": {"total_tokens": 200, "input_tokens": 129, "cache_read_tokens": 71}}, "zh-TW"
    )
    assert Texts(rendered, "composition-item").values == [
        "輸入 64.5%（129）",
        "快取讀取 35.5%（71）",
    ]
    assert "--label:200px" in REPORT_CSS
    assert "min-height:36px;padding:9px 0" in REPORT_CSS
    assert "@media(max-width:700px){\n  .hchart,.haxis{--label:0px" in REPORT_CSS
    assert ".hchart .sub-since{display:inline-block;white-space:nowrap}" in REPORT_CSS


def sample_cube() -> dict[str, Any]:
    return {
        "dates": [(date(2026, 8, 1) + timedelta(days=i)).isoformat() for i in range(83)],
        "agents": [{"id": "codex", "name": "Codex"}, {"id": "claude-code", "name": "Claude Code"}],
        "models": [{"name": "test", "cost_known": True}],
        "projects": ["secret-alpha", "secret-beta", "secret-gamma"],
        "rows": [
            [i, agent, 0, (i + agent) % 3, 129 if agent == 0 else 0, 0, 0, 71 if agent else 0, 1, 1]
            for i in range(19)
            for agent in range(2)
        ]
        + [[19, 0, 0, 0, 30, 0, 0, 200, 1, 1]]
        + [[i, 0, 0, 0, i, 0, 0, 0, 1, 1] for i in range(23, 83)],
    }


def range_data(cube: dict[str, Any], start: str, end: str) -> dict[str, Any]:
    rows = [r for r in cube["rows"] if start <= cube["dates"][r[0]] <= end]

    def tokens(row: list[int]) -> int:
        return sum(row[4:8])

    return {
        "cube": cube,
        "date_from": start,
        "date_to": end,
        "summary": {
            "total_tokens": sum(tokens(r) for r in rows),
            **{
                key: sum(r[i] for r in rows)
                for i, key in enumerate(
                    ["input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens"],
                    4,
                )
            },
        },
        "by_agent": [
            {**a, "tokens": sum(tokens(r) for r in rows if r[1] == i)}
            for i, a in enumerate(cube["agents"])
        ],
        "by_project": [
            {"project": p, "tokens": sum(tokens(r) for r in rows if r[3] == i)}
            for i, p in enumerate(cube["projects"])
            if any(r[3] == i for r in rows)
        ],
        "daily_trend": [
            {
                "date": day,
                "tokens": sum(tokens(r) for r in rows if cube["dates"][r[0]] == day),
                "cost": 0,
            }
            for day in cube["dates"]
            if start <= day <= end
        ],
        "top_sessions": [{"tokens": 200}] if start <= cube["dates"][19] <= end else [],
    }


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_date_rebuild_headings_match_python_and_masked_export(tmp_path: Path, lang: str) -> None:
    cube = sample_cube()
    config = json.loads(html_report._share_config_json(lang, interactive=True))
    script = (
        NODE_HARNESS.split("const cube = {", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS))
        .replace("__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS))
    )
    script += "\nconst cube = " + json.dumps(cube) + ";\n"
    script += (
        "const env = makeEnvironment(cube, {}, false, "
        "[{date_idx:19,tokens:200,cost:1,project_idx:0,model_idx:0,duration_min:1}]);\n"
    )
    script += "Object.assign(shareConfig, " + json.dumps(config) + ");\nrun(env);\n"
    cases = [
        ("2026-08-01", "2026-08-23"),
        ("2026-08-19", "2026-08-20"),
        ("2026-08-20", "2026-08-20"),
        ("2026-08-21", "2026-08-23"),
        ("2026-08-03", "2026-08-09"),
        ("2026-08-01", "2026-10-01"),
        ("2026-08-01", "2026-10-02"),
    ]
    for start, end in cases:
        data = range_data(cube, start, end)
        expected = []
        for kind in ["tools", "projects", "trend", "composition", "sessions"]:
            rendered = html_report._data_section(data, lang, kind, "", "")
            expected.append(
                [
                    next(iter(Texts(rendered, cls).values), "")
                    for cls in ("prompt-title", "report-subtitle", "report-source")
                ]
            )
        script += (
            "window.usageReportFilter.applyBounds("
            + json.dumps({"from": start, "to": end})
            + ");\n"
        )
        script += """
var sections = [env.toolsSection, env.projectSection, env.trendSection,
  env.compositionSection, env.sessionSection];
"""
        script += (
            "assert.deepEqual(sections.map((section) => "
            "['prompt-title','report-subtitle','report-source'].map((cls) => "
            "section.querySelector('.'+cls)?.textContent || '')), " + json.dumps(expected) + ");\n"
        )
        script += (
            "assert.equal(env.toolsSection.querySelector('.report-pricing').textContent, "
            + json.dumps(config["source_pricing"])
            + ");\n"
        )
        script += (
            "assert.equal(env.compositionSection.querySelectorAll('.composition-item')"
            ".some((row) => /% |（ | ）/.test(row.textContent)), false);\n"
        )
        rendered = html_report._render_trend_section(data, lang, date.fromisoformat(end))
        for css_class in ("trend-summary", "weekly-grid", "daily-y-label", "daily-peak-label"):
            script += (
                "assert.deepEqual(env.trendSection.querySelectorAll("
                + json.dumps(f".{css_class}")
                + ").map((node) => node.textContent), "
                + json.dumps(Texts(rendered, css_class).values)
                + ");\n"
            )
    # Run the actual export masking function and inspect its callback's metadata.
    export_start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    export_end = REPORT_JS_TEMPLATE.index("\nasync function downloadHtml", export_start)
    script += """
const shareDialog = null;
function closeShareModal() {}
function stopSnakeAndRestore() {}
const reportRoot = {querySelectorAll: () => []};
const originalQuery = document.querySelector;
document.querySelector = (selector) => selector.startsWith('#') ? null : originalQuery(selector);
const originalQueryAll = document.querySelectorAll;
document.querySelectorAll = (selector) => {
  const nodes = originalQueryAll(selector);
  nodes.forEach((node) => {node.closest = () => null;});
  return nodes;
};
"""
    script += REPORT_JS_TEMPLATE[export_start:export_end]
    script += """
(async () => {
  await withShareableReport(true, async () => {
    const metadata = sections.map((section) =>
      ['prompt-title','report-subtitle','report-source'].map((cls) =>
        section.querySelector('.'+cls)?.textContent || '')).flat().join(' ');
    cube.projects.forEach((project) => assert.equal(metadata.includes(project), false));
  });
})().catch((error) => {console.error(error); process.exitCode = 1;});
"""
    path = tmp_path / "heading-parity.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


def test_all_zero_complete_weeks_have_no_peak_marker() -> None:
    daily: list[DailyTrendPoint] = [
        {
            "date": (date(2026, 8, 3) + timedelta(days=i)).isoformat(),
            "tokens": 0 if i < 14 else 5,
            "cost": 0,
        }
        for i in range(17)
    ]
    chart = html_report._trend_ascii(daily, "zh-TW", date(2026, 8, 19))
    assert "weekly-column peak" not in chart
    assert "<strong>" not in chart


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_zero_usage_weeks_and_projects_keep_neutral_titles(tmp_path: Path) -> None:
    cube = sample_cube()
    cube["rows"] = [
        [*row[:4], 0, 0, 0, 0, *row[8:]] if row[0] < 16 else row for row in cube["rows"]
    ]
    data = range_data(cube, "2026-08-03", "2026-08-16")
    expected = [
        next(
            iter(
                Texts(html_report._data_section(data, "zh-TW", kind, "", ""), "prompt-title").values
            ),
            "",
        )
        for kind in ("projects", "trend")
    ]
    assert expected == [
        html_report._t("zh-TW", "project_section"),
        html_report._t("zh-TW", "trend_section"),
    ]
    config = json.loads(html_report._share_config_json("zh-TW", interactive=True))
    script = (
        NODE_HARNESS.split("const cube = {", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS))
        .replace("__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS))
    )
    script += "\nconst cube = " + json.dumps(cube) + ";\n"
    script += "const env = makeEnvironment(cube, {}, false, []);\n"
    script += "Object.assign(shareConfig, " + json.dumps(config) + ");\nrun(env);\n"
    script += 'window.usageReportFilter.applyBounds({"from": "2026-08-03", "to": "2026-08-16"});\n'
    script += (
        "assert.deepEqual([env.projectSection, env.trendSection].map((section) => "
        "section.querySelector('.prompt-title')?.textContent || ''), "
        + json.dumps(expected)
        + ");\n"
    )
    path = tmp_path / "zero-usage.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


def _projects(*rows: tuple[str, int]) -> dict[str, object]:
    return {"by_project": [{"project": name, "tokens": tokens} for name, tokens in rows]}


def test_summary_counts_usage_without_a_project_instead_of_naming_a_tiny_one() -> None:
    label = html_report._t("en", "unattributed_projects")

    mostly_unknown = _projects(("unknown", 900), ("tiny", 100))
    mostly_named = _projects(("app", 500), ("unknown", 400))

    assert html_report._top_project(mostly_unknown, "en") == (label, 900)
    assert html_report._top_project(mostly_named, "en") == ("app", 500)


def test_embedded_data_cannot_open_or_close_a_script_tag() -> None:
    text = "explain <!-- <script> parsing </script>"
    dumped = script_json([text])

    assert "<" not in dumped
    assert json.loads(dumped) == [text]


def test_report_with_half_an_emoji_is_still_written(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(html_report, "generate_html", lambda *_, **__: "fix \ud83d done")
    path = tmp_path / "report.html"
    monkeypatch.setattr(Path, "home", lambda: tmp_path)

    html_report.save_and_open({}, out_path=str(path))

    assert path.read_text(encoding="utf-8") == "fix ? done"


def test_a_sliver_of_the_first_month_leaves_room_for_the_next_label() -> None:
    start = date(2025, 12, 21)
    weeks = [
        [
            {"date": (start + timedelta(days=week * 7 + day)).isoformat(), "tokens": 1, "level": 1}
            for day in range(7)
        ]
        for week in range(20)
    ]
    data = {
        "contribution": {
            "weeks": weeks,
            "start": weeks[0][0]["date"],
            "end": weeks[-1][-1]["date"],
            "first_active_date": weeks[0][0]["date"],
            "active_days": 140,
        }
    }

    months = report_year.render_year_heatmap(data, "en").split("contribution-months", 1)[1]
    labels = re.findall(r">([A-Z][a-z]{2})</span>", months.split("</div>", 1)[0])
    assert labels == ["Jan", "Feb", "Mar", "Apr", "May"]
