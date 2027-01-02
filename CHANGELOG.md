# Changelog

[繁體中文](docs/CHANGELOG.zh-TW.md) · English

All notable changes to usage are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- **Share a Soccer Night match as a picture (macOS).** Click “Share” to send the match, the league and today's quota to Threads or X, copy the picture or save it.
- **Soccer Night lists every match of the round.** Click the match count, such as “2/8”, to see all the scores. Click a match to keep it on the card.

### Changed
- **Soccer Night has a new pitch and new players.** You watch from the stands, as on TV. The stands fill with both teams' colors, and the players have natural proportions and run, pass and shoot with real recorded movements.
- **Soccer Night kicks off again when your quota refills.** The referee blows the whistle and the crowd calls out which quota came back. During a live match, the crowd announces it while play continues.
- **Soccer Night counts down to kick-off in the final hour.** The match card shows how many minutes are left and updates on its own.
- **Soccer Night shows how both teams are doing before kick-off.** You see the last five results, wins, draws and losses, and goals for and against. The newest result is on the right.
- **Soccer Night's cards are now one scoreboard.** Quota, projects and the match sit together with no gaps, and the buttons and quota bars have square corners. While scores are loading, the card keeps its size and the pitch stays put.
- **Soccer Night's league list opens under the scoreboard.** It no longer covers the match card.
- **Soccer Night's quota bars have no lines across them.** The lighter part of a bar shows how much time has passed. If the color reaches past it, you are using quota faster than time is passing.
- **Antigravity quota now comes only from the Antigravity CLI.** Google does not allow other apps to use your Antigravity sign-in credentials, so usage no longer reads them. Your quota updates while you use the CLI, and when you start usage, open the panel or click “Refresh Now”. If you only have the Antigravity desktop app, install the CLI and run `agy login` to see your quota.
- **Notes on the reset line are easier to read.** “Reset early” and reset credit notes sit on the left and the countdown stays on the right, with no dot between them.

### Fixed
- **usage notices when Google refills your Antigravity quota early.** Before, it missed refills that left the next reset time unchanged. Switching accounts is no longer mistaken for an early reset.
- **Dark shirts are easier to see on Soccer Night's match cards.** Black and navy shirts stand out against the dark card.
- **Soccer Night shows a red card when the weekly quota runs out.** Before, a team with no weekly quota left could still show a bright “0% used” for its 5-hour quota.
- **The status line says when Claude's numbers were last updated in your own language.** It used to say “usage stale 399m”.
- **The percentage in Cloud Observation stops being red after a quota refills.** Once it had passed 80%, older versions left it red.
- **usage no longer interrupts what you are doing when it starts on Windows.** It used to take the keyboard focus from the app you were using.
- **Closing the panel from the taskbar text takes you back to the app you were using on Windows.** Before, you had to click that app again.
- **The what's-new window on Windows waits until you leave full screen.** It no longer pops up over a game or video.

## [0.37.3] - 2027-01-01

### Added
- **usage can update itself.** When a new version is available, choose “Update This Time” or “Update Automatically”. usage downloads and installs the update, then reopens. On Windows, automatic updates wait until you leave a fullscreen game or video. If you chose automatic updates, you can turn them off under “General” in the settings menu.

### Changed
- **The settings menu is shorter.** Switches are now grouped under “Alerts & Timers”, “AI Assist” and “General”.
- **Maple Dusk's villains show up far more often.** One arrives about 20 seconds after you open the panel, then another every minute and a half to three minutes. Before, you could wait most of an hour.

### Fixed
- **Fix the Windows update popup interrupting games or fullscreen videos.** Update reminders now use Windows system notifications.

## [0.37.2] - 2026-12-31

### Added
- **The Windows 95 panel hides a game of Minesweeper.** Click the folder icon to the left of Project Usage to open it, and ✕ at the top right to close it. Your quota stays in view while you play.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.2/docs/changelog/v0.37.2-minesweeper.en.webp" alt="Step 1: click the folder next to Project Usage. Step 2: Minesweeper opens" width="560">
- **Plush Pals gets two more hidden pals: Nemu and Tang Jiao.** They unlock on February 23 and March 2, 2027. You will see what they look like then.

### Changed
- **The "Share today's usage" picture is now a felt meadow.** Today's numbers sit on a signboard with a plush pal below it, and the per-service list is larger.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.2/docs/changelog/v0.37.2-today.en.webp" alt="Two examples of the today picture, with a bear and a raccoon below the signboard" width="560">
- **The Sketchbook share picture in the HTML report looks hand-made.** It has handwritten lettering in English, Traditional Chinese and Japanese and a hand-coloured grid, and the streak line stays clear of the taped frame.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.2/docs/changelog/v0.37.2-sketchbook.en.webp" alt="The Sketchbook share picture, with handwritten lettering and a hand-coloured grid" width="360">
- **The Antigravity CLI status line now uses the CLI's own data to tell which quota the current model draws from.** It used to guess from the model name. This needs Antigravity CLI 1.6.5 or later; with older versions usage still guesses.

### Fixed
- **Fix past Gemini Flash costs going up after the price increase.** Google doubles the price on January 1, 2027. Usage before that date is still counted at the old price.
- **Fix older conversations sometimes disappearing from the HTML report.** This could happen if you opened the report while usage was saving in the background.
- **Fix the red /clear warning appearing too early when two Claude Code windows are open.**
- **Fix `usage status` still showing the previous account's quota after you switch Claude accounts.** This is the terminal command for checking your quota.
- **Fix the wrong language in the progress loaded into a new Claude Code conversation.** It now uses the language you chose in the usage menu.
- **Fix Beginner Mode's term history sometimes breaking when several Claude Code conversations are open.** Your existing terms move over automatically.
- **Fix a wait of up to 45 seconds for scores after you switch leagues in Basketball Night or Soccer Night.** It happened if you closed the panel right away and opened it again.
- **Fix empty cards appearing on Windows after you hide a card.** They were for tools you do not have, such as Grok or Muse.

Small fixes:
- Fix the HTML report shrinking to one day when you clear the end date.
- Fix the red ! on a worried Plush Pal covering the card title.
- Fix `usage status` still showing the old number after a Muse or Antigravity quota resets.

## [0.37.1] - 2026-12-29

### Added
- **Basketball Night lists every game of the day.** Click the game counter above the score card, such as 1/12, to open the list and pick a game. Three other games sit below the score card.
- **Share a dunk from Basketball Night on macOS.** Click Share and pick Threads, X, Copy Image, Save Image or More. The picture freezes on a dunk at the rim, with the score and your Claude Code and Codex quota.
- **Every panel has a Buy me a coffee link in its credit line.** It opens Ko-fi in your browser.

### Changed
- **Basketball Night and Soccer Night always show scores, and you switch leagues on the panel.** Click the league button above the score card. The settings menu now only lists the teams to follow, and the option to hide scores is gone.
- **Basketball Night's bottom row is Share, Refresh Now and Quit.** Refresh Now spins while it updates and turns amber when something is wrong. The other games take the place of Project Usage, so open the report from another panel.
- **Basketball Night players dunk harder and stand more naturally.** A tomahawk dunk pauses at the rim, players waiting for the ball keep their hands at their sides, and defenders hold their hands up. While a game is live, the court keeps moving instead of resting after five minutes.
- **Share pictures read more plainly.** The busiest hour is a clock hour, such as 23:00. In most styles the streak is a small caption on the activity grid. The picture ends with getusage.app alone, without the date and token line.

### Fixed
These went wrong in older versions and are fixed once you update.

- **Basketball Night and Soccer Night say scores are on their way instead of going blank while they wait to retry.** In older versions, after a failed request the panel could look as if there were no games for a minute or more.

## [0.37.0] - 2026-12-28

### Added
- **New panel: Basketball Night, where Claude Code plays Codex and you can follow NBA and CBA scores.** When a game is on, the two real teams take the court, and each score is acted out. It starts with the NBA. Under Basketball Scores in the settings menu you can switch to the CBA or hide scores. Click the score card for the next game. Each 20% of the 5-hour quota lights a foul lamp, and a player leaves the court when it runs out. The report has a share image to match.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.0/docs/changelog/v0.37.0-basketball.en.webp" alt="The Basketball Night panel, with an NBA game on the right" width="560">
- **Follow your teams in the basketball and soccer panels, and their games come first.** Click the star next to a basketball team or the shirt of a soccer team, or pick them in the score menus.

### Changed
- **The World Cup 2026 panel is now Soccer Night, with scores from Europe's top five leagues and the Champions League.** During a match the two real teams play on the pitch, and goals are acted out. It starts with the Premier League. Under Soccer Scores in the settings menu you can change the league or hide scores. If you hide Claude Code or Codex, Antigravity, Grok or Muse plays instead.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.0/docs/changelog/v0.37.0-soccer.en.webp" alt="The Soccer Night panel by day and at night, with a Premier League score" width="560">
- **In Firefly Forest, fireflies gather at an AI's card while it works, and its vine blooms.** The vine turns yellow at 80% used. At 90% it turns red and drops a few leaves.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.37.0/docs/changelog/v0.37.0-firefly.en.webp" alt="The Firefly Forest panel with Claude Code working on the left and quotas running low on the right" width="560">

Scores come from SportScore about once a minute while the panel is open. Nothing is fetched when it is closed.

### Fixed
These went wrong in older versions and are fixed once you update.

- **Sketchbook no longer shakes up and down.** In older versions it could keep growing and shrinking without stopping.
- **After Antigravity's weekly limit runs out, its status line shows 0% for the 5-hour limit, like the panel.** Older versions kept showing the last number.
- **Quitting usage on Windows no longer crashes now and then.**
- **On Windows, the bottom of the panel no longer flashes a pale strip when it grows taller.**

## [0.36.3] - 2026-12-27

### Changed
- **The share image in the report now sums up your year with AI and comes in 27 designs.** Open the report and click "Make a share image". It starts with the design that matches the panel you use, and you can choose another. It shows your tokens for the past year, your current streak and how you split your work across tools. The months it covers are printed at the bottom. Project and task names are left out.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.3/docs/changelog/v0.36.3-share.en.webp" alt="Nine of the 27 share images" width="560">
- **The World Cup 2026 panel is now a real match in a stadium.** Players pass, tackle, shoot and celebrate, and the sky follows your local time. The more quota you use, the more players come on. A team gets a yellow card at 85% of its 5-hour quota and a red one at 100%.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.3/docs/changelog/v0.36.3-worldcup.en.webp" alt="The World Cup 2026 panel by day and at night" width="560">
- **In Prism Arcade, the color of a bar tells you how much is used.** It runs from cyan through yellow to pink. When a quota runs out, CONTINUE? blinks next to the reset time.
- **The report shows your yearly numbers at the top and combines the three annual cards into one.**
- **The report says which Gemini quota it means, and lists the big quotas first.** "Gemini" is now "Antigravity Gemini". Antigravity's Claude/GPT quota is tiny, and a few calls can use up half of it, so it comes last.

### Fixed
These went wrong in older versions and are fixed once you update.

- **On Windows, the panel rests again after a quota update.** If an update changed the panel's height, the animation kept running after you switched to another app. It used about 9% of the whole computer's CPU instead of 0.3%.
- **On Windows, the panel fits its window after you change the display scale.** If the World Cup 2026 panel was open when you switched to 150%, older versions cut off the numbers on the right. At 125%, switching to a narrower panel also left a gap on the right. The panel now stays at the edge.
- **Birds and butterflies fly behind the numbers in Migration and Lepidoptera.** In older versions they covered reset times, and a drifting "9" could make 88% look like 988%.
- **Quota bars in Origami and Windows 95 look full at 100%.** Older versions made a used-up quota look as if some was left. Origami bars also turn red from 80%.
- **Heart Monitor draws its line across the whole card.** The line used to run out before the dot did. A quota with nothing left now shows a flat line.
- **Long warnings such as "At this pace, empty in 2h 12m" fit inside the card.** The end was cut off in Migration, Matrix, Vintage Newspaper, Lepidoptera and Catppuccin.
- **Notes about old data and Codex are no longer hidden behind cards.** Warnings are also easier to read on light panels.
- **The report shows "—" instead of $0.00 for old days whose cost was never recorded.** It looked as if those days were free.
- **The Stained Glass pattern fills the whole panel as it turns.** Older versions left the top and bottom bare and then jumped back to the start.

### Small fixes
- Report: a week that isn't over yet no longer counts as your busiest week. On Sundays, older versions compared it with full weeks.
- Report: the download button says what the full report contains. With names hidden, the dates are fixed. With names shown, the file includes every date.
- Report: "API equivalent" is now "API estimate, not billed" at the top and in your yearly numbers, so it doesn't look like your bill.
- Report: the daily average says which day it counts from, and conversations without a title say so instead of repeating the project name.
- Report: the spreadsheet has a row for all other projects, so it adds up to the total on the page.
- Matrix has cleaner icons, and its numbers stand out from the rain.
- Sketchbook gauges stay level when a warning takes two lines, and the unused part of its small bars no longer looks used.
- Report: in a window about 600 pixels wide, project names no longer break over several lines. Your tools section says so when a day has no usage. Usage without a project keeps that label when you hide project names.
- "Antigravity" keeps its full name when its numbers are out of date.

## [0.36.2] - 2026-12-26

### Changed
- **The Maple Dusk panel is redrawn, with a train on the sea and hills of red maples.** The sky follows your local time, with a full moon and the Milky Way at night. Each AI has a branch, and its bright leaves are the quota you have left. When an AI starts working, the train leaves the station in that AI's color. From 80% used, a railway crossing light flashes next to the number. A ninja and a princess hop between the branches, the jetty and the boat, and sometimes a villain comes after her.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.2/docs/changelog/v0.36.2-maple.en.webp" alt="The Maple Dusk panel at dusk and at night" width="560">
- **Whales, manta rays, sea turtles and a diver now swim through the Midnight Aquarium panel.** They pass behind the cards, and schools of small fish swim around the whale. The water gets darker as you use more quota. When a quota refills, the light comes back and a mother whale swims by with her calf. With Reduce Motion on, you only see the seabed and the jellyfish.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.2/docs/changelog/v0.36.2-aquarium.en.webp" alt="The Midnight Aquarium panel before and in 0.36.2, with a whale and her calf behind the cards" width="560">

### Fixed
These went wrong in older versions and are fixed once you update.

- **Panels you leave open no longer turn choppy.** In older versions, 30 seconds after you moved the pointer away, panels such as Sky Lanterns dropped to one frame a second and looked frozen. The animation now runs for 5 minutes, then stops to save power. Move the pointer back and it starts again. The numbers update either way (#613).
- **usage gives back the memory it needs for its daily check.** Once a day it reads your last 7 days of Claude Code conversations to prepare the health reminders. Older versions kept that memory until you restarted the app: about 565 MB on a Mac with a lot of history.
- **Fighters in the Black Hole panel don't get stuck in front of the numbers.** This could happen when the animation paused.
- **The percentage in Midnight Aquarium stops being red after a quota refills.** Once it had passed 80%, older versions left it red.

### Small fixes
- After you use a Codex usage reset, the weekly row says "Resets in 6d 9h" instead of "Next in 6d 9h". It adds the date and time if they fit.
- If you only use Antigravity, the yearly section of the report only lists your numbers. It used to name Claude as the winner.
- Hiding project names in a shared report leaves dates and numbers alone. A project with a name like "2" used to break them.
- Removed a doubled "on" from a heading in the English report.

## [0.36.1] - 2026-12-25

### Heads-up
- **🎄 Merry Christmas!** Thank you for using usage.
- **Use your free Claude usage reset by December 24, 11:59pm PT.** Go to Settings > Usage in Claude. There's only one, and not everyone has it; [see who gets it](https://support.claude.com/en/articles/19096155-holiday-2026-usage-promotion).
- **Want a panel of your own? Click "Report an Issue…" in the menu and tell me what you like. I'll pick a few and make them for free.** Clear the bug form and write your idea there, or [post it in Discussions](https://github.com/aqua5230/usage/discussions/new?category=ideas). You need a GitHub account. A reference picture helps.

### Changed
- **The Shoji panel is calmer, and a ghost appears when a quota is nearly gone.** Panes no longer turn yellow or red. From 80%, only the bar and its number turn red. From 90%, a long-haired shadow stands behind the paper. Point at that card and she turns to look at you; keep pointing and she comes closer. With Reduce Motion on, she stays still.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.1/docs/changelog/v0.36.1-ghost.en.png" alt="The Shoji panel at 92%: a long-haired shadow stands behind the paper and the bar is red" width="364">
- **The default panel is darker in dark mode.** The background is close to black, so the numbers and bars stand out more. Light mode looks the same. Inspired by Mynoush's Frosted Glass panel (#600).<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.36.1/docs/changelog/v0.36.1-dark.en.png" alt="The default panel in dark mode, before and in 0.36.1" width="560">

### Fixed
These went wrong in older versions and are fixed once you update.

- **Claude quota no longer jumps back when you have several conversations open.** An idle conversation could put its old percentage over the latest number.
- **Codex quota no longer goes blank or shows an old "limit reached".** It could disappear when you hit the limit or while Codex was writing its log.
- **Codex weekly quota shows in the weekly row.** If it was your only limit, it could appear as the 5-hour quota. The row also keeps its name when a usage reset is about to expire.
- **The HTML report shows newer numbers.** It checks your Codex quota before opening, which takes about a second; older versions could be 30 minutes behind. The yearly section also updates after midnight.
- **The Antigravity card stays when your connection drops.** It keeps the last numbers and no longer asks you to sign in again after a brief network problem. On Windows, usage also finds the Antigravity command-line tool in its default location.
- **"Auto-start 5-hour timer" works when Antigravity is installed with Homebrew.** It also stays off while the weekly quota is used up.
- **A file that can't be read for a moment no longer lowers your usage totals.** usage reads it again next time instead of counting it as zero.
- **Quota reminders keep working in conversations longer than a week.** They could miss an account switch or the end of a service incident.
- **Changing two settings at almost the same moment on Windows no longer loses one.** In rare cases, older versions cleared all of them.
- **On Windows, the Claude status line and quota reminders repair themselves after Python is upgraded or moved.**
- **Windows tells you why a report can't be created.** Older versions did nothing.

### Small fixes
- Aquarium, Black Hole, Cloud Observation, Prism Arcade and World Cup now have the "based on usage" line at the bottom, like the other panels.
- Codex usage without a model name in Codex's database no longer shows as "unknown".
- The Windows tray icon keeps responding while a message from the panel menu is open.

## [0.36.0] - 2026-12-24

### Heads-up
- **🎄 Merry Christmas!** Thank you for using usage this year, and happy holidays.
- **Use your free Claude usage reset by December 24, 11:59pm PT, or it's gone.** Go to Settings > Usage in Claude (or `clau.de/reset`) and use it. Your 5-hour and weekly usage go back to zero, and your usual reset times stay the same. There's only one, so if you've used it, you won't get another. Not everyone has one; [see who gets it](https://support.claude.com/en/articles/19096155-holiday-2026-usage-promotion). Usage on eligible paid plans also counts half until January 3, 4pm PT, with nothing to turn on.

### Added
- **There's a new Shoji panel.** The panel is a paper door, and the lacquered part of each wooden bar is the quota you've used. The sky behind it follows the time of day. While an AI is working, a lamp lights up and a crane flies past. The paper turns red when a quota is nearly gone.

### Changed
- **The HTML report has a new layout and opens with your weekly quota.** The first line tells you how much you've used, when it resets, and which project used the most. Text is larger, and each main project keeps one color throughout. The colors are adapted from [Flexoki](https://github.com/kepano/flexoki).
- **The report shows which projects and conversations used your weekly quota.** Work that Claude hands to Codex or Antigravity counts toward the original project. For work done in temp folders, this covers the last 7 days. Project shares are estimates.
- **Pick a date range once and the whole report follows.** Choose today, 7 days, 30 days, all, or your own dates. Older quotas aren't on record, so longer ranges still show this week's quota. The yearly sections at the bottom don't change.
- **The report compares you with your usual usage.** Today is compared with the average of the past 14 days, and 7 days with the average of the previous four weeks. It used to compare an unfinished day with all of yesterday.
- **The report is shorter.** Two usage charts are now one, and the insights and "What you worked on" lists are gone. Projects under 1% are grouped as "Other projects".
- **Sharing a report shows you the picture first.** You can save it or copy it. If you hide project names, the picture says "Project 1", "Project 2" and so on.
- **The Black Hole panel has a space battle.** While an AI is working, its fighter takes off after an enemy ship: orange for Claude, blue for Codex, gold for Antigravity. The black hole looks more realistic too.
- **Snow Village shows your weekly quota as lit windows.** Each quota card has a row of cottages below it. Four lit windows mean plenty is left, and fewer lights mean less. While an AI is working, the chimney smokes and Snow White and the dwarfs walk by.
- **Quota bars no longer pulse on the Shoji, Black Hole and Snow Village panels.** Their own animations already show which AI is working, and pulsing bars made them too busy. Bars still pulse on the other panels, and on Snow Village's compact cards, which have no walkers.
- **The Windows 95, Vintage Newspaper and Cloud Observation panels look better and are easier to read.** Windows 95 has black numbers, Vintage Newspaper has a paper grain, and Cloud Observation has 3D clouds and darker text.

### Fixed
These went wrong in older versions and are fixed once you update.

- **Switching Claude accounts no longer shows a false "Reset early".** Conversations left open from before the switch made usage mistake the old account's quota for the new one's.
- **The HTML report opens much faster.** Older versions reread every conversation each time; now only the ones that changed are read. With 11 GB of Claude logs, our test went from about a minute to under 10 seconds. The first time after updating still takes longer.
- **The report's date buttons work on Windows.** In older versions, changing the dates did nothing if you had opened the report from the panel.
- **Opening the report from Yesterday shows yesterday.** On a Mac it used to jump to this month.
- **Usage goes to the right project.** Older versions put a lot of Antigravity usage under a project called "Antigravity", and listed temp folders as projects. Usage that can't be matched is now one gray row at the bottom.
- **The numbers in the report are more accurate.** The daily average is no longer too low, totals agree everywhere, and last week's quota doesn't linger after a reset.
- **Conversations that start with a screenshot have a readable name.** They were listed as "Image #22 screenshot". The report now uses the first thing you typed.
- **The health check in Claude Code no longer calls long conversations wasteful.** You'll see the same kind of reminder at most once every 7 days.
- **You're told when a report has been saved.** The share window used to close without a word. Non-English names also open correctly in Excel.

### Small fixes
- Usage charts start on the first day with data, and numbers no longer cover the next bar.
- The Felt panel's project card doesn't flash when an AI starts or stops working.
- The report's date buttons are translated into Japanese, Korean and Simplified Chinese.

## [0.35.11] - 2026-12-22

### Heads-up
- **Claude is giving you one free usage reset, but only until December 24.** Go to Settings > Usage in Claude (or `clau.de/reset`) and use it. Your 5-hour and weekly usage go back to zero, and your usual reset times stay the same. It expires at 11:59pm PT. You get one if your Pro, Max, Ultra, Team or seat-based Enterprise plan started before December 21, 10am PT, with [some exceptions](https://support.claude.com/en/articles/19096155-holiday-2026-usage-promotion). Usage on these plans also counts half until January 3, 4pm PT. The team wrote a holiday letter too: type `/letter` in Claude Code to read it.

### Added
- **Quota bars pulse while that AI is working.** You'll see it on the Claude Code, Codex and Antigravity cards when the panel is open. It stops when the task ends.

### Changed
- **The panel tells you what time a quota resets.** There's now a time such as 13:40 next to the countdown, with the date if it isn't today. With four or more cards there may be no room for it, so it's left out.
- **The long-chat reminder waits until Claude Code is actually about to compact.** 1M models compact at around 400K tokens by default, but the status line turned red at 280K, which was far too early. You now get a yellow "Auto-compact soon" at about 320K. If you've set compaction to 1M, the reminder comes at 500K; it used to be 700K.
- **The Rate label looks at your last 15 minutes.** It compares them with your own past 30 days. Normal means less than you usually use, Active means more, and Heavy is your busiest 10%. After 15 minutes without usage it says Idle. Every tool counts. Before, it only looked at Claude Code and tended to jump to Heavy as soon as you started.
- **You can see more of the lake in the Sun Moon Lake panel.** The island and pagoda moved below the Claude Code card, and the cards are see-through. The weather depends on your quota: clear below 50%, then clouds and light rain, and heavy rain from 90% as before.
- **The Windows taskbar label uses about a third of the CPU when idle.** When the taskbar is nearly full and you open another window, the label can take a few seconds to make room.

### Fixed
These went wrong in older versions and are fixed once you update.

- **Codex quota no longer misses what you used on other computers and on the web.** Older versions only read this computer's logs, so the number could be hours behind, and Refresh Now didn't help (#558).
- **When your Codex quota runs out, the card says so.** It could stay at 88% when Codex had already stopped working. The quota also disappeared for a moment at times.
- **Codex usage no longer lands on the wrong model.** For example, Astra usage could be counted as Sol. The first launch after updating recounts everything, so it takes a bit longer.
- **Opus 5.6 and Sonnet 5.6 no longer cost $0.** This happened when usage didn't have an up-to-date price table.
- **Antigravity quota and notifications are more accurate.** When the amount left is unknown, the card shows `--` instead of a full quota. Switching accounts doesn't send a false notice, and an early reset sends only one. The quota group you pick stays picked.
- **Report numbers no longer change after the page opens.** They could turn into different numbers once loading finished, such as "down 5.5%" becoming "flat". A 7-day report could also shrink to 6 days.
- **Reports include usage that was missing on some days.** Older versions left out some tools on those days. You get the tokens back, but without a cost.
- **"Resume work" no longer lists failed work as done.** A failed push, for example, could show up as finished. Anything uncertain is now left out, so the list is a little shorter.
- **Turning the status line on or off no longer touches your own Codex setup.** Older versions could lose the items you had picked, or delete a server of yours with the same name. If you're on an older Codex and couldn't turn the status line off, you can now.
- **Every thinking level in the status line is translated.** `medium`, `max`, `ultra` and `persistent` used to be in English. In Japanese, `high` and `xhigh` no longer look the same.
- **You can save the output of `usage report` to a file on Windows.** On Traditional Chinese Windows it used to stop partway with an error.

### Small fixes
- The Beginner Mode quiz no longer shows broken questions, such as a cut-off explanation or two identical options.
- Beginner Mode no longer loses a new term when two conversations are open.
- Clear Replies no longer affects automated runs such as `codex exec` and `claude -p`.
- The status line no longer shows 0% or "0 / 0" when there's no usage data.
- One damaged record no longer hides the rest of your usage.
- The Rate label no longer gets stuck on Heavy after you set the clock back.
- Leaving the update window open no longer brings up a second one.
- On Windows, hiding Claude hides its Install button too.
- Terminal tables show names with brackets, such as `demo[lab]`, in full.

## [0.35.10] - 2026-12-20

### Added
- **Quota bars show how much of the window has passed.** A thin line marks the elapsed time. If the bar goes past the line, you are using quota faster than time is passing. There is no line when the reset time is unknown.<br><img src="https://raw.githubusercontent.com/aqua5230/usage/v0.35.10/docs/changelog/v0.35.10-time-marker.en.png" alt="A Claude Code card: the thin line on each quota bar marks elapsed time" width="560">
- **The agy card shows quota with only the Antigravity desktop app.** You no longer need the agy CLI. usage reads the quota from the desktop app while it runs, and keeps the last reading after you close it.
- **Antigravity desktop app conversations are counted.** Before, only agy CLI conversations showed up in reports. Thanks to Mynoush (#547).
- **Beginner Mode explains failed commands.** When a command fails, a card above the prompt quotes the error, says what it means in one sentence, and lists up to three key English words. Press 0 to close it.
- **Development:** `scripts/check_upstream.py` reports `NEW` when a session folder holds files usage does not read, such as a new compressed format.

### Removed
- **Quota bars no longer have a fixed 80% line.** The bar already changes color at 80%.

### Fixed
- **Codex sessions older than about a week count again.** Codex 0.140 started compressing old sessions into `*.jsonl.zst`, and usage could not read them, so they were missing from reports, the year view and the ledger. Past months may now show much higher Codex totals. The first launch after updating takes about a minute to rebuild saved data.
- **The Claude card updates again with Claude Desktop on Windows.** Recent Desktop versions moved their files to `%LOCALAPPDATA%\Claude-Data` and switched to a new cache format. usage now reads both, so the card and its reset times update again.
- **Claude Desktop readings no longer disappear after 2 hours.** Desktop only updates its quota while you use it. Readings up to 24 hours old now stay on the card, marked with their age. A 5-hour reading older than 5 hours is hidden.
- **Claude Desktop reset times show up more often.** usage used to ignore a cached quota response more than a minute older than Desktop's latest reading. It now uses one up to 2 hours old when the percentages match.
- **Gemini Helium shows a short name and a cost.** Reports list it as "Helium 4" with an estimated cost. Claude Opus 4.6 thinking in Antigravity is priced too.
- **Hydrogen no longer appears twice in reports.** Model IDs such as `gemini-4-hydrogen-tiered-high` left a second row cut off as `gemini-4-hydrog`.

## [0.35.9] - 2026-12-15

### Added
- **Beginner Mode says what Claude changed in each turn.** When Claude edits or creates files, one or two plain sentences ("This turn's highlight") appear above the terms, saying what changed for you first, and mentioning a deletion, a push, an install, or a file you never asked about. Press 7 to see the file and up to four changed lines, each with a plain explanation. `/terms` keeps a history of past highlights. Haiku receives up to 4,000 characters of the changes, so it uses a little more Claude quota on those turns; turns without file edits ask the same as before.
- **A Sun Moon Lake panel.** The whole panel is a live lake: the sky and the island sit behind the first card, their reflection behind the second, and light flickers down the water to the bottom. The sky follows your Mac or PC clock, from morning mist to a moonlit night with a lit pagoda and fireflies. When a quota is nearly used up, rain moves in until it recovers. Reduce Motion shows a still scene, and the animation pauses after 30 seconds unattended like every other panel.
- **A Sky Lanterns panel.** Paper lanterns rise over the Pingxi old street and its railway, in three sizes so near ones drift past large and far ones fade into a river of lights. The sky stays between dusk and night: it shows dusk by day and turns to night between 6:30 and 7:30 pm on your Mac or PC clock. When a quota is nearly used up, wind and cloud roll in and the stars fade until it recovers. Reduce Motion shows a still scene, and the animation pauses after 30 seconds unattended like every other panel.

### Changed
- **Clear Replies gives shorter replies.** In 0.35.8 Clear Replies re-explained everything mentioned earlier in the conversation, so replies often ran long. Replies now open with the conclusion, finish in a few plain sentences, and leave the checking steps and details until you ask. Code, commands, paths, and error messages are still quoted exactly. If Clear Replies is already on, the change applies the next time usage starts.

## [0.35.8] - 2026-12-15

### Added
- **Cache countdown in the Claude Code side pane.** Each idle or waiting conversation shows how long its prompt cache stays warm (for example "cache 3:42"), turning yellow in the last minute and "cache cold" once it lapses, so you know when picking it back up is still cheap.
- **A Christmas Eve panel.** Look out through fir branches at a full moon over a snowy village. Every so often Santa's sleigh crosses the moon: gold dust drifts up to the hanging star, light runs down the branches, and the village windows brighten one by one. When a quota is nearly used up, the lights and windows go out bit by bit until it recovers. Reduce Motion shows a still scene.

### Changed
- **Antigravity says "Not signed in" when it is.** When fetching quota fails, usage asks `agy login --status` (Antigravity 1.5.31 and later) and, if you're signed out, the card and side pane say so and point to `agy login` instead of showing an old value. Older Antigravity versions keep the previous behavior.
- **The Codex status line uses badges and a two-sided layout on Codex 0.174 and later.** The context warning, a used-up quota window, and the update notice show as colored badges, and model, cache, and context details sit on the right. Older Codex versions keep the plain one-line status line.
- **Switch Panel now opens a list beside the panel.** The old menu had grown to more than twenty entries. Settings → Switch Panel… now shows all the names next to the panel, and clicking one (or pressing Up and Down) switches the real panel at once. Panels you have not seen are marked New and listed first. It works the same on macOS and Windows.
- **Token Saver is now Clear Replies, and it aims at replies you understand on the first read.** Models keep getting better: they already answer briefly without being told, so trimming replies further saves little quota, and each new model does more with the same quota. So the mode now puts understanding first. The new instructions set one goal: each reply makes sense on its own, with the conclusion and the next step clear without scrolling back through earlier messages. Three habits serve it: lead with the conclusion, say again what an earlier item is instead of assuming the reader remembers it, and give only the numbers a decision needs. They replace about 25 sentence-level rules and are half as long. Code, commands, paths, and error messages still stay byte-exact. If the mode is already on, it switches to the new instructions the next time usage starts.
- **The side pane leaves a blank line between quota services and between conversations.** Each service's two quota rows, and each conversation's title and preview, used to run straight into the next one, so it took a second look to tell where one ended. Now a blank line separates them, with none after the last.

### Fixed
- **Codex cost follows the model of each response.** When Codex switched models partway through a turn, every token of that turn was charged to the model the turn started on. usage now reads the model Codex records with each response; older session files without it are counted as before.
- **Clear Replies uses the language you picked in the menu.** Its hooks read the terminal's `LANG` before the menu choice, so an English terminal with a Chinese menu got English instructions. They now follow the app's order (menu choice, then `LANG`, skipping `C.UTF-8`), and switching the menu language updates them.
- **Turning on a Claude Code-only feature without Claude Code now says Claude Code is missing.** Clear Replies, Resume Last Session, and Quota-Aware Mode said "Claude Code or Codex was not found" even when Codex was installed.
- **`usage doctor` no longer warns about the Codex hook when Codex or Clear Replies isn't set up.** It warns only when Codex has not approved the hook or has disabled it, the same cases the menu flags. The row's label no longer runs into its value either.
- **Codex no longer asks you to approve the Clear Replies hook again after usage updates it.** When another SessionStart hook came after usage's, the update moved usage's entry to the end of the list, and Codex treated it as a new, unapproved hook. It is now updated in place.
- **Claude quota no longer stays weeks old when you only use Claude Code inside the desktop app.** That setup never runs the status line hook, so usage showed an old cache, often 0%. A newer reading from the desktop app, for the same organization, now replaces it.
- **The usage-dash side panel no longer overlaps itself in the Claude desktop app.** Section titles covered the first row of each box, and long session previews ran past the border. The terminal layout is unchanged.
- **Windows: switching panels no longer leaves the panel shifted sideways.** Near the right screen edge, or at 125%, 150% or 175% scaling, the panel could move left and never come back, and that position was saved.
- **Windows: choosing the panel that is already showing no longer freezes it.** It stayed frozen until usage was restarted.
- **Windows: the taskbar quota label no longer covers a taskbar button right after you change display scaling.** It could overlap for up to 2 seconds.
- **Antigravity quota now follows agy 1.5.22 and newer.** usage reads it with `agy usage --json`, which does not stop at the folder-trust prompt, and a reset time of 1970-01-01 is treated as unknown instead of "resets in 0m".
- **The agy status line's context bar matches its window size again.** Since agy 1.5.30 the reported percentage is measured against the auto-compaction limit, while the bar is labelled with the full window.
- **Estimated cost can no longer bill cache writes left over from Claude Code's compaction copy.** The 1-hour cache-write part is now capped at the total.
- **Resume Last Session no longer quotes an API error as Claude's last reply.** When a reply was blocked or failed, Claude Code saves the error message in its place, and the next session opened with "Claude's last reply: API Error: …". Error messages are now skipped.

## [0.35.7] - 2026-12-13

### Added
- **The weekly row marks an early reset.** When Claude Code, Codex or an Antigravity model group gets its weekly limit reset before the scheduled time, the row's reset line reads "Reset early · Next in 6d 20h" for 24 hours and a notification tells you once. Switching accounts does not count as a reset.
- **Codex's weekly row shows how many usage resets you have left.** When Codex weekly usage reaches 80%, or an unused usage reset is three days from expiring, the row shows "Usage reset ×1". Near expiry the note turns orange and one notification tells you where to redeem it in Codex. If you redeem one yourself, the row says "Reset used" and no notification is sent. Reading the count makes no model call and uses no quota. Both notifications follow the Usage Alert Notifications switch.
- **A Phoenix panel.** A watercolor of a red sun, clouds and waves fills the panel behind translucent rice-paper cards, with a cherry branch resting on each card's top edge and petals drifting down. The phoenix in the painting flaps its wing, sways its tail and floats; every 24 seconds it flies out in front of the cards for a few seconds, then settles back into the painting. It never blocks clicks or drag-to-reorder. The painting shifts a few pixels with the mouse; the cards never move. Reduce Motion stops all of it.

### Changed
- **Animated panels pause their motion when you leave them alone.** The panel stays on screen after you click into another app, and an animated panel such as Phoenix kept the GPU busy the whole time. After 30 seconds without the panel being opened, pointed at or clicked, its animation stops where it is; the numbers keep updating. Moving the pointer over the panel or opening it again starts the motion at once.
- **Windows: the panel's settings menu opens one level at a time.** Submenus used to unfold in place, so opening Switch Panel pushed 22 panels into the middle of the menu and stretched it past the screen. Clicking an item with › now replaces the menu with that submenu, with a ‹ row at the top to go back. Switch Panel lists the panels in two columns.
- **Windows: the panel's settings menu is grouped like the Mac one, and alert thresholds can be picked from it.** Settings now sit in three groups (app settings, switches shared by Claude Code and Codex, Claude Code), with Language moved into app settings. Usage Alert Notifications opens a submenu with the on/off switch and the 50/70/80/90/95% thresholds, which used to be reachable only from the tray icon's right-click menu.
- **Windows: the panel's settings menu stays open after you change a setting.** Turning on a switch or picking a language, tray icon or number mode used to close the menu, so changing several settings meant reopening it each time. The tick moves as soon as you click, and moves back if the setting could not be changed. Switching panels, Blog, Check for Updates and Report Issue still close the menu.

### Fixed
- **Codex costs for GPT-6.3-Astra and GPT-5.6-Sol stay right when the price table cannot be downloaded.** The built-in fallback prices had no GPT-6.3-Astra and charged GPT-5.6-Sol at its old, lower rate.
- **Antigravity auto-start no longer spends your Claude and GPT quota.** The keeper asked Antigravity for Gemini 3.8 Flash (Low), which it no longer offers, so Antigravity fell back to your default model (for example Claude Sonnet 5.5 High) and the ping failed once that group's weekly quota ran out. It now uses Gemini 4 Hydrogen (Low), which counts against the Gemini group.
- **Windows: the panel opens when usage was unzipped with Extract All.** Windows marks a zip downloaded in a browser as coming from the internet, and Extract All copies that mark onto every unpacked file. .NET then refused to load the DLLs the panel needs, so the tray icon appeared but clicking it showed an "Unhandled exception in script" error instead of the panel. usage now clears the mark from its own DLLs when it starts.
- **Windows: fewer Defender false alarms on usage.exe.** Windows Defender flagged usage.exe as `Trojan:Win32/Sabsik.EN.A!ml` (#509). The `!ml` ending means its machine-learning model guessed, not that it found known malware: every app packaged with PyInstaller starts with the same launcher, which some malware also uses. usage.exe now ships with a launcher compiled from source for usage alone, and without UPX compression. This lowers the chance of a false alarm but cannot rule one out; a trusted code-signing certificate is still pending.
- **Windows: closed animated panels no longer use CPU.** Closing the tray panel only hid its window, and its animations kept running. With Snow Village, Phoenix or Plush Pals selected, usage kept using a third of a CPU core or more while the panel was closed. Animations now stop when the panel closes and start again when you open it.
- **The World Cup panel no longer keeps the previous panel's height.** Switching to World Cup from a taller panel, such as the default one, kept that panel's window height, so a long empty pitch sat under the project rows until usage was reopened. With a fixed minimum height for the pitch, the panel is the same height whichever panel you switch from.
- **Antigravity no longer shows another account's weekly quota after you switch accounts.** If the Antigravity CLI's sign-in could not be read for a moment right after a switch, and the new account reported only its 5-hour window, the weekly row showed the previous account's weekly quota as the new account's and kept showing it. A weekly window is now carried over only when both readings come from the same account.

## [0.35.6] - 2026-12-09

### Added
- **Two paper-cut panels: Snow Village and Firefly Forest.** Each panel is one paper-cut diorama: a night sky, distant hills or trees, and trees down both sides sit behind translucent cards, with snow or a leafy vine resting on each card. Snow falls or fireflies drift and blink, and the background layers shift slightly with the mouse for depth. The cards stay still. With Reduce Motion on, the animation and the mouse effect stop.

### Changed
- **The Windows menus group the tray and taskbar settings under one submenu.** Tray Display Source, Tray Number, Show Taskbar Quota and Taskbar Services now sit under **Tray & Taskbar** in the panel menu and the tray menu, so the top level is shorter. They are renamed to say what they do: **Tray Icon Shows**, **Show Numbers As** (it changes the taskbar label too), **Show Quota on Taskbar** and **Taskbar Services**. Taskbar Services notes that you can pick 1 to 4 and is greyed out while Show Quota on Taskbar is off. In the panel menu, labels line up whether or not they have a check mark, and each submenu has a guide line on its left. The settings themselves are unchanged.
- **Picking several services in the Windows panel menu no longer closes the menu after each one.** In **Taskbar Services** and **Hide Sections**, each click updates the check mark and leaves the menu open with the same submenus expanded, so you can tick several in a row. Other items still close the menu.

### Fixed
- **usage no longer keeps one CPU core busy when you have more than 16,384 Claude Code logs.** The history cache had a fixed size. With more log files than that, every refresh pushed each file out just before reading it again, so all of them were parsed again on every refresh; one user with 18,367 logs (36 GB) had a core at 100% for 21 hours. The cache now grows with the number of files it reads and drops entries for deleted files. Codex and Antigravity history work the same way. Thanks @pierre-b for the report (#485).
- **On Windows, reading Antigravity conversations no longer keeps their database files locked.** The connection was only closed when Python freed it, so Antigravity could fail to delete a conversation that usage had just read. It is now closed as soon as it has been read.

## [0.35.5] - 2026-12-06

### Added
- **You can now pick usage's interface language.** A new "Language" submenu in the menu bar (and the Windows panel and taskbar menus) switches between the supported languages right away. On macOS, System Settings can also set a language for usage alone. The order is: the `USAGE_LANG` environment variable, then your menu choice, then the system language. `LANG=C` and `LANG=POSIX` are ignored, so they no longer override your choice or the system language.
- **The Windows taskbar label can show up to four services at once.** **Taskbar Services** in the tray menu and the panel menu lists Claude, Codex, Antigravity, Grok and Muse as checkboxes; pick one to four. Two stack in one column and three or four sit in two columns of two rows, each in its own warning color. With nothing picked the label still follows Tray Display Source. With two or more services the text shrinks from 10 pt to 8 pt so two rows fit the taskbar; a single service keeps 10 pt.
- **The Windows tray can count quota used instead of quota left.** The tray icon and the taskbar quota label always showed the percentage left, which reads backwards next to the status line, the panel and Claude Code itself, which all count up. **Tray Number → Quota Left / Quota Used** in the tray menu and the panel menu switches between them; Quota Left stays the default. The taskbar label now says which one it is, for example `Claude: 40% left` or `Claude: 60% used`. Only the number changes: the color still turns amber at 50% left and red at 20% left, so red means the same thing either way.

### Fixed
- **The Windows taskbar shows when Antigravity's weekly quota runs out.** It counts down to the reset when the time is known. Otherwise it shows 0% left or 100% used. Hover text and the taskbar label also agree on how much quota you've used.
- **On macOS, Follow System uses your first supported language.** If usage doesn't support your first choice, it checks the rest of your language list before using English.
- **Claude's status line now shows how much of the full context window you've used.** With Claude Code's default settings, the status line showed the wrong percentage and overestimated the token count. It now uses the actual token count and marks where Claude will automatically compact the conversation on the progress bar.
- **Antigravity CLI no longer opens a browser sign-in page when usage runs it in the background.** If the network dropped right after a wake-up, `agy` could fail to refresh its token and open a sign-in tab on its own; the offline check could not catch this because the network was still up when the check ran. usage now puts do-nothing `open` and `xdg-open` stand-ins first on `agy`'s PATH, so it only prints the URL and exits with an error, which usage already reads as "signed out". Signing in from your own terminal is unaffected.
- **The "update available" and "shared mode" prompts no longer freeze usage either.** Like the "What's New" notice fixed in 0.35.4, they were dialogs that held the whole app until someone clicked them; the shared-mode prompt even kept the menu bar icon from appearing at launch, and came back on every launch if usage was quit before it was answered. Both now use the same floating window: it shows on every Space, does not take keystrokes from the app you are typing in, and Escape or the close button counts as "Later" for the update prompt. (#457)
- **A hidden Muse card no longer leaves an old Muse reading in front of Claude.** Hiding the card used to stop every Muse check, so the last reading never updated, and the status line hint and `usage status --json` kept showing it as current; after a Muse plan ended, Claude was told Muse still had quota until the old reset time passed. Hiding the card now only hides it: usage keeps running the free `muse usage` check, the same way Codex, Antigravity and Grok keep updating while hidden, and still never runs the `muse exec` probe that spends quota. Once Muse answers that the plan has ended, usage stops asking until Muse is used again or usage restarts, instead of checking every 5 minutes for good.
- **Hiding a card now also silences its quota notifications.** Hiding Claude, Codex, Antigravity or Muse used to hide only the card; its "almost used up", "used up" and "quota is back" notifications still arrived. They now stop while the card is hidden. usage keeps tracking the quota in the background, so showing the card again does not replay notifications from while it was hidden.

## [0.35.4] - 2026-11-27

### Added
- **usage is now Codex's status line on Windows too.** The status line switch and the "Set Up Status Line" button set up Codex 0.172 or later the same way as on macOS, running the provider with the Python that usage already uses for the other status lines. If that Python moves, for example after you upgrade it, the next setup points Codex at the new one.

### Fixed
- **Skyline's status pill no longer jumps to a second line when the panel opens.** In Chinese, "↻ Refreshing…" was a few pixels too wide to sit beside the rate, so the status dropped below it for about a second and came back once the refresh finished. The pills are slightly tighter now so both fit on one line.
- **The "What's New" notice after an update no longer freezes usage.** It used to be a dialog that held the whole app until someone clicked it. After an unattended update, or when it opened on another display or Space, usage looked alive but stopped responding and ignored Quit, and killing it brought the same dialog back on every launch. It is now a small floating window that shows on every Space, does not take keystrokes from the app you are typing in, and closes with Return, Escape or its close button. It does not come back after a relaunch. (#457)
- **A background refresh that fails now leaves a record in the app log.** Such errors used to be discarded, so a refresh that kept failing left no trace. They are now written to `~/Library/Logs/usage/usage-app.log`.

## [0.35.3] - 2026-11-27

### Added
- **New Skyline theme that follows your clock and the seasons.** Each card's header carries a pen-drawn strip of one continuous scene: sky, hills, city, street and harbour. Dawn, day, dusk and night each have their own sky, and at night the whole panel turns dark with lit windows. Blossom, green trees, red leaves or snow follow the month. It checks the time every five minutes and only uses your Mac's clock.
- **usage is now Codex's status line (macOS, Codex 0.172 or later).** Codex's footer shows the same line as Claude Code's status line: project and branch, 5-hour and weekly quota with reset times, session length, model and reasoning level, cache hit rate and context window, plus the long-chat warning and the update notice. Codex gives a provider one row, so the two lines are joined and the warning comes first. The status line switch sets it up and turns on Codex's experimental Custom status line; a provider or default you pick in Codex's `/statusline` is left alone.

### Changed
- **The menu has a Blog item, and AI Update Daily is gone.** Blog opens usage's blog at getusage.app, in Traditional Chinese for Chinese and in English otherwise; the AI Update Daily item was removed. The Windows tray menu matches.

### Fixed
- **Weekly-only Claude plans show their weekly quota in the menu bar.** A plan with no 5-hour window showed `--` there and ranked last; it now shows the weekly percentage, as Codex already did. The Windows tray icon and taskbar label do the same.

## [0.35.2] - 2026-11-25

### Added
- **Twelve hidden Plush Pals: Bobo, Zippy, Twinkle, Tantan, Minto, Shandou, Nibo, Boqi, Zapi, Lei Tuan, WuQiu and Ban Ban.** They stay out of the normal line-up. When the panel loads there is a 1 in 10 chance one of them starts at the front, and each time the line rotates there is a 1 in 10 chance one of them hops in instead of the next regular pal. Each has ten poses: the usual five, plus waving to a neighbour, a big stretch, running when quota burns fast, a startled jump and a signature move it strikes now and then while waiting.
- **Hidden Plush Pals unlock one a week, with a collector's book.** From Tuesday 1 December one hidden pal unlocks each week, in a fixed order; a pal that has not unlocked yet never appears. The first time you open the panel after a pal unlocks, it hops into the line, so a new pal is never left to chance; pals you have already met keep their rare random turns. The first time you meet one, a collectible card flips up and files itself into the book at the left end of the line. The book shows every hidden pal as a numbered card: found ones in colour, standing out of their frames and bobbing gently (hover to tilt), unlocked but not yet met as silhouettes, and the rest with their unlock date. Finding them all turns the book gold. The book scrolls when it is taller than the panel. With Reduce Motion on, the card and the tilt are skipped.
- **Share a hidden pal's card (macOS).** When the card flips up it now grows to fill the panel and waits, with Share and Keep underneath. Share offers Post to Threads, Post to X, Copy Image, Save Image and More…. The picture is the card itself, with the usage link on its last line, on a 4:5 sheet. Threads and X open their post page with a line of text and the link filled in, and the picture is already on the clipboard, so ⌘V adds it. Save Image puts it in Downloads; More… opens the macOS share menu (Messages, AirDrop and other apps). Found pals in the book carry a share badge: click one to open its card again with Share and Close. Windows keeps the old card without sharing.
- **Share today's usage as a card (macOS, every panel except World Cup).** A round share button sits at the right end of the footer's Today line, in the panel's own colours. It opens a Plush Pals card on every panel: today's date, a pal, today's token total, and a bar splitting today's tokens between services, with each service's tokens and share underneath. Services you did not use today are left out, and so are project names and costs. On the Plush Pals panel the pal comes from the line; elsewhere it is a random regular pal, never a hidden one. Share, the menu and the 4:5 picture work as they do for the hidden pals.

### Fixed
- **Plush Pals opens on Windows and keeps your collection across launches on macOS and Windows.** The panel also remembers daily greetings and which weekly quota resets it has welcomed.
- **The collector's book catches up on missed unlocks.** Each newly unlocked pal gets a turn, cards open one at a time, and the book's tooltip and card animations work at the panel's current language and scale.
- **Today's share card includes Antigravity.** Sharing is available once today's totals are ready, and the card's date matches the day counted.
- **Sharing confirms when an image is saved.** The card stays open and shows an error if the save fails. Confirmations for Threads and X stay centered and readable.
- **Claude quota picks the newer eligible reading for the signed-in organization.** A newer Desktop reading can beat Claude Code's cached reading even when the two observations are less than a minute apart. usage can also read the matching Desktop HTTP cache without a history file when Claude Code identifies the organization.
- **Claude quota from the desktop app works again on macOS.** Claude Desktop now keeps its HTTP cache in Chromium's simple-cache format, one file per response, and has stopped adding samples to `plan-usage-history.json`. usage only read the older block-file cache, so if you used Claude only in the desktop app the Claude card stayed at `--` or kept an old number. usage now also reads the simple-cache format. It takes the newest usage response Desktop stored in the last two hours, including ones with a query string such as `?via=plan`, and checks each one's checksums before using it. As before, it reads only local files, read-only, and sends nothing over the network.
- **Quota used in the desktop app now shows up even after a terminal session.** Before, once a terminal Claude Code session had reported quota, usage kept showing that number and never looked at the desktop app, so usage in the app afterwards went missing (for example 37% in the menu bar while the app's own Usage page said 55%). Now, when the terminal reading is more than two minutes old and Claude Desktop has a newer one for the same organization you are signed in to in Claude Code, usage shows the Desktop number, in the app and in `usage status`. If the organization can't be matched, the terminal number stays.
- **The Claude card explains what to do when it can't read quota from an installed Claude Desktop app.** It asks you to open Settings → Usage and wait a minute. If quota still doesn't show, it explains that a Desktop update may have changed how the app stores data and asks you to report it on GitHub.
- **Antigravity's Gemini 4 Argon now reads the shared Gemini quota.** Antigravity CLI 1.5.16 dropped Argon's separate pool, so Argon shares the Gemini weekly and 5-hour limits. usage still looked for the old Argon pool, and Orchestrator models read the Claude / GPT pool. Now both read the Gemini pool in the status line, and the report counts Argon and Orchestrator conversations toward Gemini instead of dropping them. When the menu bar switches from Argon to Gemini, the burn rate starts over instead of showing a sudden jump.

## [0.35.1] - 2026-11-23

### Added
- **Report an Issue opens a prefilled bug report.** The panel menu (macOS) and tray menu (Windows) gain the item. It opens a new GitHub issue with the bug template's sections and an Environment block: usage version, install method, OS, CPU, Python, language, panel theme and which AI cards are shown. It includes no paths, usernames, quota figures or logs.
- **Two new Plush Pals: Prickle the hedgehog and Shelly the otter.** There are now thirteen pals. The row under the cards never squeezes them closer than before: pals that do not fit wait offstage, and every few minutes the last pal in line hops out and the one that has waited longest hops in. Who starts onstage is shuffled each time the panel loads.
- **Four more Plush Pals: Swirl the snail, Pinch the crab, Puff the pufferfish and Tuft the cockatoo.** There are now seventeen pals, each with the same five poses, and they take turns in the line like the others.

### Changed
- **Less memory for history, and no reparsing on large Codex histories.** Equal values loaded from the disk caches now share one copy (about 174 MiB → 162 MiB after three refreshes on real data). The per-file cache limit rose from 4,096 to 16,384, so a Codex history with more files than the old limit no longer reparses part of itself on every refresh.

### Fixed
- **Claude quota now updates while you work in an IDE extension or Cowork.** Before, usage read Claude quota only from the status line, which IDE extensions and Cowork never draw, so the menu bar kept the last terminal session's number for hours with no warning. Now, when the status line has reported no new quota for 15 minutes and Claude Code's own cache is newer for the same account, usage shows the cache and says how old it is (it can lag by 20–30 minutes). Quota recorded for another account is no longer shown after you switch accounts, and quota notifications are tracked per account, so switching from an exhausted account no longer reads as a reset.

## [0.35.0] - 2026-11-22

### Added
- **New panel theme: Plush Pals.** Cream cards with a brown stitched rim, and eleven original plush animals that stroll along a row under the cards. One pal sits on each quota bar at its current percentage; it looks worried from 80% and falls asleep when the quota runs out (whichever of the 5-hour and weekly quotas is closer to the limit), and wakes up cheering when it resets. The pals speak up only when it matters, one speech bubble at a time: when a quota reaches 80%, runs out or resets; when a sleeping pal's quota is about 10 minutes from resetting (it stretches); when the current pace would empty a quota early (saying how long is left, and which other tool still has room); when Claude or Codex reports an outage and when it recovers; when today's usage passes yesterday's (the line cheers); on the day's first visit, with a greeting that fits (a weekly quota that just reset, a return after a few days, Monday or Friday, or the time of day); and after midnight. Now and then two pals in line chat or one dozes off. In December snow falls across the panel and a felt Christmas tree, a different one each day, stands at its end. Click a pal to see its name. Pick it from **⚙ Settings → Switch Panel**; there are now 18 themes. The panel always uses its light look, whatever the system appearance.

### Changed
- **Beginner Mode lets you mark terms one at a time and skips project names.** Press 4–6 to mark a single term understood; 9 still marks all three. Branch names, PR numbers, file names, paths and bare numbers no longer take the three hint slots, and every hint must appear in Claude's answer.
- **Beginner Mode treats two names for one idea as one term.** Once you mark "分支（branch）" or "PR（Pull Request）" understood, "branch", "分支", "PR" and "pull request" stop appearing as new hints, and typing either name counts as knowing it.

### Fixed
- **Beginner Mode loses fewer "understood" marks when two conversations save at once.** Each change now re-reads the term list right before saving. It also stops asking Haiku for terms while the term list is unreadable, and the 5-hour pause now follows that quota's own reading time and reset.
- **Beginner Mode explanations are no longer cut off mid-sentence.** Haiku is asked for a complete short phrase, and the length limit doubles to 80 characters. An explanation saved half-finished is replaced the next time its term comes up.
- **Beginner Mode hints only what the answer really uses.** A term learned under one name no longer comes back under its other name, whichever came first. `API` no longer counts as appearing just because the answer says `RAPID`. PR numbers like `PR #42`, Windows paths and branch names such as `fix/test` no longer take hint slots, and one malformed term after a line of preamble no longer drops the others. Each reply also reads the term list fewer times.

## [0.34.25] - 2026-11-21

### Changed
- **Every panel shows that the project range button cycles.** The button reads `Today ⇄`, matching the Antigravity `Gemini ⇄` button, so it is clear that clicking it steps through Today, Yesterday, 7 Days, Month and All Time.
- **The Windows 95 panel uses three text sizes instead of six.** Card titles, row labels, percentages and the daily total are 15 px; project rows, the rate line and every button are 13 px; reset times, costs and the credit line are 11 px. Before this, card titles were smaller than the rows below them, and the `Gemini ⇄` button was smaller than the other title-bar buttons.
- **Project bars in the Windows 95 panel are easier to compare.** They were 3 px tall, and the beveled border left about 1 px of green. They are now 8 px tall, 9 px for the top project.
- **The Newspaper panel looks like one design.** Project bars were thin rounded strips; they now use the same square, outlined track as the quota bars. The `Gemini ⇄` button is square like the settings button instead of pill-shaped, and the Antigravity icon sits on a gray square like the Claude Code icon.
- **The Antigravity header in the Cloud Observation panel is easier to read.** The `Gemini ⇄` button used a pale purple that nearly disappeared on the white glass card; it now uses the same deep purple as the Antigravity icon. The icon's backing circle, which was translucent white, is now light purple, so it no longer blends into the card.
- **The bottom card in the Cloud Observation, Aquarium and Prism Arcade panels has more room.** The rate line and the daily total sat 5 px from the divider between them; the gap is now 8 px on each side, matching the space above the buttons.
- **The Prism Arcade project card has an icon instead of the letter `P`.** It now shows a folder with small bars, in the same badge as the Antigravity and Grok icons, so it no longer looks like a placeholder.
- **The fallen leaves in the Maple Dusk panel's bottom corners look like they landed.** Each corner had three leaves crowded into about 50 px, some turned sideways or upside down and lying across the card border. Each corner now has one large and one small leaf, lying nearly flat with a soft shadow, below the bottom card.
- **The Catppuccin panel shows project names in their real case.** Names were forced to uppercase, so `esun-daytrade` appeared as `ESUN-DAYTRADE`, and the daily total read `TOKENS` while project rows read `tokens`. Project names and the unit now keep their case; labels and buttons stay uppercase.
- **The Catppuccin flavor switcher labels each swatch.** The four squares at the bottom had no text, and the three dark flavors looked almost the same. Each square now has its name below it (Latte, Frappé, Macchiato, Mocha), and the selected one is highlighted.
- **The Heart Monitor panel's quota bars no longer touch the reset time.** The bar sat 2 px below the reset line, and its 80% tick rose into the text. The gap is now 6 px.
- **The Origami panel no longer hides text under its dark folds.** The first-place rank badge was half light and half dark, so its white `1` disappeared. The folded corner at the bottom right of each card was dark where the last reset time sat. The badge is now two shades of deep blue, and the corner fold is smaller and dark only at its tip, so reset times, percentages and costs stay on light paper.
- **The stars in the Black Hole panel twinkle.** Only 8 of 120 stars changed brightness, and only slightly, so the background looked still while the black hole turned. Now 40 stars fade in and out, each at its own pace, and the six largest flash a small four-point glint at their brightest.
- **The butterflies in the Lepidoptera panel no longer hide the text they fly over.** They drift above the cards and reached 85% opacity mid-flight, so their outlines covered reset times, the Settings button and the status line. They now peak at about 45%, so the text stays readable while they still fly over the cards.

### Fixed
- **Token counts in the panel show their unit again.** The `tokens` unit next to project and daily totals went missing when the panels moved to HTML in v0.5.0, so numbers like `567,641` had no label. Every panel now shows the full count followed by a smaller, quieter `tokens`, for example `567,641 tokens`. Counts stay exact and are never abbreviated. In the narrowest panels the project name is slightly smaller, so a 13-character name still fits beside a nine-digit count.
- **The settings button stays at the right edge of the card.** Before this fix, hiding Claude Code moved the button to the next card but left it right after the card title, or right after the Gemini button on the Antigravity card. It now sits at the right edge, as it does on the Claude Code card.
- **Pick Up Where You Left Off now hands over how the last session ended.** Before this fix, the note a new conversation received listed only commits Claude made, so merges, tags and pushes you ran yourself with `!` were missing, and Claude was always told to propose a next step even when the last round was finished. The note now adds Claude Code's own end-of-session recap, used only when nothing happened after it, or else the opening sentences of Claude's last reply. It lists merged PRs, created tags and pushes that succeeded, newest first, and tells Claude to say a finished round is finished instead of inventing a next step. Claude Code's compaction text is no longer shown as your latest request, messages you queued while Claude was busy are now included, a request you resent with more detail is listed once, and after `/clear` the note picks the conversation this window just cleared. The uncommitted-changes line now says it describes the current working directory, because it is checked when the new conversation starts.

## [0.34.24] - 2026-11-20

### Added
- **New panel theme: Maple Dusk.** Maple leaves drift down over a gold-to-violet sunset, behind and in front of violet glass cards that let the sky show through, with small piles of fallen leaves in the bottom corners. Pick it from **⚙ Settings → Switch Panel**; there are now 17 themes. The leaves stop moving when macOS Reduce Motion is on.

### Fixed
- **The Muse quota card disappears once the subscription ends.** Before this fix, usage kept showing the last saved Muse quota after a subscription lapsed. Once its reset times passed, the card, the Claude Code quota line and the notifications treated that quota as unused. usage rechecked only after a new Muse conversation, so it never noticed. It now reruns the model-free `muse usage --json` at most every 5 minutes, which also brings the card up to date within about 5 minutes of using Muse instead of 30. When Muse reports that the account has no subscription allowance, usage deletes the saved quota without falling back to a `muse exec` model call, and the card disappears. It comes back once Muse reports quota again.
- **A Codex window past its reset time reads 0% and Reset.** Before this fix, both its usage and its reset time showed `--`, which looked like missing data. It now matches Claude Code and Antigravity until Codex reports a new reading.
- **An Antigravity day that was counted too high can now be lowered in the year ledger.** Before this fix, when a fresh recount matched the daily snapshot, usage kept the snapshot's missing record of which counting version produced each day. A day saved before the token-counting fix therefore stayed too high after upgrading. Only days replayed from the snapshot now keep the stored versions.
- **The year report no longer shows two totals for the same day.** The report read or built its cached year before saving the new snapshot, so the detail showed the corrected total while the heatmap showed the old one, and that old year stayed cached for 6 hours. The snapshot is now saved first, and a verified recount of an outdated ledger day skips the cache.
- **The year report includes this run's activity even when the ledger is busy.** If another process held the ledger lock for too long, the report fell back to the ledger on disk without the days counted in this run, then cached that incomplete result. usage now adds those days in memory and does not cache the incomplete report.
- **usage no longer stops with an error when it cannot create the ledger's lock folder.** It now handles this the same way as a lock file it cannot open.
- **A Muse 5-hour limit shows up as a current reading.** When Muse refused a request because the 5-hour quota was used up, usage kept the previous reading's check time. The card looked stale, the "used up" notification was skipped, and usage checked again sooner than intended. The refusal now carries its own check time.
- **A newer Codex Spark reading no longer replaces the general Codex reading.** When the Codex database held a newer reading for the dedicated Spark quota, it replaced the general reading from the session logs, and a general-quota rejection looked expired. Readings for different quotas are no longer merged.
- **Repairing Token Saver no longer replaces a newer hook with an older one.** When a prompt file or settings entry was missing, usage overwrote the installed Token Saver hooks with the copies bundled in the app, even if the installed ones were newer. usage now replaces a script only when it is missing or older, and restores just the missing parts, the same way it repairs the resume hook.
- **Quota-aware mode says when Claude Code's own quota was last read.** The "Claude Code's own quota" line left out the "(last updated ...; it may have reset since)" note that the same windows carry elsewhere, so an old reading could look current. The quota-aware hook updates to 1.20.
- **CSV exports show "—" for a project whose cost is unknown.** They used to write 0.00, which read as free. Both the app's export and the export inside a saved report now write "—", the same as model rows.
- **An exported report reopens with the same date shortcut.** A report exported from a shortcut such as All reopened as a manual date range, without the shortcut and its history note. A report exported with hidden project names reopened with empty date fields. The export now stores the shortcut and restores it.
- **Reports show Gemini 4 Neon by its short name.** The model table listed Antigravity's new Gemini 4 Neon models by their full IDs; they now read "Neon 4", like the other models.

## [0.34.23] - 2026-11-19

### Fixed
- **Antigravity days in the snapshot now show the corrected token totals.** Before this fix, the daily snapshot replaced a saved day only if the new total was at least as large. Antigravity days saved before the token-counting fix were too high, so the smaller corrected totals never replaced them, in reports or in the snapshot file. The snapshot now records which counting version produced each day. It replaces an old Antigravity day only when every session and every other tool's records from that day are still on disk. The year ledger updates that day only after the snapshot has replaced it, and reports no longer add the old difference back from the ledger.
- **CSV exports no longer drop the 10th project when old total-only records exist.** The project CSV export took the top 10 rows first and set aside old total-only records second. Those records took one of the 10 places, so the 10th project was left out. The export now sets aside old total-only records first and then takes the top 10 projects, the same way the report chart does. The old records get their own row at the end.
- **Usage with no project name shows as "unknown", not "Old records (totals only)".** When Codex can't find a session's working directory, it records the project as `unknown`. The report treated every `unknown` project as old total-only history. The report and its filter now check whether a row came from the old total-only ledger. Only those rows are labeled "Old records (totals only)"; current usage with no project shows as "unknown".
- **Generating a report no longer erases days that background updates just saved to the year ledger.** The year ledger was protected only by a lock inside a single process. When the report ran in a separate process, the report and the background updates could write the ledger at the same time, and one write could erase days the other had just saved or backfilled. usage now creates a lock file next to `year_ledger.json`, so only one process at a time can read, merge, and write the ledger. If another process holds the lock for more than 10 seconds, usage skips this update and tries again later. It never writes without the lock.
- **usage no longer sends a Muse "restored" notification just because the reset time passed.** For Claude Code, Codex, and Antigravity, usage sends nothing when the reset time passes; it waits for a new reading. For Muse, it treated the 0% shown after the reset as a real reading. So when Muse sat idle and was not checked again, usage sent a "restored" notification on macOS and Windows. usage now handles Muse the same way as the other tools.
- **Quota-aware mode no longer repeats a warning when the reset estimate moves earlier.** If the estimated reset time moved more than ten minutes earlier, usage treated it as a new window and sent the same warning again. This happened, for example, when Antigravity switched between its two quota sources. Now, as long as your usage stays at the level you were already warned about, you won't get the warning again, whichever way the estimate moves.
- **Turning on the status line with only the Grok CLI installed no longer reports a failure.** usage installed the Grok status line, but the switch still showed an error because it found neither Claude Code nor Codex. It now reports success once the Grok status line is set up.
- **Muse readings use the time Muse's server checked the quota.** When usage read an old allowance again, the reading could look new. The Muse card and the status line now use the server's check time to decide on the stale notice and to show the reading's age.
- **Quota-aware mode shows how old a reused Claude Code reading is.** When the status line redrew, an old reading could look current. usage now records a separate reading time for each quota window, so a fresh five-hour reading no longer shows the weekly reading's age. The status line hook updates to 1.21 and the quota-aware hook to 1.19.
- **Repairing the resume hook keeps newer scripts.** When the prompt file goes missing, usage restores it and leaves a newer installed script in place.
- **All-time reports include earlier Claude Code activity.** The report used to start on the first day with token usage, so it left out earlier days that had activity but no token records. It now starts on the earliest day with either, and the date picker can select that day.
- **A Codex quota rejection now applies only to its own quota.** When a dedicated quota such as Codex Spark was rejected more recently than the general Codex quota, usage hid the general rejection and showed the general window below 100%. usage now keeps the latest rejection for each quota and applies it only to the matching window.
- **New Codex models are announced only once.** If a model showed up in usage logs first, usage announced it, then announced it again in the same conversation when the model later appeared in the Codex model list. usage now reuses the first record and keeps its first-seen time.
- **GPT-6.2 Sol and GPT-6.2 Astra have prices when offline.** When the price table could not be downloaded, usage counted Codex's new GPT-6.2 models at $0. The built-in fallback price table now includes them: Sol $2 / $10 and Astra $8 / $40 per million input / output tokens.
- **Report exports are named after the dates they cover.** HTML, CSV, and PNG exports used to be named after the day you exported them. If you opened a filtered export months later, you couldn't tell from the file name which period it covered. Files are now named like `usage-report-2026-10-01_2026-11-17.csv`. Reports without a date picker still use the export date. An exported HTML report reopens at the same dates.
- **Token Saver's rules against analogies, emoji, and decorative tables now apply only to Claude's own replies.** Articles, posts, and slides you ask Claude to write no longer have to follow them. If you ask for a post full of analogies, you no longer run into a conflict with Token Saver.
- **Token Saver no longer allows a short reply to call unverified work done.** After Claude edits files or runs commands, its reply now says what it verified, and says plainly when work is untested or only partly done. Claude writes out unverified assumptions and open risks in full. Teaching rules in your CLAUDE.md, a request for an analogy, or saying you don't follow now take priority over keeping replies short. The rule against made-up abbreviations also no longer says that abbreviations save no tokens, because there was no evidence for that.

## [0.34.22] - 2026-11-16

### Fixed
- **The Windows tray tooltip no longer lists a tool you hid under Hide Sections.** Claude and Codex were always listed, even when hidden, and their lines could push the last tools past Windows' 127-character tooltip limit. A hidden tool's line is now left out; the tool chosen as Tray Display Source stays, because the icon shows its number.
- **Menu bar icons are visible again on a dark menu bar.** The Claude, Codex, Antigravity, Grok, and Muse icons were drawn black even when the menu bar was dark, so on macOS Tahoe they disappeared against it. They now follow the menu bar's text color in light and dark. Reported in #352.
- **The Antigravity card no longer goes stale when only its weekly reading is carried over.** When the weekly reading could not be refreshed, the whole card was marked stale, which stopped the 5-hour burn rate, notifications, and the window keeper. Now only the weekly row shows its age, and the 5-hour row keeps working.
- **Quota notifications no longer use a reading from before the window reset.** After the reset time passed, the old percentage could still send a "used up" notification or block the next window's notifications. On macOS and Windows, a window past its reset time now ends quietly.
- **Projects that use only unpriced models show "—" instead of $0.00 in the report,** including after date filtering.
- **The Windows tray now reports a failed status line toggle or hook install** instead of failing silently.
- **GPT-OSS, which Antigravity retires on 2026-11-18, was removed from the Claude and GPT model group,** and Antigravity group models with hyphenated names now match your usage logs.
- **Gemini 4 Carbon now shows as "Carbon 4".**
- **Switching to an account without a 5-hour limit no longer keeps the previous account's 5-hour usage.** The status line and quota-aware mode filled the missing window from the old account, so they could show 99% used on an account that has no 5-hour limit. A missing window is now filled only from the same account. The status-line hook updates to 1.19 and the quota-aware hook to 1.17.
- **The status line switch shows as on when only Grok uses it beside your own Claude Code status line.** It showed as off, and turning it on installed the status line again instead of turning Grok's off.
- **Quota-aware mode no longer announces a Codex model a second time when you first use it.** A model already recorded from the Codex catalog was announced again from your usage logs.
- **New Antigravity models are announced even when every model in the first scan was already known from other tools.** usage did not record that Antigravity had been scanned, so later new models were treated as part of the first scan and not announced.
- **The offline check works when NO_PROXY excludes Google.** With a proxy set, usage assumed it was online even when Google's sign-in host bypassed the proxy, so it could run the Antigravity CLI while offline and mark you as signed out.
- **Offline prices for Claude Mythos 5 and Mythos 5.2 were added,** and the price-table check now covers Mythos models.
- **A refusal from a separate Codex limit no longer shows your regular Codex quota as 100% used.** When a dedicated limit such as Codex Spark or a premium model refused a request, the card marked the regular weekly window as full. Only a refusal of the regular Codex limit does that now.
- **Reopening an old Codex session no longer hides newer quota from your other sessions.** After a refusal in a resumed old session, the card kept that session's old reading and skipped newer readings from other sessions. It now takes the newest reading, then applies the refusal.
- **The Codex disk cache is no longer rewritten on every refresh when you have forked or subagent sessions.** Those sessions were dropped each time the cache was saved, so the cache was rewritten and they were read again.
- **Opening the report no longer leaves the menu bar or tray app about 150 MB larger.** The report was built inside the app, which loaded your full history a second time and kept that memory until restart. It is now built in a separate process that frees the memory when it exits.
- **The report is built faster.** It reads Claude Code logs once instead of twice and no longer runs git for project folders that were deleted. On one large history it went from 47 to 32 seconds, with identical numbers.
- **Days you used Claude Code count as active in the report even when their conversation files are gone.** Claude Code deletes conversation files after 30 days by default, so those days counted as idle and broke your streak. Active days and streaks now count them, and the heatmap shows them in its lightest shade. The appendix, now titled "How the numbers are calculated", lists those dates under "Usage not included".
- **Older Antigravity history no longer lists one model twice or leaves it unpriced in the report.** History saved before model IDs were cleaned up kept raw IDs such as `gemini-3.8-flash-n`, which left billions of tokens priced at $0. They are now merged with the clean name and priced.
- **Usage saved only as daily totals no longer ranks as your top project or tool.** Usage from before August 2026 has no project or tool, and the report listed it as the top "unknown" project and tool at $0.00. It now shows as a grey "Old records (totals only)" row at the bottom with an unknown cost, and the trend legend uses the same name. Percentages are unchanged.
- **Dispatch conversations started with a slash command get a real title in the report** instead of text like "<local-command-caveat>The command below".
- **The Antigravity status line shows the Argon quota for Gemini 4 Argon and Orchestrator (Argon).** It showed the Claude and GPT group or the Gemini group instead.
- **Auto-start 5-hour Session is renamed Auto-start 5-hour timer.** It sat under Launch at login and read like a second launch option; it starts the 5-hour timer right after a reset. Behavior and settings are unchanged.

## [0.34.21] - 2026-11-14

### Fixed
- **The Codex card shows 100% used once Codex refuses a request for hitting its limit.** Current Codex CLI no longer logs quota after a refused run, so the card kept the last reading, such as 99% from hours earlier, with an "about N hours ago" warning. A refusal newer than that reading now marks the refused window as 100% used, keeps its reset time, and counts the data's age from the refusal. Once that window resets, the card goes back to the normal reading instead of moving the 100% to the other window. A refusal in another session is found even when a different session was modified more recently.
- **The Set Up Status Line button now also sets up the Antigravity and Grok status lines.** The button only set up Claude Code; the Antigravity and Grok CLI status lines were added on the next app launch or by turning the status line switch off and on. They are now set up right away when those CLIs are installed, on macOS and Windows.

## [0.34.20] - 2026-11-14

### Fixed
- **New Antigravity models are now noticed by quota-aware mode.** usage recorded Antigravity only by quota group, and those groups list broad families such as Gemini Flash and Gemini Pro, so a new model added to an existing group, like Gemini 4 Hydrogen, was never announced. Models from your Antigravity conversations are now recorded too, with effort and tier suffixes removed so each model is announced once. Antigravity models you have already used are recorded as known, so updating does not announce them as new.
- **A stale-data warning no longer pushes the Settings button out of the panel.** When Claude and Codex are hidden, the Settings button moves to the Antigravity, Grok, or Muse card, and that card's "about N minutes ago" warning pushed it past the card's edge. On the card that holds the button, the warning now shows only its icons and the age moves into the ⓘ tooltip; the Antigravity title shortens if needed. The tooltip now starts with the age on every card. Reported in #341.

## [0.34.19] - 2026-11-14

### Fixed
- **New models from Claude Code and other tools are now noticed on Windows too.** The Windows tray left out the models found in your usage logs when it recorded seen models, so quota-aware mode on Windows only announced new Codex models and Antigravity quota groups. Models you have already used are recorded as known, so updating does not announce them as new.

## [0.34.18] - 2026-11-14

### Added
- **Quota-aware mode tells Claude once per conversation when new models or Antigravity quota groups appear.** When a new model or Antigravity quota group shows up in the last seven days, Claude hears about it once per conversation along with whether usage's price table knows it yet. New Codex models are picked up from Codex's own model list; models from other tools appear after you use them once.

### Fixed
- **The Antigravity CLI recovers automatically after a temporary sign-out error.** When a background CLI check fails once with an authentication error and locks the gate, if the fallback quota check still succeeds with the same credential after six hours, usage clears the marker and resumes using the CLI.
- **The Antigravity window keeper also stops launching sign-in pages after a timed-out ping.** When the auto-start ping times out while waiting on an authentication prompt, usage now records the CLI as signed out just like the quota check does.
- **The Antigravity sign-out marker is now written atomically.** Concurrent reads by the window keeper can no longer see a half-written file and accidentally reopen the CLI gate.
- **A Gemini weekly quota close to its reset is no longer mistaken for the 5-hour quota.** After a CLI check has recorded the weekly reset time, a fallback check whose reset estimate lands within ten minutes of that weekly reset now updates the weekly row instead of duplicating the number into the 5-hour row.
- **Earlier Antigravity days in the year view update to the corrected numbers.** The saved daily history used to replace a day only when the recalculated total was at least as large, so days recorded before the Antigravity token and pricing fixes stayed stuck at the old inflated totals. After updating, those earlier days switch to the corrected numbers as long as all of that day's conversation logs and sessions are still on disk; days with missing history keep their saved totals.
- **Antigravity thinking tokens are included in report totals and cost.** After output and thinking tokens were separated, Antigravity thinking tokens were left out of the report's output count and cost calculation. Thinking tokens are now billed at the output rate, matching Codex. Antigravity cost in the report will be noticeably higher: that is the share that was missing before, not a price change.
- **Failed price table downloads wait 10 minutes before retrying.** When offline or behind a blocked network with an expired or missing price cache, each cost calculation started a new download attempt. usage now waits 10 minutes after a failed download before trying again.
- **Replaced price tables are no longer kept in memory.** When the price table was refreshed repeatedly in a long-running menu bar session, earlier tables stayed cached in memory. usage now clears old lookup entries whenever a new price table takes effect.
- **Muse Wonder and Muse Ember are priced in the HTML report.** The offline price table only knew Muse Spark, so tokens from `muse-wonder-1.0` and `muse-ember-1.0` sessions were listed as unpriced whenever the downloaded table had no Meta entries. Both now carry Meta's published standard-mode prices; Ember's long-context tier (over 200K input tokens per request) is not told apart because session logs do not record it.
- **Quota-aware mode keeps working across multiple conversations on the same Claude Code account.** When another conversation on the same account updates the status file last, existing conversations still receive Claude Code quota warnings and new conversations get their starting overview without waiting. After a `/login` switch in one conversation, idle conversations that switch later no longer mistake the already-updated numbers for the old account's limits.
- **Quota-aware mode handles non-ASCII text on Windows, cleans up failed state writes, and stops adding unrelated Antigravity group notes.** It now reads stdin and writes stdout as UTF-8 instead of the system code page so CJK text no longer silences it or desynchronizes saved state from output, and removes its temporary file if saving state fails. The "Other agy model groups still have quota" line now appears only on turns that actually report an Antigravity model group crossing a threshold.
- **Antigravity usage is priced again in the HTML report.** The model IDs that Antigravity now records (such as `gemini-4-argon-s`, `gemini-3.8-flash-n` and `claude-sonnet-5-5-medium`) matched no entry in the price table, so all Antigravity tokens were listed as unpriced. usage now drops Antigravity's own suffixes (`-n`, `-s`, `-trial`, `-tiered`, `-low`, `-medium`, `-high`, `-xhigh`) and also looks up `gemini/`-prefixed prices. Gemini 4 Hydrogen is priced too.
- **The Antigravity status line names the `xhigh` effort level.** Gemini 4 Hydrogen at `xhigh` used to show the raw English name. It now shows a localized label like the other levels, such as `Extended` in English.
- **Antigravity token counts are read from the right fields.** usage added Antigravity's internal model ID (about 1,300–1,500) to the input tokens of every response, so Antigravity input was overcounted. It also swapped output and thinking tokens. Input now comes only from the input field, thinking and output are no longer swapped, and responses that carry nothing but the model ID are no longer counted. Cached Antigravity results are rebuilt once after updating.

## [0.34.17] - 2026-11-12

### Added
- **Quota-aware mode now tells Claude when Claude Code or Codex has an official service incident.** When Claude Code / Claude API or Codex API is degraded or down, Claude gets one line saying so. For Codex it also says not to keep retrying a failed dispatch or debugging the task brief, and to switch agents or tell you instead. Claude hears it once per conversation, again if the status changes, and once more when the service recovers. The app writes these statuses to `~/.usage/service_status_snapshot.json`; statuses older than 15 minutes are ignored.
- **Quota-aware mode tells Claude once when a quota it warned about resets.** The next prompt clears the earlier notice, including when a new quota window starts early, and includes current usage when known. Only quotas warned about in that conversation trigger a reset notice. Records for other conversations stay for up to seven days after reset so resumed conversations can hear it too.
- **Quota-aware mode gives Claude a short quota overview at the start of each conversation.** It shows each tool’s known usage and reset time once, skips stale data, and waits for usable data if none is available yet. The same switch controls the overview and existing notices.
- **Quota-aware mode tells Claude once when you switch Claude Code accounts with `/login`.** Earlier Claude Code quota notices no longer apply, and old account readings stay suppressed until the status file updates after your next reply. Other tools and conversations keep their own records.

### Changed
- **Quota-aware mode now tells Claude the reset clock time and the current time.** Each reminder used to give only the time left, such as `resets in 2h 10m`. It now adds the local clock time, such as `(at 02:40 local time)`, and a `Current local time` line, so Claude can tell you when a quota resets instead of only how long it takes. A reset on another day also shows the weekday.

### Fixed
- **usage no longer opens Google sign-in pages in the background when the Antigravity CLI is signed out.** When a background `agy` run reports it is not signed in, usage stops starting `agy` in the background until the sign-in works again, and runs at most one background `agy` at a time. After you sign in again, the next refresh reads the quota right away instead of waiting 30 minutes.
- **The Antigravity weekly quota no longer disappears after one failed read.** The card keeps the last weekly reading, marked as old data, until its reset time. The status line and quota-aware notices also treat the kept weekly reading as old data.

## [0.34.16] - 2026-11-10

### Added
- **The Antigravity status line shows when each quota resets.** Next to the 5-hour and weekly percentages it now prints the reset clock time and the time left, for example `18:37(2h30m left)`, in the same format as the Claude Code status line.

### Changed
- **The Antigravity status line now uses two lines, like the Claude Code one.** Project and quota windows stay on the first line, and the model and context window move to the second, so the reset times still fit in an 80-column terminal instead of being dropped first.
- **Terse mode keeps replies readable while it shortens them.** Its instructions now set a floor: the reader gets each reply in one pass. They ask for common word pairings and the verb near its subject, and keep connecting words such as "because" and "so". This follows a recent study that found pressure to be brief is one cause of hard-to-read AI text.

### Fixed
- **Codex subagent threads are counted again.** A thread started by `spawn_agent` repeats the parent's session header but no longer its token events, so usage could not match it to the parent and skipped the whole file. These threads are now counted from zero; on the machine where it was found, about 0.4% of Codex tokens had been missing.
- **Fable 5.2 has an offline price and a short name.** Costs for it no longer show as missing when the price table cannot be downloaded, and it appears as `Fable 5.2` in tables and charts.

## [0.34.15] - 2026-11-07

### Fixed
- **The Antigravity Gemini weekly quota keeps updating on networks that only allow traffic through a proxy.** The pre-launch check from 0.34.14 connected to Google directly, so behind a proxy it always looked offline and the CLI never ran. A configured HTTPS proxy now counts as online; a bare `NO_PROXY` setting still runs the check.
- **The offline check can no longer hold up a refresh when DNS hangs after a wake.** Its 3-second limit now covers the name lookup, not just the connection.
- **The Antigravity auto-start window keeper now follows the Gemini quota, whichever model group the card shows.** It always sends its message to a Gemini model, but decided from the displayed group, so with Claude/GPT or Argon selected it started the window at the wrong time or never.
- **The Gemini weekly quota no longer jumps into the 5-hour row in its last five hours.** When usage falls back to Google's model list, a weekly limit close to its reset was mistaken for a 5-hour one.
- **Signing in to Antigravity again takes effect on the next refresh.** After Google rejected the sign-in, usage kept retrying the rejected token for up to an hour.
- **A damaged Antigravity quota cache no longer hides the card for good.** An unreadable cache file is now moved to `~/.usage/quarantine/` and the quota is fetched fresh.
- **On Windows, the taskbar countdown starts and clears promptly with the panel closed.** It could lag up to five minutes when a quota filled or reset between refreshes.

## [0.34.14] - 2026-11-07

### Added
- **The Windows taskbar quota label counts down to recovery.** When the tray provider's 5-hour or weekly window hits 100%, the label shows the time left (for example `Claude: 2h55m`) in the full-quota color instead of `100%`, matching the macOS menu bar. While it counts down, the label refreshes every interval even with the panel closed.

### Fixed
- **Antigravity no longer opens a Google sign-in page in your browser after the Mac wakes from sleep.** Right after a wake the network is often still down, and the Antigravity CLI treated the failed token refresh as "not logged in", opening one new sign-in tab each time. usage now skips the CLI while Google's sign-in server is unreachable, and after a failed CLI check it waits 30 minutes before launching it again instead of retrying on every refresh, which also covers an expired sign-in or captive-portal Wi-Fi. The quota card keeps showing the last reading meanwhile. Thanks to @teddy123434 for the report and fix (#297, #301).
- **Switching the Antigravity card between model groups no longer sends false notifications.** The notifier kept one state for all groups, so moving from a used-up Gemini group to Argon read as a reset ("quota is back") and moving back sent "used up" again. Each model group now keeps its own state on macOS and Windows.
- **Reports show Codex detail for days before August 2026 again.** Older ledger days kept only a daily total, so cards and the tool breakdown started at 2026-08-01 while the heatmap went further back. Those days are now filled once from Codex's local thread database by date, model and project; tokens that cannot be attributed show as "unknown", and nothing is guessed as Claude. Backfilled tokens carry no cost and count as "no pricing data".
- `scripts/check_upstream.py` no longer reports usage's own `_rate_limits_session_id` status field as a new upstream field.

## [0.34.13] - 2026-11-06

### Added
- **Choose quota-alert thresholds from the menu.** "Usage Alert Notifications" is now a submenu on macOS and in the Windows tray: an on/off switch plus 50/70/80/90/95% checkmarks. A threshold added below current usage waits for the next real crossing instead of firing at once.
- **The menu tells you when macOS notification permission is off.** An item opens Notification settings, so alerts that would never arrive no longer look enabled.

### Changed
- **The classic panel is cleaner.** Card titles and project numbers are quieter so percentages and red alerts stand out, the color bar on the left of each card is gone, and the compact layout (four or more quota cards) also tightens the projects card and footer.
- **Codex's "updated … ago" label is no longer a warning.** Codex has no live report, so an older reading is normal; every panel theme and the Claude Code side pane now show it in muted text without ⚠. Antigravity keeps its warning, since an old value there means a fetch failed.
- **"Session" reads "5 hours" in Traditional Chinese, Simplified Chinese, Japanese and Korean.**
- **Beginner mode stops hinting words you type yourself.** If a term such as PR or commit appears in your own message, it no longer comes back as a hint. Asking what a word means ("launchd 是什麼") does not count, and marking the term as not understood in the history pane brings it back.

### Fixed
- **After switching Claude accounts with `/login`, the quota reminder no longer reports the previous account's quota as yours.** A new session reuses the last known numbers until its first reply; the status line hook now records which session observed them, and the quota reminder ignores numbers from another session.
- **The quota reminder no longer repeats the same Antigravity warning in one conversation.** Antigravity's reset time drifts by up to a minute between readings, which looked like a new quota window.
- **An older copy of usage no longer downgrades the hooks a newer one installed.** Self-repair used to reinstall any hook whose version differed, so two copies could keep swapping it; it now only upgrades.
- **The Muse quota card no longer spends a model call on every refresh.** With Muse 1.4.13 or later, usage reads the allowance from `muse usage --json`, which runs no model. Older Muse versions, or a window with no reading yet, still fall back to the one-line `muse exec` check.
- **Session handoffs only list commits and edits that succeeded.** A commit rejected by a pre-commit hook or a failed edit no longer shows as done, and `!` shell commands are no longer listed as your last request.
- **Status-line and launch-at-login switches no longer fail silently.** The status-line switch is on only for usage's own hook, a failed install says so, and a refused launch-at-login registration shows the reason.
- **Session hooks are repaired even when another tool owns the Claude status line.** The quota reminder also says when a tool's numbers are an hour or more old and the window may have reset.
- **Quitting the app stops a hung `muse usage` check.**

## [0.34.12] - 2026-11-04

### Fixed
- **The quota keepers and the Antigravity and Muse quota checks now find CLIs installed with nvm, Volta, fnm, mise, asdf, bun or pnpm.** The menu bar app starts with a short PATH, so these installs used to look missing, and npm-installed tools could not find `node`.
- **Turning off the status line from the menu now stays off after a restart.** The app used to turn it back on at the next launch. Uninstalling also restores your own status line if you had turned it off, instead of deleting it.
- **A broken `~/.claude/settings.json` no longer stops the menu bar app from starting.** The app skips the setup prompt and keeps showing usage for every tool.
- **Uninstalling removes everything usage added to Claude Code.** `usage unsetup` and `--unsetup` now also turn off the quota reminder hook, the side panel and beginner mode; your own hooks and settings stay.
- **Antigravity usage updates while a conversation is still running.** New usage written to the database's journal file used to wait until the conversation ended.
- **A custom Claude Code data folder (`CLAUDE_CONFIG_DIR`) refreshes as fast as the default one.** Changes there could take up to 15 minutes to appear.
- **The Codex reset time no longer keeps moving.** When Codex reports only "resets in N seconds", the countdown now starts from when that message was logged, not from each refresh.
- **The terminal report shows local times.** Reset times and session start times were shown in UTC, and daily averages near midnight used the UTC date. Tables whose records all have zero tokens no longer crash, the per-minute rate in the blocks view no longer counts cache reads (matching the menu bar), and `usage sessions --sort sessions` falls back to the default order instead of crashing.
- **The HTML report's Today, Last 7 days, Last 30 days and This month count from the day the report was made.** They used to count from the last day with usage, so Today could show a day from last week. The report also opens after you change time zones, or when a transcript has a timestamp without a time zone.
- **The menu bar icons follow the top three tools even when their percentages are equal.** On daylight saving days, the Today project ranking also counts the first hour correctly.
- **Codex setup no longer edits text inside your `config.toml` instructions.** If a multi-line instruction contains a line such as `[tui]`, setup leaves the file unchanged and asks you to adjust `status_line` by hand.
- **The curl install script and the LaunchAgent script work again.** The install script downloaded the hook from a folder that no longer exists, and the LaunchAgent script failed on accounts without `~/Library/LaunchAgents`.

## [0.34.11] - 2026-11-04

### Changed
- **Report charts now state their conclusion.** Each section title says what the data shows, such as "Claude Code leads with 66% of tokens", with a subtitle and source line under the chart. Tools, projects and cache hit rate become thin bars on a 0-100% axis, token composition is one stacked bar, and the weekly list becomes a column chart that marks the busiest and latest complete weeks.
- **The report opens faster on heavy history.** The usage-habits section keeps its profile for an hour instead of five minutes, so most report opens skip rescanning every session file. Usage numbers and charts stay live.

### Fixed
- **The menu bar shows the Antigravity recovery countdown again.** When quota is used up, it shows the time left until recovery and keeps refreshing at the short polling interval.
- **Auto-open the next Claude window works again.** Since 0.34.10, Claude Code stops reporting the 5-hour window once it expires, so the keeper never saw it expire and never opened the next one. It now remembers the last reset time it saw and opens the next window after it passes. Plans without a 5-hour limit are unaffected.
- **Reset Claude quota rows and recovery notifications work again.** Since 0.34.10, the 5-hour and weekly rows showed `--` after a reset, and quota-restored notifications waited until the next Claude reply. The hook now keeps each expired window for one full cycle so readers show 0% and the reset message, and recovery notifications arrive at reset. Plans without a 5-hour limit still drop that window after a full cycle; weekly updates keep working.

## [0.34.10] - 2026-11-03

### Added
- **A used-up quota now shows how long until it comes back.** When a tool's 5-hour or weekly quota reaches 100%, the menu bar shows the time left, such as `2h55m`, instead of a stuck `100%`. If both are used up, it counts down to the later reset; if the reset time is unknown, it keeps showing `100%`. While a countdown is shown, the menu bar refreshes every minute instead of every five. The Claude Code status line does the same in red and keeps the time left even in a narrow terminal.

### Fixed
- **The status line no longer freezes quota on plans without a 5-hour limit.** Since Claude Code 2.1.316, accounts with no 5-hour limit (such as the Ultra plan) get only the weekly window. The status line treated that as missing data and kept showing the last full snapshot, so the weekly bar stopped moving and an expired 5-hour bar stayed on screen. Each window now updates on its own; a window Claude Code stops sending disappears once its reset time has passed. The menu bar reads a weekly-only status the same way instead of waiting for both windows. Thanks to @dvdmaru for the report and fix (#273).

## [0.34.9] - 2026-10-30

### Security
- **Downloaded macOS apps now pass signature verification.** The release zip stored copies in place of the symlinks inside the bundled Python framework, so every download through v0.34.8, Homebrew installs included, failed `codesign --verify` with "bundle format is ambiguous", and any later tampering could not be told apart. Releases are now zipped with `ditto`, which keeps the symlinks, and the release job verifies the zipped app's signature before publishing. The download is about 9 MB smaller.

## [0.34.8] - 2026-10-30

### Security
- **A masked report no longer leaks project names.** When you hid project names and downloaded the HTML report, each project row still carried its real name in a hidden accessibility label, readable by anyone who opened the file's source. Masking now also covers those labels, tooltips and image descriptions.
- **Names in an exported CSV no longer run as spreadsheet formulas.** A project or model name starting with `=`, `+`, `-` or `@` was written as-is, so Excel could treat it as a formula. Such names now start with an apostrophe and stay plain text.
- **A downloaded project can no longer use its Git settings to run a program through Progress Concierge.** Progress Concierge runs `git status` in your project when a session starts, and a repository's own `.git/config` can tell Git to launch a file-system monitor program. usage now switches that monitor off for its check.
- **The macOS app keeps a valid code signature after it runs.** Python wrote its compiled caches into the app on first launch, which broke the signature and made any later tampering impossible to tell apart. The caches are now built before signing, so nothing inside the app changes while it runs. The app is about 2 MB larger.
- **Releases are built only from locked, hash-verified build tools.** The PyPI package is built in a step that cannot publish, from a pinned build backend, and the Windows build pins PyInstaller the same way. October's supply-chain attacks published poisoned packages through hijacked release pipelines; this closes that path here. The setuptools used to build the macOS app is also updated to 84.2.1 for GHSA-xmj3-9gf7-h52w.

### Fixed
- **Turning on Token Saver no longer breaks some Codex configs.** If `~/.codex/config.toml` wrote the features setting as `features = { hooks = false }` or `features.hooks = false`, usage added a second `[features]` section and Codex then refused to load the file. usage now checks the edited file first and leaves it untouched if the edit would not parse.
- **GPT-6.1 Terra is priced while offline.** Codex's new GPT-6.1 Terra model counted as $0 whenever the price table could not be downloaded. The built-in fallback now carries its price, $1 / $5 per million input / output tokens.
- **Panel titles no longer cut off the bottoms of g and y.** In the Default, Origami, Stained Glass, Sketchbook, Heart Monitor and Windows 95 panels, titles such as "Antigravity" and "Project Usage" lost the tails of their descenders, because the box that trims long titles was shorter than the letters. The box now has room for them; the layout does not move.

### Removed
- **The app no longer bundles the retired AI Council window.** Its page was left behind when the feature was removed in v0.30.11, and nothing loaded it.

## [0.34.7] - 2026-10-23

### Fixed
- **Antigravity countdowns no longer slip later when Google skips a quota group.** When one quota response leaves out a model group, usage keeps showing it for up to 30 minutes. The kept reading was treated as brand new, so its reset countdown moved later by however long ago it was fetched. It now counts down from the original reading.
- **The Gemini ⇄ button can always switch back.** With only the Claude / GPT and Argon groups present, switching to Argon left the button stuck there, because the next press asked for Gemini and fell back to Argon again. The button now cycles only through the groups Antigravity reports.
- **Argon's compact card shows the right rows after switching groups.** Argon has a weekly limit only, so its compact card hides the 5-hour row. Switching groups on macOS kept the previous group's choice until the next refresh, and the Windows tray never applied it.
- **Saved usage history no longer loses days when a report is built during a background save.** Both write `~/.usage/usage_snapshot.json` and `~/.usage/year_ledger.json`; if they overlapped, the one that finished last could drop what the other had just saved.

## [0.34.6] - 2026-10-23

### Changed
- **The usage report shows where each dispatch quota went.** The dispatch ledger's seven-column table is now "Where your dispatch quota went (last 7 days)": one block per quota, for Codex and each Antigravity model group, with how much of it is used this week, the conversations whose dispatched work used it (top five, then "N more"), and the rest as "Other (your own use, or no dispatch record found)". Antigravity groups each have their own weekly quota and are no longer added together; the old table could total more than 100%. When all of Codex's usage came before its reset, the block says so in one line.

### Fixed
- **The Muse card records a used-up weekly allowance as the weekly limit.** Muse sends the same "Subscription quota exhausted" error for both limits, and v0.34.5 always recorded it as the 5-hour window. A used-up week showed "Session 100%, resets in 3 days" while the weekly row kept an old reading. A reset more than 5 hours away now marks the weekly row as 100% with that reset time.
- **Wrapped captions say "over the past year".** The data covers a rolling 53 weeks, not the calendar year.

## [0.34.5] - 2026-10-21

### Fixed
- **The Muse card shows a used-up 5-hour window even when Muse sends no numbers.** Once the window runs out, Muse usually refuses the quota check with a "Subscription quota exhausted" error that only says when the window resets. The card now shows the window as 100% with that reset time. The error has no weekly figure, so the weekly percentage stays from the last reading and the card keeps its "last checked" badge.

## [0.34.4] - 2026-10-21

### Fixed
- **The Muse card stays current after a 5-hour window runs out.** Muse reports an exhausted window as more than 100% used (for example 104%), and `usage` threw those readings away. The card kept the last reading under 100% with a stale-age badge until the window reset; it now shows the window as full.

## [0.34.3] - 2026-10-21

### Changed
- **Windows: the taskbar label stops scanning taskbar buttons while the screen is locked.** The scan runs every 2 seconds through UI Automation and is the main suspect in an unexplained crash that happened while Windows was locked (refs #202). Nothing changes while unlocked. This is a mitigation, not a confirmed fix.
- **Auto-start 5-hour Session sends a lighter ping and no longer clutters your resume list.** The Claude ping now loads no tools or MCP servers and is not saved as a session; the Codex ping runs with `--ephemeral`. Each ping used to load about 20k input tokens and leave an "ok" conversation in `claude --resume` and `codex resume`.

## [0.34.2] - 2026-10-21

### Security
- **The Windows build ships Pillow 13.0.0.** Pillow 12.3.0, which draws the Windows tray icon and taskbar quota label, had nine known vulnerabilities in its image decoders, one of them critical. `usage` only draws its own icons and never opens images from elsewhere, but installing `usage-cli[windows]` from PyPI now requires Pillow 13.0.0 or later as well.

### Fixed
- **The Gemini ⇄ button hides again when Antigravity has only one quota group.** v0.34.1 restyled it in the default panel and the new style overrode its hidden state, so it showed a button that did nothing.
- **Heart Monitor's English footer buttons keep their text inside.** "Set Up Status Line" did not fit next to Refresh and Quit; button labels now wrap.

## [0.34.1] - 2026-10-21

### Changed
- **The panel's top-right button is now "⚙ Settings".** It opened the whole app menu but was labeled "Switch Panel"; Switch Panel is still in the menu.
- **The status line switch moved into the Settings menu.** The "Terminal" button next to Today and Report turned off the status line that feeds the Claude quota, one mis-click away from the range buttons. It is now **Settings → Claude Code → Sync quota via status line** on macOS and Windows, with a tooltip that says what turning it off does. The Projects card keeps Today and Report, in two equal columns in every theme.
- **Quota colors stay quiet until a quota is nearly used up.** Percentages and bars no longer turn yellow at 50%; only 80% and above turns red. The default panel shows percentages in the plain text color and keeps each tool's color on its bar, so a low Claude percentage no longer looks like a warning.
- **Quota percentages are whole numbers.** Antigravity showed `70.6%` next to whole-number cards. Values round down, so 99.7% never reads as an exhausted 100%.
- **The Today / Yesterday total matches the project rows.** Its tokens use the same large green numbers with the cost beside them, in every theme.
- **The default panel is cleaner.** A smaller Settings button, Today as the lead button and Report as the quiet one, a centered divider between Session and Weekly, muted labels, thinner bars with a visible 80% mark, aligned project numbers, and status chips that no longer look like buttons.

### Fixed
- **Light mode in the default panel is readable again.** Refresh Now and the top project's rank used white text on a light background; white app icons now have an outline on white cards.
- **The Windows Muse quota check no longer flashes a console window.**

## [0.34.0] - 2026-10-21

### Added
- **Muse Code has a quota card.** It shows Muse's 5-hour Session and weekly quota with reset countdowns in all 15 quota themes, with a menu bar item, a hide toggle, and the same near-limit, used-up and restored notifications as Antigravity. Muse keeps no quota file, so `usage` asks Muse itself with one small background request, without a session log and from an empty folder. It checks once when there is no reading yet, then only when the reading is over 30 minutes old and you have used Muse since. Each check uses a little of your Muse quota. A failed check waits for new Muse activity before trying again. Hiding the Muse card stops the checks, and the card hides itself when Muse isn't installed.
- **Muse quota shows up wherever the other quotas do.** The Claude Code side pane, `usage status --json`, the multi-agent CLI dashboard, Quota-Aware Mode, and the Windows tray (card, tooltip, hide toggle, and notifications) now include Muse. They only read the last saved reading and never start a Muse check.

### Changed
- **Four or more quota cards switch to a compact layout.** Four full cards no longer fit on a laptop screen, so every quota card shrinks: a smaller header, Session and weekly side by side, and shorter percent and reset text. The Projects title shrinks to match. Three or fewer cards look the same as before.
- **The menu bar shows at most three tools.** With Claude Code, Codex, Antigravity, Grok and Muse all on, the strip got too wide and could slide behind the notch. It now keeps the three with the highest Session usage, in the usual order. The panel still shows every card.

### Fixed
- **Stale-data warnings are readable in the Windows 95 and Cloud Observation themes.** The red warning sat directly on the Windows 95 blue title bar, and the pale amber one on Cloud Observation's sky-blue cards. Both now have enough contrast. In World Cup 2026, the English MATCH STATS heading is no longer cut off by the buttons next to it.
- **Windows saves the quota card order again.** The tray accepted a new order only when it listed exactly the Claude, Codex, and Antigravity cards, so once the Grok card was in the panel, dragging cards into a new order was not saved. It now uses the same check as macOS.
- **Auto-start 5-hour Session no longer runs your own hooks.** Its background `claude -p` and `codex exec` pings fired every hook you had set up, such as SessionStart, UserPromptSubmit and Stop hooks, Codex's `hooks.json`, and the `notify` program in Codex's `config.toml`. A hook that sends a notification or saves the conversation ran once for every ping. Claude Code pings now load a settings file with `disableAllHooks`; Codex pings turn off `features.hooks` and `notify`. Antigravity pings are unchanged.

## [0.33.10] - 2026-10-16

### Fixed
- **Windows installs hooks and keeps them up to date again.** Since v0.33.2 the Windows build left the hook scripts out of the folder the installer reads, so first-run setup and the resume, terse and quota-aware toggles silently did nothing, and existing hooks stopped updating. macOS was not affected.

## [0.33.9] - 2026-10-16

### Added
- **The Antigravity card can switch to the Gemini 4 Argon quota.** The group toggle now cycles Gemini → Claude / GPT → Argon. Argon has a weekly limit only, so its 5-hour row says so. The Claude Code side pane and the Antigravity status line leave Argon out.

### Changed
- **Report rows show their share as a faint tint across the row.** The thin bars along each row's bottom edge read as crooked underlines; rows now fill with the tool's color up to their share, with spacing instead of separator lines.

### Fixed
- **Antigravity shows its Gemini weekly quota again.** Google's quota API stopped reporting it, so usage now asks the Antigravity CLI itself (`agy -p /usage`, which makes no model call) and falls back to the API when the CLI is unavailable.
- **The quota reminder no longer makes Claude think Antigravity is used up.** Each line names the tool and models it limits, a spent Antigravity group is followed by the groups that still have quota, and the reminder ends with Claude Code's own usage.
- **Grok usage has an API-equivalent value again.** Grok models now match their xAI price entries instead of counting as $0.
- **The usage report no longer contradicts itself.** The weekly summary names the completed weeks it compares, a partial first week no longer produces changes like +980%, the converted amount is called "API equivalent" everywhere, Wrapped notes which days have saved prices, the "All" range explains that earlier days only have daily totals, the dispatch ledger labels its columns as weekly quota shares, and rankings say they are by tokens.

## [0.33.8] - 2026-10-16

### Fixed
- **Antigravity shows your Gemini quota again.** Google's quota summary no longer returns the Gemini group. usage now reads Gemini's five-hour quota from the model list. Google does not currently report its weekly quota; the card labels it as not reported. While the app is running, the Antigravity CLI status line uses these numbers too.
- **The Antigravity 5-hour row says "Paused" once the weekly quota is used up.** Google pauses the 5-hour limit at that point, and the row used to read "0% used / Quota full", which looked usable.

## [0.33.7] - 2026-10-16

### Fixed
- **The Antigravity group toggle is hidden when there is nothing to switch to.** v0.33.6 meant to hide it when Google's quota response carries only one model group, but the change missed the panel code the app loads, so every panel still showed a toggle that did nothing. When the Gemini group comes back, the toggle reappears on the next refresh and your saved choice applies again.

## [0.33.6] - 2026-10-16

### Changed
- **The usage report explains its numbers instead of leaving units to guess.** Token composition and cache hit rate now sit in a visible section after tools rather than the collapsed appendix. The daily chart labels the peak's date, marks month starts and uses rounder axis steps; weekly rows show their date range; project hotspots add a share column and an "Other projects" row; the dispatch ledger and persona peak state what their numbers count.

### Fixed
- **Reports keep usage older than 30 days even if you rarely open them.** Claude Code deletes transcripts after 30 days by default, and usage only saved its long-term history when a report was built. The menu bar and Windows tray apps now save the last 45 days every 6 hours in the background, and reports fill days missing from transcripts from that saved history. Filled days count toward totals, trends, tools and projects, but not sessions, token composition or cache hit rate. When moving to a new computer, copy `~/.usage/` as well.
- **The Antigravity group toggle no longer stops working.** When one quota response skipped a model group, the card had nothing to switch to for five minutes. A group seen in the last 30 minutes is now kept. When the quota really has only one group, every panel and the Windows tray hide the toggle, and your group choice is kept for when both return.

## [0.33.5] - 2026-10-16

### Fixed
- **Windows tray-icon menus stay outside the taskbar.** Right-clicking the tray icon now uses the same taskbar-aware position and foreground owner as the quota label, preventing the taskbar from covering the menu. Left-click behavior is unchanged.
- **Windows: hardened three native calls that may relate to crashes while the screen is locked (#202).** The tray icon is no longer redrawn by two threads at once, Windows handles are no longer cut to 32 bits, and the file watcher waits for a pending read to finish before closing it. The crash cause is not yet confirmed.

## [0.33.4] - 2026-10-15

### Fixed
- **Windows: usage no longer leaves a WebView2 folder in %TEMP% after each abnormal exit.** Each crash, forced close or shutdown with Windows previously left about 2.5 MB behind. usage now reuses one dedicated folder under `~/.usage/webview`.
- **Sonnet 5.5 cache reads in the offline price table cost $0.10 per million tokens.** The table, used only when the LiteLLM download fails, still charged $0.20, so offline Sonnet 5.5 spending was overstated.
- **Session resume no longer hands over another open window's work.** With several Claude Code windows in one project, a new window picked up whichever session was written last, often a neighbour still running. Sessions another window has open and wrote to in the last 10 minutes are now skipped; a window you just closed is still handed over. Background-task notices, `!` shell runs and bare slash commands no longer show up as your recent requests.
- **Beginner Mode's terms stay up while background agents work.** Since Claude Code 2.1.299, a subagent or teammate starting its own turn also signals a new turn, which cleared the terms above the prompt and dropped the ones still being picked. Only a new turn in the main conversation clears them now.

## [0.33.3] - 2026-10-09

### Performance
- **usage uses far less CPU while it sits in the menu bar.** With the panel closed, a refresh took about 1.2 s of CPU and could run three times a minute, about 6% CPU on average while you work. Incremental history scans no longer list every Muse session again for each changed file, Muse sessions are reparsed only when they change, and resolved Claude project names are cached. A steady-state refresh now takes about 0.13 s.
- **Closing the panel frees the memory of panels you browsed.** Each panel you switched to kept its own WebKit process after the panel closed, up to six and about 400 MB. Now only the current panel stays loaded once the panel closes. Switching while it is open is unchanged.

### Fixed
- **Claude Desktop quota remains available when plan history stops updating.** A fresh local HTTP quota response for the latest history organization can now supply percentages and reset times even after the history sample expires. Expired responses, invalid organizations and another account's cache still return no data.
- **The panel's right-click menu no longer offers Reload.** The v0.22.5 fix looked up the wrong menu item property, so right-click > Reload still blanked the panel (#42).
- **Claude Haiku 5.5 has prices and a short name.** Its cost no longer drops out when the online price table is unreachable, and reports show "Haiku 5.5" instead of the raw model ID. The Auto-start 5-hour Session tooltip and dialog now name Gemini 3.8 Flash Low for Antigravity.
- **Claude Desktop quota finds responses in Chromium's follow-on cache files.** Once the cache outgrew its first entry file, a fresh quota response could sit in a follow-on file and be missed.
- **A Claude log that cannot be read is retried on the next refresh.** A brief lock, for example an antivirus scan on Windows, used to leave that file's usage missing until the file changed or usage restarted.
- **Codex usage after a mid-session model switch is priced with the model that ran it.** Earlier turns were priced as the session's latest model. Codex history is reparsed once after this update.

## [0.33.2] - 2026-10-08

### Fixed
- **Project names show for folders with dots, underscores, non-English names or emoji.** Claude Code turns every symbol in a project path into `-`, so these projects showed the whole encoded string or the parent folder's name. usage now matches the encoded name against the real folders, including long paths Claude Code shortens.
- **Quota-Aware Mode only asks about the quota a task uses.** An exhausted Antigravity model group made Claude ask whether to wait before unrelated work. The reminder now says each quota and model group is separate. Quota-Aware hook 1.1; the installed copy updates the next time you open the app.
- **Side pane session toasts name the project.** A toast that a session finished now starts with the project name, so you can tell which window it was.

## [0.33.1] - 2026-10-07

### Added
- **Claude quota shows even with only Claude Desktop installed.** When Claude Code quota files are unavailable, usage reads Claude Desktop's local plan history, including Windows Microsoft Store installs. It shows session and weekly percentages, plus exact reset times from a matching, recent local HTTP cache response when available. No credentials or quota API requests; unknown reset times remain unknown. Includes observation age and stale-data handling.
- **On Windows, right-clicking the taskbar quota label opens the menu.** It is the same menu as the tray icon, shown outside the taskbar so it cannot cover the menu. Adapts to taskbars on any screen edge; left-click still opens the panel.
- **Windows gets Beginner Mode and Quota-Aware Mode switches.** They sit with the side pane under a **Claude Code** submenu in the tray menu, as on macOS. On Windows, Quota-Aware Mode now also sees Codex and Antigravity quota.

## [0.33.0] - 2026-10-07

### Added
- **Beginner Mode helps you read Claude Code's answers.** After an answer, up to three technical terms appear above the prompt, each with a one-line plain explanation in your UI language. Press 9 to mark them understood; skipped terms come back after 1, 3, then 7 days. `/terms` opens your term history. Picking terms asks Claude Haiku through your Claude Code, so it uses a little Claude quota, and it pauses while your 5-hour quota is at 90% or more. macOS, off by default.
- **Beginner Mode quizzes you on terms you understood.** A new conversation can open with a one-question multiple-choice quiz on a term you marked understood, 7, 21, then 60 days later, at most one a day. A wrong answer puts the term back in the hints.
- **Quota-Aware Mode tells Claude when quota runs low.** When a 5-hour quota passes 80%, 90% or 95%, or a weekly quota passes 95%, Claude Code gets one line with what is left and when it resets. Before a big task, Claude tells you and lets you pick a smaller part or wait. It covers Claude Code, Codex and Antigravity, says each level once per conversation, and makes no extra model calls. macOS, off by default.

### Changed
- **Claude Code switches have their own submenu.** Side pane, Beginner Mode and Quota-Aware Mode sit under a **Claude Code** submenu in the menu bar menu, like the panel themes.
- **The rate label compares you with yourself.** Idle, Normal, Active and Heavy now come from your own last 30 days: hours below your 25th percentile are Idle, and only your top 5% are Heavy. Fixed limits labelled a normal Opus session Heavy almost all the time. Until there are 24 hours of history, the old limits apply.

## [0.32.6] - 2026-10-07

### Changed
- **Context color now accounts for window size.** The figure turns yellow at 50% or 200K tokens and red at 80% or 400K tokens, whichever comes first. On a 1M window, yellow now appears at about 20%. 200K windows are unchanged.
- **Side pane colors match the status line.** The Claude Code side pane moves from 70% / 85% to the same rule.
- **Terse mode uses shorter sentences.** Replies keep one idea per sentence, use active voice and consistent terms, and follow a length limit per language: about 20 words in English, 30 characters in Chinese, 40 in Japanese and Korean. The terse hook is now 1.7; installed copies update on the next app launch.

### Added
- **Context breakdown in the status line.** When the context figure turns yellow or red, the status line shows the image count and the estimated share of file reads and command output, for example `Images 3 · Files & commands 22%`. A high share suggests starting a new conversation. This segment is dropped first when space runs out. The status line hook is now 1.14; installed copies update on the next app launch.
- **Release notes after an update.** The first launch after an update shows what changed in that version, once. Fresh installs skip it. If the app is offline, it tries again on the next launch. macOS and Windows.
- **Release notes in your language.** Update alerts list one line per change. Chinese users see Traditional Chinese; other languages see English. This applies to the update alert from the version after this one, because the alert is drawn by the version you already have.

### Fixed
- **The app's code signature is valid again.** The build re-signs the app after it removes bytecode caches, so `codesign --verify` passes on downloaded copies.

## [0.32.5] - 2026-10-06

### Added
- **Status line:** for 10 minutes after Claude Code's prompt cache misses, the cache segment says why, for example `Cache:62% missed:tools changed`. It covers all 17 causes Claude Code reports (model, effort, fast mode, tools, system prompt, idle past the 5-minute or 1-hour TTL, likely server-side, and more) in all five languages; an unknown cause is left out. The reason is the first part dropped when the line is too narrow. Requires Claude Code 2.1.260 or newer. The status line hook version is now 1.9, so installed copies update on the next app launch.
- **Development:** `scripts/check_upstream.py` checks the formats usage depends on against the real files on this machine before a release: the Claude status line payload and transcripts, Codex sessions and SQLite files (including a newer-numbered file such as `state_6.sqlite`), the Antigravity conversation database and quota cache, the Grok log, installed hook copies (including a source edited without bumping its version), and the watched Statuspage components. Each check reports OK, NEW, BROKEN, or NO_DATA.

### Changed
- **Claude Code side pane:** each section's title and count now sit on the box's top border, saving one row per section. The title still collapses the section when clicked.
- **README:** the prompt cache description now matches the status line, which no longer shows an expiry countdown.

### Fixed
- **Claude Code side pane:** the background jobs box could hide one recently finished job when fewer than four jobs were listed.
- **Claude Code side pane:** the pane's own tests pass again on Claude Code 2.1.289, and `claude plugin validate` no longer fails on its state contract.

## [0.32.4] - 2026-10-05

### Added
- **Windows:** choose Claude Code or Codex as the tray quota source in the tray or panel menu. The selection is remembered; Codex falls back to its weekly quota when no session window is reported.
- **Windows:** optionally show a transparent remaining-quota label beside the notification area, with DPI scaling, light/dark theme support, and fullscreen hiding. It moves left of taskbar buttons and the News and interests weather widget, with an outside fallback when space runs out. Click the label to toggle the panel without blocking the UI thread.

### Changed
- **Windows:** a failed **Check for Updates** now says why: you are offline, GitHub is limiting requests (HTTP 403/429), GitHub returned an error, or its response could not be read. The message box offers **Retry/Cancel**.

### Fixed
- **Updates are found while usage stays open:** On macOS and Windows, usage now re-evaluates automatic checks every hour instead of checking only at launch, still respecting the existing 24-hour check interval, dismissal cooldown and skipped version, and retrying failed checks after 1, 1, 2, 4 and 6 hours. Finding a new version opens the same update dialog as the launch check. Automatic checks also resume for anyone who turned them off with the old setting, which was removed in June and could not be turned back on.
- **macOS notification banners appear while usage is in front:** Banners now appear even when usage is the foreground app, and denied notification permission is recorded in the log file.
- **Expired Antigravity sign-in is visible:** The quota card shows "Sign-in expired" with a hint to sign in again, and `usage status --json` reports `not_signed_in`, which the side pane already displays. The warning clears after the next successful quota check.
- **Auto-start failures are visible:** On macOS and Windows, **Auto-start 5-hour Session** records each attempt's result, including a missing command, timeout, non-zero exit with the command's last output line or an exception, and retries once after 10 minutes if the window is still idle. A final failure adds ` ⚠` to the existing menu row with the reason on hover and sends a notification when usage alerts are on; the same error is not notified again for every window, and a successful attempt clears the warning and notification suppression.
- **Antigravity auto-start works again:** The keeper asked Antigravity for Gemini 3.5 Flash (Low), which it no longer offers, so every ping exited with an error. It now uses Gemini 3.8 Flash (Low).
- **Stopped background jobs show the right status:** The side pane now shows "stopped" instead of "completed" when a background job's notification says killed, stopped or cancelled.
- **Token Saver warns when Codex will not run it:** Codex 0.129 and newer require trusted hooks; when usage's session-start hook is untrusted or disabled, the existing **Token Saver** row adds ` ⚠` with a hover hint to trust it through `/hooks` in Codex. usage only reads the trust settings and never grants trust itself; `usage doctor` also reports the state.

## [0.32.3] - 2026-10-05

### Changed
- **Quota shows 0% once its reset time passes:** After a 5-hour or weekly window resets, the menu bar, popover panels, Windows tray and Claude Code side pane show 0% with "Reset" until fresh data arrives, instead of the last percentage. Notifications and history still use the real reading.
- **Refresh gives feedback:** The popover status chip shows "↻ Refreshing…" while a refresh started from the Refresh button runs (macOS and Windows).

### Fixed
- **Side pane no longer calls a conversation done while its background jobs run:** A conversation whose main turn ended but whose background jobs are still running keeps the spinner and only toasts "Done" after they finish.
- **Side pane shows every running background job:** The jobs block used to keep only the last four rows; running jobs now always show, and finished ones fold behind a "+N more" toggle.
- **Side pane lists every kind of background work:** Plain background shell commands, monitors and workflows now appear in the jobs block (from Claude Code's own in-flight list at the end of each turn), not just codex / agy / grok / muse dispatches and subagents, and they count toward keeping a conversation busy.

## [0.32.2] - 2026-10-05

### Added
- **Claude Code side pane notifications:** A toast appears when another Claude conversation finishes or starts waiting for you. It fires only when the next refresh still shows the same state, so brief flips don't ping.
- **Session rows show the latest reply:** Each conversation's second row shows the last assistant reply (Markdown stripped); a waiting conversation says what it waits for, such as needs your answer or sandbox permission.
- **`usage status --json` explains missing quotas:** Unavailable agents carry `reason` (`not_signed_in`, `no_data` or `error`). The pane shows Claude and Codex with that reason instead of dropping them; Antigravity and Grok stay hidden like the menu bar unless reading fails.

### Changed
- **Side pane quota block is easier to scan:** The tightest quota is listed first, each tool takes two rows with its name in a left column, model names are gone, and windows under 50% are gray so only the ones worth watching are colored. Antigravity's Claude / GPT pool is no longer shown in the pane.
- **Session marks follow state:** A spinner while working, a yellow `?` while waiting for you, a green check for ten minutes after finishing, then a gray dot. The Busy and Idle labels are gone.

## [0.32.1] - 2026-10-05

### Added
- **Claude Code side pane on Windows:** The system-tray panel menu now has the **Claude Code side pane** switch. The pane runs on Windows without POSIX tools (`tasklist` for live conversations, `findstr` for long transcripts), and `usage.exe status --json` supplies its quota data. Enabling it also turns on Claude Code's fullscreen layout, which the pane needs to dock on the right; turning the pane off switches the layout back.

### Changed
- **Claude Code side pane follows Hide Sections:** Tools hidden from the usage menu are also hidden in the pane and the compact box above the prompt, on macOS and Windows.

## [0.32.0] - 2026-10-05

### Added
- **Claude Code side pane (macOS):** Toggle quotas, Claude sessions and background jobs inside Claude Code. Requires a recent Claude Code with mod support (tested with 2.1.289). Open a new conversation or run `/reload-plugins` after enabling. The pane opens on the right automatically at terminal widths ≥144 columns; use `/usage-dash` in narrower terminals. macOS Terminal supports only 256 colors and may show a gray background; select an ANSI dark theme in `/config`. Conversations waiting for your permission or MCP input are marked in yellow across panes, and background jobs also list subagents started by Claude with the Agent tool and their status.
- **`usage status --json` includes Antigravity and Grok quotas.** Read all Antigravity groups from the local cache and Grok billing from its local log, with reset countdowns and snapshot ages. The text summary stays unchanged.

### Fixed
- **Claude Code side pane:** when the usage app starts, an enabled pane is automatically updated to the bundled version, so upgrades no longer require toggling it off and on.
- **Claude Code side pane:** the refresh age switches from seconds to minutes or hours after one minute.
- **Claude Code side pane:** quota windows with missing data are hidden instead of appearing as 0%.

## [0.31.6] - 2026-10-04

### Fixed
- **Windows:** the tray menu's "Quit" item no longer shows a missing-glyph box.
- **Windows:** the Grok status line in the classic console no longer overwrites the quota percentage.

## [0.31.5] - 2026-10-03

### Changed
- **The status line is shorter.** The first line now holds only the project and your two quotas; the context window moved to the end of the second line. The cache segment lost its bar and its countdown and shows just the hit rate (for example `Cache: 93%`) — the countdown read about 59 minutes almost every time, because Claude Code restarts it on every message and the status line does not redraw while you are idle.
- The two quotas now show the reset clock time before the time remaining (for example `22:00 (3h45m left)`), and both are drawn in a dimmer colour.

### Removed
- The "cold cache, next message re-caches N tokens" text added in 0.31.4 is gone from the status line.

### Fixed
- Add `gpt-6.1-sol` to the offline fallback price table, so its Codex usage is no longer priced at $0 when the downloaded price table is stale.

## [0.31.4] - 2026-09-29

### Added
- **Resuming a stale conversation now tells you what it will cost.** When Progress Concierge is on and you `/resume` (or `--resume` / `--continue`) a conversation whose prompt cache has expired and whose context is at least 50k tokens, Claude Code shows a one-line warning before your first message: how long it sat idle, roughly how many tokens the next message re-sends, and a suggestion to `/compact` first. Only you see it; it is never added to Claude's context. Needs Claude Code 2.1.251 or newer. Existing installs pick up the new trigger automatically the next time usage starts.
- **The status line now says what a cold cache will cost.** Once the prompt cache countdown runs out, the segment switches to how many tokens the next message will re-cache (for example `cold·re-cache 180k`) instead of going blank. Claude Code redraws the status line the moment the cache expires, so no refresh interval is needed.

### Changed
- Quota warning and quota-depleted notifications now play a short two-note "uh-oh" alert sound made for usage. The quota-restored notification keeps the system default sound.

### Fixed
- **Claude subagent output was undercounted by about 86%.** Claude Code writes each subagent request to its transcript several times while it streams, and `output_tokens` only reaches its final value on the last line. Both Claude parsers kept the first line, so on one machine 17 subagent transcripts counted 23,327 output tokens instead of 165,395. They now keep the largest value for each request. Main-conversation transcripts were not affected. The history and yearly caches are rebuilt once; days whose transcripts were already deleted keep their archived totals and cannot be corrected.
- Add Sonnet 5.5 (`claude-sonnet-5-5`) to the offline fallback price table, so its usage is no longer priced at $0 when the downloaded price table is stale, and show it as "Sonnet 5.5" in tables instead of a truncated model ID.

## [0.31.3] - 2026-09-27

### Fixed
- Bring the Heart Monitor panel's project list and footer text up to the size every other theme uses. Project names, token counts, costs, the project actions, the status strip, today's total and the footer buttons were 1–3px smaller and looked out of place under the large quota readouts.

## [0.31.2] - 2026-09-27

### Changed
- Tidy the Heart Monitor panel's project list and footer: project rows line up as a data table with thin bars and outlined rank chips, the three project actions form one segmented control whose lit state follows the real status-line setting, and the footer becomes a status strip. The quota cards keep their original look.
- Add Sketchbook and Heart Monitor to the README theme gallery and to the website's panel carousel.

## [0.31.1] - 2026-09-27

### Added
- **Heart Monitor panel theme.** A hospital-monitor look on a dark grid: every quota row scrolls an ECG trace whose peaks grow taller and faster as usage rises, next to a large monospace readout. The 50% / 80% warning and danger colors and the 80% mark still apply, and the animation stops when Reduce Motion is on. Available on macOS and Windows; the panel count is now 16.

### Fixed
- Size the Windows panel from the scale its page is really rendered at, so it no longer scrolls when Windows' "Text size" is not 100% (a follow-up to [#153](https://github.com/aqua5230/usage/issues/153)). Text size multiplies WebView2's device pixel ratio on top of the display scale (125% × 109% = 1.3625), but `GetDpiForWindow` does not include it, so a window sized with the display scale alone came out about 8% shorter than its content: a scrollbar appeared although the screen had room to spare, and hiding a card did not help. The panel page now reports its `devicePixelRatio` together with its content height, and the window size, work area, saved position and legibility floor are converted with it, falling back to the display scale until the page has reported one. pywebview's `resize()` / `move()` multiply by the display scale themselves, so they are corrected by the ratio between the two.

## [0.31.0] - 2026-09-27

### Added
- **Sketchbook panel theme.** A hand-drawn notebook look on grid paper: every quota shows as a half-circle gauge with a needle, the percentage sits in large ink over a highlighter stroke in each provider's color, and the 50% / 80% warning and danger colors and the fixed 80% mark still apply. Available on macOS and Windows; the panel count is now 15.

### Fixed
- Keep the whole Windows panel on screen on short high-DPI displays, so the Refresh Now and Quit buttons are no longer cut off ([#153](https://github.com/aqua5230/usage/issues/153)). The panel now reads the target monitor's work area straight from Windows instead of relying on the screen size pywebview reports, sizes the zoom and the window from the same monitor, never lets the window's bottom edge pass the taskbar, and becomes scrollable if even the smallest readable zoom cannot fit.
- Date Antigravity turns by their own time again. Antigravity CLI 1.1.18 and later no longer store a per-turn time where usage read it, so every turn of a multi-day conversation landed on the day it started. Turn times now come from the conversation's steps table, and the local caches are rebuilt once so older dates are recomputed.
- Stop panel height and automatic zoom from repeatedly adjusting each other on macOS, which could make Origami jitter. Keep a conservative height during zoom-only fitting while allowing changed content to shrink, and cover automatic-fit stability and content transitions in the browser regression.

## [0.30.24] - 2026-09-26

### Added
- **Dispatch ledger in the HTML report.** The top-conversations table gains an "Approx. weekly quota" column, and a new "Dispatch ledger (last 7 days)" section matches the `codex exec` / `agy -p` calls in a Claude conversation to the Codex and Antigravity conversations they started, estimating how much of each provider's weekly quota one task used: conversation tokens (excluding cache reads) ÷ the period's total tokens × that provider's weekly quota used. A dispatch is attributed by Claude's conversation UUID first, then by a -5 to +120 second time window, then by working directory; if it is still ambiguous it stays unattributed. It reads local files only — Antigravity's quota comes from the existing cache, with no new network call — and the section is omitted when there were no dispatches.

### Changed
- Tagging a release now also publishes `usage-cli` to PyPI through Trusted Publishing, with no stored token.

### Fixed
- Keep footer action labels and buttons visible in the ten affected panel themes when the status-line setup button is shown, including narrow panels and longer translations. Allow local wrapping and natural button height while preserving theme chrome. Measure content at the displayed zoom so WebKit font metrics and line wrapping cannot clip the footer after panel scaling ([#151](https://github.com/aqua5230/usage/pull/151)).

## [0.30.23] - 2026-09-26

### Added
- **Switch the Antigravity card between its two quota pools.** Antigravity keeps separate Gemini and Claude / GPT quotas, and the card used to show only Gemini — so anyone working mainly with Claude models in Antigravity never saw their own numbers (#150). A small tag next to the title now always names the pool on screen; tap `Gemini ⇄` to switch to `Claude / GPT ⇄` and back. The choice is remembered, the switch redraws from the last fetched snapshot without another network call, and the burn-rate forecast restarts so the two pools never blend into one prediction. It works in the 13 themes that have an Antigravity card, on macOS and Windows.
- **Muse Code spending.** Muse Code's per-request tokens and cost now count toward today's cost, project totals, the HTML report, and the `usage` CLI. They are read from `~/.local/share/muse/sessions/**/session.jsonl`, deduplicated by record ID, and priced from LiteLLM's `meta/muse-*` entries, with `muse-spark-1.3` added to the offline fallback table. Muse keeps no local quota data, so there is no Muse quota card.

### Changed
- Bumped ruff to 0.16.8, `astral-sh/setup-uv` to 10.2.0, and the CodeQL actions.

## [0.30.22] - 2026-09-25

### Added
- **Claude Code plugin: `/usage:quota`.** Run `/plugin marketplace add aqua5230/usage`, then `/plugin install usage@usage`, and `/usage:quota` shows how much of the Claude Code and Codex 5-hour and weekly quota is used and when each window resets. The plugin only calls `usage-cli status --json` (through `uvx` when `usage-cli` isn't installed). It calls `usage-cli` rather than `usage` because other tools also install a `usage` command, and it runs only when you type it — Claude never triggers it on its own.
- **`usage status --json` reports countdowns.** Each window gains `resets_in_seconds` and each agent gains `age_seconds`, both measured at `generated_at`, so consumers no longer subtract timestamps themselves.

### Changed
- **Terse mode drops two lines.** "Never let it fade" pressure is gone — the per-message reminder already keeps the style steady — and so is "no warmth padding", which clashed with the resume handoff's warm recap, the one place every user reads.

### Fixed
- **The HTML report's KPI cards stay one height.** The big number on the tokens card shows one rounded value; the exact figure and change move to small lines, so the four cards no longer wrap unevenly. On phones, sections get 16px side padding instead of touching the card edge.

## [0.30.21] - 2026-09-23

### Changed
- **The offline price table knows Codex's GPT-6-Sol and GPT-6-Luna.** The live LiteLLM table already priced them; the built-in fallback, used only when that download fails, now carries the same prices, so spending on the two new models is not left out while offline.

### Fixed
- **Grok's status line works on Windows.** Grok on Windows starts the whole `[ui.status_line] command` as one program path, so usage's "python.exe script.py" command failed with `os error 123`. usage now writes `~/.grok/usage-statusline-grok.cmd` and points the command at it; existing installs are switched over by the self-repair check. macOS is unchanged.
- **usage no longer backs up its own older Grok status line as yours.** Setup compared the exact command, so a usage row written for another Python path was saved as the user's status line and brought back on uninstall. It now recognizes any row that points at usage's script or wrapper, and uninstall drops such a backup instead of restoring it.

### Docs
- **Windows first launch.** The README and website explain how to get past SmartScreen's "Windows protected your PC" prompt: More info → Run anyway.

## [0.30.20] - 2026-09-23

### Changed
- **The menu bar app uses about half the memory and far less CPU per refresh.** Measured on one machine with 1.6 GB of Claude logs and 596 MB of Codex logs: the memory footprint went from 263 MB to about 130 MB, and each refresh from 1.2–1.65 s of CPU to 0.16–0.47 s. Grok's `updates.jsonl` lines are JSON-decoded only when they carry `costUsdTicks` (212 of 22,491 lines), and the whole Grok result is reused while none of its files change. The history cache drops lines repeated within one Claude log (57% of cached entries), shares repeated model, project and session strings, and skips entries whose source file was deleted; only the cache shards that changed are rewritten. Today's and yesterday's totals compare against local day boundaries instead of converting every entry's time zone, and the source scan groups paths by their parts. The first launch after upgrading re-reads the Claude logs once to rebuild the cache.
- **Generating the HTML report again no longer re-reads every log.** The report's parsers capped their file cache at 512, below a real install's file count, so a sequential scan evicted every file; the cap is now 4096, as in the menu bar's loader. A second load went from 5.0 s to 0.1 s.

### Fixed
- **Claude spending is no longer undercounted after the app restarts.** The on-disk cache dropped the count of 1-hour cache writes, so after a restart they were priced as 5-minute writes (1.25× input instead of 2×). `usage doctor`'s reconciliation against Claude Code's own cost went from 12% apart to 2%. The Claude cache schema was bumped, so existing caches rebuild with the right figures.
- **Turning the status line off and on no longer loses the status line you had before installing usage.** The switch parked the live status line under `previousStatusLine`, the key that holds the pre-install backup, so a later uninstall had nothing to restore. It now uses its own key, and uninstalling while the switch is off restores the original too.
- **Uninstalling restores the Antigravity status line.** `usage unsetup` restored Claude Code, Codex and Grok but left Antigravity pointing at usage's script.
- **Several directories in `CLAUDE_CONFIG_DIR` no longer stop the menu bar from refreshing.** The history scan assumed exactly one Claude directory and crashed when a comma-separated list named more.
- **A setting changed during an update check is no longer reverted.** The background update check saved the preferences it had read before its network request, overwriting anything changed meanwhile; on macOS and Windows it now re-reads them first.
- **The terse-mode and session-resume hooks' built-in fallback text matches the translations.** The fallbacks, shown only when the translation sidecar is missing, had fallen behind `i18n.json`; the English terse reminder also gets back the verb in "Drop filler … and pleasantries". Both hook versions were bumped so installed copies are rewritten.

### Internal
- **CI checks formatting with `ruff format --check`.** The whole project was reformatted once, and that commit is listed in `.git-blame-ignore-revs`.
- **The daylight-saving title test passes Windows' type check.** It calls `time.tzset` through `getattr`, since Windows has no `tzset`.

### Docs
- **Website on phones.** Chinese and Japanese paragraphs are no longer justified at 640px and below, the Homebrew command fits on one line in the install card, and Windows visitors see the Windows download button first.

## [0.30.19] - 2026-09-23

### Changed
- **New app icon: a flat ink-wash cat.** Every icon is now generated from one set of SVG sources in `assets/brand/` (color, black, reversed, wordmark, app icon) by `scripts/make_app_icon.py`: the macOS and Windows app icons, the README avatar, the website favicon, apple-touch-icon and logo banner. The app icon follows Apple's grid as a rounded square, so macOS 26 and 27 no longer put it inside a gray frame.

### Fixed
- **Opus 5.5 has an offline price and a short name.** Claude Code 2.1.280 made Opus 5.5 (`claude-opus-5-5`) the default Opus model, but the fallback price table had no entry for it, so whenever the price cache had expired its usage was costed at $0. The table now carries $4/$20 per Mtok with $5 cache writes and $0.20 cache reads, matching LiteLLM, and the usage table shows "Opus 5.5" instead of the raw model ID.
- **Grok spending is recovered when `unified.jsonl` is missing.** A missing combined log returned an empty list, so the per-session `updates.jsonl` spending was dropped too. It is now handled like an empty combined log and recovered as before.

### Docs
- **Website: first-launch guide and live star count.** The install section explains what to do when macOS blocks the first launch (from macOS 15, right-click → Open no longer bypasses Gatekeeper; use System Settings → Privacy & Security → Open Anyway), linked from under the hero download button, and all five READMEs describe the same steps. The Star on GitHub button shows the live star count and hides it if the request fails. Titles mention Grok, theme screenshots are WebP (647KB → 95KB on the English page), and non-English pages carry their own URL, language and description in JSON-LD.
- **Website: CJK typography follows W3C clreq.** Chinese, Japanese and Korean pages use zero heading letter-spacing, break Chinese headings only between words, keep em dashes off the start of a line, and use larger text and line height in the install cards. Justified paragraphs were reverted to normal line breaking after they opened wide gaps in the hero text. English pages are unchanged.
- **Website: the logo's red circle animates.** In the header it draws in on load and shrinks as you read down the page, the copy button closes its small circle on success, a faint large circle turns behind the hero title, and a new 404 page switches among the five languages. All motion is off under `prefers-reduced-motion`.
- **The header mark, social preview image and section tabs use the new icon and a cleaner layout.** The unused butler-cat `docs/avatar.png` was removed.

## [0.30.18] - 2026-09-19

### Changed
- **The HTML report is laid out as dashboard cards.** Each section sits in a card of the same shape instead of being split by thin rules, which were hard to follow down a long page. Body text and numbers share one sans-serif face with tabular figures; monospace is kept for the `[usage]>` prefix and the command line at the top. The palette is neutral, token counts are no longer amber, and green is kept for trends and peaks. The four summary cards share one three-row grid, so their numbers line up.
- **Chart labels in the HTML report are larger.** Axis labels went from 9px to 12px and legends from .7rem to .8rem, and the hour axis and the heatmap's month and weekday labels grew with them. The old sizes were unreadable on an ordinary screen.

### Fixed
- **Switching Claude accounts no longer shows the previous account's quota on Windows.** Claude Code tags the quota it caches in `~/.claude.json` with the account that fetched it and ignores the cache after a switch. usage did not check the tag, and on Windows that cache is the main source of Claude quota. A cache from another account is now skipped. Caches written by older Claude Code versions carry no tag and are still read.

### Internal
- **Report tests pin session start times to UTC.** Six report tests passed only on UTC machines, so CI stayed green while they failed on Windows at UTC+8. Session start times were converted with an inline `.astimezone()` the tests could not replace; that conversion is now `_session_start_text()`, and the fixtures pin it to UTC next to `_entry_date`. Behavior is unchanged. (#144)

### Docs
- **Website visual refresh.** The feature section alternates image and text in three rows (quota for every tool, the HTML report, themes) with the remaining features as two-column cards, and the standalone report section merged into the second row. The pacing section is a paper card, the theme preview sizes its frame to the panel so short panels leave no empty space, and install moved to the end. Nav links, the mobile copy button and footer links have larger tap targets, and panel previews show a static poster until they load, in Chinese on the Chinese pages.

## [0.30.17] - 2026-09-17

### Changed
- **Insights now sit directly under the summary cards, tagged "Fixed range".** They used to come after the heatmap, habits and recent work, around 3,600px down a 4,660px page, so the most actionable line was the last thing anyone read. Insights cover the whole report period and do not follow the date filter, which is what the tag says.
- **The "How these numbers are calculated" appendix moved above the "The sections below don't follow the date filter above" note.** The appendix does follow the filter (cache reads went from 5.29B to 1.88B after picking Last 7 days), so the note was wrong about it.
- **The date filter only stays pinned while the sections it controls are on screen.** Scrolling into the heatmap, habits, recent work and Wrapped now lets it scroll away instead of offering buttons that change nothing there.
- **Top 5 burn sessions are ranked by tokens.** They were sorted by cost while their bars, and every other "burn" in the report, measure tokens, so the second row could carry a longer bar than the first. Cost breaks ties.
- **Projects use one neutral colour.** They borrowed the tools' green, purple and orange, so a project could look like it belonged to Claude Code, Antigravity or Codex. Grok's bar in the tools list is now the same pink as the chart; it was still teal there.
- **Active days reads "17 / 17 days" instead of "17/17"**, which looked like a date next to the peak-day card.

### Fixed
- **Top sessions no longer hide tokens and cost off-screen on phones.** Each session is now a card with project, tokens and cost on the first line, start time and duration on the second, model on the third.
- **Buttons and links are at least 44px tall on screens 780px wide or narrower.** The range buttons, date inputs, theme and share buttons, the Tokens/Cost toggle and the footer links were 16 to 32px.
- **Dates and model names no longer break at a hyphen on phones.** The header period and the summary sentence split `2026-05-` from `04`.
- **"Share of project" is shown once per expanded project** instead of on every model row.
- **The cache hit rate explanation sits under its own heading** instead of directly below the Output row.
- **The empty report names Antigravity and Grok** alongside Claude Code and Codex, in all five languages.
- **The footer has one Ko-fi link instead of two.**

### Docs
- **Each website language has its own page** (`/zh-TW/`, `/zh-CN/`, `/ja/`, `/ko/`) with its own title, `html lang` and canonical, generated from `docs/index.html` by `scripts/build_site_pages.py`; CI runs it with `--check`. Every `?lang=` URL used to serve the English HTML with an English canonical, so the other four languages could not be indexed. hreflang and the sitemap list all five, and old `?lang=` links still work.
- **The website's feature section is a card grid with icons, and the headline includes Grok.**
- **Website accessibility and mobile fixes from Lighthouse, axe and the Vercel Web Interface Guidelines.** The mobile section menu closes after a tap, hero images ship 800w and 1200w variants (about 230KB less on phones), install commands are marked `translate="no"`, and scrollable regions are keyboard-reachable.
- **Website typography.** Headings balance across lines, paragraphs avoid one-word last lines, Japanese and Korean headings no longer break mid-word, and inline commands no longer split at hyphens.
- **Report screenshots retaken** for the new layout.

## [0.30.16] - 2026-09-15

### Fixed
- **The weekly quota warning no longer fires from a short burst of use, and the time it shows now matches the reason it fired** ([#138](https://github.com/aqua5230/usage/pull/138)). It used to extrapolate only the last 30–60 minutes of burn rate onto the 7-day window, so a dense working session alone could trigger a false alarm (e.g. 53.7% used, 3 days 1 hour to reset, warned "runs out in 13 hours"). `assess_weekly_quota()` now checks both rates: the short window still warns immediately if it alone predicts exhaustion within an hour, but otherwise the whole-week average must predict exhaustion at least 20% of the reset window early (`WEEKLY_AVERAGE_WARNING_RATIO`) before it warns — and displays that average's time instead of the short window's, which previously could show a number like "runs out in 8h55m" next to a warning actually driven by a slower week-long trend, contradicting the separate 5-hour session quota shown beside it. Session-quota warnings are unchanged.
- **The Windows tray panel could stay stuck at `--` and Loading forever when `~/.claude/settings.json` had a UTF-8 BOM.** `installer/setup_hook.py` opened the file as plain `utf-8`, and Python's JSON decoder rejects an otherwise-valid file that starts with a BOM with `Unexpected UTF-8 BOM`, so the startup self-heal step failed before the refresh loop ever completed. Both readers (`_load_settings()` and the legacy-usage migration) now open the file as `utf-8-sig`, which accepts the file with or without a BOM and does not change the parsed settings.

## [0.30.15] - 2026-09-14

### Added
- **The report's date range can be changed inside the page** ([#137](https://github.com/aqua5230/usage/pull/137)). The HTML report used to freeze its period at generation time, so a copy sent to someone else could not be explored. A day × tool × model × project table (about 80 KB) is now embedded, and every date-dependent section recalculates in the browser from five shortcuts or a custom from/to range in a sticky bar. No app and no regeneration are needed, so a shared file stays fully usable. Sections that always cover a fixed span say so, so they don't look broken when the dates change.
- **Report history survives transcript cleanup.** The report recomputed everything from `~/.claude/projects` and `~/.codex/sessions`, which grow by roughly 1.9 GB a month, so deleting old transcripts erased report history with them. Totals are now kept in `~/.usage/usage_snapshot.json` at (session, date, tool, model, project) grain, plus each session's start time and duration so the session ranking survives too. When a day's live transcripts hold fewer tokens than the snapshot, that day is replayed from the snapshot; stored costs are used as-is rather than repriced against today's price list. On real data, reports for today / week / last 7 days / month / all were byte-identical except for the generation time with transcripts present and with all of them simulated as deleted.
- **Daily usage chart.** A stacked bar per day, coloured by tool, with a Tokens/Cost toggle, a hover breakdown, and redraws when the date range changes.
- **Cost confidence.** Shows how much usage has a public price and how much does not, names the unpriced models, and states plainly that cost is the API-equivalent value from public price lists, not a subscription bill.

### Changed
- **The report is reorganised around what people read first.** Order is now summary cards → usage trend → your tools → projects → costliest sessions → the fixed-span group (heatmap, habits, recent work, insights) → how these numbers are calculated → Year in Review. The main-model section repeated the tools section's numbers exactly, so it is gone; each tool row now expands to show its models, and expanded rows stay open when the date range changes. The project donut repeated the ranking below it and was removed. "Weekly burn trend" is now "Usage trend". Token mix, cache hit rate and cost confidence live in a collapsed "How these numbers are calculated" card. The five "fixed range" tags became one note above the group they apply to.
- **Visual pass across the report.** Filled bars behind ranking, tool, composition and weekly rows became 2px tracks along the bottom edge; only token figures stay yellow. Summary cards are separate rounded boxes that lead with the abbreviated number and show the exact count underneath. Section spacing and title sizes are consistent, every section shares one left and right edge, and expandable rows highlight on hover. On phones, a project is one line instead of four, a tool is two lines instead of four, the session table scrolls sideways instead of wrapping, and the heatmap keeps readable cells and opens scrolled to the latest weeks.
- **The summary sentence no longer states a project count.** Projects are attributed by working folder, so non-git folders and replayed history still inflate the number enough to mislead.
- **Grok is pink in the report.** Its previous green sat next to Claude's green in the stacked daily chart and the two could not be told apart.

### Fixed
- **Claude sessions opened in a repo subfolder no longer count as separate projects.** `adapters/claude.py` used only the last folder name, so `tests/`, `docs/` and `panels/` each became a project. It now uses the same `resolve_project_name()` git lookup as Codex, Grok and Antigravity, and the shared cache grew from 256 to 2048 entries so several tools' folders together don't push it into repeated `git` calls. Days that can only be replayed from the snapshot keep the folder names recorded at the time.
- **Previous-period comparisons no longer reach before the first day of data** ([#137](https://github.com/aqua5230/usage/pull/137)), which produced growth like `↑2799%`.
- **A tool group with one unpriced model no longer hides its whole cost** ([#137](https://github.com/aqua5230/usage/pull/137)); Antigravity's $166 had been shown as `—`.
- **Collapsed rows actually collapse** ([#137](https://github.com/aqua5230/usage/pull/137)). `.rank-line`'s `display:grid` outranked the browser's `[hidden]`, so collapsing changed the DOM but not the screen.
- **Session ranking bars no longer pile up in the top-left corner** ([#137](https://github.com/aqua5230/usage/pull/137)); `.tokens-cell` was missing `position:relative`.
- **Expanded model rows are no longer wider than their parent.** Child bars were drawn as share-of-project on the same scale as the parent's share-of-total, so a model at 68.7% of a project looked three times bigger than the project itself.

## [0.30.14] - 2026-09-12

### Fixed
- **No more black console windows flashing at Windows startup** ([#130](https://github.com/aqua5230/usage/issues/130)). `usage.exe` is packaged without a console, but no `subprocess` call in the project passed `CREATE_NO_WINDOW`, so Windows created and closed a console window for every child process. The flash count equalled the number of distinct project directories in the Claude history — `resolve_project_name()` runs `git worktree list --porcelain` once per directory and caches per process, so every launch repeated it. A shared `usage_common/subprocess_utils.py` now supplies the `creationflags`, every child process in the project goes through it, and the missing `stdin=subprocess.DEVNULL` was added along the way. `usage_session_resume.py` and `usage_statusline_forwarder.py` are copied verbatim into `~/.claude/` and run by the system Python, so they keep an inlined equivalent instead of importing the project; a new test uses `ast` to keep every copied-out script free of project imports. The forwarder also had no version-upgrade path at all — `_copy_forwarder_script()` was only called on reinstall or when the state looked broken — so it gained `FORWARDER_VERSION` and a `self_heal()` upgrade step like the other hooks.
- **The Windows panel no longer flashes at its old position before moving.** pywebview's WinForms backend passes `SWP_SHOWWINDOW` in both `resize()` and `move()`, so the `resize()` in `_place_window_on_ui_thread()` made the still-hidden window visible at the previous coordinates; the following `move()` then moved it and only then did `show()` run. Measured at 1 ms sampling, the window sat visible in the wrong place for 36 ms, about two frames. Position and size are now applied while the window is hidden in a single `SetWindowPos` without `SWP_SHOWWINDOW`, leaving display to the existing `show()` path; without a native handle, or off Windows, it falls back to `resize()` + `move()` unchanged. Applying geometry is also skipped entirely when the current physical-pixel geometry already matches, so `_apply_content_height_now()` no longer makes a pointless native call when the content height has not changed.

## [0.30.13] - 2026-09-12

### Fixed
- **The Windows panel opens inside the screen at high display scaling** ([#130](https://github.com/aqua5230/usage/issues/130)). pywebview 6.2.1 returns screen bounds in physical pixels but labels them as scale 1.0, while `move()` / `resize()` multiply their input by the window's DPI again. At 250% on 3840x2160 the default x came out as 3840 − 380 − 12 = 3448, pinning the panel to the bottom-right edge, and that position was saved, so every relaunch repeated it. Screen rectangles are now converted to logical pixels with the window's own DPI (only when the primary screen reports 1.0 while the window DPI is not 96, so a future pywebview that fixes this is not double-converted), and `window.show()` is queued behind the placement so the panel never appears at a stale position.
- **The Windows panel reopens on the display it was closed on with mixed scaling.** The saved position was physical pixels divided by the DPI of whichever monitor the window was on at that moment, so a panel closed on a 225% display reopened on the 100% primary. Positions are now saved in physical pixels and converted with the window's current DPI when placed. The preference key and shape are unchanged.
- **The bottom of the Windows panel is no longer cut off on short high-DPI screens.** The 0.6 zoom floor did not account for the window's DPI, so at 2560x1440 @225% the panel was held above the zoom it needed and lost its rate/status row and Refresh/Quit buttons. Windows now uses `MIN_PANEL_SCALE / window DPI scale` as the floor, so text still never renders smaller than 0.6× of a 100% display; macOS is unchanged.
- **The Windows tray tooltip is capped at 127 characters.** Since the Grok row was added, the English tooltip with every provider at 100% reached 129 characters; pystray raised `ValueError: string too long`, which `_refresh_worker()` swallowed along with the same iteration's `inject_state()`, so an open panel silently stopped updating.
- **Installed status line and session resume hooks are replaced with the current copies.** Both scripts had changed without a version bump — the status line's `1000k` fix and ten session-resume fixes since July — so existing installs kept the old files. The status line goes to `1.6` and session resume to `1.7`, and a new test keeps the session-resume script version and installer constant in step.

## [0.30.12] - 2026-09-11

### Fixed
- **`CLAUDE_CONFIG_DIR` is respected everywhere, not only for transcripts** ([#129](https://github.com/aqua5230/usage/issues/129)). With a relocated Claude Code config dir, "Set Up Status Line" wrote to `~/.claude/settings.json`, which Claude Code never read, so both quota bars sat at 0% with "Reset imminent", the fallback surfaced a stale `~/.claude.json`, and Project Usage stayed empty because an `.app` launched from Finder or the Dock does not inherit the shell environment. A new `loaders/claude_paths.py` resolves the directory from the environment, then `launchctl getenv CLAUDE_CONFIG_DIR`, then `~/.claude`; comma-separated values are read in full and written to the first entry. Files Claude Code owns follow it — `settings.json`, `.claude.json` (inside the directory whenever the variable is set, the same rule Claude Code uses), and `projects/`. usage's own files — the statusline script, `usage-status.json`, prefs — stay pinned to `~/.claude`: the script runs as a Claude Code subprocess and sees the variable while the app may not, and deriving both from it would let them write and read in different places.
- **Token counts no longer read `1000k` at a unit boundary.** The three statusline scripts promoted to `M` at `value >= 1_000_000`, but `k` is formatted `:.0f`, so anything from 999,500 rounded to `1000k` first; there was no `B` step either, so 1.5 billion read `1500.0M`. The thresholds now compare against the rounded boundary (999,500 for k→M, 999,950,000 for M→B) and a `B` step was added, matching the already-correct version in `ui/tables.py`.

### Changed
- **Weekly trend bars in the report show their date range and cost on hover.** Each row only carried a token count, with no way to tell which week it was or what it cost. The range is clamped to the report's actual span, so an unfinished last week does not claim seven days next to three days of numbers.
- **Insight notes in the report are square, borderless tinted rows.** They were the last framed surface left — 8px corners and a 3px left stripe — and now match the report's other full-row fills.

## [0.30.11] - 2026-09-10

### Removed
- **AI Talent Market.** The panel browsed a curated set of subagent personas and installed them into `~/.claude/agents/`. Claude Code has since built persona selection in itself, and the evidence against the pattern accumulated from the other side: the GPT Store showed what happens to a persona catalogue once the host platform ships its own, and three papers now report that a persona prefix measurably degrades a model's reasoning rather than sharpening it. The panel also carried the project's only vendored binary — `vendor/instate-cli`, built from a separate private project, fetched during release through a `INSTATE_CLI_TOKEN` secret that expired twice and silently shipped a 23 MB-lighter app with an empty panel. Removing the feature removes that whole chain: the checksum file, the fingerprint guard, the release upload/download dance, and the macOS-only carve-outs in the panel parity and theme-count scripts.
- **AI Council.** A separate window ran a multi-round discussion between Claude Code, Codex and Antigravity, with a token estimate up front, consensus tallying, and read-only folder access. It was the largest subsystem in the project at roughly 3,600 lines across `discussion/`, and the thing it produced — the same question answered by two tools, side by side, ending in one pass — is something two terminal windows already do faster. A usage monitor is the wrong place to run conversations; the quota it spent was the quota it exists to protect. The parts are in git history if a stripped-down version is ever wanted.

The removal takes out 10,746 lines across 60 files, including 115 i18n keys in each of the five languages, and drops the packaged app from 54 MB to 51 MB before pruning.

## [0.30.10] - 2026-09-07

### Added
- **Grok now appears in the report and the interactive dashboard.** The menu bar has carried a Grok quota card for a while and `loaders/grok_loader.py` could already produce per-call token detail, but there was no `adapters/grok.py`, so both `usage report` and the dashboard were blind to it. The adapter was added along with the four lookup tables that have to agree: the registry's detector list, the `AGENT_LOADERS` maps in `usage_cli` and `reporter`, and `AGENT_SHORT` / `AGENT_LABEL` in `ui/tables`.
- **The report breaks tokens into four kinds and shows each tool's cache hit rate.** The headline "tokens burned" was one number summing four different things; locally, 93.8% of a 2,565,454,499-token period was `cache_read` and only 0.7% was output the model actually generated, so the total said nothing. `UsageEntry` has always carried all four fields and `loaders/disk_cache_common.py` serialized all four — `reporter` was dropping them when it built the summary, so no cache and no schema version had to change. Cache hit rate is `cache_read / (input + cache_creation + cache_read)`; output is excluded because it is generated, not sent in. A high rate is the healthy end — old context reused at roughly a tenth of the price instead of re-sent at full rate — and the copy in all five languages is written to keep it from being read as "most of my tokens are wasted repeats."
- **"One-pass rate" is now a section of its own, third from the top.** Whether the AI finished without you stepping in is a measure with no pre-LLM equivalent; the data was already computed and already drawn, but it sat in a small card inside "usage habits" in section 11, where most people never scrolled. It is now a full section placed after Insights and before Tools, and the model rows use the report's existing rank-line layout sorted by pass rate rather than by turns — the question the section answers is which model needs the least going back over, not which one is used most. No new i18n keys were required.
- **The AI roundtable can pick Codex's Astra model.** `gpt-6-astra` is Codex's new default, but the roundtable's model allowlist hard-coded the three 5.6 variants. Pricing and the report needed no change: LiteLLM's table already carries real prices in all four of its fields, and the report's color assignment matches on the `gpt` prefix.

### Changed
- **"Cost burned" is now "API equivalent."** The label presented a figure multiplied out from list prices as money actually spent, which is misleading for subscription users whose marginal cost is zero. Renamed in all five languages; the Traditional Chinese-only NTD conversion went with it, since that ran an assumed figure through an exchange rate a second time. The number itself stays — API users still need it. The two headline cards never shared a denominator: "tokens burned" counts every agent, while "API equivalent" can only count models with a published price, so a subtitle now explains the gap, and only when unpriced tokens actually exist.
- **Token composition is a ranked list instead of a stacked bar.** With one category at 93.8%, the other three collapsed into invisible slivers, the in-bar percentage labels piled up into `4.6% 0.1.93.7%` at the left edge, and the legend's swatches had no size styling at all. A stacked bar is the wrong chart once a single category passes ninety percent, and the four are not peers anyway — input, cache write and cache read are all context sent in, output is generated. Each category now gets its own row with its own columns, and the bar's 2% minimum width keeps a 0.7% share visible. Per-tool cache hit rates use the same layout, sorted by rate, so the weakest tool is the last row rather than something you have to hunt for.
- **The report's data rows are filled bars, with columns that line up across every section.** Four separate problems: the two row systems (`.rank-line` and `.tool-row`) used different track widths and gaps, so numbers sat at different x positions in different sections; the share bar was a child of `.name` and capped by the name column, so it drew to about half the row and stopped; every section nested a section frame, a card frame and a row frame; and two sections used the shared layout with no column headers. The tools section had no bar element at all and now has one, with each tool's color keyed on its agent id rather than its sort position — `by_agent` is ordered by tokens, so a palette indexed by position would repaint every tool whenever two swapped places.
- **The weekly burn section lost its daily line chart.** It had no scale and no values, did not match the "weekly" heading it sat under, and could not be read for anything actionable. The rows below it, carrying week number, value and week-over-week change, are unchanged.
- **The top KPI row no longer repeats the one-pass rate.** Five cards laid out badly in a two-column grid, and the full section below already carries the per-model detail.
- **The report says which span it is comparing against.** "vs. last month" and "vs. last week" became a single "vs. previous period," and the annual block is now "last 53 weeks" with the week count supplied by `WrappedReportData.weeks` from `_YEAR_WEEKS`, so the copy follows the constant if it ever changes.
- **The quota warning fits inside the panels.** The red "running out" line was `white-space: nowrap` and needed 320–470px, but the panels' text box is 304–320px and the cards are `overflow: hidden` — deliberate retro chrome, not removable — so the sentence was cut off. Measured across 13 panels × 5 languages: Japanese lost 81–150px, and only three panels' English fit. The wording is now shorter with the same meaning. The World Cup panel gets an even shorter variant that omits the reset time, since its head-to-head layout leaves each side only 151px.

### Fixed
- **The year ledger is never silently discarded.** `_read_year_ledger()` had four paths that returned an empty ledger, the worst being a `schema_version` mismatch: anyone changing a ledger field and bumping the version would have quietly zeroed every user's accumulated history, with no backup to recover from. This file exists precisely so that history survives after the raw logs rotate away, so clearing it defeats the thing it is for. Measured during development: one version bump took the local heatmap from 119 days to 36. A mismatched version now logs a warning and parses day by day anyway — `_year_day_from_json` already tolerates missing fields — and only a genuinely unreadable or structurally wrong file is moved into `~/.usage/quarantine/` before returning empty, matching what the disk cache already does.
- **A git worktree whose main repo is bare no longer splits one project into two.** `resolve_project_name()` resolved the worktree back to its main path and took the basename, so the project name carried a `.git` suffix. `adapters/claude.py` parses paths without calling git and reported `my-project`, while the other three loaders went through `project_resolver` and reported `my-project.git`; locally that was 5997 entries against 3732, and the report listed one project twice, at 21.70% and 10.80%. The same bug sat in three layers: the resolver now strips a trailing `.git`, Codex's shard cache went from schema 4 to 5 so the 28 shards holding the old name are re-parsed, and the year ledger — which cannot be invalidated by a version bump without losing the only copy of that history — folds `X.git` back into `X` at read time instead.
- **Token units no longer skip a tier when they round up.** `_fmt_tokens` picked the tier from the raw value and rounded afterwards without re-checking, so 999,950 printed as `1000.0K` and 999,950,000 as `1000.0M`.
- **A type error in the token composition tests.** `data["summary"]` and the elements of `data["by_agent"]` are TypedDicts, so mypy rejects a loop variable used as a key; the two assertions now go through an `Any` intermediate. The lines came from the composition work and were not caught earlier because that batch had not been pushed yet.

## [0.30.9] - 2026-09-05

### Fixed
- **Antigravity usage now appears in the interactive dashboard with consistent labels.** The dashboard and `usage report` maintain separate agent-to-loader maps, and only the report map included `antigravity`, so a detected Antigravity installation opened a dashboard tab that rendered `No data` even though the report command could load its usage. The terminal tables also lacked Antigravity's short and display names, leaving their headings as the raw lowercase agent ID. The maps had no parity check, and the first regression test hard-coded the three known agents instead of comparing the two maps, so it could not keep their keys synchronized; it now asserts exact key equality. Reported and fixed by @ClarenceKuo in #126.

## [0.30.8] - 2026-09-05

### Fixed
- **The TUI launches from the app bundle again.** `rich` was listed in py2app's `includes`, which collects only what its static import graph can see — but `rich/_unicode_data/__init__.py` loads its per-version Unicode width tables through `import_module()` at render time, so the bundle shipped that package carrying `__init__` and `_versions` alone and `usage --tui` died with `ModuleNotFoundError: No module named 'rich._unicode_data.unicode17-0-0'` on the first table it drew. Menu bar mode, which never renders through `rich`, was unaffected. `rich` is now a `packages` entry, which copies the whole tree instead of the reachable parts of it. Reported by @dvakatsiienko in #125.
- **Fable 5.1 has an offline price, and the fallback table's own audit no longer skips the entire Fable family.** Claude Code 2.1.257 made Fable 5.1 (`claude-fable-5-1`) the default of the Fable line, but the hard-coded fallback table only carried `claude-fable-5`, so whenever the downloaded price table was missing or stale every Fable 5.1 token was costed at $0. Its cache-read price is `0.25e-6` — a quarter of Fable 5's — so inheriting the older entry would not have been correct either. The gap went unreported because `scripts/check_fallback_pricing.py` matched only `opus|sonnet|haiku`: no `fable` model, old or new, was ever in scope for the audit that exists to catch exactly this.
- **A dated model no longer falls back to a newer version's pricing.** `_resolve_model_key` matched any table key that started with the queried name followed by a hyphen, so `claude-opus-4-20250514` resolved to `claude-opus-4-6` and was costed at $5/M instead of $15/M — a third of the real figure — whenever the offline table was in use. A query that already carries its own version number now rejects a candidate that merely appends another digit, while a version-less name like `claude-sonnet` still resolves, and among equally specific keys the newest version wins. Named variants (`gpt-5` → `gpt-5-pro`) are unaffected. The five models still in service that the table had never carried — `claude-opus-4`, `claude-opus-4-1`, `claude-opus-4-5`, `claude-sonnet-4`, `claude-sonnet-4-5` — were added, and a Bedrock version suffix is now stripped so `claude-sonnet-4-5-20250929-v1:0` prices correctly.
- **The fallback pricing audit reports what actually fails to resolve, instead of a list nobody could act on.** Both directions of `compare_pricing` diffed raw dictionary keys, but the fallback table drops date suffixes on purpose — so models that price perfectly well, such as `claude-haiku-4-5` and `claude-opus-4-7-20260416`, were reported as missing. Three of the twelve reported gaps were false, the script's exit code had been 1 for as long as that was true, and a real gap was indistinguishable from the noise. Both directions now resolve through `_resolve_model_key`.
- **The usage table shows a name for Opus 5 and Fable 5.1.** `MODEL_SHORT` had no entry for either, so both were printed as their raw model IDs.

### Changed
- **Quota warnings now fire at 50% as well as 90%, and one reading sends at most one notification.** Codex 0.153.0 began warning Plus and Team users once a five-hour window is less than half remaining; usage waited until 90%, so the tool it monitors warned earlier than the monitor did. The default is now `[50.0, 90.0]` on macOS and Windows alike, still overridable through `quota_notification_thresholds`. Because a single reading can cross both thresholds at once — the app launching when quota is already at 95%, or a single large jump — only the highest crossed threshold sends a notification and the rest are latched, so one observation never produces two alerts saying the same thing.

## [0.30.7] - 2026-09-01

### Fixed
- **Self-heal no longer takes over a user's own script that merely shares part of a hook's filename.** Both the hook-removal path and the migration path that keeps an installed hook's command current used a plain substring check against markers like `usage-terse-mode`, so a user's own script — say, a backup named `usage-terse-mode-backup.py` — matched and was silently rewritten to the official command. The removal path was fixed first, requiring a path separator, quote, whitespace, or string boundary around the marker and a trailing `.py`; the same precise check is now used at the four remaining call sites in the migration logic that decide whether to overwrite a hook's command.
- **Language detection no longer misreads plain English words as Japanese or Korean, or a made-up Chinese-script tag as a real one.** The `_normalize_lang` logic — duplicated across four files — matched `ja`/`ko` with an unbounded `startswith`, so `jargon` and `koala` were read as Japanese and Korean; a POSIX `@modifier` suffix wasn't stripped, so `zh_TW@variant` fell through to English; and `zh-HK` didn't accept further BCP 47 subtags the way `zh-TW`/`zh-Hant` did. A second pass found the same unbounded-prefix bug in `zh-Hant`/`zh-Hans` (letting a nonsense `zh-Hantasy` match as Traditional Chinese) and a missing `zh-SG-` prefix (dropping a legitimate `zh-SG-x-private` tag to English). All four duplicated copies now require a boundary after every prefix.
- **A non-UTF-8 terminal no longer crashes terse mode or session resume, and a truncated or corrupted version marker no longer wedges self-heal.** The SessionStart/UserPromptSubmit hooks wrote JSON without `ensure_ascii`, so a terminal using an encoding like cp950 raised `UnicodeEncodeError` and lost the entire message; output is now forced to ASCII-safe JSON with the write wrapped in `try`/`except OSError`. The four version-marker readers used `split` and choked on a truncated line or invalid bytes, which meant a broken installed script was never recognized as needing reinstalling; they now use `partition` and also catch `UnicodeDecodeError`. Separately, a stale terse-mode sidecar whose content had rotted was never rebuilt as long as the hook version hadn't changed, because staleness was checked with a plain `exists()`; it's now checked by validating the sidecar's content.
- **Session resume's stdin and stdout failures are handled the same way its sibling hooks already were, and a corrupted newest session log falls back to an older one instead of going silent.** `_read_stdin_utf8()` could raise `OSError` on a broken pipe, and unlike terse mode and the terse reminder, session resume didn't catch it — an I/O hiccup crashed the hook instead of exiting 0. Separately, `_parse_session()` caught `OSError` but not `UnicodeDecodeError`, so a session log with invalid UTF-8 bytes made the whole resume prompt disappear instead of falling through to the next older, valid log the way an empty log already did.
- **The health-check reminder's own state write no longer takes the whole resume prompt down with it, a bare punctuation reply is no longer read as a real request, and a newly created but uncommitted directory now shows up in the "not saved yet" list.** Saving the health-check reminder's dedup state could raise `OSError` (a full disk, a permissions error) and that exception propagated out far enough to swallow the main resume prompt along with it; it's now scoped with `contextlib.suppress(OSError)`. Separately, `_has_structural_signal` treated any punctuation anywhere in the text as a sign of real content, so short replies like `ok.` or `/clear` were kept as if they were substantive; it now requires alphanumeric characters on both sides of the mark. And `git status`'s trailing slash on an untracked directory path made `basename` return an empty string, which was silently dropped, so a brand-new uncommitted folder never appeared in the uncommitted-work summary.
- **A todo list is now cleared once every item on it is marked done.** The resume hook only overwrote its stored todo list when the new one was non-empty, so the last `TodoWrite` call of a session — the one that marks everything complete, leaving an empty list — was ignored, and the next session's resume prompt kept reporting work that was already finished.
- **The quota-restored notification fires again, and a warning now fires on the very first reading if quota is already past the threshold.** Any reading below 100% cleared the "was depleted" flag, regardless of how small the drop was, so by the time a genuine reset was detected — a single-step drop large enough to distinguish a real period rollover from noise — the flag had already been cleared by an earlier, tiny fluctuation, and the restored notification never fired. It's now cleared only by that same reset detection. Separately, a warning threshold could only be crossed relative to a previous reading, so quota that was already above the threshold on the very first observation — for instance, the app launching mid-session at 95% — produced no warning at all, unlike the depleted notification, which always fires on a first reading of 100%.
- **A dead plist key was removed, and a Windows registry read failure can no longer take down the whole tray menu.** `StartDelay` isn't a key `launchd.plist(5)` recognizes, so it had no effect and was doing nothing since it was added; it's gone. Separately, the Windows login-item's `is_enabled()` caught only `FileNotFoundError`, but it's called once per menu render to draw the "launch at login" checkbox — a registry permission error there propagated out and could break the whole tray menu instead of just that one row; it now catches any `OSError` and reports "not enabled."

### Changed
- **Terse mode's plain-language rule now also covers text pasted verbatim from a subagent.** The mode's own prompt only governed sentences Claude wrote itself, leaving no instruction for handling a subagent's report or a tool's raw output when quoted directly — jargon inside it went unexplained. A line was added after the existing "explain a term on first use" rule, in all five languages.

## [0.30.6] - 2026-08-31

### Added
- **Grok CLI now gets its own `usage` status line.** Grok CLI supports the same command-style status line mechanism as Claude Code, so `usage_statusline_grok.py` joins the existing install / remove / self-heal flow behind the switch already shared with Claude Code and Antigravity. Grok's stdin payload carries no rate-limit summary (its documentation says so explicitly), so the script tails `~/.grok/logs/unified.jsonl` for `creditUsagePercent` and `currentPeriod.end`; when neither can be read the segment is omitted rather than printed as placeholder characters. Only the weekly axis is shown — Grok has no 5-hour window and reports no cache hit ratio, and neither is estimated.
- **The status line's second row now shows prompt cache hit rate and a countdown to expiry.** Claude Code 2.1.251 added a `prompt_cache` object to the status line hook's stdin JSON; `usage` was already storing the whole payload in `usage-status.json` without reading it. A new `color_by_pct_inverted()` mirrors the thresholds, so a 91% hit rate reads as good instead of borrowing the quota palette's red, and `progress_bar()` takes an optional `color_func` leaving existing callers unchanged. The segment is skipped entirely when `caching_observed` is not `True` or the ratio is unavailable, so older Claude Code versions silently omit it; an expired `expires_at` drops only the countdown and keeps the bar. Narrow terminals degrade in two further steps: the countdown goes first, then the whole segment.
- **The HTML report's usage habits section now has a first-pass rate, compared across models.** The card measures what share of your turns this period ran without an interruption and without a blocked tool call, split by model — a quality axis rather than another quota count. Both signals are structural, read from `~/.claude/projects`: `interruptedMessageId` on user lines, and permission-denial strings inside `tool_result` content; nothing is inferred semantically. The denominator is user turns rather than assistant messages, because a single exchange emits a dozen assistant messages and would compress every model above 99.5%. Multiple interruptions inside one turn count once. Angle-bracketed internal markers such as `<synthetic>` are excluded. Interrupted assistant messages are frequently aborted before reaching disk, so unresolvable signals go to an unattributed bucket and are not shown rather than being assigned to a model. The insight line is written only when the spread between the highest and lowest model exceeds 15 points.
- **The report's trend section now draws a day-by-day curve for the period, and prints properly.** `daily_trend` already held 30 days of data that no chart used, leaving the peak day named in the header with nothing to check it against. A daily area line now sits above the weekly rollup, marking the highest day and labelling only the period's first and last dates. The stylesheet also gained a `@media print` block: sections avoid internal page breaks, interactive controls are hidden, shadows and offsets are removed, and colors invert to dark-on-white so a PDF stays readable when the reader is in dark mode.
- **The report's heaviest-sessions table, active-hours chart, and section rhythm were filled in.** The five heaviest sessions were the report's only all-text table; the tokens column now carries a thin bar scaled against the largest of the five, colored by the same provider palette the model table uses. The active-hours chart, previously hour labels alone, now marks its peak value in muted type in the lower right, with no gridlines or Y axis added. The ten sections shared one identical treatment; insights and the heatmap now carry heavier shadows while the recent-work and tools sections are lighter with `--faint` borders — shadows and borders only, since the persona section holds two cards and a background change would make their height difference conspicuous.
- **Project and model rows in the report now carry share bars.** Comparing ten stacked rows previously meant reading the numbers; each name now has a 4px solid proportion bar beneath it — solid rather than gradient, so the color is not misread as carrying meaning. The donut's "Other" slice, which used to draw the palette's seventh color and read as nearly the same green as the first, is now a neutral `#8b8577`, selected inside `_donut_svg` by a synthetic flag rather than guessed from its index.

### Fixed
- **A third-party status line with a similar name is no longer mistaken for our own.** Hook ownership was decided by the substring test `"usage-statusline" in cmd`, so someone else's `usage-statusline-pro.py` was treated as a `usage` installation: taken over without a backup, and its configuration deleted on uninstall. The comparison now matches the complete filename, derived from `HOOK_TARGET.name` and its siblings instead of a hardcoded string, requiring a path separator, quote, whitespace, or string boundary on each side. It deliberately does not compare full paths — the command string shifts with interpreter location, quoting, and Windows backslashes, and a path comparison would stop `usage` recognizing itself.
- **The status line's file lock now times out instead of hanging a message.** `_exclusive_lock()`'s POSIX branch used a plainly blocking `flock(LOCK_EX)` while the Windows branch already had a 10-second `_LOCK_TIMEOUT_S` guard, so a process holding the lock stalled the status line on every message. The POSIX branch now polls with `LOCK_EX | LOCK_NB` and, on timeout, follows the `msvcrt` path: the atomic write proceeds without the lock.
- **Uninstalling now restores Grok's original status line.** `unsetup()` handled Claude Code and Codex but skipped Grok, so after `--unsetup` the user's `~/.grok/config.toml` still pointed at a `usage` script with no supported way back to their own `[ui.status_line]`. The old test exercised only the private `_unsetup_grok()`, which is why this slipped through; the new one enters through the public `unsetup()`.
- **Interruptions and denied tools on messages with no model name are no longer dropped.** A message carrying `message.id` but no `message.model` was indexed as an empty string, while the later check tested only `model is None` — so those events were neither attributed to a model nor counted as unattributed, undercounting interruptions in the first-pass rate.
- **The Antigravity model name no longer mixes two languages.** Antigravity's `display_name` already ends in an English effort suffix such as `(High)`, and `usage` appended a localized one after it, naming the same level twice in two languages. The English suffix is now stripped and only the localized label is kept; when `display_name` carries no effort field, the stripped suffix becomes the source.
- **Installed status line copies now actually update.** `needs_update()` compares `__version__` in `~/.claude/usage-statusline.py` against `HOOK_VERSION` and skips the copy when they match, so rendering changes that shipped without a version bump never reached an installed copy, silently and with no error. Both constants were bumped, and a drift test was added — the Token Saver hook had that guard already; the status line was missing it.
- **A week still in progress is no longer compared against a complete one.** The weekly trend measured the current partial week against the previous full one, which on Monday 2026-08-31 produced "W36 ↘ −97%" and the conclusion that this week was 97% lighter. The final week is now marked in progress when its Sunday falls after `date_to` (new `trend_week_in_progress` key, added in all five languages) and shows no percentage, and `_trend_summary()` compares the last two completed weeks instead.
- **A report with no usage now renders a clean empty state.** At zero usage the narrative sentence interpolated zeros and placeholders — "---- -- -- was the peak (0/day), main LLM 未知" — above seven sections each saying only "nothing here yet", which is what a new user saw on first open. When both `total_tokens` and `messages` are zero the narrative is replaced by `report_empty_state_hint` (added in all five languages) and only the header, stat cards, and sponsor section render. Output with data is byte-identical; the untouched `full_zh_tw` and `full_en` snapshots are the proof.
- **The heatmap's month labels no longer skip or mislabel a month.** A column's month was taken from its Monday, so a week spanning a month boundary was credited to the old month it barely touched, and a label suppressed by the spacing rule was lost permanently — real output dropped September entirely. The month is now read from the column's Thursday and compared against the last month actually labelled, so a suppressed month reappears at the next column that satisfies the spacing.
- **The project donut's percentages now agree with the table beneath it.** The donut divided by the sum of `by_project[:10]` while the table's percentage used total tokens, so one project showed 42.5% in the chart and 36.1% in the table, and the center figure read as a total it was not. The denominator is now `summary.total_tokens`, with everything not shown — including projects outside the top ten — combined into an "Other" slice reusing the existing `report_chart_other` string.

### Changed
- **The status line dims what isn't the number.** Empty progress cells, the context window total, and the `|` separators were pure white and brighter than the figures themselves; they are now grey 240 / dim, leaving usage as the only lit element. The second row is secondary information, so a cache hit rate of 80% or better takes that row's muted purple and only turns orange below 80% and red below 50% — good news does not need to glow.
- **The cache countdown now says "left", matching the 5-hour and 7-day segments.** The previous wording was a literal rendering of warm/cold that read as nothing in particular; it now reuses the existing `remaining_prefix`, giving `(59min left)` in English alongside the two segments before it. `cache_cold_suffix`, used in exactly one place, was removed, so five languages no longer need a separate word for it.
- **The menu bar title tightened up.** The interpunct separator was removed, since the provider icons already separate the figures, and icon spacing was reduced to two spaces.
- **Weekly burn trend bars are now CSS gradients.** The weekly trend drew its bars with `█` characters while the donut, heatmap, and active-hours chart on the same page were graphical. The four-column layout and terminal styling are unchanged; the rendering moved into a new `ui/report_charts.py`.
- Documented prompt cache health in all five READMEs under real-time visibility, noting it needs Claude Code 2.1.251 or newer, and removed the website's description of the AI Tool Update Digest, a report section that no longer exists.

## [0.30.5] - 2026-08-30

### Removed
- **The menu bar no longer shows animated spirit companions; Grok now uses their space.** `menubar/critter_frames.py`, the shared NSTimer and `animateCritters_` selector, `critter_animation_tick()`, and `refresh.py`'s `animation_groups` data flow were removed, together with the 15 animation frames and `assets/critters/lion/`. `assets/grok_mono_menubar.png` and `_grok_menubar_icon()` now add Grok after Antigravity in `_menubar_attributed_title()` and `_compose_title()` when `not hide_grok` and `grok_weekly.percent is not None`, preserving the existing separator behavior; `hide_grok` remains `True` by default.

## [0.30.4] - 2026-08-30

### Fixed
- **Scaled Windows panels now show all their content, with no blank strip below the footer.** `_WindowsTrayController._apply_panel_zoom()` now calls `window.usageApplyPanelZoom()` from a background thread before passing only resize and move work to the UI thread, avoiding a WebView2 deadlock. `usageApplyPanelZoom()` receives the natural height, expands `body` before applying CSS `zoom`, and `naturalContentHeight()` temporarily removes that compensation while measuring, so the scaled layout has enough space instead of clipping cards.
- **Windows now counts Grok CLI activity in today's cost, token total, and project list.** `_WindowsTrayController._load_entries()` now calls `grok_loader.load_entries()` alongside the Claude and Codex loaders. If reading the Grok log fails, its matching error handling leaves the Claude and Codex entries already collected intact.

### Changed
- **Token Saver now gives short replies three concrete rules for plainer language.** The `terse_mode_instruction` strings in `i18n.json` and their standalone copies in `usage_terse_mode.py`'s `_DEFAULT_INSTRUCTION` now turn nominalizations back into verbs, cut sentences that announce without informing, and put known information before new information, in all five languages. `TERSE_HOOK_VERSION` in `installer/session_hooks.py` and `__version__` in `usage_terse_mode.py` both move to 1.3, so `_installed_terse_version()` keeps installed sidecars current instead of rewriting them on every session.

## [0.30.3] - 2026-08-28

### Changed
- **Token Saver now keeps short replies easy to understand.** `usage_terse_mode.py`'s `_DEFAULT_INSTRUCTION` now makes plain language the style alongside brevity, adds a one-time gloss for unavoidable technical terms, and asks replies to close with the result and next step; `usage_terse_reminder.py`'s `_DEFAULT_REMINDER` reinforces the same rule. `TERSE_HOOK_VERSION` in `installer/session_hooks.py` was bumped so `_self_heal_terse_mode()` replaces existing sidecars instead of leaving them on the old wording.

### Fixed
- **Token Saver's guidance now agrees with itself and starts in your language.** `usage_terse_mode.py`'s `_DEFAULT_INSTRUCTION` now permits the opening-greeting emoji and a one-line tool intent while still excluding them from the reply body. `_write_terse_sidecar()` in `installer/session_hooks.py` records `detect_lang()` under `lang`, and `_read_sidecar()` / `_detect_lang()` in both hook scripts read it after environment overrides, so sessions without language variables no longer default to the longer English prompt; missing or corrupt sidecars still safely fall back to English.
- **Existing Token Saver reminder hooks now update instead of staying stale.** `_self_heal_terse_reminder()` in `installer/session_hooks.py` previously restored only a missing script or registration, leaving an installed older script unchanged. `TERSE_REMINDER_HOOK_VERSION` and `_installed_terse_reminder_version()` now compare versions and replace stale copies, recording `update_terse_reminder_hook` for diagnosis.

## [0.30.2] - 2026-08-28

### Fixed
- **Panels that are too tall for the screen now scale down instead of clipping.** `clamp_content_height()` used the visible frame as its ceiling, leaving rows beyond that height unreachable. `panels/panel_scale.py` now calculates a fit scale, no lower than `MIN_PANEL_SCALE`, and macOS's `PopoverViewController.applyPanelScale()` and Windows's `_WindowsTrayController._apply_panel_zoom()` apply it to the whole panel through `window.usageApplyPanelZoom()`.
- **Codex status lines now install and remove correctly when `config.toml` has no bare `[tui]` header.** Configurations that declare `tui` only through `[tui.*]` subtables or top-level dotted keys previously made the setup and unsetup paths silently write nothing while reporting success. `_insert_table_line()`, `_remove_table_line()`, and `_replace_table_line()` now handle both forms, validate every candidate with `tomllib.loads`, and report failure when no change can be safely made.
- **Windows builds now point their hidden imports at the installer modules' current paths.** The v0.29.37 fix restored the missing `wintray.app` and `tui.app` entry points; after a separate refactor, `scripts/build_windows.ps1` still named `session_hooks` and `setup_hook` as obsolete top-level modules. The bundle was never broken — `main.py` imports both statically — but the flags were dead configuration of exactly the kind that shipped the unusable v0.29.34–36 builds. They now name `installer.session_hooks` and `installer.setup_hook`, so PyInstaller can diagnose a future omission.
- **Toggling the macOS login item no longer fails when the app was opened by double-clicking.** Without `LANG`, `subprocess.run(..., text=True)` used ASCII and could raise `UnicodeDecodeError` while reading `launchctl` or `gh` output containing non-ASCII text. Those reads now explicitly use UTF-8 with replacement for invalid bytes.
- **Claude cost totals now include advisor iterations and one-hour cache writes.** The Claude parsers now read `usage.iterations` and `usage.cache_creation.ephemeral_1h_input_tokens`; only `advisor_message` iterations get separate entries, avoiding double-counting ordinary messages. One-hour cache writes are priced at twice the base input rate, and the history cache schema is bumped so existing entries are reparsed.
- **Dragging the Grok card no longer moves the panel differently from the other three on Windows.** The tray's WebKit shim turns a quota card's empty area into a native `pywebview` drag region, but its selector listed only Claude, Codex and Antigravity. Grok fell through to the shared card-reorder handler instead, so the same gesture that moved the window from the first three cards did something else from the fourth. The selector now matches all four, as `panel_core.js` already did on macOS.

### Changed
- Moved public contribution and security guides to `.github/` and localized README and changelog files to `docs/`, cleaning up the repository root and updating all links.
- Backfilled the Grok CLI card into the Simplified Chinese, Japanese and Korean READMEs, which had missed the feature list entry, the Hide Sections list and the comparison-table row.
- Bumped PyObjC to 12.2.2 and ruff to 0.16.4, closing five separately raised dependency updates in a single lockfile change.

## [0.30.1] - 2026-08-27

### Fixed
- **Cloud Observation's Grok staleness notice no longer swallows the card.** The Grok stale row was copy-pasted into `cloud_observation.html` carrying `codex-stale` / `codex-stale-info` / `codex-stale-tooltip`, but that panel defines `.stale` / `.stale-info` / `.stale-tooltip`. Nothing matched, so the hover tooltip rendered as inline body text, and the unstyled row lost `flex: none` / `white-space: nowrap` and squeezed the `Grok` heading to zero width. Cloud Observation was the only affected theme; the other twelve already resolved their classes.

## [0.30.0] - 2026-08-26

### Added
- **Grok CLI is now available as a fourth local quota card.** Reads the weekly credit percentage Grok CLI already writes to its own local debug log (`~/.grok/logs/unified.jsonl`), so the card needs no network call and starts/spawns nothing. No session/burn-rate data is available from that source, so unlike Claude, Codex, and Antigravity, the card shows a single weekly bar. Wired into the macOS popover, all 13 compatible panel themes (with per-theme icon styling matched to each theme's existing badge conventions), Windows tray, and i18n across all five languages.
- **Grok CLI's per-request tokens now count toward today's cost and spend.** Grok CLI already writes per-turn prompt/completion/cached/reasoning token counts to its local debug log (`shell.turn.inference_done` events), correlated by session id with model-changed and session-created events for model and project attribution. This adds a loader that turns those into `UsageEntry` rows, so Grok activity now counts toward the popover's "today" cost/token total and project rows, same as Claude and Codex already do — still zero network calls. Also added Grok's log to the history fingerprint's always-restat file sources, so a Grok-only session between refreshes doesn't go stale.
- **Codex CLI now auto-starts a 5-hour session keeper.** $20 plans hit a 5-hour rate limit window; $100/$200 plans don't. The keeper only pings when the local rate-limit data has ever reported a `five_hour_window_minutes` value, so unlimited plans stay untouched.

### Fixed
- **Grok's icon sizing is fixed on WebKit and it is added to the Hide Sections toggle.** Five panel themes (`classic`, `catppuccin`, `origami`, `stained_glass`, `prism_arcade`) only scoped their SVG icon sizing/color rules to Antigravity's card, so the unscoped Grok icon rendered at WebKit's default intrinsic size of zero — invisible in the real app despite looking fine under Chromium-based testing. Extended those rules to cover Grok's own icon container. Also wires Grok into the "Hide Sections" menu (macOS and Windows) so it can be manually hidden like the other three providers, not just auto-hidden when no data is available.
- **Grok now uses its own monochrome accent instead of Antigravity's purple.** Grok's brand is black and white, but its cards shipped with a hardcoded purple hex in all 13 themes — close enough to Antigravity's blue that the two providers read as variants of one another. Replaced with a per-theme `--grok` token (mirroring Antigravity's existing per-theme accent structure), matched to each theme's own visual language.
- **Grok is now included in the demo panels so README screenshots no longer omit it.** The panel demo generator never got a Grok row when the card shipped, so every theme screenshot in the README showed three providers instead of four. Added the demo row and regenerated all panel screenshots.

### Changed
- **The yearly Wrapped card has a new glow, badge, and overflow fix.** Adds a radial-gradient glow behind the beast art in the HTML report's "年度 Wrapped" section, gives the WRAPPED badge a layered gradient with an inset highlight, and lets the art spill past its grid column so it doesn't read as dead space. Pure CSS, no functional change.

## [0.29.37] - 2026-08-25

### Fixed
- **Windows crashed on startup in v0.29.34 through v0.29.36.** The 0.29.34 refactor moved `wintray.py` to `wintray/app.py` and `tui.py` to `tui/app.py`, but `scripts/build_windows.ps1` still hidden-imported the old top-level module names. Both packages' `__init__.py` are empty, so PyInstaller packaged only empty shells and dropped the whole `wintray` dependency tree (`panels.*`, `updates.*`, and more) along with it — every downloader hit `ModuleNotFoundError: No module named 'wintray.app'`, and the TUI fallback failed the same way since `tui.app` was missing too. macOS was unaffected; `setup_app.py` collects the whole package by name via py2app, and the names still matched after the rename.
- **The Windows build script now verifies the packaged exe actually contains `wintray.app` and `tui.app`.** It previously only checked that an exe file existed, which is why the three broken releases above shipped without anyone noticing — the file was there, just missing the modules users needed. `build_windows.ps1` now reads the PyInstaller archive contents with `archive_viewer` and throws if either entry-point module is missing, so a future regression fails the release job instead of shipping a broken artifact.

## [0.29.36] - 2026-08-24

### Added
- **Antigravity quota now raises notifications, the way Claude Code and Codex already did.** The `agy_session` and `agy_weekly` channels were missing from the notification allow-list, so the two Antigravity rows could run to the floor without ever saying so. Antigravity quota is the one source that comes from a network endpoint behind a local cache rather than a file on disk, so `QuotaRowState.available` is hard-coded to `True`; a stale snapshot now passes `available=False` instead, so an expired cache can no longer announce that the quota has run out.
- **The Antigravity rows now warn before the quota is gone, not after.** They had never been wired to the burn-rate forecast, so their `warning` flag was permanently `False` — Claude and Codex warned ahead of a reset and Antigravity stayed silent until it hit the floor. Both rows now register their own tracker. Samples are timestamped with the snapshot's own `fetched_at` rather than the wall clock, because the Antigravity snapshot only changes every five minutes and polling would otherwise read the same payload again and invent a slope out of it. Both rows use a 3600-second window: at one sample per five minutes the default ten-minute window never collects `MIN_FORECAST_SAMPLES`, which is the same as not forecasting at all. A stale snapshot suppresses the forecast entirely, matching what `agy_window_keeper` already does.
- **`usage doctor` now catches a Codex history migration that would silently zero the token counts.** Codex has begun writing tables such as `rollout_migration_state`, and if that migration lands and the `.jsonl` files stop being written, `loaders/codex_loader.py` returns zero without an error anywhere. The check warns when the session `.jsonl` files hold no entry from the last seven days while `thread_history_1.sqlite` does hold `thread_turns` from that window.
- **`usage doctor` now reconciles its own Claude cost against the official one.** It compares `cost.total_cost_usd` from `usage-status.json` with the figure usage calculates itself and warns when they differ by more than 20% and more than $1. On the machine this was written on they differed by 46.4%, because the price table listed `claude-opus-5` at half its real rate — exactly the kind of drift the offline fallback table is known to hide.

### Fixed
- **The project usage card no longer clips its rows on the WIN95 and Newspaper panels.** A panel measures its own natural height by releasing the whole `height: 100%` chain to `auto`. Both panels write their project card as `flex: 1`, which means a flex basis of zero, and the card's own `overflow: hidden` — the retro window chrome depends on it — suppresses the automatic content-based minimum size that would otherwise hold the card open. The card therefore collapsed to its title bar during the measurement, and the reported height was short by exactly the project rows: 877 pixels for WIN95 and 876 for Newspaper against 923 for the structurally identical Classic. The measurement now pins such stretching children to `flex: 0 0 auto` while it measures and restores them afterwards, so no panel's visual design changes.

### Internal
- **Eight more modules moved out of the repository root.** `quota/` took `burn_rate`, `usage_rate`, `window_keeper`, and `agy_window_keeper`; `usage_common/` took `time_utils`, `usage_logging`, `usage_lang`, and `usage_dir_sweeper`. The shared-utility package is named `usage_common` rather than `common` because the `uvx usage-cli` entry point installs top-level packages into a shared `site-packages`, where `common` is about the most collision-prone name available. No compatibility shims were left behind — every import in the repository was updated in one pass, `pyproject.toml` dropped the eight `py-modules` entries and added the two packages, and `setup_app.py` followed. Behavior is unchanged.

## [0.29.35] - 2026-08-23

### Added
- **Migration is the fourteenth visual theme.** Its dusk sky carries a latitude-and-longitude grid while three V-shaped flocks cross at different speeds, their wings moving as route labels such as `ROUTE. 7` identify the journeys. It follows the Lepidoptera panel's illustrated field-guide approach.

### Changed
- **The README theme galleries are rebuilt from synthetic data and now line up.** All five READMEs listed ten screenshots under a heading that said thirteen — `stained_glass` and `origami` had never been photographed, `catppuccin` only in Chinese. The old images were also hand-captured from a real machine, so they carried actual project names and dollar amounts onto a public page, and predated the Antigravity card entirely. Every shot is now regenerated by `scripts/make_panel_shots.py` from the same synthetic payload the website uses. The galleries place three images per row, so a panel that is shorter than its neighbours pushes the whole grid out of line; the shots are therefore all captured at the tallest panel's height, and `world_cup` — a wide HUD that is genuinely 243 pixels shorter than the rest — sits this gallery out. Twelve images, four even rows. All thirteen are still on the website, where each one is shown alone at its own size. GitHub strips scripts and iframes from Markdown, so the README stays static images.
- **The website now shows all thirteen panels, live, instead of ten screenshots.** The gallery held ten static images; `origami` and `stained_glass` had never been photographed at all, and `catppuccin` only in Chinese — so the page showed ten themes under a heading that said thirteen. It now renders the real panel HTML in a frame with a hand-written demo payload, and the theme list comes from `panels.all_panels()`, so a fourteenth panel appears on the site by running `scripts/make_panel_demo.py` rather than by remembering to take two more screenshots. Picking a language on the site switches the panel too, in all five languages, because the site's existing `applyLang()` forwards to it. The panel is display-only — its Switch Panel and Quit buttons have no native side to answer them on a web page. The old screenshots stay in `docs/`; the READMEs still link to them.
- **Stained Glass now turns like a kaleidoscope.** The existing `sunlightSweep` remains, while layered fragments counter-rotate through `kaleidoscopeTurn` and the light sweep follows through `kaleidoscopeSweep`; its id and name stay the same, so this is a visual upgrade to the existing panel rather than a new theme.

### Internal
- **Seven more modules moved out of the repository root.** `panel_window` and `panel_window_state` joined `panels/`, `critter_frames` joined `menubar/`, and a new `installer/` package took `setup_hook`, `session_hooks`, `statusline_settings`, and `login_item` — the four modules that install usage into the user's system. The root is down to 28 Python files. The package is named `installer` rather than `setup` because the repository root is on `sys.path` and a top-level `setup` package would shadow the bare `import setup` that setuptools and py2app perform during a build — a failure that only surfaces when packaging, never in the test suite. The four modules that resolve the hook scripts by walking up from `__file__` now walk up one extra level, since those scripts stay at the root to run under the system Python.

## [0.29.34] - 2026-08-23

### Changed
- **The menu bar percentages are now bold.** They were drawn at the menu bar's own point size in regular weight, which left them lighter than everything around them — hard to read at a glance over a light wallpaper. Same size, bold weight; the strip grows by about 5 points.
- **The provider marks in the menu bar are now monochrome and follow the menu bar's own appearance.** The color art had to work against whatever wallpaper was behind it, and the Codex mark in particular collapsed into an indistinct blob at menu bar size because its detail came from color rather than shape. The marks are now template images — the system tints them black on a light menu bar and white on a dark one, so they stay legible everywhere, and they match the critters, which have always been drawn this way. They are also 14 to 16 points now.

### Internal
- **The 77 modules that sat loose in the repository root are now grouped into packages.** `menubar/`, `loaders/`, `wintray/`, `discussion/`, `tui/`, and `updates/` absorbed 42 of them; the root is down to 35. Nothing moved that runs outside the virtualenv — the status line hooks are still plain files at the top level, because `usage setup` copies them into the user's home directory to run under the system Python. Behavior is unchanged; only import paths moved.
- **A test now guards the modules that `main.py` loads by name.** Those loads are plain strings, so no search finds them and a moved module leaves the string pointing at nothing while the whole suite still passes and the app fails to launch. The test reads `main.py` and checks every attribute it calls on such a module against that module's actual contents.

## [0.29.33] - 2026-08-22

### Added
- **The Claude Code status line is now verified on Linux.** The hook is stdlib-only and `usage setup` never gated the Claude path on macOS or Windows, so it already worked there — nothing tested it, so it went undocumented. CI now installs the hook against a throwaway `HOME` on Ubuntu and feeds it a real statusLine payload.
- **`uvx usage-cli` runs the terminal interface without installing anything.** The CLI is now published to PyPI as `usage-cli`, so Linux and Windows users can try `usage status --json`, the dashboard, and the reports without downloading the macOS app; uv prepares Python 3.13 on its own. `uv tool install usage-cli` keeps the command around as `usage`. The distribution name is `usage-cli` because `usage` was already taken on PyPI in 2016; both `usage` and `usage-cli` are installed as commands. This path ships the CLI only — the menu bar and system tray apps are unchanged and still come from the release downloads.
- **Antigravity (agy) usage is now attributed to the project you were actually working in.** Every agy entry previously recorded a fixed `"Antigravity"` project name, so the project usage ranking couldn't show which folder the tokens were spent in. Entries now resolve the working directory from the session's recorded shell commands, falling back to `"Antigravity"` only when none is found.

## [0.29.32] - 2026-08-20

### Security
- **The "mask project names" option now applies to the entire shared file.** An exported HTML report previously still carried the unmasked dataset alongside the masked one, so masking hid the names on screen without removing them from the file. The unmasked copy is now dropped from the export. If you shared a masked report from an earlier version, treat those files as unmasked.
- **The donut legend and project-naming insights are covered by the mask as well.** Both previously kept showing real project names; insights now read `Project N`, matching the numbering already used by the project table.
- **Local files are created with owner-only permissions.** Attachments, exported reports and logs under `~/.usage/`, `~/.usage-reports/` and `~/Library/Logs/usage/` were created with permissions that allowed other local accounts on the same machine to read them. New files are now `0600` and their directories `0700`. Attachment import no longer copies the source file's permissions along with the file.
- **The quarantine directory is created with an explicit mode.** Files moved into it already kept owner-only permissions; the directory itself did not.

Upgrading does not change permissions on files already on disk. To tighten existing ones:

```
chmod -R go-rwx ~/.usage ~/.usage-reports ~/Library/Logs/usage
```

### Fixed
- **An oversized line in a JSONL history file no longer exhausts memory.** Lines are read against a 64 MiB ceiling, set from a measured 23 MB real-world maximum, and skipped cleanly when they exceed it. Deeply nested JSON that raises `RecursionError` is treated as an invalid line.

## [0.29.31] - 2026-08-18

### Fixed
- **`usage status` no longer prints floating-point noise in percentages.** Session and weekly percentages were interpolated straight into the string, so a value like 42.30000000000001 could appear instead of 42.3. Both are now formatted to one decimal place.
- **The Windows tray tooltip shows the same numbers as the panel, and no longer omits Antigravity.** It displayed *remaining* percent (100 minus used) while every panel shows *used* percent; the tooltip now matches, and adds its own Antigravity line when that card isn't hidden. The Claude line was also reformatted to match Codex and Antigravity's single-line "Session · Weekly" layout.
- **Windows update notifications no longer show raw Markdown.** The GitHub Release body's `##`, `**`, and `` ` `` markers rendered literally in the update dialog; macOS fixed this in 0.29.28 but the fix never reached Windows. Both platforms now share the same formatter.
- **The public website's mobile navigation and shareable anchors are fixed.** Below 640px the navigation disappeared entirely — a labeled Sections menu now expands in its place. Switching language no longer overwrites a shared anchor like `#install` with `#<lang>`, so links copied before a language switch keep working. Footer text now meets AA contrast, images lazy-load, and tap targets are at least 24px (44px in the main mobile nav).
- **The website's theme count was corrected from 12 to 13** — Catppuccin, shipped in 0.29.23, wasn't being counted — across all five languages.

### Changed
- **The social preview image reflects Windows support and reuses the site's own visuals.** It used to say "macOS Menu Bar App"; the new 1200×630 image pairs the brand and title with an actual panel screenshot (Claude, Codex, Antigravity) in the site's own colors, and dropped from 573KB to 96KB.
- **README status-line screenshots are now recorded animations**, one per language instead of borrowed from English, made legible at README width.
- **Status-line setup is now its own README section** instead of a subsection buried under Windows Support, so macOS users don't skip it, with terminology filled in for both platforms and Traditional Chinese.

## [0.29.30] - 2026-08-15

### Added
- **Cards trace a warning light around their border at 90%.** When a Session or weekly row crosses 90%, a red arc travels around that card's edge once every 2.6 seconds, on the Claude, Codex, and Antigravity cards alike. The Default panel carries it today; other panels are unchanged.
- **Progress tracks now mark the 80% threshold.** A tick sits where the bar turns red, so how much headroom is left reads at a glance instead of only from the percentage text.

### Fixed
- **The rate label now falls back after you stop working.** Burn rate divided by the span between the first and last usage entry, which left idle time out of the denominator — a ten-minute burst followed by a forty-minute break stayed pinned at "Heavy" until those entries aged out of the one-hour window. It now divides by the time elapsed since the first entry, so the rate decays while you are away. Thresholds and the cache-read exclusion are unchanged.

### Changed
- **Numeric readouts line up.** Project token counts, costs, and percentages use tabular figures, so the columns stop shifting as the digits change.
- **Keyboard focus is visible on the Default panel**, and its buttons now animate between hover states instead of snapping. Both respect the system's reduced-motion setting.

## [0.29.29] - 2026-08-15

### Changed
- **usage has a new icon: an ink-brush cat.** The menu bar glyph and the app icon both use it.
- **The Matrix and Cloud Observation panels let their backgrounds through.** Matrix cards are more translucent, so the falling glyphs read as a moving backdrop instead of a barely visible texture. Cloud Observation's sky is deeper and its cards are lighter, so the drifting clouds pass behind the quota rows rather than washing the whole panel white.

### Fixed
- **Origami panel reset times are readable again.** The reset line sat on the dark blue folded corner in the same blue as the paper, leaving almost no contrast. It now uses a darker weight with a faint halo, so it reads on any part of the fold — and the second row on the Claude card is no longer clipped by the card's bottom edge.
- **Update notifications no longer show raw Markdown.** Release notes rendered in the update dialog kept their `**` and `` ` `` markers.

## [0.29.28] - 2026-08-14

### Added
- **`usage status` prints your quota for other tools to read.** Until now the only way to get quota out of usage was to import its internals from Python. `usage status` gives a one-line summary, `usage status --json` gives a versioned JSON payload, and both read the same local files as the menu bar — no network call. The [development docs](docs/DEVELOPMENT.md) include ready-made Starship and tmux snippets.
- **Releases now ship build provenance and an SBOM.** Every macOS and Windows artifact carries a signed SLSA build-provenance attestation, verifiable with `gh attestation verify <file> --repo aqua5230/usage`, and the macOS release includes a CycloneDX software bill of materials listing every bundled dependency.

### Changed
- **The offline price table now says how old it is.** When the upstream price list can't be reached, usage falls back to a built-in table; that table now records the date it was last checked against upstream and logs a warning when it is used, so a silently outdated price can be spotted instead of quietly skewing your cost totals.

### Fixed
- **Installing usage as a Python package no longer leaves modules behind.** The packaging allowlist covered 39 of the 74 top-level modules, so an installed copy crashed with `ModuleNotFoundError`. The list is complete now and a test keeps it that way.

## [0.29.27] - 2026-08-13

### Added
- **Windows now keeps usage current when Claude Code or Codex files change.** A native file watcher refreshes the tray percentage, panel, quota notifications, and Window Keeper shortly after the underlying files change instead of leaving them up to five minutes behind; overlapping refresh requests are merged and run once more when the current refresh finishes, so clicking Refresh Now or opening the panel no longer loses the request during a background refresh.
- **Windows now runs the same daily quota-waste check, service-outage banner, and automatic update check as macOS.** The daily diagnosis snapshot is scheduled after the tray starts, the panel receives Claude and Codex service status, and background update checks respect the existing daily cache, dismissal cooldown, and skipped-version choice; manual checks still run immediately.
- **Windows quota alerts can stay in Action Center and open the panel.** Notifications now use an interactive Windows toast with an action button; if Windows' toast support is unavailable, usage falls back to the previous tray balloon without interrupting refreshes.
- **Windows supports the Antigravity status line.** Turning on the existing status-line switch now installs and maintains Antigravity's quota display on Windows too, including the packaged executable.
- **Windows shows remaining quota on the panel's taskbar button.** Its progress bar uses the same severity colors as the tray icon and disappears when the panel is closed, so the tray app does not gain an unwanted extra taskbar entry.
- **Windows builds now have usage's paw icon and stay sharp on high-DPI displays.** The executable carries the app icon instead of PyInstaller's default, and Per-Monitor-v2 DPI awareness prevents Windows from bitmap-stretching the panel on high-resolution or mixed-scale monitors.

### Changed
- **Windows moved everyday controls into the panel menu and leaves the tray menu for recovery.** Right-clicking the tray icon now exposes Reset Panel Position and Quit, while panel switching, refresh, launch at login, notification settings, update checks, and the other controls are available from the panel's own menu; both surfaces are generated from the same menu definition so they no longer drift apart.

### Fixed
- **Windows places and resizes the panel correctly on scaled and multi-monitor setups.** Positioning now consistently uses the logical coordinates expected by WebView2 and sends all geometry changes through its UI thread, avoiding a panel on the wrong display, beyond a screen edge, or changed from the wrong thread.
- **Antigravity status-line setup on Windows no longer silently installs a command that cannot run.** It selects an unquoted, Windows-safe Python path for `cmd.exe`, rejects unsupported paths with a clear action to take, and handles special path characters safely; macOS's Claude and Antigravity command paths are unchanged.
- **Usage forecasts no longer overreact to one sudden token jump.** On macOS and Windows, the forecast now weights each recent interval by its duration, so a short polling interval containing one large Claude update no longer predicts that quota will run out implausibly soon.
- **Claude and Codex outage banners now recover and suppress alerts correctly on macOS and Windows.** Codex API status is read from the complete component list instead of a truncated summary, and alert suppression again fetches incident state only when an affected component needs it; this restores a regression for Claude and makes Codex's previously ineffective suppression work for the first time.

## [0.29.26] - 2026-08-12

### Changed
- **Codex's status line now shows the Git branch and the session's token count.** The segment set usage writes into `~/.codex/config.toml` grew from five entries to seven, adding `git-branch` and `used-tokens`, so a session reads `usage · main · 5h 39% left · weekly 50% left · Context 95% left · 12.3K used · gpt-5.6-sol high`. Codex's status line accepts only its own built-in segments — there is no command hook like Claude Code's, which is why the wording, the colors and the ` · ` separator are Codex's own and why a progress bar or a reset countdown cannot be rendered on that side. The `5h` segment is omitted until Codex holds a rate-limit snapshot that actually contains a five-hour window.

### Fixed
- **Upgrading the segments no longer files usage's own older set as your original status line.** `_setup_codex()` backed up whatever it found before overwriting, which was correct for a status line you configured yourself but wrong for one an earlier version of usage installed: changing the segment set would have written the previous usage-installed list into `~/.codex/usage-backup.json`, and a later removal would have "restored" that instead of your real configuration — silently overwriting the only copy of it. Segment sets that usage has shipped are now recognized as its own and upgraded in place, leaving any existing backup untouched.
- **Removing the Codex status line works on installs still holding an older segment set.** The removal path required an exact match against the current segments, so anyone who had not re-run setup was told the status line was not usage's and nothing happened. Every set usage has shipped is now accepted; the restore sequence itself is unchanged, including writing the recovered configuration before deleting the backup.
- **The new segments apply without pressing anything.** Startup self-healing upgrades a status line that still holds a set from an earlier version of usage. It only ever matches those sets — a status line you configured yourself, and one already on the current set, are both left alone.
- **Tests can no longer reach the real `~/.codex/config.toml`.** The self-healing path above reads that file, and no test overrode the path constant, so a full test run on a developer's machine rewrote their own Codex configuration and made an unrelated assertion about the self-heal log depend on the state of that machine. An autouse fixture now points the Codex configuration and both backup paths at a temporary directory, matching how the log directory is already isolated.

## [0.29.25] - 2026-08-11

### Added
- **The status line switch now covers the Antigravity CLI too.** The panel's single switch has always installed Claude Code's status line; it now mirrors the same quota display onto Antigravity when its CLI is installed. The hook is copied to `~/.gemini/antigravity-cli/` and runs under macOS's built-in `/usr/bin/python3`, so it stays stdlib-only and independent of the app's virtual environment. A status line you configured yourself is backed up to a sidecar file first and restored when the switch is turned off; the deployed script is deliberately left behind, because deleting it races with any CLI that is starting and would leave that session showing a status line error for its whole lifetime. A machine without the Antigravity CLI is untouched — no directory and no file is created, and the switch keeps working for Claude Code exactly as before.
- **Startup self-healing keeps the Antigravity status line current.** Installing it only on the switch's rising edge would have hidden the feature from everyone whose switch was already on, and would have frozen the deployed script at whatever version first installed it. Self-heal now reinstalls it when it is missing and re-copies it when its bytes differ from the bundled source, both gated on the switch being on — so turning the switch off keeps it off. The Antigravity branch is isolated from the rest of self-heal and only records a log entry when the install actually succeeds.

### Fixed
- **A short burst no longer classifies you as a heavy user.** Burn-rate classification divided tokens by an elapsed span as small as one minute, so a single message's cache-creation tokens could produce a rate high enough for Heavy on their own. The minimum span is now five minutes, matching the forecast floor `burn_rate.py` already used.
- **`pip` and `uv` installs ship the Antigravity hook.** `usage_statusline_agy` was missing from `py-modules`, so a non-bundle install could not resolve the script and the switch silently did nothing for Antigravity.
- **Non-macOS platforms no longer touch Antigravity's settings.** The Windows tray shares the same toggle, and `~/.gemini/antigravity-cli/settings.json` expands there too, so a Windows user with the CLI would have had `/usr/bin/python3` written into their configuration. The sync is now a no-op off macOS.

### Changed
- The menu's two toggles are grouped together without the separator that used to sit between them; both are plain on/off switches, so the divider implied a distinction that does not exist.

## [0.29.24] - 2026-08-11

### Added
- **A Catppuccin panel theme.** Same blueprint layout (drafting grid, ruler-tick progress bars, drafting-paper corner marks) recolored with the official [Catppuccin](https://github.com/catppuccin/catppuccin) palette — Latte, Frappé, Macchiato, and Mocha, switchable from four swatches at the bottom of the panel. The choice is saved to preferences (not `localStorage`, which WebKit blocks under the panel's null-origin load) and applies on both macOS and the Windows tray.

## [0.29.23] - 2026-08-10

### Added
- **Two new panel themes: Stained Glass and Origami.** Stained Glass renders the quota cards behind irregular polygon color fields with leaded dividers and a slow light sweep; Origami folds the same layout into monochrome triangle facets that unfold once on load instead of looping like the other panels. Both are available on macOS and in the Windows tray, reuse Classic's measured panel height since their DOM structure is identical, and are picked from "Switch Panel". A regression test now asserts the Windows panel list and height table stay in sync with the macOS panel registry — nothing previously caught a new panel being added to one and not the other.
- **The contribution heatmap has a snake easter egg.** Triple-click the heatmap title within 1.5 seconds and a snake eats its way across the grid along a serpentine path, then the grid restores itself automatically. The path starts at the first week with data so an all-empty year doesn't spin uselessly, it's skipped when `prefers-reduced-motion` is set, and it's stopped and reset before any HTML/CSV/PNG export so an export can never catch the grid mid-bite.

### Fixed
- **Eight panels were silently missing the Codex stale/quota/history warnings, and five had no Install Hook button.** Extracting nine panels to a shared `panel_core.js` (see Changed) surfaced how far the independently-copied logic had drifted — averaging 200+ lines apiece — and with the drift came real feature gaps nobody had audited for: depending on which panel happened to be open, a card that should show a Codex staleness banner, a quota bar, or a history-load error sometimes just didn't. Win95's stale-state clearing also had a small bug. All nine now go through the same binding logic, so a gap in one is a gap in none.

### Changed
- **Nine card panels now share one core script instead of nine divergent copies.** `classic`, `matrix`, `win95`, `newspaper`, `cloud_observation`, `aquarium`, `prism_arcade`, `black_hole`, and `lepidoptera` all inject the same `panel_core.js` through the existing placeholder mechanism; only the genuinely panel-specific pieces stay behind — progress-bar material, project-row layout, the theme-switch button treatment, and decorative animation. A regression test now blocks a future panel from being built by copy-pasting the whole script again.
- **The public website picked up nine polish passes** — spotlight cursor tracking, scroll-triggered fade-ins, spring-eased hover states, and full keyboard navigation among them — drawn from patterns in Framer Motion, GSAP, Aceternity, Radix, and Magic UI and reimplemented in plain CSS/vanilla JS so nothing new was added as a dependency.

### Docs
- World Cup 2026's panel description no longer claims the Antigravity card and drag-to-reorder exist there — it's the one panel without either. The theme gallery gained screenshots for Classic, Cloud Observation, Prism Arcade, and Lepidoptera; every README got a quick-jump section list; and DEVELOPMENT's panel-card description now mentions Antigravity. The website nav also swapped its emoji brand mark for a hand-drawn SVG paw print, added the official GitHub icon next to the repository link, corrected wording in the five-language resume explainer (the CLI does keep a record — it just doesn't reattach automatically), and dropped four outdated feature cards along with their translation keys.

## [0.29.22] - 2026-08-10

### Fixed
- **Codex data was unreadable for anyone with a custom `CODEX_HOME`.** Every path into Codex's local data (`codex_loader.py`, `adapters/codex.py`, `session_hooks.py`, `setup_hook.py`, `fsevents_watch.py`, `menubar_state.py`, `analyzer/subscription.py`) was hardcoded to `~/.codex/...`, so anyone who set the `CODEX_HOME` environment variable — multiple accounts, containerized setups — got an empty Codex section with no explanation. All of them now resolve through a single `codex_paths.codex_home()` helper that honors `CODEX_HOME` and falls back to `~/.codex/` when it's unset.

## [0.29.21] - 2026-08-09

### Fixed
- **Windows quota panels opened taller than their content.** `wintray.py`'s `PANEL_HEIGHTS` still held the numbers from before 64a7c0b recalibrated the Mac panel heights; that commit missed the Windows fallback table, so eight panels rendered 17–24pt too tall for the brief window before the WebView reports its real content height. The numbers now match, with a comment recording where they come from so the next recalibration doesn't miss this table too.
- **Adding a new quota card silently reset everyone's saved card order.** `_valid_quota_card_order()` required the saved order's length to match the current default list exactly, so a newly added card (a fourth quota source, say) made every existing saved order look invalid and quietly fall back to default. It now only rejects duplicate or unknown ids; an order that's missing a newer card gets that card appended instead of the whole preference being discarded.

### Changed
- **The CLI status line moved to a cooler color palette.** The project name, branch, and metric labels shifted from the original green/blue/magenta mix to a teal-and-blue variant; usage-percentage colors by severity are unchanged.

## [0.29.20] - 2026-08-08

### Fixed
- **Saving a setting turned a symlinked config file into a regular one.** Every settings write goes through `_atomic_write_text()`, which writes a temporary file and then `os.replace()`s it over the target — the standard way to make sure a crash mid-write cannot leave half a file behind. `os.replace()` does not follow symlinks, though, so for anyone who manages `~/.claude/settings.json` or `~/.codex/config.toml` from a dotfiles repository, the symlink was silently replaced by a plain file: the repository copy stopped receiving updates, nothing warned, and the divergence only showed up the next time those dotfiles were deployed somewhere else. The target is now resolved to its real path before the replace, and the temporary file is created next to that real path rather than next to the link — putting it beside the link would move the rename across filesystems, which fails outright with `Invalid cross-device link` and would have traded one silent breakage for a louder one. The atomic write itself is unchanged. `statusline_settings.py` had grown its own copy of this sequence and now calls the shared helper, so `settings.json`, `config.toml` and `hooks.json` are all covered by one implementation.
- **The self-heal log could discard settings Claude Code had just written.** `_append_self_heal_log()` reads `settings.json`, appends an entry and writes the whole file back. Claude Code writes the same file, and anything it stored between that read and that write — a newly granted `permissions.allow` entry, for instance — was overwritten by the older copy still held in memory. The window is milliseconds wide, which is exactly why it would have been diagnosed as a mystery rather than as a race. The read-modify-write is now held under a `flock`, reusing the lock helper the status line already uses. It takes its own `usage-settings.lock` rather than sharing the status line's `usage-status.lock`: that one guards a different file written on every message, and sharing it would serialise two unrelated things for no benefit.
- **A short secret redacted every occurrence of its characters.** `_redact_environment_values()` masks sensitive environment values out of transcripts by substring replacement. Nothing bounded how short a value could be, so an environment variable matching the sensitive-name pattern whose value happened to be `1` turned every `1` in the message into `[REDACTED]` — timestamps, token counts, error codes. Values shorter than eight characters are now skipped; a secret that short is not one worth protecting, and treating it as one destroys the surrounding text.

### Security
- **The vendored instate CLI was bundled and executed without being verified.** `scripts/build_app.sh` downloads the binary from a release when the local `instate` project is not present, then packages it into the `.app` as-is. There was nothing to detect a substituted or corrupted download. The build now pins the expected SHA-256 in `scripts/instate-cli.sha256` and refuses to continue when the downloaded binary does not match, deleting it rather than leaving a suspect file behind for the next run to reuse. The fingerprint is committed to this repository rather than published beside the release asset on purpose: a checksum stored next to the binary can be rewritten by whoever rewrites the binary, which verifies nothing. A download that fails outright still logs a warning and continues — that is a missing panel, not a compromised one.

### Changed
- **Three passages of duplicated code were extracted.** The sharded disk caches for Claude and Codex history held sixty-three identical lines, and `codex_disk_cache.py` reached across to import `history_disk_cache.py`'s private serialisers and re-export them under its own `__all__` — a detour that made the real owner of that code impossible to see. Serialisation, shard paths and index, stale-cache removal and the payload read/write now live in `disk_cache_common.py`. The disk-cache lifecycle shared verbatim by all three loaders — the one-time seed check, the throttled flush and the best-effort flush on termination — moved to `disk_cache_lifecycle.py`. The loaders themselves are still three separate modules and stay that way; they parse three unrelated formats, and only the cache plumbing around them was ever the same. In `session_hooks.py`, three pairs of `_is_X_entry`/`_strip_X_hooks` differing only in a marker constant were parameterised, with the six original names kept as thin wrappers. `agy_disk_cache.py` was deliberately left out: it is a single JSON file with no sharding, and forcing it into the shared shape would have meant changing its behaviour to fit. Net 218 lines removed, with no behavioural change.
- **Dead constants, two unused functions and thirteen orphaned translation keys were removed.** The keys came from renames and from the AI-updates feature moving to its own repository. Finding them took more care than the count suggests: a plain text search over the source reported 159 orphans, of which 146 were false. Keys are frequently assembled at runtime rather than written out — `discussion.html` builds `discussion_status_round1_running` by lowercasing a `SessionStatus` value, and `ui/html_report.py` prepends `report_` to every key it looks up, so four live `report_wrapped_beast_*` entries appear nowhere in the source under their full names. `agy_loader.recent_input_output_tokens()` looks equally dead from inside this repository and was kept: its only caller is a script outside it.

## [0.29.19] - 2026-08-06

### Fixed
- **The app told Homebrew users to run a command that cannot work.** With no status file on disk, the popover footer said `Run python3 main.py --setup and open Claude Code once` — an instruction written for people who cloned the repo. Someone who installed the cask has no repo, so the natural next move is to look inside the bundle, and `main.py` really is in there: py2app copies it to `Contents/Resources/`. Running that copy with the system `python3` dies on `ImportError: cannot import name 'packaged_resource_path' from 'i18n'`, which points at the wrong thing entirely. The modules `main.py` imports are compiled into `lib/python313.zip`, and only the bundle's own interpreter has that on `sys.path`; with the real `i18n.py` unreachable, an unrelated PyPI package also named `i18n` in the user's site-packages answers the import instead. Both footer messages now name the "Set Up Status Line" button, which does the same job in one click and exists in every install regardless of how it was obtained. The bundled `main.py` additionally exits with an explanation when it is started without py2app's `RESOURCEPATH`, so the dead end says what it is instead of raising. (#92, reported by @kyang-06)

## [0.29.18] - 2026-08-06

### Fixed
- **The panel window oscillated between two heights.** Opening it snapped the window once, and it kept flicking back and forth afterwards. A panel's height has two sources: `popover_dimensions()` estimates it in Python from a registered base plus per-card adjustments, and the page measures itself for real once it has been laid out and reports the number back. The measurement is meant to win — it is saved to `NSUserDefaults` and read back by `resolve_panel_size()` on the next pass. It never was. `NSUserDefaults.objectForKey_()` hands PyObjC an Objective-C `__NSDictionaryI`, and `isinstance(value, dict)` on that is `False`, so the guard rejected the saved `{classic: 974}` every single time and fell back to the 1004 estimate. The write path had the same guard and therefore discarded every other panel's saved height whenever one was stored. What made this hard to see is that saving worked while loading did not: `defaults read com.lollapalooza.usage` showed the correct 974 sitting on disk the whole time, so the data looked healthy from the outside. The 30-point gap between the two values happens to equal `status_wrap_extra_height`, which is a coincidence worth ignoring — the estimate being wrong is not what caused the loop; the measurement being rejected is. Both guards now accept `collections.abc.Mapping`. The estimate is still used, but only for panels that can never report a measurement — `ErrorPanelView` has no JavaScript bridge, so waiting for one would leave it at the wrong size forever. The regression test substitutes a `MappingProxyType`, which like `NSDictionary` is a `Mapping` that is not a `dict`; a test double built from a plain `dict` passes whether or not the bug is present.
- **The Japanese and Korean locales shipped sixty-three blank labels each.** Flagged one version earlier and fixed here. Both locales carried all 489 keys, so `test_every_language_has_the_same_keys` compared key sets, found them identical, and passed — while `loading`, `no_data`, `session_title`, `col_time` and `model_breakdown` rendered as empty space for anyone running the app in either language. A present-but-empty value is invisible to a parity check by construction, which is the same blind spot that let fifty-two Simplified Chinese strings sit in the Traditional Chinese locale until last version. Two assertions now close it: no translated value may be blank, and every value's `{placeholder}` set must match English exactly. The second guards a failure the first cannot see — a translation that drops or renames a placeholder does not look wrong in the file, it raises at `format` time in front of the user. Rich markup (`[dim]`), format specs (`{m:02d}`) and command names were left in English.

## [0.29.17] - 2026-08-06

### Fixed
- **The offline price table overcharged Opus 4.6 and 4.7 threefold, and valued Opus 5 at nothing.** `_fallback_pricing()` is what the cost estimate falls back on when the LiteLLM table cannot be downloaded or its cache has expired. It is written by hand and nothing ever reconciled it against the live table, so it drifted in silence: `claude-opus-4-6` and `claude-opus-4-7` still carried the Opus 4.1-era $15/$75 per Mtok long after Anthropic dropped Opus to $5/$25, `claude-haiku-4-5-20251001` was twenty percent low, and `claude-opus-5` was missing outright — and a missing key makes `calculate_cost()` return `0.0`, so Opus 5 usage was reported as costing nothing. The corrected figures come from reconciling against the cached LiteLLM table rather than from the changelog: Claude Code 2.1.219 announced Opus 5 at `$10/$50 per Mtok`, but that is the fast-mode price, not the standard one. What makes this class of bug worth naming is when it surfaces — only offline, which is exactly the moment nobody thinks to doubt the number on screen.
- **Fifty-two keys in the Traditional Chinese locale contained Simplified Chinese.** The TUI and report strings had been copied across from `zh-CN` without conversion, so a Traditional Chinese user opening the TUI read `检测到`, `时间`, `来源`, `项目` and `消息`. A hand-written list of Simplified characters found only some of them — it missed `来` and `项` — so every value was instead run through OpenCC's `s2twp` and the differences reviewed one by one. Nine of those differences were the converter overreaching on text that was already correct (`發送`→`傳送`, `吹回`→`吹迴`, `連接詞`→`連線詞`) and were left alone. The golden HTML snapshot was patched for the two strings that actually changed rather than regenerated, because regenerating it would also replace the frozen timestamp and version the test asserts on. The same region of `ja` and `ko` holds sixty-three empty strings each; those are missing translations rather than wrong ones and are left for a separate change.

### Changed
- **`_refresh_in_background` moved into `menubar_refresh.py`.** At 203 lines it was the largest method in `menubar.py`, which had four lines left under its ceiling — and a ceiling exists on that file precisely because it has been split apart and grown back twice. Only three lines of the method touch PyObjC, the three `performSelectorOnMainThread` calls, and those stay behind along with every selector: an AppDelegate method is bound by name, so relocating one breaks the binding. What moved is the data work between them, split into `load_sources()` and `build_result()`, with the app passed in behind a `typing.Protocol` so the new module imports no PyObjC at all — the same rule that keeps `menubar_state.py` clean. `menubar.py` goes from 2116 lines to 1934 and the ceiling was lowered to match rather than raised, since raising it to get CI green would dismantle the only thing stopping the file from growing back a third time. Behaviour is unchanged, and that was verified rather than assumed: the six `refresh_timing` stages, the fifteen state assignments on the degraded path, and the `submitted`/`finally` guard that keeps a failed refresh from wedging the app were each compared line by line against the original.

## [0.29.16] - 2026-08-02

### Added
- **The file log is bounded and rotates.** The only log on disk was whatever launchd redirected into `~/Library/Logs/usage/usage.log`, and a redirect has no size limit — for a menu bar app that stays open for months, that file only ever grows. Python now owns a log of its own beside it, capped at 2 MB with three archives kept. Building the handler is best-effort: if the directory cannot be created the app keeps its console output and starts normally, because a logging subsystem must never be the thing that stops the program from running. macOS keeps the `~/Library/Logs/usage/` convention; every other platform writes under `~/.usage/logs/` next to the disk caches, since `~/Library/Logs` means nothing on Windows and `_setup_logging()` runs before the platform branch.
- **`USAGE_DEBUG` selects subsystems instead of switching everything on.** It was a boolean, so diagnosing one loader meant turning on all forty-odd debug sites and reading the result through the noise. It now takes a comma-separated list — `USAGE_DEBUG=codex_loader,pricing` raises only those two. Prefix matching comes free from Python's logger hierarchy rather than a hand-written comparison: setting `a.b` covers `a.b.c` because that is how logger inheritance already works. `1`, `all` and `*` keep the previous global behaviour.
- **`--doctor --json` emits the report as data with stable codes.** The report was a block of text, so a user could only screenshot it and the reader had to scan by eye — nothing could compare two reports or decide programmatically which check failed. Each check now carries a fixed code (`hook_state`, `codex_sessions`, …) and one of three states, the process exits non-zero when any check is in error, and the human-readable output is unchanged to the character. Ambiguous cases resolve to `warn` rather than `error`: a false alarm that fails a health check costs more than a missed warning.

### Fixed
- **The test suite wrote into the developer's real log file.** `tests/test_main.py` exercises `main()`, whose first action is `_setup_logging()` — so the run attached a rotating file handler pointed at the actual `~/Library/Logs/usage/usage-app.log`, and every warning logged by every later test landed in it. One full run deposited 8 KB containing pytest's temporary directory paths, which is worse than noise: it makes the log untrustworthy the day someone reads it for a real diagnosis. An autouse fixture now redirects the log directory to `tmp_path`, matching the existing rule for `cache_quarantine.QUARANTINE_DIR`. Curiously the same class of bug was fixed one version earlier in the Windows tray tests.

### Changed
- **`switchPanel_` builds its items through a helper.** A dozen menu entries each repeated the same five to seven lines — allocate the item, set the target, set the state, set the tooltip, add it — and `menubar.py` had two lines left under its ceiling. `menubar_menu.build_menu_item()` absorbs that shape. It lives in a new module rather than in `menubar_state.py`, which stays free of PyObjC. `switchPanel_` itself does not move: an AppDelegate method is bound by selector, and relocating one breaks the binding. The saving is smaller than it looks — 24 lines, not the 80 the line count suggested, because keyword arguments wrap across lines and give much of it back. The gain is the removed repetition, not the arithmetic. Moving the helper out also broke a test that patched `NSMenuItem` on the `menubar` module only; the fix was to patch the helper module too, never to add module-level indirection so the old patch keeps reaching.

## [0.29.15] - 2026-08-02

### Fixed
- **Token estimates no longer undercount CJK text by a factor of four.** Six places in the waste diagnosis converted characters to tokens with `chars // 4`, which is the ASCII ratio. A CJK character is roughly one token, not a quarter of one, so every figure the diagnosis reported for a Chinese, Japanese or Korean file — wasted tokens and the cost derived from them — came out at a quarter of the truth. This project reads its own `i18n.json`, `CLAUDE.md` and `README.zh-TW.md` often enough to hit this on itself. The estimate now counts CJK codepoints as one token each and everything else at four characters per token. No tokenizer dependency was added: this is an offline tool, and pulling in a model-specific tokenizer to chase rounding-level accuracy is not a trade worth making.
- **A corrupt disk cache is preserved instead of being deleted outright.** All three caches — Antigravity, Codex and history — dealt with an unreadable file by removing it and recomputing. That is the right recovery, but it also destroys the only evidence of what went wrong, so a later report of "my numbers look off" has nothing left to inspect. A damaged file is now moved to `~/.usage/quarantine/` first, named with a millisecond timestamp so a second failure cannot overwrite the first, capped at ten files and 5 MB each. A stale `schema_version` is *not* quarantined: that is an ordinary upgrade, and with 32 shards per cache one version bump would flush the whole budget and push the real evidence out. The quarantine helper swallows every error it can hit — it is a side service and must never take the caller down with it.
- **`--doctor` no longer reports a missing file that the current mode does not use.** The report listed fourteen checks as one flat list, so `forwarder script: [missing]` read as a fault even when the installed mode never needs that script. It is now grouped into `[core]`, `[hook]` and `[optional]`, and the forwarder line says `[not needed in <state> mode]` when that is the case. None of the check logic changed.
- **Two Windows tray tests wrote into the real `~/.claude/usage-preferences.json`.** Both call `switch_panel()`, which persists through `_save_active_panel_id()`, and neither patched `prefs.PREFERENCES_FILE` — so running the suite silently changed the developer's own active panel.

### Changed
- **The documentation parity check covers Simplified Chinese, Japanese and Korean.** `check_doc_parity.py` only compared English against Traditional Chinese, leaving the other three README translations unwatched; `CLAUDE.md` had to carry a note to sync them by hand. Each translation is now compared on its own and the failure message names the file that drifted. The comparison is still a count of `##` headings rather than their text — matching text would force translators to mirror English headings word for word, which is what makes translated docs read badly.
- **`scripts/install_local.sh` replaces the hand-typed steps for installing a build locally.** Releasing does not touch `/Applications`: the tag drives CI, and the local copy keeps running whatever was already there. That last step lived only in a checklist, and the menu bar once ran a stale build for six versions before anyone noticed. The script checks the build exists, prints both versions, waits for the running app to exit, swaps it, and verifies the installed version matches.

## [0.29.14] - 2026-08-02

### Fixed
- **The panel no longer creeps downward every time you open and close it.** Dragging it into place used to hold for one cycle at most: each reopen landed it a little lower than the last. Two anchors disagreed. The saved position was the window's bottom-left corner, but `setContentSizeKeepingTopLeft_` — added in 0.29.9 precisely so the panel would not appear to jump while resizing — holds the *top* edge. To hold that edge it calls `setFrameOrigin_`, and macOS posts `NSWindowDidMoveNotification` for a programmatic move just as it does for a drag, so `windowDidMove_` recorded a resize as though the user had dragged the window. Every open re-measured the content height, the bottom-left corner dropped by the difference, and that drop was saved as the new position. The anchor is now the top edge on both sides, so resizing cannot change the stored value. Positions saved by earlier versions are read through a migration path and are not reset.
- **Opening the panel no longer starts short and then stretches.** Two height systems were computing the same number and disagreeing: `popover_dimensions` estimates from a panel's base height by arithmetic (subtract a card when Claude or Codex is hidden, subtract a row when Codex has no data, add for a wrapped status line or an install button), while the script in `panels/dynamic_height.py` measures the rendered content and reports it back. The window opened at the estimate and jumped to the measurement. The gap was widest with cards hidden, where the most terms are subtracted. The measured height is now remembered per panel and used on open, leaving the estimate as a fallback for a panel that has never been measured. The arithmetic constants were deliberately left alone — tuning them is whack-a-mole, since every new UI element needs another adjustment. The panel still adjusts once when the content genuinely changes size.
- **A state file corrupted into non-UTF-8 bytes no longer raises instead of degrading.** `_load_preferences`, `_load_ping_state` and `_load_last_ping` each catch `OSError` and `json.JSONDecodeError` around a `read_text(encoding="utf-8")` — but a file containing invalid UTF-8 raises `UnicodeDecodeError`, which is a sibling of `JSONDecodeError` under `ValueError`, not a subclass of it. All three are contracted to fall back quietly when their file is unusable, and a half-written or damaged file broke that contract by propagating the exception.

### Changed
- **The macOS notification bridge moved out of `menubar.py` into `menubar_notify.py`.** The six module-level functions that talk to `UNUserNotificationCenter` had no reason to live in a 2230-line file. They were not folded into `usage_notifications.py`, which stays free of PyObjC so its decision logic remains testable without the ObjC runtime — these functions call `objc.registerMetaDataForSelector`. The update-dismissal cooldown joined `update_gate.py`, where the other update-timing constants already were. `menubar.py` is down to 2139 lines and its ceiling followed.
- **`jsonl_utils` and `time_utils` gained direct unit tests.** Both are shared by several loaders and had only incidental coverage through the modules above them. The JSONL reader's tolerance for blank lines, malformed rows and non-object values is now pinned, including the deliberate choice to raise on invalid UTF-8 when no `errors` argument is given — that decision belongs to the caller.

## [0.29.13] - 2026-08-02

### Fixed
- **Removing the Codex status line no longer deletes one that `usage` never installed.** `_unsetup_codex()` only checked whether a `tui.status_line` existed at all, not whether it was ours. Anyone who had configured their own status line and then ran the removal lost it. Worse, a corrupt backup file made the restore path overwrite the config with an empty list and then delete the only backup, losing both at once. Removal now acts only when the status line matches `CODEX_STATUS_LINE` exactly, and an unreadable or wrong-typed backup leaves both the config and the backup untouched.
- **A corrupt `~/.codex/hooks.json` is no longer treated as an empty one.** `_load_codex_hooks()` returned `{}` for "file missing" and "file exists but won't parse" alike; terse mode then rebuilt from that empty dict and wrote it back, permanently erasing every Codex hook the user had, with no backup and no message. Codex writing that file while `usage` reads it is enough to trigger this. The unreadable case now aborts before anything is copied or written, so a failed run can no longer leave a half-installed state either.

## [0.29.12] - 2026-08-02

### Added
- **The AI Talent Market gained 25 engineering roles across seven new packs.** Frontend, backend, cloud ops, quality, AI, code maintenance and app development — React and Next.js specialists, API designers, SQL and Python pros, cloud architects, Docker and DevOps engineers, Swift and Electron experts, refactoring and dependency specialists, prompt engineers, and more. Every role ships the full zh-TW/zh-CN/en/ja/ko persona set. Two existing packs also absorbed a role each: SEO into marketing, payment integration into ecommerce.

### Changed
- **Hiring a role is now one click instead of two.** A role card used to show "Install", and only after that did it turn into "Launch" — but installing is an implementation detail (writing one `.md` file into `~/.claude/agents/`) that no one needed to see. Every card now shows "Launch" directly; if the role isn't installed yet, it gets installed first and then starts. A failed install stops there and reports the error rather than opening an empty terminal. The "Restore" button for hand-edited roles is unchanged.

## [0.29.11] - 2026-08-01

### Added
- **The report and the terminal's session list now show what each conversation was about.** Claude Code names every conversation and writes that name into its transcript. `usage` had been parsing those names all along and carrying them into the report payload, where the renderer ignored them — the snapshot fixture still read `"Ignore in current renderer"`. The HTML report gained a "What you worked on" section under the contribution heatmap, and the TUI's recent-session table gained a column, so three rows from the same project are no longer indistinguishable. Titles carry `data-mask`, so the existing project-name masking covers them before a report is shared. Sessions without a title stay blank rather than falling back to the project name, which would read as a title that isn't one.

### Fixed
- **A rate-limited Antigravity quota probe now waits as long as the server asked, instead of retrying every five minutes.** That probe is the only external API call in the project. It and the token refresh both folded `HTTPError` into the same `except` clause as connection failures, so a 429 reached the caller as a bare `None` — the status code and the `Retry-After` header were discarded together, and the next cache expiry sent another request at a server that had already said to wait. Each now catches `HTTPError` separately, reads `Retry-After` in either the seconds or the HTTP-date form, and holds off until it elapses. A missing or unparseable header falls back to sixty seconds, and the delay is capped at an hour so an oversized value cannot strand the card.
- **The last minute before a quota resets no longer reads "0m".** Under sixty seconds the countdown's minute arithmetic rounds to zero, and the already-expired case printed the same string, so one line meant both "forty seconds left" and "the window has already turned". The card now reads "Reset imminent", in all five languages. The fix sits at the call site rather than in the shared duration formatter, which also renders the "will run out in" half of the burn warning — changing it there would have produced "will run out in reset imminent".

## [0.29.10] - 2026-07-31

### Changed
- **Nothing changes on screen in this release — it is housekeeping on the menu bar code.** `menubar.py` had reached 2485 lines, creeping past 2000 for the third time after being split apart twice. The icon and alert helpers moved into a new `menubar_chrome.py`, and the state constructors joined `menubar_state.py`, taking the file down to 2230. Only module-level functions moved: PyObjC binds `AppDelegate` methods by selector name, so relocating one would silently stop the matching control from working. `_popover_size` was split rather than moved, because it ends in `NSMakeSize` and `menubar_state.py` has to stay importable without the ObjC runtime for its projections to be unit-testable — the arithmetic moved as `popover_dimensions()` and a three-line shell stayed behind.
- **The growth policy behind that cleanup is now enforced by CI rather than by discipline.** `scripts/check_file_size.py` fails the build when a guarded file passes its ceiling. The rule had been written in CLAUDE.md all along; nothing checked it, and the file grew back twice. Lower a ceiling when a cut lands, never raise it to go green.
- **CLAUDE.md's module map lists only modules with a gotcha.** Half its rows restated what opening the file would tell you, and three separate rows repeated the same stdlib-only constraint. It went from 24 rows to 12.

## [0.29.9] - 2026-07-29

### Changed
- **The panel can now be placed anywhere on screen**: it was an `NSPopover`, which AppKit anchors to the status item and dismisses the moment focus moves elsewhere, so where it sat was never yours to choose. It is now a borderless floating panel: drag it from any empty spot, and it reopens where you left it. It stays put when another app takes focus — a second click on the menu bar icon, or Escape, closes it. Rounded corners and the drop shadow came free with the popover and are now drawn by the window itself. Dragging travels over the existing JS bridge: an injected script reports a mousedown that landed outside any interactive or scrollable element, and the window hands the gesture to `performWindowDragWithEvent:` so the system drives it. Resizing pins the top-left corner, because a window's origin is its bottom-left and the panel would otherwise appear to jump every time its height tracked a fresh content measurement.

### Fixed
- **The AI Talent Market panel no longer collapses into a squashed strip**: the panel intermittently opened at roughly the height of its own header, cutting off the team list. The dynamic content-height probe releases the layout's height constraints before measuring, and this panel builds its list as an absolutely positioned layer inside a `flex: 1` body — with the constraints released, that body collapsed to zero and the probe reported little more than the header, which the clamp then rounded up to the minimum panel height. Whether it happened came down to measurement timing, hence the intermittency. Panels now carry a switch for the probe, and this one — a fixed-height design that scrolls internally and never needed measuring — opts out.
- **Dismissing the switch-panel menu no longer closes the panel**: opening "Switch Panel" and then clicking the panel itself, pressing Escape, or clicking away closed the whole panel. A transient popover was already gone by the time the menu took focus, so closing it was merely cleanup; the floating panel survives the menu, which turned the same cleanup into a mistouch that threw the panel away.

## [0.29.8] - 2026-07-29

### Fixed
- **The Windows panel no longer snaps back to the primary monitor on every panel switch**: dragging the popover onto a second display and then switching panel style (or theme) forced it right back onto the primary monitor. Windows' `SPI_GETWORKAREA` API only ever reports the *primary* monitor's work area, and the window was clamped against that single rectangle on every reposition regardless of which monitor it actually lived on — so a window dragged onto a secondary display got clamped straight back onto the primary one the next time the panel reloaded. Placement now looks up the work area of whichever monitor the window's current (or saved) position falls on via `MonitorFromPoint`/`GetMonitorInfoW`, so a window on a secondary display stays there across panel switches. A related issue on a single monitor is fixed alongside it: switching panels reset the remembered content height to `None`, so the window was briefly clamped against each panel's near-fullscreen placeholder height (`PANEL_HEIGHTS`) before its real height was measured, which could shove a dragged window toward the top of the screen; the previous panel's measured height is now kept as the transitional estimate instead.

## [0.29.7] - 2026-07-29

### Fixed
- **The panel no longer leaves an empty strip at the bottom**: panel height came from a fixed per-panel constant, so any layout that rendered shorter than the registered value left dead space below the footer. The common trigger is Codex reporting only a weekly window with no 5-hour data, which drops a quota row from the card. The panel now measures its own natural height after each refresh and the window resizes to match, clamped to the usable screen area; the registered constants stay as the pre-measurement default and as the fallback when a measurement is unusable. A panel that deliberately leaves room for a full-window backdrop — World Cup's pitch is the only one — marks that region so it keeps its designed height instead of collapsing while the measurement releases the layout's height constraints.

## [0.29.6] - 2026-07-29

### Fixed
- **Claude Code panel no longer stays blank forever on Windows**: the installer picked whichever `python`/`py` `shutil.which()` found on `PATH` without checking it actually ran, so on any Windows machine without a real Python install, it silently wired the statusLine hook to Windows' non-functional "App Execution Alias" stub (the placeholder `python.exe`/`python3.exe` that Windows 10/11 ships by default to prompt a Microsoft Store install). The hook then failed silently on every refresh, `usage-status.json` was never written, and the Claude Code panel showed `--` permanently — not a first-run loading state. The installer now actually runs each candidate with `--version` before trusting it, and skips any that don't execute.

## [0.29.5] - 2026-07-27

### Changed
- **AI Council spends less Claude quota per turn**: `claude -p` calls without an attached project folder used to omit `--tools` entirely, so Claude Code loaded its full built-in toolset — Bash, Edit, Write, and the rest — into every turn's input even though the council prompt already tells participants not to call tools. Calls now pass `--tools ""` when no project folder is attached, and every Claude call adds `--exclude-dynamic-system-prompt-sections` to keep the system prompt prefix byte-stable across turns for a better shot at Anthropic's automatic prompt caching. Codex and Antigravity participants are unaffected.

## [0.29.4] - 2026-07-26

### Added
- **Steer the council mid-discussion**: an opt-in "guidance between rounds" toggle pauses the session before every round after the first, so you can react to what you just heard — "we're single-host, no cluster" — instead of watching a debate run off in the wrong direction or stopping and restarting from scratch. The pause waits up to 5 minutes and is skipped automatically if left blank; the round then proceeds exactly as it did before.
- **See who disagreed, not just how many**: the consensus tally under the moderator's summary now lists each participant by name next to their stance, with dissenting and alternative positions colored so they stand out, instead of a bare "2 agree, 1 alternative" that meant scrolling back through the transcript to find out who.
- **The five debate tones now explain themselves**: a one-line plain-language hint appears under the tone picker — devil's advocate, for instance, now reads "the AIs will deliberately argue the opposite side to test whether a plausible conclusion holds up" — so a first-time user isn't left guessing how "adversarial" differs from "devil's advocate."

## [0.29.3] - 2026-07-25

### Fixed
- **The menu bar critters no longer cost a third of a CPU core**: the phoenix, dragon and lion each drove their own timer, and every single frame re-sent the whole status item title to AppKit — which re-typesets the entire string through CoreText and re-measures the item's width, asking the system for its preferred languages along the way. With all three animating at full speed that came to 60 full relayouts a second, measured at 30–33% of a core with the popover closed; the cost arrived precisely when you were busiest, since the critters only animate while you are burning tokens. They now share a single timer, the fastest frame interval widens from 0.05s to 0.10s (indistinguishable on an 18px sprite), and a tick where no critter advances skips the redraw entirely. The burn-rate lookup that used to sit on the animation path — stat-ing 2,858 history files on the main thread every time its 30-second cache expired — moved to the background refresh, and the menu bar's text and sprite fragments are now cached instead of rebuilt per frame. Same animation, measured 4.2–5.9%.

### Changed
- **A service alert the provider forgot to clear no longer sticks around**: a status page can leave a component marked as degraded long after the incident is over, and the panel had no way to tell that apart from a live problem. Two rules now retire such an alert, both limited to the mildest *degraded performance* level so a partial or major outage is never hidden. First, if every unresolved incident on the page has sat in *monitoring* — the provider's own word for "the fix is in, we are watching it" — for more than four hours, the alert is suppressed until something changes. Second, a status observed unchanged for more than 24 hours is treated as residue. The second rule times what usage itself has seen rather than trusting the page's own timestamps: on OpenAI's page all 25 components, the operational ones included, share one timestamp from over two weeks earlier, so that field records when a component was defined, not when its status last moved.

## [0.29.2] - 2026-07-25

### Fixed
- **The council consensus tally no longer drops opinions**: stance labels were only matched at the very start of a turn's first line, so a rebuttal that reached its label a few words in — or ended its first line with one — counted as unparsed and vanished from the count. The whole first line is now scanned, and a turn must name exactly one distinct label to be counted; a turn quoting several stays unparsed instead of having one guessed for it.
- **Every selected participant shows its check mark**: the "✓" marking a participant as joining the discussion is drawn as a CSS `::after` overlay, which never renders on a replaced element. It therefore appeared only on the seat whose avatar falls back to an inline SVG (Antigravity) and stayed invisible on the seats drawn from an image icon (Claude, Codex), making a fully selected line-up look half-selected. All three now host the overlay on a wrapper element.

### Changed
- **The disabled *start discussion* button says why it is disabled**: a line under the button now names what is missing — no topic, no participant selected, or a discussion already running — instead of leaving a greyed-out button and no explanation. The reason is tied to the button with `aria-describedby` and lives in a status region, so keyboard and screen-reader users get it too, not only whoever hovers.
- **The moderator star is tellable apart**: all three stars carried the same accessible name, so a screen reader could not say which seat was moderating. Each star now exposes its pressed state, and its tooltip reads *current moderator* or *set as moderator* to match.
- **Agreeing in a council rebuttal requires reasons**: a participant opening with the agreement stance must state what it reviewed, why it agrees, and what concerns remain, so consensus cannot be reached by rubber-stamping.
- Bumped `setuptools` to 83.0.0.

## [0.29.1] - 2026-07-25

### Added
- **Council participants can wear a persona from the AI Talent Market**: every seat now has a role picker next to its model picker, listing the specialists from your installed talent packs (contract review, front-end, security audit, and the rest). The role's expertise is injected as a prompt prefix, so the same CLI can sit in two seats wearing two different hats. Roles are grouped by talent pack in a collapsible picker — collapsed it shows only the pack names, so a 50-role list no longer scrolls off the screen. Role text is fetched from the talent-market CLI at runtime and is never bundled into usage itself.
- **Five debate styles for a council**: pick the tone every participant takes from the second round on — constructive consensus-seeking, adversarial fault-finding, collaborative gap-filling, Socratic questioning of assumptions, or devil's advocate. The stance label each participant must open with is preserved under every style.
- **Council consensus is counted, and can end the discussion early**: the stance labels participants open their rebuttals with are now tallied and shown above the summary. Turn on *end on consensus* and a discussion stops as soon as every participant in a round agrees, instead of burning through the rounds you budgeted for. A round where anyone failed to finish never counts as consensus.

### Changed
- **The moderator no longer sees who said what**: the transcript handed to the moderator is anonymized, so it cannot favor the answers its own CLI wrote. Participant names are restored before the summary reaches your screen and the exported Markdown, so you still read "Claude argued…" rather than "Participant A argued…". Participants' own words are passed through untouched — a discussion *about* Claude or Codex stays readable.

## [0.29.0] - 2026-07-25

### Added
- **AI Council**: a new menu-bar window that runs a multi-round discussion between Claude Code, Codex, and Antigravity (agy) on a topic you give it. Pick which CLIs join and which model each one uses (Opus / Sonnet / Haiku for Claude, Terra / Luna / Sol for Codex, a choice of Gemini models for Antigravity), set 1–5 rounds, and optionally have one participant write a closing summary as moderator. The setup panel collapses into a status bar once a discussion starts, so the transcript and summary panes get the full window height.
- **Council cost stays visible before you commit to it**: the estimate shown before starting now includes a token total, not just a CLI-call count, and turns amber with a plain multiple-of-two-rounds comparison once 3+ rounds are selected — every extra round costs more than the last, since each participant re-reads the whole transcript so far.
- **Council supports image attachments and an optional read-only project folder**: drag-and-drop or paste (Cmd+V) images into the topic box, and each participating CLI gets read access to them; a working directory can be attached so participants can reference real project files without write access.

## [0.28.21] - 2026-07-24

### Added
- **Service-status banners for Claude Code, Claude API, and Codex API incidents.** `usage` reads the public Claude and Codex Statuspage.io status pages and shows an orange-red warning banner at the bottom of a panel only when an affected service has an outage or degraded performance. It never calls an LLM usage API.
- **Service-status banners work across every panel with a footer.** Each panel uses warning colors matched to its own theme, and a banner for a tool is not shown when that tool's card is hidden.
- **Service-status banner text is available in all five UI languages.** Antigravity is not supported because it has no usable public status page.

### Changed
- **Rate and status information now sit side by side in the footers of all eight themed panels.** They now match the default panel instead of being stacked vertically.

### Fixed
- **Live usage-rate categories can distinguish heavy use again.** Heavy users previously remained permanently in Heavy because burn rate counted `cache_read`—a near-free prompt-cache reread that reflects conversation length rather than usage intensity—in its numerator. It now excludes `cache_read`, and the Idle / Normal / Active / Heavy thresholds have been recalibrated from 50 / 250 / 1000 to 500 / 2500 / 6000 tokens per minute.
- **Popover height now accounts for the service-status banner.** When the banner appears, the panel grows enough to contain it instead of squeezing its content.

## [0.28.20] - 2026-07-24

### Fixed
- **Auto-start 5-hour Session stopped firing at all after its first ping.** 0.28.17 swapped the keeper's elapsed-time throttle for reset-boundary deduplication, which only holds up while the boundary keeps moving — and it doesn't. The ping runs `claude -p` headless, which never triggers Claude Code's statusLine hook, so `usage-status.json` goes on reporting the boundary that was already handled and the keeper wedges permanently. One machine went 23 hours with no auto-opened window while the cooldown-based Antigravity keeper kept working normally. The boundary check stays, since it is what catches a real rollover the moment it happens; a 5h5m cooldown is added alongside it as a second, independent way to re-arm once the payload has gone stale. Every existing gate is untouched, so a live window still never draws a spurious ping.
- **Orphaned temp files piled up in `~/.usage/`.** Every atomic write unlinks its `mkstemp` file in a `finally` block, and that block never runs when the app is SIGKILLed or crashes mid-write. One install had collected 40 MB of them over twelve days, dominated by the large JSONL caches whose slow writes are the likeliest to be interrupted. Startup now sweeps `~/.usage` and its direct `*.d` children, deleting only regular files that match the `mkstemp` name shape and have gone untouched for 24 hours — long enough that a second usage process cannot lose a temp file it is still writing. Symlinks and directories are skipped no matter how well their name matches.

## [0.28.19] - 2026-07-23

### Added
- **Windows tray now has the same "Auto-start 5-hour session" toggle macOS has had.** Wires the existing `window_keeper` auto-ping logic into `wintray.py`, firing after each refresh; the toggle is in both the tray menu and the HTML panel menu, with Windows-specific enable instructions (Settings → Power & battery) across all five languages. Also adds real-world Windows install-path fallbacks for the `claude`/`agy` binaries.

## [0.28.18] - 2026-07-22

### Fixed
- **Antigravity quota showed a stuck, wrong percentage since the CLI's 1.1.5 update.** The Antigravity CLI moved its OAuth credential from a plain file on disk into the macOS Keychain (`security` service `gemini`, account `antigravity`, `go-keyring-base64:`-wrapped JSON) and switched its quota backend from `cloudcode-pa.googleapis.com` to `daily-cloudcode-pa.googleapis.com`. The card kept reading the now-abandoned token file, which silently refreshed against a stale grant and returned numbers that no longer matched the CLI's own `/quota` output. It now reads the Keychain entry first (falling back to the legacy file), and posts to the current backend.

## [0.28.17] - 2026-07-21

### Fixed
- **Classic popover no longer clips the Claude card when the footer status wraps to two lines.** Long status warnings (e.g. hook broken/restart) push the footer status pill onto a second line, adding roughly 30px the fixed popover height never accounted for; flex then squeezed the overflow-hidden Claude card and clipped its weekly reset row.
- **Auto-start 5-hour Session could silently skip a reset boundary.** The keeper's fixed 5-hour self-throttle was measured from the last ping's own timestamp, which could drift out of sync with the real quota reset boundary and occasionally skip a ping entirely — leaving the next window to start only once you talked to Claude yourself. It now dedupes by the actual reset boundary instead of elapsed time, so drift can no longer cause a miss.

## [0.28.16] - 2026-07-21

### Improved
- **Idle CPU and disk I/O cut significantly across the board.** History scanning now uses FSEvents-reported paths to stat only changed files instead of re-walking and stat'ing every Claude/Codex session JSONL (thousands of files) on every refresh tick; a full rescan still runs periodically as a safety net. Startup no longer unconditionally re-downloads the pricing table or checks for updates — both now respect their existing cache freshness windows. Codex rate-limit reads reuse the same file index instead of re-scanning session directories, and SQLite reads (thread metadata, rate limits) are skipped entirely when the underlying database file hasn't changed. The on-disk parse cache is now sharded into 32 buckets so a single active session only rewrites its own shard instead of the whole multi-megabyte cache file.

## [0.28.15] - 2026-07-19

### Changed
- **Auto-start is now one shared switch for Claude and Antigravity.** It starts both keepers together; users who previously enabled either individual switch are automatically treated as having both enabled.

### Fixed
- **Antigravity auto-start never fired, and the card showed a phantom countdown.** The Antigravity quota API reports a *sliding* reset time (always "in ~5 hours") while a 5-hour window is still untouched at 100% remaining. The 0.28.14 auto-start gate treated any reported countdown as "a window is already running", so it never pinged; it now treats 100% remaining itself as "no active window" (the 5-hour self-throttle still applies). The card likewise stopped rendering that placeholder as a live countdown — at 100% remaining it now shows "Quota full" until a real window starts.

## [0.28.14] - 2026-07-19

### Added
- **Antigravity can now auto-start its next 5-hour session.** A new opt-in menu toggle watches fresh, non-mock agy quota results and, when the selected model group's session is fully reset with no countdown running, dispatches one background `agy -p ok --model 'Gemini 3.5 Flash (Low)'`. It is off by default, self-throttles for five hours, uses only the local agy CLI, and shows the same Mac sleep warning as the Claude window keeper when enabled.

## [0.28.13] - 2026-07-18

### Fixed
- **Auto-start 5-hour Session now actually fires**: the `claude` CLI resolution list was missing `~/.local/bin/claude` (where the native installer puts it), so inside the `.app` bundle's narrow `PATH` the ping silently found nothing to run and gave up. Also hardened against a false "expired" read: the reset-time check now only trusts the live statusLine hook data source (fallback sources can default a missing `resets_at` to parse time, which the next refresh would misread as already-expired) and requires the expiry to be at least 2 minutes old before firing, filtering out that false positive without meaningfully delaying a real away-from-keyboard ping. Dialog copy from 0.28.12 also simplified — leads with "pauses on sleep, resumes on wake, nothing to manage" and routes the sleep-setting instructions through System Settings search (the exact pane/wording varies by Mac model and macOS version) with a fallback suggestion to ask Claude Code to walk through it.

## [0.28.12] - 2026-07-18

### Added
- **New opt-in menu toggle: Auto-start 5-hour Session.** When enabled, usage detects that your Claude 5-hour quota window has just reset and no session is currently running, then fires a single `claude -p ok --model haiku` in the background to immediately start the next window — useful if you're stepping away and want the next 5 hours counting down before you're back. Off by default; sends at most once per 5-hour window (self-throttled), never touches the Anthropic quota API, and silently no-ops if the `claude` CLI can't be found. Enabling it shows a one-time dialog explaining that it needs usage (and the Mac) to stay awake to fire — closing the lid always sleeps the Mac regardless of this setting.

## [0.28.11] - 2026-07-18

### Changed
- **The HTML usage report looks less like a template and reads more cleanly**: gold is no longer a blanket accent — it's now reserved for four focal points (headline tail, primary KPI number, the Wrapped kicker badge, the terminal cursor), with the contribution heatmap and donut chart moved to a cohesive teal/mauve palette instead. Fixed three alignment bugs: the KPI card grid now keeps a consistent rhythm across all six cards, the Wrapped section's total-token figure no longer overlaps the phoenix illustration at high digit counts, and the trailing metric card in that section no longer orphans onto its own row. Also cleans up several small "obviously AI-generated" tells: `transition: all` rules now list only the properties that actually animate, card/section borders read at a clearer contrast in both color schemes, disabled/active button states are now styled instead of falling back to defaults, motion respects `prefers-reduced-motion`, and the three share-dialog emoji icons are now matched-stroke SVGs.

## [0.28.10] - 2026-07-18

### Fixed
- **Switching panels no longer stalls the UI with a beachball**: cold-rebuilding a panel view (evicted from the small LRU cache) reread and reassembled its HTML from disk every time — now the assembled markup is cached per panel and only built once. Selecting a panel no longer forces `NSUserDefaults.synchronize()` on the main thread. Unchanged panel state is no longer redundantly re-serialized and re-injected when a switch triggers two refresh passes back to back. Evicting an old cached panel view from the LRU cache is now deferred off the click's run-loop turn instead of running inline with the new panel's setup.

## [0.28.9] - 2026-07-17

### Fixed
- **The Claude Code statusLine hook now works end-to-end on Windows**: four fixes land together. `setup_hook` now prefers an all-ASCII `python.exe` path (falling back to system PATH when the venv path isn't ASCII), since Claude Code on Windows fails to spawn statusLine commands whose path contains non-ASCII characters; `--setup` migrates existing non-ASCII commands. All five hook scripts now read stdin via `sys.stdin.buffer` and decode UTF-8 explicitly (and the forwarder pins `encoding=utf-8` on its subprocess fan-out), since Windows otherwise decodes the piped session JSON with the locale codepage, turning a cwd like `GitHub專案` into mojibake and silently breaking `usage-status.json` writes. Hooks now fall back to `GetUserDefaultUILanguage` when no `LANG`-style env var is set (the Windows norm), matching the tray's existing language detection. `get_width()` now probes the real console width via `CONOUT$` + `GetConsoleScreenBufferInfo` instead of always falling back to a fixed 116 columns, restoring the `(left)` reset-time suffix on wide terminals. Non-Windows behavior is unchanged.

## [0.28.8] - 2026-07-17

### Fixed
- **The Windows tray no longer falls back to a stale quota cache when the hook already has live data**: a complete statusLine payload from the hook could still be overridden by the `.claude.json` fallback snapshot whenever its cached timestamp looked newer, even though that cache might describe a different or expired session; the tray now always prefers a complete hook payload, and the "complete" check itself is now stricter — malformed non-numeric percentages in the hook payload no longer count as complete, so a broken payload can't silently blank the quota by skipping the cache.
- **Windows tray history scanning no longer re-scans every Codex/Claude session log on each refresh tick**: `history_source_scan()` results are now cached for 30 seconds, removing the main source of UI jank in the tray.

## [0.28.7] - 2026-07-17

### Fixed
- **Claude quota now shows on Windows even when the statusLine hook never fires**: a Claude Code regression stops the hook from being invoked on some Windows setups, leaving the Claude quota card permanently blank. `usage_client.py` now falls back to reading `cachedUsageUtilization` straight out of Claude Code's own `~/.claude.json` when no `usage-status.json` exists, so the card still populates.
- **Session hooks no longer break on non-ASCII (CJK) project paths on Windows**: the resume, terse-mode, and terse-reminder hook commands could point into the project or app-bundle source path, which failed to execute on Windows when that path contained Chinese/Japanese/Korean characters. Self-heal now normalizes these commands to their canonical `~/.claude/` targets, and the migration is idempotent — it no longer rewrites `settings.json` and appends a duplicate self-heal log entry on every restart once the command is already correct.

## [0.28.6] - 2026-07-17

### Fixed
- **Windows hook and setup output now uses UTF-8**: statusLine bars keep their intended Unicode glyphs when Claude Code reads a pipe, and `--setup` / `--unsetup` no longer fail in legacy cp950 consoles when localized messages contain characters such as ✓.
- **Windows panel controls now fit and follow the macOS grouping**: Change Panel and Hide Sections expand in place inside a scrollable menu instead of opening clipped side submenus; the panel menu now ends with only Refresh Now, avoiding duplicate update, position-reset, and quit actions.
- **Windows quota-card empty areas now drag the panel rather than reorder cards**: the Windows shim temporarily marks only non-interactive card presses as native drag regions, retaining saved card order while buttons and links remain clickable.

### Added
- **Windows panel switch buttons now open a focused controls menu**: clicking a panel's built-in Switch Panel button opens a localized HTML overlay for panel, visibility, refresh, notification, and workflow controls; tray-only update, position-reset, and quit actions stay out of the panel menu.
- **Windows tray panels can now be repositioned**: a subtle top drag handle and quota-card empty areas move frameless panels with grab/grabbing cursors; the position is restored on the next open, clamped to the current work area, and can be reset from the tray menu.
- **Windows tray menu parity for daily updates and workflow controls**: the Windows system tray now links to AI Update Daily, offers a Hide Sections submenu for Claude, Codex, and Antigravity, supports quota-alert notifications at the same thresholds as macOS, and exposes Resume Last Session and Token Saver toggles. Changes to visible sections are injected into an open panel immediately; quota alerts use native Windows tray notifications. The macOS-only AI Talent Market remains unavailable on Windows.

## [0.28.5] - 2026-07-16

### Fixed
- **The Claude quota card now explains why it shows no data for desktop-app/headless-only users**: the quota card depends entirely on the statusLine hook, which Claude Code only invokes when rendering an interactive terminal. Users whose usage happens exclusively through the desktop app or other non-TUI surfaces never trigger it, so the card stayed on a generic "status file not found" message even while the hook was correctly installed and Claude Code transcripts kept growing. The card now distinguishes this case — hook installed, transcripts actively updating, status file still missing — and shows a targeted hint that a terminal session needs to run once to sync, instead of the setup-focused message meant for users who never installed the hook at all.

## [0.28.4] - 2026-07-16

### Fixed
- **Windows panel card order now follows across themes**: reloading a theme after dragging a quota card now rereads the shared saved order before state injection, so every draggable panel opens with the same Claude, Codex, and Antigravity card order.
- **The tray panel no longer appears as an empty white/dark rectangle at launch**: pywebview's `resize()` and `move()` call `SetWindowPos` with `SWP_SHOWWINDOW`, and the tray placed its still-hidden window as soon as the panel document loaded — dragging the unrendered panel onto the screen on every start. The window is now placed right before it is shown; after a visible panel switch the placement is re-applied as before.
- **Launching the Windows tray twice no longer leaves a blank white window**: a second instance fought the first over the shared WebView2 user-data directory, so its panel failed to initialize and lingered on screen as a bare white rectangle. The tray now holds a named mutex for its lifetime; a second launch shows an "already running" notice (localized) and exits instead.
- **The status line no longer drops quota data when two Claude Code instances refresh at once on Windows**: the hook's file lock was blocking on POSIX (`fcntl.flock(LOCK_EX)`) but non-blocking on Windows (`msvcrt.locking(LK_NBLCK)`), and a contended lock raised `OSError` that was swallowed — leaving the `rate_limits` carry-forward read-modify-write in `save()` completely unsynchronized. Windows now polls the lock until it is acquired (10s deadline), matching POSIX semantics; genuinely unsupported locking still falls back to the atomic write alone. Measured over 200 concurrent hook pairs: `rate_limits` were lost 21 times before, 0 times after.
- **The Claude Code hook no longer crashes on macOS**: a constant introduced by the Windows lock fix above referenced `errno.EDEADLOCK`, which doesn't exist on macOS — importing `usage_statusline.py` failed immediately for every macOS user. Now falls back to `errno.EDEADLK` when `EDEADLOCK` isn't defined.

## [0.28.3] - 2026-07-16

### Fixed
- **Antigravity quota probing now reads the current Windows CLI OAuth credential**: when the legacy token file is missing or unusable, usage falls back read-only to the `gemini:antigravity` Windows Credential Manager entry. The quota request's user agent now also identifies the actual host platform instead of always claiming Darwin/arm64.
- **Claude Code quota collection now works with Git Bash on Windows**: status-line commands were written with Windows backslashes, but Claude Code runs them through Git Bash when it is installed, where those backslashes escape the path and prevent the Python hook from launching. New commands use portable forward slashes; startup self-heal migrates existing usage-owned commands, and `--doctor` identifies the legacy form and the recovery step.

## [0.28.2] - 2026-07-15

### Fixed
- **Switching panels on Windows no longer risks a blank white window**: the panel-switch action reloaded the document synchronously from inside the pywebview JS-API callback, which could destroy the in-flight JavaScript Promise callback for that call and leave Edge WebView blank. The reload is now deferred until the bridge call has returned to JavaScript, with a pending-switch guard so rapid double-clicks recompute the target panel instead of reusing a stale one. The Windows PyInstaller bundle also now includes the status-line and session-hook source files that the setup and self-heal paths copy at runtime, which it previously omitted.
- **The Windows tray window no longer flashes white regardless of theme**: pywebview's window background defaults to white, which bled through the frameless window's rounded corners (and any unpainted first frame) even when the active panel's CSS was rendering its dark variant. The window background now reads the system's light/dark theme setting and matches the panel's background color.

## [0.28.1] - 2026-07-15

### Added
- **Windows auto-detects the interface language**: with no `USAGE_LANG`/`TT_LANG`/`LANG` set, language detection only knew how to ask macOS (`NSLocale`) and always fell back to English on Windows. It now maps `GetUserDefaultUILanguage()` through `locale.windows_locale`, so a zh-TW / zh-CN / ja / ko Windows UI gets the matching interface out of the box. Environment variables still take precedence.

### Changed
- **mypy now runs on the Windows CI job too**: the `check-windows` job previously skipped type checking, which is how several Windows-only defects (including the tray-startup crash surface) went unnoticed. The platform-conditional code paths (`termios`/`msvcrt` key readers, `os.getuid`, `time.tzset`, pywebview's `Window | None`) are now typed so that `mypy .` is clean on both macOS and Windows.

### Fixed
- **The Windows tray now actually starts**: importing the tray pulled in the `panels` package, whose `__init__` eagerly imported the PyObjC-backed `panels.web_panel`; on Windows this raised `ModuleNotFoundError: No module named 'objc'`, and because the TUI fallback in `main.py` only recognized a missing `wintray` module, the windowed build exited silently with nothing on screen. The panel registry now imports `web_panel` lazily inside `all_panels()` (macOS behavior unchanged), and the fallback degrades to the TUI whenever any module in the tray's import chain is missing, printing the missing module's name.
- **The tray menu and JS bridge no longer break at startup**: pystray rejects menu actions whose lambda carries an extra defaulted positional parameter, so building the panel-switch submenu raised `ValueError` before the icon ever appeared; and pywebview serializes every public attribute of the `js_api` object into the JS bridge, so exposing the tray controller on it recursed through the WinForms window graph until the recursion limit. The panel-id binding is now keyword-only, and the bridge holds the controller in a private attribute.
- **Project names derive correctly from POSIX-style cwds on Windows**: `usage_session_resume._project_from_cwd` and `adapters.claude.project_from_cwd` split paths on `os.sep` only, so a transcript cwd recorded with forward slashes (or a `C:/...`-style path) kept the whole path as the "project" on Windows. Both now normalize separators on Windows before splitting; POSIX behavior is unchanged, since backslashes are legal in POSIX filenames.
- **The test suite collects and passes on Windows**: the `check-windows` CI job had been red since it was introduced. Five test modules that import PyObjC-backed code at module level are now skipped outside macOS via `collect_ignore`; timezone pinning that relied on `TZ` + `time.tzset()` (unavailable on Windows) now pins the conversion points directly; setup-hook tests no longer hardcode `/usr/bin/python3` or `/bin/sh`; and the Codex adapter/consistency tests now sandbox `ARCHIVED_SESSIONS_DIR` and the JSONL disk cache, which previously leaked real `~/.codex` history on any machine with usage data — regardless of OS.
- **Encoded project-path decoding now works on Windows**: `project_from_encoded_path` reconstructed a project's real directory from its dash-encoded name by searching from the filesystem root, but a bare Windows `\` has no drive letter and never matches a real path, so decoding always fell back to the raw encoded string. It now anchors at the drive root (e.g. `C:\`) when the encoded name starts with one; POSIX behavior is unchanged.

## [0.28.0] - 2026-07-15

### Added
- **Full Windows support**: `usage` now runs natively on Windows, including the TUI, Claude Code status-line hook, and Codex history parsing.
- **Windows system tray UI**: a dynamic tray icon shows the Claude quota percentage; its tooltip summarizes Claude and Codex windows. Left-click opens the same 11 HTML theme panels used on macOS through WebView2, while the right-click menu offers panel switching, refresh, launch at login, update checks, and quit.
- **Portable Windows release**: GitHub Releases now include `usage-windows.zip`, containing `usage.exe` for unzip-and-run use. It requires the Microsoft Edge WebView2 Runtime, which is normally already present on Windows 10 and 11.

### Changed
- Windows packaging and CI now use PyInstaller and `windows-latest` for both checks and release artifacts. The optional `windows` extra installs pystray, pywebview, and Pillow; macOS-only PyObjC dependencies are guarded by a Darwin platform marker.
- Status-line hook file locking and generated hook-command quoting are platform-aware, so they work on Windows as well as macOS.

## [0.27.4] - 2026-07-15

### Fixed
- **Codex card no longer leaves a blank gap (and clips the projects list) on four panels**: the "Cloud Observation", "Aquarium", "Prism Arcade", and "Black Hole" panels pinned every quota card at a fixed two-row height. When Codex reports weekly-only rate limits, the session row correctly hides but these four panels kept the card at its full height while the popover window itself had already shrunk by one row, leaving a blank band inside the Codex card and cutting off the projects card at the bottom. The card now collapses along with the missing row, matching the other five panels; the two-row layout is unchanged when both rows are present.

## [0.27.3] - 2026-07-15

### Changed
- **Report generation is much faster, especially on repeat clicks**: generating the "Today"/"Last 7 days" HTML report used to re-open and re-parse every Antigravity conversation database and re-scan Codex's OTel trace log from scratch every time, and recomputed the same entry's local date and working-directory-to-project-name mapping repeatedly within a single report build. All three now cache appropriately (file-level caching for the SQLite sources, in-memory caching scoped to each report build), so a repeat click of the same period is dramatically faster with no change in the numbers shown.

## [0.27.2] - 2026-07-15

### Fixed
- **Opening the popover no longer stutters**: clicking the menu bar icon used to kick off a data refresh whose UI apply raced the popover's first frame on the main thread, and every open re-injected the full state JSON into the panel even when nothing changed. The refresh now starts only after the popover is fully shown, and state injection is skipped when the payload is identical to the last one (still force-reinjected after a WebKit process reload, so recovery is unaffected).

## [0.27.1] - 2026-07-14

### Fixed
- **Antigravity card no longer misreads as maxed out**: the card used to show whichever of the two quota groups (Gemini, or Claude/GPT) was most depleted, so an exhausted Claude/GPT five-hour window read as "100% used" even while the Gemini group the account actually runs on still had plenty left. The card now always tracks the Gemini group (falling back to the most-depleted group only if Gemini is ever absent from the API response).

## [0.27.0] - 2026-07-13

### Added
- **AI Update Daily** — clicking this menu item opens the public [web page](https://aqua5230.github.io/ai-updates/) in your default browser. The page auto-updates every day, covers Claude Code, Codex, and Antigravity, and keeps the full update history; reviewed updates show a plain-language summary in all five UI languages, while unreviewed ones show the official source text.

### Changed
- **HTML report's "AI Tool Update Digest" section removed** — the digest has graduated into its own dedicated web page, so the HTML deep report no longer duplicates it.

## [0.26.1] - 2026-07-13

### Fixed
- **Codex card no longer shows an untitled "--" row**: mid-day on 2026-07-13, OpenAI's server-side rate-limit payload switched to weekly-only (the 5-hour window vanished with the CLI version unchanged), and the loader — which mapped fields by position — shoved the weekly number into the session slot, leaving a blank row behind. Rate-limit windows are now classified by their duration, a window the server no longer reports is hidden entirely (the card shrinks by one row), and the menu-bar Codex percentage falls back to the weekly value while the 5-hour limit is absent. If OpenAI brings the 5-hour window back, both rows return automatically.
- **Antigravity reset countdowns tick down live** instead of freezing at the last-fetched value until the next refresh.

### Changed
- **Antigravity quota now comes straight from the official quota API**: usage reads the sign-in token the Antigravity CLI already stores on your machine (strictly read-only — the file is never modified) and queries the official quota endpoint directly, replacing the background `/quota` CLI probe. Numbers refresh every ~5 minutes instead of 15, countdowns are exact, no helper process is spawned, and the call reads quota metadata only — it never consumes your model quota. Any fetch failure still falls back to the cached snapshot with the usual stale badge. The data-source description in all five README languages is updated to match.
- **Less idle disk I/O**: the JSONL scan caches are flushed to disk at most once per 5 minutes (with a final flush on quit), rapid file-event bursts coalesce into a single refresh, and the four per-project ranking windows are aggregated in one pass over history.
- Antigravity token rows in the HTML report are labeled "Antigravity" instead of "unknown".

## [0.26.0] - 2026-07-13

### Added
- **Antigravity (Gemini) support** — usage now watches a third AI tool alongside Claude Code and Codex:
  - **Quota card in every panel**: session + weekly limits appear as a third card in the classic panel and all nine themed quota panels, each styled in its host theme's visual language, with the same stale-data badge and hide toggle as the other two tools.
  - **Official numbers, no API poking**: quota is read by periodically running the Antigravity CLI's own `/quota` command in the background (15-minute cache) — identical to typing it yourself. No OAuth-token scraping, no internal API calls.
  - **Menu bar segment**: the Antigravity mark and session percentage join the menu bar, complete with a **lion spirit companion** whose animation speed follows Antigravity's own token burn rate — the phoenix (Claude) and dragon (Codex) finally have a third packmate.
  - **HTML report integration**: Antigravity token usage from local logs feeds the deep report.
- **Drag to reorder quota cards**: press and drag the Claude / Codex / Antigravity cards in any panel to swap their order. The arrangement is validated, persisted, shared across all themes, and survives restarts.

### Fixed
- **Antigravity quota probe hardening**: the probe no longer hangs on Antigravity CLI 1.1.1's new workspace-trust prompt, and the stale-data tooltip now describes the probe behavior accurately.
- Fuzz harness imports are static so PyInstaller bundles the parser modules (CI fuzzing only; no user-facing impact).

### Changed
- README now ships in five languages (English, Traditional Chinese, Simplified Chinese, Japanese, Korean) with a cleaned-up presentation.
- AI Tool Update Digest refreshed (Claude Code 2.1.206 / Codex 0.144.1 / Antigravity 1.1.1).

## [0.25.4] - 2026-07-11

### Changed
- **AI Talent Market: full role-library refresh** — all 69 role prompts are restructured (XML-tagged sections, explicit tool guidance, contrastive good/bad examples) for noticeably more reliable in-conversation behavior, across the now 22 packs / 69 roles. The library ships inside the .app bundle, so this update is the way to get it.
- **The menu bar polls less when you're not looking**: the fallback refresh timer stretches from 60s to 300s while the popover is closed, and snaps back (with an immediate refresh) the moment it opens. File-change-driven updates are untouched, so the pinned numbers stay just as live — this only cuts idle CPU wakeups.
- **HTML report density polish**: tighter stat tiles, table rows, and trend rows.

## [0.25.3] - 2026-07-10

### Added
- **Token Saver now holds up in long conversations**: enabling it also installs a per-message reminder hook (`usage_terse_reminder.py`, UserPromptSubmit) that re-injects a one-line terse nudge with every message you send. In an A/B test on real Claude sessions the start-of-session instruction alone drifted badly — late-conversation replies grew +84% (603 → 1108 chars) — while the tail reminder held them steady (538 → 674), keeping late replies ~40% shorter. Existing installs pick the new hook up automatically via self-heal. Claude Code only (Codex CLI has no UserPromptSubmit equivalent).

### Changed
- **"Terse Mode" is renamed "Token Saver"** in the menu across all five languages — the name now states the benefit instead of the mechanism.
- **Spirit critters are now always on**: the phoenix/dragon animation lives permanently beside the percentages; the "Summon Spirits / Dismiss Spirits" toggle is gone.

## [0.25.2] - 2026-07-10

### Fixed
- **Phoenix menu-bar animation was nearly static in 0.25.1**: that release accidentally replaced all 5 menu-bar animation frames with near-identical high-res art meant only for the Year Wrapped report card, so the animation barely changed between frames. The menu-bar frames are restored to the original animated set, and the Wrapped report card now reads from its own dedicated `wrapped.png` asset per critter so the two no longer share a file.

## [0.25.1] - 2026-07-10

### Changed
- **Sharper phoenix critter sprites**: the Claude-side menu-bar critter animation now ships 216×216 source art (up from 54×54) for crisper rendering on Retina displays; the template-image alpha masking is unchanged.

## [0.25.0] - 2026-07-10

### Added
- **Save the report as a .png image**: the share dialog gains a third button next to .html/.csv. It renders the report with a vendored html-to-image v1.11.13 (MIT) — fully offline, no network, and it honors the "hide project names" toggle so a masked screenshot is one click.

### Changed
- **Report visual redesign (warm glassmorphism)**: warm ink background with amber/jade glows, frosted-glass cards over a subtle noise texture, and a gold/jade/coral accent palette replacing the old blue/purple. The contribution heatmap turns gold, the base type scale grows to 17.5px with a clearer size hierarchy, and headings/body adopt Grenette/Styrene font stacks (system-font fallbacks; no font files embedded or fetched).
- **Share dialog copy is audience-neutral**: the "Send to a colleague / manager" heading is now "Share a copy" across all five locales.

### Security
- CI hardening while closing out this cycle's supply-chain checklist: ClusterFuzzLite + Atheris fuzzing for the JSONL parsers (base image pinned by digest), CodeQL actions bumped to v4, and routine action bumps (setup-python 6.3.0, setup-uv 8.3.2) — all dependabot PRs merged and both OpenSSF Scorecard alerts triaged.

## [0.24.11] - 2026-07-08

### Fixed
- **AI Tool Update Digest went blank after upgrading from 0.24.9 or earlier**: the new versions-array schema introduced in 0.24.10 caused `_normalize_payload` to return an empty list (not `None`) when reading a pre-0.24.10 cache file, which `load_ai_updates` then treated as a valid "fresh" empty result instead of refetching from GitHub — hiding the section for up to 24h (the cache TTL) on every machine that had used an older version. Legacy-schema caches now correctly trigger a refetch.

## [0.24.10] - 2026-07-08

### Added
- **AI Tool Update Digest now keeps history**: previously each refresh of `ai_updates.json` overwrote the prior period, so older updates were lost. The digest now stores every tool's updates as a versions array (newest first) and the report adds a "View update history" collapsible section beneath each card so older periods stay browsable.

### Changed
- **AI Tool Update Digest content refreshed**: Claude Code 2.1.202, Codex 0.143.0-alpha.38, Antigravity 1.0.16 (covering 2026-07-01~07-08).

## [0.24.9] - 2026-07-08

### Fixed
- **Analysis report occasionally failed with `ZipImportError: bad local file header`**: `analyzer/reporter.py` imported three single-file modules (`persona_loader.py`, `subscription.py`, `ai_updates_loader.py`) that lived outside the package directories py2app already unzips, so they still loaded through `python313.zip` — the same failure mode the earlier adapters/analyzer/ui packaging fix was meant to close. Moved all three under `analyzer/` so the entire report pipeline is now free of zipimport.

## [0.24.8] - 2026-07-07

### Changed
- **AI Talent Market catalog expanded**: the bundled `instate-cli` was rebuilt from upstream to add 3 new roles — Technical Writer and UX Researcher (extending the solo-software-studio and solo-product-consultant packs to 4 roles each) and AI Visual Production (extending the content-creator pack to 4 roles) — plus a rename of every role's persona name to a real singer's given name across all five locales for easier recall. No usage code changed; this is a vendored-content refresh.

## [0.24.7] - 2026-07-07

### Fixed
- **Black hole panel: the black hole was barely visible behind the cards**: card surface opacity (0.28 → 0.14) and backdrop blur (4px → 1.5px) were heavy enough to bury the accretion disk and event horizon drawn on the background canvas. Both were lowered so the black hole stays clearly visible through the cards.
- **Midnight aquarium panel: fish and jellyfish were hidden behind the cards**: same treatment as the black hole panel — card surface opacity (0.22/0.28 → 0.13/0.17) and backdrop blur (12px → 2.5px) lowered so the aquarium life stays visible while text remains readable.

### Docs
- **README overhauled in both languages**: restructured along conventions surveyed from well-maintained open-source developer tools, with a complete inventory of current features.

## [0.24.6] - 2026-07-07

### Changed
- **AI Talent Market code-reviewer role strengthened**: the bundled `instate-cli` was rebuilt from upstream — the code-reviewer role now carries a security/boundary-condition checklist and flags over-engineering, folded into the existing persona rather than added as overlapping new roles. No usage code changed; this is a vendored-content refresh.

## [0.24.5] - 2026-07-06

### Changed
- **AI Talent Market catalog expanded**: the bundled `instate-cli` was rebuilt from upstream to add 4 new role packs (12 new roles) — content creator, event planner, translation/localization, and personal finance advisor. No usage code changed; this is a vendored-content refresh.

## [0.24.4] - 2026-07-05

### Changed
- **AI Talent Market catalog expanded**: the bundled `instate-cli` was rebuilt from upstream to add 11 new role packs (33 new roles) — customer support, virtual assistant, ecommerce operator, career coach, data analyst consultant, sales, game studio, HR recruiting, project management, paid media, and product consulting — plus a guardrail line each on the contract-review, tax-filing-prep, and design-proposal-quote roles covering unauthorized-practice and IP-assignment risk. No usage code changed; this is a vendored-content refresh.

## [0.24.3] - 2026-07-05

### Fixed
- **AI Talent Market panel always showed pack/role names in Chinese**: `talent_market_bridge.list_state()` called the bundled `instate-cli` without a language argument, so it always fell back to its default locale even though the CLI now supports five-language translations (`zh-TW`/`zh-CN`/`en`/`ja`/`ko`) for pack and role names. usage's already-detected UI language is now passed through, so the panel matches the rest of the app instead of being locked to Chinese.

## [0.24.2] - 2026-07-05

### Fixed
- **Session-resume handoff could surface skill-expansion noise and duplicate the same request**: `usage_session_resume.py`'s `_parse_session` collected every `type: "user"` transcript entry as a candidate "recently working on" request without checking Claude Code's `isMeta` flag, so skill/command expansions injected into the transcript (e.g. a full `SKILL.md` body) could show up as if they were a real request. Dedup also only compared against the immediately preceding request, so the same request separated by one of these injected entries counted twice, wasting handoff slots that are capped at 3. `isMeta: true` entries are now skipped, and dedup checks against every request seen so far, not just the last one. (Reported in #46 by @apple8409.)

## [0.24.1] - 2026-07-05

### Fixed
- **Menu bar could peg a full CPU core after launch on machines with unpriced models in their history**: `pricing.py`'s model-to-price lookup ran a full linear scan of the entire LiteLLM pricing table for every history entry whose model wasn't in it, with no caching of the "not found" result — so every refresh re-scanned the same unresolvable models (e.g. sessions logged by a non-Anthropic/OpenAI backend) from scratch, thousands of times per refresh on machines with a lot of that history. The lookup is now memoized per pricing-table generation, so a given unresolvable model is only scanned once.
- **Claude Code history reparsed from scratch on every relaunch**: `history_loader.py`'s per-file JSONL parse cache only lived in memory, unlike the matching Codex-side cache added in 0.24.0, so every app restart — including auto-launch at login — paid the full history reparse again (measured 5+ seconds on a long-lived install). It now persists to disk the same way the Codex loader already does.

## [0.24.0] - 2026-07-05

### Added
- **AI Talent Market**: a new menu-bar panel for installing curated teams of Claude Code subagent personas — organized by scenario (a one-person law practice, a solo software studio, and more) — straight into `~/.claude/agents/`; once installed, call a persona by name in any Claude Code conversation. Search or browse by team, drill into a role for a full write-up and one-click launch into a new Terminal session, and pick which folder each launch targets instead of it being guessed for you. Runs fully local through a bundled companion CLI — no account, no network call.

### Fixed
- **Menu bar refresh could take 17+ seconds on long-running installs**: the Claude Code / Codex history loaders cached parsed JSONL files behind a 512-entry LRU, too small once a machine has accumulated more sessions than that — every refresh evicted and fully re-parsed files that had just been cached the tick before. Both loaders now parse incrementally from the last confirmed byte offset instead of re-reading whole files, the cache is sized to hold a real working set, and a redundant title update that forced a full relayout on every critter-animation frame has been removed too.

## [0.23.2] - 2026-07-04

### Fixed
- **Matrix panel's countdown and footer text was too dim to read**: `--muted` opacity was bumped up and a subtle glow (matching the card titles) added to the reset countdown and footer status lines.
- **Black Hole panel's signature animation was barely visible**: the accretion-disk scene was drawn directly behind the cards, and their 16px frosted-glass blur was smearing it into a faint blob; the blur is now much lighter so the disk, event horizon, and particle stream actually show through.
- **Newspaper and Win95 panels could clip the last project row**: both panels' outer layout was missing the `flex: none` / `flex: 1` split every other panel uses to absorb variable content height, so with 3 projects showing, the bottom of the list (and sometimes the footer) got silently cut off by `overflow: hidden`. Layout fixed and registered panel heights recalibrated to the real measured minimum for each panel (Win95 800→870, others tightened after also trimming row spacing).
- **Newspaper panel's row spacing was looser than every other panel**: track height, line-heights, and card padding are now in line with Classic's proportions, so the panel isn't noticeably taller without needing extra clipping-avoidance padding.

### Changed
- **Newspaper panel now leans into the "aged paper" look**: deeper amber tone, a faint compass-rose watermark, ink-shadowed titles, and a double-line decorative border.

### Added
- **Terse Mode now covers Codex CLI too**: the same menu-bar toggle installs a matching SessionStart hook for Codex when it's detected on the machine, using Codex's native hooks system (`[features] hooks = true` plus a `~/.codex/hooks.json` entry). No separate switch — one toggle, both tools. Turning it off only removes usage's own hook entry; it leaves the `hooks` feature flag and any other hooks you've installed for Codex untouched.

## [0.23.0] - 2026-07-04

### Added
- **Terse Mode**: a new menu-bar toggle that asks Claude Code to answer more tersely for the whole session — cutting hedging, filler, and repeated preamble while keeping code, commands, file paths, and error messages byte-exact. Fully local (just a SessionStart hook, no API calls), off by default, and announces itself at the start of your first reply — merged into the Progress Concierge's greeting when both are on, or on its own line otherwise. Like any style instruction, it's a request rather than a hard constraint: on a very long conversation it can gradually fade and drift back to Claude's normal verbosity, at which point a one-line reminder brings it back.

## [0.22.14] - 2026-07-03

### Fixed
- **Archived Codex sessions could show stale data**: usage counted `~/.codex/archived_sessions/` when computing totals but didn't watch it for changes, so edits there might not refresh the menu bar until an unrelated refresh happened; the archived folder is now included in the same change-detection that drives live updates.
- **A broken usage-data hook no longer causes constant background rescanning**: when Claude Code's status hook goes stale, usage now caches the "is there recent activity" check briefly instead of rescanning your entire `~/.claude/projects` tree on every poll.

### Added
- **A small warning badge appears if local usage history can't be read**: previously, a failed read silently fell back to the last known data with no visible sign anything was wrong; the Project Usage card now shows a brief note (hover for detail) so you can tell "no new data" apart from "something broke."

### Performance
- **Faster per-refresh history scans**: each refresh previously walked the Claude/Codex session directories multiple times (once to detect changes, again per data source); it's now scanned once and reused.

## [0.22.13] - 2026-07-02

### Added
- **HTML report gets an "Avg per Message" KPI card**: a sixth summary card shows total tokens divided by message count, giving a quick read on how much each message burns (this includes cache tokens, so it reflects burn per message rather than literal message length).

## [0.22.12] - 2026-07-01

### Fixed
- **New model pricing refreshes as soon as usage sees an unknown model**: fresh cached pricing could hide newly-added models until the 7-day TTL expired, temporarily rendering them as $0.00/unknown. A pricing miss now triggers a debounced background refresh, and Claude Sonnet 5 has an offline fallback price so first-run or offline usage still estimates cost.

## [0.22.11] - 2026-06-27

### Fixed
- **Usage charts group days by your local time, not UTC**: the daily/weekly/monthly aggregates bucketed each entry by its UTC calendar day, so usage in the local pre-dawn hours (e.g. 00:00–08:00 at UTC+8) was credited to the previous day; timestamps are now converted to local time before bucketing, matching the HTML report.
- **Archived Codex sessions are no longer undercounted**: usage now scans `~/.codex/archived_sessions/` alongside `~/.codex/sessions/`, so Codex sessions that have been archived still count toward your totals (no change when that directory doesn't exist).

## [0.22.10] - 2026-06-24

### Added
- **The AI tool updates bulletin now ships in five languages**: each bulletin item previously carried only Traditional Chinese and English, so Simplified Chinese, Japanese, and Korean readers fell back to English; every item now includes zh-CN/ja/ko translations that keep each technical term's plain-language gloss and everyday metaphor in the reader's own language. The bulletin content was also refreshed to Claude Code 2.1.187, Codex 0.142.0, and Antigravity 1.0.11.

## [0.22.9] - 2026-06-24

### Added
- **World Cup panel: each team's squad size now reflects its usage**: a side using more of its session quota fields more players (5–8) and presses its formation toward midfield, sharing the same session-percent signal that already drives the ball drift.

### Fixed
- **Models with no pricing data show "—" instead of a misleading $0.00**: the cost column rendered unknown models as $0.00, which reads as free rather than unknown; unavailable costs now render as "—" in both the HTML report and the CSV export.
- **Codex quota rows are labelled by window length**: the free-plan 30-day window no longer shows as "Session" — each row's label now comes from the window length Codex reports (≈ Session / Weekly / Monthly).
- **World Cup quota bars now fill their whole half**: the duel bars used auto-margins that bunched both fills against the centre line, leaving the outer ends blank so a 100% side never reached the track edge; each fill is now anchored to the centre and extended outward.

### Performance
- **Faster Codex log parsing**: unchanged session files are no longer re-read on every poll, and a versioned on-disk cache lets a fresh launch reuse prior parse results instead of re-scanning all history cold.

## [0.22.8] - 2026-06-23

### Fixed
- **A panel that fails to load is no longer pinned to its error screen until restart**: the panel caching added in 0.22.7 stored whatever `build_view` returned — including the `ErrorPanelView` fallback shown when a panel's HTML can't be read — so once a load failed, switching back kept showing the error even after the file was available again. usage now caches only successfully-built web views; a failed build is shown but left uncached and rebuilt on the next switch, so a transient read failure recovers on its own.

## [0.22.7] - 2026-06-23

### Fixed
- **Switching panels no longer flickers**: every switch tore down the WKWebView and reloaded its HTML, exposing the dark backing layer until the load finished — a visible flicker, plus the popover closed and reopened. usage now caches each panel's web view (lazily, capped at 6 with LRU eviction) inside a container view and switches by toggling visibility and re-injecting the latest state, so a previously-opened panel reappears instantly with no reload. The first build of a panel fades in from a same-color overlay that is removed on the first successful paint (or after a 1.5s safety timeout). The popover no longer closes and reopens on switch.

## [0.22.6] - 2026-06-23

### Fixed
- **Annual Wrapped and the 52-week contribution heatmap no longer lose history when source logs are pruned**: the year view recomputed everything from whatever Claude Code / Codex session logs still existed on disk, so once those logs were rotated away it could only ever show the last ~2 months. usage now persists a daily ledger (`~/.usage/year_ledger.json`) that accumulates over time — each rebuild merges the currently-available days in (overwriting a stored day only when the fresh total is at least as large, so a partially-pruned day can't shrink the record) and trims entries beyond the 53-week window. The heatmap, streaks, active days, and Wrapped totals are all computed from the merged ledger, so coverage fills toward a full year from here on.

## [0.22.5] - 2026-06-22

### Fixed
- **Panel no longer goes permanently blank after a context-menu "Reload"**: the popover panel loads its HTML via `loadHTMLString` with no base URL, so the WKWebView system context-menu Reload reloaded `about:blank` and left the panel blank with no obvious way to recover (#42). usage now strips navigation items (Reload/back/forward/open/download) from the panel's context menu, and internal reloads re-inject the original HTML instead of calling `reload()` — which also fixes panel recovery after the web-content process is terminated.

## [0.22.4] - 2026-06-22

### Fixed
- **Analysis report no longer crashes with "bad local file header" inside the packaged .app**: the report modules (`analyzer`/`adapters`/`ui`) were compiled into the bundle's `python313.zip` and loaded lazily via `zipimport`, so a single corrupt zip entry surfaced as a `ZipImportError` the moment a report was generated. They are now unzipped into the bundle as real directories (py2app `packages`), bypassing `zipimport` entirely. The bundle's `python313.zip` also no longer ships CPython's test suite, pytest, or setuptools, shrinking it from 1665 to 819 entries and cutting the surface for a corrupt entry. This deepens the packaged-report fix from 0.22.2.

## [0.22.3] - 2026-06-22

### Added
- **Warns when the status line stops updating while you're still working**: the menu bar percentage comes only from the file the status line hook writes, so if that hook gets unwired (another tool rewrites `settings.json`) or stops firing, the pinned number would silently freeze. usage now detects this — when the status file hasn't updated for 30 minutes but your `~/.claude/projects` logs show recent activity — and shows an actionable warning telling you to re-run `--setup` or restart Claude Code. The last known percentage is kept, never fabricated, and there is still no network call.

## [0.22.2] - 2026-06-21

### Fixed
- **HTML report no longer fails inside the packaged .app**: the year-in-review spirit images (phoenix/dragon) were resolved with a source-tree path that doesn't exist in the py2app bundle, so generating any report raised `FileNotFoundError`. They are now resolved through the bundle's resource path, with the source-tree path kept as a fallback for source/CLI runs.

## [0.22.1] - 2026-06-21

### Fixed
- **Idle menu-bar refreshes no longer react to unrelated agent state writes**: FSEvents now watches Claude and Codex usage-history directories instead of their entire data roots, and unchanged status titles no longer trigger redundant AppKit layout work.

## [0.22.0] - 2026-06-21

### Added
- **Year in review in the HTML report**: two new sections that turn a year of local usage into one glance. A GitHub-style 52-week contribution heatmap shades each day by how many tokens you burned, with your current and longest active streaks and your busiest day called out beside it. A "Wrapped" card sums up the year — total tokens, cost, active days, longest streak, and your most-used model and project — and crowns you with the spirit you leaned on most: a phoenix if you ran more Claude, a dragon if you ran more Codex. All computed from local files, no network.
- **Reports stay fast on huge histories**: the year of data behind those sections is cached to disk and served instantly on repeat opens, only recomputed once it goes stale — so the report opens quickly even when your logs are enormous.

## [0.21.1] - 2026-06-20

### Added
- **AI Tool Update Digest in the HTML report**: a new section that sums up recent updates to the AI coding tools you use — Claude Code, Codex, and Antigravity — rewritten in plain, layperson-friendly language as one-idea cards, each keeping the official changelog verbatim underneath. The content is fetched from a small JSON file on GitHub, so it stays current without an app update and makes no other network calls.

## [0.21.0] - 2026-06-20

### Added
- **Summon Spirits — an animated companion in your menu bar**: a new "Summon Spirits" menu item toggles a small white silhouette that runs next to your usage percentages — a phoenix for Claude, a dragon for Codex. It animates faster the harder you burn tokens (idle -> paused, heavy -> sprinting), driven entirely by your local burn rate. Off by default; the on/off state is remembered. No network, like everything else.
- **`usage export` command**: dump your usage totals to CSV straight from the terminal.
- **CSV download in the HTML report**: the report's share dialog can now export the project/model breakdown as a CSV file (replacing the old copy-file-path action).

## [0.20.3] - 2026-06-18

### Fixed
- **Forked Codex conversations no longer replay parent history as new usage**: Codex can embed a timestamp-rewritten copy of the parent conversation in a fork JSONL. The loader now matches and excludes that replay while retaining both the original parent usage and new post-fork usage. (#40, by @ericweichun)
- **Codex reasoning tokens are no longer charged twice**: `reasoning_output_tokens` is already included in Codex's `output_tokens`, so JSONL and SQLite usage readers now price the output total once. (#40, by @ericweichun)

## [0.20.2] - 2026-06-16

### Fixed
- **Codex model attribution now falls back to turn context**: newer Codex sessions can store the model in `turn_context.payload.model`, while `state_5.sqlite` may not have a matching thread row yet. The reader still prefers SQLite when available, but now uses the turn context as a fallback so cost estimates and model distribution no longer collapse to unknown or $0. (#38, by @ericweichun)
- **Animated quota rows no longer restart on every panel refresh**: panels with animated quota tracks, including Prism Arcade, Black Hole, and Aquarium, now mount each quota row once and update it in place instead of rebuilding the markup on every status update. This prevents the CSS animation flicker during normal refreshes. (#39, by @ericweichun)

## [0.20.1] - 2026-06-14

### Changed
- **Context-window nudge reframed around quality, and fires earlier (≥70%)**: the status line reminder added in 0.20.0 was framed around cost, but Claude Code (and Codex) auto-compact at ~80% and prompt caching makes resent context cheap — so the cost angle added little. What actually degrades as a conversation grows is quality: models lose the middle of long inputs well before the window fills. The nudge now triggers at 70% — ahead of the lossy automatic compaction — and suggests taking control yourself: `/clear` when switching tasks, or `/compact` to keep the focus you choose. The dollar figure was dropped.

## [0.20.0] - 2026-06-13

### Added
- **Status line nudges `/clear` when the context window goes heavy (≥80%)**: once a Claude Code conversation fills its context window past the red zone, the status line appends a one-line reminder. Past that point every turn resends a heavy context — pricier turns and a faster rate-limit burn, both of which `/clear` resets. The nudge shows the context % and, when available, the session cost, in all five languages.

### Fixed
- **Codex 5h quota no longer goes stale on long-lived sessions**: the rate-limit reader scanned Codex session files newest-date-directory first and stopped at a scan limit, which could skip the file that was *actually* modified most recently when a long session keeps appending to an older creation-date directory. It now sorts all visible session files by modification time, so the menu bar always reflects the newest snapshot. (#37, by @ericweichun)

## [0.19.1] - 2026-06-12

### Fixed
- **Hidden Claude Code section no longer leaks a setup error**: Codex-only users who hid the Claude Code section still saw a "status file not found — run `python3 main.py --setup`" message in the popover footer, plus an "Install Hook" button. Both are Claude Code-specific and are now suppressed while the section is hidden; the footer falls back to a neutral synced status. (#36, reported by @ilss0902)

## [0.19.0] - 2026-06-11

### Added
- **Hide Claude Code section**: a new "Hide Sections ▸" submenu in the Switch Panel menu lets you hide Claude Code and Codex independently, so Codex-only users can hide the Claude Code card from every panel theme and the Claude Code percentage from the menu bar (Codex then leads the readout). Every panel keeps its "Switch Panel" button reachable — when the Claude Code card is hidden, the button moves to the next visible card. (#35, requested by @ilss0902)

### Changed
- **Hiding a provider now also hides its percentage from the menu bar** (previously "Hide Codex Section" only hid the popover card). With both providers hidden, the paw icon stays in the menu bar as the click target.
- **Shorter settings menu**: the "Automatically Check for Updates" row is gone — update checks simply stay on by default (still honored if disabled in `~/.claude/usage-preferences.json`), and the two hide toggles are consolidated into the "Hide Sections ▸" submenu.

## [0.18.0] - 2026-06-11

### Added
- **Health-check diagnosis on every new conversation**: usage now runs a background diagnosis engine against your Claude Code session logs and, when it finds meaningful waste, quietly appends a one-line reminder to the Progress Concierge's opening handoff. Say "show me" and the model reads the full snapshot (`~/.claude/usage-diagnosis.json`) and explains findings with specific suggestions. The reminder is suppressed for 7 days once a fingerprint is seen, re-surfaces when the diagnosis changes, and is skipped entirely when the snapshot is stale (>48 h).
- **Five-rule diagnosis engine** (`analyzer/diagnoser.py`): detects repeated file reads, polluter directories (node_modules, .venv, dist, …), anomalous session sizes, noisy Bash output, and repeated Bash commands. Findings are ranked by estimated token waste so the most actionable finding is always surfaced first.
- **Daily diagnosis snapshot** (`usage_diagnosis_snapshot.py`): the menu-bar app refreshes `~/.claude/usage-diagnosis.json` once per day in the background so the cost estimate is always fresh when you open a new conversation.

### Fixed
- **Anomaly-session waste estimates are no longer inflated ~9×**: the engine previously counted the entire token total of an anomalous session as waste and priced every token at the full $3/MTok input rate. Long sessions are dominated by cache reads billed at a tenth of that ($0.30/MTok), and the work done in the session isn't waste at all — only the excess over the project baseline is. Cost is now split by token type and scaled to the excess share (real-data result: $254 → $27).

## [0.17.1] - 2026-06-10

### Fixed
- **Lepidoptera panel no longer shifts when the project list is empty**: the panel was vertically centered, so with no project data the cards floated to the middle of the popover and jumped when projects appeared. It now top-aligns like the other panels, with the project card absorbing the extra height, so the layout stays stable whether or not projects are listed.

## [0.17.0] - 2026-06-10

### Added
- **New "Lepidoptera" panel theme**: a cyanotype blueprint plate inspired by the Fable 5 launch — deep Prussian-blue ground with a cyan engineering grid, the Claude Code and Codex logos mounted in cyan registration frames, monospace engineering readouts, corner crop marks, and white technical line-art butterflies drawn as schematics (construction circles, centerlines, wingspan dimensions) that drift and beat their wings across the panel. Pick it from "Switch Panel". Honors `prefers-reduced-motion`.

## [0.16.3] - 2026-06-10

### Changed
- **Cleaner project list on more panels**: removed the redundant row separators on the Matrix, Newspaper, and Windows 95 panels — each already shows a per-project usage bar, so projects are now divided by that bar alone, matching the default panel. (Panels that rely on separators instead of a usage bar are unchanged.)

## [0.16.2] - 2026-06-10

### Changed
- **Homebrew now ships as a cask**: usage is a GUI app, so it's now distributed via Homebrew's cask format — it drops `usage.app` straight into your Applications folder and skips the formula relocation/re-signing pass, which also fully fixes the earlier `usage.app/usage.app` doubled-path `Errno::ENOENT` install failure. Install with `brew install --cask aqua5230/usage/usage`; if you previously installed via the formula, run `brew uninstall usage` first, then reinstall. (Thanks @anatolii-maslennikov-improvado for reporting #34)
- **Sharper, cleaner default panel**: the default menu-bar panel now renders text with crisper font smoothing and standard font weights, shows project rankings as filled number badges (top project highlighted in green), brightens the active tab, drops the redundant row separators, and fixes the slightly clipped top edge on the project token counts.

## [0.16.1] - 2026-06-07

### Fixed
- **Homebrew install no longer fails**: because the release zip had a single top-level `usage.app` directory, Homebrew would auto-`chdir` into it and then fail to find the file to install, raising `Errno::ENOENT ... usage.app`. The formula's install path is fixed — just reinstall. (Thanks @teddy123434 for reporting #32)
- **Claude Code no longer errors on startup after installing the status-line hook from the .app**: installing from the packaged .app used to write the app's bundled Python — which can't run standalone outside the bundle — into the hook config, so Claude Code threw `Could not find platform independent libraries` on startup and the status line wouldn't show. It now always uses the system `/usr/bin/python3`, and any previously corrupted config is repaired automatically on next launch or re-run of setup. (Thanks @teddy123434 for reporting #32)

## [0.16.0] - 2026-06-07

### Added
- **Progress Concierge now surfaces last session's uncommitted changes**: the automatic "where you left off" handoff on a new conversation also lists the file changes the previous session hadn't committed yet, so you don't have to recall them.
- **EMA-smoothed burn-rate forecast**: the "time until empty" estimate now uses an exponential moving average over recent interval rates instead of a single first-to-last slope, making it more responsive to sudden acceleration and steadier against single-point noise.

### Fixed
- **Packaged .app no longer crashes on a non-terminal launch**: double-clicking the .app or launching it in the background could crash the moment it opened the panel or requested notification permission (`Argument 3 is a block, but no signature available`), because py2app shipped the bare WebKit/UserNotifications modules without their full wrapper metadata. The required block signatures are now registered unconditionally and the wrappers are bundled.
- **Missing quota data no longer triggers a false "quota empty" alert**: when a quota window temporarily has no reading (e.g. an expired Codex 5-hour window), it was treated as depleted — firing a notification with a broken "back after --" body. Depletion now requires an actual 100%.
- **A malformed locale string can no longer crash the UI**: if a translated string's placeholder doesn't match the call site's arguments, the lookup now falls back to English, then to the raw key, instead of raising.

### Changed
- **Shorter burn-rate warning**: removed the "(N× faster than / under average pace)" suffix that pushed the red warning line past the panel width. The warning now shows only time-to-empty and the reset countdown.

### Docs
- **Open-source prep: security policy and license headers**: added a bilingual `SECURITY.md` (vulnerabilities go to a private email, not public Issues), an AGPL-3.0-only header on every Python file, and the maintainer's GitHub handle on the `LICENSE` copyright line.

## [0.15.14] - 2026-06-07

### Fixed
- **Claude Code quota no longer briefly drops to "--" when entering a new folder**: on the first status-line refresh of a new session, the data Claude Code sends may not yet include rate limits; the hook used to overwrite the status file wholesale with this incomplete data, wiping out the previously valid quota and briefly showing "--" plus "send a message to sync your quota" until you sent another message. The hook now preserves the existing complete quota when the incoming data is incomplete.

## [0.15.13] - 2026-06-06

### Fixed
- **Estimated cost now recomputes after a pricing update**: a cost computed with fallback prices was written back and cached onto usage entries, so it was never recomputed once real prices loaded — leaving cost figures persistently off (mainly for entries without a source cost, e.g. Codex). The estimate is no longer written back, so it reflects updated prices immediately.
- **Web panel no longer reloads endlessly when injection keeps failing**: if state injection failed repeatedly the panel would loop reloading; reloads per payload are now capped (WebContent-process crash recovery is unaffected).

## [0.15.12] - 2026-06-06

### Fixed
- **Fixed a file-descriptor leak from Codex SQLite connections not being closed after reads (#30)**: reading Codex's `logs_2.sqlite` / `state_5.sqlite` only ended the transaction without actually closing the connection, accumulating open file descriptors over long runs. Connections are now properly closed after every read.
- **Codex quota refresh is now applied before the history scan (#31)**: during background refresh, the Codex quota result is now applied to the main view synchronously before the project history scan runs, avoiding a brief display of stale quota.

## [0.15.11] - 2026-06-06

### Fixed
- **Web panel now recovers automatically after its render process crashes (#29)**: the WKWebView's web content process can be terminated on its own while the app itself keeps running, leaving the panel blank/grey until the whole app is restarted. The panel now detects content-process termination, reloads, and re-applies the last payload to recover; it also reloads and retries when JavaScript state injection fails.

## [0.15.10] - 2026-06-05

### Added
- **New "Insights" section in the report**: below the usage cards, a few local-rule highlights that the raw cards don't show — period-over-period change, the single heaviest spike day, a notable shift in model/project share, your pace, and one matching suggestion. At most five lines, with no fact repeated. Computed entirely on-device: no network, no API, no reading of conversation content.

## [0.15.9] - 2026-06-05

### Fixed
- **Menu bar / report no longer fail on non-ASCII (e.g. Chinese) project paths**: a .app launched by double-click has no locale set, so resolving project names via `git` decoded its output as ASCII and raised `UnicodeDecodeError` on paths containing Chinese/Japanese/Korean/accented characters. This affected `history_loader`/`codex_loader` (live menu bar) and `persona_loader` (Usage Habits), leaving the report's "Usage Habits" section blank for non-today ranges. `git` output is now always decoded as UTF-8, so paths in any language work.

## [0.15.8] - 2026-06-05

### Fixed
- **Codex "Session (5h)" quota no longer blanks out when the window expires**: after the 5-hour window resets, the session used to show blank (`--`), inconsistent with the Claude side; it now shows 0% like Claude. The CLI and menu bar now read rate limits from the same source, so their numbers no longer disagree.

### Other
- `doctor` now reports Codex diagnostics: latest session-log age, `logs_2.sqlite` rate-limit row count, `state_5.sqlite` status, and whether 5h / weekly quota data is currently available — making "why isn't it detected" easy to diagnose.

## [0.15.7] - 2026-06-04

### Fixed
- **Menu bar no longer blanks out when a refresh fails (#27)**: follow-up to #25. Local project usage / today's stats / the status line are now loaded *before* the remote quota fetch, and preserved when that fetch fails, so the view no longer flashes empty. Alert (NSAlert) creation or icon-setup failures now fall back to a safe no-op instead of interrupting the menu bar update.
- **Project Usage "30d" report aligns with a rolling 30 days (#28)**: generating a report from the menu bar's "30d" Project Usage range previously mapped to "this month" (1st of the month to today), which didn't match the labeled rolling 30-day range. It now maps to the report pipeline's `last30` (the last 30 days).

### Docs
- Landing page theme showcase refreshed, feature icons and hero banner updated, and a panel gallery added to the READMEs.

## [0.15.6] - 2026-06-03

### Changed
- **New cyberpunk-cat app icon**: replaces the teal-paw placeholder with the real usage icon (a cyberpunk-style cat). It ships with the `.app` starting this release, so the new icon shows in the Dock / Finder / menu bar after install.
- **README onboarding improvements**: (1) a top-level Quick Start that lifts the one-line Homebrew install up to where you can copy-paste it without scrolling; (2) a Star History chart at the bottom.

## [0.15.5] - 2026-06-03

### Changed
- **Color Claude / Codex brand icons in the menu bar**: the menu bar previously marked each service's usage with emoji (🐾 for Claude, 📜 for Codex). It now shows the official Claude and Codex brand icons in color, which read more clearly on both light and dark menu bars.

## [0.15.4] - 2026-06-03

### Fixed
- **Panel load failures no longer degrade to a silent grey window**: when the popover's embedded web panel fails to load, it previously fell back to a blank dark window with no explanation. It now shows a native error view with the error detail and a GitHub report link, and logs navigation failures / render timeouts under `USAGE_DEBUG=1` for easier diagnosis.

## [0.15.3] - 2026-06-02

### Fixed
- **Codex quota no longer blanks out on refresh errors (#25)**: follow-up to #24. When the later refresh stage (history parsing) failed, the error state reset the Codex session/weekly rows to blank, overwriting the quota that had already been loaded at the start of the refresh. The error path now preserves those already-loaded Codex rows, so they no longer flash empty.

## [0.15.2] - 2026-06-02

### Fixed
- **Steadier background refresh**: file-change–triggered refreshes are now always marshalled to the main thread, and the refresh routine has an outer guard so it can't get stuck in a state where it never refreshes again.

### Performance
- **Lighter refresh when sessions pile up**: history change-detection narrowed from scanning all of `~/.claude` to the `~/.claude/projects` it actually reads; Codex recent-session enumeration now walks the dated folder structure and scans only what's needed (skipping hidden files like `.DS_Store`) instead of rglob-ing the whole tree on every refresh.
- **No stall on first launch / offline**: the pricing-table download moved to the background; cost calculation always uses the local cache or built-in fallback first and auto-refreshes once the download lands. A long-running app also refreshes pricing in the background after the cache expires.

## [0.15.1] - 2026-06-02

### Fixed
- **Codex quota shows fresher, more accurate numbers (#24)**: (1) the menu-bar Codex quota now updates at the very start of each refresh instead of waiting for the slower history pass; (2) SQLite and JSONL sources are merged per window (5-hour / weekly) instead of picking one whole source, so a just-hit 100% limit is no longer overwritten by an older 80% snapshot; (3) small usage shows a fractional percentage instead of rounding to 0%; (4) the refresh timer uses the configured interval instead of a hard-coded 300s; (5) FSEvents-triggered refreshes queue instead of being dropped while one is in flight; (6) if the Claude Code read fails mid-refresh, the already-loaded Codex percentage is preserved instead of flickering away.
- **Stale "🆕 update available" badge no longer lingers after upgrading**: the cache cleanup previously ran only inside the update-check path, so the badge stuck until the app restarted; it now compares the installed version on every timer refresh and clears as soon as you're current.

## [0.15.0] - 2026-06-01

### Added
- **Quota usage notifications (opt-in, off by default)**: fires a macOS system notification when usage approaches a threshold, runs out, or recovers ("Almost out / Quota is empty / Quota is back"). Covers both session and weekly quotas for Claude Code and Codex; each threshold alerts once and re-arms after the quota resets. Controlled by one menu toggle; notification text is localized across all five languages in `i18n.json`. Triggered from the existing on-disk usage snapshot — **no network, no API calls**. The packaged `.app` now bundles the UserNotifications framework so alerts are delivered.
- **Pace indicator**: the burn-rate warning line ("at current pace, empty in X") now appends whether you're running some multiple faster than your personal average, or under it — so you can tell at a glance if you're burning hotter than usual.

### Fixed
- **Ignore echoed Codex quota queries (#23)**: in some cases Codex echoes a prior quota query verbatim; older versions treated these echoes as new messages and let them flood the window. They're now detected and skipped.

## [0.14.2] - 2026-06-01

### Changed
- **HTML report merges "Your subscription" and "By tool" into "Your tools"**: the two panels used to describe the same Claude Code / Codex tools separately. Now there's one card per tool — the plan badge and subscription start date sit alongside the share / tokens / cost stats under a single shared header, dropping the duplicate block.
- **Top KPI cards rebalanced**: the TOKENS column now gets the widest slot so the full number (e.g. `2,364,752,661`) never truncates or overflows at any window width, with `tabular-nums` for cleaner digit alignment.

### Docs
- **README overhaul (EN/繁中)**: privacy / requirements and quick start moved to the top, the three install methods presented on equal footing, feature bullets and punctuation trimmed, and the developer guide moved to `docs/DEVELOPMENT`.

## [0.14.1] - 2026-06-01

### Fixed
- **Codex quota stuck on stale values**: `load_rate_limits()` returned as soon as SQLite (`logs_2.sqlite`) had any data, never comparing the newer `rate_limits` in `~/.codex/sessions/*.jsonl`, so the menu bar stayed pinned to the previous day's quota. It now reads both SQLite and JSONL and picks the newest valid entry by `updated_at`, keeping the prior SQLite-preferred behavior when timestamps are equal.

## [0.14.0] - 2026-06-01

### Added
- **"Usage Habits" section in the HTML report**: fully local, zero API. The analysis report now shows a full-width 24-hour activity histogram of when you work, highlighting your peak hour with a plain-language summary ("You most often work with AI around HH:00 and HH:00"). Data comes from the message timestamps in your local Claude Code logs (user / assistant messages only) — **never the conversation content**. Parsing lives in a standalone `persona_loader.py` with a 300s TTL cache.
- **"Stale data" hint on the Codex card**: when the local Codex usage snapshot is older than 15 minutes, the classic panel's Codex card shows an "about N minutes ago" tag plus an info (ⓘ) tooltip. Unlike Claude Code, Codex has no live status-line hook, so its usage numbers come from session logs it writes only intermittently and can lag your real account; the tooltip also explains that staying offline is a deliberate choice so it never burns your tokens. Built from the existing `rate_limits.updated_at` — **no network, no API**.

## [0.13.0] - 2026-05-31

### Added
- **"Progress Concierge" feature** (menu label: "Resume Last Session"): fully local, zero API. When you open a new Claude Code session (`startup` / `/clear`), it automatically hands your last progress to the AI — no need to re-explain. A single menu toggle (off by default, opt-in) installs a Claude Code SessionStart hook (`usage_session_resume.py`, stdlib-only so it runs under macOS's bundled Python 3.9) that reads the project's previous session for **your last request + the commits made + any unfinished todos (if TodoWrite was used)**, assembles a resume prompt, injects it at the start of the new session, and asks Claude to open with "🐾 Picked up where you left off — let's keep going!" so you know it took effect. Wording lives in `i18n.json` (written to a sidecar at install time so the hook stays single-sourced); `setup_hook` handles install/remove/backup/self-heal. The menu item carries a tooltip with the full explanation.
- **Dedicated app icon**: replaces py2app's default rocket; NSAlert dialogs now use the brand icon too (via `setIcon_`).

### Changed
- **Slimmer menu**: the 9 panel themes are collapsed into a "Panel theme" submenu, so the menu is no longer dominated by a long inline list.

### Fixed
- **Broad robustness hardening**: systematically hardened every entry point that reads user files on disk against bad UTF-8, bad JSON, and type drift (numeric strings, non-dict, non-str fields) — covering `setup_hook`, `codex_loader`, the Codex / Claude / rate-limit adapters, the statusline, the history loader, subscription reads and JWT decoding, and the tips loader.
- **WebKit panel fallback**: registered the missing `evaluateJavaScript` block signature on the `loadBundle` fallback path.

## [0.12.1] - 2026-05-29

### Changed
- **File-level cache for the HTML report loaders**: `adapters/claude.py` and `adapters/codex.py` gain an `mtime`+`size`-keyed LRU cache (matching `history_loader`), so generating a report no longer re-parses every JSONL log on each run; the Codex adapter shares one cache between `load_entries` and `load_rate_limits`. Whole-file `OSError` / `PermissionError` / `sqlite3.Error` are now printed to stderr when `USAGE_DEBUG=1` (per-line `JSONDecodeError` stays silent).
- **mypy `--strict` now covers the whole codebase**: removed the mypy exclude for `adapters/`, `analyzer/`, `ui/` and `usage_cli.py` (a ~35% type-checking blind spot), added the missing generics and function annotations, and switched `_group_by_agent` to a PEP 695 type parameter. `mypy --strict` now checks all 70 source files.
- **Three cross-module functions in `adapters/claude.py` are now public API**: `get_claude_dirs`, `extract_project_from_dir`, `parse_jsonl` (previously underscore-private), dropping the matching `# type: ignore[attr-defined]` in `analyzer/reporter.py`.

### Fixed
- Removing the mypy exclude surfaced and fixed a few latent issues: a redundant `parsed_entries` re-annotation left over from the cache change in `adapters/claude.py`, the `agent` loop variable reused with two different types in `analyzer/reporter.py` (inner accumulator renamed `agent_totals`), and a redundant `cast` in `menubar.py`.

### Tests
- Added coverage for `_apply_sort` with the `"time"` sort key (which maps to `None` and is handled per-command).
- Added an i18n key-parity test asserting all five `i18n.json` language sections share the same key set, so a forgotten translation fails CI instead of silently falling back to English.

## [0.12.0] - 2026-05-29

### Added
- **"Your subscription" section in the HTML report**: auto-detects Claude (plan + subscription start date) and Codex (ChatGPT plan + subscription start date) from the local OAuth account files. Only the plan name and start date are read — tokens, emails and other secrets are never touched. When sharing the report, the subscription date is masked together with the "Hide project names" toggle. Adds the `subscription.py` module and its tests.
- **Project-share donut chart in the HTML report**: pure-SVG (zero external deps) breakdown of token share per project; the top 6 projects get their own colour, the rest fold into "Other", and the centre shows the total.
- **"Claude vs Codex" comparison section in the HTML report**: surfaces the per-agent usage (tokens / share / cost) that `build_report_data` already computed but never displayed.

### Fixed
- **Double-counted report cost**: `build_report_data` summed cost once over all entries and then recomputed it per entry inside the loop — effectively doubling the work on large datasets. Now accumulated once inside the loop.
- **Duplicated clipboard code in the report's "copy command" button**: the tip-copy button now reuses the shared `copyText()` helper instead of re-implementing the legacy-browser fallback.
- **Hard-coded TWD rate**: the USD→TWD estimate in the report is now a named `_USD_TO_TWD` constant with a note that it is a display estimate, not a live FX rate.

## [0.11.19] - 2026-05-29

### Added
- **"Hide Codex Section" menu toggle**: the menubar gained a "Hide Codex Section" option that collapses the Codex card across all 9 HTML panels and shrinks popover height per-panel. The preference persists via `NSUserDefaults` so it survives restarts. i18n keys added for all 5 locales. (PR #19, thanks @RayCHWong for the first-time contribution)

### Fixed
- **`HTMLPanel.codex_card_height` is now a required keyword-only argument with no default**: previously the parameter had a `192.0` default, so a new panel that forgot to set its height in `panels/__init__.py` would silently fall back to the default — the Codex card would render at a height that doesn't match the rest of the panel without raising any error. Now declared as `*, codex_card_height: float` (keyword-only, no default), so any missing call site raises `TypeError` at import. All 9 existing panels already pass it by keyword and are unaffected; added `test_html_panel_requires_explicit_codex_card_height` to lock the contract.

## [0.11.18] - 2026-05-28

### Changed
- **Statusline progress bar visual refresh**: progress bar characters switched from `█░` to `■□` (filled / hollow squares), and the color palette moved from standard ANSI green/yellow/red (32/33/31) to 256-color teal/orange/dark-red (42/214/160) for stronger contrast around the 50% threshold — safe / warning / danger states are now distinguishable at a glance. Changes confined to `usage_statusline.py` (`progress_bar()` and `color_by_pct()`); HTML reports and the TUI progress bars are unaffected.

### Docs
- **Traditional Chinese default panel screenshot refreshed**: `docs/繁體中文面板.png` updated to reflect the latest UI (new "Report / Terminal" toggle, per-project cost display, footer attribution).

## [0.11.16] - 2026-05-27

### Fixed
- **Codex usage panel no longer falls back to `--` after a burst of short sessions**: `codex_loader.load_rate_limits()` only scanned the 5 most recent jsonl files via `_recent_jsonl_files()` to find rate_limits. Codex CLI (observed on 0.134.0) writes `payload.rate_limits == null` for short or interrupted sessions (a quick `codex exec` run, Ctrl-C, etc.); when the latest 5 sessions all fall into that bucket, the genuinely-valid prior session gets evicted from the lookup window and the entire Codex block in the popover / TUI renders as `--`. The scan window is widened from 5 to 30 (covers a typical 1–2 day usage range); the first non-null result still early-returns, and the `primary.used_percent` / `secondary.used_percent` parsing path is unchanged. The new Codex CLI 0.134.0 schema fields (`limit_id`, `limit_name`, `credits`, `plan_type`, `rate_limit_reached_type`) are deliberately not parsed — UI doesn't use them. Three new tests cover the "5 null then 6th valid", "all 30 null returns None", and "pick most recent valid" scenarios.

### Fixed
- **Dashed Claude Code project names now decode correctly**: `history_loader._project_from_path` previously replaced every `-` in the encoded directory name with `/`, so `Desktop-claude-tutorial-video` would become `/Desktop/claude/tutorial/video` — a non-existent path. `resolve_project_name`'s fallback then took the last segment, mis-labeling the project as `"video"` instead of `"claude-tutorial-video"`. The decoder now tries the all-slash candidate first; on miss, it DFS-walks the segments, joining adjacent ones with `-` and preferring whichever variant actually exists on disk. When nothing matches, the encoded name (minus the leading `-`) is kept as-is so dashes round-trip (`plain-project` stays `plain-project`). For most users, the JSONL `cwd` field already overrides the project name, so this primarily fixes older entries that lack `cwd`.
- **TUI language detection routed through `usage_lang.detect_lang`**: `tui.py` had its own detector that only returned `zh-TW` or `en` (treating simplified Chinese, Japanese, and Korean as English), and ignored `USAGE_LANG` / `TT_LANG` / `LANG` entirely. The menubar already used `usage_lang.detect_lang()`, so the same machine could show Japanese in the menubar and English in the TUI. The TUI now shares the same detector — all five languages render consistently.

### Internal improvements
- **LRU cap on history / codex loader caches**: `_file_cache` and `_jsonl_cache` were unbounded module-level dicts. As `~/.claude/projects/` and `~/.codex/sessions/` accumulated more jsonl files over time, the menubar's resident memory grew without bound — parsed `UsageEntry` lists never got released. Both caches are now `OrderedDict`s with a 512-entry ceiling: cache hits `move_to_end` to mark MRU, inserts on a full cache `popitem(last=False)` the oldest. The mtime/size invalidation logic and codex_loader's `entry.model` rebind on cache hit are unchanged.

### Development
- **Significantly expanded test coverage**: previously undercovered modules `setup_app` / `ui/tables` / `usage_cli` now have direct unit tests; the suite grew from 234 to 363 tests. No production code was changed.

## [0.11.14] - 2026-05-27

### Fixed
- **Stale update badge clears immediately after upgrading**: `usage_statusline.py:_read_update_hint` only compared the cached `current_version` against `latest_version` without consulting the actual running version. The menubar app's 24h dismiss cooldown returned early before refreshing the cache, so a user already on v0.11.13 would keep seeing "v0.11.5 available" until cooldown expired. `_check_update_in_background` now refreshes `current_version` in the cache on startup (even during cooldown), and if the running version has caught up to `latest_version`, both fields are leveled so the badge disappears immediately.

### Changed (community contributions)
- **Codex usage bucketed by token_count deltas (@ericweichun, #11)**: `analyzer/reporter.py`'s fast path previously parsed Codex `.jsonl` files to extract a cumulative snapshot keyed by session-start timestamp, which diverged from the popover (which uses `codex_loader.load_entries` with per-event delta logic). The reporter now shares the same loader, so today/week/month reports match the popover exactly. Added a reporter-layer test exercising a cross-day cumulative Codex session to verify only the current-day delta is counted.
- **All-Time reports tied to the project range selector (@ericweichun, #15)**: v0.11.6's analyze-bridge refactor left out the All-Time period, so clicking All-Time showed 720h cached data instead of true all-time. The bridge now maps `projectRange === "all"` through `_analysis_period_from_project_range("all") → "all"`, and project history loads with `hours_back=0` for true all-time data. All 9 panels gained a `projectRange === "all"` branch; `project_range_all` i18n keys added across all 5 locales.
- **Manual refresh button queues while busy (@ericweichun, #12)**: previously, pressing refresh while one was already running silently dropped the second request. Now a single follow-up is queued, and the completion `finally` block runs in order: `codex_model = result.get("codex_model", "unknown")`, web language injection, clear the busy flag, then drain one queued refresh.
- **Setup guidance made agent-neutral (@ericweichun, #16)**: the setup button previously gated on `~/.claude/` existence, hiding it from Codex-only users. The check is now "any status-line target available" (`~/.claude/` or `~/.codex/config.toml`); the existing `setup_hook.setup()` flow already auto-detects which agent to configure. Both README variants (zh-TW + en) reworded to agent-neutral phrasing; ja/ko `hook_not_installed` translations filled in.

## [0.11.13] - 2026-05-27

### Changed
- **Removed Codex model footer from popover**: the "· model: gpt-5.5" suffix added in v0.11.6 (`menubar.py:868-870`) misled users into thinking the model was being used *right now*, when in fact it reflects the model of the most recent Codex session with rate_limits data — possibly hours old. Without a timestamp context, this information is noise that can't be acted on. TUI model displays (`ui/tables.py:818,857`) are kept since they live inside different contexts (active session block / idle panel). The `model_label` i18n key and `CodexRateLimits.model` field are preserved; only the popover footer concatenation is removed.

## [0.11.12] - 2026-05-27

### Changed
- **Hook self-heal: broken installs fix themselves, silently**: every startup now runs `setup_hook.self_heal()`, which silently repairs three clearly-safe scenarios: (1) first-run (`is_setup()==False` and no `statusLine` key in settings) → invokes `setup()`; (2) hook script version is out of date (`needs_update()==True`) → `update_hook()`; (3) settings points to a missing hook file with state `us-direct`/`us-forwarder` → re-runs `_copy_hook_script()` + `_copy_forwarder_script()`. When state is `external`/`legacy-tt`, all three skip (no silent override of third-party tools). Each action appends to `settings["usage"]["selfHealLog"]` (FIFO, 20 entries). Failures are swallowed; stderr is printed only when `USAGE_DEBUG=1`.
- **Coexistence prompt consolidated**: when an external statusLine tool is detected, usage shows a single NSAlert with two buttons ("Enable Coexistence Mode" / "Keep Current Setup"). Either button sets `settings["usage"]["forwarderModePromptDismissed"]=True` and the prompt never appears again. Replaces the previous three-button repair dialog in `main.py:health_check()`; the "remind me later (24h cooldown)" path is removed. Users who previously chose "Do Not Ask Again" on the old dialog will be re-prompted once (one click resolves it).
- **`--doctor` hidden CLI flag**: `python3 main.py --doctor` prints a plain-text diagnostic report (English-only for easier GitHub issue searches) covering hook state, version, script file status, status file mtime, external hook detection (recognizes `ccusage` / `lord-kali` keywords), forwarder prompt ack state, last 5 self-heal log entries, and Codex sessions scan count. Hidden from `--help` via `argparse.SUPPRESS` so it doesn't distract typical users. New `doctor.py` renderer module.

### Changed
- **Weekly burn warning no longer over-reacts to short bursts**: previously the weekly warning extrapolated from the most recent 10-minute sample window, so a single large prompt could trigger a scary "8 hours until empty" warning that vanished once the user took a break. The weekly warning now uses a 30-minute sample window with a 30-minute minimum span, requiring sustained high usage for at least half an hour before triggering. Session warnings keep the 10-minute window (session resets are frequent, can't be too strict). `burn_rate.ROLLING_WINDOW_SECONDS` was raised from 15 to 60 minutes so the longer window has enough history.
- **Burn warning text now says "at current pace"**: all 5 languages' burn warning strings now explicitly include "按目前速度 / At current pace / 現在のペース / 현재 속도", making it clear that this is a momentary extrapolation rather than a stable prediction.

## [0.11.10] - 2026-05-27

### Fixed
- **"Launch at login" toggle now takes effect immediately, no reboot needed**: `login_item.enable()` / `disable()` now invoke `launchctl bootstrap gui/<uid> <plist>` / `launchctl bootout gui/<uid>/<label>` in addition to writing/removing `~/Library/LaunchAgents/com.lollapalooza.usage.plist`, so launchd learns about the change right away. Previously only the plist file was touched, so the toggle did nothing until the next reboot, and disabling left a KeepAlive orphan process behind. `launchctl` "already bootstrapped" (exit 17) and "not bootstrapped" (exit 113) are treated as success; other failures log a warning without affecting the plist operation (signatures stay `() -> None`).

## [0.11.9] - 2026-05-27

### Fixed
- **TUI session table no longer crashes on `cost_usd=None`**: widened `ui/tables.py:_fmt_cost` to `float | None` so entries written without a cost (a known path on the Codex side) now render as `--`, matching the popover-side behavior in `panels/web_panel.py`. Previously the `>=` comparison raised `TypeError` and broke the whole table.
- **Update check now handles pre-release versions**: `update_checker._parse_version` now strips pre-release / build suffixes via regex, so `0.11.0-beta.1` / `0.11.0+build.5` no longer return `None` and no longer make `compare_versions` raise. Beta testers receive update prompts correctly. No new package dependencies were added.
- **Pricing falls back to a stale cache when offline**: the fallback order in `pricing.py` is now fresh cache → network fetch → stale cache → hardcoded fallback. Previously a >7-day-old cache combined with no network dropped straight to the hardcoded prices, skewing cost estimates; the real (if stale) historical cache is now preferred.

## [0.11.8] - 2026-05-27

### Changed
- **git worktree entries collapse into the main project**: running Claude Code or Codex inside a worktree (a duplicate working tree of the same repo) no longer splits `usage` and `usage-fix-bug` into two separate rows in the HTML report and TUI ranking. They are now grouped under the main worktree's directory name. A new `project_resolver.py` module (stdlib only, 3-second timeout, falls back to the previous basename behavior when git is unavailable) is shared by `history_loader.py` and `codex_loader.py`. Seeing historical totals merge on first upgrade is the intended behavior.

## [0.11.7] - 2026-05-27

### Changed
- **Pricing cache moved under `~/.usage/`**: the LiteLLM pricing cache now lives at `~/.usage/pricing_cache.json` instead of `~/.claude/pricing_cache.json`, following the principle that usage-owned state belongs in its own directory. The legacy path stays as a read-only fallback for seamless migration. Thanks @ericweichun.

### Fixed
- **Explicit `usage report --help` and unknown-option handling**: previously the CLI silently ignored unknown report options and `--help` still triggered agent detection. Now `--help` returns the help text immediately and unknown options error out cleanly. Thanks @ericweichun.

## [0.11.6] - 2026-05-27

### Added
- **Codex model shown in the popover footer**: the footer now displays the currently detected Codex model; when no model data is available it falls back to `unknown` instead of leaving the state blank.

### Changed
- **Analysis report period follows the Project Usage range**: the Report button now switches output periods with the current project range, mapping 1d to today, 7d to week, and 30d to month. No new UI was added; it uses the existing range control.

### Fixed
- **Japanese / Korean Codex model labels completed**: added the missing ja / ko `model_label` translations so footer model information no longer renders blank in Japanese and Korean UIs.

### Performance
- **Codex today / week / month reports now use tail scanning**: users with many sessions no longer wait for a full history scan when opening reports. Today reports drop from roughly 7 seconds to the 0.03-second range, with week / month benefiting from the same path.

## [0.11.5] - 2026-05-26

### Added
- **Terminal toggle button now changes background when enabled**: previously only the `✓` check mark indicated that the statusLine hook was active; now the button background tints with each panel's accent color too, so the on/off state is obvious at a glance.

### Changed
- **Friendlier button labels for non-developers**: "Analyze" → "Report", "CLI" → "Terminal" (with per-language translations: 終端 / ターミナル / 터미널 / 终端). All five languages updated together.
- **All buttons now have hover feedback**: previously only "Refresh Now" reacted to mouse hover; "Quit", "Switch Panel", "Today", "Report", "Terminal" looked disabled. Hover now produces visual feedback at a graded intensity (primary > secondary > switch).
- **Classic panel large visual refinement**: pushed towards a "macOS system tool" feel — card corners 18→8, tightened spacing, progress bars gained inset track shadow and outer glow, projects list got a relative-share comparison bar (top-3 ranks emphasized), footer status became chip pills, brand-color accent stripe added on the left, brand icons gained background tint and glow.
- **Six themed panels adopt the same UX trio** (matrix / win95 / newspaper / aquarium / cloud_observation / prism_arcade / black_hole): comparison bars, Terminal active-state coloring, button hover. Each panel's own theme art is preserved in full (Matrix green / Win95 pixel / newspaper print / aquarium ripple / cloud / prism rainbow / black-hole orange).
- **Landing page panel gallery expanded from 6 to 9 themes**: added aquarium / prism_arcade / black_hole; classic now uses its own screenshot instead of borrowing `popover.png`.
- **Refreshed all 9 panel screenshots (zh-TW & en)** in the README and on https://aqua5230.github.io/usage/.

### Fixed
- **Analysis reports now follow the menu bar popover language**: clicking Report (formerly Analyze) now passes the menu bar's current language into HTML report generation instead of redetecting from environment variables only, avoiding English fallback when LaunchAgent does not set `LANG`.
- **Visible popovers are repositioned when switching panels**: changing the active theme/panel while the popover is open now closes the old popover, rebuilds the content and size, then shows it again to avoid transient indentation or sizing glitches.
- **Codex project usage and analysis reports now share one counting path**: when the same Codex session appears in multiple JSONL files, usage keeps the newer cumulative token entry; analysis reports now reuse `codex_loader.load_entries()`, and Project Usage includes Codex sessions so the app and report do not disagree for the same local data. Project Usage's Today range now matches the footer's local calendar day, and the footer no longer reloads Codex when the caller already supplied Codex entries.
- **Project Usage header truncation fixed across all 9 panels**: classic & matrix were patched by @ericweichun (#9); this release completes the remaining six (win95 / newspaper / aquarium / cloud_observation / prism_arcade / black_hole). All now use a 2-row grid (icon + title on top, three buttons evenly distributed below) so English "Project Usage" and longer Japanese/Korean titles no longer clip.
- **macOS now opens analysis reports with `/usr/bin/open`**: previously `webbrowser.open()` constructed a `file://` URI, which some browsers refused for paths containing spaces or CJK characters. Switching to `/usr/bin/open` with the resolved path is more reliable. Thanks to @ericweichun (#9).
- **Matrix panel footer clipping**: the ASCII border + raindrop background made the content taller than the default 812 panel height, clipping the "Refresh Now / Quit" buttons. Raised to 880.
- **win95 / newspaper "Resets in X" text was glued to the card edge**: bumped win95 panel height 768 → 800, newspaper → 850, and added padding-bottom to the Claude/Codex card's `.row:last-child`.
- **Four grid panels (aquarium / cloud_observation / prism_arcade / black_hole) — Projects row layout rebuilt**: the original row-as-mini-card design (border + radius + background) fundamentally fought with the new column-spanning comparison bar (the bar always glued to the row card's bottom border; padding / margin / grid-template-rows tweaks all failed). Switched to flat rows with border-top dividers (same as classic), preserving each panel's theme color on the rank chip and background. Also removed the comparison bar from these four panels (grid + row-card + spanning bar is fundamentally conflicting; ROI too low). The other four panels (classic / matrix / win95 / newspaper) keep their comparison bars.

## [0.11.4] - 2026-05-25

### Added
- **statusLine shows an "update available" hint**: after every successful update check, menubar writes the result to `~/.claude/usage-preferences.json` under `last_update_check`. statusLine reads this and renders `🆕 vX.Y.Z available` (cyan) on the model line when a newer version is cached, the cache is fresh (<30 days), and the version isn't on the user's skip list. New `update_available_suffix` translation across all 5 languages (zh-TW「可更新」/ zh-CN「可更新」/ en「available」/ ja「更新あり」/ ko「업데이트」).

### Changed
- **statusLine context-window label format**: `對話窗(1.0M):[bar]` → `對話窗:[bar] 15% / 1.0M`. The capacity moves from a middle parenthetical to a right-aligned suffix, reading more naturally as "15% of 1M".
- **statusLine fast-mode display flipped**: previously both states showed a label (`⚡Fast` vs `/nofast`); now only the *on* state shows `⚡Fast`, off renders nothing — like an AC unit's indicator light: the light *being on* is the signal.
- **statusLine percentages now share the bar color**: previously rendered in neutral gray; now matched to the bar's warning color (yellow / green / red). The number alone tells you the warning level at a glance.
- **statusLine `(X left)` no longer dimmed**: previously rendered with ANSI dim, hard to read on dark terminal backgrounds. Removed dim; parentheses alone now carry the "supplementary info" semantic.

## [0.11.3] - 2026-05-25

### Fixed
- **Read-only CLI commands silently mutated user settings**: `usage daily` / `report` / `sessions` / `dashboard` and other read commands unconditionally called `setup()` or `update_hook()`, potentially writing to `~/.claude/settings.json` or `~/.codex/config.toml` on every invocation. Fix: only `setup` / `unsetup` mutate user settings; other commands now show a one-line "Hook not installed. Run: usage setup" hint when the hook isn't installed.
- **Opus 4.6 / 4.7 cost was underestimated 3× on offline cold start**: `pricing.py`'s fallback table listed Opus as `5e-6 / 25e-6` (input / output per token), but the published Anthropic rate is `15e-6 / 75e-6`. Affected scenario: no pricing cache *and* LiteLLM live fetch fails. Users with network access or a cached price table are unaffected.
- **`adapters/codex.py` sqlite connection leak**: `_load_thread_models()` wrapped the work in `try / except`, but `conn.close()` ran *after* `execute().fetchall()` — any exception in between left the connection dangling. Now uses `contextlib.closing()` to guarantee release.
- **Mid-write crash could leave `~/.codex/config.toml` truncated**: `setup_hook.py`'s `_setup_codex` / `_unsetup_codex` used plain `write_text()`, so a crash or kill during setup could corrupt Codex config. Now uses `mkstemp + os.replace` atomic write, sharing a single module-private helper with Claude settings.

### Changed
- **`analyzer/cost.py` removed**: it was a weakened duplicate of `pricing.py` — bidirectional substring model matching (prone to misclassification), no cache TTL, and an SSL-cert-verification-disabled fallback when fetching the price table (a security concern for cost data). `analyzer/{aggregator,blocks,reporter}` now import `pricing.calculate_cost` directly; the latter accepts a `typing.Protocol` so both `history_loader.UsageEntry` and `adapters.types.UsageEntry` work. Net 76 lines of duplicate cost-calc code removed.

## [0.11.2] - 2026-05-25

### Fixed
- **`usage_cli.py` crashed on every first run** (thanks @will30-blockchain — [#7](https://github.com/aqua5230/usage/pull/7)): `setup(auto=True)` passed a non-existent keyword argument to `setup_hook.setup()`, causing a `TypeError` on any fresh install or after `unsetup`. Users who already had the hook installed were unaffected. Fix: drop the stale `auto=True` kwarg.

### Performance
- **Incremental JSONL parsing**: `history_loader` and `codex_loader` now maintain module-level mtime+size caches and skip re-parsing files whose content hasn't changed, significantly reducing per-refresh disk I/O.
- **Parallel hook forwarding**: `usage_statusline_forwarder` now dispatches all hooks concurrently via `ThreadPoolExecutor`; a single slow or timing-out hook no longer stalls the others. Worst-case latency drops from `n × 5s` to `5s`.
- **Multi-session write protection**: `usage_statusline.py`'s `save()` now acquires `fcntl.LOCK_EX` before writing, preventing concurrent Claude Code sessions from clobbering each other's data.
- **Python path resolution**: `setup_hook` now uses `_find_system_python()` when building hook commands — preferring the bundled `.app` Python, then `/usr/bin/python3`, avoiding the broken Xcode stub that `shutil.which("python3")` can resolve to after an Xcode update.
- **FSEvents-driven UI refresh**: `menubar` now uses a CoreServices `FSEventStream` (via ctypes) to watch `~/.claude/`. Changes to `usage-status.json` trigger `_refresh()` immediately, cutting update latency from up to 60 seconds to milliseconds. `NSTimer` is demoted to a 300-second fallback; silently degrades to timer-only mode if CoreServices is unavailable.

## [0.11.1] - 2026-05-24

### Fixed
- **[P0] Released `.app` crashes on launch on macOS Sequoia / arm64** (thanks @cmhcm — [#6](https://github.com/aqua5230/usage/pull/6)): all three prior releases (v0.10.0 / v0.10.1 / v0.11.0) are affected. Root cause: in py2app builds `i18n.py` is compiled into `lib/python313.zip` but `i18n.json` lives in `Contents/Resources/`. The old `Path(__file__).with_name("i18n.json")` resolved to a path *through* the zipfile and raised `NotADirectoryError` on first read. Fix: new `i18n.packaged_resource_path()` helper prefers the `RESOURCEPATH` env var that py2app injects at launch (pointing at `Contents/Resources/`) and falls back to the source-adjacent path. All four packaged-resource callsites updated (`i18n.py` / `tui.py` / `main.py` / `menubar.py`). Source-mode runs are unaffected.

### Changed
- **Packaging metadata completed**: `pyproject.toml` `py-modules` adds the previously-missing `burn_rate` / `update_checker` / `tips_loader` / `usage_lang` / `usage_statusline_forwarder`, and `packages.find` `include` adds `panels*`. Non-editable installs now ship the full code.
- **`.app` license metadata aligned**: `setup_app.py` `NSHumanReadableCopyright` updated from the stale `MIT License` to `Copyright © 2025-2026 lollapalooza. Licensed under AGPL-3.0-only.`, matching what `pyproject.toml` declares.
- **`pricing_cache.json` path unified**: `analyzer/cost.py` now caches to `~/.claude/pricing_cache.json` (was repo root), matching `pricing.py`. A stray 1.1 MB orphan cache at repo root was removed.
- **Panel names go through i18n**: `panels/__init__.py` exposes an `i18n_key` per panel and i18n.json gains the missing keys across all 5 languages. The "Switch Panel" menu no longer mixes Chinese names into en / ja / ko UIs.
- **Status-file error messages go through i18n**: `usage_client.py`'s "status file not found" and "no quota data yet" hints now route through `_t()`, all 5 languages covered.
- **Analytics CLI read order matches the main app**: `adapters/rate_limits.py` previously only read `~/.claude/tt-status.json`; it now follows the same `usage-status.json` → `usag-status.json` → `tt-status.json` fallback chain as `usage_client.py`.
- **README documents the v0.11.0 update check + GitHub Releases as a network exception**: README.md / README.en.md both gain a new "update check" bullet and list the GitHub Releases API as the second of two network exceptions (the first remains the LiteLLM pricing table).

## [0.11.0] - 2026-05-24

### Added
- **In-app update check (Stage 1)**: On launch, usage pings GitHub Releases for a newer version (rate-limited to once per 24h so you're not nagged every time you open the app). When a newer version is found, an NSAlert shows the version + release notes with three buttons: **Download**, **Later**, **Skip this version**. "Download" opens the Release page in your default browser — manually replace the old `.app` with the new one. (Stage 2 will bring Sparkle-style auto download + replace.)
- **Two new entries in the "Switch panel" menu**:
  - **Automatically Check for Updates** (toggleable): unchecking it disables the launch-time auto check entirely; the manual entry below still works.
  - **Check for Updates Now**: manually triggers a check, bypassing the 24h cooldown and skip-version preference. If you're already up to date, an alert says so; on network error you see "Update check failed".
- Preferences are stored in the existing `~/.claude/usage-preferences.json`, with three new keys: `auto_update_check` (default true), `update_dismissed_at` (Unix timestamp), `update_skipped_version` (skipped version string).

### Changed
- `setup_app.py` now bundles `pyproject.toml` and `update_checker` into the py2app build — so the packaged `.app` can fall back to reading `pyproject.toml` when `importlib.metadata` can't resolve the version.

## [0.10.1] - 2026-05-24

### Fixed
- **Weekly burn-rate warning false positive**: Extrapolating the last 10 minutes of usage slope onto a 7-day weekly quota was too aggressive (e.g. 56% used → projected 5h50m to exhaustion → "Runs out in 5h50m (resets in 4d6h)" warning), since users don't sustain that rate 24/7. Fix: `_quota_row` gained a `warning_max_seconds` parameter, and the three weekly call sites pass a 24h ceiling — projections beyond 24 hours no longer trigger the warning. Session warnings are unchanged.

## [0.10.0] - 2026-05-24

### Added
- **HTML report Share button**: A new Share button in the top-right opens a file-share modal with two actions — "Download .html" and "Copy file path" — so you can send the report via AirDrop / Mail / Slack / iMessage to a colleague or manager. Recipients open it in any browser on mobile or desktop.
- **"Hide project names" toggle on download**: A checkbox inside the share modal (default ON, privacy-first) swaps every project name to `Project 1 / Project 2 / ...` before the HTML is serialized for download. The on-screen report is unaffected.
- **HTML report sponsor section reworked**: Two Ko-fi badges now flank the brand slogan `No cloud. No tracking. Just yours.` (kept in English across all five UI languages). The slogan carries a subtle wobble animation to draw the eye, and the GitHub link (github.com/aqua5230/usage) appears below.

### Changed
- **statusLine second line removed**: The cumulative token totals / cache / cost line has been dropped to simplify visuals. Key info now lives on line 1 (5h / 7d / Context window) and line 3 (session duration, model).
- **HTML report KPI card widths rebalanced**: tokens / cost are now wider; sessions / messages / active days narrower (grid ratio 1.5fr 1.4fr 1fr 1fr 1fr), preventing 9-digit token counts from wrapping.

### Removed
- HTML report footer line `usage · Local-first analytics · Data stays on device` — replaced by the GitHub link in the sponsor section.

## [0.9.1] - 2026-05-23

### Fixed
- **TUI polling never updated after first fetch**: a `continue` in `poll_usage` caused every timeout to jump back to the loop head, leaving the UI frozen at the initial state. Changed to `pass` so the polling path is actually reached.
- **Inconsistent env var name**: `USAG_FORCE_GROUP` (v0.1.x legacy prefix) renamed to `USAGE_FORCE_GROUP` to match all other env vars in the project.
- **Redundant filesystem scans per refresh**: `_refresh_in_background` was calling `history_loader.load_entries` four times per cycle (24h × 2, 168h × 1, 720h × 1). Now loads the 720h superset once and passes it down, eliminating the duplicate I/O.

### Changed
- `pricing.py` User-Agent updated from the stale `usage/0.2` to `usage/0.9`.
- `--setup` no longer prints a "no migration needed" message on clean installs.

## [0.9.0] - 2026-05-22

### Added
- **New "World Cup 2026" panel**: FIFA broadcast HUD style. Top-down green pitch with grass stripes, white field markings (halfway line, centre circle, penalty boxes, corner arcs), dark broadcast scoreboard showing Claude / Codex Session percentages as large numerals (38 px), bidirectional duel bar (Claude ← centre line → Codex) replacing the standard progress bar. Canvas animation: a pentagon-pattern football rolling in the lower pitch area, 12 stick-figure players (6 per team) roaming their zones — the nearest player chases the ball at 0.8 px/frame and kicks it on contact (60-frame cooldown per team), directing it toward the opponent's goal. Bottom section shows a MATCH STATS standings board. Triggers a golden GOAL! celebration overlay when either side's usage hits ≥ 85 %.

## [0.8.0] - 2026-05-22

### Added
- **New "Prism Arcade" panel**: deep purple-black background, Canvas conic rainbow halo rotating slowly, geometric prism shards (triangles/diamonds) drifting randomly, coloured light particles flickering, cards with holographic gradient borders (CSS background-clip technique), full-spectrum rainbow progress bars with sweep animation.
- **New "Black Hole" panel**: pure-black space background, Canvas 2D star field (120 stars with twinkling), rotating accretion disk (orange-yellow-white gradient ellipse, Doppler brighter-left/darker-right), photon ring, event horizon with blue-purple glow, orange particles orbiting the ellipse, amber glass cards.

### Fixed
- **Fix extra space at bottom of three panels**: added `flex: 1` to `.projects-card` in Aquarium, Prism Arcade, and Black Hole so content fills the full panel height.
- **Reduce card opacity in three animated panels**: card background opacity lowered from 0.5–0.75 to 0.14–0.28 in Aquarium, Prism Arcade, and Black Hole so the background animations show through more.

## [0.7.0] - 2026-05-22

### Added
- **New "Midnight Aquarium" panel**: sixth built-in panel with a deep-sea animation theme — Canvas 2D bubbles rising from the bottom (42 bubbles with random drift), 4 CSS jellyfish (floating up/down with cyan glow), bioluminescent particles in the background. Glass-morphism cards with backdrop-filter blur, progress bars with a sweeping light animation. Adds i18n key `panel_aquarium` (all 5 languages).
- **Fix .app language detection**: switched to `NSLocale.preferredLanguages()` instead of `currentLocale().localeIdentifier()` so the bundle language is no longer overridden by `CFBundleDevelopmentRegion = English` — Traditional Chinese users now see the correct UI language when launching the .app.

## [0.6.9] - 2026-05-22

### Added
- **New "Cloud Observation" panel**: fifth built-in panel with a weather-station visual — light blue sky gradient, white cloud layers (with `feGaussianBlur` soft edges), pale contour lines, and translucent glass cards. Light overall tone, with `backdrop-filter` letting the clouds peek through. Adds i18n key `panel_cloud_observation` (all 5 languages).

## [0.6.8] - 2026-05-22

### Fixed
- **Fix .app launch failure when i18n.json is missing**: py2app now includes `i18n.json` in the resource list, and the menu bar / Web panel loaders prefer the `.app` bundle's `Contents/Resources/i18n.json` before falling back to source-tree paths, preventing the `FileNotFoundError` that broke v0.6.0+ launches.

## [0.6.7] - 2026-05-22

### Fixed
- **Burn-rate warning false positives**: after v0.6.6 shipped, real-world testing showed the red warning firing at 1% / 14% / 36% used right after restart, because a 2-point slope based on only 2-3 fresh samples is unstable and low-percent forecasts have huge headroom regardless. Fix adds two guardrails: forecasting only runs when the last-10-minute window holds ≥ 5 samples spanning ≥ 5 minutes; the warning only replaces the reset line when the current percent is ≥ 50%. Otherwise the original "Resets in X" text stays.

## [0.6.6] - 2026-05-22

### Added
- **Burn-rate warning**: when usage projects you'll exhaust a quota before the window resets at your current pace, the normal "Resets in X" line is replaced by a red warning: "⚠ Empty in X (resets in Y)". When you're not burning hot, the panel looks exactly the same as before — no extra noise. Covers Claude Code Session / Weekly and Codex Session / Weekly (all 4 quotas), with theme-matched reds on Classic / Matrix / Newspaper / Win95. Internally it samples percent on a 15-minute rolling buffer and projects from the last-10-minute slope; samples are cleared on quota reset to avoid false alarms.

## [0.6.5] - 2026-05-22

### Added
- **Launch at Login toggle**: the panel-switcher menu (opened from the "Switch Panel" button) gains a checkable "Launch at Login" item. Ticking it makes usage start automatically at next login, so you don't have to relaunch it manually. The .app and source builds each generate the matching LaunchAgent plist; unticking only removes the plist — it never quits a running app.

### Changed
- README "Auto-start on login" section now documents the popover toggle (Traditional Chinese / English).

## [0.6.4] - 2026-05-22

### Added
- **Newspaper panel**: a fourth built-in panel recreating a vintage newspaper front page — aged newsprint background, serif ink type, double-rule page border, newspaper-style section headings, hairline row dividers, solid ink progress bars. Card layout and data logic match the Classic panel; only the CSS styling differs.

### Fixed
- **Traditional Chinese systems detected as Simplified Chinese**: `_detect_language()` read `NSLocale.languageCode`, which returns a bare `"zh"` with no region, so Traditional Chinese systems were normalized to Simplified. It now reads `localeIdentifier` (e.g. `zh_TW`), which keeps the region, so Traditional Chinese systems display Traditional Chinese correctly.

### Changed
- README panel section updated to show all four panels side-by-side (Traditional Chinese / English).

## [0.6.3] - 2026-05-22

### Added
- **Windows 95 panel**: a third built-in panel recreating the classic Windows 95 desktop — teal wallpaper, navy gradient title bars, grey 3D outset windows, chunked segmented progress bars, raised plastic buttons, Tahoma type.
- **Per-panel window size**: `HTMLPanel` gains `width` / `height` parameters so each panel can use a popover size that fits its content (default stays 364×812). The Windows 95 panel is more compact and uses 364×768.

### Changed
- README panel section updated to show all three panels side-by-side (Traditional Chinese / English).

## [0.6.2] - 2026-05-22

### Fixed
- **Matrix panel "Project Usage" folder icon missing**: each card carried an inline `style="--accent: var(--accent)"` — a self-referential cyclic CSS variable. Per the CSS spec, cyclic var() resolves to invalid-at-computed-value-time and unsets the property, so the inline SVG's `stroke="var(--accent)"` had no color and rendered transparent. Claude / Codex cards use `<img>` so they were unaffected, but the projects card's inline SVG folder icon disappeared. `--accent` is already defined on `:root` and inherits to all descendants, so the per-card overrides were meaningless — removing them restores the icon.

## [0.6.1] - 2026-05-22

### Added
- **Matrix panel**: a second built-in panel — black background, neon green type, falling digital rain. Card layout, progress bars, project ranking, and footer all match the Classic panel; only the palette and background differ. Toggle via the `⇄ Switch panel` button in the popover.
- README now shows Matrix panel screenshots (Traditional Chinese / English) side-by-side with Classic.

### Fixed
- Matrix panel title `line-height: 1` clipped CJK ascenders and the `text-shadow` glow (e.g. `專案用量`, `プロジェクト使用量`) at the card edge; bumped to `1.25` so titles render fully in all five languages and stay vertically aligned with the 30×30 icon.

## [0.6.0] - 2026-05-22

### Added
- **Multi-language UI (i18n)**: automatically detects the macOS system language and displays the interface in Traditional Chinese, Simplified Chinese, English, Japanese, or Korean. No configuration needed.
- **`USAGE_LANG` environment variable**: force a specific language (e.g. `USAGE_LANG=ja`) for development and testing.

### Changed
- **License changed from MIT to AGPL-3.0**: modified versions that are distributed must be open-sourced.
- **Attribution footer in popover**: `based on usage by lollapalooza` shown at the bottom of the panel.

### Fixed
- Removed hardcoded Chinese status strings (e.g. `✓ 已同步`) from `usage_client.py`; all status text now goes through the i18n system.

## [0.5.0] - 2026-05-21

### Added
- **Monthly range in project usage**: cycle through Today / 7 days / Month to view per-project token usage and cost over the last 30 days.

### Fixed
- **Project usage cost now calculated correctly**: Claude Code's JSONL does not write a `costUSD` field, so all projects previously showed $0.00. Now uses the same `calculate_cost()` path as the "Today" footer total.
- **Fallback Opus pricing corrected to $5/M**: the offline fallback price for Opus was $15/M; corrected to $5/M to match LiteLLM's actual value.

### Improved
- Project usage SVG icon resized to 30×30 to match Claude Code / Codex icons.

### Removed
- Removed Taiwan, Matrix, ECG, Minimal, and Sketch PyObjC native panels. All panels are now HTML/CSS-based; new panel designs are in progress.
- Removed Antigravity quota tracking (Google OAuth credentials must not be committed to source; feature to be redesigned)

## [0.4.0] - 2026-05-20

### Added
- **Default panel now renders via WKWebView + HTML/CSS**: the classic default panel moved to a shared HTML/CSS layer, paving the way for a future Windows version; macOS still embeds it in `NSPopover` via `WKWebView`.
- **Antigravity quota tracking**: the popover now shows three cards for Claude Code, Codex, and Antigravity; the Antigravity card has two rows for current usage (Session) and weekly cap (Weekly).
- Antigravity buckets with `remainingFraction == 1.0` (unused) now hide reset times, avoiding the API's rolling placeholder from appearing as an endless "reset in ~24h".

### Changed
- `antigravity_loader` now splits quota buckets by reset window: shorter windows become Session and longer windows become Weekly. When Google's API exposes a weekly bucket, Weekly fills automatically.
- WKWebView integration adds a JS bridge (refresh / quit / switch), preload support, and a dark backing layer to remove launch-time white flash; panel switching tears down the web view to break retain cycles.
- Panel buttons now have pressed-depth and subtle scale feedback on click.
- New dependencies: `pyobjc-framework-WebKit`, `pyobjc-framework-Quartz`.

### Removed
- Removed the CoreGraphics `panels/classic.py` implementation in favor of `HTMLPanel`.

### Internal
- Tightened `codex_loader` / `history_loader._as_int` typing with `max(0, int(value))`.
- Use Quartz `CGColorCreateGenericRGB` to create the `CGColorRef`, eliminating the launch-time `ObjCPointerWarning`.

## 0.3.3 — 2026-05-19

### Added
- **Minimal panel**: dark minimal panel inspired by Linear / Raycast. Near-black background (`#0A0A0C`), rounded cards, accent-coloured progress bars (Claude warm-orange / Codex cyan). Each card has a Session row (26pt number) and a Weekly row (24pt), each with a label, percentage text, 2px progress bar, and reset countdown. Footer card presents rate, status, and today's cost as a two-column label-left / value-right layout with horizontal dividers between rows. Three-button bar (Refresh / Quit / Switch panel) uses accent gradient for primary and translucent bordered fill for secondary.

## 0.3.2 — 2026-05-19

### Added
- **ECG panel**: medical-monitor style panel. `ECGView` drives a dual-channel ECG waveform animation via `NSTimer` at 80 ms — LEAD A for Claude Code, LEAD B for Codex. Waveform amplitude scales with quota usage percent; higher burn rate produces more intense rhythms. Text labels and waveform zones are separated into fixed vertical sections so they never overlap.

## 0.3.1 — 2026-05-19

### Added
- **Matrix panel (駭客任務)**: animated digital-rain panel — black background, cascading katakana + digit characters in Matrix green. `MatrixRainView` is driven by an `NSTimer` at 80 ms; each tick draws one bright head glyph and a 10-character fading trail per column. Card areas use a translucent dark-green fill with green borders; all buttons and headers use terminal bracket style (`[ SWITCH ]`, `[ REFRESH ]`, `[ EXIT ]`); rate/status/today labels use uppercase English prefixes.

## 0.3.0 — 2026-05-19

### Added
- **Panel switching system**: a `⇄ Switch panel` button in the popover top-right opens an `NSMenu` of all registered panels; the selected panel applies immediately and is persisted via `NSUserDefaults` (key `usage.activePanelId`), so the last choice survives restarts.
- **Classic panel**: the original two-card + footer layout, with the switch button embedded in the Claude card's top-right and a new `ClassicSwitchButton` that stays legible in both light and dark mode.
- **Taiwan panel**: red-on-white themed panel (a 20-line `ThemeConfig`), with a top header bar containing the TAIWAN flag icon, the "台灣用量監控" title, and the switch button. Popover height grows from 574 → 672 when this panel is active.
- New `panels/` module: `base.py` provides the `Panel` Protocol, `ThemeConfig` dataclass, generic `ThemedPanel`, and `NSUserDefaults` helpers; `classic.py` / `taiwan.py` are concrete panels; `__init__.py` provides the panel registry (`get_panel(id)`, `all_panels()`, with classic fallback for unknown ids).
- New `assets/taiwan.png`, registered in `setup_app.py`'s `resources` list so it ships inside the `.app` bundle.

### Refactored
- `menubar.py` shrunk significantly (1041 → 524 lines): all popover drawing and layout moved into `panels/`; `PopoverViewController` is now a lightweight container that rebuilds its content view from the active `Panel`; `AppDelegate` gains `switchPanel:` / `selectPanel:` and `_set_active_panel_id` to drive panel transitions.

### Tests
- Added `tests/test_panels.py` (11 cases) covering: panel registry contents, each panel's `preferred_size`, `NSUserDefaults` round-trip, unknown-id fallback, `ThemeConfig` application, and `ThemedPanel` height difference with/without a header.

## 0.2.1 — 2026-05-18

### Fixed
- `scripts/install-hook.sh`: wrap paths with `shlex.quote()` when generating the statusLine command, matching `setup_hook.py`. Prevents broken hook installs when the user's Python or hook path contains spaces.
- `pricing.py`: `_pricing_cache` now records its source (cache / fetched / fallback) and timestamp. Fallback results use a short 10-minute TTL so cost estimates no longer stay stuck on stale fallback values after offline startup when the network recovers.
- `menubar.py` / `codex_loader.py`: silent `except` blocks now emit `logger.warning(exc_info=True)` when `USAGE_DEBUG=1`, otherwise stay quiet. Debug sessions no longer mistake parse failures for "Codex not installed".

### Documentation
- `README.md` / `README.en.md`: added a sentence to the pricing table section noting that first launch without a cache does a synchronous fetch and may take ~10 seconds on slow networks, so new users don't think the app is hung.

### Tests
- New `tests/test_main.py` (9 cases) covering `parse_args` and `_apply_outcome` behaviour.
- New `tests/test_menubar.py` (14 cases) covering pure helpers: `format_human_time`, `_format_percent`, `_bar_color`, `_quota_row`, `_missing_row`, `_today_title(mock=True)`, `_empty_state`, `_error_state`, `_popover_size`.
- Added 4 new cases in `tests/test_pricing.py` covering fallback TTL, retry-then-fetched, and no-refetch for fetched / cache sources.
- Test suite grew from 63 → 90 passed.

## 0.2.0 — 2026-05-18

### Breaking Changes
- Internal app identifiers changed from `usag` to `usage`: bundle id, filenames, launchctl label, and `~/.claude/` paths were renamed.

### Added
- `setup_hook.py` now detects and clears old v0.1.x `usag` leftovers: hook script, settings statusLine, backup key, and status file.
- `install-launchagent.sh` / `uninstall-launchagent.sh` now clean the old LaunchAgent plist and label automatically.
- `usage_client.py` now falls back to the old `usag-status.json` path for upgrade compatibility.

### Fixed
- Public app naming and internal bundle identifiers are now consistently `usage`.

## 0.1.11 — 2026-05-18

### Fixed
- `setup_app.py` now packages `usag_statusline.py` so the `.app` bundle ships the hook source.
- `setup_hook.py` now resolves the hook source in both source-tree mode and `.app` bundle mode.

### UI
- The popover now shows a one-click "立即安裝 hook" recovery button when the status file is missing.

## 0.1.10 — 2026-05-18

### UI
- Progress bars now change colour based on usage level: below 50% keeps the brand colour, 50–80% shifts to amber, ≥ 80% turns red.

### Fixed
- `codex_loader.py`: use last token-event timestamp for `hours_back` filtering; per-file fault-tolerant sort.
- `history_loader.py`: composite dedup key when id fields are absent; reject bool and negative token values.
- `usage_client.py`: guard `rate_limits` sub-fields against non-dict values.
- `setup_hook.py`: validate settings before writing; safely rebuild backup field if not a dict.

### Documentation
- README: corrected three factual inaccuracies (network claim, Codex data source, cost is an estimate).
- README: added Quick start table, Download the app section, and Troubleshooting table.

## 0.1.9 — 2026-05-18

### UI
- Progress bars now change colour based on usage level: below 50% keeps the brand colour (Claude orange / Codex cyan), 50–80% shifts to amber, ≥ 80% turns red.

### Fixed
- Sync status label changed from `usag-status` to `usage` to match the public-facing project name.
- `setup_hook.py`: wrap interpreter and hook paths with `shlex.quote()` so hooks work when the project directory contains spaces (PR #1, thanks @DennisWei9898).
- `usag_statusline.py`: replace `datetime.UTC` (Python 3.11+) with `timezone.utc` for compatibility with macOS system Python 3.9 (PR #1, thanks @DennisWei9898).
- `codex_loader.py`: use the last token-event timestamp for `hours_back` filtering so long sessions no longer drop recent tokens; per-file fault-tolerant sort so a single bad file doesn't break the entire session scan.
- `history_loader.py`: fall back to a composite dedup key when `message_id` / `request_id` is absent; reject bool and negative token values.
- `usage_client.py`: guard `rate_limits` and its sub-fields against non-dict values.
- `setup_hook.py`: validate `settings.json` structure before writing; safely rebuild the backup field if it is not a dict.

### Documentation
- README: replaced mainland Chinese phrasing ("打API", "打網路") with standard Taiwanese usage ("呼叫 API", "連網路").

## 0.1.8 — 2026-05-18

### UI
- Popover redesign:
  - Claude Code / Codex cards now show a branded icon in the header (`claude.webp` / `codex.webp`).
  - Card surfaces and progress fills switched to gradient (`NSGradient`); accent colours brightened (Claude leans warm orange, Codex leans cyan).
  - "Refresh now" and "Quit" buttons replaced with a custom `ActionButton` that draws primary / secondary styles (primary uses the accent gradient, secondary uses a translucent bordered fill).
  - Rate / status / today-cost line wrapped in its own card so the three sections share one visual language.
  - Spacing, weights, tracking, and muted colours re-tuned for stronger contrast in both Light and Dark Mode.

### Packaging
- `setup_app.py` declares `claude.webp` / `codex.webp` as py2app `resources` so the `.app` bundle ships the icons.
- `menubar.py` resolves icon paths via `NSBundle.mainBundle().pathForResource_ofType_`, so both the dev deployment (LaunchAgent runs `main.py` directly) and the `.app` bundle find the assets.

## 0.1.7 — 2026-05-18

### Documentation
- README now ships 5 badges (CI status, latest release, Python version, platform, license).
- README's "How it gets the data" section now includes a mermaid diagram visualizing the `Claude Code → hook → JSON file → usage` chain, with `Anthropic API` explicitly drawn as **never called** (dashed broken line).
- Added bilingual `CONTRIBUTING.md` / `CONTRIBUTING.en.md`: spells out what issues / PRs should include, the three checks required before merge, off-limits technical identifiers and UI constants, the bilingual CHANGELOG rule, and commit message style.

### Tests
- Added three new test files covering the three highest-risk "I/O / parse boundary" modules (previously zero coverage, the same class of code that produced the 0.1.2 → 0.1.3 "change one place, miss another" bug):
  - `tests/test_usage_client.py`: `_read_status_file` with both paths missing / `USAG_STATUS` bad JSON / fallback to TT_STATUS; `_build_snapshot` missing fields / percent out-of-range clamp; `ClaudeUsageClient` outcomes in mock and real mode.
  - `tests/test_codex_loader.py`: `load_entries` with missing sessions dir / valid JSONL / `hours_back` cutoff filter / bad JSON line / missing fields / `_parse_timestamp` across three ISO 8601 variants; `load_rate_limits` returns None when file missing / parses primary + secondary windows.
  - `tests/test_setup_hook.py`: `setup` in a clean env / existing custom statusLine gets backed up / idempotent on repeat; `unsetup` restores backup / behaves cleanly when never installed; `_is_usag_hook` discriminator.
- All tests use `monkeypatch` to redirect path constants; **real `~/.claude` and `~/.codex` are never touched** (verified by before/after mtime comparison).
- Test count: 44 → 60. Runtime: 0.04s → 0.08s.

## 0.1.6 — 2026-05-18

### Changed
- Public-facing name unified from `usag` to `usage`, matching the GitHub repo:
  - `pyproject.toml`'s `name` changed from `"usag"` to `"usage"` (so PyPI / `pip list` now show `usage`).
  - `README.md` / `README.en.md` headers and prose now say `usage`.
  - `.github/ISSUE_TEMPLATE/bug_report.md` updated likewise.
- **Intentionally unchanged** (to avoid breaking existing installs): all file paths, settings keys, and binary names keep the `usag` prefix — `~/.claude/usag-status.json`, `~/.claude/usag-statusline.py`, `~/Library/Logs/usag/`, `com.lollapalooza.usag` (LaunchAgent label), `usag.app` (bundle), `USAG_DEBUG` (env var), `settings.usag.previousStatusLine` (JSON key) are all untouched. The technical short name is `usag`; the public name is `usage`.

## 0.1.5 — 2026-05-18

### CI
- Bumped `actions/setup-python` from v5 to v6 (v6 runs on Node.js 24). GitHub had been warning that v5 runs on Node.js 20 and the runner will force Node 24 after 2026-09-16; pre-empting the breakage.

### Documentation
- `pyproject.toml`'s `description` was rewritten from "在 macOS 終端機顯示 Claude Code 用量的繁中小工具" (terminal-only) to "usage — 在 macOS menu bar 顯示 Claude Code 用量的繁中小工具（也提供終端機 TUI）". The old description misrepresented the project as terminal-only; the new one reflects the menu-bar-first reality and aligns the displayed project name with the repo.

## 0.1.4 — 2026-05-18

### CI
- Release workflow (`.github/workflows/release.yml`) is now self-healing: after a tag is pushed, if the matching GitHub release does not exist yet, the workflow first creates it via `gh release create` (empty notes, target set to the tag's ref) and then uploads `usag.app.zip`. The "workflow assumes release already exists, upload fails" trap hit during 0.1.3 won't recur.

### Build
- Tightened `menubar.py` mypy config from a blanket `# mypy: ignore-errors` to `disable-error-code="import-untyped,misc"`, which only suppresses PyObjC's missing stubs and dynamic base-class errors. Real type errors (the class of bug behind `tracker.sample`'s `AttributeError`) will now be caught.

## 0.1.3 — 2026-05-18

### Changed
- Popover redesigned: Claude / Codex sections now sit in subtle inset cards, with refined spacing, font weights, and muted footer text. Card fill adapts to Dark / Light appearance.
- `docs/popover.png` updated to the new look.

### Fixed
- Live data no longer collapses to `--` with `狀態：錯誤 (AttributeError)`. The stale `self.tracker.sample(...)` call in `menubar.py` (left over from 0.1.2's `sample()` removal) raised `AttributeError` on every successful refresh; dropped the call. `tracker.group()` already reads history entries directly.

## 0.1.2 — 2026-05-17

### Changed
- `pricing.py`: pricing cache moved from the package directory to `~/.claude/pricing_cache.json` so the read-only `.app` bundle can refresh the cache.
- Applied `ruff format` across the project (formatting only; no logic changes).

### Removed
- `UsageRateTracker.sample()` dead code (was a no-op called from `main._apply_outcome`).

### Build
- `.gitignore` now excludes `*.egg-info/` and `.pytest_cache/`.

## 0.1.1 — 2026-05-17

### Added
- py2app `.app` bundle build config (`setup_app.py`, `build_app.sh`) so users can run usag without a terminal.
- GitHub Actions release workflow (`release.yml`) automatically builds `usag.app.zip` and attaches it to each tagged release.
- English README (`README.en.md`) and a language switcher at the top of both READMEs.

## 0.1.0 — 2026-05-17

First public release on GitHub.

### Added
- pytest test suite under `tests/` covering `pricing`, `history_loader`, and `usage_rate` (44 tests, 89% line coverage).
- CI runs `pytest -v` after ruff and mypy.
- GitHub Actions CI runs `ruff check` and `mypy` on push to main and pull requests (macos-latest runner, uv-managed deps).
- `USAG_DEBUG=1` environment variable enables warning-level logger output for the previously silent OSError sites.
- Issue templates (bug report, feature request) and pull request template under `.github/`.

### Changed
- `menubar.py`: I/O moved off the AppKit main thread (background `threading.Thread` + `performSelectorOnMainThread_withObject_waitUntilDone_`), eliminating the periodic UI freeze on each refresh tick. A `_refresh_in_flight` flag prevents re-entry.
- `usage_rate.py`: 30-second TTL cache for `group()`; stops re-scanning the last hour of JSONL on every TUI tick.
- `menubar.py`: divider lines re-centered between provider blocks (first_y=178, second_y=352). "今日" status line returned to 12pt to match the rest of the footer.
- README: use `python3` instead of `python` (the uv venv only ships the `python3` symlink); documented `USAG_DEBUG`.

### Fixed
- `setup_hook.py` and `pricing.py` use atomic writes (`tempfile.mkstemp` + `os.replace`); a crash mid-write no longer corrupts `~/.claude/settings.json` or `pricing_cache.json`.
- `install-launchagent.sh` uses `BASH_SOURCE` to resolve the project directory; previously broke when run from anywhere other than the project root.
- `uninstall-launchagent.sh` removes logs from `~/Library/Logs/usag/` (the actual location), not from the project directory.
- `pricing_cache.json` expires after 7 days based on mtime, so stale prices don't linger after a model price drop.
- Seven previously silent `except OSError` sites in `pricing.py`, `codex_loader.py`, and `history_loader.py` now log a warning before swallowing the error.

### Removed
- `blocks.py` — unused dead code.
