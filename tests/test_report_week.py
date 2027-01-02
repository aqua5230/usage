from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from tests.test_html_report_snapshot import _full_report_data
from tests.test_report_filter_js import NODE, NODE_HARNESS
from ui.html_report import generate_html
from ui.report_scripts import REPORT_JS_TEMPLATE
from ui.report_share import spoken_tokens
from ui.report_week import REPORT_WEEK_JS, _week_labels, week_data_node
from ui.report_week_model import WEEK_MODEL_JS


def sample_week() -> dict[str, Any]:
    date = "2030-04-05"
    quotas = [
        {
            "name": "Primary",
            "agent": "claude-code",
            "started": "2030-03-30 18:00",
            "resets": "2030-04-06 18:00",
            "used_pct": 99,
        },
        {
            "name": "Fresh",
            "agent": "codex",
            "started": "2030-04-05 09:11",
            "resets": "2030-04-12 09:11",
            "used_pct": 6,
        },
        {
            "name": "Elsewhere",
            "agent": "muse",
            "started": "2030-04-02 18:00",
            "resets": "2030-04-09 18:00",
            "used_pct": 24,
        },
        {
            "name": "Unused",
            "agent": "antigravity",
            "started": "2030-04-02 18:00",
            "resets": "2030-04-09 18:00",
            "used_pct": 0,
        },
    ]
    return {
        "quota_usage": {
            "quotas": quotas,
            "rows": [[date, index, 0, value] for index, value in enumerate([30, 15, 10, 9, 8, 7])]
            + [["2030-04-01", 0, 0, 10], ["2030-04-02", 1, 0, 10]],
            "sessions": [[index, index % 3, 0] for index in range(6)],
            "conversations": [
                {"title": f"Private task {index}", "project_idx": index % 3, "date": "04/05"}
                for index in range(6)
            ],
        },
        "recent_hours": {
            "start": "2030-03-23",
            "covers_from": "2030-03-23",
            "now": date + " 14:22",
            "agents": [{"id": "codex", "name": "Codex", "hours": [[1000] * 24 for _ in range(14)]}],
        },
    }


