const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Windows checks the files out with CRLF line endings.
const html = fs.readFileSync(path.join(__dirname, "../assets/panels/win95.html"), "utf8").replace(/\r\n/g, "\n");
const script = [...html.matchAll(/<script>\n([\s\S]*?)<\/script>/g)].map((m) => m[1])
  .find((source) => source.includes(".ms-layer"));
const COLS = 16;

class FakeElement {
  constructor(className = "") {
    Object.assign(this, { className, dataset: {}, children: [], hidden: false, handlers: {} });
  }
  append(...nodes) {
    for (const node of nodes) this.children.push(...(node.isFragment ? node.children : [node]));
  }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  cloneNode() { return new FakeElement(this.className); }
  setAttribute() {}
  addEventListener(type, handler) { (this.handlers[type] ||= []).push(handler); }
  fire(type, event = {}) { (this.handlers[type] || []).forEach((handler) => handler(event)); }
  closest(selector) { return `.${this.className}` === selector ? this : null; }
}

function load({ reduced = false } = {}) {
  const parts = {};
  const part = (selector) => (parts[selector] ||= new FakeElement(selector.slice(1)));
  const digits = { "[data-ms-mines] .ms-seg": [], "[data-ms-timer] .ms-seg": [] };
  for (const list of Object.values(digits)) list.push(...[0, 1, 2].map(() => new FakeElement()));
  const card = new FakeElement("card");
  card.querySelector = part;
  card.querySelectorAll = (selector) => digits[selector];
  const board = part(".ms-board");
  part(".ms-layer").hidden = true;
  const cascade = part(".ms-cascade");
  cascade.hidden = true;

  const context2d = new Proxy({}, { get: (target, key) => target[key] ?? (() => {}), set: () => true });
  cascade.getContext = () => context2d;
  const document = new FakeElement();
  Object.assign(document, {
    querySelector: () => card,
    createElement: () => Object.assign(new FakeElement(), { getContext: () => context2d }),
    createElementNS: () => new FakeElement(),
    createDocumentFragment: () => Object.assign(new FakeElement(), { isFragment: true }),
  });

  const timers = new Map();
  const frames = new Map();
  let nextId = 1;
  const math = Object.create(Math, { random: { value: () => 0 } });
  for (const key of ["floor", "round", "max", "min", "abs"]) math[key] = Math[key];
  const window = Object.assign(new FakeElement(), { matchMedia: () => ({ matches: reduced }), devicePixelRatio: 1 });
  vm.runInNewContext(script, {
    window, document, Math: math, Element: FakeElement, Path2D: class {},
    setInterval: (callback) => { timers.set(nextId, callback); return nextId++; },
    clearInterval: (id) => timers.delete(id),
    requestAnimationFrame: (callback) => { frames.set(nextId, callback); return nextId++; },
    cancelAnimationFrame: (id) => frames.delete(id),
  });

  const cell = (i) => board.children[i];
  const press = (i, event) => board.fire("mousedown", { target: cell(i), ...event });
  const release = (i) => document.fire("mouseup", { target: cell(i) });
  return {
    window, document, card, board, cascade, timers, frames, cell, press, release,
    layer: part(".ms-layer"),
    face: part(".ms-face"),
    open: () => part(".brand-icon").fire("click"),
    close: () => part(".ms-close-icon").fire("click"),
    closeButton: () => part(".ms-close").fire("click"),
    click(i, event) { press(i, { button: 0, buttons: 1, ...event }); release(i); },
    contextMenu: (i) => part(".ms-layer").fire("contextmenu", { target: cell(i), preventDefault() {} }),
    mark(i) { press(i, { button: 2, buttons: 2 }); this.contextMenu(i); },
    chord(i) { press(i, { button: 2, buttons: 3 }); release(i); },
    count: (name) => digits[`[data-ms-${name}] .ms-seg`].map((digit) => digit.dataset.digit).join(""),
    runFrames() {
      let now = 0;
      let guard = 0;
      while (frames.size) {
        assert.ok(guard++ < 2000, "the win animation must end");
        const callbacks = [...frames.values()];
        frames.clear();
        callbacks.forEach((callback) => callback((now += 25)));
      }
    },
  };
}

// With Math.random at 0 the shuffle rotates the squares by one, so the mines are squares 1 to 20.
const MINES = Array.from({ length: 20 }, (_, i) => i + 1);
const minesAfterFirstClick = (first) =>
  new Set(MINES.includes(first) ? [0, ...MINES.filter((i) => i !== first)] : MINES);

function win(game) {
  const mines = minesAfterFirstClick(127);
  game.click(127);
  for (let i = 0; i < 128; i++) {
    if (!mines.has(i) && game.cell(i).dataset.state === "closed") game.click(i);
  }
}

