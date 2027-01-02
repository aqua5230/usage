from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ui.report_scripts import REPORT_JS_TEMPLATE


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_project_mask_covers_accessibility_attributes_and_restores_them(tmp_path: Path) -> None:
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadHtml", start)
    script = r"""
const assert = require('node:assert/strict');
const make = (text, other = false, attributes = {}) => ({
  textContent: text,
  attributes,
  getAttribute: (name) => attributes[name] ?? null,
  setAttribute: (name, value) => { attributes[name] = value; },
  closest: (selector) => selector === '[data-project-other]' && other ? {} : null,
});
const names = [make(' alpha '), make('Other projects', true), make('beta[.]')];
const legend = [make('alpha'), make('Other projects', true), make('beta[.]')];
const toggle = make('', false, {
  'aria-label': 'Expand alpha; alpha / beta[.]',
  'aria-description': 'Details for beta[.]',
  title: 'alpha and beta[.]',
  alt: 'alpha logo',
  class: 'alpha',
  id: 'beta',
  'data-project-name': 'alpha',
});
const untouched = make('', false, {title: 'Other projects betaX'});
const originalAttributes = {...toggle.attributes};
const assertMasked = () => {
  assert.deepEqual(toggle.attributes, {
    ...originalAttributes,
    'aria-label': 'Expand Project 1; Project 1 / Project 2',
    'aria-description': 'Details for Project 2',
    title: 'Project 1 and Project 2',
    alt: 'Project 1 logo',
  });
  assert.deepEqual(untouched.attributes, {title: 'Other projects betaX'});
};
const document = {
  querySelectorAll: (selector) => selector === '.project-section .rank-line .name'
    ? names : selector === '.project-section .lg-name' ? legend : [],
  querySelector: () => null,
};
const reportRoot = {querySelectorAll: () => [toggle, untouched]};
const shareConfig = {maskProject: 'Project {n}'};
const shareDialog = {open: true, shown: 0, showModal() { this.open = true; this.shown += 1; }};
function closeShareModal() { shareDialog.open = false; }
function stopSnakeAndRestore() {}
eval(__FUNCTION__);
(async () => {
  const expected = ['Project 1', 'Other projects', 'Project 2'];
  await withShareableReport(true, async () => {
    assert.deepEqual(names.map((el) => el.textContent), expected);
    assert.deepEqual(legend.map((el) => el.textContent), expected);
    assertMasked();
  });
  assert.deepEqual(names.map((el) => el.textContent), [' alpha ', 'Other projects', 'beta[.]']);
  assert.deepEqual(toggle.attributes, originalAttributes);
  await withShareableReport(false, async () => {
    assert.deepEqual(toggle.attributes, originalAttributes);
  });
  await assert.rejects(withShareableReport(true, async () => {
    assertMasked();
    throw new Error('export failed');
  }), /export failed/);
  assert.deepEqual(legend.map((el) => el.textContent), ['alpha', 'Other projects', 'beta[.]']);
  assert.deepEqual(toggle.attributes, originalAttributes);
  // The window comes back after every export, and stays closed if it was closed.
  assert.equal(shareDialog.shown, 3);
  shareDialog.open = false;
  await withShareableReport(true, async () => {});
  assert.equal(shareDialog.shown, 3);
})();
""".replace("__FUNCTION__", json.dumps(REPORT_JS_TEMPLATE[start:end]))
    script_path = tmp_path / "mask.cjs"
    script_path.write_text(script, encoding="utf-8")
    subprocess.run(
        [shutil.which("node") or "node", str(script_path)], check=True, capture_output=True
    )


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_project_mask_leaves_dates_and_longer_words_alone(tmp_path: Path) -> None:
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadHtml", start)
    script = r"""
const assert = require('node:assert/strict');
const make = (text, attributes = {}, children = []) => ({
  textContent: text,
  attributes,
  getAttribute: (name) => attributes[name] ?? null,
  setAttribute: (name, value) => { attributes[name] = value; },
  closest: () => null,
  contains(el) { return el === this || children.includes(el); },
});
const names = [make('2'), make('app'), make('寵物')];
const row = make('', {'aria-label': 'Expand 2'}, [names[0]]);
const others = ['2025-12-21 · 0 tokens', '255,700', '02:00 2', 'apple app', '開寵物的頁面']
  .map((title) => make('', {title}));
const document = {
  querySelectorAll: (selector) => selector === '.project-section .rank-line .name' ? names : [],
  querySelector: () => null,
};
const reportRoot = {querySelectorAll: () => [row, ...others]};
const shareConfig = {maskProject: 'Project {n}'};
const shareDialog = null;
function closeShareModal() {}
function stopSnakeAndRestore() {}
eval(__FUNCTION__);
withShareableReport(true, async () => {
  assert.equal(row.attributes['aria-label'], 'Expand Project 1');
  assert.deepEqual(others.map((el) => el.attributes.title),
    ['2025-12-21 · 0 tokens', '255,700', '02:00 2', 'apple Project 2', '開Project 3的頁面']);
}).catch((error) => { console.error(error); process.exit(1); });
""".replace("__FUNCTION__", json.dumps(REPORT_JS_TEMPLATE[start:end]))
    script_path = tmp_path / "mask-short.cjs"
    script_path.write_text(script, encoding="utf-8")
    subprocess.run(
        [shutil.which("node") or "node", str(script_path)], check=True, capture_output=True
    )


