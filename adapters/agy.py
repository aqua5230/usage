# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

from loaders import agy_loader as shared_agy_loader

from usage_common.i18n import t

from .types import AgentInfo, UsageEntry

# Source: tokscale's aliases.rs. Keep unknown Antigravity model IDs unchanged
# so pricing's existing fallback can handle them.
_MODEL_ALIASES = {
    "gemini-3-flash-a": "gemini-3-flash-preview",
    "gemini-3-flash-c": "gemini-3-flash-preview",
    "gemini-3-flash": "gemini-3-flash-preview",
    "gemini-3.1-pro-high": "gemini-3.1-pro",
    "gemini-3.1-pro-low": "gemini-3.1-pro",
    "gemini-3-pro-high": "gemini-3-pro",
    "gemini-3-pro-low": "gemini-3-pro",
}
_AGY_SUFFIXES = frozenset(
    {
        "n",
        "s",
        "trial",
        "tiered",
        "control",
        "minimal",
        "low",
        "medium",
        "high",
        "xhigh",
        "thinking",
    }
)

_PROJECT_NAME = "Antigravity"


def detect() -> AgentInfo | None:
    existing = [directory for directory in shared_agy_loader.session_dirs() if directory.is_dir()]
    if existing:
        chosen = next(
            (directory for directory in existing if any(directory.glob("*.db"))), existing[0]
        )
        return AgentInfo(
            id="antigravity",
            name=t("agy_name"),
            data_dir=str(chosen),
            installed=True,
        )
    return None


def load_entries(hours_back: int = 0) -> list[UsageEntry]:
    result = shared_agy_loader.load_entries_with_stats(hours_back)
    return [_to_usage_entry(entry) for entry in result.entries]


def _to_usage_entry(entry: shared_agy_loader.AgyUsageEntry) -> UsageEntry:
    return UsageEntry(
        timestamp=entry.timestamp,
        session_id=entry.session_id,
        message_id=entry.dedup_key,
        request_id="",
        model=_normalize_model(entry.model),
        input_tokens=entry.input_tokens,
        # Thinking tokens are billed at the output rate; Codex's reported
        # output_tokens already includes reasoning tokens.
        output_tokens=entry.output_tokens + entry.thinking_tokens,
        cache_creation_tokens=0,
        cache_read_tokens=entry.cache_read_tokens,
        cost_usd=None,
        project=entry.project or _PROJECT_NAME,
        agent_id="antigravity",
    )


def _normalize_model(model: str) -> str:
    aliased = _MODEL_ALIASES.get(model.lower())
    if aliased is not None:
        return aliased
    stem, sep, tail = model.rpartition("-")
    while sep and stem and tail.lower() in _AGY_SUFFIXES:
        model = stem
        stem, sep, tail = model.rpartition("-")
    return _MODEL_ALIASES.get(model.lower(), model)
