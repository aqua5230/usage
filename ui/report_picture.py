# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""Prepare share picture assets and render the skin picker."""

from __future__ import annotations

import base64
import hashlib
import html
import json
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from panels.catalog import PANEL_SPECS
from panels.payload import resolve_resource
from usage_common.i18n import _t

_PANEL_NAMES = {panel.id: panel.i18n_key for panel in PANEL_SPECS}


@dataclass(frozen=True)
class PictureOption:
    id: str
    panel: str
    thumbnail: str


def _webp(path: Path) -> str:
    data = path.read_bytes()
    if not data.startswith(b"RIFF") or data[8:12] != b"WEBP":
        raise ValueError(f"Invalid WebP: {path.name}")
    return "data:image/webp;base64," + base64.b64encode(data).decode("ascii")


def _registration(payload: object) -> bytes:
    return f"window.usageRegisterPicture({json.dumps(payload, separators=(',', ':'))});\n".encode()


def _write_script(path: Path, content: bytes) -> None:
    with suppress(FileNotFoundError):
        if path.read_bytes() == content:
            return
    # Other reports may read the file while this process repairs it.
    pending = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            pending = Path(temporary.name)
            temporary.write(content)
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)


def prepare_pictures(reports_dir: Path) -> tuple[str | None, tuple[PictureOption, ...]]:
    try:
        source = Path(resolve_resource("share"))
        skins = json.loads((source / "skins.json").read_text(encoding="utf-8"))
        options = tuple(
            PictureOption(id, skin["panel"], _webp(source / "thumbs" / f"{id}.webp"))
            for id, skin in skins.items()
        )
        scripts = {}
        for id, skin in skins.items():
            picture = {**skin, "background": _webp(source / f"{id}.webp")}
            if "face" in skin:
                data = (source.parent / "fonts" / "share" / skin["face"]).read_bytes()
                picture["face"] = "data:font/woff2;base64," + base64.b64encode(data).decode("ascii")
            scripts[f"{id}.js"] = _registration([id, picture])
        glyphs = {
            char: _webp(source / "felt" / f"{'dot' if char == ',' else char}.webp")
            for char in (*"0123456789,", "cloth")
        }
        glyphs["."] = glyphs[","]
        scripts["felt.js"] = _registration(["felt", glyphs])

        digest = hashlib.sha256()
        for name, content in scripts.items():
            digest.update(name.encode() + b"\0" + content)
        directory = reports_dir / "share-pictures" / digest.hexdigest()
        for folder in (reports_dir, directory.parent, directory):
            folder.mkdir(mode=0o700, exist_ok=True)
        for name, content in scripts.items():
            _write_script(directory / name, content)
        return directory.resolve().as_uri(), options
    except (OSError, ValueError):
        return None, ()


def default_picture(options: tuple[PictureOption, ...], panel: str | None) -> str:
    if panel == "felt":
        return "felt_quilt"
    return next((option.id for option in options if option.panel == panel), options[0].id)


def render_picture_picker(
    lang: str,
    directory_uri: str | None,
    options: tuple[PictureOption, ...],
    panel: str | None,
) -> str:
    if not directory_uri or not options:
        return ""
    heading = html.escape(_t(lang, "report_share_pick_picture"))
    selected = default_picture(options, panel)
    choices = []
    for option in options:
        name = _t(lang, _PANEL_NAMES[option.panel])
        if option.panel == "felt":
            name += " · " + _t(lang, f"report_share_{option.id}")
        label = html.escape(name)
        id = html.escape(option.id)
        checked = " checked" if option.id == selected else ""
        choices.append(
            f'<label title="{label}"><input type="radio" name="share-picture" value="{id}"'
            f' aria-label="{label}"{checked}><img src="{option.thumbnail}" alt=""></label>'
        )
    return (
        f'<p class="share-pick-title" id="share-pick-title">{heading}</p>'
        f'<div class="share-picker" role="radiogroup" aria-labelledby="share-pick-title"'
        f' data-picture-uri="{html.escape(directory_uri)}" data-panel="{html.escape(panel or "")}">'
        + "".join(choices)
        + "</div>"
    )


REPORT_PICTURE_JS = r"""// Draws one share picture: a finished background, with the numbers placed on top.
// A skin with its own lettering waits for it, so the widths measured afterwards are the real ones.
async function loadFace(skin) {
  if (!skin.face || !skin.faceLangs.includes(document.documentElement.lang)) return;
  if (!document.getElementById('usage-share-face')) {
    const style = document.createElement('style');
    style.id = 'usage-share-face';
    style.textContent = `@font-face{font-family:UsageShareHand;src:url(${skin.face}) format("woff2")}`;
    document.head.append(style);
  }
  await document.fonts.load('40px UsageShareHand');
}

function drawSkin(skin, text, glyphs) {
  const NS = 'http://www.w3.org/2000/svg';
  const make = (tag, className, ...children) => {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  };
  const place = (item, [x, y, width, height]) => {
    Object.assign(item.style, {left: `${x}px`, top: `${y}px`, width: `${width}px`, height: `${height}px`});
    return item;
  };
  const card = make('article', `share-picture skin${skin.align === 'left' ? ' is-left' : ''}${skin.mono ? ' is-mono' : ''}`);
  Object.assign(card.style, {backgroundImage: `url(${skin.background})`, color: skin.ink});
  if (skin.font) card.style.fontFamily = skin.font;
  if (skin.sketch) card.classList.add('is-sketch');
  if (skin.shade) card.style.textShadow = `0 0 10px ${skin.shade}, 0 0 10px ${skin.shade}, 0 0 4px ${skin.shade}`;

  function line(name, box, color, ...children) {
    const item = place(make('p', `skin-line skin-${name}`, make('span', '', ...children)), box);
    item.style.fontSize = `${box[3]}px`;
    if (color) item.style.color = color;
    card.append(item);
    return item;
  }

  const strong = (value, color) => {
    const item = make('b', '', value);
    if (color) item.style.color = color;
    return item;
  };

  line('lead', skin.lead, '', text.lead);

  const [number, unit] = text.hero;
  const hero = place(make('div', 'skin-hero'), skin.hero);
  const accent = skin.heroAccent || skin.accent;
  const inner = make('div', `skin-number is-${skin.digits || 'plain'}`);
  if (skin.digits === 'felt') {
    [...number].forEach((char) => {
      const image = make('img', char === '.' || char === ',' ? 'is-dot' : '');
      image.src = glyphs[char];
      image.alt = char;
      inner.append(image);
    });
    if (unit) {
      const patch = make('span', '', unit);
      patch.style.backgroundImage = `url(${glyphs.cloth})`;
      inner.append(patch);
    }
  } else {
    if (skin.digits === 'pixel') inner.append(pixels(number, skin.heroInk || accent));
    else {
      const digits = make('b', '', number);
      digits.style.color = skin.heroInk || skin.ink;
      inner.append(digits);
    }
    if (unit) {
      const suffix = make('span', '', unit);
      suffix.style.color = skin.digits === 'pixel' ? skin.heroInk || accent : skin.heroInk || skin.ink;
      inner.append(suffix);
    }
  }
  // A comma hangs below the digits. Where the next line is close, make room for it.
  const size = skin.hero[3];
  const crowded = !skin.digits && number.includes(',') && skin.streak[1] - skin.hero[1] - size < size * 0.3;
  inner.style.setProperty('--digit', `${crowded ? size * 0.82 : size}px`);
  if (crowded) inner.style.marginBottom = `${size * 0.18}px`;
  hero.append(inner);
  card.append(hero);

  function pixels(value, color) {
    const FONT = {0: '01110 10001 10011 10101 11001 10001 01110', 1: '00100 01100 00100 00100 00100 00100 01110', 2: '01110 10001 00001 00110 01000 10000 11111', 3: '11110 00001 00001 01110 00001 00001 11110', 4: '00010 00110 01010 10010 11111 00010 00010', 5: '11111 10000 11110 00001 00001 10001 01110', 6: '00110 01000 10000 11110 10001 10001 01110', 7: '11111 00001 00010 00100 01000 01000 01000', 8: '01110 10001 10001 01110 10001 10001 01110', 9: '01110 10001 10001 01111 00001 00010 01100', '.': '0 0 0 0 0 0 1', ',': '0 0 0 0 0 1 1'};
    let x = 0;
    const svg = document.createElementNS(NS, 'svg');
    const shadow = document.createElementNS(NS, 'path');
    const body = document.createElementNS(NS, 'path');
    let path = '';
    for (const char of value) {
      const rows = FONT[char].split(' ');
      rows.forEach((row, y) => [...row].forEach((on, dx) => { if (on === '1') path += `M${x + dx} ${y}h1.02v1.02h-1.02z`; }));
      x += rows[0].length + 1;
    }
    svg.setAttribute('viewBox', `0 0 ${x - 0.7} 7.3`);
    shadow.setAttribute('d', path);
    shadow.setAttribute('transform', 'translate(.28 .28)');
    shadow.setAttribute('fill', '#ff4f8b');
    body.setAttribute('d', path);
    body.setAttribute('fill', color);
    svg.append(shadow, body);
    svg.style.aspectRatio = `${x - 0.7} / 7.3`;
    return svg;
  }

  const [before, after] = text.activity;
  const days = String(text.streak >= 7 ? text.streak : text.activeDays);
  // A small caption sitting on the grid it describes, not a second headline. Where the art
  // around the grid would swallow it, the skin keeps it in the place drawn for it.
  const caption = Math.round(skin.streak[3] * 0.62);
  const tall = Math.round(caption * 1.3);
  const above = skin.caption === 'streak'
    ? [skin.streak[0], skin.streak[1] + skin.streak[3] - tall, skin.streak[2], tall]
    : [skin.grid[0], skin.grid[1] - tall - 8, skin.grid[2], tall];
  line('streak', above, skin.streakInk, before, strong(days, ''), after, text.peak).style.fontSize = `${caption}px`;

  // One cell per day, seven rows, as many weeks as the data has.
  const [gx, gy, gw, gh] = skin.grid;
  const weeks = Math.ceil(text.grid.length / 7);
  const gapX = skin.split ? 58 : 0;
  const gapY = skin.split ? 12 : 0;
  const stepX = (gw - gapX) / weeks;
  const stepY = (gh - gapY) / 7;
  const round = skin.cell === 'round';
  const space = Math.min(stepX, stepY) * 0.16;
  const grid = document.createElementNS(NS, 'svg');
  grid.setAttribute('class', 'skin-grid');
  grid.setAttribute('viewBox', `0 0 ${gw} ${gh}`);
  place(grid, skin.grid);
  text.grid.forEach((level, index) => {
    const week = Math.floor(index / 7);
    const day = index % 7;
    const x = week * stepX + (week >= weeks / 2 ? gapX : 0);
    const y = day * stepY + (day >= 4 ? gapY : 0);
    const cell = document.createElementNS(NS, round ? 'ellipse' : 'rect');
    const attributes = round
      ? {cx: x + stepX / 2, cy: y + stepY / 2, rx: Math.min((stepX - space) / 2, (stepY - space) * 0.62), ry: (Math.min(stepX, stepY) - space) / 2}
      : {x: x + space / 2, y: y + space / 2, width: stepX - space, height: stepY - space, rx: skin.cell};
    Object.entries(attributes).forEach(([key, value]) => cell.setAttribute(key, Number(value).toFixed(2)));
    cell.setAttribute('fill', skin.levels[level]);
    // A hand-filled grid: every box sits a little off, the same way on every redraw.
    if (skin.sketch) cell.setAttribute('transform', `rotate(${(index * 37) % 19 - 9} ${(x + stepX / 2).toFixed(2)} ${(y + stepY / 2).toFixed(2)})`);
    grid.append(cell);
  });
  card.append(grid);

  const colors = text.tools.map((_, index) => skin.toolColors[index]);
  if (text.tools.length) {
    if (skin.bar) {
      card.append(place(make('div', 'skin-bar', ...text.tools.map((tool, index) => {
        const part = make('i');
        part.style.background = colors[index];
        part.style.flexGrow = tool.share;
        return part;
      })), skin.bar));
    }
    const style = skin.toolStyle || 'pairs';
    const rows = style === 'pairs' ? 2 : 4;
    const size = Math.min(style === 'bars' ? 42 : 44, skin.tools[3] / rows * (style === 'bars' ? 0.46 : 0.86));
    const tools = place(make('div', `skin-tools is-${style}`, ...text.tools.map((tool, index) => {
      const mark = make('i');
      mark.style.background = colors[index];
      const row = make('div', '', mark, make('span', '', tool.name), make('b', '', tool.percent));
      if (style === 'bars') {
        const fill = make('u');
        fill.style.width = `${Math.max(1, tool.share * 100)}%`;
        fill.style.background = skin.barInk || colors[index];
        const track = make('s', '', fill);
        track.style.background = skin.barTrack;
        row.append(track);
      }
      return row;
    })), skin.tools);
    tools.style.fontSize = `${Math.max(38, size)}px`;
    tools.style.color = skin.foot;
    card.append(tools);
  }
  line('url', skin.url, skin.footAccent, 'getusage.app');
  return card;
}

// Runs once the card is on the page, before it is scaled down.
function fitSkin(card) {
  card.querySelectorAll('.skin-line').forEach((item) => {
    const natural = item.firstElementChild.offsetWidth;
    if (natural > item.clientWidth) item.style.fontSize = `${parseFloat(item.style.fontSize) * item.clientWidth / natural}px`;
  });
  const tools = card.querySelector('.skin-tools');
  if (tools) {
    // Shrink the whole list, so its rows keep one size.
    const ratio = Math.min(1, ...[...tools.children].map((row) => {
      const parts = [...row.querySelectorAll('i,span,b')];
      const needed = parts.reduce((sum, part) => sum + part.offsetWidth, 0) + 14;
      return row.clientWidth / needed;
    }));
    if (ratio < 1) tools.style.fontSize = `${parseFloat(tools.style.fontSize) * ratio}px`;
  }
  const number = card.querySelector('.skin-number');
  const room = number.parentElement.clientWidth;
  if (number.offsetWidth > room) {
    const digit = parseFloat(number.style.getPropertyValue('--digit')) * room / number.offsetWidth;
    number.style.setProperty('--digit', `${digit}px`);
  }
}
"""

REPORT_PICTURE_CSS = r""".share-picture.skin{position:relative;display:block;width:1080px;height:1350px;padding:0;overflow:hidden;background-size:100% 100%;font-family:"Helvetica Neue",Arial,"PingFang TC","Noto Sans TC","Microsoft JhengHei",sans-serif;font-weight:700;line-height:1}
.skin>*{position:absolute;margin:0}
.skin.is-mono{font-family:ui-monospace,Menlo,Consolas,"PingFang TC","Microsoft JhengHei",monospace}
.skin-line,.skin-hero{display:flex;justify-content:center;align-items:center;white-space:nowrap}
.skin-line>span{flex:none;white-space:pre}
.skin.is-left :is(.skin-lead,.skin-hero){justify-content:flex-start}
.skin-streak{justify-content:flex-end;align-items:flex-end;font-weight:500}.skin-streak b{font-weight:700}
.skin-hero{align-items:flex-end}
/* A capital digit is .716 of the font size in Helvetica and Arial. */
.skin-number{display:flex;flex:none;align-items:baseline;height:var(--digit);line-height:var(--digit);white-space:nowrap}
.skin-number b{font-size:calc(var(--digit)/.716);letter-spacing:-.03em}
.skin-number span{margin-left:calc(var(--digit)*.1);font-size:calc(var(--digit)*.74)}
.skin-number.is-plain span{font-weight:500}
.skin-number.is-felt{align-items:flex-end;gap:calc(var(--digit)*.01);filter:drop-shadow(0 10px 8px #0007)}
.skin-number.is-felt img{display:block;width:auto;height:var(--digit)}
.skin-number.is-felt span{display:grid;place-items:center;height:calc(var(--digit)*.78);min-width:calc(var(--digit)*.78);margin:0 0 calc(var(--digit)*.03) calc(var(--digit)*.07);padding:0 calc(var(--digit)*.1);border-radius:calc(var(--digit)*.17);background-size:160px;color:#b9501f;font-size:calc(var(--digit)*.52);line-height:1;outline:calc(var(--digit)*.018) dashed #cd6830;outline-offset:calc(var(--digit)*-.055)}
.skin-number.is-felt .is-dot{height:calc(var(--digit)*.24)}
.skin-number.is-pixel{align-items:flex-end}
.skin-number.is-pixel svg{display:block;height:var(--digit)}
.skin-grid{display:block;overflow:visible}
.skin-bar{display:flex;gap:4px}.skin-bar i{flex-basis:0;border-radius:3px}
.skin-tools{display:grid;grid-template-columns:1fr 1fr;align-content:space-between;gap:0 64px;font-weight:600}
.skin-tools>div{display:flex;align-items:center;min-width:0;line-height:1.05;white-space:nowrap}
.skin-tools i{flex:none;width:6px;height:1em;margin-right:16px;border-radius:2px}
.skin-tools b{margin-left:auto;padding-left:14px;font-weight:500}
.skin-tools:is(.is-rows,.is-bars){grid-template-columns:minmax(0,1fr)}
.skin-tools.is-bars>div{flex-wrap:wrap;row-gap:8px}
.skin-tools s{flex:none;width:100%;height:26px;padding:3px;border:2px solid currentColor;border-radius:4px;text-decoration:none}
.skin-tools u{display:block;height:100%}
.skin.is-sketch .skin-streak{justify-content:flex-start}
.skin.is-sketch .skin-streak>span{padding:0 16px;background:linear-gradient(transparent 58%,#f9df85 58% 96%,transparent 96%)}
.skin.is-sketch .skin-tools.is-bars{align-content:start;row-gap:10px}
.skin.is-sketch .skin-tools.is-bars>div{row-gap:10px}
.skin.is-sketch .skin-tools i{width:.55em;height:.55em;border-radius:52% 46% 55% 44%}
.skin.is-sketch .skin-tools s{height:24px;border-radius:14px 5px 12px 6px/6px 12px 5px 14px}
.skin.is-sketch .skin-tools u{border-radius:9px 3px 10px 4px/4px 10px 3px 9px}
"""
