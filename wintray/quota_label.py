# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

"""A transparent quota label anchored inside the Windows taskbar."""

from __future__ import annotations

import importlib
import logging
import os
import threading
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from usage_common.prefs import _load_preferences
from wintray.taskbar_menu import request_tray_menu as request_tray_menu
from wintray.taskbar_obstacles import TaskbarObstacles
from wintray.taskbar_overlay import TaskbarOverlay, label_position

if TYPE_CHECKING:
    from PIL.Image import Image

logger = logging.getLogger(__name__)


def label_enabled() -> bool:
    return _load_preferences().get("quota_label_enabled") is True


def taskbar_text_color(used_percent: float | None, light: bool) -> tuple[int, int, int, int]:
    remaining = 100 - used_percent if used_percent is not None else 100
    if remaining <= 20:
        return (180, 25, 25, 255) if light else (255, 105, 97, 255)
    if remaining <= 50:
        return (133, 82, 0, 255) if light else (255, 196, 57, 255)
    return (32, 33, 36, 255) if light else (242, 242, 242, 255)


def _light_taskbar() -> bool:
    try:
        winreg = importlib.import_module("winreg")
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            return bool(winreg.QueryValueEx(key, "SystemUsesLightTheme")[0])
    except OSError:
        return False


# 8 pt: small enough that two rows fit the default 48 px taskbar.
LABEL_FONT_POINTS = 8
# A single service keeps the original size; only the multi-service grid shrinks.
SINGLE_LABEL_FONT_POINTS = 10
type LabelCell = tuple[str, tuple[int, int, int, int]]


def label_grid(count: int) -> tuple[int, int]:
    """(columns, rows) for one to four cells: a single line, a stack of two, or 2x2."""
    if count <= 1:
        return 1, 1
    if count == 2:
        return 1, 2
    return 2, 2


def _label_font_candidates(text: str, language: str = "en") -> tuple[str, ...]:
    names = [unicodedata.name(char, "") for char in text]
    if any(name.startswith(("HANGUL ", "HALFWIDTH HANGUL ")) for name in names):
        return ("malgun.ttf",)
    japanese_fonts = ("YuGothM.ttc", "meiryo.ttc")
    chinese_fonts = ("msjh.ttc", "msyh.ttc")
    has_kana = any(
        name.startswith(("HIRAGANA ", "KATAKANA ", "HALFWIDTH KATAKANA ")) for name in names
    )
    if any(
        name.startswith(("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-"))
        for name in names
    ):
        if language == "ja" or has_kana:
            return japanese_fonts + chinese_fonts
        return chinese_fonts + japanese_fonts
    if has_kana:
        return japanese_fonts
    return ("segoeui.ttf",)


def draw_label(
    text: str,
    color: tuple[int, int, int, int],
    scale: float = 1.0,
    *more: LabelCell,
    language: str = "en",
) -> Image:
    """Draw the label. Extra cells fill the grid column by column."""
    from PIL import Image, ImageDraw, ImageFont

    # Points scaled to physical pixels.
    font_points = LABEL_FONT_POINTS if more else SINGLE_LABEL_FONT_POINTS
    font_size = max(1, round(font_points * 96 / 72 * scale))
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont
    fonts_dir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for filename in _label_font_candidates(text + "".join(cell for cell, _ in more), language):
        try:
            font = ImageFont.truetype(str(fonts_dir / filename), font_size)
        except OSError:
            continue
        break
    else:
        font = ImageFont.load_default(size=font_size)
    cells: list[LabelCell] = [(text, color), *more]
    columns, rows = label_grid(len(cells))
    padding = round(6 * scale)
    gap = round(10 * scale)
    # One line height for every row keeps the baselines even whatever the glyphs.
    ascent, descent = font.getbbox("Ag%")[1], font.getbbox("Ag%")[3]
    line = round(descent - ascent)
    row_gap = round(2 * scale) if rows > 1 else 0
    widths = [0] * columns
    for index, (cell_text, _) in enumerate(cells):
        bounds = font.getbbox(cell_text)
        column = index // rows
        widths[column] = max(widths[column], round(bounds[2] - bounds[0]))
    content_height = line * rows + row_gap * (rows - 1)
    # Two rows trade some vertical padding to stay within the single-line height.
    v_padding = padding if rows == 1 else round(4 * scale)
    height = max(round(32 * scale), content_height + v_padding * 2)
    width = sum(widths) + gap * (columns - 1) + padding * 2
    # Alpha 1 makes the whole label clickable, like the reference WPF surface.
    image = Image.new("RGBA", (width, height), (0, 0, 0, 1))
    draw = ImageDraw.Draw(image)
    top = (height - content_height) // 2
    for index, (cell_text, cell_color) in enumerate(cells):
        column, row = divmod(index, rows)
        bounds = font.getbbox(cell_text)
        x = padding + sum(widths[:column]) + gap * column - bounds[0]
        y = top + row * (line + row_gap) - ascent
        draw.text((x, y), cell_text, font=font, fill=cell_color)
    return image


