# How every card is counted

All numbers are counts and sums over the records in the chosen period, in the chosen time zone. Nothing is sampled or estimated, except where a card says so.

## Period and time zone

- **Default period**: the latest calendar year in that app's data. If the latest year has less than 10% of the previous year's records (an export made in early January), the previous year is used and a note says how to get the newer one.
- `--year`, `--all-time`, `--from/--to` (inclusive dates).
- **Time zone**: timestamps stored in UTC (most apps) are converted to `--tz` (default: this computer's zone) before days, hours and weekdays are counted. A record at 23:30 UTC on Dec 31 belongs to the next year in UTC+2. Records that only have a date (Netflix quick file, Goodreads, Letterboxd, Tinder totals) keep their date in every zone and get no time-of-day card.

## Card types

| Card | How it's computed |
|---|---|
| Big number (totals) | Sum of records, or of durations or amounts. Hours under 1 are shown as minutes. |
| Top 5 | Records grouped by the name shown, ranked by time when the export has durations, else by count. The bar is that item's share of the total. Ties keep first-seen order. |
| When you ... (heatmap) | Weekday x hour grid of counts (or time). "Peak" is the busiest cell. With date-only data it becomes a weekday bar chart. |
| By month / by year | Sums per calendar month (or year in all-time mode). Bars are scaled to the largest. |
| Longest streak | Most consecutive calendar days with at least one record. |
| Biggest day | The day with the most records (or time); ties go to the later day. |
| Personality lines | Shown only when the rule holds, and each states its number: Night owl (25%+ between 10 pm and 4 am), Early riser (20%+ between 5 and 9 am), Weekend warrior (45%+ on Saturday and Sunday), Weekday regular (15% or less on weekends, 30+ active days), plus app-specific ones below. |
| Cover and "That's a wrap" | The period, the first and last date with data, and the first few big numbers and top items repeated. |

## App-specific rules

- **Netflix**: binge = most episodes of one show on one day (3+). Loyal viewer = one show has 30%+ of series time (with 3+ shows).
- **Spotify**: a play counts at 30 seconds; minutes count every second. Superfan = one artist has 15%+ of music time.
- **Strava**: marathons = distance / 42.195 km; Everests = climbing / 8,849 m.
- **Ski**: run = one watch lap with 50 m or more of descent. Vertical = descent of those laps, or the day's elevation loss when only daily totals exist (then runs aren't counted). Everests = vertical / 8,849 m. Time on lifts = the watch's own lift splits that climb 20 m or more, resort days only; the share is of the whole recording, breaks included, on days with lift splits. Older recordings without splits are left out, and the card says on how many resort days it is based. Earliest start = when the recording began, in the local time of the mountain.
- **Tinder**: right-swipe rate = right / (right + left). Match rate = matches / right swipes. Picky under 20%, Optimist over 70% (with 50+ swipes). Odds = right swipes per match.
- **Hinge**: "liked you first" = a match with no like from you. First-message wait = median time from match to your first message (3+ matches with messages).
- **TikTok**: session = videos less than 10 minutes apart. Session time = first to last video, so it undercounts.
- **WhatsApp**: conversation starter = sender of the first message after 6+ hours of quiet in that chat. Emoji = symbols in the "Other Symbol" Unicode category and the emoji blocks.
- **GitHub**: commits = your non-duplicate commits on every branch of every repo given (the same commit in two clones counts once; merges count). You = commits whose author email or name matches `--me`, your git `user.email`, the account export's emails or `<login>@users.noreply.github.com`; a name match also brings in that person's other spellings with the same email. Lines and languages come from `git log --numstat`, leaving out lockfiles, minified files, vendored folders and data files (.json, .csv, .txt, .svg); language is by file extension. Contributions = GitHub's calendar count (commits to default branches, PRs, issues, reviews, new repos; private ones only as counts). GitHub's whole-year totals are used only when the recap is that whole year (or all time). Favorite commit word = the most common first word of your commit messages, with fix/fixes/fixed counted as one.
- **Instagram**: conversation starter / great listener = you sent 60%+ / 35% or less of messages (20+ messages, your name known).

## Privacy

Message text is read only to count words, emoji and media. It is never printed, never written to the HTML, SVG, PNG or JSON, and the tests check this with a planted string. `--hide-names` replaces chat partners, senders and liked accounts with "Chat 1", "Person 1", "Account 1" (and your own name with "You") in every output. For GitHub it replaces repo names with "Repo 1" and drops commit, PR and issue titles. Git emails are used only to match your commits and are never printed.
