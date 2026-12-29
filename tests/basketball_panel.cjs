const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Windows checks the files out with CRLF line endings.
const read = (name) => fs.readFileSync(path.join(__dirname, "..", name), "utf8").replace(/\r\n/g, "\n");
const html = read("assets/panels/basketball.html");
const idle = read("assets/panels/panel_idle.js");
const i18n = JSON.parse(read("i18n.json"));
const scoreStrings = {
  "zh-TW": ["設為愛隊", "取消愛隊", "全部比賽", "{w} 勝 {l} 敗"],
  "zh-CN": ["关注球队", "取消关注", "全部比赛", "{w} 胜 {l} 负"],
  en: ["Follow this team", "Unfollow this team", "All games", "{w}–{l}"],
  ja: ["お気に入りに追加", "お気に入りから外す", "すべての試合", "{w}勝{l}敗"],
  ko: ["응원 팀으로 설정", "응원 팀 해제", "전체 경기", "{w}승 {l}패"],
};
for (const [language, [add, remove, next, record]] of Object.entries(scoreStrings)) {
  Object.assign(i18n[language], {
    score_favorite_add: add, score_favorite_remove: remove, basketball_all_games: next, basketball_record: record,
  });
}
const i18nBundle = JSON.stringify(i18n);

function extract(start, end) {
  const a = html.indexOf(start, html.indexOf("<script>"));
  const b = html.indexOf(end, a + 1);
  assert.ok(a >= 0 && b > a, start);
  return html.slice(a, b);
}

