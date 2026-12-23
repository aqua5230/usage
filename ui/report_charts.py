# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import json
import html
import math
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# Longer ranges show one bar per week; daily bars get too thin to read.
WEEKLY_CHART_MIN_DAYS = 62


def script_json(value: object) -> str:
    """Dump JSON for a <script> tag; a raw "<" could close the tag or hide the ones after it."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def half_up(value: float | Decimal, digits: int) -> Decimal:
    """Round an exact half up like the browser, so numbers stay put once the page script runs."""
    return Decimal(value).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP)


def is_unattributed(value: object) -> bool:
    return value in (None, "", "unknown")


def _row_in_range(cube: Mapping[str, Any], row: Sequence[Any], data: Mapping[str, Any]) -> bool:
    dates = cube.get("dates", [])
    index = int(row[0])
    if not 0 <= index < len(dates):
        return False
    day = dates[index]
    date_from = data.get("date_from", day)
    date_to = data.get("date_to", day)
    return bool(date_from <= day <= date_to)


def _row_is_unattributed(cube: Mapping[str, Any], row: Sequence[Any]) -> bool:
    projects = cube.get("projects", [])
    index = int(row[3])
    return is_unattributed(projects[index] if 0 <= index < len(projects) else None)


def is_unattributed_project(project: Mapping[str, Any]) -> bool:
    """Usage with no recorded project is totalled separately instead of being ranked."""
    return not project.get("is_other") and is_unattributed(project.get("project"))


def project_chart_rows(data: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Keep legacy totals outside the ten project ranks, without changing report data."""
    projects = list(data.get("by_project", []))
    cube = data.get("cube")
    cube = cube if isinstance(cube, Mapping) else {}
    has_unattributed_in_projects = any(is_unattributed_project(p) for p in projects)
    has_unattributed_in_cube = any(_row_is_unattributed(cube, row) for row in cube.get("rows", []))
    if not has_unattributed_in_projects and not has_unattributed_in_cube:
        return projects

    # The analyzer supplies only ten rows. Recover omitted rows from the embedded
    # cube so legacy totals neither consume a rank nor disappear into Other projects.
    present = {(p["project"], is_unattributed_project(p)) for p in projects}
    missing: dict[tuple[str, bool], dict[str, Any]] = {}
    for row in cube.get("rows", []):
        if not _row_in_range(cube, row, data):
            continue
        name = cube["projects"][int(row[3])]
        row_unattributed = _row_is_unattributed(cube, row)
        key = (name, row_unattributed)
        if key in present:
            continue
        default_item: dict[str, Any] = {
            "project": name,
            "tokens": 0,
            "cost": 0.0,
            "cost_known": False,
        }
        # Recovered rows know whether they are ledger totals; never leave it to inference.
        default_item["is_unattributed"] = row_unattributed
        item = missing.setdefault(key, default_item)
        item["tokens"] += sum(int(value) for value in row[4:8])
        item["cost"] += float(row[8])
        item["cost_known"] |= bool(cube["models"][int(row[2])].get("cost_known"))
    projects.extend(p for p in missing.values() if p["tokens"] > 0 or p["cost"] > 0)
    unknown = [p for p in projects if is_unattributed_project(p)]
    project_order = {name: index for index, name in enumerate(cube.get("projects", []))}
    ranked = sorted(
        [p for p in projects if not is_unattributed_project(p) and not p.get("is_other")],
        key=lambda p: (-p["tokens"], project_order.get(p["project"], len(project_order))),
    )[:10]
    ranked.extend(p for p in projects if p.get("is_other"))
    if unknown:
        ranked.append(
            {
                "project": "unknown",
                "tokens": sum(p["tokens"] for p in unknown),
                "cost": sum(p.get("cost", 0.0) for p in unknown),
                "cost_known": any(p.get("cost_known", True) for p in unknown),
                "is_unattributed": True,
            }
        )
    return ranked


def other_projects_cost_known(
    data: Mapping[str, Any], displayed: Sequence[Mapping[str, Any]]
) -> bool:
    """Return whether remainder projects include any priced model in range."""
    cube = data.get("cube")
    if not isinstance(cube, Mapping) or not cube.get("rows"):
        return True
    cube_projects = cube.get("projects", [])
    cube_models = cube.get("models", [])
    shown = {str(project["project"]) for project in displayed if not project.get("is_other")}
    groups: dict[str, tuple[int, float, bool]] = {}
    for row in cube.get("rows", []):
        if not _row_in_range(cube, row, data) or _row_is_unattributed(cube, row):
            continue
        proj_idx = int(row[3])
        if not 0 <= proj_idx < len(cube_projects):
            continue
        name = str(cube_projects[proj_idx])
        if name in shown:
            continue
        model_idx = int(row[2])
        row_known = 0 <= model_idx < len(cube_models) and bool(
            cube_models[model_idx].get("cost_known")
        )
        tokens, cost, known = groups.get(name, (0, 0.0, False))
        groups[name] = (
            tokens + sum(int(value) for value in row[4:8]),
            cost + float(row[8]),
            known or row_known,
        )
    others = [item for item in groups.values() if item[0] > 0 or item[1] > 0]
    return any(item[2] for item in others) if others else True


