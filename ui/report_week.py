"""Report header, weekly payload and expandable details."""

from collections.abc import Mapping
from datetime import datetime
from html import escape
from typing import Any

from usage_common.i18n import _t

from .report_brand import BRAND_LOGO
from .report_charts import is_unattributed, script_json
from .report_colors import TOOL_COLORS_JS, project_slots
from .report_tokens import TOKEN_COUNT_JS
from .report_week_board import WEEK_BOARD_JS
from .report_week_model import WEEK_MODEL_JS
from .report_week_view import WEEK_VIEW_JS
from .report_recent import RECENT_JS

_WEEK_LABELS = [
    "label",
    "race",
    "pick_quota",
    "remaining",
    "exhausted",
    "low",
    "empty_at",
    "all_ok",
    "none_early",
    "switch",
    "reset",
    "reset_short",
    "full",
    "waiting",
    "fresh",
    "enough",
    "switch_short",
    "battery_out",
    "battery_fresh",
    "battery_ok",
    "unrecorded",
    "unused",
    "exhausted_plain",
    "exhausted_accent",
    "low_accent",
    "empty_wait",
    "switch_accent",
    "day_time",
    "peak_used",
    "heat_time_day",
    "no_work",
    "peak_one",
    "peak_many",
    "peak_share",
    "peak_all",
    "day_use",
    "project_one",
    "project_many",
    "project_peak",
    "choose_day",
    "used",
    "left",
    "column",
    "replay",
    "caveat",
    "projects",
    "day_projects",
    "choose_project",
    "whole",
    "jobs",
    "jobs_note",
    "more",
    "untitled",
    "also",
    "other",
    "today",
    "tomorrow",
    "dawn",
    "morning",
    "noon",
    "afternoon",
    "evening",
    "join",
    "recent_title",
    "recent_up",
    "recent_down",
    "recent_same",
    "recent_now",
    "recent_before",
    "compare_note",
    "hour_unit",
    "busiest",
    "heat_time",
    "heat_hint",
    "heat_none",
    "less",
    "more_heat",
    "details_open",
    "details_close",
]
_FIELDS = [
    "quota",
    "value",
    "when",
    "best",
    "wait",
    "date",
    "time",
    "days",
    "day",
    "project",
    "count",
    "share",
    "unit",
    "from",
    "to",
    "part",
    "quotas",
    "reset",
]


def _label(lang: str, key: str, **kwargs: object) -> str:
    return _t(lang, f"report_week_{key}", **kwargs)


def _week_labels(lang: str) -> dict[str, str]:
    return {
        key: _label(lang, key, **{field: "{" + field + "}" for field in _FIELDS})
        for key in _WEEK_LABELS
    }


def render_week_header(lang: str, title: str, generated: datetime) -> str:
    local_time = generated.strftime("%Y-%m-%d %H:%M")
    return f"""<header class="week-header">
  <div class="week-brand">{BRAND_LOGO}<div><b>usage</b>
    <p class="week-stamp"><span>{escape(_label(lang, "label"))}</span>
    <time datetime="{local_time.replace(" ", "T")}" data-week-stamp>{generated.year}/{generated.month}/{generated.day} {generated:%H:%M}</time></p></div></div>
  <div data-week-lead><h1>{escape(title)}</h1></div>
  <div class="header-buttons">
    <button class="share-trigger" type="button" data-theme-toggle data-light-label="{escape(_t(lang, "report_theme_light"))}" data-dark-label="{escape(_t(lang, "report_theme_dark"))}" data-light-aria="{escape(_t(lang, "report_theme_switch_light"))}" data-dark-aria="{escape(_t(lang, "report_theme_switch_dark"))}" aria-label="{escape(_t(lang, "report_theme_switch_light"))}"><span data-theme-icon aria-hidden="true">☀</span><span data-theme-label>{escape(_t(lang, "report_theme_light"))}</span></button>
    <button class="share-trigger" type="button" data-share-open><span aria-hidden="true">↗</span>{escape(_t(lang, "report_share_button_label"))}</button>
  </div>
</header>"""


def render_week_details(lang: str, body: str, *, opened: bool) -> str:
    return (
        f'<details class="week-details"{" open" if opened else ""}>'
        f"<summary><span>{escape(_label(lang, 'details_open'))}</span>"
        f"<span>{escape(_label(lang, 'details_close'))}</span></summary>"
        f'<div class="filter-scope">{body}</div></details>'
    )


def week_data_node(data: Mapping[str, Any], lang: str, generated: datetime) -> str:
    usage = data.get("quota_usage") or {}
    recent = data.get("recent_hours")
    # A day with no use yet still has a week behind it, so the report's own period is ignored.
    if not (usage.get("quotas") or (recent and recent["agents"])):
        return ""
    projects = usage.get("projects") or (data.get("cube") or {}).get("projects", [])
    slots = project_slots(data) if usage.get("quotas") else {}
    payload = {
        "usage": {key: value for key, value in usage.items() if key != "projects"},
        "recent": recent,
        "now": recent["now"] if recent else generated.strftime("%Y-%m-%d %H:%M"),
        "projects": [None if is_unattributed(name) else name for name in projects],
        "slots": [slots.get(name, 0) for name in projects],
        "labels": _week_labels(lang),
        "workMask": _t(lang, "report_mask_work", n="{n}"),
    }
    return f'<script type="application/json" id="usage-week-data">{script_json(payload)}</script>\n'


REPORT_WEEK_JS = (
    "(() => {\n"
    + TOKEN_COUNT_JS
    + WEEK_MODEL_JS
    + RECENT_JS.replace("/* TOOL_COLORS */", TOOL_COLORS_JS)
    + WEEK_BOARD_JS
    + WEEK_VIEW_JS
    + "\n})();"
)
