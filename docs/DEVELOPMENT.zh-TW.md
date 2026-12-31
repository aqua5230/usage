# 開發文件

繁體中文 · [English](DEVELOPMENT.md)

從原始碼執行 usage、跑 TUI / CLI、設定可偵測的 agent、打包 `.app` 的完整說明。一般使用者只想裝來用的話，看 [README](README.zh-TW.md) 就夠了。

## 它怎麼拿到你的用量數字

Claude Code 跟 Codex 的數字來自這兩個工具本來就在你本機留下的檔案。Antigravity 的額度不在磁碟上，所以 usage 會用 Antigravity CLI 存下的 OAuth 憑證（macOS Keychain／Windows 認證管理員）向 Google 的額度端點取得，access token 過期時透過 `https://oauth2.googleapis.com/token` 更新。其他網路活動包括：(1) 估算 Codex 成本時需要 token 單價表，如果本機沒有快取（`~/.usage/pricing_cache.json`），會先用內建 fallback 價格立即顯示成本估算，再在背景嘗試從公開的 [LiteLLM 價格表](https://github.com/BerriAI/litellm) 下載並快取，7 天後過期再抓；下載失敗不影響用量百分比顯示，網路恢復後會自動更新價格表；(2) v0.11.0 起每天最多一次到 GitHub Releases API 查有沒有新版（可在「⚙ 設定」選單關掉）；(3) 每 5 分鐘讀取 Claude 與 Codex 的公開 Statuspage `components.json`，監看 Claude Code／Claude API 與 Codex API，用來顯示服務狀態警示；只有監看的元件異常時才讀取 `incidents.json`。完整的對外連線清單見 [SECURITY.md](../.github/SECURITY.md)。

### Claude Code 用量

usage 會幫你裝一個小腳本，這個小腳本叫做 **statusLine hook**（hook 就是「事件觸發點」，每次 Claude Code 刷新狀態列就會自動跑一次的小程式）。流程是這樣：

1. Claude Code 每次更新狀態列時，會把「這 5 小時用了百分之幾、這 7 天用了百分之幾」這類資訊整理成 JSON
2. 透過標準輸入（stdin）餵給 hook
3. hook 把 JSON 寫進 `~/.claude/usage-status.json` 這個檔
4. usage 主程式去讀這個檔

因為兩邊看的是同一份資料，**數字跟 Claude Code 自己看到的完全一樣**。

```mermaid
flowchart LR
    A[Claude Code 主程式] -->|每次刷新狀態列<br/>把 JSON 透過 stdin 餵給 hook| B[usage-statusline.py<br/>hook 腳本]
    B -->|寫入| C[(~/.claude/<br/>usage-status.json)]
    D[usage menu bar / TUI] -->|讀取| C
    D -->|顯示| E[macOS menu bar]
```

讀檔的優先順序：

1. `~/.claude/usage-status.json` —— usage 自己 hook 寫的
2. `~/.claude/usag-status.json` —— v0.1.x legacy 自動 fallback，新使用者不會碰到
3. `~/.claude/tt-status.json` —— 唯讀，僅供從第三方工具 [stormzhang/token-tracker](https://github.com/stormzhang/token-tracker) 遷移的使用者備援。
4. `~/.claude.json` 的 `cachedUsageUtilization` —— Claude Code 快取的配額。
5. 桌面版的本機 `plan-usage-history.json` —— Claude Code 來源都無法使用時才讀取，不讀憑證、不連網。

只有 Claude Code 畫狀態列時，hook（掛鉤）才會更新。IDE 外掛與 Cowork 不畫狀態列。若 hook 超過 15 分鐘沒回報新額度，且 `~/.claude.json` 有同帳號的較新額度，usage 會改讀快取，數字可能落後約 20–30 分鐘。若 hook 記錄的帳號與目前登入帳號不同，usage 會捨棄 hook 資料。

同一桌面版設定檔的本機 HTTP 快取，若組織與觀測資料吻合，可提供精確重置時間。快取缺失或無法使用時，重置時間維持未知（`None`），usage 不會編造。

### Codex 用量

Codex CLI 沒有 statusLine hook 這種機制，所以 usage 採另一條路：掃 Codex CLI 在 `~/.codex/sessions/` 底下留下的 `*.jsonl` 對話紀錄檔。Codex 每次對話會在紀錄裡寫入 `rate_limits`（配額資訊），usage 直接讀裡面的 5 小時跟 7 天用量百分比，不需要自己計算。今日的 token 用量跟成本則從同一份紀錄的 token 統計加總。

要注意的是：Codex 只是**偶爾**才把 `rate_limits` 寫進紀錄，不像 Claude Code 會即時回報，所以這個數字可能**落後你的實際用量**（在網頁上用的更不會進到本機檔）。當本機快照超過 15 分鐘，Codex 卡會標出「約 N 分鐘前」提醒你這是舊資料。

沒裝 Codex 或沒這個資料夾的話，這部分會自動隱藏，不會影響 Claude Code 那邊的顯示。

## 拿到原始碼

```bash
git clone https://github.com/aqua5230/usage.git
cd usage
```

不熟 git 也可以到 [GitHub 專案頁](https://github.com/aqua5230/usage) 點右上角綠色的 **Code → Download ZIP**，解壓縮後 `cd` 進那個資料夾。

## 建環境

下面這幾行會幫你開一個**獨立的 Python 環境**（venv，virtual environment 的縮寫，就像幫這個專案開一個專用的抽屜，跟系統 Python 分開，互不干擾），然後把 usage 跟它需要的套件裝進去：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

`source .venv/bin/activate` 是「進入這個抽屜」的意思 —— 跑完之後你 terminal 提示字元前面會多一個 `(.venv)`，代表現在 Python 指令會在這個獨立環境裡跑。

## 設定可偵測到的 agent

> 用 .app 的話，第一次打開直接點 popover 上的「設定狀態列」按鈕即可。下面是給從原始碼跑 usage 的開發者用的。

這個指令會設定目前偵測到的 agent：Codex 會更新 `~/.codex/config.toml` 的 `tui.status_line`；如果你也有 Claude Code，會把 usage 的 hook 腳本複製到 `~/.claude/` 裡，再去改 Claude Code 的設定檔，讓它每次刷新狀態列時去叫這個 hook。

```bash
source .venv/bin/activate
python3 main.py --setup
```

**跑完後請重開一次 Codex**。如果有設定 Claude Code，也請重開一次 Claude Code，這樣它才會重新讀 `~/.claude/settings.json` 並刷新一次狀態列（資料這時候才會落到磁碟）。

setup 具體做了什麼：

- 如果有 Codex，在 `~/.codex/config.toml` 設定 `tui.status_line`
- 如果有 Claude Code，把 `usage_hooks/usage_statusline.py` 複製到 `~/.claude/usage-statusline.py`
- 如果有 Claude Code，在 `~/.claude/settings.json` 把 `statusLine` 指向這個 hook
- 如果你本來就有自訂的 Claude Code statusLine，會自動備份到 `settings.usage.previousStatusLine`，不會被蓋掉

要卸載：

```bash
python3 main.py --unsetup
```

unsetup 會把原本的 Codex `status_line` 與 Claude Code `statusLine` 還原回去，並刪掉 Claude hook 跟 `~/.claude/usage-status.json`。

> **備援：手動 curl 安裝**
> 若 .app 的「設定狀態列」按鈕按了沒反應、或你想用指令模式裝，打開 Terminal（終端機）執行以下指令（先下載、確認內容後再執行，比較安全）：
>
> ```bash
> curl -fsSL https://raw.githubusercontent.com/aqua5230/usage/main/scripts/install-hook.sh -o /tmp/usage-install.sh
> cat /tmp/usage-install.sh   # 可先瀏覽腳本內容
> bash /tmp/usage-install.sh
> ```

## 跑起來

### Menu bar 模式（預設、推薦）

啟動後會在 macOS 右上角的選單列常駐，平常只顯示一行小小的百分比；點下去就會展開完整的 popover（彈出小視窗）。

```bash
source .venv/bin/activate
python3 main.py
```

- **選單列那行字長這樣**：`🐾 37%`；如果同時有 Codex 用量，會變成 `🐾 37% · 📜 10%`：

  <img src="menubar.png" alt="menu bar 上方顯示樣式" width="240">

- **點一下會展開 popover**，分四塊：
  1. Claude Code 跟 Codex 的卡片，登入 Antigravity CLI 後還會出現第三張 Antigravity 卡片；每張各有 Session 跟 Weekly 兩條進度條
  2. 專案用量卡：列出近期用量前三名的專案，可點右上角按鈕在「今日 / 7 日 / 月」三段之間切換
  3. 最下面那張小卡是目前速率、同步狀態、今日 token 用量與成本估算（Claude 若 log 有提供實際金額則直接顯示；Codex 成本為依 token 數估算）
  4. 兩顆按鈕：「立即更新」、「結束」
- **面板**：「⚙ 設定 → 更換面板…」會在面板旁開啟名稱清單。點名稱或按上下方向鍵，主面板就會切換。沒看過的新面板會標「新」，並排在最前面。 內建風格包括「預設」（簡潔白色卡片）、「駭客任務」（黑底螢光綠＋數位雨動畫）、「視窗 95」（Windows 95 復古介面）、「復古報紙」（米黃報紙風）、「雲圖觀測」（氣象風玻璃卡片）、「午夜水族箱」（深海動畫）、「稜鏡街機」（彩虹全息動畫）、「黑洞視界」（旋轉吸積盤）、「彩繪玻璃」（鉛條分隔的不規則色塊，隨光線掃過如萬花筒轉動）、「摺紙」（同一版面摺成單色三角紙飛機）、「手繪筆記」（Sketchbook）、「心電圖」（Heart Monitor）、「候鳥遷徙」（暮色天空中 V 字雁陣掠過經緯格線，附航線標籤）、「Catppuccin」（官方配色，四款 flavor 全支援）、「足球主場」——FIFA 轉播 HUD 風格，鮮綠球場、棒人球員追球踢球互動動畫、雙向對戰記分條——以及「蝶類圖鑑」，帶有飄動翅膀動畫的藍曬圖風格蝴蝶標本板。「籃球主場」是兩隊對打的 3D 籃球賽，會顯示 NBA 或 CBA 的真實比分。「足球主場」和「籃球主場」都只有兩隊，沒有 Antigravity 卡片也無法拖曳排序。

  <p align="center">
    <img src="matrix.png" alt="駭客任務面板" width="220">
    &nbsp;&nbsp;
    <img src="cloud_observation.png" alt="雲圖觀測面板" width="220">
    &nbsp;&nbsp;
    <img src="world_cup.png" alt="足球主場面板" width="220">
  </p>

  選擇會記進 `NSUserDefaults`（macOS 內建的偏好設定儲存區），下次開 app 會記得上次選的面板。
- **更新檢查（v0.11.0+）**：usage 最多每 24 小時到 GitHub Releases 查一次新版。從 v0.37.3 起，安裝好的 app 可以自己更新：提醒會列出這版改了什麼，並有「只更新這次」和「以後自動更新」兩個按鈕，關掉的話隔天會再提醒。選了自動更新之後，設定選單的「一般」會出現「自動更新」，可以在那裡關掉。用 uvx 或原始碼安裝的，只會給下載連結。
- **權限提醒**：第一次啟動時，macOS 可能會問你要不要讓它在背景跑，點「允許」就好。

### 終端機 TUI 模式

如果你比較喜歡留在終端機，可以用 TUI（Text-based UI，文字版的圖形介面）模式 —— 畫面全部畫在終端機裡，不開新視窗，靠不停重畫文字模擬動畫效果。會有一個 Claude 的像素藝術 logo、旋轉的 spinner、輪播 Claude Code 那套搞笑 loading 字串，以及跟 menu bar 同樣的兩條進度條：

<p align="center">
  <img src="tui.png" alt="usage TUI 模式畫面" width="480">
</p>

```bash
source .venv/bin/activate
python3 main.py --tui
```

按 `Ctrl+C` 退出。

## 報告與深度分析（CLI）

除了選單列跟 TUI，還有一個分析用的 CLI 進入點 `usage_app/cli.py`，可以匯出 HTML 報告、或在終端機開互動式 dashboard（儀表板，互動式統計面板）：

<p align="center">
  <img src="report.png" alt="HTML 報告畫面：你的 AI 用量回顧" width="520">
</p>

```bash
source .venv/bin/activate

# 互動式 dashboard（自動偵測 Claude / Codex 兩邊用量，用方向鍵切換）
uv run usage

# 只看 Claude Code / 只看 Codex
uv run usage claude
uv run usage codex

# 產生 HTML 報告並用預設瀏覽器打開（預設範圍：近 30 天）
uv run usage report
uv run usage report --today              # 今日
uv run usage report --week               # 本週
uv run usage report --month              # 本月
uv run usage report --all                # 全部資料
uv run usage report --out report.html    # 另存到指定位置

# 純文字統計表
uv run usage daily
uv run usage weekly
uv run usage monthly
```

HTML 報告包含：每日 / 週 / 月 token 與成本走勢、各專案排名、Top 模型分布。右上角的「分享」按鈕可另存 `.html` 或複製檔案路徑，透過 AirDrop / Mail / Slack / iMessage 把報告傳給同事或主管；對方瀏覽器打開即可閱讀。報告內含「隱藏專案名稱」勾選框（預設打勾，隱私優先），勾選後另存的 HTML 會把所有專案名稱替換成 `Project 1 / Project 2 / ...`，不影響當前螢幕顯示。

## 給其他工具讀的配額狀態（`usage status`）

`usage status` 會印出目前 Claude Code 與 Codex 的配額，讓其他工具接得上。它讀取選單列本來就在讀的那些本機檔案。JSON 另外包含 Antigravity 快取與 Grok 本機帳務紀錄；文字摘要維持原樣，不發出網路請求。

```bash
# 一行人類看的摘要
usage status
# claude-code 5h=41.0% 7d=65.0% | codex 5h=? 7d=21.0%

# 機器讀的格式
usage status --json
```

JSON 帶有 `schema_version`，之後格式若有變動，接的人可以據此防呆：

```json
{
  "schema_version": 1,
  "generated_at": "2026-08-14T07:00:00Z",
  "agents": {
    "claude-code": {
      "available": true,
      "five_hour": { "used_percent": 41.0, "resets_at": 1786676400, "resets_in_seconds": 0 },
      "seven_day": { "used_percent": 65.0, "resets_at": 1786788000, "resets_in_seconds": 97200 },
      "model": "claude-opus-5",
      "updated_at": "2026-08-14T06:52:00Z",
      "age_seconds": 480
    },
    "codex": { "available": true, "five_hour": { "used_percent": null, "resets_at": null, "resets_in_seconds": null }, "seven_day": { "used_percent": 21.0, "resets_at": 1787196910, "resets_in_seconds": 506110 }, "model": "", "updated_at": "2026-08-14T06:52:23Z", "age_seconds": 457 },
    "antigravity": {
      "available": true,
      "groups": [
        { "name": "GEMINI MODELS", "five_hour": { "used_percent": 23.7, "resets_in_seconds": 4980 }, "seven_day": { "used_percent": 53.9, "resets_in_seconds": 222180 } }
      ],
      "updated_at": "2026-08-14T06:58:00Z",
      "age_seconds": 120
    },
    "grok": {
      "available": true,
      "period": { "used_percent": 28.0, "resets_at": 1786873200, "resets_in_seconds": 176000 },
      "tier": "XPremium",
      "updated_at": "2026-08-14T06:59:30Z",
      "age_seconds": 30
    },
    "muse": {
      "available": true,
      "five_hour": { "used_percent": 24.0, "resets_at": 1786701600, "resets_in_seconds": 10800 },
      "seven_day": { "used_percent": 42.0, "resets_at": 1787036400, "resets_in_seconds": 345600 },
      "updated_at": "2026-08-14T06:59:00Z",
      "age_seconds": 60
    }
  }
}
```

Muse 只讀 `~/.usage/muse_quota.json`；status 絕不觸發 Muse 探測。`window` 對應 `five_hour`，`weekly` 對應 `seven_day`，`checked_at` 轉成 UTC `updated_at`。快照缺失或無效（含未安裝 Muse）時，回傳 `available: false` 與 `reason: "no_data"`。有效的舊快照仍可讀，重設倒數最低為零。

`resets_in_seconds` 是從 `generated_at` 算到 `resets_at` 還剩幾秒（最小 `0`），`age_seconds` 是 `updated_at` 在 `generated_at` 當下已經過了幾秒；來源欄位是 `null` 時，這兩個也是 `null`。

還讀不到資料的 agent 會回 `"available": false` 加一整組 null，指令本身仍然 exit `0`——沒資料不算錯誤。廠商沒回報的那個視窗會是 `null` 而不是整個欄位消失，接的人不用為了「key 不存在」多寫防呆。

無法取得額度時也會帶 `reason`：載入器沒回傳資料為 `no_data`，拋出例外為 `error`；只有 Antigravity 在額度快取與 CLI OAuth 權杖檔都不存在時回 `not_signed_in`。可用代理的欄位不變；這是新增欄位，`schema_version` 保持 `1`。

Antigravity 的 `groups` 保留快取順序，`weekly` 對應 `seven_day`，`used_percent` 是 `100 - remaining_percent`，取小數一位。倒數以快取的 `fetched_at` 加上 `resets_in_minutes` 計算，再扣掉目前時間，最小為 `0`；沒有重置時間時為 `null`。Grok 的 `period.resets_at` 是 `period_end` 換算的 Unix 秒數，`tier` 是 `subscription_tier`，沒有方案時為 `null`。兩者的 `updated_at` 都保留 `fetched_at` 原字串；快取過舊仍可讀，倒數會歸零。沒資料時，兩者都沿用 Claude/Codex 的完整 unavailable 欄位形狀。

從原始碼安裝的話，可以直接跑 `uv run usage status --json`，或先跑一次 `uv sync` 把 `usage` 指令裝進 PATH。

### Starship

需要 [`jq`](https://jqlang.github.io/jq/)。加進 `~/.config/starship.toml`：

```toml
[custom.claude_quota]
command = 'usage status --json | jq -r ".agents[\"claude-code\"].seven_day.used_percent // \"?\""'
when = true
format = "claude [$output%]($style) "
style = "bold yellow"
```

### tmux

加進 `~/.tmux.conf`：

```tmux
set -g status-interval 60
set -g status-right '#(usage status --json | jq -r ".agents[\"claude-code\"].seven_day.used_percent")%% '
```

## 開機自動啟動

LaunchAgent 是 macOS 內建的背景服務管理器（負責「使用者登入後要幫忙啟動哪些程式」），可以讓 usage 在你登入時自動跑起來，不用每次手動啟動。

**最簡單的做法**：點選單列圖示展開 popover，按「⚙ 設定」按鈕，選單最下面有「開機自動啟動」一項，勾選即可。.app 版與原始碼版皆適用，不需跑任何指令。

下面的腳本是給原始碼使用者的另一種安裝方式：

1. **安裝**：
   ```bash
   ./scripts/install-launchagent.sh
   ```
   這個指令會在 `~/Library/LaunchAgents/` 底下放一份設定檔，然後立刻把 usage 載入起來。

2. **手動啟動（測試用）**：
   ```bash
   launchctl start com.lollapalooza.usage
   ```

3. **查看 log**（log 就是這個服務跑的時候的「日誌」，裡面有訊息跟錯誤紀錄）：
   - 一般訊息：`~/Library/Logs/usage/usage.log`
   - 錯誤訊息：`~/Library/Logs/usage/usage.err.log`

4. **移除**：
   ```bash
   ./scripts/uninstall-launchagent.sh
   ```

## 想先看看 UI 長什麼樣（預覽模式）

還沒裝 hook、或者只想看看介面長什麼樣，可以用假資料（mock data）跑一次：

```bash
# Menu bar 預覽
python3 main.py --mock

# TUI 預覽
python3 main.py --tui --mock
```

## 全部可用參數

- `--setup` / `--unsetup`：設定 / 還原偵測到的 agent（Codex `status_line`；Claude Code `statusLine` hook）。
- `--tui`：強制使用終端機 TUI 模式（不開 menu bar）。
- `--interval N`：UI 多久重新讀一次狀態檔（秒）。最小值 30，預設 60。
- `--mock`：用假資料跑，不讀任何狀態檔。
- `--force-group {0,1,2,3}`：強制指定速率分組（只有 TUI 模式有效）。

## 除錯

想看 usage 內部有沒有吞掉什麼錯誤（例如 OSError，作業系統相關錯誤），啟動時加環境變數：

```bash
USAGE_DEBUG=1 python3 main.py
```

## 語言

usage 會自動偵測 macOS 系統語言，目前支援：

| 系統語言 | 顯示語言 |
|---------|---------|
| 繁體中文 | 繁體中文 |
| 簡體中文 | 简体中文 |
| 日文 | 日本語 |
| 韓文 | 한국어 |
| 其他 | English |

開發或測試時可用環境變數強制指定：

```bash
USAGE_LANG=en python3 main.py      # 英文
USAGE_LANG=ja python3 main.py      # 日文
USAGE_LANG=ko python3 main.py      # 韓文
USAGE_LANG=zh-CN python3 main.py   # 簡體中文
```

## 一些行為說明

- usage 在本機讀取 `~/.claude/usage-status.json`、v0.1.x 留下的 `~/.claude/usag-status.json`、`~/.claude/tt-status.json`，以及 Codex 的 session 檔。網路活動包括：(a) 如果你有使用 Antigravity，其額度來自 Google 的官方額度端點，使用 Antigravity CLI 已儲存的 OAuth 憑證——依據 CLI 版本讀自 macOS Keychain、Windows 認證管理員或本機 token 檔——這是一次額度元資料呼叫；(b) 讀取公開的 Claude 與 Codex Statuspage.io 頁面來標示故障；(c) 首次估算成本時下載 LiteLLM 價格表（快取 7 天，離線也能用 fallback）；(d) v0.11.0 起每天最多一次到 GitHub Releases API 查有沒有新版（可在「⚙ 設定」選單關閉）。
- Claude Code 沒在跑的時候，狀態檔不會更新；但因為實際用量也不會變（除非重置時間到了），所以顯示的數字仍然是有效的；重置時間過了會自動歸零。
- 如果狀態檔超過 6 小時沒被更新過，會在狀態訊息標註 `⚠ usage stale Nm`（N 為實際分鐘數），提示資料可能過時。

## 打包成 .app（不開終端機就能跑）

想要雙擊圖示就跑、不開終端機，可以打包成 macOS 原生 App（.app 就是 macOS 看到的圖示，本質是一個目錄，裡面把程式跟資源打包在一起）：

```bash
./scripts/build_app.sh
```

跑完產物會在 `dist/usage.app`。雙擊或 `open dist/usage.app` 就能跑。

> **打包環境提醒**：本機打包 `.app` 請使用 `uv`（不要用 conda 的 Python）。conda 自帶的 `libffi` / `libsqlite3`（動態程式庫，程式跑時需要載入的共用程式碼）不會被 py2app 自動帶進 `.app`，會導致打出來的 `.app` 一啟動就閃退。CI 打包流程使用 `uv`，已通過測試。

每次發 GitHub Release（push 一個 `v*` 開頭的 tag 時），CI 會自動 build 並把 `usage.app.zip` 附加到 Release 頁面。
