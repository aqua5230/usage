"""The fixed seven-day comparison and hourly heat map."""

RECENT_JS = r"""
function drawRecent(recent) {
  const {tools, grid, before, after, difference, peak, recentStart, now, cutoff} = recent;
  const colors = /* TOOL_COLORS */;
  const format = (value) => reportTokenCount(value, lang);
  const key = difference === null ? 'recent_title'
    : Math.abs(difference) < 5 ? 'recent_same' : difference > 0 ? 'recent_up' : 'recent_down';
  const block = section('week-recent', text(key, {
    value: difference === null ? format(after) : pct(Math.round(Math.abs(difference))),
  }));
  if (difference !== null) block.append(el('p', 'week-sub', text('compare_note', {time: hm(now)})));

  const compared = difference !== null;
  const scale = Math.max(compared ? before : 0, after) / 50;
  let unit = 1;
  while (unit * 10 <= scale) unit *= 10;
  unit *= scale <= unit ? 1 : scale <= unit * 2 ? 2 : scale <= unit * 5 ? 5 : 10;

  const ink = ({id}) => colors[id] || 'var(--color-other)';
  const shown = tools.filter((tool) => tool.after || (compared && tool.before));
  const longest = Math.max(1, Math.round(Math.max(compared ? before : 0, after) / unit));
  const bar = (period, name, total) => {
    const values = whole(shown.map((tool) => tool[period]), Math.round(total / unit));
    const squares = el('span', 'week-compare-bar', ...shown.flatMap((tool, i) =>
      Array.from({length: values[i]}, () => swatch(ink(tool)))));
    // Both rows share one grid, so their lengths stay comparable on a phone.
    squares.style.setProperty('--squares', String(longest));
    squares.setAttribute('aria-hidden', 'true');
    return [el('span', '', text(name)), squares, el('b', '', format(total))];
  };
  block.append(
    el('div', 'week-compare', ...bar('after', 'recent_now', after),
      ...(compared ? bar('before', 'recent_before', before) : [])),
    el('p', 'week-key', ...shown.map((tool) => el('span', '', swatch(ink(tool)), tool.name)),
      el('span', '', text('hour_unit', {unit: format(unit)}))),
  );

  const when = (index) => recentStart + index * dayLength;
  if (peak) block.append(el('h3', '', text('busiest', {
    day: short(when(peak.day)), part: part(peak.h), from: hm(peak.h * hour),
    to: peak.h + 3 === 24 ? '24:00' : hm((peak.h + 3) * hour),
  })));
  const active = grid.flat().filter(Boolean).sort((a, b) => a - b);
  const level = (value) => value ? 1 + [.4, .7, .9].filter((p) => value > active[Math.floor(active.length * p)]).length : 0;
  const read = el('span', 'week-heat-read', text('heat_hint'));
  read.setAttribute('aria-live', 'polite');
  const heat = el('div', 'week-heat');
  const buttons = [];
  grid.forEach((row, day) => {
    heat.append(el('span', 'week-heat-day', opening(short(when(day))), el('em', '', ' ' + md(when(day)))));
    row.forEach((value, h) => {
      if (day === 6 && h > Math.floor(cutoff)) {
        heat.append(el('i', 'week-heat-future'));
        return;
      }
      const hours = text('heat_time', {day: short(when(day)), from: hm(h * hour),
        to: h === 23 ? '24:00' : hm((h + 1) * hour)});
      const count = value ? format(value) : text('heat_none');
      const show = () => read.replaceChildren(hours, ' ', el('b', '', count));
      const cell = el('button', 'week-heat-cell' + (day === peak?.day && h === peak.h ? ' is-peak' : ''));
      cell.type = 'button';
      cell.setAttribute('aria-label', `${hours}, ${count}`);
      cell.style.background = `var(--contrib-${level(value)})`;
      cell.tabIndex = buttons.length ? -1 : 0;
      cell.addEventListener('focus', show);
      cell.addEventListener('pointerenter', show);
      cell.addEventListener('click', show);
      const index = buttons.length;
      cell.addEventListener('keydown', (event) => {
        const step = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -24, ArrowDown: 24}[event.key];
        if (!step || !buttons[index + step]) return;
        event.preventDefault();
        cell.tabIndex = -1;
        buttons[index + step].tabIndex = 0;
        buttons[index + step].focus();
      });
      buttons.push(cell);
      heat.append(cell);
    });
  });
  heat.append(el('span', ''), ...Array.from({length: 24}, (_, h) =>
    el('span', 'week-heat-axis', h % 3 ? '' : String(h))));
  block.append(heat, el('div', 'week-key week-heat-key', read,
    el('span', '', text('less'), ...Array.from({length: 5}, (_, index) => swatch(`var(--contrib-${index})`)),
      text('more_heat'))));
  return block;
}
"""
