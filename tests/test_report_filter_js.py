from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, date, datetime, timedelta
from html import unescape
from pathlib import Path
from typing import Any, cast

import pytest

from adapters.types import UsageEntry
from analyzer.reporter import ReportData
from ui.report_daily_chart import REPORT_DAILY_CHART_JS
from ui.report_filter import REPORT_FILTER_JS
from ui.report_scripts import REPORT_JS_TEMPLATE

NODE = shutil.which("node")


NODE_HARNESS = r"""
const assert = require('node:assert/strict');
const REPORT_DAILY_CHART_JS = __REPORT_DAILY_CHART_JS__;
const REPORT_FILTER_JS = __REPORT_FILTER_JS__;

class Element {
  constructor(tagName = 'div', className = '', text = '') {
    this.tagName = tagName;
    this.className = className;
    this._text = text;
    this.children = [];
    this.parentNode = null;
    this.dataset = {};
    this.style = {};
    this.attributes = {};
    this.listeners = {};
    this.hidden = false;
    this.tabIndex = -1;
    this.value = '';
  }
  get classList() {
    return {contains: (name) => this.className.split(/\s+/).includes(name)};
  }
  get textContent() {
    return this._text + this.children.map((child) => child.textContent).join('');
  }
  set textContent(value) {
    this._text = String(value);
    this.children = [];
  }
  get nextElementSibling() {
    if (!this.parentNode) return null;
    const index = this.parentNode.children.indexOf(this);
    return this.parentNode.children[index + 1] || null;
  }
  append(...nodes) {
    nodes.forEach((node) => {
      if (typeof node === 'string') {
        const textNode = new Element('#text', '', node);
        textNode.parentNode = this;
        this.children.push(textNode);
      } else {
        node.parentNode = this;
        this.children.push(node);
      }
    });
  }
  replaceChildren(...nodes) {
    this.children.forEach((child) => { child.parentNode = null; });
    this.children = [];
    this.append(...nodes);
  }
  replaceChild(node, previous) {
    const index = this.children.indexOf(previous);
    if (index < 0) return;
    previous.parentNode = null;
    node.parentNode = this;
    this.children[index] = node;
  }
  insertBefore(node, reference) {
    const index = this.children.indexOf(reference);
    node.parentNode = this;
    this.children.splice(index < 0 ? this.children.length : index, 0, node);
  }
  after(node) {
    const index = this.parentNode.children.indexOf(this);
    node.parentNode = this.parentNode;
    this.parentNode.children.splice(index + 1, 0, node);
  }
  remove() {
    const index = this.parentNode.children.indexOf(this);
    this.parentNode.children.splice(index, 1);
    this.parentNode = null;
  }
  hasAttribute(name) {
    return Object.prototype.hasOwnProperty.call(this.attributes, name);
  }
  setAttribute(name, value) {
    this.attributes[name] = String(value);
    if (name === 'class') this.className = String(value);
  }
  removeAttribute(name) {
    delete this.attributes[name];
  }
  getAttribute(name) { return this.attributes[name] ?? null; }
  addEventListener(type, callback) { this.listeners[type] = callback; }
  fire(type, key = '') {
    let prevented = false;
    this.listeners[type]({key, target: this, preventDefault: () => { prevented = true; }});
    return prevented;
  }
  matches(selector) {
    if (/^[a-z]+$/.test(selector)) return this.tagName === selector;
    if (/^(?:\.[\w-]+)+$/.test(selector)) {
      return selector.slice(1).split('.').every((name) => this.classList.contains(name));
    }
    if (selector === '[data-range]') return this.dataset.range !== undefined;
    if (selector === '[data-date-from]') return this.dataset.dateFrom !== undefined;
    if (selector === '[data-date-to]') return this.dataset.dateTo !== undefined;
    if (selector === '.arrow') return this.classList.contains('arrow');
    if (selector === '.name') return this.classList.contains('name');
    if (selector === '.sub-agent') return this.classList.contains('sub-agent');
    if (selector === '[data-daily-mode]') return this.dataset.dailyMode !== undefined;
    return false;
  }
  descendants() {
    return this.children.flatMap((child) => [child, ...child.descendants()]);
  }
  querySelector(selector) {
    if (selector === '.rank-line[data-project-index][aria-expanded="true"]') {
      return this.descendants().find((node) =>
        node.classList.contains('rank-line') &&
        node.dataset.projectIndex !== undefined &&
        node.getAttribute('aria-expanded') === 'true'
      ) || null;
    }
    return this.descendants().find((node) => node.matches(selector)) || null;
  }
  querySelectorAll(selector) {
    if (selector.includes(',')) {
      return selector.split(',').flatMap((part) => this.querySelectorAll(part.trim()));
    }
    if (selector === '.rank-head > span') {
      const head = this.descendants().find((node) => node.classList.contains('rank-head'));
      return head ? head.children.filter((node) => node.tagName === 'span') : [];
    }
    return this.descendants().filter((node) => node.matches(selector));
  }
}

function span(className, text = '') {
  return new Element('span', className, text);
}

function rankRow(className, name, data = {}) {
  const row = new Element('div', className);
  row.dataset = {...data};
  row.append(
    span('left-tick'),
    span('arrow', '→'),
    span('name', name),
    span('tokens'),
    span('cost'),
    new Element('div', 'gauge-rail'),
  );
  return row;
}

function makeEnvironment(
  cube, storageData = {}, storageThrows = false, sessionRows = [], withDateFilter = false
) {
  const cubeNode = new Element('script');
  cubeNode.textContent = JSON.stringify(cube);
  const sessionNode = new Element('script');
  sessionNode.textContent = JSON.stringify(sessionRows);

  const groupList = new Element('div', 'tools');
  const groups = cube.agents.map((agent) =>
    rankRow('tool-row model-group', agent.name, {agentId: agent.id})
  );
  groups.forEach((group) => {
    group.append(span('sub-agent', group.querySelector('.name').textContent));
  });
  const groupChildren = cube.agents.map((_agent, index) =>
    rankRow('rank-line model-child', cube.models[index]?.name || 'unknown')
  );
  groups.forEach((group, index) => groupList.append(group, groupChildren[index]));

  const projectHead = new Element('div', 'rank-head');
  projectHead.append(
    span('', ''), span('', 'Project'), span('', 'Share'), span('', 'Tokens'), span('', 'Cost')
  );
  const projectList = new Element('div', 'rank-list');
  const projectRows = cube.projects.map((name, index) =>
    rankRow('rank-line', name, {projectIndex: String(index)})
  );
  projectList.append(...projectRows);
  const projectSection = new Element('section', 'project-section');
  projectSection.append(projectHead, projectList);

  const toolsSection = new Element('section', 'tools-section');
  toolsSection.append(groupList);
  const tools = groupList;
  const toolRows = groups;

  const insightsSection = new Element('section', 'insights-section');
  insightsSection.append(new Element('div', 'prompt'), new Element('div', 'rule'));
  const trendSection = new Element('section', 'trend-section');
  trendSection.append(
    new Element('div', 'prompt'),
    new Element('div', 'rule'),
    new Element('div', 'trend'),
  );
  const compositionSection = new Element('section', 'composition-section');
  compositionSection.append(
    new Element('div', 'prompt'),
    new Element('div', 'rule'),
    new Element('div', 'composition-stack'),
    new Element('div', 'rank-list composition-legend'),
    new Element('p', 'composition-hint'),
    new Element('div', 'rank-head'),
    new Element('div', 'rank-list'),
  );
  const pricingSection = new Element('section', 'pricing-section');
  pricingSection.append(new Element('div', 'prompt'), new Element('div', 'rule'));
  const appendix = new Element('details', 'report-appendix');
  appendix.append(compositionSection, pricingSection);
  const sessionSection = new Element('section', 'session-section');
  sessionSection.append(
    new Element('div', 'prompt'),
    new Element('div', 'rule'),
    new Element('div', 'table-wrap'),
  );
  [toolsSection, projectSection, trendSection, compositionSection, sessionSection]
    .forEach((section) => {
      let prompt = section.querySelector('.prompt');
      if (!prompt) {
        prompt = new Element('div', 'prompt');
        section.insertBefore(prompt, section.children[0]);
      }
      prompt.append(span('prompt-title'));
      if (section !== sessionSection) {
        const subtitle = new Element('p', 'report-subtitle');
        prompt.after(subtitle);
        section.append(new Element('p', 'report-source'));
      }
    });
  toolsSection.append(new Element('p', 'report-pricing'));
  const narrativeNode = new Element('p', 'narrative');
  const cardsSection = new Element('section', 'cards');
  const cards = {};
  ['tokens', 'cost', 'active'].forEach((key) => {
    const card = new Element('div', 'card');
    card.dataset.card = key;
    card.append(new Element('span'), new Element('b'), new Element('i'));
    cards[key] = card;
    cardsSection.append(card);
  });
  ['sessions', 'messages'].forEach((key) => {
    const card = new Element('div', 'card');
    card.dataset.card = key;
    card.append(new Element('span'), new Element('b'), new Element('i'));
    cards[key] = card;
  });
  const period = new Element('span');
  const dateFilter = new Element('div', 'date-filter');
  const fromInput = new Element('input');
  fromInput.dataset.dateFrom = '';
  const toInput = new Element('input');
  toInput.dataset.dateTo = '';
  const shortcutButtons = ['today', 'last7', 'last30', 'month', 'all'].map((key) => {
    const button = new Element('button');
    button.dataset.range = key;
    return button;
  });
  dateFilter.append(...shortcutButtons, fromInput, toInput);

  const storage = {
    getItem(key) {
      if (storageThrows) throw new Error('storage read denied');
      return storageData[key] ?? null;
    },
    setItem(key, value) {
      if (storageThrows) throw new Error('storage write denied');
      storageData[key] = value;
    },
  };
  global.window = {localStorage: storage};
  global.shareConfig = {
    collapse: 'Collapse',
    expand: 'Expand',
    chartOther: 'Other',
    cost: 'Cost',
    costUnpriced: '{pct}% of usage has no price',
    missingUsageTitle: 'Missing usage',
    missingUsageBody: '{days} days missing: {ranges}',
    sourceSeparator: ', ',
    kpiActiveValue: '{active} / {total} days',
    kpiEveryDay: 'Used every day',
    kpiIdleDays: 'Days without use: {days}',
    kpiAverage: '{value} a day on average',
    kpiUsual: 'usual day: about {value}',
    kpiSameAsPrev: 'about the same as the previous period',
    kpiTokens: 'Burned Tokens',
    kpiCost: 'API equivalent',
    kpiActive: 'Active Days',
    kpiQuota: 'Weekly quota used',
    narrative: 'Your most-used model was {top_model}, at {pct}% of usage.',
    narrativeNone: 'No usage in this period.',
    narrativeDayOver: '{day} is {ratio}× a usual day. Most-used model: {top_model}.',
    narrativeDayNear: '{day} is about a usual day. Most-used model: {top_model}.',
    narrativeDayUnder: '{day} is {pct}% of a usual day. Most-used model: {top_model}.',
    narrativeDayPlain: '{day}, your most-used model is {top_model}.',
    dayToday: 'Today so far',
    dayDate: '{date}',
    insightsMoreTop: '{delta} tokens more than {than}, mostly {project} ({base} → {cur}).',
    insightsMoreSpread: '{delta} tokens more than {than}, spread across several projects.',
    insightsLessTop: '{delta} tokens less than {than}, mostly {project} ({base} → {cur}).',
    insightsLessSpread: '{delta} tokens less than {than}, down across several projects.',
    thanUsualDay: 'a usual day',
    thanPrevious: 'the previous period',
    insightsModelNew: '{model} is new this period and already {pct}% of usage.',
    insightsModelNewDay:
      '{model} was not used in the previous 14 days and is {pct}% of this day’s usage.',
    insightsSpikeV2:
      'Heaviest single day was {date} at {tokens} tokens — ' +
      '{mean_multiplier}× the daily average and {share}% of this period.',
    insightsShiftNewProject: '{project} is new this period and already {pct}% of usage.',
    insightsShiftNewProjectDay:
      '{project} did not appear in the previous 14 days and is {pct}% of this day’s usage.',
    insightsShiftModelUp:
      '{model} climbed from {prev_pct}% to {pct}% of usage, mostly on {project}.',
    insightsShiftModelUpPlain: '{model} climbed from {prev_pct}% to {pct}% of usage.',
    insightsShiftModelUpDay:
      '{model} climbed from {prev_pct}% over the previous 14 days to {pct}% ' +
      'of usage, mostly on {project}.',
    insightsShiftModelUpDayPlain:
      '{model} climbed from {prev_pct}% over the previous 14 days to {pct}% of usage.',
    title_trend_context: 'Compared with the previous 14 days',
    sub_trend_context: 'Faded bars are the previous 14 days',
    sub_trend_context_avg: 'Faded bars are the previous 14 days; the dashed line is their average',
    sub_trend_daily: 'Daily token usage',
    emptyModels: 'No models',
    emptyProjects: 'No projects',
    projectSection: 'Projects',
    projectShare: 'Share of project',
    projectOthers: 'Other projects',
    share: 'Share',
    tokens: 'Tokens',
    vsPrevious: 'vs previous period',
    compositionCacheRead: 'Cache read',
    compositionCacheWrite: 'Cache write',
    compositionHitRate: 'Cache hit rate',
    compositionInput: 'Input',
    compositionOutput: 'Output',
    duration: 'Duration',
    emptyDaily: 'No daily usage in this period',
    emptySessions: 'No sessions to list in this period',
    conversation: 'Conversation',
    sessionDispatched: 'dispatched',
    quotaShare: 'Approx. weekly quota',
    quotaApprox: 'about {value}%',
    model: 'Model',
    project: 'Project',
    rank: 'Rank',
    trendCompareDown: 'Usage in the week of {week} was down {pct}% from the previous week.',
    trendPartialWeek: 'only {days} days',
    trendIncompleteWeek: 'Incomplete week',
    compositionMissing: 'Another {tokens} tokens have no input/output breakdown.',
    trendCompareFirst: 'Fewer than two complete weeks to compare.',
    trendCompareFlat: 'Roughly flat vs last week.',
    trendCompareNew: 'This week has new usage vs last week.',
    trendCompareUp: 'This week is {ratio}× of last week.',
    trendMarkerNew: 'new',
    trendWeekInProgress: 'in progress',
    unknown: 'Unknown',
    dailyChartTitle: 'Daily usage',
    dailyChartModeTokens: 'Tokens',
    dailyChartModeCost: 'Cost',
    dailyChartTotal: 'Total',
    pricingAllPriced: 'All usage has a public price.',
    pricingHint: 'Cost is an API equivalent.',
    pricingPriced: 'Priced',
    pricingUnpriced: 'No public price',
  };
  global.document = {
    querySelector(selector) {
      if (selector === '#usage-cube-data') return cubeNode;
      if (selector === '#usage-session-data') return sessionNode;
      if (selector === '.project-section') return projectSection;
      if (selector === '.tools-section') return toolsSection;
      if (selector === '.tools-section .tools') return tools;
      if (selector === '[data-report-period]') return period;
      if (selector === '.insights-section') return insightsSection;
      if (selector === '.narrative') return narrativeNode;
      if (selector === '.cards') return cardsSection;
      if (selector === '.trend-section') return trendSection;
      if (selector === '.composition-section') return compositionSection;
      if (selector === '.pricing-section') return pricingSection;
      if (selector === '.report-appendix') return appendix;
      if (selector === '.session-section') return sessionSection;
      if (selector === '[data-date-filter]') return withDateFilter ? dateFilter : null;
      const cardMatch = /^\.card\[data-card="([^"]+)"\]$/.exec(selector);
      if (cardMatch) {
        return cardsSection.children.find((node) => node.dataset.card === cardMatch[1])
          || cards[cardMatch[1]]
          || null;
      }
      return null;
    },
    querySelectorAll(selector) {
      if (selector === '.cards .card[data-card], .card[data-card]') {
        return cardsSection.children.filter((node) => node.dataset.card !== undefined);
      }
      if (selector === '.tools-section .tool-row.model-group[data-agent-id]') {
        return groupList.children.filter((row) => row.classList.contains('model-group'));
      }
      if (selector === '.project-section .rank-line[data-project-index]') {
        return projectList.children.filter((row) => row.dataset.projectIndex !== undefined);
      }
      if (selector === '.project-section .rank-line .name') {
        return projectList.children
          .filter((row) => row.dataset.projectIndex !== undefined)
          .map((row) => row.querySelector('.name'));
      }
      if (selector === '.tools-section .tool-row') {
        return groupList.children.filter((row) => row.classList.contains('tool-row'));
      }
      return [];
    },
    createElement(tagName) { return new Element(tagName); },
    createTextNode(text) { return new Element('#text', '', String(text)); },
    createElementNS(_namespace, tagName) { return new Element(tagName); },
    body: {dataset: {}},
  };
  return {
    groups, groupChildren, groupList, projectHead, projectList, projectRows,
    tools, cards, cardsSection, narrativeNode, insightsSection,
    period, dateFilter, fromInput, toInput,
    shortcutButtons, storageData, trendSection, compositionSection, pricingSection,
    appendix, sessionSection, toolsSection, projectSection,
  };
}

function run(environment) {
  eval(REPORT_DAILY_CHART_JS);
  eval(REPORT_FILTER_JS);
  return environment;
}

global.document = {querySelector: () => null, querySelectorAll: () => []};
global.window = {localStorage: {getItem: () => null, setItem: () => {}}};
assert.doesNotThrow(() => eval(REPORT_DAILY_CHART_JS));
assert.doesNotThrow(() => eval(REPORT_FILTER_JS));

const cube = {
  dates: ['2026-05-21'],
  agents: [{id: 'claude-code', name: 'Claude Code'}, {id: 'codex', name: 'Codex'}],
  models: [{name: 'claude-test', cost_known: true}, {name: 'gpt-test', cost_known: false}],
  projects: ['usage'],
  rows: [
    [0, 0, 0, 0, 40, 10, 5, 5, 1.25, 1],
    [0, 1, 1, 0, 20, 10, 5, 5, 9.99, 1],
  ],
};
const saved = {};
let env = run(makeEnvironment(cube, saved));
const iso = window.usageReportFilter.isoWeek;
assert.deepEqual(iso(new Date(Date.UTC(2026, 0, 1))), {year: 2026, week: 1});
assert.deepEqual(iso(new Date(Date.UTC(2025, 11, 29))), {year: 2026, week: 1});
assert.deepEqual(iso(new Date(Date.UTC(2025, 11, 28))), {year: 2025, week: 52});
assert.deepEqual(iso(new Date(Date.UTC(2027, 0, 1))), {year: 2026, week: 53});
assert.deepEqual(window.usageReportFilter.aggregateRows(cube.rows, 2, null), {
  0: {tokens: 60, cost: 1.25, costKnown: true},
  1: {tokens: 40, cost: 9.99, costKnown: false},
});
assert.deepEqual(env.groupChildren.map((row) => row.hidden), [true, true]);
assert.equal(env.groups[0].getAttribute('aria-expanded'), 'false');
assert.equal(env.groups[0].querySelector('.arrow').textContent, '▸');
env.groups[0].fire('click');
assert.equal(env.groupChildren[0].hidden, false);
assert.deepEqual(JSON.parse(saved['usage-report-model-groups']), ['claude-code']);

env = run(makeEnvironment(cube, saved));
assert.deepEqual(env.groupChildren.map((row) => row.hidden), [false, true]);
assert.equal(env.groups[1].fire('keydown', ' '), true);
assert.equal(env.groupChildren[1].hidden, false);
env.projectRows[0].fire('keydown', 'Enter');
const details = env.projectList.children.filter((row) =>
  row.classList.contains('project-model-detail')
);
assert.equal(details.length, 2);
assert.equal(env.projectList.children.find((row) =>
  row.classList.contains('project-detail-caption')
), undefined);
assert.deepEqual(
  details.map((row) => row.querySelector('.child-model-name').textContent),
  ['claude-test', 'gpt-test']
);
assert.deepEqual(
  details.map((row) => row.querySelector('.pct').textContent),
  ['60.0%', '40.0%']
);
assert.deepEqual(
  details.map((row) => row.querySelector('.hbar').style.width),
  ['60.0%', '40.0%']
);
assert.deepEqual(details.map((row) => row.children.map((child) => child.className)),
  [['hlabel', 'hlane'], ['hlabel', 'hlane']]);
assert.deepEqual(details.map((row) => row.querySelector('.cost').textContent), ['$1.25', '—']);
assert.equal(env.projectHead.children[3].textContent, 'Tokens');
assert.equal(env.projectHead.children.length, 5);
assert.equal(document.querySelectorAll('.project-section .rank-line .name').length, 1);
env.projectRows[0].fire('click');
assert.equal(env.projectList.children.length, 1);
assert.equal(env.projectHead.children[3].textContent, 'Tokens');
console.log(
  'interaction: tool groups collapsed; click, keyboard, reload, project shares 100.0%; mask safe'
);

const singleCube = {
  dates: ['2026-05-21'],
  agents: [{id: 'claude-code', name: 'Claude Code'}],
  models: [{name: 'unknown', cost_known: false}],
  projects: ['single'],
  rows: [[0, 0, 0, 0, 1, 2, 3, 4, 7.5, 1]],
};
env = run(makeEnvironment(singleCube, {}, true));
env.groups[0].fire('click');
window.usageReportFilter.applyBounds({from: '2026-05-21', to: '2026-05-21'});
const rebuiltSingleTool = env.tools.children.find((row) => row.classList.contains('model-group'));
assert.equal(env.projectList.children[0].querySelector('.cost').textContent, '—');
assert.equal(rebuiltSingleTool.getAttribute('aria-expanded'), 'true');
assert.equal(rebuiltSingleTool.nextElementSibling.querySelector('.cost').textContent, '—');
env.projectList.children.find((row) => row.dataset.projectIndex !== undefined).fire('click');
const singleDetail = env.projectList.children[1];
assert.equal(singleDetail.querySelector('.pct').textContent, '100.0%');
assert.equal(singleDetail.querySelector('.hbar').style.width, '100.0%');
assert.equal(singleDetail.querySelector('.tokens').textContent, '10');
assert.equal(singleDetail.querySelector('.cost').textContent, '—');
console.log('single row/model: 100.0%, 10 tokens, unpriced dash; storage errors safe');

const unpricedCube = {
  dates: ['2026-05-21'],
  agents: [{id: 'unpriced', name: 'Unpriced'}],
  models: [{name: 'unknown-a', cost_known: false}, {name: 'unknown-b', cost_known: false}],
  projects: ['unpriced'],
  rows: [
    [0, 0, 0, 0, 3, 0, 0, 0, 2, 1],
    [0, 0, 1, 0, 1, 0, 0, 0, 4, 1],
  ],
};
env = run(makeEnvironment(unpricedCube));
window.usageReportFilter.applyBounds({from: '2026-05-21', to: '2026-05-21'});
assert.deepEqual(
  env.tools.children
    .filter((row) => row.classList.contains('model-child'))
    .map((row) => row.querySelector('.cost').textContent),
  ['—', '—']
);
env.projectList.children.find((row) => row.dataset.projectIndex !== undefined).fire('click');
const unpricedDetails = env.projectList.children.slice(1);
assert.deepEqual(unpricedDetails.map((row) => row.querySelector('.cost').textContent), ['—', '—']);
assert.deepEqual(
  unpricedDetails.map((row) => row.querySelector('.pct').textContent),
  ['75.0%', '25.0%']
);
console.log('all unpriced: two dashes; shares 75.0% + 25.0%');

const noToolsCube = {
  dates: ['2026-05-21'], agents: [], models: [], projects: [], rows: [],
};
env = run(makeEnvironment(noToolsCube));
window.usageReportFilter.applyBounds({from: '2026-05-21', to: '2026-05-21'});
assert.equal(env.tools.children.filter((row) => row.classList.contains('tool-row')).length, 0);
console.log('no tools: empty tool list stays safe');

const zeroShareCube = {
  dates: ['2026-05-21'],
  agents: [{id: 'claude-code', name: 'Claude Code'}],
  models: [{name: 'full-model', cost_known: true}, {name: 'zero-model', cost_known: true}],
  projects: ['mixed'],
  rows: [
    [0, 0, 0, 0, 100, 0, 0, 0, 1, 1],
    [0, 0, 1, 0, 0, 0, 0, 0, 2, 1],
  ],
};
env = run(makeEnvironment(zeroShareCube));
env.projectRows[0].fire('click');
const zeroDetails = env.projectList.children.filter((row) =>
  row.classList.contains('project-model-detail')
);
assert.deepEqual(
  zeroDetails.map((row) => row.querySelector('.child-model-name').textContent),
  ['full-model', 'zero-model']
);
assert.deepEqual(
  zeroDetails.map((row) => row.querySelector('.pct').textContent),
  ['100.0%', '0.0%']
);
assert.deepEqual(
  zeroDetails.map((row) => row.querySelector('.hbar').style.width),
  ['100.0%', '0.0%']
);
assert.deepEqual(
  zeroDetails.map((row) => row.querySelector('.cost').textContent),
  ['$1.00', '$2.00']
);
console.log('zero and full child shares: 100.0% + 0.0%; costs remain');

const rangeCube = {
  dates: ['2026-09-01', '2026-09-02', '2026-09-03', '2026-09-04', '2026-09-05'],
  agents: [{id: 'claude-code', name: 'Claude Code'}, {id: 'codex', name: 'Codex'}],
  models: [{name: 'claude-test', cost_known: true}, {name: 'gpt-test', cost_known: true}],
  projects: ['alpha', 'beta'],
  rows: [
    [0, 0, 0, 0, 10, 0, 0, 0, 1, 1],
    [1, 0, 0, 0, 20, 0, 0, 0, 2, 2],
    [2, 1, 1, 1, 30, 0, 0, 0, 3, 3],
    [4, 0, 0, 0, 50, 0, 0, 0, 5, 5],
  ],
};
const rangeEnv = run(makeEnvironment(rangeCube, {}, false, [
  {date_idx: 1}, {date_idx: 2}, {date_idx: 4},
]));
const rangeSummary = window.usageReportFilter.summarizeRange('2026-09-02', '2026-09-03');
assert.equal(rangeSummary.tokens, 50);
assert.equal(rangeSummary.cost, 5);
assert.equal(rangeSummary.messages, 5);
assert.equal(rangeSummary.sessions, 2);
assert.equal(rangeSummary.previousTokens, 10);
assert.equal(rangeSummary.previousCost, 1);
for (const groupIndex of [1, 2, 3]) {
  const grouped = window.usageReportFilter.aggregateRows(rangeSummary.rows, groupIndex);
  assert.equal(Object.values(grouped).reduce((sum, item) => sum + item.tokens, 0), 50);
  assert.equal(Object.values(grouped).reduce((sum, item) => sum + item.cost, 0), 5);
}
rangeEnv.groups[0].fire('click');
window.usageReportFilter.applyBounds(rangeSummary.bounds);
assert.equal(rangeEnv.cards.tokens.querySelector('b').textContent, '≈ 50');
assert.equal(rangeEnv.cards.tokens.querySelector('b').getAttribute('title'), '50');
assert.equal(rangeEnv.cards.cost.querySelector('b').textContent, '$5.00');
assert.equal(
  rangeEnv.cards.active.querySelector('i').textContent,
  'Used every day'
);
const sumVisible = (rows, className) => rows
  .map((row) => row.querySelector(className).textContent)
  .reduce((sum, value) => sum + Number(value.replace('$', '')), 0);
const currentToolRows = rangeEnv.tools.children.filter((row) => row.classList.contains('tool-row'));
assert.equal(sumVisible(currentToolRows, '.tokens'), 50);
assert.equal(sumVisible(currentToolRows, '.cost'), 5);
const currentGroups = rangeEnv.groupList.children
  .filter((row) => row.classList.contains('model-group'));
assert.equal(sumVisible(currentGroups, '.tokens'), 50);
assert.equal(sumVisible(currentGroups, '.cost'), 5);
const currentProjects = rangeEnv.projectList.children
  .filter((row) => row.dataset.projectIndex !== undefined);
assert.equal(sumVisible(currentProjects, '.tokens'), 50);
assert.equal(sumVisible(currentProjects, '.cost'), 5);
assert.equal(rangeEnv.projectList.parentNode.querySelector('.donut-wrap'), null);
const rebuiltClaude = currentGroups.find((row) => row.dataset.agentId === 'claude-code');
assert.equal(rebuiltClaude.getAttribute('aria-expanded'), 'true');
assert.equal(rebuiltClaude.nextElementSibling.hidden, false);
const empty = window.usageReportFilter.summarizeRange('2026-09-04', '2026-09-04');
assert.deepEqual([empty.tokens, empty.cost, empty.activeDays, empty.totalDays], [0, 0, 0, 1]);
const reversed = window.usageReportFilter.summarizeRange('2026-09-05', '2026-09-03');
assert.deepEqual(reversed.bounds, {from: '2026-09-03', to: '2026-09-05'});
const clamped = window.usageReportFilter.summarizeRange('2020-01-01', '2030-01-01');
assert.deepEqual(clamped.bounds, {from: '2026-09-01', to: '2026-09-05'});
const firstDay = window.usageReportFilter.summarizeRange('2026-09-01', '2026-09-01');
assert.equal(firstDay.hasPrevious, false);
const boundaryOutput = JSON.stringify({rangeSummary, empty, reversed, clamped, firstDay});
assert.equal(boundaryOutput.includes('NaN'), false);
assert.equal(boundaryOutput.includes('Infinity'), false);
const dateEnv = run(makeEnvironment(rangeCube, {}, false, [], true));
assert.deepEqual([dateEnv.fromInput.value, dateEnv.toInput.value], ['2026-09-01', '2026-09-05']);
assert.equal(dateEnv.shortcutButtons[4].getAttribute('aria-pressed'), 'true');
dateEnv.shortcutButtons[0].fire('click');
assert.deepEqual([dateEnv.fromInput.value, dateEnv.toInput.value], ['2026-09-05', '2026-09-05']);
dateEnv.fromInput.value = '2026-09-02';
dateEnv.toInput.value = '2026-09-03';
dateEnv.fromInput.fire('change');
assert.deepEqual(
  dateEnv.shortcutButtons.map((button) => button.getAttribute('aria-pressed')),
  ['false', 'false', 'false', 'false', 'false']
);
console.log('range: 50 tokens, $5, 2 sessions; empty/reversed/clamped/no-previous safe');

function sectionBody(section) {
  return section.children.filter((child) => (
    !child.classList.contains('prompt') && !child.classList.contains('rule')
  ));
}

const filterCube = {
  dates: ['2025-12-28', '2025-12-29', '2026-01-01', '2026-01-05'],
  agents: [
    {id: 'claude-code', name: 'Claude Code'},
    {id: 'codex', name: 'Codex'},
  ],
  models: [
    {name: 'claude-test', cost_known: true},
    {name: 'gpt-test', cost_known: false},
  ],
  projects: ['secret-client', 'beta'],
  rows: [
    [0, 0, 0, 0, 100, 20, 10, 70, 2, 1],
    [1, 0, 0, 0, 50, 10, 0, 40, 1, 1],
    [2, 1, 1, 1, 0, 0, 0, 0, 0, 1],
    [3, 0, 0, 0, 200, 30, 20, 150, 4, 1],
  ],
};
const filterSessions = [
  {
    date_idx: 0, project_idx: 0, model_idx: 0,
    start_time: '2025-12-28 10:00', duration_min: 90, tokens: 50, cost: 8,
  },
  {
    date_idx: 1, project_idx: 0, model_idx: 0,
    start_time: '2025-12-29 11:00', duration_min: 30, tokens: 100, cost: 1.25,
  },
  {
    date_idx: 3, project_idx: 1, model_idx: 1,
    start_time: '2026-01-05 09:00', duration_min: 5, tokens: 400, cost: 9,
  },
];
const filterEnv = run(makeEnvironment(filterCube, {}, false, filterSessions));

function applyFilter(from, to) {
  return window.usageReportFilter.applyBounds({from, to});
}

function trendRows() {
  const trend = filterEnv.trendSection.querySelector('.trend');
  return trend ? trend.querySelectorAll('.weekly-column') : [];
}

// Cross-year ISO week 2025-12-29..2026-01-04 is 2026-W1 (< 2 complete weeks -> hidden).
const crossYear = applyFilter('2025-12-29', '2026-01-04');
assert.equal(crossYear.tokens, 100);
assert.equal(crossYear.cost, 1);
assert.equal(trendRows().length, 0);
const crossLists = filterEnv.compositionSection.querySelectorAll('.rank-list');
assert.equal(filterEnv.compositionSection.hidden, false);
assert.equal(filterEnv.appendix.getAttribute('open'), null);
assert.deepEqual(
  crossLists[0].children.map((row) => [
    row.querySelector('.name').textContent,
    row.querySelector('.pct').textContent,
    row.querySelector('.tokens').textContent,
  ]),
  [['Input', '50.0%', '50'], ['Cache read', '40.0%', '40'], ['Output', '10.0%', '10']]
);
assert.deepEqual(
  crossLists[1].children.map((row) => [
    row.querySelector('.name').textContent,
    row.querySelector('.pct').textContent,
  ]),
  [['Claude Code', '44.4%'], ['Codex', '—']]
);
const crossSessionRows = filterEnv.sessionSection.querySelectorAll('tr').slice(1);
assert.equal(crossSessionRows.length, 1);
assert.equal(crossSessionRows[0].children[0].textContent, '#1');
assert.equal(crossSessionRows[0].children[1].className, 'session-main');
assert.equal(
  crossSessionRows[0].children[1].querySelector('.session-title').querySelector('.name').textContent,
  'secret-client'
);
assert.equal(
  crossSessionRows[0].children[1].querySelector('.session-meta').textContent,
  'claude-test · 2025-12-29 11:00 · 30m'
);
assert.equal(crossSessionRows[0].children[2].textContent, '100');
assert.equal(crossSessionRows[0].children[3].textContent, '$1.25');
const maskedCsv = window.usageReportFilter.buildCsv(true);
assert.equal(maskedCsv.includes('secret-client'), false);
assert.equal(maskedCsv.includes('Project 1'), true);
assert.equal(maskedCsv.includes('claude-test'), true);
const plainCsv = window.usageReportFilter.buildCsv(false);
assert.equal(
  plainCsv,
  'type,name,share_pct,tokens,cost_usd\r\nproject,secret-client,100.0,100,1.00\r\nmodel,claude-test,100.0,100,1.00\r\n'
);

// Empty range: no rows, hide composition, empty sessions, no weekly chart, no NaN.
const emptyRange = applyFilter('2025-12-30', '2025-12-31');
assert.deepEqual([emptyRange.tokens, emptyRange.cost], [0, 0]);
assert.equal(filterEnv.compositionSection.hidden, true);
assert.equal(filterEnv.appendix.getAttribute('open'), null);
assert.equal(sectionBody(filterEnv.sessionSection)[0].className, 'empty');
assert.equal(trendRows().length, 0);
const emptyDump = JSON.stringify({
  summary: emptyRange,
  csv: window.usageReportFilter.buildCsv(false),
});
assert.equal(emptyDump.includes('NaN'), false);
assert.equal(emptyDump.includes('Infinity'), false);

// Single day with data (no weekly chart).
const oneDay = applyFilter('2026-01-05', '2026-01-05');
assert.equal(oneDay.tokens, 400);
assert.equal(trendRows().length, 0);
assert.equal(filterEnv.compositionSection.hidden, false);
const oneDaySessions = filterEnv.sessionSection.querySelectorAll('tr').slice(1);
assert.equal(oneDaySessions.length, 1);
assert.equal(oneDaySessions[0].children[1].className, 'session-main');
assert.equal(oneDaySessions[0].children[1].querySelector('.session-title').textContent, 'beta');
assert.equal(
  oneDaySessions[0].children[1].querySelector('.session-meta').textContent,
  'gpt-test · 2026-01-05 09:00 · 5m'
);
assert.equal(oneDaySessions[0].children[2].textContent, '400');
assert.equal(oneDaySessions[0].children[3].textContent, '$9.00');

// Full range (< 2 complete weeks -> weekly chart hidden), cost ranking, masked CSV still clean.
applyFilter('2025-12-28', '2026-01-05');
assert.equal(trendRows().length, 0);
const ranked = filterEnv.sessionSection.querySelectorAll('tr').slice(1);
assert.deepEqual(ranked.map((row) => row.children[2].textContent), ['400', '100', '50']);
assert.deepEqual(ranked.map((row) => row.children[3].textContent), ['$9.00', '$1.25', '$8.00']);
assert.equal(ranked[0].children[1].className, 'session-main');
assert.equal(
  ranked[0].children[1].querySelector('.session-title').querySelector('.name').textContent,
  'beta'
);
assert.equal(window.usageReportFilter.buildCsv(true).includes('secret-client'), false);
assert.equal(window.usageReportFilter.buildCsv(true).includes('Project 1'), true);
const fullDump = JSON.stringify({
  csv: window.usageReportFilter.buildCsv(false),
});
assert.equal(fullDump.includes('NaN'), false);
assert.equal(fullDump.includes('Infinity'), false);
console.log(
  'filter: isoWeek 2026-W1 cross-year; composition 50/40/10; sessions by cost; csv masked'
);


// Ledger totals affect date-filtered totals, never composition or sessions.
const ledgerCube = JSON.parse(JSON.stringify(filterCube));
ledgerCube.rows.push([1, 0, 0, 0, 900, 0, 0, 0, 9, 0, 1]);
ledgerCube.rows.push([2, 1, 1, 1, 500, 0, 0, 0, 5, 0, 1]);
const ledgerEnv = run(makeEnvironment(ledgerCube, {}, false, filterSessions));
const ledgerSummary = window.usageReportFilter.applyBounds({from: '2025-12-29', to: '2026-01-01'});
assert.equal(ledgerSummary.tokens, 1500);
assert.equal(ledgerSummary.cost, 15);
assert.equal(ledgerSummary.sessions, 1);
assert.equal(ledgerSummary.activeDays, 2);
const ledgerLists = ledgerEnv.compositionSection.querySelectorAll('.rank-list');
assert.deepEqual(
  ledgerLists[0].children.map((row) => [
    row.querySelector('.name').textContent, row.querySelector('.pct').textContent,
  ]),
  [['Input', '50.0%'], ['Cache read', '40.0%'], ['Output', '10.0%']]
);
assert.deepEqual(
  ledgerLists[1].children.map((row) => [
    row.querySelector('.name').textContent, row.querySelector('.pct').textContent,
  ]),
  [['Claude Code', '44.4%'], ['Codex', '—']]
);
window.usageReportFilter.applyBounds({from: '2026-01-01', to: '2026-01-01'});
assert.equal(ledgerEnv.compositionSection.hidden, false);
assert.equal(ledgerLists[0].children.length, 0);
console.log('ledger: filtered totals retained; composition, hit rates, sessions unchanged');

const chartCube = {
  dates: ['2026-03-01', '2026-03-02'],
  agents: [{id: 'claude-code', name: 'Claude Code'}, {id: 'grok', name: 'Grok'}],
  models: [{name: 'priced', cost_known: true}, {name: 'unknown', cost_known: false}],
  projects: ['usage'],
  rows: [
    [0, 0, 0, 0, 20, 0, 0, 0, 2, 1],
    [1, 1, 1, 0, 30, 0, 0, 0, 0, 1],
  ],
};
const chartEnv = run(makeEnvironment(chartCube, {}, false, [], true));
let chart = chartEnv.trendSection.querySelector('.daily-chart-wrap');
assert.ok(chart);
assert.equal(chart.querySelectorAll('rect').length, 2);
assert.equal(
  Number(chart.querySelector('rect').getAttribute('width')),
  (760 - 48 - 8) / 2 * .55
);
assert.equal(chart.querySelector('.daily-chart-legend').children.length, 2);
assert.equal(chart.querySelector('[data-daily-mode]'), null);
assert.equal(chartEnv.pricingSection.querySelector('.pricing-bar').children.length, 2);
shareConfig.unknown = '未知';
chartEnv.fromInput.value = '2026-03-02';
chartEnv.toInput.value = '2026-03-02';
chartEnv.fromInput.fire('change');
assert.equal(chartEnv.appendix.getAttribute('open'), null);
assert.equal(
  chartEnv.pricingSection.querySelector('.pricing-bar-labels'),
  null
);
const pricingModels = chartEnv.pricingSection.querySelector('.pricing-models');
assert.equal(pricingModels.tagName, 'span');
assert.equal(pricingModels.textContent, '未知');
assert.equal(pricingModels.parentNode.className, 'name');
chart = chartEnv.trendSection.querySelector('.daily-chart-wrap');
assert.equal(chart.querySelector('.daily-peak-label').textContent, '03-02 · 30');
assert.equal(chart.querySelectorAll('.daily-x-label').length, 2);
assert.equal(chart.querySelectorAll('.daily-bar.is-context').length, 1);
assert.deepEqual(
  chart.querySelector('.daily-chart-legend').children.map((el) => el.textContent),
  ['Grok30']
);
const manyProjects = {
  dates: ['2026-05-21'], agents: [{id: 'codex', name: 'Codex'}],
  models: [{name: 'test', cost_known: true}],
  projects: Array.from({length: 12}, (_, i) => `p${i}`),
  rows: Array.from({length: 12}, (_, i) => [0, 0, 0, i, 10, 0, 0, 0, 1, 1]),
};
const manyEnv = run(makeEnvironment(manyProjects, {}, true));
window.usageReportFilter.applyBounds({from: '2026-05-21', to: '2026-05-21'});
const other = manyEnv.projectList.children.at(-1);
assert.equal(other.dataset.projectOther, 'true');
assert.equal(other.querySelector('.name').textContent, 'Other projects');
assert.equal(other.querySelector('.pct').textContent, '16.7%');
assert.equal(other.querySelector('.tokens').textContent, '20');
assert.equal(other.querySelector('.cost').textContent, '$2.00');
assert.equal(manyEnv.projectList.children.length, 11);
manyProjects.rows = manyProjects.rows.slice(0, 10);
const exactEnv = run(makeEnvironment(manyProjects, {}, true));
window.usageReportFilter.applyBounds({from: '2026-05-21', to: '2026-05-21'});
assert.equal(exactEnv.projectList.children.length, 10);
assert.equal(exactEnv.projectList.children.some((row) => row.dataset.projectOther), false);
const monthDays = Array.from({length: 62}, (_, i) =>
  new Date(Date.UTC(2026, 0, 31 + i)).toISOString().slice(0, 10));
const monthCube = {
  ...manyProjects, dates: monthDays,
  rows: monthDays.map((_, i) => [i, 0, 0, 0, 1, 0, 0, 0, 0, 1]),
};
const monthEnv = run(makeEnvironment(monthCube, {}, true, [], true));
window.usageReportFilter.applyBounds({from: monthDays[0], to: monthDays.at(-1)});
const monthChart = monthEnv.trendSection.querySelector('.daily-chart-wrap');
assert.deepEqual(monthChart.querySelectorAll('.daily-x-label').map((el) => el.textContent),
  ['01-31', '03-01', '04-02']);
assert.deepEqual(monthChart.querySelectorAll('.daily-y-label').map((el) => el.textContent),
  ['1', '0']);
monthCube.rows = monthCube.rows.map((row) => [...row.slice(0, 4), 0, 0, 0, 0, 0, 1]);
const zeroChartEnv = run(makeEnvironment(monthCube, {}, true, [], true));
window.usageReportFilter.applyBounds({from: monthDays[0], to: monthDays.at(-1)});
assert.ok(zeroChartEnv.trendSection.querySelector('.daily-chart-wrap').querySelector('.empty'));
for (const [peak, ceiling] of [
  [1040000000, '1.2B'], [900000000, '1B'], [1000000000, '1B'], [999, '1K'],
]) {
  const axisCube = {...chartCube, dates: ['2026-03-01'], rows: [[0, 0, 0, 0, peak, 0, 0, 0, 0, 1]]};
  const axisEnv = run(makeEnvironment(axisCube, {}, false, [], true));
  assert.equal(axisEnv.trendSection.querySelector('.daily-y-label').textContent, ceiling);
}
console.log('daily chart: date range rebuilds pricing; tokens/cost toggle redraws');

// Name fields must stay text in spreadsheet apps; numeric fields remain numeric.
for (const name of ['=1+1', '-cmd', '+cmd', '@cmd', '\tcmd', '\rcmd', '=1,"x"']) {
  const formulaCube = {
    dates: ['2026-05-21'],
    agents: [{id: 'codex', name: 'Codex'}],
    models: [{name, cost_known: true}],
    projects: [name],
    rows: [[0, 0, 0, 0, 10, 0, 0, 0, -3, 1]],
  };
  run(makeEnvironment(formulaCube, {}));
  const safeName = "'" + name;
  const field = /[",\r\n]/.test(safeName)
    ? `"${safeName.replace(/"/g, '""')}"` : safeName;
  assert.equal(
    window.usageReportFilter.buildCsv(false),
    `type,name,share_pct,tokens,cost_usd\r\nproject,${field},100.0,10,-3.00\r\nmodel,${field},100.0,10,-3.00\r\n`
  );
}
"""


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_collapsed_rank_lines_are_actually_hidden_by_css() -> None:
    # .rank-line 的 display:grid 權重高過瀏覽器預設的 [hidden]{display:none}，
    # 少了這條規則，收合只改到 DOM、畫面照舊全開（純 DOM 測試抓不到）。
    from ui.report_styles import REPORT_CSS

    assert ".rank-line[hidden]{display:none}" in REPORT_CSS
    assert ".composition-section[hidden]{display:none}" in REPORT_CSS
    assert ".hchart .rank-line[hidden]{display:none}" in REPORT_CSS
    assert "grid-template-columns:var(--label) minmax(0,1fr)" in REPORT_CSS
    assert ".hchart .model-child .hbar{opacity:.45}" in REPORT_CSS
    assert ".hchart .model-child .hlane,.hchart .model-child .hbar{height:10px}" in REPORT_CSS
    assert ".hchart .model-child .hlabel{padding-left:20px}" in REPORT_CSS


