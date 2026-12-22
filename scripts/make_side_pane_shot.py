#!/usr/bin/env python3

"""畫出 README 用的 Claude Code 側邊面板截圖（docs/side-pane.en.png、docs/side-pane.png）。

畫面取自面板程式本身：把 claude_pane/usage-dash 複製到暫存資料夾，塞進下面寫死的示範資料，
用 `claude plugin test` 讓它畫一次、印出元件樹，再排成等寬字網頁截圖。面板改版後重跑就會更新。
示範資料是假的，不含任何真實對話；全程不呼叫模型。

用法：uv run --with playwright python scripts/make_side_pane_shot.py [輸出目錄]
"""

from __future__ import annotations

import html
import json
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

_REPO_ROOT = Path(__file__).resolve().parent.parent
PANE_DIR = _REPO_ROOT / "claude_pane" / "usage-dash"
# 裸寫 claude 可能被使用者的 shell 包裝攔下，優先用安裝位置。
CLAUDE = Path.home() / ".local" / "bin" / "claude"
LANGUAGE_SUFFIXES = {"en": ".en", "zh-TW": ""}
COLUMNS = 62
MARKER = "SIDE_PANE_SHOT:"

# 每個對話：專案、標題、最新回覆。
TEXTS = {
    "en": {
        "s1": ("shop", "Add a coupon field", "Added the field. Running the checkout tests now."),
        "s2": ("blog", "Fix the RSS feed", "Delete the old feed.xml?"),
        "s3": ("notes", "Tidy up meeting notes", "Done. 12 notes are now sorted by month."),
        "r1": "Write checkout tests",
        "r2": "Look up the coupon API",
        "a1": "Find where prices are set",
    },
    "zh-TW": {
        "s1": ("shop", "結帳頁加優惠碼欄位", "欄位加好了，正在跑結帳測試。"),
        "s2": ("blog", "修好 RSS 訂閱", "可以刪舊的 feed.xml 嗎？"),
        "s3": ("notes", "整理會議筆記", "完成，12 篇筆記已照月份排好。"),
        "r1": "寫結帳測試",
        "r2": "查優惠碼 API 文件",
        "a1": "找出價格在哪裡設定",
    },
}

TEST = """import { mock, test } from 'claude-code/testing'
import { parseQuota } from './quota'
const now = 1000000000
const { columns, text } = __SHOT__
test('shot', async ($, on) => {
  mock.clock(on, { now })
  on('session.id', () => ({ value: 's1' }))
  // 多 30 秒：倒數只取整數分鐘，剛好整分會少顯示一分鐘。
  const left = (d, h, m) => ((d * 24 + h) * 60 + m) * 60 + 30
  const session = (id, rest) => ({ id, pid: 1, source: text[id][0], title: text[id][1], preview: text[id][2], ...rest })
  const values = {
    quotas: parseQuota(JSON.stringify({ agents: {
      'claude-code': { available: true, five_hour: { used_percent: 84, resets_in_seconds: left(0, 1, 42) }, seven_day: { used_percent: 31, resets_in_seconds: left(5, 16, 0) } },
      codex: { available: true, five_hour: { used_percent: 63, resets_in_seconds: left(0, 1, 55) }, seven_day: { used_percent: 27, resets_in_seconds: left(5, 5, 0) } },
      antigravity: { available: true, five_hour: { used_percent: 12, resets_in_seconds: left(0, 2, 21) }, seven_day: { used_percent: 45, resets_in_seconds: left(2, 9, 0) } },
    } })),
    updated: now - 15000, quotaError: '', sessionError: '', pendingToasts: [], bgTasks: [],
    collapsed: { quota: false, sessions: false, runs: false }, more: false, moreRuns: false,
    sessions: [
      session('s1', { status: 'busy', mtimeMs: now, contextPercent: 18 }),
      session('s2', { status: 'waiting', mtimeMs: now - 20000, waitingFor: 'input needed', contextPercent: 9, cacheUntil: now + 280000 }),
      session('s3', { status: 'idle', mtimeMs: now - 78000, contextPercent: 6, cacheUntil: now + 222000 }),
    ],
    runs: [
      { id: 'r1', agent: 'codex', label: text.r1, start: now - 192000, end: null, status: 'running' },
      { id: 'r2', agent: 'agy', label: text.r2, start: now - 170000, end: now - 60000, status: 'completed' },
    ],
    agents: [{ id: 'a1', type: 'Explore', description: text.a1, status: 'running' }],
  }
  on('state.get', ($, e) => ({ value: { value: values[e.key], version: 0 } }))
  const ui = await $.ui.mount({ plugin: 'usage-dash', surface: 'terminal', component: 'Pane', requestId: 'usage-dash', props: { title: 'Usage', isFocused: true, bodyColumns: columns, placement: 'dock', scroll: { offset: 0, bodyRows: 60 }, view: {} } })
  console.log('__MARKER__' + JSON.stringify(await ui.drawn()))
})
"""  # noqa: E501

