# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""The report's opening line and the two weekly-quota sections, which follow the date buttons.

The sections are drawn only in the browser: every report that has quota data also has the
date buttons, so a second Python renderer would never be seen.
"""

from __future__ import annotations

import html
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from usage_common.i18n import _t

from .report_charts import format_percent, is_unattributed, script_json

_CONFIG_KEYS = {
    "quota_week_section": (),
    "quota_range_section": ("when",),
    "quota_used_section": (),
    "quota_conv_section": ("when",),
    "quota_when_week": (),
    "quota_when_today": (),
    "quota_when_dates": ("dates",),
    "quota_week_note": (),
    "quota_past_note": (),
    "quota_before_today": (),
    "quota_other_days": (),
    "quota_before_reset": ("quota", "time"),
    "quota_projects_note": (),
    "quota_conv_note": (),
    "quota_conv_more": ("count",),
    "quota_resets": ("time",),
    "quota_col_today": (),
    "quota_col_range": (),
    "quota_col_week": (),
    "quota_col_work": (),
    "quota_col_project": (),
    "quota_col_date": (),
    "quota_col_sent": (),
    "quota_col_also": (),
    "quota_col_main": (),
    "quota_col_spent": (),
    "quota_sent": ("count",),
    "quota_join": (),
    "chart_other": (),
    "mask_work": ("n",),
    "unattributed_projects": (),
}


def _label(lang: str, key: str, **kwargs: object) -> str:
    return _t(lang, f"report_{key}", **kwargs)


def quota_config(lang: str) -> dict[str, str]:
    return {
        key: _label(lang, key, **{name: "{" + name + "}" for name in names})
        for key, names in _CONFIG_KEYS.items()
    }


def render_quota_lead(data: Mapping[str, Any], lang: str) -> str:
    """Say how much of the fullest weekly quota is gone, when it resets, and who used it."""
    quotas = data.get("weekly_quotas")
    if not isinstance(quotas, list) or not quotas:
        return ""
    top = quotas[0]
    pct = format_percent(float(top["used_pct"]), 0).removesuffix("%")
    if pct == "0":
        return ""
    resets = datetime.fromisoformat(top["resets_at"]).astimezone()
    split = next(
        (item for item in data.get("quota_projects") or [] if item["quota"] == top["quota"]), None
    )
    project = str(split["projects"][0]["project"]) if split and split["projects"] else ""
    known = bool(project) and not is_unattributed(project)
    # Escape the translated template before inserting masked project markup.
    text = html.escape(
        _label(
            lang,
            "quota_lead_project" if known else "quota_lead",
            quota=top["quota"],
            pct=pct,
            time=f"{resets:%m/%d %H:%M}",
            project="{project}",
        )
    ).replace("{project}", f'<span data-mask="project">{html.escape(project)}</span>')
    return f'<p class="quota-lead">{text}</p>'


def render_quota_sections(data: Mapping[str, Any]) -> str:
    usage = data.get("quota_usage")
    if not isinstance(usage, Mapping) or not usage.get("quotas") or "cube" not in data:
        return ""
    return "".join(
        f'  <section class="section quota-section" data-quota-section="{name}">'
        '<div class="prompt"></div><div class="rule" aria-hidden="true">'
        "────────────────────────────────────────────────────────</div>"
        "<div data-quota-body></div></section>\n"
        for name in ("projects", "conversations")
    )


def quota_data_node(data: Mapping[str, Any]) -> str:
    usage = data.get("quota_usage")
    if not isinstance(usage, Mapping) or not usage.get("quotas"):
        return ""
    payload = script_json(usage)
    return f'<script type="application/json" id="usage-quota-data">{payload}</script>\n'


REPORT_QUOTA_JS = r"""(() => {
  const node = document.querySelector('#usage-quota-data');
  if (!node) return;
  let usage;
  try { usage = JSON.parse(node.textContent); } catch (_) { return; }
  const text = shareConfig.quota || {};
  const PROJECTS = 3;
  const CONVERSATIONS = 7;
  const LISTED = 10;
  // Anything smaller would print as "<1%".
  const MIN_SHOWN_PCT = 0.95;

  function el(tag, className, ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }

  function dot(color, className = '') {
    const item = el('i', className);
    item.style.background = color;
    return item;
  }

  function percent(value) {
    if (value <= 0) return '–';
    return value < MIN_SHOWN_PCT ? '<1%' : `${Math.round(value)}%`;
  }

  function dayText(value) { return value.slice(5).replace('-', '/'); }

  function resetText(value) {
    const [day, time] = value.split(' ');
    const weekday = new Date(`${day}T00:00:00Z`)
      .toLocaleDateString(document.documentElement.lang, {weekday: 'short', timeZone: 'UTC'});
    return String(text.quota_resets).replace('{time}', `${dayText(day)} ${weekday} ${time}`);
  }

  function add(map, key, value) { map.set(key, (map.get(key) || 0) + value); }

  function sorted(map) {
    return Array.from(map.entries()).sort((left, right) => right[1] - left[1] || left[0] - right[0]);
  }

  function projectName(index) {
    const {cube} = window.usageReportFilter;
    const name = String(cube.projects[index] ?? '');
    return !name || name === 'unknown' ? null : name;
  }

  // Shared copies replace this name with the project's number.
  function projectLabel(index) {
    const name = projectName(index);
    if (name === null) return text.unattributed_projects;
    const span = el('span', '', name);
    span.setAttribute('data-mask', 'project');
    return span;
  }

  function projectColor(index) {
    const slot = projectName(index) === null
      ? 0 : (window.usageReportFilter.cube.project_slots || [])[index];
    return slot ? `var(--project-${slot})` : 'var(--color-other)';
  }

  function collect(bounds) {
    const quotas = usage.quotas.map((quota) => ({
      ...quota, before: 0, after: 0, spent: 0, projects: new Map(), recorded: false,
    }));
    const conversations = new Map();
    usage.rows.forEach(([day, sessionIndex, index, pct]) => {
      const quota = quotas[index];
      quota.recorded = true;
      if (day < bounds.from) { quota.before += pct; return; }
      if (day > bounds.to) { quota.after += pct; return; }
      const [conversation, project, dispatched] = usage.sessions[sessionIndex];
      quota.spent += pct;
      add(quota.projects, project, pct);
      if (!conversations.has(conversation)) {
        conversations.set(conversation, {
          ...usage.conversations[conversation], index: conversation, shares: new Map(), sent: new Set(),
        });
      }
      const item = conversations.get(conversation);
      add(item.shares, index, pct);
      if (dispatched) item.sent.add(sessionIndex);
    });
    quotas.forEach((quota) => {
      const ranked = sorted(quota.projects);
      // A day that used under 1% still names its projects.
      const smallest = Math.min(0.5, quota.spent * 0.2);
      const named = ranked.filter(([project, pct]) => projectName(project) !== null && pct >= smallest)
        .slice(0, PROJECTS);
      quota.parts = named.map(([project, pct]) => ({project, pct, color: projectColor(project)}));
      const rest = quota.spent - named.reduce((sum, [, pct]) => sum + pct, 0);
      if (rest > 0.05) quota.parts.push({project: null, pct: rest, color: 'var(--quota-other)'});
      roundParts(quota);
    });
    const largest = (item) => Math.max(...item.shares.values());
    return {
      quotas,
      conversations: Array.from(conversations.values())
        .sort((left, right) => largest(right) - largest(left) || left.index - right.index),
    };
  }

  // Whole numbers that add up to the total shown beside them.
  function roundParts(quota) {
    quota.parts.forEach((part) => { part.shown = Math.floor(part.pct); });
    const total = quota.spent < MIN_SHOWN_PCT ? 0 : Math.round(quota.spent);
    const left = total - quota.parts.reduce((sum, part) => sum + part.shown, 0);
    [...quota.parts].sort((a, b) => (b.pct - b.shown) - (a.pct - a.shown)).slice(0, Math.max(left, 0))
      .forEach((part) => { part.shown += 1; });
  }

  function spentText(quota) {
    return `${quota.spent >= MIN_SHOWN_PCT ? '+' : ''}${percent(quota.spent)}`;
  }

  function describe(summary, data) {
    const {bounds} = summary;
    const {today} = window.usageReportFilter.cube;
    const hasUse = data.conversations.length > 0;
    // A range that reaches back past every reset holds all of this week's quota.
    const wholeWeek = hasUse && bounds.to >= today
      && usage.quotas.every((quota) => bounds.from <= quota.started.slice(0, 10));
    const dates = bounds.from === bounds.to
      ? dayText(bounds.from) : `${dayText(bounds.from)}–${dayText(bounds.to)}`;
    return {
      hasUse,
      wholeWeek,
      singleDay: bounds.from === bounds.to,
      toToday: bounds.to >= today,
      when: wholeWeek ? text.quota_when_week : summary.isToday ? text.quota_when_today
        : String(text.quota_when_dates).replace('{dates}', dates),
      column: summary.isToday ? text.quota_col_today : text.quota_col_range,
      notes: !hasUse || wholeWeek ? [] : usage.quotas
        .filter((quota) => bounds.from <= quota.started.slice(0, 10))
        .map((quota) => String(text.quota_before_reset)
          .replace('{quota}', quota.name)
          .replace('{time}', `${dayText(quota.started.slice(0, 10))} ${quota.started.slice(11)}`)),
    };
  }

  function quotaBar(quota) {
    const bar = el('div', 'quota-bar');
    bar.setAttribute('aria-hidden', 'true');
    // Quota used on another computer has a total but no days or projects to split it by.
    const pieces = !quota.recorded ? [[quota.used_pct, 'var(--quota-other)']]
      : [[quota.before, 'var(--quota-past)'], ...quota.parts.map((part) => [part.pct, part.color]),
        [quota.after, 'var(--quota-past)']];
    pieces.forEach(([pct, color]) => {
      if (pct <= 0.05) return;
      const item = dot(color);
      item.style.width = `${Math.min(pct, 100).toFixed(2)}%`;
      bar.append(item);
    });
    return bar;
  }

  function quotaLegend(quota, label = projectLabel) {
    const counted = quota.parts.filter((part) => part.shown > 0);
    const visible = counted.length ? counted : quota.parts.filter((part) => part.project !== null);
    return el('div', 'quota-legend', ...visible.map((part) => el('span', '', dot(part.color),
        part.project === null ? text.chart_other : label(part.project), ' ',
        el('b', '', part.shown ? `${part.shown}%` : '<1%'))));
  }

  function drawQuotas(data, range) {
    const split = range.hasUse && !range.wholeWeek;
    const table = el('div', split ? 'quota-table' : 'quota-table is-week',
      el('div', 'table-head', el('span'), el('span'),
        ...(split ? [el('span', 'num', range.column)] : []), el('span', 'num', text.quota_col_week)));
    data.quotas.forEach((quota) => {
      table.append(el('div', 'quota-row',
        el('div', 'quota-name', el('b', '', quota.name), el('small', '', resetText(quota.resets))),
        el('div', 'quota-lane', quotaBar(quota), quotaLegend(quota)),
        ...(split ? [el('span', 'num quota-spent', spentText(quota))] : []),
        el('span', 'num quota-used', `${Math.round(quota.used_pct)}%`)));
    });
    const notes = [...range.notes, ...(range.hasUse ? [text.quota_projects_note] : [])];
    return notes.length ? [table, el('p', 'table-note', notes.join(' '))] : [table];
  }

  function drawConversation(item, position, singleDay) {
    const [[main, spent], ...others] = sorted(item.shares);
    const project = projectLabel(item.project_idx);
    const title = el('span', '', item.title || projectLabel(item.project_idx));
    if (item.title) {
      title.setAttribute('data-mask-as', String(text.mask_work).replace('{n}', String(position + 1)));
      title.title = item.title;
    }
    const also = others.filter(([, pct]) => pct >= MIN_SHOWN_PCT)
      .map(([index, pct]) => `${usage.quotas[index].name} ${percent(pct)}`.replaceAll(' ', '\u00a0')).join(text.quota_join);
    return el('div', 'work-row',
      el('span', 'work-title', dot(projectColor(item.project_idx)), title),
      el('span', 'work-project', project),
      ...(singleDay ? [] : [el('span', 'num work-date', item.date)]),
      el('span', 'num work-sent', item.sent.size ? String(text.quota_sent).replace('{count}', String(item.sent.size)) : ''),
      el('span', 'num work-also', also),
      el('span', 'num work-main', usage.quotas[main].name),
      el('span', 'num work-spent', percent(spent)));
  }

  function drawConversations(data, range) {
    const listed = data.conversations.slice(0, LISTED)
      .map((item, index) => drawConversation(item, index, range.singleDay));
    const table = el('div', range.singleDay ? 'work-table' : 'work-table has-dates',
      el('div', 'table-head',
        el('span', '', text.quota_col_work), el('span', '', text.quota_col_project),
        ...(range.singleDay ? [] : [el('span', 'num', text.quota_col_date)]),
        el('span', 'num head-sent', text.quota_col_sent), el('span', 'num head-also', text.quota_col_also),
        el('span', 'num', text.quota_col_main), el('span', 'num', text.quota_col_spent)),
      ...listed.slice(0, CONVERSATIONS));
    const more = listed.slice(CONVERSATIONS);
    if (more.length) {
      table.append(el('details', 'show-more',
        el('summary', '', String(text.quota_conv_more).replace('{count}', String(more.length))), ...more));
    }
    return [table];
  }

  function rebuild(summary) {
    const data = collect(summary.bounds);
    const range = describe(summary, data);
    const legend = [dot('var(--quota-past)'), range.toToday && summary.isToday
      ? text.quota_before_today : text.quota_other_days, dot('', 'is-range'), range.column];
    const heading = !range.hasUse ? text.quota_used_section : range.wholeWeek ? text.quota_week_section
      : String(text.quota_range_section).replace('{when}', range.when).replace(/([，、]) /, '$1');
    const aside = !range.hasUse ? [text.quota_past_note] : range.wholeWeek ? [text.quota_week_note] : legend;
    [['projects', heading, aside, drawQuotas],
      ['conversations', String(text.quota_conv_section).replace('{when}', range.when),
        [text.quota_conv_note], drawConversations]].forEach(([name, title, note, draw]) => {
      const section = document.querySelector(`[data-quota-section="${name}"]`);
      if (!section) return;
      section.hidden = !range.hasUse && name === 'conversations';
      section.querySelector('.prompt').replaceChildren(
        el('span', 'prompt-title', title), el('span', 'prompt-aside', ...note));
      section.querySelector('[data-quota-body]').replaceChildren(
        ...(section.hidden ? [] : draw(data, range)));
    });
    window.usageReportQuota.current = {...data, range};
  }

  window.usageReportQuota = {rebuild, quotaBar, quotaLegend, roundParts, spentText, percent, projectName, projectColor, sorted, dot, el, current: null};
})();
"""
