<p align="center">
  <img src="readme-logo.png" alt="usage logo" width="128">
</p>

# usage

### 你的 Claude Code、Codex、Antigravity、Grok CLI 與 Muse Code 額度，一直都在畫面上。

`usage` 把 5 小時與每週限額放在 macOS 選單列或 Windows 系統匣，額度快用完時轉紅提醒。重構做到一半才發現額度用完，很難受；現在你會先看到。不用跑指令，也不用開頁面。

繁體中文 · [简体中文](README.zh-CN.md) · [English](../README.md) · [日本語](README.ja.md) · [한국어](README.ko.md) &nbsp;|&nbsp; [Discussions](https://github.com/aqua5230/usage/discussions) &nbsp;|&nbsp; [官方介紹頁](https://getusage.app/) &nbsp;|&nbsp; [部落格](https://getusage.app/zh-TW/blog/)

[安裝](#安裝) · [功能](#你會得到什麼) · [側邊面板](#claude-code-側邊面板) · [主題](#主題展示) · [比較](#跟其他工具比較) · [隱私](#隱私與資料來源) · [排錯](#常見問題排查)

[![GitHub stars](https://img.shields.io/github/stars/aqua5230/usage?style=flat)](https://github.com/aqua5230/usage/stargazers)
[![CI](https://github.com/aqua5230/usage/actions/workflows/check.yml/badge.svg)](https://github.com/aqua5230/usage/actions/workflows/check.yml)
[![Latest Release](https://img.shields.io/github/v/release/aqua5230/usage)](https://github.com/aqua5230/usage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/usage-cli)](https://pypi.org/project/usage-cli/)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/aqua5230/usage/releases/latest)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](../LICENSE)
[![OpenSSF 最佳實踐](https://www.bestpractices.dev/projects/13538/badge)](https://www.bestpractices.dev/projects/13538)

<p align="center">
  <img src="showcase-v3.en.png" alt="usage — 把 Claude Code、Codex 與 Antigravity 的額度釘在 macOS 選單列" width="820">
</p>

- **所有額度一眼看完：** Claude Code、Codex、Antigravity、Muse Code 的 Session 與每週額度加重置倒數，還有 Grok CLI 的每週額度。
- **讀你機器上本來就有的資料：** Claude Code、Codex、Grok CLI、Muse Code 的 token 與花費讀自本機紀錄檔。Antigravity 額度先問 CLI（命令列工具），查不到就問這台電腦上正在執行的桌面 App，最後才用 CLI 存下的登入身分向 Google 官方端點查。這些查詢都不呼叫模型。Muse 額度則先執行不呼叫模型的 `muse usage --json`（Muse 1.4.13 起支援），讀不到才退回在空資料夾用 `muse exec` 在背景送一次小模型呼叫。
- **token 浪費前先提醒：** Claude Code 狀態列會在對話窗快膨脹、提示快取快冷掉時提醒你。Claude 或 Codex 故障時會跳警示橫幅。
- **Claude Code 裡的小幫手：** 側邊面板、讀一次就懂的回覆、開新對話自動接回進度、看額度規劃任務。全部可選。
- **報表與 27 款主題：** token 趨勢與花費的 HTML 報表，還有 27 款面板主題可以挑。

## 安裝

支援 macOS 12 以上，以及 Windows 10/11。

### macOS（Homebrew，推薦）

```bash
brew install --cask aqua5230/usage/usage
```

`brew upgrade --cask usage` 就能更新。想直接下載？到[最新 Release](https://github.com/aqua5230/usage/releases/latest) 下載 `usage.app.zip`，解壓縮後把 `usage.app` 拖進「應用程式」。

### Windows（免安裝）

從[最新 Release](https://github.com/aqua5230/usage/releases/latest) 下載 `usage-windows.zip`，解壓後執行 `usage.exe`，不需要安裝程式。見 [Windows 支援](#windows-支援)。

### Linux 與僅用終端機（uvx）

```bash
uvx usage-cli
```

不用安裝就能開終端機介面；uv 會自己準備 Python 3.13。要常駐的 `usage` 指令，執行 `uv tool install usage-cli`。Linux 上跑 `usage setup` 也能裝好 Claude Code 的狀態列。這種方式沒有選單列或系統匣 App。

<details>
<summary>首次開啟被 macOS Gatekeeper 或 Windows SmartScreen 擋住？</summary>

- **macOS 15 以上：**到「系統設定」→「隱私權與安全性」，往下捲，按**「強制打開」**。
- **macOS 14 以前：**在 Finder 對 `usage.app` 按右鍵 → **打開** 一次。
- **Windows：**若跳出 SmartScreen 的**「Windows 已保護您的電腦」**，按**「其他資訊」**→**「仍要執行」**。

放行後點選單列或系統匣圖示即可。

</details>

`usage` 需要至少一種資料：Claude Code、Codex、Antigravity、Grok CLI 或 Muse Code 的使用資料，或正在執行的 Claude 桌面版。

## 首次打開：設定狀態列

如果你用過 Codex，它會自動讀到資料。若是 Claude Code，請點選單彈窗內的**「設定狀態列 (Set Up Status Line)」**按鈕來安裝同步 hook。
完成後請重開相關工具（macOS 請將 Claude Code 用 Cmd+Q 完全結束後重開；Windows 請重啟終端機或重開對話）。

同一顆按鈕在你裝了 Antigravity CLI 與 Grok CLI 時，也會一併幫它們設定狀態列；沒裝的話什麼都不會寫入。你自己在那邊設定過的狀態列會先備份起來，關掉開關時還原。開關在「⚙ 設定 → Claude Code → 狀態列同步額度」；關掉後 Claude 額度就不會再更新。

在 macOS 和 Windows 上用 Codex 0.172 以上時，這個開關也會讓 usage 成為 Codex 的狀態列提供者：Codex 底部會顯示跟 Claude Code 一樣的額度、會話時長、模型、快取與對話窗。Codex 只給提供者一行，所以兩行併成一行。Codex 0.174 起改成左右兩邊排，對話窗警告、用完的額度窗口和新版提示會變成有底色的小標籤。這會打開 Codex 的實驗功能「Custom status line」。你在 Codex 的 `/statusline` 改選別的提供者或預設狀態列，usage 就不會再動它。

設定完成後，Claude Code 視窗底部會出現這樣的狀態列：

<p align="center">
  <img src="statusline.gif" alt="Claude Code statusLine 顯示樣式（繁中）" width="900">
</p>

## 你會得到什麼

### 畫面上

- **選單列監控：** 額度常駐選單列，快用完時轉紅提醒。點開能看 Session、每週與各專案用量。macOS 選單列最多顯示 Session 用量最高的三家，依 Claude → Codex → Antigravity → Grok → Muse 排列；面板仍顯示全部。額度用完後，選單列與狀態列改顯示距離恢復的倒數。
- **額度條一眼看懂：** 每個額度都寫出倒數和重置時刻（「重置於 2小時 15分鐘後」、13:40）。額度條上的細線代表時間過了多少，額度條超過細線，就是用得比時間快。那家 AI 在忙時，額度條會一明一暗，有些面板則會播自己的動畫。
- **Antigravity 卡片：** 預設顯示 Gemini 額度池。點標題旁的「Gemini ⇄」標籤，可以在 Gemini 和 Claude / GPT 之間切換。卡片會記住你的選擇。兩個額度池各有每週和 5 小時額度。
- **Grok CLI 卡片：** 讀 Grok CLI 寫在本機的除錯紀錄，算出每週額度百分比。它的 token 也會算進花費與專案總計。
- **Muse Code 卡片：** 顯示 5 小時（Session）與每週額度、重置倒數。除了世界盃 2026 和籃球主場，每款主題都有，支援選單列項目，以及可選的快用完、已用完與已恢復通知。沒裝 Muse 就自動隱藏。token 與花費仍計入今日花費、專案總計、報表與 CLI。
- **故障警示：** Claude Code、Claude API 或 Codex API 故障或效能降級時，會顯示橘紅警示橫幅，資料讀自官方公開狀態頁。
- **提早重置與 Codex 額度重置：** 週額度比預定時間早重置時，那一列右下角會顯示「已提早重置 · 下次 …」24 小時。Codex 週額度用到 80%，或有一次沒用的 Codex 額度重置剩 3 天到期時，Codex 週額度那列會顯示你有幾次（「有 1 次額度重置」）。
- **上下文與快取提醒：** 對話窗快膨脹前，狀態列會提醒你 `/clear` 或 `/compact`，也會說出提示快取為什麼失效。
- **隱藏用不到的：** 一鍵把 Claude Code、Codex、Grok CLI、Antigravity 或 Muse Code 從選單列及面板上隱藏。

### Claude Code 裡

| 功能 | 用途 | 預設 · 額度用量 |
|---------|--------------|---------------------|
| **進度管家 (Progress Concierge)**（選單名稱：**接著上次做**） | 開新對話時，自動把你上次的請求、未提交的變更與待辦清單交給 AI，不用 `/resume`，也不用重講進度。 | 預設關閉 · 不額外呼叫模型 |
| **好懂模式 (Clear Replies)** | Claude 與 Codex 一開始就用你說「看不懂」之後才會有的寫法回答：先講結論、幾句白話講完、細節你問了才說；非用不可的術語會附白話說明。程式碼、指令和錯誤訊息照原文保留。 | 預設關閉 · 不額外呼叫模型 |
| **側邊面板** | 在工作旁邊看額度、其他對話與背景工作。[看側邊面板介紹](#claude-code-側邊面板)。 | 預設關閉 · 不額外呼叫模型 |
| **新手模式** | 給剛學寫程式、看不懂 AI 回答裡術語的人。Claude Code 回答完，輸入框上方顯示最多 3 個專有名詞配一行白話；標「懂了」的詞 7 天後進選擇題小考。紀錄存在本機，打 `/terms` 可看；5 小時額度到 90% 以上自動暫停。Claude 改檔時，會送最多 4,000 字元的改動給 Haiku 挑一件說明。指令失敗時，會用一張卡片引出錯誤訊息，說明是什麼意思。 | 預設關閉 · 少量 Claude 額度 |
| **額度感知模式** | 額度快見底時，Claude 開會用到它的大任務前會先告訴你，讓你選先做小的或等重置。每個對話開始時，也會給 Claude 一份各家額度的簡短總覽。 | 預設關閉 · 不額外呼叫模型 |
| **5 小時自動開始計時** | 5 小時額度一重置，就各送一則極小的訊息，讓下一輪立刻開始計時。 | 預設關閉 · 極少額度 |
| **Token 浪費健檢** | 每天掃描紀錄，找出重複讀檔與雜訊輸出。說一聲「給我看」，AI 就帶你看怎麼改。 | 隨進度管家提供 · 不額外呼叫模型 |

### 報表與其他

- **HTML 報表：** 每日與每週 token 趨勢、專案排行、花費，以及附貢獻熱力圖的 Year in Review。全程離線另存 .html／.csv／.png，可選擇隱藏專案名稱。還能把你這一年的用量做成一張分享圖，有 28 款，跟面板同風格。如果你從 Claude Code 把工作派給 Codex 或 Antigravity，報表會列出哪些對話用掉各家多少每週額度。
- **終端機整合：** `usage status --json` 把 Claude Code、Codex、Antigravity、Grok 與 Muse 的額度交給 Starship、tmux 或你自己的腳本。[現成的設定片段](DEVELOPMENT.zh-TW.md#給其他工具讀的配額狀態usage-status)。
- **AI 工具版本更新：** 每天更新的公開[網頁](https://getusage.app/zh-TW/blog/updates/)，整理 Claude Code、Codex、Antigravity、Grok Build、Muse Code、GitHub CLI 與 usage 本身的更新，附繁體中文與英文的白話摘要。
- **照你的習慣擺：** 面板拖到哪都行，額度卡也能拖曳排序。「⚙ 設定 → 更換面板…」會在面板旁開啟名稱清單。點名稱或按上下方向鍵，主面板就會切換。沒看過的新面板會標「新」，並排在最前面。介面預設跟隨系統語言（繁中、簡中、英、日、韓），也可以從「語言」選單自己選。同時顯示四張以上額度卡時，全部自動改用精簡版面；三張以下維持原樣。
- **絨毛小夥伴收藏：** 絨毛小夥伴主題藏了 12 隻隱藏版小夥伴。12 月 1 日起每週解鎖一隻，下次打開面板時就會跳進隊伍。遇過的小夥伴都會收進收藏冊。
- **分享卡片（macOS）：** 把今天的用量或找到的隱藏版小夥伴做成圖卡，分享到 Threads、X，或複製、存到「下載項目」。用量卡不含專案名稱與花費，除了世界盃 2026 和籃球主場，每款面板都能用。

<details>
<summary>門檻、版本與細節</summary>

- **上下文顏色：** 上下文數字在 50% 或 200K token 時變黃，80% 或 400K token 時變紅，以先達到的為準。提醒在 70% 出現，填得快時會提早；1M 的對話窗改在 500K token 出現。Claude Code 若設定在對話窗滿之前就自動壓縮（1M 模型預設 400K），數字在 400K 以前最多變黃，到壓縮點的 80% 會出現黃色提醒。變色時，狀態列會顯示圖片數與「檔案與指令輸出」的估計佔比。
- **提示快取：** 命中率需要 Claude Code 2.1.251 以上。快取失效後 10 分鐘內，狀態列會說出原因，例如換了模型、工具換了、閒置超過 5 分鐘；這需要 2.1.260 以上。舊版不會出現這些段落。
- **系統通知：** 可自選開啟，在接近門檻或額度恢復時提醒。提醒門檻在 **用量提醒通知 → 提醒門檻** 選：50%、70%、80%、90% 或 95%（預設 90%）。週額度提早重置，或沒用的 Codex 額度重置剩 3 天到期時，也會各通知一次。
- **Antigravity 卡片：** 每幾分鐘自動刷新。除了世界盃 2026 和籃球主場，每款主題都有這張卡片。那兩款只放得下兩隊：Claude Code 和 Codex；隱藏其中一個，就由 Antigravity、Grok 或 Muse 遞補。
- **故障警示：** Antigravity 沒有公開狀態頁，所以不在範圍內。
- **Token 浪費健檢：** 也會抓出污染目錄與吵雜的 Bash 輸出。
- **Linux：** CI 會在 Ubuntu 上驗證 `usage setup`。
- **進度管家：** 用 `/resume` 接回放太久、快取已過期的對話時，會先提醒下一句要重送多少 token，建議先 `/compact`。
- **新手模式（macOS／Windows）：** 名詞顯示在輸入框上方，語言跟介面一樣。按 4～6 把單一名詞標成「懂了」，按 9 三個一起標；略過的名詞會在 1、3、7 天後再出現。標成懂了的名詞，會在 7、21、60 天後變成一題選擇題小考，一天最多一題；答錯就回到提示裡。打 `/terms` 可以看名詞和重點紀錄。挑名詞會透過你的 Claude Code 請 Claude Haiku 幫忙；5 小時額度到 90% 以上時會自動暫停。Claude 改檔時，會在同一次請求把本輪改動的程式碼片段（最多 4,000 字元）送給 Haiku，挑一件改動說明或提問。按 7 可以展開或收合程式碼。你可以直接略過，也可以按 0 收起提示。
- **額度感知模式（macOS／Windows）：** 5 小時額度超過 80%、90%、95%，或週額度超過 95% 時，Claude Code 會收到一行字，寫著還剩多少、幾點重置。Claude Code、Codex、Antigravity、Muse 的額度都看，每一級在同一個對話只說一次；提醒過的額度重置時，也會告訴 Claude 一次。每份額度、每個模型組各自獨立，用完的那份只影響會用到它的工作。Claude Code／Claude API 或 Codex API 官方服務出狀況或恢復時，也會通知 Claude，每次狀態變更在同一對話只說一次。每個對話開始時，也會給 Claude 一份各家額度的簡短總覽。用 `/login` 切換帳號後，也會告訴 Claude 一次：先前的 Claude Code 額度提醒已不適用。最近七天內出現的新模型與 Antigravity 額度池，也會在每個對話告訴 Claude 一次，並說明價目表是否已收錄。
- **5 小時自動開始計時：** Claude 用 Haiku、Antigravity 用 Gemini 4 Hydrogen Low、Codex 用最省成本的模型。用掉的額度小到可以忽略。Claude 與 Codex 的這則訊息不會觸發你自己設的 hook，也不會出現在 `claude --resume` 與 `codex resume` 的清單裡。
- **面板：** 點到別的 App 也不會消失，要再點一次選單列圖示或按 Esc 才關。額度卡排序在所有包含額度卡的主題間共用（除世界盃 2026 和籃球主場之外），重開也會記住。
- **HTML 報表：** 看得到哪些對話用掉最多每週額度，用的是 Claude Code 幫對話取的名字。隱藏專案名稱時，這些標題也會一起遮住。
- **AI 工具版本更新：** 未審核的更新顯示官方原文，保留完整歷史。
- **版本變更：** 更新後第一次開啟，會用你的介面語言顯示這版改了什麼，只顯示一次；新安裝不顯示。

</details>

## Claude Code 側邊面板

不用離開 Claude Code，就能看到額度、其他對話與背景工作。支援 macOS 與 Windows。

<p align="center"><img src="side-pane.png" alt="Claude Code 側邊面板顯示額度、對話與背景工作" width="626"></p>

**你會看到**

- **額度：** 5 小時與每週額度。
- **Claude 對話：** 等你回覆權限確認或 MCP 輸入的對話會標黃色。
- **對話通知：** 別的 Claude 對話完成或開始等你時，會跳出開頭寫著專案名稱的通知。
- **最新回覆：** 每個對話列的第二行會顯示最新回覆。
- **快取倒數：** 閒著或等你的對話會顯示快取還熱多久（例如「快取 3:42」），最後一分鐘變黃色，過期顯示「快取已冷」。
- **背景工作：** 包含 Claude 用 Agent 工具開的子代理，以及它們的狀態。

**開啟方式**

1. 在 usage 選單列選單（macOS）或系統匣選單（Windows）的 **Claude Code** 子選單裡，勾選 **側邊面板**。
2. 開新對話或執行 `/reload-plugins`。
3. 終端機寬度 ≥144 欄時，面板會自動在右邊打開；比較窄時輸入 `/usage-dash`。

<details>
<summary>相容性與更新</summary>

- 需要支援 mod 的新版 Claude Code，已測過 2.1.354。
- 面板只有在 Claude Code 的全螢幕介面才會放在右側，否則會顯示在輸入框上方。Windows 版開啟面板時會一併開啟全螢幕介面，關閉面板時改回。
- macOS 內建 Terminal 只支援 256 色，可能出現灰底；到 `/config` 選 ANSI 深色主題。
- usage app 啟動時，會把已開啟的面板自動更新到內附版本。

</details>

## 主題展示

內建 **27 款可切換的視覺主題**，可直接在 UI 中切換：

<p align="center">
  <img src="gallery.png" alt="聖誕夜主題 · 鳳凰主題 · World Cup 2026 主題 · 手繪筆記主題" />
</p>

<details>
<summary>看另外 23 款主題</summary>

<p align="center">
  <img src="classic.png" width="24%" align="top" alt="Classic 主題" />
  <img src="matrix.png" width="24%" align="top" alt="Matrix 主題" />
  <img src="win95.png" width="24%" align="top" alt="Windows 95 主題" />
  <img src="newspaper.png" width="24%" align="top" alt="復古報紙主題" />
  <img src="cloud_observation.png" width="24%" align="top" alt="雲圖觀測主題" />
  <img src="aquarium.png" width="24%" align="top" alt="深夜水族箱主題" />
  <img src="prism_arcade.png" width="24%" align="top" alt="Prism Arcade 主題" />
  <img src="stained_glass.png" width="24%" align="top" alt="彩繪玻璃主題" />
  <img src="origami.png" width="24%" align="top" alt="摺紙主題" />
  <img src="black_hole.png" width="24%" align="top" alt="黑洞主題" />
  <img src="lepidoptera.png" width="24%" align="top" alt="Lepidoptera 主題" />
  <img src="migration.png" width="24%" align="top" alt="候鳥遷徙主題" />
  <img src="catppuccin.png" width="24%" align="top" alt="Catppuccin 主題" />
  <img src="heart_monitor.png" width="24%" align="top" alt="心電圖主題" />
  <img src="maple.png" width="24%" align="top" alt="楓紅暮色主題" />
  <img src="felt.png" width="24%" align="top" alt="絨毛小夥伴主題" />
  <img src="skyline.png" width="24%" align="top" alt="天際線主題" />
  <img src="snow_village.png" width="24%" align="top" alt="雪國小鎮主題" />
  <img src="firefly_forest.png" width="24%" align="top" alt="螢火森林主題" />
  <img src="sun_moon_lake.png" width="24%" align="top" alt="日月潭主題" />
  <img src="sky_lanterns.png" width="24%" align="top" alt="平溪天燈主題" />
  <img src="shoji.png" width="24%" align="top" alt="和室紙門主題" />
  <img src="basketball.png" width="24%" align="top" alt="籃球主場主題" />
</p>

</details>

## 跟其他工具比較

2026 年 12 月核對。ccusage 和 TokenTracker 支援的 AI 工具多得多；`usage` 專注在五個工具和它們的額度。

| 功能 | usage | ccusage | TokenTracker |
|------|:-----:|:-------:|:------------:|
| 選單列或系統匣 App | macOS、Windows | — | macOS、Windows、Linux |
| token 與花費報表 | ✅ | ✅ | ✅ |
| 即時 5 小時與每週額度 | ✅ | 只估算 Claude 5 小時區段 | ✅ |
| Muse Code 額度 | ✅ | — | ✅ |
| 官方狀態頁的服務狀態 | Claude、Codex | — | 8 家 |
| Claude Code 小幫手（好懂模式、進度管家、新手與額度感知模式、側邊面板、浪費健檢） | ✅ | — | — |
| AI 工具版本更新 | ✅ | — | — |
| 開源授權 | AGPL-3.0 | MIT | MIT |

## 不適合誰

- 你完全生活在終端機裡，不想要任何背景執行的選單列圖示——單次執行的 CLI 工具會更適合你。
- 你沒有在使用 Claude Code、Codex、Antigravity、Grok CLI、Muse Code 或 Claude 桌面版——因為這樣 `usage` 就沒有可以讀取的用量資料。
- 你想在 Linux 上用選單列。目前只有 macOS 與 Windows 有，不過終端機介面（`uvx usage-cli`）在 Linux 上跑得起來。

## Windows 支援

Windows 可完整使用核心功能：系統匣 UI（與 macOS 相同的 27 款主題）、Claude Code 狀態列 hook 與 Codex 記錄解析都原生支援。系統匣 UI 需要 Microsoft Edge WebView2 Runtime；Windows 10 與 11 通常已內建。

<details>
<summary>系統匣圖示、工作列標籤與其他差異</summary>

系統匣圖示顯示 Claude 或 Codex 目前工作階段額度的剩餘百分比。在右鍵選單或面板選單中選擇 **系統匣顯示來源 → Claude Code / Codex**，立即生效並於重啟後保留（預設 Claude）；Codex 沒有工作階段視窗時改用每週額度，並於提示文字中註明；沒有額度資料時顯示 `--`。提示文字列出卡片有顯示的工具，所選來源排在最前、而且一定會列出；Windows 的提示文字上限是 127 個字元，太長時尾端會被截掉。左鍵會用 WebView2 開啟額度主題面板；右鍵也提供「更換面板…」、「重設面板位置」與「結束」。重新整理、開機自啟與檢查更新都在面板選單。

在右鍵選單或面板選單中開啟 **顯示工作列額度**，即可在工作列內部、通知區域左側透明顯示 `Codex: 剩 92%`。標籤自動跟隨工作列位置、螢幕縮放及明暗主題，全螢幕或工作列自動隱藏時隱藏；點擊文字開啟面板。空間不足時自動移至工作列外側，避免遮住按鈕。系統匣保留一般程式圖示作為選單入口；文字使用所選來源及額度視窗。右鍵點標籤會開啟跟系統匣圖示一樣的選單。**工作列顯示的服務** 可以同時顯示最多四個服務，**系統匣數字** 可以切換顯示剩餘或已用額度。額度用完時，標籤改顯示距離恢復的倒數。

面板開在工作區右下角，而非貼齊系統匣圖示；更新提示使用系統 Yes/No 對話框。

用 Windows PowerShell 5.1 的 `>` 把指令輸出存成檔案時，中文會變亂碼。先在那個視窗執行 `[Console]::OutputEncoding = [Text.Encoding]::UTF8` 就會正常。

</details>

## 常見問題排查

如果顯示 `--` 先別急，絕大多數情況只是還沒有本機資料。

| 症狀 | 原因 | 解法 |
|------|------|------|
| menu bar 顯示 `--` | 尚無資料或 hook 未更新 | 先跑一次 Codex。若為 Claude Code，點擊「設定狀態列」（原始碼安裝則跑 `python3 main.py --setup`） |
| 執行 `usage.app` 裡的 `main.py` 出現 `ImportError` | 打包版的 `main.py` 要用 app 內建的直譯器，無法手動執行 | 別跑那份。改點 app 裡的「設定狀態列」，或 clone 原始碼從原始碼執行 |
| 不小心按到「結束」 | 程式已終止 | 透過 Spotlight 或應用程式重新開啟 `usage.app`。（`launchctl start com.lollapalooza.usage` 只在你開啟過「開機自啟」時才有作用。） |
| 顯示「N 分鐘未更新」 | Claude Code 未執行 | 打開 Claude Code 跑一下就會更新 |
| Codex 區塊空白 | 找不到 Codex 紀錄 | 用 Codex 跑一次對話 |
| 今日花費是 $0.00 | 價格表對不上或抓取失敗 | 刪掉 `~/.usage/pricing_cache.json` 重新抓取，或檢查 `USAGE_DEBUG=1` |
| Antigravity 卡片沒出現 | 桌面 App 未開啟，且 CLI 無法使用 | 開啟 Antigravity 桌面 App 並保持執行，或安裝並登入 CLI |

## 隱私與資料來源

- **本機紀錄：** Claude Code、Codex、Grok CLI 與 Muse Code 的 token 與花費數字讀自你機器上的紀錄檔，內容不會被上傳。
- **Claude 桌面版：** 沒裝 Claude Code CLI、也沒設定狀態列時，保持 Claude 桌面版開啟，`usage` 會讀它的本機額度歷史。不需要 Cookie、登入權杖或 API 呼叫。重置時間只在本機快取能確認時才顯示，不推測。
- **Antigravity** 需要連網，而且只有你真的使用它才會發生。額度先用 `agy -p /usage` 查詢，這個指令不呼叫模型。CLI 無法使用或查不到時，usage 會向正在執行的 Antigravity 桌面 App 查詢，只連這台電腦的 `127.0.0.1`。如果還是查不到，usage 才用 CLI 登入時存下的 OAuth 憑證連到 Google 官方額度端點。依 CLI 版本不同，憑證讀自 macOS Keychain、Windows 認證管理員或本機 token 檔。`usage` 只讀取這個憑證而不寫回，任何刷新後的 access token 也只留在記憶體中；這個呼叫本身讀取額度資訊。
- **Muse 額度：** Muse 本機沒有額度檔。`usage` 會先執行不呼叫模型的 `muse usage --json`（Muse 1.4.13 起支援），把回傳額度存到 `~/.usage/muse_quota.json`；讀不到才退回在空資料夾用 Muse 自己的登入執行 `muse exec`（帶 `--no-session-log`），這會連到 Muse 送一次小模型呼叫，用掉一點 Muse 額度。裝了 Muse 且有對話時會取得第一份快照。快照超過 5 分鐘後，最多每 5 分鐘重跑一次 `muse usage --json`；只有快照超過 30 分鐘、又有更新的 Muse 對話，才可能退回 `muse exec`。`muse exec` 失敗後至少等 30 分鐘，還要有新的 Muse 用量才重試。`muse usage --json` 回報帳號沒有訂閱額度時，`usage` 會刪掉快照，額度卡隨之消失。可在「隱藏區塊」關掉 Muse 額度卡。
- **Codex 額度與額度重置：** 有裝 Codex CLI 時，`usage` 最多每 30 分鐘（或你按「立即更新」、開報告時）啟動一次 `codex app-server`，向它查你目前的額度和額度重置（`account/rateLimits/read`），由它從你的 Codex 帳號讀回。這份額度包含你在其他電腦和網頁上的用量。不呼叫模型、不耗額度。結果存在 `~/.usage/codex_reset_credits.json`。
- **其他背景連網：** 用來標示故障的 Claude 與 Codex 公開狀態頁、估算成本用的公開價格表（斷網會用內建預設），以及偶爾檢查 GitHub 版本更新。世界盃或籃球主場面板開啟時，usage 會向 SportScore 抓取足球或籃球比分，不會傳送用量資料。可在設定選單關閉比分，面板關閉時就不會再抓取。
- **新手模式**只有你打開才會連網：它透過你自己的 Claude Code 登入，把 Claude Code 最新一則回答送給 Claude Haiku 挑名詞。為了挑這輪的重點，Haiku 也會收到這輪改動的程式碼片段（最多 4,000 字元），以及 Claude 這輪跑的非唯讀指令（最多 1,500 字元）。Claude 有改檔或跑了這類指令時，也會送出你這輪的要求（最多 6,000 字元）。指令失敗時，會送出一行錯誤訊息（最多 200 字元），每輪最多兩則。你的名詞、重點紀錄和 Haiku 用量存在 `~/.usage/glossary.json`。
- **長期紀錄**：Claude Code 預設會刪掉 30 天前的對話紀錄。app 開著時，`usage` 每 6 小時把每日總量存進 `~/.usage/usage_snapshot.json` 和 `~/.usage/year_ledger.json`，報表才看得到更早的日子。這些檔只存在本機。換電腦時，記得把整個 `~/.usage/` 資料夾一起搬過去。

<details>
<summary>Claude 桌面版額度怎麼讀</summary>

沒有可用的 Claude Code 額度檔時，usage 會讀取 Claude 桌面版的本機 `plan-usage-history.json`，Windows 的 Microsoft Store 安裝版也支援。如果本機 Chromium HTTP 快取中有較新的額度回應，且組織一致，還會讀取準確的會話與每週重置時間。Chromium 的三種快取格式都能讀：區塊檔案快取、新版 macOS 桌面版使用的簡易快取，以及新版 Windows 桌面版使用的 SQL 快取（桌面版開著時可能鎖住檔案，那時讀不到）。沒有歷史檔時，usage 只靠這份快取讀額度，但只讀 Claude Code 登入的那個組織，而且回應要在 24 小時內。較新的快取觀察優先於有取樣延遲的歷史紀錄；較舊的快取須與百分比一致。快取缺失、格式不支援、過期或資料不一致時，倒數保持未知。

桌面版通常每 5–15 分鐘更新；面板顯示資料更新時間，超過 30 分鐘標示過期，超過 24 小時停止顯示。超過 5 小時又不知道重置時間的 5 小時額度會隱藏。Claude Code 有登入時，只採用該組織的資料；沒有登入時採用最新一筆。不會搜尋自訂桌面設定檔。這些額度快取沒有各專案的 token 明細；若桌面工作階段也在 `~/.claude/projects/` 寫入相容的 Claude Code 日誌，原有專案與 token 報表仍會統計。

</details>

### 程式碼簽章政策

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

團隊角色：

- 提交者與審查者：[aqua5230](https://github.com/aqua5230)
- 批准者：[aqua5230](https://github.com/aqua5230)

隱私權政策：除非使用者或安裝、操作此程式的人員明確要求，否則本程式不會將任何資訊傳輸至其他網路系統。關於 `usage` 替你發出的網路呼叫及如何避免，請參閱[隱私與資料來源](#隱私與資料來源)。

## 開發

從原始碼建置、設定自訂 agent 或執行終端機 TUI？請參閱 **[開發文件 (docs/DEVELOPMENT.zh-TW.md)](DEVELOPMENT.zh-TW.md)**。

## 授權

採用 AGPL-3.0-only（見 [LICENSE](../LICENSE)）。若 fork 或發佈衍生版本，請標注原作者與專案連結：
https://github.com/aqua5230/usage