test("the folder icon opens the game and the mine icon closes it", () => {
  const game = load();
  game.open();
  assert.equal(game.layer.hidden, false);
  assert.equal(game.board.children.length, 128);
  assert.equal(game.count("mines"), "020");
  game.click(127);
  assert.equal(game.timers.size, 1);
  game.close();
  assert.equal(game.layer.hidden, true);
  assert.equal(game.timers.size, 0);
  assert.equal(game.card.dataset.minesweeper, undefined);
});

test("letting go outside the panel does not leave a square held down", () => {
  for (const comeBack of [
    (game) => game.window.fire("blur"),
    (game) => game.board.fire("mouseover", { target: game.cell(6), buttons: 0 }),
  ]) {
    const game = load();
    game.open();
    game.press(5, { button: 0, buttons: 1 });
    assert.equal(game.face.dataset.face, "o");
    comeBack(game);
    assert.equal(game.face.dataset.face, "idle");
    assert.equal(game.cell(6).dataset.pressed, undefined);
  }
});

test("releasing the right button never opens the square under it", () => {
  const game = load();
  game.open();
  game.press(5, { button: 0, buttons: 1 });
  game.document.fire("mouseup", { target: game.cell(5), button: 2 });
  assert.equal(game.cell(5).dataset.state, "closed");
});

test("the menu event Windows sends after a chord does not plant a flag", () => {
  const game = load();
  game.open();
  game.chord(10);
  game.contextMenu(10);
  assert.equal(game.cell(10).dataset.mark, undefined);
  game.mark(10);
  assert.equal(game.cell(10).dataset.mark, "flag");
});

test("the title bar close button closes the game", () => {
  const game = load();
  game.open();
  assert.equal(game.layer.hidden, false);
  game.closeButton();
  assert.equal(game.layer.hidden, true);
});

test("the open card has one fixed height, whatever it lists", () => {
  const rule = /\.card\[data-card="projects"\]\[data-minesweeper="open"\] \{\s*flex: none;\s*height: 255px;/;
  assert.match(html, rule);
});

test("a mine under the first click moves away", () => {
  const game = load();
  game.open();
  game.click(1);
  assert.equal(game.cell(1).dataset.state, "open");
  assert.equal(game.cell(1).dataset.num, "5");
  assert.equal(game.count("timer"), "001");
});

test("right click cycles flag, question mark and blank", () => {
  const game = load();
  game.open();
  const seen = [];
  for (let i = 0; i < 3; i++) {
    game.mark(100);
    seen.push([game.cell(100).dataset.mark, game.count("mines")]);
  }
  assert.deepEqual(seen, [["flag", "019"], ["question", "020"], [undefined, "020"]]);
  game.mark(100);
  game.click(100);
  assert.equal(game.cell(100).dataset.state, "closed");
});

test("Control-click on macOS does not open a square", () => {
  const game = load();
  game.open();
  game.click(100, { ctrlKey: true });
  assert.equal(game.cell(100).dataset.state, "closed");
});

test("both buttons open the neighbours once the flags match", () => {
  const game = load();
  game.open();
  game.click(37);
  assert.equal(game.cell(37).dataset.num, "1");
  game.chord(37);
  assert.equal(game.cell(21).dataset.state, "closed");
  game.mark(20);
  game.chord(37);
  assert.equal(game.cell(21).dataset.state, "open");
  assert.equal(game.cell(22).dataset.state, "open");
});

test("hitting a mine ends the round and shows wrong flags", () => {
  const game = load();
  game.open();
  game.click(37);
  game.mark(21);
  game.click(5);
  assert.equal(game.face.dataset.face, "dead");
  assert.equal(game.cell(5).dataset.state, "boom");
  assert.equal(game.cell(6).dataset.state, "mine");
  assert.equal(game.cell(21).dataset.state, "wrong-flag");
  assert.equal(game.timers.size, 0);
});

test("a win flags the mines, and its animation ends and clears on a click", () => {
  const game = load();
  game.open();
  win(game);
  assert.equal(game.face.dataset.face, "win");
  assert.equal(game.count("mines"), "000");
  assert.equal(game.cascade.hidden, false);
  game.runFrames();
  game.cascade.fire("click");
  assert.equal(game.cascade.hidden, true);
});

test("closing the game stops the win animation", () => {
  const game = load();
  game.open();
  win(game);
  assert.equal(game.frames.size, 1);
  game.close();
  assert.equal(game.frames.size, 0);
});

test("reduced motion skips the win animation", () => {
  const game = load({ reduced: true });
  game.open();
  win(game);
  assert.equal(game.face.dataset.face, "win");
  assert.equal(game.cascade.hidden, true);
  assert.equal(game.frames.size, 0);
});
