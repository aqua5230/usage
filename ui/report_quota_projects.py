# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""HTML for this week's quota split by project."""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from usage_common.i18n import _t

from .report_charts import format_percent, is_unattributed
from .report_ledger import format_pct

_TOP = 3
_REST_COLORS = (
    "color-mix(in srgb,var(--text) 42%,transparent)",
    "color-mix(in srgb,var(--text) 30%,transparent)",
    "color-mix(in srgb,var(--text) 22%,transparent)",
)
_OTHER_COLOR = "color-mix(in srgb,var(--text) 14%,transparent)"


def _label(lang: str, key: str, **kwargs: object) -> str:
    return _t(lang, f"report_{key}", **kwargs)


def _leader(quotas: Sequence[Mapping[str, Any]]) -> tuple[str, int] | None:
    """Return the project that tops the most quotas, if it alone tops at least two."""
    tops = Counter(
        quota["projects"][0]["project"]
        for quota in quotas
        if not is_unattributed(quota["projects"][0]["project"])
    ).most_common(2)
    if not tops or tops[0][1] < 2 or (len(tops) > 1 and tops[1][1] == tops[0][1]):
        return None
    return tops[0]


def _parts(
    projects: Sequence[Mapping[str, Any]], leader: str | None, lang: str
) -> list[tuple[str, float, str]]:
    """Return (name markup, share, color) for the top projects and the merged rest."""
    grays = iter(_REST_COLORS)
    parts = []
    for item in projects[:_TOP]:
        name = str(item["project"])
        if is_unattributed(name):
            markup = html.escape(_label(lang, "unattributed_projects"))
        else:
            markup = f"<span data-mask>{html.escape(name)}</span>"
        color = "var(--chart-accent)" if name == leader else next(grays)
        parts.append((markup, float(item["pct"]), color))
    rest = sum(float(item["pct"]) for item in projects[_TOP:])
    if rest > 0:
        parts.append((html.escape(_label(lang, "chart_other")), rest, _OTHER_COLOR))
    return parts


def render_quota_projects(data: Mapping[str, Any], lang: str) -> str:
    quotas = data.get("quota_projects")
    if not isinstance(quotas, list) or not quotas:
        return ""
    leader = _leader(quotas)
    lead = ""
    if leader is not None:
        # Escape the translated template before inserting masked project markup.
        text = html.escape(
            _label(lang, "quota_projects_lead", project="{project}", count=leader[1])
        ).replace("{project}", f"<span data-mask>{html.escape(leader[0])}</span>")
        lead = f"<p>{text}</p>"
    blocks = []
    for quota in quotas:
        parts = _parts(quota["projects"], leader[0] if leader else None, lang)
        used = format_percent(float(quota["used_pct"]), 0).removesuffix("%")
        bar = "".join(
            f'<i style="width:{min(pct, 100):.2f}%;background:{color}"></i>'
            for _, pct, color in parts
        )
        legend = "".join(
            f'<span><i style="background:{color}"></i>{name} '
            f"<b>{html.escape(format_pct(pct, lang))}</b></span>"
            for name, pct, color in parts
        )
        blocks.append(
            '<div class="quota-split">'
            f'<div class="quota-split-head"><b>{html.escape(str(quota["quota"]))}</b>'
            f"<span>{html.escape(_label(lang, 'ledger_used', pct=used))}</span></div>"
            f'<div class="quota-split-bar" aria-hidden="true">{bar}</div>'
            f'<div class="quota-split-legend">{legend}</div></div>'
        )
    return (
        '<section class="section quota-projects-section">'
        '<div class="prompt"><span>[usage]&gt;</span> '
        f"{html.escape(_label(lang, 'quota_projects_section'))}</div>"
        '<div class="rule" aria-hidden="true">'
        "────────────────────────────────────────────────────────</div>"
        f"{lead}{''.join(blocks)}"
        f'<p class="pricing-hint">{html.escape(_label(lang, "quota_projects_note"))}</p>'
        "</section>"
    )
