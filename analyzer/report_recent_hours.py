# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import TypedDict

from adapters.types import UsageEntry

from . import ledger_backfill, usage_snapshot


class RecentHourAgent(TypedDict):
    id: str
    name: str
    hours: list[list[int]]


class RecentHours(TypedDict):
    now: str
    start: str
    covers_from: str | None
    agents: list[RecentHourAgent]


def build_recent_hours(
    entries: Iterable[UsageEntry],
    agent_names: Mapping[str, str],
    now: datetime,
    *,
    zone: tzinfo | None = None,
) -> RecentHours:
    local_now = now.astimezone(zone)
    start = local_now.date() - timedelta(days=13)
    now_utc = now.astimezone(UTC)
    first: date | None = None
    hours: dict[str, list[list[int]]] = {}
    seen: set[tuple[str, str, str, str, datetime]] = set()
    for entry in entries:
        if ledger_backfill.is_ledger_entry(entry) or usage_snapshot.is_replayed_entry(entry):
            continue
        local = entry.timestamp
        if local.tzinfo or zone is None:
            local = local.astimezone(zone)
        else:
            local = local.replace(tzinfo=zone)
        instant = local.astimezone(UTC)
        if instant > now_utc:
            continue
        day = local.date()
        if first is None or day < first:
            first = day
        if day < start or entry.total_tokens <= 0 or entry.agent_id in {"", "unknown"}:
            continue
        # The weekly preload can overlap the report's regular live records.
        key = (entry.agent_id, entry.session_id, entry.message_id, entry.request_id, instant)
        if key in seen:
            continue
        seen.add(key)
        if entry.agent_id not in hours:
            hours[entry.agent_id] = [[0] * 24 for _ in range(14)]
        hours[entry.agent_id][(day - start).days][local.hour] += entry.total_tokens

    return {
        "now": local_now.strftime("%Y-%m-%d %H:%M"),
        "start": start.isoformat(),
        "covers_from": max(first, start).isoformat() if first is not None else None,
        "agents": [
            {"id": agent, "name": agent_names.get(agent, agent), "hours": values}
            for agent, values in sorted(
                hours.items(), key=lambda item: (-sum(map(sum, item[1])), item[0])
            )
        ],
    }
