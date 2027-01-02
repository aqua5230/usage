# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import cast

import pytest

from usage_common import prefs
from wintray import app as wintray
from wintray import login_item
from wintray import menu as wintray_menu
from wintray.prefs import (
    load_panel_background,
    load_tray_value_mode,
    save_panel_background,
    save_tray_value_mode,
)


@pytest.fixture(autouse=True)
def _isolated_prefs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")


@pytest.mark.parametrize(
    ("used", "left_text", "used_text"),
    [
        (None, "--", "--"),
        (0.0, "100", "0"),
        (60.0, "40", "60"),
        (95.0, "5", "95"),
        (99.7, "0", "99"),
        (150.0, "0", "100"),
    ],
)
def test_used_mode_flips_the_number_but_keeps_the_color(
    used: float | None, left_text: str, used_text: str
) -> None:
    left = wintray.tray_icon_style(used, "left")
    shown_used = wintray.tray_icon_style(used, "used")
    assert left[0] == left_text
    assert shown_used[0] == used_text
    assert shown_used[1] == left[1]


def test_default_mode_is_left() -> None:
    assert load_tray_value_mode() == "left"
    assert wintray.tray_icon_style(30.0) == wintray.tray_icon_style(30.0, "left")


def test_mode_round_trips_and_rejects_junk() -> None:
    assert save_tray_value_mode("used") is True
    assert load_tray_value_mode() == "used"
    assert save_tray_value_mode("sideways") is False
    assert save_tray_value_mode(None) is False
    assert load_tray_value_mode() == "used"
    assert save_tray_value_mode("left") is True
    assert load_tray_value_mode() == "left"


def test_menu_offers_both_modes_on_both_surfaces() -> None:
    tray_taskbar = next(
        entry
        for entry in wintray_menu.windows_menu_model()
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_taskbar_menu"
    )
    group = next(
        entry
        for entry in tray_taskbar.children
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_value_menu"
    )
    values = [
        child.argument_value
        for child in group.children
        if isinstance(child, wintray_menu.MenuCommand)
    ]
    assert values == ["left", "used"]
    for surface in (wintray_menu.PANEL, wintray_menu.TRAY):
        assert group in wintray_menu.entries_for_surface((group,), surface)


def test_panel_message_switches_mode_and_redraws() -> None:
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    controller._last_tray_percent = 42.0
    controller.handle_panel_message(json.dumps({"action": "set_tray_value_mode", "mode": "used"}))
    assert controller.tray_value_mode == "used"
    assert load_tray_value_mode() == "used"
    controller.handle_panel_message(json.dumps({"action": "set_tray_value_mode", "mode": "bad"}))
    assert controller.tray_value_mode == "used"


@pytest.mark.parametrize("action_fails", [False, True])
def test_panel_menu_click_sends_used_mode_through_shim(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, action_fails: bool
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js required to run the panel shim")

    monkeypatch.setattr(login_item, "is_enabled", lambda: False)
    controller = wintray._WindowsTrayController(mock=True, interval=60)
    menu = controller.handle_panel_message('{"action":"open_menu"}')
    assert menu is not None
    tray_taskbar = next(item for item in menu if item.get("i18nKey") == "tray_taskbar_menu")
    group = next(
        item
        for item in cast(list[dict[str, object]], tray_taskbar["children"])
        if item.get("i18nKey") == "tray_value_menu"
    )

    shim = wintray.JS_SHIM.split("<script>", 1)[1].split("</script>", 1)[0]
    script = """
function element() {
  return {
    children: [], listeners: {}, attributes: {}, _text: '',
    get textContent() { return this._text; },
    set textContent(value) { this._text = value; this.children = []; },
    appendChild(child) { child.parentNode = this; this.children.push(child); },
    addEventListener(type, callback) { this.listeners[type] = callback; },
    querySelector(selector) {
      if (selector && selector.startsWith('.')) {
        const cls = selector.slice(1);
        return this.children.find(
          (child) => (child.className || '').split(/\\s+/).includes(cls)
        ) || null;
      }
      return this.children[0];
    },
    querySelectorAll(selector) {
      const cls = selector.slice(1);
      return this.children.filter(
        (child) => (child.className || '').split(/\\s+/).includes(cls)
      );
    },
    setAttribute(name, value) { this.attributes[name] = value; },
    remove() {}
  };
}
const document = element();
document.body = element();
document.createElement = element;
const window = { pywebview: { api: { postMessage(message) {
  if (JSON.parse(message).action === 'open_menu') return [quotaGroup];
  if (actionFails) return Promise.reject(new Error('action failed'));
  console.log(message);
} } } };
window.top = window;
"""
    click = """
async function chooseUsed() {
  document.listeners.click({
    target: { closest: () => true },
    preventDefault() {},
    stopImmediatePropagation() {}
  });
  await Promise.resolve();
  const menu = document.body.children[0].children[0];
  menu.children[0].listeners.click();
  // The submenu replaces the menu: back row, separator, then its items.
  menu.children[3].listeners.click();
  if (menu.children[2].attributes['aria-checked'] !== 'false') {
    throw new Error('expected previous radio item unchecked immediately');
  }
  if (menu.children[3].attributes['aria-checked'] !== 'true') {
    throw new Error('expected clicked radio item checked immediately');
  }
  if (!actionFails) return;
  await new Promise((resolve) => setTimeout(resolve, 0));
  // A failed action re-renders from Python, so the optimistic tick is undone.
  if (menu.children[2].attributes['aria-checked'] !== 'true') {
    throw new Error('expected saved radio item checked again after failure');
  }
  if (menu.children[3].attributes['aria-checked'] !== 'false') {
    throw new Error('expected optimistic tick undone after failure');
  }
}
chooseUsed().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    script_path = tmp_path / "panel_menu.cjs"
    script_path.write_text(
        f"const quotaGroup = {json.dumps(group)};\n"
        f"const actionFails = {json.dumps(action_fails)};\n{script}{shim}{click}",
        encoding="utf-8",
    )
    result = subprocess.run(
        [node, str(script_path)], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    message = result.stdout.strip()
    if action_fails:
        assert message == ""
        return
    assert json.loads(message) == {"action": "set_tray_value_mode", "mode": "used"}
    controller.handle_panel_message(message)
    assert load_tray_value_mode() == "used"


def test_panel_background_is_remembered_for_that_panel_only() -> None:
    save_panel_background("basketball", "#240d19")
    assert load_panel_background("basketball") == "#240d19"
    assert load_panel_background("classic") is None
    save_panel_background("basketball", None)
    assert load_panel_background("basketball") == "#240d19"
    # pywebview parses this value while creating the window, so a bad one must not reach it.
    save_panel_background("basketball", "red")
    assert load_panel_background("basketball") is None
