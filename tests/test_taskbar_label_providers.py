# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from menubar import state as menubar_state
from usage_common import prefs
from wintray import app
from wintray import label_providers as lp
from wintray import menu as wintray_menu
from wintray.quota_label import LABEL_FONT_POINTS, label_grid


@pytest.fixture(autouse=True)
def _isolated_prefs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", tmp_path / "usage-preferences.json")


def _row(percent: float | None, title: str = "5h") -> menubar_state.QuotaRowState:
    return menubar_state.QuotaRowState(
        title=title, percent=percent, percent_text="", reset_text="", color=(0, 0, 0)
    )


def _state() -> menubar_state.PopoverState:
    state = app._WindowsTrayController(mock=True, interval=60).latest_state
    return replace(
        state,
        claude_session=_row(30),
        claude_weekly=_row(10),
        codex_session=_row(60),
        codex_weekly=_row(20),
        agy_session=_row(None),
        agy_weekly=_row(5),
        grok_weekly=_row(90),
        muse_session=_row(0),
        muse_weekly=_row(0),
    )


def test_default_selection_follows_tray_display_source() -> None:
    assert lp.load_label_providers("claude") == ("claude",)
    assert lp.load_label_providers("codex") == ("codex",)


def test_toggle_keeps_between_one_and_four_in_display_order() -> None:
    assert lp.toggle_label_provider("claude", "claude") is False  # last one stays
    for provider in ("grok", "codex", "agy"):
        assert lp.toggle_label_provider(provider, "claude") is True
    assert lp.load_label_providers("claude") == ("claude", "codex", "agy", "grok")
    assert lp.toggle_label_provider("muse", "claude") is False  # a fifth is refused
    assert lp.toggle_label_provider("codex", "claude") is True
    assert lp.load_label_providers("claude") == ("claude", "agy", "grok")
    assert lp.toggle_label_provider("openai", "claude") is False
    assert lp.toggle_label_provider(None, "claude") is False


def test_corrupt_saved_selection_falls_back() -> None:
    prefs._save_preferences({lp.PREFERENCE_KEY: ["nope", 3]})
    assert lp.load_label_providers("codex") == ("codex",)
    prefs._save_preferences({lp.PREFERENCE_KEY: "claude"})
    assert lp.load_label_providers("claude") == ("claude",)


def test_each_service_reads_its_own_quota() -> None:
    state = _state()
    assert lp.provider_percent(state, "claude") == 30
    assert lp.provider_percent(state, "codex") == 60
    assert lp.provider_percent(state, "agy") == 5  # no session window: weekly
    assert lp.provider_percent(state, "grok") == 90  # weekly only
    assert lp.provider_percent(state, "muse") == 0


def test_codex_with_a_titled_empty_session_stays_unknown() -> None:
    state = replace(_state(), codex_session=_row(None, title="5h"))
    assert lp.provider_percent(state, "codex") is None


@pytest.mark.parametrize(("count", "grid"), [(1, (1, 1)), (2, (1, 2)), (3, (2, 2)), (4, (2, 2))])
def test_label_grid(count: int, grid: tuple[int, int]) -> None:
    assert label_grid(count) == grid


def test_font_is_eighty_percent_of_the_old_ten_points() -> None:
    assert LABEL_FONT_POINTS == 8


def test_grid_label_is_two_columns_and_fits_the_taskbar() -> None:
    pytest.importorskip("PIL", reason="Pillow is a Windows-only extra")
    from wintray.quota_label import draw_label

    white = (255, 255, 255, 255)
    single = draw_label("Claude Code: 40% left", white)
    stacked = draw_label("Claude Code: 40% left", white, 1.0, ("Codex: 92% left", white))
    grid = draw_label(
        "Claude Code: 40% left",
        white,
        1.0,
        ("Codex: 92% left", white),
        ("Grok: 10% left", white),
        ("Muse: 100% left", white),
    )
    # Two rows still fit the default 32 px label height at 100% scale.
    assert single.size[1] == stacked.size[1] == grid.size[1] == 32
    assert stacked.size[0] < single.size[0]
    assert grid.size[0] > single.size[0]


def test_controller_sends_one_cell_per_selected_service(monkeypatch: pytest.MonkeyPatch) -> None:
    updates: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        app,
        "TaskbarQuotaLabel",
        lambda _panel, _menu: SimpleNamespace(update=lambda *args: updates.append(args)),
    )
    prefs._save_preferences(
        {"quota_label_enabled": True, lp.PREFERENCE_KEY: ["claude", "codex", "grok"]}
    )
    controller = app._WindowsTrayController(mock=True, interval=60)
    controller.language = "en"
    controller.latest_state = _state()
    controller._update_quota_label_on_ui_thread()
    text, used, _tooltip, *more = updates[-1]
    assert (text, used) == ("Claude Code: 70% left", 30)
    assert more == [("Codex: 40% left", 60), ("Grok: 10% left", 90)]


def test_panel_message_toggles_a_service() -> None:
    controller = app._WindowsTrayController(mock=True, interval=60)
    controller.handle_panel_message({"action": "toggle_label_provider", "provider": "grok"})
    assert lp.load_label_providers(controller.tray_provider) == ("claude", "grok")


def test_hidden_poll_is_fast_for_a_second_selected_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("wintray.app.time.time", lambda: 1000.0)
    prefs._save_preferences({"quota_label_enabled": True, lp.PREFERENCE_KEY: ["claude", "codex"]})
    controller = app._WindowsTrayController(mock=True, interval=60)
    controller.tray_provider = "claude"
    state = _state()
    controller.latest_state = replace(
        state, codex_weekly=replace(state.codex_weekly, percent=100, resets_at=11500.0)
    )

    assert controller._poll_fast()
    assert lp.toggle_label_provider("codex", "claude")
    assert not controller._poll_fast()


def test_menu_lists_every_service_as_checkboxes() -> None:
    tray_taskbar = next(
        entry
        for entry in wintray_menu.windows_menu_model(())
        if isinstance(entry, wintray_menu.MenuGroup) and entry.i18n_key == "tray_taskbar_menu"
    )
    group = next(
        entry
        for entry in tray_taskbar.children
        if isinstance(entry, wintray_menu.MenuGroup)
        and entry.i18n_key == "quota_label_providers_menu"
    )
    assert len(group.children) == len(lp.LABEL_PROVIDERS) + 1
    hint = group.children[-1]
    assert isinstance(hint, wintray_menu.MenuCommand)
    assert hint.i18n_key == "quota_label_providers_hint"
    assert hint.hint and not hint.enabled and hint.action == ""
    commands = [c for c in group.children[:-1] if isinstance(c, wintray_menu.MenuCommand)]
    assert [c.argument_value for c in commands] == list(lp.LABEL_PROVIDERS)
    assert all(not c.radio and c.action == "toggle_label_provider" for c in commands)
