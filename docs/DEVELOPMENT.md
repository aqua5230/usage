# Development

[Traditional Chinese](DEVELOPMENT.zh-TW.md) · English

Everything you need to run usage from source, use the TUI / CLI, configure detected agents, and build a `.app`. If you just want to install and use it, the [README](../README.md) is enough.

## How it gets the data

Claude Code and Codex numbers come from local files those tools already write. Antigravity quota is not on disk, so usage fetches it from Google's quota endpoint using the OAuth credential the Antigravity CLI stores (macOS Keychain / Windows Credential Manager), refreshing the access token via `https://oauth2.googleapis.com/token` when it expires. Other network activity includes: (1) to estimate Codex costs, usage needs a token pricing table — if no local cache exists (`~/.usage/pricing_cache.json`), usage shows the estimate immediately with a built-in fallback price, then tries to download and cache the public [LiteLLM pricing JSON](https://github.com/BerriAI/litellm) in the background, refreshing it again after 7 days. If the download fails, usage percentage display is unaffected, and pricing updates automatically once the network succeeds. (2) Starting in v0.11.0, usage pings the GitHub Releases API at most once per 24h to check for new versions (toggleable from the "⚙ Settings" menu). (3) The public Claude and Codex Statuspage `components.json` feeds, polled every 5 minutes for Claude Code / Claude API and Codex API to raise the service-status banner; `incidents.json` is read only when a watched component is abnormal. The full list of outbound requests lives in [SECURITY.md](../.github/SECURITY.md).

### Claude Code usage

usage installs a small **statusLine hook** — a script that Claude Code automatically pipes data into every time it refreshes its status line. The flow:

1. Claude Code refreshes the status line and packages usage info (5-hour percentage, 7-day percentage, etc.) as JSON.
2. It pipes that JSON to the hook via stdin.
3. The hook writes the JSON to `~/.claude/usage-status.json`.
4. The usage UI reads that file.

Since both sides look at the same source data, **the numbers match exactly what Claude Code itself shows**.

```mermaid
flowchart LR
    A[Claude Code main process] -->|pipes JSON to stdin<br/>on every statusLine refresh| B[usage-statusline.py<br/>hook script]
    B -->|writes| C[(~/.claude/<br/>usage-status.json)]
    D[usage menu bar / TUI] -->|reads| C
    D -->|renders| E[macOS menu bar]
```

Read priority:

