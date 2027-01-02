const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { spawnSync } = require("node:child_process");

process.env.TZ = "Asia/Taipei";
const read = (name) => fs.readFileSync(path.join(__dirname, "..", name), "utf8");
const html = read("assets/panels/world_cup.html");
const script = /<script>([\s\S]*?)<\/script>/.exec(html)[1];
const i18n = JSON.parse(read("i18n.json"));
const favoriteStrings = {
  "zh-TW": ["設為愛隊", "取消愛隊"],
  "zh-CN": ["关注球队", "取消关注"],
  en: ["Follow this team", "Unfollow this team"],
  ja: ["お気に入りに追加", "お気に入りから外す"],
  ko: ["응원 팀으로 설정", "응원 팀 해제"],
};
for (const [language, [add, remove]] of Object.entries(favoriteStrings)) {
  Object.assign(i18n[language], { score_favorite_add: add, score_favorite_remove: remove });
}
assert.match(html, /<div class="rm-body" hidden>/);
assert.match(html, /<a class="rm-source" href="https:\/\/sportscore\.com\/"[^>]*>Powered by SportScore<\/a>/);
assert.doesNotMatch(html, /\bfetch\s*\(|\blocalStorage\b|<script[^>]*\bsrc=|<link[^>]*\bhref=/);
assert.match(html, /\.rm-row, \.rm-match-info, \.rm-stat \{[^}]*grid-template-columns: minmax\(0, 1fr\) var\(--match-center\) minmax\(0, 1fr\)/);
assert.match(html, /\.rm-leagues, \.rm-all \{[^}]*position: absolute;[^}]*top: 100%/);
assert.match(html, /\.score-waiting \{[^}]*height: var\(--match-body-height\)/);
assert.doesNotMatch(html, /\.score-used[^{}]*\{[^}]*display:\s*none/);
const check = spawnSync(process.execPath, ["--check"], { input: script, encoding: "utf8" });
assert.equal(check.status, 0, check.stderr);
assert.equal((script.match(/innerHTML/g) || []).length, 0);
assert.doesNotMatch(script, /\b(?:roundRect|structuredClone|findLast|toSorted)\b|\.at\(|\(\?<[=!]/);

function extract(start, end) {
  const a = script.indexOf(start);
  const b = script.indexOf(end, a + 1);
  assert.ok(a >= 0 && b > a, start);
  return script.slice(a, b);
}

const core = extract("    function scoreEventMinute(", "    // Names in Traditional Chinese");
const { createScoreBook, formatMinute } = vm.runInNewContext(core + "\n({createScoreBook, formatMinute})");
const fixture = (id, rev, home = 0, away = 0, events = [], state = "live") => ({
  id, rev, home: { name: "Home", slug: "arsenal", score: home, count: {} },
  away: { name: "Away", slug: "chelsea", score: away, count: {} }, events, state,
  kickoff: "2026-12-30T12:00:00Z", round: 7,
});
const event = (side, minute, kind = "goal") => ({ side, minute, kind, player: side + minute });
const plain = (value) => JSON.parse(JSON.stringify(value));

{
  const book = createScoreBook();
  book.ingest([fixture("late", 1, null)], 0);
  const known = book.ingest([fixture("late", 2, 2, 0, [event("home", 14), event("home", 22)])], 1000);
  assert.deepEqual(plain(known.news), []);
  assert.deepEqual(plain(known.matches[0].checking), { home: false, away: false });
  const third = book.ingest([fixture("late", 3, 3, 0, [14, 22, 60].map((n) => event("home", n)))], 2000);
  assert.deepEqual(plain(third.news.map((n) => [n.kind, n.nth])), [["goal", 3]]);

  book.ingest([fixture("same", 1)], 0);
  assert.equal(book.ingest([fixture("same", 2, 1)], 1000).matches[0].checking.home, true);
  const waited = book.ingest([fixture("same", 2, 1)], 61000);
  assert.deepEqual(plain(waited.news.map((n) => n.kind)), ["goal"]);
  assert.equal(waited.matches[0].checking.home, false);
  assert.deepEqual(plain(book.ingest([fixture("same", 2, 1)], 62000).news), []);
}

{
  const book = createScoreBook();
  const put = (now, ...matches) => plain(book.ingest(matches, now));
  assert.deepEqual(put(0, fixture("a", 1), fixture("b", 1, 2)).news, []);
  const pending = put(100, fixture("a", 2, 1));
  assert.deepEqual(pending.matches[0].checking, { home: true, away: false });
  assert.equal(put(100000, fixture("a", 1)).matches[0].home.score, 1);
  assert.deepEqual(put(100001, fixture("a", 2, 1, 0, [event("home", 1)])).news, []);
  const correction = put(100002, fixture("a", 3, 0, 1));
  assert.deepEqual(correction.news.map((n) => [n.kind, n.side, n.nth]), [["ruledOut", "home", 1]]);
  assert.ok(correction.news[0].cancels);
  assert.deepEqual(correction.matches[0].checking, { home: false, away: true });
  assert.equal(put(145001, fixture("a", 4, 0, 2)).news.length, 0);
  const first = put(145002, fixture("a", 5, 0, 2));
  assert.deepEqual(first.news.map((n) => [n.kind, n.nth, n.event, n.at]), [["goal", 1, null, 145002]]);
  assert.deepEqual(first.matches[0].checking, { home: false, away: true });
  const final = put(145003, fixture("a", 6, 0, 2, [], "done"));
  assert.deepEqual(final.news.map((n) => n.kind), ["goal", "end"]);
  const undone = put(145004, fixture("a", 7, 0, 0, [], "done"));
  assert.deepEqual(undone.news.map((n) => n.cancels), [first.news[0].id, final.news[0].id]);
  assert.equal(new Set([...first.news, ...final.news, ...undone.news].map((n) => n.id)).size, 5);
  assert.equal(put(145005, fixture("b", 2, 3)).matches[0].checking.home, true);
  put(145006);
  assert.deepEqual(put(145005 + 6 * 36e5 + 1, fixture("b", 1, 0)).matches[0].checking, { home: false, away: false });
  assert.equal(put(145005 + 6 * 36e5 + 2, fixture("b", 1, 0)).matches[0].home.score, 0);
}
{
  const book = createScoreBook();
  book.ingest([fixture("a", 1), fixture("b", 1)], 0);
  const { news } = plain(book.ingest([
    fixture("a", 2, 2, 1, [event("home", 36, "own"), event("away", 35, "pen"), event("home", 26)], "half"),
    fixture("b", 2, 0, 0, [event("away", 30, "red")]),
  ], 1));
  assert.deepEqual(news.map((n) => [n.kind, n.matchId, n.nth, n.event?.minute]), [
    ["goal", "a", 1, 26], ["red", "b", undefined, 30], ["goal", "a", 1, 35], ["goal", "a", 2, 36],
    ["half", "a", undefined, undefined],
  ]);
  assert.equal(book.ingest([fixture("a", 3, 2, 1, [], "live")], 2).news[0].kind, "resume");
  assert.equal(formatMinute(105, false), "90+15'");
  assert.equal(formatMinute(105, true), "105'");
  assert.equal(formatMinute("45+2", false), "45+2'");
}

function panel({ bridge = false, hidden = false, folded, reduced = false } = {}) {
  const timers = new Map();
  const requests = [];
  const messages = [];
  const invalidations = [];
  const lettering = [];
  const elements = new Map();
  const listeners = new Map();
  let next = 0;
  function node() {
    const classes = new Set();
    const children = new Map();
    const attributes = new Map();
    return {
      listeners: new Map(), hidden: false, style: { setProperty(key, value) { this[key] = value; } },
      textContent: "", dataset: {}, contents: [],
      querySelectorAll(key) { return key === "[data-league]" ? this.contents : [node(), node()]; },
      focus() { document.activeElement = this; },
      contains(n) { return this.contents.includes(n); },
      querySelector(key) { if (!children.has(key)) children.set(key, node()); return children.get(key); },
      classList: {
        add(...names) { names.forEach((n) => classes.add(n)); },
        remove(...names) { names.forEach((n) => classes.delete(n)); },
        contains(n) { return classes.has(n); },
        toggle(n, on) { if (on) classes.add(n); else classes.delete(n); },
      },
      setAttribute(k, v) { attributes.set(k, v); },
      getAttribute(k) { return attributes.get(k); },
      appendChild(n) { this.contents.push(n); return n; },
      replaceChildren(...n) { this.contents = n; },
      addEventListener(name, cb) { this.listeners.set(name, cb); },
    };
  }
  const document = {
    hidden, documentElement: node(), body: node(), createElement: node, createElementNS: node,
    addEventListener(name, cb) {
      const earlier = listeners.get(name);
      listeners.set(name, earlier ? (e) => { earlier(e); cb(e); } : cb);
    },
    querySelector(key) { if (!elements.has(key)) elements.set(key, node()); return elements.get(key); },
    getElementById(key) { return this.querySelector("#" + key); },
  };
  const matchCard = document.querySelector(".real-match");
  const favorite = (side) => matchCard.querySelector(`.rm-${side}-info`).querySelector("[data-favorite]");
  matchCard.querySelector(".rm-body").hidden = true;
  matchCard.querySelector(".rm-leagues").hidden = true;
  matchCard.querySelector(".rm-all").hidden = true;
  document.querySelector("[data-share-menu]").hidden = true;
  document.querySelector(".score-waiting").hidden = true;
  for (const side of ["home", "away"]) favorite(side).dataset.favorite = side;
  const animations = [];
  const ctx = vm.createContext({
    document, fixture, event, now: 100000,
    I18N: i18n,
    webkit: bridge ? { messageHandlers: { usage: { postMessage: (body) => messages.push(JSON.parse(body)) } } } : undefined,
    usageInvalidateContentHeight() { invalidations.push(true); },
    Date: class extends Date {
      constructor(...args) { super(...(args.length ? args : [ctx.now])); }
      static now() { return ctx.now; }
    },
    performance: { now: () => ctx.now },
    setTimeout(cb, delay) { timers.set(++next, { cb, at: ctx.now + delay }); return next; },
    clearTimeout(id) { timers.delete(id); },
    setInterval(cb) { listeners.set("footer", cb); },
    clearInterval() { listeners.delete("footer"); },
    usageRunFrames(ms) { requests.push(ms); },
    ballCtx: new Proxy({}, { get: (obj, key) => obj[key] || ((name) => { if (key === "fillText") lettering.push(name); return { width: 40 }; }) }),
    matchMedia: () => ({ matches: reduced }),
    ballCanvas: { animate(...args) { animations.push(args); } },
  });
  ctx.window = ctx;
  vm.runInContext(`
    let currentLanguage = "zh-TW", width = 480, height = 500, pitchTopY = 250, pitchBottomY = 430;
    const drawPitch = () => {}, pixelRatio = 2, nameplateCanvas = { getContext: () => ballCtx };
    let nameplateKey = "";
    let latestState = null, projectRange = "1d";
    const root = document.documentElement;
    const FALLBACK_LANGUAGE = "en";
    const applyStaticText = () => {};
    const soccerAction = () => {};
    const getComputedStyle = () => ({ getPropertyValue: (name) => root.style[name] || name });
    const renderProjects = () => {}, applyFooter = () => {};
    let seed = 521;
    Math.random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  ` + extract("    function languageTable(", "    function projectRangeLabel(")
    + extract("    function renderResetLine(", "    function projectMarkup(")
    + extract("    const TOOLS = {", "    window.usageApplyState =")
    + extract("    const ball = {", "    function drawGroundShadow(")
      .replace("{{WORLD_CUP_FOLDED}}", folded ?? "{{WORLD_CUP_FOLDED}}")
    + extract("    function resetBall(", "    function syncPitchLayoutIfNeeded(")
    + extract("    window.usageSetLanguage =", "    function renderResetLine(")
    + extract("    window.usageApplyState =", '    document.addEventListener("click"')
    + script.slice(script.lastIndexOf("    requestFootballScores();"))
    + `
    const put = (...list) => usageApplyScores(list);
    const tick = () => { pumpScoreNews(); updateBall(1); updatePlayers(1); };
    const snapshot = () => [
      scoreCurrent()?.id, stage.act?.kind, real.call?.kind, real.celebration?.side,
    ];
  `, ctx);
  const run = (code) => vm.runInContext(code, ctx);
  function advance(ms) {
    ctx.now += ms;
    for (const [id, timer] of timers) {
      if (timer.at > ctx.now) continue;
      timers.delete(id);
      timer.cb();
    }
  }
  const frame = new vm.Script("tick()");
  function frames(n) {
    for (let i = 0; i < n; i++) {
      advance(1000 / 60);
      frame.runInContext(ctx);
    }
  }
  function click(targets = {}) {
    matchCard.listeners.get("click")({ target: { closest: (selector) => targets[selector] } });
  }
  function visible(on) {
    document.hidden = !on;
    listeners.get("visibilitychange")();
  }
  return { run, frames, advance, timers, listeners, document, requests, lettering, messages, invalidations, favorite, click, visible, animations };
}

{
  // The away side changes only when the shirts clash, as in real life.
  const p = panel();
  const worn = (home, away) => plain(p.run(`(() => {
    const { claude, codex } = kitsFor({ home: { slug: "${home}" }, away: { slug: "${away}" } });
    const kits = CLUBS["${away}"] ? CLUBS["${away}"].slice(5) : UNKNOWN_KITS;
    return [kits.findIndex((kit) => readKit(kit).main === codex.main), colourGap(claude.mark, codex.mark) > 90];
  })()`));
  assert.deepEqual(worn("manchester-united", "chelsea"), [0, true]);
  assert.deepEqual(worn("manchester-united", "nottingham-forest"), [1, true]);
  assert.deepEqual(worn("newcastle-united", "tottenham-hotspur"), [2, true]);
  assert.deepEqual(worn("crystal-palace", "arsenal"), [0, true]);
  assert.deepEqual(worn("no-such-club", "another-unknown"), [1, true]);
}

{
  // REPORT 1: the shot must be interrupted before the ball crosses.
  const p = panel();
  p.run('put(fixture("a", 1)); put(fixture("a", 2, 1, 0, [event("home", 4)])); for (let i = 0; !match.trueGoal && i < 500; i++) tick(); if (!match.trueGoal) throw Error("Goal did not fire")');
  p.run('put(fixture("a", 3, 1, 0, [event("home", 4)], "half"))');
  assert.deepEqual(plain(p.run('[match.trueGoal, match.shot, match.owner, stage.act, real.call.kind]')), [false, false, null, null, "goal"]);
  p.run('put(fixture("a", 4, 1, 0, [event("home", 4)]))');
  p.frames(800);
  assert.equal(p.run("players.filter((p) => !p.leaving).length"), 14);
  assert.ok(p.run("match.owner || Math.abs(ball.vu) + Math.abs(ball.vv) > 0"));
}
{
  // REPORT 3: repeated revisions and the other side cannot confirm an old wait.
  const p = panel();
  p.run('put(fixture("a", 1)); put(fixture("a", 2, 1))');
  p.advance(60000);
  p.run('put(fixture("a", 2, 1)); put(fixture("a", 3, 0, 1))');
  assert.equal(p.run("real.call.kind"), "ruledOut");
  assert.equal(p.run("scoreCurrent().checking.away"), true);
  assert.equal(p.run("real.queue.some((n) => n.kind === 'goal') || Boolean(stage.act)"), false);
}
{
  // REPORT 4: every goal has its own kick and call, across both teams and matches.
  const p = panel();
  p.run(`let calls = []; const originalCelebrate = celebrateReal;
    celebrateReal = (m, item) => { calls.push([m.id, item.side, item.nth, Math.abs(ball.u)]); originalCelebrate(m, item); };
    put(fixture("a", 1), fixture("b", 1));
    put(fixture("a", 2, 2, 1, [event("home", 11), event("away", 14), event("home", 16)]),
      fixture("b", 2, 0, 1, [event("away", 12)]));`);
  assert.equal(p.run("real.call"), null);
  p.frames(3000);
  assert.deepEqual(plain(p.run("calls")), [
    ["a", "home", 1, 0.515], ["b", "away", 1, 0.515], ["a", "away", 1, 0.515], ["a", "home", 2, 0.515],
  ]);
}
{
  // REPORT 5: cancellation works while queued, mid-flight, and during celebration.
  for (const timing of ["queued", "flight", "shown"]) {
    const p = panel();
    p.run('put(fixture("a", 1));');
    if (timing === "queued") p.document.hidden = true;
    p.run('put(fixture("a", 2, 1, 0, [event("home", 10)]));');
    if (timing === "flight") p.run('for (let i = 0; !match.trueGoal && i < 500; i++) tick(); if (!match.trueGoal) throw Error("Goal did not fire")');
    if (timing === "shown") {
      p.frames(420);
      assert.equal(p.run("real.celebration.side"), "home");
    }
    p.run('put(fixture("a", 3))');
    assert.deepEqual(plain(p.run("[real.call.kind, real.celebration, stage.act, Boolean(match.trueGoal), real.queue.length]")),
      ["ruledOut", null, null, false, 0]);
  }
}
{
  // REPORT 6: stale fade callbacks are harmless even when invoked after cancellation.
  const p = panel();
  p.run('put(fixture("a", 1), fixture("b", 1))');
  p.advance(40000);
  assert.equal(p.run("real.fading"), true);
  const stale = [...p.timers.values()][0].cb;
  p.run('put(fixture("a", 2, 1, 0, [event("home", 4)]), fixture("b", 1))');
  stale();
  assert.deepEqual(plain(p.run("snapshot().slice(0,2)")), ["a", "goal"]);
  p.frames(900);
  p.advance(40000);
  assert.equal(p.run("real.fading"), true);
  const cleared = [...p.timers.values()][0].cb;
  p.run("usageApplyScores(null)");
  cleared();
  assert.equal(p.run("matchBody.hidden"), true);
}
{
  // REPORT 8: waking discards both a partially played goal and a waiting goal.
  const p = panel();
  p.run('put(fixture("a", 1)); put(fixture("a", 2, 2, 0, [event("home", 1), event("home", 2)])); for (let i = 0; !match.trueGoal && i < 500; i++) tick(); if (!match.trueGoal) throw Error("Goal did not fire")');
  p.advance(3600000);
  p.listeners.get("visibilitychange")();
  assert.deepEqual(plain(p.run("[real.queue.length, stage.act, real.call, match.trueGoal]")), [0, null, null, false]);
  p.frames(600);
  assert.equal(p.run("real.celebration"), null);
}
{
  // REPORT 9: a cross-match red card uses the latest squad size and clears on interruption.
  const p = panel();
  p.run('put(fixture("a", 1), fixture("b", 1)); put(fixture("a", 1), fixture("b", 2, 0, 1, [event("home", 2, "red"), event("away", 3)]))');
  p.frames(5);
  assert.deepEqual(plain(p.run('[stage.id, stage.reds.claude, players.filter((p) => p.team === "claude" && !p.leaving).length, players.filter((p) => p.card).length]')), ["b", 1, 6, 1]);
  p.run('put(fixture("a", 1), fixture("b", 3, 0, 1, [event("home", 2, "red"), event("away", 3)], "half"))');
  assert.equal(p.run("players.some((p) => p.card)"), false);
}
{
  // REPORT 10 and 13: final score stays visible, with a language-independent celebration.
  const p = panel();
  p.run('put(fixture("a", 1), fixture("b", 1)); put(fixture("a", 2, 1, 0, [], "done"), fixture("b", 1))');
  assert.deepEqual(plain(p.run("snapshot()")), ["a", undefined, "goal", "home"].map((x) => x ?? null));
  for (const [language, call] of Object.entries({
    "zh-TW": "進球! 兵工廠", "zh-CN": "进球! 阿森纳", ja: "アーセナル、ゴール！", ko: "아스널 골!", en: "Goal! Arsenal",
  })) {
    p.run(`usageSetLanguage(${JSON.stringify(language)})`);
    assert.equal(p.run("scoreCallText()"), call);
  }
  p.run('usageSetLanguage("en"); put(fixture("a", 2, 1, 0, [], "done"), fixture("b", 1)); drawGoalCall(1)');
  assert.equal(p.run('scoreElement(".rm-home").classList.contains("rm-scored")'), true);
  assert.equal(p.lettering.pop(), "Goal! Arsenal");
  assert.equal(p.run('foldChip.textContent'), "Hide");
  p.run('usageApplyState({ language: "zh-TW" })');
  assert.equal(p.run('foldChip.textContent'), "收起");
  assert.equal(p.run('scoreElement(".rm-state").textContent'), "比賽結束");
  p.advance(19999);
  assert.equal(p.run("scoreCurrent().id"), "a");
  p.advance(1);
  p.advance(230);
  assert.equal(p.run("scoreCurrent().id"), "b");
}
{
  // REPORT 14: excess moments request animation only as they actually start.
  const p = panel();
  p.run(`put(fixture("a", 1)); const many = fixture("a", 2);
    many.home.count = many.away.count = { corners: 30, on: 30, off: 30, yellow: 30, subs: 30, danger: 200 };
    put(many);`);
  assert.equal(p.run("real.queue.length"), 6);
  assert.equal(p.requests.filter((ms) => ms === 10000).length, 1);
  assert.ok(p.requests.every((ms) => ms <= 40000));
}

{
  const p = panel();
  p.run(`put(fixture("a", 1)); const next = fixture("a", 2);
    next.home.count = { corners: 1 }; put(next);`);
  // Defenders walk to their marks: nobody jumps, and all stand 9.15 m off when the kick is taken.
  p.frames(1);
  const spots = () => plain(p.run("players.map((p) => [p.u, p.v])"));
  let ready = 0, before = spots();
  for (let i = 0; i < 400; i++) {
    p.frames(1);
    const after = spots();
    after.forEach(([u, v], n) => assert.ok(Math.hypot(u - before[n][0], v - before[n][1]) < 0.012, `player ${n} jumped at frame ${i}`));
    before = after;
    if (!p.run('stage.act?.kind === "corner" && stage.act.age > 225')) continue;
    ready++;
    const nearest = p.run("Math.min(...players.filter((p) => p.team !== stage.cornerTeam).map((p) => Math.hypot((p.u - ball.u) * 105, (p.v - ball.v) * 68)))");
    assert.ok(nearest >= 9.15, `a defender stands ${nearest} m from the corner`);
  }
  assert.ok(ready > 0);
}
{
  const p = panel();
  p.run(`
    let frameCount = 0, goalsPlayed = 0, state = "live", rev = 0;
    const tally = [0, 0], incidents = [], reds = [0, 0];
    const counts = [{}, {}];
    const current = () => {
      const m = fixture("stress", ++rev, ...tally, [...incidents], state);
      m.home.count = { ...counts[0] }; m.away.count = { ...counts[1] };
      return m;
    };
    put(current());
    const celebrateOriginal = celebrateGoal;
    celebrateGoal = () => {
      if (!match.trueGoal || stage.act?.kind !== "goal" || !stage.act.fired
          || Math.sign(ball.u) !== attackSign(stage.act.team)) throw Error("Unconfirmed pitch goal");
      goalsPlayed++;
      celebrateOriginal();
    };
    let previousScene, duration = 0;
    function stress() {
      if (frameCount++ % 98 === 0) {
        const i = Math.random() < 0.5 ? 0 : 1;
        const side = i ? "away" : "home";
        const action = Math.floor(Math.random() * 10);
        if (action === 0) {
          tally[i]++;
          incidents.push(event(side, frameCount));
        } else if (action === 1 && tally[i]) {
          tally[i]--;
          for (let j = incidents.length - 1; j >= 0; j--) {
            if (incidents[j].side === side && incidents[j].kind === "goal") { incidents.splice(j, 1); break; }
          }
        } else if (action === 2) {
          state = state === "live" ? "half" : "live";
        } else if (action === 3 && reds[i] < 4) {
          reds[i]++;
          incidents.push(event(side, frameCount, "red"));
        } else {
          const key = ["corners", "on", "off", "attacks", "yellow", "subs"][action % 6];
          counts[i][key] = (counts[i][key] || 0) + 1;
        }
        put(current());
      }
      tick();
      if (stage.act !== previousScene) { previousScene = stage.act; duration = 0; }
      if (stage.act && ++duration > 720) throw Error("Scene exceeded 12 seconds");
      if (![ball.u, ball.v, ball.vu, ball.vv, ball.x, ball.y, ball.angle].every(Number.isFinite)
          || players.some((p) => ![p.u, p.v, p.x, p.y, p.scale, p.stridePhase].every(Number.isFinite))) {
        throw Error("Non-finite pitch coordinates at frame " + frameCount);
      }
    }
  `);
  const batch = new Array(1000).fill("now += 1000/60; stress();").join("\n");
  for (let i = 0; i < 12; i++) p.run(batch);
  assert.equal(p.run("frameCount"), 12000);
  assert.ok(p.run("goalsPlayed") > 0);
}

{
  const p = panel();
  p.run('now = Date.parse("2026-12-27T16:00:00Z"); put(fixture("a", 1, null, null, [], "next"))');
  for (const [language, label] of Object.entries({
    "zh-TW": "12/30 週三", "zh-CN": "12/30 周三", ja: "12/30(水)", ko: "12/30(수)", en: "Wed 30 Dec",
  })) {
    p.run(`usageSetLanguage(${JSON.stringify(language)})`);
    assert.equal(p.run('scoreElement(".rm-state").textContent'), label);
  }
  p.run('now = Date.parse("2026-12-29T15:59:59Z"); paintRealFoot()');
  assert.equal(p.run('scoreElement(".rm-state").textContent'), "Tomorrow");
  p.advance(1100);
  p.listeners.get("footer")();
  assert.equal(p.run('scoreElement(".rm-state").textContent'), "Today");
  p.run(`const label = scoreElement(".rm-state");
    Object.defineProperty(label, "textContent", { get: () => "Today", set: () => { throw Error("Unchanged label written"); } });`);
  p.listeners.get("footer")();
}

{
  // Before kick-off the card shows how both sides have been doing, or only the ground if either is unknown.
  const p = panel();
  const rank = (form) => `{ pos: 3, pts: 38, form: "${form}", w: 12, d: 2, l: 4, gf: 39, ga: 22 }`;
  p.run(`const next = fixture("a", 1, null, null, [], "next"); next.venue = "Ground";
    next.home.rank = ${rank("WLLDW")}; next.away.rank = ${rank("DW")}; put(next)`);
  assert.deepEqual(plain(p.run('scoreElement(".rm-form-home").contents.map((dot) => dot.dataset.result)')), [..."WLLDW"]);
  assert.equal(p.run('scoreElement(".rm-form-away").contents.length'), 2);
  assert.equal(p.run('scoreElement(".rm-record-home").textContent'), "12–2–4");
  assert.equal(p.run('scoreElement(".rm-goals-away").textContent'), "39–22");
  p.run('const shown = []; const original = paintBuildUp; paintBuildUp = (m, show) => { shown.push(Boolean(show)); original(m, show); }');
  p.run('paintRealMatch(); next.away.rank = { pos: 3, pts: 38 }; put({ ...next, rev: 2 }); put(fixture("a", 3))');
  assert.deepEqual(plain(p.run("shown")), [true, false, false]);
}
{
  // A spent week stops a team even while its 5-hour window reads 0%.
  const p = panel();
  const row = (percent) => ({ available: true, percent, resetText: "soon", warning: true });
  const apply = (weekly) => p.run(`usageApplyState(${JSON.stringify({
    language: "zh-TW", claude: { session: row(0), weekly: row(weekly) }, codex: { session: row(0), weekly: row(6) },
  })})`);
  apply(100);
  assert.deepEqual(plain(p.run("spent")), { claude: true, codex: false });
  assert.equal(p.run('teamRows(latestState, "claude").session.resetText'), i18n["zh-TW"].football_week_spent);
  assert.equal(p.run('teamRows(latestState, "codex").session.resetText'), "soon");
  apply(99);
  assert.equal(p.run("spent.claude"), false);
  assert.equal(p.run('teamRows(latestState, "claude").session.resetText'), "soon");
}

const leagueClubs = {
  "english-premier-league": `
    arsenal manchester-city brighton-hove-albion liverpool aston-villa
    leeds-united brentford chelsea hull-city newcastle-united
    tottenham-hotspur bournemouth-afc nottingham-forest everton sunderland
    coventry-city fulham ipswich-town crystal-palace manchester-united
  `.trim().split(/\s+/),
  "spanish-la-liga": `
    fc-barcelona real-madrid atletico-madrid real-betis sevilla-fc
    athletic-club villarreal-cf real-sociedad deportivo-alaves rcd-espanyol-de-barcelona
    rayo-vallecano racing-santander rc-deportivo ca-osasuna valencia-cf
    getafe rc-celta levante elche-cf malaga
  `.trim().split(/\s+/),
  "italian-serie-a": `
    lazio inter-milan ac-milan as-roma como
    juventus frosinone bologna atalanta napoli
    torino monza cagliari genoa sassuolo
    lecce fiorentina udinese venezia parma
  `.trim().split(/\s+/),
  "bundesliga": `
    bayer-04-leverkusen sc-freiburg borussia-dortmund fc-bayern-munich rb-leipzig
    fc-augsburg sv-07-elversberg eintracht-frankfurt tsg-hoffenheim sv-werder-bremen
    fc-koln 1-fsv-mainz-05 vfb-stuttgart hamburger-sv sc-paderborn-07
    schalke-04 1-fc-union-berlin borussia-monchengladbach
  `.trim().split(/\s+/),
  "french-ligue-1": `
    paris-saint-germain marseille paris-fc lyon as-monaco
    stade-rennais-fc losc-lille lorient stade-brestois-29 rc-lens
    ogc-nice toulouse-fc le-mans troyes rc-strasbourg-alsace
    aj-auxerre angers-sco havre-athletic-club
  `.trim().split(/\s+/),
  "uefa-champions-league": `
    real-madrid fc-barcelona paris-saint-germain como real-betis
    borussia-dortmund liverpool sporting-cp arsenal aston-villa
    manchester-city galatasaray inter-milan fc-porto club-brugge
    villarreal-cf fenerbahce fc-bayern-munich atletico-madrid manchester-united
    fc-shakhtar-donetsk lask-linz vfb-stuttgart viking napoli
    rb-leipzig losc-lille fk-bodoglimt as-roma rc-lens
    psv-eindhoven sk-slavia-praha aek-athens feyenoord sabah-baku
    slovan-bratislava
  `.trim().split(/\s+/),
};

{
  const expected = [...new Set(Object.values(leagueClubs).flat())].sort();
  const p = panel();
  assert.deepEqual(plain(p.run("Object.keys(CLUBS).sort()")), expected);
  p.run(`
    for (const [slug, club] of Object.entries(CLUBS)) {
      const [names, kits] = [club.slice(0, 5), club.slice(5)];
      if (names.some((name) => !name) || names[2].length > 14 || kits.length < 2
        || !kits.every((kit) => /^[0-9a-f]{6} (- -|[0-9a-f]{6} [shbvgqcdx])( [0-9a-f]{6}){3}$/.test(kit))) {
        throw Error("Malformed club: " + slug);
      }
      for (const away of [...Object.keys(CLUBS), "toString"]) {
        const { claude, codex } = kitsFor({ home: { slug }, away: { slug: away } });
        if (slug === away) continue;
        if (shirtGap(claude, codex) < 90 && overallGap(claude, codex) < 70) throw Error("Clashing kits: " + slug + " / " + away);
        if (!(colourGap(claude.mark, codex.mark) > 90)) throw Error("Clashing marks: " + slug + " / " + away);
      }
    }
  `);
  assert.equal(p.run('clubName({ slug: "toString", name: "Source Name" })'), "Source Name");
  assert.equal(p.run('kitsFor({ home: { slug: "toString" }, away: {} }).claude.main'), "#8a94a6");
  for (const [language, name] of Object.entries({
    "zh-TW": "兵工廠", "zh-CN": "阿森纳", en: "Arsenal", ja: "アーセナル", ko: "아스널",
  })) {
    p.run(`usageSetLanguage(${JSON.stringify(language)})`);
    assert.equal(p.run('clubName(fixture("a", 1).home)'), name);
    for (const league of Object.keys(leagueClubs)) {
      p.run(`usageFootballScores({ league: "${league}", matches: [fixture("a", 1)] })`);
      assert.equal(p.run('leagueButton.textContent'), i18n[language]["football_league_" + league.replace(/-/g, "_")] + " ▾");
    }
  }
}

const scoresAction = { action: "football_scores" };
const reply = (p, nextPollMs, matches = '[fixture("a", 1)]', league = "english-premier-league") =>
  p.run(`usageFootballScores({ league: "${league}", matches: ${matches}, nextPollMs: ${JSON.stringify(nextPollMs)} })`);

{
  const p = panel();
  const waiting = () => p.run("scoreWaiting.hidden");
  const emptyWaiting = 'usageFootballScores({ league: "english-premier-league", matches: [], waiting: true })';
  assert.equal(waiting(), true);
  p.run(emptyWaiting);
  assert.equal(waiting(), false);
  assert.equal(p.run("matchBody.hidden"), true);
  assert.equal(p.invalidations.length, 1);
  p.run(emptyWaiting);
  assert.equal(p.invalidations.length, 1);
  p.run('usageFootballScores({ league: "english-premier-league", matches: [fixture("a", 1)], waiting: true })');
  assert.equal(waiting(), true);
  assert.equal(p.run("matchBody.hidden"), false);
  assert.equal(p.invalidations.length, 2);
  p.run(emptyWaiting);
  reply(p, 60000, "[]");
  assert.equal(waiting(), true);
  assert.equal(p.invalidations.length, 4);
}

{
  const p = panel({ bridge: true });
  assert.deepEqual(p.messages, [scoresAction]);
  assert.equal(p.run("matchBody.hidden && stage.m === null"), true);
  p.run("drawScoreCrowd()");
  assert.deepEqual(p.lettering, ["Claude Code", "Codex"]);
  assert.equal(p.timers.size, 1);
  p.advance(44999);
  assert.equal(p.messages.length, 1);
  p.advance(1);
  assert.deepEqual(p.messages, [scoresAction, scoresAction]);
  assert.equal(p.timers.size, 1);
  p.run("usageFootballRefresh()");
  assert.equal(p.messages.length, 3);
  assert.equal(p.timers.size, 1);

  reply(p, 0);
  assert.equal(p.run("!matchBody.hidden"), true);
  assert.equal(p.run('scoreElement(".rm-state").classList.contains("rm-live")'), true);
  assert.equal(p.timers.size, 1);
  p.advance(4999);
  assert.equal(p.messages.length, 3);
  p.advance(1);
  assert.equal(p.messages.length, 4);

  reply(p, 3600001);
  p.advance(3599999);
  assert.equal(p.messages.length, 4);
  p.advance(1);
  assert.equal(p.messages.length, 5);

  for (const delay of [undefined, "5000", null]) {
    reply(p, delay);
    assert.equal(p.timers.size, 0);
    p.advance(100000);
    assert.equal(p.messages.length, 5);
  }
}

{
  const p = panel({ bridge: true, hidden: true });
  const visible = (on) => {
    p.document.hidden = !on;
    p.listeners.get("visibilitychange")();
  };
  p.run("usageFootballRefresh()");
  assert.deepEqual(p.messages, []);
  assert.equal(p.timers.size, 0);
  visible(true);
  assert.deepEqual(p.messages, [scoresAction]);

  reply(p, 20000);
  visible(false);
  p.advance(5000);
  visible(true);
  assert.equal(p.messages.length, 1);
  assert.equal(p.timers.size, 1);
  p.advance(14999);
  assert.equal(p.messages.length, 1);
  visible(false);
  p.advance(1);
  p.run("usageFootballRefresh()");
  assert.equal(p.messages.length, 1);
  assert.equal(p.timers.size, 0);
  visible(true);
  assert.equal(p.messages.length, 2);

  visible(false);
  reply(p, 3600000);
  assert.equal(p.timers.size, 0);
  p.advance(60000);
  visible(true);
  assert.equal(p.messages.length, 2);
  visible(false);
  p.advance(1);
  visible(true);
  assert.equal(p.messages.length, 3);

  visible(false);
  p.advance(45000);
  assert.equal(p.messages.length, 3);
  visible(true);
  assert.equal(p.messages.length, 4);
  assert.equal(p.timers.size, 1);
}

{
  const p = panel({ bridge: true });
  p.run(`
    const applied = [];
    const originalApply = usageApplyScores;
    usageApplyScores = (matches) => { applied.push(matches); originalApply(matches); };
  `);
  reply(p, 60000, '[fixture("shared-id", 1)]');
  reply(p, 60000, '[fixture("shared-id", 2)]');
  reply(p, 60000, '[{ ...fixture("shared-id", 3, 1, 0, [event("home", 10)]), kickoff: "2000-01-01" }]', "spanish-la-liga");
  assert.deepEqual(plain(p.run("applied.map((matches) => matches && matches[0].rev)")), [1, 2, null, 3]);
  assert.deepEqual(plain(p.run("snapshot()")), ["shared-id", null, null, null]);
  assert.equal(p.run("real.queue.length"), 0);
  assert.equal(p.run("stage.m.state"), "live");
  assert.equal(p.run('leagueButton.textContent'), "西甲 ▾");
  reply(p, undefined, "null", "spanish-la-liga");
  assert.equal(p.run("matchBody.hidden && stage.m === null"), true);
}

for (const [folded, initiallyFolded] of [[undefined, false], ["0", false], ["1", true]]) {
  const p = panel({ bridge: true, folded });
  const fold = () => p.run('document.querySelector(".standings").classList.contains("folded")');
  assert.equal(fold(), initiallyFolded);
  assert.equal(p.run('foldChip.getAttribute("aria-expanded")'), String(!initiallyFolded));
  p.run("foldChip").listeners.get("click")();
  assert.equal(fold(), !initiallyFolded);
  assert.equal(p.run('foldChip.getAttribute("aria-expanded")'), String(initiallyFolded));
  assert.deepEqual(p.messages, [scoresAction, { action: "set_world_cup_folded", folded: !initiallyFolded }]);
  assert.equal(p.invalidations.length, 1);
}

for (const bridge of [false, true]) {
  const p = panel({ bridge });
  let prevented = false;
  p.run('scoreElement(".rm-foot a")').listeners.get("click")({ preventDefault() { prevented = true; } });
  assert.equal(prevented, bridge);
  if (bridge) {
    assert.deepEqual(p.messages, [scoresAction, { action: "open_sportscore" }]);
  } else {
    p.run("usageFootballRefresh()");
    p.listeners.get("visibilitychange")();
    p.advance(3600000);
    assert.deepEqual(p.messages, []);
    assert.equal(p.timers.size, 0);
    assert.equal(p.run("matchBody.hidden"), true);
  }
}

const test = require("node:test");

function favoriteMatches(p, options = {}) {
  const { favorites = ["arsenal"], firstState = "live" } = options;
  p.run(`
    const followed = (rev = 1, home = 0, events = []) => fixture("followed", rev, home, 0, events, "${firstState}");
    const other = (rev = 1, home = 0, events = []) => {
      const game = fixture("other", rev, home, 0, events);
      game.home.slug = "everton";
      game.away.slug = "fulham";
      return game;
    };
    const feed = (matches, favorites) => usageFootballScores({ league: "english-premier-league", matches, favorites });
    feed([followed(), other()], ${JSON.stringify(favorites)});
  `);
}

test("W10 toggles a local favorite without changing matches and reconciles the native favorites", () => {
  const p = panel({ bridge: true });
  favoriteMatches(p);
  const home = p.favorite("home"), away = p.favorite("away");
  const pressed = () => [home.getAttribute("aria-pressed"), away.getAttribute("aria-pressed")];
  assert.deepEqual(pressed(), ["true", "false"]);
  p.click({ "[data-favorite]": home });
  assert.deepEqual(pressed(), ["false", "false"]);
  p.click({ "[data-favorite]": away });
  assert.deepEqual(pressed(), ["false", "true"]);
  assert.equal(p.run("scoreCurrent().id"), "followed");
  assert.deepEqual(p.messages, [scoresAction,
    { action: "set_score_favorite", team: "arsenal", on: false },
    { action: "set_score_favorite", team: "chelsea", on: true },
  ]);
  p.run('feed([followed(), other()], ["arsenal"])');
  assert.deepEqual(pressed(), ["true", "false"]);
  for (const [language, [add, remove]] of Object.entries(favoriteStrings)) {
    p.run(`usageSetLanguage("${language}")`);
    assert.deepEqual([home.title, home.getAttribute("aria-label"), away.title, away.getAttribute("aria-label")], [remove, remove, add, add]);
  }
});

test("W11 the demo holds page-local favorites across score updates", () => {
  const p = panel();
  favoriteMatches(p, { favorites: [] });
  const home = p.favorite("home");
  p.click({ "[data-favorite]": home });
  p.run("put(followed(2), other())");
  assert.equal(home.getAttribute("aria-pressed"), "true");
  p.click({ "[data-favorite]": home });
  assert.equal(home.getAttribute("aria-pressed"), "false");
  assert.deepEqual(p.messages, []);
});

test("W12 respects the native order when a favorite is about to play ahead of another live match", () => {
  const p = panel();
  favoriteMatches(p, { firstState: "next" });
  assert.equal(p.run("scoreCurrent().id"), "followed");
});

test("W13 keeps a live favorite on screen, discards other goals and keeps a match picked by hand", () => {
  const p = panel({ reduced: true });
  favoriteMatches(p);
  p.advance(45000);
  assert.equal(p.run("scoreCurrent().id"), "followed");
  assert.equal(p.run("real.fading"), false);
  p.run('feed([followed(), other(2, 1, [event("home", 10)])], ["arsenal"])');
  assert.deepEqual(plain(p.run("snapshot()")), ["followed", null, null, null]);
  assert.deepEqual(plain(p.run("real.queue")), []);
  p.click({ "a, .rm-league, .rm-leagues": {} });
  assert.equal(p.run("scoreCurrent().id"), "followed");
  p.click();
  assert.equal(p.run("matchList.hidden"), false);
  assert.equal(p.run("scoreCurrent().id"), "followed");
  assert.deepEqual(plain(p.run("matchList.contents.map((tile) => [tile.dataset.match, tile.contents[3].textContent, tile.getAttribute('aria-current')])")),
    [["followed", "0", "true"], ["other", "1", undefined]].map((row) => row.map((x) => x ?? null)));
  p.click({ "[data-match]": { dataset: { match: "other" } } });
  assert.equal(p.run("matchList.hidden"), true);
  assert.equal(p.run("scoreCurrent().id"), "other");
  assert.equal(p.run('scoreElement(".rm-score").textContent'), "1 – 0");
  assert.deepEqual(plain(p.run("snapshot()")), ["other", null, null, null]);
  assert.deepEqual(p.animations, []);
  p.advance(40000);
  p.advance(230);
  assert.equal(p.run("scoreCurrent().id"), "other");
});

test("W14 a long absence returns to the first match in the latest incoming order", () => {
  const p = panel();
  favoriteMatches(p);
  p.click({ "[data-match]": { dataset: { match: "other" } } });
  p.visible(false);
  p.advance(60000);
  p.visible(true);
  assert.equal(p.run("scoreCurrent().id"), "other");
  p.visible(false);
  p.advance(60001);
  p.visible(true);
  assert.equal(p.run("scoreCurrent().id"), "followed");
});

test("W1 trims the latest excess goals without trimming red cards or unknown scores", () => {
  const p = panel();
  p.run(`const details = [event("home", 50), event("home", 25, "red"), event("home", 20)];
    put(fixture("trim", 1, 1, 0, details));`);
  const names = () => plain(p.run('scoreElement(".rm-home-list").contents.map(row => row.contents.map(n => n.textContent).join("").trim())'));
  assert.deepEqual(names(), ["home20 20'", "home25 25'"]);
  p.run('put(fixture("trim", 2, null, 0, details))');
  assert.deepEqual(names(), ["home20 20'", "home25 25'", "home50 50'"]);
});

test("W2 orders goals and news by the base minute before stoppage time", () => {
  const book = createScoreBook();
  book.ingest([fixture("order", 1)], 0);
  const events = [91, "90+2", 46, "45+4", "45+1"].map((minute) => event("home", minute));
  const { news } = book.ingest([fixture("order", 2, 5, 0, events)], 1);
  assert.deepEqual(plain(news.map((n) => [n.nth, n.event.minute])),
    [[1, "45+1"], [2, "45+4"], [3, 46], [4, "90+2"], [5, 91]]);
});

test("W3 pairs new goals with new events when an earlier scorer is missing", () => {
  const book = createScoreBook();
  book.ingest([fixture("missing-first", 1, 1)], 0);
  const details = [event("home", 41), event("home", 40)];
  const { news } = book.ingest([fixture("missing-first", 2, 3, 0, details)], 1);
  assert.deepEqual(plain(news.map((n) => [n.nth, n.event.minute])), [[2, 40], [3, 41]]);
});

test("W3 an ambiguous incomplete list cannot highlight a player", () => {
  const p = panel();
  p.run(`const known = event("home", 23);
    put(fixture("ambiguous", 1, 2, 0, [known]));
    put(fixture("ambiguous", 2, 4, 0, [known, event("home", 42)]));`);
  p.advance(45001);
  p.run('put(fixture("ambiguous", 2, 4, 0, [known, event("home", 42)]))');
  p.frames(420);
  assert.equal(p.run("real.celebrationNews.event"), null);
  assert.equal(p.run('scoreElement(".rm-home-list").contents.some(row => row.classList.contains("rm-new") && row.contents.some(n => /^home/.test(n.textContent)))'), false);
});

test("W4 an empty lineup uses zero quota, neutral colours and a regular squad", () => {
  const p = panel();
  p.run(`usageApplyState({hideClaude:true, hideCodex:true,
    claude:{session:{available:true, percent:93}}, codex:{session:{available:true, percent:93}}}); syncPlayers();`);
  for (const team of ["claude", "codex"]) {
    assert.deepEqual(plain(p.run(`[drive("${team}"), teamLook("${team}"),
      players.filter(p => p.team === "${team}" && !p.leaving).length]`)), [0, {
      main: "#9aa0ab", shade: "#6f7580", shorts: "#3a3f49", socks: "#9aa0ab",
      call: "#dfe3ea", coat: "#7d828d", coatShade: "#565b66", scarf: "#c9ced8",
    }, 5]);
  }
});

test("W5 an overdue update establishes a baseline for every match", () => {
  const p = panel();
  p.run(`put(fixture("a", 1), fixture("b", 1), fixture("c", 1));
    put(fixture("a", 2, 1, 0, [event("home", 10)]), fixture("b", 1), fixture("c", 1));`);
  p.advance(180001);
  p.run(`put(fixture("a", 3), fixture("b", 2, 1, 0, [event("home", 40), event("away", 41, "red")], "half"), fixture("c", 1));`);
  assert.deepEqual(plain(p.run("[real.list[1].home.score, real.list[1].state, real.call, stage.act, real.queue.length]")),
    [1, "half", null, null, 0]);
  p.run('put(real.list[0], real.list[1], fixture("c", 2, 1, 0, [event("home", 52)]))');
  assert.equal(p.run("stage.act.kind"), "goal");
});

test("W6 restarts after cancellation of the celebrating goal only", () => {
  const p = panel();
  p.run(`put(fixture("a", 1)); put(fixture("a", 2, 1, 1, [event("home", 20), event("away", 25)]));`);
  for (let i = 0; i < 500 && !p.run("real.celebration"); i++) p.frames(1);
  const celebration = () => plain(p.run("[players.filter(isCheering).length, match.restartIn > 0]"));
  assert.deepEqual(celebration(), [7, true]);
  p.run('put(fixture("a", 3, 1, 0, [event("home", 20)]))');
  assert.deepEqual(celebration(), [7, true]);
  p.run('put(fixture("a", 4))');
  assert.deepEqual(celebration(), [0, false]);
  assert.equal(p.run("ball.u"), 0);
});

test("W7 only draws a score call for the selected match", () => {
  const p = panel();
  p.run(`usageSetLanguage("en"); put(fixture("a", 1), fixture("b", 1));
    scoreCall("goal", real.list[1], "home", now); now += 300; drawGoalCall(1);`);
  assert.equal(p.lettering.includes("Goal! Arsenal"), false);
  p.run('selectScore(1); drawGoalCall(1)');
  assert.equal(p.lettering[p.lettering.length - 1], "Goal! Arsenal");
});

test("W9 renders missing corners as a dash and preserves zero", () => {
  const p = panel();
  p.run(`const game = fixture("a", 1);
    game.stats = {ball:[52, 48], shots:[2, 4]};
    game.home.count.corners = null;
    game.away.count.corners = 0;
    put(game);`);
  assert.deepEqual(plain(p.run('["home", "away"].map(side => scoreElement(".rm-corners-" + side).textContent)')), ["–", "0"]);
});

test("the match list closes with Escape or an outside click and gives way to the league list", () => {
  const p = panel({ bridge: true });
  p.run('put(fixture("a", 1, 2, 1), fixture("b", 1, 0, 0, [], "next"))');
  const count = p.run("matchCount"), list = p.run("matchList");
  assert.equal(list.hidden, true);
  p.click();
  assert.equal(list.hidden, false);
  assert.equal(count.textContent, "1/2 ▲");
  assert.equal(count.getAttribute("aria-expanded"), "true");
  assert.deepEqual(plain(p.run("matchList.contents.map((tile) => [tile.contents[3].textContent, tile.contents[3].dataset.lead, tile.contents[6].textContent])")),
    [["2", "true", "1"], ["–", "false", "–"]]);
  p.listeners.get("keydown")({ key: "Escape" });
  assert.equal(list.hidden, true);
  assert.equal(p.document.activeElement, count);
  p.click();
  p.listeners.get("click")({ target: { closest: () => null } });
  assert.equal(list.hidden, true);
  p.click();
  p.run("leagueButton").listeners.get("click")();
  assert.equal(list.hidden, true);
  assert.equal(p.run("leagueList.hidden"), false);
  p.run("put()");
  assert.equal(count.hidden, true);
});

test("share shows only where the app can take the picture, and sends it once", async () => {
  assert.equal(panel().run("usageSetLanguage('en'); shareButton.hidden"), true);
  const p = panel({ bridge: true });
  p.run("usageSetLanguage('en'); footballSharePng = async () => 'cG5n'");
  const button = p.run("shareButton"), menu = p.run("shareMenu");
  button.getBoundingClientRect = () => ({ left: 1, top: 2, width: 3, height: 4 });
  assert.equal(button.hidden, false);
  assert.equal(button.textContent, "↗ Share");
  button.listeners.get("click")();
  assert.equal(menu.hidden, false);
  assert.deepEqual(menu.contents.map((node) => node.textContent), ["Post to Threads", "Post to X", "Copy Image", "Save Image", "More…"]);
  const sent = menu.contents[2].listeners.get("click")();
  await new Promise((resolve) => setImmediate(resolve));
  const { requestId, text, ...message } = p.messages.pop();
  assert.deepEqual(message, { action: "share_pal_card", target: "copy", name: "football", png: "cG5n", anchor: { x: 1, y: 2, w: 3, h: 4 } });
  assert.equal(text, i18n.en.football_share_post);
  assert.equal(button.disabled, true);
  p.run(`usageShareCardResult({ requestId: ${requestId}, success: true })`);
  await sent;
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(button.disabled, false);
  assert.equal(button.textContent, "✓");
});

test("the soccer league list opens, picks a league and closes with Escape or outside click", () => {
  const p = panel({ bridge: true });
  const button = p.run("leagueButton");
  const list = p.run("leagueList");
  const click = (node) => node.listeners.get("click")();
  assert.equal(list.hidden, true);
  click(button);
  assert.equal(button.getAttribute("aria-expanded"), "true");
  assert.equal(button.textContent, i18n["zh-TW"].football_leagues + " ▴");
  assert.equal(list.contents.length, 6);
  assert.equal(p.document.activeElement, list.contents[0]);
  assert.equal(list.contents[0].getAttribute("aria-pressed"), "true");
  p.listeners.get("keydown")({ key: "Escape" });
  assert.equal(list.hidden, true);
  assert.equal(p.document.activeElement, button);

  click(button);
  p.listeners.get("click")({ target: { closest: () => null } });
  assert.equal(list.hidden, true);

  click(button);
  click(list.contents[3]);
  assert.equal(list.hidden, true);
  assert.equal(p.document.activeElement, button);
  assert.deepEqual(p.messages.at(-1), { action: "set_score_league", league: "bundesliga" });
  // Closing the panel cancels that request, so reopening asks again.
  p.document.hidden = true;
  p.listeners.get("visibilitychange")();
  p.document.hidden = false;
  p.listeners.get("visibilitychange")();
  assert.equal(p.messages.at(-1).action, "football_scores");
  // The name flips at once; a reply still in flight for the old league is dropped.
  const bundesliga = i18n["zh-TW"].football_league_bundesliga + " ▾";
  assert.equal(button.textContent, bundesliga);
  reply(p, 60000, "[]", "english-premier-league");
  assert.equal(button.textContent, bundesliga);
  reply(p, 60000, "[]", "bundesliga");
  assert.equal(button.textContent, bundesliga);
});

function quotaPanel(options) {
  const p = panel(options);
  p.run(`
    const quota = (percent, resetsAt = 1000, available = true) => ({
      percent, percentText: percent + "%", resetsAt, available,
    });
    const quotas = (session, weekly) => ({ session, weekly });
    const useQuota = (claude, codex, extra) => usageApplyState({ claude, codex, ...extra });
  `);
  return p;
}

test("a reset requires two measured readings, a large drop and evidence of a reset time", () => {
  const p = quotaPanel();
  const cases = [
    ["quota(20)", "quota(5, 2000)", true],
    ["quota(20, 100)", "quota(0, 100)", true],
    ["quota(20, 99)", "quota(0, null)", true],
    ["quota(20)", "quota(5)", false],
    ["quota(20)", "quota(5, null)", false],
    ["quota(20, null)", "quota(5, 2000)", false],
    ["quota(19)", "quota(0, 2000)", false],
    ["quota(25)", "quota(6, 2000)", false],
    ["undefined", "quota(0, 2000)", false],
    ["quota(20)", "undefined", false],
    ["quota(20, 1000, false)", "quota(0, 2000)", false],
    ["quota(20)", "quota(0, 2000, false)", false],
    ["quota(NaN)", "quota(0, 2000)", false],
    ["quota(20)", "quota(null, 2000)", false],
  ];
  for (const [before, after, expected] of cases) {
    assert.equal(p.run(`didQuotaReset(${before}, ${after}, now / 1000)`), expected, `${before} → ${after}`);
  }
});

test("opening, a new lineup, and a missing reading cannot trigger a restart", () => {
  const p = quotaPanel();
  p.run(`useQuota(quotas(quota(1))); useQuota(quotas(quota(50)));
    useQuota(quotas(quota(50)), undefined, { hideClaude: true, agy: quotas(quota(2, 2000)) });`);
  assert.equal(p.run("quotaShow"), null);
  p.run(`useQuota(null, undefined, { hideClaude: true, agy: quotas(quota(60)) });
    useQuota(null, undefined, { hideClaude: true, agy: quotas(undefined, quota(20)) });
    useQuota(null, undefined, { hideClaude: true, agy: quotas(quota(1, 2000), quota(20)) });`);
  assert.equal(p.run("quotaShow"), null);
});

test("a spent week blocks a session reset until the weekly quota itself resets", () => {
  const p = quotaPanel();
  p.run(`useQuota(quotas(quota(50), quota(100)));
    useQuota(quotas(quota(0, 2000), quota(100)));`);
  assert.deepEqual(plain(p.run("[quotaShow, spent.claude]")), [null, true]);
  p.run("useQuota(quotas(quota(0, 2000), quota(5, 2000)))");
  assert.deepEqual(plain(p.run("[quotaShow.tools, spent.claude]")), [["claude"], false]);
});

test("hidden resets play once on return unless the window reached 20% or the lineup changed", () => {
  const p = quotaPanel({ hidden: true });
  p.run(`useQuota(quotas(quota(50)), quotas(quota(50)));
    useQuota(quotas(quota(1, 2000)), quotas(quota(1, 2000)));`);
  assert.deepEqual(plain(p.run("[quotaShow, quotaPending.size]")), [null, 2]);
  assert.equal(p.requests.length, 0);
  p.run("useQuota(quotas(quota(20, 2000)), quotas(quota(19, 2000)))");
  p.visible(true);
  assert.deepEqual(plain(p.run("[quotaShow.tools, quotaPending.size]")), [["codex"], 0]);
  p.frames(310);
  p.visible(false);
  p.visible(true);
  assert.equal(p.run("quotaShow"), null);

  const changed = quotaPanel({ hidden: true });
  changed.run(`useQuota(quotas(quota(50))); useQuota(quotas(quota(0, 2000)));
    useQuota(null, null, { hideClaude: true, agy: quotas(quota(3, 2000)) });`);
  changed.visible(true);
  assert.equal(changed.run("quotaShow"), null);
});

test("simultaneous resets share a five-second restart and show each team once", () => {
  const p = quotaPanel();
  p.run(`useQuota(quotas(quota(70), quota(40)), quotas(quota(60)));
    useQuota(quotas(quota(1, 2000), quota(2, 2000)), quotas(quota(0, 2000)));
    drawGoalCall(1);`);
  assert.deepEqual(plain(p.run("[quotaShow.tools, quotaShow.duration, quotaShow.referee.kit.main]")),
    [["claude", "codex"], 5000, "#f5db42"]);
  assert.deepEqual(p.lettering, ["Claude Code 額度恢復"]);
  assert.ok(p.requests.some((ms) => ms >= 5000));

  p.frames(138);
  assert.ok(p.run("players.filter(p => !p.leaving).every(p => p.u * attackSign(p.team) < 0)"));
  assert.deepEqual(plain(p.run("[ball.u, ball.v, ball.vu, ball.vv, quotaShow.referee.raisedHand]")),
    [0, 0.5, 0, 0, true]);

  p.frames(20);
  p.run("drawGoalCall(1)");
  assert.deepEqual(p.lettering, ["Claude Code 額度恢復", "Codex 額度恢復"]);
  p.frames(20);
  assert.ok(p.run("quotaShow.kicked && ball.u !== 0 && !quotaShow.referee.raisedHand"));
  const v = p.run("quotaShow.referee.v");
  p.frames(90);
  assert.ok(p.run("quotaShow.referee.v") > v);
  p.frames(42);
  assert.equal(p.run("quotaShow"), null);
});

test("a live goal takes priority over the quota announcement without moving the live players", () => {
  const p = quotaPanel();
  p.run(`put(fixture("live", 1));
    syncPlayers(); const player = players[1]; const u = player.u;
    scoreCall("goal", scoreCurrent(), "home", now);
    useQuota(quotas(quota(50)));
    useQuota(quotas(quota(1, 2000)));
    now += 300; drawGoalCall(1);`);
  assert.deepEqual(p.lettering, ["進球! 兵工廠"]);
  assert.deepEqual(plain(p.run("[quotaShow, quotaPending.size, player.u === u]")), [null, 1, true]);
  p.run("useQuota(quotas(quota(20, 2000)))");
  p.advance(7000);
  p.run("pumpScoreNews(); drawGoalCall(1)");
  assert.deepEqual(plain(p.run("[quotaShow.referee, player.u === u, quotaPending.size]")), [null, true, 0]);
  assert.equal(p.lettering.at(-1), "Claude Code 額度恢復");

  p.run('scoreCall("goal", scoreCurrent(), "away", now); now += 300; drawGoalCall(1)');
  assert.equal(p.lettering.at(-1), "進球! 切爾西");
  p.advance(7000);
  p.run("pumpScoreNews(); drawGoalCall(1)");
  assert.equal(p.lettering.at(-1), "Claude Code 額度恢復");
});

test("reduced motion announces an Antigravity reset without a restart", () => {
  const p = quotaPanel({ reduced: true });
  p.run(`usageSetLanguage("en");
    useQuota(null, null, { hideClaude: true, agy: quotas(undefined, quota(50)) });
    useQuota(null, null, { hideClaude: true, agy: quotas(undefined, quota(2, 2000)) });
    drawGoalCall(1);`);
  assert.equal(p.run("quotaShow.referee"), null);
  assert.deepEqual(p.lettering, ["Antigravity quota restored"]);
});

test("kickoff counts down at 60 and 1, with date text at 61 and 0", () => {
  const p = panel();
  p.run(`now = Date.parse("2027-01-01T15:00:00Z");
    const game = { ...fixture("kickoff", 1, null, null, [], "next"), kickoff: new Date(now + 61 * 60000).toISOString() };
    put(game);`);
  const label = () => p.run('scoreElement(".rm-state").textContent');
  assert.equal(label(), "明天");
  p.advance(60000);
  assert.equal(label(), "還有 60 分鐘");
  p.advance(58 * 60000 + 59999);
  assert.equal(label(), "還有 2 分鐘");
  p.advance(1);
  assert.equal(label(), "還有 1 分鐘");
  p.advance(60000);
  assert.equal(label(), "今天");
});

test("kickoff timer stops when hidden and updates immediately when shown", () => {
  const p = panel();
  p.run(`const game = { ...fixture("kickoff", 1, null, null, [], "next"), kickoff: new Date(now + 61000).toISOString() };
    put(game);`);
  const label = () => p.run('scoreElement(".rm-state").textContent');
  assert.equal(label(), "還有 2 分鐘");
  assert.equal(p.timers.size, 1);
  p.visible(false);
  assert.equal(p.timers.size, 0);
  assert.equal(p.listeners.has("footer"), false);
  p.advance(60000);
  assert.equal(label(), "還有 2 分鐘");
  p.visible(true);
  assert.equal(label(), "還有 1 分鐘");
  assert.equal(p.timers.size, 1);
  p.advance(1000);
  assert.equal(label(), "今天");
  assert.equal(p.timers.size, 0);
});

test("the shirt icon lifts dark cloth and leaves normal kit components as supplied", () => {
  const p = panel();
  const icon = (kit) => plain(p.run(`(() => {
    const kit = ${kit};
    const svg = drawShirtIcon(kit);
    return [kit.main, kit.sleeve, svg.contents[2].contents[0].getAttribute("fill"),
      svg.contents[1].getAttribute("fill"), svg.contents[3].getAttribute("stroke")];
  })()`));
  assert.deepEqual(icon('readKit(CLUBS["atletico-madrid"][6])'),
    ["#26262c", "#26262c", "rgb(56, 56, 62)", "rgb(56, 56, 62)", "rgba(255, 255, 255, 0.8)"]);
  assert.deepEqual(icon('readKit(CLUBS["atletico-madrid"][5])'),
    ["#ffffff", "#d81e26", "#ffffff", "#d81e26", "rgba(255, 255, 255, 0.8)"]);
});

test("1% has a full-width tip on both bars, 0% has none and the figures stay exact", () => {
  const p = quotaPanel();
  assert.match(html, /\.duel-half \{[^}]*height: var\(--duel-height\);/);
  p.run("useQuota(quotas(quota(1), quota(0)), quotas(quota(0), quota(1)))");
  for (const [team, key, percent] of [
    ["claude", "session", 1], ["claude", "weekly", 0],
    ["codex", "session", 0], ["codex", "weekly", 1],
  ]) {
    const fill = p.document.getElementById(`${team}-${key}-fill`);
    assert.equal(fill.style.width, `${percent}%`);
    assert.equal(fill.style.minWidth, percent ? "var(--duel-height)" : "0");
    assert.equal(p.document.getElementById(`${team}-${key}-percent`).contents[0], String(percent));
  }
});

function contrast(rgb, ink) {
  const linear = rgb.map((byte) => {
    const value = byte / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  const luminance = linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
  assert.ok(["#000", "#fff"].includes(ink));
  return ink === "#000" ? (luminance + 0.05) / 0.05 : 1.05 / (luminance + 0.05);
}

test("the broadcast tiles have readable text even when the shirts clash", () => {
  const p = panel();
  for (const [home, away] of [["ffffff", "ffffff"], ["26262c", "26262c"], ["aa131a", "a9131a"]]) {
    p.run(`{
      for (const [club, color] of [["arsenal", "${home}"], ["chelsea", "${away}"]]) {
        CLUBS[club] = [...CLUBS[club].slice(0, 5), ...Array(3).fill(color + " - - " + color + " " + color + " " + color)];
      }
      put(fixture("${home}", 1));
    }`);
    const style = p.run("realMatch.style");
    const tiles = ["home", "away"].map((side) => {
      const rgb = style[`--${side}-tile`].match(/\d+/g).map(Number);
      assert.ok(contrast(rgb, style[`--${side}-ink`]) >= 4.5);
      return rgb;
    });
    assert.ok(Math.hypot(...tiles[0].map((value, i) => value - tiles[1][i])) >= 68);
  }
});

test("quota tiles follow the lineup and keep the used label in both windows in every language", () => {
  const p = quotaPanel();
  for (const language of Object.keys(i18n)) {
    const used = i18n[language].percent_used.replace("{value}", "99.9");
    p.run(`{
      const row = { ...quota(99.9), percentText: ${JSON.stringify(used)}, timePercent: 40 };
      useQuota(quotas(row, row), quotas(row, row), { language: "${language}" });
    }`);
    for (const id of ["score-claude", "score-codex", "claude-weekly-percent", "codex-weekly-percent"]) {
      const [value, unit, note] = p.document.getElementById(id).contents;
      assert.equal(value, "99.9");
      assert.equal(unit.textContent, "%");
      assert.equal(note.className, "score-used");
      assert.equal(note.textContent, used.split("%")[1].trim());
    }
    for (const id of ["claude-session-time", "codex-session-time", "claude-weekly-time", "codex-weekly-time"]) {
      const mark = p.document.getElementById(id);
      assert.equal(mark.hidden, false);
      assert.equal(mark.style["--time-offset"], "40%");
    }
  }
  const root = p.document.documentElement;
  for (const [tool, side, color] of [["agy", "claude", "#bd9bff"], ["grok", "codex", "#e9e9ee"], ["muse", "claude", "#ff9ec4"]]) {
    p.run(`useQuota(undefined, undefined, { hideClaude: ${side === "claude"},
      hideCodex: ${side === "codex"}, ${tool}: quotas(undefined, quota(15)) });`);
    assert.equal(p.document.querySelector(`.team-name.${side}`).dataset.i18n, tool + "_name");
    assert.equal(p.document.getElementById(`score-${side}`).textContent, "--");
    assert.equal(root.style[`--${side}`], color);
    const rgb = color.slice(1).match(/../g).map((byte) => parseInt(byte, 16));
    assert.ok(contrast(rgb, root.style[`--${side}-ink`]) >= 4.5);
  }
  p.run("useQuota(undefined, undefined, { hideClaude: true })");
  assert.ok(root.classList.contains("hide-claude"));
  assert.equal(root.classList.contains("hide-codex"), false);
  assert.equal(root.style["--codex"], "#4fc3f7");
});

test("rank, scorers, red cards and venue have their own rows during a live match", () => {
  const p = panel();
  p.run(`usageSetLanguage("en"); const game = fixture("a", 1, 2, 0,
    [event("home", 14), event("home", 20, "red"), event("home", 25)]);
    game.home.rank = { pos: 2, pts: 38 };
    game.venue = "Emirates Stadium";
    game.stats = { ball: [50, 50], shots: [3, 1] };
    put(game, fixture("b", 1));`);
  const el = (selector) => p.run(`scoreElement(${JSON.stringify(selector)})`);
  assert.equal(el(".rm-home-info").querySelector(".rm-place").textContent, "No. 2 · 38 pts");
  assert.equal(el(".rm-detail").hidden, false);
  assert.equal(el(".rm-home-list").contents.length, 3);
  assert.equal(el(".rm-home-list").contents[1].contents[0].className, "rm-red");
  assert.equal(el(".rm-venue").textContent, "Emirates Stadium · Round 7");
  assert.equal(el(".rm-venue").hidden, false);
  assert.equal(el(".rm-count").hidden, false);
  assert.equal(el(".rm-count").textContent, "1/2 ▼");
  assert.equal(el(".rm-count").getAttribute("aria-label"), "All games");
  p.click({ "[data-match]": { dataset: { match: "b" } } });
  assert.equal(p.run("scoreCurrent().id"), "b");
  assert.equal(el(".rm-detail").hidden, true);
  assert.equal(el(".rm-home-info").querySelector(".rm-place").hidden, true);
});
