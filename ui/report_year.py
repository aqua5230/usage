# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import base64
import math
import re
from collections.abc import Mapping
from datetime import date
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Any

from usage_common.i18n import _t, packaged_resource_path
from ui.report_charts import half_up
from ui.report_picture import PictureOption, default_picture
from ui.report_share import spoken_tokens


def _text(lang: str, key: str, **kwargs: object) -> str:
    return escape(_t(lang, f"report_{key}", **kwargs))


def _short_date(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.month}/{day.day}"


@lru_cache(maxsize=4)
def _asset_uri(filename: str, mime: str) -> str:
    assets = Path(__file__).resolve().parent.parent / "assets"
    path = packaged_resource_path(filename, assets / filename)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{encoded}"


def _heatmap_heading(first: str, end: str, active: int, lang: str) -> str:
    days = (date.fromisoformat(end) - date.fromisoformat(first)).days + 1
    idle = days - active
    key = "year_activity_some"
    if idle == 0:
        key = "year_activity_daily"
    elif 0 < idle <= days / 10:
        key = "year_activity_few_gaps"
    return _text(lang, key, date=_short_date(first), days=days, active=active, idle=idle)


def render_year_heatmap(data: Mapping[str, Any], lang: str) -> str:
    contribution = data.get("contribution") or {}
    weeks = contribution.get("weeks", [])
    active = contribution.get("active_days", 0)
    if not (active and weeks):
        return ""
    end = contribution["end"]
    first = contribution.get("first_active_date") or next(
        (cell["date"] for week in weeks for cell in week if cell["level"] or cell["tokens"]),
        contribution["start"],
    )
    peak = contribution.get("busiest_day") or {}
    peak_date = peak.get("date")
    peak_tokens = peak.get("tokens", 0)
    peak_text = (
        _text(lang, "year_peak", date="{date}", tokens="{tokens}")
        .replace("{date}", f"<b>{_short_date(peak_date)}</b>")
        .replace("{tokens}", f"<b>{escape(spoken_tokens(peak_tokens, lang))}</b>")
        if peak_date
        else _text(lang, "year_no_tokens")
    )
    months: list[str] = []
    cells = []
    last_month = last_col = 0
    for col, week in enumerate(weeks, 1):
        month = date.fromisoformat(week[3]["date"]).month
        if month != last_month:
            # The first month may show only its last weeks, too narrow for a label on a phone.
            if months and col - last_col < 4:
                months.pop()
            label = _text(lang, f"contribution_month_{month}")
            if col >= len(weeks) - 2:
                months.append(
                    f'<span class="year-month-end" style="grid-column:{col}/-1">{label}</span>'
                )
            else:
                months.append(f'<span style="grid-column:{col}">{label}</span>')
            last_month, last_col = month, col
        for cell in week:
            cell_date = cell["date"]
            level = max(0, min(4, cell["level"]))
            classes = f"contribution-cell level-{level}"
            if cell_date > end:
                cells.append(f'<span class="{classes}" aria-hidden="true"></span>')
                continue
            if cell_date == peak_date:
                classes += " year-peak"
            tokens = cell["tokens"]
            short = _short_date(cell_date)
            label = _text(lang, "year_day_exact", date=short, tokens=f"{tokens:,}")
            value = (
                _text(lang, "year_day_value", date=short, tokens=spoken_tokens(tokens, lang))
                if tokens or level
                else _text(lang, "year_day_empty", date=short)
            )
            tab_index = 0 if cell_date == (peak_date or first) else -1
            cells.append(
                f'<button type="button" class="{classes}" tabindex="{tab_index}"'
                f' title="{label}" aria-label="{label}" data-year-value="{value}"></button>'
            )
    weekdays = ["<span></span>"] * 7
    for index, day in ((1, "mon"), (3, "wed"), (5, "fri")):
        iso = escape(weeks[0][index]["date"])
        weekdays[index] = (
            f'<span data-year-weekday="{iso}">{_text(lang, f"contribution_{day}")}</span>'
        )
    legend = "".join(f'<i class="contribution-cell level-{level}"></i>' for level in range(5))
    heading = _heatmap_heading(first, end, active, lang)
    return (
        '<div class="year-heatmap">'
        f'<h3><button type="button" class="year-activity-title">{heading}</button></h3>'
        f'<div class="contribution-heatmap" style="--weeks:{len(weeks)}">'
        f'<div class="contribution-months" aria-hidden="true">{"".join(months)}</div>'
        '<div class="contribution-board">'
        f'<div class="contribution-days" aria-hidden="true">{"".join(weekdays)}</div>'
        f'<div class="contribution-grid" role="group" aria-label="{_text(lang, "year_grid_label")}">'
        f"{''.join(cells)}</div></div>"
        '<div class="year-grid-foot">'
        f'<p class="year-grid-value" aria-live="polite">{peak_text}</p>'
        '<div class="contribution-legend">'
        f"<span>{_text(lang, 'contribution_less')}</span>{legend}"
        f"<span>{_text(lang, 'contribution_more')}</span></div></div></div></div>"
    )