def run_node(tmp_path: Path, script: str) -> None:
    path = tmp_path / "week.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_fixed_week_calculations(tmp_path: Path) -> None:
    script = """
const assert = require('node:assert/strict');
"""
    script += WEEK_MODEL_JS + "const data = " + json.dumps(sample_week()) + ";\n"
    script += """
const now = time(data.recent_hours.now);
const usage = data.quota_usage;
const projects = ['A', 'B', null];
let {quotas, best} = quotaWeek(usage, projects, now);
assert.equal(best.name, 'Unused');
assert.equal(quotas[0].left, 1);
assert.equal(quotas[0].bad, true);
const {slots, dates} = calendar(quotas, now);
const primary = quotas[0];
const resetSlot = slots.findIndex((start) => slotState(primary, start, now) === 'reset');
assert.equal(dateKey(slots[resetSlot]), '2030-04-06');
assert.equal(hm(slots[resetSlot]), '18:00');
assert.equal(dates.find((day) => dateKey(day.when) === '2030-04-06').index, 2);
assert.equal(slotState(primary, slots[1], now), 'wait');
const fresh = quotas.find((quota) => quota.name === 'Fresh');
assert.ok(fresh.early && !fresh.bad);
assert.equal(slotState(fresh, slots[1], now), 'maybe');
const other = quotas.find((quota) => quota.name === 'Elsewhere');
assert.equal(other.recorded, false);
assert.deepEqual(other.days, []);
assert.equal(sum(primary.days.map((day) => day.value)), primary.used);
assert.equal(sum(primary.parts.map((part) => part.value)), primary.used);
assert.ok(primary.parts.find((part) => part.id === -1).value > 0);
for (const day of primary.days) assert.equal(sum(day.parts.map((part) => part.value)), day.value);
for (const part of primary.parts) assert.equal(
  sum(primary.days.flatMap((day) => day.parts.filter((cell) => cell.id === part.id)
    .map((cell) => cell.value))), part.value,
);
usage.quotas[0].used_pct = 100;
({quotas} = quotaWeek(usage, projects, now));
assert.ok(slots.slice(0, resetSlot).every((start) => slotState(quotas[0], start, now) === 'wait'));
assert.equal(quotas[0].end, now);

const recent = data.recent_hours;
recent.agents[0].hours[13].fill(0, 15);
let summary = recentWeek(recent);
assert.ok(Math.abs(summary.difference) < 5);
assert.ok(summary.before < 7 * 24 * 1000);
assert.ok(summary.peak);
recent.covers_from = '2030-03-25';
assert.equal(recentWeek(recent).difference, null);
recent.covers_from = '2030-03-31';
assert.equal(recentWeek(recent), null);
recent.covers_from = null;
assert.equal(recentWeek(recent), null);
recent.covers_from = recent.start;
recent.agents[0].hours.slice(0, 7).forEach((row) => row.fill(0));
assert.equal(recentWeek(recent).difference, null);
assert.equal(recentWeek(null), null);
"""
    run_node(tmp_path, script)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_week_render_selection_reopen_and_mask(tmp_path: Path, lang: str) -> None:
    data = {**sample_week(), "cube": {"projects": ["Secret A", "Secret B", "unknown"]}}
    payload = week_data_node(data, lang, datetime(2030, 4, 5, 14, 22))
    script = (
        NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", "''")
        .replace("__REPORT_FILTER_JS__", "''")
        .replace(
            "this.style = {};", "this.style = {setProperty(name, value) { this[name] = value; }};"
        )
        .replace(
            "return {contains: (name) => this.className.split(/\\s+/).includes(name)};",
            r"""return {
                contains: (name) => this.className.split(/\s+/).includes(name),
                remove: (...names) => {
                    this.className = this.className.split(/\s+/)
                        .filter((name) => !names.includes(name)).join(' ');
                },
                add: (...names) => { this.className = [this.className, ...names].join(' '); },
                toggle: (name, value) =>
                    value ? this.classList.add(name) : this.classList.remove(name),
            };""",
        )
    )
    # Mirror the real DOM's properties that the filtering harness does not use.
    script += r"""
Object.defineProperty(Element.prototype, 'firstChild', {get() {return this.children[0];}});
Object.defineProperty(Element.prototype, 'title', {
  get() {return this.getAttribute('title');}, set(value) {this.setAttribute('title', value);},
});
Element.prototype.contains = function (child) {
  return child === this || this.descendants().includes(child);
};
Element.prototype.closest = () => null;
Element.prototype.focus = function () {document.activeElement = this;};
const baseMatches = Element.prototype.matches;
Element.prototype.matches = function (selector) {
  if (selector === '*') return true;
  if (selector === 'h1' || selector === 'h2') return this.tagName === selector;
  const attribute = /^\[(data-[\w-]+)(?:="([^"]+)")?\]$/.exec(selector);
  if (attribute) return this.getAttribute(attribute[1]) !== null
    && (!attribute[2] || this.getAttribute(attribute[1]) === attribute[2]);
  return baseMatches.call(this, selector);
};
const reportRoot = new Element('main');
const root = new Element('div');
const lead = new Element('div');
const shell = new Element('html');
const payload = new Element('script', '', __PAYLOAD__);
shell.append(reportRoot, payload);
reportRoot.append(lead, root);
const globalNodes = {
  '#usage-week-data': payload, '[data-week-content]': root, '[data-week-lead]': lead,
};
const document = {
  querySelector: (selector) => globalNodes[selector]?.parentNode ? globalNodes[selector] : null,
  querySelectorAll: (selector) => reportRoot.querySelectorAll(selector),
  documentElement: {lang: __LANG__},
  createElement: (tag) => new Element(tag),
  createElementNS: (_, tag) => new Element(tag),
};
let replayed = false;
const window = {matchMedia: () => ({matches: true})};
let watch;
const IntersectionObserver = class {
  constructor(callback) {watch = callback;}
  observe() {}
  disconnect() {replayed = true;}
};
Date.now = () => Date.parse('2031-01-01T00:00Z');
const render = () => eval(__SCRIPT__);
const labels = JSON.parse(payload.textContent).labels;
render();
assert.match(lead.textContent, /Primary.*1%/);
const boards = lead.querySelectorAll('svg');
assert.equal(boards.length, 2);
assert.ok(boards.every((board) => board.getAttribute('aria-label').startsWith('Primary ')));
assert.ok(lead.querySelector('.week-tip').textContent.includes('Primary'));
assert.equal(root.querySelectorAll('.week-column').length, 100);
assert.equal(root.querySelectorAll('.week-column.is-used').length, 99);
assert.equal(root.querySelectorAll('.week-quota-row').length, 4);
assert.equal(root.querySelectorAll('.week-job').length, 6);
assert.equal(root.querySelector('.week-more').children.length, 2);
assert.equal(root.querySelectorAll('.week-heat-cell, .week-heat-future').length, 168);
assert.ok(root.querySelector('.week-heat .is-peak') || root.querySelector('.is-peak'));
watch([{isIntersecting: true}]);
assert.equal(replayed, true);
assert.ok(!root.querySelector('.week-case').classList.contains('is-discharging'));
assert.equal(root.querySelector('.week-project-row').getAttribute('aria-pressed'), 'false');
root.querySelector('.week-project-row').fire('click');
assert.equal(root.querySelector('.week-project-row').getAttribute('aria-pressed'), 'true');
assert.ok(root.querySelectorAll('.week-column.hot').length > 0);
root.querySelector('.week-day').fire('click');
assert.equal(root.querySelector('.week-day').getAttribute('aria-pressed'), 'true');
const row = (name) => root.querySelectorAll('.week-quota-row')
  .find((item) => item.textContent.startsWith(name));
row('Elsewhere').fire('click');
assert.equal(root.querySelectorAll('.week-column.is-block').length, 24);
assert.equal(root.querySelectorAll('.week-day').length, 1);
assert.equal(root.querySelector('.week-projects').hidden, true);
assert.ok(root.querySelector('.week-gist').textContent.includes(labels.unrecorded));
row('Unused').fire('click');
assert.equal(root.querySelectorAll('.week-column.is-used').length, 0);
assert.equal(root.querySelector('.week-gist').textContent, labels.unused);
assert.equal(root.querySelector('.week-projects').hidden, true);
assert.ok(!root.textContent.includes('undefined'));
assert.ok(!root.textContent.includes('report_week_'));
render();
assert.equal(root.querySelectorAll('.week-race').length, 1);
assert.equal(root.querySelectorAll('.week-column').length, 100);
const shareDialog = null;
const shareConfig = {maskProject: 'Project {n}'};
const closeShareModal = () => {};
const stopSnakeAndRestore = () => {};
eval(__MASK__ + `
(async () => {
  const title = root.querySelector('[data-mask-as]');
  const original = title.textContent;
  await withShareableReport(true, async () => {
    assert.equal(document.querySelector('#usage-week-data'), null);
    assert.ok(!root.textContent.includes(original));
    assert.ok(!root.textContent.includes('Secret A'));
    assert.equal(title.title, title.textContent);
  });
  assert.equal(title.textContent, original);
  assert.equal(title.title, original);
  assert.ok(document.querySelector('#usage-week-data'));

  const originalPayload = JSON.parse(payload.textContent);
  const change = (changes, singleton = false) => {
    const updated = structuredClone(originalPayload);
    if (singleton) {
      updated.usage.quotas = updated.usage.quotas.slice(0, 1);
      updated.usage.rows = updated.usage.rows.filter((row) => row[2] === 0);
    }
    Object.assign(updated.usage.quotas[0], changes);
    payload.textContent = JSON.stringify(updated);
    render();
  };
  change({used_pct: 100}, true);
  assert.equal(root.querySelector('.week-battery').querySelector('h2').textContent,
    labels.exhausted_plain.replace('{quota}', 'Primary'));
  assert.equal(root.querySelector('.week-quota-row').tagName, 'div');
  assert.equal(root.querySelector('.week-race').querySelector('p'), null);
  assert.ok(!lead.textContent.includes('Fresh'));
  change({used_pct: 73, started: '2030-04-03 08:00'}, true);
  assert.match(lead.textContent, /Primary/);
  assert.ok(lead.querySelector('.week-warn'));
  assert.ok(!lead.textContent.includes('27%'));
  change({used_pct: 1});
  assert.equal(lead.querySelector('h1').textContent, labels.none_early);
  assert.match(root.querySelector('.week-quota-row.is-chosen').textContent, /^Elsewhere/);
  change({used_pct: 1}, true);
  assert.equal(lead.querySelector('h1').textContent, labels.all_ok);
  const quotaState = () => root.querySelector('.week-state').textContent;
  // Nearly gone within hours of a reset is a warning, not "too soon to tell".
  change({used_pct: 95, started: '2030-04-05 09:11', resets: '2030-04-12 09:11'}, true);
  assert.ok(lead.querySelector('.week-warn'));
  assert.notEqual(quotaState(), labels.fresh);
  change({used_pct: 30, started: '2030-04-05 09:11', resets: '2030-04-12 09:11'}, true);
  assert.equal(quotaState(), labels.fresh);
  change({used_pct: 100, started: '2030-03-29 14:40', resets: '2030-04-05 14:40'}, true);
  assert.equal(quotaState(), labels.waiting.replace('{wait}', '1'));

  const many = structuredClone(originalPayload);
  for (let index = 6; index < 20; index += 1) {
    many.usage.conversations.push({title: 'Task ' + index, project_idx: 0, date: '04/05'});
    many.usage.sessions.push([index, 0, 0]);
    many.usage.rows.push(['2030-04-05', index, 0, 3]);
  }
  payload.textContent = JSON.stringify(many);
  render();
  assert.equal(root.querySelectorAll('.week-job').length, 10);
  const scales = root.querySelectorAll('.week-compare-bar').map((bar) => bar.style['--squares']);
  assert.equal(scales.length, 2);
  assert.equal(scales[0], scales[1]);
})();
`);
"""
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    stop = REPORT_JS_TEMPLATE.index("async function downloadHtml", start)
    run_node(
        tmp_path,
        script.replace("__PAYLOAD__", json.dumps(payload.split(">", 1)[1].split("<", 1)[0]))
        .replace("__LANG__", json.dumps(lang))
        .replace("__SCRIPT__", json.dumps(REPORT_WEEK_JS))
        .replace("__MASK__", json.dumps(REPORT_JS_TEMPLATE[start:stop])),
    )


