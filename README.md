# Wrapped Anything: Netflix Wrapped, Strava Wrapped, Tinder Wrapped, Instagram and TikTok Wrapped from Your Own Data

An open-source **AI agent skill for Claude, ChatGPT and Codex** that makes a Spotify Wrapped style recap for almost any app. Download your data from Netflix, Peacock, YouTube, Spotify, Apple Music, Strava, Apple Health, Goodreads, Letterboxd, Tinder, Hinge, Instagram, Facebook Messenger, TikTok, Snapchat, X (Twitter), Reddit, WhatsApp, Telegram, Discord, GitHub, Amazon or Uber, hand the zip to your AI assistant, and get swipeable story cards: hours watched, top shows, top channels, swipes and matches, most-messaged friends, longest streaks, your busiest hour, plus a few honest "personality" lines. Each card saves as a 1080x1920 image, and one button turns the whole recap into a story video (MP4), ready for Instagram and TikTok.

[Guide and FAQ for each app](https://lorchlabs.com/skills/wrapped-anything) · [Tinder Wrapped](https://lorchlabs.com/wrapped/tinder-wrapped) · [Netflix Wrapped](https://lorchlabs.com/wrapped/netflix-wrapped) · [TikTok Wrapped](https://lorchlabs.com/wrapped/tiktok-wrapped) · [GitHub Wrapped](https://lorchlabs.com/wrapped/github-wrapped)

Everything runs **on your own computer** with plain Python. Nothing is uploaded unless you choose to compare yourself with other people (below), and the text of your messages is never shown, only counted.

Works with **Claude Code, Claude.ai, ChatGPT, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI** and any agent that supports the open [Agent Skills](https://agentskills.io) format. The scripts are Python 3.9+ with no dependencies.

![Netflix Wrapped example cards](examples/netflix-cards.png)

**Quick install** for Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents:

```bash
npx skills add LorchZachery/wrapped-anything
```

The Claude Code plugin, Claude.ai and ChatGPT steps are under [Install](#install).

## Questions it answers

### Is there a Netflix Wrapped? How do I see my Netflix stats?
Netflix doesn't make one, so this skill does. Download your viewing activity (instant) or the full data request, and get hours watched, top shows, episodes vs movies, your biggest binge, when you watch and your longest streak. Shared account? Pick one profile with `--profile`.

### Is there a Peacock Wrapped?
Peacock has no data download at all, so the skill reads your own Peacock pages instead. If your AI assistant can use a browser you're signed in to (Claude in Chrome or the Claude desktop app's browser), it opens each show you watched, reads the progress bar under every episode, and makes an all-time recap: hours watched, top shows, episodes finished, the deepest season you reached, and the episodes you bailed on. You sign in; it never sees your password, and nothing leaves your computer.

### How do I get a YouTube Wrapped or YouTube Music Wrapped on desktop, or for all time?
From a Google Takeout of your YouTube history: videos watched, top channels, Shorts share, most rewatched, top YouTube Music artists and songs, by year or all time.

### Is there a free Strava Wrapped or Strava year in review?
From Strava's account archive: activities, moving time, distance, climbing in Everests, your sports, longest effort, kudos and streaks. No subscription needed.

### Is there a Garmin ski Wrapped or ski season recap?
Yes. Give it your Garmin data export and ask for a ski Wrapped: days on snow, vertical in Everests, top speed, your mountains, biggest day, longest run and time spent on lifts, for a year or one winter. Skiing and snowboarding both work.

### Tinder Wrapped and Hinge Wrapped
Tinder: app opens, swipes, right-swipe rate, matches, match rate, messages and your best day. Hinge: likes sent and how many had a comment, matches and who liked first, how fast you message after a match, matches you never messaged, and "We Met" dates.

### Instagram Wrapped, TikTok Wrapped, WhatsApp Wrapped and Discord Wrapped
Instagram: messages sent and received, top chats, posts and stories, accounts you liked most. TikTok: videos watched, your longest scrolling session, likes, top searches. WhatsApp: who texts most, words, top emoji, who starts conversations, streaks. Discord: messages, top servers, channels and DMs.

### Apple Health year in review and Apple Music Wrapped for all time
Apple Health: steps (without counting iPhone and Watch twice), 10,000-step days, distance, flights climbed, workouts by type and average sleep, from the Health app's export.zip. Apple Music: minutes, plays, top artists and songs, and when you listen, from Apple's privacy data download, or today from the Music app's Library.xml (all-time play counts).

### Snapchat, Facebook Messenger, Telegram, X (Twitter) and Reddit Wrapped
Snapchat: chats and snaps sent, top friends. Messenger (including encrypted chats): messages sent and received, top chats, reactions. Telegram: messages, top chats, stickers and voice notes, top emoji. X: posts, replies, likes you got, your biggest hit, top hashtags. Reddit: comments, top subreddits, votes, streaks. Message and post text is never shown.

### How much did I spend on Amazon this year? How many Uber rides did I take?
Amazon: orders, items, total spent, things you bought again and again, biggest buys, spending by month. Uber: rides, miles, time in the car, money spent, cities and ride types. Addresses and payment details in those files are never used.

### Goodreads Wrapped and Letterboxd Wrapped
Books read, pages, ratings, longest book, most-read authors; films logged, rewatches, highest rated, favorite decades.

### GitHub Wrapped, today
Point it at your code folder and it reads every git repo in it: commits, lines added and removed, top languages and repos, your busiest day, longest streak and favorite commit word. Add GitHub's own contribution numbers (the green squares, private work as counts, PRs and reviews) with one `gh` command, or the account export from GitHub settings. Nothing is uploaded, and `--hide-names` hides private repo names before you share.

### Spotify Wrapped for all time
Extended streaming history gives minutes, plays, top artists and songs for any year or all time. (For deeper Spotify stats, see the dedicated spotify-all-time-stats skill.)

### My data request says up to 30 days. Can I get a recap today?
Usually, yes. Start the full request, then make a recap now from the fastest source: Netflix's instant viewing activity, a Takeout with only YouTube history, the Apple Health export, Apple Music's Library.xml, or your browser's own history file, which gives YouTube videos, Netflix sessions and Reddit communities from Chrome, Edge, Firefox or Safari the same day. The recap says which days it covers, and you can run it again when the full download arrives. GitHub is always same day. Spotify's extended history and Discord have no same-day source.

### Can I make a Wrapped for anything else?
Yes. Give it any app's data download: Kindle reading sessions, Garmin or Google Fit workouts, a Slack export, a coffee log. It finds the records with dates, proposes which columns mean what, and makes the cards once you confirm.

## Example cards

All examples are made from synthetic data in each app's real export format (the names are made up).

| | |
|---|---|
| ![Tinder Wrapped example](examples/tinder-cards.png) | ![Hinge Wrapped example](examples/hinge-cards.png) |
| ![Instagram Wrapped example](examples/instagram-cards.png) | ![TikTok Wrapped example](examples/tiktok-cards.png) |
| ![WhatsApp Wrapped example](examples/whatsapp-cards.png) | ![Strava Wrapped example](examples/strava-cards.png) |
| ![YouTube Wrapped example](examples/youtube-cards.png) | ![Discord Wrapped example](examples/discord-cards.png) |
| ![Apple Health year in review example](examples/apple-health-cards.png) | ![Amazon spending recap example](examples/amazon-cards.png) |
| ![Snapchat Wrapped example](examples/snapchat-cards.png) | ![Telegram Wrapped example](examples/telegram-cards.png) |
| ![GitHub Wrapped example](examples/github-cards.png) | |

More in [examples/](examples/).

## Install

### Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI and other agents

```bash
npx skills add LorchZachery/wrapped-anything
```

This uses the open-source [`skills`](https://github.com/vercel-labs/skills) installer (needs Node.js) and asks which agents to install for.

### Claude Code plugin

```text
/plugin marketplace add LorchZachery/wrapped-anything
/plugin install wrapped-anything@wrapped-anything
```

### Claude.ai and the Claude desktop app

1. Download `wrapped-anything.zip` from this repo's [Releases](https://github.com/LorchZachery/wrapped-anything/releases) page.
2. In Claude, open **Customize > Skills** (on some plans and versions this is under **Settings**), choose **Add**, then **Upload skill**, and select the zip.
3. Turn the skill on. Skills need code execution enabled; on Team and Enterprise plans an admin may need to allow uploads.

### ChatGPT

1. Download `wrapped-anything.zip` from [Releases](https://github.com/LorchZachery/wrapped-anything/releases).
2. In ChatGPT, open **Skills** (at the time of writing: **Plugins** in the sidebar, then the **Skills** tab), choose **Add**, then **Upload from your computer**.
3. Skills in ChatGPT are currently available on Business, Enterprise, Healthcare and Edu workspaces, and a workspace admin may need to enable skill uploads. Menu names change; check OpenAI's help center if yours differ.

### Remote MCP server: ChatGPT, Claude and other apps, nothing to install

The same scripts also run as a free remote MCP server. No account, no sign-in:

```text
https://wrapped-mcp.lorchlabs.com/mcp
```

- **ChatGPT**: open **Plugins**, choose **+**, then **Add custom MCP server**, paste the URL and pick **No authentication**.
- **Claude**: **Customize > Connectors > Add custom connector**, paste the URL, choose **No sign-in**.
- **Claude Code**: `claude mcp add --transport http wrapped-anything https://wrapped-mcp.lorchlabs.com/mcp`
- **Codex**: `codex mcp add wrapped-anything --url https://wrapped-mcp.lorchlabs.com/mcp`

Files are processed in memory and deleted when the tool finishes. Setup for VS Code, Cursor and other clients: [lorchlabs.com/mcp](https://lorchlabs.com/mcp).

### Manual install

Copy the `skills/wrapped-anything` folder into your agent's skills folder (for example `~/.claude/skills/` for Claude Code).

## How to use it

Download your data (the skill tells you how for each app and how long it takes), then ask, for example:

- "Make me a Netflix Wrapped from this zip."
- "Here's my Google Takeout. YouTube Wrapped for 2026, please."
- "Tinder Wrapped for all time from data.json."
- "Make a Wrapped of my group chat with the guys" (with the exported WhatsApp chat).
- "Strava year in review in miles."
- "Make a Wrapped of my ski season from my Garmin export."
- "How much did I spend on Amazon in 2026?" (with the Your Orders download)
- "Apple Health year in review from my export.zip."
- "My Spotify data takes 30 days. What can I make today?"
- "YouTube Wrapped from my Chrome history file."
- "Make a Wrapped from my coffee log spreadsheet."

## The scripts

| Script | What it does |
|---|---|
| `detect.py` | Says which apps a download holds, which files will be read, how many records and which dates. Changes nothing. |
| `wrapped.py` | Makes the recap: markdown summary (or `--json`), an HTML page of story cards with "Save image" buttons, and optionally `--svg-dir` / `--png-dir` card files. Options: `--year`, `--all-time`, `--from/--to`, `--tz`, `--app`, `--hide-names`, `--no-credit`, `--me`, `--profile`, `--units mi`/`km`, and column options for any CSV. |

Every number is a plain count or sum of the records in your export; [references/cards.md](skills/wrapped-anything/references/cards.md) explains each one. [references/apps.md](skills/wrapped-anything/references/apps.md) lists how to get each app's data and what it can show.

## FAQ

**Is my data uploaded anywhere?** No, not unless you ask to compare. The scripts read the zip on your computer and write an HTML file next to you. The HTML page loads nothing from the internet: no outside fonts, scripts, images or trackers.

**How do I see if I'm in the top 1% of Bridgerton watchers?** Run with `--compare-preview` first. It sends nothing and shows exactly what comparing would send: the app, the year, a rounded range for your total and for your top 10 shows, artists or channels, and a random code so the same year isn't counted twice. If you're happy with that, run with `--compare`. The summary is added to anonymous counts at stats.lorchlabs.com (no names, accounts, dates or history, and no row about you), and you get "Top X%" cards and "people who love this also have" cards. Percentages appear once 100 people have shared a title; before that you're an early fan. Works for Netflix, Peacock, Spotify, Apple Music, YouTube, YouTube Music, Strava, Goodreads, Letterboxd and TikTok, never for chat or dating apps. Details: [lorchlabs.com/privacy](https://lorchlabs.com/privacy#wrapped-compare).

**Does it read my messages?** It counts messages, words, emoji and media to make the numbers. The text itself is never printed or written to any output; the tests check this.

**Can I hide my friends' names before sharing?** Yes: `--hide-names` turns them into "Chat 1", "Person 1" and so on.

**Why no hours for YouTube or TikTok?** Their exports list what you watched and when, but not for how long. The skill doesn't guess; TikTok gets "time in scrolling sessions", measured from first to last video of each sitting.

**What about an app that isn't listed?** Give it the export anyway. It finds the file with a date on each record (CSV, JSON nested at any depth, JSON Lines, a folder of daily files), proposes which columns mean the date, name, person, duration and amount, and your assistant checks that with you before making the recap. Tested on Kindle, Garmin, Google Fit and Slack exports.

**Is this affiliated with Spotify, Netflix or any app shown?** No. "Wrapped" here describes the style of recap. The cards use their own design and no app logos.

## License

[MIT](LICENSE)

More free skills from Lorch Labs: [Backcountry trip planner (hiking time calculator)](https://github.com/LorchZachery/backcountry-trip-planner) · [GPX file fixer (merge, convert, reduce points)](https://github.com/LorchZachery/gpx-file-fixer) · [Printable topo map (GPX to PDF map)](https://github.com/LorchZachery/printable-topo-map) · [App store age verification (Texas SB 2420, California AB 1043)](https://github.com/LorchZachery/app-store-age-verification) · [App business review (legal review and launch checklist)](https://github.com/LorchZachery/app-business-review) · [Android developer verification (package name and signing key)](https://github.com/LorchZachery/android-developer-verification)

<sub>Made by Lorch Labs LLC · [lorchlabs.com](https://lorchlabs.com) · [admin@lorchlabs.com](mailto:admin@lorchlabs.com)</sub>
