# Getting each app's data, and what it can show

Menus move; if a step doesn't match, search the app's help center for "download your data". Waits are what the apps state or commonly take. Want a recap today? `fast-paths.md` lists the same-day sources. Every app sends a zip by email or in the app; give `wrapped.py` the zip as is.

| App | How to request | Wait | Files read |
|---|---|---|---|
| Netflix (quick) | netflix.com > Account > Profiles > pick a profile > Viewing activity > Download all | Instant | `NetflixViewingHistory.csv` |
| Peacock | No download. With the user signed in, `scripts/collect/peacock.js` reads their show pages (`references/browser-collect.md#peacock`) | Minutes | `peacock-watched.csv` |
| Netflix (full) | netflix.com/account/getmyinfo | Up to 30 days | `CONTENT_INTERACTION/ViewingActivity.csv` |
| YouTube, YouTube Music | takeout.google.com > Deselect all > YouTube and YouTube Music > "All YouTube data included": only history > "Multiple formats": history as JSON | Minutes to a day | `watch-history.json` (or `.html`) |
| Spotify | Account > Privacy settings > Download your data > Extended streaming history | Up to 30 days (1-year "Account data" in about 5 days) | `Streaming_History_Audio_*.json`, `endsong_*.json`, `StreamingHistory*.json` |
| Strava | strava.com > Settings > My Account > Download or Delete Your Account > Request your archive | Hours | `activities.csv` |
| Garmin, ski days (`--app ski`) | garmin.com > Account > Data Management > Export your data | Up to 48 hours | `*_summarizedActivities.json`, FIT files in `UploadedFiles_*.zip` |
| Goodreads | My Books > Import and export > Export library | Instant | `goodreads_library_export.csv` |
| Letterboxd | Settings > Data > Export your data | Instant | `diary.csv` (else `watched.csv`) |
| Tinder | account.gotinder.com/data (sign in, request) | 1 to 3 days | `data.json` / `tinder.json` |
| Hinge | App > Settings > Download My Data | 24 to 48 hours | `matches.json` |
| Instagram | Accounts Center > Your information and permissions > Download your information > Some of your information or All > Format **JSON** | Hours to 2 days | `messages/inbox/*/message_*.json`, `likes/liked_posts.json`, `comments/post_comments_*.json`, `content/posts_*.json`, `stories.json`, `reels.json`, `following.json` |
| TikTok | Profile > menu > Settings and privacy > Account > Download your data > file format **JSON** | A few days | `user_data_tiktok.json` (older: `user_data.json`) |
| WhatsApp | Open a chat > menu (Android: ⋮ > More; iPhone: tap the name) > Export chat > Without media | Instant | `WhatsApp Chat with NAME.txt`, or `_chat.txt` in the iPhone zip |
| Discord | User Settings > Data & Privacy > Request all of my data | Up to 30 days | `messages/c*/messages.json` (or `.csv`), `channel.json`, `messages/index.json` |
| Apple Music | privacy.apple.com > Request a copy of your data > Apple Media Services information | Up to 7 days | `Apple Music Play Activity.csv` (else `Apple Music - Play History Daily Tracks.csv`) |
| Apple Music (same day) | Mac or PC: Music app or iTunes > File > Library > Export Library | Instant | `Library.xml` (all-time play counts only) |
| Apple Health | iPhone Health app > your picture (top right) > Export All Health Data | Minutes, on the phone | `apple_health_export/export.xml` (name can be localized) |
| Amazon | Account > Privacy (amazon.com/hz/privacy-central/data-requests) > Request your data > Your Orders | Days to a month | `Your Amazon Orders/Order History.csv` (older downloads: `Retail.OrderHistory.1.csv`; the old order-history report CSV also works) |
| Uber | help.uber.com > search "download your data", or myprivacy.uber.com > Download your data | Hours to a few days | `Rider/trips_data.csv` |
| X (Twitter) | Settings > Your account > Download an archive of your data | 1 to 3 days | `data/tweets.js` (`tweets-part1.js`...), `like.js`, `direct-messages.js`, `account.js` |
| Reddit | reddit.com/settings/data-request | Up to 30 days | `comments.csv`, `posts.csv`, `post_votes.csv`, `comment_votes.csv`, `subscribed_subreddits.csv` |
| Snapchat | Settings > My Data, tick "Export JSON files" | Hours to a day | `json/chat_history.json`, `json/snap_history.json` |
| Telegram | Telegram Desktop > Settings > Advanced > Export Telegram data (format: Machine-readable JSON), or one chat's ⋮ > Export chat history (JSON) | Instant (Telegram may make you wait 24 hours the first time) | `result.json` |
| Facebook, Messenger | Accounts Center > Your information and permissions > Download your information > Facebook > Format **JSON**; for encrypted Messenger chats: Messenger > Settings > Privacy & safety > End-to-end encrypted chats > Message storage > Download secure storage data | Hours to 2 days | `your_facebook_activity/messages/inbox/*/message_*.json`, posts, `comments.json`, `likes_and_reactions_*.json`, encrypted-chat JSON files |
| GitHub (same day) | Point at a folder of git repos (for example `~/code`); and/or run `gh api graphql -F query=@github-contributions.graphql -f from=2026-01-01T00:00:00Z -f to=2026-12-31T23:59:59Z > github-2026.json` (the query is in `references/`; needs the GitHub CLI signed in) | Instant | every git repo in the folder (read with `git log`), `github-YEAR.json` |
| GitHub (account export) | github.com > Settings > Account > Export account data > Start export; the emailed link lasts 7 days | Emailed when ready | `.tar.gz` with `pull_requests_*.json`, `issues_*.json`, `issue_comments_*.json`, `pull_request_reviews_*.json`, `releases_*.json`, `repositories_*.json`, `users_*.json`, and the repos as bare git folders |
| Browser history | Copy the browser's history file: Chrome/Edge `History` (profile folder, see chrome://version), Firefox `places.sqlite`, Safari `~/Library/Safari/History.db` | Instant | `History`, `places.sqlite`, `History.db` |