1. `~/.claude/usage-status.json` — written by the hook usage installs.
2. `~/.claude/usag-status.json` — automatic v0.1.x legacy fallback; new users should not encounter this.
3. `~/.claude/tt-status.json` — read-only, migration-only fallback for users coming from the third-party tool [stormzhang/token-tracker](https://github.com/stormzhang/token-tracker).
4. `cachedUsageUtilization` in `~/.claude.json` — Claude Code's cached quota.
5. The desktop app's local `plan-usage-history.json` — used when no Claude Code source is usable, without credentials or network access.

The hook updates only when Claude Code draws a status line. IDE extensions and Cowork do not draw one. If the hook has reported no new quota for more than 15 minutes and `~/.claude.json` has newer quota for the same account, usage switches to the cache, which can lag by about 20–30 minutes. If the account recorded by the hook differs from the signed-in account, usage discards the hook data.

The same desktop profile's local HTTP cache can supply exact reset times when its organization and observations match. Missing or unusable cache leaves reset times unknown (`None`); usage never invents them.

### Codex usage

Codex CLI doesn't expose a statusLine hook, so usage takes a different route: it scans the conversation logs Codex CLI leaves on disk (`~/.codex/sessions/*.jsonl`). Codex writes `rate_limits` data directly into each log entry — usage reads those fields to get the 5-hour and 7-day quota percentages directly. Today's token count and cost are summed from the token usage recorded in the same files.

Note that Codex only writes `rate_limits` into its logs **intermittently** — unlike Claude Code, it has no live status-line reporting — so this number can **lag your real usage** (and anything you do on the web never reaches the local files at all). When the local snapshot is older than 15 minutes, the Codex card shows an "about N minutes ago" tag to flag that it's stale.

If Codex isn't installed or the directory doesn't exist, that part of the UI hides itself and Claude Code stats continue to work normally.

## Download

```bash
git clone https://github.com/aqua5230/usage.git
cd usage
```

If you don't use git, go to the [GitHub project page](https://github.com/aqua5230/usage), click the green **Code → Download ZIP**, then `cd` into the unzipped folder.

## Set up the environment

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

This creates an isolated Python environment (`.venv`) for the project, activates it, and installs usage plus its dependencies into it.

## Set up detected agents

> Using the .app? Click the "Set Up Status Line" button in the popover on first launch instead. The steps below are for developers running usage from source.

This command configures detected agents: Codex gets `tui.status_line` in `~/.codex/config.toml`; if Claude Code is present, usage also copies the hook script into `~/.claude/` and updates Claude Code settings to point at it.

```bash
source .venv/bin/activate
python3 main.py --setup
```

**Restart Codex once after running this**. If Claude Code was configured, restart Claude Code too so it re-reads `~/.claude/settings.json` and refreshes its status line.

What `--setup` does in detail:

- Configures `tui.status_line` in `~/.codex/config.toml` when Codex is detected.
- If Claude Code is present, copies `usage_hooks/usage_statusline.py` to `~/.claude/usage-statusline.py`.
- If Claude Code is present, points `statusLine` in `~/.claude/settings.json` at that hook.
- If you already had a custom Claude Code `statusLine`, it is backed up to `settings.usage.previousStatusLine` so nothing is overwritten.

To uninstall:

```bash
python3 main.py --unsetup
```

`--unsetup` restores the original Codex `status_line` and Claude Code `statusLine`, then removes the Claude hook and `~/.claude/usage-status.json`.

> **Fallback: install via curl**
> If the in-app "Set Up Status Line" button doesn't work or you prefer the command line, run the following in Terminal (download first, inspect, then run):
>
> ```bash
> curl -fsSL https://raw.githubusercontent.com/aqua5230/usage/main/scripts/install-hook.sh -o /tmp/usage-install.sh
> cat /tmp/usage-install.sh   # review the script before running
> bash /tmp/usage-install.sh
> ```

## Run modes

### Menu bar mode (default)

Stays in the macOS menu bar with a short percentage readout. Click it to open the full popover.

```bash
source .venv/bin/activate
python3 main.py
```

  <img src="menubar.png" alt="menu bar display" width="240">

- **Click the icon to expand the popover.** It has four sections:
  1. Cards for Claude Code and Codex, plus a third Antigravity card once you've signed in to the Antigravity CLI. Each shows Session and Weekly progress bars with reset countdowns.
  2. A projects card listing the top three projects by usage. Click the button in the top-right corner to cycle between today / 7-day / monthly views.
  3. A footer card showing current rate, sync status, and today's token usage and cost estimate (Claude uses the actual `costUSD` from its log when available; Codex cost is estimated from token count × pricing table).
  4. Two buttons: "Refresh now" and "Quit".
- **Panel**: **⚙ Settings → Switch Panel…** opens a list of names beside the panel. Click a name or use the Up and Down arrow keys to switch panels right away. Unseen new panels are marked **New** and appear at the top. Built-in styles include **Default** (clean light cards), **Matrix** (neon green digital rain), **Windows 95** (retro Win95 interface), **Vintage Newspaper** (aged newsprint), **Cloud Observation** (weather-station glass cards), **Midnight Aquarium** (deep-sea animation), **Prism Arcade** (rainbow holographic animation), **Black Hole** (rotating accretion disk), **Stained Glass** (irregular color fields behind leaded dividers, turning like a kaleidoscope under a light sweep), **Origami** (the same layout folded into monochrome triangular paper planes), **Sketchbook**, **Heart Monitor**, **Migration** (a dusk sky where V-shaped flocks cross a latitude-and-longitude grid under route labels), **Catppuccin** (the official palette, all four flavors), **Soccer Night** — FIFA broadcast HUD with a green pitch, stick-figure players that chase and kick the ball, and bidirectional duel bars instead of standard progress bars — and **Lepidoptera**, a blueprint-style butterfly specimen board with drifting wing animations. **Basketball Night** plays a 3D game between two teams and shows real NBA or CBA scores. Soccer Night and Basketball Night have two teams, with no Antigravity card or drag-to-reorder.

  <p align="center">
    <img src="matrix.en.png" alt="matrix panel" width="220">
    &nbsp;&nbsp;
    <img src="cloud_observation.en.png" alt="cloud observation panel" width="220">
    &nbsp;&nbsp;
    <img src="world_cup.en.png" alt="world cup 2026 panel" width="220">
  </p>

  Your choice is persisted via `NSUserDefaults`, so the last selected panel survives restarts.
- **Update check (v0.11.0+)**: usage checks GitHub Releases for a newer version at most once every 24 hours. Since v0.37.3, an installed app can update itself: the notice shows what changed and offers **Update This Time** or **Update Automatically**. Closing it brings the notice back the next day. Once chosen, **Update automatically** appears under "General" in the settings menu, where it can be turned off. Installs from uvx or source get a download link instead.
- **Permissions:** on first launch, macOS may ask whether to allow background execution. Click Allow.

### Terminal TUI mode

If you'd rather stay in a terminal, run the Rich Live TUI — everything draws inside your terminal window via repeated text repaints. You get a pixel-art Claude logo, a spinner, a rotating set of Claude Code's playful loading phrases, and the same two progress bars as the menu bar popover:

<p align="center">
  <img src="tui.png" alt="usage TUI mode" width="480">
</p>

```bash
source .venv/bin/activate
python3 main.py --tui
```

Press `Ctrl+C` to exit.

## Reports and deep analytics (CLI)

Beyond the menu bar and TUI, there's an analytics CLI entrypoint `usage_app/cli.py` for exporting HTML reports or running an interactive terminal dashboard:

<p align="center">
  <img src="report.en.png" alt="HTML report screen: Your AI Usage Recap" width="520">
</p>

```bash
source .venv/bin/activate

# Interactive dashboard (auto-detects Claude / Codex; arrow keys switch between agents)
uv run usage

# Single-agent dashboard
uv run usage claude
uv run usage codex

# Generate an HTML report and open it in your default browser (default range: last 30 days)
uv run usage report
uv run usage report --today              # today
uv run usage report --week               # this week
uv run usage report --month              # this month
uv run usage report --all                # all data
uv run usage report --out report.html    # save to a specific path

# Plain-text tabular stats
uv run usage daily
uv run usage weekly
uv run usage monthly
```

The HTML report covers daily / weekly / monthly token + cost trends, per-project rankings, and top-model distribution. The top-right Share button lets you save a copy as `.html` or copy the file path to send via AirDrop / Mail / Slack / iMessage — recipients open it in any browser. The built-in "Hide project names" toggle (on by default, privacy-first) swaps every project name to `Project 1 / Project 2 / ...` before the file is saved, while the on-screen view is unaffected.

## Quota status for other tools (`usage status`)

`usage status` prints the current Claude Code and Codex quota so other tools can read it. It reads the same local files the menu bar uses. JSON also includes the Antigravity cache and Grok local billing log; the text summary stays unchanged. No network requests are made.

```bash
# One-line human-readable summary
usage status
# claude-code 5h=41.0% 7d=65.0% | codex 5h=? 7d=21.0%

# Machine-readable
usage status --json
```

The JSON carries a `schema_version` so consumers can guard against future changes:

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

Muse reads only `~/.usage/muse_quota.json`; status never runs a Muse probe. `window` maps to `five_hour`, `weekly` to `seven_day`, and `checked_at` to UTC `updated_at`. Missing or invalid snapshots report `available: false` with `reason: "no_data"`, including when Muse is not installed. Valid stale snapshots remain readable; reset countdowns stop at zero.

`resets_in_seconds` counts down from `generated_at` to `resets_at` (floored at `0`), and `age_seconds` is how old `updated_at` was at `generated_at`; both are `null` when their source field is.

An agent with no readable data yet reports `"available": false` with null fields, and the command still exits `0` — missing data is not an error. A window that the provider doesn't report is `null` rather than absent, so consumers never have to guard against a missing key.

Unavailable agents also include `reason`: `no_data` when the loader returns nothing, `error` when it raises, or (Antigravity only) `not_signed_in` when both cached quota and the CLI OAuth token file are absent. Available agents stay unchanged; this additive field keeps `schema_version` at `1`.

Antigravity preserves cache order in `groups`, maps `weekly` to `seven_day`, and computes `used_percent` as `100 - remaining_percent`, rounded to one decimal. Its countdown uses cached `fetched_at` plus `resets_in_minutes`, minus the current time, floored at `0`; an unknown reset is `null`. Grok converts `period_end` to Unix seconds in `period.resets_at` and exposes `subscription_tier` as `tier` (`null` when absent). Both preserve the original `fetched_at` string as `updated_at`; stale cache data remains readable with elapsed countdowns at zero. When unavailable, both use the complete Claude/Codex unavailable field shape.

If you installed from source, either run it as `uv run usage status --json` or `uv sync` once to get the `usage` command on your PATH.

### Starship

Requires [`jq`](https://jqlang.github.io/jq/). Add to `~/.config/starship.toml`:

```toml
[custom.claude_quota]
command = 'usage status --json | jq -r ".agents[\"claude-code\"].seven_day.used_percent // \"?\""'
when = true
format = "claude [$output%]($style) "
style = "bold yellow"
```

### tmux

Add to `~/.tmux.conf`:

```tmux
set -g status-interval 60
set -g status-right '#(usage status --json | jq -r ".agents[\"claude-code\"].seven_day.used_percent")%% '
```

## Auto-start on login

A LaunchAgent (the macOS service that handles "what should start when this user logs in") makes usage start automatically.

**Easiest way:** click the menu bar icon to open the popover, press the "⚙ Settings" button, and tick "Launch at Login" at the bottom of the menu. Works for both the .app and source builds — no Terminal needed.

The script below is an alternative install method for source users:

1. **Install:**
   ```bash
   ./scripts/install-launchagent.sh
   ```
   This drops a plist into `~/Library/LaunchAgents/` and loads usage immediately.

2. **Manual start (for testing):**
   ```bash
   launchctl start com.lollapalooza.usage
   ```

3. **Logs:**
   - stdout: `~/Library/Logs/usage/usage.log`
   - stderr: `~/Library/Logs/usage/usage.err.log`

4. **Uninstall:**
   ```bash
   ./scripts/uninstall-launchagent.sh
   ```

## Preview mode (no install required)

If you haven't installed the hook yet, or you just want to see what the UI looks like, run with fake data:

```bash
# Menu bar preview
python3 main.py --mock

# TUI preview
python3 main.py --tui --mock
```

## Options

- `--setup` / `--unsetup` — configure or restore detected agents (Codex `status_line`; Claude Code `statusLine` hook).
- `--tui` — force terminal TUI mode (no menu bar).
- `--interval N` — how often (seconds) the UI re-reads the status file. Minimum 30, default 60.
- `--mock` — use fake data; don't read any status file.
- `--force-group {0,1,2,3}` — force a specific rate group (TUI only).

## Debug

To see internal warnings (e.g. swallowed `OSError`s), set:

```bash
USAGE_DEBUG=1 python3 main.py
```

## Language

usage auto-detects the macOS system language. Supported languages:

| System language | Display |
|----------------|---------|
| Traditional Chinese | 繁體中文 |
| Simplified Chinese | 简体中文 |
| Japanese | 日本語 |
| Korean | 한국어 |
| Any other | English |

To force a specific language during development or testing:

```bash
USAGE_LANG=en python3 main.py      # English
USAGE_LANG=ja python3 main.py      # Japanese
USAGE_LANG=ko python3 main.py      # Korean
USAGE_LANG=zh-CN python3 main.py   # Simplified Chinese
```

## Behaviour notes

- usage reads `~/.claude/usage-status.json`, the v0.1.x legacy `~/.claude/usag-status.json`, `~/.claude/tt-status.json`, and Codex's session files locally. Network activity includes: (a) if you use Antigravity, its quota comes from Google's official quota endpoint using the OAuth credential the Antigravity CLI already stores — read from macOS Keychain, Windows Credential Manager, or a local token file depending on CLI version — a quota metadata call; (b) public Claude and Codex Statuspage.io pages to flag outages; (c) a one-time download of the LiteLLM pricing table for cost estimates (cached for 7 days; offline fallback available); (d) starting in v0.11.0, an at-most-daily ping to the GitHub Releases API to check for new versions (toggleable from the "⚙ Settings" menu).
- When Claude Code isn't running, the status file isn't updated — but actual usage isn't changing either (until reset time), so the displayed value is still accurate. After reset time passes, it auto-resets to zero.
- If the status file hasn't been updated for more than 6 hours, the status message shows `⚠ usage stale Nm` (where N is the actual minute count) to flag potentially out-of-date numbers.

## Build a .app bundle (optional)

If you want to launch usage by double-clicking instead of opening a terminal, build a native macOS app bundle:

```bash
./scripts/build_app.sh
```

The output is `dist/usage.app`. Double-click it or run `open dist/usage.app`.

> **Build environment**: Please use `uv` (not conda Python) when building the `.app` locally. Conda bundles its own `libffi` / `libsqlite3` that py2app does not auto-include, which causes the resulting `.app` to crash on startup. CI builds use `uv` and are tested.

Each GitHub Release build (push a `v*` tag) automatically builds the app in CI and attaches `usage.app.zip` to the Release page.