const noop = () => {};
const gradient = { addColorStop: noop };
function load({ reduced = false, webgl = false, bridge = false, seed = 1831 } = {}) {
  let now = 0, nextId = 1, mutations = [], observer, clippedDraws = 0;
  const frames = new Map(), timers = new Map();
  const events = [], messages = [];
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
      append(...nodes) { this.nodes = [...this.nodes || [], ...nodes]; },
      get children() { return this.nodes || []; },
      contains: () => false,
      focus: noop,
      appendChild: noop,

      setAttribute(key, value) { this[key] = value; },
      getAttribute(key) { return this[key]; },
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
    getElementById: () => ({textContent: i18nBundle}),
    createElement: (tag) => tag === "canvas" ? makeCanvas() : element(),
  });
  const nodes = new Map();
  function elementQuery(sel) { if (!nodes.has(sel)) nodes.set(sel, element()); return nodes.get(sel); }
  const gameBox = document.querySelector("[data-game]");
  gameBox.querySelector(".duel").hidden = true;
  for (const sel of [".score-waiting", "[data-around]", "[data-all-games]"]) document.querySelector(sel).hidden = true;
  const team = (side) => gameBox.querySelector(`[data-team="${side}"]`);
  for (const side of ["home", "away"]) team(side).querySelector("[data-favorite]").dataset.favorite = side;
  const math = Object.create(Math);
  math.random = () => ((seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 2 ** 32);
  class FakeDate extends Date { static now() { return now; } }
  const media = emitter({ matches: reduced });
  const resolution = new Map();
  const global = emitter({
    document, Math: math, Date: FakeDate, atob,
    webkit: bridge ? { messageHandlers: { usage: { postMessage: (message) => messages.push(message.startsWith("{") ? JSON.parse(message) : message) } } } : undefined,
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
    global, document, view: global.view, events, media, resolution, main, gameBox, team, messages,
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
    click(targets = {}) {
      gameBox.dispatchEvent({ type: "click", target: { closest: (selector) => targets[selector] } });
    },
    pick(id, from = "[data-all-games]") {
      const tile = { dataset: { game: id } };
      document.querySelector(from).dispatchEvent({ type: "click", target: { closest: () => tile } });
    },
    tiles(from) { return document.querySelector(from).children.map((node) => node.dataset.game); },
    visible(on) {
      document.hidden = !on;
      document.dispatchEvent({ type: "visibilitychange" });
    },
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

test("B3 a live game keeps the panel moving, and it rests once the game ends", () => {
  const p = load();
  const idle = () => p.document.documentElement.classList.contains("usage-idle");
  p.game(card(66, 60));
  p.advance(300000);
  p.game(card(66, 60));
  assert.equal(idle(), false);
  p.game(card(68, 60));
  assert.equal(p.score("home"), "68");
  assert.equal(p.events.length, 1);
  p.game(card(68, 60, { state: "final", status: "final" }));
  p.advance(300000);
  assert.equal(idle(), true);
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

const first = card(60, 60, { id: "game-a|100" });
const second = card(80, 70, { id: "game-b|100" });
const reply = (p, cards, selected, favorites) => p.global.usageBasketballScores({ league: "NBA", cards, selected, favorites });
const favorite = (p, side) => p.team(side).querySelector("[data-favorite]");
const pressed = (button) => button.getAttribute("aria-pressed");

test("a queued score reply shows a placeholder until scores arrive or the feed stops waiting", () => {
  const p = load();
  const hint = p.document.querySelector(".score-waiting");
  let invalidations = 0;
  p.global.usageInvalidateContentHeight = () => invalidations++;
  const scores = (cards, waiting, league = "NBA") =>
    p.global.usageBasketballScores({ league, cards, selected: cards[0]?.id, waiting });
  assert.equal(hint.hidden, true);
  scores([], true);
  assert.equal(hint.hidden, false);
  assert.equal(p.gameBox.querySelector(".duel").hidden, true);
  assert.equal(invalidations, 1);
  scores([], true);
  assert.equal(invalidations, 1);
  scores([first], true);
  assert.equal(hint.hidden, true);
  assert.equal(p.gameBox.querySelector(".duel").hidden, false);
  assert.equal(invalidations, 2);
  scores([], true);
  scores([]);
  assert.equal(hint.hidden, true);
  assert.equal(invalidations, 4);
});

test("B11 toggles each favorite immediately and reconciles with the bridge without changing games", () => {
  const p = load({ bridge: true });
  reply(p, [first, second], first.id, ["celtics"]);
  const home = favorite(p, "home"), away = favorite(p, "away");
  assert.deepEqual([pressed(home), pressed(away)], ["false", "true"]);
  p.click({ "[data-favorite]": home });
  assert.equal(pressed(home), "true");
  p.click({ "[data-favorite]": away });
  assert.equal(pressed(away), "false");
  assert.equal(p.score("home"), "60");
  assert.deepEqual(p.messages, [
    { action: "basketball_scores" },
    { action: "set_score_favorite", team: "lakers", on: true },
    { action: "set_score_favorite", team: "celtics", on: false },
  ]);
  reply(p, [first, second], first.id, ["celtics"]);
  assert.deepEqual([pressed(home), pressed(away)], ["false", "true"]);
  for (const [language, [add, remove, next]] of Object.entries(scoreStrings)) {
    p.global.usageSetLanguage(language);
    assert.deepEqual([home.title, home.getAttribute("aria-label"), away.title, away.getAttribute("aria-label")], [add, add, remove, remove]);
    assert.equal(p.gameBox.querySelector("[data-next-game]").title, next);
  }
});

test("B12 the demo keeps favorites in the page across score updates", () => {
  const p = load();
  reply(p, [first], first.id);
  const home = favorite(p, "home");
  p.click({ "[data-favorite]": home });
  reply(p, [first], first.id);
  assert.equal(pressed(home), "true");
  p.click({ "[data-favorite]": home });
  assert.equal(pressed(home), "false");
  assert.deepEqual(p.messages, []);
});

test("B13 follows selection, cycles cached games with a native button, and retains a manual selection by ID", () => {
  const p = load({ bridge: true });
  const next = p.gameBox.querySelector("[data-next-game]");
  assert.match(html, /<button type="button" data-next-game aria-controls="all-games" aria-expanded="false" hidden>/);
  reply(p, [first, second], second.id, []);
  assert.equal(p.score("home"), "80");
  assert.equal(next.textContent, "2/2 ▼");
  assert.equal(next.hidden, false);
  reply(p, [first, second], first.id, []);
  assert.equal(next.textContent, "1/2 ▼");
  p.click({ a: p.gameBox.querySelector("a") });
  assert.equal(p.messages.length, 1);
  assert.equal(p.score("home"), "60");
  p.click();
  assert.equal(p.score("home"), "60");
  assert.equal(next.textContent, "1/2 ▲");
  assert.deepEqual(p.tiles("[data-all-games]"), [first.id, second.id]);
  assert.equal(p.messages.length, 1);
  p.pick(second.id);
  assert.equal(p.score("home"), "80");
  assert.deepEqual(p.messages.slice(-1), [{ action: "basketball_scores", game: second.id }]);
  reply(p, [second, first], first.id, []);
  assert.equal(p.score("home"), "80");
  assert.equal(next.textContent, "1/2 ▼");
  p.click({ "[data-next-game]": next });
  p.pick(first.id);
  assert.equal(p.score("home"), "60");
  p.pick(second.id, "[data-around]");
  assert.equal(p.score("home"), "80");
  assert.deepEqual(p.messages.slice(-2), [first, second].map(({ id }) => ({ action: "basketball_scores", game: id })));
  reply(p, [first], first.id, []);
  assert.equal(p.score("home"), "60");
  assert.equal(next.hidden, true);
  p.click();
  assert.equal(p.messages.length, 4);
  reply(p, [first, second], first.id, []);
  assert.equal(p.score("home"), "60");
  reply(p, [], null, []);
  assert.equal(p.gameBox.querySelector(".duel").hidden, true);
});

test("the game picker lists every game and keeps the one just left in the first tile", () => {
  const p = load();
  const games = Array.from({ length: 12 }, (_, i) => ({ ...first, id: `game-${i}` }));
  const all = p.document.querySelector("[data-all-games]");
  const key = (name) => p.document.dispatchEvent({ type: "keydown", key: name });
  reply(p, games, "game-0", []);
  assert.deepEqual(p.tiles("[data-around]"), ["game-1", "game-2", "game-3"]);
  assert.equal(all.hidden, true);
  p.click();
  assert.equal(all.hidden, false);
  assert.equal(p.tiles("[data-all-games]").length, 12);
  p.pick("game-9");
  assert.equal(all.hidden, true);
  assert.deepEqual(p.tiles("[data-around]"), ["game-0", "game-1", "game-2"]);
  p.pick("game-0", "[data-around]");
  assert.deepEqual(p.tiles("[data-around]"), ["game-9", "game-1", "game-2"]);
  p.click();
  key("Escape");
  assert.equal(all.hidden, true);
  p.click();
  reply(p, [games[0]], "game-0", []);
  assert.equal(all.hidden, true);
  assert.equal(p.document.querySelector("[data-around]").hidden, true);
});

test("B14 switching game IDs clears pending baskets and baselines unrelated scores", () => {
  const p = load();
  reply(p, [first, second], first.id);
  reply(p, [{ ...first, home: { ...first.home, score: 67 }, away: { ...first.away, score: 66 } }, second], first.id);
  for (let i = 0; !p.view().forced && i < 400; i++) p.tick();
  assert.ok(p.view().forced && p.view().queue.length >= 2);
  const count = p.events.length;
  p.pick(second.id);
  assert.equal(p.score("home"), "80");
  assert.equal(p.view().forced, null);
  assert.equal(p.view().queue.length, 0);
  assert.equal(p.events.length, count);
});

test("B15 a long absence returns to the first card and clears the manual request", () => {
  const p = load({ bridge: true });
  reply(p, [first, second], first.id, []);
  p.pick(second.id);
  p.visible(false);
  p.advance(60000);
  p.visible(true);
  assert.equal(p.score("home"), "80");
  assert.deepEqual(p.messages.slice(-1), [{ action: "basketball_scores", game: second.id }]);
  p.visible(false);
  p.advance(60001);
  p.visible(true);
  assert.equal(p.score("home"), "60");
  assert.deepEqual(p.messages.slice(-1), [{ action: "basketball_scores" }]);
  reply(p, [first, second], second.id, []);
  assert.equal(p.score("home"), "80");
});

test("B16 localizes pregame records, preserves unknowns and restores live quarters", () => {
  const p = load();
  const next = { ...first, state: "next", home: { ...first.home, record: { w: 23, l: 0 } }, away: { ...first.away, record: null } };
  const cells = (side) => p.team(side).querySelector(".qs").nodes.map((node) => node.textContent);
  const label = p.gameBox.querySelector(".mid");
  reply(p, [next], next.id);
  assert.equal(label.hidden, true);
  for (const [language, [, , , record]] of Object.entries(scoreStrings)) {
    p.global.usageSetLanguage(language);
    assert.deepEqual(cells("home"), [record.replace("{w}", "23").replace("{l}", "0")]);
    assert.deepEqual(cells("away"), ["–"]);
  }
  reply(p, [first], first.id);
  assert.equal(label.hidden, false);
  assert.deepEqual(cells("home"), ["28", "18", "10", "–"]);
});

test("B17 a cached card shown on return preserves the 180-second score baseline", () => {
  const p = load();
  reply(p, [first, second], first.id);
  p.pick(second.id);
  p.visible(false);
  p.advance(180001);
  p.visible(true);
  assert.equal(p.score("home"), "60");
  const next = { ...first, home: { ...first.home, score: 66 } };
  reply(p, [next, second], first.id);
  assert.equal(p.score("home"), "66");
  assert.deepEqual(p.events, []);
  reply(p, [{ ...next, home: { ...next.home, score: 68 } }, second], first.id);
  assert.deepEqual(p.events.map(({ key, points }) => [key, points]), [["home", 2]]);
});

test("the league capsule switches in both directions even without a game", () => {
  const p = load({ bridge: true });
  const control = p.gameBox.querySelector("[data-league]");
  const leagues = ["national-basketball-association", "chinese-basketball-association"];
  for (const [index, name] of ["NBA", "CBA"].entries()) {
    p.global.usageBasketballScores({ league: leagues[index], cards: [] });
    assert.equal(control.textContent, name + " ⇄");
    p.click({ "[data-league]": control });
    assert.deepEqual(p.messages.at(-1), { action: "set_score_league", league: leagues[1 - index] });
  }
});

test("refresh shows progress, flashes success once, and returns to its icon", () => {
  const p = load({ reduced: true });
  const button = p.node("action", "refresh");
  const icon = button.querySelector("[data-refresh-icon]");
  const label = button.querySelector("[data-refresh-label]");
  const status = (footer) => p.state({ footer, language: "zh-TW" });

  status({ statusSynced: true });
  assert.equal(button.dataset.state, "idle");
  assert.equal(button.title, "↻ 立即更新");
  assert.equal(icon.hidden, false);
  assert.equal(label.textContent, "");

  status({ refreshing: true });
  assert.equal(button.dataset.state, "refreshing");
  assert.equal(icon.hidden, false);
  assert.match(label.textContent, /更新中/);
  assert.match(button.getAttribute("aria-label"), /更新中/);
  assert.match(html, /prefers-reduced-motion: reduce[^\n]+refresh-icon[^\n]+animation: none/);

  status({ statusSynced: true });
  assert.equal(button.dataset.state, "synced");
  assert.equal(icon.hidden, true);
  assert.equal(label.textContent, "✓ 已同步");
  assert.match(button.title, /已同步/);
  p.advance(1500);
  status({ statusSynced: true });
  p.advance(499);
  assert.equal(button.dataset.state, "synced");
  p.advance(1);
  assert.equal(button.dataset.state, "idle");
  assert.equal(icon.hidden, false);
  assert.equal(label.textContent, "");
});

test("a warning persists, retries on click, and cancels any success flash", () => {
  const p = load({ bridge: true });
  const button = p.node("action", "refresh");
  const label = button.querySelector("[data-refresh-label]");
  p.state({ footer: { refreshing: true } });
  p.state({ footer: { statusSynced: true } });
  p.state({ footer: { statusWarning: true, status: "Offline", showInstall: true } });
  p.advance(3000);
  assert.equal(button.dataset.state, "warning");
  assert.equal(label.textContent, "⚠ Offline");
  assert.match(button.getAttribute("aria-label"), /Offline.*立即更新/);
  assert.equal(p.node("action", "install").hidden, false);
  button.dataset.action = "refresh";
  p.document.dispatchEvent({
    type: "click",
    target: { closest: (selector) => selector === "[data-action]" ? button : null },
  });
  assert.equal(p.messages.at(-1), "refresh");
  p.state({ footer: { refreshing: true } });
  assert.equal(button.dataset.state, "refreshing");
  p.state({ footer: {} });
  assert.equal(button.dataset.state, "idle");
  assert.equal(p.node("action", "install").hidden, true);
});

test("each panel attribution has one localized sponsor link with no external sponsor URL", () => {
  const directory = path.join(__dirname, "..", "assets", "panels");
  let credits = 0;
  for (const name of fs.readdirSync(directory).filter((name) => name.endsWith(".html"))) {
    const page = read(`assets/panels/${name}`);
    assert.doesNotMatch(page, /ko-fi\.com/i, name);
    const credit = page.match(/<p class="attribution">(.*?)<\/p>/)?.[1];
    const links = [...page.matchAll(/<a\b[^>]*\bdata-action="open_sponsor"[^>]*>/g)];
    if (name === "picker.html") {
      assert.equal(credit, undefined, name);
      assert.equal(links.length, 0, name);
      continue;
    }
    assert.ok(credit, name);
    assert.equal(links.length, 1, name);
    assert.match(credit, /by lollapalooza · <a href="#" data-action="open_sponsor" data-i18n="panel_sponsor">/, name);
    credits++;
  }
  assert.equal(credits, 27);
  for (const language of ["zh-TW", "en", "zh-CN", "ja", "ko"]) {
    assert.match(i18n[language].panel_sponsor, /^☕ .+/);
    assert.equal(i18n[language].basketball_sponsor, undefined);
  }
});

for (const script of ["panel_core.js", "world_cup.html", "basketball.html"]) {
  test(`${script} prevents sponsor navigation with or without the bridge`, () => {
    const source = read(`assets/panels/${script}`);
    const listener = source.match(/^    document\.addEventListener\("click", \(event\) => \{[\s\S]*?^    \}\);/m);
    assert.ok(listener);
    let click;
    const document = { addEventListener(type, handler) { click = handler; } };
    const messages = [];
    const window = {};
    vm.runInNewContext(listener[0], {
      document, window, bridge: () => window.webkit?.messageHandlers?.usage,
    });
    const target = { closest: (selector) => selector === "[data-action]" ? { dataset: { action: "open_sponsor" } } : null };
    for (const connected of [false, true]) {
      if (connected) window.webkit = { messageHandlers: { usage: { postMessage: (body) => messages.push(JSON.parse(body)) } } };
      let prevented = false;
      click({ target, preventDefault() { prevented = true; } });
      assert.equal(prevented, true);
      assert.deepEqual(messages, connected ? [{ action: "open_sponsor" }] : []);
    }
  });
}

test("the basketball sponsor link uses the panel's bridge", () => {
  const p = load({ bridge: true });
  assert.match(html, /by lollapalooza · <a href="#" data-action="open_sponsor"/);
  let prevented = false;
  p.document.dispatchEvent({
    type: "click",
    preventDefault: () => { prevented = true; },
    target: { closest: (selector) => selector === "[data-action]" ? { dataset: { action: "open_sponsor" } } : null },
  });
  assert.equal(prevented, true);
  assert.deepEqual(p.messages.at(-1), { action: "open_sponsor" });
});
