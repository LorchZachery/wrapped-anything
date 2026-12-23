---
name: wrapped-anything
description: "Make a Spotify Wrapped style recap for any app from its data download, as shareable story cards. Netflix, Peacock, YouTube, Spotify and Apple Music Wrapped, Strava, Garmin ski season and Apple Health recaps, Goodreads, Letterboxd, Tinder, Hinge, Instagram, Facebook Messenger, TikTok, Snapchat, X (Twitter), Reddit, WhatsApp, Telegram, Discord and GitHub Wrapped, Amazon and Uber recaps, browser history, or any CSV or JSON with dates. Use when someone asks for a wrapped or year in review for an app that has none, wants stats such as swipes and matches from an export, or chat stats like who texts more in a WhatsApp, Telegram or Messenger chat, has a Google Takeout, Netflix history, Apple Health export.xml, iTunes Library.xml, Chrome History, Twitter archive, git repos or chat export, asks how to get their data, or wants a recap today without waiting 30 days for a data request. Scripts count locally and write 1080x1920 story cards; nothing is uploaded unless the user opts in to anonymous top X% rankings."
license: MIT
compatibility: Python 3.9+ standard library. Works offline. PNG files without a browser need Chrome, Chromium or Edge installed (optional; the HTML page saves PNGs itself).
metadata:
  author: Lorch Labs LLC
  version: "1.9.0"
---

# Wrapped Anything

Turn an app's data download into a Wrapped-style recap: big numbers, top 5 lists, when you're most active, streaks, biggest days and a few plain "personality" lines, as story cards people can share. **Never count records by hand or estimate from a sample.** Run the scripts, then report what they printed.

## Ground rules (always)

- **Everything stays on the user's computer.** Don't upload exports anywhere and don't paste their contents into chat. The scripts read the zip in place. The one exception is the opt-in comparison below, and only after the user says yes to exactly what it sends.
- **Never show message text.** Dating, Instagram, WhatsApp and Discord exports contain private messages. The scripts only count them. Don't open those files to quote from them.
- **Names of other people** (chat partners, matches) appear on cards. Before the user shares cards publicly, offer `--hide-names`. It swaps names for "Chat 1", "Person 2" and so on, and the user's own name for "You"; titles such as shows, songs and channels stay. Tell the user what is still visible before they post.
- **Report the numbers the script printed**, including every note under "Notes" (left-out trailers or ads, partial date ranges, guessed columns). Never round differently or add numbers it didn't print.
- **Don't invent stats the export can't support.** For example, YouTube and TikTok history has no watch time, and Hinge only lists messages you sent. `references/apps.md` lists what each export holds.
- This is not affiliated with any app. Don't use app logos, and call the result "your Netflix recap" or "Netflix Wrapped-style" when it matters.

## Running the scripts

Scripts live in `scripts/` next to this file and need only Python 3.9+. Paths here are relative to this skill's folder: run from there or use full paths. Every script has `--help`. On Windows, use `py` (or `python`) if `python3` isn't found.

**The user didn't say where the file is?** Don't ask for a path. Run `detect.py` with no file (or `find_files.py`, with a folder to look in another place): it lists the likely files in Downloads, Desktop and Documents, newest first, with the next command. Name the one you are about to use, so the user can say if it's the wrong one. It reads only file names and the names inside zips.

| Step | Run |
|---|---|
| See what's inside a download (changes nothing) | `python3 scripts/detect.py ~/Downloads/export.zip` |
| Make the recap (latest year) | `python3 scripts/wrapped.py ~/Downloads/export.zip` |
| A specific year / all time / a date range | add `--year 2025`, `--all-time`, or `--from 2025-06-01 --to 2025-08-31` |
| Only one app from a mixed export (Google Takeout) | add `--app youtube` (ids: netflix, peacock, youtube, youtube_music, spotify, apple_music, strava, apple_health, goodreads, letterboxd, tinder, hinge, instagram, facebook, tiktok, snapchat, x, reddit, whatsapp, telegram, discord, amazon, uber, github, browser, ski, generic) |
| Card images | the HTML page has "Save image" buttons; or add `--png-dir cards/` (needs Chrome, Chromium or Edge) or `--svg-dir cards/` |
| Story video (9:16, for Instagram and TikTok stories) | the HTML page's **Make a story video** button records an MP4 in the browser (Chrome, Edge, Safari); or add `--video-dir videos/` for an MP4 per app (needs ffmpeg and Chrome, Chromium or Edge; `--video-format gif`, `--seconds-per-card 3`) |
| Ski or snowboard season from a Garmin export (the whole zip, or files from it) | `python3 scripts/wrapped.py garmin.zip --app ski --units mi --tz America/Denver` (see `references/generic.md#ski`) |
| Before sharing | add `--hide-names` (and `--no-credit` to drop the small "made with" line) |
| Any other app's export (no adapter of its own) | run `detect.py` first: it proposes which file and columns to use. Then `python3 scripts/wrapped.py export.zip --app generic --title "Kindle" --unit "reading session"`, with `--file` to pick another table, `--date-col`, `--title-col`, `--group-col`, `--duration-col`, `--amount-col` to change a guess, and `--amount-divide 100000 --amount-label km` for raw units |

