from __future__ import annotations

import shutil
import subprocess
from dataclasses import replace
from itertools import product
from pathlib import Path

import pytest

from menubar.state import _empty_state, _format_percent, popover_dimensions
from panels import get_panel
from panels.catalog import PANEL_SPECS, PanelSpec
from panels.payload import _row_payload


@pytest.mark.parametrize("value", [0.0, 18.5, 100.0, 18.25, 18.75, 99.99])
def test_compact_percent_matches_python(value: float) -> None:
    row = replace(_empty_state().claude_session, percent=value, available=True)
    assert _row_payload(row)["percentTextCompact"] == f"{_format_percent(value)}%"
    row.available = False
    assert _row_payload(row)["percentTextCompact"] == row.percent_text
    row.available = True
    row.reset_done = True
    assert _row_payload(row)["percentTextCompact"] == "0%"


@pytest.mark.parametrize("spec", [s for s in PANEL_SPECS if s.grok_card_height > 0])
def test_compact_initial_height(spec: PanelSpec) -> None:
    panel = get_panel(spec.id)
    state = _empty_state()
    state.hide_agy = state.hide_grok = False
    width, height = popover_dimensions(state, panel)
    measured_cards = sum(
        (
            panel.claude_card_height,
            panel.codex_card_height,
            panel.agy_card_height,
            panel.grok_card_height,
        )
    )
    assert width == 364.0
    assert height == panel.preferred_size()[1] - spec.muse_card_height - measured_cards + 4 * 94.0
    state.codex_session.title = ""
    assert popover_dimensions(state, panel)[1] == height
    state.codex_weekly.title = ""
    assert popover_dimensions(state, panel)[1] == height - 42.0
    state.codex_session.title = state.codex_weekly.title = "x"
    state.agy_weekly_only = True
    assert popover_dimensions(state, panel)[1] == height
    state = _empty_state()
    state.hide_agy = False
    assert popover_dimensions(state, panel)[1] == (
        panel.preferred_size()[1] - panel.grok_card_height - spec.muse_card_height
    )


