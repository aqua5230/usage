// Opt-in browser test: every ⓘ note opens whole and on top, and the Antigravity name stays whole.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const playwright = require("playwright");

const directory = path.resolve(process.argv[2]);
const engine = playwright[process.env.USAGE_BROWSER_ENGINE || "chromium"];
// The match panels draw their own cards and have no notes; Felt opens a card over the panel first.
const ids = JSON.parse(fs.readFileSync(path.join(directory, "panels.json"), "utf8"))
  .map(({ id }) => id).filter((id) => !["world_cup", "basketball"].includes(id));
const names = ["codex", "agy", "projects"];

async function check(browser, id, language, cards) {
  const page = await browser.newPage({
    viewport: { width: 364, height: 1200 }, reducedMotion: "reduce",
  });
  await page.goto(pathToFileURL(path.join(directory, `${id}.html`)).href);
  await page.addStyleTag({
    content: ".usage-card-hold, .pal-dim, .pal, .pal-hit { display: none !important; }",
  });
  await page.evaluate(({ language, cards }) => {
    const state = structuredClone(window.usageDemoPayloads[language]);
    Object.assign(state, { hideGrok: cards < 5, hideMuse: cards < 5 });
    state.codex.stale = { ageText: "updated about 3 hr ago" };
    state.agy.stale = { ageText: "about 40 minutes ago" };
    state.agy.availableGroups = ["gemini", "claude_gpt"];
    state.historyError = { reasonText: "Usage files unreadable" };
    window.usageSetLanguage(language);
    window.usageApplyState(state);
  }, { language, cards });
  await page.waitForTimeout(150);
  const label = `${id} ${language} ${cards} cards`;
  const name = await page.evaluate(() => {
    const el = document.querySelector('[data-card="agy"] h1');
    return el.scrollWidth - el.clientWidth;
  });
  assert.ok(name <= 0, `${label}: Antigravity is cut by ${name}px`);
  for (const card of names) {
    const icon = page.locator(`[data-card="${card}"] :is(.codex-stale-info, .stale-info)`);
    await icon.hover({ force: true });
    const note = await page.evaluate(() => {
      const layer = document.body.lastElementChild;
      const el = layer.style.pointerEvents === "none" && layer.firstElementChild;
      if (!el) return null;
      layer.style.pointerEvents = "auto";
      const box = el.getBoundingClientRect();
      const covered = [];
      for (let x = box.left + 3; x < box.right - 2; x += 12) {
        for (let y = box.top + 3; y < box.bottom - 2; y += 8) {
          if (document.elementFromPoint(x, y) !== el) covered.push([x, y]);
        }
      }
      layer.style.pointerEvents = "none";
      return { text: el.textContent, covered: covered.length };
    });
    assert.ok(note && note.text, `${label}: no ${card} note`);
    assert.equal(note.covered, 0, `${label}: the ${card} note is covered or off the panel`);
    await page.mouse.move(1, 1);
  }
  assert.equal(await page.evaluate(
    () => document.body.lastElementChild.style.pointerEvents), "", `${label}: a note stayed open`);
  await page.close();
}

(async () => {
  const browser = await engine.launch();
  const jobs = ids.flatMap((id) => [[id, "zh-TW", 3], [id, "en", 5]]);
  await Promise.all(Array.from({ length: 6 }, async () => {
    while (jobs.length) await check(browser, ...jobs.shift());
  }));
  await browser.close();
  console.log(`${ids.length} panels: notes and names OK`);
})().catch((error) => { console.error(error); process.exit(1); });
