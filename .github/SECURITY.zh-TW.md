# 安全政策

> English version: [SECURITY.md](SECURITY.md)

## 回報安全漏洞

如果你發現 usage 的安全漏洞，**請勿開公開 Issue**。請改用私下管道回報：

📧 **aqua5230@gmail.com**

回報時請盡量包含：

- 受影響的版本（或 commit）
- 重現步驟，或概念驗證（PoC）
- 你評估的影響範圍

本專案為單人維護，我會盡力在合理時間內回覆並處理。修復釋出後會在 release notes 中致謝（除非你希望匿名）。

## 支援版本

usage 採滾動發布，安全修復只針對**最新發布版**。回報前請先確認你使用的是 [最新 release](https://github.com/aqua5230/usage/releases/latest)。

## 安全設計

usage 不上傳、不追蹤、不把你的用量資料外送：你的提示詞、對話內容與用量數字都不會離開你的電腦。

**Claude Code 與 Codex** 的數字來自你本機磁碟上既有的檔案——Claude Code 的狀態列 hook 寫入的狀態檔，以及 Codex 的 session log。

**Antigravity** 額度來自狀態列提供的資料和官方指令 `agy usage`，usage 不會讀取 OAuth 登入憑證。本機快照只存額度、時間與電子郵件的 SHA-256 雜湊值。Antigravity CLI 負責登入與驗證。

**Muse Code** 本機沒有額度檔，所以 usage 用 Muse 自己的 CLI 送出固定提示詞 `Reply with OK only.`，再從它的 JSON 輸出讀額度。連線由 Muse CLI 用你現有的登入完成，每查一次會用掉一點 Muse 額度。usage 本身不直接呼叫任何 Muse 端點。

### 所有對外連線

| 用途 | 端點 | 時機 |
|---|---|---|
| Antigravity 額度 | Antigravity CLI 的 `agy usage --json` | 啟動（最多一次）或開面板時，讀數超過 5 分鐘才查；按「立即更新」時門檻為 1 分鐘。沒有讀數時也可查。 |
| Antigravity 啟動 5 小時計時 | Antigravity CLI 送出固定提示詞 `ok` | 僅在開啟自動計時且符合額度條件時 |
| Antigravity 連線檢查 | `oauth2.googleapis.com:443`（TCP） | 執行額度指令或啟動 5 小時計時前檢查網路 |
| Muse 額度 | 經由 Muse 自己的 CLI：`muse exec --json --no-session-log --disable-web-tools`，在空資料夾執行 | 僅在裝了 Muse、且沒隱藏 Muse 卡片時：還沒有讀數時查一次，之後只在讀數超過 30 分鐘、而且你之後用過 Muse 時才查 |
| 服務狀態警示 | `https://status.claude.com/api/v2/components.json`<br>`https://status.openai.com/api/v2/components.json`<br>`https://status.claude.com/api/v2/incidents.json`<br>`https://status.openai.com/api/v2/incidents.json` | 每 5 分鐘；只有相關元件異常時才讀取事件列表 |
| Token 價目表 | `https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json` | 首次需要時，之後每 7 天 |
| 更新檢查 | `https://api.github.com/repos/aqua5230/usage/releases/latest` | 最多每 24 小時一次，可從選單關閉 |

以上沒有任何一項會夾帶你的用量資料、提示詞或對話內容。狀態、價目表與更新檢查這三個端點都是不帶驗證的單純 GET。

### 憑證存取

Antigravity 的登入狀態由官方指令 `agy login --status` 回報。usage 只保留帳號雜湊，憑證由 Antigravity CLI 管理。
