# Security Policy

> 繁體中文版本：[SECURITY.zh-TW.md](SECURITY.zh-TW.md)

## Reporting a Vulnerability

If you find a security vulnerability in usage, **please do not open a public Issue.** Report it privately instead:

📧 **aqua5230@gmail.com**

Please include where you can:

- The affected version (or commit)
- Steps to reproduce, or a proof of concept
- Your assessment of the impact

This is a single-maintainer project; I'll do my best to respond and address reports within a reasonable timeframe, and will credit you in the release notes once a fix ships (unless you prefer to stay anonymous).

## Supported Versions

usage ships on a rolling basis; security fixes target the **latest release only**. Please confirm you're on the [latest release](https://github.com/aqua5230/usage/releases/latest) before reporting.

## Security Design

usage does not upload, track, or phone home with your usage data: your prompts, your conversation content, and your usage numbers never leave your machine.

**Claude Code and Codex** numbers come from files already on your local disk — the status file Claude Code's statusLine hook writes, and Codex's session logs.

**Antigravity** quota comes from its status-line payload and the official `agy usage` command. usage never reads the OAuth credential. The local snapshot stores the quota, timestamp, and SHA-256 hash of the email address. The Antigravity CLI handles sign-in and authentication.

**Muse Code** keeps no quota file, so usage runs Muse’s own CLI with the fixed prompt `Reply with OK only.` and reads the quota from its JSON output. The CLI connects to Muse with your existing sign-in, and each check uses a little Muse quota. usage never calls a Muse endpoint itself.

### Every outbound request

| Purpose | Endpoint | When |
|---|---|---|
| Antigravity quota | Antigravity CLI's `agy usage --json` | On launch (once at most) or panel open if the reading is over 5 minutes old, or with Refresh Now if over 1 minute old. Also eligible if no reading exists. |
| Antigravity 5-hour timer | Antigravity CLI sends the fixed prompt `ok` | Only when auto-start is enabled and the quota window is eligible |
| Antigravity reachability | `oauth2.googleapis.com:443` (TCP) | Before running the quota command or starting the 5-hour timer |
| Muse quota | through Muse’s own CLI: `muse exec --json --no-session-log --disable-web-tools`, run in an empty folder | only if Muse is installed and its card isn't hidden: once when there is no reading yet, then only when the reading is over 30 minutes old and you have used Muse since |
| Service-status banners | `https://status.claude.com/api/v2/components.json`<br>`https://status.openai.com/api/v2/components.json`<br>`https://status.claude.com/api/v2/incidents.json`<br>`https://status.openai.com/api/v2/incidents.json` | every 5 minutes; the incident feed only when a relevant component is abnormal |
| Token price table | `https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json` | on first need, then every 7 days |
| Update check | `https://api.github.com/repos/aqua5230/usage/releases/latest` | at most once per 24h, toggleable in the menu |

None of these carry your usage data, your prompts, or your conversation content. The status, pricing, and update endpoints are plain unauthenticated GETs.

### Credential access

Antigravity reports its sign-in state through `agy login --status`. usage retains only the account hash. The Antigravity CLI manages credentials.