def _time_of_day(hour: int) -> str:
    if hour >= 22 or hour < 4:
        return "persona_late_night"
    if hour < 8:
        return "persona_early_morning"
    if hour < 12:
        return "persona_morning"
    return "persona_afternoon" if hour < 18 else "persona_evening"


def render_year_hours(data: Mapping[str, Any], lang: str) -> str:
    persona = data.get("persona") or {}
    histogram = persona.get("hour_histogram", [])
    values = [max(0, value) for value in histogram[:24]]
    values.extend([0] * (24 - len(values)))
    max_count = max(values)
    if not max_count:
        return ""

    peaks = sorted(
        (hour for hour, count in enumerate(values) if count), key=lambda hour: (-values[hour], hour)
    )[:2]
    times = list(dict.fromkeys(_time_of_day(hour) for hour in peaks))
    second = (
        _t(lang, "report_persona_title_second", h2=_t(lang, f"report_{times[1]}"))
        if len(times) > 1
        else ""
    )
    title = _text(lang, "persona_title", h1=_t(lang, f"report_{times[0]}"), h2=second)
    bars = []
    for hour, count in enumerate(values):
        height = max(6, math.floor(count / max_count * 100 + 0.5)) if count else 0
        class_name = "persona-hour is-peak" if hour in peaks else "persona-hour"
        label = _text(lang, "year_hour_count", hour=f"{hour:02d}:00", count=f"{count:,}")
        bars.append(
            f'<div class="{class_name}" title="{label}" role="img" aria-label="{label}">'
            f'<span style="height:{height}%"></span><em aria-hidden="true">{hour:02d}</em></div>'
        )
    return (
        f'<div class="year-hours"><h3>{title}</h3>'
        f'<div class="persona-hours">{"".join(bars)}</div></div>'
    )


def render_year_beast(data: Mapping[str, Any], lang: str) -> str:
    wrapped = data.get("wrapped") or {}
    beast = wrapped.get("beast")
    if beast not in {"phoenix", "dragon"} or wrapped.get("total_tokens", 0) <= 0:
        return ""
    claude = wrapped.get("claude_tokens", 0)
    codex = wrapped.get("codex_tokens", 0)
    winner, other = (claude, codex) if beast == "phoenix" else (codex, claude)
    suffix = "_dominant" if winner > 0 and winner >= 2 * other else ""
    name = _text(lang, f"wrapped_beast_{beast}_title")
    caption = _text(lang, f"wrapped_beast_{beast}_caption{suffix}")
    art = _asset_uri(f"critters/{beast}/wrapped.png", "png")
    return (
        f'<div class="year-hero"><img class="year-art" src="{art}" alt="">'
        f"<div><h3>{name}</h3><p>{caption}</p></div></div>"
    )


def _nice_model(model: str) -> str:
    if match := re.fullmatch(r"(claude-[a-z]+-\d+(?:-\d{1,2})?)-\d{8}", model):
        model = match[1]
    label = ""
    for word in filter(None, model.split("-")):
        separator = "." if word[0].isdigit() and label[-1:].isdigit() else " "
        label += separator + (word.upper() if word.lower() == "gpt" else word[0].upper() + word[1:])
    return label.strip()