def test_report_filter_javascript_interactions_and_boundaries(tmp_path: Path) -> None:
    script = NODE_HARNESS.replace(
        "__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)
    ).replace("__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS))
    # 走檔案而非 node -e：整份 JS 當命令列參數會超過 Windows 的長度上限（WinError 206）。
    script_path = tmp_path / "harness.cjs"
    script_path.write_text(script, encoding="utf-8")

    result = subprocess.run(
        [NODE or "node", str(script_path)],
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == [
        "interaction: tool groups collapsed; click, keyboard, reload, "
        "project shares 100.0%; mask safe",
        "single row/model: 100.0%, 10 tokens, unpriced dash; storage errors safe",
        "all unpriced: two dashes; shares 75.0% + 25.0%",
        "no tools: empty tool list stays safe",
        "zero and full child shares: 100.0% + 0.0%; costs remain",
        "range: 50 tokens, $5, 2 sessions; empty/reversed/clamped/no-previous safe",
        "filter: isoWeek 2026-W1 cross-year; composition 50/40/10; sessions by cost; csv masked",
        "ledger: filtered totals retained; composition, hit rates, sessions unchanged",
        "daily chart: date range rebuilds pricing; tokens/cost toggle redraws",
    ]


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_shortcuts_use_generation_date_and_render_empty_charts(tmp_path: Path) -> None:
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += r"""
const cube = {
  today: '2026-11-04',
  dates: ['2026-10-01', '2026-10-30'],
  agents: [{id: 'codex', name: 'Codex'}],
  models: [{name: 'gpt-demo', cost_known: true}],
  projects: ['demo'],
  rows: [[1, 0, 0, 0, 100, 0, 0, 0, 1, 1]],
};
const env = run(makeEnvironment(cube, {}, false, [], true));
const api = window.usageReportFilter;
for (const [key, from, to, tokens] of [
  ['today', '2026-11-04', '2026-11-04', 0],
  ['last7', '2026-10-29', '2026-11-04', 100],
  ['last30', '2026-10-06', '2026-11-04', 100],
  ['month', '2026-11-01', '2026-11-04', 0],
]) {
  assert.deepEqual(api.rangeBounds(key), {from, to});
  const summary = api.applyBounds(api.rangeBounds(key));
  assert.equal(summary.tokens, tokens);
  const rendered = JSON.stringify([
    summary, env.toolsSection.textContent, env.projectSection.textContent,
    env.trendSection.textContent, env.compositionSection.textContent,
    env.sessionSection.textContent, env.pricingSection.textContent,
  ]);
  assert.equal(rendered.includes('NaN'), false);
  assert.equal(rendered.includes('Infinity'), false);
}
assert.deepEqual(api.normalizeBounds('2026-11-04', '2099-01-01'),
  {from: '2026-11-04', to: '2026-11-04'});
// An old report still uses its last data day.
delete cube.today;
run(makeEnvironment(cube));
assert.deepEqual(window.usageReportFilter.rangeBounds('today'),
  {from: '2026-10-30', to: '2026-10-30'});
// Future data remains accessible, while shortcuts use the generation date.
cube.today = '2026-10-15';
run(makeEnvironment(cube));
assert.deepEqual(window.usageReportFilter.rangeBounds('today'),
  {from: '2026-10-15', to: '2026-10-15'});
assert.deepEqual(window.usageReportFilter.normalizeBounds('2026-10-01', '2099-01-01'),
  {from: '2026-10-01', to: '2026-10-30'});
"""
    path = tmp_path / "shortcuts.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_claude_activity_filter_updates_active_days_and_missing_note(tmp_path: Path) -> None:
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += r"""
const cube = {
  today: '2026-05-06',
  dates: ['2026-05-01', '2026-05-03', '2026-05-04', '2026-05-05', '2026-05-06'],
  claude_activity_dates: [
    '2026-04-01', '2026-05-02', '2026-05-03', '2026-05-04', '2026-05-05',
    '2026-05-06', '2026-06-01',
  ],
  unknown_ledger_dates: ['2026-05-04', '2026-05-05'],
  agents: [
    {id: 'codex', name: 'Codex'}, {id: 'claude-code', name: 'Claude Code'},
    {id: 'unknown', name: 'Unknown'},
  ],
  models: [{name: 'priced', cost_known: true}],
  projects: ['demo'],
  rows: [
    [0, 0, 0, 0, 100, 0, 0, 0, 1, 1],
    [1, 1, 0, 0, 200, 0, 0, 0, 2, 1],
    [2, 2, 0, 0, 300, 0, 0, 0, 3, 0, 1],
    // The unknown ledger was fully covered by live Codex tokens: no ledger row remains.
    [3, 0, 0, 0, 400, 0, 0, 0, 4, 1],
    [4, 1, 0, 0, 0, 0, 0, 0, 0, 1],
  ],
};
const env = run(makeEnvironment(cube, {}, false, [], true));
const api = window.usageReportFilter;
assert.deepEqual(api.rangeBounds('all'), {from: '2026-05-01', to: '2026-05-06'});
const originalRows = JSON.stringify(cube.rows);
const all = api.applyBounds(api.rangeBounds('all'));
assert.equal(all.activeDays, 6);
assert.equal(all.claudeMissingDays, 2);
assert.equal(all.tokens, 1000);
assert.equal(all.cost, 10);
assert.equal(env.cards.active.querySelector('b').textContent, '6 / 6 days');
assert.equal(
  env.cards.tokens.querySelector('i')?.textContent.includes('Claude Code') || false,
  false
);
assert.deepEqual(all.claudeMissingDates, ['2026-05-02', '2026-05-06']);
assert.equal(
  env.appendix.querySelector('.missing-usage-section').querySelector('p').textContent,
  '2 days missing: 2026-05-02, 2026-05-06'
);
const onlyActivity = api.applyBounds({from: '2026-05-02', to: '2026-05-02'});
assert.equal(onlyActivity.activeDays, 1);
assert.equal(onlyActivity.claudeMissingDays, 1);
assert.equal(onlyActivity.tokens, 0);
assert.equal(onlyActivity.cost, 0);
assert.equal(
  env.cards.tokens.querySelector('i')?.textContent.includes('Claude Code') || false,
  false
);
assert.equal(
  env.appendix.querySelector('.missing-usage-section').querySelector('p').textContent,
  '1 days missing: 2026-05-02'
);
for (const day of ['2026-05-01', '2026-05-03', '2026-05-04', '2026-05-05']) {
  const covered = api.applyBounds({from: day, to: day});
  assert.equal(covered.activeDays, 1);
  assert.equal(covered.claudeMissingDays, 0);
  assert.equal(env.appendix.querySelector('.missing-usage-section'), null);
  assert.equal(
    env.cards.tokens.querySelector('i')?.textContent.includes('records deleted') || false,
    false
  );
}
const zeroClaude = api.applyBounds({from: '2026-05-06', to: '2026-05-06'});
assert.equal(zeroClaude.activeDays, 1);
assert.equal(zeroClaude.claudeMissingDays, 1);
assert.equal(zeroClaude.tokens, 0);
assert.equal(
  env.appendix.querySelector('.missing-usage-section').querySelector('p').textContent,
  '1 days missing: 2026-05-06'
);
assert.equal(JSON.stringify(cube.rows), originalRows);
"""
    path = tmp_path / "claude-activity.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("agent_id", ["unknown", ""])
def test_daily_chart_unattributed_legend_after_date_filter(tmp_path: Path, agent_id: str) -> None:
    from ui import html_report

    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += "const agentId = " + json.dumps(agent_id) + ";\n"
    script += (
        "const translatedConfig = "
        + html_report._share_config_json("zh-TW", interactive=True)
        + ";\n"
    )
    script += r"""
const cube = {
  dates: ['2026-05-09', '2026-05-10'],
  agents: [{id: agentId, name: agentId}, {id: 'codex', name: 'Codex'}],
  models: [{name: 'unknown', cost_known: false}], projects: ['proj'],
  rows: [[0, 0, 0, 0, 5, 0, 0, 0, 0, 1], [1, 0, 0, 0, 7, 0, 0, 0, 0, 1],
         [1, 1, 0, 0, 3, 0, 0, 0, 0, 1]],
};
const env = run(makeEnvironment(cube, {}, false, [], true));
Object.assign(shareConfig, translatedConfig);
window.usageReportFilter.applyBounds({from: '2026-05-09', to: '2026-05-10'});
let chart = env.trendSection.querySelector('.daily-chart-wrap');
assert.deepEqual(
  chart.querySelector('.daily-chart-legend').children.map((item) => item.textContent),
  ['舊紀錄（只剩總數）12', 'Codex3']);
env.fromInput.value = '2026-05-10';
env.toInput.value = '2026-05-10';
env.fromInput.fire('change');
chart = env.trendSection.querySelector('.daily-chart-wrap');
assert.deepEqual(
  chart.querySelector('.daily-chart-legend').children.map((item) => item.textContent),
  ['舊紀錄（只剩總數）7', 'Codex3']);
assert.equal(env.pricingSection.querySelector('.pricing-models').textContent, '未知');
assert.equal(shareConfig.unknown, '未知');
"""
    path = tmp_path / "unattributed-legend.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "zh-CN", "en", "ja", "ko"])
def test_missing_usage_filter_ranges_match_python_in_all_languages(
    tmp_path: Path, lang: str
) -> None:
    import html
    import re

    from ui import html_report

    dates = ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-05", "2027-02-01", "2027-02-02"]
    config = json.loads(html_report._share_config_json(lang, interactive=True))
    separator = "、" if lang in {"zh-TW", "zh-CN", "ja"} else ", "
    ranges = separator.join(["2026-12-30–2027-01-01", "2027-01-05", "2027-02-01–2027-02-02"])
    expected = html_report._t(lang, "missing_usage_body", days=6, ranges=ranges)
    python_section = html_report._render_appendix(
        {"claude_missing_dates": dates, "claude_missing_days": 6}, lang
    )
    assert html.escape(expected) in python_section
    title = html_report._t(lang, "missing_usage_title")
    assert html.escape(title) in python_section
    assert re.search(r"<p[^>]*>" + re.escape(html.escape(expected)) + r"</p>", python_section)
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += "const dates = " + json.dumps(dates) + ";\n"
    script += "const config = " + json.dumps(config) + ";\n"
    script += "const expected = " + json.dumps(expected) + ";\n"
    script += r"""
const cube = {
  today: '2027-02-03', dates: ['2026-12-29', ...dates, '2027-02-03'],
  claude_activity_dates: [...dates].reverse().concat(dates[0]),
  agents: [], models: [], projects: [], rows: [],
};
const env = makeEnvironment(cube, {}, false, [], true);
Object.assign(shareConfig, config);
run(env);
const api = window.usageReportFilter;
const allBounds = {from: '2026-12-29', to: '2027-02-03'};
for (let attempt = 0; attempt < 2; attempt++) {
  const all = api.applyBounds(allBounds);
  assert.deepEqual(all.claudeMissingDates, dates);
  assert.equal(all.claudeMissingDays, 6);
  const section = env.appendix.querySelector('.missing-usage-section');
  assert.equal(section.querySelector('p').textContent, expected);
  assert.equal(
    section.querySelector('.prompt').textContent, '[usage]> ' + config.missingUsageTitle
  );
  assert.equal(
    env.appendix.children.indexOf(section), env.appendix.children.indexOf(env.pricingSection) + 1
  );
  assert.equal(env.appendix.querySelectorAll('.missing-usage-section').length, 1);
  assert.equal(
    env.cards.tokens.querySelector('i')?.textContent.includes('Claude Code') || false,
    false
  );
  assert.equal(all.tokens, 0);
  assert.equal(all.cost, 0);
  assert.equal(api.applyBounds({from: '2027-02-03', to: '2027-02-03'}).claudeMissingDays, 0);
  assert.equal(env.appendix.querySelector('.missing-usage-section'), null);
}
const noMissing = makeEnvironment({...cube, claude_activity_dates: []}, {}, false, [], true);
Object.assign(shareConfig, config);
run(noMissing);
window.usageReportFilter.applyBounds(allBounds);
assert.equal(noMissing.appendix.querySelector('.missing-usage-section'), null);
"""
    path = tmp_path / "missing-ranges.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_previous_period_requires_token_history_from_its_start(tmp_path: Path) -> None:
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += r"""
const cube = {
  today: '2026-10-31',
  dates: ['2026-10-01', '2026-10-07', '2026-10-14'],
  claude_activity_dates: ['2026-10-01'],
  agents: [{id: 'claude-code', name: 'Claude Code'}],
  models: [{name: 'priced', cost_known: true}],
  projects: ['demo'],
  rows: [[1, 0, 0, 0, 100, 0, 0, 0, 1, 1], [2, 0, 0, 0, 200, 0, 0, 0, 2, 1]],
};
const env = run(makeEnvironment(cube, {}, false, [], true));
const api = window.usageReportFilter;
const partial = api.applyBounds({from: '2026-10-08', to: '2026-10-14'});
assert.equal(partial.previousTokens, 100);
assert.equal(partial.hasPrevious, false);
const tokenHint = () => env.cards.tokens.querySelector('i')?.textContent || '';
assert.equal(tokenHint().includes(shareConfig.vsPrevious), false);
const complete = api.applyBounds({from: '2026-10-14', to: '2026-10-20'});
assert.equal(complete.hasPrevious, true);
assert.equal(tokenHint().includes(shareConfig.vsPrevious), true);
"""
    path = tmp_path / "previous-token-period.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize(
    ("shortcut", "masked", "start_date", "end_date", "tokens"),
    [
        (None, False, "2026-10-08", "2026-10-14", 200),
        ("all", False, "2026-10-01", "2026-10-31", 300),
        ("last7", False, "2026-10-25", "2026-10-31", 0),
        (None, True, "2026-10-08", "2026-10-14", 200),
    ],
)
def test_exported_html_reopens_at_range_used_in_filename(
    tmp_path: Path, shortcut: str | None, masked: bool, start_date: str, end_date: str, tokens: int
) -> None:
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    start = REPORT_JS_TEMPLATE.index("function buildShareFilename(")
    end = REPORT_JS_TEMPLATE.index("\nlet snakeTimer", start)
    share_js = REPORT_JS_TEMPLATE[start:end]
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadCsv(", start)
    share_js += REPORT_JS_TEMPLATE[start:end]
    expected = json.dumps([shortcut, masked, start_date, end_date, tokens])
    script += r"""
const [shortcut, masked, from, to, tokens] = __EXPECTED__;
const cube = {
  today: '2026-10-31',
  dates: ['2026-10-01', '2026-10-07', '2026-10-14'],
  agents: [{id: 'codex', name: 'Codex'}],
  models: [{name: 'priced', cost_known: true}],
  projects: ['demo'],
  rows: [[1, 0, 0, 0, 100, 0, 0, 0, 1, 1], [2, 0, 0, 0, 200, 0, 0, 0, 2, 1]],
};
const report = run(makeEnvironment(cube, {}, false, [], true));
assert.equal(report.period.textContent, '2026-10-01 -> 2026-10-31');
if (shortcut) {
  report.shortcutButtons.find((button) => button.dataset.range === shortcut).fire('click');
} else {
  report.fromInput.value = from;
  report.toInput.value = to;
  report.toInput.fire('change');
}
assert.equal(report.cards.tokens.querySelector('b').textContent, `≈ ${tokens}`);

function documentElement(body) {
  return {
    cloneNode: () => documentElement({dataset: {...body.dataset}}),
    querySelector: (selector) => selector === 'body' ? body : null,
    get outerHTML() {
      const attrs = Object.entries(body.dataset).map(([key, value]) =>
        `data-${key.replace(/[A-Z]/g, letter => '-' + letter.toLowerCase())}="${value}"`
      );
      return `<html><body ${attrs.join(' ')}></body></html>`;
    },
  };
}
document.documentElement = documentElement(document.body);
const reportRoot = new Element('div');
function closeShareModal() {}
function stopSnakeAndRestore() {}
let download;
function downloadBlob(blob, filename) { download = {blob, filename}; }

(async () => {
  if (masked) {
    // Stub the shareable DOM after masking. The filter's state is still live.
    document.querySelector = () => null;
    document.querySelectorAll = () => [];
  }
  await eval(__SHARE_JS__ + '\ndownloadHtml(masked);');
  assert.equal(download.filename, `usage-report-${from}_${to}.html`);
  assert.deepEqual(document.body.dataset, {});
  const html = await download.blob.text();
  const reopened = makeEnvironment(cube, {}, false, [], true);
  const note = {hidden: true};
  const query = document.querySelector;
  document.querySelector = (selector) => {
    if (masked && selector === '#usage-cube-data') return null;
    if (selector === '[data-history-note]') return note;
    return query(selector);
  };
  for (const [, key, value] of html.matchAll(/data-([a-z-]+)="([^"]*)"/g)) {
    const property = key.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
    document.body.dataset[property] = value;
  }
  run(reopened);
  assert.equal(reopened.fromInput.value, from);
  assert.equal(reopened.toInput.value, to);
  if (!masked) {
    assert.equal(reopened.period.textContent, `${from} -> ${to}`);
    assert.equal(reopened.cards.tokens.querySelector('b').textContent, `≈ ${tokens}`);
    assert.deepEqual(
      reopened.shortcutButtons.filter((button) => button.getAttribute('aria-pressed') === 'true')
        .map((button) => button.dataset.range),
      shortcut ? [shortcut] : [],
    );
    assert.equal(note.hidden, shortcut !== 'all');
  }
})();
""".replace("__SHARE_JS__", json.dumps(share_js)).replace("__EXPECTED__", expected)
    path = tmp_path / "exported-report-range.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_csv_distinguishes_unpriced_projects_from_zero_cost(tmp_path: Path) -> None:
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += r"""
const cube = {
  dates: ['2026-10-01'],
  agents: [{id: 'codex', name: 'Codex'}],
  models: [{name: 'unpriced', cost_known: false}, {name: 'free', cost_known: true}],
  projects: ['demo', 'sample'],
  rows: [[0, 0, 0, 0, 100, 0, 0, 0, 0, 1], [0, 0, 1, 1, 100, 0, 0, 0, 0, 1]],
};
run(makeEnvironment(cube));
for (const masked of [false, true]) {
  const projects = window.usageReportFilter.buildCsv(masked).split('\r\n').slice(1, 3);
  assert.deepEqual(projects, [
    `project,${masked ? 'Project 1' : 'demo'},50.0,100,—`,
    `project,${masked ? 'Project 2' : 'sample'},50.0,100,0.00`,
  ]);
}
"""
    path = tmp_path / "csv-project-prices.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_csv_excludes_unattributed_from_top_ten_and_appends_it_last(tmp_path: Path) -> None:
    import csv as csv_module

    from ui import html_report

    config = json.loads(html_report._share_config_json("en", interactive=True))
    cube = {
        "dates": ["2026-08-01", "2026-08-02"],
        "agents": [
            {"id": "unknown", "name": "unknown"},
            {"id": "codex", "name": "Codex"},
        ],
        "models": [
            {"name": "unknown", "cost_known": False},
            {"name": "gpt-6-sol", "cost_known": True},
        ],
        "projects": ["unknown", *[f"project-{i:02d}" for i in range(1, 12)]],
        "rows": [
            [0, 0, 0, 0, 500, 0, 0, 0, 0.0, 0, 1],
            *[[1, 1, 1, i, 200 - i * 10, 0, 0, 0, 1.0, 1] for i in range(1, 12)],
        ],
    }
    prefix = NODE_HARNESS.split("const cube = {", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += "\nconst cube = " + json.dumps(cube) + ";\n"
    script += "const env = makeEnvironment(cube);\n"
    script += "Object.assign(shareConfig, " + json.dumps(config) + ");\nrun(env);\n"
    script += "console.log(window.usageReportFilter.buildCsv(false));\n"
    script += "console.log('---MASKED---');\n"
    script += "console.log(window.usageReportFilter.buildCsv(true));\n"

    path = tmp_path / "csv-top10.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    plain_text, masked_text = result.stdout.split("---MASKED---\n", 1)
    plain_projects = [
        row for row in csv_module.DictReader(plain_text.splitlines()) if row["type"] == "project"
    ]
    assert [row["name"] for row in plain_projects] == [
        *[f"project-{i:02d}" for i in range(1, 11)],
        "No project recorded",
    ]
    assert plain_projects[-1]["cost_usd"] == "—"
    masked_projects = [
        row for row in csv_module.DictReader(masked_text.splitlines()) if row["type"] == "project"
    ]
    assert [row["name"] for row in masked_projects] == [f"Project {i}" for i in range(1, 12)]


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("language", ["en", "zh-TW", "zh-CN", "ja", "ko"])
def test_bounded_period_preserves_python_comparison_across_languages_and_resets_on_other_ranges(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    language: str,
) -> None:
    from datetime import UTC, datetime, tzinfo

    from adapters.types import AgentInfo, UsageEntry
    from analyzer import claude_activity, dispatch_ledger, reporter, subscription, usage_snapshot
    from ui import html_report
    from ui.report_scripts import REPORT_JS_TEMPLATE
    from usage_common.i18n import _t as ui_t

    fixed_now = datetime(2026, 12, 22, 12, tzinfo=UTC)
    entries = [
        UsageEntry(
            datetime(2026, 12, day, 12, tzinfo=UTC),
            f"s-{day}",
            f"s-{day}",
            f"s-{day}",
            "gpt-5-codex",
            tokens,
            0,
            0,
            0,
            cost,
            "studio",
            "codex",
        )
        for day, tokens, cost in ((9, 100, 1.0), (16, 50, 0.5), (22, 150, 1.5))
    ]

    def _fixed_now(tz: tzinfo | None = None) -> datetime:
        return fixed_now.astimezone(tz) if tz else fixed_now.replace(tzinfo=None)

    monkeypatch.setattr(
        reporter,
        "datetime",
        type("FixedDateTime", (), {"now": staticmethod(_fixed_now)}),
    )
    monkeypatch.setattr(reporter, "_load_agent_entries", lambda *_args: entries)
    monkeypatch.setattr(reporter, "_read_year_ledger", lambda: {"days": {}})
    monkeypatch.setattr(
        reporter,
        "_load_year_data_cached",
        lambda *_args, **_kwargs: {"contribution": {}, "wrapped": {}},
    )
    monkeypatch.setattr(reporter, "_load_persona_for_period", lambda *_args: (None, {}))
    monkeypatch.setattr(reporter, "is_model_priced", lambda *_args: True)
    monkeypatch.setattr(usage_snapshot, "record_entries", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        usage_snapshot,
        "merge_live_with_snapshot",
        lambda e, d, *_args: (e, d),
    )
    monkeypatch.setattr(dispatch_ledger, "load_windows", lambda: {})
    monkeypatch.setattr(claude_activity, "activity_dates", lambda: frozenset())
    monkeypatch.setattr(subscription, "load_subscriptions", lambda: [])

    data = reporter.build_report_data([AgentInfo("codex", "Codex", "", True)], "last7")
    assert data["cube"]["dates"] == ["2026-12-16", "2026-12-22"]
    assert len(data["cube"]["rows"]) == 2
    expected_vs_prev = ui_t(language, "report_kpi_vs_prev_period")
    config = html_report._share_config_json(language, interactive=True)
    start = REPORT_JS_TEMPLATE.index("function buildShareFilename(")
    end = REPORT_JS_TEMPLATE.index("\nlet snakeTimer", start)
    share_js = REPORT_JS_TEMPLATE[start:end]
    start = REPORT_JS_TEMPLATE.index("async function withShareableReport(")
    end = REPORT_JS_TEMPLATE.index("\nasync function downloadCsv(", start)
    share_js += REPORT_JS_TEMPLATE[start:end]

    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    cube_json = json.dumps(data["cube"])
    sessions_json = json.dumps(data["sessions"])
    script += f"""
const cubeData = {cube_json};
const sessionData = {sessions_json};
const env = makeEnvironment(cubeData, {{}}, false, sessionData, true);
Object.assign(shareConfig, {config});
run(env);
const initial = window.usageReportFilter.summarizeRange(env.fromInput.value, env.toInput.value);
assert.equal(initial.tokens, 200);
assert.equal(initial.hasPrevious, true);
assert.equal(initial.previousTokens, 100);
assert.equal(initial.previousCost, 1.0);
const expectedTokensSub = `↑100% ${{shareConfig.vsPrevious}}\\n`
  + shareConfig.kpiAverage.replace('{{value}}', '29');
assert.equal(env.cards.tokens.querySelector('b').getAttribute('title'), '200');
assert.equal(env.cards.tokens.querySelector('i').textContent, expectedTokensSub);
assert.equal(env.cards.cost.querySelector('i').textContent, `↑100% ${{shareConfig.vsPrevious}}`);
assert.equal(shareConfig.vsPrevious, {json.dumps(expected_vs_prev)});

// Unmasked export & reopen preserves the comparison on initial range.
function documentElement(body) {{
  return {{
    cloneNode: () => documentElement({{dataset: {{...body.dataset}}}}),
    querySelector: (selector) => selector === 'body' ? body : null,
    get outerHTML() {{
      const attrs = Object.entries(body.dataset).map(([key, value]) =>
        `data-${{key.replace(/[A-Z]/g, letter => '-' + letter.toLowerCase())}}="${{value}}"`
      );
      return `<html><body ${{attrs.join(' ')}}></body></html>`;
    }},
  }};
}}
document.documentElement = documentElement(document.body);
const reportRoot = new Element('div');
function closeShareModal() {{}}
function stopSnakeAndRestore() {{}}
let download;
function downloadBlob(blob, filename) {{ download = {{blob, filename}}; }}
(async () => {{
  await eval({json.dumps(share_js)} + '\\ndownloadHtml(false);');
  const html = await download.blob.text();
  const reopened = makeEnvironment(cubeData, {{}}, false, sessionData, true);
  Object.assign(shareConfig, {config});
  for (const [, key, value] of html.matchAll(/data-([a-z-]+)="([^"]*)"/g)) {{
    const property = key.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
    document.body.dataset[property] = value;
  }}
  run(reopened);
  assert.equal(
    reopened.cards.tokens.querySelector('i').textContent,
    expectedTokensSub,
  );
  assert.equal(
    reopened.cards.cost.querySelector('i').textContent,
    `↑100% ${{shareConfig.vsPrevious}}`,
  );

  // Masked export removes #usage-cube-data; reopening restores dates and preserves cards.
  const preTokensText = env.cards.tokens.querySelector('i').textContent;
  const preCostText = env.cards.cost.querySelector('i').textContent;
  document.documentElement = documentElement(document.body);
  document.querySelector = () => null;
  document.querySelectorAll = () => [];
  await eval({json.dumps(share_js)} + '\\ndownloadHtml(true);');
  const maskedHtml = await download.blob.text();
  const maskedEnv = makeEnvironment(cubeData, {{}}, false, sessionData, true);
  Object.assign(shareConfig, {config});
  maskedEnv.cards.tokens.querySelector('i').textContent = preTokensText;
  maskedEnv.cards.cost.querySelector('i').textContent = preCostText;
  const reopenedQuery = document.querySelector;
  document.querySelector = (selector) => (
    selector === '#usage-cube-data' ? null : reopenedQuery(selector)
  );
  for (const [, key, value] of maskedHtml.matchAll(/data-([a-z-]+)="([^"]*)"/g)) {{
    const property = key.replace(/-([a-z])/g, (_match, letter) => letter.toUpperCase());
    document.body.dataset[property] = value;
  }}
  run(maskedEnv);
  assert.equal(maskedEnv.fromInput.value, '2026-12-16');
  assert.equal(maskedEnv.toInput.value, '2026-12-22');
  assert.equal(maskedEnv.cards.tokens.querySelector('i').textContent, preTokensText);
  assert.equal(maskedEnv.cards.cost.querySelector('i').textContent, preCostText);

  // Switching to another date range uses the standard JS logic (no stored previous period).
  const freshEnv = makeEnvironment(cubeData, {{}}, false, sessionData, true);
  Object.assign(shareConfig, {config});
  run(freshEnv);
  freshEnv.shortcutButtons.find((button) => button.dataset.range === 'today').fire('click');
  assert.equal(freshEnv.cards.tokens.querySelector('b').getAttribute('title'), '150');
  assert.equal(freshEnv.cards.tokens.querySelector('i'), null);
  assert.equal(freshEnv.cards.cost.querySelector('i'), null);

  // Single-day bounded cube must not leak the 7-day comparison onto 'today'.
  const singleDayCube = JSON.parse(JSON.stringify(cubeData));
  singleDayCube.dates = ['2026-12-22'];
  singleDayCube.rows = [singleDayCube.rows[1]];
  singleDayCube.rows[0][0] = 0;
  const singleEnv = makeEnvironment(singleDayCube, {{}}, false, [], true);
  Object.assign(shareConfig, {config});
  run(singleEnv);
  assert.equal(
    singleEnv.cards.tokens.querySelector('i').textContent,
    `↑50% ${{shareConfig.vsPrevious}}\\n${{shareConfig.kpiAverage.replace('{{value}}', '150')}}`,
  );
  singleEnv.shortcutButtons.find((button) => button.dataset.range === 'today').fire('click');
  assert.equal(singleEnv.cards.tokens.querySelector('i'), null);
}})().catch((err) => {{ console.error(err); process.exit(1); }});
"""
    path = tmp_path / f"bounded-comparison-{language}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize(
    ("previous", "current", "expected_delta", "expected_summary_part"),
    [
        (200, 189, ("down", "↘ -6%"), "down 6%"),
        (200, 211, ("up", "↗ +6%"), "1.1 times"),
        (1000, 949, ("down", "↘ -5%"), "down 5%"),
        (1000, 1051, ("up", "↗ +5%"), "1.1 times"),
        (200, 190, ("flat", "→ 0%"), "about the same"),
        (200, 210, ("flat", "→ 0%"), "about the same"),
    ],
)
def test_weekly_trend_threshold_and_half_away_rounding_match_python_and_js(
    tmp_path: Path,
    previous: int,
    current: int,
    expected_delta: tuple[str, str],
    expected_summary_part: str,
) -> None:
    from datetime import date

    from ui import html_report

    weekly: list[dict[str, int | float]] = [
        {"year": 2026, "week": 1, "tokens": previous, "cost": 1.0},
        {"year": 2026, "week": 2, "tokens": current, "cost": 1.0},
    ]
    date_to = date(2026, 1, 11)
    py_delta = html_report._trend_delta(current, previous, "en")
    py_summary = html_report._trend_summary(weekly, "en", date_to)
    assert py_delta == expected_delta
    assert expected_summary_part in py_summary

    cube = {
        "today": "2026-01-11",
        "dates": ["2025-12-29", "2026-01-05", "2026-01-11"],
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt", "cost_known": True}],
        "projects": ["studio"],
        "rows": [
            [0, 0, 0, 0, previous, 0, 0, 0, 1.0, 1],
            [1, 0, 0, 0, current, 0, 0, 0, 1.0, 1],
        ],
    }
    config = json.loads(html_report._share_config_json("en", interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"\nconst env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);\n"
    script += f"Object.assign(shareConfig, {json.dumps(config)});\nrun(env);\n"
    script += "window.usageReportFilter.applyBounds({from: '2025-12-29', to: '2026-01-11'});\n"
    script += f"""
const cols = env.trendSection.querySelector('.trend').querySelectorAll('.weekly-column');
const lastDelta = cols[cols.length - 1].querySelector('.delta');
assert.equal(lastDelta.className, {json.dumps(f"delta {expected_delta[0]}")});
assert.equal(lastDelta.textContent, {json.dumps(expected_delta[1])});
const summary = env.trendSection.querySelector('.trend-summary').textContent;
assert.equal(summary, {json.dumps(py_summary)});
"""
    path = tmp_path / "trend-rounding.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_previous_period_change_rounds_the_same_in_python_and_js() -> None:
    from ui import html_report

    pairs = [(189, 200), (211, 200), (187, 200), (213, 200), (995, 1000), (1005, 1000), (999, 1000)]
    functions = "".join(
        re.findall(r"  function (?:deltaText|roundHalfAway)\(.*?\n  }\n", REPORT_FILTER_JS, re.S)
    )
    script = (
        f"const shareConfig = {{vsPrevious: 'vs', kpiSameAsPrev: 'same'}};\n{functions}"
        f"console.log(JSON.stringify({json.dumps(pairs)}.map(([a, b]) => deltaText(a, b, true))));"
    )
    result = subprocess.run(
        [NODE or "node", "-e", script], check=True, capture_output=True, encoding="utf-8"
    )

    expected = [
        "↓6% vs",
        "↑6% vs",
        "↓7% vs",
        "↑7% vs",
        "↓1% vs",
        "↑1% vs",
        html_report._t("en", "kpi_same_as_prev"),
    ]
    assert [html_report._delta_sub(a, b, "en") for a, b in pairs] == [
        *[e.replace(" vs", " vs previous period") for e in expected[:-1]],
        expected[-1],
    ]
    assert json.loads(result.stdout) == [*expected[:-1], "same"]


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_tokens_and_costs_round_the_same_in_python_and_js() -> None:
    from ui import html_report

    tokens = [
        999,
        1050,
        1150,
        2250,
        999_949,
        999_950,
        1_250_000,
        1_350_000,
        2_250_000,
        1_125_000_000,
    ]
    costs = [0, 0.00005, 0.0625, 0.99999, 1.005, 1.125, 2.675, 1234.565, 1.23496]

    def functions(source: str, names: str) -> str:
        return "".join(re.findall(rf"  function (?:{names})\(.*?\n  }}\n", source, re.S))

    filter_js = functions(REPORT_FILTER_JS, "formatTokens|formatCost|csvCost|roundCost")
    chart_js = functions(REPORT_DAILY_CHART_JS, "formatTokens")
    script = (
        f"const tokens = {json.dumps(tokens)}, costs = {json.dumps(costs)};\n"
        f"const chart = (() => {{\n{chart_js}return tokens.map(formatTokens); }})();\n{filter_js}"
        "console.log(JSON.stringify([chart, tokens.map(formatTokens),"
        " costs.map((c) => formatCost(c, true)), costs.map((c) => csvCost(c, true))]));"
    )
    result = subprocess.run(
        [NODE or "node", "-e", script], check=True, capture_output=True, encoding="utf-8"
    )

    # Report data arrives with costs already rounded to four decimals.
    rounded = [round(cost, 4) for cost in costs]
    python_tokens = [html_report._fmt_tokens(value) for value in tokens]
    assert python_tokens[6] == "1.3M"
    assert json.loads(result.stdout) == [
        python_tokens,
        python_tokens,
        [html_report._fmt_cost(cost) for cost in rounded],
        [html_report._csv_cost(cost) for cost in rounded],
    ]


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_cost_card_change_ignores_summing_noise(tmp_path: Path) -> None:
    from ui import html_report

    costs = [1.05] * 9
    assert sum(costs) != 9.45
    cube = {
        "today": "2026-12-22",
        "dates": ["2026-12-09", "2026-12-22"],
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt", "cost_known": True}],
        "projects": [f"project-{index}" for index in range(9)],
        "rows": [
            [0, 0, 0, 0, 100, 0, 0, 0, 10.0, 1],
            *([1, 0, 0, index, 10, 0, 0, 0, cost, 1] for index, cost in enumerate(costs)),
        ],
    }
    config = json.loads(html_report._share_config_json("en", interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds({{from: '2026-12-16', to: '2026-12-22'}});
console.log(env.cards.cost.querySelector('i')?.textContent ?? 'none');
"""
    path = tmp_path / "cost-noise.cjs"
    path.write_text(script, encoding="utf-8")
    result = subprocess.run(
        [NODE or "node", str(path)], check=True, capture_output=True, encoding="utf-8"
    )

    expected = html_report._delta_sub(9.45, 10.0, config["vsPrevious"])
    assert expected.startswith("↓6%")
    assert result.stdout.strip() == expected


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_fixed_period_keeps_its_first_day_without_usage(tmp_path: Path) -> None:
    from ui import html_report

    cube = {
        "today": "2026-12-22",
        "date_from": "2026-12-16",
        "dates": ["2026-12-18", "2026-12-22"],
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt", "cost_known": True}],
        "projects": ["studio"],
        "rows": [
            [0, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
            [1, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
        ],
    }
    assert 'min="2026-12-16"' in html_report._date_filter({"cube": cube}, "en")
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const cubeData = {json.dumps(cube)};
const env = makeEnvironment(cubeData, {{}}, false, [], true);
Object.assign(shareConfig, {html_report._share_config_json("en", interactive=True)});
run(env);
assert.equal(env.fromInput.value, '2026-12-16');
const filter = window.usageReportFilter;
assert.equal(filter.summarizeRange(env.fromInput.value, env.toInput.value).totalDays, 7);
assert.deepEqual(filter.rangeBounds('last30'), {{from: '2026-12-16', to: '2026-12-22'}});

// Reports over all history still start at the first record.
delete cubeData.date_from;
const all = makeEnvironment(cubeData, {{}}, false, [], true);
Object.assign(shareConfig, {html_report._share_config_json("en", interactive=True)});
run(all);
assert.equal(all.fromInput.value, '2026-12-18');
"""
    path = tmp_path / "first-day.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_session_table_matches_python_verbatim_across_languages(tmp_path: Path, lang: str) -> None:
    import re

    from ui import html_report

    cube: dict[str, Any] = {
        "dates": ["2026-12-20", "2026-12-22"],
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "codex", "name": "Codex"},
        ],
        "models": [
            {"name": "gpt-5-codex", "cost_known": True},
            {"name": "claude-sonnet-4", "cost_known": True},
        ],
        "projects": ["proj-a", "proj-b"],
        "rows": [
            [0, 0, 1, 0, 100, 50, 0, 0, 1.0, 1],
            [1, 1, 0, 1, 300, 100, 0, 0, 2.0, 1],
        ],
    }
    session_rows: list[dict[str, Any]] = [
        {
            "date_idx": 1,
            "project_idx": 0,
            "model_idx": 0,
            "start_time": "2026-12-22 10:29",
            "duration_min": 266.0,
            "tokens": 5000,
            "cost": 3.25,
            "title": 'Fix <table> & "quotes"',
            "dispatched": True,
            "quota_pct": 0.95,
            "quota_name": "Codex",
        },
        {
            "date_idx": 1,
            "project_idx": 1,
            "model_idx": 1,
            "start_time": "2026-12-22 08:00",
            "duration_min": 45.0,
            "tokens": 2000,
            "cost": 1.1,
            "quota_pct": 0.05,
            "quota_name": "Claude",
        },
        {
            "date_idx": 0,
            "project_idx": 0,
            "model_idx": 1,
            "start_time": "2026-12-20 09:00",
            "duration_min": 15.0,
            "tokens": 1000,
            "cost": 0.5,
            "title": "No quota row",
        },
    ]
    top_sessions = [
        {
            "start_time": row["start_time"],
            "project": cube["projects"][row["project_idx"]],
            "model": cube["models"][row["model_idx"]]["name"],
            "duration_min": row["duration_min"],
            "tokens": row["tokens"],
            "cost": row["cost"],
            **{k: row[k] for k in ("title", "dispatched", "quota_pct", "quota_name") if k in row},
        }
        for row in session_rows
    ]
    py_html = html_report._render_session_section(
        {
            "top_sessions": top_sessions,
            "dispatch_ledger": {"used_pct": {"claude-code": 50.0, "codex": 49.4}},
        },
        lang,
    )
    py_table = re.search(r'<div class="table-wrap">.*?</div>', py_html, re.S)
    assert py_table
    py_no_quota_html = html_report._render_session_section(
        {"top_sessions": [top_sessions[2]]}, lang
    )
    py_no_quota_table = re.search(r'<div class="table-wrap">.*?</div>', py_no_quota_html, re.S)
    assert py_no_quota_table
    assert html_report._t(lang, "quota_share") not in py_no_quota_table.group(0)

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
function escHtml(s) {{
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}}
function serialize(node) {{
  if (node.tagName === '#text') return escHtml(node._text);
  const attrs = [];
  if (node.className) attrs.push(`class="${{escHtml(node.className)}}"`);
  for (const [k, v] of Object.entries(node.attributes)) {{
    if (k === 'class') continue;
    const isFlag = v === '' && (k === 'data-mask' || k === 'aria-hidden');
    attrs.push(isFlag ? k : `${{k}}="${{escHtml(v)}}"`);
  }}
  const styleEntries = Object.entries(node.style || {{}}).map(([k, v]) => `${{k}}:${{v}}`);
  if (styleEntries.length) attrs.push(`style="${{escHtml(styleEntries.join(';'))}}"`);
  const attrStr = attrs.length ? ' ' + attrs.join(' ') : '';
  const inner = escHtml(node._text || '') + node.children.map(serialize).join('');
  return `<${{node.tagName}}${{attrStr}}>${{inner}}</${{node.tagName}}>`;
}}
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, {json.dumps(session_rows)}, true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
assert.equal(
  serialize(env.sessionSection.querySelector('.table-wrap')),
  {json.dumps(py_table.group(0))}
);
assert.equal(env.sessionSection.querySelector('.session-quota'), null);
// Filter to 2026-12-20 where only the no-quota row exists: quota column must disappear.
window.usageReportFilter.applyBounds({{from: '2026-12-20', to: '2026-12-20'}});
assert.equal(
  serialize(env.sessionSection.querySelector('.table-wrap')),
  {json.dumps(py_no_quota_table.group(0))}
);
// Empty date range renders empty message without .session-quota.
window.usageReportFilter.applyBounds({{from: '2026-12-21', to: '2026-12-21'}});
assert.ok(env.sessionSection.querySelector('.empty'));
assert.equal(env.sessionSection.querySelector('.session-quota'), null);
// Composition inside .report-appendix updates on date filter change.
const comp = env.appendix.querySelector('.composition-section');
assert.equal(comp.hidden, true);
window.usageReportFilter.applyBounds({{from: '2026-12-20', to: '2026-12-22'}});
assert.equal(comp.hidden, false);
assert.equal(comp.querySelectorAll('.composition-item').length, 2);
"""
    path = tmp_path / f"session-parity-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_usual_day_ratios_boundaries_cutoff_and_today_cards(tmp_path: Path) -> None:
    from ui import html_report

    config = json.loads(html_report._share_config_json("en", interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const dates = Array.from({{length: 16}}, (_, i) =>
  new Date(Date.UTC(2026, 4, 1 + i)).toISOString().slice(0, 10)
);
// Active days in prior 14 (05-02..05-15): 3 days * 100 tokens, $1.00 => usual = 100, $1.00.
function makeCube(todayTokens, cacheRead = 0, extraPriorDays = [1, 5, 10]) {{
  const rows = extraPriorDays.map((idx) => [idx, 0, 0, 0, 100, 0, 0, 0, 1.0, 1]);
  if (todayTokens > 0) {{
    rows.push([15, 0, 0, 0, todayTokens - cacheRead, 0, 0, cacheRead, 2.0, 1]);
  }}
  return {{
    today: '2026-05-16',
    dates,
    agents: [{{id: 'claude-code', name: 'Claude Code'}}],
    models: [{{name: 'claude-sonnet', cost_known: true}}],
    projects: ['demo'],
    rows,
  }};
}}

function setupEnv(cube) {{
  const env = makeEnvironment(cube, {{}}, false, [], true);
  Object.assign(shareConfig, {json.dumps(config)});
  const prompt = env.trendSection.querySelector('.prompt');
  const tokBtn = document.createElement('button');
  tokBtn.dataset.dailyMode = 'tokens';
  const costBtn = document.createElement('button');
  costBtn.dataset.dailyMode = 'cost';
  prompt.append(tokBtn, costBtn);
  return run(env);
}}

// 1. Ratio >= 1.15 (exact boundary 1.15 -> rounds to 1.2x over)
let env = setupEnv(makeCube(115, 23));
window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(
  env.narrativeNode.textContent,
  'Today so far is 1.2× a usual day. Most-used model: claude-sonnet.'
);
assert.equal(env.cardsSection.children.length, 2);
assert.deepEqual(env.cardsSection.children.map((c) => c.dataset.card), ['tokens', 'cost']);
assert.equal(env.cardsSection.children[0].querySelector('b').getAttribute('title'), '115');
assert.equal(
  env.cardsSection.children[0].querySelector('i').textContent,
  'usual day: about 100'
);
assert.equal(env.cardsSection.children[1].querySelector('i').textContent, 'usual day: about $1.00');
assert.equal(env.trendSection.querySelectorAll('.daily-avg-line').length, 1);
env.trendSection.querySelectorAll('[data-daily-mode]')
  .find((b) => b.dataset.dailyMode === 'cost').fire('click');
assert.equal(env.trendSection.querySelectorAll('.daily-avg-line').length, 1);

// 2. Ratio just below 1.15 (1.14) and exact 0.85 -> near usual day
for (const tok of [114, 85]) {{
  env = setupEnv(makeCube(tok));
  window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
  assert.equal(
    env.narrativeNode.textContent,
    'Today so far is about a usual day. Most-used model: claude-sonnet.'
  );
}}

// 3. Ratio below 0.85 (0.84) -> under usual day (84%)
env = setupEnv(makeCube(84));
window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(
  env.narrativeNode.textContent,
  'Today so far is 84% of a usual day. Most-used model: claude-sonnet.'
);

// 4. Non-today single day uses MM/DD date label and keeps usual-day line on cards
env = setupEnv({{...makeCube(84), today: '2026-05-20'}});
window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(
  env.narrativeNode.textContent,
  '05/16 is 84% of a usual day. Most-used model: claude-sonnet.'
);
assert.equal(env.cardsSection.children[0].querySelector('i').textContent, 'usual day: about 100');

// 5. Fewer than 3 active days in prior 14 -> no usual day, 2 cards, no avg line
env = setupEnv(makeCube(200, 0, [1, 10]));
window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(env.narrativeNode.textContent, 'Today so far, your most-used model is claude-sonnet.');
assert.equal(env.cardsSection.children.length, 2);
assert.equal(env.trendSection.querySelectorAll('.daily-avg-line').length, 0);
assert.equal(
  env.trendSection.querySelector('.report-subtitle').textContent,
  'Faded bars are the previous 14 days'
);

// 6. Prior 14 days extending before firstTokenDate: no comparison period, background clamped
const shortCube = {{
  today: '2026-05-16',
  dates,
  agents: [{{id: 'claude-code', name: 'Claude Code'}}],
  models: [{{name: 'claude-sonnet', cost_known: true}}],
  projects: ['old-proj', 'brand-new'],
  rows: [
    [12, 0, 0, 0, 100, 0, 0, 0, 1, 1],
    [13, 0, 0, 0, 100, 0, 0, 0, 1, 1],
    [14, 0, 0, 0, 100, 0, 0, 0, 1, 1],
    [15, 0, 0, 1, 200, 0, 0, 0, 2, 1],
  ],
}};
env = setupEnv(shortCube);
const shortSummary = window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(shortSummary.hasPrevious, false);
assert.equal(
  env.insightsSection.querySelector('.insight-note').textContent,
  '2.0× vs. a usual day, mostly brand-new (0 → 200).'
);
assert.equal(env.trendSection.querySelectorAll('.daily-bar.is-context').length, 3);
assert.equal(env.trendSection.querySelectorAll('.daily-bar').length, 4);
"""
    path = tmp_path / "usual-day.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_insights_four_rules_and_day_copy_match_python_and_js(tmp_path: Path, lang: str) -> None:
    from html.parser import HTMLParser

    from ui import html_report

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(28)]
    cube = {
        "today": dates[27],
        "dates": dates,
        "agents": [{"id": "claude-code", "name": "Claude Code"}],
        "models": [
            {"name": "claude-opus", "cost_known": True},
            {"name": "gpt-mini", "cost_known": True},
        ],
        "projects": ["legacy", "client<alpha>&1"],
        "rows": [
            *[[i, 0, 1, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14, 27) if i != 20],
            [20, 0, 0, 1, 2000, 0, 0, 0, 20.0, 1],
            [27, 0, 0, 1, 300, 0, 0, 0, 3.0, 1],
        ],
    }
    model_up_cube = json.loads(json.dumps(cube))
    model_up_cube["rows"] = [
        *[[i, 0, 1, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
        [27, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
    ]
    quiet_cube = json.loads(json.dumps(cube))
    quiet_cube["rows"] = [[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(28)]

    py_multi = html_report._render_insight_surface(
        {
            "cube": cube,
            "date_from": dates[14],
            "date_to": dates[27],
            "summary": {"total_tokens": 3500, "cost_usd": 35.0, "total_days": 14},
            "by_project": [
                {"project": "client<alpha>&1", "tokens": 2300, "pct": 65.7},
                {"project": "legacy", "tokens": 1200, "pct": 34.3},
            ],
            "by_model": [
                {
                    "model": "claude-opus",
                    "tokens": 3500,
                    "pct": 100.0,
                    "top_project": "client<alpha>&1",
                }
            ],
            "daily_trend": [
                {
                    "date": dates[i],
                    "tokens": 2000 if i == 20 else 300 if i == 27 else 100,
                    "cost": 0.0,
                }
                for i in range(14, 28)
            ],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 1400,
                "prev_cost": 14.0,
                "prev_projects": ["legacy"],
                "prev_project_tokens": {"legacy": 1400},
                "prev_model_share": {"gpt-mini": 100.0},
            },
        },
        lang,
    )
    py_day_new = html_report._render_insight_surface(
        {
            "cube": cube,
            "date_from": dates[20],
            "date_to": dates[20],
            "summary": {"total_tokens": 2000, "cost_usd": 20.0, "total_days": 1},
            "by_project": [{"project": "client<alpha>&1", "tokens": 2000, "pct": 100.0}],
            "by_model": [
                {
                    "model": "claude-opus",
                    "tokens": 2000,
                    "pct": 100.0,
                    "top_project": "client<alpha>&1",
                }
            ],
            "daily_trend": [{"date": dates[20], "tokens": 2000, "cost": 20.0}],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 1400,
                "prev_cost": 14.0,
                "prev_projects": ["legacy"],
                "prev_model_share": {"gpt-mini": 57.1, "claude-opus": 42.9},
            },
        },
        lang,
    )
    py_day_model = html_report._render_insight_surface(
        {
            "date_from": dates[27],
            "date_to": dates[27],
            "summary": {"total_tokens": 100, "cost_usd": 1.0, "total_days": 1},
            "by_project": [{"project": "legacy", "tokens": 100, "pct": 100.0}],
            "by_model": [
                {"model": "claude-opus", "tokens": 100, "pct": 100.0, "top_project": "legacy"}
            ],
            "daily_trend": [{"date": dates[27], "tokens": 100, "cost": 1.0}],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 1400,
                "prev_cost": 14.0,
                "prev_projects": ["legacy"],
                "prev_model_share": {"gpt-mini": 100.0},
            },
        },
        lang,
    )
    py_quiet = html_report._render_insight_surface(
        {
            "date_from": dates[14],
            "date_to": dates[27],
            "summary": {"total_tokens": 1400, "cost_usd": 14.0, "total_days": 14},
            "by_project": [{"project": "legacy", "tokens": 1400, "pct": 100.0}],
            "by_model": [
                {"model": "claude-opus", "tokens": 1400, "pct": 100.0, "top_project": "legacy"}
            ],
            "daily_trend": [{"date": dates[i], "tokens": 100, "cost": 1.0} for i in range(14, 28)],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 1400,
                "prev_cost": 14.0,
                "prev_projects": ["legacy"],
                "prev_model_share": {"claude-opus": 100.0},
            },
        },
        lang,
    )

    class InsightExtractor(HTMLParser):
        def __init__(self, source: str) -> None:
            super().__init__()
            self.items: list[tuple[str, str, list[tuple[str, str]]]] = []
            self.cur_cls = ""
            self.cur_text = ""
            self.cur_spans: list[tuple[str, str]] = []
            self.in_span = False
            self.span_mask = ""
            self.span_text = ""
            self.feed(source)

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            d = dict(attrs)
            cls = d.get("class") or ""
            if tag == "div" and cls in ("insight-note", "insight-action"):
                self.cur_cls = cls
                self.cur_text = ""
                self.cur_spans = []
            elif tag == "span" and cls == "insight-project" and self.cur_cls:
                self.in_span = True
                self.span_mask = d.get("data-mask-as") or ""
                self.span_text = ""

        def handle_endtag(self, tag: str) -> None:
            if tag == "span" and self.in_span:
                self.cur_spans.append((self.span_mask, self.span_text))
                self.cur_text += self.span_text
                self.in_span = False
            elif tag == "div" and self.cur_cls:
                self.items.append((self.cur_cls, self.cur_text, self.cur_spans))
                self.cur_cls = ""

        def handle_data(self, data: str) -> None:
            if self.in_span:
                self.span_text += data
            elif self.cur_cls:
                self.cur_text += data

    exp_multi = InsightExtractor(py_multi).items
    exp_day_new = InsightExtractor(py_day_new).items
    exp_day_model = InsightExtractor(py_day_model).items
    exp_quiet = InsightExtractor(py_quiet).items
    assert "<script" not in py_multi
    assert "client&lt;alpha&gt;&amp;1" in py_multi

    # Rule 1 (non-zero base single-day more_top), Rule 2 (single-day more_spread),
    # Rule 3 (past day less_top vs today suppressed), Rule 4 (multi-day 38% less),
    # Rule 5 (0.85..1.15 quiet), Rule 6 (new project == change project -> model fallback),
    # Rule 7 (new model vs integer x% -> y%).
    day_top_nonzero_cube = {
        "today": dates[14],
        "dates": dates[:15],
        "agents": cube["agents"],
        "models": [cube["models"][1]],
        "projects": ["legacy"],
        "rows": [
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            [14, 0, 0, 0, 300, 0, 0, 0, 3.0, 1],
        ],
    }
    py_day_top_nonzero = html_report._render_insight_surface(
        {
            "cube": day_top_nonzero_cube,
            "date_from": dates[14],
            "date_to": dates[14],
            "summary": {"total_tokens": 300, "cost_usd": 3.0, "total_days": 1},
            "by_project": [{"project": "legacy", "tokens": 300, "pct": 100.0}],
            "by_model": [
                {"model": "gpt-mini", "tokens": 300, "pct": 100.0, "top_project": "legacy"}
            ],
            "daily_trend": [{"date": dates[14], "tokens": 300, "cost": 3.0}],
            "comparison": {"period": "custom", "has_prev": False},
        },
        lang,
    )
    spread_cube = {
        "today": dates[14],
        "dates": dates[:15],
        "agents": cube["agents"],
        "models": [cube["models"][1]],
        "projects": ["proj-a", "proj-b", "proj-c"],
        "rows": [
            *[
                row
                for i in range(14)
                for row in (
                    [i, 0, 0, 0, 34, 0, 0, 0, 0.34, 1],
                    [i, 0, 0, 1, 33, 0, 0, 0, 0.33, 1],
                    [i, 0, 0, 2, 33, 0, 0, 0, 0.33, 1],
                )
            ],
            [14, 0, 0, 0, 120, 0, 0, 0, 1.2, 1],
            [14, 0, 0, 1, 120, 0, 0, 0, 1.2, 1],
            [14, 0, 0, 2, 120, 0, 0, 0, 1.2, 1],
        ],
    }
    py_more_spread = html_report._render_insight_surface(
        {
            "cube": spread_cube,
            "date_from": dates[14],
            "date_to": dates[14],
            "summary": {"total_tokens": 360, "cost_usd": 3.6, "total_days": 1},
            "by_project": [
                {"project": "proj-a", "tokens": 120, "pct": 33.3},
                {"project": "proj-b", "tokens": 120, "pct": 33.3},
                {"project": "proj-c", "tokens": 120, "pct": 33.3},
            ],
            "by_model": [
                {"model": "gpt-mini", "tokens": 360, "pct": 100.0, "top_project": "proj-a"}
            ],
            "daily_trend": [{"date": dates[14], "tokens": 360, "cost": 3.6}],
            "comparison": {"period": "custom", "has_prev": False},
        },
        lang,
    )
    less_past_cube = {
        "today": dates[15],
        "dates": dates[:16],
        "agents": cube["agents"],
        "models": [cube["models"][1]],
        "projects": ["alpha", "beta"],
        "rows": [
            *[
                row
                for i in range(14)
                for row in (
                    [i, 0, 0, 0, 900, 0, 0, 0, 9.0, 1],
                    [i, 0, 0, 1, 100, 0, 0, 0, 1.0, 1],
                )
            ],
            [14, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
            [14, 0, 0, 1, 100, 0, 0, 0, 1.0, 1],
        ],
    }
    less_today_cube = {**less_past_cube, "today": dates[14], "dates": dates[:15]}
    less_day_payload: dict[str, Any] = {
        "date_from": dates[14],
        "date_to": dates[14],
        "summary": {"total_tokens": 200, "cost_usd": 2.0, "total_days": 1},
        "by_project": [
            {"project": "alpha", "tokens": 100, "pct": 50.0},
            {"project": "beta", "tokens": 100, "pct": 50.0},
        ],
        "by_model": [{"model": "gpt-mini", "tokens": 200, "pct": 100.0, "top_project": "alpha"}],
        "daily_trend": [{"date": dates[14], "tokens": 200, "cost": 2.0}],
        "comparison": {"period": "custom", "has_prev": False},
    }
    py_less_past = html_report._render_insight_surface(
        {**less_day_payload, "cube": less_past_cube}, lang
    )
    py_less_today = html_report._render_insight_surface(
        {**less_day_payload, "cube": less_today_cube}, lang
    )
    less_multi_cube = {
        "today": dates[27],
        "dates": dates,
        "agents": cube["agents"],
        "models": [cube["models"][1]],
        "projects": ["alpha", "beta"],
        "rows": [
            *[
                row
                for i in range(14)
                for row in (
                    [i, 0, 0, 0, 800, 0, 0, 0, 8.0, 1],
                    [i, 0, 0, 1, 200, 0, 0, 0, 2.0, 1],
                )
            ],
            *[
                row
                for i in range(14, 28)
                for row in (
                    [i, 0, 0, 0, 420, 0, 0, 0, 4.2, 1],
                    [i, 0, 0, 1, 200, 0, 0, 0, 2.0, 1],
                )
            ],
        ],
    }
    py_less_multi = html_report._render_insight_surface(
        {
            "cube": less_multi_cube,
            "date_from": dates[14],
            "date_to": dates[27],
            "summary": {"total_tokens": 8680, "cost_usd": 86.8, "total_days": 14},
            "by_project": [
                {"project": "alpha", "tokens": 5880, "pct": 67.7},
                {"project": "beta", "tokens": 2800, "pct": 32.3},
            ],
            "by_model": [
                {"model": "gpt-mini", "tokens": 8680, "pct": 100.0, "top_project": "alpha"}
            ],
            "daily_trend": [{"date": dates[i], "tokens": 620, "cost": 6.2} for i in range(14, 28)],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 14000,
                "prev_cost": 140.0,
                "prev_projects": ["alpha", "beta"],
                "prev_project_tokens": {"alpha": 11200, "beta": 2800},
                "prev_model_share": {"gpt-mini": 100.0},
            },
        },
        lang,
    )
    quiet_low_cube = {
        **quiet_cube,
        "rows": [
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            *[[i, 0, 0, 0, 85, 0, 0, 0, 0.85, 1] for i in range(14, 28)],
        ],
    }
    quiet_high_cube = {
        **quiet_cube,
        "rows": [
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            *[[i, 0, 0, 0, 114, 0, 0, 0, 1.14, 1] for i in range(14, 28)],
        ],
    }
    multi_new_model_cube = {
        **cube,
        "rows": [
            *[[i, 0, 1, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14, 28)],
        ],
    }
    py_multi_new_model = html_report._render_insight_surface(
        {
            "cube": multi_new_model_cube,
            "date_from": dates[14],
            "date_to": dates[27],
            "summary": {"total_tokens": 1400, "cost_usd": 14.0, "total_days": 14},
            "by_project": [{"project": "legacy", "tokens": 1400, "pct": 100.0}],
            "by_model": [
                {"model": "claude-opus", "tokens": 1400, "pct": 100.0, "top_project": "legacy"}
            ],
            "daily_trend": [{"date": dates[i], "tokens": 100, "cost": 1.0} for i in range(14, 28)],
            "comparison": {
                "period": "custom",
                "has_prev": True,
                "prev_tokens": 1400,
                "prev_cost": 14.0,
                "prev_projects": ["legacy"],
                "prev_project_tokens": {"legacy": 1400},
                "prev_model_share": {"gpt-mini": 100.0},
            },
        },
        lang,
    )

    exp_day_top_nonzero = InsightExtractor(py_day_top_nonzero).items
    exp_more_spread = InsightExtractor(py_more_spread).items
    exp_less_past = InsightExtractor(py_less_past).items
    exp_less_today = InsightExtractor(py_less_today).items
    exp_less_multi = InsightExtractor(py_less_multi).items
    exp_multi_new_model = InsightExtractor(py_multi_new_model).items

    if lang == "zh-TW":
        assert exp_day_new == [
            (
                "insight-note",
                "20.0× 跟平常一天比，主要是 client<alpha>&1：從 0 變成 2.0K。",
                [("Project 1", "client<alpha>&1")],
            ),
            (
                "insight-note",
                "100% 的用量來自 claude-opus，前 14 天是 43%，主要用在 client<alpha>&1。",
                [("Project 1", "client<alpha>&1")],
            ),
        ]
        assert exp_day_top_nonzero == [
            (
                "insight-note",
                "3.0× 跟平常一天比，主要是 legacy：從 100 變成 300。",
                [("Project 1", "legacy")],
            )
        ]
        assert exp_more_spread == [
            ("insight-note", "3.6× 跟平常一天比，好幾個專案都用得比較多。", [])
        ]
        assert exp_less_past == [
            (
                "insight-note",
                "↓80% 跟平常一天比，主要是 alpha：從 900 變成 100。",
                [("Project 1", "alpha")],
            )
        ]
        assert exp_less_today == []
        assert exp_less_multi == [
            (
                "insight-note",
                "↓38% 跟前期比，主要是 alpha：從 11.2K 變成 5.9K。",
                [("Project 1", "alpha")],
            )
        ]
        assert exp_quiet == []
        assert exp_day_model == [
            ("insight-note", "100% 的用量來自 claude-opus，前 14 天沒用過的模型。", [])
        ]
        assert exp_multi_new_model == [
            ("insight-note", "100% 的用量來自 claude-opus，這期新用上的模型。", [])
        ]
    elif lang == "en":
        assert exp_day_new == [
            (
                "insight-note",
                "20.0× vs. a usual day, mostly client<alpha>&1 (0 → 2.0K).",
                [("Project 1", "client<alpha>&1")],
            ),
            (
                "insight-note",
                (
                    "100% of usage came from claude-opus, up from 43% over the previous 14 days, "
                    "mostly on client<alpha>&1."
                ),
                [("Project 1", "client<alpha>&1")],
            ),
        ]
        assert exp_day_top_nonzero == [
            (
                "insight-note",
                "3.0× vs. a usual day, mostly legacy (100 → 300).",
                [("Project 1", "legacy")],
            )
        ]
        assert exp_more_spread == [
            (
                "insight-note",
                "3.6× vs. a usual day, up across several projects.",
                [],
            )
        ]
        assert exp_less_past == [
            (
                "insight-note",
                "↓80% vs. a usual day, mostly alpha (900 → 100).",
                [("Project 1", "alpha")],
            )
        ]
        assert exp_less_today == []
        assert exp_less_multi == [
            (
                "insight-note",
                "↓38% vs. the previous period, mostly alpha (11.2K → 5.9K).",
                [("Project 1", "alpha")],
            )
        ]
        assert exp_quiet == []
        assert exp_day_model == [
            (
                "insight-note",
                "100% of usage came from claude-opus, a model not used in the previous 14 days.",
                [],
            )
        ]
        assert exp_multi_new_model == [
            ("insight-note", "100% of usage came from claude-opus, a new model this period.", [])
        ]

    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
function readInsights(env) {{
  return env.insightsSection.children
    .filter((n) => n.className === 'insight-note' || n.className === 'insight-action')
    .map((n) => [
      n.className,
      n.textContent,
      n.querySelectorAll('.insight-project')
        .map((s) => [s.getAttribute('data-mask-as'), s.textContent]),
    ]);
}}

const cube = {json.dumps(cube)};
let env = makeEnvironment(cube, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[27])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_multi)});

