"""DOM rendering and selection for the weekly quota view."""

WEEK_VIEW_JS = r"""
const node = document.querySelector('#usage-week-data');
const stamp = document.querySelector('[data-week-stamp]');
const lang = document.documentElement.lang;
const weekday = (value) => new Date(value).toLocaleDateString(lang, {weekday: 'short', timeZone: 'UTC'});
const stampTime = (value) => `${new Date(value).getUTCFullYear()}/${md(value)} ${weekday(value)} ${hm(value)}`;
if (stamp) stamp.textContent = stampTime(time(stamp.getAttribute('datetime')));
if (!node) return;
const data = JSON.parse(node.textContent);
const now = time(data.now);
if (stamp) {
  stamp.setAttribute('datetime', data.now.replace(' ', 'T'));
  stamp.textContent = stampTime(now);
}
const root = document.querySelector('[data-week-content]');
const {quotas, best, work} = data.usage.quotas?.length
  ? quotaWeek(data.usage, data.projects, now) : {quotas: []};

function el(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

function text(key, fields = {}) {
  return data.labels[key].replace(/\{(\w+)\}/g, (_, name) => String(fields[name]));
}

// Translate the entire sentence so highlighted fields can move between languages.
function phrases(key, fields) {
  return data.labels[key].split(/(\{\w+\})/).map((part) =>
    part.startsWith('{') ? fields[part.slice(1, -1)] : part);
}

function projectName(id) {
  if (!data.projects[id]) return text('other');
  const name = el('span', '', data.projects[id]);
  name.setAttribute('data-mask', 'project');
  return name;
}

function projectInk(id) {
  return data.slots[id] ? `var(--project-${data.slots[id]})` : 'var(--color-other)';
}

function control(className, action, ...children) {
  const button = el('button', className, ...children);
  button.type = 'button';
  button.setAttribute('data-week-control', '');
  button.addEventListener('click', action);
  return button;
}

function hint(className, value) {
  const item = el('p', className, value);
  item.setAttribute('data-week-hint', '');
  return item;
}

function section(className, title, note = null) {
  const heading = el('h2', '', title);
  return el('section', `week-section ${className}`, el('div', 'week-hd', heading, ...(note ? [note] : [])));
}

function short(value) {
  if (dayStart(value) === dayStart(now)) return text('today');
  if (dayStart(value) === dayStart(now) + dayLength) return text('tomorrow');
  return weekday(value);
}

// "today" also appears mid-sentence, so only these uses start with a capital.
function opening(value) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function part(h) {
  return text(h < 5 ? 'dawn' : h < 11 ? 'morning' : h < 13 ? 'noon' : h < 18 ? 'afternoon' : 'evening');
}

function forecast(value) {
  return text('day_time', {day: short(value), part: part(new Date(value).getUTCHours())})
    // English says "this evening", not "today evening".
    .replace(/^today (?=morning|afternoon|evening)/, 'this ');
}

function drawLead() {
  const first = quotas[0];
  const fields = {quota: first.name, value: pct(first.left)};
  const heading = el('h1', '');
  if (!first.bad) heading.textContent = text(quotas.some((q) => q.early) ? 'none_early' : 'all_ok');
  else if (!first.left) heading.append(...phrases('exhausted', {
    ...fields, value: el('b', 'week-warn', text('exhausted_accent')),
  }));
  else if (first.left <= 20) heading.append(...phrases('low', {
    ...fields, value: el('b', 'week-warn', text('low_accent', fields)),
  }));
  else heading.append(...phrases('empty_at', {
    ...fields, when: el('b', 'week-warn', forecast(first.end)),
  }));
  const lead = document.querySelector('[data-week-lead]');
  const wait = Math.max(1, Math.round((first.reset - now) / hour));
  lead.replaceChildren(...drawBoards(quotas, best, wait), heading);
  if (first.bad) {
    const tip = best ? phrases('switch', {
      best: el('b', 'week-ok', best.name), quota: first.name,
      reset: `${short(first.reset)} ${hm(first.reset)}`,
    })
      : [text('reset', {date: md(first.reset), time: hm(first.reset)})];
    lead.append(el('p', 'week-tip', ...tip));
  }
}

function resetLabel(quota, key = 'reset') {
  return text(key, {date: md(quota.reset), time: hm(quota.reset)});
}

function drawCalendar(select) {
  const race = section('week-race', text('race'), quotas.length > 1 ? hint('', text('pick_quota')) : null);
  const {slots, dates} = calendar(quotas, now);
  race.style.setProperty('--slots', slots.length);
  const dateStarts = new Set(dates.map(({index}) => index));
  const axis = el('div', 'week-lane week-axis');
  axis.setAttribute('aria-hidden', 'true');
  dates.forEach(({when, index, count}) => {
    const today = dayStart(when) === dayStart(now);
    const label = today ? el('span', 'week-axis-today', count > 1 ? text('today') : '')
      : el('span', '', el('span', 'week-axis-day', weekday(when) + ' '), md(when));
    label.style.gridColumn = `${index + 1} / span ${count}`;
    axis.append(label);
  });
  race.append(el('div', 'week-axis-row', axis));
  const rows = quotas.map((quota) => {
    const fields = {when: quota.bad && quota.left ? forecast(quota.end) : '',
      wait: Math.max(1, Math.round((quota.reset - quota.end) / hour))};
    const state = text(!quota.left ? 'waiting' : quota.bad ? 'empty_wait' : quota.early ? 'fresh' : 'enough', fields);
    const status = el('span', 'week-state', state);
    if (quota === best) status.append(...phrases('switch_short', {best: el('b', 'week-ok', text('switch_accent'))}));
    const lane = el('span', 'week-lane week-track');
    lane.setAttribute('aria-hidden', 'true');
    const reset = slots.findIndex((start) => slotState(quota, start, now) === 'reset');
    slots.forEach((start, index) => {
      const cell = el('i', `week-slot ${slotState(quota, start, now)}${dateStarts.has(index) ? ' week-slot-start' : ''}`);
      cell.style.gridColumn = String(index + 1);
      lane.append(cell);
    });
    const inline = el('span', 'week-reset-inline',
      el('b', '', resetLabel(quota)), el('em', '', text('full')));
    inline.style.gridColumn = `${reset + 1} / -1`;
    lane.append(inline);
    const children = [
      el('strong', 'week-quota-name', quota.name),
      el('span', 'week-quota-left', ...phrases('remaining', {value: el('b', '', pct(quota.left))})),
      lane, status, el('span', 'week-reset', resetLabel(quota)),
    ];
    const tone = quota.bad ? ' is-warn' : quota === best ? ' is-ok' : '';
    const row = quotas.length > 1
      ? control(`week-quota-row${tone}`, () => select(quota), ...children)
      : el('div', `week-quota-row${tone}`, ...children);
    if (quotas.length > 1) row.setAttribute('aria-label',
      [quota.name, text('remaining', {value: pct(quota.left)}), state, resetLabel(quota)].join(' '));
    row.classList.add('reset-below');
    race.append(row);
    return {row, quota, inline};
  });
  // Only keep the inline label when its own reset segment has room for it.
  const fit = () => rows.forEach(({row, inline, quota}) => {
    row.classList.remove('reset-below', 'reset-short', 'reset-no-note');
    inline.firstChild.textContent = resetLabel(quota);
    const width = inline.clientWidth;
    if (inline.scrollWidth > width) row.classList.add('reset-no-note');
    if (inline.scrollWidth > width) {
      inline.firstChild.textContent = resetLabel(quota, 'reset_short');
      row.classList.add('reset-short');
    }
    if (inline.scrollWidth > width || !width) row.classList.add('reset-below');
  });
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(fit).observe(race);
  return {race, rows};
}

function drawQuotas() {
  let chosen = quotas[0];
  let pickedDay = null;
  let pickedProject = null;
  let played = false;
  let columns = [];
  let dayButtons = [];
  let projectButtons = [];
  const battery = section('week-battery', '');
  const title = battery.querySelector('h2');
  const gist = el('p', 'week-gist');
  gist.setAttribute('aria-live', 'polite');
  const casing = el('div', 'week-case');
  casing.setAttribute('aria-hidden', 'true');
  const tags = el('div', 'week-tags');
  const key = el('div', 'week-key',
    el('span', '', el('i', 'week-used-key'), text('used')),
    el('span', '', el('i', 'week-left-key'), text('left')), el('span', '', text('column')));
  const replay = control('week-link', () => {
    pickedDay = pickedProject = null;
    mark();
    played = true;
    play();
  }, text('replay'));
  replay.setAttribute('data-week-hint', '');
  const foot = el('p', 'week-foot');
  battery.append(gist, casing, tags, el('div', 'week-under', key, replay), foot);
  const projects = section('week-projects', '');
  const projectsTitle = projects.querySelector('h2');
  const projectsHint = hint('week-sub', text('choose_project'));
  const back = control('week-link', () => {
    pickedDay = pickedProject = null;
    mark();
    (dayButtons[0]?.button || projectButtons[0]?.button)?.focus();
  }, text('whole'));
  back.setAttribute('data-week-hint', '');
  projects.firstChild.append(back);
  const list = el('div', 'week-project-list');
  projects.append(projectsHint, list);

  const {race, rows} = drawCalendar((quota) => {
    chosen = quota;
    pickedDay = pickedProject = null;
    draw();
  });

  function play() {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    casing.classList.remove('is-discharging');
    void casing.offsetWidth;
    casing.classList.add('is-discharging');
  }

  function describe() {
    if (!chosen.used) return [text('unused')];
    if (!chosen.recorded) return [text('unrecorded')];
    const used = chosen.days.filter((day) => day.value);
    const peak = Math.max(...used.map((day) => day.value));
    const peaks = used.filter((day) => day.value === peak);
    if (pickedDay) {
      return [
        text('day_use', {day: opening(short(pickedDay.when)), value: pct(pickedDay.value)}),
        ...pickedDay.parts.map((item) => el('span', 'week-gist-bit',
          swatch(projectInk(item.id)), projectName(item.id), ' ', pct(item.value))),
      ];
    }
    if (pickedProject !== null) {
      const matches = used.flatMap((day) => day.parts.filter((p) => p.id === pickedProject)
        .map((p) => ({day: short(day.when), share: p.value})));
      const high = Math.max(...matches.map((item) => item.share));
      const top = matches.filter((item) => item.share === high);
      const fields = {project: projectName(pickedProject), day: top[0].day, count: matches.length,
        value: pct(sum(matches.map((p) => p.share))), share: pct(high)};
      return phrases(matches.length === 1 ? 'project_one' : top.length > 1 ? 'project_many' : 'project_peak', fields);
    }
    if (peaks.length > 1) return [text('peak_many', {
      days: opening(peaks.map((day) => short(day.when)).join(text('join'))), value: pct(peak),
    })];
    const day = peaks[0];
    const main = day.parts.slice().sort((a, b) => Number(a.id < 0) - Number(b.id < 0) || b.value - a.value)[0];
    return phrases(main.value === peak ? 'peak_all' : 'peak_share', {
      when: text(used.length > 1 ? 'peak_one' : 'peak_used', {day: opening(short(day.when)), value: pct(peak)}),
      share: pct(main.value), project: projectName(main.id),
    });
  }

  casing.addEventListener('animationend', (event) => {
    if (event.target === columns[chosen.used - 1]?.element) casing.classList.remove('is-discharging');
  });

  function mark() {
    casing.classList.remove('is-discharging');
    const active = Boolean(pickedDay) || pickedProject !== null;
    columns.forEach(({element, day, id}) => {
      const hot = day && (pickedDay ? day === pickedDay : id === pickedProject);
      element.classList.toggle('hot', Boolean(hot));
      element.classList.toggle('dim', active && !hot);
    });
    gist.replaceChildren(...describe());
    dayButtons.forEach(({button, day}) => {
      const amount = pickedProject === null ? day.value
        : day.parts.find((item) => item.id === pickedProject)?.value || 0;
      const label = amount ? `−${pct(amount)}` : pct(0);
      button.setAttribute('aria-pressed', String(day === pickedDay));
      button.setAttribute('aria-label', text('heat_time_day', {day: opening(short(day.when)), value: pct(amount)}));
      button.querySelector('b').textContent = label;
      button.classList.toggle('dim', pickedProject !== null && !amount);
    });
    projectsTitle.textContent = pickedDay
      ? text('day_projects', {day: short(pickedDay.when), value: pct(pickedDay.value)})
      : text('projects', {quota: chosen.name});
    back.hidden = !active;
    const focus = projectButtons.find(({button}) => button === document.activeElement)?.id;
    const parts = pickedDay?.parts || chosen.parts;
    projectButtons = parts.map(({id, value}) => {
      const name = el('span', 'week-project-name', projectName(id));
      const bar = el('span', 'week-project-bar', swatch(projectInk(id)));
      bar.setAttribute('aria-hidden', 'true');
      bar.firstChild.style.width = pct(value);
      const button = control('week-project-row', () => {
        pickedProject = pickedProject === id ? null : id;
        pickedDay = null;
        mark();
      }, name, bar, el('b', '', pct(value)));
      button.setAttribute('aria-pressed', String(id === pickedProject));
      button.classList.toggle('dim', pickedProject !== null && id !== pickedProject);
      return {id, button};
    });
    list.replaceChildren(...projectButtons.map(({button}) => button));
    if (focus !== undefined) projectButtons.find(({id}) => id === focus)?.button.focus();
  }

  function draw() {
    rows.forEach(({row, quota}) => {
      row.classList.toggle('is-chosen', chosen === quota);
      if (quotas.length > 1) row.setAttribute('aria-pressed', String(chosen === quota));
    });
    const tone = chosen.bad ? ' is-warn' : chosen === best ? ' is-ok' : '';
    battery.className = 'week-section week-battery' + tone;
    const headline = !chosen.left ? 'exhausted_plain' : chosen.bad ? 'battery_out'
      : chosen.early ? 'battery_fresh' : 'battery_ok';
    title.textContent = text(headline, {quota: chosen.name, when: chosen.bad && chosen.left ? forecast(chosen.end) : ''});
    const used = chosen.days.filter((day) => day.value);
    const model = used.flatMap((day) => day.parts.flatMap(({id, value}) =>
      Array.from({length: value}, () => ({day, id}))));
    columns = Array.from({length: 100}, (_, index) => {
      const {day, id} = model[index] || {};
      const spent = index < chosen.used;
      const element = el('i', `week-column${spent ? ' is-used' : ''}${spent && !chosen.recorded ? ' is-block' : ''}`);
      element.style.setProperty('--delay', `${index * 20}ms`);
      if (day) element.style.setProperty('--project-ink', projectInk(id));
      if (index && index === chosen.used) element.classList.add('week-column-break');
      if (day && index && model[index - 1]?.day !== day) element.classList.add('week-column-break');
      return {element, day, id};
    });
    casing.classList.remove('is-discharging');
    casing.replaceChildren(...columns.map(({element}) => element));
    dayButtons = used.map((day) => ({
      day, button: control('week-day', () => {
        pickedDay = pickedDay === day ? null : day;
        pickedProject = null;
        mark();
      }, el('span', '', short(day.when)), el('b', '', `−${pct(day.value)}`)),
    }));
    const remaining = el('span', `week-day week-remainder${chosen.left < 5 ? ' is-tight' : ''}`, el('span', '', text('left')), el('b', '', pct(chosen.left)));
    const weight = (value) => `minmax(min-content,${Math.max(1, value)}fr)`;
    tags.style.gridTemplateColumns = [...used.map((day) => weight(day.value)), weight(chosen.left)].join(' ');
    tags.replaceChildren(...dayButtons.map(({button}) => button), remaining);
    foot.replaceChildren(...(used.length ? [hint('', text('choose_day'))] : []),
      el('span', '', text('caveat', {value: pct(chosen.left)})));
    replay.hidden = !chosen.used;
    projects.hidden = !chosen.parts.length;
    mark();
  }
  draw();
  if (typeof IntersectionObserver !== 'undefined') {
    const observer = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      if (!played) play();
      played = true;
    }, {threshold: .55});
    observer.observe(casing);
  }
  return [race, battery, projects];
}

function swatch(color) {
  const item = el('i', '');
  item.style.background = color;
  return item;
}

function drawWork() {
  const jobs = section('week-jobs', text('jobs'), el('p', '', text('jobs_note')));
  const rows = work.slice(0, 10).map((item, index) => {
    const [[quota, value], ...others] = item.shares;
    const amount = Math.round(value);
    const name = el('b', '', item.title || text('untitled'));
    if (item.title) {
      const mask = data.workMask.replace('{n}', String(index + 1));
      name.setAttribute('data-mask-as', mask);
      name.title = item.title;
    }
    const date = item.date?.replace(/(^|\/)0(?=\d)/g, '$1') || '';
    const details = el('div', 'week-job-name', name,
      el('small', '', projectName(item.project_idx), el('span', '', date)));
    const bar = el('span', 'week-job-bar', ...Array.from({length: amount}, () => swatch(projectInk(item.project_idx))));
    bar.setAttribute('aria-hidden', 'true');
    const expense = el('div', 'week-job-amount', el('b', '', amount ? pct(amount) : '<1%'), ' ', quota.name);
    const also = others.filter(([, share]) => share >= .95).map(([other, share]) => `${other.name} ${pct(Math.round(share))}`);
    if (also.length) expense.append(el('small', '', text('also', {quotas: also.join(text('join'))})));
    return el('div', 'week-job', details, bar, expense);
  });
  jobs.append(...rows.slice(0, 5));
  if (rows.length > 5) jobs.append(el('details', 'week-more',
    el('summary', '', text('more', {count: rows.length - 5})), ...rows.slice(5)));
  if (!rows.length) jobs.append(el('p', 'week-sub', text('no_work')));
  return jobs;
}

const sections = [];
if (quotas.length) {
  drawLead();
  sections.push(...drawQuotas(), drawWork());
}
const recent = recentWeek(data.recent);
if (recent) sections.push(drawRecent(recent));
root.replaceChildren(...sections);
"""
