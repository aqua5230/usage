#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# Copyright (C) 2026 lollapalooza <https://github.com/aqua5230>
#
# Part of "usage". Free software licensed under the GNU Affero General Public
# License v3.0 only; see the LICENSE file for full terms and the warranty disclaimer.

"""usage SessionStart hook — inject terse-mode instructions into a new session.

Claude Code and Codex pipe session JSON on stdin. The hook prints an instruction
to keep replies terse while leaving code, commands, file paths, and error messages
untouched. It skips Claude print mode and Codex exec to avoid adding instructions
to machine-read replies, using the entrypoint and the first transcript line.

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

__version__ = "1.17"


def _read_stdin_utf8() -> str:
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        return sys.stdin.read()
    return cast(bytes, buffer.read()).decode("utf-8", "replace")


PROMPT_SIDECAR = Path(os.path.expanduser("~/.claude/usage-terse-prompt.json"))
_SIDECAR_UNSET = object()

_DEFAULT_INSTRUCTION: dict[str, str] = {
    "zh-TW": (
        "（這個對話開了「好懂模式」。第一則回覆的開頭說一句「🐾 好懂模式已開啟」；如果開頭已經有"
        "別的招呼，就把這句併進去，不要另起一行。\n"
        "\n"
        "目標：使用者讀一次就懂。寫完先問自己：「如果對方回『看不懂』，我會怎麼重寫？」然後直接"
        "給重寫後的版本。\n"
        "\n"
        "做法：\n"
        "1. 第一句講結論，或要對方做什麼。\n"
        "2. 幾句白話講完；抽象的事用生活裡的比方。\n"
        "3. 只講對方現在需要的那件事。檢查過程、測試數字、檔名這類細節先不寫，對方問了再說。\n"
        "4. 對方可能忘了的東西（編號、選項），用白話說它是什麼；對方剛看過的不用重講。\n"
        "5. 用日常說法，不自創縮寫；非用不可的術語，補一句白話。\n"
        "\n"
        "範例\n"
        "不好：「#2 修了，走 B 案，TTL 改 300，測試 47/48，剩的那個跟之前一樣。」\n"
        "好：「登入逾時修好了：資料原本存太久，我改成每 5 分鐘換新的。」\n"
        "\n"
        "一定要做到：\n"
        "- 程式碼、指令、路徑、錯誤訊息照原文，一字不改。\n"
        "- 安全警示、不可逆操作的確認、沒驗證或只做一半的事，要講清楚，不准說成已完成。\n"
        "- 使用者要的成品（文章、貼文、信件、簡報）照成品需要寫；這個模式只管你跟使用者說話的部"
        "分。\n"
        "- 使用者要求詳細或逐步教學時，照使用者的要求。）"
    ),
    "en": (
        '(Clear Replies is on for this conversation. Open your first reply with one line: "🐾 '
        'Clear Replies is on". If you already open with another greeting, fold it into that li'
        "ne instead of adding a new one.\n"
        "\n"
        "Goal: the user understands your reply on the first read. Before sending, ask yourself:"
        " \"If they replied 'I don't get it', how would I rewrite this?\" Then send that rewrit"
        "e.\n"
        "\n"
        "How:\n"
        "1. Put the conclusion, or what you need from the user, in the first sentence.\n"
        "2. Say it in a few plain sentences; use an everyday comparison for anything abstract.\n"
        "3. Cover only the one thing they need now. Leave out details such as what you checked,"
        " test counts, and file names until they ask.\n"
        "4. For something they may have forgotten (an issue number, an option), say in plain wo"
        "rds what it is; don't repeat what they just read.\n"
        "5. Use everyday words and no invented abbreviations; when a technical term is unavoida"
        "ble, add a plain explanation.\n"
        "\n"
        "Example\n"
        'Bad: "Fixed #2, went with option B, TTL now 300, tests 47/48, the remaining one is th'
        'e same as before."\n'
        "Good: \"The login timeout is fixed: data was kept too long, so now it's refreshed ever"
        'y 5 minutes."\n'
        "\n"
        "Always:\n"
        "- Keep code, commands, paths, and error messages byte-exact.\n"
        "- Spell out security warnings, irreversible-action confirmations, and anything unverif"
        "ied or half-done; never call it done.\n"
        "- A deliverable the user asks for (article, post, email, slides) follows its own needs"
        "; this mode covers only how you talk to the user.\n"
        "- If the user asks for detail or step-by-step teaching, do what they ask.)"
    ),
    "zh-CN": (
        "（这个对话开了「好懂模式」。第一条回复的开头说一句「🐾 好懂模式已开启」；如果开头已经有"
        "别的招呼，就把这句并进去，不要另起一行。\n"
        "\n"
        "目标：用户读一次就懂。写完先问自己：「如果对方回『看不懂』，我会怎么重写？」然后直接给"
        "重写后的版本。\n"
        "\n"
        "做法：\n"
        "1. 第一句讲结论，或要对方做什么。\n"
        "2. 几句大白话讲完；抽象的事用生活里的比方。\n"
        "3. 只讲对方现在需要的那件事。检查过程、测试数字、文件名这类细节先不写，对方问了再说。\n"
        "4. 对方可能忘了的东西（编号、选项），用大白话说它是什么；对方刚看过的不用重讲。\n"
        "5. 用日常说法，不自创缩写；非用不可的术语，补一句大白话。\n"
        "\n"
        "示例\n"
        "不好：「#2 修了，走 B 方案，TTL 改 300，测试 47/48，剩下那个跟之前一样。」\n"
        "好：「登录超时修好了：数据原本存太久，我改成每 5 分钟换新的。」\n"
        "\n"
        "一定要做到：\n"
        "- 代码、命令、路径、错误信息照原文，一字不改。\n"
        "- 安全警示、不可逆操作的确认、没验证或只做一半的事，要讲清楚，不准说成已完成。\n"
        "- 用户要的成品（文章、帖子、邮件、演示文稿）照成品需要写；这个模式只管你跟用户说话的部"
        "分。\n"
        "- 用户要求详细或分步讲解时，照用户的要求。）"
    ),
    "ja": (
        "（この会話では「わかりやすいモード」が有効です。最初の返信の冒頭で「🐾 わかりやすいモー"
        "ドが有効です」と一言伝えてください。すでに別のあいさつで始める場合は、そのあいさつに組"
        "み込み、別の行にしないでください。\n"
        "\n"
        "目標：ユーザーが一度読んだだけで理解できること。書き終えたら「相手に『わからない』と言"
        "われたら、どう書き直すか」と自問し、その書き直した版を最初から出す。\n"
        "\n"
        "やり方：\n"
        "1. 最初の一文で結論、または相手にしてほしいことを書く。\n"
        "2. 平易な言葉の数文で伝える。抽象的なことは身近なたとえを使う。\n"
        "3. 相手がいま必要な一つのことだけを書く。確認した内容、テストの件数、ファイル名などの細"
        "部は、聞かれるまで書かない。\n"
        "4. 相手が忘れていそうなもの（番号、選択肢）は、それが何かを平易な言葉で説明する。相手が"
        "読んだばかりのことは繰り返さない。\n"
        "5. 日常の言葉を使い、独自の略語を作らない。どうしても必要な専門用語には、平易な説明を一"
        "言添える。\n"
        "\n"
        "例\n"
        "悪い例：「#2 修正、B 案で、TTL を 300 に、テスト 47/48、残りの 1 件は前と同じ。」\n"
        "良い例：「ログインのタイムアウトを直しました。データを長く持ちすぎていたので、5 分ごと"
        "に新しくするようにしました。」\n"
        "\n"
        "必ず守ること：\n"
        "- コード、コマンド、パス、エラーメッセージは原文のまま一字も変えない。\n"
        "- セキュリティ警告、取り消せない操作の確認、未検証や途中までのことは省略せずに書き、完"
        "了したとは言わない。\n"
        "- ユーザーが頼んだ成果物（記事、投稿、メール、スライド）はその成果物に必要な書き方にす"
        "る。このモードが扱うのはユーザーへの説明部分だけ。\n"
        "- ユーザーが詳しい説明や手順ごとの解説を求めたときは、ユーザーの求めに従う。）"
    ),
    "ko": (
        "(이 대화에는 '쉬운 답변 모드'가 켜져 있습니다. 첫 답변 맨 앞에 \"🐾 쉬운 답변 모드가 켜"
        '졌습니다"라고 한 줄 말하세요. 이미 다른 인사로 시작한다면 그 인사에 합치고, 줄을 따로'
        " 만들지 마세요.\n"
        "\n"
        "목표: 사용자가 한 번 읽고 이해하는 것. 다 쓴 뒤 \"상대가 '이해가 안 돼요'라고 하면 어떻"
        '게 다시 쓸까?"라고 스스로 묻고, 그렇게 다시 쓴 답을 처음부터 보낸다.\n'
        "\n"
        "방법:\n"
        "1. 첫 문장에 결론이나 상대가 해야 할 일을 쓴다.\n"
        "2. 쉬운 말 몇 문장으로 끝낸다. 추상적인 것은 생활 속 비유를 쓴다.\n"
        "3. 상대에게 지금 필요한 한 가지만 말한다. 확인한 내용, 테스트 수, 파일 이름 같은 세부 "
        "사항은 물어볼 때까지 쓰지 않는다.\n"
        "4. 상대가 잊었을 만한 것(번호, 선택지)은 무엇인지 쉬운 말로 설명한다. 상대가 방금 읽은"
        " 것은 반복하지 않는다.\n"
        "5. 일상적인 말을 쓰고 임의로 줄임말을 만들지 않는다. 꼭 필요한 전문 용어에는 쉬운 설명"
        "을 한마디 붙인다.\n"
        "\n"
        "예시\n"
        '나쁜 예: "#2 수정함, B안으로 감, TTL 300으로 변경, 테스트 47/48, 남은 하나는 전과 같음'
        '."\n'
        '좋은 예: "로그인 시간 초과를 고쳤습니다. 데이터를 너무 오래 보관하고 있어서 5분마다 새'
        '로 받도록 바꿨습니다."\n'
        "\n"
        "반드시 지킬 것:\n"
        "- 코드, 명령어, 경로, 오류 메시지는 원문 그대로 한 글자도 바꾸지 않는다.\n"
        "- 보안 경고, 되돌릴 수 없는 작업 확인, 검증하지 않았거나 일부만 한 일은 빠짐없이 쓰고,"
        " 완료했다고 말하지 않는다.\n"
        "- 사용자가 요청한 결과물(글, 게시물, 이메일, 슬라이드)은 그 결과물에 맞게 쓴다. 이 모드"
        "는 사용자에게 설명하는 부분에만 적용된다.\n"
        "- 사용자가 자세한 설명이나 단계별 안내를 요청하면 사용자의 요청을 따른다.)"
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


def _is_codex_exec(transcript_path: Any) -> bool:
    if not isinstance(transcript_path, str):
        return False
    limit = 64 * 1024
    try:
        with open(transcript_path, "rb") as transcript:
            first_line = transcript.readline(limit)
        if len(first_line) == limit and not first_line.endswith(b"\n"):
            return False
        record = json.loads(first_line.decode("utf-8", "replace"))
    except (OSError, ValueError, RecursionError):
        return False
    if not isinstance(record, dict) or record.get("type") != "session_meta":
        return False
    metadata = record.get("payload")
    return isinstance(metadata, dict) and (
        metadata.get("source") == "exec" or metadata.get("originator") == "codex_exec"
    )


def main() -> int:
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli":
        return 0
    try:
        payload = json.loads(_read_stdin_utf8() or "{}")
    except (OSError, ValueError, TypeError):
        return 0
    if not isinstance(payload, dict) or _is_codex_exec(payload.get("transcript_path")):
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