def test_session_title_and_project_mask_removes_private_names_and_json_nodes(
    tmp_path: Path,
) -> None:
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadHtml", start)
    script = r"""
const assert = require('node:assert/strict');
const make = (tag, text, attributes = {}, classes = []) => {
  const node = {
    tagName: tag,
    textContent: text,
    attributes: {...attributes},
    classList: {contains: (name) => classes.includes(name)},
    parentNode: null,
    nextSibling: null,
    getAttribute: (name) => (name in node.attributes ? node.attributes[name] : null),
    setAttribute: (name, value) => { node.attributes[name] = String(value); },
    closest: () => null,
    remove() {
      const idx = node.parentNode.children.indexOf(node);
      if (idx >= 0) node.parentNode.children.splice(idx, 1);
      node.nextSibling = node.parentNode.children[idx] || null;
    },
  };
  return node;
};
const titledEl = make(
  'strong', 'Secret-Session-Title', {title: 'Secret-Session-Title'}, ['session-title']
);
const untitledProj = make('span', 'Secret-Project-Two', {}, ['name']);
const metaProj = make('span', 'Secret-Project-One', {}, ['name']);
const sessionJson = make(
  'script', JSON.stringify([{title: 'Secret-Session-Title', project_idx: 0}])
);
const body = {children: [titledEl, untitledProj, metaProj, sessionJson]};
[titledEl, untitledProj, metaProj, sessionJson].forEach((n, idx, arr) => {
  n.parentNode = body;
  n.nextSibling = arr[idx + 1] || null;
});
body.insertBefore = (el, ref) => {
  const idx = ref ? body.children.indexOf(ref) : body.children.length;
  body.children.splice(idx < 0 ? body.children.length : idx, 0, el);
};
const document = {
  querySelectorAll: (selector) => {
    if (selector === '.session-section .name') return [metaProj, untitledProj];
    if (selector === '[data-mask]') return [titledEl];
    return [];
  },
  querySelector: (selector) => (selector === '#usage-session-data' ? sessionJson : null),
};
const reportRoot = {querySelectorAll: () => [titledEl, untitledProj, metaProj]};
const shareConfig = {maskProject: 'Project {n}'};
const shareDialog = {open: true, shown: 0, showModal() { this.open = true; this.shown += 1; }};
function closeShareModal() { shareDialog.open = false; }
function stopSnakeAndRestore() {}
eval(__FUNCTION__);
(async () => {
  await withShareableReport(true, async () => {
    assert.equal(titledEl.textContent, '—');
    assert.equal(titledEl.getAttribute('title'), '—');
    assert.equal(metaProj.textContent, 'Project 1');
    assert.equal(untitledProj.textContent, 'Project 2');
    const serialized = JSON.stringify(
      body.children.map((c) => ({t: c.textContent, a: c.attributes}))
    );
    assert.equal(serialized.includes('Secret-Session-Title'), false);
    assert.equal(serialized.includes('Secret-Project-One'), false);
    assert.equal(serialized.includes('Secret-Project-Two'), false);
  });
  assert.equal(titledEl.textContent, 'Secret-Session-Title');
  assert.equal(titledEl.getAttribute('title'), 'Secret-Session-Title');
  assert.equal(metaProj.textContent, 'Secret-Project-One');
  assert.equal(untitledProj.textContent, 'Secret-Project-Two');
  assert.ok(body.children.includes(sessionJson));
})();
""".replace("__FUNCTION__", json.dumps(REPORT_JS_TEMPLATE[start:end]))
    script_path = tmp_path / "session-mask.cjs"
    script_path.write_text(script, encoding="utf-8")
    subprocess.run(
        [shutil.which("node") or "node", str(script_path)], check=True, capture_output=True
    )


