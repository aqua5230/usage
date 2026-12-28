<p align="center">
  <img src="readme-logo.png" alt="usage 标志" width="128">
</p>

# usage

### 你的 Claude Code、Codex、Antigravity、Grok CLI 和 Muse Code 配额，一直都在屏幕上。

`usage` 把 5 小时和每周限额放在 macOS 菜单栏或 Windows 系统托盘中，额度快用完时变红提醒。重构做到一半才发现配额用完，很难受；现在你会提前看到。不用跑命令，也不用开页面。

[繁體中文](README.zh-TW.md) · 简体中文 · [English](../README.md) · [日本語](README.ja.md) · [한국어](README.ko.md) &nbsp;|&nbsp; [Discussions](https://github.com/aqua5230/usage/discussions) &nbsp;|&nbsp; [官方介绍页](https://getusage.app/) &nbsp;|&nbsp; [博客（英文）](https://getusage.app/blog/)

[安装](#安装) · [功能](#功能一览) · [侧边面板](#claude-code-侧边面板) · [主题](#主题图库) · [对比](#对比) · [隐私](#隐私与数据来源) · [故障排除](#故障排除)

[![GitHub stars](https://img.shields.io/github/stars/aqua5230/usage?style=flat)](https://github.com/aqua5230/usage/stargazers)
[![持续集成](https://github.com/aqua5230/usage/actions/workflows/check.yml/badge.svg)](https://github.com/aqua5230/usage/actions/workflows/check.yml)
[![最新版本](https://img.shields.io/github/v/release/aqua5230/usage)](https://github.com/aqua5230/usage/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/usage-cli)](https://pypi.org/project/usage-cli/)
[![Python](https://img.shields.io/badge/python-3.13-blue.svg)](https://www.python.org/)
[![平台](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/aqua5230/usage/releases/latest)
[![许可证：AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](../LICENSE)
[![OpenSSF 最佳实践](https://www.bestpractices.dev/projects/13538/badge)](https://www.bestpractices.dev/projects/13538)

<p align="center">
  <img src="showcase-v3.en.png" alt="usage — 固定在 macOS 菜单栏中的 Claude Code、Codex 与 Antigravity 配额" width="820">
</p>

- **各项配额一览：** Claude Code、Codex、Antigravity、Muse Code 的会话与每周限额及重置倒计时，加上 Grok CLI 的每周配额。
- **读取你电脑上已有数据：** Claude Code、Codex、Grok CLI、Muse Code 的 token 与费用来自本地日志。Antigravity 配额先问 CLI（命令行工具），查不到就问这台电脑上正在运行的桌面应用，最后才用 CLI 保存的登录身份向 Google 官方接口查询。这些查询都不调用模型。Muse 额度则先运行不调用模型的 `muse usage --json`（Muse 1.4.13 起支持），读不到才退回在空文件夹用 `muse exec` 在后台发送一次小模型调用。
- **在 token 浪费前提醒：** Claude Code 状态栏会在上下文窗口膨胀和 prompt 缓存变冷前发出提醒。横幅会显示 Claude 或 Codex 故障。
- **Claude Code 内置辅助：** 侧边面板、读一遍就懂的回复、新会话的进度交接，以及额度感知规划。全部可选。
- **报告与 27 款主题：** 展示 token 趋势和费用的 HTML 报告，以及 27 款可供选择的面板主题。

## 安装

运行于 macOS 12 或更新版本以及 Windows 10/11。

### macOS（Homebrew，推荐）

```bash
brew install --cask aqua5230/usage/usage
```

`brew upgrade --cask usage` 即可保持最新。想直接下载？从[最新版本](https://github.com/aqua5230/usage/releases/latest)获取 `usage.app.zip`，解压后将 `usage.app` 拖入 Applications 文件夹。

### Windows（便携版）

从[最新版本](https://github.com/aqua5230/usage/releases/latest)下载 `usage-windows.zip`，解压后运行 `usage.exe`。无需安装。请参见[Windows 支持](#windows-支持)。

### Linux 与仅用终端（uvx）

```bash
uvx usage-cli
```

无需安装即可打开终端界面；uv 会自动准备 Python 3.13。若要持续使用 `usage` 命令，请运行 `uv tool install usage-cli`。在 Linux 上，`usage setup` 也会安装 Claude Code 状态栏。该路径没有菜单栏或托盘应用。

<details>
<summary>首次启动被 macOS Gatekeeper 或 Windows SmartScreen 拦截？</summary>

- **macOS 15 及更高版本：**打开“系统设置”→“隐私与安全性”，向下滚动，点击**“仍要打开”**。
- **macOS 14 及更早版本：**在 Finder 中右键 `usage.app` → **“打开”** 一次。
- **Windows：**若 SmartScreen 弹出 **“Windows 已保护你的电脑”**，点击**“更多信息”** → **“仍要运行”**。

之后点击菜单栏或托盘图标。

</details>

`usage` 需要来自 Claude Code、Codex、Antigravity、Grok CLI 或 Muse Code 中至少一款工具的数据，或正在运行的 Claude 桌面版应用。

## 首次启动：设置状态栏

如果你用过 Codex，`usage` 会自动读取其历史记录。对于 Claude Code，请在应用弹出面板中点击 **“设置状态栏”** 按钮以安装同步 hook。
之后重启相应工具（macOS 请将 Claude Code 用 Cmd+Q 完全退出后重新打开；Windows 请重启终端或重新开启会话）。

同一颗按钮在你装了 Antigravity CLI 与 Grok CLI 时，也会一并帮它们设置状态栏；没装的话什么都不会写入。你自己在那边设置过的状态栏会先备份起来，关掉开关时还原。开关在“⚙ 设置 → Claude Code → 状态栏同步额度”；关掉后 Claude 额度就不再更新。

在 macOS 和 Windows 上用 Codex 0.172 以上时，这个开关也会让 usage 成为 Codex 的状态栏提供者：Codex 底部会显示跟 Claude Code 一样的额度、会话时长、模型、缓存与对话窗。Codex 只给提供者一行，所以两行并成一行。Codex 0.174 起改成左右两边排，对话窗警告、用完的额度窗口和新版提示会变成有底色的小标签。这会打开 Codex 的实验功能“Custom status line”。你在 Codex 的 `/statusline` 改选别的提供者或默认状态栏，usage 就不会再动它。

设置完成后，Claude Code 窗口底部会显示如下状态栏：

<p align="center">
  <img src="statusline.zh-CN.gif" alt="Claude Code 状态栏显示（简体）" width="900">
</p>

## 功能一览

### 屏幕显示

- **菜单栏监视器：** 配额快用完时变红提醒。点击即可查看完整的会话、每周和各项目明细。macOS 菜单栏最多显示会话用量最高的三家，按 Claude → Codex → Antigravity → Grok → Muse 排列；面板仍显示全部。配额用完后，菜单栏和状态栏改为显示距离恢复的倒计时。
- **配额条一眼看懂：** 每个配额都写出倒计时和重置时刻（“将在 2小时 15分钟后重置”、13:40）。配额条上的细线代表时间过了多少，配额条超过细线，就是用得比时间快。那家 AI 在忙时，配额条会一明一暗，有些面板则会播放自己的动画。
- **Antigravity 卡片：** 默认显示 Gemini 配额池。点击“Gemini ⇄”标签可在 Gemini 和 Claude / GPT 之间切换。卡片会记住你的选择。两个配额池各有每周和 5 小时限额。
- **Grok CLI 卡片：** 从 Grok CLI 本地调试日志读取的每周配额百分比。其 token 用量也会计入费用与项目总计。
- **Muse Code 卡片：** 显示 5 小时（Session）与每周额度、重置倒计时。除了世界杯 2026 和篮球主场，每款主题都有，支持菜单栏项目，以及可选的即将耗尽、已耗尽与已恢复通知。没装 Muse 就自动隐藏。token 与费用仍计入今日费用、项目总计、报告与 CLI。
- **服务故障警示：** 当 Claude Code、Claude API 或 Codex API 发生故障或性能降级时显示橘红横幅，读取自其公开状态页。
- **提前重置与 Codex 额度重置：** 周额度比预定时间提前重置时，那一行右下角会显示“已提前重置 · 下次 …”24 小时。Codex 周额度用到 80%，或有一次未使用的 Codex 额度重置剩 3 天到期时，Codex 周额度那一行会显示你有几次（“有 1 次额度重置”）。
- **上下文与缓存警告：** 状态栏会在上下文窗口膨胀前提示你使用 `/clear` 或 `/compact`，并在 prompt 缓存未命中时说明原因。
- **隐藏未使用的区块：** 点击一次即可从菜单栏和面板中完全隐藏 Claude Code、Codex、Grok CLI、Antigravity 或 Muse Code 区块。

### Claude Code 内部

| 功能 | 用途 | 默认 · 配额用量 |
|---------|--------------|---------------------|
| **进度管家**（菜单名称：**接着上次做**） | 打开新会话时，上次请求、未提交的变更和未完成的待办事项已直接交给 AI。无需 `/resume`，无需回顾。 | 默认关闭 · 不额外调用模型 |
| **好懂模式 (Clear Replies)** | Claude 和 Codex 一开始就用你说「看不懂」之后才会有的写法回答：先讲结论、几句大白话讲完、细节你问了才说；非用不可的术语会附大白话说明。代码、命令和错误信息照原文保留。 | 默认关闭 · 不额外调用模型 |
| **侧边面板** | 在工作旁随时查看额度、其他对话和后台任务。[查看侧边面板介绍](#claude-code-侧边面板)。 | 默认关闭 · 不额外调用模型 |
| **新手模式** | 给刚学写程序、看不懂 AI 回答里术语的人。Claude Code 回答完，输入框上方显示最多 3 个专有名词配一行白话；标「懂了」的词 7 天后进选择题小考。记录存在本机，输入 `/terms` 可看；5 小时额度到 90% 以上自动暂停。Claude 修改文件时，会发送最多 4,000 字符的改动给 Haiku 挑一项说明。命令失败时，会用一张卡片引出错误信息，说明是什么意思。 | 默认关闭 · 少量 Claude 额度 |
| **额度感知模式** | 当额度不足时，Claude 会在执行消耗额度的大任务前提醒你，让你选择先做小任务或等待重置。每个对话开始时，也会给 Claude 一份各家额度的简短总览。 | 默认关闭 · 不额外调用模型 |
| **5 小时自动开始计时** | 每次 5 小时额度重置后，立即向每款工具发送一条微小消息，以便下一轮窗口立即开始计时。 | 默认关闭 · 极少配额 |
| **Token 浪费健康检查** | 每日扫描日志，检查重复读取文件和冗长输出等浪费问题。对 AI 说“show me”，它会引导你完成修复。 | 随进度管家提供 · 不额外调用模型 |

### 报告与更多

- **HTML 报告：** 每日和每周 token 趋势、项目排名、费用，以及带有贡献热图的年度回顾。完全离线导出为 .html、.csv 或 .png，支持可选的项目名称遮蔽。还能把你这一年的用量做成一张分享图，有 28 款，与面板风格一致。如果你从 Claude Code 把工作派给 Codex 或 Antigravity，报告会列出哪些对话用掉了各家多少每周额度。
- **终端集成：** `usage status --json` 会将你的 Claude Code、Codex、Antigravity、Grok 和 Muse 额度交给 Starship、tmux 或你自己的脚本。[现成的片段](DEVELOPMENT.md#quota-status-for-other-tools-usage-status)。
- **AI 工具版本更新：** 每日更新的公开[网页](https://getusage.app/zh-TW/blog/updates/)，涵盖 Claude Code、Codex、Antigravity、Grok Build、Muse Code、GitHub CLI 以及 usage 本身的变更，并提供繁体中文与英文的白话摘要。
- **个性布局：** 面板可自由拖动到任意位置，配额卡也能拖动排序。“⚙ 设置 → 切换面板…”会在面板旁打开名称列表。点击名称或按上下方向键，主面板就会切换。没看过的新面板会标为“新”，并排在最前面。界面默认匹配系统语言（繁体中文、简体中文、英语、日语或韩语），也可以从“语言”菜单自行选择。同时显示四张以上额度卡时，全部自动改用精简布局；三张以下保持原样。
- **绒毛小伙伴收藏：** 绒毛小伙伴主题藏了 12 只隐藏版小伙伴。12 月 1 日起每周解锁一只，下次打开面板时就会跳进队伍。遇到过的小伙伴都会收进收藏册。
- **分享卡片（macOS）：** 把今天的用量或找到的隐藏版小伙伴做成图卡，分享到 Threads、X，或复制、保存到“下载”。用量卡不含项目名称与花费，除了世界杯 2026 和篮球主场，每款面板都能用。

<details>
<summary>阈值、版本及详细说明</summary>

- **上下文颜色：** 上下文数字在 50% 或 200K token 时变黄，80% 或 400K token 时变红，以先达到的门槛为准。提醒在达到 70% 时出现（填得快时会提前）；1M 的上下文窗口改在 500K token 时出现。Claude Code 若设置为在窗口填满之前自动压缩（1M 模型默认 400K），数字在 400K 之前最多变黄，到压缩点的 80% 时会出现黄色提醒。变色时，状态栏会显示图片数与“文件与命令输出”的估计占比。
- **Prompt 缓存：** 命中率需要 Claude Code 2.1.251 以上。缓存失效后 10 分钟内，状态栏会说明原因——换了模型、工具变了、闲置超过 5 分钟 TTL 等；这需要 2.1.260 以上。旧版本不会出现这些内容。
- **通知：** 可选择接收关于配额限额和恢复的系统通知。提醒阈值在 **用量提醒通知 → 提醒阈值** 中选择：50%、70%、80%、90% 或 95%（默认 90%）。周额度提前重置，或未使用的 Codex 额度重置剩 3 天到期时，也会各通知一次。
- **Antigravity 卡片：** 每隔几分钟刷新一次。除了世界杯 2026 和篮球主场，每款主题都有这张卡片。那两款只放得下两队：Claude Code 和 Codex；隐藏其中一个，就由 Antigravity、Grok 或 Muse 递补。
- **服务状态警示：** Antigravity 因没有可用的公开状态页，暂不支持。
- **Token 浪费健康检查：** 还会标记污染目录和冗长的 Bash 输出。
- **Linux：** CI 会在 Ubuntu 上验证 `usage setup`。
- **进度管家：** 当你用 `/resume` 接回放置过久导致缓存已过期的对话时，它会提示下一条消息需要重新发送多少 token，并建议先执行 `/compact`。
- **新手模式（macOS 和 Windows）：** 术语会以你的界面语言出现在输入框上方。按 4～6 把单个术语标成“懂了”，按 9 三个一起标；跳过的术语会在 1、3、7 天后再出现。标成懂了的术语，会在 7、21、60 天后变成一道选择题小测验，一天最多一题；答错就回到提示里。输入 `/terms` 可以查看术语和重点记录。挑术语会通过你的 Claude Code 请 Claude Haiku 帮忙，并在 5 小时额度达到 90% 以上时自动暂停。Claude 修改文件时，会在同一次请求中把本轮改动的代码片段（最多 4,000 字符）发送给 Haiku，挑一项改动说明或提问。按 7 可以展开或收起代码。你可以直接跳过，也可以按 0 关闭提示。
- **额度感知模式（macOS 和 Windows）：** 5 小时额度超过 80%、90%、95%，或周额度超过 95% 时，Claude Code 会收到一行字，写明还剩多少、几点重置。Claude Code、Codex、Antigravity 和 Muse 的额度都会看，每一级在同一个对话里只说一次；提醒过的额度重置时，也会告诉 Claude 一次，且各个额度和模型组分别独立处理，因此用尽的额度只影响运行在其上的工作。Claude Code／Claude API 或 Codex API 官方服务出状况或恢复时，也会通知 Claude，每次状态变化在同一对话里只说一次。每个对话开始时，也会给 Claude 一份各家额度的简短总览。用 `/login` 切换账号后，也会告诉 Claude 一次：先前的 Claude Code 额度提醒已不适用。最近七天内出现的新模型与 Antigravity 额度池，也会在每个对话告诉 Claude 一次，并说明价目表是否已收录。
- **5 小时自动开始计时：** Claude 用 Haiku、Antigravity 用 Gemini 4 Hydrogen Low、Codex 用最省成本的模型。消耗的额度微乎其微。Claude 与 Codex 的这条消息不会触发你自己设置的 hook，也不会出现在 `claude --resume` 与 `codex resume` 的列表里。
- **面板：** 切换到其他 App 时也不会消失；再次点击菜单栏图标或按 Esc 键即可关闭。卡片顺序在所有包含配额卡的主题间共享（除世界杯 2026 和篮球主场之外），并在重启后保留。
- **HTML 报告：** 看得到哪些对话用掉最多每周额度，用的是 Claude Code 给对话取的名字。遮蔽项目名称时，这些标题也会一起遮住。
- **AI 工具版本更新：** 未审核的项目显示原始来源文本。保留完整历史。
- **更新说明：** 更新后第一次打开，会用你的界面语言显示该版本改了什么，只显示一次；全新安装跳过。

</details>

## Claude Code 侧边面板

不用离开 Claude Code，就能查看额度、其他对话和后台任务。支持 macOS 和 Windows。

<p align="center"><img src="side-pane.en.png" alt="Claude Code 侧边面板显示额度、对话和后台任务" width="626"></p>

**你会看到**

- **额度：** 5 小时和每周额度。
- **Claude 对话：** 等待你确认权限或提供 MCP 输入的对话会标为黄色。
- **对话通知：** 其他 Claude 对话完成或开始等待你时，会弹出以项目名称开头的通知。
- **最新回复：** 每个对话行的第二行会显示最新回复。
- **缓存倒计时：** 闲着或等你的对话会显示缓存还热多久（例如“缓存 3:42”），最后一分钟变黄色，过期显示“缓存已冷”。
- **后台任务：** 包括 Claude 用 Agent 工具启动的子代理及其状态。

**开启方式**

1. 在 usage 菜单栏菜单（macOS）或系统托盘菜单（Windows）的 **Claude Code** 子菜单里，勾选 **侧边面板**。
2. 打开新对话或运行 `/reload-plugins`。
3. 终端宽度 ≥144 列时，面板会自动在右侧打开；较窄时输入 `/usage-dash`。

<details>
<summary>兼容性与更新</summary>

- 需要支持 mod 的新版 Claude Code，已在 2.1.354 上测试。
- 面板只有在 Claude Code 的全屏界面下才会显示在右侧，否则会显示在输入框上方。Windows 版启用面板时会一并开启全屏界面，关闭面板时改回。
- macOS 内置 Terminal 只支持 256 色，可能出现灰色背景；在 `/config` 中选择 ANSI 深色主题。
- usage 应用启动时，会把已启用的面板自动更新到应用内置版本。

</details>

## 主题图库

直接在界面中切换 **27 个视觉主题**：

<p align="center">
  <img src="gallery.en.png" alt="圣诞夜主题 · 凤凰主题 · World Cup 2026 主题 · 手绘笔记主题" />
</p>

<details>
<summary>查看其余 23 款主题</summary>

<p align="center">
  <img src="classic.en.png" width="24%" align="top" alt="Classic 主题" />
  <img src="matrix.en.png" width="24%" align="top" alt="Matrix 主题" />
  <img src="win95.en.png" width="24%" align="top" alt="Windows 95 主题" />
  <img src="newspaper.en.png" width="24%" align="top" alt="Newspaper 主题" />
  <img src="cloud_observation.en.png" width="24%" align="top" alt="Cloud Observation 主题" />
  <img src="aquarium.en.png" width="24%" align="top" alt="Aquarium 主题" />
  <img src="prism_arcade.en.png" width="24%" align="top" alt="Prism Arcade 主题" />
  <img src="stained_glass.en.png" width="24%" align="top" alt="Stained Glass 主题" />
  <img src="origami.en.png" width="24%" align="top" alt="Origami 主题" />
  <img src="black_hole.en.png" width="24%" align="top" alt="Black Hole 主题" />
  <img src="lepidoptera.en.png" width="24%" align="top" alt="Lepidoptera 主题" />
  <img src="migration.en.png" width="24%" align="top" alt="候鸟迁徙主题" />
  <img src="catppuccin.en.png" width="24%" align="top" alt="Catppuccin 主题" />
  <img src="heart_monitor.en.png" width="24%" align="top" alt="心电图主题" />
  <img src="maple.en.png" width="24%" align="top" alt="枫红暮色主题" />
  <img src="felt.en.png" width="24%" align="top" alt="绒毛小伙伴主题" />
  <img src="skyline.en.png" width="24%" align="top" alt="天际线主题" />
  <img src="snow_village.en.png" width="24%" align="top" alt="雪国小镇主题" />
  <img src="firefly_forest.en.png" width="24%" align="top" alt="萤火森林主题" />
  <img src="sun_moon_lake.en.png" width="24%" align="top" alt="日月潭主题" />
  <img src="sky_lanterns.en.png" width="24%" align="top" alt="平溪天灯主题" />
  <img src="shoji.en.png" width="24%" align="top" alt="和室纸门主题" />
  <img src="basketball.en.png" width="24%" align="top" alt="篮球主场主题" />
</p>

</details>

## 对比

2026 年 12 月核对。ccusage 和 TokenTracker 支持的 AI 工具多得多；`usage` 专注于五个工具及其额度。

| 功能 | usage | ccusage | TokenTracker |
|---------|:-----:|:-------:|:------------:|
| 菜单栏或系统托盘应用 | macOS、Windows | — | macOS、Windows、Linux |
| token 与费用报告 | ✅ | ✅ | ✅ |
| 实时 5 小时与每周额度 | ✅ | 仅估算 Claude 5 小时区段 | ✅ |
| Muse Code 额度 | ✅ | — | ✅ |
| 官方状态页的服务状态 | Claude、Codex | — | 8 家 |
| Claude Code 辅助功能（好懂模式、进度管家、新手与额度感知模式、侧边面板、健康检查） | ✅ | — | — |
| AI 工具版本更新 | ✅ | — | — |
| 开源许可证 | AGPL-3.0 | MIT | MIT |

## 不适合谁

- 你完全生活在终端中，不想要任何后台运行的菜单栏图标——单次执行的 CLI 工具会更适合你。
- 你没有在使用 Claude Code、Codex、Antigravity、Grok CLI、Muse Code 或 Claude 桌面版——这样 `usage` 就没有可以读取的使用数据。
- 你想在 Linux 上用菜单栏。目前只有 macOS 和 Windows 有，不过终端界面（`uvx usage-cli`）在 Linux 上能跑起来。

## Windows 支持

Windows 原生支持完整核心功能：提供与 macOS 相同的 27 款主题的系统托盘 UI、Claude Code 状态栏 hook 以及 Codex 记录解析均可原生运行。系统托盘 UI 需要 Microsoft Edge WebView2 Runtime；Windows 10 和 11 通常已经内置。

<details>
<summary>托盘图标、任务栏标签及其他差异</summary>

系统托盘图标显示 Claude 或 Codex 当前会话配额的剩余百分比。在右键菜单或面板菜单中选择 **托盘显示来源 → Claude Code / Codex**，立即生效并在重启后保留（默认 Claude）；Codex 没有会话窗口时改用周配额，并在悬停提示中注明；没有配额数据时显示 `--`。悬停提示列出卡片有显示的工具，所选来源排在最前，而且一定会列出；Windows 的悬停提示上限是 127 个字符，过长时末尾会被截断。左键通过 WebView2 打开配额主题。右键还提供“切换面板…”、“重设面板位置”和“结束”。刷新、开机自启和检查更新都在面板菜单中。

在右键菜单或面板菜单中开启 **显示任务栏额度**，即可在任务栏内部、通知区域左侧透明显示 `Codex: 剩 92%`。标签自动跟随任务栏位置、屏幕缩放和明暗主题，全屏或任务栏自动隐藏时隐藏；点击文字打开面板。空间不足时自动移到任务栏外侧，避免遮挡按钮。托盘保留普通程序图标作为菜单入口；文字使用所选来源和额度窗口。 右键点击标签会打开与系统托盘图标相同的菜单。**任务栏显示的服务** 可同时显示最多四个服务，**托盘数字** 可切换显示剩余或已用额度。配额用完时，标签改为显示距离恢复的倒计时。

面板显示在工作区右下角，而不是紧贴系统托盘图标，更新提示使用系统 Yes/No 对话框。

用 Windows PowerShell 5.1 的 `>` 把命令输出存成文件时，中文会变成乱码。先在那个窗口执行 `[Console]::OutputEncoding = [Text.Encoding]::UTF8` 即可。

</details>

## 故障排除

如果菜单栏显示 `--`，通常并非故障，只是尚无本地数据。

| 症状 | 可能原因 | 解决方法 |
|---------|--------------|-----|
| 菜单栏显示 `--` | 尚无数据，或 Claude Code hook 未刷新 | 进行一次 Codex 对话。对于 Claude Code，点击“设置状态栏”（源码安装则运行 `python3 main.py --setup`） |
| 运行 `usage.app` 里的 `main.py` 报 `ImportError` | 打包版的 `main.py` 需要 app 自带的解释器，无法手动运行 | 别运行那一份。改点 app 里的“设置状态栏”，或 clone 源码从源码运行 |
| 误点“结束” | 进程已终止 | 从 Spotlight 或 Applications 重新启动 `usage.app`。（`launchctl start com.lollapalooza.usage` 仅在你开启过“开机自启”时有效。） |
| 状态显示“N minutes stale” | Claude Code 未运行 | 打开 Claude Code 并让它运行 |
| Codex 区块为空 | 未找到 Codex 历史记录 | 进行一次 Codex 对话以生成日志 |
| 今日费用显示 $0.00 | 缺少模型价格 | 删除 `~/.usage/pricing_cache.json`，或检查 `USAGE_DEBUG=1` |
| Antigravity 卡片未显示 | 桌面应用未打开，且 CLI 不可用 | 打开 Antigravity 桌面应用并保持运行，或安装并登录 CLI |

## 隐私与数据来源

- **本地日志：** Claude Code、Codex、Grok CLI 和 Muse Code 的 token 与费用数值从你电脑上的日志文件读取。其内容绝不会被上传。
- **Claude 桌面版：** 无需 Claude Code CLI 或状态栏，保持 Claude 桌面版打开，`usage` 即可读取其本地 plan-usage 历史记录。不需要 Cookie、登录令牌或 API 调用。重置时间仅在其本地缓存确认时才会显示；绝不推测时间。
- **Antigravity** 仅在你使用时才需要联网。配额先用 `agy -p /usage` 查询，这个命令不调用模型。CLI 不可用或查不到时，usage 会查询正在运行的 Antigravity 桌面应用，只连接这台电脑的 `127.0.0.1`。如果仍查不到，usage 才用 CLI 登录时保存的 OAuth 凭据连接 Google 官方配额接口。根据 CLI 版本，凭据来自 macOS 钥匙串、Windows 凭据管理器或本地 token 文件。`usage` 绝不写回该凭据，任何刷新后的 access token 也仅保留在内存中；该调用本身仅读取配额元数据。
- **Muse 额度：** Muse 本地没有额度文件。`usage` 会先执行不调用模型的 `muse usage --json`（Muse 1.4.13 起支持），将返回额度存到 `~/.usage/muse_quota.json`；读不到才退回在空文件夹使用 Muse 自己的登录执行 `muse exec`（带 `--no-session-log`），这会连接 Muse 发送一次小模型调用，消耗少量 Muse 额度。安装 Muse 且有对话时会获取第一份快照。快照超过 5 分钟后，最多每 5 分钟重新运行一次 `muse usage --json`；只有快照超过 30 分钟、又有更新的 Muse 对话，才可能退回 `muse exec`。`muse exec` 失败后至少等 30 分钟，还要有新的 Muse 用量才重试。`muse usage --json` 报告账号没有订阅额度时，`usage` 会删除快照，额度卡随之消失。可在“隐藏区块”关闭 Muse 额度卡。
- **Codex 额度与额度重置：** 装有 Codex CLI 时，`usage` 最多每 30 分钟（或你点击“立即更新”、打开报告时）启动一次 `codex app-server`，向它查询你当前的额度和额度重置（`account/rateLimits/read`），由它从你的 Codex 账号读取。这份额度包含你在其他电脑和网页上的用量。不调用模型、不消耗额度。结果保存在 `~/.usage/codex_reset_credits.json`。
- **其他后台网络活动：** 用于标记故障的 Claude 与 Codex 公开状态页、用于估算费用的公开模型价格表（离线时使用内置价格），以及偶尔在 GitHub 检查新版本。世界杯或篮球主场面板打开时，usage 会从 SportScore 获取足球或篮球比分，不会发送用量数据。可在设置菜单中关闭比分，关闭面板后也会停止请求。
- **新手模式**仅在你开启时才会联网：通过你自己的 Claude Code 登录将 Claude Code 最新一条回答发送给 Claude Haiku 挑术语。为了选出本轮重点，Haiku 也会收到本轮改动的代码片段（最多 4,000 字符），以及 Claude 本轮运行的非只读命令（最多 1,500 字符）。Claude 修改文件或运行这类命令时，还会发送你本轮的要求（最多 6,000 字符）。命令失败时，会发送一行错误信息（最多 200 字符），每轮最多两条。你的术语、重点记录和 Haiku 用量保存在 `~/.usage/glossary.json`。
- **长期记录**：Claude Code 默认会删除 30 天前的对话记录。app 运行时，`usage` 每 6 小时把每日总量存入 `~/.usage/usage_snapshot.json` 和 `~/.usage/year_ledger.json`，报表才能看到更早的日子。这些文件只存在本机。换电脑时，记得把整个 `~/.usage/` 文件夹一起搬过去。

<details>
<summary>Claude 桌面版额度的读取方式</summary>

没有可用的 Claude Code 额度文件时，`usage` 会读取 Claude 桌面版的本地 `plan-usage-history.json`，Windows 的 Microsoft Store 安装版也支持。如果本地 Chromium HTTP 缓存中有较新的额度响应，且组织一致，还会读取准确的会话与每周重置时间。Chromium 的三种缓存格式都能读：块文件缓存、新版 macOS 桌面版使用的简易缓存，以及新版 Windows 桌面版使用的 SQL 缓存（桌面版打开时可能锁住文件，那时读不到）。没有历史文件时，`usage` 只靠这份缓存读取额度，但只读 Claude Code 登录的那个组织，而且响应要在 24 小时内。较新的缓存观察优先于有采样延迟的历史记录；较旧的缓存须与百分比一致。缓存缺失、格式不支持、过期或数据不一致时，倒计时保持未知。

桌面版通常每 5–15 分钟更新；面板显示数据更新时间，超过 30 分钟标记过期，超过 24 小时停止显示。超过 5 小时又不知道重置时间的 5 小时额度会隐藏。Claude Code 已登录时，只采用该组织的数据；未登录时采用最新一条。不会搜索自定义桌面配置目录。这些额度缓存没有各项目的 token 明细；如果桌面会话也在 `~/.claude/projects/` 写入兼容的 Claude Code 日志，原有项目与 token 报表仍会统计。

</details>

### 代码签名政策

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

团队角色：

- 提交者与审查者：[aqua5230](https://github.com/aqua5230)
- 批准者：[aqua5230](https://github.com/aqua5230)

隐私政策：除非用户或安装、操作此程序的人员明确要求，否则本程序不会将任何信息传输至其他网络系统。有关 `usage` 代你发出的网络调用及如何避免，请参阅[隐私与数据来源](#隐私与数据来源)。

## 开发

从源码构建、配置自定义 Agent 或运行终端 TUI？请参阅**[开发文档](DEVELOPMENT.md)**。

## 许可证

采用 AGPL-3.0-only 许可证（见 [LICENSE](../LICENSE)）。如你 fork 或重新分发修改后的版本，请注明原作者并链接回：
https://github.com/aqua5230/usage
