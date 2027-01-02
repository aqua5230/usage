"""Calculations for the report's fixed weekly view."""

WEEK_MODEL_JS = r"""
const hour = 3600000;
const dayLength = 24 * hour;
const slotLength = 6 * hour;
// The payload already uses the report's local clock. Treat it as a continuous wall clock
// so opening a copy in another time zone cannot shift dates, forecasts or the cutoff.
const time = (value) => Date.parse(value.replace(' ', 'T') + (value.length === 10 ? 'T00:00Z' : 'Z'));
const dayStart = (value) => Math.floor(value / dayLength) * dayLength;
const dateKey = (value) => new Date(value).toISOString().slice(0, 10);
const md = (value) => {
  const date = new Date(value);
  return `${date.getUTCMonth() + 1}/${date.getUTCDate()}`;
};
const hm = (value) => new Date(value).toISOString().slice(11, 16);
const sum = (values) => values.reduce((total, value) => total + value, 0);
const pct = (value) => `${value}%`;

function whole(values, total) {
  const weight = sum(values);
  if (!weight) return values.map(() => 0);
  const exact = values.map((value) => value / weight * total);
  const result = exact.map(Math.floor);
  const order = exact.map((value, index) => [value - result[index], index]).sort((a, b) => b[0] - a[0]);
  order.slice(0, total - sum(result)).forEach(([, index]) => { result[index] += 1; });
  return result;
}

function split(days, used, projects) {
  const totals = new Map();
  days.forEach(({weights}) => weights.forEach((amount, project) => {
    totals.set(project, (totals.get(project) || 0) + amount);
  }));
  const weight = sum([...totals.values()]);
  const ids = [...totals].filter(([id, value]) =>
    projects[id] && value / weight * used >= Math.min(.5, used * .2))
    .sort((a, b) => b[1] - a[1]).slice(0, 5).map(([id]) => id);
  ids.push(-1);

  const rows = days.map(({weights}) => {
    const known = ids.slice(0, -1).map((id) => weights.get(id) || 0);
    return [...known, Math.max(0, sum([...weights.values()]) - sum(known))];
  });
  const wanted = whole(ids.map((_, col) => sum(rows.map((row) => row[col]))), used);
  const matrix = rows.map((row, index) => whole(row, days[index].value));
  const counts = ids.map((_, col) => sum(matrix.map((row) => row[col])));
  // Move cells only between projects actually used that day. Keep each day's total
  // even when a rounded project target cannot be reached without inventing usage.
  for (let i = 0; i < used; i += 1) {
    let move = null;
    matrix.forEach((row, index) => {
      row.forEach((value, from) => {
        if (!value || counts[from] <= wanted[from]) return;
        row.forEach((_, to) => {
          if (!rows[index][to] || counts[to] >= wanted[to]) return;
          const exact = rows[index].map((raw) => raw / sum(rows[index]) * days[index].value);
          const fit = value - exact[from] + exact[to] - row[to];
          if (!move || fit > move.fit) move = {index, from, to, fit};
        });
      });
    });
    if (!move) break;
    const {index, from, to} = move;
    matrix[index][from] -= 1;
    matrix[index][to] += 1;
    counts[from] -= 1;
    counts[to] += 1;
  }
  days.forEach((day, index) => {
    day.parts = ids.map((id, column) => ({id, value: matrix[index][column]})).filter((p) => p.value);
  });
  return ids.map((id, index) => ({id, value: counts[index]})).filter((p) => p.value);
}

function quotaWeek(usage, projects, now) {
  const quotas = usage.quotas.map((item, index) => {
    const start = time(item.started);
    const reset = time(item.resets);
    const used = Math.max(0, Math.min(100, Math.round(item.used_pct)));
    const early = now - start < 12 * hour;
    const end = used === 100 ? now
      : item.used_pct > 0 ? now + (now - start) * (100 - item.used_pct) / item.used_pct : Infinity;
    // Twelve hours are too few for a forecast, unless little is left already. Running out
    // less than an hour before the reset is not worth a warning.
    const bad = used === 100 || (end < reset - hour && (!early || used >= 80));
    return {...item, index, start, reset, used, left: 100 - used, early, end, bad, dayMap: new Map()};
  });
  const jobs = new Map();
  usage.rows.forEach(([date, sessionIndex, quotaIndex, value]) => {
    const quota = quotas[quotaIndex];
    const session = usage.sessions[sessionIndex];
    const when = time(date);
    if (!quota || !session || !(value > 0) || when < dayStart(quota.start) || when > now) return;
    const [root, project] = session;
    const weights = quota.dayMap.get(when) || new Map();
    weights.set(project, (weights.get(project) || 0) + value);
    quota.dayMap.set(when, weights);
    const shares = jobs.get(root) || new Map();
    shares.set(quota, (shares.get(quota) || 0) + value);
    jobs.set(root, shares);
  });
  quotas.forEach((quota) => {
    const days = [...quota.dayMap].sort((a, b) => a[0] - b[0]);
    const values = whole(days.map(([, weights]) => sum([...weights.values()])), quota.used);
    quota.days = days.map(([when, weights], index) => ({when, weights, value: values[index]}));
    quota.parts = split(quota.days, quota.used, projects);
    quota.recorded = quota.days.length > 0;
  });
  quotas.sort((a, b) => Number(b.bad) - Number(a.bad)
    || (a.bad ? a.end - b.end : a.left - b.left) || a.reset - b.reset);
  const best = quotas[0]?.bad ? quotas.filter((q) => !q.bad).sort((a, b) => b.left - a.left)[0] : null;
  const work = [...jobs].map(([root, shares]) => ({
    ...usage.conversations[root], shares: [...shares].sort((a, b) => b[1] - a[1]),
  })).sort((a, b) => b.shares[0][1] - a.shares[0][1]);
  return {quotas, best, work};
}

function calendar(quotas, now) {
  const first = Math.floor(now / slotLength) * slotLength;
  const last = Math.max(...quotas.map((quota) => quota.reset)) + 30 * hour;
  const slots = [];
  const dates = [];
  for (let start = first; start < last; start += slotLength) {
    if (!dates.length || dayStart(start) !== dayStart(slots.at(-1))) {
      dates.push({when: start, index: slots.length, count: 0});
    }
    dates.at(-1).count += 1;
    slots.push(start);
  }
  return {slots, dates};
}

function slotState(quota, start, now) {
  if (quota.reset < start + slotLength) return 'reset';
  if (start <= now && quota.left) return 'can';
  if (quota.bad && (quota.left === 0 || quota.end < start + slotLength)) return 'wait';
  return quota.early && start > now ? 'maybe' : 'can';
}

function recentWeek(recent) {
  if (!recent?.covers_from || !recent.agents.length) return null;
  const start = time(recent.start);
  const now = time(recent.now);
  const recentStart = start + 7 * dayLength;
  if (time(recent.covers_from) > recentStart) return null;
  const cutoff = (now - dayStart(now)) / hour;
  const tools = recent.agents.map((agent) => ({
    ...agent,
    before: sum(agent.hours.slice(0, 6).map(sum))
      + sum(agent.hours[6].map((value, index) => value * Math.min(1, Math.max(0, cutoff - index)))),
    after: sum(agent.hours.slice(7).map(sum)),
  }));
  const grid = tools[0].hours.slice(7).map((row, index) =>
    row.map((_, h) => sum(tools.map((tool) => tool.hours[index + 7][h]))));
  const before = sum(tools.map((tool) => tool.before));
  const after = sum(tools.map((tool) => tool.after));
  const difference = before && recent.covers_from <= recent.start ? (after / before - 1) * 100 : null;
  let peak = null;
  grid.forEach((row, day) => {
    for (let h = 0; h < 22; h += 1) {
      if (day === 6 && h + 2 > Math.floor(cutoff)) break;
      const value = sum(row.slice(h, h + 3));
      if (value > (peak?.value || 0)) peak = {day, h, value};
    }
  });
  return {tools, grid, before, after, difference, peak, recentStart, now, cutoff};
}
"""
