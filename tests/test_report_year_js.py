import json
import subprocess
from pathlib import Path

import pytest

from tests.test_report_filter_js import NODE, NODE_HARNESS
from ui.report_year import REPORT_YEAR_JS


@pytest.mark.skipif(NODE is None, reason="node is required to exercise the report's JavaScript")
def test_year_grid_selection_restores_peak_and_uses_arrow_keys(tmp_path: Path) -> None:
    harness = (
        NODE_HARNESS.split("function span(", 1)[0]
        .replace("__REPORT_DAILY_CHART_JS__", '""')
        .replace("__REPORT_FILTER_JS__", '""')
    )
    script = (
        harness
        + """
const heatmap = new Element('div', 'year-heatmap');
const grid = new Element('div', 'contribution-grid');
const output = new Element('p', 'year-grid-value');
output.append('Peak ', new Element('b', '', '5/13, 300K'));
Object.defineProperty(output, 'childNodes', {get: () => output.children});
const weekday = new Element('span');
weekday.dataset.yearWeekday = '2026-05-11';
const originalQuery = heatmap.querySelectorAll.bind(heatmap);
heatmap.querySelectorAll = (selector) =>
  selector === '[data-year-weekday]' ? [weekday] : originalQuery(selector);
heatmap.append(grid, output);
grid.contains = (node) => grid.descendants().includes(node);
const root = new Element('main');
root.append(heatmap);
global.document = {
  documentElement: {lang: 'en'},
  querySelector: (selector) => root.querySelector(selector),
  listeners: {},
  addEventListener(type, callback) { this.listeners[type] = callback; },
};
const cells = Array.from({length: 14}, (_, index) => {
  const button = new Element('button');
  button.dataset.yearValue = 'day ' + (index + 1);
  button.closest = (selector) => selector === '[data-year-value]' ? button : null;
  button.focus = () => grid.listeners.focusin({target: button});
  grid.append(button);
  return button;
});
cells[0].tabIndex = 0;
"""
        + f"\neval({json.dumps(REPORT_YEAR_JS)});\n"
        + """
assert.equal(weekday.textContent, 'Mon');
grid.listeners.pointerover({target: cells[1]});
assert.equal(output.textContent, 'day 2');
grid.listeners.pointerleave({});
assert.equal(output.textContent, 'Peak 5/13, 300K');
assert.equal(output.children[1].tagName, 'b');
grid.listeners.click({target: cells[2]});
assert.equal(output.textContent, 'day 3');
document.listeners.pointerdown({target: heatmap});
assert.equal(output.textContent, 'Peak 5/13, 300K');
grid.listeners.keydown({key: 'ArrowRight', target: cells[0], preventDefault() {}});
assert.equal(cells[0].tabIndex, -1);
assert.equal(cells[7].tabIndex, 0);
assert.equal(output.textContent, 'day 8');
grid.listeners.keydown({key: 'ArrowUp', target: cells[7], preventDefault() {}});
assert.equal(cells[7].tabIndex, 0);
grid.listeners.focusout({relatedTarget: heatmap});
assert.equal(output.textContent, 'Peak 5/13, 300K');
"""
    )
    file = tmp_path / "year-grid.cjs"
    file.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(file)], capture_output=True, text=True, encoding="utf-8"
    )
    assert result.returncode == 0, result.stderr
