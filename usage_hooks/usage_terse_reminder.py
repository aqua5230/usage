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
The hook skips Claude print mode to avoid adding a reminder to machine-read replies.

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

__version__ = "1.8"


def _read_stdin_utf8() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    return cast(bytes, buffer.read()).decode("utf-8", "replace")


PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-terse-prompt.json"))
_SIDECAR_UNSET = object()

_DEFAULT_REMINDER: dict[str, str] = {
    "zh-TW": (
        "[好懂模式：直接寫成對方說「看不懂」後你會重寫的版本；先講結論、幾句白話；細節對方問了再"
        "說；程式碼和錯誤訊息照原文；風險和沒驗證的事講清楚。]"
    ),
    "en": (
        "[Clear Replies: write the version you'd rewrite to if the user said \"I don't get it\""
        "; conclusion first, a few plain sentences; details only when asked; code and error mes"
        "sages stay byte-exact; spell out risks and anything unverified.]"
    ),
    "zh-CN": (
        "[好懂模式：直接写成对方说「看不懂」后你会重写的版本；先讲结论、几句大白话；细节对方问了"
        "再说；代码和错误信息照原文；风险和没验证的事讲清楚。]"
    ),
    "ja": (
        "[わかりやすいモード：相手に「わからない」と言われたら書き直すはずの版を最初から書く；結"
        "論から、平易な数文で；細部は聞かれてから；コードとエラーメッセージは原文のまま；リスク"
        "と未検証のことははっきり書く。]"
    ),
    "ko": (
        "[쉬운 답변 모드: 상대가 '이해가 안 돼요'라고 하면 다시 쓸 답을 처음부터 쓴다; 결론부터"
        ", 쉬운 말 몇 문장; 세부 사항은 물어볼 때; 코드와 오류 메시지는 원문 그대로; 위험과 검증"
        "하지 않은 일은 분명히.]"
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
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli":
        return 0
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
