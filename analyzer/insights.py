# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from math import floor, sqrt
from typing import Any, cast

from analyzer.usual_day import usual_day

INSIGHT_CHANGE = "change"
INSIGHT_SPIKE = "spike"
INSIGHT_RECENT = "recent"
INSIGHT_SHIFT = "shift"

# Insights are anomaly-only: every component below stays silent unless its
# threshold trips, and an empty list is a valid (common) result — the report
# renders a quiet "nothing unusual" line instead of padding with filler.
_SPIKE_MULTIPLIER_THRESHOLD = 3.0


def build_insights(data: dict[str, Any]) -> list[dict[str, Any]]:
    components: list[dict[str, Any]] = []
    single_day = _is_single_day(data)

    change = _build_change(data, single_day=single_day)
    if change is not None:
        components.append(change)
    recent = None if change is not None or single_day else _build_recent(data)
    if recent is not None and not 0.85 <= recent["ratio"] < 1.15:
        components.append(recent)

    change_project = change.get("project") if change else None
    shift = _build_shift(data, single_day=single_day, change_project=change_project)
    if shift is not None:
        components.append(shift)

    # The recent trend says more about a long range than its single highest day.
    spike = _find_spike(_recorded_daily(data)) if recent is None else None
    if spike is not None:
        summary = _mapping_value(data.get("summary"))
        total_tokens = _int_value(summary.get("total_tokens")) if summary else 0
        share = floor(spike["tokens"] / total_tokens * 100 + 0.5) if total_tokens > 0 else 0
        component: dict[str, Any] = {
            "type": INSIGHT_SPIKE,
            "key": "insights_spike_v2",
            "date": spike["date"],
            "tokens": spike["tokens"],
            "mean_multiplier": spike["mean_multiplier"],
            "share": share,
        }
        lead = _lead_project(data, spike["date"])
        if lead is not None:
            component["key"] = "insights_spike_top"
            component["project"] = lead[0]
            component["pct"] = floor(lead[1] / spike["tokens"] * 100 + 0.5)
        components.append(component)

    return components


def _is_single_day(data: dict[str, Any]) -> bool:
    date_from = _str_value(data.get("date_from"), "")
    date_to = _str_value(data.get("date_to"), "")
    if date_from and date_to:
        return date_from == date_to
    summary = _mapping_value(data.get("summary"))
    return summary is not None and _int_value(summary.get("total_days")) == 1


def _current_project_tokens(data: dict[str, Any]) -> dict[str, int]:
    cube = _mapping_value(data.get("cube")) or {}
    rows = cube.get("rows")
    if rows is None:
        return {
            item["project"]: _int_value(item.get("tokens")) for item in data.get("by_project", [])
        }
    dates = cube["dates"]
    names = cube["projects"]
    start, end = data["date_from"], data["date_to"]
    totals: dict[str, int] = {}
    for row in rows:
        if start <= dates[int(row[0])] <= end:
            name = names[int(row[3])]
            totals[name] = totals.get(name, 0) + sum(int(value) for value in row[4:8])
    return totals


