# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Current weekly quota readings and their day-by-day estimates."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from typing import TypedDict

from adapters.types import UsageEntry

from .dispatch_ledger import QuotaWindow, quota_label, quota_order, weigh_entries

# The report lists this many conversations per date range.
_LISTED = 10


class QuotaInfo(TypedDict):
    name: str
    agent: str
    used_pct: float
    started: str
    resets: str


class QuotaConversation(TypedDict):
    title: str
    project_idx: int
    date: str


class QuotaUsage(TypedDict):
    quotas: list[QuotaInfo]
    # What every project index here points to: the report's own list, then the rest of the week.
    projects: list[str]
    conversations: list[QuotaConversation]
    # [conversation index, project index, 1 if Claude handed this session to another tool]
    sessions: list[list[int]]
    # [date, session index, quota index, share of the weekly quota in percent]
    rows: list[tuple[str, int, int, float]]


def credit_scratch_projects(
    entries: Iterable[UsageEntry],
    owners: Mapping[tuple[str, str], str],
    claude_projects: Collection[str],
) -> list[UsageEntry]:
    """Credit handed-out work in a scratch folder to the conversation that sent it.

    Claude often gives Codex or Antigravity a throwaway folder ("A", "v5"). A folder Claude
    was never opened in is taken to be one of those; any other folder stays its own project.
    """
    entries = list(entries)
    totals: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for entry in entries:
        if entry.agent_id == "claude-code" and entry.project:
            totals[entry.session_id][entry.project] += entry.total_tokens
    home = {
        session: min(tokens, key=lambda name: (-tokens[name], name))
        for session, tokens in totals.items()
    }

    def credited(entry: UsageEntry) -> UsageEntry:
        owner = owners.get((entry.agent_id, entry.session_id))
        if owner not in home or entry.project in claude_projects:
            return entry
        return replace(entry, project=home[owner])

    return [credited(entry) for entry in entries]


def build_quota_usage(
    entries: Iterable[UsageEntry],
    windows: dict[str, QuotaWindow],
    now: datetime,
    owners: Mapping[tuple[str, str], str],
    titles: Mapping[str, str],
    report_projects: Sequence[str],
) -> QuotaUsage:
    """Spread each live quota's used percentage over the days and sessions that used it.

    A session Claude started in another tool belongs to the conversation it came from.
    """
    tokens: dict[tuple[str, tuple[str, str], str], int] = defaultdict(int)
    totals: dict[str, int] = defaultdict(int)
    projects: dict[tuple[str, str], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    started: dict[tuple[str, str], datetime] = {}
    for entry, group, weight, current in weigh_entries(entries, windows, now):
        if not current or windows[group].resets_at <= now or quota_label(group) is None:
            continue
        session = (entry.agent_id, entry.session_id)
        day = entry.timestamp.astimezone().date().isoformat()
        tokens[(day, session, group)] += weight
        totals[group] += weight
        projects[session][entry.project or "unknown"] += entry.total_tokens
        started[session] = min(started.get(session, entry.timestamp), entry.timestamp)

    # The weekly calendar also needs reset times for quotas that have not been used.
    groups = sorted(
        (
            group
            for group, window in windows.items()
            if window.resets_at > now and quota_label(group) is not None
        ),
        key=lambda group: quota_order(group, windows[group].used_pct),
    )
    group_index = {group: index for index, group in enumerate(groups)}
    session_index = {session: index for index, session in enumerate(sorted(projects))}
    root_of = {
        session: ("claude-code", owners[session]) if session in owners else session
        for session in session_index
    }
    root_index = {root: index for index, root in enumerate(sorted(set(root_of.values())))}

    # A short report does not list a project used earlier in the week, but the week still does.
    names = sorted({name for shares in projects.values() for name in shares})
    week_projects = [*report_projects, *(name for name in names if name not in report_projects)]
    project_indices = {name: index for index, name in enumerate(week_projects)}

    def project_idx(session: tuple[str, str]) -> int:
        shares = projects[session]
        name = min(shares, key=lambda item: (-shares[item], item))
        return project_indices[name]

    members: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for session, root in root_of.items():
        members[root].append(session)
    rows = [
        (
            day,
            session_index[session],
            group_index[group],
            round(weight / totals[group] * windows[group].used_pct, 4),
        )
        for (day, session, group), weight in sorted(tokens.items())
    ]
    listed = _listed_roots(rows, {session_index[s]: root_index[r] for s, r in root_of.items()})
    conversations: list[QuotaConversation] = []
    for root, index in root_index.items():
        # A conversation from before the reset can own work done after it.
        source = root if root in projects else min(members[root], key=lambda item: started[item])
        titled = root[0] == "claude-code" and index in listed
        conversations.append(
            {
                "title": titles.get(root[1], "").strip() if titled else "",
                "project_idx": project_idx(source),
                "date": f"{min(started[item] for item in members[root]).astimezone():%m/%d}",
            }
        )
    return {
        "quotas": [
            {
                "name": quota_label(group) or group,
                "agent": group.partition(":")[0],
                "used_pct": windows[group].used_pct,
                "started": f"{(windows[group].resets_at - windows[group].length).astimezone():%Y-%m-%d %H:%M}",
                "resets": f"{windows[group].resets_at.astimezone():%Y-%m-%d %H:%M}",
            }
            for group in groups
        ],
        "projects": week_projects,
        "conversations": conversations,
        "sessions": [
            [root_index[root_of[session]], project_idx(session), int(root_of[session] != session)]
            for session in session_index
        ],
        "rows": rows,
    }


def _listed_roots(rows: list[tuple[str, int, int, float]], roots: Mapping[int, int]) -> set[int]:
    """Return every conversation some date range can list; the other titles stay out of the file."""
    days = sorted({row[0] for row in rows})
    listed: set[int] = set()
    for first in range(len(days)):
        shares: dict[int, dict[int, float]] = defaultdict(lambda: defaultdict(float))
        for day in days[first:]:
            for row_day, session, group, pct in rows:
                if row_day == day:
                    shares[roots[session]][group] += pct
            ranked = sorted(shares, key=lambda root: (-max(shares[root].values()), root))
            listed.update(ranked[:_LISTED])
    return listed
