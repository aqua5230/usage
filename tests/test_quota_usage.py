from __future__ import annotations

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from adapters.types import UsageEntry
from analyzer.dispatch_ledger import QuotaWindow
from analyzer.quota_usage import build_quota_usage, credit_scratch_projects
from tests.test_report_filter_js import NODE_HARNESS
from ui import html_report
from ui.report_daily_chart import REPORT_DAILY_CHART_JS
from ui.report_filter import REPORT_FILTER_JS
from ui.report_quota import (
    REPORT_QUOTA_JS,
    quota_data_node,
    render_quota_lead,
    render_quota_sections,
)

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
        {name: index for index, name in enumerate(PROJECTS)},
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

    usage = build_quota_usage(ENTRIES, windows, NOW, OWNERS, {}, {"app": 0, "site": 1})

    assert usage["quotas"] == [] and usage["rows"] == []


def test_only_conversations_the_report_can_list_carry_a_title() -> None:
    entries = [_entry("claude-code", f"s{i:02}", "app", 100 - i) for i in range(14)]

    usage = build_quota_usage(
        entries, WINDOWS, NOW, {}, {f"s{i:02}": f"Title {i}" for i in range(14)}, {"app": 0}
    )

    assert [item["title"] for item in usage["conversations"]] == [
        *(f"Title {i}" for i in range(10)),
        *[""] * 4,
    ]


def test_lead_names_the_fullest_quota_and_masks_the_project() -> None:
    data: dict[str, Any] = {
        "weekly_quotas": [
            {"quota": "Claude", "used_pct": 50.4, "resets_at": "2026-12-26T18:00:00"},
            {"quota": "Codex", "used_pct": 49.0, "resets_at": "2026-12-27T08:49:00"},
        ],
        "quota_projects": [
            {"quota": "Claude", "used_pct": 50.4, "projects": [{"project": "a<b", "pct": 50.4}]}
        ],
    }

    lead = render_quota_lead(data, "en")
    assert "50% of this week&#x27;s Claude quota is used. It resets 12/26 18:00." in lead
    assert '<span data-mask="project">a&lt;b</span> used the most.' in lead

    data["quota_projects"][0]["projects"][0]["project"] = "unknown"
    assert "used the most" not in render_quota_lead(data, "en")
    data["weekly_quotas"][0]["used_pct"] = 0.4
    assert render_quota_lead(data, "en") == ""
    assert render_quota_lead({}, "en") == ""


