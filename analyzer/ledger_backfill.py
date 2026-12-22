# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Rehydrate only the daily token gap left after snapshot replay."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import TYPE_CHECKING

from adapters.types import UsageEntry
from analyzer import usage_snapshot
from usage_common.pricing import calculate_cost

if TYPE_CHECKING:
    from analyzer.reporter import _YearDay


def is_ledger_entry(entry: UsageEntry) -> bool:
    return entry.session_id.startswith("usage-ledger:")


def _stale_agents(day: _YearDay) -> set[str]:
    versions = day.get("agent_versions", {})
    return {
        agent
        for agent, version in usage_snapshot.TOKEN_COUNT_VERSIONS.items()
        if day["agent_tokens"].get(agent, 0) > 0 and versions.get(agent, 0) < version
    }


def has_stale_agent_version(day: _YearDay) -> bool:
    return bool(_stale_agents(day))


def _non_stale_dimension(
    ledger_tokens: Mapping[str, int], stale_tokens: int, fresh_total: int
) -> dict[str, int]:
    """Bound bucket weights by subtracting stale tokens and routing ambiguity to unknown."""
    guaranteed = {
        key: tokens - stale_tokens for key, tokens in ledger_tokens.items() if tokens > stale_tokens
    }
    assigned = sum(guaranteed.values())
    if assigned < fresh_total:
        guaranteed["unknown"] = guaranteed.get("unknown", 0) + (fresh_total - assigned)
    return guaranteed


def _allocate(
    ledger: Mapping[str, int], current: Mapping[str, int], gap: int
) -> list[tuple[str, int]]:
    weights = {key: max(tokens - current.get(key, 0), 0) for key, tokens in ledger.items()}
    if not any(weights.values()):
        weights = {key: max(tokens, 0) for key, tokens in ledger.items()}
    total = sum(weights.values())
    if total == 0:
        return [("unknown", gap)]
    # Integer largest-remainder allocation keeps every dimension's sum exact.
    shares = {key: gap * weight // total for key, weight in weights.items()}
    ranked = sorted(weights, key=lambda key: (-(gap * weights[key] % total), key))
    for key in ranked[: gap - sum(shares.values())]:
        shares[key] += 1
    return [(key, shares[key]) for key in sorted(shares) if shares[key] > 0]


def merge_with_ledger(
    entries: Sequence[UsageEntry],
    entry_dates: Mapping[int, date],
    days: Mapping[str, _YearDay],
    date_from: date,
    date_to: date,
) -> tuple[list[UsageEntry], dict[int, date]]:
    merged = list(entries)
    dates = dict(entry_dates)
    by_day: dict[date, list[UsageEntry]] = defaultdict(list)
    for entry in entries:
        by_day[entry_dates[id(entry)]].append(entry)
    for day_key, ledger in sorted(days.items()):
        day = date.fromisoformat(day_key)
        if not date_from <= day <= date_to or not any(
            tokens > 0 for tokens in ledger["agent_tokens"].values()
        ):
            continue
        stale_agents = _stale_agents(ledger)
        current = by_day.get(day, [])
        if stale_agents:
            fresh_agents = {
                agent: tokens
                for agent, tokens in ledger["agent_tokens"].items()
                if agent not in stale_agents and tokens > 0
            }
            if not fresh_agents:
                continue
            stale_tokens = sum(ledger["agent_tokens"].get(agent, 0) for agent in stale_agents)
            fresh_total = min(
                max(ledger["total_tokens"] - stale_tokens, 0), sum(fresh_agents.values())
            )
            current = [entry for entry in current if entry.agent_id not in stale_agents]
            gap = fresh_total - sum(entry.total_tokens for entry in current)
            if gap <= 0:
                continue
            dimension_specs: tuple[tuple[str, Mapping[str, int]], ...] = (
                ("agent_id", fresh_agents),
                (
                    "project",
                    _non_stale_dimension(ledger["project_tokens"], stale_tokens, fresh_total),
                ),
                ("model", _non_stale_dimension(ledger["model_tokens"], stale_tokens, fresh_total)),
            )
            cost_gap = 0.0
        else:
            gap = ledger["total_tokens"] - sum(entry.total_tokens for entry in current)
            if gap <= 0:
                continue
            dimension_specs = (
                ("agent_id", ledger["agent_tokens"]),
                ("project", ledger["project_tokens"]),
                ("model", ledger["model_tokens"]),
            )
            cost_gap = max(ledger["cost"] - sum(calculate_cost(entry) for entry in current), 0.0)
        dimensions: list[list[tuple[str, int]]] = []
        for attribute, ledger_tokens in dimension_specs:
            totals: dict[str, int] = defaultdict(int)
            for entry in current:
                totals[getattr(entry, attribute) or "unknown"] += entry.total_tokens
            dimensions.append(_allocate(ledger_tokens, totals, gap))
        # Intersect the three allocations without claiming historical correlations.
        indices = [0, 0, 0]
        remaining = [dimension[0][1] for dimension in dimensions]
        allocated = 0
        while allocated < gap:
            tokens = min(remaining)
            agent, project, model = (
                dimension[index][0] for dimension, index in zip(dimensions, indices, strict=True)
            )
            synthetic_id = f"usage-ledger:{day_key}:{allocated}"
            entry = UsageEntry(
                timestamp=datetime.combine(day, datetime.min.time()),
                session_id=f"usage-ledger:{day_key}",
                message_id=synthetic_id,
                request_id=synthetic_id,
                agent_id=agent,
                project=project,
                model=model,
                input_tokens=tokens,
                output_tokens=0,
                cache_creation_tokens=0,
                cache_read_tokens=0,
                cost_usd=cost_gap * tokens / gap,
                message_count=0,
            )
            merged.append(entry)
            dates[id(entry)] = day
            allocated += tokens
            for axis in range(3):
                remaining[axis] -= tokens
                if remaining[axis] == 0 and allocated < gap:
                    indices[axis] += 1
                    remaining[axis] = dimensions[axis][indices[axis]][1]
    return merged, dates
