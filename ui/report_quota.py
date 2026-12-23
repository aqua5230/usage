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
import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from usage_common.i18n import _t

from .report_charts import format_percent, is_unattributed
from .report_colors import TOOL_COLORS_JS

_CONFIG_KEYS = {
    "quota_used": ("pct",),
    "quota_approx": ("value",),
    "quota_projects_section": ("when",),
    "quota_projects_lead": ("project", "count"),
    "quota_projects_note": (),
    "quota_conv_section": ("when",),
    "quota_conv_lead": ("title", "quota", "pct"),
    "quota_conv_dispatched": ("count",),
    "quota_conv_also": ("quotas",),
    "quota_conv_join": (),
    "quota_conv_more": ("count",),
    "quota_conv_rest": ("rest",),
    "quota_conv_note": (),
    "quota_when_week": (),
    "quota_when_today": (),
    "quota_when_dates": ("dates",),
    "quota_before_reset": ("quota", "time"),
    "quota_week_note": (),
    "quota_none": (),
    "chart_other": (),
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
    ).replace("{project}", f"<span data-mask>{html.escape(project)}</span>")
    return f'<p class="quota-lead">{text}</p>'


def render_quota_sections(data: Mapping[str, Any]) -> str:
    usage = data.get("quota_usage")
    if not isinstance(usage, Mapping) or not usage.get("rows") or "cube" not in data:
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
    if not isinstance(usage, Mapping) or not usage.get("rows"):
        return ""
    payload = json.dumps(usage, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f'<script type="application/json" id="usage-quota-data">{payload}</script>\n'


REPORT_QUOTA_JS = r"""(() => {
  const node = document.querySelector('#usage-quota-data');
  if (!node) return;
  let usage;
  try { usage = JSON.parse(node.textContent); } catch (_) { return; }
  const text = shareConfig.quota || {};
  const agentColors = /* TOOL_COLORS */;
  const PROJECTS = 3;
  const CONVERSATIONS = 5;
  const LISTED = 10;
  const MIN_OTHER_PCT = 1;

  function el(tag, className, ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }

  function masked(value) {
    const span = el('span', '', value);
    span.setAttribute('data-mask', '');
    return span;
  }

  // Fill a translated template, letting some values be nodes so shared copies can hide names.
  function fill(template, values) {
    return String(template || '').split(/(\{\w+\})/).filter(Boolean).map((part) => {
      const key = part.startsWith('{') ? part.slice(1, -1) : '';
      return Object.prototype.hasOwnProperty.call(values, key) ? values[key] : part;
    });
  }

  function approx(value) {
    if (value > 0 && value < 0.1) return '<0.1%';
    const digits = value < 0.95 ? 1 : 0;
    const factor = 10 ** digits;
    return String(text.quota_approx).replace('{value}', String(Math.round(value * factor) / factor));
  }

  function dayText(value) { return value.slice(5).replace('-', '/'); }

  function add(map, key, value) { map.set(key, (map.get(key) || 0) + value); }

  function projectName(index) {
    const {cube} = window.usageReportFilter;
    const name = String(cube.projects[index] ?? '');
    return !name || name === 'unknown' ? null : name;
  }

  function projectLabel(index) {
    const name = projectName(index);
    return name === null ? text.unattributed_projects : masked(name);
  }

  function projectColor(index) {
    const slot = projectName(index) === null
      ? 0 : (window.usageReportFilter.cube.project_slots || [])[index];
    return slot ? `var(--project-${slot})` : 'var(--color-other)';
  }

  function bar(parts) {
    const box = el('div', 'quota-split-bar');
    box.setAttribute('aria-hidden', 'true');
    parts.forEach(([pct, color]) => {
      const item = el('i');
      item.style.width = `${Math.min(pct, 100).toFixed(2)}%`;
      item.style.background = color;
      box.append(item);
    });
    return box;
  }

  function join(items, separator) {
    return items.flatMap((item, index) => (index ? [separator, item] : [item]));
  }

  function notes(lines) {
    const box = el('p', 'pricing-hint');
    lines.forEach((line, index) => box.append(...(index ? [el('br'), line] : [line])));
    return box;
  }

  function collect(bounds) {
    const totals = new Map();
    const projects = new Map();
    const conversations = new Map();
    usage.rows.forEach(([day, sessionIndex, quota, pct]) => {
      if (day < bounds.from || day > bounds.to) return;
      const [conversation, project, dispatched] = usage.sessions[sessionIndex];
      add(totals, quota, pct);
      if (!projects.has(quota)) projects.set(quota, new Map());
      add(projects.get(quota), project, pct);
      if (!conversations.has(conversation)) {
        conversations.set(conversation, {index: conversation, shares: new Map(), dispatched: new Set()});
      }
      const item = conversations.get(conversation);
      add(item.shares, quota, pct);
      if (dispatched) item.dispatched.add(sessionIndex);
    });
    return {totals, projects, conversations};
  }

  function sorted(map) {
    return Array.from(map.entries()).sort((left, right) => right[1] - left[1] || left[0] - right[0]);
  }

  function describe(summary) {
    const {bounds} = summary;
    const starts = usage.quotas.map((quota) => quota.started.slice(0, 10));
    const today = window.usageReportFilter.cube.today;
    // A range that reaches back past every reset holds all of this week's quota.
    const wholeWeek = bounds.to === today && starts.every((day) => bounds.from <= day);
    if (wholeWeek) {
      return {when: text.quota_when_week, wholeWeek, notes: [text.quota_week_note]};
    }
    const dates = bounds.from === bounds.to
      ? dayText(bounds.from) : `${dayText(bounds.from)}–${dayText(bounds.to)}`;
    return {
      when: summary.isToday ? text.quota_when_today : String(text.quota_when_dates).replace('{dates}', dates),
      wholeWeek,
      notes: usage.quotas.filter((quota) => bounds.from <= quota.started.slice(0, 10)).map((quota) => (
        String(text.quota_before_reset)
          .replace('{quota}', quota.name)
          .replace('{time}', `${dayText(quota.started.slice(0, 10))} ${quota.started.slice(11)}`)
      )),
    };
  }

  function drawProjects(data, range) {
    const quotas = sorted(data.totals).filter(([, pct]) => pct > 0);
    const tops = new Map();
    const blocks = quotas.map(([quota, total]) => {
      const ranked = sorted(data.projects.get(quota));
      if (projectName(ranked[0][0]) !== null) add(tops, ranked[0][0], 1);
      const parts = ranked.slice(0, PROJECTS).map(([project, pct]) => ({
        label: projectLabel(project), pct, color: projectColor(project),
      }));
      const rest = ranked.slice(PROJECTS).reduce((sum, [, pct]) => sum + pct, 0);
      if (rest > 0) parts.push({label: text.chart_other, pct: rest, color: 'var(--color-rest)'});
      const used = String(text.quota_used).replace('{pct}', String(Math.round(usage.quotas[quota].used_pct)));
      const head = el('div', 'quota-split-head', el('b', '', usage.quotas[quota].name),
        range.wholeWeek ? el('span', '', used) : el('span', '', el('b', '', approx(total)), ` · ${used}`));
      const legend = el('div', 'quota-split-legend', ...parts.map((part) => {
        const dot = el('i');
        dot.style.background = part.color;
        return el('span', '', dot, part.label, ' ', el('b', '', approx(part.pct)));
      }));
      return el('div', 'quota-split', head, bar(parts.map((part) => [part.pct, part.color])), legend);
    });
    const [first, second] = sorted(tops);
    const lead = first && first[1] >= 2 && (!second || second[1] < first[1])
      ? [el('p', '', ...fill(text.quota_projects_lead, {project: projectLabel(first[0]), count: String(first[1])}))]
      : [];
    return [...lead, ...blocks, notes([...range.notes, text.quota_projects_note])];
  }

  function drawConversation(item) {
    const conversation = usage.conversations[item.index];
    const [[quota, pct], ...others] = sorted(item.shares);
    const project = projectLabel(conversation.project_idx);
    const meta = conversation.title ? [project] : [];
    meta.push(conversation.date);
    if (item.dispatched.size) {
      meta.push(String(text.quota_conv_dispatched).replace('{count}', String(item.dispatched.size)));
    }
    const also = others.filter(([, share]) => share >= MIN_OTHER_PCT)
      .map(([index, share]) => `${usage.quotas[index].name} ${approx(share)}`);
    if (also.length) meta.push(String(text.quota_conv_also).replace('{quotas}', also.join(text.quota_conv_join)));
    const name = conversation.title ? masked(conversation.title) : project;
    return el('div', 'quota-split',
      el('div', 'quota-split-head', el('b', '', name),
        el('span', '', `${usage.quotas[quota].name} `, el('b', '', approx(pct)))),
      bar([[pct, agentColors[usage.quotas[quota].agent] || 'var(--color-other)']]),
      el('div', 'quota-split-meta', ...join(meta, ' · ')));
  }

  function drawConversations(data, range) {
    const largest = (item) => Math.max(...item.shares.values());
    const ranked = Array.from(data.conversations.values())
      .sort((left, right) => largest(right) - largest(left) || left.index - right.index);
    const listed = ranked.slice(0, LISTED);
    const output = [];
    const {title} = usage.conversations[listed[0].index];
    if (title) {
      const [quota, pct] = sorted(listed[0].shares)[0];
      output.push(el('p', '', ...fill(text.quota_conv_lead, {
        title: masked(title), quota: usage.quotas[quota].name, pct: approx(pct),
      })));
    }
    output.push(...listed.slice(0, CONVERSATIONS).map(drawConversation));
    const more = listed.slice(CONVERSATIONS);
    if (more.length) {
      output.push(el('details', 'quota-more',
        el('summary', '', el('span', '', String(text.quota_conv_more).replace('{count}', String(more.length)))),
        ...more.map(drawConversation)));
    }
    const rest = sorted(data.totals).map(([quota, total]) => [
      quota, total - listed.reduce((sum, item) => sum + (item.shares.get(quota) || 0), 0),
    ]).filter(([, pct]) => pct >= 0.5).map(([quota, pct]) => `${usage.quotas[quota].name} ${approx(pct)}`);
    output.push(notes([
      ...(rest.length ? [String(text.quota_conv_rest).replace('{rest}', rest.join(' · '))] : []),
      text.quota_conv_note,
    ]));
    return output;
  }

  function rebuild(summary) {
    const data = collect(summary.bounds);
    const range = describe(summary);
    [['projects', text.quota_projects_section, drawProjects],
      ['conversations', text.quota_conv_section, drawConversations]].forEach(([name, title, draw]) => {
      const section = document.querySelector(`[data-quota-section="${name}"]`);
      if (!section) return;
      const empty = !data.totals.size;
      section.hidden = empty && name === 'conversations';
      section.querySelector('.prompt').replaceChildren(
        el('span', '', '[usage]>'), ` ${String(title).replace('{when}', range.when)}`);
      section.querySelector('[data-quota-body]').replaceChildren(...(empty
        ? [el('p', '', text.quota_none), ...(range.notes.length ? [notes(range.notes)] : [])]
        : draw(data, range)));
    });
  }

  window.usageReportQuota = {rebuild};
})();
""".replace("/* TOOL_COLORS */", TOOL_COLORS_JS)
