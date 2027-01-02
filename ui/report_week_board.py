"""The header's square-letter board: which quota runs low, and which to use instead."""

WEEK_BOARD_JS = r"""
const boardGlyphs = {
  'A': '01110 10001 10001 11111 10001 10001 10001',
  'B': '11110 10001 10001 11110 10001 10001 11110',
  'C': '01110 10001 10000 10000 10000 10001 01110',
  'D': '11110 10001 10001 10001 10001 10001 11110',
  'E': '11111 10000 10000 11110 10000 10000 11111',
  'F': '11111 10000 10000 11110 10000 10000 10000',
  'G': '01110 10001 10000 10000 10011 10001 01110',
  'H': '10001 10001 10001 11111 10001 10001 10001',
  'I': '111 010 010 010 010 010 111',
  'J': '00111 00010 00010 00010 00010 10010 01100',
  'K': '10001 10010 10100 11000 10100 10010 10001',
  'L': '10000 10000 10000 10000 10000 10000 11111',
  'M': '10001 11011 10101 10101 10001 10001 10001',
  'N': '10001 11001 10101 10011 10001 10001 10001',
  'O': '01110 10001 10001 10001 10001 10001 01110',
  'P': '11110 10001 10001 11110 10000 10000 10000',
  'Q': '01110 10001 10001 10001 10101 10010 01101',
  'R': '11110 10001 10001 11110 10100 10010 10001',
  'S': '01111 10000 10000 01110 00001 00001 11110',
  'T': '11111 00100 00100 00100 00100 00100 00100',
  'U': '10001 10001 10001 10001 10001 10001 01110',
  'V': '10001 10001 10001 10001 10001 01010 00100',
  'W': '10001 10001 10001 10101 10101 11011 10001',
  'X': '10001 10001 01010 00100 01010 10001 10001',
  'Y': '10001 10001 01010 00100 00100 00100 00100',
  'Z': '11111 00001 00010 00100 01000 10000 11111',
  '0': '01110 10001 10001 10001 10001 10001 01110',
  '1': '00100 01100 00100 00100 00100 00100 01110',
  '2': '01110 10001 00001 00010 00100 01000 11111',
  '3': '11111 00010 00100 00010 00001 10001 01110',
  '4': '00010 00110 01010 10010 11111 00010 00010',
  '5': '11111 10000 11110 00001 00001 10001 01110',
  '6': '00110 01000 10000 11110 10001 10001 01110',
  '7': '11111 00001 00010 00100 01000 01000 01000',
  '8': '01110 10001 10001 01110 10001 10001 01110',
  '9': '01110 10001 10001 01111 00001 00010 01100',
  '%': '11001 11001 00010 00100 01000 10011 10011',
};
const boardRows = 7;
const boardCell = 5;
const boardBlank = (count) => Array.from({length: count}, () => Array(boardRows).fill(false));

// Each letter is widened by one square, so upright strokes are two squares thick.
function boardText(value) {
  return [...value].flatMap((letter, index) => {
    if (letter === ' ') return boardBlank(2);
    const rows = boardGlyphs[letter].split(' ');
    const on = (x, y) => rows[y][x] === '1';
    const columns = Array.from({length: rows[0].length + 1}, (_, x) =>
      rows.map((_, y) => on(x, y) || on(x - 1, y)));
    return index ? [...boardBlank(1), ...columns] : columns;
  });
}

const boardArrow = (length) => Array.from({length}, (_, x) => {
  const toTip = length - 1 - x;
  return Array.from({length: boardRows}, (_, y) =>
    (toTip < 4 && Math.abs(y - 3) === toTip) || (y === 3 && (toTip < 4 || toTip % 3 === 0)));
});

// Long names keep the part that tells them apart. The headline still has the full name.
function boardName(name) {
  const short = {'Antigravity Gemini': 'GEMINI', 'Antigravity Claude/GPT': 'AGY CLAUDE'}[name]
    || name.toUpperCase();
  return [...short].filter((letter) => letter === ' ' || boardGlyphs[letter]).join('').trim();
}

function boardPicture(className, label, pieces) {
  const columns = [...boardBlank(1), ...pieces.flatMap(([cells]) => cells), ...boardBlank(1)];
  const width = columns.length * boardCell - 1;
  const height = (boardRows + 2) * boardCell - 1;
  const shape = (tag, attributes, ...children) => {
    const item = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attributes).forEach(([key, value]) => item.setAttribute(key, String(value)));
    item.append(...children);
    return item;
  };
  const square = (x, y) => `M${x * boardCell} ${y * boardCell}h4v4h-4z`;
  const grid = `week-board-grid-${className}`;
  const lit = shape('g', {class: 'week-board-lit'});
  // Otherwise resizing past the phone width, or opening an exported copy, plays it again.
  lit.addEventListener('animationend', () => lit.removeAttribute('class'));
  let left = 1;
  pieces.forEach(([cells, tone]) => {
    const path = cells.flatMap((column, x) =>
      column.flatMap((on, y) => (on ? [square(left + x, y + 1)] : []))).join('');
    if (path) lit.append(shape('path', {class: `week-board-${tone}`, d: path}));
    left += cells.length;
  });
  return shape('svg', {
    class: `week-board week-board-${className}`, viewBox: `0 0 ${width} ${height}`,
    width, height, role: 'img', 'aria-label': label,
  }, shape('defs', {}, shape('pattern', {
    id: grid, width: boardCell, height: boardCell, patternUnits: 'userSpaceOnUse',
  }, shape('path', {class: 'week-board-off', d: square(0, 0)}))),
  shape('rect', {width, height, fill: `url(#${grid})`}), lit);
}

function drawBoards(quotas, best, wait) {
  const first = quotas[0];
  const amount = (quota) => `${boardName(quota.name)} ${quota.left}%`;
  const gap = [boardBlank(4), ''];
  const swap = (from, to, arrow) => [
    [boardText(from), 'warn'], gap, [boardArrow(arrow), 'quiet'], gap, [boardText(to), 'ok']];
  // Nothing to warn about: show what fits, least left first, without warning colors.
  const calm = (limit) => {
    const pieces = [];
    let used = 2;
    for (const quota of quotas) {
      const cells = boardText(amount(quota));
      used += cells.length + (pieces.length ? 10 : 0);
      if (pieces.length && used > limit) break;
      if (pieces.length) pieces.push([boardBlank(10), '']);
      pieces.push([cells, 'plain']);
    }
    return pieces;
  };
  const alone = [[boardText(amount(first)), 'warn'],
    ...(first.left ? [] : [[boardBlank(5), ''], [boardText(`WAIT ${wait}H`), 'quiet']])];
  const shown = first.bad ? [first, ...(best ? [best] : [])] : quotas;
  const label = shown.map((quota) =>
    `${quota.name} ${text('remaining', {value: pct(quota.left)})}`).join(text('join'));
  const wide = !first.bad ? calm(200) : best ? swap(amount(first), amount(best), 16) : alone;
  const slim = !first.bad ? calm(100)
    : best ? swap(boardName(first.name), boardName(best.name), 7) : alone;
  return [boardPicture('wide', label, wide), boardPicture('slim', label, slim)];
}
"""