def test_sections_and_data_are_absent_without_quota_use() -> None:
    empty: dict[str, Any] = {"cube": {}, "quota_usage": {"rows": []}}

    assert render_quota_sections(empty) == "" and quota_data_node(empty) == ""
    assert render_quota_sections({}) == "" and quota_data_node({}) == ""
    assert "innerHTML" not in REPORT_QUOTA_JS
    node = quota_data_node({"quota_usage": {**_usage(), "conversations": [{"title": "</script>"}]}})
    assert node.count("</script>") == 1


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_sections_follow_the_selected_dates(tmp_path: Path, lang: str) -> None:
    usage = _usage()
    today = NOW.astimezone().date()
    config = json.loads(html_report._share_config_json(lang, interactive=True))
    cube = {"today": today.isoformat(), "projects": PROJECTS, "project_slots": [1, 2]}
    words = {
        "lang": lang,
        "today": today.isoformat(),
        "yesterday": (today - timedelta(days=1)).isoformat(),
        "monthAgo": (today - timedelta(days=29)).isoformat(),
        "resets": f"{WINDOWS['claude-code'].resets_at.astimezone():%m/%d}",
        "beforeReset": (today - timedelta(days=6)).isoformat(),
    }
    prefix = (
        NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS))
        .replace("__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS))
    )
    script = f"""{prefix}
const words = {json.dumps(words)};
global.shareConfig = {json.dumps(config)};
const text = shareConfig.quota;
const dataNode = new Element('script', '', {json.dumps(json.dumps(usage))});
const sections = {{}};
['projects', 'conversations'].forEach((name) => {{
  const body = new Element('div');
  const prompt = new Element('div', 'prompt');
  sections[name] = {{hidden: false, body, prompt,
    querySelector: (selector) => (selector === '.prompt' ? prompt : body)}};
}});
global.window = {{usageReportFilter: {{cube: {json.dumps(cube)}}}}};
global.document = {{
  documentElement: {{lang: words.lang}},
  createElement: (tag) => new Element(tag),
  querySelector: (selector) => (selector === '#usage-quota-data' ? dataNode
    : sections[selector.match(/data-quota-section="(\\w+)"/)[1]]),
}};
eval({json.dumps(REPORT_QUOTA_JS)});
const show = (from, to) => window.usageReportQuota.rebuild(
  {{bounds: {{from, to}}, isToday: from === to && to === words.today}});
const all = (node) => [node, ...node.children.flatMap(all)];
const texts = (name, className) => all(sections[name].body)
  .filter((node) => String(node.className).split(' ').includes(className))
  .map((node) => node.textContent);
const heading = (name) => sections[name].prompt.children[0].textContent;
const aside = () => sections.projects.prompt.children[1].textContent;
const rows = () => all(sections.projects.body).filter((node) => node.className === 'quota-name')
  .map((name, i) => [name.children[0].textContent, texts('projects', 'quota-spent')[i],
    texts('projects', 'quota-used')[i], texts('projects', 'quota-legend')[i]]);
const work = () => texts('conversations', 'work-title').map((title, i) => [
  title, texts('conversations', 'work-main')[i], texts('conversations', 'work-spent')[i],
  texts('conversations', 'work-also')[i]]);
const width = (row) => all(sections.projects.body)
  .filter((node) => node.className === 'quota-bar')[row].children.map((node) => node.style.width);

// The whole week: every point of quota has a project, so there is no separate range column.
show(words.monthAgo, words.today);
assert.equal(heading('projects'), text.quota_week_section);
assert.equal(aside(), text.quota_week_note);
assert.deepEqual(rows(), [
  ['Claude', undefined, '80%', 'app 60%site 20%'], ['Codex', undefined, '40%', 'app 30%site 10%']]);
assert.deepEqual(work(), [
  ['Build <it>', 'Claude', '60%', 'Codex\\u00a030%'],
  ['Fix the site', 'Claude', '20%', ''],
  [text.quota_conv_untitled, 'Codex', '10%', ''],
]);
assert.ok(texts('projects', 'quota-name')[0].includes(words.resets));

// Today only: the rest of the week stays in the bar, in grey before the colours.
show(words.today, words.today);
assert.equal(heading('projects'),
  text.quota_range_section.replace('{{when}}', text.quota_when_today));
assert.ok(aside().includes(text.quota_before_today) && aside().includes(text.quota_col_today));
assert.deepEqual(rows(), [
  ['Claude', '+20%', '80%', 'app 20%'], ['Codex', '+30%', '40%', 'app 30%']]);
assert.deepEqual([width(0), width(1)], [['60.00%', '20.00%'], ['10.00%', '30.00%']]);
assert.deepEqual(work(), [['Build <it>', 'Codex', '30%', 'Claude\\u00a020%']]);

// Yesterday only: today's use follows the colours.
show(words.yesterday, words.yesterday);
assert.ok(heading('projects').includes(words.yesterday.slice(5).replace('-', '/')));
assert.ok(aside().includes(text.quota_other_days));
assert.deepEqual(width(0), ['40.00%', '20.00%', '20.00%']);
assert.deepEqual(work().map((row) => row[0]),
  ['Build <it>', 'Fix the site', text.quota_conv_untitled]);

// Before the reset nothing is on record: the week still shows, the work does not.
show(words.beforeReset, words.beforeReset);
assert.equal(sections.conversations.hidden, true);
assert.equal(heading('projects'), text.quota_used_section);
assert.equal(aside(), text.quota_past_note);
assert.deepEqual(rows(), [['Claude', undefined, '80%', ''], ['Codex', undefined, '40%', '']]);
assert.deepEqual(width(0), ['80.00%']);
show(words.today, words.today);
assert.equal(sections.conversations.hidden, false);

// The parts add up to the total beside them, and a day under 1% never claims a whole percent.
const rounded = (spent, ...parts) => {{
  const quota = {{spent, parts: parts.map((pct) => ({{pct}}))}};
  window.usageReportQuota.roundParts(quota);
  return quota.parts.map((part) => part.shown);
}};
assert.deepEqual(rounded(22.1, 9.6, 5.7, 1.7, 5.1), [9, 6, 2, 5]);
assert.deepEqual(rounded(0.8, 0.5, 0.3), [0, 0]);

const projects = {json.dumps(PROJECTS)};
const titles = ['Build <it>', 'Fix the site'];
Object.values(sections).forEach((section) => all(section.body)
  .filter((node) => node.tagName === '#text').forEach((node) => {{
    const {{attributes}} = node.parentNode;
    if (projects.includes(node.textContent)) assert.equal(attributes['data-mask'], 'project');
    if (titles.includes(node.textContent)) assert.ok(attributes['data-mask-as'].includes('1'));
  }}));
"""
    path = tmp_path / f"quota-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=False, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


def test_a_quota_used_elsewhere_keeps_its_total_and_an_unused_one_stays_out() -> None:
    windows = {
        **WINDOWS,
        "muse": QuotaWindow(90.0, NOW + timedelta(days=3), WEEK),
        "antigravity:GEMINI MODELS": QuotaWindow(0.0, NOW + timedelta(days=3), WEEK),
    }

    usage = build_quota_usage(ENTRIES, windows, NOW, OWNERS, {}, {"app": 0, "site": 1})
    alone = build_quota_usage([], windows, NOW, OWNERS, {}, {})

    assert [quota["name"] for quota in usage["quotas"]] == ["Muse", "Claude", "Codex"]
    assert {row[2] for row in usage["rows"]} == {1, 2}
    assert alone["rows"] == [] and quota_data_node({"quota_usage": alone})
    assert "data-quota-section" in render_quota_sections({"cube": {}, "quota_usage": alone})
