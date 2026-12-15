# SPDX-License-Identifier: AGPL-3.0-only

from __future__ import annotations

import os
from pathlib import Path

import pytest

from menubar import prefs as menubar_prefs
from usage_common import prefs


def test_quota_notification_thresholds_default() -> None:
    assert menubar_prefs._quota_notification_thresholds({}) == [90.0]


def test_quota_notification_thresholds_filters_invalid_values() -> None:
    prefs = {"quota_notification_thresholds": [95, 0, 120, "x", 50.5]}

    assert menubar_prefs._quota_notification_thresholds(prefs) == [95.0, 50.5]


@pytest.mark.parametrize(
    "preferences, enabled",
    [
        ({"window_keeper": True}, True),
        ({"agy_window_keeper": True}, True),
        ({}, False),
    ],
)
def test_window_keeper_enabled_uses_a_combined_migration_gate(
    preferences: dict[str, bool], enabled: bool
) -> None:
    assert menubar_prefs._window_keeper_enabled(preferences) is enabled
    assert menubar_prefs._agy_window_keeper_enabled(preferences) is enabled


def test_quota_card_order_validates_preferences() -> None:
    assert menubar_prefs._quota_card_order({"quota_card_order": ["agy", "claude", "codex"]}) == (
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    )
    invalid_values = (
        None,
        "agy",
        ["agy", "claude", "claude"],
        ["agy", "claude", "unknown"],
    )
    for value in invalid_values:
        assert menubar_prefs._quota_card_order({"quota_card_order": value}) == (
            "claude",
            "codex",
            "agy",
            "grok",
            "muse",
        )


def test_quota_card_order_pads_missing_cards_after_upgrade() -> None:
    # Simulates a preference saved before a new quota card existed: the
    # user's existing order is kept and the newcomer is appended, not wiped.
    assert menubar_prefs._quota_card_order({"quota_card_order": ["agy", "claude"]}) == (
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    )


def test_save_quota_card_order_ignores_invalid_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)

    assert menubar_prefs._save_quota_card_order(["agy", "claude", "codex"]) is True
    assert prefs._load_preferences()["quota_card_order"] == [
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    ]
    assert menubar_prefs._save_quota_card_order(["agy", "claude", "claude"]) is False
    assert prefs._load_preferences()["quota_card_order"] == [
        "agy",
        "claude",
        "codex",
        "grok",
        "muse",
    ]


def test_panel_flavor_round_trip(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)

    assert menubar_prefs._panel_flavor() == "mocha"
    assert menubar_prefs._save_panel_flavor("latte") is True
    assert menubar_prefs._panel_flavor() == "latte"
    assert prefs._load_preferences()["panel_flavor"] == "latte"


def test_agy_quota_group_round_trip_and_invalid_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)

    assert menubar_prefs._agy_quota_group() == "gemini"
    assert menubar_prefs._save_agy_quota_group("claude_gpt") is True
    assert menubar_prefs._agy_quota_group() == "claude_gpt"
    assert prefs._load_preferences()["agy_quota_group"] == "claude_gpt"
    assert menubar_prefs._save_agy_quota_group("argon") is True
    assert menubar_prefs._agy_quota_group() == "argon"
    assert prefs._load_preferences()["agy_quota_group"] == "argon"
    for invalid in ("Claude", "claude_gpt ", None, 1, ["gemini"]):
        assert menubar_prefs._save_agy_quota_group(invalid) is False
    assert menubar_prefs._agy_quota_group() == "argon"


@pytest.mark.parametrize("flavor", ["latte ", "LATTE", 123, None, ["mocha"]])
def test_save_panel_flavor_rejects_invalid_values(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, flavor: object
) -> None:
    preferences_file = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", preferences_file)

    assert menubar_prefs._save_panel_flavor(flavor) is False
    assert preferences_file.exists() is False
    assert menubar_prefs._panel_flavor() == "mocha"


def test_save_preferences_retries_a_replace_windows_refuses(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    target = tmp_path / "prefs.json"
    real_replace = os.replace
    refusals = [PermissionError(13, "Access is denied")] * 2

    def replace(source: str, destination: Path) -> None:
        if refusals:
            raise refusals.pop()
        real_replace(source, destination)

    monkeypatch.setattr("usage_common.prefs.sys.platform", "win32")
    monkeypatch.setattr("usage_common.prefs.os.replace", replace)
    monkeypatch.setattr("usage_common.prefs.time.sleep", lambda _seconds: None)

    prefs._save_preferences({"panel_flavor": "latte"}, target)

    assert prefs._load_preferences(target) == {"panel_flavor": "latte"}
    assert list(tmp_path.iterdir()) == [target]
