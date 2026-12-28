# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""Menu rows that act on a click without closing the menu.

AppKit always closes a menu when a standard row is clicked. A row with its own view
gets the click instead, so the view has to draw the row and run the action itself.
"""

from __future__ import annotations

from typing import Any

import objc
from AppKit import (
    NSAccessibilityCheckBoxRole,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSFontWeightBold,
    NSForegroundColorAttributeName,
    NSInsetRect,
    NSMakePoint,
    NSMakeRect,
    NSView,
    NSViewWidthSizable,
    NSVisualEffectMaterialSelection,
    NSVisualEffectStateActive,
    NSVisualEffectView,
)
from Foundation import NSString

ROW_HEIGHT = 24.0
TEXT_X = 29.0
CHECK_X = 13.0
RIGHT_PADDING = 47.0
HIGHLIGHT_INSET = 5.0
HIGHLIGHT_RADIUS = 8.0
CHOOSE_KEYS = (36, 49, 76)  # Return, Space, keypad Enter


def _choose(item: Any) -> None:
    if item is None or not item.isEnabled():
        return
    item.target().performSelector_withObject_(item.action(), item)
    for row in item.menu().itemArray():
        if row.view() is not None:
            row.view().setNeedsDisplay_(True)


class _RowText(NSView):  # type: ignore[misc]
    def drawRect_(self, _rect: Any) -> None:
        item = self.enclosingMenuItem()
        if item is None:
            return
        highlighted = item.isHighlighted()
        color = NSColor.selectedMenuItemTextColor() if highlighted else NSColor.labelColor()
        font = NSFont.menuFontOfSize_(0)
        bold = NSFont.systemFontOfSize_weight_(font.pointSize(), NSFontWeightBold)
        for text, x, face in (
            (item.title(), TEXT_X, font),
            ("✓" if item.state() else "", CHECK_X, bold),
        ):
            attributes = {NSFontAttributeName: face, NSForegroundColorAttributeName: color}
            label = NSString.stringWithString_(text)
            y = (self.bounds().size.height - label.sizeWithAttributes_(attributes).height) / 2
            label.drawAtPoint_withAttributes_(NSMakePoint(x, y), attributes)


class StickyItemView(NSView):  # type: ignore[misc]
    def initWithFrame_(self, frame: Any) -> Any:
        self = objc.super(StickyItemView, self).initWithFrame_(frame)
        if self is None:
            return None
        bounds = self.bounds()
        # The same material AppKit puts behind a highlighted standard row.
        highlight = NSVisualEffectView.alloc().initWithFrame_(
            NSInsetRect(bounds, HIGHLIGHT_INSET, 0)
        )
        highlight.setMaterial_(NSVisualEffectMaterialSelection)
        highlight.setState_(NSVisualEffectStateActive)
        highlight.setEmphasized_(True)
        highlight.setWantsLayer_(True)
        highlight.layer().setCornerRadius_(HIGHLIGHT_RADIUS)
        highlight.setHidden_(True)
        for view in (highlight, _RowText.alloc().initWithFrame_(bounds)):
            view.setAutoresizingMask_(NSViewWidthSizable)
            self.addSubview_(view)
        return self

    def viewWillDraw(self) -> None:
        item = self.enclosingMenuItem()
        highlight, text = self.subviews()
        highlight.setHidden_(item is None or not item.isHighlighted())
        text.setNeedsDisplay_(True)
        objc.super(StickyItemView, self).viewWillDraw()

    def hitTest_(self, point: Any) -> Any:
        return self if objc.super(StickyItemView, self).hitTest_(point) is not None else None

    def acceptsFirstResponder(self) -> bool:
        return True

    def keyDown_(self, event: Any) -> None:
        if event.keyCode() in CHOOSE_KEYS and self.enclosingMenuItem().isHighlighted():
            _choose(self.enclosingMenuItem())
        else:
            objc.super(StickyItemView, self).keyDown_(event)

    def mouseUp_(self, _event: Any) -> None:
        _choose(self.enclosingMenuItem())

    def isAccessibilityElement(self) -> bool:
        return True

    def accessibilityRole(self) -> Any:
        return NSAccessibilityCheckBoxRole

    def accessibilityLabel(self) -> Any:
        return self.enclosingMenuItem().title()

    def accessibilityValue(self) -> Any:
        return self.enclosingMenuItem().state()

    def accessibilityPerformPress(self) -> bool:
        _choose(self.enclosingMenuItem())
        return True


def keep_menu_open(item: Any) -> None:
    title = NSString.stringWithString_(item.title())
    width = title.sizeWithAttributes_({NSFontAttributeName: NSFont.menuFontOfSize_(0)}).width
    view = StickyItemView.alloc().initWithFrame_(
        NSMakeRect(0, 0, TEXT_X + width + RIGHT_PADDING, ROW_HEIGHT)
    )
    view.setAutoresizingMask_(NSViewWidthSizable)
    item.setView_(view)
