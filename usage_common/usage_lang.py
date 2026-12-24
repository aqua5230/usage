# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

from __future__ import annotations

import os
import sys
from collections.abc import Mapping


def _normalize_lang(code: str | None) -> str:
    return _supported_lang(code) or "en"


def _supported_lang(code: str | None) -> str | None:
    if not code:
        return None
    normalized = code.split(".")[0].split("@")[0].strip().lower().replace("_", "-")

    if normalized in {"zh-tw", "zh-hk", "zh-hant"} or normalized.startswith(
        ("zh-tw-", "zh-hk-", "zh-hant-")
    ):
        return "zh-TW"
    if normalized in {"zh-cn", "zh-sg", "zh-hans", "zh"} or normalized.startswith(
        ("zh-cn-", "zh-hans-", "zh-sg-")
    ):
        return "zh-CN"
    if normalized == "en" or normalized.startswith("en-"):
        return "en"
    if normalized == "ja" or normalized.startswith("ja-"):
        return "ja"
    if normalized == "ko" or normalized.startswith("ko-"):
        return "ko"
    return None


# Languages the UI ships; "auto" (no saved choice) follows the system.
LANGUAGE_CHOICES: tuple[str, ...] = ("zh-TW", "zh-CN", "en", "ja", "ko")
LANGUAGE_PREF_KEY = "language"


def saved_lang() -> str | None:
    """Return the language picked in the menu, or None when it follows the system."""
    from usage_common.prefs import _load_preferences

    value = _load_preferences().get(LANGUAGE_PREF_KEY)
    return value if isinstance(value, str) and value in LANGUAGE_CHOICES else None


def save_lang(code: str | None) -> None:
    """Persist the menu choice; None or an unknown code goes back to following the system."""
    from usage_common.prefs import PREFERENCES_LOCK, _load_preferences, _save_preferences

    with PREFERENCES_LOCK:
        prefs = _load_preferences()
        if code in LANGUAGE_CHOICES:
            prefs[LANGUAGE_PREF_KEY] = code
        else:
            prefs.pop(LANGUAGE_PREF_KEY, None)
        _save_preferences(prefs)


def _detect_macos_lang() -> str:
    try:
        from Foundation import NSLocale

        for code in NSLocale.preferredLanguages():
            if (language := _supported_lang(str(code))) is not None:
                return language
        locale = NSLocale.currentLocale()
        identifier_attr = getattr(locale, "localeIdentifier", None)
        identifier = identifier_attr() if callable(identifier_attr) else identifier_attr
        return _normalize_lang(str(identifier) if identifier is not None else None)
    except Exception:
        return "en"
    return "en"


def _detect_windows_lang() -> str:
    try:
        import ctypes
        import locale

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return "en"
        lang_id = int(windll.kernel32.GetUserDefaultUILanguage())
        return _normalize_lang(locale.windows_locale.get(lang_id))
    except Exception:
        return "en"


def _env_lang(source: Mapping[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = source.get(key, "").strip()
        # "C" / "POSIX" name no language; py2app launchers export LANG=C.UTF-8, which
        # must not mask the menu choice or the system language.
        if value and value.split(".")[0].upper() not in {"C", "POSIX"}:
            return _normalize_lang(value)
    return None


def language_override(env: Mapping[str, str] | None = None) -> str | None:
    """Return the language forced by USAGE_LANG or the legacy TT_LANG."""
    return _env_lang(os.environ if env is None else env, ("USAGE_LANG", "TT_LANG"))


def detect_lang(env: Mapping[str, str] | None = None) -> str:
    """Pick the UI language: USAGE_LANG, then the menu choice, then LANG, then the system."""
    source = os.environ if env is None else env
    explicit = language_override(source)
    if explicit is not None:
        return explicit
    if env is None:
        chosen = saved_lang()
        if chosen is not None:
            return chosen
    # Windows 上的 LANG 多半是 Git Bash / MSYS 帶進來的，不代表使用者的系統語言。
    if sys.platform != "win32":
        from_locale = _env_lang(source, ("LANG",))
        if from_locale is not None:
            return from_locale
    if env is None:
        if sys.platform == "win32":
            return _detect_windows_lang()
        return _detect_macos_lang()
    return "en"
