#!/usr/bin/env python3
"""Crop gallery thumbnails with Pillow.

Usage: uv run --with pillow python scripts/make_panel_thumbs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

from panels.catalog import PANEL_SPECS  # noqa: E402

THUMB_SIZE = (300, 404)


def make_panel_thumbs(fan_dir: Path, thumb_dir: Path) -> None:
    thumb_dir.mkdir(parents=True, exist_ok=True)
    width, height = THUMB_SIZE
    for spec in PANEL_SPECS:
        for suffix in (".webp", ".en.webp"):
            name = f"{spec.id}{suffix}"
            with Image.open(fan_dir / name) as image:
                if image.width != width or image.height < height:
                    raise ValueError(
                        f"{image.filename}: cannot crop {width}×{height} from {image.size}"
                    )
                image.crop((0, 0, width, height)).save(thumb_dir / name, quality=85)


if __name__ == "__main__":
    make_panel_thumbs(_REPO_ROOT / "docs" / "fan", _REPO_ROOT / "assets" / "panels" / "thumbs")
