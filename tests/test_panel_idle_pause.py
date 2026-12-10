"""The shared panel script pauses decorative motion while nobody is attending the panel."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = """
let now = 0;
const timers = [];
global.setTimeout = (fn, ms) => { timers.push({ fn, at: now + ms }); return timers.length; };
global.clearTimeout = (id) => { if (id) timers[id - 1].fn = null; };
function advance(ms) {
  const end = now + ms;
  for (;;) {
    const due = timers.filter((t) => t.fn && t.at <= end).sort((a, b) => a.at - b.at)[0];
    if (!due) break;
    now = due.at;
    const fn = due.fn;
    due.fn = null;
    fn();
  }
  now = end;
}
function target() {
  const listeners = {};
  return {
    listeners,
    addEventListener(type, fn) { listeners[type] = fn; },
    fire(type) { listeners[type](); },
  };
}
const nativeFrames = [];
const window = Object.assign(target(), {
  requestAnimationFrame(cb) { nativeFrames.push(cb); return nativeFrames.length; },
  cancelAnimationFrame() {},
});
const classes = new Set();
let focused = false;
const document = Object.assign(target(), {
  hidden: false,
  hasFocus: () => focused,
  head: { appendChild() {} },
  createElement: () => ({}),
  documentElement: Object.assign(target(), {
    classList: { toggle(name, on) { if (on) classes.add(name); else classes.delete(name); } },
  }),
});
global.window = window;
global.document = document;
"""

CHECKS = """
const idle = () => classes.has("usage-idle");
const out = {};
advance(29999);
out.beforeDelay = idle();
advance(1);
out.afterDelay = idle();
const frames = nativeFrames.length;
let ran = false;
window.requestAnimationFrame(() => { ran = true; });
out.parkedImmediately = nativeFrames.length === frames;
advance(1000);
out.releasedAfterSecond = nativeFrames.length === frames + 1;
window.requestAnimationFrame(() => {});
document.fire("mousemove");
out.pointerWakes = !idle() && nativeFrames.length === frames + 2;
document.documentElement.fire("mouseleave");
advance(30000);
out.idleAfterLeave = idle();
document.fire("visibilitychange");
out.showWakes = !idle();
focused = true;
window.fire("focus");
advance(120000);
out.focusKeepsAwake = !idle();
console.log(JSON.stringify(out));
"""


def _pause_block() -> str:
    core = (ROOT / "assets" / "panels" / "panel_core.js").read_text(encoding="utf-8")
    start = core.index("(function pauseMotionWhileUnattended")
    end = core.index("})();", start) + len("})();")
    return core[start:end]


def test_panel_motion_pauses_until_attended(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    script = tmp_path / "idle_pause.cjs"
    script.write_text(HARNESS + _pause_block() + CHECKS, encoding="utf-8")
    result = subprocess.run([node, str(script)], check=True, capture_output=True, text=True)
    assert json.loads(result.stdout) == {
        "beforeDelay": False,
        "afterDelay": True,
        "parkedImmediately": True,
        "releasedAfterSecond": True,
        "pointerWakes": True,
        "idleAfterLeave": True,
        "showWakes": True,
        "focusKeepsAwake": True,
    }