`wrapped.py` accepts a .zip (even zips inside zips), an unzipped folder, or single files, and several at once. It prints a markdown summary (or `--json`), and writes `wrapped-<app>-<period>.html` in the current folder (`-o` to choose, `--no-html` to skip). Time of day uses the time zone stored in the export when it has one (YouTube's HTML history does), otherwise this computer's time zone; a note always says which. **If you are running in a cloud sandbox or remote machine, its zone is usually UTC: ask the user where they live and pass `--tz America/Denver` (or `-07:00`)**, or peak hours, night-owl lines and day boundaries will be off.

App-specific options: `--me "Name"` (WhatsApp, Instagram, Facebook Messenger and Telegram: your name as it appears in chats, to split sent and received; usually found automatically when there are several chats), `--profile NAME` (Netflix: one profile), `--units mi` or `km` (Strava, Uber, Apple Health, ski; use `mi` for someone in the US), `--date-order dmy` (when dates like 03/04/24 are ambiguous and the script says so).

Exit codes: 0 done; 1 bad input (the message says why and lists what it saw); 2 bad arguments.

## Workflow

1. **No export yet?** If you can drive a browser the user is signed in to (Claude in Chrome, the desktop app's browser, another browser tool), read `references/browser-collect.md` and get the data yourself: click the instant download, start the request with the user's OK, or, for apps with no download like Peacock, read their own pages with the script in `scripts/collect/`. The user signs in; you never type passwords. Otherwise read `references/fast-paths.md`. Tell the user to start the full request now (it can take days or up to 30) and, if they want a recap today, give the fastest same-day source for that app: an instant export (Netflix viewing activity, Goodreads, Letterboxd, a WhatsApp chat, Apple Health), a narrowed request (Takeout with only YouTube history), Apple Music's Library.xml, or the browser history file for YouTube, Netflix and Reddit. Say what the quick source can't show, and that they can run the script again on the full download later.
   **The data is in a connected app, not a file** (a Garmin, fitness or other connector is available)? Query it yourself instead of asking for an export. Fetch only what the recap needs, write the rows to a CSV and run the scripts on that. Copy values exactly, leave out coordinates, and say which dates the connector covers. For a ski or snowboard season (Garmin laps), follow `references/generic.md#ski` and make the recap in one go, without asking questions first.
2. **Inspect**: `detect.py PATH`. It names the apps found, the files it will read, the record counts and the date range. If nothing is recognized, it lists the files; check `references/apps.md` for the right download (a common mistake is Instagram or TikTok in HTML format instead of JSON).
   - **An app with no adapter** (Kindle, Garmin, Google Fit, Slack, Duolingo, Bumble, anything): `detect.py` prints a **Proposed mapping**: the table it will use and which column means the date, the name, the person or group, the duration and the amount. Tell the user in plain words what will be counted ("each row is one reading session; time comes from total_reading_milliseconds"), check that the units make sense (milliseconds, centimeters), and ask them to confirm or correct it before running `wrapped.py --app generic` with any overrides. Message text is never used as a name; people's names are hidden with `--hide-names`.
3. **Pick the period.** Default is the latest year in the data (the script skips a year that only has a few days). Ask only if the user's words don't say: "this year", "all time", "last summer".
4. **Run** `wrapped.py` with the options above.
5. **Report** in this shape, then give the HTML path and say the cards can be saved as images or turned into a story video from it:

```markdown
**Your 2026 Netflix Wrapped** (Jan 1 to Dec 14, 2026)

- **You watched:** 437 hours · 374 episodes and 7 movies
- **Top shows:** 1. ... 2. ... 3. ...
- **Peak:** Sundays around 8 pm
- **Longest streak:** 14 days
- <one or two personality lines the script printed>

Notes: <every note the script printed, in plain words>

Your cards: `wrapped-netflix-2026.html` (open it, swipe, tap "Save image", or "Make a story video" for a video to post)
```

6. If a number looks wrong (for example a whole year missing, or an unexpectedly tiny count), run `detect.py` again and explain what the export covers before the user shares anything.

## How you compare (opt-in)

People can see where they rank against others ("Top 3% of Bridgerton watchers", "people who love X also have Y"). This is the only feature that sends anything, so it is **off unless the user asks**, and they must see what is sent first. Works for Netflix, Peacock, Spotify, Apple Music, YouTube, YouTube Music, Strava, Goodreads, Letterboxd and TikTok, for a whole year or all time. Never for chat, dating or people apps.

1. Offer it once, after the recap, in one line: "Want to see how you compare with other people? It sends a small anonymous summary; I'll show you exactly what first."
2. If they're interested, run the same command with `--compare-preview`. It sends nothing. Show them the "what --compare would send" block word for word: the app, the year, a rounded range for their total and for each of their top 10 titles, and a random code so the same year isn't counted twice. It also adds cards with public numbers (for example Netflix's own hours per show), which need no upload.
3. Ask: "Send this? It's added to anonymous counts and can't be removed later." **Only if they clearly say yes**, run again with `--compare`. Ask "Are you 13 or older?" first if there's any sign they might not be; don't send for anyone under 13.
4. Report the new cards. Until enough people have shared (100 per title, 50 per app and year), the card says they're an early fan instead of a percentage. That's expected.

Netflix accounts with several profiles need `--profile NAME`, so one person is compared, not a household; Kids profiles are never sent. If the server can't be reached, the recap still works and a warning says so. Details: https://lorchlabs.com/privacy#wrapped-compare. `references/baselines.json` holds the public numbers and their sources.

## Edge cases

- **All time**: month bars add every year together and say so; the "by year" card is the one to compare years.
- **Partial data** (a quick source, a narrowed request, Chrome's 90 days): the recap adds a "Partial data" note naming the days it covers. Report it, and call the result "your recap so far" rather than the whole year.
- **GitHub**: three same-day sources, any mix. A folder of git repos (`wrapped.py ~/code`) gives commits, lines, languages and repos; it matches the user's git email, so pass `--me their@email` (comma-separate several) if commits are missing. For GitHub's own numbers (contribution calendar, private work as counts, PRs, reviews), have them run the `gh api graphql` command at the top of `references/github-contributions.graphql` once per year and pass the JSON. The account export (Settings > Account > Export account data) is a .tar.gz; pass it as is. Private repo names show on cards: offer `--hide-names` before they share.
- **Browser history**: covers that browser on that computer only. Copy the `History` / `places.sqlite` / `History.db` file first. Full addresses and searches are never shown, but the top sites card names sites: tell the user before they share.
- **Peacock**: no download exists, so `scripts/collect/peacock.js` reads the progress bars on the user's own show pages (see `references/browser-collect.md#peacock`) into `peacock-watched.csv`. No dates, so the recap is always all time; minutes are episode length times the share watched. Two versions of one show (The Office and The Office: Superfan Episodes) count as one show.
- **Apple Music Library.xml**: all-time play counts with no date per play, so the recap is always all time (a note says so) and minutes are an estimate.
- **Partial years**: the recap says when data starts late or stops early (for example Spotify's one-year account data, or Instagram's export that keeps only recent likes). Say so in the report.
- **Shared Netflix accounts**: the script names the profiles it found. Use `--profile` for one person; a wrong name gets an error that lists the profiles.
- **Google Takeout with YouTube**: both YouTube and YouTube Music recaps come from the same file, so one run makes both (use `--app youtube` for only one). Takeout's HTML history works, but JSON is more reliable (non-English HTML dates may not parse; the script says when).
- **WhatsApp**: one exported chat per file. Give several files (or a folder) for a recap across chats. Dates follow the phone's region; the script detects day/month order and says when it can't.
- **Tinder**: swipes, matches and app opens are daily totals, so there is no time-of-day for them; message times come from your sent messages.
- **Apple Health**: steps from both iPhone and Watch are not double counted (the higher device wins each day). Big exports (gigabytes) are fine but take a minute.
- **Amazon and Uber**: money cards use the currency most orders used. Addresses, card numbers and map coordinates in those files are never read into the recap; don't open the files to look.
- **Data with no dates** (Reddit votes, X likes) is shown as all-time even in a yearly recap, and a note says so.
- **Snapchat** keeps only about a month of snap history; chat history goes back further.
- **Facebook Messenger**: most chats are end-to-end encrypted now and come from Messenger's separate "Download secure storage data", not the Facebook download. Give both.
- **Apps with no adapter** work through the generic path: CSV, JSON (records found at any depth, nested fields as `a.b`), JSON Lines and JavaScript-wrapped JSON, a folder of daily files or one record per file. The table with the most dated rows is used; the notes name the others (`--file` picks one). If no file has a date on each row, say the export can't make a recap.
- **Story videos** are about 3 seconds per card (a 12-card recap is about 30 seconds, under Instagram's 60-second story limit). The page records in real time, so the tab must stay open. A browser that can only make WebM says so; then suggest Safari, a recent Chrome or `--video-dir`.
- **Huge exports** (years of Spotify, big group chats): fine; hundreds of thousands of records take seconds.
- **No code execution available?** Explain how to get the export and what the recap will show, and point to the repository; do not try to count records from a pasted sample.

## Reference files

| File | Read when |
|---|---|
| `references/browser-collect.md` | You can use a browser the user is signed in to: do the download or request for them, or read Peacock's pages with `scripts/collect/peacock.js` |
| `references/fast-paths.md` | The user wants a recap today, or their data request says "up to 30 days": same-day sources per app |
| `references/apps.md` | How to request each app's download, how long it takes, which files are read, and what each export can and can't show |
| `references/cards.md` | What every card means and exactly how each number is counted |
| `references/github-contributions.graphql` | GitHub's own contribution numbers: the `gh api graphql` command at its top saves one year as JSON |
| `references/generic.md` | Any app with no adapter: what files work, how the table and columns are chosen, and examples (Kindle, Garmin, Google Fit, Slack); **a ski season from Garmin laps** |