def test_compact_toggle_and_render() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    source = (Path(__file__).resolve().parents[1] / "assets/panels/panel_core.js").read_text()
    toggle = source.split("      const visibleQuotaCards =", 1)[1].split("      applyCardOrder", 1)[
        0
    ]
    render = source.split("    const titleNotes", 1)[1].split("    function isCriticalRow", 1)[0]
    result = subprocess.run(
        [
            node,
            "-e",
            r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const classes = new Set();
const nodes = Object.fromEntries(['.row-title', '.percent', '.reset', '.fill'].map(k =>
  [k, {style: {}, dataset: {}}]));
const timeStyle = new Map();
nodes['.time-mark'] = {style: {setProperty: (key, value) => timeStyle.set(key, value)}};
let headDisplay = 'flex';
let headRight = 140;
const head = {getBoundingClientRect: () => ({right: headRight})};
nodes['.row-head'] = head;
const rowEl = {dataset: {rowReady: 'true'}, closest: () => ({}),
  querySelector: k => nodes[k]};
let hasCards = true;
let textRects = [];
let zoomChanged;
let titleFrame;
const listeners = {};
const title = nodes['.row-title'];
Object.assign(title, {scrollWidth: 100, clientWidth: 100});
nodes['.percent'].getBoundingClientRect = () => ({left: 100, right: 120, top: 0, bottom: 20});
const context = vm.createContext({
  QUOTA_CARD_IDS: ['claude', 'codex', 'agy', 'grok', 'muse'],
  root: {style: {}, classList: {toggle: (key, on) => on ? classes.add(key) : classes.delete(key),
    contains: key => classes.has(key)}},
  document: {querySelector: selector => selector.includes('[data-row=')
    ? rowEl : hasCards ? {} : null, querySelectorAll: () => [],
    createRange: () => ({selectNodeContents() {}, getClientRects: () => textRects})},
  getComputedStyle: el => ({
    getPropertyValue: () => 'red', display: el === head ? headDisplay : 'block',
  }),
  window: {PanelHooks: {
    accentFallback: () => 'red', percentColor: (accent) => accent, applyFillVisual() {},
  }, addEventListener: (event, callback) => listeners[event] = callback},
  ResizeObserver: class { observe() {} },
  MutationObserver: class { constructor(callback) { zoomChanged = callback; } observe() {} },
  requestAnimationFrame: callback => { titleFrame = callback; return 1; },
  colorFor: () => 'red', labels: () => ({session: 'Session'}), t: key => key,
});
const toggle = 'function toggle(state) { const visibleQuotaCards =' + process.argv[1] + '}';
vm.runInContext(toggle, context);
vm.runInContext('const titleNotes' + process.argv[2], context);
for (const hidden of ['Claude', 'Codex', 'Agy', 'Grok', 'Muse']) {
  context.state = {};
  vm.runInContext('toggle(state)', context);
  assert(classes.has('compact-cards'));
  context.state['hide' + hidden] = true;
  vm.runInContext('toggle(state)', context);
  assert(classes.has('compact-cards'));
  const second = hidden === 'Muse' ? 'Grok' : 'Muse';
  context.state['hide' + second] = true;
  vm.runInContext('toggle(state)', context);
  assert(!classes.has('compact-cards'));
}
hasCards = false;
vm.runInContext('toggle({})', context);
assert(!classes.has('compact-cards'));
hasCards = true;
for (const compact of [true, false, true]) {
  vm.runInContext(compact ? 'toggle({})' : 'toggle({hideGrok:true,hideMuse:true})', context);
  for (const [percent, short] of [[18.5, '18.5%'], [100, '100%']]) {
    context.data = {percent, available:true, timePercent: 50, percentText: short + ' used',
      percentTextCompact:short, resetText:'full reset', resetTextCompact:'short reset'};
    vm.runInContext('renderRow("claude", "session", data)', context);
    assert.equal(nodes['.percent'].textContent, compact ? short : short + ' used');
    assert.equal(nodes['.reset'].textContent, compact ? 'short reset' : 'full reset');
    assert.equal(nodes['.time-mark'].hidden, false);
    assert.equal(timeStyle.get('--time-percent'), '50%');
    context.data.available = false;
    context.data.percentText = 'unavailable';
    vm.runInContext('renderRow("claude", "session", data)', context);
    assert.equal(nodes['.percent'].textContent, 'unavailable');
    assert.equal(nodes['.time-mark'].hidden, true);
  }
}
context.data = {
  title: 'Weekly', titleNote: 'Reset ends 12/26', titleNoteCompact: '12/26',
  titleNoteWarning: true,
};
vm.runInContext('renderRow("codex", "weekly", data); fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · Reset ends 12/26');
title.scrollWidth = 102;
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · 12/26');
assert.equal(title.dataset.noteWarning, 'true');
title.scrollWidth = 101;
vm.runInContext('toggle({hideGrok:true,hideMuse:true}); fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · Reset ends 12/26');
for (const rects of [
  [{left: 15, right: 105, top: 0, bottom: 15}],
  [{left: 15, right: 70, top: 0, bottom: 15}, {left: 15, right: 70, top: 17, bottom: 32}],
]) {
  textRects = rects;
  listeners.resize();
  titleFrame();
  assert.equal(title.textContent, 'Weekly · 12/26');
}
textRects = [];
title.scrollWidth = 102;
listeners.resize();
titleFrame();
assert.equal(title.textContent, 'Weekly · 12/26');
title.scrollWidth = 101;
context.root.style.zoom = '1.1';
zoomChanged();
titleFrame();
assert.equal(title.textContent, 'Weekly · Reset ends 12/26');
// Win95 keeps both siblings on one line. The title fits and does not touch
// the percentage, but the long note pushes the percentage past the row.
textRects = [{left: 15, right: 132, top: 0, bottom: 15}];
nodes['.percent'].getBoundingClientRect = () => ({
  left: 135, right: 176, top: 0, bottom: 20,
});
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · 12/26');
nodes['.percent'].getBoundingClientRect = () => ({
  left: 135, right: 141, top: 0, bottom: 20,
});
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · Reset ends 12/26');
// Sketchbook and Heart Monitor lay the head out with display: contents, which
// measures as an empty box; that must not force the short note.
headDisplay = 'contents';
headRight = 0;
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · Reset ends 12/26');
headDisplay = 'flex';
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly · 12/26');
headRight = 140;
// A usage reset is not about this week, so its note replaces the title.
context.data.titleNoteStandalone = true;
title.scrollWidth = 101;
vm.runInContext('renderRow("codex", "weekly", data); fitTitleNotes()', context);
assert.equal(title.textContent, 'Reset ends 12/26');
title.scrollWidth = 102;
vm.runInContext('fitTitleNotes()', context);
assert.equal(title.textContent, '12/26');
delete context.data.titleNoteStandalone;
delete context.data.titleNote;
vm.runInContext('renderRow("codex", "weekly", data); fitTitleNotes()', context);
assert.equal(title.textContent, 'Weekly');
assert.equal(title.dataset.noteWarning, undefined);
""",
            toggle,
            render,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("spec", [s for s in PANEL_SPECS if s.muse_card_height > 0])
def test_muse_height_for_all_visible_card_combinations(spec: PanelSpec) -> None:
    assert spec.muse_card_height == spec.agy_card_height
    panel = get_panel(spec.id)
    heights = (
        spec.claude_card_height,
        spec.codex_card_height,
        spec.agy_card_height,
        spec.grok_card_height,
        spec.muse_card_height,
    )
    providers = ("claude", "codex", "agy", "grok", "muse")
    for hidden in product((False, True), repeat=5):
        state = _empty_state()
        for provider, hide in zip(providers, hidden, strict=True):
            setattr(state, f"hide_{provider}", hide)
        visible = [height for height, hide in zip(heights, hidden, strict=True) if not hide]
        expected = (
            spec.height
            - sum(heights)
            + (len(visible) * 94.0 if len(visible) >= 4 else sum(visible))
        )
        assert popover_dimensions(state, panel) == (364.0, expected), hidden


def test_muse_stale_render_and_clear() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    source = (Path(__file__).resolve().parents[1] / "assets/panels/panel_core.js").read_text()
    render = source.split("    function renderMuse(muse) {", 1)[1].split(
        "    function renderHistoryLoadError", 1
    )[0]
    result = subprocess.run(
        [
            node,
            "-e",
            r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const stale = {hidden: true}, age = {}, tooltip = {};
const cards = [];
const context = vm.createContext({
  document: {querySelector: selector => ({
    '[data-muse-stale]': stale, '[data-muse-stale-age]': age,
    '[data-muse-stale-tooltip]': tooltip,
  })[selector]},
  applyCard: (id, data) => cards.push([id, data]), t: key => key,
});
vm.runInContext('function renderMuse(muse) {' + process.argv[1], context);
context.muse = {session: {percent: 20}, weekly: {percent: 40},
  stale: {ageText: 'about 10 minutes ago'}};
vm.runInContext('renderMuse(muse)', context);
assert.equal(cards[0][0], 'muse');
assert.equal(cards[0][1], context.muse);
assert.equal(stale.hidden, false);
assert.equal(age.textContent, 'about 10 minutes ago');
assert.equal(tooltip.textContent, 'about 10 minutes ago · muse_stale_tooltip');
for (const data of [{session: {}, weekly: {}}, null, {stale: {}}]) {
  context.muse = data;
  vm.runInContext('renderMuse(muse)', context);
  assert.equal(stale.hidden, true);
  assert.equal(age.textContent, '');
  assert.equal(tooltip.textContent, '');
}
context.document.querySelector = () => null;
vm.runInContext('renderMuse(null)', context);
""",
            render,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("filename", ["panel_core.js", "black_hole.html", "cloud_observation.html"])
def test_switch_button_moves_to_muse_or_footer(filename: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    source = (Path(__file__).resolve().parents[1] / "assets/panels" / filename).read_text()
    strategy = source.split("switchButtonStrategy(state) {", 1)[1].split("\n      },", 1)[0]
    result = subprocess.run(
        [
            node,
            "-e",
            r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const button = {dataset: {}};
const hosts = Object.fromEntries(['claude', 'codex', 'agy', 'grok', 'muse', 'footer']
  .map(id => [id, {appendChild(child) {child.parentElement = this;}}]));
const context = vm.createContext({document: {querySelector(selector) {
  if (selector.includes('data-action') || selector.includes('data-switch')) return button;
  if (selector.includes('.footer')) return hosts.footer;
  return hosts[selector.match(/data-card="([^"]+)"/)[1]];
}}});
vm.runInContext('function move(state) {' + process.argv[1] + '}', context);
context.state = {hideClaude: true, hideCodex: true, hideAgy: true, hideGrok: true,
  hideMuse: false};
vm.runInContext('move(state)', context);
assert.equal(button.parentElement, hosts.muse);
assert.equal(button.className, 'switch');
context.state.hideMuse = true;
vm.runInContext('move(state)', context);
assert.equal(button.parentElement, hosts.footer);
assert(button.className.includes('action'));
context.state.hideClaude = false;
vm.runInContext('move(state)', context);
assert.equal(button.parentElement, hosts.claude);
assert.equal(button.className, 'switch');
""",
            strategy,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_compact_layout_keeps_hidden_cards_hidden() -> None:
    # Compact "display: grid" outranks each theme's .hide-* rule; with five
    # quota cards a hidden one coexists with compact mode and must stay hidden.
    source = (Path(__file__).resolve().parents[1] / "assets/panels/panel_core.js").read_text()
    for card in ("claude", "codex", "agy", "grok", "muse"):
        assert f'html.compact-cards.hide-{card} .card[data-card="{card}"]' in source
