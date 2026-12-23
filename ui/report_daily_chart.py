# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Daily usage and pricing-confidence report fragments."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from html import escape
from math import ceil
from typing import Any, Callable, Mapping

from .report_charts import CHART_SCALE_JS, format_axis_tokens, format_percent, is_unattributed
from .report_charts import nice_ticks as nice_ticks
from .report_colors import TOOL_COLORS_JS, tool_color

# Half of a label like "$1,199.37": keeps it off the axis numbers and inside the page
# when the peak is one of the first or last bars.
_PEAK_LABEL_HALF = "2.6em"
# Chart units one date label needs, so neighbours never touch.
_DATE_LABEL_WIDTH = 60
# Rounded corners turn narrow bars into floating pills.
_MIN_ROUNDED_BAR = 6


def _row_tokens(row: list[Any]) -> int:
    return sum(int(value or 0) for value in row[4:8])


def first_token_date(cube: Mapping[str, Any]) -> str | None:
    """Return the earliest date with positive token usage in ``cube``."""
    dates = cube.get("dates", [])
    earliest: str | None = None
    for row in cube.get("rows", []):
        if not isinstance(row, list) or len(row) < 8 or _row_tokens(row) <= 0:
            continue
        day_index = int(row[0])
        if 0 <= day_index < len(dates):
            day = str(dates[day_index])
            if earliest is None or day < earliest:
                earliest = day
    return earliest


def recorded_days(cube: Mapping[str, Any], date_from: str, date_to: str) -> int | None:
    """Count days in range since the first recorded usage, or None before any was recorded.

    Claude Code's activity dates can start weeks before the first token record, and an
    average over those days would come out too low.
    """
    earliest = first_token_date(cube)
    if earliest is None or earliest > date_to:
        return None
    start = date.fromisoformat(max(date_from, earliest))
    return (date.fromisoformat(date_to) - start).days + 1


def daily_chart_days(
    cube: Mapping[str, Any], date_from: str, date_to: str
) -> tuple[list[str], str]:
    """Return chart dates (with up to 14 context days when range < 7d) and selected start."""
    start = date.fromisoformat(date_from)
    end = date.fromisoformat(date_to)
    total_days = (end - start).days + 1
    earliest = first_token_date(cube)
    context_from = date_from
    if total_days >= 7:
        # Skip the empty stretch before usage was recorded.
        if earliest and date_from < earliest <= date_to:
            context_from = earliest
    elif earliest and earliest < date_from:
        fourteen_back = (start - timedelta(days=14)).isoformat()
        context_from = max(fourteen_back, earliest)
    days = []
    cursor = date.fromisoformat(context_from)
    while cursor <= end:
        days.append(cursor.isoformat())
        cursor += timedelta(days=1)
    return days, date_from


def daily_usage(
    cube: Mapping[str, Any], days_override: list[str] | None = None
) -> tuple[list[str], list[dict[str, Any]]]:
    """Return cube usage by day and tool, including zero-use dates."""
    raw_dates = [str(value) for value in cube.get("dates", [])]
    days = days_override if days_override is not None else raw_dates
    day_lookup = {day: index for index, day in enumerate(days)}
    agents = list(cube.get("agents", []))
    values: dict[tuple[int, int], list[float]] = defaultdict(lambda: [0, 0.0])
    for row in cube.get("rows", []):
        if not isinstance(row, list) or len(row) < 9:
            continue
        raw_index, agent_index = int(row[0]), int(row[1])
        if not 0 <= raw_index < len(raw_dates) or not 0 <= agent_index < len(agents):
            continue
        day_index = day_lookup.get(raw_dates[raw_index])
        if day_index is None:
            continue
        bucket = values[day_index, agent_index]
        bucket[0] += _row_tokens(row)
        bucket[1] += float(row[8] or 0)
    result = []
    for index, agent in enumerate(agents):
        result.append(
            {
                "id": str(agent.get("id", "")),
                "name": str(agent.get("name", agent.get("id", ""))),
                "color": tool_color(agent.get("id", "")),
                "tokens": [int(values[day, index][0]) for day in range(len(days))],
                "cost": [float(values[day, index][1]) for day in range(len(days))],
            }
        )
    return days, result


