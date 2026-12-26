# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""The share window: a picture made for sharing, shown before it is saved, and full copies."""

from __future__ import annotations

import html
from collections.abc import Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from ui.report_charts import half_up
from usage_common.i18n import _t

_CONFIG_KEYS = (
    "share_file_saved",
    "share_file_failed",
    "share_saved",
    "share_save_failed",
    "share_copied",
    "share_copy_failed",
)
_TOOLS = {
    "claude-code": ("Claude Code", "#ec8b49"),
    "antigravity": ("Antigravity", "#92bfdb"),
    "codex": ("Codex", "#879a39"),
    "grok": ("Grok", "#ce5d97"),
    "muse": ("Muse", "#d0a215"),
}
_TOKEN_UNITS = {
    "zh-TW": ((10**8, "億"), (10**4, "萬")),
    "zh-CN": ((10**8, "亿"), (10**4, "万")),
    "ja": ((10**8, "億"), (10**4, "万")),
    "ko": ((10**8, "억"), (10**4, "만")),
    "en": ((10**9, "B"), (10**6, "M"), (10**3, "K")),
}


def _picture_tokens(tokens: int, lang: str) -> tuple[str, str]:
    units = _TOKEN_UNITS.get(lang, _TOKEN_UNITS["en"])
    larger = None
    for scale, unit in units:
        if tokens >= scale:
            value = Decimal(tokens) / scale
            rounded = half_up(value, 0 if value >= 100 else 1)
            # 999.9M rounds up to 1,000M, which reads better as 1B.
            if larger and rounded * scale >= larger[0]:
                return "1", larger[1]
            return (f"{rounded:,.1f}".removesuffix(".0"), unit)
        larger = (scale, unit)
    return f"{tokens:,}", ""


def _picture_grid(contribution: Mapping[str, Any], streak: int) -> list[int]:
    columns = min(53, max(26, (streak + 6) // 7))
    if not contribution.get("end"):
        return [0] * (columns * 7)

    end = date.fromisoformat(contribution["end"])
    since_sunday = (end.weekday() + 1) % 7
    start = end - timedelta(days=since_sunday + (columns - 1) * 7)
    levels = {
        cell["date"]: cell["level"]
        for week in contribution.get("weeks", [])[-columns:]
        for cell in week
    }
    return [
        levels.get((start + timedelta(days=offset)).isoformat(), 0)
        for offset in range((end - start).days + 1)
    ]


def _picture_tools(
    lang: str, agent_tokens: Mapping[str, int], total_tokens: int
) -> list[dict[str, str | float]]:
    ranked = sorted(
        (agent for agent in _TOOLS if agent_tokens.get(agent, 0) > 0),
        key=lambda agent: -agent_tokens[agent],
    )
    if not ranked:
        return []

    # Older ledger days can have a total without a breakdown by tool.
    total = max(total_tokens, sum(agent_tokens.values()))
    parts = [(*_TOOLS[agent], agent_tokens[agent]) for agent in ranked[:3]]
    others = total - sum(tokens for _, _, tokens in parts)
    if others:
        parts.append((_t(lang, "report_chart_other"), "#6f6e69", others))

    # Give rounding points to the largest remainders among labels that show integers.
    quotients = [divmod(tokens * 100, total) for _, _, tokens in parts]
    percents = [whole for whole, _ in quotients]
    eligible = [index for index, percent in enumerate(percents) if percent]
    eligible.sort(key=lambda index: -quotients[index][1])
    for point in range(100 - sum(percents)):
        percents[eligible[point % len(eligible)]] += 1
    return [
        {
            "name": name,
            "color": color,
            "share": tokens / total,
            "percent": f"{percent}%" if percent else "<1%",
        }
        for (name, color, tokens), percent in zip(parts, percents, strict=True)
    ]


def _picture_note(lang: str, contribution: Mapping[str, Any]) -> str:
    """Say which months the picture covers, for readers who only ever see the picture."""
    if not contribution.get("start") or not contribution.get("end"):
        return ""
    start, end = (date.fromisoformat(contribution[key]) for key in ("start", "end"))
    return _t(lang, "report_image_note", start=f"{start:%Y/%m}", end=f"{end:%Y/%m}")


def picture_config(lang: str, data: Mapping[str, Any], peak_time: str) -> dict[str, Any]:
    contribution = data.get("contribution") or {}
    wrapped = data.get("wrapped") or {}
    total_tokens = wrapped.get("total_tokens", 0)
    streak = contribution.get("current_streak", 0)
    active_days = contribution.get("active_days", wrapped.get("active_days", 0))
    activity = _t(lang, "report_image_streak" if streak >= 7 else "report_image_active", n="{n}")
    peak = (
        _t(lang, "report_image_join") + _t(lang, "report_image_peak", time=peak_time)
        if peak_time
        else ""
    )
    return {
        **{key: _t(lang, f"report_{key}") for key in _CONFIG_KEYS},
        "lead": _t(lang, "report_image_lead"),
        "hero": _picture_tokens(total_tokens, lang),
        "activity": activity.split("{n}"),
        "streak": streak,
        "activeDays": active_days,
        "peak": peak,
        "note": _picture_note(lang, contribution),
        "grid": _picture_grid(contribution, streak),
        "tools": _picture_tools(lang, wrapped.get("agent_tokens", {}), total_tokens),
        "bounds": (
            {"from": contribution["start"], "to": contribution["end"]}
            if contribution.get("start") and contribution.get("end")
            else None
        ),
    }


def render_share_dialog(lang: str, picker: str = "") -> str:
    def text(key: str) -> str:
        return html.escape(_t(lang, f"report_share_{key}"))

    def copy_button(kind: str, hint: str) -> str:
        return (
            f'<button class="share-action" type="button" data-share-file="{kind}">'
            f"<b>{text(f'{kind}_title')}</b><small>{hint}</small></button>"
        )

    html_hint = (
        f"<span data-html-masked-hint>{text('html_hint')}</span>"
        f"<span data-html-full-hint>{text('html_full_hint')}</span>"
    )
    picker_row = f"\n          {picker}" if picker else ""
    return f"""<dialog class="share-dialog" data-share-dialog>
    <div class="share-modal">
      <button class="share-close" type="button" data-share-close aria-label="{text("close")}">×</button>
      <h2>{text("modal_title")}</h2>
      <div class="share-body">
        <div class="share-stage"><div data-share-preview></div></div>
        <div class="share-side">
          <button class="share-primary" type="button" data-share-file="png">{text("save_image")}</button>
          <button class="share-secondary" type="button" data-share-file="copy">{text("copy_image")}</button>{picker_row}
          <p class="share-or">{text("full_data")}</p>
          <label class="share-file-mask"><input type="checkbox" data-share-file-mask checked> {text("file_mask_toggle")}</label>
          {copy_button("html", html_hint)}
          {copy_button("csv", text("csv_hint"))}
          <div class="share-toast" data-share-toast role="status" aria-live="polite"></div>
        </div>
      </div>
    </div>
  </dialog>"""


# Runs after the quota and date scripts, inside the same <script> as REPORT_JS_TEMPLATE.
REPORT_SHARE_JS = r"""(() => {
  // On a phone the year scrolls sideways; hide a month name once its start is cut off.
  const heatmap = document.querySelector('.contribution-heatmap');
  function trimMonths() {
    const edge = heatmap.getBoundingClientRect().left + 20;
    heatmap.querySelectorAll('.contribution-months span').forEach((month) => {
      month.style.visibility = month.getBoundingClientRect().left < edge ? 'hidden' : '';
    });
  }
  if (heatmap) {
    heatmap.addEventListener('scroll', trimMonths, {passive: true});
    window.addEventListener('resize', trimMonths);
    trimMonths();
  }

  const preview = document.querySelector('[data-share-preview]');
  if (!preview) return;
  const text = shareConfig.sharePicture || {};
  const WIDTH = 1080;
  const SCALE = 2;
  const HEIGHT = 1350;
  let picture = null;
  let pictureId = 'classic';
  let revision = 0;
  let requested = null;
  let loading = Promise.resolve();
  let needsFit = false;
  const picker = document.querySelector('[data-picture-uri]');
  const radios = picker ? Array.from(picker.querySelectorAll('input')) : [];
  const registrations = new Map();
  const pending = new Map();
  const storageKey = picker && `usage-report-picture:${picker.dataset.panel}`;

  function load(id) {
    if (pending.has(id)) return pending.get(id);
    const request = new Promise((resolve, reject) => {
      // Keep script URLs inside the dialog so shared HTML cannot carry local paths.
      const script = document.createElement('script');
      const finish = () => {
        script.remove();
        if (registrations.has(id)) resolve(registrations.get(id));
        else reject(new Error(`Share picture unavailable: ${id}`));
      };
      script.onload = script.onerror = finish;
      script.src = `${picker.dataset.pictureUri}/${id}.js`;
      picker.append(script);
    }).catch((error) => {
      pending.delete(id);
      throw error;
    });
    pending.set(id, request);
    return request;
  }

  async function decode(source) {
    const image = new Image();
    image.src = source;
    await image.decode();
  }

  if (picker) {
    window.usageRegisterPicture = ([id, payload]) => registrations.set(id, payload);
    try {
      const saved = window.localStorage.getItem(storageKey);
      const radio = radios.find((item) => item.value === saved);
      if (radio) radio.checked = true;
    } catch {}
    picker.addEventListener('change', (event) => {
      const radio = event.target;
      if (!radio.checked) return;
      try { window.localStorage.setItem(storageKey, radio.value); } catch {}
      loading = select(radio.value);
    });
  }

  function el(tag, className, ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }

  function swatch(color) {
    const item = el('i');
    item.style.background = color;
    return item;
  }

  function draw() {
    const [number, unit] = text.hero;
    const [before, after] = text.activity;
    const days = text.streak >= 7 ? text.streak : text.activeDays;
    const activity = el('h2', 'picture-activity picture-line',
      el('span', '', before, el('b', '', String(days)), after, text.peak));
    const grid = el('div', 'picture-grid',
      ...text.grid.map((level) => el('i', `picture-level-${level}`)));
    const card = el('article', 'share-picture',
      el('div', '',
        el('p', 'picture-lead', text.lead),
        el('p', 'picture-hero', el('b', '', number), ...(unit ? [el('span', '', unit)] : []))),
      el('div', '', activity, grid));
    if (text.tools.length) {
      const bar = el('div', 'picture-bar', ...text.tools.map((tool) => {
        const segment = swatch(tool.color);
        segment.style.flexGrow = tool.share;
        return segment;
      }));
      const legend = el('div', 'picture-legend', ...text.tools.map((tool) =>
        el('div', '', swatch(tool.color), tool.name, el('b', '', tool.percent))));
      card.append(el('div', '', bar, legend));
    }
    card.append(el('footer', 'picture-foot', 'getusage.app', el('small', '', text.note)));
    return card;
  }

  function fit(card) {
    const hero = card.querySelector('.picture-hero');
    const parts = Array.from(hero.children);
    const width = hero.clientWidth;
    const natural = parts.reduce((sum, part) => sum + part.offsetWidth, 0);
    if (natural > width - 60) {
      const scale = (width - 60) / natural;
      parts.forEach((part) => {
        part.style.fontSize = `${Math.max(42, Math.floor(parseFloat(getComputedStyle(part).fontSize) * scale))}px`;
      });
    }

    // The unscaled card lets wrapping reserve space before the preview is transformed.
    let wraps = 0;
    for (const line of card.querySelectorAll('.picture-line')) {
      const span = line.firstElementChild;
      if (span.offsetWidth <= width) continue;
      const size = parseFloat(getComputedStyle(line).fontSize);
      line.style.fontSize = `${Math.max(42, Math.floor(size * width / span.offsetWidth))}px`;
      if (span.offsetWidth > width) {
        span.style.whiteSpace = 'normal';
        wraps += 1;
      }
    }
    if (wraps) card.querySelector('.picture-grid').style.height = `${185 - 35 * wraps}px`;
  }

  function resize() {
    if (!picture || !preview.clientWidth) return;
    if (needsFit) {
      if (pictureId === 'classic') fit(picture);
      else fitSkin(picture);
      needsFit = false;
    }
    const scale = preview.clientWidth / WIDTH;
    picture.style.transform = `scale(${scale})`;
    preview.style.height = `${HEIGHT * scale}px`;
  }

  function show(card, id) {
    preview.replaceChildren(card);
    picture = card;
    pictureId = id;
    needsFit = true;
    resize();
  }

  async function select(id) {
    requested = id;
    const current = ++revision;
    try {
      const [skin, glyphs] = await Promise.all([
        load(id), id.startsWith('felt_') ? load('felt') : {},
      ]);
      await Promise.all([skin.background, ...Object.values(glyphs)].map(decode));
      if (current === revision) show(drawSkin(skin, text, glyphs), id);
    } catch (error) {
      if (current !== revision) return;
      requested = null;
      show(draw(), 'classic');
      console.warn(error);
    }
  }

  function refresh() {
    const radio = radios.find((item) => item.checked);
    if (picture) resize();
    else if (!radio) show(draw(), 'classic');
    else preview.style.height = `${HEIGHT * preview.clientWidth / WIDTH}px`;
    if (radio) {
      radio.scrollIntoView({block: 'nearest', inline: 'nearest'});
      if (radio.value !== requested) loading = select(radio.value);
    }
  }

  // Safari leaves pictures out when a page is turned into an image, so paint them directly.
  async function paintPictures(card, context) {
    const origin = card.getBoundingClientRect();
    const box = (item) => {
      const {left, top, width, height} = item.getBoundingClientRect();
      return [left - origin.left, top - origin.top, width, height];
    };
    const takeBackground = async (item) => {
      const image = new Image();
      image.src = item.style.backgroundImage.slice(5, -2);
      await image.decode();
      item.style.background = 'none';
      return image;
    };
    context.drawImage(await takeBackground(card), 0, 0, WIDTH, HEIGHT);

    const number = card.querySelector('.skin-number.is-felt');
    if (!number) return;
    const digits = Array.from(number.querySelectorAll('img'));
    const patch = number.querySelector('span');
    let cloth;
    if (patch) {
      const width = parseFloat(getComputedStyle(patch).backgroundSize);
      const image = await takeBackground(patch);
      const [x, y] = box(patch);
      cloth = context.createPattern(image, 'repeat');
      cloth.setTransform(new DOMMatrix().translate(x, y).scale(width / image.naturalWidth));
    }
    const paint = () => {
      digits.forEach((image) => context.drawImage(image, ...box(image)));
      if (!patch) return;
      context.fillStyle = cloth;
      context.beginPath();
      context.roundRect(...box(patch), parseFloat(getComputedStyle(patch).borderTopLeftRadius));
      context.fill();
    };
    // The same shadow as the page. The second pass keeps it off the neighbouring digits.
    context.save();
    context.shadowColor = '#0007';
    context.shadowOffsetY = 10 * SCALE;
    context.shadowBlur = 16 * SCALE;
    paint();
    context.restore();
    paint();
    if (patch) {
      const [x, y, width, height] = box(patch);
      const {outlineColor, outlineWidth, outlineOffset, borderTopLeftRadius} = getComputedStyle(patch);
      const thread = parseFloat(outlineWidth);
      const inset = -parseFloat(outlineOffset) - thread / 2;
      context.strokeStyle = outlineColor;
      context.lineWidth = thread;
      context.setLineDash([thread * 2.4, thread * 2]);
      context.beginPath();
      context.roundRect(x + inset, y + inset, width - inset * 2, height - inset * 2,
        parseFloat(borderTopLeftRadius) - inset);
      context.stroke();
      patch.style.outline = 'none';
    }
    number.style.filter = 'none';
    digits.forEach((image) => { image.style.visibility = 'hidden'; });
  }

  // Saving right after a change must wait, or it saves the style that was there before.
  async function settled() {
    let last;
    do {
      last = loading;
      await last;
    } while (last !== loading);
  }

  async function toBlob() {
    if (!picture || !window.htmlToImage?.toCanvas) throw new Error('html-to-image unavailable');
    // Keep the export mounted while the preview can switch to a different card.
    const card = picture.cloneNode(true);
    card.style.transform = 'none';
    const holder = el('div', 'share-image-export', card);
    holder.setAttribute('aria-hidden', 'true');
    preview.parentNode.append(holder);
    try {
      await Promise.all(Array.from(card.querySelectorAll('img'), (image) => image.decode()));
      const canvas = el('canvas');
      canvas.width = WIDTH * SCALE;
      canvas.height = HEIGHT * SCALE;
      const context = canvas.getContext('2d');
      context.scale(SCALE, SCALE);
      if (card.classList.contains('skin')) await paintPictures(card, context);
      const words = await window.htmlToImage.toCanvas(card, {
        cacheBust: false, pixelRatio: SCALE, width: WIDTH, height: HEIGHT,
      });
      context.drawImage(words, 0, 0, WIDTH, HEIGHT);
      const blob = await new Promise((resolve) => { canvas.toBlob(resolve, 'image/png'); });
      if (!blob) throw new Error('PNG export returned an empty blob');
      return blob;
    } finally {
      holder.remove();
    }
  }

  async function save() {
    try {
      await settled();
      const name = buildShareFilename('png', text.bounds, pictureId);
      downloadBlob(await toBlob(), name);
      showShareToast(text.share_saved);
    } catch (error) {
      console.error(error);
      showShareToast(text.share_save_failed);
    }
  }

  async function copy() {
    try {
      // Safari only allows this when the clipboard gets the pending picture right away.
      await navigator.clipboard.write([new ClipboardItem({'image/png': settled().then(toBlob)})]);
      showShareToast(text.share_copied);
    } catch (error) {
      console.error(error);
      showShareToast(text.share_copy_failed);
    }
  }

  window.addEventListener('resize', () => { if (shareDialog && shareDialog.open) resize(); });
  window.usageReportShare = {refresh, save, copy, draw};
})();
"""
