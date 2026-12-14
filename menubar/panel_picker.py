# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

# mypy: disable-error-code="import-untyped,misc"
from __future__ import annotations

import json
from typing import Any, cast

import objc
from AppKit import (
    NSEvent,
    NSEventMaskLeftMouseDown,
    NSEventMaskRightMouseDown,
    NSMakeRect,
    NSScreen,
    NSViewHeightSizable,
    NSViewWidthSizable,
    NSVisualEffectMaterialMenu,
    NSVisualEffectStateActive,
    NSVisualEffectView,
    NSWindowAbove,
)
from Foundation import NSObject
from Quartz import CGColorGetConstantColor, kCGColorClear

from panels.dynamic_height import clamp_content_height
from panels.gallery import PICKER_WIDTH, handle_gallery_message, picker_data, picker_frame
from panels.panel_window import PanelWindow
from panels.web_panel import ErrorPanelView, HTMLPanel, WebPanelView

INITIAL_HEIGHT = 360.0


class PickerWindow(PanelWindow):
    picker_view = objc.ivar()

    def cancelOperation_(self, sender: Any) -> None:
        self.dismiss()

    def resignKeyWindow(self) -> None:
        objc.super(PickerWindow, self).resignKeyWindow()
        self.dismiss()

    @objc.python_method  # type: ignore[untyped-decorator]
    def dismiss(self) -> None:
        if self.picker_view is not None:
            self.picker_view.request_close()

    @objc.python_method  # type: ignore[untyped-decorator]
    def set_picker_view(self, view: PickerWebView) -> None:
        background = NSVisualEffectView.alloc().initWithFrame_(view.frame())
        background.setMaterial_(NSVisualEffectMaterialMenu)
        background.setState_(NSVisualEffectStateActive)
        view.layer().setBackgroundColor_(CGColorGetConstantColor(kCGColorClear))
        view.setAutoresizingMask_(int(NSViewWidthSizable) | int(NSViewHeightSizable))
        background.addSubview_(view)
        self.setRoundedContentView_(background)
        self.picker_view = view


class PickerWebView(WebPanelView):
    def acceptsFirstMouse_(self, event: Any) -> bool:
        return True

    def webView_didFinishNavigation_(self, web_view: Any, navigation: Any) -> None:
        objc.super(PickerWebView, self).webView_didFinishNavigation_(web_view, navigation)
        if self.delegate_ref is not None:
            self.delegate_ref.update()

    @objc.python_method  # type: ignore[untyped-decorator]
    def handle_script_message(self, raw: str) -> None:
        if self.delegate_ref is not None:
            self.delegate_ref.handle_message(raw, self)

    @objc.python_method  # type: ignore[untyped-decorator]
    def request_close(self) -> None:
        def completed(handled: Any, _error: Any) -> None:
            if not handled and self.delegate_ref is not None:
                self.delegate_ref.close()

        self.evaluateJavaScript_completionHandler_("window.usagePickerClose?.()", completed)

    def teardown(self) -> None:
        objc.super(PickerWebView, self).teardown()
        NSObject.cancelPreviousPerformRequestsWithTarget_(self)
        self.stopLoading()


class PickerPanel(HTMLPanel):
    web_view_class = PickerWebView
    window_drag = False