STYLE = """
body { margin: 0; background: #1f1f1f; }
#pane { display: inline-block; padding: 10px 14px; background: #1f1f1f; color: #e6e6e6;
  font: 16px/22px Menlo, "PingFang TC", monospace; }
#pane > .box { width: calc(COLUMNS * 1ch); }
.box { display: flex; box-sizing: border-box; position: relative; min-width: 0; }
.border { padding-top: 22px; padding-bottom: 22px; }
.border::before { content: ""; position: absolute; inset: 11px 0.5ch; border-radius: 7px;
  border: 1.5px solid var(--line); pointer-events: none; }
.head { position: absolute; }
.head > * { background: #1f1f1f; }
.text { white-space: pre; overflow: hidden; text-overflow: ellipsis; min-width: 0; }
.wide { display: inline-block; width: 2ch; text-align: center; }
"""
# 256 色終端機的常見色值。
COLORS = {
    "cyan": "#4fb3c8",
    "blue": "#5c74e6",
    "yellow": "#e0b83a",
    "green": "#5fc98a",
    "red": "#e5534b",
}
GAPS = {"xs": 0, "md": 1}


def _escape(text: str) -> str:
    return "".join(
        f'<span class="wide">{char}</span>'
        if unicodedata.east_asian_width(char) in "WF"
        else html.escape(char)
        for char in text
    )


def _html(node: Any) -> str:
    if node is None or isinstance(node, bool):
        return ""
    if isinstance(node, (str, int, float)):
        return _escape(str(node))
    props = node.get("props") or {}
    kind = node.get("type")
    if kind == "Button":
        return f'<div class="text" style="font-weight:700">{_escape(props["label"])}</div>'
    children = "".join(_html(child) for child in node.get("children") or [])
    style = []
    if kind == "Text":
        if color := props.get("color"):
            style.append(f"color:{COLORS.get(color, color)}")
        elif props.get("dimColor"):
            style.append("color:#8c8c8c")
        if props.get("bold"):
            style.append("font-weight:700")
        return f'<span class="inline" style="{";".join(style)}">{children}</span>'
    if kind != "Box":
        raise ValueError(f"side pane uses an element this script cannot draw: {kind}")
    # 每個直接放在 Box 裡的 Text 都是一行，太長就截斷。
    children = "".join(
        f'<div class="text">{_html(child)}</div>'
        if isinstance(child, dict) and child.get("type") == "Text"
        else _html(child)
        for child in node.get("children") or []
    )
    classes = ["box"]
    style.append(f"flex-direction:{props.get('flexDirection', 'row')}")
    if gap := props.get("rowGap"):
        style.append(f"row-gap:{(GAPS[gap] if isinstance(gap, str) else gap) * 22}px")
    if justify := props.get("justifyContent"):
        style.append(f"justify-content:{justify}")
    if "flexShrink" in props:
        style.append(f"flex-shrink:{props['flexShrink']}")
    if margin := props.get("marginLeft"):
        style.append(f"margin-left:{margin}ch")
    if props.get("borderStyle"):
        classes.append("border")
        style.append(f"--line:{COLORS[props['borderColor']]}")
        style.append(f"padding-left:{1 + props.get('paddingX', 0)}ch")
        style.append(f"padding-right:{1 + props.get('paddingX', 0)}ch")
    if props.get("position") == "absolute":
        classes.append("head")
        style.append(f"top:0;left:{props['left']}ch;right:{props['right']}ch")
    return f'<div class="{" ".join(classes)}" style="{";".join(style)}">{children}</div>'


def _draw(language: str) -> Any:
    translations = json.loads((_REPO_ROOT / "i18n.json").read_text(encoding="utf-8"))[language]
    strings = {k: v for k, v in translations.items() if k.startswith("claude_pane_")}
    shot = {"columns": COLUMNS, "text": TEXTS[language]}
    with tempfile.TemporaryDirectory() as tmp:
        pane = Path(tmp) / "usage-dash"
        shutil.copytree(PANE_DIR, pane, ignore=shutil.ignore_patterns("*.test.ts"))
        # 面板平常啟動時才讀翻譯；測試環境不跑那一步，直接換掉預設字串。
        strings_ts = pane / "hooks" / "strings.ts"
        source = strings_ts.read_text(encoding="utf-8")
        default = "let strings = defaults\n"
        if default not in source:
            raise SystemExit(f"error: {strings_ts.name} no longer starts from its defaults")
        translated = json.dumps(strings, ensure_ascii=False)
        strings_ts.write_text(
            source.replace(default, f"let strings: Record<string, string> = {translated}\n"),
            encoding="utf-8",
        )
        test = TEST.replace("__SHOT__", json.dumps(shot, ensure_ascii=False))
        (pane / "hooks" / "shot.test.ts").write_text(
            test.replace("__MARKER__", MARKER), encoding="utf-8"
        )
        result = subprocess.run(
            [str(CLAUDE) if CLAUDE.is_file() else "claude", "plugin", "test", str(pane)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    for line in (result.stdout + result.stderr).splitlines():
        if result.returncode == 0 and MARKER in line:
            return json.loads(line.split(MARKER, 1)[1])
    raise SystemExit(f"error: the side pane did not draw\n{result.stdout}{result.stderr}")


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else _REPO_ROOT / "docs"
    drawn = {language: _draw(language) for language in LANGUAGE_SUFFIXES}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(device_scale_factor=2, viewport={"width": 1000, "height": 1000})
        for language, suffix in LANGUAGE_SUFFIXES.items():
            style = STYLE.replace("COLUMNS", str(COLUMNS))
            page.set_content(
                f'<html lang="{language}"><style>{style}</style>'
                f'<div id="pane">{_html(drawn[language])}</div>'
            )
            out = out_dir / f"side-pane{suffix}.png"
            page.locator("#pane").screenshot(path=str(out))
            print(out)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