def pricing_usage(cube: Mapping[str, Any]) -> tuple[int, int, list[str]]:
    """Return priced tokens, unpriced tokens, and up to all unpriced models."""
    models = list(cube.get("models", []))
    priced = 0
    unpriced = 0
    unknown_models: dict[str, int] = defaultdict(int)
    for row in cube.get("rows", []):
        if not isinstance(row, list) or len(row) < 8:
            continue
        tokens = _row_tokens(row)
        model = models[int(row[2])] if 0 <= int(row[2]) < len(models) else {}
        # A ledger row with no recorded cost has tokens but no price data.
        ledger_without_cost = len(row) > 10 and row[10] == 1 and not float(row[8] or 0)
        if model.get("cost_known") and not ledger_without_cost:
            priced += tokens
        else:
            unpriced += tokens
            unknown_models[str(model.get("name", "unknown"))] += tokens
    names = [name for name, _tokens in sorted(unknown_models.items(), key=lambda item: -item[1])]
    return priced, unpriced, names


def _pct(value: int, total: int) -> str:
    return format_percent(value / total * 100 if total else 0)


def render_daily_chart_toggle(t: Callable[[str], str]) -> str:
    """Render the chart mode controls in the trend section title row."""
    return (
        '<div class="daily-chart-toggle">'
        f'<button type="button" data-daily-mode="tokens" aria-pressed="true">{escape(t("daily_chart_mode_tokens"))}</button>'
        f'<button type="button" data-daily-mode="cost" aria-pressed="false">{escape(t("daily_chart_mode_cost"))}</button>'
        "</div>"
    )


def date_label_indices(dates: list[str], plot_width: float = 704) -> list[int]:
    """Label up to a month at even steps back from the last day; beyond that, the endpoints
    and well-spaced month starts."""
    if len(dates) <= 31:
        every = ceil(_DATE_LABEL_WIDTH * len(dates) / plot_width) if dates else 1
        return list(range((len(dates) - 1) % every, len(dates), every))
    result = [0]
    last = len(dates) - 1
    step = plot_width / len(dates)
    for index in range(1, last):
        if (
            dates[index].endswith("-01")
            and (index - result[-1]) * step >= 120
            and (last - index) * step >= 120
        ):
            result.append(index)
    if last:
        result.append(last)
    return result


def render_daily_chart(
    cube: Mapping[str, Any],
    t: Callable[[str], str],
    fmt_tokens: Callable[[int], str],
    fmt_cost: Callable[[float], str],
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    usual_tokens: float | None = None,
) -> str:
    """Render the initial inline-SVG daily chart; the browser redraws it on filters."""
    if date_from and date_to:
        days_override, selected_from = daily_chart_days(cube, date_from, date_to)
        dates, agents = daily_usage(cube, days_override)
    else:
        dates, agents = daily_usage(cube)
        selected_from = dates[0] if dates else ""
    totals = [sum(agent["tokens"][index] for agent in agents) for index in range(len(dates))]
    if not dates or max(totals, default=0) <= 0:
        return f'<div class="daily-chart-wrap">{_empty(t("empty_daily"))}</div>'

    width, height, left, right, top, bottom = 760, 180, 48, 8, 18, 32
    plot_width = width - left - right
    plot_height = height - top - bottom
    maximum = max(totals)
    ticks = nice_ticks(maximum, 1)
    scale_max = ticks[-1]
    step = plot_width / len(dates)
    if len(dates) <= 31:
        bar_width = max(1, step * 0.55)
        bar_offset = (step - bar_width) / 2
    else:
        gap = step * 0.25 if len(dates) > 120 else 1 if len(dates) > 45 else min(4, step * 0.25)
        bar_width = max(1, step - gap)
        bar_offset = gap / 2
    svg: list[str] = [
        f'<svg class="daily-chart-svg" viewBox="0 0 {width} {height}" role="img" '
        f'preserveAspectRatio="none" aria-label="{escape(t("daily_chart_title"), quote=True)}">'
    ]
    labels: list[str] = []
    for tick in reversed(ticks):
        y = top + plot_height * (1 - tick / scale_max)
        label = format_axis_tokens(tick)
        svg.append(
            f'<line class="daily-grid" x1="{left}" y1="{y:.1f}" x2="{width - right}" '
            f'y2="{y:.1f}" vector-effect="non-scaling-stroke"/>'
        )
        labels.append(
            f'<span class="daily-chart-label daily-y-label" style="left:{(left - 7) / width * 100:.2f}%;'
            f'top:{y / height * 100:.2f}%">{escape(label)}</span>'
        )
    selected_indices = [index for index, day in enumerate(dates) if day >= selected_from]
    selected_max = max((totals[index] for index in selected_indices), default=0)
    peak = (
        next((index for index in selected_indices if totals[index] == selected_max), -1)
        if selected_max > 0
        else -1
    )
    for index, total in enumerate(totals):
        x = left + index * step + bar_offset
        cursor = top + plot_height
        context_cls = " is-context" if dates[index] < selected_from else ""
        for agent_index, agent in enumerate(agents):
            value = agent["tokens"][index]
            if not value:
                continue
            bar_height = value / scale_max * plot_height
            cursor -= bar_height
            rounded = (
                ' rx="2" ry="2"'
                if bar_width >= _MIN_ROUNDED_BAR
                and not any(other["tokens"][index] > 0 for other in agents[agent_index + 1 :])
                else ""
            )
            svg.append(
                f'<rect class="daily-segment{context_cls}" x="{x:.2f}" y="{cursor:.2f}" width="{bar_width:.2f}" '
                f'height="{bar_height:.2f}" fill="{escape(agent["color"], quote=True)}"{rounded}/>'
            )
        if index == peak:
            center = (x + bar_width / 2) / width * 100
            labels.append(
                f'<span class="daily-chart-label daily-peak-label" style="left:clamp(calc({left / width * 100:.2f}% + {_PEAK_LABEL_HALF}),{center:.2f}%,calc(100% - {_PEAK_LABEL_HALF}));'
                f'top:{max(12, cursor - 5) / height * 100:.2f}%">{escape(fmt_tokens(total))}</span>'
            )
    if usual_tokens is not None and scale_max > 0:
        avg_y = top + plot_height * (1 - usual_tokens / scale_max)
        svg.append(
            f'<line class="daily-avg-line" x1="{left}" y1="{avg_y:.1f}" '
            f'x2="{width - right}" y2="{avg_y:.1f}" vector-effect="non-scaling-stroke"/>'
        )
    date_labels = date_label_indices(dates, plot_width)
    for position, index in enumerate(date_labels):
        x = left + index * step + step / 2
        labels.append(
            f'<span class="daily-chart-label daily-x-label{" daily-x-minor" if len(dates) <= 31 and (len(date_labels) - 1 - position) % 2 else ""}" style="left:{x / width * 100:.2f}%;'
            f'top:{(height - 7) / height * 100:.2f}%">{escape(dates[index][5:].replace("-", "/"))}</span>'
        )
    svg.append("</svg>")
    legend = "".join(
        f'<span class="daily-legend-item"><i style="background:{escape(agent["color"], quote=True)}"></i>'
        f"{escape(t('unattributed_tools') if is_unattributed(agent['id']) else agent['name'])} "
        f"<b>{escape(fmt_tokens(sum(agent['tokens'][i] for i in selected_indices)))}</b></span>"
        for agent in agents
        if sum(agent["tokens"][i] for i in selected_indices) > 0
    )
    return (
        f'<div class="daily-chart-wrap"><div class="daily-chart-canvas">'
        f'{"".join(svg)}{"".join(labels)}</div><div class="daily-chart-legend">{legend}</div></div>'
    )


def render_pricing_section(
    cube: Mapping[str, Any],
    t: Callable[[str], str],
    fmt_tokens: Callable[[int], str],
    display_name: Callable[[str], str],
    model_separator: str,
) -> str:
    priced, unpriced, names = pricing_usage(cube)
    return (
        '<section class="section pricing-section"><div class="prompt"><span>[usage]&gt;</span> '
        f'{escape(t("pricing_section"))}</div><div class="rule" aria-hidden="true">'
        f"────────────────────────────────────────────────────────</div>{render_pricing_body(priced, unpriced, names, t, fmt_tokens, display_name, model_separator)}</section>"
    )


def render_pricing_body(
    priced: int,
    unpriced: int,
    names: list[str],
    t: Callable[[str], str],
    fmt_tokens: Callable[[int], str],
    display_name: Callable[[str], str],
    model_separator: str,
) -> str:
    total = priced + unpriced
    hint = f'<p class="pricing-hint">{escape(t("pricing_hint"))}</p>'
    if unpriced <= 0:
        return f'<div class="pricing-all">{escape(t("pricing_all_priced"))}</div>{hint}'
    displayed = names[:3]
    suffix = f" +{len(names) - 3}" if len(names) > 3 else ""
    model_text = model_separator.join(display_name(name) for name in displayed) + suffix
    priced_pct, unpriced_pct = _pct(priced, total), _pct(unpriced, total)
    return (
        f'<div class="pricing-bar" aria-hidden="true"><i style="width:{priced_pct};background:var(--cost)"></i><i style="width:{unpriced_pct};background:var(--color-other)"></i></div>'
        f'<div class="rank-list pricing-list"><div class="rank-line pricing-line"><span class="left-tick"></span><span class="arrow">→</span><span class="name">{escape(t("pricing_priced"))}</span><span class="pct">{priced_pct}</span><span class="tokens">{escape(fmt_tokens(priced))}</span></div>'
        f'<div class="rank-line pricing-line"><span class="left-tick" style="background:var(--color-other)"></span><span class="arrow">→</span><span class="name">{escape(t("pricing_unpriced"))}<span class="pricing-models">{escape(model_text)}</span></span><span class="pct">{unpriced_pct}</span><span class="tokens">{escape(fmt_tokens(unpriced))}</span></div></div>{hint}'
    )


def _empty(label: str) -> str:
    return f'<div class="empty">→ {escape(label)}</div>'


REPORT_DAILY_CHART_JS = (
    r"""(() => {
  const node = document.querySelector('#usage-cube-data');
  if (!node) return;
  let cube;
  try { cube = JSON.parse(node.textContent); } catch (_) { return; }
  if (!Array.isArray(cube.dates) || !Array.isArray(cube.rows)) return;
  const svgNs = 'http://www.w3.org/2000/svg';
  const agentColors = /* TOOL_COLORS */;
  let mode = 'tokens';
  let lastSummary = null;

  function tokens(row) {
    return Number(row[4]) + Number(row[5]) + Number(row[6]) + Number(row[7]);
  }
  function textNode(tag, className, text) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.textContent = text;
    return item;
  }
  function svgNode(tag, className, attributes, text = '') {
    const item = document.createElementNS(svgNs, tag);
    if (className) item.setAttribute('class', className);
    Object.entries(attributes).forEach(([key, value]) => item.setAttribute(key, String(value)));
    if (text) item.textContent = text;
    return item;
  }
  function formatTokens(value) {
    const number = Math.max(0, Number(value) || 0);
    if (number >= 999950000) return `${(number / 1000000000).toFixed(2)}B`;
    if (number >= 999950) return `${(number / 1000000).toFixed(1)}M`;
    if (number >= 1000) return `${(number / 1000).toFixed(1)}K`;
    return String(Math.round(number));
  }
  function formatCost(value) {
    const number = Math.round(Math.max(0, Number(value) || 0) * 10000) / 10000;
    const digits = number > 0 && number < 1 ? 4 : 2;
    return `$${number.toLocaleString('en-US', {minimumFractionDigits: digits, maximumFractionDigits: digits})}`;
  }
/* CHART_SCALE */
  function formatAxisCost(value, step) {
    const [fraction = '', exponent = 0] = String(step).split('e');
    const precision = Math.max(0, (fraction.split('.')[1] || '').length - Number(exponent));
    const digits = precision ? Math.max(precision, 2) : 0;
    return `$${value.toLocaleString('en-US', {minimumFractionDigits: digits, maximumFractionDigits: digits})}`;
  }
  function dateLabelIndices(days, plotWidth) {
    if (days.length <= 31) {
      const every = Math.ceil(DATE_LABEL_WIDTH * days.length / plotWidth);
      return days.map((_, index) => index).filter((index) => (days.length - 1 - index) % every === 0);
    }
    const result = [0]; const last = days.length - 1; const step = plotWidth / days.length;
    for (let index = 1; index < last; index += 1) {
      if (days[index].endsWith('-01') && (index - result[result.length - 1]) * step >= 120 && (last - index) * step >= 120) result.push(index);
    }
    if (last) result.push(last);
    return result;
  }
  function modeValue(item, day) { return mode === 'cost' ? item.cost[day] : item.tokens[day]; }
  function displayName(value) {
    const filter = window.usageReportFilter;
    if (filter && filter.displayName) return filter.displayName(value);
    const text = value == null ? '' : String(value);
    return (!text || text === 'unknown') ? (shareConfig.unknown || 'unknown') : text;
  }
  function rangeDays(summary) {
    // Keep days without usage, so bars stay evenly spaced.
    const days = [];
    const end = new Date(`${summary.bounds.to}T00:00:00Z`);
    const from = summary.totalDays >= 7 ? summary.recordedFrom : summary.contextFrom;
    const cursor = new Date(`${from}T00:00:00Z`);
    while (cursor <= end) {
      days.push(cursor.toISOString().slice(0, 10));
      cursor.setUTCDate(cursor.getUTCDate() + 1);
    }
    return days;
  }
  function dailyData(summary) {
    const days = rangeDays(summary);
    const positions = Object.fromEntries(days.map((day, index) => [day, index]));
    const agents = (cube.agents || []).map((agent, index) => ({
      id: String(agent.id || ''), name: displayName(agent.name || agent.id || ''),
      color: agentColors[String(agent.id || '')] || 'var(--color-other)',
      tokens: Array(days.length).fill(0), cost: Array(days.length).fill(0), index,
    }));
    cube.rows.forEach((row) => {
      const day = cube.dates[Number(row[0])];
      const dayIndex = positions[day];
      const agent = agents[Number(row[1])];
      if (dayIndex === undefined || !agent) return;
      agent.tokens[dayIndex] += tokens(row);
      agent.cost[dayIndex] += Number(row[8]) || 0;
    });
    return {days, agents, positions};
  }
  function clearHover(svg, tooltip) {
    svg.className.baseVal = 'daily-chart-svg';
    tooltip.hidden = true;
  }
  function setHover(svg, tooltip, data, dayIndex) {
    svg.setAttribute('class', 'daily-chart-svg is-hovering');
    const day = data.days[dayIndex];
    tooltip.replaceChildren();
    tooltip.append(textNode('strong', 'daily-tooltip-date', day));
    const values = data.agents.filter((agent) => modeValue(agent, dayIndex) > 0);
    values.forEach((agent) => {
      const line = textNode('span', 'daily-tooltip-line', '');
      const dot = textNode('i', '', '');
      dot.style.background = agent.color;
      line.append(dot, textNode('b', '', agent.name), textNode('em', '', mode === 'cost'
        ? formatCost(agent.cost[dayIndex]) : formatTokens(agent.tokens[dayIndex])));
      tooltip.append(line);
    });
    const total = values.reduce((sum, agent) => sum + modeValue(agent, dayIndex), 0);
    tooltip.append(textNode('span', 'daily-tooltip-total', `${shareConfig.dailyChartTotal}: ${mode === 'cost' ? formatCost(total) : formatTokens(total)}`));
    const edge = dayIndex === 0 ? ' is-left' : dayIndex === data.days.length - 1 ? ' is-right' : '';
    tooltip.className = `daily-tooltip${edge}`;
    tooltip.style.left = dayIndex === 0 ? '0' : dayIndex === data.days.length - 1
      ? '100%' : `${((dayIndex + .5) / data.days.length * 100).toFixed(1)}%`;
    tooltip.hidden = false;
  }
  function buildDailyChart(summary) {
    lastSummary = summary;
    const data = dailyData(summary);
    const totals = data.days.map((_day, index) => data.agents.reduce((sum, agent) => sum + modeValue(agent, index), 0));
    const wrap = textNode('div', 'daily-chart-wrap', '');
    if (!data.days.length || Math.max(...totals, 0) <= 0) {
      wrap.append(textNode('div', 'empty', `→ ${shareConfig.emptyDaily}`));
      return wrap;
    }
    const canvas = textNode('div', 'daily-chart-canvas', '');
    const tooltip = textNode('div', 'daily-tooltip', '');
    tooltip.hidden = true;
    const width = 760; const height = 180; const left = 48; const right = 8; const top = 18; const bottom = 32;
    const plotWidth = width - left - right; const plotHeight = height - top - bottom;
    const maximum = Math.max(...totals); const step = plotWidth / data.days.length;
    const ticks = niceTicks(maximum, mode === 'tokens' ? 1 : 0); const scaleMax = ticks[ticks.length - 1];
    const compactBars = data.days.length <= 31;
    const gap = compactBars ? 0 : data.days.length > 120 ? step * .25 : data.days.length > 45 ? 1 : Math.min(4, step * .25);
    const barWidth = compactBars ? Math.max(1, step * .55) : Math.max(1, step - gap);
    const barOffset = compactBars ? (step - barWidth) / 2 : gap / 2;
    const svg = svgNode('svg', 'daily-chart-svg', {viewBox: `0 0 ${width} ${height}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': shareConfig.dailyChartTitle});
    const label = (className, text, x, y) => {
      const item = textNode('span', `daily-chart-label ${className}`, text);
      item.style.left = `${(x / width * 100).toFixed(2)}%`;
      item.style.top = `${(y / height * 100).toFixed(2)}%`;
      return item;
    };
    canvas.append(svg);
    ticks.slice().reverse().forEach((tick) => {
      const y = top + plotHeight * (1 - tick / scaleMax);
      svg.append(svgNode('line', 'daily-grid', {x1: left, y1: y, x2: width - right, y2: y, 'vector-effect': 'non-scaling-stroke'}));
      canvas.append(label('daily-y-label', mode === 'cost' ? formatAxisCost(tick, ticks[1]) : formatAxisTokens(tick), left - 7, y));
    });
    const selectedIndices = data.days.map((_day, index) => index).filter((index) => data.days[index] >= summary.bounds.from);
    const selectedMax = selectedIndices.reduce((best, index) => Math.max(best, totals[index]), 0);
    const peak = selectedMax > 0 ? selectedIndices.find((index) => totals[index] === selectedMax) : -1;
    data.days.forEach((day, dayIndex) => {
      const x = left + dayIndex * step + barOffset;
      let cursor = top + plotHeight;
      const isContext = day < summary.bounds.from;
      const group = svgNode('g', isContext ? 'daily-bar is-context' : 'daily-bar', {'data-day-index': dayIndex});
      data.agents.forEach((agent, agentIndex) => {
        const value = modeValue(agent, dayIndex);
        if (!value) return;
        const barHeight = value / scaleMax * plotHeight;
        cursor -= barHeight;
        const topSegment = barWidth >= MIN_ROUNDED_BAR && !data.agents.slice(agentIndex + 1).some((other) => modeValue(other, dayIndex) > 0);
        group.append(svgNode('rect', 'daily-segment', {x, y: cursor, width: barWidth, height: barHeight, fill: agent.color, rx: topSegment ? 2 : 0, ry: topSegment ? 2 : 0}));
      });
      group.addEventListener('mouseenter', () => setHover(svg, tooltip, data, dayIndex));
      group.addEventListener('mouseleave', () => clearHover(svg, tooltip));
      group.addEventListener('focus', () => setHover(svg, tooltip, data, dayIndex));
      group.addEventListener('blur', () => clearHover(svg, tooltip));
      group.setAttribute('tabindex', '0');
      svg.append(group);
      if (dayIndex === peak) {
        const center = x + barWidth / 2;
        const peakLabel = label('daily-peak-label', mode === 'cost' ? formatCost(totals[dayIndex]) : formatTokens(totals[dayIndex]), center, Math.max(12, cursor - 5));
        peakLabel.style.left = `clamp(calc(${(left / width * 100).toFixed(2)}% + PEAK_LABEL_HALF),${(center / width * 100).toFixed(2)}%,calc(100% - PEAK_LABEL_HALF))`;
        canvas.append(peakLabel);
      }
    });
    if (summary.isSingleDay && summary.hasUsualDay && scaleMax > 0) {
      const avgValue = mode === 'cost' ? summary.usualCost : summary.usualTokens;
      const avgY = top + plotHeight * (1 - avgValue / scaleMax);
      svg.append(svgNode('line', 'daily-avg-line', {x1: left, y1: avgY.toFixed(1), x2: width - right, y2: avgY.toFixed(1), 'vector-effect': 'non-scaling-stroke'}));
    }
    dateLabelIndices(data.days, plotWidth).forEach((index, position, labels) => {
      canvas.append(label(data.days.length <= 31 && (labels.length - 1 - position) % 2 ? 'daily-x-label daily-x-minor' : 'daily-x-label', data.days[index].slice(5).replace('-', '/'), left + index * step + step / 2, height - 7));
    });
    canvas.append(tooltip); wrap.append(canvas);
    const legend = textNode('div', 'daily-chart-legend', '');
    data.agents.filter((agent) => selectedIndices.some((index) => agent.tokens[index] > 0)).forEach((agent) => {
      const item = textNode('span', 'daily-legend-item', '');
      const dot = textNode('i', '', ''); dot.style.background = agent.color;
      const total = selectedIndices.reduce((sum, index) => sum + modeValue(agent, index), 0);
      const name = !agent.id || agent.id === 'unknown' ? shareConfig.unattributedTools : agent.name;
      item.append(dot, textNode('span', '', name), textNode('b', '', mode === 'cost' ? (total > 0 ? formatCost(total) : '—') : formatTokens(total)));
      legend.append(item);
    });
    wrap.append(legend);
    return wrap;
  }
  function bindDailyToggle() {
    const section = document.querySelector('.trend-section');
    if (!section) return;
    section.querySelectorAll('[data-daily-mode]').forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.dailyMode === mode));
      if (button.dataset.dailyBound) return;
      button.dataset.dailyBound = 'true';
      button.addEventListener('click', () => {
        if (button.dataset.dailyMode === mode || !lastSummary) return;
        mode = button.dataset.dailyMode;
        const previous = section.querySelector('.daily-chart-wrap');
        const next = buildDailyChart(lastSummary);
        if (previous && previous.parentNode) previous.parentNode.replaceChild(next, previous);
        bindDailyToggle();
      });
    });
  }
  function pricingData(summary) {
    let priced = 0; let unpriced = 0; const models = {};
    summary.rows.forEach((row) => {
      const value = tokens(row); const model = cube.models[Number(row[2])];
      if (model && model.cost_known && !(row[10] === 1 && !Number(row[8]))) priced += value;
      else { unpriced += value; const name = String((model && model.name) || 'unknown'); models[name] = (models[name] || 0) + value; }
    });
    return {priced, unpriced, names: Object.entries(models).sort((a, b) => b[1] - a[1]).map(([name]) => name)};
  }
  function pricingPercent(value, total) { return formatPercent(total ? value / total * 100 : 0); }
  function pricingLine(name, percent, value, color, models = '') {
    const line = textNode('div', 'rank-line pricing-line', '');
    const tick = textNode('span', 'left-tick', ''); tick.style.background = color;
    const label = textNode('span', 'name', name);
    if (models) label.append(textNode('span', 'pricing-models', models));
    line.append(tick, textNode('span', 'arrow', '→'), label, textNode('span', 'pct', percent), textNode('span', 'tokens', formatTokens(value)));
    return line;
  }
  function rebuildPricing(summary) {
    const section = document.querySelector('.pricing-section');
    if (!section) return;
    const body = textNode('div', 'pricing-body', ''); const data = pricingData(summary); const total = data.priced + data.unpriced;
    if (!data.unpriced) body.append(textNode('div', 'pricing-all', shareConfig.pricingAllPriced));
    else {
      const bar = textNode('div', 'pricing-bar', ''); bar.setAttribute('aria-hidden', 'true');
      [[data.priced, 'var(--cost)'], [data.unpriced, 'var(--color-other)']].forEach(([value, color]) => { const segment = textNode('i', '', ''); segment.style.width = pricingPercent(value, total); segment.style.background = color; bar.append(segment); });
      const list = textNode('div', 'rank-list pricing-list', '');
      const models = data.names.slice(0, 3).map(displayName).join(shareConfig.pricingModelSeparator || ', ');
      const suffix = data.names.length > 3 ? ` +${data.names.length - 3}` : '';
      list.append(pricingLine(shareConfig.pricingPriced, pricingPercent(data.priced, total), data.priced, 'var(--cost)'), pricingLine(shareConfig.pricingUnpriced, pricingPercent(data.unpriced, total), data.unpriced, 'var(--color-other)', `${models}${suffix}`));
      body.append(bar, list);
    }
    body.append(textNode('p', 'pricing-hint', shareConfig.pricingHint));
    const prompt = section.querySelector('.prompt'); const rule = section.querySelector('.rule');
    Array.from(section.children).forEach((child) => { if (child !== prompt && child !== rule) child.remove(); });
    section.append(body);
  }
  window.usageReportDaily = {buildDailyChart, bindDailyToggle, rebuildPricing};
  bindDailyToggle();
})();
""".replace("/* CHART_SCALE */", CHART_SCALE_JS)
    .replace("/* TOOL_COLORS */", TOOL_COLORS_JS)
    .replace("PEAK_LABEL_HALF", _PEAK_LABEL_HALF)
    .replace("DATE_LABEL_WIDTH", str(_DATE_LABEL_WIDTH))
    .replace("MIN_ROUNDED_BAR", str(_MIN_ROUNDED_BAR))
)
