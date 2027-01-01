from __future__ import annotations

import math
from pathlib import Path

import pytest

from panels.dynamic_height import (
    CONTENT_HEIGHT_SCRIPT,
    clamp_content_height,
    inject_content_height_script,
)

PANEL_ASSETS = Path(__file__).parents[1] / "assets" / "panels"


def test_script_wraps_state_application_and_measures_without_height_constraints() -> None:
    html = inject_content_height_script(
        '<body><main class="wrap"></main><script>'
        "window.usageApplyState = function() {};</script></body>"
    )

    assert html.index("usageApplyStateWithDynamicHeight") > html.index(
        "window.usageApplyState = function()"
    )
    assert 'element.style.height = "auto"' in CONTENT_HEIGHT_SCRIPT
    assert 'element.style.minHeight = "0"' in CONTENT_HEIGHT_SCRIPT
    assert "wrap.getBoundingClientRect()" in CONTENT_HEIGHT_SCRIPT
    assert 'action: "content_height"' in CONTENT_HEIGHT_SCRIPT
    assert "requestAnimationFrame" in CONTENT_HEIGHT_SCRIPT
    assert "MutationObserver" in CONTENT_HEIGHT_SCRIPT
    assert "ResizeObserver" in CONTENT_HEIGHT_SCRIPT
    assert "document.fonts.ready.then(requestContentChange)" in CONTENT_HEIGHT_SCRIPT
    assert "height !== lastPostedHeight" in CONTENT_HEIGHT_SCRIPT
    assert "requestContentHeight();" in CONTENT_HEIGHT_SCRIPT
    assert "window.usageInvalidateContentHeight" in CONTENT_HEIGHT_SCRIPT
    assert "lastPostedHeight = null;" in CONTENT_HEIGHT_SCRIPT
    assert 'root.style.zoom = "normal"' not in CONTENT_HEIGHT_SCRIPT
    assert "window.getComputedStyle(root).zoom" in CONTENT_HEIGHT_SCRIPT
    assert "wrap.getBoundingClientRect().height / scale" in CONTENT_HEIGHT_SCRIPT
    assert "window.usageApplyPanelZoom" in CONTENT_HEIGHT_SCRIPT
    assert "function(scale, naturalHeight, scroll)" in CONTENT_HEIGHT_SCRIPT
    assert 'body.style.height = ""' in CONTENT_HEIGHT_SCRIPT
    assert 'String(height) + "px"' in CONTENT_HEIGHT_SCRIPT
    assert "innerHeight /" not in CONTENT_HEIGHT_SCRIPT
    # Panels draw their edges with padding on whichever layer wraps .wrap, and
    # the viewport-based panels nest an extra padded .viewport in between, so
    # the whole ancestor chain has to be released and measured — assuming a
    # fixed html/body/.wrap depth loses that layer's spacing.
    assert "parentElement" in CONTENT_HEIGHT_SCRIPT
    assert "paddingTop" in CONTENT_HEIGHT_SCRIPT
    assert "paddingBottom" in CONTENT_HEIGHT_SCRIPT
    # Measuring must release the Chromium-only height compensation before it
    # reads the natural layout, then put it back before the next paint.
    assert "var bodyHeight = body ? body.style.height" in CONTENT_HEIGHT_SCRIPT
    assert "body.style.height = bodyHeight" in CONTENT_HEIGHT_SCRIPT


def test_script_reports_the_rendered_device_pixel_ratio_with_the_height() -> None:
    # The window is sized from the reported height, so the native side needs the
    # ratio the page really renders at: on Windows it includes the "Text size"
    # setting that GetDpiForWindow leaves out.
    assert "var dpr = window.devicePixelRatio;" in CONTENT_HEIGHT_SCRIPT
    assert 'action: "content_height", height: height, dpr: dpr' in CONTENT_HEIGHT_SCRIPT
    # A ratio change alone is worth reporting again, and invalidating the
    # height must not leave a stale ratio behind.
    assert "dpr !== lastPostedDpr" in CONTENT_HEIGHT_SCRIPT
    assert "lastPostedDpr = dpr;" in CONTENT_HEIGHT_SCRIPT
    assert "lastPostedDpr = null;" in CONTENT_HEIGHT_SCRIPT


def test_a_passing_scrollbar_takes_no_width_unless_the_panel_has_to_scroll() -> None:
    # A 17px scrollbar wrapped a line in Sketchbook, which grew the window, dropped the
    # scrollbar and unwrapped the line again: the panel shook 30 times a second.
    assert "html:not([data-panel-scroll])::-webkit-scrollbar" in CONTENT_HEIGHT_SCRIPT
    assert 'root.toggleAttribute("data-panel-scroll", !!scroll)' in CONTENT_HEIGHT_SCRIPT


def test_world_cup_pitch_has_a_fixed_minimum_height() -> None:
    # The pitch spacer used to keep its current laid-out height while the panel
    # was measured. That height follows the window, so switching from a taller
    # panel kept the taller window. A fixed minimum keeps the pitch without it.
    html = (PANEL_ASSETS / "world_cup.html").read_text(encoding="utf-8")

    assert ".pitch-space { flex: 1; min-height: 333px; }" in html
    # Only a phone-width page may let it go: a height rule would collapse the pitch
    # whenever the app measures this panel in a window left short by another one.
    assert '<div class="pitch-space"></div>' in html
    for rule in html.split("@media ")[1:]:
        if ".pitch-space" in rule.split("\n    }\n", 1)[0]:
            assert rule.startswith("(max-width: 340px) {")
    assert "data-usage-height-floor" not in html
    assert "data-usage-height-floor" not in CONTENT_HEIGHT_SCRIPT


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (100, 240.0),
        (550.5, 550.5),
        (1200, 1200.0),
        (5000, 4000.0),
        (True, None),
        ("550", None),
        (math.inf, None),
    ],
)
def test_clamp_content_height(value: object, expected: float | None) -> None:
    assert clamp_content_height(value) == expected