window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[20])}, to: {json.dumps(dates[20])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_day_new)});

// Bounded week/month cube uses cube.prev.projects and cube.prev.model_share via storedPrev
const boundedCube = {{
  today: {json.dumps(dates[27])},
  date_from: {json.dumps(dates[14])},
  dates: {json.dumps(dates[14:])},
  agents: cube.agents,
  models: cube.models,
  projects: cube.projects,
  prev: {{
    period: 'custom',
    tokens: 1400,
    cost: 14.0,
    project_tokens: {{'legacy': 1400}},
    model_share: {{'gpt-mini': 100.0}},
  }},
  rows: cube.rows.filter((r) => r[0] >= 14).map((r) => [r[0] - 14, ...r.slice(1)]),
}};
env = makeEnvironment(boundedCube, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
assert.deepEqual(readInsights(env), {json.dumps(exp_multi)});

env = makeEnvironment({json.dumps(model_up_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[27])}, to: {json.dumps(dates[27])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_day_model)});

env = makeEnvironment({json.dumps(quiet_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[27])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_quiet)});

for (const qCube of [{json.dumps(quiet_low_cube)}, {json.dumps(quiet_high_cube)}]) {{
  env = makeEnvironment(qCube, {{}}, false, [], true);
  Object.assign(shareConfig, {json.dumps(config)});
  run(env);
  window.usageReportFilter.applyBounds(
    {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[27])}}}
  );
  assert.deepEqual(readInsights(env), {json.dumps(exp_quiet)});
}}

