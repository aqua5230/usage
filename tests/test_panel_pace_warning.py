"""A pace warning that does not fit its row loses its lead, never its times."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "assets" / "panels" / "panel_core.js"
I18N: dict[str, dict[str, str]] = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))

HARNESS = """
const paceWarnings = new Map();
const [currentLanguage, FALLBACK_LANGUAGE] = ["", ""];
const languageTable = () => strings;
let rowWidth;
const document = {
  createRange() {
    let node;
    return {
      selectNodeContents(n) { node = n; },
      getBoundingClientRect: () => ({ left: 0, right: node.lastChild.data.length }),
    };
  },
};
function show(data, width, warning = true) {
  rowWidth = width;
  const reset = {
    lastChild: { data },
    closest: () => ({ getBoundingClientRect: () => ({ left: 0, right: rowWidth }) }),
  };
  trackPaceWarning(reset, warning);
  fitPaceWarnings();
  return reset;
}
const narrow = show(long, long.length - 2);
const shortened = narrow.lastChild.data;
rowWidth = long.length;
fitPaceWarnings();
console.log(JSON.stringify({
  shortened,
  widened: narrow.lastChild.data,
  roomy: show(long, long.length).lastChild.data,
  noted: show(" · " + long, long.length).lastChild.data,
  plain: show("Resets in 4d", 3).lastChild.data,
  notWarning: show(long, 3, false).lastChild.data,
}));
"""


def _function(source: str, name: str) -> str:
    match = re.search(rf"^    function {name}\(.*?^    }}$", source, re.MULTILINE | re.DOTALL)
    assert match, name
    return match.group()


@pytest.mark.parametrize("language", sorted(I18N))
def test_long_pace_warning_shortens_only_when_it_does_not_fit(language: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    # Only the two templates: the whole table is longer than a Windows command line allows.
    strings = {key: I18N[language][key] for key in ("burn_warning", "burn_warning_short")}
    long = strings["burn_warning"].format(empty="2h 12m", reset="3h 9m")
    short = strings["burn_warning_short"].format(empty="2h 12m", reset="3h 9m")
    source = CORE.read_text(encoding="utf-8")
    functions = [_function(source, name) for name in ("t", "trackPaceWarning", "fitPaceWarnings")]
    constants = f"const strings = {json.dumps(strings)}; const long = {json.dumps(long)};"
    result = subprocess.run(
        [node, "-e", "\n".join([constants, *functions, HARNESS])],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    assert json.loads(result.stdout) == {
        "shortened": short,
        "widened": long,
        "roomy": long,
        "noted": f" · {short}",
        "plain": "Resets in 4d",
        "notWarning": long,
    }
