# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import base64
import html
import math
import os
import re
import csv
import subprocess
import sys
import webbrowser
from datetime import date, datetime, timedelta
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
    WEEKLY_CHART_MIN_DAYS,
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
    script_json,
)
from ui.report_colors import REST_COLOR, project_color, project_slots, tool_color
from ui.report_daily_chart import (
    REPORT_DAILY_CHART_JS,
    daily_chart_days,
    daily_usage,
    first_token_date,
    recorded_start,
    pricing_usage,
    render_daily_chart,
    render_daily_chart_toggle,
    render_pricing_section,
)
from ui.report_filter import REPORT_FILTER_JS, SHOWN_PROJECTS
from ui.report_quota import (
    REPORT_QUOTA_JS,
    quota_config,
    quota_data_node,
    render_quota_lead,
    render_quota_sections,
)
from ui.report_scripts import HTML_TO_IMAGE_UMD, REPORT_JS_TEMPLATE, REPORT_THEME_INIT_JS
from ui.report_picture import (
    REPORT_PICTURE_CSS,
    REPORT_PICTURE_JS,
    PictureOption,
    default_picture,
    prepare_pictures,
    render_picture_picker,
)
from ui.report_share import REPORT_SHARE_JS, _picture_tokens, picture_config, render_share_dialog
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


def _model_name(model: str) -> str:
    """Return ``Claude Opus 5.5`` for ``claude-opus-5-5``; other makers' ids stay as they are."""
    match = re.fullmatch(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?:-\d{8})?", model)
    if not match:
        return model
    family, major, minor = match.groups()
    return f"Claude {family.title()} {major}" + (f".{minor}" if minor else "")


def _spoken_tokens(tokens: int, lang: str) -> str:
    """Return the count in the reader's own units, such as ``542 億``."""
    separator = " " if lang in {"zh-TW", "zh-CN"} else ""
    return separator.join(_picture_tokens(tokens, lang)).rstrip()