env = makeEnvironment({json.dumps(day_top_nonzero_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[14])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_day_top_nonzero)});

env = makeEnvironment({json.dumps(spread_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[14])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_more_spread)});

env = makeEnvironment({json.dumps(less_past_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[14])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_less_past)});

env = makeEnvironment({json.dumps(less_today_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[14])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_less_today)});

env = makeEnvironment({json.dumps(less_multi_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[27])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_less_multi)});

env = makeEnvironment({json.dumps(multi_new_model_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds(
  {{from: {json.dumps(dates[14])}, to: {json.dumps(dates[27])}}}
);
assert.deepEqual(readInsights(env), {json.dumps(exp_multi_new_model)});
"""
    path = tmp_path / f"insights-parity-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_switch_today_and_back_to_all_weekly_threshold_and_blank_tools(tmp_path: Path) -> None:
    from ui import html_report

    config = json.loads(html_report._share_config_json("en", interactive=True))
    # 15 days starting Monday 2026-06-01 -> 2 complete weeks + 1 day in progress (06-15)
    dates = [(date(2026, 6, 1) + timedelta(days=i)).isoformat() for i in range(15)]
    cube = {
        "today": dates[14],
        "dates": dates,
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "codex", "name": "Codex"},
            {"id": "antigravity", "name": "Antigravity"},
        ],
        "models": [{"name": "m1", "cost_known": True}],
        "projects": ["p1"],
        "rows": [
            *[[i, 0, 0, 0, 100, 0, 0, 0, 1.0, 1] for i in range(14)],
            [13, 2, 0, 0, 50, 0, 0, 0, 0.5, 1],
            [14, 1, 0, 0, 200, 0, 0, 0, 2.0, 1],
        ],
    }
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const cube = {json.dumps(cube)};
const env = makeEnvironment(cube, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
const claudeRow = env.tools.querySelectorAll('.tool-row')
  .find((r) => r.dataset.agentId === 'claude-code');
const plan = document.createElement('span');
plan.className = 'sub-plan';
plan.textContent = 'Claude Max';
claudeRow.append(plan);
run(env);

const snapshotState = () => JSON.stringify({{
  period: env.period.textContent,
  narrative: env.narrativeNode.textContent,
  cards: env.cardsSection.children.map((c) => [
    c.dataset.card,
    c.querySelector('b')?.textContent,
    c.querySelector('b')?.getAttribute('title'),
    c.querySelector('i')?.textContent,
  ]),
  insights: env.insightsSection.children.map((n) => n.textContent),
  tools: env.tools.querySelectorAll('.tool-row').map((r) => [
    r.dataset.agentId || '',
    r.querySelector('.sub-agent')?.textContent,
    r.querySelector('.sub-plan')?.textContent || '',
    r.querySelector('.tokens')?.textContent || '',
  ]),
  weeklyCount: env.trendSection.querySelectorAll('.weekly-column').length,
}});

const initial = snapshotState();
assert.equal(env.trendSection.querySelectorAll('.weekly-column').length, 3);

// 1 complete week (06-01..06-10) -> weekly chart hidden
window.usageReportFilter.applyBounds({{from: '2026-06-01', to: '2026-06-10'}});
assert.equal(env.trendSection.querySelectorAll('.weekly-column').length, 0);
assert.equal(env.trendSection.querySelector('.report-subtitle').textContent, 'Daily token usage');

// Switch to today -> 2 cards, no weekly chart, blank tools omitted
env.shortcutButtons.find((b) => b.dataset.range === 'today').fire('click');
assert.equal(env.cardsSection.children.length, 2);
assert.equal(env.trendSection.querySelectorAll('.weekly-column').length, 0);
assert.deepEqual(
  env.tools.querySelectorAll('.tool-row').map((r) => r.querySelector('.sub-agent').textContent),
  ['Codex', 'Claude Code']
);

// Switch back to all -> identical to initial state
env.shortcutButtons.find((b) => b.dataset.range === 'all').fire('click');
assert.equal(snapshotState(), initial);
"""
    path = tmp_path / "roundtrip-and-blank-tools.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


def test_python_tools_body_omits_unused_tools_without_subscription() -> None:
    from analyzer.reporter import AgentReportRow
    from ui import html_report

    agents: list[AgentReportRow] = [
        {
            "id": "codex",
            "name": "Codex",
            "tokens": 200,
            "input_tokens": 200,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 2.0,
            "sessions": 1,
            "messages": 1,
            "pct": 100.0,
        },
        {
            "id": "antigravity",
            "name": "Antigravity",
            "tokens": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_tokens": 0,
            "cache_read_tokens": 0,
            "cost": 0.0,
            "sessions": 0,
            "messages": 0,
            "pct": 0.0,
        },
    ]
    rendered = html_report._tools_body(
        subs=[
            {"agent": "Claude Code", "plan": "Claude Max", "since": None},
            {"agent": "EmptySub", "plan": None, "since": None},
        ],
        agents=agents,
        grouped_models=[],
        lang="en",
    )
    assert "Codex" in rendered
    assert "Claude Code" in rendered
    assert "Antigravity" not in rendered
    assert "EmptySub" not in rendered


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_quota_card_order_and_today_visibility_match_python_and_js(
    tmp_path: Path, lang: str
) -> None:
    from ui import html_report

    cube: dict[str, Any] = {
        "today": "2026-12-22",
        "dates": ["2026-12-20", "2026-12-22"],
        "agents": [{"id": "claude-code", "name": "Claude Code"}],
        "models": [{"name": "claude-sonnet", "cost_known": True}],
        "projects": ["usage"],
        "rows": [
            [0, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
            [1, 0, 0, 0, 200, 0, 0, 0, 2.0, 1],
        ],
    }
    data: dict[str, Any] = {
        "date_from": "2026-12-20",
        "date_to": "2026-12-22",
        "summary": {"total_tokens": 300, "cost_usd": 3.0, "active_days": 2, "total_days": 3},
        "comparison": {"has_prev": False},
        "cube": cube,
        "quota_outlook": [
            {"quota": "Claude", "used_pct": 72.0, "resets_at": "2026-12-26T18:00:00"},
            {"quota": "Gemini", "used_pct": 51.0, "resets_at": "2026-12-28T19:16:00"},
        ],
    }
    cards = html_report._summary_cards(cast(ReportData, data), lang)
    assert [c[0] for c in cards] == ["tokens", "cost", "active", "quota"]
    _, quota_label_text, quota_main, quota_sub, _ = cards[-1]
    if lang == "zh-TW":
        assert (quota_label_text, quota_main, quota_sub) == (
            "本週額度已用",
            "Claude 72%",
            "12/26 18:00 重置",
        )
    elif lang == "en":
        assert (quota_label_text, quota_main, quota_sub) == (
            "Weekly quota used",
            "Claude 72%",
            "Resets 12/26 18:00",
        )

    other_day = dict(data, date_to="2026-12-20")
    assert "quota" not in [
        c[0] for c in html_report._summary_cards(cast(ReportData, other_day), lang)
    ]

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
const quotaCard = new Element('div', 'card');
quotaCard.dataset.card = 'quota';
quotaCard.append(
  new Element('span', '', {json.dumps(quota_label_text)}),
  new Element('b', '', {json.dumps(quota_main)}),
  new Element('i', '', {json.dumps(quota_sub)}),
);
env.cardsSection.append(quotaCard);
env.cards.quota = quotaCard;
Object.assign(shareConfig, {json.dumps(config)});
run(env);

const readCards = () => env.cardsSection.children.map((c) => [
  c.dataset.card,
  c.querySelector('span')?.textContent || '',
  c.querySelector('b')?.textContent || '',
  c.querySelector('i')?.textContent || '',
]);

assert.deepEqual(readCards().map((c) => c[0]), ['tokens', 'cost', 'active', 'quota']);
assert.deepEqual(
  readCards()[3],
  ['quota', {json.dumps(quota_label_text)}, {json.dumps(quota_main)}, {json.dumps(quota_sub)}]
);

window.usageReportFilter.applyBounds({{from: '2026-12-20', to: '2026-12-20'}});
assert.deepEqual(readCards().map((c) => c[0]), ['tokens', 'cost']);

window.usageReportFilter.applyBounds({{from: '2026-12-20', to: '2026-12-22'}});
assert.deepEqual(readCards().map((c) => c[0]), ['tokens', 'cost', 'active', 'quota']);
assert.deepEqual(
  readCards()[3],
  ['quota', {json.dumps(quota_label_text)}, {json.dumps(quota_main)}, {json.dumps(quota_sub)}]
);
"""
    path = tmp_path / f"quota-card-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_project_list_one_percent_cutoff_and_mask_labels_match_python_and_js(
    tmp_path: Path, lang: str
) -> None:
    import csv as csv_module
    import io
    from html.parser import HTMLParser

    from tests.test_report_headings import Texts
    from ui import html_report

    projects = [f"proj-{i:02d}" for i in range(1, 12)]
    dates = ["2026-05-19", "2026-05-20", "2026-05-21", "2026-05-22"]
    cube: dict[str, Any] = {
        "today": "2026-05-22",
        "dates": dates,
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt-test", "cost_known": True}],
        "projects": projects,
        "rows": [
            # 05-19: prior period for 05-22 (proj-11 had 500 tokens).
            [0, 0, 0, 10, 500, 0, 0, 0, 5.0, 1],
            # 05-20: 4th project is 0.9% (9 / 1000) -> merged into Other projects.
            [1, 0, 0, 0, 500, 0, 0, 0, 5.0, 1],
            [1, 0, 0, 1, 300, 0, 0, 0, 3.0, 1],
            [1, 0, 0, 2, 191, 0, 0, 0, 1.91, 1],
            [1, 0, 0, 3, 9, 0, 0, 0, 0.09, 1],
            # 05-21: 3rd project is 0.1% (1 / 1000) -> kept; 4th is 0.1% -> merged.
            [2, 0, 0, 0, 990, 0, 0, 0, 9.9, 1],
            [2, 0, 0, 1, 8, 0, 0, 0, 0.08, 1],
            [2, 0, 0, 2, 1, 0, 0, 0, 0.01, 1],
            [2, 0, 0, 3, 1, 0, 0, 0, 0.01, 1],
            # 05-22: 11 projects; proj-11 is rank 11 (less_top -> data-mask-as="Project").
            *[[3, 0, 0, i, 20, 0, 0, 0, 0.2, 1] for i in range(10)],
            [3, 0, 0, 10, 10, 0, 0, 0, 0.1, 1],
        ],
    }

    def slice_data(
        day: str, prev_tokens: int = 0, prev_proj_tokens: dict[str, int] | None = None
    ) -> dict[str, Any]:
        idx = dates.index(day)
        day_rows = [r for r in cube["rows"] if r[0] == idx]
        total = sum(sum(r[4:8]) for r in day_rows)
        by_proj = sorted(
            [
                {
                    "project": projects[r[3]],
                    "tokens": sum(r[4:8]),
                    "cost": r[8],
                    "cost_known": True,
                    "pct": sum(r[4:8]) / total * 100,
                }
                for r in day_rows
            ],
            key=lambda p: -p["tokens"],
        )
        return {
            "date_from": day,
            "date_to": day,
            "cube": cube,
            "summary": {
                "total_tokens": total,
                "cost_usd": sum(r[8] for r in day_rows),
                "total_days": 1,
            },
            "by_project": by_proj,
            "by_model": [{"model": "gpt-test", "tokens": total, "pct": 100.0}],
            "daily_trend": [{"date": day, "tokens": total, "cost": sum(r[8] for r in day_rows)}],
            "comparison": {
                "period": "custom",
                "has_prev": prev_tokens > 0,
                "prev_tokens": prev_tokens,
                "prev_project_tokens": prev_proj_tokens or {},
                "prev_projects": list(prev_proj_tokens or {}),
                "prev_model_share": {"gpt-test": 100.0} if prev_tokens else {},
            },
        }

    expected_other = html_report._t(lang, "project_others")
    if lang == "zh-TW":
        assert expected_other == "其他專案"
    elif lang == "en":
        assert expected_other == "Other projects"

    py_09 = html_report._render_project_section(slice_data("2026-05-20"), lang)
    py_01 = html_report._render_project_section(slice_data("2026-05-21"), lang)
    assert Texts(py_09, "name").values == ["proj-01", "proj-02", "proj-03", expected_other]
    assert Texts(py_09, "pct").values == ["50.0%", "30.0%", "19.1%", "0.9%"]
    assert Texts(py_01, "name").values == ["proj-01", "proj-02", "proj-03", expected_other]
    assert Texts(py_01, "pct").values == ["99.0%", "0.8%", "0.1%", "0.1%"]

    # CSV still includes proj-04 on 05-20.
    csv_09 = list(
        csv_module.DictReader(
            io.StringIO(html_report._build_csv_data(slice_data("2026-05-20"), lang))
        )
    )
    assert [row["name"] for row in csv_09 if row["type"] == "project"] == [
        "proj-01",
        "proj-02",
        "proj-03",
        "proj-04",
    ]

    # Rank 11 project in insight gets data-mask-as="Project" (not "Project 11").
    rank11_cube = {
        "today": "2026-05-23",
        "dates": ["2026-05-19", "2026-05-20", "2026-05-21", "2026-05-22", "2026-05-23"],
        "agents": cube["agents"],
        "models": cube["models"],
        "projects": projects,
        "rows": [
            [0, 0, 0, 10, 500, 0, 0, 0, 5.0, 1],
            [1, 0, 0, 10, 500, 0, 0, 0, 5.0, 1],
            [2, 0, 0, 10, 500, 0, 0, 0, 5.0, 1],
            *[[3, 0, 0, i, 20, 0, 0, 0, 0.2, 1] for i in range(10)],
            [3, 0, 0, 10, 10, 0, 0, 0, 0.1, 1],
        ],
    }
    py_rank11_data = slice_data("2026-05-22")
    py_rank11_data["cube"] = rank11_cube
    py_rank11 = html_report._render_insight_surface(py_rank11_data, lang)

    class MaskParser(HTMLParser):
        def __init__(self, source: str) -> None:
            super().__init__()
            self.masks: list[tuple[str, str]] = []
            self.cur_mask: str | None = None
            self.cur_text = ""
            self.feed(source)

        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            d = dict(attrs)
            if tag == "span" and d.get("class") == "insight-project":
                self.cur_mask = d.get("data-mask-as") or ""
                self.cur_text = ""

        def handle_endtag(self, tag: str) -> None:
            if tag == "span" and self.cur_mask is not None:
                self.masks.append((self.cur_mask, self.cur_text))
                self.cur_mask = None

        def handle_data(self, data: str) -> None:
            if self.cur_mask is not None:
                self.cur_text += data

    assert MaskParser(py_rank11).masks == [("Project", "proj-11")]

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
let env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);

const readProjects = () => env.projectList.children.map((r) => [
  r.querySelector('.name')?.textContent || '',
  r.querySelector('.pct')?.textContent || '',
]);

window.usageReportFilter.applyBounds({{from: '2026-05-20', to: '2026-05-20'}});
assert.deepEqual(readProjects(), [
  ['proj-01', '50.0%'],
  ['proj-02', '30.0%'],
  ['proj-03', '19.1%'],
  [{json.dumps(expected_other)}, '0.9%'],
]);
assert.equal(window.usageReportFilter.buildCsv(false).includes('proj-04'), true);

window.usageReportFilter.applyBounds({{from: '2026-05-21', to: '2026-05-21'}});
assert.deepEqual(readProjects(), [
  ['proj-01', '99.0%'],
  ['proj-02', '0.8%'],
  ['proj-03', '0.1%'],
  [{json.dumps(expected_other)}, '0.1%'],
]);

env = makeEnvironment({json.dumps(rank11_cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds({{from: '2026-05-22', to: '2026-05-22'}});
assert.deepEqual(
  env.insightsSection.children
    .flatMap((n) => n.querySelectorAll('.insight-project'))
    .map((s) => [s.getAttribute('data-mask-as'), s.textContent]),
  [['Project', 'proj-11']],
);
"""
    path = tmp_path / f"project-cutoff-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_kpi_same_as_prev_within_half_percent_matches_python_and_js(
    tmp_path: Path, lang: str
) -> None:
    from ui import html_report

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(14)]
    cube: dict[str, Any] = {
        "today": dates[-1],
        "dates": dates,
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt-test", "cost_known": True}],
        "projects": ["usage"],
        "rows": [
            [0, 0, 0, 0, 1000, 0, 0, 0, 10.0, 1],
            [7, 0, 0, 0, 1003, 0, 0, 0, 10.03, 1],
        ],
    }
    data: dict[str, Any] = {
        "date_from": dates[7],
        "date_to": dates[13],
        "summary": {"total_tokens": 1003, "cost_usd": 10.03, "active_days": 1, "total_days": 7},
        "comparison": {"has_prev": True, "prev_tokens": 1000, "prev_cost": 10.0},
        "cube": cube,
    }
    expected_same = html_report._t(lang, "kpi_same_as_prev")
    if lang == "zh-TW":
        assert expected_same == "跟前期差不多"
    elif lang == "en":
        assert expected_same == "about the same as the previous period"

    py_cards = {c[0]: c for c in html_report._summary_cards(cast(ReportData, data), lang)}
    expected_tokens = f"{expected_same}\n{html_report._t(lang, 'kpi_average', value='143')}"
    assert py_cards["tokens"][3] == expected_tokens
    assert py_cards["cost"][3] == expected_same

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds({{from: {json.dumps(dates[7])}, to: {json.dumps(dates[13])}}});
assert.equal(env.cards.tokens.querySelector('i').textContent, {json.dumps(expected_tokens)});
assert.equal(env.cards.cost.querySelector('i').textContent, {json.dumps(expected_same)});
"""
    path = tmp_path / f"kpi-same-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_source_note_dates_three_formats_match_python_and_js(tmp_path: Path, lang: str) -> None:
    from ui import html_report

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(16)]
    cube: dict[str, Any] = {
        "today": dates[-1],
        "dates": dates,
        "agents": [{"id": "codex", "name": "Codex"}],
        "models": [{"name": "gpt-test", "cost_known": True}],
        "projects": ["usage"],
        "rows": [
            [0, 0, 0, 0, 100, 0, 0, 0, 1.0, 1],
            [15, 0, 0, 0, 200, 0, 0, 0, 2.0, 1],
        ],
    }

    def py_source(start: str, end: str, kind: str) -> str:
        matching = [r for r in cube["rows"] if start <= dates[r[0]] <= end]
        return html_report._report_heading(
            {
                "cube": cube,
                "date_from": start,
                "date_to": end,
                "summary": {"total_tokens": sum(sum(r[4:8]) for r in matching)},
                "by_agent": [
                    {
                        "id": "codex",
                        "name": "Codex",
                        "tokens": sum(sum(r[4:8]) for r in matching),
                    }
                ],
                "daily_trend": [],
            },
            lang,
            kind,
        )[2]

    py_single_tools = py_source("2026-05-16", "2026-05-16", "tools")
    py_single_trend_bg = py_source("2026-05-16", "2026-05-16", "trend")
    py_multi_tools = py_source("2026-05-01", "2026-05-16", "tools")
    py_multi_trend = py_source("2026-05-01", "2026-05-16", "trend")

    if lang == "zh-TW":
        assert py_single_tools == "資料來源：本機 Codex 使用紀錄 · 2026-05-16"
        assert py_single_trend_bg == "資料來源：本機 Codex 使用紀錄 · 2026-05-02 – 2026-05-16"
        assert py_multi_tools == "資料來源：本機 Codex 使用紀錄 · 2026-05-01 – 2026-05-16"
        assert py_multi_trend == "資料來源：本機 Codex 使用紀錄 · 2026-05-01 – 2026-05-16"
    elif lang == "en":
        assert py_single_tools == "Source: local Codex usage logs · 2026-05-16"
        assert py_single_trend_bg == "Source: local Codex usage logs · 2026-05-02 – 2026-05-16"
        assert py_multi_tools == "Source: local Codex usage logs · 2026-05-01 – 2026-05-16"
        assert py_multi_trend == "Source: local Codex usage logs · 2026-05-01 – 2026-05-16"

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);

window.usageReportFilter.applyBounds({{from: '2026-05-16', to: '2026-05-16'}});
assert.equal(
  env.toolsSection.querySelector('.report-source').textContent,
  {json.dumps(py_single_tools)},
);
assert.equal(
  env.trendSection.querySelector('.report-source').textContent,
  {json.dumps(py_single_trend_bg)},
);

window.usageReportFilter.applyBounds({{from: '2026-05-01', to: '2026-05-16'}});
assert.equal(
  env.toolsSection.querySelector('.report-source').textContent,
  {json.dumps(py_multi_tools)},
);
assert.equal(
  env.trendSection.querySelector('.report-source').textContent,
  {json.dumps(py_multi_trend)},
);
"""
    path = tmp_path / f"source-dates-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
@pytest.mark.parametrize("lang", ["zh-TW", "en", "zh-CN", "ja", "ko"])
def test_daily_chart_cost_mode_formatting_and_tokens_parity(tmp_path: Path, lang: str) -> None:
    from tests.test_report_headings import Texts
    from ui import html_report
    from ui.report_daily_chart import render_daily_chart

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(34)]
    # Claude Code: 33 * $390 + $232.30 = $13,102.30 (max daily cost $390 -> Y-axis top $400).
    # Grok: 1,000 tokens with $0 unpriced cost -> legend shows '—' in cost mode.
    cube: dict[str, Any] = {
        "today": dates[-1],
        "dates": dates,
        "agents": [
            {"id": "claude-code", "name": "Claude Code"},
            {"id": "grok", "name": "Grok"},
        ],
        "models": [
            {"name": "claude-sonnet", "cost_known": True},
            {"name": "unknown", "cost_known": False},
        ],
        "projects": ["usage"],
        "rows": [
            *[[i, 0, 0, 0, 1000, 0, 0, 0, 390.0, 1] for i in range(33)],
            [33, 0, 0, 0, 500, 0, 0, 0, 232.3, 1],
            [0, 1, 1, 0, 1000, 0, 0, 0, 0.0, 1],
        ],
    }
    py_chart = render_daily_chart(
        cube,
        lambda key: html_report._t(lang, key),
        html_report._fmt_tokens,
        html_report._fmt_cost,
        date_from=dates[0],
        date_to=dates[-1],
    )
    assert html_report._fmt_cost(13102.30) == "$13,102.30"
    assert html_report._fmt_cost(None) == "—"

    config = json.loads(html_report._share_config_json(lang, interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
const prompt = env.trendSection.querySelector('.prompt');
const tokBtn = document.createElement('button');
tokBtn.dataset.dailyMode = 'tokens';
const costBtn = document.createElement('button');
costBtn.dataset.dailyMode = 'cost';
prompt.append(tokBtn, costBtn);
Object.assign(shareConfig, {json.dumps(config)});
run(env);

// Tokens mode matches Python output.
assert.deepEqual(
  env.trendSection.querySelectorAll('.daily-y-label').map((n) => n.textContent),
  {json.dumps(Texts(py_chart, "daily-y-label").values)}
);
assert.deepEqual(
  env.trendSection.querySelectorAll('.daily-peak-label').map((n) => n.textContent),
  {json.dumps(Texts(py_chart, "daily-peak-label").values)}
);
assert.deepEqual(
  env.trendSection.querySelectorAll('.daily-legend-item').map((n) =>
    n.querySelectorAll('span,b').map((c) => c.textContent)
  ),
  [['Claude Code', '33.5K'], ['Grok', '1.0K']]
);

// Cost mode: integer dollar ticks ($400), comma-separated legend ($13,102.30), unpriced tool '—'.
costBtn.fire('click');
assert.deepEqual(
  env.trendSection.querySelectorAll('.daily-y-label').map((n) => n.textContent),
  ['$400', '$300', '$200', '$100', '$0']
);
assert.deepEqual(
  env.trendSection.querySelectorAll('.daily-legend-item').map((n) =>
    n.querySelectorAll('span,b').map((c) => c.textContent)
  ),
  [['Claude Code', '$13,102.30'], ['Grok', '—']]
);
"""
    path = tmp_path / f"daily-cost-{lang}.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_averages_start_at_the_first_recorded_day_in_python_and_js(tmp_path: Path) -> None:
    """Activity-only days before the first token record must not drag the averages down."""
    from ui import html_report

    dates = [(date(2026, 5, 1) + timedelta(days=i)).isoformat() for i in range(20)]
    rows = [[i, 0, 0, 1, 100, 0, 0, 0, 1.0, 1] for i in range(10, 19)]
    rows += [[19, 0, 0, 1, 250, 0, 0, 0, 1.0, 1], [19, 0, 0, 0, 750, 0, 0, 0, 1.0, 1]]
    cube = {
        "today": dates[-1],
        "claude_activity_dates": dates[:10],
        "dates": dates,
        "agents": [{"id": "claude-code", "name": "Claude Code"}],
        "models": [{"name": "claude-opus", "cost_known": True}],
        "projects": ["burst", "steady"],
        "rows": rows,
    }
    data: Any = {
        "cube": cube,
        "date_from": dates[0],
        "date_to": dates[-1],
        "summary": {"total_tokens": 1900, "total_days": 20, "messages": 11},
        "by_project": [
            {"project": "steady", "tokens": 1150, "pct": 60.5},
            {"project": "burst", "tokens": 750, "pct": 39.5},
        ],
        "by_model": [{"model": "claude-opus", "tokens": 1900, "pct": 100.0}],
        "daily_trend": [
            {"date": day, "tokens": 0 if i < 10 else 1000 if i == 19 else 100, "cost": 0.0}
            for i, day in enumerate(dates)
        ],
        "comparison": {"period": "all", "has_prev": False},
    }
    narrative = "Your most-used model was claude-opus, at 100% of usage."
    average = "190 a day on average"
    insight = "5.3× the daily average on 2026-05-20, at 1.0K tokens, with 75% from burst."
    assert html_report._narrative(data, "en", False) == narrative
    data["summary"] |= {"cost_usd": 11.0, "active_days": 20}
    assert html_report._summary_cards(data, "en")[0][3] == average
    surface = html_report._render_insight_surface(data, "en")
    assert insight in re.sub(r"<[^>]+>", "", surface)
    trend = html_report._render_trend_section(data, "en", date.fromisoformat(dates[-1]))
    assert 'top:96.11%">05-11</span>' in trend
    assert '">05-01</span>' not in trend

    config = json.loads(html_report._share_config_json("en", interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const env = makeEnvironment({json.dumps(cube)}, {{}}, false, [], true);
Object.assign(shareConfig, {json.dumps(config)});
run(env);
window.usageReportFilter.applyBounds({{from: {json.dumps(dates[0])}, to: {json.dumps(dates[-1])}}});
assert.equal(env.narrativeNode.textContent, {json.dumps(narrative)});
assert.equal(env.cardsSection.children[0].querySelector('i').textContent, {json.dumps(average)});
const notes = env.insightsSection.children.filter((n) => n.className === 'insight-note');
assert.deepEqual(notes.map((n) => n.textContent), [{json.dumps(insight)}]);
const days = env.trendSection.querySelectorAll('.daily-x-label').map((n) => n.textContent);
assert.deepEqual(days, ['05-11', '05-20']);
"""
    path = tmp_path / "recorded-days.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


@pytest.mark.skipif(NODE is None, reason="Node.js is unavailable")
def test_worth_noting_rules_match_in_python_and_js(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Usual-week baseline, two leading projects, recent trend, quota note, and hiding."""
    from analyzer import reporter
    from ui import html_report

    start = date(2026, 3, 1)
    dates = [(start + timedelta(days=i)).isoformat() for i in range(70)]

    def make(weekly: dict[str, list[int]]) -> dict[str, Any]:
        names = list(weekly)
        return {
            "today": dates[-1],
            "dates": dates,
            "agents": [{"id": "codex", "name": "Codex"}],
            "models": [{"name": "gpt-test", "cost_known": True}],
            "projects": names,
            "rows": [
                [day, 0, 0, index, weekly[name][day // 7], 0, 0, 0, 1.0, 1]
                for day in range(70)
                for index, name in enumerate(names)
                if weekly[name][day // 7]
            ],
        }

    # The week right before is a spike; against the four-week average this week is lower.
    dip = make(
        {
            "alpha": [100] * 9 + [40],
            "beta": [100] * 9 + [45],
            "gamma": [100] * 9 + [70],
            "delta": [100] * 9 + [75],
        }
    )
    steady = make({"alpha": [100] * 10})
    rising = make({"alpha": [100] * 6 + [300] * 4})
    outlook = [
        {
            "quota": "Codex",
            "used_pct": 56.0,
            "resets_at": "2026-05-14T08:49:00",
            "runs_out_at": "2026-05-11T22:00:00",
        },
        {"quota": "Claude", "used_pct": 45.0, "resets_at": "2026-05-13", "runs_out_at": None},
    ]
    run_out = "05/11 is about when Codex runs out at this week's pace. It resets 05/14 08:49."
    ledger = {
        "rows": [
            {
                "title": "Big talk",
                "claude_pct": 6.0,
                "codex_pct": 19.4,
                "agy_groups": {"GEMINI MODELS": 7.0},
            }
        ]
    }

    def python_notes(
        cube: dict[str, Any], first: int, *, with_ledger: bool = True
    ) -> tuple[bool, list[str]]:
        by_day: dict[str, int] = {day: 0 for day in dates[first:]}
        by_project: dict[str, int] = {}
        for row in cube["rows"]:
            if row[0] >= first:
                by_day[dates[row[0]]] += row[4]
                name = cube["projects"][row[3]]
                by_project[name] = by_project.get(name, 0) + row[4]
        total = sum(by_project.values())
        entries = [
            UsageEntry(
                datetime.fromisoformat(dates[row[0]]).replace(tzinfo=UTC),
                "s",
                "",
                "",
                "gpt-test",
                row[4],
                0,
                0,
                0,
                1.0,
                cube["projects"][row[3]],
                "codex",
            )
            for row in cube["rows"]
        ]
        entry_dates = {id(entry): entry.timestamp.date() for entry in entries}
        comparison = reporter._build_comparison(
            entries,
            entry_dates,
            "last7" if first == 63 else "all",
            date.fromisoformat(dates[first]),
            date.fromisoformat(dates[-1]),
            start,
        )
        data: dict[str, Any] = {
            "cube": cube,
            "date_from": dates[first],
            "date_to": dates[-1],
            "summary": {"total_tokens": total, "total_days": 70 - first},
            "by_project": [
                {"project": name, "tokens": tokens, "pct": tokens / total * 100}
                for name, tokens in by_project.items()
            ],
            "by_model": [{"model": "gpt-test", "tokens": total, "pct": 100.0}],
            "daily_trend": [{"date": day, "tokens": n, "cost": 0.0} for day, n in by_day.items()],
            "comparison": comparison,
            "dispatch_ledger": ledger if with_ledger else {},
            "quota_outlook": outlook if with_ledger else [],
        }
        surface = html_report._render_insight_surface(data, "en")
        notes = re.findall(r'<div class="insight-note[^>]*>(.*?)</div>', surface)
        return "<section hidden " in surface, [
            unescape(re.sub(r"<[^>]+>", "", note)) for note in notes
        ]

    quota = (
        "19% of the weekly Codex quota went to the conversation “Big talk”, "
        "including work it dispatched."
    )
    assert python_notes(dip, 63) == (
        False,
        [
            run_out,
            quota,
            "↓43% vs. the average of the previous 4 weeks, mostly less use in alpha and beta.",
        ],
    )
    # Four steady weeks are not worth a line, and neither is the single highest day.
    assert python_notes(steady, 0) == (False, [run_out, quota])
    assert python_notes(rising, 0) == (
        False,
        [
            run_out,
            quota,
            "3.0× for the last 4 weeks vs. the 4 before, now averaging 2.1K tokens a week.",
        ],
    )
    assert python_notes(steady, 63, with_ledger=False) == (True, [])

    config = json.loads(html_report._share_config_json("en", interactive=True))
    prefix = NODE_HARNESS.split("\nglobal.document = {querySelector: () => null", 1)[0]
    script = prefix.replace("__REPORT_DAILY_CHART_JS__", json.dumps(REPORT_DAILY_CHART_JS)).replace(
        "__REPORT_FILTER_JS__", json.dumps(REPORT_FILTER_JS)
    )
    script += f"""
const dates = {json.dumps(dates)};
function read(cube, first, last, withQuota) {{
  const env = makeEnvironment(cube, {{}}, false, [], true);
  Object.assign(shareConfig, {json.dumps(config)});
  if (withQuota) {{
    [{json.dumps(run_out)}, {json.dumps(quota)}].forEach((text, index) => {{
      const note = new Element('div', 'insight-note insight-quota');
      note.textContent = text;
      if (index === 0) note.setAttribute('data-any-range', '');
      env.insightsSection.append(note);
    }});
  }}
  run(env);
  const seen = (range) => {{
    window.usageReportFilter.applyBounds({{from: dates[range[0]], to: dates[range[1]]}});
    return [Boolean(env.insightsSection.hidden), env.insightsSection.children
      .filter((n) => n.className.includes('insight-note') && !n.hidden).map((n) => n.textContent)];
  }};
  const today = seen([69, 69])[1];
  assert.equal(today.includes({json.dumps(run_out)}), withQuota);
  assert.equal(today.includes({json.dumps(quota)}), false);
  return seen([first, last]);
}}
assert.deepEqual(read({json.dumps(dip)}, 63, 69, true), {json.dumps(python_notes(dip, 63))});
assert.deepEqual(read({json.dumps(steady)}, 0, 69, true), {json.dumps(python_notes(steady, 0))});
assert.deepEqual(read({json.dumps(rising)}, 0, 69, true), {json.dumps(python_notes(rising, 0))});
assert.deepEqual(read({json.dumps(steady)}, 63, 69, false), [true, []]);
// The quota notes are about this week, so a range in the past leaves them out.
assert.deepEqual(read({json.dumps(steady)}, 50, 56, true), [true, []]);
"""
    path = tmp_path / "worth-noting.cjs"
    path.write_text(script, encoding="utf-8")
    subprocess.run([NODE or "node", str(path)], check=True, capture_output=True, text=True)


def test_quota_note_needs_a_titled_conversation_with_a_real_share() -> None:
    from ui.report_ledger import render_quota_notes

    def note(title: str, pct: float, date_from: str = "2026-12-16") -> tuple[str, int]:
        row: dict[str, Any] = {
            "title": title,
            "claude_pct": None,
            "codex_pct": pct,
            "agy_groups": {},
        }
        return render_quota_notes(
            {
                "cube": {"today": "2026-12-22"},
                "date_from": date_from,
                "date_to": "2026-12-22",
                "dispatch_ledger": {"rows": [row]},
            },
            "en",
        )

    assert note("<b>Talk</b>", 9.9) == ("", 0)
    assert note("", 40.0) == ("", 0)
    html, visible = note("<b>Talk</b>", 40.0)
    assert visible and "<span data-mask>&lt;b&gt;Talk&lt;/b&gt;</span>" in html
    html, visible = note("Talk", 40.0, "2026-12-22")
    assert not visible and " hidden>" in html
