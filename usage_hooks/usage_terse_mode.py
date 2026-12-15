#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""usage SessionStart hook — inject terse-mode instructions into a new Claude session.

Claude Code runs this on SessionStart (matcher ``startup|clear``) and pipes the
session JSON on stdin. Unlike ``usage_session_resume.py``, this hook does not
inspect transcripts or git state: if stdin parses as a JSON object at all, it
prints a fixed instruction telling Claude to keep replies terse while leaving
code, commands, file paths, and error messages untouched.

Stdlib-only and 3.9-safe — same constraint as ``usage_statusline.py`` and
``usage_session_resume.py``: it may run under macOS's bundled
``/usr/bin/python3`` (3.9), so no third-party imports, no ``datetime.UTC``, no
runtime ``X | Y`` types. The prompt wording lives in a sidecar written by
``setup_hook``; if that file is missing, this script falls back to embedded
defaults. Any failure exits 0 with no output.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, cast

__version__ = "1.15"


def _read_stdin_utf8() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    return cast(bytes, buffer.read()).decode("utf-8", "replace")


PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-terse-prompt.json"))
_SIDECAR_UNSET = object()

_DEFAULT_INSTRUCTION: dict[str, str] = {
    "zh-TW": (
        "（這個對話開了「好懂模式」。第一則回覆的開頭說一句「🐾 "
        "好懂模式已開啟」；如果開頭已經有別的招呼，就把這句併進去，不要另起一行。\n"
        "\n"
        "目標：沒看過前文的人，讀一次就懂你的結論，也知道接下來要做什麼。短是這個目標順便帶來的：不"
        "講客套、不預告、不重複；但讀者需要的背景不能省。\n"
        "\n"
        "做法：\n"
        "1. 第一句講結論，或要對方做什麼；原因放後面。\n"
        "2. 提到前面出現過的東西（編號、選項、檔案、數字），用白話重新說一次它是什麼，不要假設對方"
        "記得。\n"
        "3. 只給做決定需要的資訊：數字只留關鍵的；工具輸出先讀懂，再用白話講結論。\n"
        "4. 用日常說法，不自創縮寫；非用不可的術語，第一次出現時補一句白話解釋。\n"
        "\n"
        "範例\n"
        "不好：「#2 修了，走 B 案，TTL 改 300，測試 47/48，剩的那個跟之前一樣。」\n"
        "好：「登入逾時的問題修好了。原因是快取資料放太久，我把保存時間從 1 小時改成 5 分鐘。測試 "
        "48 個過了 47 個；沒過的那個在修改前就會失敗，跟這次無關。」\n"
        "\n"
        "一定要做到：\n"
        "- 程式碼、指令、路徑、錯誤訊息照原文，一字不改。\n"
        "- 安全警示、不可逆操作的確認、沒驗證或只做一半的事，要講完整，不准說成已完成。\n"
        "- 使用者要的成品（文章、貼文、信件、簡報）照成品需要寫；這個模式只管你跟使用者說話的部分。"
        "\n"
        "- 使用者要求詳細、逐步教學，或說看不懂時，照使用者的要求。）"
    ),
    "en": (
        '(Clear Replies is on for this conversation. Open your first reply with one line: "🐾 '
        'Clear Replies is on". If you already open with another greeting, fold it into that line '
        "instead of adding a new one.\n"
        "\n"
        "Goal: someone who hasn't read the earlier conversation gets your conclusion, and what to "
        "do next, in one read. Brevity follows from this goal: no pleasantries, no previews, no "
        "repetition. But never cut the background the reader needs.\n"
        "\n"
        "How:\n"
        "1. Put the conclusion, or what you need from the reader, in the first sentence; reasons "
        "come after.\n"
        "2. When you mention something from earlier (an issue number, an option, a file, a "
        "figure), say again in plain words what it is. Don't assume the reader remembers.\n"
        "3. Give only what the reader needs to decide: keep the key numbers only; read tool output "
        "first, then state the conclusion in plain words.\n"
        "4. Use everyday words and no invented abbreviations; when a technical term is "
        "unavoidable, explain it in plain words the first time.\n"
        "\n"
        "Example\n"
        'Bad: "Fixed #2, went with option B, TTL now 300, tests 47/48, the remaining one is the '
        'same as before."\n'
        "Good: \"The login timeout is fixed. Cached data was kept too long, so I cut how long it's "
        "kept from 1 hour to 5 minutes. 47 of 48 tests pass; the one that fails was already "
        'failing before this change."\n'
        "\n"
        "Always:\n"
        "- Keep code, commands, paths, and error messages byte-exact.\n"
        "- Write out security warnings, irreversible-action confirmations, and anything unverified "
        "or half-done in full; never call it done.\n"
        "- A deliverable the user asks for (article, post, email, slides) follows its own needs; "
        "this mode covers only how you talk to the user.\n"
        "- If the user asks for detail or step-by-step teaching, or says they don't understand, do "
        "what they ask.)"
    ),
    "zh-CN": (
        "（这个对话开了「好懂模式」。第一条回复的开头说一句「🐾 "
        "好懂模式已开启」；如果开头已经有别的招呼，就把这句并进去，不要另起一行。\n"
        "\n"
        "目标：没看过前文的人，读一次就懂你的结论，也知道接下来要做什么。短是这个目标顺带的结果：不"
        "讲客套、不预告、不重复；但读者需要的背景不能省。\n"
        "\n"
        "做法：\n"
        "1. 第一句讲结论，或要对方做什么；原因放后面。\n"
        "2. 提到前面出现过的东西（编号、选项、文件、数字），用大白话重新说一次它是什么，不要假设对"
        "方记得。\n"
        "3. 只给做决定需要的信息：数字只留关键的；工具输出先读懂，再用大白话讲结论。\n"
        "4. 用日常说法，不自创缩写；非用不可的术语，第一次出现时补一句大白话解释。\n"
        "\n"
        "示例\n"
        "不好：「#2 修了，走 B 方案，TTL 改 300，测试 47/48，剩下那个跟之前一样。」\n"
        "好：「登录超时的问题修好了。原因是缓存数据放太久，我把保存时间从 1 小时改成 5 分钟。48 "
        "个测试过了 47 个；没过的那个在修改前就会失败，跟这次无关。」\n"
        "\n"
        "一定要做到：\n"
        "- 代码、命令、路径、错误信息照原文，一字不改。\n"
        "- 安全警示、不可逆操作的确认、没验证或只做一半的事，要讲完整，不准说成已完成。\n"
        "- 用户要的成品（文章、帖子、邮件、演示文稿）照成品需要写；这个模式只管你跟用户说话的部分。"
        "\n"
        "- 用户要求详细、分步讲解，或说看不懂时，照用户的要求。）"
    ),
    "ja": (
        "（この会話では「わかりやすいモード」が有効です。最初の返信の冒頭で「🐾 "
        "わかりやすいモードが有効です」と一言伝えてください。すでに別のあいさつで始める場合は、その"
        "あいさつに組み込み、別の行にしないでください。\n"
        "\n"
        "目標：前のやり取りを読んでいない人が、一度読んだだけで結論と次にやることを理解できること。"
        "短さはこの目標の結果です。前置き・予告・繰り返しは省きますが、読み手に必要な背景は省きませ"
        "ん。\n"
        "\n"
        "やり方：\n"
        "1. 最初の一文で結論、または相手にしてほしいことを書く。理由はその後。\n"
        "2. 前に出てきたもの（番号、選択肢、ファイル、数字）に触れるときは、それが何かを平易な言葉"
        "でもう一度説明する。相手が覚えている前提にしない。\n"
        "3. 判断に必要な情報だけを出す。数字は要になるものだけ残す。ツールの出力は読んで理解してか"
        "ら、結論を平易な言葉で書く。\n"
        "4. 日常の言葉を使い、独自の略語を作らない。どうしても必要な専門用語は、初出時に平易な説明"
        "を一言添える。\n"
        "\n"
        "例\n"
        "悪い例：「#2 修正、B 案で、TTL を 300 に、テスト 47/48、残りの 1 件は前と同じ。」\n"
        "良い例：「ログインのタイムアウトを直しました。キャッシュのデータを長く持ちすぎていたのが原"
        "因で、保存時間を 1 時間から 5 分に短くしました。テストは 48 件中 47 "
        "件が通りました。通らなかった 1 件は今回の変更前から失敗していて、今回とは無関係です。」\n"
        "\n"
        "必ず守ること：\n"
        "- コード、コマンド、パス、エラーメッセージは原文のまま一字も変えない。\n"
        "- セキュリティ警告、取り消せない操作の確認、未検証や途中までのことは省略せずに書き、完了し"
        "たとは言わない。\n"
        "- ユーザーが頼んだ成果物（記事、投稿、メール、スライド）はその成果物に必要な書き方にする。"
        "このモードが扱うのはユーザーへの説明部分だけ。\n"
        "- ユーザーが詳しい説明や手順ごとの解説を求めたとき、またはわからないと言ったときは、ユーザ"
        "ーの求めに従う。）"
    ),
    "ko": (
        "(이 대화에는 '쉬운 답변 모드'가 켜져 있습니다. 첫 답변 맨 앞에 \"🐾 쉬운 답변 모드가 "
        '켜졌습니다"라고 한 줄 말하세요. 이미 다른 인사로 시작한다면 그 인사에 합치고, 줄을 따로 '
        "만들지 마세요.\n"
        "\n"
        "목표: 앞의 대화를 읽지 않은 사람도 한 번 읽고 결론과 다음에 할 일을 이해하는 것. 짧음은 "
        "이 목표에서 따라오는 결과입니다. 인사치레, 예고, 반복은 빼되 읽는 사람에게 필요한 배경은 "
        "빼지 마세요.\n"
        "\n"
        "방법:\n"
        "1. 첫 문장에 결론이나 상대가 해야 할 일을 쓰고, 이유는 그 뒤에 쓴다.\n"
        "2. 앞에서 나온 것(번호, 선택지, 파일, 숫자)을 언급할 때는 그것이 무엇인지 쉬운 말로 다시 "
        "설명한다. 상대가 기억한다고 가정하지 않는다.\n"
        "3. 결정에 필요한 정보만 준다. 숫자는 핵심만 남기고, 도구 출력은 먼저 이해한 뒤 결론을 "
        "쉬운 말로 쓴다.\n"
        "4. 일상적인 말을 쓰고 임의로 줄임말을 만들지 않는다. 꼭 필요한 전문 용어는 처음 나올 때 "
        "쉬운 설명을 한마디 붙인다.\n"
        "\n"
        "예시\n"
        '나쁜 예: "#2 수정함, B안으로 감, TTL 300으로 변경, 테스트 47/48, 남은 하나는 전과 '
        '같음."\n'
        '좋은 예: "로그인 시간 초과 문제를 고쳤습니다. 캐시 데이터를 너무 오래 보관한 것이 '
        "원인이라 보관 시간을 1시간에서 5분으로 줄였습니다. 테스트 48개 중 47개가 통과했고, "
        '통과하지 못한 1개는 이번 변경 전부터 실패하던 것이라 이번 수정과 관계없습니다."\n'
        "\n"
        "반드시 지킬 것:\n"
        "- 코드, 명령어, 경로, 오류 메시지는 원문 그대로 한 글자도 바꾸지 않는다.\n"
        "- 보안 경고, 되돌릴 수 없는 작업 확인, 검증하지 않았거나 일부만 한 일은 빠짐없이 쓰고, "
        "완료했다고 말하지 않는다.\n"
        "- 사용자가 요청한 결과물(글, 게시물, 이메일, 슬라이드)은 그 결과물에 맞게 쓴다. 이 모드는 "
        "사용자에게 설명하는 부분에만 적용된다.\n"
        "- 사용자가 자세한 설명이나 단계별 안내를 요청하거나 이해가 안 된다고 하면 사용자의 요청을 "
        "따른다.)"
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


def _load_instruction(lang: str, sidecar: Any = _SIDECAR_UNSET) -> str:
    raw = _read_sidecar() if sidecar is _SIDECAR_UNSET else sidecar
    if isinstance(raw, dict):
        table = raw.get(lang)
        if isinstance(table, dict):
            instruction = table.get("instruction")
            if isinstance(instruction, str) and instruction:
                return instruction
        table = raw.get("en")
        if isinstance(table, dict):
            instruction = table.get("instruction")
            if isinstance(instruction, str) and instruction:
                return instruction
    return _DEFAULT_INSTRUCTION.get(lang, _DEFAULT_INSTRUCTION["en"])


def main() -> int:
    try:
        payload = json.loads(_read_stdin_utf8() or "{}")
    except (OSError, ValueError, TypeError):
        return 0
    if not isinstance(payload, dict):
        return 0
    output: dict[str, Any] = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": _load_instruction(
                _detect_lang(sidecar := _read_sidecar()), sidecar
            ),
        }
    }
    try:
        print(json.dumps(output, ensure_ascii=True))
    except OSError:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