def render_trend_bar(value: float, maximum: float, color: str | None = None) -> str:
    width = 0.0
    if value > 0 and maximum > 0:
        width = max(2.0, min(100.0, value / maximum * 100))
    background = f";background:{html.escape(color, quote=True)}" if color else ""
    return f'<div class="trend-bar" aria-hidden="true"><div style="width:{format_percent(width, 2)}{background}"></div></div>'


def render_share_bar(pct: float, color: str | None = None) -> str:
    width = max(2.0, min(100.0, pct)) if pct > 0 else 0.0
    color_style = f";background:{html.escape(color, quote=True)}" if color else ""
    return (
        '<span class="share-bar" aria-hidden="true">'
        f'<span style="width:{format_percent(width, 2)}{color_style}"></span>'
        "</span>"
    )


def render_axis() -> str:
    return (
        '<div class="haxis" aria-hidden="true">'
        + "".join(f'<span style="left:{pct}%">{pct}%</span>' for pct in (0, 25, 50, 75, 100))
        + "</div>"
    )


def render_lane(pct: float, label: str, detail: str = "", color: str | None = None) -> str:
    width = format_percent(max(0.0, min(100.0, pct)))
    background = f";background:{html.escape(color, quote=True)}" if color else ""
    return (
        f'<div class="hlane" style="--value:{width}">'
        f'<div class="hbar" aria-hidden="true" style="width:{width}{background}"></div>'
        f'<span class="htail"><span class="pct">{html.escape(label)}</span>{detail}</span></div>'
    )


def nice_ticks(
    maximum: float, minimum_step: float = 0, *, integer_step: bool = False
) -> list[float]:
    """Choose the lowest ceiling, then the fewest intervals at that ceiling."""
    if maximum <= 0:
        return [0.0]
    if minimum_step == 1 and maximum <= 2:
        return list(range(math.ceil(maximum) + 1))

    # Any valid step is at least maximum / 6. Include the preceding decade
    # to handle a logarithm rounded up at a power-of-ten boundary.
    power = math.floor(math.log10(max(maximum / 6, minimum_step)))
    candidates = []
    for exponent in range(power - 1, power + 2):
        for factor in (1, 2, 2.5, 5):
            step = float(f"{factor}e{exponent}")
            if step < minimum_step or (integer_step and not step.is_integer()):
                continue
            for count in range(3, 7):
                ceiling = float(f"{factor * count}e{exponent}")
                if ceiling >= maximum:
                    candidates.append((ceiling, count, factor, exponent))
    _, count, factor, exponent = min(candidates)
    return [float(f"{i * factor}e{exponent}") for i in range(count + 1)]


def weekly_scale(max_tokens: int) -> tuple[int, int]:
    if max_tokens <= 0:
        return 1, 4
    ticks = nice_ticks(max_tokens, 1, integer_step=True)
    return int(ticks[1]), int(ticks[-1])


def format_axis_tokens(value: float) -> str:
    for unit, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if value >= unit:
            return f"{value / unit:.10f}".rstrip("0").rstrip(".") + suffix
    return f"{value:g}"


def format_percent(value: float, digits: int = 1) -> str:
    scale = 10**digits
    return f"{math.floor(value * scale + 0.5) / scale:.{digits}f}%"


CHART_SCALE_JS = r"""  function niceTicks(maximum, minimumStep = 0, integerStep = false) {
    if (maximum <= 0) return [0];
    if (minimumStep === 1 && maximum <= 2) return Array.from({length: Math.ceil(maximum) + 1}, (_, i) => i);
    const power = Math.floor(Math.log10(Math.max(maximum / 6, minimumStep)));
    let best = null;
    for (let exponent = power - 1; exponent <= power + 1; exponent += 1) {
      for (const factor of [1, 2, 2.5, 5]) {
        const step = Number(`${factor}e${exponent}`);
        if (step < minimumStep || (integerStep && !Number.isInteger(step))) continue;
        for (let count = 3; count <= 6; count += 1) {
          const ceiling = Number(`${factor * count}e${exponent}`);
          if (ceiling >= maximum && (!best || ceiling < best.ceiling || (ceiling === best.ceiling && count < best.count))) {
            best = {ceiling, count, factor, exponent};
          }
        }
      }
    }
    return Array.from({length: best.count + 1}, (_, i) => Number(`${i * best.factor}e${best.exponent}`));
  }
  function formatAxisTokens(value) {
    for (const [unit, suffix] of [[1e9, 'B'], [1e6, 'M'], [1e3, 'K']]) {
      if (value >= unit) return String(Number((value / unit).toFixed(10))) + suffix;
    }
    return String(value);
  }
  function formatPercent(value, digits = 1) {
    const scale = 10 ** digits;
    return `${(Math.floor(value * scale + 0.5) / scale).toFixed(digits)}%`;
  }
"""