def _build_change(data: dict[str, Any], *, single_day: bool) -> dict[str, Any] | None:
    usual_week = False
    if single_day:
        usual = usual_day(data)
        if usual is None:
            return None
        baseline, previous = usual.tokens, usual.projects
    else:
        comparison = _mapping_value(data.get("comparison")) or {}
        if not comparison.get("has_prev"):
            return None
        usual_week = bool(comparison.get("usual_week"))
        baseline = float(comparison.get("prev_tokens", 0))
        previous = comparison.get("prev_project_tokens", {})
    summary = _mapping_value(data.get("summary")) or {}
    current = _int_value(summary.get("total_tokens"))
    if current <= 0 or baseline <= 0:
        return None
    ratio = current / baseline
    more = ratio >= 1.15
    cube = _mapping_value(data.get("cube")) or {}
    if not more and (ratio >= 0.85 or (single_day and data.get("date_to") == cube.get("today"))):
        return None

    delta = current - baseline
    current_projects = _current_project_tokens(data)
    names = (current_projects.keys() | previous.keys()) - {"", "unknown"}
    result: dict[str, Any] = {
        "type": INSIGHT_CHANGE,
        "key": "insights_more_spread" if more else "insights_less_spread",
        "than": "than_usual_day"
        if single_day
        else "than_usual_week"
        if usual_week
        else "than_previous",
        "ratio": ratio,
    }
    if names:
        contributions = {
            name: current_projects.get(name, 0) - previous.get(name, 0) for name in names
        }
        ranked = sorted(names, key=lambda name: (contributions[name] * (-1 if more else 1), name))
        project = ranked[0]
        shares = [contributions[name] / delta for name in ranked[:3]] + [0.0, 0.0]
        if shares[0] >= 0.5:
            result.update(
                key="insights_more_top" if more else "insights_less_top",
                project=project,
                base=previous.get(project, 0),
                cur=current_projects.get(project, 0),
            )
        # Name two only when they stand out from the third; otherwise it really is spread out.
        elif shares[0] + shares[1] >= 0.5 and shares[1] > 0 and shares[1] >= shares[2] * 1.5:
            result.update(
                key="insights_more_two" if more else "insights_less_two",
                project=project,
                project2=ranked[1],
            )
    return result


def _build_shift(
    data: dict[str, Any], *, single_day: bool, change_project: str | None
) -> dict[str, Any] | None:
    new_project = _build_new_project_shift(data, single_day=single_day)
    if new_project is not None and new_project["project"] != change_project:
        return new_project
    return _build_model_shift(data, single_day=single_day)


def _build_new_project_shift(
    data: dict[str, Any], *, single_day: bool = False
) -> dict[str, Any] | None:
    comparison = _mapping_value(data.get("comparison"))
    if comparison is None or not bool(comparison.get("has_prev")):
        return None

    prev_projects = {
        _str_value(project, "") for project in _list_value(comparison.get("prev_projects"))
    }
    for project in _list_value(data.get("by_project")):
        item = _mapping_value(project)
        if item is None:
            continue
        name = _str_value(item.get("project"), "unknown")
        pct = _float_value(item.get("pct"))
        if pct >= 15.0 and name and name != "unknown" and name not in prev_projects:
            return {
                "type": INSIGHT_SHIFT,
                "key": "insights_shift_new_project_day"
                if single_day
                else "insights_shift_new_project",
                "project": name,
                "pct": _round_pct(pct),
            }
    return None


def _build_model_shift(data: dict[str, Any], *, single_day: bool = False) -> dict[str, Any] | None:
    comparison = _mapping_value(data.get("comparison"))
    if comparison is None or not bool(comparison.get("has_prev")):
        return None

    top_model = _first_mapping(data.get("by_model"))
    prev_model_share = _mapping_value(comparison.get("prev_model_share"))
    if top_model is None or prev_model_share is None:
        return None

    model = _str_value(top_model.get("model"), "unknown")
    pct = _float_value(top_model.get("pct"))
    prev_pct = _float_value(prev_model_share.get(model))
    if pct - prev_pct < 10.0:
        return None

    if model not in prev_model_share:
        return {
            "type": INSIGHT_SHIFT,
            "key": "insights_model_new_day" if single_day else "insights_model_new",
            "model": model,
            "pct": _round_pct(pct),
        }

    top_project = _str_value(top_model.get("top_project"), "")
    if top_project and top_project != "unknown":
        return {
            "type": INSIGHT_SHIFT,
            "key": "insights_shift_model_up_day" if single_day else "insights_shift_model_up",
            "model": model,
            "prev_pct": _round_pct(prev_pct),
            "pct": _round_pct(pct),
            "project": top_project,
        }
    return {
        "type": INSIGHT_SHIFT,
        "key": "insights_shift_model_up_day_plain"
        if single_day
        else "insights_shift_model_up_plain",
        "model": model,
        "prev_pct": _round_pct(prev_pct),
        "pct": _round_pct(pct),
    }


