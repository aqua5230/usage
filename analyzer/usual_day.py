# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any


@dataclass(frozen=True)
class UsualDay:
    tokens: float
    cost: float
    projects: dict[str, float]


def usual_day(data: Mapping[str, Any]) -> UsualDay | None:
    """Return average usage over active days in the prior 14 calendar days."""
    date_from = str(data.get("date_from", ""))
    date_to = str(data.get("date_to", ""))
    if not date_from or date_from != date_to:
        return None
    cube = data.get("cube")
    if not isinstance(cube, Mapping):
        return None
    dates = cube.get("dates", [])
    rows = cube.get("rows", [])
    if not isinstance(dates, list) or not isinstance(rows, list):
        return None
    target = date.fromisoformat(date_from)
    prev_from = (target - timedelta(days=14)).isoformat()
    prev_to = (target - timedelta(days=1)).isoformat()
    projects = cube.get("projects", [])
    project_tokens: dict[str, int] = defaultdict(int)
    by_day_tokens: dict[str, int] = {}
    by_day_cost: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, list) or len(row) < 9:
            continue
        idx = int(row[0])
        if not 0 <= idx < len(dates):
            continue
        day = str(dates[idx])
        if prev_from <= day <= prev_to:
            tokens = sum(int(v or 0) for v in row[4:8])
            by_day_tokens[day] = by_day_tokens.get(day, 0) + tokens
            project_index = int(row[3])
            if 0 <= project_index < len(projects):
                project_tokens[str(projects[project_index])] += tokens
            by_day_cost[day] = by_day_cost.get(day, 0.0) + float(row[8] or 0)
    active_days = [day for day, tok in by_day_tokens.items() if tok > 0]
    if len(active_days) < 3:
        return None
    count = len(active_days)
    return UsualDay(
        sum(by_day_tokens[day] for day in active_days) / count,
        sum(by_day_cost[day] for day in active_days) / count,
        {name: tokens / count for name, tokens in project_tokens.items()},
    )
