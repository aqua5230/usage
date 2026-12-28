<p align="center">
  <img src="docs/readme-logo.png" alt="usage logo" width="128">
</p>

# usage

### Your Claude Code, Codex, Antigravity, Grok CLI, and Muse Code quota, always on screen.

`usage` puts your 5-hour and weekly limits in the macOS menu bar or Windows system tray, and turns a quota red as it nears its limit. Hitting the limit halfway through a long refactor is a bad way to find out you were running low. Now you see it coming. There's nothing to run and no page to open.

[繁體中文](docs/README.zh-TW.md) · [简体中文](docs/README.zh-CN.md) · English · [日本語](docs/README.ja.md) · [한국어](docs/README.ko.md) &nbsp;|&nbsp; [Discussions](https://github.com/aqua5230/usage/discussions) &nbsp;|&nbsp; [Landing page](https://getusage.app/) &nbsp;|&nbsp; [Blog](https://getusage.app/blog/)

[Install](#install) · [Features](#what-you-get) · [Side pane](#claude-code-side-pane) · [Themes](#theme-gallery) · [Comparison](#comparison) · [Privacy](#privacy--data-sources) · [Troubleshooting](#troubleshooting)

[![GitHub stars](https://img.shields.io/github/stars/aqua5230/usage?style=flat)](https://github.com/aqua5230/usage/stargazers)
[![CI](https://github.com/aqua5230/usage/actions/workflows/check.yml/badge.svg)](https://github.com/aqua5230/usage/actions/workflows/check.yml)
[![Latest Release](https://img.shields.io/github/v/release/aqua5230/usage)](https://github.com/aqua5230/usage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/usage-cli)](https://pypi.org/project/usage-cli/)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/aqua5230/usage/releases/latest)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/13538/badge)](https://www.bestpractices.dev/projects/13538)

<p align="center">
  <img src="docs/showcase-v3.en.png" alt="usage — Claude Code, Codex, and Antigravity quota pinned to the macOS menu bar" width="820">
</p>

- **Every quota at a glance:** Claude Code, Codex, Antigravity, and Muse Code session and weekly limits with reset countdowns, plus Grok CLI's weekly credit.
- **Reads what's already on your machine:** Claude Code, Codex, Grok CLI, and Muse Code tokens and cost come from local logs. For Antigravity quota, usage tries the CLI first, then the running desktop app on this computer, then Google's official endpoint using the CLI's saved sign-in. These checks make no model calls. Muse quota comes from `muse usage --json` (no model call, Muse 1.4.13+), or from a small background model call through `muse exec` in an empty folder when that has no reading.
- **Warns before tokens go to waste:** The Claude Code status line flags a bloating context window and a cold prompt cache. A banner shows Claude or Codex outages.
- **Helpers inside Claude Code:** A side pane, replies you get on the first read, a progress hand-off for new sessions, and quota-aware planning. All optional.
- **Reports and 27 themes:** HTML reports of token trends and cost, and 27 panel themes to pick from.

## Install

Runs on macOS 12 or newer and Windows 10/11.

### macOS (Homebrew, recommended)

```bash
brew install --cask aqua5230/usage/usage
```

`brew upgrade --cask usage` keeps it current. Prefer a direct download? Get `usage.app.zip` from the [latest release](https://github.com/aqua5230/usage/releases/latest), unzip it, and drag `usage.app` into Applications.

### Windows (portable)

Download `usage-windows.zip` from the [latest release](https://github.com/aqua5230/usage/releases/latest), unzip it, and run `usage.exe`. No installer is needed. See [Windows Support](#windows-support).

### Linux and terminal only (uvx)

```bash
uvx usage-cli
```

Opens the terminal interface with nothing to install; uv prepares Python 3.13 by itself. For a persistent `usage` command, run `uv tool install usage-cli`. On Linux, `usage setup` installs the Claude Code status line too. This path has no menu bar or tray app.

<details>
<summary>First launch blocked by macOS Gatekeeper or Windows SmartScreen?</summary>

- **macOS 15 or later:** open System Settings → Privacy & Security, scroll down, and click **Open Anyway**.
- **macOS 14 or earlier:** right-click `usage.app` in Finder → **Open** once.
- **Windows:** if SmartScreen shows **Windows protected your PC**, click **More info** → **Run anyway**.

Then click the menu bar or tray icon.

</details>

`usage` needs data from at least one of Claude Code, Codex, Antigravity, Grok CLI, or Muse Code, or a running Claude Desktop app.

## First Launch: Set Up the Status Line

If you've used Codex, `usage` picks up its history automatically. For Claude Code, click the **"Set Up Status Line"** button in the app popover to install the sync hook.
Restart the relevant tool afterward (on macOS, fully Cmd+Q Claude Code and re-open it; on Windows, restart your terminal or start a new session).

The same button also sets up a status line for the Antigravity CLI and for Grok CLI when they are installed on your machine, and does nothing at all when they aren't. Any status line you configured there yourself is backed up first and restored when you turn the switch off. The switch is **⚙ Settings → Claude Code → Sync quota via status line**; with it off, the Claude quota stops updating.

On macOS and Windows with Codex 0.172 or later, the switch also makes usage Codex's status line provider: Codex's footer shows the same quota, session, model, cache, and context line as Claude Code, joined onto one row because Codex gives a provider only one. From Codex 0.174 the line splits left and right, and the context warning, a used-up quota window, and the update notice show as colored badges. This turns on Codex's experimental **Custom status line**. If you pick another provider or Codex's default in `/statusline`, usage leaves that choice alone.

Once set up, the bottom of the Claude Code window will show a status line like this:

<p align="center">
  <img src="docs/statusline.en.gif" alt="Claude Code statusLine display (English)" width="900">
</p>

## What You Get

### On Screen

- **Menu bar monitor:** A quota turns red as it nears its limit. Click for the full session, weekly, and per-project breakdown. On macOS, the menu bar keeps at most three tools with the highest Session usage, in Claude → Codex → Antigravity → Grok → Muse order; the panel still shows all tools. When a quota is used up, the menu bar and status line count down to its recovery instead.
- **Quota bars you can read at a glance:** Each quota shows a countdown and the time it resets ("Resets in 2h 15m", 13:40). A thin line on the bar marks how much of the window has passed; if the bar is past the line, you are using quota faster than time is passing. While that AI is working, the bars pulse, or the panel plays its own animation instead.
- **Antigravity card:** Shows the Gemini pool by default. Tap the `Gemini ⇄` tag to switch between Gemini and Claude / GPT. The card remembers your choice. Both pools have weekly and 5-hour limits.
- **Grok CLI card:** The weekly credit percentage from Grok CLI's local debug log. Its tokens also count toward cost and project totals.
- **Muse Code card:** Shows 5-hour (Session) and weekly quota with reset countdowns. Available in every theme except Football Night and Basketball Night, with a menu bar item and optional low, exhausted, and recovered quota notifications. Hidden automatically when Muse is not installed. Tokens and cost still count toward today's cost, project totals, reports, and the CLI.
- **Outage alerts:** An orange-red banner when Claude Code, Claude API, or Codex API is down or degraded, read from their public status pages.
- **Early resets and Codex usage resets:** When a weekly quota resets before its scheduled time, its reset line reads "Reset early · Next in …" for 24 hours. When Codex weekly usage reaches 80%, or an unused Codex usage reset is three days from expiring, the Codex weekly row shows how many usage resets you have ("Usage reset ×1").
- **Context and cache warnings:** The status line nudges you to `/clear` or `/compact` before the context window bloats, and says why the prompt cache missed.
- **Hide what you don't use:** Hide the Claude Code, Codex, Grok CLI, Antigravity, or Muse Code section from the menu bar and panels in one click.

### Inside Claude Code

| Feature | What it does | Default · quota use |
|---------|--------------|---------------------|
| **Progress Concierge** (**Resume Last Session** in the menu) | A new session starts with your last request, uncommitted changes, and unfinished todos already handed to the AI. No `/resume`, no recap. | Off · no extra model calls |
| **Clear Replies** | Claude and Codex answer the way they would after you said "I don't get it": conclusion first, a few plain sentences, details only when you ask, and a plain explanation for any term they can't avoid. Code, commands, and error messages stay as written. | Off · no extra model calls |
| **Side pane** | Quotas, other conversations, and background jobs next to your work. [See the side pane](#claude-code-side-pane). | Off · no extra model calls |
| **Beginner Mode** | For people learning to code who get stuck on terms in AI answers. After Claude Code answers, up to three technical terms appear above the prompt, each with one plain line; terms you mark as understood come back as a multiple-choice quiz 7 days later. Your history stays on your computer and opens with `/terms`; it pauses on its own once the 5-hour quota passes 90%. When Claude edits files, Haiku gets up to 4,000 characters of the changes and highlights one. When a command fails, a card quotes the error and says what it means. | Off · a little Claude quota |
| **Quota-Aware Mode** | When a quota runs low, Claude tells you before a big task that would use it, and lets you do a smaller part or wait for the reset. Claude also gets a short quota overview at the start of each conversation. | Off · no extra model calls |
| **Auto-start 5-hour timer** | Right after a 5-hour quota resets, sends each tool one tiny message so the next window starts counting right away. | Off · negligible quota |
| **Token-waste health check** | A daily scan of your logs for repeated file reads and noisy output. Say "show me" and the AI walks you through fixes. | Comes with Progress Concierge · no extra model calls |

### Reports and More

- **HTML reports:** Daily and weekly token trends, project rankings, cost, and a Year in Review with a contribution heatmap. Export .html, .csv, or .png fully offline, with optional project-name masking. It also makes an image of your past year to share, in 28 designs that match the panels. If you hand work from Claude Code to Codex or Antigravity, the report shows which conversations used how much of each weekly quota.
- **Terminal integration:** `usage status --json` hands your Claude Code, Codex, Antigravity, Grok, and Muse quota to Starship, tmux, or your own scripts. [Ready-made snippets](docs/DEVELOPMENT.md#quota-status-for-other-tools-usage-status).
- **AI tool release notes:** A public [page](https://getusage.app/blog/updates/), updated daily, of changes to Claude Code, Codex, Antigravity, Grok Build, Muse Code, GitHub CLI, and usage itself, with plain-language summaries in English and Traditional Chinese.
- **Your layout:** Drag the panel anywhere and drag quota cards to reorder them. **⚙ Settings → Switch Panel…** opens a list of names beside the panel. Click a name or use the Up and Down arrow keys to switch panels right away. Unseen new panels are marked **New** and appear at the top. The UI follows your system language (Traditional Chinese, Simplified Chinese, English, Japanese, or Korean), or pick one from the **Language** menu. With four or more quota cards visible, all cards switch to a compact layout; three or fewer keep the usual layout.
- **Plush Pals collection:** The Plush Pals theme hides 12 extra pals. From December 1, one unlocks each week and hops into the line the next time you open the panel. Every pal you meet is filed into a collector's book.
- **Share cards (macOS):** Turn today's usage, or a hidden pal you found, into a picture card for Threads, X, the clipboard, or Downloads. The usage card leaves out project names and costs, and works on every panel except Football Night and Basketball Night.

<details>
<summary>Thresholds, versions, and fine print</summary>

- **Context colors:** The context figure turns yellow at 50% or 200K tokens and red at 80% or 400K tokens, whichever comes first. The nudge appears at 70%, or earlier when the context is filling fast; on a 1M window it appears at 500K tokens. If Claude Code is set to auto-compact before the window is full (400K by default on 1M models), the figure stays yellow until 400K and a yellow reminder appears at 80% of that point. When the color changes, the status line shows the image count and the estimated share of files and command output.
- **Prompt cache:** The hit rate needs Claude Code 2.1.251 or newer. For 10 minutes after a miss, the status line says why — the model changed, the tools changed, you sat idle past the 5-minute TTL, and so on; that needs 2.1.260 or newer. On older versions those parts don't appear.
- **Notifications:** Opt in to system notifications for quota limits and recoveries. Pick the alert levels under **Usage Alert Notifications → Alert thresholds**: 50%, 70%, 80%, 90%, or 95% (90% by default). You are also told once when a weekly quota resets early, and three days before an unused Codex usage reset expires.
- **Antigravity card:** Refreshed every few minutes. It appears in every theme except Football Night and Basketball Night, which have room for two teams: Claude Code and Codex. Hide either one, and Antigravity, Grok, or Muse takes its place.
- **Outage alerts:** Antigravity isn't covered; it has no public status page.
- **Token-waste health check:** It also flags polluter directories and noisy Bash output.
- **Linux:** CI verifies `usage setup` on Ubuntu.
- **Progress Concierge:** When you `/resume` a conversation that sat long enough for its cache to expire, it warns how many tokens the next message will re-send and suggests `/compact` first.
- **Beginner Mode (macOS and Windows):** Terms appear above the prompt in your UI language. Press 4–6 to mark one term understood, or 9 for all three; skipped terms come back after 1, 3, then 7 days. Understood terms return as a one-question multiple-choice quiz 7, 21, then 60 days later, at most one a day, and a wrong answer puts the term back in the hints. `/terms` opens your term and highlight history. Picking terms asks Claude Haiku through your Claude Code, and pauses while your 5-hour quota is at 90% or more. If Claude edits files, the same request sends up to 4,000 characters of those changes to Haiku to explain one change or ask a short question. Press 7 to see or hide the code. You can skip the highlight or press 0 to dismiss it.
- **Quota-Aware Mode (macOS and Windows):** Claude Code gets one line with what is left and when it resets when a 5-hour quota passes 80%, 90%, or 95%, or a weekly quota passes 95%. It covers Claude Code, Codex, Antigravity, and Muse, says each level once per conversation, tells Claude once when a quota it warned about resets, and treats each quota and model group separately, so a used-up one only matters for work that runs on it. Official Claude Code / Claude API or Codex API incidents and recovery also notify Claude, once per status change in each conversation. Claude also gets a short quota overview at the start of each conversation. After `/login` changes accounts, Claude hears once that earlier Claude Code quota notices no longer apply. New models and Antigravity quota groups from the last seven days are also shared once per conversation, along with whether the price table knows them.
- **Auto-start 5-hour timer:** Claude gets Haiku, Antigravity gets Gemini 4 Hydrogen Low, and Codex gets its cheapest model. The quota used is negligible. The Claude and Codex pings skip your own hooks and stay out of `claude --resume` and `codex resume`.
- **Panel:** It stays put when another app takes focus; a second click on the menu bar icon, or Escape, closes it. Card order is shared across every theme with quota cards (all except Football Night and Basketball Night) and survives restarts.
- **HTML reports:** See which conversations used the most of each weekly quota, listed by the names Claude Code gave them. Masking covers those titles too.
- **AI tool release notes:** Unreviewed items show the original source text. The full history is kept.
- **Release notes:** The first launch after an update shows what changed in that version, once, in your UI language. Fresh installs skip it.

</details>

## Claude Code Side Pane

See your quota, other conversations, and background jobs without leaving Claude Code. Available on macOS and Windows.

<p align="center"><img src="docs/side-pane.en.png" alt="Claude Code side pane showing quotas, conversations, and background jobs" width="626"></p>

**What you’ll see**

- **Quotas:** Your 5-hour and weekly limits.
- **Claude conversations:** Conversations waiting for your permission or MCP input are marked in yellow.
- **Conversation notifications:** A notification, starting with the project name, appears when another Claude conversation finishes or starts waiting for you.
- **Latest reply:** Each conversation row shows the latest assistant reply on its second line.
- **Cache countdown:** Each idle or waiting conversation shows how long its prompt cache stays warm (for example "cache 3:42"), yellow in the last minute and "cache cold" once it lapses.
- **Background jobs:** Includes subagents started by Claude with the Agent tool and their status.

**How to enable**

1. In the usage menu bar menu (macOS) or system-tray menu (Windows), open the **Claude Code** submenu and check **Side pane**.
2. Open a new conversation or run `/reload-plugins`.
3. At terminal widths ≥144 columns, the pane opens on the right automatically. In narrower terminals, enter `/usage-dash`.

<details>
<summary>Compatibility and updates</summary>

- Requires a recent Claude Code with mod support; tested with 2.1.354.
- The pane docks on the right only in Claude Code's fullscreen layout; otherwise it appears above the prompt. On Windows, enabling the pane turns the fullscreen layout on as well, and turning the pane off switches it back.
- The built-in macOS Terminal supports only 256 colors and may show a gray background. Select an ANSI dark theme in `/config`.
- When the usage app starts, it automatically updates an enabled pane to the bundled version.

</details>

## Theme Gallery

Switch between **27 visual themes** directly from the UI:

<p align="center">
  <img src="docs/gallery.en.png" alt="Christmas Eve theme · Phoenix theme · Football Night theme · Sketchbook theme" />
</p>

<details>
<summary>See the other 23 themes</summary>

<p align="center">
  <img src="docs/classic.en.png" width="24%" align="top" alt="Classic theme" />
  <img src="docs/matrix.en.png" width="24%" align="top" alt="Matrix theme" />
  <img src="docs/win95.en.png" width="24%" align="top" alt="Windows 95 theme" />
  <img src="docs/newspaper.en.png" width="24%" align="top" alt="Newspaper theme" />
  <img src="docs/cloud_observation.en.png" width="24%" align="top" alt="Cloud Observation theme" />
  <img src="docs/aquarium.en.png" width="24%" align="top" alt="Midnight Aquarium theme" />
  <img src="docs/prism_arcade.en.png" width="24%" align="top" alt="Prism Arcade theme" />
  <img src="docs/stained_glass.en.png" width="24%" align="top" alt="Stained Glass theme" />
  <img src="docs/origami.en.png" width="24%" align="top" alt="Origami theme" />
  <img src="docs/black_hole.en.png" width="24%" align="top" alt="Black Hole theme" />
  <img src="docs/lepidoptera.en.png" width="24%" align="top" alt="Lepidoptera theme" />
  <img src="docs/migration.en.png" width="24%" align="top" alt="Migration theme" />
  <img src="docs/catppuccin.en.png" width="24%" align="top" alt="Catppuccin theme" />
  <img src="docs/heart_monitor.en.png" width="24%" align="top" alt="Heart Monitor theme" />
  <img src="docs/maple.en.png" width="24%" align="top" alt="Maple Dusk theme" />
  <img src="docs/felt.en.png" width="24%" align="top" alt="Plush Pals theme" />
  <img src="docs/skyline.en.png" width="24%" align="top" alt="Skyline theme" />
  <img src="docs/snow_village.en.png" width="24%" align="top" alt="Snow Village theme" />
  <img src="docs/firefly_forest.en.png" width="24%" align="top" alt="Firefly Forest theme" />
  <img src="docs/sun_moon_lake.en.png" width="24%" align="top" alt="Sun Moon Lake theme" />
  <img src="docs/sky_lanterns.en.png" width="24%" align="top" alt="Sky Lanterns theme" />
  <img src="docs/shoji.en.png" width="24%" align="top" alt="Shoji theme" />
  <img src="docs/basketball.en.png" width="24%" align="top" alt="Basketball Night theme" />
</p>

</details>

## Comparison

As of December 2026. ccusage and TokenTracker read many more AI tools; `usage` focuses on five and their quotas.

| Feature | usage | ccusage | TokenTracker |
|---------|:-----:|:-------:|:------------:|
| Menu bar or system tray app | macOS, Windows | — | macOS, Windows, Linux |
| Token and cost reports | ✅ | ✅ | ✅ |
| Live 5-hour and weekly quota | ✅ | Estimated Claude 5-hour blocks only | ✅ |
| Muse Code quota | ✅ | — | ✅ |
| Service status from official status pages | Claude, Codex | — | 8 providers |
| Claude Code helpers (Clear Replies, Progress Concierge, Beginner and Quota-Aware modes, side pane, health check) | ✅ | — | — |
| AI tool release notes | ✅ | — | — |
| Open-source license | AGPL-3.0 | MIT | MIT |

## When usage Isn't the Right Fit

- You only live in the terminal and don't want another menu bar icon running in the background — a one-off CLI check fits better.
- You don't use Claude Code, Codex, Antigravity, Grok CLI, Muse Code, or Claude Desktop — there's no usage data for `usage` to read.
- You want a menu bar on Linux. Only macOS and Windows have one today, though the terminal interface (`uvx usage-cli`) runs on Linux.

## Windows Support

Windows has the full core experience: the system-tray UI with the same 27 themes as macOS, the Claude Code status-line hook, and Codex history parsing all work natively. The tray UI requires Microsoft Edge WebView2 Runtime, which is normally included with Windows 10 and 11.

<details>
<summary>Tray icon, taskbar label, and other differences</summary>

The system-tray icon shows the remaining session quota percentage for Claude or Codex. Choose **Tray Display Source → Claude Code / Codex** in the right-click menu or panel menu; the change applies immediately and survives restarts (default: Claude). If Codex has no session window, the icon uses its weekly quota instead and the tooltip identifies that window. Missing quota data shows `--`. The tooltip lists the tools whose cards are shown, with the selected source first and always included; Windows caps a tooltip at 127 characters, so a long list is cut short. Left-click opens the quota themes in WebView2. Right-click also provides **Switch Panel…**, Reset Panel Position, and Quit. Refresh, launch at login, and update checks are in the panel menu.

Enable **Show Taskbar Quota** in either menu for a transparent `Codex: 92% left` label inside the taskbar, immediately left of the notification area. It follows taskbar position, scaling, and light/dark theme, and hides during fullscreen use or taskbar auto-hide. Click the label to open the panel. If buttons leave insufficient space, it moves just outside the taskbar. The normal app icon remains as a menu entry point; the label follows the selected source and quota window. Right-click the label to open the same menu as the tray icon. **Taskbar Services** shows up to four services at once, and **Tray Number** switches between quota left and quota used. When the quota is used up, the label counts down to its recovery.

The panel opens at the bottom-right of the working area rather than next to the tray icon, and update prompts use a system Yes/No dialog.

Windows PowerShell 5.1 garbles non-ASCII text when you save command output with `>`. Run `[Console]::OutputEncoding = [Text.Encoding]::UTF8` in that window first.

</details>

## Troubleshooting

If the menu bar shows `--`, it's usually not broken — there's just no local data yet.

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Menu bar shows `--` | No data yet, or Claude Code hook not refreshed | Run one Codex conversation. For Claude Code, click "Set Up Status Line" (from source: `python3 main.py --setup`) |
| `ImportError` from `main.py` inside `usage.app` | The bundled `main.py` needs the bundle's own interpreter and cannot be run by hand | Don't run that copy. Click "Set Up Status Line" in the app, or clone the repo to run from source |
| Accidentally hit "Quit" | Process terminated | Relaunch `usage.app` from Spotlight or Applications. (`launchctl start com.lollapalooza.usage` only works if you enabled Launch at Login.) |
| Status says "N minutes stale" | Claude Code isn't running | Open Claude Code and let it run |
| Codex section is empty | No Codex history found | Run a Codex conversation to generate logs |
| Today's cost shows $0.00 | Model pricing missing | Delete `~/.usage/pricing_cache.json` or check `USAGE_DEBUG=1` |
| Antigravity card is missing | The desktop app is closed and the CLI is unavailable | Open Antigravity and leave it running, or install and sign in to the CLI |

## Privacy & Data Sources

- **Local logs:** Claude Code, Codex, Grok CLI, and Muse Code token and cost numbers are read from log files on your machine. Their contents are never uploaded.
- **Claude Desktop:** Without the Claude Code CLI or a status line, keep Claude Desktop open and `usage` reads its local plan-usage history. No cookies, login tokens, or API calls are needed. Reset times appear only when its local cache confirms them; they are never estimated.
- **Antigravity**, only if you use it, needs network access. For its quota, usage first runs `agy -p /usage` without calling a model. If the CLI is unavailable or the query fails, usage asks the running Antigravity desktop app over `127.0.0.1`, an address that stays on your computer. If that fails too, usage connects to Google's official quota endpoint with the OAuth credential the CLI saved at sign-in. Depending on the CLI version, usage reads the credential from macOS Keychain, Windows Credential Manager, or a local token file. `usage` never writes that credential back and keeps any refreshed access token in memory only; the call itself reads quota metadata.
- **Muse quota:** Muse stores no quota file locally. `usage` first runs `muse usage --json` (supported from Muse 1.4.13, no model call) and saves the returned quota to `~/.usage/muse_quota.json`. If no reading is available, it falls back to `muse exec` in an empty folder with `--no-session-log` through Muse's own sign-in, which connects to Muse and makes a small model call using a little Muse quota. With Muse installed and a conversation available, it fetches the first snapshot. Once the snapshot is over 5 minutes old, it reruns `muse usage --json`, at most every 5 minutes; only a snapshot over 30 minutes old with a newer Muse conversation can lead to the `muse exec` fallback. After a failed `muse exec` check, it waits at least 30 minutes and requires new Muse usage before retrying. When `muse usage --json` reports that the account has no subscription allowance, `usage` deletes the snapshot and the card disappears. Hide its card under **Hide Sections**.
- **Codex quota and usage resets:** If the Codex CLI is installed, `usage` starts `codex app-server` at most every 30 minutes, or when you click Refresh Now or open a report, and asks it for your current quota and usage resets (`account/rateLimits/read`), which it reads from your Codex account. The quota includes usage from your other computers and the web. No model call and no quota are used. The result is saved to `~/.usage/codex_reset_credits.json`.
- **Other background network activity:** Public Claude and Codex status pages to flag outages, a public model-pricing table to estimate cost (built-in prices are used offline), and an occasional GitHub check for a new version. With the Football Night or Basketball Night panel open, usage fetches football or basketball scores from SportScore without sending usage data. You can turn scores off in the settings menu. Closing the panel stops score requests.
- **Beginner Mode**, only if you turn it on, sends Claude Code's latest answer to Claude Haiku through your own Claude Code sign-in to pick terms. To pick a highlight, Haiku also receives that turn’s code changes (up to 4,000 characters) and the non-read-only commands Claude ran (up to 1,500 characters), when available. If Claude edited files or ran any of those commands, Haiku also receives up to 6,000 characters of your request. When a command fails, Haiku receives one line of the error (up to 200 characters), at most two per turn. Your term list, highlight history, and Haiku token counts stay in `~/.usage/glossary.json`.
- **Long-term history:** Claude Code deletes transcripts older than 30 days by default. While the app runs, `usage` saves daily totals to `~/.usage/usage_snapshot.json` and `~/.usage/year_ledger.json` every 6 hours, so reports keep older days. Nothing leaves your machine. When you move to a new computer, copy the whole `~/.usage/` folder too.

<details>
<summary>How Claude Desktop quota is read</summary>

When Claude Code quota files are unavailable, `usage` reads Claude Desktop's local `plan-usage-history.json`, including Microsoft Store installations on Windows. When a recent response in its local Chromium HTTP cache matches the organization, `usage` also reads the exact session and weekly reset times. Three Chromium cache formats are read: the block-file cache, the simple cache used by current macOS versions of Desktop, and the SQL cache used by current Windows versions, which Desktop may lock while it is open. If the history file is missing, `usage` reads the quota from that cache alone, but only for the organization Claude Code is signed in to and only from a response less than 24 hours old. Newer cached observations take precedence over throttled history samples; older cache must match the percentages. Missing, unsupported, expired, or inconsistent cache data leaves the countdown unknown.

Desktop samples normally update every 5–15 minutes. The panel shows the observation age, marks it stale after 30 minutes, and stops displaying it after 24 hours. A 5-hour reading older than 5 hours with no known reset time is hidden. When Claude Code is signed in, only its organization's samples are used; otherwise the most recent sample is used. Custom desktop profiles are not discovered. These quota caches contain no per-project token counts. Desktop sessions that also write compatible Claude Code logs under `~/.claude/projects/` are counted by the existing project/token reports.

</details>

### Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

Team roles:

- Committers and reviewers: [aqua5230](https://github.com/aqua5230)
- Approvers: [aqua5230](https://github.com/aqua5230)

Privacy policy: this program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it. See [Privacy & Data Sources](#privacy--data-sources) for the network calls `usage` makes on your behalf and how to avoid them.

## Development

Building from source, configuring custom agents, or running the terminal TUI? See the **[development docs](docs/DEVELOPMENT.md)**.

## License

Licensed under AGPL-3.0-only (see [LICENSE](LICENSE)). If you fork or redistribute a modified version, please credit the original author and link back to:
https://github.com/aqua5230/usage
