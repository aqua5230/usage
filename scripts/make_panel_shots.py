#!/usr/bin/env python3

"""把 docs/panels/ 的展示面板截成 README 用的 PNG，和官網面板展示用的縮圖。

先跑 scripts/make_panel_demo.py 產生面板，這支再把它們一張張截下來。
資料是 make_panel_demo.py 那份寫死的示範資料，不含任何真實用量。

Chrome 命令列的 --screenshot 用虛擬時間，CSS transition 跑不完，進度條會停在
剛開始長的一小截；所以改用 Playwright 開本機的 Chrome，照真實時間等面板畫好再截。
面板放進 wrapper 的 iframe 裡，量到的內容高度從 postMessage 回報。

用法：uv run --with playwright --with pillow python scripts/make_panel_shots.py [輸出目錄]
預設輸出到 docs/，英文存成 <id>.en.png、繁中存成 <id>.png，沿用既有命名；
同時用 cwebp 縮成 300 寬，存成 <輸出目錄>/fan/<id>{.en}.webp 給官網用。
截圖完成後，從 fan 圖檔更新 assets/panels/thumbs/ 的應用程式圖庫縮圖。
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from make_panel_thumbs import make_panel_thumbs
from playwright.sync_api import Page, sync_playwright

_REPO_ROOT = Path(__file__).resolve().parent.parent

PANELS_DIR = _REPO_ROOT / "docs" / "panels"
# 既有截圖的命名慣例：英文帶 .en，繁中不帶。
LANGUAGE_SUFFIXES = {"en": ".en", "zh-TW": ""}
# 官網面板展示的縮圖寬度。
FAN_WIDTH = 300
# 回報高度後再等這麼久才截：進度條 transition 和入場動畫都在這之內跑完。
SETTLE_MS = 1500

# iframe 須固定為面板高度：面板 body 的 100vh 填滿背景；比面板矮會截掉，比面板高會把卡片拉長。
WRAPPER = """<!doctype html>
<html><head><meta charset="utf-8"><style>
  html, body {{ margin: 0; background: transparent; }}
  iframe {{ width: {width}px; height: {height}px; border: 0; display: block; }}
</style></head>
<body><iframe src="{src}" scrolling="no"></iframe>
<script>
  window.panelHeight = 0;
  addEventListener("message", function (event) {{
    var height = event.data && event.data.usagePanelHeight;
    if (height) window.panelHeight = height;
  }});
  document.querySelector("iframe").addEventListener("load", function () {{
    this.contentWindow.postMessage({{ usageDemoLanguage: "{language}" }}, "*");
  }});
</script>
</body></html>
"""


def _shoot(page: Page, tmp_dir: Path, panel: dict[str, Any], language: str, out: Path) -> int:
    src = (PANELS_DIR / f"{panel['id']}.html").as_uri()
    width = int(panel["width"])
    html = WRAPPER.format(width=width, height=int(panel["height"]), src=src, language=language)
    # 寫成檔案再開：about:blank 的頁面載不進 file:// 的 iframe。
    wrapper = tmp_dir / "wrapper.html"
    wrapper.write_text(html, encoding="utf-8")
    page.goto(wrapper.as_uri())
    page.wait_for_function("window.panelHeight > 0")
    height = math.ceil(float(page.evaluate("window.panelHeight")))
    page.evaluate(f"document.querySelector('iframe').style.height = '{height}px'")
    page.wait_for_timeout(SETTLE_MS)
    page.locator("iframe").screenshot(path=str(out), omit_background=True)
    return height


def main() -> int:
    if shutil.which("cwebp") is None:
        print("error: cwebp not found (brew install webp)", file=sys.stderr)
        return 1

    out_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else _REPO_ROOT / "docs"
    fan_dir = out_dir / "fan"
    fan_dir.mkdir(parents=True, exist_ok=True)
    index_path = PANELS_DIR / "panels.json"
    if not index_path.exists():
        print(f"error: {index_path} missing — run make_panel_demo.py first", file=sys.stderr)
        return 1
    panels = json.loads(index_path.read_text(encoding="utf-8"))

    # 每張截成面板自己量到的內容高度，跟 app 裡開出來的視窗一樣高。
    # panels.json 的 height 是五張完整卡的預設高度，只拿來當量之前的初始 iframe 高度。
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 900, "height": 1600})
        for panel in panels:
            for language, suffix in LANGUAGE_SUFFIXES.items():
                out = out_dir / f"{panel['id']}{suffix}.png"
                height = _shoot(page, Path(tmp), panel, language, out)
                fan = fan_dir / f"{panel['id']}{suffix}.webp"
                subprocess.run(
                    [
                        "cwebp",
                        "-quiet",
                        "-q",
                        "80",
                        "-resize",
                        str(FAN_WIDTH),
                        "0",
                        str(out),
                        "-o",
                        str(fan),
                    ],
                    check=True,
                )
                print(f"{out.name}: {height}px, {out.stat().st_size // 1024}KB")
        browser.close()

    make_panel_thumbs(fan_dir, _REPO_ROOT / "assets" / "panels" / "thumbs")
    print(f"{len(panels)} themes x {len(LANGUAGE_SUFFIXES)} languages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