def _rank_column(wrapped: Mapping[str, Any], kind: str, lang: str) -> str:
    rows = []
    for row in wrapped.get(f"top_{kind}s", [])[:3]:
        name = row["name"] if kind == "project" else _nice_model(row["name"])
        mask = ' data-mask="project"' if kind == "project" else ""
        size = min(100, math.floor(row["pct"] + 0.5))
        pct = _text(lang, "year_pct", pct=size) if size else _text(lang, "year_pct_under_one")
        meter = "<i></i>" * size
        rows.append(
            f'<div class="year-rank"><b{mask}>{escape(name)}</b><span>{pct}</span>'
            f'<span class="year-rank-cells" aria-hidden="true">{meter}</span></div>'
        )
    if not rows:
        return ""
    return f"<div><h3>{_text(lang, f'year_top_{kind}s')}</h3>{''.join(rows)}</div>"


def render_year_rankings(data: Mapping[str, Any], lang: str) -> str:
    wrapped = data.get("wrapped") or {}
    projects = _rank_column(wrapped, "project", lang)
    models = _rank_column(wrapped, "model", lang)
    notes = [_text(lang, "year_rank_unit")] if projects or models else []
    missing = {
        kind: math.floor(wrapped[f"unknown_{kind}_pct"] + 0.5)
        for kind in ("project", "model")
        if wrapped.get(f"unknown_{kind}_pct", 0) > 0
    }
    if missing:
        key = "year_unknown_both" if len(missing) == 2 else f"year_unknown_{next(iter(missing))}"
        notes.append(
            _text(
                lang,
                key,
                **{
                    kind: _t(lang, "report_year_pct", pct=pct)
                    if pct
                    else _t(lang, "report_year_pct_under_one")
                    for kind, pct in missing.items()
                },
            )
        )
    cost = ""
    if since := wrapped.get("cost_recorded_from"):
        cost = _text(
            lang,
            "year_cost",
            date=_short_date(since),
            cost=f"${half_up(wrapped['total_cost'], 0):,}",
        )
    if not (projects or models or notes or cost):
        return ""
    note = " ".join(notes)
    return (
        f'<div class="year-rankings"><div class="year-rank-columns">{projects}{models}</div>'
        + (f"<p>{note}</p>" if note else "")
        + (f"<p>{cost}</p>" if cost else "")
        + "</div>"
    )


def render_year(data: Mapping[str, Any], lang: str) -> str:
    heatmap = render_year_heatmap(data, lang)
    beast = render_year_beast(data, lang)
    hours = render_year_hours(data, lang)
    ranks = render_year_rankings(data, lang)
    if not (heatmap or beast or hours or ranks):
        return ""
    row = f'<div class="year-row">{beast}{hours}</div>' if beast or hours else ""
    return (
        f'<section class="year-card" aria-labelledby="report-year-title">'
        f'<h2 id="report-year-title">{_text(lang, "year_chapter")}</h2>'
        f'<p class="year-note">{_text(lang, "year_note")}</p>'
        f"{heatmap}{row}{ranks}</section>"
    )


def render_year_banner(
    data: Mapping[str, Any], lang: str, options: tuple[PictureOption, ...], panel: str | None
) -> str:
    wrapped = data.get("wrapped") or {}
    total = wrapped.get("total_tokens", 0)
    if total <= 0:
        return ""
    contribution = data.get("contribution") or {}
    streak = contribution.get("current_streak", 0)
    active = contribution.get("active_days", wrapped.get("active_days", 0))
    key = "year_banner_streak" if streak >= 7 else "year_banner_active"
    line = _text(
        lang, key, tokens=spoken_tokens(total, lang), days=f"{streak if streak >= 7 else active:,}"
    )
    lines = "".join(f"<span>{part}</span>" for part in line.splitlines())
    thumbs = ""
    if options:
        selected = default_picture(options, panel)
        center = next((option for option in options if option.id == selected), options[0])
        sides = [option for option in options if option != center][:2]
        previews = sides[:1] + [center] + sides[1:]
        images = "".join(
            f'<img class="{"year-thumb-current" if option == center else "year-thumb-side"}"'
            f' src="{escape(option.thumbnail)}" alt="">'
            for option in previews
        )
        thumbs = f'<div class="year-thumbs" aria-hidden="true">{images}</div>'
    share = _text(lang, "year_share")
    return (
        f'<div class="year-banner"><p>{lines}</p>{thumbs}'
        f'<button class="year-cta" type="button" data-share-open aria-haspopup="dialog">{share}</button></div>'
    )


def render_report_footer(lang: str, version: str) -> str:
    links = (
        ("cup", "https://ko-fi.com/lollapalooza", "coffee"),
        ("code", "https://github.com/aqua5230/usage", "source"),
    )
    cards = "".join(
        f'<a href="{url}" target="_blank" rel="noopener">'
        f'<img src="{_asset_uri(f"report-art/{art}.webp", "webp")}" alt="">'
        f"<span><b>{_text(lang, f'footer_{key}')}</b>"
        f"<small>{_text(lang, f'footer_{key}_note')}</small></span></a>"
        for art, url, key in links
    )
    label = (
        _text(lang, "footer_dev")
        if version == "dev"
        else _text(lang, "footer_version", version=version)
    )
    return (
        f'<footer class="report-footer"><div class="report-footer-links">{cards}</div>'
        f"<p><span>{_text(lang, 'sponsor')}</span><span>{label}</span></p></footer>"
    )


REPORT_YEAR_JS = r"""(() => {
  const heatmap = document.querySelector('.year-heatmap');
  if (!heatmap) return;
  const grid = heatmap.querySelector('.contribution-grid');
  const output = heatmap.querySelector('.year-grid-value');
  const cells = Array.from(grid.querySelectorAll('button'));
  const lang = document.documentElement.lang;
  heatmap.querySelectorAll('[data-year-weekday]').forEach((label) => {
    label.textContent = new Date(label.dataset.yearWeekday + 'T12:00:00Z')
      .toLocaleDateString(lang, {weekday: 'short', timeZone: 'UTC'})
      .replace(/^週|^周/, '');
  });
  const resting = Array.from(output.childNodes);
  const restore = () => { output.replaceChildren(...resting); };
  const show = (event) => {
    const cell = event.target.closest('[data-year-value]');
    if (cell) output.replaceChildren(cell.dataset.yearValue);
    else restore();
  };
  grid.addEventListener('pointerover', show);
  grid.addEventListener('pointerleave', restore);
  grid.addEventListener('focusin', show);
  grid.addEventListener('focusout', (event) => {
    if (!grid.contains(event.relatedTarget)) restore();
  });
  grid.addEventListener('click', show);
  document.addEventListener('pointerdown', (event) => {
    if (!grid.contains(event.target)) restore();
  });
  grid.addEventListener('keydown', (event) => {
    const step = {ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7}[event.key];
    if (!step) return;
    event.preventDefault();
    const index = cells.indexOf(event.target);
    const next = cells[index + step];
    if (!next || (Math.abs(step) === 1 && Math.floor(index / 7) !== Math.floor((index + step) / 7))) return;
    cells.find((cell) => cell.tabIndex === 0).tabIndex = -1;
    next.tabIndex = 0;
    next.focus();
  });
})();"""


REPORT_YEAR_CSS = """
.year-card{margin-top:56px;overflow-wrap:anywhere}
.year-card h2{margin:0;font-size:clamp(1.55rem,3vw,2rem);line-height:1.25;font-weight:650}
.year-card h3{margin:0;font-size:1.12rem;line-height:1.35;font-weight:650}
.year-note{margin:4px 0 16px;color:var(--muted);font-size:.95rem}
.year-card>div{border-top:1px solid var(--line);padding-top:28px;margin-top:26px}
.year-card>.year-heatmap{margin-top:0}
.year-activity-title{padding:0;border:0;background:none;color:inherit;font:inherit;text-align:start;cursor:pointer}
.year-heatmap h3{margin-bottom:18px;font-size:1.25rem}
.contribution-heatmap{--day-label:26px;--year-gap:3px;min-width:0}
.contribution-months,.contribution-grid{display:grid;grid-template-columns:repeat(var(--weeks),minmax(0,1fr));gap:var(--year-gap)}
.contribution-months{margin:0 0 8px calc(var(--day-label) + 4px);color:var(--muted);font-size:.85rem;line-height:1.2}
.contribution-months span{white-space:nowrap}
.contribution-months .year-month-end{justify-self:end}
.contribution-board{display:grid;grid-template-columns:var(--day-label) minmax(0,1fr);gap:4px}
.contribution-days{display:grid;grid-template-rows:repeat(7,minmax(0,1fr));align-items:center;gap:var(--year-gap);color:var(--muted);font-size:.8rem;line-height:1;white-space:nowrap}
.contribution-heatmap:lang(en){--day-label:30px}
.contribution-grid{grid-template-rows:repeat(7,auto);grid-auto-flow:column}
.contribution-cell{display:block;width:100%;min-width:0;aspect-ratio:1;border:0;padding:0;background:var(--contrib-0)}
button.contribution-cell{appearance:none;border-radius:0;cursor:pointer}
.contribution-cell.level-1{background:var(--contrib-1)}
.contribution-cell.level-2{background:var(--contrib-2)}
.contribution-cell.level-3{background:var(--contrib-3)}
.contribution-cell.level-4{background:var(--contrib-4,var(--heat-max,#e6e4d9))}
.contribution-cell.year-peak{outline:1px solid var(--brand);outline-offset:1px}
.contribution-cell.snake-body{background:var(--brand)}
.contribution-cell.snake-head{background:var(--heat-max,#e6e4d9);outline:1px solid var(--brand);position:relative;z-index:1}
.year-grid-foot{display:flex;justify-content:space-between;align-items:baseline;gap:6px 16px;flex-wrap:wrap;margin-top:12px}
.year-grid-value{margin:0;color:var(--muted)}
.year-grid-value b{color:var(--text);font-weight:600}
.contribution-legend{display:flex;align-items:center;gap:5px;color:var(--muted);font-size:.8rem}
.contribution-legend .contribution-cell{width:12px;height:12px}
.year-row{display:grid;gap:32px 48px;align-items:center}
.year-row:has(.year-hero+.year-hours){grid-template-columns:repeat(2,minmax(0,1fr))}
.year-hero{display:grid;grid-template-columns:auto minmax(0,1fr);align-items:center;gap:22px}
.year-hero h3{font-size:1.5rem}
.year-hero p{margin:8px 0 0;color:var(--muted)}
.year-art{display:block;width:124px;height:auto}
:root:where([data-theme="light"]) .year-art{filter:invert(1) opacity(.8)}
@media(prefers-color-scheme:light){:root:where(:not([data-theme])) .year-art{filter:invert(1) opacity(.8)}}
.year-hours h3{font-size:1rem}
.persona-hours{display:grid;grid-template-columns:repeat(24,minmax(0,1fr));gap:4px;height:104px;padding-top:16px}
.persona-hour{display:grid;grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;gap:7px;align-items:end;min-width:0}
.persona-hour span{background:var(--contrib-2)}
.persona-hour.is-peak span{background:var(--heat-max,#e6e4d9)}
.persona-hour em{white-space:nowrap;font-style:normal;color:var(--muted);font-size:.75rem}
.persona-hour:not(:nth-child(3n+1)) em{visibility:hidden}
.year-card>.year-rankings{padding-top:34px;margin-top:34px}
.year-rank-columns{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:36px 48px;margin-bottom:20px}
.year-rank-columns:has(> :only-child){grid-template-columns:minmax(0,1fr)}
.year-rank-columns:empty{display:none}
.year-rank-columns h3{margin-bottom:18px}
.year-rank{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:baseline;gap:5px 16px;padding:9px 0;color:var(--text-soft)}
.year-rank b{font-weight:500}
.year-rank:first-of-type{color:var(--text);font-weight:700}
.year-rank:first-of-type b{font-weight:inherit}
.year-rank-cells{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:3px}
.year-rank-cells i{width:13px;height:13px;background:var(--contrib-3)}
.year-rank:first-of-type i{background:var(--heat-max,#e6e4d9)}
.year-rankings p{margin:0;color:var(--muted);font-size:.95rem;line-height:1.7}
.year-banner{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:28px 40px;align-items:end;margin:72px 0 0;padding:64px 0 60px}
.year-banner p{grid-column:1;grid-row:1;margin:0;font-size:clamp(1.75rem,4vw,3.15rem);font-weight:650;letter-spacing:-.03em;line-height:1.14;overflow-wrap:anywhere}
.year-banner p span{display:block}
.year-thumbs{display:flex;grid-column:2;grid-row:1/3;align-self:center;padding:8px 14px}
.year-thumbs img{display:block;width:118px;height:auto;border:2px solid var(--card-bg);border-radius:4px}
.year-thumbs img+img{margin-left:-26px}
.year-thumb-side:first-child{transform:rotate(-5deg)}
.year-thumb-side:last-child{transform:rotate(5deg)}
.year-thumb-current{z-index:1}
.year-cta{grid-column:1;grid-row:2;justify-self:start;min-height:44px;padding:12px 20px;border:0;background:var(--brand);color:var(--card-bg);font:inherit;font-weight:650;cursor:pointer}
.report-footer{margin-top:40px;padding-bottom:40px}
.year-banner+.report-footer{margin-top:0}
.report-footer-links{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}
.report-footer-links a{display:grid;grid-template-columns:minmax(0,132px) minmax(0,1fr);align-items:center;gap:24px;padding:22px 26px;background:var(--card-bg);color:var(--text);text-decoration:none;overflow-wrap:anywhere}
.report-footer-links img{display:block;width:100%;height:112px;object-fit:contain}
.report-footer-links b{display:block;font-size:1.2rem;line-height:1.25}
.report-footer-links small{display:block;margin-top:4px;color:var(--muted);font-size:.95rem;text-wrap:balance}
.report-footer-links a:hover b{text-decoration:underline;text-underline-offset:5px}
.report-footer>p{display:flex;justify-content:space-between;gap:6px 24px;flex-wrap:wrap;margin:22px 0 0;color:var(--muted);font-size:.95rem}
.year-activity-title:focus-visible,.year-cta:focus-visible,.contribution-cell:focus-visible,.report-footer a:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.contribution-cell:focus-visible{position:relative;z-index:1}
@media(max-width:1000px){
  .year-thumbs img{width:92px}
  .report-footer-links a{grid-template-columns:92px minmax(0,1fr);padding:16px;gap:18px}
  .report-footer-links img{height:80px}
  .contribution-months{font-size:.68rem}
  .year-rank-cells{gap:2px}
  .year-rank-cells i{width:10px;height:10px}
}
@media(max-width:760px){
  .year-card{margin-top:44px}
  .year-card>div{padding-top:24px}
  .contribution-heatmap{--day-label:16px;--year-gap:1px}
  .contribution-heatmap:lang(en){--day-label:23px}
  .contribution-months{font-size:.61rem;margin-bottom:9px}
  .contribution-days{font-size:.61rem}
  .year-row:has(.year-hero+.year-hours),.year-rank-columns,.report-footer-links{grid-template-columns:minmax(0,1fr)}
  .year-art{width:88px}
  .persona-hours{gap:2px}
  .year-rank-cells{gap:2px}
  .year-rank-cells i{width:9px;height:9px}
  .year-banner{grid-template-columns:minmax(0,1fr);gap:24px;margin-top:72px;padding:44px 0 40px}
  .year-thumbs{grid-column:1;grid-row:2;justify-self:start;padding:6px 8px}
  .year-banner:has(.year-thumbs) .year-cta{grid-row:3}
  .report-footer{padding-bottom:64px}
  .report-footer-links{gap:12px}
}
@media print{.year-art{filter:invert(1) opacity(.8)}.year-banner{display:block}.year-thumbs,.year-cta{display:none}}
"""