## What each recap can and can't show

**Netflix.** Full file: hours watched, top shows by hours, episodes vs movies, biggest binge (most episodes of one show in a day), time of day, streak, profiles. Trailers and previews (rows with a "Supplemental Video Type") are left out. Quick file: titles and dates only, so counts not hours and no time of day. Titles are split into show and episode at "Season", "Series", "Part" or "Volume".

**Peacock.** Hours watched, episodes finished, top shows, shows finished, deepest season, episodes started and left early, and a rewatch line for shows watched in two versions. All time only: Peacock shows no dates, and keeps only the latest progress on each episode, so rewatches count once. Movies are left out.

**YouTube / YouTube Music.** Videos watched (not minutes: the history has no watch time), top channels, Shorts share, rewatches, ads logged as watched (counted separately). Removed or private videos count but have no title. YouTube Music plays are the entries labeled "YouTube Music"; " - Topic" is stripped from artist channels. The HTML history uses the time zone abbreviation Google wrote (EST, CET...); unknown ones are read as UTC and counted in a note.

**Spotify.** Minutes, plays (30 seconds or more), top artists by time, top songs by plays, podcasts. If extended history and the 1-year files are both present, only the extended history is used (it already has everything). For deeper Spotify stats there is a dedicated Lorch Labs skill (spotify-all-time-stats).

**Strava.** Activities, moving time, distance (from the meters column; km or mi with `--units`), climbing (and Everests), sports, longest effort, kudos, time of day. Strava's dates are UTC; days and hours are converted to the user's zone.

**Goodreads.** Books on the "read" shelf with a Date Read in the period (books without one use Date Added, with a note), pages, ratings, 5-star books, longest and shortest, oldest publication year.

**Letterboxd.** Diary entries by watched date, rewatches, average and highest ratings, decades, busiest day.

**Tinder.** Daily totals for app opens, right and left swipes, super likes, matches, messages sent and received; right-swipe rate, match rate, best day, busiest swiping day; time of day from your sent messages. "Matches you messaged" is shown for all-time only, since the match list has no dates.

**Hinge.** Likes you sent (and how many had a comment), matches (and how many liked you first, meaning a match with no like from you), messages you sent, the typical wait from match to your first message, matches you never messaged, unmatches, "We Met" yes answers. Hinge's export has no record of messages you received.

**Instagram.** Direct messages (sent vs received when your name is known), top chats, posts, reels and stories you shared, posts you liked and the accounts you liked most, comments, new follows. Meta's broken text encoding is repaired. Recent exports may keep only a short window of likes; the script says how many days the likes cover. HTML downloads are not supported; request JSON.

**TikTok.** Videos watched, longest scrolling session and total time in sessions (a session is a run of videos less than 10 minutes apart, timed from first to last video, so a lower bound), likes and like rate, shares, comments, top searches, app opens (logins). Dates are UTC.

**WhatsApp.** Messages, who sends the most, words, media (photos, videos, voice notes, stickers), top emoji, who starts conversations (first message after 6+ hours of quiet), time of day, streaks. System notices (encryption notice, joins, subject changes) are not counted. Times are the phone's local time.

**Discord.** Messages you sent (the package only has yours), words, top servers, channels and DMs, DMs vs servers, files sent, first message (all-time).