def _section(
    title: str,
    body: str,
    class_name: str = "",
    *,
    dynamic_title: bool = False,
    title_action: str = "",
) -> str:
    classes = "section" if not class_name else f"section {class_name}"
    if dynamic_title:
        title_html = f'<span class="prompt-title">{html.escape(title)}</span>'
    else:
        title_html = html.escape(title)
    title_html += title_action
    return f"""
    <section class="{classes}">
      <div class="prompt"><span>[usage]&gt;</span> {title_html}</div>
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
        end_date = _parse_daily_date(end) if end else None
        has_background, _has_avg_line, has_weekly = _trend_context(data, end_date)
        if has_weekly and end_date is not None:
            week = _peak_week(_recorded_daily(data, end_date), _complete_through(data, end_date))
            if week is not None:
                title = _t(lang, "title_trend_peak_week", date=week.strftime("%m/%d"))
        elif start and start == end and has_background:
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
            subtitle = _t(lang, "sub_trend")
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


def _complete_through(data: Mapping[str, Any], date_to: date) -> date:
    cube = data.get("cube")
    today = cube.get("today") if isinstance(cube, Mapping) else None
    return min(date_to, date.fromisoformat(today) - timedelta(days=1)) if today else date_to


def _week_is_in_progress(week: Mapping[str, int | float], complete_through: date) -> bool:
    return date.fromisocalendar(int(week["year"]), int(week["week"]), 7) > complete_through


def _round_half_away(value: float) -> int:
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def _trend_summary(weekly: list[dict[str, int | float]], lang: str, date_to: date) -> str:
    completed = [week for week in weekly if not _week_is_in_progress(week, date_to)]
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


def _complete_weeks(daily: list[DailyTrendPoint], date_to: date) -> list[int]:
    data_start = min((_parse_daily_date(day["date"]) for day in daily), default=None)
    first_partial = data_start is not None and data_start.weekday() != 0
    return [
        i
        for i, week in enumerate(_weekly_trend(daily))
        if not (i == 0 and first_partial) and not _week_is_in_progress(week, date_to)
    ]


def _recorded_daily(data: Mapping[str, Any], date_to: date) -> list[DailyTrendPoint]:
    """Return the daily trend without the empty stretch before usage was recorded."""
    daily: list[DailyTrendPoint] = data.get("daily_trend", [])
    cube = data.get("cube")
    first = first_token_date(cube) if isinstance(cube, Mapping) else None
    if first is not None and first <= date_to.isoformat():
        daily = [point for point in daily if point["date"] >= first]
    return daily


def _peak_week(daily: list[DailyTrendPoint], date_to: date) -> date | None:
    weekly = _weekly_trend(daily)
    peak = max(
        (weekly[i] for i in _complete_weeks(daily, date_to)),
        key=lambda week: int(week["tokens"]),
        default=None,
    )
    return _week_start(peak) if peak is not None and peak["tokens"] else None


def _is_today(data: Mapping[str, Any]) -> bool:
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    cube = data.get("cube")
    today_str = cube.get("today") if isinstance(cube, Mapping) else None
    return bool(date_from and date_from == date_to and today_str and date_from == str(today_str))


def _trend_context(data: Mapping[str, Any], date_to: date | None) -> tuple[bool, bool, bool]:
    """Return whether the trend shows context bars, an average line, and weeks instead of days."""
    daily = _recorded_daily(data, date_to) if date_to is not None else []
    has_weekly = (
        date_to is not None and len(_complete_weeks(daily, _complete_through(data, date_to))) >= 2
    )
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
            return has_background, has_avg_line, has_weekly and len(days) > WEEKLY_CHART_MIN_DAYS
    return False, False, has_weekly


def _trend_ascii(
    daily: list[DailyTrendPoint], lang: str, date_to: date, *, complete_through: date | None = None
) -> str:
    complete_through = complete_through or date_to
    weekly = _weekly_trend(daily)
    step, ceiling = weekly_scale(max((int(week["tokens"]) for week in weekly), default=0))
    data_start = min((_parse_daily_date(day["date"]) for day in daily), default=None)
    first_partial = data_start is not None and data_start.weekday() != 0
    complete = _complete_weeks(daily, complete_through)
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
        if _week_is_in_progress(week, complete_through):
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
    grid = "".join(
        f'<div class="weekly-grid{(" zero" if i == 0 else "")}" style="bottom:{format_percent(i / intervals * 100, 2)}"><span>{format_axis_tokens(step * i)}</span></div>'
        for i in range(intervals + 1)
    )
    comparable = weekly[1:] if first_partial else weekly
    return (
        f'<div class="trend"><div class="weekly-chart"><div class="weekly-ygrid" aria-hidden="true">{grid}</div>'
        f'<div class="weekly-columns" style="--weeks:{len(weekly)}">{"".join(rows)}</div>'
        f'<div class="weekly-xlabels" style="--weeks:{len(weekly)}" aria-hidden="true">{"".join(xlabels)}</div></div>'
        f'<div class="weekly-note">● {_escape(_t(lang, "trend_incomplete_week"))}</div>'
        f'<div class="trend-summary">{_escape(_trend_summary(comparable, lang, complete_through))}</div></div>'
    )


def _time_of_day(hour: int) -> str:
    """Return the text key for the part of the day an hour falls in."""
    if hour >= 22 or hour < 4:
        return "persona_late_night"
    if hour < 8:
        return "persona_early_morning"
    if hour < 12:
        return "persona_morning"
    return "persona_afternoon" if hour < 18 else "persona_evening"


def _render_persona_section(data: Mapping[str, Any], lang: str) -> str:
    persona = data.get("persona")
    histogram = persona.get("hour_histogram", []) if isinstance(persona, Mapping) else []
    if not isinstance(histogram, list):
        histogram = []
    values = [max(0, int(value)) if isinstance(value, int) else 0 for value in histogram[:24]]
    values.extend([0] * (24 - len(values)))
    max_count = max(values)
    if not max_count:
        return ""

    peaks = sorted(
        (hour for hour, count in enumerate(values) if count), key=lambda hour: (-values[hour], hour)
    )[:2]
    times = list(dict.fromkeys(_time_of_day(hour) for hour in peaks))
    h2 = _t(lang, "persona_title_second", h2=_t(lang, times[1])) if len(times) > 1 else ""
    title = _t(lang, "persona_title", h1=_t(lang, times[0]), h2=h2)
    bars = []
    for hour, count in enumerate(values):
        height = max(6, math.floor(count / max_count * 100 + 0.5)) if count else 0
        class_name = "persona-hour is-peak" if hour in peaks else "persona-hour"
        bars.append(
            f'<div class="{class_name}" title="{hour:02d}:00 {count}"'
            f' aria-label="{hour:02d}:00 {count}">'
            f'<span style="height:{height}%"></span><em>{hour:02d}</em></div>'
        )
    return (
        f'<div class="year-hours"><h3>{_escape(title)}</h3>'
        f'<div class="persona-hours">{"".join(bars)}</div></div>'
    )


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
        color = REST_COLOR if unattributed else tool_color(agent["id"])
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


def _top_project(data: Mapping[str, Any], lang: str) -> tuple[str, float]:
    """Return where most usage went: the biggest named project, or usage with no project."""
    unattributed = 0.0
    named: tuple[str, float] | None = None
    for item in data.get("by_project", []):
        if is_unattributed(item["project"]):
            unattributed += float(item["tokens"])
        elif named is None:
            named = str(item["project"]), float(item["tokens"])
    if named is None or unattributed > named[1]:
        return _t(lang, "unattributed_projects"), unattributed
    return named


def _narrative(data: ReportData, lang: str, is_empty: bool, project: str | None = None) -> str:
    cube = data.get("cube")
    if is_empty and not (isinstance(cube, Mapping) and first_token_date(cube) is not None):
        return _t(lang, "empty_state_hint")

    summary = data["summary"]
    total_tokens = int(summary["total_tokens"])
    if total_tokens <= 0:
        return _t(lang, "narrative_none")

    top_project, project_tokens = _top_project(data, lang)
    project = project or top_project
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    total_days = max(1, int(summary.get("total_days") or 1))
    is_single_day = (date_from == date_to) if (date_from and date_to) else (total_days == 1)
    if not is_single_day:
        share = project_tokens / total_tokens * 100
        return _t(
            lang,
            "narrative",
            project=project,
            pct=format_percent(share, 0).removesuffix("%"),
        )

    day_label = (
        _t(lang, "day_today")
        if _is_today(data)
        else _t(lang, "day_date", date=_parse_daily_date(date_from).strftime("%m/%d"))
    )
    usual = usual_day(data)
    if usual is None:
        return _t(lang, "narrative_day_plain", day=day_label, project=project)

    ratio = total_tokens / usual.tokens
    if ratio >= 1.15:
        ratio_str = format_percent(ratio, 1).removesuffix("%")
        return _t(
            lang,
            "narrative_day_over",
            day=day_label,
            ratio=ratio_str,
            project=project,
        )
    if ratio >= 0.85:
        return _t(lang, "narrative_day_near", day=day_label, project=project)
    pct_str = format_percent(ratio * 100, 0).removesuffix("%")
    return _t(
        lang,
        "narrative_day_under",
        day=day_label,
        pct=pct_str,
        project=project,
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
        if usual.cost > 0:
            usual_cost = _fmt_cost(_round_half_away(usual.cost * 10_000) / 10_000)
            cost_lines.append(_t(lang, "kpi_usual", value=usual_cost))
    cube = data.get("cube")
    if not is_single_day and total_tokens > 0:
        start = (
            recorded_start(cube, date_from, date_to)
            if isinstance(cube, Mapping) and date_from and date_to
            else None
        )
        days = (date.fromisoformat(date_to) - start).days + 1 if start else total_days
        average = _fmt_tokens(_round_half_away(total_tokens / days))
        if start and start.isoformat() > date_from:
            tokens_lines.append(
                _t(lang, "kpi_average_since", date=start.strftime("%m/%d"), value=average)
            )
        else:
            tokens_lines.append(_t(lang, "kpi_average", value=average))
    unpriced_tokens = (
        pricing_usage(cube)[1]
        if isinstance(cube, Mapping)
        else sum(
            int(model["tokens"])
            for model in data["by_model"]
            if not model.get("cost_known", True) and int(model["tokens"]) > 0
        )
    )
    if total_tokens and unpriced_tokens >= total_tokens and cost_usd <= 0:
        cost_main = _fmt_cost(None)
        cost_lines.clear()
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


def _render_narrative(data: ReportData, lang: str, is_empty: bool) -> str:
    # Shared copies hide every data-mask node, so the project name needs its own.
    text = _nowrap_html(_narrative(data, lang, is_empty, project="\0"))
    name = f'<span data-mask="project">{html.escape(_top_project(data, lang)[0])}</span>'
    return f'<p class="narrative">{text.replace(chr(0), name)}</p>'


def _render_header(data: ReportData, lang: str, title: str, generated_at: str) -> str:
    lead = render_quota_lead(data, lang)
    period_attr = " data-report-period" if isinstance(data.get("cube"), Mapping) else ""
    period = f'<span class="nowrap"{period_attr}>{html.escape(str(data["period_label"]))}</span>'
    return f"""<header>
    <div>
      <div class="eyebrow"><span>$ usage report</span> --period {period}<span class="cursor">_</span></div>
      <h1>{html.escape(title)}</h1>
      {lead}
    </div>
    <div class="header-actions">
      <div class="meta">{html.escape(_t(lang, "generated"))} {html.escape(generated_at)}<br>usage {_escape(_t(lang, "version"))} {_escape(_version())}</div>
      <div class="header-buttons">
        <button class="share-trigger" type="button" data-theme-toggle data-light-label="{html.escape(_t(lang, "theme_light"))}" data-dark-label="{html.escape(_t(lang, "theme_dark"))}" data-light-aria="{html.escape(_t(lang, "theme_switch_light"))}" data-dark-aria="{html.escape(_t(lang, "theme_switch_dark"))}" aria-label="{html.escape(_t(lang, "theme_switch_light"))}"><span data-theme-icon aria-hidden="true">☀</span><span data-theme-label>{html.escape(_t(lang, "theme_light"))}</span></button>
      <button class="share-trigger" type="button" data-share-open><span aria-hidden="true">↗</span>{html.escape(_t(lang, "share_button_label"))}</button>
      </div>
    </div>
  </header>"""


def _project_rows_with_other(data: Mapping[str, Any], lang: str) -> list[dict[str, Any]]:
    projects = project_chart_rows(data)
    unattributed = [p for p in projects if p.get("is_unattributed")]
    projects = [p for p in projects if not (p.get("is_unattributed") or p.get("is_other"))]
    total = int(data.get("summary", {}).get("total_tokens", 0))
    projects = [
        project
        for index, project in enumerate(projects[:10])
        if index < 3 or int(project["tokens"]) * 100 >= total
    ]
    remainder = total - sum(int(project["tokens"]) for project in projects + unattributed)
    if total > 0 and remainder > 0:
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
    return projects + unattributed


def _render_project_section(data: Mapping[str, Any], lang: str) -> str:
    projects = _project_rows_with_other(data, lang)
    total = int(data.get("summary", {}).get("total_tokens", 0))
    cube = data.get("cube")
    cube_projects = cube.get("projects", []) if isinstance(cube, Mapping) else []
    project_indices = {str(project): index for index, project in enumerate(cube_projects)}
    slots = project_slots(data)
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
                REST_COLOR
                if project.get("is_other") or project.get("is_unattributed")
                else project_color(project["project"], slots)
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
        for project in projects
    ]
    ranked = sum(not (p.get("is_other") or p.get("is_unattributed")) for p in projects)
    if ranked > SHOWN_PROJECTS + 1:
        folded = project_rows[SHOWN_PROJECTS:ranked]
        tokens = sum(int(project["tokens"]) for project in projects[SHOWN_PROJECTS:ranked])
        more = _t(
            lang,
            "projects_more",
            count=len(folded),
            pct=format_percent(tokens / total * 100 if total else 0).removesuffix("%"),
        )
        project_rows[SHOWN_PROJECTS:ranked] = [
            f'<details class="show-more"><summary>{_escape(more)}</summary>'
            f"{''.join(folded)}</details>"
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


def _render_trend_section(data: Mapping[str, Any], lang: str, date_to: date) -> str:
    cube = data.get("cube")
    if _trend_context(data, date_to)[2] or not isinstance(cube, Mapping):
        chart = _trend_ascii(
            _recorded_daily(data, date_to),
            lang,
            date_to,
            complete_through=_complete_through(data, date_to),
        )
    else:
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
        chart,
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


def _render_contribution_section(
    data: Mapping[str, Any], lang: str, *, heading: bool = True
) -> tuple[str, str]:
    contribution = data.get("contribution")
    if not isinstance(contribution, dict) or int(contribution.get("active_days", 0)) <= 0:
        return "", ""

    raw_weeks = contribution.get("weeks", [])
    weeks = [week for week in raw_weeks if isinstance(week, list) and len(week) == 7]
    if not weeks:
        return "", ""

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
    busiest_value, busiest_date = "—", ""
    if isinstance(busiest_day, dict):
        busiest_value = _escape(_spoken_tokens(int(busiest_day.get("tokens", 0)), lang))
        busiest_date = f"<small>{_escape(busiest_day.get('date', ''))}</small>"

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
    stats_html = "".join(
        f'<div class="year-fact"><span>{_escape(label)}</span><b>{value}</b></div>'
        for label, value in stats
    )
    stats_html += (
        f'<div class="year-fact"><span>{_escape(_t(lang, "contribution_busiest_day"))}</span>'
        f"<b>{busiest_value}</b>{busiest_date}</div>"
    )
    month_html = "".join(f"<span>{_escape(label)}</span>" for label in month_labels)
    legend_cells = "".join(
        f'<span class="contribution-cell level-{level}" aria-hidden="true"></span>'
        for level in range(5)
    )
    title = (
        _t(lang, "title_streak", days=current_days)
        if current_days >= 7
        else _t(lang, "contribution_section", weeks=len(weeks))
    )
    title_html = f'<h3 class="prompt">{_escape(title)}</h3>' if heading else ""
    heatmap = (
        f'<div class="year-heatmap">{title_html}'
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
        "</div>"
    )
    return heatmap, stats_html


def _render_wrapped_section(data: Mapping[str, Any], lang: str) -> tuple[str, str]:
    wrapped = data.get("wrapped") or {}
    total = int(wrapped.get("total_tokens", 0))
    if total <= 0:
        return "", ""

    # The beasts are Claude against Codex, so a year without either has no winner to show.
    art = crown = ""
    beast = wrapped.get("beast")
    if beast in {"phoenix", "dragon"}:
        beast_name = _escape(_t(lang, f"wrapped_beast_{beast}_title"))
        claude = int(wrapped.get("claude_tokens", 0))
        codex = int(wrapped.get("codex_tokens", 0))
        winner, other = (claude, codex) if beast == "phoenix" else (codex, claude)
        suffix = "_dominant" if winner > 0 and winner >= 2 * other else ""
        caption = _escape(_t(lang, f"wrapped_beast_{beast}_caption{suffix}"))
        sprite = _escape(_sprite_data_uri(str(beast)))
        art = f'<img class="year-art" src="{sprite}" alt="">' if sprite else ""
        crown = f'<h3>{beast_name}</h3><p class="wrapped-beast-line">{caption}</p>'
    cost_note = (
        _t(lang, "wrapped_cost_scope", date=wrapped["cost_recorded_from"])
        if wrapped.get("cost_recorded_from")
        else _t(lang, "wrapped_cost_no_records")
    )
    facts = []
    for key in ("top_model", "top_project"):
        if name := wrapped.get(key):
            mask = ' data-mask="project"' if key == "top_project" else ""
            name = _model_name(str(name)) if key == "top_model" else name
            facts.append(
                f'<div class="year-fact"><span>{_escape(_t(lang, f"wrapped_{key}"))}</span>'
                f"<b{mask}>{_escape(_display_name(name, lang))}</b></div>"
            )
    facts.append(
        f'<div class="year-fact"><span>{_escape(_t(lang, "wrapped_total_cost"))}</span>'
        f"<b>{_escape(_fmt_cost(float(wrapped.get('total_cost', 0.0))))}</b>"
        f"<small>{_escape(cost_note)}</small></div>"
    )
    hero = (
        f'<div class="year-hero">{art}<div class="wrapped-copy">{crown}'
        f'<div class="wrapped-total" title="{_escape(_fmt_int(total))}">'
        f"{_escape(_spoken_tokens(total, lang))}</div>"
        f'<p class="wrapped-total-label">{_escape(_t(lang, "wrapped_total_tokens"))}</p>'
        f'<p class="wrapped-hint">{_escape(_t(lang, "wrapped_books_hint"))}</p>'
        "</div></div>"
    )
    return hero, "".join(facts)


def _render_chapter(title: str, note: str = "") -> str:
    description = f"<p>{_escape(note)}</p>" if note else ""
    return f'<div class="chapter"><h2>{_escape(title)}</h2>{description}</div>'


def _render_year_card(data: Mapping[str, Any], lang: str, *, has_cube: bool) -> str:
    heatmap, stats = _render_contribution_section(data, lang)
    hero, metrics = _render_wrapped_section(data, lang)
    if hero:
        heatmap = ""  # The banner at the top already shows it.
    hours = _render_persona_section(data, lang)
    if not (heatmap or hero or hours):
        return ""
    chapter = _render_chapter(_t(lang, "year_chapter"), _t(lang, "year_note") if has_cube else "")
    row = f'<div class="year-row">{hero}{hours}</div>' if hero or hours else ""
    facts = f'<div class="year-facts">{stats}{metrics}</div>' if stats or metrics else ""
    return f'{chapter}\n  <section class="section year-card">{heatmap}{row}{facts}</section>\n'


def _render_year_banner(
    data: Mapping[str, Any], lang: str, options: tuple[PictureOption, ...], panel: str | None
) -> str:
    wrapped = data.get("wrapped") or {}
    total = int(wrapped.get("total_tokens", 0))
    if total <= 0:
        return ""
    contribution = data.get("contribution") or {}
    streak = int(contribution.get("current_streak", 0))
    active = int(contribution.get("active_days", wrapped.get("active_days", 0)))
    tokens = _spoken_tokens(total, lang)
    heatmap, _ = _render_contribution_section(data, lang, heading=False)
    key = "year_banner_streak" if streak >= 7 else "year_banner_active"
    line = _escape(_t(lang, key, tokens="{tokens}", days="{days}"))
    line = line.replace("{tokens}", f"<b>{_escape(tokens)}</b>").replace(
        "{days}", f"<b>{_fmt_int(streak if streak >= 7 else active)}</b>"
    )
    thumbs = ""
    if options:
        selected = default_picture(options, panel)
        center = next((option for option in options if option.id == selected), options[0])
        sides = [option for option in options if option != center][:2]
        previews = sides[:1] + [center] + sides[1:]
        images = "".join(
            f'<img class="{"year-thumb-current" if option == center else "year-thumb-side"}"'
            f' src="{_escape(option.thumbnail)}" alt="">'
            for option in previews
        )
        thumbs = f'<div class="year-thumbs" aria-hidden="true">{images}</div>'
    return (
        f'  <div class="year-banner"><p>{line}</p>{thumbs}'
        f'<button class="year-cta" type="button" data-share-open>'
        f"{_escape(_t(lang, 'year_share'))}</button>{heatmap}</div>\n"
    )


def _render_session_section(data: Mapping[str, Any], lang: str) -> str:
    sessions = list(data.get("top_sessions", []))
    max_tokens = max((int(session["tokens"]) for session in sessions), default=0)
    slots = project_slots(data)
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
        session_rows.append(
            "<tr>"
            f"<td>#{idx}</td>"
            f'<td class="session-main">{title_html}{tag_html}{meta_html}</td>'
            f'<td class="tokens-cell">{_fmt_tokens(tokens)}'
            f"{render_share_bar(share, project_color(session.get('project'), slots))}</td>"
            f"<td>{_fmt_cost(float(session['cost']))}</td>"
            "</tr>"
        )
    table_html = (
        f'<div class="table-wrap"><table>'
        f"<thead><tr><th>{_escape(_t(lang, 'rank'))}</th>"
        f"<th>{_escape(_t(lang, 'conversation'))}</th>"
        f"<th>{_escape(_t(lang, 'tokens'))}</th>"
        f"<th>{_escape(_t(lang, 'cost'))}</th></tr></thead>"
        f"<tbody>{''.join(session_rows)}</tbody></table></div>"
        if session_rows
        else _empty_line(_t(lang, "empty_sessions"))
    )
    section = _data_section(data, lang, "sessions", table_html, "session-section")
    return (
        f'<details class="session-fold"><summary>{_escape(_t(lang, "session_section"))}</summary>'
        f"{section}</details>"
    )


def _share_config_json(
    lang: str, data: Mapping[str, Any] | None = None, *, interactive: bool = False
) -> str:
    data = data if data is not None else {}
    histogram = (data.get("persona") or {}).get("hour_histogram", [])
    peak = max(range(len(histogram[:24])), key=histogram.__getitem__, default=None)
    peak_time = (
        _t(lang, "image_hour", hour=peak) if peak is not None and histogram[peak] > 0 else ""
    )
    share_config: dict[str, Any] = {
        "collapse": _t(lang, "collapse"),
        "copied": _t(lang, "share_copied"),
        "expand": _t(lang, "expand"),
        "pathCopied": _t(lang, "share_path_copied"),
        "projectShare": _t(lang, "project_share"),
        "projectOthers": _t(lang, "project_others"),
        "unattributedProjects": _t(lang, "unattributed_projects"),
        "unattributedTools": _t(lang, "unattributed_tools"),
        "maskProject": _t(lang, "mask_project", n="{n}"),
        "sharePicture": picture_config(lang, data, peak_time),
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
        share_config["quota"] = quota_config(lang)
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
                "kpiAverageSince": _t(lang, "kpi_average_since", date="{date}", value="{value}"),
                "kpiActiveValue": _t(lang, "kpi_active_value", active="{active}", total="{total}"),
                "kpiUsual": _t(lang, "kpi_usual", value="{value}"),
                "kpiSameAsPrev": _t(lang, "kpi_same_as_prev"),
                "kpiTokens": _t(lang, "kpi_tokens"),
                "kpiCost": _t(lang, "kpi_cost"),
                "kpiActive": _t(lang, "kpi_active"),
                "narrative": _t(
                    lang,
                    "narrative",
                    project="{project}",
                    pct="{pct}",
                ),
                "narrativeNone": _t(lang, "narrative_none"),
                "narrativeDayOver": _t(
                    lang,
                    "narrative_day_over",
                    day="{day}",
                    ratio="{ratio}",
                    project="{project}",
                ),
                "narrativeDayNear": _t(
                    lang,
                    "narrative_day_near",
                    day="{day}",
                    project="{project}",
                ),
                "narrativeDayUnder": _t(
                    lang,
                    "narrative_day_under",
                    day="{day}",
                    pct="{pct}",
                    project="{project}",
                ),
                "narrativeDayPlain": _t(
                    lang,
                    "narrative_day_plain",
                    day="{day}",
                    project="{project}",
                ),
                "dayToday": _t(lang, "day_today"),
                "dayDate": _t(lang, "day_date", date="{date}"),
                "kpiSameAsUsualWeek": _t(lang, "kpi_same_as_usual_week"),
                "vsUsualWeek": _t(lang, "kpi_vs_usual_week"),
                "projectSection": _t(lang, "project_section"),
                "projectsMore": _t(lang, "projects_more", count="{count}", pct="{pct}"),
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
    return script_json(share_config)


def _csv_cost(value: float | None) -> str:
    if value is None:
        return "—"
    return str(half_up(value, 4 if 0 < value < 1 else 2))


def _build_csv_data(data: Mapping[str, Any], lang: str, *, mask_projects: bool = False) -> str:
    out = StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(["type", "name", "share_pct", "tokens", "cost_usd"])
    total = int(data.get("summary", {}).get("total_tokens", 0))
    projects = _project_rows_with_other(data, lang)
    for idx, item in enumerate(projects, start=1):
        if item.get("is_unattributed"):
            name = _t(lang, "unattributed_projects")
        elif mask_projects and not item.get("is_other"):
            name = f"Project {idx}"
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
    return REPORT_CSS + REPORT_PICTURE_CSS


def _render_scripts(share_config_json: str) -> str:
    report_js = REPORT_JS_TEMPLATE.replace("__SHARE_CONFIG_JSON__", share_config_json)
    return f"{HTML_TO_IMAGE_UMD}\n{report_js}\n{REPORT_DAILY_CHART_JS}\n{REPORT_QUOTA_JS}\n{REPORT_FILTER_JS}\n{REPORT_PICTURE_JS}\n{REPORT_SHARE_JS}"


def generate_html(
    data: ReportData | Mapping[str, Any],
    language: str | None = None,
    default_range: str | None = None,
    *,
    picture_uri: str | None = None,
    picture_options: tuple[PictureOption, ...] = (),
    panel: str | None = None,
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
    share_config_json = _share_config_json(lang, report_data, interactive=has_cube)
    csv_data_json = script_json(_build_csv_data(report_data, lang))
    masked_csv_data_json = script_json(_build_csv_data(report_data, lang, mask_projects=True))
    cube_data_node = ""
    if "cube" in report_data:
        slots = project_slots(report_data)
        # Slots line up with cube.projects, so masking the names masks everything.
        cube_data = {
            **report_data["cube"],
            "project_slots": [slots.get(str(name), 0) for name in report_data["cube"]["projects"]],
        }
        cube_data_json = script_json(cube_data)
        cube_data_node = (
            f'<script type="application/json" id="usage-cube-data">{cube_data_json}</script>\n'
        )
    session_data_node = ""
    if "sessions" in report_data:
        session_data_json = script_json(report_data["sessions"])
        session_data_node = f'<script type="application/json" id="usage-session-data">{session_data_json}</script>\n'
    title = _t(lang, "title")
    detail_sections = ""
    if not is_empty:
        detail_sections = (
            f"{render_quota_sections(report_data)}"
            f"  {_render_chapter(_t(lang, 'detail_chapter'), _t(lang, 'detail_note'))}\n"
            f"  {_render_trend_section(report_data, lang, date_to)}\n"
            f"  {_render_tools_section(report_data, lang)}\n"
            f"  {_render_project_section(report_data, lang)}\n"
            f"  {_render_session_section(report_data, lang)}\n"
            f"  {_render_appendix(report_data, lang)}\n"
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
  {_render_header(report_data, lang, title, generated_at)}
{_render_year_banner(report_data, lang, picture_options if picture_uri else (), panel)}  {render_share_dialog(lang, render_picture_picker(lang, picture_uri, picture_options, panel))}
  <div class="filter-scope">
  {_date_filter(report_data, lang)}
  <div class="summary-band">
  {_render_narrative(report_data, lang, is_empty)}
  {_render_cards_section(cards, interactive=has_cube)}
  </div>
{detail_sections}  </div>
{_render_year_card(report_data, lang, has_cube=has_cube)}  {_render_sponsor_section(lang)}
</main>
<script type="application/json" id="usage-csv-data">{csv_data_json}</script>
<script type="application/json" id="usage-masked-csv-data">{masked_csv_data_json}</script>
{cube_data_node}{session_data_node}{quota_data_node(report_data)}<script>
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
    *,
    panel: str | None = None,
) -> str:
    reports_dir = Path.home() / ".usage-reports"
    if out_path:
        path = Path(os.path.expanduser(out_path))
        display_path = str(path.expanduser())
    else:
        reports_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = reports_dir / f"usage-report-{datetime.now().strftime('%Y%m%d-%H%M%S')}.html"
        display_path = f"~/.usage-reports/{path.name}"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    uri, options = prepare_pictures(reports_dir)
    path.write_text(
        generate_html(
            data, language, default_range, picture_uri=uri, picture_options=options, panel=panel
        ),
        encoding="utf-8",
        # A title cut in the middle of an emoji cannot be encoded.
        errors="replace",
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
