"""The panel's reset clock: its text, and showing it on every row or on none."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "assets" / "panels" / "panel_core.js"

HARNESS = """
let compact = false;
const root = { classList: { contains: () => compact } };
function row({ grows = false, wide = false, visible = true, noted = false, over = 0 }) {
  const clock = { hidden: false };
  const line = {
    getBoundingClientRect: () => ({ height: grows && !clock.hidden ? 26 : 13, width: 180 }),
    querySelector: () => (noted ? {} : null),
  };
  clock.parentElement = line;
  clock.closest = () => ({
    getClientRects: () => (visible ? [1] : []),
    getBoundingClientRect: () => ({ left: 0, right: 200 }),
  });
  line.text = () => ({
    left: wide && !clock.hidden ? -40 : 20, right: 200, width: 180 + over,
  });
  return clock;
}
let clocks = [];
const document = {
  querySelectorAll: () => clocks,
  createRange() {
    let node;
    return { selectNodeContents(n) { node = n; }, getBoundingClientRect: () => node.text() };
  },
};
function fit(...rows) {
  clocks = rows.map(row);
  fitResetClocks();
  return clocks.map((clock) => !clock.hidden);
}
const at = (...parts) => new Date(...parts).getTime() / 1000;
const today = new Date();
"""

CHECKS = """
console.log(JSON.stringify({
  today: resetClockText(at(today.getFullYear(), today.getMonth(), today.getDate(), 9, 5)),
  later: resetClockText(at(2031, 11, 25, 5, 0)),
  roomy: fit({}, {}),
  oneTooWide: fit({}, { wide: true }),
  oneWraps: fit({ grows: true }, {}),
  hiddenCard: fit({}, { wide: true, visible: false }),
  notedTooWide: fit({}, { wide: true, noted: true }),
  notedFits: fit({ noted: true }, { wide: true }),
  hairOver: fit({}, { over: 0.14 }),
  compactHairOver: (compact = true, fit({}, { over: 0.14 })),
  compactFits: fit({}, {}),
}));
"""


def _function(source: str, name: str) -> str:
    match = re.search(rf"^    function {name}\(.*?^    }}$", source, re.MULTILINE | re.DOTALL)
    assert match, name
    return match.group()


def test_reset_clock_text_and_all_or_none_fit() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    source = CORE.read_text(encoding="utf-8")
    functions = [_function(source, name) for name in ("resetClockText", "fitResetClocks")]
    result = subprocess.run(
        [node, "-e", "\n".join([HARNESS, *functions, CHECKS])],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    assert json.loads(result.stdout) == {
        "today": "09:05",
        "later": "12/25 05:00",
        "roomy": [True, True],
        "oneTooWide": [False, False],
        "oneWraps": [False, False],
        "hiddenCard": [True, True],
        "notedTooWide": [True, False],
        "notedFits": [False, False],
        "hairOver": [True, True],
        # A compact row ends in "…" even then, which would cut the minutes off.
        "compactHairOver": [False, False],
        "compactFits": [True, True],
    }
