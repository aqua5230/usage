#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""usage UserPromptSubmit hook — re-inject a terse-mode reminder on each user message.

Claude Code runs this every time the user submits a prompt and pipes the session
JSON on stdin. ``usage_terse_mode.py`` only fires once at SessionStart; over a long
conversation the terse style drifts back to verbose. This hook appends a one-line
bracketed nudge — not a request the model must answer — so terseness holds across
turns. Code, commands, paths, and error messages are explicitly left byte-exact.

Stdlib-only and 3.9-safe — same constraint as ``usage_statusline.py`` and
``usage_terse_mode.py``: it may run under macOS's bundled ``/usr/bin/python3``
(3.9), so no third-party imports, no ``datetime.UTC``, no runtime ``X | Y``
types. The reminder wording lives in the same sidecar written by ``setup_hook``
(``~/.claude/usage-terse-prompt.json``, the ``reminder`` field per language); if
that file or field is missing, this script falls back to embedded defaults. Any
failure exits 0 with no output.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, cast

__version__ = "1.6"


def _read_stdin_utf8() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    return cast(bytes, buffer.read()).decode("utf-8", "replace")


PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-terse-prompt.json"))
_SIDECAR_UNSET = object()

_DEFAULT_REMINDER: dict[str, str] = {
    "zh-TW": (
        "[好懂模式：先講結論；提到前面講過的東西，重新說它是什麼；只給做決定需要的資訊；程式碼和錯"
        "誤訊息照原文；風險和沒驗證的事講清楚；使用者要詳細時照使用者。]"
    ),
    "en": (
        "[Clear Replies: conclusion first; when you mention something from earlier, say again what "
        "it is; give only what's needed to decide; code and error messages stay byte-exact; spell "
        "out risks and anything unverified; if the user wants detail, follow them.]"
    ),
    "zh-CN": (
        "[好懂模式：先讲结论；提到前面讲过的东西，重新说它是什么；只给做决定需要的信息；代码和错误"
        "信息照原文；风险和没验证的事讲清楚；用户要详细时照用户的要求。]"
    ),
    "ja": (
        "[わかりやすいモード：結論から書く；前に出てきたものは何かをもう一度説明する；判断に必要な"
        "情報だけ出す；コードとエラーメッセージは原文のまま；リスクと未検証のことははっきり書く；ユ"
        "ーザーが詳しさを求めたらそれに従う。]"
    ),
    "ko": (
        "[쉬운 답변 모드: 결론부터; 앞에서 나온 것은 무엇인지 다시 설명; 결정에 필요한 정보만; "
        "코드와 오류 메시지는 원문 그대로; 위험과 검증하지 않은 일은 분명히; 사용자가 자세히 "
        "원하면 그에 따름.]"
    ),
}


def _windows_system_lang() -> str:
    if os.name != "nt":
        return ""
    try:
        import ctypes
        import locale as _locale

        windll = getattr(ctypes, "windll", None)
        if windll is None:
            return ""
        lang_id = int(windll.kernel32.GetUserDefaultUILanguage())
        return _locale.windows_locale.get(lang_id, "") or ""
    except Exception:
        return ""


def _read_sidecar() -> Any:
    try:
        return json.loads(PROMPT_SIDECAR.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def _detect_lang(sidecar: Any = _SIDECAR_UNSET) -> str:
    # Same order as the app: USAGE_LANG, menu choice (sidecar "lang"), LANG,
    # sidecar "system_lang", then Windows system language.
    for key in ("USAGE_LANG", "TT_LANG"):
        value = os.environ.get(key, "").strip()
        if value:
            return _normalize_lang(value)
    raw = _read_sidecar() if sidecar is _SIDECAR_UNSET else sidecar
    if isinstance(raw, dict):
        lang = raw.get("lang")
        if isinstance(lang, str) and lang:
            return _normalize_lang(lang)
    # Windows 上的 LANG 多半是 Git Bash / MSYS 帶進來的，不代表使用者的系統語言。
    # "C" / "POSIX" name no language.
    value = "" if sys.platform == "win32" else os.environ.get("LANG", "").strip()
    if value and value.split(".")[0].upper() not in {"C", "POSIX"}:
        return _normalize_lang(value)
    if isinstance(raw, dict):
        system_lang = raw.get("system_lang")
        if isinstance(system_lang, str) and system_lang:
            return _normalize_lang(system_lang)
    return _normalize_lang(_windows_system_lang())


def _normalize_lang(code: str) -> str:
    normalized = code.split(".")[0].split("@")[0].strip().lower().replace("_", "-")
    if normalized in {"zh-tw", "zh-hk", "zh-hant"} or normalized.startswith(
        ("zh-tw-", "zh-hk-", "zh-hant-")
    ):
        return "zh-TW"
    if normalized in {"zh-cn", "zh-sg", "zh-hans", "zh"} or normalized.startswith(
        ("zh-cn-", "zh-hans-", "zh-sg-")
    ):
        return "zh-CN"
    if normalized == "ja" or normalized.startswith("ja-"):
        return "ja"
    if normalized == "ko" or normalized.startswith("ko-"):
        return "ko"
    return "en"


def _load_reminder(lang: str, sidecar: Any = _SIDECAR_UNSET) -> str:
    raw = _read_sidecar() if sidecar is _SIDECAR_UNSET else sidecar
    if isinstance(raw, dict):
        table = raw.get(lang)
        if isinstance(table, dict):
            reminder = table.get("reminder")
            if isinstance(reminder, str) and reminder:
                return reminder
        table = raw.get("en")
        if isinstance(table, dict):
            reminder = table.get("reminder")
            if isinstance(reminder, str) and reminder:
                return reminder
    return _DEFAULT_REMINDER.get(lang, _DEFAULT_REMINDER["en"])


def main() -> int:
    try:
        payload = json.loads(_read_stdin_utf8() or "{}")
    except (OSError, ValueError, TypeError):
        return 0
    if not isinstance(payload, dict):
        return 0
    output: dict[str, Any] = {
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": _load_reminder(_detect_lang(sidecar := _read_sidecar()), sidecar),
        }
    }
    try:
        print(json.dumps(output, ensure_ascii=True))
    except OSError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
