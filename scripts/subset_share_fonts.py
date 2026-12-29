#!/usr/bin/env python3
"""Build the share-card fonts with uv run --with fonttools --with brotli python.

Pass the directory containing jf-openhuninn-2.1.ttf and Fredoka.ttf.
"""

from __future__ import annotations

import argparse
import importlib
import json
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets/fonts/share"
HUNINN_LANGUAGES = ("zh-TW", "en", "ja")
ASCII_PRINTABLE = string.ascii_letters + string.digits + string.punctuation + " "
# The card uses Intl's short weekdays, a numeric month/day outside English,
# and a short month in English. Include locale-specific separators and spaces.
DATE_CHARACTERS = {
    "zh-TW": "年月日週星期一二三四五六",
    "zh-CN": "年月日周星期一二三四五六",
    "en": "",
    "ja": "年月日月火水木金土",
    "ko": "년월일화수목금토",
}
CARD_KEYS = (
    "panel_today_title",
    "panel_today_tokens",
    "claude_name",
    "codex_name",
    "agy_name",
    "grok_name",
    "muse_name",
)


def card_characters(language: str) -> set[str]:
    translations = json.loads((ROOT / "i18n.json").read_text(encoding="utf-8"))[language]
    return set(
        ASCII_PRINTABLE
        + "（）·\u00a0\u202f"
        + DATE_CHARACTERS[language]
        + "".join(translations[key] for key in CARD_KEYS)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font_dir", type=Path)
    args = parser.parse_args()
    subset = importlib.import_module("fontTools.subset")
    ttlib = importlib.import_module("fontTools.ttLib")
    OUTPUT.mkdir(parents=True, exist_ok=True)

    huninn_chars = set().union(*(card_characters(lang) for lang in HUNINN_LANGUAGES))
    for source, target, chars in (
        ("jf-openhuninn-2.1.ttf", "huninn", huninn_chars),
        ("Fredoka.ttf", "fredoka", set(ASCII_PRINTABLE)),
    ):
        with ttlib.TTFont(args.font_dir / source, recalcTimestamp=False) as font:
            options = subset.Options()
            options.name_IDs = ["*"]
            subsetter = subset.Subsetter(options=options)
            subsetter.populate(text="".join(sorted(chars)))
            subsetter.subset(font)
            if target == "huninn":
                # The OFL reserves the original family name for the upstream font.
                names = font["name"]
                for record in list(names.names):
                    if record.nameID in (1, 3, 4, 6, 16):
                        family = (
                            "UsageShareRounded" if record.nameID == 6 else "Usage Share Rounded"
                        )
                        names.setName(
                            family,
                            record.nameID,
                            record.platformID,
                            record.platEncID,
                            record.langID,
                        )
                cmap = font.getBestCmap()
                supported = [
                    lang
                    for lang in DATE_CHARACTERS
                    if all(ord(c) in cmap for c in card_characters(lang))
                ]
                if set(supported) != set(HUNINN_LANGUAGES):
                    raise ValueError(f"Huninn coverage changed: {supported}")
                print("Huninn languages:", ", ".join(supported))
            font.flavor = "woff2"
            font.save(OUTPUT / f"{target}-share.woff2")


if __name__ == "__main__":
    main()
