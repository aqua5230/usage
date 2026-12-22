# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""HTML for the recent Claude dispatch ledger."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Mapping, cast

from analyzer.dispatch_ledger import AGY_GROUP_SHORT, LedgerData, ledger_blocks, quota_label
from usage_common.i18n import _t
from .report_charts import format_percent, render_trend_bar


def _label(lang: str, key: str, **kwargs: object) -> str:
    return _t(lang, f"report_{key}", **kwargs)


def format_pct(value: float | None, lang: str) -> str:
    if value is None:
        return "—"
    if 0 < value < 0.1:
        return "<0.1%"
    # Round first so 0.95 reads "1%", not "1.0%".
    number = format_percent(value, 1 if value < 0.95 else 0).removesuffix("%")
    return _label(lang, "quota_approx", value=number)


_AGY_GROUP_SHORT = AGY_GROUP_SHORT


def _rank_line(name: str, value: float, lang: str, maximum: float, color: str) -> str:
    return (
        '<div class="rank-line">'
        f"{render_trend_bar(value, maximum, color)}"
        f'<span class="name"><span class="arrow">&rarr;</span> {name}</span>'
        f'<span class="pct">{html.escape(format_pct(value, lang))}</span></div>'
    )


def render_ledger(data: Mapping[str, Any], lang: str) -> str:
    ledger = data.get("dispatch_ledger")
    if not isinstance(ledger, Mapping):
        return ""
    typed = cast(LedgerData, ledger)
    blocks = ledger_blocks(typed.get("rows", []), typed.get("used_pct", {}))
    if not blocks:
        return ""
    maximum = max(
        max(
            block["more_pct"],
            block["other_pct"] or 0,
            *(share for _, share in block["conversations"]),
        )
        for block in blocks
    )
    body = []
    for block in blocks:
        quota = block["quota"]
        color = "var(--chart-orange)" if quota == "codex" else "var(--chart-purple)"
        name = quota_label(quota) or quota
        used = block["used_pct"]
        header = html.escape(name)
        if used is not None:
            header += " · " + html.escape(
                _label(lang, "ledger_used", pct=format_percent(used, 0).removesuffix("%"))
            )
        lines = []
        if block["all_reset"]:
            lines.append(f"<p>{html.escape(_label(lang, 'ledger_all_reset'))}</p>")
        else:
            for row, share in block["conversations"]:
                # Escape the translated template before inserting masked project markup.
                meta = html.escape(
                    _label(
                        lang, "ledger_row_meta", project="{project}", count=row["dispatch_count"]
                    )
                ).replace("{project}", f"<span data-mask>{html.escape(row['project'])}</span>")
                label = (
                    f"<span data-mask>{html.escape(row['title'])}</span> "
                    f'<span class="ledger-meta">· {meta}</span>'
                    if row["title"]
                    else f'<span class="ledger-meta">{meta}</span>'
                )
                lines.append(_rank_line(label, share, lang, maximum, color))
            if block["more_count"]:
                lines.append(
                    _rank_line(
                        html.escape(_label(lang, "ledger_more", count=block["more_count"])),
                        block["more_pct"],
                        lang,
                        maximum,
                        color,
                    )
                )
            if block["other_pct"] is not None:
                lines.append(
                    _rank_line(
                        html.escape(_label(lang, "ledger_other")),
                        block["other_pct"],
                        lang,
                        maximum,
                        "var(--muted)",
                    )
                )
        body.append(
            f'<h3 class="ledger-quota">{header}</h3>'
            f'<div class="rank-list ledger-list">{"".join(lines)}</div>'
        )
    return (
        '<section class="section dispatch-ledger-section">'
        f'<div class="prompt"><span>[usage]&gt;</span> {html.escape(_label(lang, "ledger_section"))}</div>'
        '<div class="rule" aria-hidden="true">────────────────────────────────────────────────────────</div>'
        f"<p>{html.escape(_label(lang, 'ledger_lead'))}</p>" + "".join(body) + "</section>"
    )


_QUOTA_NOTE_MIN_PCT = 10


def _quota_note(lead: str, text: str, *, visible: bool, any_range: bool) -> str:
    hidden = "" if visible else " hidden"
    single = " data-any-range" if any_range else ""
    return (
        f'<div class="insight-note insight-quota"{single}{hidden}>'
        f"<b>{html.escape(lead)}</b> <span>{text}</span></div>"
    )


def _run_out_note(data: Mapping[str, Any], lang: str, visible: bool) -> str:
    """Warn about the quota that runs out first at this week's pace."""
    running_out = [item for item in data.get("quota_outlook") or [] if item["runs_out_at"]]
    if not running_out:
        return ""
    first = min(running_out, key=lambda item: str(item["runs_out_at"]))
    empty, resets = (
        datetime.fromisoformat(first[key]).astimezone() for key in ("runs_out_at", "resets_at")
    )
    text = _label(
        lang, "insights_quota_runs_out", quota=first["quota"], reset=f"{resets:%m/%d %H:%M}"
    )
    return _quota_note(f"{empty:%m/%d}", html.escape(text), visible=visible, any_range=True)


def _conversation_note(data: Mapping[str, Any], lang: str, visible: bool) -> str:
    """Name the conversation that used the most of one weekly quota."""
    ledger = data.get("dispatch_ledger")
    rows = ledger.get("rows", []) if isinstance(ledger, Mapping) else []
    shares: list[tuple[float, str, str]] = []
    for row in rows:
        quotas = {"claude-code": row.get("claude_pct"), "codex": row.get("codex_pct")}
        quotas |= {f"antigravity:{name}": pct for name, pct in row.get("agy_groups", {}).items()}
        shares += [
            (float(pct), quota_label(quota) or quota, str(row["title"]))
            for quota, pct in quotas.items()
            if pct is not None and row.get("title")
        ]
    pct, quota, title = max(shares, default=(0.0, "", ""))
    if pct < _QUOTA_NOTE_MIN_PCT:
        return ""
    # Escape the translated template before inserting masked title markup.
    text = html.escape(
        _label(lang, "insights_quota_conversation", title="{title}", quota=quota)
    ).replace("{title}", f"<span data-mask>{html.escape(title)}</span>")
    return _quota_note(format_percent(pct, 0), text, visible=visible, any_range=False)


def render_quota_notes(data: Mapping[str, Any], lang: str) -> tuple[str, int]:
    """Return the notes about this week's quota, and how many of them to show.

    They only fit ranges that reach today. The rest of the time they stay in the page
    hidden, for the date filter to bring back.
    """
    cube = data.get("cube")
    today = cube.get("today") if isinstance(cube, Mapping) else None
    current = today is not None and data.get("date_to") == today
    several_days = data.get("date_from") != data.get("date_to")
    run_out = _run_out_note(data, lang, current)
    conversation = _conversation_note(data, lang, current and several_days)
    shown = current * bool(run_out) + (current and several_days) * bool(conversation)
    return run_out + conversation, shown