class PanelPicker:
    def __init__(self, app: Any) -> None:
        self.app = app

    @property
    def language(self) -> str:
        return str(self.app.language)

    def open(self) -> None:
        panel = PickerPanel(
            "picker",
            "gallery_title",
            "picker.html",
            width=PICKER_WIDTH,
            height=INITIAL_HEIGHT,
            claude_card_height=0,
            codex_card_height=0,
            dynamic_height=False,
        )
        view = panel.build_view(self)
        if isinstance(view, ErrorPanelView):
            return
        self.view = cast(PickerWebView, view)
        self.window = PickerWindow.alloc().initWithContentRect_(view.frame())
        self.window.setMovable_(False)
        self.window.setMovableByWindowBackground_(False)
        self.window.set_picker_view(view)
        self.height = INITIAL_HEIGHT
        self.attached = False
        self.click_monitor = None
        self.app.gallery_state.show(None)
        self.often, _ = self.app.gallery_state.usage(self.app.active_panel.id)
        self.app.panel_picker = self
        self.reposition()

    def bring_forward(self) -> None:
        if self.attached:
            self.window.makeKeyAndOrderFront_(None)

    def close(self, *, restore_panel: bool = True) -> None:
        if self.app.panel_picker is not self:
            return
        self.app.panel_picker = None
        parent = self.app.popover
        had_focus = self.window.isKeyWindow()
        self.window.picker_view = None
        if self.click_monitor is not None:
            NSEvent.removeMonitor_(self.click_monitor)
            self.click_monitor = None
        if self.attached:
            parent.removeChildWindow_(self.window)
        self.view.teardown()
        self.window.close()
        if restore_panel and parent.isVisible():
            self.app.gallery_state.show(self.app.active_panel.id)
            if had_focus:
                parent.makeKeyAndOrderFront_(None)

    def reposition(self) -> None:
        parent = self.app.popover
        screen = parent.screen() or NSScreen.mainScreen()
        if screen is None:
            return
        frame = picker_frame(
            _frame_values(parent.frame()), _frame_values(screen.visibleFrame()), self.height
        )
        if frame != _frame_values(self.window.frame()):
            self.window.setFrame_display_(NSMakeRect(*frame), True)

    def update(self) -> None:
        if not self.view._ready:
            return
        data = picker_data(
            self.app.gallery_state,
            self.app.active_panel.id,
            self.language,
            often=self.often,
        )
        self.send(f"window.usagePickerInit?.({json.dumps(data, ensure_ascii=False)})")

    def send(self, script: str) -> None:
        self.view.evaluateJavaScript_completionHandler_(script, None)

    def handle_message(self, raw: str, view: PickerWebView) -> None:
        if self.app.panel_picker is not self or view is not self.view:
            return
        try:
            message = json.loads(raw)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        action = message.get("action")
        if action == "content_height":
            height = clamp_content_height(message.get("height"))
            if height is not None:
                self.height = height
                self.reposition()
                if not self.attached:
                    # Show the window after the first layout so it opens at its measured height.
                    self.app.popover.addChildWindow_ordered_(self.window, NSWindowAbove)
                    self.attached = True
                    self.bring_forward()
                    self.window.makeFirstResponder_(self.view)
                    # Clicks in other apps don't always take key status from this panel.
                    self.click_monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                        NSEventMaskLeftMouseDown | NSEventMaskRightMouseDown,
                        lambda _event: self.window.dismiss(),
                    )
        elif action in ("gallery_apply", "gallery_close"):
            handle_gallery_message(
                message,
                self.app.gallery_state,
                send=self.send,
                update=self.update,
                apply=self.app._set_active_panel_id,
                close=self.close,
            )


def _frame_values(frame: Any) -> tuple[float, float, float, float]:
    return frame.origin.x, frame.origin.y, frame.size.width, frame.size.height


def open_picker(app: Any, sender: Any) -> None:
    if not app._panel_window_is_visible():
        app.togglePopover_(sender)
    if app.panel_picker is None:
        PanelPicker(app).open()
    else:
        app.panel_picker.bring_forward()


def close_picker(app: Any) -> None:
    if (picker := getattr(app, "panel_picker", None)) is not None:
        picker.close(restore_panel=False)


def reposition_picker(app: Any) -> None:
    if (picker := getattr(app, "panel_picker", None)) is not None:
        picker.reposition()


def update_picker(app: Any) -> None:
    if (picker := getattr(app, "panel_picker", None)) is not None:
        picker.update()


def panel_changed(app: Any) -> None:
    picker = app.panel_picker
    visible = app._panel_window_is_visible()
    app.gallery_state.show(app.active_panel.id if visible and picker is None else None)
    if picker is not None:
        picker.update()
