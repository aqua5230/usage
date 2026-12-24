# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from usage_common import prefs, usage_lang


@pytest.fixture(autouse=True)
def _isolated_prefs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "usage-preferences.json"
    monkeypatch.setattr(prefs, "PREFERENCES_FILE", path)
    for key in ("USAGE_LANG", "TT_LANG", "LANG"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(usage_lang, "_detect_macos_lang", lambda: "ko")
    monkeypatch.setattr(usage_lang, "_detect_windows_lang", lambda: "ko")
    return path


def test_follows_system_without_saved_choice() -> None:
    assert usage_lang.saved_lang() is None
    assert usage_lang.detect_lang() == "ko"


def test_saved_choice_beats_system() -> None:
    usage_lang.save_lang("ja")
    assert usage_lang.saved_lang() == "ja"
    assert usage_lang.detect_lang() == "ja"


def test_env_var_beats_saved_choice(monkeypatch: pytest.MonkeyPatch) -> None:
    usage_lang.save_lang("ja")
    monkeypatch.setenv("USAGE_LANG", "en")
    assert usage_lang.detect_lang() == "en"


def test_auto_clears_choice_and_keeps_other_prefs() -> None:
    saved = prefs._load_preferences()
    saved["hide_claude_section"] = True
    prefs._save_preferences(saved)
    usage_lang.save_lang("zh-CN")
    usage_lang.save_lang(None)
    assert usage_lang.saved_lang() is None
    assert prefs._load_preferences() == {"hide_claude_section": True}


def test_windows_preference_read_retries_permission_error(
    monkeypatch: pytest.MonkeyPatch, _isolated_prefs: Path
) -> None:
    original = {"hide_claude_section": True, "tray_value_mode": "used"}
    prefs._save_preferences(original)
    sleeps: list[float] = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(prefs, "time", SimpleNamespace(sleep=sleeps.append))
    read_text = type(_isolated_prefs).read_text
    attempts = 0

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        nonlocal attempts
        if path == _isolated_prefs:
            attempts += 1
            if attempts == 1:
                raise PermissionError("preferences are being replaced")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(type(_isolated_prefs), "read_text", read)
    usage_lang.save_lang("ja")

    assert sleeps == [0.01]
    assert prefs._load_preferences() == {**original, "language": "ja"}


def test_preferences_survive_a_file_that_stays_locked(
    monkeypatch: pytest.MonkeyPatch, _isolated_prefs: Path
) -> None:
    original = {"hide_claude_section": True, "tray_value_mode": "used"}
    prefs._save_preferences(original)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(prefs, "time", SimpleNamespace(sleep=lambda _seconds: None))
    read_text = type(_isolated_prefs).read_text
    locked = True

    def read(path: Path, *args: Any, **kwargs: Any) -> str:
        if locked and path == _isolated_prefs:
            raise PermissionError("preferences are in use")
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(type(_isolated_prefs), "read_text", read)
    usage_lang.save_lang("ja")
    locked = False
    assert prefs._load_preferences() == original

    usage_lang.save_lang("ja")
    assert prefs._load_preferences() == {**original, "language": "ja"}


def test_preference_writers_preserve_each_others_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from wintray import prefs as tray_prefs

    load_preferences = prefs._load_preferences
    language_read = threading.Event()
    tray_saved = threading.Event()

    def load_language_preferences() -> dict[str, Any]:
        snapshot = load_preferences()
        language_read.set()
        # Without the shared lock the tray write can finish while this snapshot is stale.
        tray_saved.wait(0.2)
        return snapshot

    def save_tray_mode() -> None:
        tray_prefs.save_tray_value_mode("used")
        tray_saved.set()

    monkeypatch.setattr(prefs, "_load_preferences", load_language_preferences)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for _ in range(5):
            prefs._save_preferences({"hide_claude_section": True})
            language_read.clear()
            tray_saved.clear()
            language = pool.submit(usage_lang.save_lang, "ja")
            assert language_read.wait(5)
            tray = pool.submit(save_tray_mode)
            language.result(timeout=5)
            tray.result(timeout=5)
            assert load_preferences() == {
                "hide_claude_section": True,
                "language": "ja",
                "tray_value_mode": "used",
            }


def test_unknown_saved_value_is_ignored() -> None:
    prefs._save_preferences({"language": "xx"})
    assert usage_lang.saved_lang() is None
    assert usage_lang.detect_lang() == "ko"


@pytest.mark.parametrize("code", ["zh-Hant-TW", "zh-Hans-CN", "ja-JP", "ko-KR", "en-TW"])
def test_system_codes_with_region_normalize(code: str) -> None:
    assert usage_lang._normalize_lang(code) in usage_lang.LANGUAGE_CHOICES


def test_posix_locale_does_not_mask_choice_or_system(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.platform", "darwin")
    monkeypatch.setenv("LANG", "C.UTF-8")
    assert usage_lang.detect_lang() == "ko"
    usage_lang.save_lang("zh-TW")
    assert usage_lang.detect_lang() == "zh-TW"


def test_saved_choice_beats_real_lang_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    usage_lang.save_lang("ja")
    assert usage_lang.detect_lang() == "ja"
