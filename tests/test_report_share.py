from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.test_report_filter_js import NODE_HARNESS
from ui import html_report
from ui.report_daily_chart import REPORT_DAILY_CHART_JS
from ui.report_filter import REPORT_FILTER_JS
from ui.report_share import REPORT_SHARE_JS, _picture_tokens, render_share_dialog

NODE = shutil.which("node")
LANGUAGES = ["zh-TW", "en", "zh-CN", "ja", "ko"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_window_offers_a_picture_first_and_hides_names_by_default(lang: str) -> None:
    dialog = render_share_dialog(lang)

    assert "data-share-file-mask checked" in dialog
    kinds = ["png", "copy", "html", "csv"]
    positions = [dialog.index(f'data-share-file="{kind}"') for kind in kinds]
    assert positions == sorted(positions)
    assert positions[1] < dialog.index('class="share-or"') < dialog.index("data-share-file-mask")
    assert dialog.index("data-share-file-mask") < positions[2]
    assert "data-share-preview" in dialog and "report_share" not in dialog


@pytest.mark.parametrize(
    ("lang", "tokens", "expected"),
    [
        ("en", 999_499_999, ("999", "M")),
        ("en", 999_500_000, ("1", "B")),
        ("en", 999_500, ("1", "M")),
        ("zh-TW", 99_994_999, ("9,999", "萬")),
        ("zh-TW", 99_995_000, ("1", "億")),
    ],
)
def test_a_total_that_rounds_up_moves_to_the_next_unit(
    lang: str, tokens: int, expected: tuple[str, str]
) -> None:
    assert _picture_tokens(tokens, lang) == expected


def _annual_data(tokens: dict[str, int], streak: int, *, peak: bool = True) -> dict[str, Any]:
    end = date(2026, 5, 20)
    start = end - timedelta(days=53 * 7 - 4)
    return {
        "wrapped": {
            "total_tokens": sum(tokens.values()),
            "agent_tokens": tokens,
            "top_project": "Secret project",
        },
        "contribution": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "active_days": max(50, streak),
            "current_streak": streak,
            "weeks": [
                [
                    {"date": (start + timedelta(days=col * 7 + row)).isoformat(), "level": row % 5}
                    for row in range(7)
                ]
                for col in range(53)
            ],
        },
        "persona": {"hour_histogram": [0] * 23 + [5]} if peak else None,
    }


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize(
    ("lang", "hero", "small", "streak", "active", "other"),
    [
        (
            "zh-TW",
            ["501", "億"],
            ["8,300", "萬"],
            "252 天沒斷過，深夜用最兇",
            "這一年有 50 天在用",
            "其他",
        ),
        (
            "en",
            ["50.1", "B"],
            ["83", "M"],
            "252 days in a row, busiest late at night",
            "50 days with AI",
            "Other",
        ),
        (
            "zh-CN",
            ["501", "亿"],
            ["8,300", "万"],
            "252 天没断过，深夜用得最猛",
            "这一年有 50 天在用",
            "其他",
        ),
        (
            "ja",
            ["501", "億"],
            ["8,300", "万"],
            "252日連続、深夜がいちばん多い",
            "この1年で50日使用",
            "その他",
        ),
        (
            "ko",
            ["501", "억"],
            ["8,300", "만"],
            "252일 연속, 심야에 가장 많이 사용",
            "1년 중 50일 사용",
            "기타",
        ),
    ],
)
def test_picture_draws_only_annual_usage(
    tmp_path: Path,
    lang: str,
    hero: list[str],
    small: list[str],
    streak: str,
    active: str,
    other: str,
) -> None:
    cases = {
        "many": _annual_data(
            {
                "claude-code": 20_000_000_000,
                "antigravity": 10_000_000_000,
                "codex": 9_000_000_000,
                "grok": 80_000_000,
                "muse": 20_000_000,
                "unknown": 11_000_000_000,
            },
            252,
        ),
        "one": _annual_data({"codex": 83_000_000}, 3, peak=False),
        "legacy": _annual_data({"claude-code": 50}, 3),
        "unknown": _annual_data({"unknown": 1_000}, 3),
        "tiny": _annual_data({"claude-code": 997, "muse": 1, "grok": 1, "unknown": 1}, 370),
        "noData": {},
    }
    cases["legacy"]["wrapped"]["total_tokens"] = 101
    configs = {
        key: json.loads(html_report._share_config_json(lang, data, interactive=True))
        for key, data in cases.items()
    }
    expected = dict(hero=hero, small=small, streak=streak, active=active, other=other)
    script = (
        NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS))
        .replace("__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS))
    )
    script += f"""
const configs = {json.dumps(configs)};
const expected = {json.dumps(expected)};
const REPORT_SHARE_JS = {json.dumps(REPORT_SHARE_JS)};
"""
    script += r"""
const cube = {
  dates: ['2026-05-19', '2026-05-20'],
  agents: [{id: 'codex', name: 'Codex'}],
  models: [{name: 'test', cost_known: true}],
  projects: ['Secret project', 'Second secret project'],
  rows: [[0, 0, 0, 0, 600, 0, 0, 0, 0, 1], [1, 0, 0, 1, 700, 0, 0, 0, 0, 1]],
};
const env = run(makeEnvironment(cube, {}, false, [], true));
const preview = new Element('div');
const reportQuery = document.querySelector;
document.querySelector = (selector) =>
  selector === '[data-share-preview]' ? preview : reportQuery(selector);
window.addEventListener = () => {};
Object.defineProperty(Element.prototype, 'innerHTML', {
  set() { throw new Error('The share picture must be built with DOM nodes'); }
});
function draw(config) {
  Object.assign(shareConfig, config);
  eval(REPORT_SHARE_JS);
  return window.usageReportShare.draw();
}
const content = (card, selector) => card.querySelector(selector).textContent;
const hero = (card) => card.querySelector('.picture-hero').children.map((item) => item.textContent);
const grid = (card) => card.querySelector('.picture-grid').children;
const legend = (card) => card.querySelector('.picture-legend').children.map((item) => [
  item.children[1].textContent, item.querySelector('b').textContent,
  item.querySelector('i').style.background,
]);
const serialize = (node) => [
  node.tagName, node.className, node.textContent, node.style, node.children.map(serialize)
];

const many = draw(configs.many);
assert.equal(many.className, 'share-picture');
assert.deepEqual(hero(many), expected.hero);
assert.equal(content(many, '.picture-activity'), expected.streak);
assert.equal(grid(many).length, 36 * 7 - 3);
assert.deepEqual(grid(many).slice(-4).map((item) => item.className),
  ['picture-level-0', 'picture-level-1', 'picture-level-2', 'picture-level-3']);
assert.deepEqual(legend(many), [
  ['Claude Code', '40%', '#ec8b49'],
  ['Antigravity', '20%', '#92bfdb'],
  ['Codex', '18%', '#879a39'],
  [expected.other, '22%', '#6f6e69'],
]);
const footer = many.querySelector('footer');
assert.equal(footer.textContent.replace(content(many, 'small'), ''), 'getusage.app');
assert.match(content(many, 'small'), /^2025\/05–2026\/05/);
assert.equal(content(draw(configs.noData), 'small'), '');
assert.doesNotMatch(many.textContent, /Secret|unknown/);

window.usageReportFilter.applyBounds({from: '2026-05-19', to: '2026-05-19'});
assert.match(env.narrativeNode.textContent, /Secret project/);
const before = serialize(window.usageReportShare.draw());
env.fromInput.value = '2026-05-20';
env.toInput.value = '2026-05-20';
env.fromInput.fire('change');
assert.match(env.narrativeNode.textContent, /Second secret project/);
assert.deepEqual(serialize(window.usageReportShare.draw()), before);
assert.doesNotMatch(window.usageReportShare.draw().textContent, /secret project/i);

const one = draw(configs.one);
assert.deepEqual(hero(one), expected.small);
assert.equal(content(one, '.picture-activity'), expected.active);
assert.equal(grid(one).length, 26 * 7 - 3);
assert.deepEqual(legend(one), [['Codex', '100%', '#879a39']]);
assert.equal(one.querySelector('.picture-bar').children[0].style.flexGrow, 1);

const legacy = draw(configs.legacy);
assert.deepEqual(legend(legacy), [
  ['Claude Code', '50%', '#ec8b49'], [expected.other, '50%', '#6f6e69'],
]);

const tiny = draw(configs.tiny);
assert.equal(grid(tiny).length, 53 * 7 - 3);
assert.deepEqual(legend(tiny), [
  ['Claude Code', '100%', '#ec8b49'],
  ['Grok', '<1%', '#ce5d97'],
  ['Muse', '<1%', '#d0a215'],
  [expected.other, '<1%', '#6f6e69'],
]);
for (const config of [configs.unknown, configs.noData]) {
  const card = draw(config);
  assert.equal(card.querySelector('.picture-bar'), null);
  assert.equal(card.querySelector('.picture-legend'), null);
}
assert.deepEqual(hero(draw(configs.noData)), ['0']);
"""
    path = tmp_path / f"share-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=False, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr


def test_html_download_discloses_contents_for_both_checkbox_states() -> None:
    from ui.report_share import render_share_dialog

    html = render_share_dialog("en")
    assert "Opens in any browser, fixed to the dates you picked" in html
    assert "Includes every date, with project and task names" in html