def test_details_stay_inside_the_fold_and_use_frozen_week_data() -> None:
    data = _full_report_data()
    page = generate_html(data, language="en", default_range="last7")
    assert '<details class="week-details" open>' in page
    assert 'id="usage-week-data"' not in page
    data.update(sample_week())
    page = generate_html(data, language="en", default_range="last7")
    assert '<details class="week-details">' in page
    assert 'data-default-range="last7"' in page
    assert 'id="usage-week-data"' in page
    assert "2030-04-05 14:22" in page
    fold = page.split('<details class="week-details">', 1)[1]
    positions = [
        fold.index(value)
        for value in (
            'class="date-filter"',
            "summary-band",
            "Usage details",
            "trend-section",
            "tools-section",
            "project-section",
            "session-fold",
            "report-appendix",
        )
    ]
    assert positions == sorted(positions)
    assert "innerHTML" not in REPORT_WEEK_JS
    assert "canvas" not in REPORT_WEEK_JS
    assert "beforeprint" in page and "afterprint" in page


@pytest.mark.parametrize(
    ("lang", "expected"),
    [("zh-TW", "49 億"), ("zh-CN", "49 亿"), ("ja", "49億"), ("ko", "49억"), ("en", "4.9B")],
)
def test_reader_token_units(lang: str, expected: str) -> None:
    assert spoken_tokens(4_900_000_000, lang) == expected
    assert all(
        value and not value.startswith("report_week_") for value in _week_labels(lang).values()
    )
