from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_report_filter_js import NODE_HARNESS
from ui import html_report
from ui.report_share import REPORT_SHARE_JS, render_share_dialog

NODE = shutil.which("node")
LANGUAGES = ["zh-TW", "en", "zh-CN", "ja", "ko"]


@pytest.mark.parametrize("lang", LANGUAGES)
def test_window_offers_a_picture_first_and_hides_names_by_default(lang: str) -> None:
    dialog = render_share_dialog(lang)

    assert "data-share-file-mask checked" in dialog
    kinds = ["png", "copy", "html", "csv"]
    positions = [dialog.index(f'data-share-file="{kind}"') for kind in kinds]
    assert positions == sorted(positions)
    assert "data-share-preview" in dialog and "report_share" not in dialog


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", LANGUAGES)
def test_picture_numbers_hidden_names_and_leaves_out_hidden_work(tmp_path: Path, lang: str) -> None:
    config = json.loads(html_report._share_config_json(lang, interactive=True))
    script = (
        NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", '""')
        .replace("__REPORT_FILTER_JS__", '""')
    )
    script += f"""
global.shareConfig = {json.dumps(config)};
const quota = shareConfig.quota;
const all = (node) => [node, ...node.children.flatMap(all)];
const el = (tag, name, ...children) => {{
  const node = new Element(tag, name); node.append(...children); return node;
}};
const narrative = {{cloneNode: () => {{
  const name = new Element('span', '', 'Secret-One');
  const text = {{textContent: '', querySelectorAll: () => [name]}};
  Object.defineProperty(text, 'textContent', {{get: () => `Most: ${{name.textContent}}`}});
  return text;
}}}};
global.document = {{
  createElement: (tag) => new Element(tag),
  querySelector: (selector) => (selector === '[data-share-preview]' ? new Element('div')
    : selector.includes('.narrative') ? narrative : null),
  querySelectorAll: () => [],
}};
global.shareFileMask = null;
global.shareDialog = null;
const names = ['Secret-One', 'Secret-Two'];
global.window = {{addEventListener: () => {{}}, usageReportQuota: {{
  current: {{
    range: {{hasUse: true, wholeWeek: true, when: quota.quota_when_week}},
    quotas: [{{name: 'Claude', used_pct: 80,
      parts: [{{project: 1, pct: 50}}, {{project: 0, pct: 30}}]}}],
    conversations: [{{title: 'Secret-Title', project_idx: 1, shares: new Map([[0, 50]])}}],
  }},
  projectName: (index) => names[index], projectColor: () => 'red',
  percent: (value) => `${{value}}%`,
  sorted: (map) => [...map], dot: () => new Element('i'), quotaBar: () => new Element('div'),
  quotaLegend: (item, label) => el('div', 'quota-legend',
    ...item.parts.map((part) => new Element('span', '', label(part.project)))),
}}}};
eval({json.dumps(REPORT_SHARE_JS)});
const number = (n) => shareConfig.sharePicture.mask_project.replace('{{n}}', n);

const hidden = window.usageReportShare.draw(true);
assert.ok(!hidden.textContent.includes('Secret'), hidden.textContent);
assert.ok(hidden.textContent.includes(`Most: ${{number(1)}}`));
// The same project keeps its number wherever it appears.
assert.deepEqual(all(hidden).find((node) => node.className === 'quota-legend')
  .children.map((node) => node.textContent), [number(2), number(1)]);
assert.equal(all(hidden).some((node) => node.className === 'picture-work'), false);

const shown = window.usageReportShare.draw(false).textContent;
['Secret-One', 'Secret-Two', 'Secret-Title', '80%', '50%']
  .forEach((word) => assert.ok(shown.includes(word), word));
"""
    path = tmp_path / f"share-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=False, capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr
