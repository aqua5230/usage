#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Combine four README panel shots into one even-height Theme Gallery image.

Separate <img> tags in the README end at different heights because every panel is
a different length. Run scripts/make_panel_shots.py first, then:

    uv run --with pillow python scripts/make_gallery_hero.py

Writes docs/gallery.en.png (English shots) and docs/gallery.png (Traditional Chinese).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

DOCS = Path(__file__).resolve().parent.parent / "docs"
PANELS = ("christmas_eve", "phoenix", "world_cup", "sketchbook")
# Crops every panel just below its Antigravity card.
HEIGHT = 690
GAP = 16
RADIUS = 14


def _card(path: Path) -> Image.Image:
    image = Image.open(path).convert("RGBA")
    image = image.crop((0, 0, image.width, HEIGHT))
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *image.size), RADIUS, fill=255)
    image.putalpha(mask)
    return image


def build(suffix: str) -> Path:
    cards = [_card(DOCS / f"{panel}{suffix}.png") for panel in PANELS]
    width = sum(card.width for card in cards) + GAP * (len(cards) - 1)
    canvas = Image.new("RGBA", (width, HEIGHT), (0, 0, 0, 0))
    x = 0
    for card in cards:
        canvas.alpha_composite(card, (x, 0))
        x += card.width + GAP
    out = DOCS / f"gallery{suffix}.png"
    canvas.save(out, optimize=True)
    return out


if __name__ == "__main__":
    for suffix in (".en", ""):
        print(build(suffix))
