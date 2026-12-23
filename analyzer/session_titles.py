# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230/usage>
"""What a Claude Code conversation is called in the report."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# Turns Claude Code writes as user messages that are not the user's request; mirrors the
# prefixes `usage_hooks/usage_session_resume.py` skips (hooks cannot be imported here).
_NON_REQUEST_PREFIXES = (
    "<task-notification>",
    "<bash-input>",
    "<bash-stdout>",
    "<bash-stderr>",
    "<local-command-stdout>",
    "<local-command-stderr>",
    "<local-command-caveat>",
    "<command-name>",
    "<command-message>",
    "[Request interrupted by user",
)
_IMAGE_MARK = re.compile(r"\[Image #\d+\]|\bImage #\d+", re.IGNORECASE)
# All that is left of a title when the conversation opened with nothing but a picture.
_PICTURE_WORDS = frozenset(
    {"截圖", "截图", "圖片", "图片", "screenshot", "image", "picture", "スクリーンショット", "画像"}
    | {"스크린샷", "이미지"}
)
_TITLE_CHARS = 40
# "ok" or "continue" says nothing about the work, so a longer request soon after wins.
_TELLING_CHARS = 8
_REQUESTS_TRIED = 10


def without_images(title: str) -> str:
    """Drop `Image #N` marks; return "" when the title says nothing besides "a picture"."""
    if not _IMAGE_MARK.search(title):
        return title.strip()
    text = " ".join(_IMAGE_MARK.sub(" ", title).split())
    return "" if text.casefold() in _PICTURE_WORDS else text


def first_request(path: Path) -> str:
    """Return the first thing the user asked for in words, shortened to title length."""
    short = ""
    for tried, text in enumerate(_requests(path)):
        if len(text) >= _TELLING_CHARS:
            return text[:_TITLE_CHARS]
        short = short or text
        if tried + 1 >= _REQUESTS_TRIED:
            break
    return short


def session_title(path: Path) -> str:
    """Return Claude Code's own ai-title, falling back to the user's first request."""
    title = ""
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if '"ai-title"' not in line:
                    continue
                item = _parsed(line)
                if item.get("type") == "ai-title" and isinstance(item.get("aiTitle"), str):
                    title = without_images(item["aiTitle"])
    except OSError:
        return ""
    return title or first_request(path)


def _requests(path: Path) -> Iterator[str]:
    try:
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if '"user"' not in line:
                    continue
                item = _parsed(line)
                if item.get("type") != "user" or item.get("isMeta") is True:
                    continue
                message = item.get("message")
                content = message.get("content") if isinstance(message, dict) else None
                blocks = [{"text": content}] if isinstance(content, str) else content
                for block in blocks if isinstance(blocks, list) else []:
                    text = block.get("text") if isinstance(block, dict) else None
                    if not isinstance(text, str) or text.strip().startswith(_NON_REQUEST_PREFIXES):
                        continue
                    words = " ".join(_IMAGE_MARK.sub(" ", text).split())
                    if words:
                        yield words
                        break
    except OSError:
        return


def _parsed(line: str) -> dict[str, Any]:
    try:
        item = json.loads(line)
    except json.JSONDecodeError:
        return {}
    return item if isinstance(item, dict) else {}