def _build_recent(data: dict[str, Any]) -> dict[str, Any] | None:
    """Compare the last four weeks with the four before, when nothing precedes the range."""
    comparison = _mapping_value(data.get("comparison")) or {}
    cube = _mapping_value(data.get("cube")) or {}
    if comparison.get("has_prev") or data.get("date_to") != cube.get("today"):
        return None
    tokens = [point["tokens"] for point in _daily_points(_recorded_daily(data))]
    recent, before = sum(tokens[-28:]), sum(tokens[-56:-28])
    if len(tokens) < 56 or recent <= 0 or before <= 0:
        return None
    return {
        "type": INSIGHT_RECENT,
        "key": "insights_recent",
        "recent": recent / 4,
        "ratio": recent / before,
    }


def _recorded_daily(data: dict[str, Any]) -> object:
    """Drop the days before the first recorded usage; they would pull the average down."""
    daily = data.get("daily_trend")
    cube = _mapping_value(data.get("cube")) or {}
    first = min(
        (
            str(cube["dates"][int(row[0])])
            for row in _list_value(cube.get("rows"))
            if isinstance(row, list) and sum(int(value) for value in row[4:8]) > 0
        ),
        default=None,
    )
    if first is None:
        return daily
    return [point for point in _daily_points(daily) if point["date"] >= first]


def _lead_project(data: dict[str, Any], day: str) -> tuple[str, int] | None:
    """Return the named project that used the most tokens on ``day``."""
    cube = _mapping_value(data.get("cube")) or {}
    totals: dict[int, int] = {}
    for row in _list_value(cube.get("rows")):
        if isinstance(row, list) and cube["dates"][int(row[0])] == day:
            index = int(row[3])
            totals[index] = totals.get(index, 0) + sum(int(value) for value in row[4:8])
    named = [
        (-tokens, index)
        for index, tokens in totals.items()
        if tokens > 0 and cube["projects"][index] not in (None, "", "unknown")
    ]
    if not named:
        return None
    tokens, index = min(named)
    return str(cube["projects"][index]), -tokens


def _find_spike(raw_daily: object) -> dict[str, Any] | None:
    daily = _daily_points(raw_daily)
    if len(daily) < 2:
        return None

    token_values = [point["tokens"] for point in daily]
    mean = sum(token_values) / len(token_values)
    if mean <= 0.0:
        return None

    variance = sum((tokens - mean) ** 2 for tokens in token_values) / len(token_values)
    stdev = sqrt(variance)
    threshold = mean + stdev

    candidates = [
        point
        for point in daily
        if point["tokens"] > threshold and point["tokens"] >= mean * _SPIKE_MULTIPLIER_THRESHOLD
    ]
    if not candidates:
        return None

    spike = sorted(candidates, key=lambda point: (-point["tokens"], point["date"]))[0]
    return {
        "date": spike["date"],
        "tokens": spike["tokens"],
        "cost_usd": _round_cost(spike["cost"]),
        "mean_tokens": floor(mean * 10 + 0.5) / 10,
        "stdev_tokens": floor(stdev * 10 + 0.5) / 10,
        "mean_multiplier": spike["tokens"] / mean,
    }


def _daily_points(raw_daily: object) -> list[dict[str, Any]]:
    daily = _list_value(raw_daily)
    points: list[dict[str, Any]] = []
    for raw_point in daily:
        point = _mapping_value(raw_point)
        if point is None:
            continue
        date = _str_value(point.get("date"), "")
        tokens = _int_value(point.get("tokens"))
        if not date or tokens < 0:
            continue
        points.append(
            {
                "date": date,
                "tokens": tokens,
                "cost": _float_value(point.get("cost")),
            }
        )
    return points


def _first_mapping(value: object) -> dict[str, Any] | None:
    items = _list_value(value)
    if not items:
        return None
    return _mapping_value(items[0])


def _mapping_value(value: object) -> dict[str, Any] | None:
    if isinstance(value, dict):
        return cast(dict[str, Any], value)
    return None


def _list_value(value: object) -> list[object]:
    if isinstance(value, list):
        return value
    return []


def _str_value(value: object, default: str) -> str:
    if isinstance(value, str):
        return value
    return default


def _int_value(value: object) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return 0


def _float_value(value: object) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, int | float):
        return float(value)
    return 0.0


def _round_cost(value: float) -> float:
    return round(value, 4)


def _round_pct(value: float) -> float:
    return floor(value * 10 + 0.5) / 10