@pytest.mark.parametrize("masked", [True, False])
@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is unavailable")
def test_download_html_removes_picture_paths_and_assets(tmp_path: Path, masked: bool) -> None:
    from ui.report_picture import PictureOption, render_picture_picker
    from ui.report_share import render_share_dialog

    uri = "file:///Users/private-user/.usage-reports/share-pictures/hash"
    thumb = "data:image/webp;base64,TEST_THUMBNAIL"
    picker = render_picture_picker("en", uri, (PictureOption("matrix", "matrix", thumb),), "matrix")
    dialog = render_share_dialog("en", picker).replace(
        "</dialog>", f'<script src="{uri}/matrix.js"></script></dialog>'
    )
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadCsv", start)
    script = r"""
const assert = require('node:assert/strict');
const window = {};
const markup = __DIALOG__;
const shareTrigger = '<button data-share-open>Share</button>';
const children = [];
const parent = {insertBefore(node, next) {
  children.splice(next ? children.indexOf(next) : children.length, 0, node);
}};
function make(html) {
  return {html, parentNode: parent,
    get nextSibling() { return children[children.indexOf(this) + 1] || null; },
    remove() { children.splice(children.indexOf(this), 1); }};
}
const shareDialog = Object.assign(make(markup), {open: true, showModal() { this.open = true; }});
const preview = make('<div class="year-thumbs"><img src="BANNER_THUMBNAIL"></div>');
const bannerButton = make('<button data-share-open>Make a share image</button>');
const bannerText = make('<p>Your year in tokens</p>');
const original = [make(shareTrigger), shareDialog, bannerText, preview, bannerButton];
children.push(...original);
const controls = new Map(Object.entries({
  '.date-filter': [make('<div class="date-filter">Choose a date</div>')],
  '.daily-chart-toggle': [make('<div class="daily-chart-toggle">Change chart mode</div>')],
  '.project-model-detail': [
    make('<div class="project-model-detail">Expanded project details</div>'),
  ],
  '.project-section [data-project-index]': [make('<div>Project row</div>')],
  '[data-week-control]': [make('<button>Switch quota</button>')],
  '[data-week-hint]': [make('<p>Pick a row</p>')],
}));
const arrow = {html: '<span class="arrow">▾</span>', remove() { this.html = ''; }};
const row = controls.get('.project-section [data-project-index]')[0];
row.attrs = {'data-project-index': '1', 'tabindex': '0', 'aria-expanded': 'true',
  'aria-label': 'Collapse Project 1', 'role': 'button'};
row.removeAttribute = (name) => { delete row.attrs[name]; };
Object.defineProperty(row, 'html', {get: () => '<div '
  + Object.entries(row.attrs).map(([name, value]) => `${name}="${value}"`).join(' ')
  + '>' + arrow.html + 'Project row</div>'});
const clonedControls = [...controls.values()].flat();
for (const control of clonedControls) {
  control.style = {};
  control.remove = () => clonedControls.splice(clonedControls.indexOf(control), 1);
}
const quotaControl = controls.get('[data-week-control]')[0];
quotaControl.removeAttribute = () => {};
Object.defineProperty(quotaControl, 'html', {get: () =>
  `<button${quotaControl.disabled ? ' disabled' : ''}>Switch quota</button>`});
controls.set('.project-section .arrow', [arrow]);
const document = {
  querySelectorAll: (selector) =>
    selector === '[data-share-dialog], [data-share-open], .year-thumbs'
    ? [original[0], shareDialog, preview, bannerButton] : [],
  querySelector: () => null,
  documentElement: {cloneNode: () => ({
    querySelectorAll: (selectors) =>
      selectors.split(',').flatMap((s) => controls.get(s.trim()) || []),
    get outerHTML() {
      const body = [...children, ...clonedControls].map(node => node.html).join('');
      return '<html><body>' + body + '</body></html>';
    },
  })},
};
const reportRoot = {querySelectorAll: () => []};
function closeShareModal() { shareDialog.open = false; }
function stopSnakeAndRestore() {}
function buildShareFilename() { return 'report.html'; }
let exported;
function downloadBlob(blob) { exported = blob; }
__FUNCTION__
(async () => {
  await downloadHtml(__MASKED__);
  const html = await exported.text();
  assert.doesNotMatch(html, /file:\/\/\/|private-user|TEST_THUMBNAIL/);
  assert.doesNotMatch(html, /data-picture-uri|data-panel|matrix|data-share-open/);
  assert.doesNotMatch(html, /BANNER_THUMBNAIL|year-thumbs|Make a share image/);
  if (__MASKED__) {
    assert.doesNotMatch(html, /date-filter|daily-chart-toggle|project-model-detail/);
    assert.doesNotMatch(html, /data-project-index|tabindex|aria-expanded|aria-label/);
    assert.doesNotMatch(html, /role="button"|▾/);
    assert.match(html, /Project row/);
    assert.match(html, /<button disabled>Switch quota<\/button>/);
    assert.doesNotMatch(html, /Pick a row/);
  } else {
    assert.match(html, /Expanded project details/);
    assert.match(html, /<button>Switch quota<\/button>/);
    assert.match(html, /Pick a row/);
    assert.match(html, /tabindex="0"/);
  }
  assert.match(html, /Your year in tokens/);
  assert.deepEqual(children, original);
  assert.equal(shareDialog.open, true);
})().catch(error => { console.error(error); process.exitCode = 1; });
"""
    script = (
        script.replace("__DIALOG__", json.dumps(dialog))
        .replace("__FUNCTION__", REPORT_JS_TEMPLATE[start:end])
        .replace("__MASKED__", json.dumps(masked))
    )
    path = tmp_path / "share-copy.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [shutil.which("node") or "node", str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