class TaskbarQuotaLabel:
    """Construct/update on the UI thread; close may be called from the tray thread."""

    _more: tuple[tuple[str, float | None], ...] = ()
    language: str = "en"

    def __init__(self, open_panel: Callable[[], None], open_menu: Callable[[], None]) -> None:
        self.forms = importlib.import_module("System.Windows.Forms")
        self.system = importlib.import_module("System")
        self.form = self.forms.Form()
        self.form.Text = "usage"
        self.form.FormBorderStyle = getattr(self.forms.FormBorderStyle, "None")
        self.form.ShowInTaskbar = False
        # No TopMost here: it makes WinForms take focus when the handle is created.
        self.form.StartPosition = self.forms.FormStartPosition.Manual
        self.form.Cursor = self.forms.Cursors.Hand
        self._open_panel = open_panel
        self._open_menu = open_menu
        self._action_lock = threading.Lock()
        self._closed = threading.Event()
        self.form.MouseClick += self._on_click
        self.tooltip = self.forms.ToolTip()
        self.native = TaskbarOverlay()
        self.hwnd = int(self.form.Handle.ToInt64())
        # Go topmost right away, without activating: when usage starts in the
        # background, Windows ignores later requests and the taskbar covers the label.
        # HWND_TOPMOST, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE
        self.native.user.SetWindowPos(self.hwnd, -1, 0, 0, 0, 0, 0x13)
        self.obstacles = TaskbarObstacles()
        self._last: tuple[object, ...] | None = None
        self._image: Image | None = None
        self._text = ""
        self._used: float | None = None
        self.timer = self.forms.Timer()
        self.timer.Interval = 500
        self.timer.Tick += self._tick
        self.timer.Start()

    def _on_click(self, _sender: Any, event: Any) -> None:
        if self._closed.is_set():
            return
        if event.Button == self.forms.MouseButtons.Right:
            try:
                self._open_menu()
            except Exception:
                logger.exception("Unable to open the menu from the taskbar label")
            return
        if event.Button != self.forms.MouseButtons.Left:
            return
        if not self._action_lock.acquire(blocking=False):
            return
        # show_panel evaluates WebView JavaScript synchronously. Its completion
        # runs on this UI thread, so waiting here would deadlock the message loop.
        threading.Thread(
            target=self._run_panel_action, name="usage-label-click", daemon=True
        ).start()

    def _run_panel_action(self) -> None:
        try:
            if not self._closed.is_set():
                self._open_panel()
        except Exception:
            logger.exception("Unable to open the panel from the taskbar label")
        finally:
            self._action_lock.release()

    def update(
        self,
        text: str,
        used_percent: float | None,
        tooltip: str,
        *more: tuple[str, float | None],
    ) -> None:
        """Show ``text``, plus up to three more ``(text, used percent)`` cells."""
        self._text, self._used, self._more = text, used_percent, more
        self.tooltip.SetToolTip(self.form, tooltip)
        self.form.Text = "usage — " + text
        self._tick()

    def _tick(self, _sender: Any = None, _event: Any = None) -> None:
        if self.form.IsDisposed or not self._text:
            return
        try:
            self._refresh()
        except Exception:
            self.native.hide(self.hwnd)
            logger.exception("Taskbar quota label refresh failed")

    def _refresh(self) -> None:
        layout = self.native.layout()
        if layout is None or not layout.visible or self.native.fullscreen(layout):
            self.obstacles.watch(None)
            self.native.hide(self.hwnd)
            return
        self.obstacles.watch(layout)
        owner, scale, occupied = self.obstacles.snapshot
        # Another taskbar or DPI makes the snapshot stale; bounds move with scale.
        if (owner, scale) != (layout.hwnd, layout.scale):
            occupied = (layout.rect,)
        # Read shell widgets on every tick, including after Explorer recreates
        # the taskbar or the user toggles News and interests.
        occupied += self.native.widget_rects(layout.hwnd)
        light = _light_taskbar()
        more = tuple((text, taskbar_text_color(used, light)) for text, used in self._more)
        signature = (
            self._text,
            taskbar_text_color(self._used, light),
            layout.scale,
            self.language,
            *more,
        )
        changed = signature != self._last
        if changed:
            self._image = draw_label(
                self._text,
                taskbar_text_color(self._used, light),
                layout.scale,
                *more,
                language=self.language,
            )
        assert self._image is not None
        position = label_position(
            layout.rect,
            layout.tray,
            layout.work,
            self._image.size,
            occupied,
            round(4 * layout.scale),
        )
        self.native.configure(self.hwnd, layout.hwnd)
        if changed:
            self.native.paint(self.hwnd, self._image, position)
            self._last = signature
        self.native.show(self.hwnd, position, self._image.size)

    def close(self) -> None:
        self._closed.set()
        if self.form.InvokeRequired:
            self.form.Invoke(self.system.Action(self.close))
            return
        self.timer.Stop()
        self.timer.Dispose()
        self.obstacles.close()
        self.tooltip.Dispose()
        if not self.form.IsDisposed:
            self.form.Close()
