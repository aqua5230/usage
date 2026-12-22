# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Split each tool's used weekly quota by project, and tell when it runs out."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta
from typing import TypedDict

from adapters.types import UsageEntry

from quota.burn_rate import WARNING_PERCENT_FLOOR, WEEKLY_AVERAGE_WARNING_RATIO

from .dispatch_ledger import QuotaWindow, SessionGroup, quota_label

# A day or less of a new week says little about its pace.
_MIN_ELAPSED = timedelta(days=1)


class ProjectShare(TypedDict):
    project: str
    pct: float


class QuotaProjects(TypedDict):
    quota: str
    used_pct: float
    projects: list[ProjectShare]


class QuotaOutlook(TypedDict):
    quota: str
    used_pct: float
    resets_at: str
    runs_out_at: str | None


def build_quota_outlook(windows: Mapping[str, QuotaWindow], now: datetime) -> list[QuotaOutlook]:
    """Return every live weekly quota, most used first.

    ``runs_out_at`` is set only when this week's average pace uses the quota up well before
    it resets, by the same thresholds as the app's own warning.
    """
    result: list[QuotaOutlook] = []
    for key, window in windows.items():
        label = quota_label(key)
        if label is None or window.resets_at <= now or window.used_pct <= 0:
            continue
        elapsed = now - (window.resets_at - window.length)
        left = window.resets_at - now
        runs_out_at = None
        if elapsed >= _MIN_ELAPSED and WARNING_PERCENT_FLOOR <= window.used_pct < 100:
            until_empty = elapsed * ((100 - window.used_pct) / window.used_pct)
            if until_empty < left * WEEKLY_AVERAGE_WARNING_RATIO:
                runs_out_at = (now + until_empty).isoformat()
        result.append(
            {
                "quota": label,
                "used_pct": window.used_pct,
                "resets_at": window.resets_at.isoformat(),
                "runs_out_at": runs_out_at,
            }
        )
    return sorted(result, key=lambda item: (-item["used_pct"], item["quota"]))


def build_quota_projects(
    estimates: Mapping[SessionGroup, float],
    used_pct: Mapping[str, float],
    entries: Iterable[UsageEntry],
) -> list[QuotaProjects]:
    """Return one item per quota with a live reading, its projects sorted by share.

    ``estimates`` already spreads each quota's used percentage over the sessions of the
    current window; a session belongs to the project most of its tokens went to.
    """
    session_tokens: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for entry in entries:
        project = entry.project or "unknown"
        session_tokens[(entry.agent_id, entry.session_id)][project] += entry.total_tokens

    shares: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for (agent_id, session_id, group), value in estimates.items():
        if value <= 0 or group not in used_pct:
            continue
        tokens = session_tokens.get((agent_id, session_id)) or {"unknown": 0}
        shares[group][min(tokens, key=lambda name: (-tokens[name], name))] += value

    result: list[QuotaProjects] = []
    for group, projects in shares.items():
        label = quota_label(group)
        if label is None:
            continue
        ranked = sorted(projects.items(), key=lambda item: (-item[1], item[0]))
        result.append(
            {
                "quota": label,
                "used_pct": used_pct[group],
                "projects": [{"project": name, "pct": pct} for name, pct in ranked],
            }
        )
    return sorted(result, key=lambda item: (-item["used_pct"], item["quota"]))