**Apple Music.** Minutes, plays (30 seconds or more), top artists by time, top songs by plays, time of day. Each row's "UTC Offset In Seconds" puts plays in the zone you were in. Newer exports dropped the artist column from Play Activity; the artist then comes from Container Artist Name or the daily file, and plays with neither are left off the artist cards (with a note). With only the daily file, there is no time of day.

Apple Music's Library.xml (Music > File > Library > Export Library) has only all-time play counts per song, so the recap is always all time: plays, top artists, songs and albums by plays, skips, songs added by year, and minutes estimated as plays times song length. Podcasts, videos and audiobooks are left out.

**Apple Health.** Steps (total, daily average, best day, 10,000-step days), walking and running distance, flights climbed, workouts (count, hours, types, longest, time of day) and average sleep. iPhone and Apple Watch both record steps; each day uses whichever device counted more, so they aren't added twice. Sleep counts only time marked asleep (not "in bed") and goes to the morning you woke up. Heart rate, medical records and everything else are not read. The file is read as a stream, so multi-gigabyte exports work.

**Amazon.** Orders, items, total spent (in the currency most orders used; other currencies are named, not added), things bought again and again, biggest buys, spending by month, time of day. Cancelled items are left out. Addresses, payment cards and tracking numbers in the same file are never used.

**Uber.** Completed rides, miles (or km with `--units km`), time in the car, money spent, cities, ride types, longest ride, time of day. Uber Eats orders that appear in the trips file are counted separately. Pickup and drop-off addresses and coordinates are never used, so the recap can't show where someone lives.

**X (Twitter).** Posts, replies and reposts, likes and reposts your posts got, your biggest hit, hashtags, who you replied to, DMs, time of day. like.js has no dates, so "Posts you liked" is all-time. DM partners appear only as account numbers in the archive. Post and DM text is never shown.

**Reddit.** Comments, posts, words, top subreddits, time of day, streaks, average comment length. Vote files have no dates, so the vote card is all-time. IP addresses in the files are never used.

**Snapchat.** Chats sent and received, top chats, snaps sent and opened, time of day, streaks. Snapchat keeps only about a month of snap history, and the recap says which days the snaps cover. Chat text is never read into the recap.

**Telegram.** Messages, sent vs received (the full export knows your account; a single-chat export needs `--me`), top chats, words, stickers and voice notes, top emoji, time of day. Service messages (joins, pins, calls) and Saved Messages are left out.

**Facebook and Messenger.** Messenger messages (sent vs received when your name is known), top chats, posts, comments, reactions. Encrypted Messenger chats only come from the separate "Download secure storage data" files; the main Facebook download no longer has most chats. Unsent messages and call records are left out. Meta's broken text encoding is repaired.
**GitHub.** From git repos: commits (every branch, each commit once even if cloned twice), lines added and removed, top languages by lines changed (lockfiles, minified, vendored and data files left out), top repos, favorite commit word, weekend share, time of day, busiest day, streak. From `gh api graphql`: GitHub's contribution calendar (the green squares, private work as counts only), total commits, top repos with their main language, PRs opened and merged, issues, reviews, new repos; GitHub returns at most 100 PRs, issues or reviews per query, so details cover those and totals count all. From the account export: PRs (and merged), issues, comments, reviews, releases and new repos, plus commits when git is installed (the export's repos are read in place). Your commits are matched by git email: `--me` overrides; otherwise it uses your git `user.email`, the export's emails and your GitHub noreply address. Commit, PR and issue titles and repo names can show on cards; `--hide-names` replaces them.

**Browser history.** Pages visited, top 5 sites, YouTube videos opened (titles from the page title), Shorts, most rewatched videos, Netflix viewing sessions (Netflix pages don't name the title), Reddit communities visited, time of day and pages by month. A reload of the same page within 30 minutes counts once. Search engines, sign-in pages and local addresses are left out. Full addresses, search terms and other page titles are never shown. Only this browser on this computer, except Safari, which also holds pages from your iPhone and iPad when Safari syncs through iCloud (the recap says so). Pages that only redirected (sign-in hops) or failed to load are left out in Safari. Chrome keeps about 90 days, so the recap says which days it covers.

**Ski (Garmin).** Ski and snowboard days: vertical, top speed, mountains, biggest day, runs, longest run and time on lifts (these need the original FIT files), earliest start. Times are local to each mountain. Only with `--app ski`. Vertical is Garmin's elevation loss. See `generic.md#ski`.

## Not supported (yet)

Bumble (export format not documented publicly), Garmin (except ski days), Google Fit, Pinterest, Duolingo, Steam (no export file), Kindle, Uber Eats order details. If such a download contains a CSV or a JSON list with dates, `--app generic` still makes a recap.
