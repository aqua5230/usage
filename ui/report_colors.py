# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""One color per tool and per project, shared by every chart in the report."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from typing import Any

from .report_charts import is_unattributed

OTHER_COLOR = "var(--color-other)"
REST_COLOR = "var(--color-rest)"
# Tools are shades of grey, so colour always means a project.
TOOL_COLORS = {
    "claude-code": "var(--tool-claude)",
    "codex": "var(--tool-codex)",
    "antigravity": "var(--tool-antigravity)",
    "grok": "var(--tool-grok)",
    "muse": "var(--tool-muse)",
}
TOOL_COLORS_JS = json.dumps(TOOL_COLORS)
_SLOTS = 8
_RANKED_SLOTS = 5
_RECENT_DAYS = 30

# Adapted from Flexoki by Steph Ango (MIT): https://github.com/kepano/flexoki
LIGHT_COLORS = """--tool-claude:#2b2a27;--tool-antigravity:#8b8982;--tool-codex:#b5b3ab;--tool-grok:#5f5d58;--tool-muse:#d3d1ca;
--line:#e8e7e2;--box-line:#dbd9d2;--trough:#efeeea;--quota-other:#94918a;
--project-1:#4385be;--project-2:#a02f6f;--project-3:#ad8301;--project-4:#5e409d;--project-5:#24837b;--project-6:#8a6d4b;--project-7:#ad8301;--project-8:#878580;
--number-1:#18181b;--number-2:#18181b;--number-3:#18181b;--brand:#3171b2;--on-brand:#fff;--warn:#bc5215;--ok:#24837b;--heat:color-mix(in srgb,#282726 55%,#fff);--heat-max:#282726;
--contrib-0:var(--faint);--contrib-1:color-mix(in srgb,#282726 22%,#fff);--contrib-2:color-mix(in srgb,#282726 37%,#fff);--contrib-3:var(--heat);--contrib-4:var(--heat-max)"""
DARK_COLORS = """--tool-claude:#e6e4d9;--tool-antigravity:#9f9d96;--tool-codex:#6b6964;--tool-grok:#c3c1b9;--tool-muse:#4a4845;
--line:#2f2e2b;--box-line:#383734;--trough:#2a2927;--quota-other:#8f8c84;
--project-1:#92bfdb;--project-2:#ce5d97;--project-3:#d0a215;--project-4:#8b7ec8;--project-5:#3aa99f;--project-6:#b89872;--project-7:#d0a215;--project-8:#9f9d96;
--number-1:#e6e4d9;--number-2:#e6e4d9;--number-3:#e6e4d9;--brand:#92bfdb;--on-brand:#100f0f;--warn:#ec8b49;--ok:#5abdac;--heat:color-mix(in srgb,#e6e4d9 52%,#1b1a19);--heat-max:#e6e4d9;
--contrib-0:var(--faint);--contrib-1:color-mix(in srgb,#e6e4d9 13%,#1b1a19);--contrib-2:color-mix(in srgb,#e6e4d9 28%,#1b1a19);--contrib-3:var(--heat);--contrib-4:var(--heat-max)"""


def tool_color(agent_id: object) -> str:
    return TOOL_COLORS.get(str(agent_id), OTHER_COLOR)


def project_slots(data: Mapping[str, Any]) -> dict[str, int]:
    """Give the busiest recent projects, then those in the quota split, a fixed color slot.

    The slot ignores the selected dates, so a project keeps its color in every range.
    """
    totals: Counter[str] = Counter()
    cube = data.get("cube")
    if isinstance(cube, Mapping):
        dates = [str(day) for day in cube.get("dates", [])]
        recent = set(sorted(dates)[-_RECENT_DAYS:])
        projects = cube.get("projects", [])
        for row in cube.get("rows", []):
            if dates[int(row[0])] in recent:
                totals[str(projects[int(row[3])])] += sum(int(value) for value in row[4:8])
    else:
        for project in data.get("by_project", []):
            totals[str(project["project"])] += int(project["tokens"])
    names = [
        name
        for name, tokens in sorted(totals.items(), key=lambda item: (-item[1], item[0]))
        if tokens > 0 and not is_unattributed(name)
    ][:_RANKED_SLOTS]
    shown = sorted(
        (item for quota in data.get("quota_projects") or [] for item in quota["projects"][:3]),
        key=lambda item: -float(item["pct"]),
    )
    for item in shown:
        name = str(item["project"])
        if name not in names and not is_unattributed(name):
            names.append(name)
    return {name: slot for slot, name in enumerate(names[:_SLOTS], 1)}


def project_color(name: object, slots: Mapping[str, int]) -> str:
    slot = slots.get(str(name))
    return f"var(--project-{slot})" if slot else OTHER_COLOR
