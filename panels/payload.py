# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import base64
import json
import math
import os
import re
import sys
import time
from functools import cache, lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from usage_common.i18n import _load_i18n_bundle, _t

if TYPE_CHECKING:
    from menubar.state import PeriodTotal, PopoverState, QuotaRowState

IDLE_SCRIPT_FILENAME = "panels/panel_idle.js"
CORE_SCRIPT_FILENAME = "panels/panel_core.js"
TODAY_SHARE_PALS = (
    "bear",
    "elephant",
    "penguin",
    "piglet",
    "puppy",
    "raccoon",
    "redpanda",
    "cockatoo",
    "crab",
    "pufferfish",
    "snail",
)


def resolve_resource(name: str) -> str:
    resource_root = os.environ.get("RESOURCEPATH")
    if resource_root:
        bundled = Path(resource_root) / name
        if bundled.exists():
            return str(bundled)
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        bundled = Path(frozen_root) / "assets" / name
        if bundled.exists():
            return str(bundled)
    return str(Path(__file__).resolve().parent.parent / "assets" / name)


def _new_state_payload(view: Any, payload: dict[str, object]) -> str | None:
    if payload == getattr(view, "_last_injected_state", None):
        return None
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    view._last_injected_state = payload
    if encoded == view._last_injected_payload:
        return None
    view._last_injected_payload = encoded
    return encoded


@cache
def _load_panel_html(filename: str) -> str:
    html = Path(resolve_resource(f"panels/{filename}")).read_text(encoding="utf-8")
    core = _load_core_script()
    if filename == "felt.html":
        # Felt's onstage pal picker still reads the original card art.
        pal_images = {
            pal: _encode_asset(f"panels/felt/pals/{pal}_card.webp") for pal in TODAY_SHARE_PALS
        }
        core = core.replace("/* Felt card art */ {}", json.dumps(pal_images))
    return (
        _embed_assets(html)
        .replace("{{CLAUDE_ICON}}", _data_uri("claude.webp"))
        .replace("{{CODEX_ICON}}", _data_uri("codex.webp"))
        .replace("{{IDLE_SCRIPT}}", _load_idle_script())
        .replace("{{CORE_SCRIPT}}", core)
        .replace("{{I18N_BUNDLE}}", json.dumps(_load_i18n_bundle(), ensure_ascii=False))
    )


