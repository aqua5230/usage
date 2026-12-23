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
    assert "<span data-mask>a&lt;b</span> used the most." in lead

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
  createElement: (tag) => new Element(tag),
  querySelector: (selector) => (selector === '#usage-quota-data' ? dataNode
    : sections[selector.match(/data-quota-section="(\\w+)"/)[1]]),
}};
eval({json.dumps(REPORT_QUOTA_JS)});
const show = (from, to) => window.usageReportQuota.rebuild(
  {{bounds: {{from, to}}, isToday: from === to && to === words.today}});
const all = (node) => [node, ...node.children.flatMap(all)];
const heads = (name) => all(sections[name].body)
  .filter((node) => node.className === 'quota-split-head').map((node) => node.textContent);
const approx = (value) => text.quota_approx.replace('{{value}}', value);
const used = (value) => text.quota_used.replace('{{pct}}', value);

show(words.monthAgo, words.today);
assert.ok(sections.projects.prompt.textContent.includes(
  text.quota_projects_section.replace('{{when}}', text.quota_when_week)));
assert.deepEqual(heads('projects'), [`Claude${{used(80)}}`, `Codex${{used(40)}}`]);
assert.ok(sections.projects.body.textContent.includes(text.quota_week_note));
assert.deepEqual(heads('conversations'), [
  `Build <it>Claude ${{approx(60)}}`,
  `Fix the siteClaude ${{approx(20)}}`,
  `siteCodex ${{approx(10)}}`,
]);
assert.ok(sections.conversations.body.textContent.includes(
  text.quota_conv_also.replace('{{quotas}}', `Codex ${{approx(30)}}`)));

show(words.today, words.today);
assert.ok(sections.projects.prompt.textContent.includes(text.quota_when_today));
assert.deepEqual(heads('projects'),
  [`Codex${{approx(30)}} · ${{used(40)}}`, `Claude${{approx(20)}} · ${{used(80)}}`]);
assert.deepEqual(heads('conversations'), [`Build <it>Codex ${{approx(30)}}`]);
assert.ok(!sections.projects.body.textContent.includes(text.quota_week_note));

show(words.yesterday, words.yesterday);
const yesterday = words.yesterday.slice(5).replace('-', '/');
assert.ok(sections.projects.prompt.textContent.includes(yesterday));
assert.deepEqual(heads('conversations'), [
  `Build <it>Claude ${{approx(40)}}`,
  `Fix the siteClaude ${{approx(20)}}`,
  `siteCodex ${{approx(10)}}`,
]);

show(words.beforeReset, words.beforeReset);
assert.equal(sections.conversations.hidden, true);
assert.ok(sections.projects.body.textContent.startsWith(text.quota_none));
assert.equal(heads('projects').length, 0);
show(words.today, words.today);
assert.equal(sections.conversations.hidden, false);

const names = [...{json.dumps(PROJECTS)}, 'Build <it>', 'Fix the site'];
Object.values(sections).forEach((section) => all(section.body)
  .filter((node) => node.tagName === '#text' && names.includes(node.textContent))
  .forEach((node) => assert.ok('data-mask' in node.parentNode.attributes, node.textContent)));
"""
    path = tmp_path / f"quota-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=False, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr
