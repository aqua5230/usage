# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import base64
import html
import math
import json
import os
import re
import csv
import subprocess
import sys
import webbrowser
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from io import StringIO
from pathlib import Path
from typing import Any, Mapping, cast

from analyzer.usual_day import usual_day
from analyzer.reporter import (
    AgentReportRow,
    DailyTrendPoint,
    ReportData,
)

from usage_common.i18n import _t as _i18n_t, packaged_resource_path
from usage_common.usage_lang import detect_lang
from usage_common.subprocess_utils import hidden_console_kwargs
from ui.report_charts import (
    format_axis_tokens,
    format_percent,
    half_up,
    is_unattributed,
    is_unattributed_project,
    other_projects_cost_known,
    project_chart_rows,
    render_axis,
    render_lane,
    render_share_bar,
    weekly_scale,
)
from ui.report_daily_chart import (
    REPORT_DAILY_CHART_JS,
    daily_chart_days,
    daily_usage,
    first_token_date,
    recorded_days,
    pricing_usage,
    render_daily_chart,
    render_daily_chart_toggle,
    render_pricing_section,
)
from ui.report_filter import REPORT_FILTER_JS
from ui.report_ledger import format_pct, render_ledger, render_quota_notes
from ui.report_quota_projects import render_quota_projects
from ui.report_scripts import HTML_TO_IMAGE_UMD, REPORT_JS_TEMPLATE, REPORT_THEME_INIT_JS
from ui.report_styles import REPORT_CSS


def _t(lang: str, key: str, **kwargs: object) -> str:
    return _i18n_t(lang, f"report_{key}", **kwargs)


def _fmt_tokens(value: int) -> str:
    if value >= 999_950_000:
        return f"{half_up(value / 1_000_000_000, 2)}B"
    if value >= 999_950:
        return f"{half_up(value / 1_000_000, 1)}M"
    if value >= 1_000:
        return f"{half_up(value / 1_000, 1)}K"
    return str(value)


def _fmt_cost(value: float | None) -> str:
    if value is None:
        return "—"
    # toLocaleString rounds the printed digits, toFixed (the CSV) the exact binary value.
    return f"${half_up(Decimal(str(value)), 4 if 0 < value < 1 else 2):,}"


def _fmt_duration(minutes: float) -> str:
    if minutes >= 60:
        return f"{int(minutes // 60)}h {int(minutes % 60)}m"
    return f"{int(minutes)}m"


def _fmt_int(value: int) -> str:
    return f"{value:,}"


def _version() -> str:
    try:
        return version("usage-cli")
    except PackageNotFoundError:
        return "dev"


def _detect_lang(env: Mapping[str, str] | None = None) -> str:
    return detect_lang(env)


def _escape(value: object) -> str:
    return html.escape(str(value))


def _display_name(value: object, lang: str) -> str:
    text = str(value) if value else _t(lang, "unknown")
    return _t(lang, "unknown") if text == "unknown" else text


def _section(
    title: str,
    body: str,
    class_name: str = "",
    *,
    fixed_label: str = "",
    dynamic_title: bool = False,
    title_action: str = "",
    before_prompt: str = "",
) -> str:
    classes = "section" if not class_name else f"section {class_name}"
    if fixed_label or dynamic_title:
        title_html = f'<span class="prompt-title">{html.escape(title)}</span>'
        if fixed_label:
            title_html += f'<small class="fixed-range-tag">{html.escape(fixed_label)}</small>'
    else:
        title_html = html.escape(title)
    title_html += title_action
    before_prompt_html = f"      {before_prompt}\n" if before_prompt else ""
    return f"""
    <section class="{classes}">
{before_prompt_html}      <div class="prompt"><span>[usage]&gt;</span> {title_html}</div>
      <div class="rule" aria-hidden="true">────────────────────────────────────────────────────────</div>
      {body}
    </section>
    """


def _report_heading(data: Mapping[str, Any], lang: str, kind: str) -> tuple[str, str, str]:
    summary = data.get("summary", {})
    total = int(summary.get("total_tokens", 0))
    cube = data.get("cube")
    agent_order = {
        agent["id"]: index
        for index, agent in enumerate(cube.get("agents", []) if isinstance(cube, Mapping) else [])
    }
    agents = sorted(
        (
            a
            for a in data.get("by_agent", [])
            if a.get("tokens", 0) > 0 and not is_unattributed(a.get("id", a.get("name")))
        ),
        key=lambda a: (-a["tokens"], agent_order.get(a.get("id"), len(agent_order))),
    )
    title = _t(
        lang,
        {
            "tools": "tools",
            "projects": "project",
            "trend": "trend",
            "composition": "composition",
            "sessions": "session",
        }[kind]
        + "_section",
    )

    def pct(value: float, denominator: float) -> int:
        return math.floor(value / denominator * 100 + 0.5) if denominator else 0

    if kind == "tools" and agents:
        title = _t(
            lang,
            "title_tools_single"
            if len(agents) == 1 and agents[0]["tokens"] >= total
            else "title_tools_top",
            tool=_display_name(agents[0]["name"], lang),
            pct=pct(agents[0]["tokens"], total),
        )
    elif kind == "projects":
        projects = sorted(
            (
                p
                for p in data.get("by_project", [])
                if not p.get("is_other") and not is_unattributed_project(p) and p["tokens"] > 0
            ),
            key=lambda p: -p["tokens"],
        )
        if len(projects) >= 3:
            title = _t(
                lang, "title_projects_top3", pct=pct(sum(p["tokens"] for p in projects[:3]), total)
            )
    elif kind == "trend":
        daily = data.get("daily_trend", [])
        peak = _peak_day(daily)
        start = data.get("date_from", daily[0]["date"] if daily else "")
        end = data.get("date_to", daily[-1]["date"] if daily else "")
        has_background, _has_avg_line, _has_weekly = _trend_context(
            data, _parse_daily_date(end) if end else None
        )
        if start and start == end and has_background:
            title = _t(lang, "title_trend_context")
        elif start != end and peak is not None and peak[1] > 0:
            title = _t(
                lang, "title_trend_peak_day", date=_parse_daily_date(peak[0]).strftime("%m/%d")
            )
    elif kind == "composition":
        parts = [
            ("input", summary.get("input_tokens", 0)),
            ("output", summary.get("output_tokens", 0)),
            ("cache_write", summary.get("cache_creation_tokens", 0)),
            ("cache_read", summary.get("cache_read_tokens", 0)),
        ]
        breakdown = sum(value for _, value in parts)
        if breakdown > 0:
            key, value = max(parts, key=lambda p: p[1])
            title = _t(
                lang,
                "title_composition_reread" if key == "cache_read" else "title_composition_top",
                pct=pct(value, breakdown),
                kind=_t(lang, "composition_" + key),
            )
    elif kind == "sessions" and data.get("top_sessions"):
        title = _t(
            lang, "title_sessions_top", tokens=_fmt_tokens(int(data["top_sessions"][0]["tokens"]))
        )
    if kind == "sessions":
        return title, "", ""
    if kind == "trend":
        daily = data.get("daily_trend", [])
        end = data.get("date_to", daily[-1]["date"] if daily else "")
        has_background, has_avg_line, has_weekly = _trend_context(
            data, _parse_daily_date(end) if end else None
        )
        if has_avg_line:
            subtitle = _t(lang, "sub_trend_context_avg")
        elif has_background:
            subtitle = _t(lang, "sub_trend_context")
        elif not has_weekly:
            subtitle = _t(lang, "sub_trend_daily")
        else:
            subtitle = _t(lang, "sub_trend", total=_fmt_tokens(total))
    else:
        subtitle = _t(lang, "sub_" + kind, total=_fmt_tokens(total))
    separator = "、" if lang in {"zh-TW", "zh-CN", "ja"} else ", "
    start = str(data.get("date_from", ""))
    end = str(data.get("date_to", ""))
    cube = data.get("cube")
    if kind == "trend" and has_background and isinstance(cube, Mapping):
        days, _ = daily_chart_days(cube, start, end)
        start = days[0]
    source = _t(
        lang,
        "source_note",
        tools=separator.join(_display_name(a["name"], lang) for a in agents),
        dates=start if start == end else f"{start} – {end}",
    )
    return title, subtitle, source


def _data_section(
    data: Mapping[str, Any], lang: str, kind: str, body: str, class_name: str, **kwargs: Any
) -> str:
    title, subtitle, source = _report_heading(data, lang, kind)
    if subtitle:
        body = f'<p class="report-subtitle">{_escape(subtitle)}</p>' + body
    if source:
        body += f'<p class="report-source">{_escape(source)}</p>'
    if kind == "tools":
        body += f'<p class="report-pricing">{_escape(_t(lang, "source_pricing"))}</p>'
    return _section(title, body, class_name, dynamic_title=True, **kwargs)


def _fixed_range_label(data: Mapping[str, Any], lang: str) -> str:
    return _t(lang, "fixed_range") if isinstance(data.get("cube"), Mapping) else ""


def _empty_line(label: str) -> str:
    return f'<div class="empty">→ {html.escape(label)}</div>'


def _rank_line(
    name: str,
    pct: float,
    tokens: int,
    cost: float | None,
    lang: str,
    color: str | None = None,
    *,
    row_class: str = "",
    arrow: str = "→",
    data_attributes: Mapping[str, object] | None = None,
    hidden: bool = False,
    show_share: bool = False,
) -> str:
    classes = "rank-line" if not row_class else f"rank-line {row_class}"
    attributes = "".join(
        f' data-{key}="{html.escape(str(value), quote=True)}"'
        for key, value in (data_attributes or {}).items()
    )
    detail = (
        f'<small><span class="tokens" data-label="{_escape(_t(lang, "tokens"))}">{_fmt_tokens(tokens)}</span>'
        f'<span class=""> · </span><span class="cost" data-label="{_escape(_t(lang, "cost"))}">{_fmt_cost(cost)}</span></small>'
    )
    return (
        f'<div class="{classes}"{attributes}{" hidden" if hidden else ""}>'
        f'<div class="hlabel"><span class="arrow">{arrow}</span>'
        f'<span class="name">{html.escape(name)}</span></div>'
        f"{render_lane(pct, format_percent(pct), detail, color)}</div>"
    )


def _parse_daily_date(value: object) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _month_label(month: int, lang: str) -> str:
    return _t(lang, f"contribution_month_{month}")


def _estimate_books(tokens: int) -> int:
    return max(1, round(tokens / 80_000)) if tokens > 0 else 0


@lru_cache(maxsize=4)
def _sprite_data_uri(beast: str) -> str:
    asset_path = packaged_resource_path(
        f"critters/{beast}/wrapped.png",
        Path(__file__).resolve().parent.parent / "assets" / "critters" / beast / "wrapped.png",
    )
    encoded = base64.b64encode(asset_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _weekly_trend(daily: list[DailyTrendPoint]) -> list[dict[str, int | float]]:
    weekly: dict[tuple[int, int], dict[str, int | float]] = {}
    for day in daily:
        parsed = _parse_daily_date(day["date"])
        iso_year, iso_week, _weekday = parsed.isocalendar()
        key = (iso_year, iso_week)
        bucket = weekly.setdefault(
            key, {"year": iso_year, "week": iso_week, "tokens": 0, "cost": 0.0}
        )
        bucket["tokens"] = int(bucket["tokens"]) + int(day.get("tokens", 0))
        bucket["cost"] = float(bucket["cost"]) + float(day.get("cost", 0.0))
    return [weekly[key] for key in sorted(weekly)]


def _week_start(week: Mapping[str, int | float]) -> date:
    return date.fromisocalendar(int(week["year"]), int(week["week"]), 1)


def _week_is_in_progress(week: Mapping[str, int | float], date_to: date) -> bool:
    return date.fromisocalendar(int(week["year"]), int(week["week"]), 7) > date_to


def _round_half_away(value: float) -> int:
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def _trend_summary(weekly: list[dict[str, int | float]], lang: str, date_to: date) -> str:
    completed = weekly[:-1] if weekly and _week_is_in_progress(weekly[-1], date_to) else weekly
    if len(completed) < 2:
        return f"→ {_t(lang, 'trend_compare_first')}"

    week = _week_start(completed[-1]).strftime("%m/%d")
    current = int(completed[-1]["tokens"])
    previous = int(completed[-2]["tokens"])
    if previous == 0:
        if current == 0:
            return f"→ {_t(lang, 'trend_compare_flat', week=week)}"
        return f"→ {_t(lang, 'trend_compare_new', week=week)}"

    raw_pct = (current - previous) / previous * 100
    if abs(raw_pct) <= 5:
        return f"→ {_t(lang, 'trend_compare_flat', week=week)}"
    pct = _round_half_away(raw_pct)
    if raw_pct > 0:
        return f"→ {_t(lang, 'trend_compare_up', week=week, ratio=half_up(current / previous, 1))}"
    return f"→ {_t(lang, 'trend_compare_down', week=week, pct=abs(pct))}"


_PALETTE = [
    "#5abfa0",
    "#8f86c9",
    "#e0885a",
    "#78cdb2",
    "#aaa3d4",
    "#dca080",
    "#3f9f82",
    "#7168ad",
]


# 專案一律用中性色：顏色留給工具，專案若也上彩色會被誤認成某個工具。
_PROJECT_COLOR = "#8b8577"


def _model_share_color(model: object) -> str:
    name = str(model).lower()
    if name.startswith("claude"):
        return "#5abfa0"
    if name.startswith("gemini"):
        return "#8f86c9"
    if name.startswith("gpt"):
        return "#e0885a"
    return "#8b8577"


_AGENT_COLORS = {
    "claude-code": "#5abfa0",
    "codex": "#e0885a",
    "antigravity": "#8f86c9",
    "grok": "#c7839f",
    "muse": "#d7ba62",
}


def _agent_share_color(agent_id: object) -> str:
    # Keyed on the tool, not its rank — the ordering is by tokens, so a palette
    # indexed by position would repaint every tool whenever two swap places.
    return _AGENT_COLORS.get(str(agent_id), "#8b8577")


def _trend_delta(current: int, previous: int, lang: str) -> tuple[str, str]:
    if previous == 0:
        if current == 0:
            return "flat", "→ 0%"
        return "up", f"↗ {_t(lang, 'trend_marker_new')}"

    raw_pct = (current - previous) / previous * 100
    if abs(raw_pct) <= 5:
        return "flat", "→ 0%"
    pct = _round_half_away(raw_pct)
    if raw_pct > 0:
        return "surge" if current >= previous * 2 else "up", f"↗ +{pct}%"
    return "down", f"↘ {pct}%"


def _has_weekly_chart(daily: list[DailyTrendPoint], date_to: date | None) -> bool:
    if not daily or date_to is None:
        return False
    weekly = _weekly_trend(daily)
    data_start = min((_parse_daily_date(day["date"]) for day in daily), default=None)
    first_partial = data_start is not None and data_start.weekday() != 0
    complete = [
        i
        for i, week in enumerate(weekly)
        if not (i == 0 and first_partial) and not _week_is_in_progress(week, date_to)
    ]
    return len(complete) >= 2


def _is_today(data: Mapping[str, Any]) -> bool:
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    cube = data.get("cube")
    today_str = cube.get("today") if isinstance(cube, Mapping) else None
    return bool(date_from and date_from == date_to and today_str and date_from == str(today_str))


def _trend_context(data: Mapping[str, Any], date_to: date | None) -> tuple[bool, bool, bool]:
    daily = data.get("daily_trend", [])
    has_weekly = _has_weekly_chart(daily, date_to)
    cube = data.get("cube")
    if isinstance(cube, Mapping):
        start = str(data.get("date_from", daily[0]["date"] if daily else ""))
        end = str(data.get("date_to", daily[-1]["date"] if daily else ""))
        if start and end:
            days, selected_from = daily_chart_days(cube, start, end)
            _days, agents = daily_usage(cube, days)
            totals = [sum(agent["tokens"][i] for agent in agents) for i in range(len(days))]
            has_chart = bool(days and max(totals, default=0) > 0)
            has_background = has_chart and any(day < selected_from for day in days)
            has_avg_line = has_chart and start == end and usual_day(data) is not None
            return has_background, has_avg_line, has_weekly
    return False, False, has_weekly


def _trend_ascii(daily: list[DailyTrendPoint], lang: str, date_to: date) -> str:
    weekly = _weekly_trend(daily)
    step, ceiling = weekly_scale(max((int(week["tokens"]) for week in weekly), default=0))
    data_start = min((_parse_daily_date(day["date"]) for day in daily), default=None)
    first_partial = data_start is not None and data_start.weekday() != 0
    complete = [
        i
        for i, week in enumerate(weekly)
        if not (i == 0 and first_partial) and not _week_is_in_progress(week, date_to)
    ]
    if len(complete) < 2:
        return ""
    peak = max(complete, key=lambda i: int(weekly[i]["tokens"]), default=-1)
    latest = complete[-1] if complete else -1
    if peak >= 0 and not weekly[peak]["tokens"]:
        peak = latest = -1
    # On narrow columns the number would cover a taller neighbour.
    latest_label_fits = len(weekly) <= 16 or all(
        int(week["tokens"]) <= int(weekly[latest]["tokens"])
        for week in weekly[max(0, latest - 1) : latest + 2]
    )
    tick_indices = {math.floor(i * (len(weekly) - 1) / 7 + 0.5) for i in range(8)}
    rows = []
    xlabels = []
    for idx, week in enumerate(weekly):
        tokens = int(week["tokens"])
        cost = float(week["cost"])
        week_start = _week_start(week)
        week_end = min(date.fromisocalendar(int(week["year"]), int(week["week"]), 7), date_to)
        if data_start is not None:
            week_start = max(week_start, data_start)
        delta_html = '<span class="delta flat"></span>'
        if idx == len(weekly) - 1 and _week_is_in_progress(week, date_to):
            delta_html = (
                f'<span class="delta flat">{_escape(_t(lang, "trend_week_in_progress"))}</span>'
            )
        elif idx > 0 and not (idx == 1 and first_partial):
            delta_class, delta_label = _trend_delta(tokens, int(weekly[idx - 1]["tokens"]), lang)
            delta_html = f'<span class="delta {delta_class}">{_escape(delta_label)}</span>'
        partial_label = ""
        if idx == 0 and (week_end - week_start).days < 6:
            partial_label = " · " + _t(
                lang, "trend_partial_week", days=(week_end - week_start).days + 1
            )
        label = f"{week_start:%m/%d}–{week_end:%m/%d}{partial_label}"
        delta_text = re.sub("<[^>]+>", "", delta_html)
        tooltip = _escape(
            f"{week_start.isoformat()} – {week_end.isoformat()}{partial_label} · {_fmt_tokens(tokens)} · {_fmt_cost(cost)}"
            + (f" · {html.unescape(delta_text)}" if delta_text else "")
        )
        partial = idx not in complete
        classes = "weekly-column" + (" partial" if partial else " peak" if idx == peak else "")
        labelled = idx == peak or (idx == latest and latest_label_fits)
        number = f"<strong>{_fmt_tokens(tokens)}</strong>" if labelled else ""
        rows.append(
            f'<div class="trend-row {classes}" title="{tooltip}" style="height:{format_percent(tokens / ceiling * 100, 2)}" tabindex="0">'
            f'<span class="week">{_escape(label)}</span><em>{_fmt_tokens(tokens)}</em>{delta_html}{number}</div>'
        )
        xlabels.append(
            f"<span>{week_start:%m/%d}</span>" if idx in tick_indices else "<span></span>"
        )
    if not rows:
        return _empty_line(_t(lang, "empty_daily"))

    intervals = ceiling // step
    heading = (
        _t(lang, "title_trend_peak_week", date=_week_start(weekly[peak]).strftime("%m/%d"))
        if len(complete) >= 2 and peak >= 0
        else _t(lang, "weekly_chart_title")
    )
    grid = "".join(
        f'<div class="weekly-grid{(" zero" if i == 0 else "")}" style="bottom:{format_percent(i / intervals * 100, 2)}"><span>{format_axis_tokens(step * i)}</span></div>'
        for i in range(intervals + 1)
    )
    comparable = weekly[1:] if first_partial else weekly
    return (
        f'<div class="trend"><p class="cache-heading weekly-heading">{_escape(heading)}</p><div class="weekly-chart"><div class="weekly-ygrid" aria-hidden="true">{grid}</div>'
        f'<div class="weekly-columns" style="--weeks:{len(weekly)}">{"".join(rows)}</div>'
        f'<div class="weekly-xlabels" style="--weeks:{len(weekly)}" aria-hidden="true">{"".join(xlabels)}</div></div>'
        f'<div class="weekly-note">● {_escape(_t(lang, "trend_incomplete_week"))}</div>'
        f'<div class="trend-summary">{_escape(_trend_summary(comparable, lang, date_to))}</div></div>'
    )


def _render_persona_section(data: Mapping[str, Any], lang: str) -> str:
    persona = data.get("persona")
    histogram = persona.get("hour_histogram", []) if isinstance(persona, Mapping) else []
    if not isinstance(histogram, list):
        histogram = []
    values = [max(0, int(value)) if isinstance(value, int) else 0 for value in histogram[:24]]
    values.extend([0] * (24 - len(values)))
    max_count = max(values)
    if not max_count:
        return _section(
            _t(lang, "persona_section"), _empty_line(_t(lang, "persona_empty")), "persona-section"
        )

    peaks = sorted(
        (hour for hour, count in enumerate(values) if count), key=lambda hour: (-values[hour], hour)
    )[:2]
    h2 = _t(lang, "persona_title_second", h2=f"{peaks[1]:02d}:00") if len(peaks) > 1 else ""
    title = _t(lang, "persona_title", h1=f"{peaks[0]:02d}:00", h2=h2)
    bars = []
    for hour, count in enumerate(values):
        height = max(6, math.floor(count / max_count * 100 + 0.5)) if count else 0
        class_name = "persona-hour is-peak" if hour in peaks else "persona-hour"
        bars.append(
            f'<div class="{class_name}" title="{hour:02d}:00 {count}"'
            f' aria-label="{hour:02d}:00 {count}">'
            f'<span style="height:{height}%"></span><em>{hour:02d}</em></div>'
        )
    body = (
        '<div class="persona-card">'
        f"<h3>{_escape(_t(lang, 'persona_active_hours'))}</h3>"
        f'<div class="persona-hours">{"".join(bars)}</div>'
        f'<div class="persona-peak">{_escape(_t(lang, "persona_peak", count=f"{max_count:,}", hour=f"{peaks[0]:02d}:00–{peaks[0] + 1:02d}:00"))}</div></div>'
    )
    return _section(title, body, "persona-section")


def _tools_body(
    subs: list[dict[str, str | None]],
    agents: list[AgentReportRow],
    grouped_models: list[dict[str, Any]],
    lang: str,
) -> str:
    """One card per tool, joining subscription plan with usage by tool name."""
    by_name = {str(sub.get("agent", "")): sub for sub in subs}
    seen: set[str] = set()
    rows: list[str] = []
    unattributed_rows: list[str] = []
    models_by_agent = {
        str(group.get("agent_id", "")): group.get("models", []) for group in grouped_models
    }
    cost_known_by_agent = {
        str(group.get("agent_id", "")): bool(group.get("cost_known", True))
        for group in grouped_models
    }

    def _plan_html(sub: dict[str, str | None] | None) -> str:
        if not sub:
            return ""
        plan = sub.get("plan")
        since = sub.get("since")
        since_html = (
            f'<span class="sub-since" data-mask>{_escape(_t(lang, "sub_since"))} {_escape(since)}</span>'
            if since
            else ""
        )
        plan_html = f'<span class="sub-plan">{_escape(str(plan))}</span>' if plan else ""
        return plan_html + since_html

    def _has_sub_meta(sub: dict[str, str | None] | None) -> bool:
        return bool(sub and (sub.get("plan") or sub.get("since")))

    peak = max(
        (int(agent["tokens"]) for agent in agents if not is_unattributed(agent["id"])),
        default=0,
    )
    highlighted = False
    for agent in agents:
        if int(agent.get("tokens", 0)) <= 0 and float(agent.get("cost", 0)) <= 0:
            continue
        unattributed = is_unattributed(agent["id"])
        target_rows = unattributed_rows if unattributed else rows
        name = (
            _t(lang, "unattributed_tools") if unattributed else _display_name(agent["name"], lang)
        )
        seen.add(str(agent["name"]))
        models = models_by_agent.get(str(agent["id"]), [])
        color = (
            "var(--chart-neutral)"
            if unattributed
            else "var(--chart-accent)"
            if not highlighted and int(agent["tokens"]) == peak
            else None
        )
        highlighted = highlighted or (not unattributed and color is not None)
        detail = (
            f'<small><span class="tokens" data-label="{_escape(_t(lang, "tokens"))}">{_fmt_tokens(int(agent["tokens"]))}</span>'
            f'<span class=""> · </span><span class="cost" data-label="{_escape(_t(lang, "cost"))}">{_fmt_cost(float(agent["cost"]) if cost_known_by_agent.get(str(agent["id"]), True) else None)}</span></small>'
        )
        arrow = '<span class="arrow">▸</span>' if models else ""
        target_rows.append(
            f'<div class="tool-row{(" model-group" if models else "")}" data-agent-id="{_escape(agent["id"])}">'
            f'<div class="tool-head hlabel">{arrow}<span class="sub-agent">{_escape(name)}</span>'
            f'<small class="tool-plan">{_plan_html(by_name.get(str(agent["name"])))}</small></div>'
            f"{render_lane(float(agent['pct']), format_percent(float(agent['pct'])), detail, color)}</div>"
        )
        target_rows.extend(
            _rank_line(
                _display_name(model["model"], lang),
                float(model["pct"]),
                int(model["tokens"]),
                None if not model.get("cost_known", True) else float(model["cost"]),
                lang,
                row_class="model-child",
                hidden=True,
            )
            for model in models
        )
    for sub_name, sub in by_name.items():
        if sub_name in seen or not sub_name or not _has_sub_meta(sub):
            continue
        rows.append(
            '<div class="tool-row"><div class="tool-head hlabel">'
            f'<span class="sub-agent">{_escape(sub_name)}</span>'
            f'<small class="tool-plan">{_plan_html(sub)}</small></div></div>'
        )
    rows.extend(unattributed_rows)
    if not rows:
        return _empty_line(_t(lang, "sub_empty"))
    return f'<div class="tools hchart">{"".join(rows)}</div>{render_axis()}'


def _peak_day(daily: list[DailyTrendPoint]) -> tuple[str, int] | None:
    if not daily:
        return None
    peak = min(daily, key=lambda day: (-int(day["tokens"]), _parse_daily_date(day["date"])))
    return str(peak["date"]), int(peak["tokens"])


def _narrative(data: ReportData, lang: str, is_empty: bool) -> str:
    cube = data.get("cube")
    if is_empty and not (isinstance(cube, Mapping) and first_token_date(cube) is not None):
        return _t(lang, "empty_state_hint")

    summary = data["summary"]
    total_tokens = int(summary["total_tokens"])
    if total_tokens <= 0:
        return _t(lang, "narrative_none")

    top_model = (
        data.get("by_model", [{}])[0].get("model", _t(lang, "unknown"))
        if data.get("by_model")
        else _t(lang, "unknown")
    )
    top_model_name = _display_name(top_model, lang)
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    total_days = max(1, int(summary.get("total_days") or 1))
    is_single_day = (date_from == date_to) if (date_from and date_to) else (total_days == 1)
    if not is_single_day:
        share = float(data["by_model"][0]["tokens"]) / total_tokens * 100 if data["by_model"] else 0
        return _t(
            lang,
            "narrative",
            top_model=top_model_name,
            pct=format_percent(share, 0).removesuffix("%"),
        )

    day_label = (
        _t(lang, "day_today")
        if _is_today(data)
        else _t(lang, "day_date", date=_parse_daily_date(date_from).strftime("%m/%d"))
    )
    usual = usual_day(data)
    if usual is None:
        return _t(lang, "narrative_day_plain", day=day_label, top_model=top_model_name)

    ratio = total_tokens / usual.tokens
    if ratio >= 1.15:
        ratio_str = format_percent(ratio, 1).removesuffix("%")
        return _t(
            lang,
            "narrative_day_over",
            day=day_label,
            ratio=ratio_str,
            top_model=top_model_name,
        )
    if ratio >= 0.85:
        return _t(lang, "narrative_day_near", day=day_label, top_model=top_model_name)
    pct_str = format_percent(ratio * 100, 0).removesuffix("%")
    return _t(
        lang,
        "narrative_day_under",
        day=day_label,
        pct=pct_str,
        top_model=top_model_name,
    )


# 日期、模型名這類帶連字號的字，在手機上會從連字號處折成兩行。
_NOWRAP_TOKEN = re.compile(r"([\w.]+(?:-[\w.]+)+)", re.ASCII)


def _nowrap_html(text: str) -> str:
    return "".join(
        f'<span class="nowrap">{html.escape(part)}</span>' if index % 2 else html.escape(part)
        for index, part in enumerate(_NOWRAP_TOKEN.split(text))
    )


def _cost_value(cost_usd: float, lang: str) -> tuple[str, str]:
    main = _fmt_cost(cost_usd)
    return main, ""


# key, label, value, small print, exact figure shown on hover
_Card = tuple[str, str, str, str, str]


def _render_cards_section(cards: list[_Card], *, interactive: bool = False) -> str:
    rendered = []
    for key, label, value, sub, exact in cards:
        card_key = f' data-card="{key}"' if interactive else ""
        exact_attr = f' title="{html.escape(exact)}"' if exact else ""
        sub_html = f"<i>{html.escape(sub)}</i>" if sub else ""
        rendered.append(
            f'<div class="card"{card_key}><span>{html.escape(label)}</span>'
            f"<b{exact_attr}>{html.escape(value)}</b>{sub_html}</div>"
        )
    return f'<section class="cards">{"".join(rendered)}</section>'


def _quota_card(data: Mapping[str, Any], lang: str) -> _Card | None:
    """Show the most used weekly quota; the split below lists the others."""
    outlook = data.get("quota_outlook")
    if not isinstance(outlook, list) or not outlook:
        return None
    top = outlook[0]
    pct = format_percent(float(top["used_pct"]), 0)
    if pct == "0%":
        return None
    resets = datetime.fromisoformat(top["resets_at"]).astimezone()
    return (
        "quota",
        _t(lang, "kpi_quota"),
        f"{top['quota']} {pct}",
        _t(lang, "kpi_quota_resets", time=f"{resets:%m/%d %H:%M}"),
        "",
    )


def _delta_sub(current: float, prev: float, lang: str, *, usual_week: bool = False) -> str:
    if prev <= 0:
        return ""
    pct = _round_half_away((current - prev) / prev * 100)
    if pct == 0:
        return _t(lang, "kpi_same_as_usual_week" if usual_week else "kpi_same_as_prev")
    arrow = "↑" if pct > 0 else "↓"
    label = _t(lang, "kpi_vs_usual_week" if usual_week else "kpi_vs_prev_period")
    return f"{arrow}{abs(pct)}% {label}"


def _idle_days_text(idle_days: int, lang: str) -> str:
    return _t(lang, "kpi_idle_days", days=idle_days) if idle_days > 0 else _t(lang, "kpi_every_day")


def _summary_cards(data: ReportData, lang: str) -> list[_Card]:
    summary = data["summary"]
    comparison = data["comparison"]
    total_tokens = int(summary["total_tokens"])
    cost_usd = float(summary["cost_usd"])
    total_days = int(summary["total_days"])
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    is_single_day = (date_from == date_to) if (date_from and date_to) else (total_days <= 1)
    usual = usual_day(data) if is_single_day else None
    cost_main, _ = _cost_value(cost_usd, lang)

    tokens_lines: list[str] = []
    cost_lines: list[str] = []
    if not is_single_day and comparison.get("has_prev"):
        usual_week = bool(comparison.get("usual_week"))
        tokens_delta = _delta_sub(
            total_tokens, float(comparison.get("prev_tokens", 0)), lang, usual_week=usual_week
        )
        if tokens_delta:
            tokens_lines.append(tokens_delta)
        cost_delta = _delta_sub(
            cost_usd, float(comparison.get("prev_cost", 0)), lang, usual_week=usual_week
        )
        if cost_delta:
            cost_lines.append(cost_delta)
    elif usual is not None:
        tokens_lines.append(
            _t(lang, "kpi_usual", value=_fmt_tokens(_round_half_away(usual.tokens)))
        )
        cost_lines.append(
            _t(lang, "kpi_usual", value=_fmt_cost(_round_half_away(usual.cost * 10_000) / 10_000))
        )
    cube = data.get("cube")
    if not is_single_day and total_tokens > 0:
        days = (
            recorded_days(cube, date_from, date_to)
            if isinstance(cube, Mapping) and date_from and date_to
            else None
        )
        average = _round_half_away(total_tokens / (days or total_days))
        tokens_lines.append(_t(lang, "kpi_average", value=_fmt_tokens(average)))
    unpriced_tokens = (
        pricing_usage(cube)[1]
        if isinstance(cube, Mapping)
        else sum(
            int(model["tokens"])
            for model in data["by_model"]
            if not model.get("cost_known", True) and int(model["tokens"]) > 0
        )
    )
    unpriced_pct = format_percent(unpriced_tokens / total_tokens * 100, 0) if total_tokens else "0%"
    if unpriced_pct != "0%":
        cost_lines.append(_t(lang, "kpi_cost_unpriced", pct=unpriced_pct.removesuffix("%")))

    cards: list[_Card] = [
        (
            "tokens",
            _t(lang, "kpi_tokens"),
            f"≈ {_fmt_tokens(total_tokens)}",
            "\n".join(tokens_lines),
            f"{total_tokens:,}",
        ),
        (
            "cost",
            _t(lang, "kpi_cost"),
            cost_main,
            "\n".join(cost_lines),
            "",
        ),
    ]

    if not is_single_day:
        cards.append(
            (
                "active",
                _t(lang, "kpi_active"),
                _t(lang, "kpi_active_value", active=int(summary["active_days"]), total=total_days),
                _idle_days_text(total_days - int(summary["active_days"]), lang),
                "",
            )
        )
    if isinstance(cube, Mapping) and date_to == cube.get("today"):
        quota = _quota_card(data, lang)
        if quota is not None:
            cards.append(quota)

    return cards


def _date_filter(data: Mapping[str, Any], lang: str) -> str:
    cube = data.get("cube")
    if not isinstance(cube, Mapping):
        return ""
    dates = cube.get("dates")
    if not isinstance(dates, list) or not dates:
        return ""
    date_min = _escape(min(dates[0], cube.get("date_from") or dates[0]))
    date_max = _escape(max(dates[-1], cube.get("today") or dates[-1]))
    buttons = "".join(
        f'<button type="button" data-range="{key}">{_escape(_t(lang, label))}</button>'
        for key, label in (
            ("today", "range_today"),
            ("last7", "range_last7"),
            ("last30", "range_last30"),
            ("month", "range_month"),
            ("all", "range_all"),
        )
    )
    # cube.dates may start on a Claude Code activity-only day; per-tool records start at
    # the first usage row.
    rows = cube.get("rows") or []
    usage_start = dates[min(int(row[0]) for row in rows)] if rows else dates[0]
    earlier = any(
        str(cell.get("date", "")) < str(usage_start) and int(cell.get("tokens", 0)) > 0
        for week in data.get("contribution", {}).get("weeks", [])
        for cell in week
    )
    history_note = (
        f'<p class="composition-hint" data-history-note hidden>{_escape(_t(lang, "history_scope", date=usage_start))}</p>'
        if earlier
        else ""
    )
    return (
        '<div class="date-filter" data-date-filter>'
        f'<div class="date-shortcuts">{buttons}</div>'
        '<div class="date-inputs">'
        f'<label>{_escape(_t(lang, "date_from"))}<input type="date" data-date-from min="{date_min}" max="{date_max}"></label>'
        f'<label>{_escape(_t(lang, "date_to"))}<input type="date" data-date-to min="{date_min}" max="{date_max}"></label>'
        f"</div></div>{history_note}"
    )


def _render_header(
    data: ReportData, lang: str, title: str, generated_at: str, is_empty: bool
) -> str:
    period_attr = " data-report-period" if isinstance(data.get("cube"), Mapping) else ""
    period = f'<span class="nowrap"{period_attr}>{html.escape(str(data["period_label"]))}</span>'
    date_filter_html = ""
    return f"""<header>
    <div>
      <div class="eyebrow"><span>$ usage report</span> --period {period}<span class="cursor">_</span></div>{date_filter_html}
      <h1>{html.escape(title)}</h1>
      <p class="narrative">{_nowrap_html(_narrative(data, lang, is_empty))}</p>
    </div>
    <div class="header-actions">
      <div class="meta">{html.escape(_t(lang, "generated"))} {html.escape(generated_at)}<br>usage {_escape(_t(lang, "version"))} {_escape(_version())}</div>
      <div class="header-buttons">
        <button class="share-trigger" type="button" data-theme-toggle data-light-label="{html.escape(_t(lang, "theme_light"))}" data-dark-label="{html.escape(_t(lang, "theme_dark"))}" data-light-aria="{html.escape(_t(lang, "theme_switch_light"))}" data-dark-aria="{html.escape(_t(lang, "theme_switch_dark"))}" aria-label="{html.escape(_t(lang, "theme_switch_light"))}"><span data-theme-icon aria-hidden="true">☀</span><span data-theme-label>{html.escape(_t(lang, "theme_light"))}</span></button>
      <button class="share-trigger" type="button" data-share-open><span aria-hidden="true">↗</span>{html.escape(_t(lang, "share_button_label"))}</button>
      </div>
    </div>
  </header>"""


def _render_share_dialog(lang: str) -> str:
    return f"""<dialog class="share-dialog" data-share-dialog>
    <div class="share-modal">
      <button class="share-close" type="button" data-share-close aria-label="{html.escape(_t(lang, "share_close"))}">×</button>
      <h2>{html.escape(_t(lang, "share_modal_title"))}</h2>
      <section class="share-section">
        <h3>{html.escape(_t(lang, "share_file_title"))}</h3>
        <label class="share-file-mask"><input type="checkbox" data-share-file-mask checked> {html.escape(_t(lang, "share_file_mask_toggle"))}</label>
        <div class="share-file-actions">
          <button class="share-action" type="button" data-share-file="download"><span class="share-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12m0 0 4-4m-4 4-4-4M5 19h14"/></svg></span>{html.escape(_t(lang, "share_download_html"))}</button>
          <button class="share-action" type="button" data-share-file="csv"><span class="share-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20V10h4v10M10 20V4h4v16M16 20v-7h4v7M3 20h18"/></svg></span>{html.escape(_t(lang, "share_download_csv"))}</button>
          <button class="share-action" type="button" data-share-file="png"><span class="share-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9" r="1.5"/><path d="m4 17 5-5 4 4 2-2 5 5"/></svg></span>{html.escape(_t(lang, "share_download_png"))}</button>
        </div>
        <p class="share-file-hint">{html.escape(_t(lang, "share_file_hint"))}</p>
      </section>
      <div class="share-toast" data-share-toast role="status" aria-live="polite"></div>
    </div>
  </dialog>"""


def _render_project_section(data: Mapping[str, Any], lang: str) -> str:
    projects = project_chart_rows(data)
    unattributed = [p for p in projects if p.get("is_unattributed")]
    projects = [p for p in projects if not p.get("is_unattributed")]
    total = int(data.get("summary", {}).get("total_tokens", 0))
    projects = [
        project
        for index, project in enumerate(projects[:10])
        if index < 3 or int(project["tokens"]) * 100 >= total
    ]
    remainder = total - sum(int(project["tokens"]) for project in projects + unattributed)
    if remainder > 0:
        cost = max(
            0.0,
            float(data.get("summary", {}).get("cost_usd", 0))
            - sum(float(project["cost"]) for project in projects + unattributed),
        )
        projects.append(
            {
                "project": _t(lang, "project_others"),
                "tokens": remainder,
                "cost": cost,
                "cost_known": other_projects_cost_known(data, projects),
                "is_other": True,
            }
        )
    projects.extend(unattributed)
    cube = data.get("cube")
    cube_projects = cube.get("projects", []) if isinstance(cube, Mapping) else []
    project_indices = {str(project): index for index, project in enumerate(cube_projects)}
    project_rows = [
        _rank_line(
            _t(lang, "unattributed_projects")
            if project.get("is_unattributed")
            else _display_name(project["project"], lang),
            int(project["tokens"]) / total * 100 if total else 0.0,
            int(project["tokens"]),
            None if not project.get("cost_known", True) else float(project["cost"]),
            lang,
            (
                "var(--chart-neutral)"
                if project.get("is_other") or project.get("is_unattributed")
                else "var(--chart-accent)"
                if index == 0
                else None
            ),
            show_share=True,
            data_attributes=(
                {"project-other": "true"}
                if project.get("is_other")
                else (
                    {"project-index": project_indices[str(project["project"])]}
                    if str(project["project"]) in project_indices
                    and not project.get("is_unattributed")
                    else None
                )
            ),
        )
        for index, project in enumerate(projects)
    ]
    project_rows_html = "".join(project_rows)
    project_body = (
        f'<div class="rank-list hchart">{project_rows_html}</div>{render_axis()}'
        if project_rows
        else _empty_line(_t(lang, "empty_projects"))
    )
    return _data_section(data, lang, "projects", project_body, "project-section")


def _render_tools_section(data: Mapping[str, Any], lang: str) -> str:
    tools_body = _tools_body(
        data.get("subscriptions", []),
        data.get("by_agent", []),
        data.get("by_agent_model", []),
        lang,
    )
    return _data_section(data, lang, "tools", tools_body, "tools-section")


def _cache_hit_rate(row: Mapping[str, Any]) -> float | None:
    cache_read = int(row.get("cache_read_tokens", 0))
    context_tokens = (
        int(row.get("input_tokens", 0)) + int(row.get("cache_creation_tokens", 0)) + cache_read
    )
    return None if context_tokens == 0 else cache_read / context_tokens * 100


def _render_composition_section(data: Mapping[str, Any], lang: str) -> str:
    summary = data.get("summary", {})
    parts = [
        ("input", int(summary.get("input_tokens", 0))),
        ("output", int(summary.get("output_tokens", 0))),
        ("cache_write", int(summary.get("cache_creation_tokens", 0))),
        ("cache_read", int(summary.get("cache_read_tokens", 0))),
    ]
    total = sum(tokens for _key, tokens in parts)
    missing = max(0, int(summary.get("total_tokens", 0)) - total)
    if total <= 0 and not missing:
        return ""
    ordered = sorted(
        ((key, tokens) for key, tokens in parts if tokens > 0), key=lambda item: -item[1]
    )
    segments = []
    legends = []
    for index, (key, tokens) in enumerate(ordered):
        pct = tokens / total * 100
        label = format_percent(pct)
        segments.append(
            f'<div class="stack-segment stack-{index}" style="flex:{tokens}">'
            f"{label if index == 0 else ''}</div>"
        )
        legends.append(
            f'<span class="composition-item"><i class="stack-{index}"></i>'
            f'<span><span class="name">{_escape(_t(lang, f"composition_{key}"))}</span><span class=""> </span>'
            f'<span class="pct">{label}</span><span class="">（</span><span class="tokens">{_fmt_tokens(tokens)}</span><span class="">）</span></span></span>'
        )
    agent_rows = []
    for agent in sorted(
        data.get("by_agent", []),
        key=lambda row: (_cache_hit_rate(row) is None, -(_cache_hit_rate(row) or 0.0)),
    ):
        rate = _cache_hit_rate(agent)
        label = "—" if rate is None else format_percent(rate)
        agent_rows.append(
            '<div class="rank-line"><div class="hlabel">'
            f'<span class="name">{_escape(_display_name(agent["name"], lang))}</span></div>'
            f"{render_lane(rate or 0, label)}</div>"
        )
    body = (
        f'<div class="composition-stack">{"".join(segments)}</div>'
        f'<div class="rank-list composition-legend">{"".join(legends)}</div>'
        f'<p class="composition-hint" data-composition-missing{(" hidden" if not missing else "")}>{_escape(_t(lang, "composition_missing", tokens=_fmt_tokens(missing)))}</p>'
        f'<p class="cache-heading">{_escape(_t(lang, "composition_hit_rate"))}</p>'
        f'<p class="composition-hint">{_escape(_t(lang, "composition_hint"))}</p>'
        f'<div class="rank-list hchart cache-chart">{"".join(agent_rows)}</div>{render_axis()}'
    )
    return _data_section(
        data,
        lang,
        "composition",
        body,
        "composition-section",
    )


def _render_insight_note(
    component: dict[str, Any], lang: str, mask_labels: Mapping[str, str]
) -> str:
    return (
        f'<div class="insight-note"><b>{_escape(_insight_lead(component))}</b> <span>'
        f"{_t(lang, component['key'], **_insight_kwargs(component, lang, mask_labels))}"
        "</span></div>"
    )


def _insight_lead(component: Mapping[str, Any]) -> str:
    """Return the figure shown large before the sentence."""
    if "ratio" in component:
        ratio = float(component["ratio"])
        if ratio >= 2:
            return format_percent(ratio, 1).removesuffix("%") + "×"
        return f"{'↑' if ratio > 1 else '↓'}{_round_half_away(abs(ratio - 1) * 100)}%"
    if "mean_multiplier" in component:
        return format_percent(float(component["mean_multiplier"]), 1).removesuffix("%") + "×"
    return format_percent(float(component["pct"]), 0)


def _insight_kwargs(
    component: dict[str, Any], lang: str, mask_labels: Mapping[str, str]
) -> dict[str, object]:
    kwargs: dict[str, object] = {}
    for key, value in component.items():
        if key in {"key", "type", "direction", "delta_pct", "ratio", "mean_multiplier"}:
            continue
        if key == "tokens" or key == "mean_tokens":
            kwargs[key] = _fmt_tokens(int(value))
        elif key in {"base", "cur", "recent"}:
            kwargs[key] = _fmt_tokens(_round_half_away(float(value)))
        elif key == "than":
            kwargs[key] = _t(lang, value)
        elif key == "cost_usd":
            kwargs[key] = _fmt_cost(float(value))
        elif key in {"share", "pct", "prev_pct"}:
            kwargs[key] = format_percent(float(value), 0).removesuffix("%")
        elif key in {"project", "project2"}:
            kwargs[key] = (
                f'<span class="insight-project" '
                f'data-mask-as="{_escape(mask_labels.get(str(value), "Project"))}">'
                f"{_escape(value)}</span>"
            )
        elif key in {"model", "higher_model", "lower_model", "date"}:
            kwargs[key] = _escape(value)
        else:
            kwargs[key] = value
    return kwargs


_MAX_INSIGHTS = 3


def _render_insight_surface(data: Mapping[str, Any], lang: str) -> str:
    from analyzer.insights import build_insights

    components = build_insights(dict(data))
    quota, quota_visible = render_quota_notes(data, lang)
    components = components[: _MAX_INSIGHTS - quota_visible]
    ranked_projects = [
        project
        for project in project_chart_rows(data)
        if not project.get("is_unattributed") and not project.get("is_other")
    ]
    mask_labels = {
        str(project["project"]): f"Project {index}"
        for index, project in enumerate(ranked_projects[:10], start=1)
    }
    renderers = {
        "change": _render_insight_note,
        "spike": _render_insight_note,
        "recent": _render_insight_note,
        "shift": _render_insight_note,
        "pace_note": _render_insight_note,
    }
    body = "".join(
        renderer(component, lang, mask_labels)
        for component in components
        if (renderer := renderers.get(str(component.get("type")))) is not None
    )
    section = _section(_t(lang, "insights_section"), f"{quota}{body}", "insights-section")
    if body or quota_visible:
        return section
    # Keep the empty section in the page: another date range may have something to say.
    return section.replace("<section ", "<section hidden ", 1)


def _render_trend_section(data: Mapping[str, Any], lang: str, date_to: date) -> str:
    daily = data.get("daily_trend", [])
    chart = ""
    cube = data.get("cube")
    if isinstance(cube, Mapping):
        first = first_token_date(cube)
        if first is not None and first <= date_to.isoformat():
            daily = [point for point in daily if point["date"] >= first]
        usual = usual_day(data)
        chart = render_daily_chart(
            cube,
            lambda key: _t(lang, key),
            _fmt_tokens,
            _fmt_cost,
            date_from=str(data.get("date_from", "")) or None,
            date_to=str(data.get("date_to", "")) or None,
            usual_tokens=usual.tokens if usual is not None else None,
        )
    return _data_section(
        data,
        lang,
        "trend",
        f"{chart}{_trend_ascii(daily, lang, date_to)}",
        "trend-section",
        title_action=(
            render_daily_chart_toggle(lambda key: _t(lang, key))
            if isinstance(cube, Mapping)
            else ""
        ),
    )


def _render_pricing_section(data: Mapping[str, Any], lang: str) -> str:
    cube = data.get("cube")
    if not isinstance(cube, Mapping):
        return ""
    return render_pricing_section(
        cube,
        lambda key: _t(lang, key),
        _fmt_tokens,
        lambda value: _display_name(value, lang),
        "、" if lang.startswith("zh") else ", ",
    )


def _render_missing_usage(data: Mapping[str, Any], lang: str) -> str:
    dates = sorted(set(data.get("claude_missing_dates", [])))
    if not dates:
        return ""
    ranges: list[tuple[str, str]] = []
    start = end = dates[0]
    for day in dates[1:]:
        if (date.fromisoformat(day) - date.fromisoformat(end)).days == 1:
            end = day
        else:
            ranges.append((start, end))
            start = end = day
    ranges.append((start, end))
    separator = "、" if lang in {"zh-TW", "zh-CN", "ja"} else ", "
    range_text = separator.join(
        start if start == end else f"{start}–{end}" for start, end in ranges
    )
    body = _t(lang, "missing_usage_body", days=len(dates), ranges=range_text)
    return (
        '<section class="section missing-usage-section"><div class="prompt"><span>[usage]&gt;</span> '
        f'<span class="prompt-title">{_escape(_t(lang, "missing_usage_title"))}</span></div><div class="rule" aria-hidden="true">'
        "────────────────────────────────────────────────────────</div>"
        f'<p class="pricing-hint">{_escape(body)}</p></section>'
    )


def _render_appendix(data: Mapping[str, Any], lang: str) -> str:
    composition = _render_composition_section(data, lang).strip()
    pricing = _render_pricing_section(data, lang)
    missing = _render_missing_usage(data, lang)
    if not composition and not pricing and not missing:
        return ""
    return (
        '<details class="report-appendix">'
        f'<summary><span>[usage]&gt;</span> {_escape(_t(lang, "appendix_title"))}<span class="appendix-desc">{_escape(_t(lang, "appendix_desc"))}</span><i class="appendix-caret" aria-hidden="true">▸</i></summary>'
        f"{composition}{pricing}{missing}"
        "</details>"
    )


def _render_contribution_section(data: Mapping[str, Any], lang: str) -> str:
    contribution = data.get("contribution")
    if not isinstance(contribution, dict) or int(contribution.get("active_days", 0)) <= 0:
        return ""

    raw_weeks = contribution.get("weeks", [])
    weeks = [week for week in raw_weeks if isinstance(week, list) and len(week) == 7]
    if not weeks:
        return ""

    month_labels: list[str] = []
    labeled_month: int | None = None
    last_label_col = -3
    for col, week in enumerate(weeks):
        parsed = _parse_daily_date(week[3].get("date", ""))
        label = ""
        if parsed.month != labeled_month and col - last_label_col >= 3:
            label = _month_label(parsed.month, lang)
            last_label_col = col
            labeled_month = parsed.month
        month_labels.append(label)

    grid_cells: list[str] = []
    for week in weeks:
        for cell in week:
            cell_date = str(cell.get("date", ""))
            tokens = int(cell.get("tokens", 0))
            level = max(0, min(4, int(cell.get("level", 0))))
            title = _t(lang, "contribution_cell_title", date=cell_date, tokens=_fmt_int(tokens))
            grid_cells.append(
                f'<span class="contribution-cell level-{level}" title="{_escape(title)}" '
                f'aria-label="{_escape(title)}"></span>'
            )

    busiest_day = contribution.get("busiest_day")
    busiest_value = "—"
    if isinstance(busiest_day, dict):
        busiest_value = (
            f"{_escape(busiest_day.get('date', ''))} · "
            f"{_escape(_fmt_tokens(int(busiest_day.get('tokens', 0))))}"
        )

    days_unit = _escape(_t(lang, "contribution_days_unit"))
    current_days = int(contribution.get("current_streak", 0))
    longest_days = int(contribution.get("longest_streak", 0))
    stats: list[tuple[str, str]] = []
    if current_days < 7:
        stats.append(
            (
                _t(lang, "contribution_current_streak"),
                f"{_escape(_fmt_int(current_days))} {days_unit}",
            )
        )
    if longest_days > current_days:
        stats.append(
            (
                _t(lang, "contribution_longest_streak"),
                f"{_escape(_fmt_int(longest_days))} {days_unit}",
            )
        )
    stats.append(
        (
            _t(lang, "wrapped_active_days"),
            _escape(_fmt_int(int(contribution.get("active_days", 0)))),
        )
    )
    stats.append((_t(lang, "contribution_busiest_day"), busiest_value))
    stats_html = "".join(
        f'<div class="contribution-stat"><span>{_escape(label)}</span><b>{value}</b></div>'
        for label, value in stats
    )
    month_html = "".join(f"<span>{_escape(label)}</span>" for label in month_labels)
    legend_cells = "".join(
        f'<span class="contribution-cell level-{level}" aria-hidden="true"></span>'
        for level in range(5)
    )
    body = (
        '<div class="contribution-wrap">'
        f'<div class="contribution-heatmap" style="--weeks:{len(weeks)}">'
        f'<div class="contribution-months">{month_html}</div>'
        '<div class="contribution-board">'
        '<div class="contribution-days">'
        "<span></span>"
        f"<span>{_escape(_t(lang, 'contribution_mon'))}</span>"
        "<span></span>"
        f"<span>{_escape(_t(lang, 'contribution_wed'))}</span>"
        "<span></span>"
        f"<span>{_escape(_t(lang, 'contribution_fri'))}</span>"
        "<span></span>"
        "</div>"
        f'<div class="contribution-grid">{"".join(grid_cells)}</div>'
        "</div>"
        '<div class="contribution-legend">'
        f"<span>{_escape(_t(lang, 'contribution_less'))}</span>"
        f"{legend_cells}"
        f"<span>{_escape(_t(lang, 'contribution_more'))}</span>"
        "</div>"
        "</div>"
        f'<div class="contribution-stats">{stats_html}</div>'
        "</div>"
    )
    return _section(
        (
            _t(lang, "title_streak", days=int(contribution["current_streak"]))
            if int(contribution.get("current_streak", 0)) >= 7
            else _t(lang, "contribution_section", weeks=len(weeks))
        ),
        body,
        "contribution-section",
        before_prompt=(
            f'<p class="fixed-group-note">{_escape(_t(lang, "fixed_group_note"))}</p>'
            if isinstance(data.get("cube"), Mapping)
            else ""
        ),
    )


def _render_wrapped_section(data: Mapping[str, Any], lang: str) -> str:
    wrapped = data.get("wrapped")
    if not isinstance(wrapped, dict):
        return ""

    beast = wrapped.get("beast")
    if beast not in {"phoenix", "dragon"}:
        return ""

    beast_name = _t(lang, f"wrapped_beast_{beast}_title")
    claude = int(wrapped.get("claude_tokens", 0))
    codex = int(wrapped.get("codex_tokens", 0))
    winner, other = (claude, codex) if beast == "phoenix" else (codex, claude)
    suffix = "_dominant" if winner > 0 and winner >= 2 * other else ""
    beast_caption = _t(lang, f"wrapped_beast_{beast}_caption{suffix}")
    cost_note = (
        _t(lang, "wrapped_cost_scope", date=wrapped["cost_recorded_from"])
        if wrapped.get("cost_recorded_from")
        else _t(lang, "wrapped_cost_no_records")
    )
    books = _estimate_books(int(wrapped.get("total_tokens", 0)))
    top_project = _display_name(wrapped.get("top_project"), lang)
    top_model = _display_name(wrapped.get("top_model"), lang)
    body = (
        '<div class="wrapped-card">'
        '<div class="wrapped-copy">'
        f'<div class="wrapped-kicker">{_escape(_t(lang, "wrapped_year_badge", year=wrapped.get("year_label", "")))}</div>'
        f"<h3>{_escape(beast_name)}</h3>"
        f'<p class="wrapped-beast-line">{_escape(beast_caption)}</p>'
        f'<div class="wrapped-total">{_escape(_fmt_int(int(wrapped.get("total_tokens", 0))))}</div>'
        f'<p class="wrapped-total-label">{_escape(_t(lang, "wrapped_total_tokens"))}</p>'
        f'<p class="wrapped-analogy">{_escape(_t(lang, "wrapped_books_equivalent", books=_fmt_int(books)))}</p>'
        f'<p class="composition-hint">{_escape(_t(lang, "wrapped_books_hint"))}</p>'
        "</div>"
        '<div class="wrapped-art">'
        f'<img src="{_escape(_sprite_data_uri(str(beast)))}" alt="{_escape(beast_name)}">'
        "</div>"
        '<div class="wrapped-metrics">'
        f'<div class="wrapped-metric"><span>{_escape(_t(lang, "wrapped_total_cost"))}</span><b>{_escape(_fmt_cost(float(wrapped.get("total_cost", 0.0))))}</b><small>{_escape(cost_note)}</small></div>'
        f'<div class="wrapped-metric"><span>{_escape(_t(lang, "wrapped_top_model"))}</span><b>{_escape(top_model)}</b></div>'
        f'<div class="wrapped-metric"><span>{_escape(_t(lang, "wrapped_top_project"))}</span><b data-mask>{_escape(top_project)}</b></div>'
        "</div>"
        "</div>"
    )
    return _section(
        _t(lang, "wrapped_section"),
        body,
        "wrapped-section",
        fixed_label=_fixed_range_label(data, lang),
    )


def _session_has_quota(session: Mapping[str, Any]) -> bool:
    pct = session.get("quota_pct")
    return pct is not None and float(pct) > 0


def _session_quota_text(session: Mapping[str, Any], lang: str) -> str:
    if not _session_has_quota(session):
        return "—"
    pct_text = format_pct(float(session["quota_pct"]), lang)
    name = str(session.get("quota_name") or "").strip()
    return f"{pct_text} · {name}" if name else pct_text


def _render_session_section(data: Mapping[str, Any], lang: str) -> str:
    sessions = list(data.get("top_sessions", []))
    max_tokens = max((int(session["tokens"]) for session in sessions), default=0)
    has_quota = any(_session_has_quota(session) for session in sessions)
    session_rows = []
    for idx, session in enumerate(sessions, 1):
        tokens = int(session["tokens"])
        share = tokens / max_tokens * 100 if max_tokens else 0.0
        title = str(session.get("title") or "").strip()
        project_name = _display_name(session.get("project"), lang)
        model_name = _display_name(session.get("model"), lang)
        meta_tail = (
            f"{_escape(model_name)} · {_escape(session['start_time'])} · "
            f"{_fmt_duration(float(session['duration_min']))}"
        )
        if title:
            title_html = (
                f'<strong class="session-title" data-mask '
                f'title="{html.escape(title, quote=True)}">{_escape(title)}</strong>'
            )
            meta_html = (
                f'<span class="session-meta">'
                f'<span class="name">{_escape(project_name)}</span> · {meta_tail}</span>'
            )
        else:
            title_html = (
                f'<strong class="session-title">'
                f'<span class="name">{_escape(project_name)}</span></strong>'
            )
            meta_html = f'<span class="session-meta">{meta_tail}</span>'
        tag_html = (
            f'<small class="session-tag">{_escape(_t(lang, "session_dispatched"))}</small>'
            if session.get("dispatched")
            else ""
        )
        quota_cell = f"<td>{_escape(_session_quota_text(session, lang))}</td>" if has_quota else ""
        session_rows.append(
            "<tr>"
            f"<td>#{idx}</td>"
            f'<td class="session-main">{title_html}{tag_html}{meta_html}</td>'
            f'<td class="tokens-cell">{_fmt_tokens(tokens)}'
            f"{render_share_bar(share, _model_share_color(session['model']))}</td>"
            f"{quota_cell}"
            f"<td>{_fmt_cost(float(session['cost']))}</td>"
            "</tr>"
        )
    quota_th = f"<th>{_escape(_t(lang, 'quota_share'))}</th>" if has_quota else ""
    table_html = (
        f'<div class="table-wrap"><table>'
        f"<thead><tr><th>{_escape(_t(lang, 'rank'))}</th>"
        f"<th>{_escape(_t(lang, 'conversation'))}</th>"
        f"<th>{_escape(_t(lang, 'tokens'))}</th>"
        f"{quota_th}"
        f"<th>{_escape(_t(lang, 'cost'))}</th></tr></thead>"
        f"<tbody>{''.join(session_rows)}</tbody></table></div>"
        if session_rows
        else _empty_line(_t(lang, "empty_sessions"))
    )
    return _data_section(
        data,
        lang,
        "sessions",
        table_html,
        "session-section",
    )


def _share_config_json(lang: str, *, interactive: bool = False) -> str:
    share_config = {
        "collapse": _t(lang, "collapse"),
        "copied": _t(lang, "share_copied"),
        "expand": _t(lang, "expand"),
        "pathCopied": _t(lang, "share_path_copied"),
        "projectShare": _t(lang, "project_share"),
        "projectOthers": _t(lang, "project_others"),
        "unattributedProjects": _t(lang, "unattributed_projects"),
        "unattributedTools": _t(lang, "unattributed_tools"),
    }
    if interactive:
        heading_keys = (
            "title_tools_top",
            "title_tools_single",
            "sub_tools",
            "title_projects_top3",
            "sub_projects",
            "title_trend_peak_day",
            "title_trend_peak_week",
            "title_trend_context",
            "sub_trend",
            "sub_trend_context",
            "sub_trend_context_avg",
            "sub_trend_daily",
            "title_composition_top",
            "title_composition_reread",
            "sub_composition",
            "title_sessions_top",
            "source_note",
            "source_pricing",
            "weekly_chart_title",
            "tools_section",
            "project_section",
            "trend_section",
            "composition_section",
            "session_section",
        )
        for key in heading_keys:
            share_config[key] = _t(
                lang,
                key,
                **{
                    name: "{" + name + "}"
                    for name in (
                        "tool",
                        "pct",
                        "total",
                        "date",
                        "kind",
                        "tokens",
                        "tools",
                        "dates",
                    )
                },
            )
        share_config["sourceSeparator"] = "、" if lang in {"zh-TW", "zh-CN", "ja"} else ", "
        share_config.update(
            {
                "chartOther": _t(lang, "chart_other"),
                "cost": _t(lang, "cost"),
                "costUnpriced": _t(lang, "kpi_cost_unpriced", pct="{pct}"),
                "missingUsageTitle": _t(lang, "missing_usage_title"),
                "missingUsageBody": _t(
                    lang, "missing_usage_body", days="{days}", ranges="{ranges}"
                ),
                "emptyProjects": _t(lang, "empty_projects"),
                "kpiEveryDay": _t(lang, "kpi_every_day"),
                "kpiIdleDays": _t(lang, "kpi_idle_days", days="{days}"),
                "kpiAverage": _t(lang, "kpi_average", value="{value}"),
                "kpiActiveValue": _t(lang, "kpi_active_value", active="{active}", total="{total}"),
                "kpiUsual": _t(lang, "kpi_usual", value="{value}"),
                "kpiSameAsPrev": _t(lang, "kpi_same_as_prev"),
                "kpiTokens": _t(lang, "kpi_tokens"),
                "kpiCost": _t(lang, "kpi_cost"),
                "kpiActive": _t(lang, "kpi_active"),
                "narrative": _t(
                    lang,
                    "narrative",
                    top_model="{top_model}",
                    pct="{pct}",
                ),
                "narrativeNone": _t(lang, "narrative_none"),
                "narrativeDayOver": _t(
                    lang,
                    "narrative_day_over",
                    day="{day}",
                    ratio="{ratio}",
                    top_model="{top_model}",
                ),
                "narrativeDayNear": _t(
                    lang,
                    "narrative_day_near",
                    day="{day}",
                    top_model="{top_model}",
                ),
                "narrativeDayUnder": _t(
                    lang,
                    "narrative_day_under",
                    day="{day}",
                    pct="{pct}",
                    top_model="{top_model}",
                ),
                "narrativeDayPlain": _t(
                    lang,
                    "narrative_day_plain",
                    day="{day}",
                    top_model="{top_model}",
                ),
                "dayToday": _t(lang, "day_today"),
                "dayDate": _t(lang, "day_date", date="{date}"),
                "insightsRecent": _t(lang, "insights_recent", recent="{recent}"),
                "insightsMoreTwo": _t(
                    lang,
                    "insights_more_two",
                    than="{than}",
                    delta="{delta}",
                    project="{project}",
                    project2="{project2}",
                ),
                "insightsLessTwo": _t(
                    lang,
                    "insights_less_two",
                    than="{than}",
                    delta="{delta}",
                    project="{project}",
                    project2="{project2}",
                ),
                "thanUsualWeek": _t(lang, "than_usual_week"),
                "kpiSameAsUsualWeek": _t(lang, "kpi_same_as_usual_week"),
                "vsUsualWeek": _t(lang, "kpi_vs_usual_week"),
                "insightsMoreTop": _t(
                    lang,
                    "insights_more_top",
                    than="{than}",
                    delta="{delta}",
                    project="{project}",
                    base="{base}",
                    cur="{cur}",
                ),
                "insightsMoreSpread": _t(
                    lang,
                    "insights_more_spread",
                    than="{than}",
                    delta="{delta}",
                ),
                "insightsLessTop": _t(
                    lang,
                    "insights_less_top",
                    than="{than}",
                    delta="{delta}",
                    project="{project}",
                    base="{base}",
                    cur="{cur}",
                ),
                "insightsLessSpread": _t(
                    lang,
                    "insights_less_spread",
                    than="{than}",
                    delta="{delta}",
                ),
                "thanUsualDay": _t(lang, "than_usual_day"),
                "thanPrevious": _t(lang, "than_previous"),
                "insightsModelNew": _t(lang, "insights_model_new", model="{model}", pct="{pct}"),
                "insightsModelNewDay": _t(
                    lang, "insights_model_new_day", model="{model}", pct="{pct}"
                ),
                "insightsSpikeTop": _t(
                    lang,
                    "insights_spike_top",
                    date="{date}",
                    tokens="{tokens}",
                    mean_multiplier="{mean_multiplier}",
                    project="{project}",
                    pct="{pct}",
                ),
                "insightsSpikeV2": _t(
                    lang,
                    "insights_spike_v2",
                    date="{date}",
                    tokens="{tokens}",
                    mean_multiplier="{mean_multiplier}",
                    share="{share}",
                ),
                "insightsShiftNewProject": _t(
                    lang,
                    "insights_shift_new_project",
                    project="{project}",
                    pct="{pct}",
                ),
                "insightsShiftNewProjectDay": _t(
                    lang,
                    "insights_shift_new_project_day",
                    project="{project}",
                    pct="{pct}",
                ),
                "insightsShiftModelUp": _t(
                    lang,
                    "insights_shift_model_up",
                    model="{model}",
                    prev_pct="{prev_pct}",
                    pct="{pct}",
                    project="{project}",
                ),
                "insightsShiftModelUpPlain": _t(
                    lang,
                    "insights_shift_model_up_plain",
                    model="{model}",
                    prev_pct="{prev_pct}",
                    pct="{pct}",
                ),
                "insightsShiftModelUpDay": _t(
                    lang,
                    "insights_shift_model_up_day",
                    model="{model}",
                    prev_pct="{prev_pct}",
                    pct="{pct}",
                    project="{project}",
                ),
                "insightsShiftModelUpDayPlain": _t(
                    lang,
                    "insights_shift_model_up_day_plain",
                    model="{model}",
                    prev_pct="{prev_pct}",
                    pct="{pct}",
                ),
                "projectSection": _t(lang, "project_section"),
                "share": _t(lang, "share"),
                "tokens": _t(lang, "tokens"),
                "unknown": _t(lang, "unknown"),
                "vsPrevious": _t(lang, "kpi_vs_prev_period"),
                "compositionCacheRead": _t(lang, "composition_cache_read"),
                "compositionCacheWrite": _t(lang, "composition_cache_write"),
                "compositionHitRate": _t(lang, "composition_hit_rate"),
                "compositionInput": _t(lang, "composition_input"),
                "compositionMissing": _t(lang, "composition_missing", tokens="{tokens}"),
                "trendPartialWeek": _t(lang, "trend_partial_week", days="{days}"),
                "trendIncompleteWeek": _t(lang, "trend_incomplete_week"),
                "compositionOutput": _t(lang, "composition_output"),
                "conversation": _t(lang, "conversation"),
                "dailyChartTitle": _t(lang, "daily_chart_title"),
                "dailyChartModeTokens": _t(lang, "daily_chart_mode_tokens"),
                "dailyChartModeCost": _t(lang, "daily_chart_mode_cost"),
                "dailyChartTotal": _t(lang, "daily_chart_total"),
                "emptyDaily": _t(lang, "empty_daily"),
                "emptySessions": _t(lang, "empty_sessions"),
                "pricingAllPriced": _t(lang, "pricing_all_priced"),
                "pricingHint": _t(lang, "pricing_hint"),
                "pricingModelSeparator": "、" if lang.startswith("zh") else ", ",
                "pricingPriced": _t(lang, "pricing_priced"),
                "pricingUnpriced": _t(lang, "pricing_unpriced"),
                "quotaApprox": _t(lang, "quota_approx", value="{value}"),
                "quotaShare": _t(lang, "quota_share"),
                "rank": _t(lang, "rank"),
                "sessionDispatched": _t(lang, "session_dispatched"),
                "trendCompareDown": _t(lang, "trend_compare_down", week="{week}", pct="{pct}"),
                "trendCompareFirst": _t(lang, "trend_compare_first"),
                "trendCompareFlat": _t(lang, "trend_compare_flat", week="{week}"),
                "trendCompareNew": _t(lang, "trend_compare_new", week="{week}"),
                "trendCompareUp": _t(lang, "trend_compare_up", week="{week}", ratio="{ratio}"),
                "trendMarkerNew": _t(lang, "trend_marker_new"),
                "trendWeekInProgress": _t(lang, "trend_week_in_progress"),
            }
        )
    return json.dumps(share_config, ensure_ascii=False).replace("</", "<\\/")


def _csv_cost(value: float | None) -> str:
    if value is None:
        return "—"
    return str(half_up(value, 4 if 0 < value < 1 else 2))


def _build_csv_data(data: Mapping[str, Any], lang: str, *, mask_projects: bool = False) -> str:
    out = StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(["type", "name", "share_pct", "tokens", "cost_usd"])
    total = int(data.get("summary", {}).get("total_tokens", 0))
    projects = [p for p in project_chart_rows(data) if not p.get("is_other")]
    for idx, item in enumerate(projects, start=1):
        if mask_projects:
            name = f"Project {idx}"
        elif item.get("is_unattributed"):
            name = _t(lang, "unattributed_projects")
        else:
            name = _display_name(item.get("project"), lang)
        if name.startswith(("=", "+", "-", "@", "\t", "\r")):
            name = "'" + name
        pct = (
            float(item["pct"])
            if "pct" in item
            else (int(item.get("tokens", 0)) / total * 100 if total else 0.0)
        )
        cost_val = None if not item.get("cost_known", True) else float(item.get("cost", 0.0))
        writer.writerow(
            [
                "project",
                name,
                format_percent(pct).removesuffix("%"),
                str(int(item.get("tokens", 0))),
                _csv_cost(cost_val),
            ]
        )
    for model_item in data.get("by_model", []):
        name = _display_name(model_item.get("model"), lang)
        if name.startswith(("=", "+", "-", "@", "\t", "\r")):
            name = "'" + name
        cost_val = (
            None if not model_item.get("cost_known", True) else float(model_item.get("cost", 0.0))
        )
        writer.writerow(
            [
                "model",
                name,
                format_percent(float(model_item.get("pct", 0.0))).removesuffix("%"),
                str(int(model_item.get("tokens", 0))),
                _csv_cost(cost_val),
            ]
        )
    return out.getvalue()


def _render_sponsor_section(lang: str) -> str:
    return f"""<p class="sponsor">
    <span class="tagline">{html.escape(_t(lang, "sponsor"))}</span>
    <a href="https://ko-fi.com/lollapalooza" target="_blank" rel="noopener" aria-label="Buy me a coffee on Ko-fi"><img src="https://img.shields.io/badge/Ko--fi-FF5E5B?logo=ko-fi&amp;logoColor=white" alt="Ko-fi"></a>
  </p>
  <p class="sponsor-link"><a href="https://github.com/aqua5230/usage" target="_blank" rel="noopener">github.com/aqua5230/usage</a></p>"""


def _render_styles() -> str:
    return REPORT_CSS


def _render_scripts(share_config_json: str) -> str:
    report_js = REPORT_JS_TEMPLATE.replace("__SHARE_CONFIG_JSON__", share_config_json)
    return f"{HTML_TO_IMAGE_UMD}\n{report_js}\n{REPORT_DAILY_CHART_JS}\n{REPORT_FILTER_JS}"


def generate_html(
    data: ReportData | Mapping[str, Any],
    language: str | None = None,
    default_range: str | None = None,
) -> str:
    report_data = cast(ReportData, data)
    lang = language or _detect_lang()
    date_to = _parse_daily_date(report_data["date_to"])
    generated_at = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    cards = _summary_cards(report_data, lang)
    is_empty = (
        int(report_data["summary"]["total_tokens"]) <= 0
        and int(report_data["summary"]["messages"]) <= 0
    )
    has_cube = isinstance(report_data.get("cube"), Mapping)
    share_config_json = _share_config_json(lang, interactive=has_cube)
    csv_data_json = json.dumps(_build_csv_data(report_data, lang), ensure_ascii=False).replace(
        "</", "<\\/"
    )
    masked_csv_data_json = json.dumps(
        _build_csv_data(report_data, lang, mask_projects=True), ensure_ascii=False
    ).replace("</", "<\\/")
    cube_data_node = ""
    if "cube" in report_data:
        cube_data_json = json.dumps(
            report_data["cube"], ensure_ascii=False, separators=(",", ":")
        ).replace("</", "<\\/")
        cube_data_node = (
            f'<script type="application/json" id="usage-cube-data">{cube_data_json}</script>\n'
        )
    session_data_node = ""
    if "sessions" in report_data:
        session_data_json = json.dumps(
            report_data["sessions"], ensure_ascii=False, separators=(",", ":")
        ).replace("</", "<\\/")
        session_data_node = f'<script type="application/json" id="usage-session-data">{session_data_json}</script>\n'
    title = _t(lang, "title")
    detail_sections = ""
    fixed_sections = ""
    if not is_empty:
        insight_surface = _render_insight_surface(report_data, lang)
        ledger_section = render_ledger(report_data, lang)
        quota_section = render_quota_projects(report_data, lang)
        detail_sections = (
            f"{insight_surface.rstrip()}\n"
            f"{('  ' + quota_section + chr(10)) if quota_section else ''}"
            f"  {_render_trend_section(report_data, lang, date_to)}\n"
            f"  {_render_tools_section(report_data, lang)}\n"
            f"  {_render_project_section(report_data, lang)}\n"
            f"  {_render_session_section(report_data, lang)}\n"
            f"  {_render_appendix(report_data, lang)}\n"
        )
        fixed_sections = (
            f"  {_render_contribution_section(report_data, lang)}\n"
            f"{('  ' + ledger_section + chr(10)) if ledger_section else ''}"
            f"  {_render_persona_section(report_data, lang)}\n"
            f"  {_render_wrapped_section(report_data, lang)}\n"
        )
    elif report_data.get("claude_missing_dates"):
        detail_sections = f"  {_render_appendix(report_data, lang)}\n"
    default_range_attr = (
        f' data-default-range="{html.escape(default_range, quote=True)}"' if default_range else ""
    )
    return f"""<!doctype html>
<html lang="{html.escape(lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<script>{REPORT_THEME_INIT_JS}</script>
<style>
{_render_styles()}
</style>
</head>
<body{default_range_attr}>
<main class="wrap">
  {_render_header(report_data, lang, title, generated_at, is_empty)}
  {_render_share_dialog(lang)}
  <div class="filter-scope">
  {_date_filter(report_data, lang)}
  {_render_cards_section(cards, interactive=has_cube)}
{detail_sections}  </div>
{fixed_sections}  {_render_sponsor_section(lang)}
</main>
<script type="application/json" id="usage-csv-data">{csv_data_json}</script>
<script type="application/json" id="usage-masked-csv-data">{masked_csv_data_json}</script>
{cube_data_node}{session_data_node}<script>
{_render_scripts(share_config_json)}
</script>
</body>
</html>
"""


def save_and_open(
    data: ReportData | Mapping[str, Any],
    out_path: str | None = None,
    language: str | None = None,
    default_range: str | None = None,
) -> str:
    if out_path:
        path = Path(os.path.expanduser(out_path))
        display_path = str(path.expanduser())
    else:
        reports_dir = Path.home() / ".usage-reports"
        reports_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = reports_dir / f"usage-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.html"
        display_path = f"~/.usage-reports/{path.name}"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(
        generate_html(data, language=language, default_range=default_range),
        encoding="utf-8",
    )
    path.chmod(0o600)
    if out_path is None:
        if sys.platform == "darwin":
            subprocess.run(
                ["/usr/bin/open", str(path.resolve())],
                check=False,
                stdin=subprocess.DEVNULL,
                **hidden_console_kwargs(),
            )
        else:
            webbrowser.open(path.resolve().as_uri())
    return display_path