@lru_cache(maxsize=1)
def _load_idle_script() -> str:
    return _embed_assets(Path(resolve_resource(IDLE_SCRIPT_FILENAME)).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_core_script() -> str:
    idle = _load_idle_script()
    core = _embed_assets(Path(resolve_resource(CORE_SCRIPT_FILENAME)).read_text(encoding="utf-8"))
    return f"{idle}\n{core}"


def _embed_assets(source: str) -> str:
    return re.sub(r"\{\{ASSET:([^{}]+)\}\}", lambda match: _encode_asset(match[1]), source)


@lru_cache(maxsize=4)
def _data_uri(asset_name: str) -> str:
    return _encode_asset(asset_name)


def _encode_asset(asset_name: str) -> str:
    path = Path(resolve_resource(asset_name))
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(
        path.suffix.lower(), "image/webp"
    )
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{data}"


def _time_percent(row: QuotaRowState) -> float | None:
    if row.time_window is None or not row.available or row.percent is None:
        return None
    resets_at, duration = row.time_window
    remaining = resets_at - time.time()
    if not math.isfinite(duration) or not 0 < remaining <= duration:
        return None
    return 100 * ((duration - remaining) / duration)


def _row_payload(row: QuotaRowState) -> dict[str, object]:
    from menubar.state import _format_percent

    percent = row.display_percent
    empty_at = row.empty_at
    if empty_at is None and row.empty_seconds is not None:
        empty_at = round((time.time() + row.empty_seconds) / 600) * 600
    return {
        "percent": row.display_percent,
        "timePercent": _time_percent(row),
        "percentText": row.percent_text,
        "percentTextCompact": (
            f"{_format_percent(float(percent))}%"
            if row.available and percent is not None
            else row.percent_text
        ),
        "resetText": row.reset_text,
        "resetTextCompact": row.reset_text_compact or row.reset_text,
        # Epoch seconds, or None when unknown; lets a panel react to an upcoming reset.
        "resetsAt": row.resets_at,
        "warning": row.warning,
        "emptyText": row.empty_text,
        "emptyAt": empty_at,
        "available": row.available,
        "title": row.title,
        "titleNote": row.title_note,
        "titleNoteCompact": row.title_note_compact,
        "titleNoteWarning": row.title_note_warning,
        "resetNote": row.reset_note,
        "resetNoteCompact": row.reset_note_compact or row.reset_note,
    }


def _state_payload(
    state: PopoverState, *, system_accent_color: str | None = None
) -> dict[str, object]:
    from menubar.agy import quota_group_keys

    codex_rows = {
        key: _row_payload(row)
        for key, row in (("session", state.codex_session), ("weekly", state.codex_weekly))
        if row.title
    }
    project_payloads = []
    for rows in (
        state.projects,
        state.projects_yesterday,
        state.projects_7d,
        state.projects_30d,
        state.projects_all,
    ):
        project_payloads.append(
            [
                {
                    "name": name,
                    "tokens": tokens,
                    **_token_fields(tokens, state.language),
                    "costText": _fmt_cost(cost),
                }
                for name, tokens, cost in rows
            ]
        )
    payload: dict[str, object] = {
        "language": state.language,
        "claude": {
            "session": _row_payload(state.claude_session),
            "weekly": _row_payload(state.claude_weekly),
        },
        "codex": {
            **codex_rows,
            "stale": state.codex_stale,
            "credits": state.codex_credits,
        },
        "agy": {
            "session": _row_payload(state.agy_session),
            "weekly": _row_payload(state.agy_weekly),
            "groupName": state.agy_group_name,
            "groupSwitchable": state.agy_group_switchable,
            "availableGroups": quota_group_keys(),
            "weeklyOnly": state.agy_weekly_only,
            "stale": state.agy_stale,
        },
        "grok": {
            "weekly": _row_payload(state.grok_weekly),
            "stale": state.grok_stale,
        },
        "muse": {
            "session": _row_payload(state.muse_session),
            "weekly": _row_payload(state.muse_weekly),
            "stale": state.muse_stale,
        },
        "projects": project_payloads[0],
        "projectsYesterday": project_payloads[1],
        "projects7d": project_payloads[2],
        "projects30d": project_payloads[3],
        "projectsAll": project_payloads[4],
        "hideClaude": state.hide_claude,
        "hideCodex": state.hide_codex,
        "hideAgy": state.hide_agy,
        "hideGrok": state.hide_grok,
        "hideMuse": state.hide_muse,
        "cardOrder": list(state.card_order),
        "historyError": state.history_error,
        "footer": {
            "rate": state.rate_text,
            "status": state.status_text,
            "refreshing": state.refresh_phase == "refreshing" or state.refresh_status is not None,
            "statusSynced": state.refresh_phase != "failed"
            and state.status_text
            == _t(state.language, "status_text", value=_t(state.language, "status_synced")),
            "statusWarning": state.status_warning and state.refresh_status is None,
            "today": _today_payload(state),
            "yesterday": _period_payload(state.yesterday_total, state.language),
            "totalsReady": state.totals_ready,
            "serviceAlerts": list(state.service_alerts),
            "serviceAlertCards": list(state.service_alert_cards),
            "serviceKnownCards": list(state.service_known_cards),
            "serviceOperationalCards": list(state.service_operational_cards),
            "showInstall": state.show_install_button,
        },
    }
    if system_accent_color is not None:
        payload["system_accent_color"] = system_accent_color
    return payload


def _today_payload(state: PopoverState) -> dict[str, object]:
    today = state.today_total
    agy_tokens = state.today_share_agy_tokens
    by_service = dict(state.today_by_service)
    if agy_tokens and sum(by_service.values()) == today.tokens:
        by_service["agy"] = by_service.get("agy", 0) + agy_tokens
    return {
        **_period_payload(today, state.language),
        "day": today.day.isoformat() if today.day is not None else None,
        "shareTokensCount": f"{today.tokens + agy_tokens:,}" if agy_tokens is not None else None,
        "byService": [
            {"card": card, "tokens": tokens, "tokensText": _compact_tokens(tokens)}
            for card, tokens in by_service.items()
            if tokens > 0
        ],
    }


def _token_fields(tokens: int, language: str) -> dict[str, str]:
    # Full count on purpose: users want the exact figure, never an abbreviation.
    # Count and unit also travel apart so narrow panels can shrink just the unit.
    count = f"{tokens:,}"
    unit = _t(language, "panel_tokens_unit")
    return {"tokensText": f"{count} {unit}", "tokensCount": count, "tokensUnit": unit}


def _fmt_cost(cost: float | None) -> str:
    return "--" if cost is None else f"${cost:.2f}"


def _compact_tokens(tokens: int) -> str:
    if tokens >= 999_950_000:
        return f"{tokens / 1_000_000_000:.2f}B"
    if tokens >= 999_950:
        return f"{tokens / 1_000_000:.1f}M"
    if tokens >= 1_000:
        return f"{tokens / 1_000:.1f}K"
    return str(tokens)


def _period_payload(total: PeriodTotal, language: str) -> dict[str, str]:
    return {**_token_fields(total.tokens, language), "costText": _fmt_cost(total.cost)}
