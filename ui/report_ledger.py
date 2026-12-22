# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""HTML for the recent Claude dispatch ledger."""

from __future__ import annotations

import html
from typing import Any, Mapping, cast

from analyzer.dispatch_ledger import AGY_GROUP_SHORT, LedgerData, ledger_blocks, quota_label
from usage_common.i18n import _t
from .report_charts import format_percent, render_trend_bar
from .report_colors import REST_COLOR, tool_color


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


_TOP = 3


def _rank_line(name: str, value: float, lang: str, color: str) -> str:
    # A full bar is the whole weekly quota, as in the project split above.
    return (
        '<div class="rank-line">'
        f"{render_trend_bar(value, 100, color)}"
        f'<span class="name">{name}</span>'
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
    body = []
    for block in blocks:
        quota = block["quota"]
        color = tool_color("codex" if quota == "codex" else "antigravity")
        name = quota_label(quota) or quota
        used = block["used_pct"]
        header = html.escape(name)
        if used is not None:
            header += " · " + html.escape(
                _label(lang, "ledger_used", pct=format_percent(used, 0).removesuffix("%"))
            )
        lines = []
        rest_pct = (
            sum(share for _, share in block["conversations"][_TOP:])
            + block["more_pct"]
            + (block["other_pct"] or 0)
        )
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
                lines.append(_rank_line(label, share, lang, color))
            if block["more_count"]:
                lines.append(
                    _rank_line(
                        html.escape(_label(lang, "ledger_more", count=block["more_count"])),
                        block["more_pct"],
                        lang,
                        color,
                    )
                )
            if block["other_pct"] is not None:
                lines.append(
                    _rank_line(
                        html.escape(_label(lang, "ledger_other")),
                        block["other_pct"],
                        lang,
                        REST_COLOR,
                    )
                )
        rest = ""
        if len(lines) > _TOP + 1:
            rest = (
                '<details class="ledger-rest"><summary>'
                f"<span>{html.escape(_label(lang, 'ledger_rest'))}</span>"
                f'<span class="pct">{html.escape(format_pct(rest_pct, lang))}</span></summary>'
                f'<div class="rank-list ledger-list">{"".join(lines[_TOP:])}</div></details>'
            )
            lines = lines[:_TOP]
        body.append(
            f'<h3 class="ledger-quota">{header}</h3>'
            f'<div class="rank-list ledger-list">{"".join(lines)}</div>{rest}'
        )
    return (
        '<section class="section dispatch-ledger-section">'
        f'<div class="prompt"><span>[usage]&gt;</span> {html.escape(_label(lang, "ledger_section"))}</div>'
        '<div class="rule" aria-hidden="true">────────────────────────────────────────────────────────</div>'
        f"<p>{html.escape(_label(lang, 'ledger_lead'))}</p>" + "".join(body) + "</section>"
    )
