# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import json
from collections.abc import Callable
from functools import cache

from menubar.prefs import _panel_flavor
from panels.catalog import PanelSpec
from panels.dynamic_height import inject_content_height_script
from panels.gallery_state import PANEL_BY_ID, GalleryState
from panels.payload import _encode_asset, _load_panel_html
from usage_common.i18n import _t

GALLERY_FILENAME = "gallery.html"
GALLERY_HEIGHT = 760
PICKER_WIDTH = 172
PICKER_GAP = 8
CATEGORIES = ("classic", "retro", "craft", "nature", "festive")
PREVIEW_SCRIPT = """
<script>
window.usagePreviewMode = true;
(function() {
  function postMessage(raw) {
    try {
      var message = JSON.parse(raw);
      if (message.action === "content_height") {
        parent.postMessage({ usagePanelHeight: message.height }, "*");
      }
    } catch (error) {}
  }

  var usage = { postMessage: postMessage };
  try {
    if (window.webkit && window.webkit.messageHandlers) {
      Object.defineProperty(window.webkit.messageHandlers, "usage", { value: usage });
    } else {
      window.webkit = { messageHandlers: { usage: usage } };
    }
  } catch (error) {
    // WKWebView can keep its native handler; the native bridge filters subframes.
  }
})();
</script>
<style>
  /* Panels stop overscroll at their root; a preview must pass the wheel on to the gallery. */
  html, body { overscroll-behavior: auto !important; }
</style>
""".strip()


@cache
def _thumbnail(panel_id: str, suffix: str) -> str:
    return _encode_asset(f"panels/thumbs/{panel_id}{suffix}.webp")


def _panel_name_data(state: GalleryState, spec: PanelSpec, language: str) -> dict[str, object]:
    return {
        "id": spec.id,
        "name": _t(language, spec.i18n_key),
        "isNew": state.is_new(spec.id),
    }


def gallery_data(state: GalleryState, current: str, language: str) -> dict[str, object]:
    often, seconds = state.usage(current)
    suffix = "" if language in ("zh-TW", "zh-CN") else ".en"
    return {
        "language": language,
        "current": current,
        "often": often,
        "categories": [
            {"id": category, "name": _t(language, f"panel_category_{category}")}
            for category in CATEGORIES
        ],
        "panels": [
            {
                **_panel_name_data(state, spec, language),
                "englishName": _t("en", spec.i18n_key),
                "category": spec.category,
                "thumb": _thumbnail(spec.id, suffix),
                "usedSeconds": int(seconds.get(spec.id, 0)),
            }
            for spec in PANEL_BY_ID.values()
        ],
    }


def gallery_init_script(state: GalleryState, current: str, language: str) -> str:
    data = gallery_data(state, current, language)
    return f"window.usageGalleryInit?.({json.dumps(data, ensure_ascii=False)})"


def picker_data(
    state: GalleryState, current: str, language: str, *, often: list[str]
) -> dict[str, object]:
    return {
        "language": language,
        "current": current,
        "often": often,
        "panels": [_panel_name_data(state, spec, language) for spec in PANEL_BY_ID.values()],
    }


def picker_frame(
    panel: tuple[float, float, float, float],
    visible: tuple[float, float, float, float],
    content_height: float,
) -> tuple[float, float, float, float]:
    panel_x, panel_y, panel_width, panel_height = panel
    screen_x, screen_y, screen_width, screen_height = visible
    width = min(PICKER_WIDTH, screen_width)
    height = min(content_height, max(1.0, screen_height - 24))
    x = panel_x - PICKER_GAP - width
    right = panel_x + panel_width + PICKER_GAP
    screen_right = screen_x + screen_width
    if not screen_x <= x <= screen_right - width:
        x = right if screen_x <= right <= screen_right - width else screen_x
    top = min(panel_y + panel_height, screen_y + screen_height)
    return x, max(screen_y, top - height), width, height


def build_preview_html(panel_id: str) -> str:
    html = _load_panel_html(PANEL_BY_ID[panel_id].html_filename)
    html = html.replace("{{PANEL_FLAVOR}}", _panel_flavor())
    html = html.replace("<head>", f"<head>\n{PREVIEW_SCRIPT}", 1)
    return inject_content_height_script(html)


def handle_gallery_message(
    message: dict[str, object],
    state: GalleryState,
    *,
    send: Callable[[str], object],
    update: Callable[[], object],
    apply: Callable[[str], object],
    close: Callable[[], object],
    preview: Callable[[str], str] | None = None,
) -> None:
    action = message.get("action")
    if action == "gallery_close":
        close()
        return
    panel_id = message.get("panel_id")
    if not isinstance(panel_id, str) or panel_id not in PANEL_BY_ID:
        return
    if action == "gallery_preview":
        html = (preview or build_preview_html)(panel_id)
        if state.mark_seen(panel_id) and PANEL_BY_ID[panel_id].recent:
            update()
        send(f"window.usageGalleryPreview({json.dumps(panel_id)}, {json.dumps(html)})")
    elif action == "gallery_apply":
        state.mark_seen(panel_id)
        apply(panel_id)
