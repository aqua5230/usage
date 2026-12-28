const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Windows checks the files out with CRLF line endings.
const read = (name) => fs.readFileSync(path.join(__dirname, "..", name), "utf8").replace(/\r\n/g, "\n");
const html = read("assets/panels/basketball.html");
const idle = read("assets/panels/panel_idle.js");
const i18n = read("i18n.json");

function extract(start, end) {
  const a = html.indexOf(start, html.indexOf("<script>"));
  const b = html.indexOf(end, a + 1);
  assert.ok(a >= 0 && b > a, start);
  return html.slice(a, b);
}

const noop = () => {};
const gradient = { addColorStop: noop };
function load({ reduced = false, webgl = false, seed = 1831 } = {}) {
  let now = 0, nextId = 1, mutations = [], observer, clippedDraws = 0;
  const frames = new Map(), timers = new Map();
  const events = [];
  function emitter(target) {
    const handlers = new Map();
    return Object.assign(target, {
      addEventListener(type, handler, { once = false } = {}) {
        if (!handlers.has(type)) handlers.set(type, new Set());
        handlers.get(type).add({ handler, once });
      },
      dispatchEvent(event) {
        const listeners = handlers.get(event.type);
        for (const entry of [...listeners || []]) {
          if (entry.once) listeners.delete(entry);
          entry.handler(event);
        }
      },
    });
  }
  function element() {
    const children = new Map();
    return emitter({
      dataset: {},
      style: { setProperty(key, value) { this[key] = value; } },
      hidden: false,
      value: "",
      get textContent() { return this.value; },
      set textContent(value) { this.value = String(value); mutations.push({ type: "childList" }); },
      classList: {
        classes: new Set(),
        toggle(key, value) { if (value) this.classes.add(key); else this.classes.delete(key); },
        contains(key) { return this.classes.has(key); },
      },
      get parentElement() { return this.querySelector(":parent"); },
      querySelector(sel) { if (!children.has(sel)) children.set(sel, element()); return children.get(sel); },
      querySelectorAll(sel) { return sel === "i" ? Array.from({length: 5}, (_, i) => this.querySelector("i" + i)) : []; },
      replaceChildren(...nodes) { this.nodes = nodes; mutations.push({ type: "childList" }); },
      append: noop,
      appendChild: noop,

      toggleAttribute(key, value) { this[key] = value; },
    });
  }
  function makeCanvas() {
    const c = Object.assign(element(), { width: 300, height: 150 });
    const ctx = new Proxy({
      globalAlpha: 1,
      createLinearGradient: () => gradient,
      createRadialGradient: () => gradient,
      drawImage(source, ...rect) {
        if (source.kind === "atlas" && rect.length === 8 && (rect[0] + rect[2] > source.width || rect[1] + rect[3] > source.height)) clippedDraws++;
      },
    }, { get: (object, key) => object[key] ?? noop });
    c.getContext = (kind, config) => {
      if (kind === "2d") return ctx;
      if (!webgl) return null;
      c.kind = config.alpha ? "atlas" : "floor";
      return new Proxy({
        getShaderParameter: () => true,
        getProgramParameter: () => true,
        createTexture: () => ({}),
        createBuffer: () => ({}),
      }, { get: (object, key) => object[key] ?? noop });
    };
    return c;
  }
  const main = makeCanvas();
  Object.assign(main, { clientWidth: 364, clientHeight: 980 });
  const root = element();
  const board = Object.assign(element(), { offsetTop: 8, offsetHeight: 192 });
  const court = Object.assign(element(), { offsetTop: 200, offsetHeight: 440 });
  const document = Object.assign(root, {
    hidden: false, head: element(), body: element(), documentElement: element(), hasFocus: () => false,
    querySelector: (sel) => ({ "[data-scene]": main, "[data-court]": court, ".board": board })[sel] || elementQuery(sel),
    getElementById: () => ({textContent: i18n}),
    createElement: (tag) => tag === "canvas" ? makeCanvas() : element(),
  });
  const nodes = new Map();
  function elementQuery(sel) { if (!nodes.has(sel)) nodes.set(sel, element()); return nodes.get(sel); }
  document.querySelector("[data-game]").hidden = true;
  const math = Object.create(Math);
  math.random = () => ((seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 2 ** 32);
  class FakeDate extends Date { static now() { return now; } }
  const media = emitter({ matches: reduced });
  const resolution = new Map();
  const global = emitter({
    document, Math: math, Date: FakeDate, atob,
    devicePixelRatio: 1,
    matchMedia(query) {
      if (query === "(prefers-reduced-motion: reduce)") return media;
      if (!resolution.has(query)) resolution.set(query, emitter({}));
      return resolution.get(query);
    },
    performance: { now: () => now },
    Path2D: class { constructor() { return new Proxy(this, {get: () => noop}); } },
    ResizeObserver: class { observe() {} },
    MutationObserver: class { constructor(handler) { observer = handler; } observe() {} },
    CustomEvent: class { constructor(type, {detail} = {}) { Object.assign(this, {type, detail}); } },
    requestAnimationFrame(fn) { const id = nextId++; frames.set(id, fn); return id; },
    cancelAnimationFrame(id) { frames.delete(id); },
    setTimeout(fn, delay) { const id = nextId++; timers.set(id, [fn, now + delay]); return id; },
    clearTimeout(id) { timers.delete(id); },
  });
  global.window = global;
  const context = vm.createContext(global);
  vm.runInContext(idle, context);
  vm.runInContext(extract('(function () {', '})();\n\n    // ── App side') + `
    window.view = () => ({ T, still, queue, forced, fx, ball, game, DPR, G3, FL, kits, streak });
    window.paint = render;
    window.stepScene = step;
    window.net = scored;
  })();`, context);
  vm.runInContext(extract("    // ── App side", "\n  </script>"), context);
  mutations = [];
  document.addEventListener("game:score", (e) => events.push(e.detail));
  function flush() { const pending = mutations; mutations = []; if (pending.length) observer?.(pending); }
  return {
    global, document, view: global.view, events, media, resolution, main,
    get clippedDraws() { return clippedDraws; },
    game: global.usageApplyGame, state: global.usageApplyState,
    advance(ms) {
      now += ms;
      for (const [id, [fn, at]] of [...timers]) {
        if (at <= now && timers.delete(id)) fn();
      }
      flush();
    },
    tick(ms = 1000 / 60) {
      this.advance(ms);
      if (document.hidden) return;
      const batch = [...frames.values()];
      frames.clear();
      for (const fn of batch) fn(now);
      flush();
    },
    frames: () => frames.size,
    score(key) { return document.querySelector("[data-game]").querySelector(`[data-team="${key}"]`).querySelector("[data-total]").textContent; },
    node(name, key) { return document.querySelector(`[data-${name}="${key}"]`); },
  };
}
function card(home, away, extra = {}) {
  return {
    state: "live", status: "q3", league: "NBA", kickoff: 100,
    home: { slug: "lakers", abbr: "LAL", color: "#f8bc22", name: "Lakers", score: home },
    away: { slug: "celtics", abbr: "BOS", color: "#008348", name: "Celtics", score: away },
    periods: [{home: 28, away: 21}, {home: 18, away: 24}, {home: 10, away: 12}],
    ...extra,
  };
}
function backlog(p) {
  p.game(card(60, 60));
  p.game(card(67, 66));
  for (let i = 0; !p.view().forced && i < 400; i++) p.tick();
  assert.ok(p.view().forced && p.view().queue.length >= 2);
}

test("B1 rebuilds the player atlas after WebGL context loss", () => {
  const p = load({ webgl: true, reduced: true });
  const old = p.view().G3.canvas;
  const clippedBefore = p.clippedDraws;
  old.dispatchEvent({ type: "webglcontextlost", preventDefault: noop });
  p.global.paint();
  const { G3 } = p.view();
  assert.notEqual(G3.canvas, old);
  assert.deepEqual([G3.canvas.width, G3.canvas.height], [G3.w, G3.h]);
  assert.equal(p.clippedDraws, clippedBefore);
});

test("B2 clears a pending basket scene on game, league and off changes", () => {
  for (const next of [card(67, 66, { kickoff: 101 }), card(67, 66, { league: "CBA" }), null]) {
    const p = load();
    backlog(p);
    p.game(next);
    const { forced, queue, fx, ball } = p.view();
    assert.equal(forced, null);
    assert.equal(queue.length, 0);
    assert.equal(fx.wipe, null);
    assert.ok(ball.h);
  }
});

test("B2 keeps the current and final baskets when the same game ends", () => {
  const p = load();
  backlog(p);
  const count = p.view().queue.length;
  p.game(card(69, 66, { state: "done" }));
  assert.ok(p.view().forced);
  assert.equal(p.view().queue.length, count + 1);
});

test("B3 baselines a stale update and resumes on the next score", () => {
  const p = load();
  p.game(card(60, 60));
  p.advance(180001);
  p.game(card(66, 60));
  assert.equal(p.score("home"), "66");
  assert.equal(p.events.length, 0);
  p.game(card(68, 60));
  assert.equal(p.events.length, 1);
});

test("B3 an idle panel updates scores without queuing baskets", () => {
  const p = load();
  p.game(card(66, 60));
  p.advance(300000);
  p.game(card(66, 60));
  assert.equal(p.document.documentElement.classList.contains("usage-idle"), true);
  p.game(card(68, 60));
  assert.equal(p.score("home"), "68");
  assert.equal(p.events.length, 0);
  p.document.dispatchEvent({ type: "mousemove" });
  p.game(card(70, 60));
  assert.equal(p.events.length, 1);
});

test("B3 drops queued baskets after 90 seconds of wall time", () => {
  const p = load();
  backlog(p);
  p.advance(90001);
  p.global.stepScene(1 / 30);
  assert.equal(p.view().queue.length, 0);
});

test("B4 renders an unknown period score as a dash and preserves zero", () => {
  const p = load();
  p.game(card(8, 9, { periods: [{ home: null, away: 0 }, { home: 8, away: 9 }] }));
  const cells = (side) => p.document.querySelector("[data-game]")
    .querySelector(`[data-team="${side}"]`).querySelector(".qs").nodes.map((node) => node.textContent);
  assert.deepEqual(cells("home"), ["–", "8", "–", "–"]);
  assert.deepEqual(cells("away"), ["0", "9", "–", "–"]);
});

test("B5 treats an unknown total as a baseline", () => {
  const p = load();
  p.game(card(null, 60));
  p.game(card(64, 62));
  assert.equal(p.score("home"), "64");
  assert.deepEqual(p.events.map(({ key, points }) => [key, points]), [["away", 2]]);
});

test("B6 a simulated basket for real teams cannot show points or build a streak", () => {
  for (const state of ["next", "live", "done", "void", "off"]) {
    const p = load();
    p.game(card(60, 60, { state }));
    const { fx, streak } = p.view();
    fx.pops.length = 0;
    streak[0] = 0;
    p.global.net(0, 3, null, "shoot");
    assert.equal(p.view().game.phase, "made");
    assert.equal(fx.pops.length, state === "off" ? 1 : 0);
    assert.equal(streak[0], state === "off" ? 1 : 0);
  }
});

test("B7 motion preferences stop and resume a single frame loop", () => {
  for (const reduced of [false, true]) {
    const p = load({ reduced });
    for (const matches of [true, false, false, true, false]) {
      p.media.matches = matches;
      p.media.dispatchEvent({ type: "change", matches });
      const time = p.view().T;
      p.tick(40);
      assert.equal(p.view().still, matches);
      assert.equal(p.frames(), matches ? 0 : 1);
      assert.equal(p.view().T === time, matches);
    }
  }
});

test("B8 a pixel ratio change rebuilds the canvases without a layout resize", () => {
  const p = load({ webgl: true, reduced: true });
  const width = p.main.clientWidth;
  Object.assign(p.view().ball, { h: null, mode: "free" });
  p.global.devicePixelRatio = 3;
  p.resolution.get("(resolution: 1dppx)")?.dispatchEvent({ type: "change", matches: false });
  assert.equal(p.view().DPR, 2);
  assert.equal(p.main.width, width * 2);
  assert.equal(p.view().FL.canvas.width, (width + 40) * 2);
  p.global.devicePixelRatio = 1;
  p.resolution.get("(resolution: 3dppx)")?.dispatchEvent({ type: "change", matches: false });
  assert.equal(p.main.width, width * 1.5);
});

test("B9 a correction drops only queued baskets for the corrected team", () => {
  const p = load();
  backlog(p);
  const before = p.view().queue.map(([team]) => team);
  assert.ok(before.includes(0) && before.includes(1));
  p.game(card(65, 66));
  assert.deepEqual(Array.from(p.view().queue, ([team]) => team), Array.from(before).filter((team) => team === 1));
});

test("B10 a hidden team with no substitute wears neutral grey", () => {
  for (const [i, team, flag] of [[0, "claude", "hideClaude"], [1, "codex", "hideCodex"]]) {
    const p = load();
    p.state({ language: "en", [flag]: true });
    assert.equal(p.node("side", team).dataset.empty, "true");
    assert.equal(p.view().kits[i].main, "#7d828d");
    // The weekly strip holds both teams, so only the empty half disappears.
    const weekly = () => ["claude", "codex"].map((id) => p.node("pct", `${id}-weekly`).parentElement.style.visibility);
    assert.deepEqual(weekly().map((value) => value === "hidden"), ["claude", "codex"].map((id) => id === team));
    p.state({ language: "en" });
    assert.ok(!weekly().includes("hidden"));
  }
});
