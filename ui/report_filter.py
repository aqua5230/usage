# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Front-end report filtering and drill-down behavior."""

from __future__ import annotations

from .report_charts import CHART_SCALE_JS


REPORT_FILTER_JS = r"""(() => {
  const cubeNode = document.querySelector('#usage-cube-data');
  let cube = null;
  if (cubeNode) {
    try {
      cube = JSON.parse(cubeNode.textContent);
    } catch (_) {
      cube = null;
    }
  }

  let sessions = [];
  const sessionNode = document.querySelector('#usage-session-data');
  if (sessionNode) {
    try {
      const parsed = JSON.parse(sessionNode.textContent);
      if (Array.isArray(parsed)) sessions = parsed;
    } catch (_) {
      sessions = [];
    }
  }

/* CHART_SCALE */
  const agentColors = {
    'claude-code': '#5abfa0',
    codex: '#e0885a',
    antigravity: '#8f86c9',
    grok: '#c7839f',
    muse: '#d7ba62',
  };
  let activeBounds = null;
  let activeShortcut = null;

  function hasOwn(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function rowTokens(row) {
    return Number(row[4]) + Number(row[5]) + Number(row[6]) + Number(row[7]);
  }

  function aggregateRows(rows, groupIndex, rowFilter = null) {
    const result = {};
    rows.forEach((row) => {
      if (rowFilter && !rowFilter(row)) return;
      const key = String(row[groupIndex]);
      if (!Object.prototype.hasOwnProperty.call(result, key)) {
        result[key] = {tokens: 0, cost: 0, costKnown: false};
      }
      const item = result[key];
      item.tokens += rowTokens(row);
      item.cost += Number(row[8]);
      const model = cube.models[Number(row[2])];
      // 只有「所有模型都沒有公開價格」才算未知；單一模型的彙總結果與該模型的旗標相同。
      item.costKnown = item.costKnown || Boolean(model && model.cost_known);
    });
    return result;
  }

  function parseDate(value) {
    const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(value));
    if (!match) return null;
    const parsed = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }

  function formatDate(value) {
    return value.toISOString().slice(0, 10);
  }

  function shiftDate(value, days) {
    const result = new Date(value.getTime());
    result.setUTCDate(result.getUTCDate() + days);
    return result;
  }

  function isoWeek(value) {
    const tmp = new Date(Date.UTC(
      value.getUTCFullYear(), value.getUTCMonth(), value.getUTCDate()
    ));
    const dayNum = tmp.getUTCDay() || 7;
    tmp.setUTCDate(tmp.getUTCDate() + 4 - dayNum);
    const isoYear = tmp.getUTCFullYear();
    const yearStart = new Date(Date.UTC(isoYear, 0, 1));
    const week = Math.ceil((((tmp - yearStart) / 86400000) + 1) / 7);
    return {year: isoYear, week};
  }

  function isoWeekDate(year, week, weekday) {
    const jan4 = new Date(Date.UTC(year, 0, 4));
    const day = jan4.getUTCDay() || 7;
    const result = new Date(jan4);
    result.setUTCDate(
      jan4.getUTCDate() - (day - 1) + (week - 1) * 7 + (weekday - 1)
    );
    return result;
  }

  function eachDate(from, to, visit) {
    let cursor = parseDate(from);
    const end = parseDate(to);
    if (!cursor || !end) return;
    while (cursor <= end) {
      visit(cursor, formatDate(cursor));
      cursor = shiftDate(cursor, 1);
    }
  }

  function normalizeBounds(from, to) {
    const minimum = firstDay;
    const lastData = cube.dates[cube.dates.length - 1];
    const maximum = cube.today && cube.today > lastData ? cube.today : lastData;
    if (!minimum || !maximum) return null;
    let start = parseDate(from) ? String(from) : minimum;
    let end = parseDate(to) ? String(to) : maximum;
    start = start < minimum ? minimum : start > maximum ? maximum : start;
    end = end < minimum ? minimum : end > maximum ? maximum : end;
    if (start > end) [start, end] = [end, start];
    return {from: start, to: end};
  }

  function rangeBounds(key) {
    const minimum = firstDay;
    const lastData = cube.dates[cube.dates.length - 1];
    const today = cube.today || lastData;
    const last = parseDate(today);
    if (!minimum || !last) return null;
    let first = last;
    if (key === 'last7') first = shiftDate(last, -6);
    else if (key === 'last30') first = shiftDate(last, -29);
    else if (key === 'month') {
      first = new Date(Date.UTC(last.getUTCFullYear(), last.getUTCMonth(), 1));
    } else if (key === 'all') {
      return normalizeBounds(minimum, today > lastData ? today : lastData);
    }
    return normalizeBounds(formatDate(first), today);
  }

  function rowMatches(bounds) {
    return (row) => {
      const date = cube.dates[Number(row[0])];
      return Boolean(date && date >= bounds.from && date <= bounds.to);
    };
  }

  function summarizeRange(from, to, shortcut) {
    const bounds = normalizeBounds(from, to);
    if (!bounds) return null;
    const selected = rowMatches(bounds);
    const rows = cube.rows.filter(selected);
    const startDate = parseDate(bounds.from);
    const endDate = parseDate(bounds.to);
    const totalDays = Math.max(
      1,
      Math.round((endDate - startDate) / 86400000) + 1
    );
    const isSingleDay = bounds.from === bounds.to;
    // 用量紀錄開始前的日子只知道有開過 Claude Code，算進平均會偏低。
    const recordedFrom = firstTokenDate && firstTokenDate > bounds.from && firstTokenDate <= bounds.to
      ? firstTokenDate
      : bounds.from;
    const isToday = Boolean(isSingleDay && cube.today && bounds.from === cube.today);
    const previousTo = shiftDate(startDate, -1);
    // 單看前一週會忽高忽低，所以 7 天改跟前 4 週的平均比。
    const usualFrom = shiftDate(startDate, -28);
    const cubeUsualWeek = Boolean(
      totalDays === 7 && firstTokenDate && formatDate(usualFrom) >= firstTokenDate
    );
    const previousFrom = isSingleDay
      ? shiftDate(startDate, -14)
      : cubeUsualWeek ? usualFrom
      : shiftDate(previousTo, -(totalDays - 1));
    const previousBounds = {from: formatDate(previousFrom), to: formatDate(previousTo)};
    const previousRows = cube.rows.filter(rowMatches(previousBounds));
    const byDay = {};
    const claudeTokenDates = new Set();
    let unpricedTokens = 0;
    rows.forEach((row) => {
      const tokens = rowTokens(row);
      const day = cube.dates[Number(row[0])];
      byDay[day] = (byDay[day] || 0) + tokens;
      const agent = cube.agents[Number(row[1])];
      if (tokens > 0 && agent && agent.id === 'claude-code') claudeTokenDates.add(day);
      const model = cube.models[Number(row[2])];
      if (!model || !model.cost_known || (row[10] === 1 && !Number(row[8]))) unpricedTokens += tokens;
    });
    let hasUsualDay = false;
    let usualTokens = 0;
    let usualCost = 0;
    const usualProjectTokens = Object.create(null);
    if (isSingleDay) {
      const usualByDay = {};
      previousRows.forEach((row) => {
        const day = cube.dates[Number(row[0])];
        const project = String(cube.projects[Number(row[3])] || 'unknown');
        const tokens = rowTokens(row);
        usualProjectTokens[project] = (usualProjectTokens[project] || 0) + tokens;
        if (!Object.prototype.hasOwnProperty.call(usualByDay, day)) {
          usualByDay[day] = {tokens: 0, cost: 0};
        }
        usualByDay[day].tokens += tokens;
        usualByDay[day].cost += Number(row[8]) || 0;
      });
      const activeUsual = Object.values(usualByDay).filter((item) => item.tokens > 0);
      if (activeUsual.length >= 3) {
        hasUsualDay = true;
        usualTokens = activeUsual.reduce((sum, item) => sum + item.tokens, 0) / activeUsual.length;
        usualCost = activeUsual.reduce((sum, item) => sum + item.cost, 0) / activeUsual.length;
        Object.keys(usualProjectTokens).forEach((project) => {
          usualProjectTokens[project] /= activeUsual.length;
        });
      }
    }
    let hasContextBars = false;
    let hasContextAvg = false;
    let contextFrom = bounds.from;
    if (totalDays < 7) {
      if (firstTokenDate && firstTokenDate < bounds.from) {
        const fourteenBack = formatDate(shiftDate(startDate, -14));
        contextFrom = fourteenBack > firstTokenDate ? fourteenBack : firstTokenDate;
      }
      const hasChartTokens = cube.rows.some((row) => {
        const day = cube.dates[Number(row[0])];
        return Boolean(day && day >= contextFrom && day <= bounds.to && rowTokens(row) > 0);
      });
      hasContextBars = Boolean(hasChartTokens && contextFrom < bounds.from);
      hasContextAvg = Boolean(hasChartTokens && isSingleDay && hasUsualDay);
    }
    let peakDate = bounds.from;
    let peakTokens = -1;
    cube.dates.forEach((day) => {
      if (day < bounds.from || day > bounds.to) return;
      const tokens = byDay[day] || 0;
      if (tokens > peakTokens) {
        peakDate = day;
        peakTokens = tokens;
      }
    });
    const tokenTotal = rows.reduce((total, row) => total + rowTokens(row), 0);
    const costTotal = rows.reduce((total, row) => total + Number(row[8]), 0);
    const modelTotals = aggregateRows(rows, 2);
    let topModel = '';
    let topModelTokens = -1;
    Object.entries(modelTotals).forEach(([modelIndex, item]) => {
      if (item.tokens <= topModelTokens) return;
      topModelTokens = item.tokens;
      const model = cube.models[Number(modelIndex)];
      topModel = model ? String(model.name) : '';
    });
    const activeDates = new Set(Object.keys(byDay).filter((day) => byDay[day] > 0));
    const claudeDates = new Set((cube.claude_activity_dates || [])
      .filter((day) => day >= bounds.from && day <= bounds.to));
    const unknownLedgerDates = new Set(cube.unknown_ledger_dates || []);
    claudeDates.forEach((day) => activeDates.add(day));
    const claudeMissingDates = Array.from(claudeDates).filter((day) =>
      !claudeTokenDates.has(day) && !unknownLedgerDates.has(day)
    ).sort();
    const claudeMissingDays = claudeMissingDates.length;
    const hasCubePrevious = previousRows.length > 0 && Boolean(firstTokenDate) && previousBounds.from >= firstTokenDate;
    const storedPrev = Boolean(
      !hasCubePrevious
      && cube.prev
      && typeof cube.prev === 'object'
      && (shortcut === undefined || shortcut === 'all' || shortcut === cube.prev.period)
      && (() => {
        const allBounds = rangeBounds('all');
        return Boolean(allBounds && bounds.from === allBounds.from && bounds.to === allBounds.to);
      })()
    );
    const usualWeek = storedPrev ? Boolean(cube.prev.usual_week) : cubeUsualWeek;
    const weeks = cubeUsualWeek && !storedPrev ? 4 : 1;
    let previousProjectTokens = null;
    let previousModelShare = null;
    if (storedPrev) {
      previousProjectTokens = cube.prev.project_tokens || null;
      previousModelShare = (cube.prev.model_share && typeof cube.prev.model_share === 'object')
        ? cube.prev.model_share
        : null;
    } else if (hasCubePrevious) {
      previousProjectTokens = Object.create(null);
      const prevModelTok = Object.create(null);
      let prevTok = 0;
      previousRows.forEach((row) => {
        const value = rowTokens(row);
        prevTok += value;
        const proj = String(cube.projects[Number(row[3])] || 'unknown') || 'unknown';
        previousProjectTokens[proj] = (previousProjectTokens[proj] || 0) + value / weeks;
        const mod = cube.models[Number(row[2])];
        const modName = String((mod && mod.name) || 'unknown') || 'unknown';
        prevModelTok[modName] = (prevModelTok[modName] || 0) + value;
      });
      previousModelShare = Object.create(null);
      Object.entries(prevModelTok).forEach(([modelName, value]) => {
        previousModelShare[modelName] = prevTok > 0
          ? Math.floor((value / prevTok * 100) * 10 + 0.5) / 10
          : 0;
      });
    }
    return {
      contextFrom,
      topModel,
      topModelTokens,
      byDay,
      bounds,
      rows,
      isSingleDay,
      isToday,
      hasUsualDay,
      usualTokens,
      usualCost,
      usualProjectTokens,
      hasContextBars,
      hasContextAvg,
      hasWeeklyChart: false,
      tokens: tokenTotal,
      cost: costTotal,
      messages: rows.reduce((total, row) => total + Number(row[9]), 0),
      sessions: sessions.filter((session) => {
        const day = cube.dates[Number(session.date_idx)];
        return Boolean(day && day >= bounds.from && day <= bounds.to);
      }).length,
      activeDays: activeDates.size,
      claudeMissingDays,
      claudeMissingDates,
      totalDays,
      recordedFrom,
      peakDate,
      peakTokens: Math.max(0, peakTokens),
      unpricedTokens,
      // 前期只要有一天早於資料的第一天，那段本來就沒資料，拿來當基準會算出假成長。
      hasPrevious: hasCubePrevious || storedPrev,
      previousProjectTokens,
      previousProjects: previousProjectTokens === null ? null : Object.keys(previousProjectTokens),
      previousModelShare,
      previousTokens: storedPrev
        ? (Number(cube.prev.tokens) || 0)
        : previousRows.reduce((total, row) => total + rowTokens(row), 0) / weeks,
      usualWeek,
      previousCost: storedPrev
        ? (Number(cube.prev.cost) || 0)
        : previousRows.reduce((total, row) => total + Number(row[8]), 0) / weeks,
    };
  }

  window.usageReportFilter = {cube, aggregateRows, displayName, normalizeBounds, rangeBounds, summarizeRange, isoWeek};

  function rowName(row, selector) {
    const node = row.querySelector(selector);
    return node ? node.textContent.trim() : '';
  }

  function setToggleLabel(row, expanded, name) {
    const action = expanded ? shareConfig.collapse : shareConfig.expand;
    row.setAttribute('aria-label', `${action} ${name}`.trim());
  }

  function bindKeyboardToggle(row, toggle) {
    row.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      toggle();
    });
  }

  function modelChildren(group) {
    const children = [];
    let sibling = group.nextElementSibling;
    while (sibling && !sibling.classList.contains('model-group')) {
      if (sibling.classList.contains('model-child')) children.push(sibling);
      sibling = sibling.nextElementSibling;
    }
    return children;
  }

  function applyModelGroup(group, expanded) {
    modelChildren(group).forEach((child) => {
      child.hidden = !expanded;
    });
    group.setAttribute('aria-expanded', String(expanded));
    const arrow = group.querySelector('.arrow');
    if (arrow) arrow.textContent = expanded ? '▾' : '▸';
    setToggleLabel(group, expanded, rowName(group, '.sub-agent'));
  }

  function liveModelGroups() {
    return Array.from(
      document.querySelectorAll('.tools-section .tool-row.model-group[data-agent-id]')
    );
  }

  function expandedModelIds() {
    return new Set(
      liveModelGroups()
        .filter((group) => group.getAttribute('aria-expanded') === 'true')
        .map((group) => group.dataset.agentId)
    );
  }

  function saveModelGroups() {
    try {
      window.localStorage.setItem(
        'usage-report-model-groups',
        JSON.stringify(Array.from(expandedModelIds()))
      );
    } catch (_) {
      // Keep the state for this page when privacy settings deny storage.
    }
  }

  function bindModelGroup(group, expanded) {
    group.tabIndex = 0;
    applyModelGroup(group, expanded);
    const toggle = () => {
      applyModelGroup(group, group.getAttribute('aria-expanded') !== 'true');
      saveModelGroups();
    };
    group.addEventListener('click', toggle);
    bindKeyboardToggle(group, toggle);
  }

  let savedModelIds = new Set();
  try {
    const saved = JSON.parse(window.localStorage.getItem('usage-report-model-groups') || '[]');
    if (Array.isArray(saved)) {
      savedModelIds = new Set(saved.filter((value) => typeof value === 'string'));
    }
  } catch (_) {
    savedModelIds = new Set();
  }
  liveModelGroups().forEach((group) => {
    bindModelGroup(group, savedModelIds.has(group.dataset.agentId));
  });
  const {exportFrom, exportTo, exportShortcut, defaultRange} = document.body?.dataset || {};
  const dateFilter = document.querySelector('[data-date-filter]');
  const fromInput = dateFilter?.querySelector('[data-date-from]');
  const toInput = dateFilter?.querySelector('[data-date-to]');
  // Masked exports remove the cube, so restore their dates before the early return.
  if (exportFrom && exportTo && fromInput && toInput) {
    fromInput.value = exportFrom;
    toInput.value = exportTo;
  }
  if (!cube || !Array.isArray(cube.dates) || !Array.isArray(cube.rows)) return;
  // A fixed period keeps its own first day, even when that day has no records.
  const firstDay = cube.date_from && cube.date_from < cube.dates[0] ? cube.date_from : cube.dates[0];
  let firstTokenDate = null;
  cube.rows.forEach((row) => {
    if (rowTokens(row) <= 0) return;
    const day = cube.dates[Number(row[0])];
    if (day && (firstTokenDate === null || day < firstTokenDate)) firstTokenDate = day;
  });

  function formatTokens(value) {
    if (value >= 999950000) return `${(value / 1000000000).toFixed(2)}B`;
    if (value >= 999950) return `${(value / 1000000).toFixed(1)}M`;
    if (value >= 1000) return `${(value / 1000).toFixed(1)}K`;
    return String(value);
  }

  function formatInteger(value) {
    return Math.round(value).toLocaleString('en-US');
  }

  function formatCost(value, known) {
    if (!known) return '—';
    value = roundCost(value);
    const digits = value > 0 && value < 1 ? 4 : 2;
    return `$${value.toLocaleString('en-US', {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })}`;
  }

  function formatDuration(minutes) {
    const value = Number(minutes);
    if (!Number.isFinite(value) || value < 0) return '0m';
    if (value >= 60) {
      return `${Math.floor(value / 60)}h ${Math.floor(value % 60)}m`;
    }
    return `${Math.floor(value)}m`;
  }

  function displayName(value) {
    const text = value == null ? '' : String(value);
    return (!text || text === 'unknown') ? (shareConfig.unknown || 'unknown') : text;
  }

  function isUnattributed(value) {
    return value == null || value === '' || value === 'unknown';
  }

  function isUnattributedProjectRow(row) {
    return isUnattributed(cube.projects[Number(row[3])]);
  }

  function projectSummaryRows(rows) {
    const groups = {};
    rows.forEach((row) => {
      const projectIndex = Number(row[3]);
      const unattributed = isUnattributedProjectRow(row);
      const key = unattributed ? `u:${projectIndex}` : `p:${projectIndex}`;
      if (!Object.prototype.hasOwnProperty.call(groups, key)) {
        groups[key] = {
          projectIndex,
          name: String(cube.projects[projectIndex] || ''),
          isUnattributed: unattributed,
          tokens: 0,
          cost: 0,
          costKnown: false,
        };
      }
      const item = groups[key];
      item.tokens += rowTokens(row);
      item.cost += Number(row[8]);
      const model = cube.models[Number(row[2])];
      item.costKnown = item.costKnown || Boolean(model && model.cost_known);
    });
    const all = Object.values(groups)
      .filter((item) => item.tokens > 0 || item.cost > 0)
      .sort((left, right) => right.tokens - left.tokens || left.projectIndex - right.projectIndex);
    return {
      ranked: all.filter((item) => !item.isUnattributed),
      unattributed: all.filter((item) => item.isUnattributed),
    };
  }

  function modelColor(name) {
    const normalized = name.toLowerCase();
    if (normalized.startsWith('claude')) return '#5abfa0';
    if (normalized.startsWith('gemini')) return '#8f86c9';
    if (normalized.startsWith('gpt')) return '#e0885a';
    return '#8b8577';
  }

  function appendTextSpan(row, className, text, label = null) {
    const span = document.createElement('span');
    span.className = className;
    span.textContent = text;
    if (label !== null) span.dataset.label = label;
    row.append(span);
    return span;
  }

  function appendShareBar(container, share, color) {
    const bar = document.createElement('span');
    bar.className = 'share-bar';
    bar.setAttribute('aria-hidden', 'true');
    const fill = document.createElement('span');
    fill.style.width = `${Math.max(0, Math.min(100, share)).toFixed(2)}%`;
    fill.style.background = color;
    bar.append(fill);
    container.append(bar);
  }

  function clampedShare(share) {
    return Math.max(0, Math.min(100, share));
  }

  function appendLane(row, share, label, item = null, color = null, costKnown = true) {
    const lane = document.createElement('div');
    lane.className = 'hlane';
    lane.setAttribute('style', `--value:${formatPercent(clampedShare(share))}`);
    const bar = document.createElement('div');
    bar.className = 'hbar';
    bar.setAttribute('aria-hidden', 'true');
    bar.style.width = formatPercent(clampedShare(share));
    if (color) bar.style.background = color;
    const tail = document.createElement('span');
    tail.className = 'htail';
    appendTextSpan(tail, 'pct', label);
    if (item) {
      const detail = document.createElement('small');
      appendTextSpan(detail, 'tokens', formatTokens(item.tokens), shareConfig.tokens);
      appendTextSpan(detail, '', ' · ');
      appendTextSpan(detail, 'cost', formatCost(item.cost, costKnown), shareConfig.cost);
      tail.append(detail);
    }
    lane.append(bar, tail);
    row.append(lane);
  }

  function createRankRow(name, item, total, color, options = {}) {
    const share = total ? item.tokens / total * 100 : 0;
    const row = document.createElement('div');
    row.className = `rank-line${options.rowClass ? ` ${options.rowClass}` : ''}`;
    if (options.agentId !== undefined) row.dataset.agentId = String(options.agentId);
    if (options.projectIndex !== undefined) row.dataset.projectIndex = String(options.projectIndex);
    const head = document.createElement('div');
    head.className = 'hlabel';
    appendTextSpan(head, 'arrow', options.arrow || '→');
    appendTextSpan(head, options.nameClass || 'name', name);
    row.append(head);
    const costKnown = options.costKnown === undefined ? item.costKnown : options.costKnown;
    appendLane(row, share, formatPercent(share), item, color, costKnown);
    return row;
  }

  const projectSection = document.querySelector('.project-section');
  function removeProjectDetails(projectRow) {
    let sibling = projectRow.nextElementSibling;
    while (sibling && sibling.classList.contains('project-model-detail')) {
      const next = sibling.nextElementSibling;
      sibling.remove();
      sibling = next;
    }
  }

  function createProjectDetail(modelIndex, item, projectTokens) {
    const model = cube.models[modelIndex];
    const row = createRankRow(model ? displayName(model.name) : '', item, projectTokens, null,
      {rowClass: 'model-child project-model-detail', nameClass: 'model-name'});
    row.querySelector('.model-name').className = 'model-name child-model-name';
    return row;
  }

  function expandProject(projectRow) {
    const projectIndex = Number(projectRow.dataset.projectIndex);
    const byModel = aggregateRows(
      cube.rows,
      2,
      (row) => Number(row[3]) === projectIndex && !isUnattributedProjectRow(row) && (!activeBounds || rowMatches(activeBounds)(row))
    );
    const details = Object.entries(byModel)
      .map(([modelIndex, item]) => ({modelIndex: Number(modelIndex), ...item}))
      .filter((item) => item.tokens > 0 || item.cost > 0)
      .sort((left, right) => right.tokens - left.tokens || left.modelIndex - right.modelIndex);
    const projectTokens = details.reduce((total, item) => total + item.tokens, 0);
    let insertionPoint = projectRow;
    details.forEach((item) => {
      const detail = createProjectDetail(item.modelIndex, item, projectTokens);
      insertionPoint.after(detail);
      insertionPoint = detail;
    });
    projectRow.setAttribute('aria-expanded', 'true');
    const arrow = projectRow.querySelector('.arrow');
    if (arrow) arrow.textContent = '▾';
    setToggleLabel(projectRow, true, rowName(projectRow, '.name'));
  }

  function collapseProject(projectRow) {
    removeProjectDetails(projectRow);
    projectRow.setAttribute('aria-expanded', 'false');
    const arrow = projectRow.querySelector('.arrow');
    if (arrow) arrow.textContent = '▸';
    setToggleLabel(projectRow, false, rowName(projectRow, '.name'));
  }

  function bindProjectRow(row) {
    row.tabIndex = 0;
    collapseProject(row);
    const toggle = () => {
      if (row.getAttribute('aria-expanded') === 'true') collapseProject(row);
      else expandProject(row);
    };
    row.addEventListener('click', toggle);
    bindKeyboardToggle(row, toggle);
  }

  document.querySelectorAll('.project-section .rank-line[data-project-index]').forEach(bindProjectRow);

  const toolMetadata = new Map();
  document.querySelectorAll('.tools-section .tool-row').forEach((row) => {
    if (row.dataset.agentId !== undefined && isUnattributed(row.dataset.agentId)) return;
    const name = rowName(row, '.sub-agent');
    const plan = row.querySelector('.sub-plan');
    const since = row.querySelector('.sub-since');
    toolMetadata.set(row.dataset.agentId || `name:${name}`, {
      name,
      plan: plan ? plan.textContent : '',
      since: since ? since.textContent : '',
    });
  });

  function createToolRow(agent, item, total) {
    const row = document.createElement('div');
    row.className = 'tool-row model-group';
    row.dataset.agentId = String(agent.id);
    const head = document.createElement('div');
    head.className = 'tool-head hlabel';
    appendTextSpan(head, 'arrow', '▸');
    appendTextSpan(head, 'sub-agent', isUnattributed(agent.id) ? shareConfig.unattributedTools : displayName(agent.name));
    const metadata = toolMetadata.get(String(agent.id)) || toolMetadata.get(`name:${agent.name}`);
    appendToolPlan(head, metadata);
    row.append(head);
    const share = total ? item.tokens / total * 100 : 0;
    appendLane(row, share, formatPercent(share), item, null, item.costKnown);
    return row;
  }

  function appendToolPlan(head, metadata) {
    const plan = document.createElement('small');
    plan.className = 'tool-plan';
    if (metadata && metadata.plan) appendTextSpan(plan, 'sub-plan', metadata.plan);
    if (metadata && metadata.since) {
      const since = appendTextSpan(plan, 'sub-since', metadata.since);
      since.setAttribute('data-mask', '');
    }
    head.append(plan);
  }

  function createSubscriptionOnlyRow(metadata) {
    const row = document.createElement('div');
    row.className = 'tool-row';
    const head = document.createElement('div');
    head.className = 'tool-head hlabel';
    appendTextSpan(head, 'sub-agent', metadata.name);
    appendToolPlan(head, metadata);
    row.append(head);
    return row;
  }

  function rebuildTools(summary) {
    const tools = document.querySelector('.tools-section .tools');
    if (!tools) return;
    const expanded = expandedModelIds();
    tools.querySelectorAll('.tool-row, .model-child').forEach((row) => row.remove());
    const byAgent = aggregateRows(summary.rows, 1);
    const entries = Object.entries(byAgent)
      .map(([agentIndex, item]) => ({agentIndex: Number(agentIndex), ...item}))
      .filter((item) => item.tokens > 0 || item.cost > 0)
      .sort((left, right) => Number(isUnattributed(cube.agents[left.agentIndex]?.id)) - Number(isUnattributed(cube.agents[right.agentIndex]?.id)) || right.tokens - left.tokens || left.agentIndex - right.agentIndex);
    const usedIds = new Set();
    entries.forEach((item, index) => {
      const agent = cube.agents[item.agentIndex];
      if (!agent) return;
      usedIds.add(String(agent.id));
      const groupRow = createToolRow(agent, item, summary.tokens);
      if (isUnattributed(agent.id)) groupRow.querySelector('.hbar').style.background = 'var(--chart-neutral)';
      else if (index === 0) groupRow.querySelector('.hbar').style.background = 'var(--chart-accent)';
      tools.append(groupRow);
      const byModel = aggregateRows(
        summary.rows,
        2,
        (row) => Number(row[1]) === item.agentIndex
      );
      Object.entries(byModel)
        .map(([modelIndex, modelItem]) => ({modelIndex: Number(modelIndex), ...modelItem}))
        .sort((left, right) => right.tokens - left.tokens || left.modelIndex - right.modelIndex)
        .forEach((modelItem) => {
          const model = cube.models[modelItem.modelIndex];
          if (!model) return;
          tools.append(createRankRow(
            String(model.name), modelItem, summary.tokens,
            null, {rowClass: 'model-child'}
          ));
        });
      bindModelGroup(groupRow, expanded.has(String(agent.id)));
    });
    toolMetadata.forEach((metadata, key) => {
      if (!metadata.plan && !metadata.since) return;
      const matchedAgent = cube.agents.find((agent) => (
        String(agent.id) === key || `name:${agent.name}` === key
      ));
      if (!matchedAgent || !usedIds.has(String(matchedAgent.id))) {
        const unattributed = Array.from(tools.querySelectorAll('.tool-row')).find((row) => row.dataset.agentId !== undefined && isUnattributed(row.dataset.agentId));
        tools.insertBefore(createSubscriptionOnlyRow(metadata), unattributed || null);
      }
    });
  }

  function rebuildProjects(summary) {
    if (!projectSection) return;
    const list = projectSection.querySelector('.rank-list');
    if (!list) return;
    list.replaceChildren();
    const {ranked, unattributed} = projectSummaryRows(summary.rows);
    const displayed = ranked.slice(0, 10)
      .filter((project, index) => index < 3 || project.tokens * 100 >= summary.tokens);
    displayed.forEach((project, index) => {
      const row = createRankRow(
        displayName(project.name),
        project,
        summary.tokens,
        index === 0 ? 'var(--chart-accent)' : null,
        {projectIndex: project.projectIndex, showShare: true}
      );
      list.append(row);
      bindProjectRow(row);
    });
    const remaining = summary.tokens - [...displayed, ...unattributed].reduce((sum, project) => sum + project.tokens, 0);
    if (remaining > 0) {
      const cost = Math.max(0, summary.cost - [...displayed, ...unattributed].reduce((sum, project) => sum + project.cost, 0));
      const others = ranked.slice(displayed.length);
      const otherCostKnown = others.length ? others.some((project) => project.costKnown) : true;
      const other = createRankRow(shareConfig.projectOthers, {tokens: remaining, cost}, summary.tokens, 'var(--chart-neutral)', {costKnown: otherCostKnown, showShare: true});
      other.dataset.projectOther = 'true';
      list.append(other);
    }
    if (unattributed.length) {
      const item = {
        tokens: unattributed.reduce((sum, project) => sum + project.tokens, 0),
        cost: unattributed.reduce((sum, project) => sum + project.cost, 0),
        costKnown: unattributed.some((project) => project.costKnown),
      };
      list.append(createRankRow(shareConfig.unattributedProjects, item, summary.tokens, 'var(--chart-neutral)', {costKnown: item.costKnown, showShare: true}));
    }
    if (!ranked.length && !unattributed.length && remaining <= 0) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = `→ ${shareConfig.emptyProjects}`;
      list.append(empty);
    }
  }

  function deltaText(current, previous, hasPrevious, usualWeek) {
    if (!hasPrevious || previous <= 0) return '';
    const pct = roundHalfAway((current - previous) / previous * 100);
    if (pct === 0) return usualWeek ? shareConfig.kpiSameAsUsualWeek : shareConfig.kpiSameAsPrev;
    return `${pct > 0 ? '↑' : '↓'}${Math.abs(pct)}% ${usualWeek ? shareConfig.vsUsualWeek : shareConfig.vsPrevious}`;
  }

  const cardCache = new Map();
  document.querySelectorAll('.cards .card[data-card], .card[data-card]').forEach((card) => {
    if (card.dataset.card) cardCache.set(card.dataset.card, card);
  });

  function ensureCard(key) {
    let card = cardCache.get(key) || document.querySelector(`.card[data-card="${key}"]`);
    if (!card) {
      card = document.createElement('div');
      card.className = 'card';
      card.dataset.card = key;
      card.append(document.createElement('span'), document.createElement('b'));
    }
    cardCache.set(key, card);
    return card;
  }

  function updateCard(key, value, subtitle, label = null, title = '') {
    const card = ensureCard(key);
    if (!card) return null;
    if (label !== null) {
      let heading = card.querySelector('span');
      if (!heading) {
        heading = document.createElement('span');
        card.insertBefore(heading, card.firstChild);
      }
      heading.textContent = label;
    }
    const main = card.querySelector('b');
    if (main) {
      main.textContent = value;
      if (title) main.setAttribute('title', title);
      else main.removeAttribute('title');
    }
    let sub = card.querySelector('i');
    if (!subtitle) {
      if (sub) sub.remove();
      return card;
    }
    if (!sub) {
      sub = document.createElement('i');
      card.append(sub);
    }
    sub.textContent = subtitle;
    return card;
  }

  // Same precision as Python's _round_cost, so summing noise cannot flip a .5.
  function roundCost(value) {
    return Math.round(value * 10000) / 10000;
  }

  function updateSummary(summary) {
    const tokenDelta = summary.isSingleDay
      ? (summary.hasUsualDay
        ? String(shareConfig.kpiUsual || '').replace('{value}', formatTokens(roundHalfAway(summary.usualTokens)))
        : '')
      : deltaText(summary.tokens, summary.previousTokens, summary.hasPrevious, summary.usualWeek);
    const average = !summary.isSingleDay && summary.tokens > 0
      ? String(shareConfig.kpiAverage || '').replace('{value}', formatTokens(roundHalfAway(
        summary.tokens / daysBetween(summary.recordedFrom, summary.bounds.to)
      )))
      : '';
    const tokenSub = [tokenDelta, average].filter(Boolean).join('\n');
    const costCompare = summary.isSingleDay
      ? (summary.hasUsualDay
        ? String(shareConfig.kpiUsual || '').replace('{value}', formatCost(roundHalfAway(summary.usualCost * 10000) / 10000, true))
        : '')
      : deltaText(roundCost(summary.cost), roundCost(summary.previousCost), summary.hasPrevious, summary.usualWeek);
    const unpricedPct = summary.tokens > 0
      ? formatPercent(summary.unpricedTokens / summary.tokens * 100, 0).slice(0, -1)
      : '0';
    const unpriced = unpricedPct === '0' ? '' : shareConfig.costUnpriced.replace('{pct}', unpricedPct);
    const tokensCard = updateCard(
      'tokens',
      `≈ ${formatTokens(summary.tokens)}`,
      tokenSub,
      shareConfig.kpiTokens || null,
      formatInteger(summary.tokens),
    );
    const costCard = updateCard(
      'cost',
      formatCost(summary.cost, true),
      [costCompare, unpriced].filter(Boolean).join('\n'),
      shareConfig.kpiCost || null,
    );
    const visibleCards = [tokensCard, costCard];
    if (!summary.isSingleDay) {
      visibleCards.push(updateCard(
        'active',
        shareConfig.kpiActiveValue
          .replace('{active}', summary.activeDays)
          .replace('{total}', summary.totalDays),
        summary.totalDays > summary.activeDays
          ? shareConfig.kpiIdleDays.replace('{days}', summary.totalDays - summary.activeDays)
          : shareConfig.kpiEveryDay,
        shareConfig.kpiActive || null,
      ));
    }
    if (summary.bounds.to === cube.today) visibleCards.push(cardCache.get('quota'));
    const cardsContainer = document.querySelector('.cards');
    if (cardsContainer) cardsContainer.replaceChildren(...visibleCards.filter(Boolean));
  }

  function rebuildMissingUsage(summary) {
    const appendix = document.querySelector('.report-appendix');
    if (!appendix) return;
    const previous = appendix.querySelector('.missing-usage-section');
    if (previous) previous.remove();
    const dates = summary.claudeMissingDates;
    if (!dates.length) return;
    const ranges = [];
    let start = dates[0]; let end = start;
    function addRange() { ranges.push(start === end ? start : `${start}–${end}`); }
    dates.slice(1).forEach((day) => {
      if (formatDate(shiftDate(parseDate(end), 1)) === day) end = day;
      else { addRange(); start = end = day; }
    });
    addRange();
    const section = document.createElement('section');
    section.className = 'section missing-usage-section';
    const prompt = document.createElement('div'); prompt.className = 'prompt';
    appendTextSpan(prompt, '', '[usage]>');
    appendTextSpan(prompt, 'prompt-title', ` ${shareConfig.missingUsageTitle}`);
    const rule = document.createElement('div'); rule.className = 'rule';
    rule.setAttribute('aria-hidden', 'true');
    rule.textContent = '────────────────────────────────────────────────────────';
    const body = document.createElement('p'); body.className = 'pricing-hint';
    body.textContent = shareConfig.missingUsageBody
      .replace('{days}', summary.claudeMissingDays)
      .replace('{ranges}', ranges.join(shareConfig.sourceSeparator));
    section.append(prompt, rule, body);
    appendix.append(section);
  }

  function daysBetween(from, to) {
    return Math.max(1, Math.round((parseDate(to) - parseDate(from)) / 86400000) + 1);
  }

  function updateNarrative(summary) {
    const node = document.querySelector('.narrative');
    if (!node || !shareConfig.narrative) return;
    let text;
    if (summary.tokens <= 0) {
      text = String(shareConfig.narrativeNone || '');
    } else if (!summary.isSingleDay) {
      text = shareConfig.narrative
        .replace('{top_model}', displayName(summary.topModel))
        .replace('{pct}', formatPercent(summary.topModelTokens / summary.tokens * 100, 0).slice(0, -1));
    } else {
      const mmdd = summary.bounds.from.slice(5).replace('-', '/');
      const dayLabel = summary.isToday
        ? String(shareConfig.dayToday || '')
        : String(shareConfig.dayDate || '').replace('{date}', mmdd);
      const modelLabel = displayName(summary.topModel);
      if (!summary.hasUsualDay) {
        text = String(shareConfig.narrativeDayPlain || '')
          .replace('{day}', dayLabel)
          .replace('{top_model}', modelLabel);
      } else {
        const ratio = summary.tokens / summary.usualTokens;
        if (ratio >= 1.15) {
          text = String(shareConfig.narrativeDayOver || '')
            .replace('{day}', dayLabel)
            .replace('{ratio}', formatPercent(ratio, 1).slice(0, -1))
            .replace('{top_model}', modelLabel);
        } else if (ratio >= 0.85) {
          text = String(shareConfig.narrativeDayNear || '')
            .replace('{day}', dayLabel)
            .replace('{top_model}', modelLabel);
        } else {
          text = String(shareConfig.narrativeDayUnder || '')
            .replace('{day}', dayLabel)
            .replace('{pct}', formatPercent(ratio * 100, 0).slice(0, -1))
            .replace('{top_model}', modelLabel);
        }
      }
    }
    // 跟 html_report._nowrap_html 同一套規則：帶連字號的字不准折行。
    node.replaceChildren(...text.split(/([\w.]+(?:-[\w.]+)+)/).map((part, index) => {
      if (index % 2 === 0) return document.createTextNode(part);
      const span = document.createElement('span');
      span.className = 'nowrap';
      span.textContent = part;
      return span;
    }));
  }

  function updatePeriod(bounds) {
    const period = document.querySelector('[data-report-period]');
    if (period) period.textContent = `${bounds.from} -> ${bounds.to}`;
  }

  function replaceSectionBody(section, ...nodes) {
    const prompt = section.querySelector('.prompt');
    const rule = section.querySelector('.rule');
    Array.from(section.children).forEach((child) => {
      if (child !== prompt && child !== rule && !child.classList.contains('report-subtitle') && !child.classList.contains('report-source') && !child.classList.contains('report-pricing')) child.remove();
    });
    const footer = section.querySelector('.report-source');
    nodes.forEach((node) => section.insertBefore(node, footer));
  }

  function weekIsInProgress(week, dateTo) {
    return isoWeekDate(week.year, week.week, 7) > dateTo;
  }

  function roundHalfAway(value) {
    return value >= 0 ? Math.floor(value + 0.5) : Math.ceil(value - 0.5);
  }

  function trendDelta(current, previous) {
    if (previous === 0) {
      if (current === 0) return {className: 'flat', label: '→ 0%'};
      return {className: 'up', label: `↗ ${shareConfig.trendMarkerNew}`};
    }
    const rawPct = (current - previous) / previous * 100;
    if (Math.abs(rawPct) <= 5) return {className: 'flat', label: '→ 0%'};
    const pct = roundHalfAway(rawPct);
    if (rawPct > 0) return {className: current >= previous * 2 ? 'surge' : 'up', label: `↗ +${pct}%`};
    return {className: 'down', label: `↘ ${pct}%`};
  }

  function trendSummaryText(weekly, dateTo) {
    const completed = weekly.length && weekIsInProgress(weekly[weekly.length - 1], dateTo)
      ? weekly.slice(0, -1)
      : weekly;
    if (completed.length < 2) return `→ ${shareConfig.trendCompareFirst}`;
    const last = completed[completed.length - 1];
    const week = formatDate(isoWeekDate(last.year, last.week, 1)).slice(5).replace('-', '/');
    const label = (text) => text.replace('{week}', String(week));
    const current = completed[completed.length - 1].tokens;
    const previous = completed[completed.length - 2].tokens;
    if (previous === 0) {
      if (current === 0) return `→ ${label(shareConfig.trendCompareFlat)}`;
      return `→ ${label(shareConfig.trendCompareNew)}`;
    }
    const rawPct = (current - previous) / previous * 100;
    if (Math.abs(rawPct) <= 5) return `→ ${label(shareConfig.trendCompareFlat)}`;
    const pct = roundHalfAway(rawPct);
    if (rawPct > 0) {
      const ratio = (current / previous).toFixed(1);
      return `→ ${label(shareConfig.trendCompareUp).replace('{ratio}', ratio)}`;
    }
    return `→ ${label(shareConfig.trendCompareDown).replace('{pct}', String(Math.abs(pct)))}`;
  }

  function rebuildTrend(summary) {
    const section = document.querySelector('.trend-section');
    if (!section) return;
    const byDayCost = {};
    summary.rows.forEach((row) => {
      const day = cube.dates[Number(row[0])];
      if (day) byDayCost[day] = (byDayCost[day] || 0) + Number(row[8]);
    });
    const weeklyMap = {};
    const weeklyOrder = [];
    eachDate(summary.recordedFrom, summary.bounds.to, (date, key) => {
      const iso = isoWeek(date);
      const bucketKey = `${iso.year}-W${String(iso.week).padStart(2, '0')}`;
      if (!Object.prototype.hasOwnProperty.call(weeklyMap, bucketKey)) {
        weeklyMap[bucketKey] = {year: iso.year, week: iso.week, tokens: 0, cost: 0};
        weeklyOrder.push(bucketKey);
      }
      const bucket = weeklyMap[bucketKey];
      bucket.tokens += summary.byDay[key] || 0;
      bucket.cost += byDayCost[key] || 0;
    });
    const weekly = weeklyOrder.map((key) => weeklyMap[key]);
    if (!weekly.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = `→ ${shareConfig.emptyDaily}`;
      replaceSectionBody(section, empty);
      return;
    }
    const dateTo = parseDate(summary.bounds.to);
    const rangeStart = parseDate(summary.recordedFrom);
    const firstPartial = rangeStart && rangeStart.getUTCDay() !== 1;
    const maxTokens = weekly.reduce((max, week) => Math.max(max, week.tokens), 0);
    const complete = weekly.map((week, index) => index).filter((index) => (
      !(index === 0 && firstPartial) && !weekIsInProgress(weekly[index], dateTo)
    ));
    summary.hasWeeklyChart = complete.length >= 2;
    const dailyChart = window.usageReportDaily && window.usageReportDaily.buildDailyChart
      ? window.usageReportDaily.buildDailyChart(summary)
      : null;
    if (complete.length < 2) {
      replaceSectionBody(section, ...(dailyChart ? [dailyChart] : []));
      return;
    }
    let peak = complete.reduce((best, index) => best < 0 || weekly[index].tokens > weekly[best].tokens ? index : best, -1);
    let latest = complete.length ? complete[complete.length - 1] : -1;
    if (peak >= 0 && !weekly[peak].tokens) peak = latest = -1;
    const ticks = maxTokens > 0 ? niceTicks(maxTokens, 1, true) : [0, 1, 2, 3, 4];
    const ceiling = ticks[ticks.length - 1];
    // On narrow columns the number would cover a taller neighbour.
    const latestLabelFits = latest < 0 || weekly.length <= 16 || weekly
      .slice(Math.max(0, latest - 1), latest + 2)
      .every((week) => week.tokens <= weekly[latest].tokens);
    const tickIndices = new Set(Array.from({length: 8}, (_, i) => Math.round(i * (weekly.length - 1) / 7)));
    const wrap = document.createElement('div');
    wrap.className = 'trend';
    const chart = document.createElement('div');
    chart.className = 'weekly-chart';
    const grid = document.createElement('div');
    grid.className = 'weekly-ygrid';
    grid.setAttribute('aria-hidden', 'true');
    ticks.forEach((tick, i) => {
      const line = document.createElement('div');
      line.className = `weekly-grid${i === 0 ? ' zero' : ''}`;
      line.style.bottom = formatPercent(i / (ticks.length - 1) * 100, 2);
      appendTextSpan(line, '', formatAxisTokens(tick));
      grid.append(line);
    });
    const columns = document.createElement('div');
    columns.className = 'weekly-columns';
    columns.setAttribute('style', `--weeks:${weekly.length}`);
    const xlabels = document.createElement('div');
    xlabels.className = 'weekly-xlabels';
    xlabels.setAttribute('style', `--weeks:${weekly.length}`);
    xlabels.setAttribute('aria-hidden', 'true');
    chart.append(grid, columns, xlabels);
    weekly.forEach((week, idx) => {
      const isoStart = isoWeekDate(week.year, week.week, 1);
      const isoEnd = isoWeekDate(week.year, week.week, 7);
      const weekStart = rangeStart && isoStart < rangeStart ? rangeStart : isoStart;
      const weekEnd = dateTo && isoEnd > dateTo ? dateTo : isoEnd;
      const row = document.createElement('div');
      row.className = `trend-row weekly-column${!complete.includes(idx) ? ' partial' : idx === peak ? ' peak' : ''}`;
      row.style.height = formatPercent(week.tokens / ceiling * 100, 2);
      row.tabIndex = 0;
      const days = Math.round((weekEnd - weekStart) / 86400000) + 1;
      const partial = idx === 0 && days < 7 ? ` · ${shareConfig.trendPartialWeek.replace('{days}', String(days))}` : '';
      appendTextSpan(row, 'week', `${formatDate(weekStart).slice(5).replace('-', '/')}–${formatDate(weekEnd).slice(5).replace('-', '/')}${partial}`);
      const tokensNode = document.createElement('em');
      tokensNode.textContent = formatTokens(week.tokens);
      row.append(tokensNode);
      const delta = document.createElement('span');
      if (idx === weekly.length - 1 && dateTo && weekIsInProgress(week, dateTo)) {
        delta.className = 'delta flat';
        delta.textContent = shareConfig.trendWeekInProgress;
      } else if (idx > 0 && !(idx === 1 && firstPartial)) {
        const change = trendDelta(week.tokens, weekly[idx - 1].tokens);
        delta.className = `delta ${change.className}`;
        delta.textContent = change.label;
      } else {
        delta.className = 'delta flat';
      }
      row.append(delta);
      row.setAttribute('title', `${formatDate(weekStart)} – ${formatDate(weekEnd)}${partial} · ${formatTokens(week.tokens)} · ${formatCost(week.cost, true)}${delta.textContent ? ` · ${delta.textContent}` : ''}`);
      if (idx === peak || (idx === latest && latestLabelFits)) {
        const number = document.createElement('strong');
        number.textContent = formatTokens(week.tokens);
        row.append(number);
      }
      columns.append(row);
      appendTextSpan(xlabels, '', tickIndices.has(idx) ? formatDate(weekStart).slice(5).replace('-', '/') : '');
    });
    const heading = document.createElement('p');
    heading.className = 'cache-heading weekly-heading';
    heading.textContent = shareConfig.weekly_chart_title;
    if (complete.length >= 2 && peak >= 0) {
      const week = weekly[peak];
      const monday = formatDate(isoWeekDate(week.year, week.week, 1)).slice(5).replace('-', '/');
      heading.textContent = String(shareConfig.title_trend_peak_week || heading.textContent || '').replace('{date}', monday);
    }
    wrap.append(heading, chart);
    const note = document.createElement('div');
    note.className = 'weekly-note';
    note.textContent = `● ${shareConfig.trendIncompleteWeek}`;
    wrap.append(note);
    const summaryNode = document.createElement('div');
    summaryNode.className = 'trend-summary';
    summaryNode.textContent = trendSummaryText(firstPartial ? weekly.slice(1) : weekly, dateTo);
    wrap.append(summaryNode);
    replaceSectionBody(section, ...(dailyChart ? [dailyChart, wrap] : [wrap]));
  }

  function cacheHitRate(item) {
    const context = item.input + item.cacheWrite + item.cacheRead;
    return context === 0 ? null : item.cacheRead / context * 100;
  }

  function rebuildComposition(summary) {
    const section = document.querySelector('.composition-section');
    if (!section) return;
    let input = 0;
    let output = 0;
    let cacheWrite = 0;
    let cacheRead = 0;
    summary.rows.forEach((row) => {
      if (row[10]) return;
      input += Number(row[4]);
      output += Number(row[5]);
      cacheWrite += Number(row[6]);
      cacheRead += Number(row[7]);
    });
    const total = input + output + cacheWrite + cacheRead;
    const missing = Math.max(0, summary.tokens - total);
    const missingNote = section.querySelector('[data-composition-missing]');
    if (missingNote) {
      missingNote.hidden = missing === 0;
      missingNote.textContent = shareConfig.compositionMissing.replace('{tokens}', formatTokens(missing));
    }
    if (total <= 0 && missing === 0) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    const lists = section.querySelectorAll('.rank-list');
    if (lists.length < 2) return;
    const parts = [
      {key: 'input', name: shareConfig.compositionInput, tokens: input},
      {key: 'output', name: shareConfig.compositionOutput, tokens: output},
      {key: 'cache_write', name: shareConfig.compositionCacheWrite, tokens: cacheWrite},
      {key: 'cache_read', name: shareConfig.compositionCacheRead, tokens: cacheRead},
    ]
      .filter((part) => part.tokens > 0)
      .sort((left, right) => right.tokens - left.tokens);
    lists[0].replaceChildren();
    const stack = section.querySelector('.composition-stack');
    if (stack) stack.replaceChildren();
    parts.forEach((part, index) => {
      const share = part.tokens / total * 100;
      const row = document.createElement('span');
      row.className = 'composition-item';
      const dot = document.createElement('i');
      dot.className = `stack-${index}`;
      row.append(dot);
      const label = document.createElement('span');
      appendTextSpan(label, 'name', part.name);
      appendTextSpan(label, '', ' ');
      appendTextSpan(label, 'pct', formatPercent(share));
      appendTextSpan(label, '', '（');
      appendTextSpan(label, 'tokens', formatTokens(part.tokens));
      appendTextSpan(label, '', '）');
      row.append(label);
      if (stack) {
        const segment = document.createElement('div');
        segment.className = `stack-segment stack-${index}`;
        segment.style.flex = String(part.tokens);
        if (index === 0) segment.textContent = formatPercent(share);
        stack.append(segment);
      }
      lists[0].append(row);
    });
    const byAgent = {};
    summary.rows.forEach((row) => {
      if (row[10]) return;
      const key = String(row[1]);
      if (!Object.prototype.hasOwnProperty.call(byAgent, key)) {
        byAgent[key] = {input: 0, cacheWrite: 0, cacheRead: 0};
      }
      const item = byAgent[key];
      item.input += Number(row[4]);
      item.cacheWrite += Number(row[6]);
      item.cacheRead += Number(row[7]);
    });
    const agents = Object.entries(byAgent)
      .map(([agentIndex, item]) => ({
        agentIndex: Number(agentIndex),
        rate: cacheHitRate(item),
      }))
      .sort((left, right) => (
        Number(left.rate === null) - Number(right.rate === null)
        || (right.rate || 0) - (left.rate || 0)
        || left.agentIndex - right.agentIndex
      ));
    lists[1].replaceChildren();
    agents.forEach((item) => {
      const agent = cube.agents[item.agentIndex];
      if (!agent) return;
      const row = document.createElement('div');
      row.className = 'rank-line';
      const head = document.createElement('div');
      head.className = 'hlabel';
      appendTextSpan(head, 'name', displayName(agent.name));
      row.append(head);
      appendLane(row, item.rate || 0, item.rate === null ? '—' : formatPercent(item.rate));
      lists[1].append(row);
    });
  }

  function appendCell(row, text, className) {
    const cell = document.createElement('td');
    if (className) cell.className = className;
    cell.textContent = text;
    row.append(cell);
    return cell;
  }

  function formatQuotaPct(value) {
    if (value === null || value === undefined || !(Number(value) > 0)) return '—';
    const numeric = Number(value);
    if (numeric > 0 && numeric < 0.1) return '<0.1%';
    const number = formatPercent(numeric, numeric < 0.95 ? 1 : 0).slice(0, -1);
    return String(shareConfig.quotaApprox || '').replace('{value}', number);
  }

  function sessionHasQuota(session) {
    return session.quota_pct !== null && session.quota_pct !== undefined && Number(session.quota_pct) > 0;
  }

  function sessionQuotaText(session) {
    if (!sessionHasQuota(session)) return '—';
    const pctText = formatQuotaPct(session.quota_pct);
    const name = String(session.quota_name || '').trim();
    return name ? `${pctText} · ${name}` : pctText;
  }

  function rebuildSessions(summary) {
    const section = document.querySelector('.session-section');
    if (!section) return;
    const matched = sessions
      .filter((session) => {
        const day = cube.dates[Number(session.date_idx)];
        return Boolean(day && day >= summary.bounds.from && day <= summary.bounds.to);
      })
      .sort((left, right) => Number(right.tokens) - Number(left.tokens) || Number(right.cost) - Number(left.cost))
      .slice(0, 5);
    const hasQuota = matched.some(sessionHasQuota);
    if (!matched.length) {
      const empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = `→ ${shareConfig.emptySessions}`;
      replaceSectionBody(section, empty);
      return;
    }
    const maxTokens = matched.reduce((max, session) => Math.max(max, Number(session.tokens) || 0), 0);
    const wrap = document.createElement('div');
    wrap.className = 'table-wrap';
    const table = document.createElement('table');
    const thead = document.createElement('thead');
    const headerRow = document.createElement('tr');
    const headers = [shareConfig.rank, shareConfig.conversation, shareConfig.tokens];
    if (hasQuota) headers.push(shareConfig.quotaShare);
    headers.push(shareConfig.cost);
    headers.forEach((label) => {
      const cell = document.createElement('th');
      cell.textContent = label;
      headerRow.append(cell);
    });
    thead.append(headerRow);
    const tbody = document.createElement('tbody');
    matched.forEach((session, index) => {
      const row = document.createElement('tr');
      const project = displayName(cube.projects[Number(session.project_idx)]);
      const model = cube.models[Number(session.model_idx)];
      const modelName = displayName(model ? model.name : '');
      const tokens = Number(session.tokens) || 0;
      const title = String(session.title || '').trim();
      appendCell(row, `#${index + 1}`);
      const mainCell = document.createElement('td');
      mainCell.className = 'session-main';
      const titleEl = document.createElement('strong');
      titleEl.className = 'session-title';
      const metaEl = document.createElement('span');
      metaEl.className = 'session-meta';
      const metaTail = `${modelName} · ${String(session.start_time || '')} · ${formatDuration(session.duration_min)}`;
      if (title) {
        titleEl.setAttribute('data-mask', '');
        titleEl.setAttribute('title', title);
        titleEl.textContent = title;
        const projSpan = document.createElement('span');
        projSpan.className = 'name';
        projSpan.textContent = project;
        metaEl.append(projSpan, ` · ${metaTail}`);
      } else {
        const projSpan = document.createElement('span');
        projSpan.className = 'name';
        projSpan.textContent = project;
        titleEl.append(projSpan);
        metaEl.textContent = metaTail;
      }
      mainCell.append(titleEl);
      if (session.dispatched) {
        const tag = document.createElement('small');
        tag.className = 'session-tag';
        tag.textContent = shareConfig.sessionDispatched;
        mainCell.append(tag);
      }
      mainCell.append(metaEl);
      row.append(mainCell);
      const tokenCell = appendCell(row, formatTokens(tokens), 'tokens-cell');
      const share = maxTokens ? tokens / maxTokens * 100 : 0;
      appendShareBar(tokenCell, share, modelColor(modelName));
      if (hasQuota) appendCell(row, sessionQuotaText(session));
      appendCell(row, formatCost(Number(session.cost) || 0, true));
      tbody.append(row);
    });
    table.append(thead, tbody);
    wrap.append(table);
    replaceSectionBody(section, wrap);
  }

  function csvField(value) {
    let text = String(value);
    if (/^[=+\-@\t\r]/.test(text)) text = "'" + text;
    if (/[",\r\n]/.test(text)) return `"${text.replace(/"/g, '""')}"`;
    return text;
  }

  function csvCost(value, known) {
    if (!known) return '—';
    value = roundCost(value);
    return (value > 0 && value < 1) ? value.toFixed(4) : value.toFixed(2);
  }

  function buildCsv(maskProjects) {
    const bounds = activeBounds || normalizeBounds(
      firstDay, cube.dates[cube.dates.length - 1]
    );
    const summary = bounds ? summarizeRange(bounds.from, bounds.to) : null;
    const lines = ['type,name,share_pct,tokens,cost_usd'];
    if (!summary) return `${lines[0]}\r\n`;
    const total = summary.tokens;
    const {ranked, unattributed} = projectSummaryRows(summary.rows);
    const displayed = ranked.slice(0, 10);
    displayed.forEach((project, index) => {
      const name = maskProjects ? `Project ${index + 1}` : displayName(project.name);
      const share = total ? project.tokens / total * 100 : 0;
      lines.push([
        'project', csvField(name), formatPercent(share).slice(0, -1),
        String(Math.round(project.tokens)), csvCost(project.cost, project.costKnown),
      ].join(','));
    });
    if (unattributed.length) {
      const tokens = unattributed.reduce((sum, project) => sum + project.tokens, 0);
      const cost = unattributed.reduce((sum, project) => sum + project.cost, 0);
      const costKnown = unattributed.some((project) => project.costKnown);
      const name = maskProjects
        ? `Project ${displayed.length + 1}`
        : (shareConfig.unattributedProjects || displayName(unattributed[0].name));
      const share = total ? tokens / total * 100 : 0;
      lines.push([
        'project', csvField(name), formatPercent(share).slice(0, -1),
        String(Math.round(tokens)), csvCost(cost, costKnown),
      ].join(','));
    }
    const models = Object.entries(aggregateRows(summary.rows, 2))
      .map(([modelIndex, item]) => ({modelIndex: Number(modelIndex), ...item}))
      .filter((item) => item.tokens > 0 || item.cost > 0)
      .sort((left, right) => right.tokens - left.tokens || left.modelIndex - right.modelIndex);
    models.forEach((item) => {
      const model = cube.models[item.modelIndex];
      const name = displayName(model ? model.name : '');
      const share = total ? item.tokens / total * 100 : 0;
      lines.push([
        'model', csvField(name), formatPercent(share).slice(0, -1),
        String(Math.round(item.tokens)),
        csvCost(item.cost, Boolean(model && model.cost_known)),
      ].join(','));
    });
    return `${lines.join('\r\n')}\r\n`;
  }

  function insightElement(lead, template, values = {}) {
    const note = document.createElement('div');
    note.className = 'insight-note';
    const figure = document.createElement('b');
    figure.textContent = lead;
    const div = document.createElement('span');
    note.append(figure, document.createTextNode(' '), div);
    String(template || '').split(/(\{\w+\})/).forEach((part) => {
      if (!part) return;
      const match = /^\{(\w+)\}$/.exec(part);
      if (match && Object.prototype.hasOwnProperty.call(values, match[1])) {
        const value = values[match[1]];
        if (value && typeof value === 'object') div.append(value);
        else div.append(document.createTextNode(String(value)));
      } else {
        div.append(document.createTextNode(part));
      }
    });
    return note;
  }

  function changeLead(ratio) {
    if (ratio >= 2) return `${formatPercent(ratio, 1).slice(0, -1)}×`;
    return `${ratio > 1 ? '↑' : '↓'}${roundHalfAway(Math.abs(ratio - 1) * 100)}%`;
  }

  function rebuildInsights(summary) {
    const section = document.querySelector('.insights-section');
    if (!section) return;
    const components = [];
    const {ranked} = projectSummaryRows(summary.rows);
    const projectRank = new Map(ranked.slice(0, 10).map((project, index) => [project.name, index + 1]));
    const makeProjectSpan = (name) => {
      const span = document.createElement('span');
      span.className = 'insight-project';
      const rank = projectRank.get(name);
      span.setAttribute('data-mask-as', rank ? `Project ${rank}` : 'Project');
      span.textContent = name;
      return span;
    };
    const baseTotal = summary.isSingleDay
      ? summary.usualTokens
      : summary.hasPrevious ? summary.previousTokens : 0;
    const ratio = summary.tokens / baseTotal;
    const more = ratio >= 1.15;
    let changeProject = null;
    if (summary.tokens > 0 && baseTotal > 0 && (more || (ratio < 0.85 && !summary.isToday))) {
      const previous = summary.isSingleDay ? summary.usualProjectTokens : summary.previousProjectTokens;
      const current = new Map(ranked.map((project) => [project.name, project.tokens]));
      const names = new Set([...current.keys(), ...Object.keys(previous || {})]);
      const delta = summary.tokens - baseTotal;
      const values = {
        than: summary.isSingleDay ? shareConfig.thanUsualDay
          : summary.usualWeek ? shareConfig.thanUsualWeek : shareConfig.thanPrevious,
      };
      const direction = more ? 'More' : 'Less';
      const leaders = Array.from(names).filter((name) => !isUnattributed(name)).map((name) => {
        const base = hasOwn(previous || {}, name) ? Number(previous[name]) : 0;
        const cur = current.get(name) || 0;
        return {name, base, cur, share: (cur - base) / delta};
      }).sort((a, b) => b.share - a.share || (a.name < b.name ? -1 : 1));
      const [first, second, third] = leaders;
      let kind = 'Spread';
      if (first && first.share >= 0.5) {
        kind = 'Top';
        values.base = formatTokens(roundHalfAway(first.base));
        values.cur = formatTokens(roundHalfAway(first.cur));
      } else if (second && second.share > 0 && first.share + second.share >= 0.5
        && second.share >= (third ? third.share : 0) * 1.5) {
        kind = 'Two';
        values.project2 = makeProjectSpan(second.name);
      }
      if (kind !== 'Spread') {
        changeProject = first.name;
        values.project = makeProjectSpan(first.name);
      }
      const key = `insights${direction}${kind}`;
      components.push(insightElement(changeLead(ratio), shareConfig[key], values));
    }

    const dailyPoints = [];
    eachDate(summary.recordedFrom, summary.bounds.to, (_date, key) => {
      dailyPoints.push({date: key, tokens: summary.byDay[key] || 0});
    });
    let hasRecent = false;
    if (!components.length && !summary.isSingleDay && !summary.hasPrevious
      && summary.bounds.to === cube.today && dailyPoints.length >= 56) {
      const sum = (points) => points.reduce((total, point) => total + point.tokens, 0);
      const recent = sum(dailyPoints.slice(-28));
      const before = sum(dailyPoints.slice(-56, -28));
      if (recent > 0 && before > 0) {
        const recentRatio = recent / before;
        if (recentRatio >= 1.15 || recentRatio < 0.85) {
          components.push(insightElement(changeLead(recentRatio), shareConfig.insightsRecent, {
            recent: formatTokens(roundHalfAway(recent / 4)),
          }));
        }
        hasRecent = true;
      }
    }
    // The recent trend says more about a long range than its single highest day.
    let spikeNote = null;
    if (!hasRecent && dailyPoints.length >= 2) {
      const mean = dailyPoints.reduce((sum, point) => sum + point.tokens, 0) / dailyPoints.length;
      if (mean > 0) {
        const variance = dailyPoints.reduce((sum, point) => sum + (point.tokens - mean) ** 2, 0) / dailyPoints.length;
        const threshold = mean + Math.sqrt(variance);
        const candidates = dailyPoints.filter((point) => point.tokens > threshold && point.tokens >= mean * 3.0);
        if (candidates.length) {
          candidates.sort((left, right) => (
            right.tokens - left.tokens
            || (left.date < right.date ? -1 : left.date > right.date ? 1 : 0)
          ));
          const spike = candidates[0];
          const multiplier = spike.tokens / mean;
          const share = summary.tokens > 0
            ? Math.floor(spike.tokens / summary.tokens * 100 + 0.5)
            : 0;
          const values = {
            date: spike.date,
            tokens: formatTokens(spike.tokens),
            share: formatPercent(share, 0).slice(0, -1),
          };
          const lead = projectSummaryRows(
            summary.rows.filter((row) => cube.dates[Number(row[0])] === spike.date)
          ).ranked[0];
          if (lead && lead.tokens > 0) {
            values.project = makeProjectSpan(lead.name);
            values.pct = String(Math.floor(lead.tokens / spike.tokens * 100 + 0.5));
          }
          spikeNote = insightElement(
            `${formatPercent(multiplier, 1).slice(0, -1)}×`,
            values.project ? shareConfig.insightsSpikeTop : shareConfig.insightsSpikeV2,
            values
          );
        }
      }
    }

    if (summary.hasPrevious) {
      let shiftEmitted = false;
      if (summary.previousProjects !== null) {
        const prevProjects = new Set(summary.previousProjects);
        for (const project of ranked.slice(0, 10)) {
          const pctVal = summary.tokens > 0
            ? Math.floor((project.tokens / summary.tokens * 100) * 10 + 0.5) / 10
            : 0;
          if (pctVal >= 15.0 && project.name && project.name !== 'unknown' && !prevProjects.has(project.name)) {
            if (project.name === changeProject) break;
            const key = summary.isSingleDay
              ? 'insightsShiftNewProjectDay'
              : 'insightsShiftNewProject';
            components.push(insightElement(formatPercent(pctVal, 0), shareConfig[key], {
              project: makeProjectSpan(project.name),
            }));
            shiftEmitted = true;
            break;
          }
        }
      }
      if (!shiftEmitted && summary.previousModelShare !== null) {
        const models = Object.entries(aggregateRows(summary.rows, 2))
          .map(([modelIndex, item]) => ({modelIndex: Number(modelIndex), ...item}))
          .filter((item) => item.tokens > 0 || item.cost > 0)
          .sort((left, right) => right.tokens - left.tokens || left.modelIndex - right.modelIndex);
        if (models.length) {
          const topModel = models[0];
          const modelObj = cube.models[topModel.modelIndex];
          const modelName = String((modelObj && modelObj.name) || 'unknown') || 'unknown';
          const pctVal = summary.tokens > 0
            ? Math.floor((topModel.tokens / summary.tokens * 100) * 10 + 0.5) / 10
            : 0;
          const prevPctVal = Number(summary.previousModelShare[modelName] || 0);
          if (pctVal - prevPctVal >= 10.0) {
            const lead = formatPercent(pctVal, 0);
            if (!hasOwn(summary.previousModelShare, modelName)) {
              const key = summary.isSingleDay ? 'insightsModelNewDay' : 'insightsModelNew';
              components.push(insightElement(lead, shareConfig[key], {model: modelName}));
            } else {
              const byProj = Object.create(null);
              summary.rows.forEach((row) => {
                if (Number(row[2]) !== topModel.modelIndex) return;
                const projName = String(cube.projects[Number(row[3])] || 'unknown') || 'unknown';
                if (isUnattributed(projName)) return;
                byProj[projName] = (byProj[projName] || 0) + rowTokens(row);
              });
              let topProject = '';
              let topProjectTokens = -1;
              Object.entries(byProj).forEach(([projName, value]) => {
                if (value > topProjectTokens) {
                  topProjectTokens = value;
                  topProject = projName;
                }
              });
              const prevPctStr = formatPercent(prevPctVal, 0).slice(0, -1);
              if (topProject && topProject !== 'unknown') {
                const key = summary.isSingleDay ? 'insightsShiftModelUpDay' : 'insightsShiftModelUp';
                components.push(insightElement(lead, shareConfig[key], {
                  model: modelName,
                  prev_pct: prevPctStr,
                  project: makeProjectSpan(topProject),
                }));
              } else {
                const key = summary.isSingleDay
                  ? 'insightsShiftModelUpDayPlain'
                  : 'insightsShiftModelUpPlain';
                components.push(insightElement(lead, shareConfig[key], {
                  model: modelName,
                  prev_pct: prevPctStr,
                }));
              }
            }
          }
        }
      }
    }

    if (spikeNote) components.push(spikeNote);
    const quotaNotes = Array.from(section.querySelectorAll('.insight-quota'));
    quotaNotes.forEach((note) => {
      note.hidden = summary.bounds.to !== cube.today
        || (summary.isSingleDay && !note.hasAttribute('data-any-range'));
    });
    const shown = quotaNotes.filter((note) => !note.hidden);
    const rest = components.slice(0, 3 - shown.length);
    section.hidden = !shown.length && !rest.length;
    // Shown notes come first so the first one has no line above it.
    replaceSectionBody(section, ...shown, ...rest, ...quotaNotes.filter((note) => note.hidden));
  }

  function updateSectionHeadings(summary) {
    const text = (key, values = {}) => String(shareConfig[key] || '').replace(/\{(\w+)\}/g, (match, name) => Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match);
    const pct = (value, total) => total ? Math.floor(value / total * 100 + 0.5) : 0;
    const agents = Object.entries(aggregateRows(summary.rows, 1))
      .map(([index, item]) => ({index: Number(index), ...item}))
      .filter((item) => item.tokens > 0 && !isUnattributed(cube.agents[item.index]?.id))
      .sort((a, b) => b.tokens - a.tokens || a.index - b.index);
    const titles = {
      tools: text('tools_section'), projects: text('project_section'),
      trend: text('trend_section'), composition: text('composition_section'),
      sessions: text('session_section'),
    };
    if (agents.length) titles.tools = text(agents.length === 1 && agents[0].tokens >= summary.tokens ? 'title_tools_single' : 'title_tools_top', {
      tool: displayName(cube.agents[agents[0].index].name), pct: pct(agents[0].tokens, summary.tokens),
    });
    const projects = projectSummaryRows(summary.rows).ranked.filter((item) => item.tokens > 0);
    if (projects.length >= 3) titles.projects = text('title_projects_top3', {
      pct: pct(projects.slice(0, 3).reduce((sum, p) => sum + p.tokens, 0), summary.tokens),
    });
    if (summary.isSingleDay && summary.hasContextBars) {
      titles.trend = text('title_trend_context');
    } else if (summary.totalDays >= 2 && summary.peakTokens > 0) {
      titles.trend = text('title_trend_peak_day', {date: summary.peakDate.slice(5).replace('-', '/')});
    }
    const parts = [0, 0, 0, 0];
    summary.rows.forEach((row) => { if (!row[10]) parts.forEach((_, i) => { parts[i] += Number(row[i + 4]); }); });
    const total = parts.reduce((sum, value) => sum + value, 0);
    if (total > 0) {
      const index = parts.indexOf(Math.max(...parts));
      titles.composition = text(index === 3 ? 'title_composition_reread' : 'title_composition_top', {
        pct: pct(parts[index], total), kind: [shareConfig.compositionInput, shareConfig.compositionOutput, shareConfig.compositionCacheWrite, shareConfig.compositionCacheRead][index],
      });
    }
    const matched = sessions.filter((session) => {
      const day = cube.dates[Number(session.date_idx)];
      return day && day >= summary.bounds.from && day <= summary.bounds.to;
    }).sort((a, b) => Number(b.tokens) - Number(a.tokens) || Number(b.cost) - Number(a.cost));
    if (matched.length) titles.sessions = text('title_sessions_top', {tokens: formatTokens(Number(matched[0].tokens))});
    const tools = agents.map((a) => displayName(cube.agents[a.index].name)).join(shareConfig.sourceSeparator);
    const trendSubtitle = summary.hasContextAvg
      ? text('sub_trend_context_avg')
      : summary.hasContextBars
        ? text('sub_trend_context')
        : !summary.hasWeeklyChart
          ? text('sub_trend_daily')
          : text('sub_trend', {total: formatTokens(summary.tokens)});
    for (const [kind, selector] of Object.entries({tools: 'tools', projects: 'project', trend: 'trend', composition: 'composition', sessions: 'session'})) {
      const section = document.querySelector(`.${selector}-section`);
      if (!section) continue;
      const title = section.querySelector('.prompt-title');
      if (title) title.textContent = titles[kind];
      const subtitle = section.querySelector('.report-subtitle');
      if (subtitle) {
        subtitle.textContent = kind === 'trend'
          ? trendSubtitle
          : text(`sub_${kind}`, {total: formatTokens(summary.tokens)});
      }
      const footer = section.querySelector('.report-source');
      if (footer) {
        const start = kind === 'trend' && summary.hasContextBars ? summary.contextFrom : summary.bounds.from;
        const end = summary.bounds.to;
        footer.textContent = text('source_note', {tools, dates: start === end ? start : `${start} – ${end}`});
      }
      const pricing = section.querySelector('.report-pricing');
      if (pricing) pricing.textContent = text('source_pricing');
    }
  }

  function applyBounds(bounds, shortcut = null) {
    const summary = summarizeRange(bounds.from, bounds.to, shortcut);
    if (!summary) return null;
    activeBounds = summary.bounds;
    activeShortcut = shortcut;
    updateSummary(summary);
    updateNarrative(summary);
    rebuildInsights(summary);
    rebuildTools(summary);
    rebuildProjects(summary);
    rebuildTrend(summary);
    rebuildComposition(summary);
    if (window.usageReportDaily && window.usageReportDaily.rebuildPricing) {
      window.usageReportDaily.rebuildPricing(summary);
    }
    rebuildMissingUsage(summary);
    rebuildSessions(summary);
    updateSectionHeadings(summary);
    updatePeriod(summary.bounds);
    return summary;
  }

  window.usageReportFilter.applyBounds = applyBounds;
  window.usageReportFilter.buildCsv = buildCsv;
  window.usageReportFilter.currentBounds = () => activeBounds || normalizeBounds(
    firstDay, cube.dates[cube.dates.length - 1]
  );
  window.usageReportFilter.currentShortcut = () => activeShortcut;

  if (!dateFilter || !cube.dates.length) return;
  const shortcutButtons = Array.from(dateFilter.querySelectorAll('[data-range]'));

  function selectShortcut(key, bounds = rangeBounds(key) || rangeBounds('all')) {
    if (!bounds) return;
    fromInput.value = bounds.from;
    toInput.value = bounds.to;
    shortcutButtons.forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.range === key));
    });
    const historyNote = document.querySelector('[data-history-note]');
    if (historyNote) historyNote.hidden = key !== 'all';
    applyBounds(bounds, key);
  }

  shortcutButtons.forEach((button) => {
    button.addEventListener('click', () => selectShortcut(button.dataset.range));
  });

  function applyManualRange(event) {
    const historyNote = document.querySelector('[data-history-note]');
    if (historyNote) historyNote.hidden = true;
    shortcutButtons.forEach((button) => button.setAttribute('aria-pressed', 'false'));
    let bounds = normalizeBounds(fromInput.value, toInput.value);
    if (!bounds) return;
    if (fromInput.value > toInput.value) {
      if (event && event.target === fromInput) bounds = {from: bounds.to, to: bounds.to};
      else bounds = {from: bounds.from, to: bounds.from};
    }
    fromInput.value = bounds.from;
    toInput.value = bounds.to;
    applyBounds(bounds);
  }
  fromInput.addEventListener('change', applyManualRange);
  toInput.addEventListener('change', applyManualRange);

  if (exportFrom && exportTo) {
    if (shortcutButtons.some((button) => button.dataset.range === exportShortcut)) {
      selectShortcut(exportShortcut, normalizeBounds(exportFrom, exportTo));
    } else {
      applyManualRange();
    }
  } else {
    selectShortcut(['today', 'last7', 'last30', 'month', 'all'].includes(defaultRange)
      ? defaultRange
      : 'all');
  }
})();
""".replace("/* CHART_SCALE */", CHART_SCALE_JS)
