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
Object.defineProperty(global, "performance", { value: { now: () => now } });
let mutate;
global.MutationObserver = class {
  constructor(fn) { mutate = fn; }
  observe() {}
};
const nativeFrames = [];
const window = Object.assign(target(), {
  requestAnimationFrame(cb) { nativeFrames.push(cb); return nativeFrames.length; },
  cancelAnimationFrame() {},
});
const classes = new Set();
let focused = false;
const document = Object.assign(target(), {
  hidden: false,
  body: {},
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
let ticks = 0;
const loop = () => { ticks += 1; window.requestAnimationFrame(loop); };
// Runs the frames a browser would in `ms`, and says how often the loop drew.
function play(ms) {
  const before = ticks;
  for (const end = now + ms; now < end; ) {
    advance(20);
    nativeFrames.splice(0).forEach((frame) => frame(now));
  }
  return ticks - before;
}
const changed = (type, value, oldValue) => {
  const target = { getAttribute: () => value };
  mutate([{ type, oldValue, attributeName: "data-activity", target }]);
};

window.requestAnimationFrame(loop);
out.beforeDelay = play(299980) > 0 && !idle();
play(200);
out.afterDelay = idle();
out.loopStops = play(60000) === 0;

let landed = false;
window.requestAnimationFrame(() => window.requestAnimationFrame(() => { landed = true; }));
const update = play(5000);
out.updateLands = landed && update > 0 && update <= 6 && play(5000) === 0;
changed("childList");
const text = play(5000);
out.newTextRedraws = text > 0 && text <= 6;
changed("attributes", "busy", "busy");
out.sameValueIgnored = play(5000) === 0;
changed("attributes", "busy", null);
const reaction = play(10000);
out.activityReacts = reaction > 250 && reaction <= 301 && idle();

document.fire("mousemove");
out.pointerWakes = !idle() && play(1000) === 50;
document.documentElement.fire("mouseleave");
advance(300000);
out.idleAfterLeave = idle();
document.fire("visibilitychange");
out.showWakes = !idle();
focused = true;
window.fire("focus");
advance(1200000);
out.focusKeepsAwake = !idle();
focused = false;
window.fire("blur");
advance(300000);
window.usageStayAwake(true);
out.liveWakes = !idle();
advance(1200000);
out.liveKeepsAwake = !idle();
window.usageStayAwake(false);
advance(300000);
out.restsAfterLive = idle();
console.log(JSON.stringify(out));
"""


def _pause_block() -> str:
    idle = (ROOT / "assets" / "panels" / "panel_idle.js").read_text(encoding="utf-8")
    start = idle.index("(function pauseMotionWhileUnattended")
    end = idle.index("})();", start) + len("})();")
    return idle[start:end]


def test_panel_motion_pauses_until_attended(tmp_path: Path) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is required to execute panel JavaScript")
    script = tmp_path / "idle_pause.cjs"
    script.write_text(HARNESS + _pause_block() + CHECKS, encoding="utf-8")
    result = subprocess.run(
        [node, str(script)], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    checks = json.loads(result.stdout)
    assert len(checks) == 14
    assert [name for name, passed in checks.items() if not passed] == []
