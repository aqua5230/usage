# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>

from __future__ import annotations

from pathlib import Path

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
