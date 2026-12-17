# Getting each app's data, and what it can show

Menus move; if a step doesn't match, search the app's help center for "download your data". Waits are what the apps state or commonly take. Every app sends a zip by email or in the app; give `wrapped.py` the zip as is.

| App | How to request | Wait | Files read |
|---|---|---|---|
| Netflix (quick) | netflix.com > Account > Profiles > pick a profile > Viewing activity > Download all | Instant | `NetflixViewingHistory.csv` |
| Netflix (full) | netflix.com/account/getmyinfo | Up to 30 days | `CONTENT_INTERACTION/ViewingActivity.csv` |
| YouTube, YouTube Music | takeout.google.com > Deselect all > YouTube and YouTube Music > "All YouTube data included": only history > "Multiple formats": history as JSON | Minutes to a day | `watch-history.json` (or `.html`) |
| Spotify | Account > Privacy settings > Download your data > Extended streaming history | Up to 30 days (1-year "Account data" in about 5 days) | `Streaming_History_Audio_*.json`, `endsong_*.json`, `StreamingHistory*.json` |
| Strava | strava.com > Settings > My Account > Download or Delete Your Account > Request your archive | Hours | `activities.csv` |
| Goodreads | My Books > Import and export > Export library | Instant | `goodreads_library_export.csv` |
| Letterboxd | Settings > Data > Export your data | Instant | `diary.csv` (else `watched.csv`) |
| Tinder | account.gotinder.com/data (sign in, request) | 1 to 3 days | `data.json` / `tinder.json` |
| Hinge | App > Settings > Download My Data | 24 to 48 hours | `matches.json` |
| Instagram | Accounts Center > Your information and permissions > Download your information > Some of your information or All > Format **JSON** | Hours to 2 days | `messages/inbox/*/message_*.json`, `likes/liked_posts.json`, `comments/post_comments_*.json`, `content/posts_*.json`, `stories.json`, `reels.json`, `following.json` |
| TikTok | Profile > menu > Settings and privacy > Account > Download your data > file format **JSON** | A few days | `user_data_tiktok.json` (older: `user_data.json`) |
| WhatsApp | Open a chat > menu (Android: ⋮ > More; iPhone: tap the name) > Export chat > Without media | Instant | `WhatsApp Chat with NAME.txt`, or `_chat.txt` in the iPhone zip |
| Discord | User Settings > Data & Privacy > Request all of my data | Up to 30 days | `messages/c*/messages.json` (or `.csv`), `channel.json`, `messages/index.json` |

## What each recap can and can't show

**Netflix.** Full file: hours watched, top shows by hours, episodes vs movies, biggest binge (most episodes of one show in a day), time of day, streak, profiles. Trailers and previews (rows with a "Supplemental Video Type") are left out. Quick file: titles and dates only, so counts not hours and no time of day. Titles are split into show and episode at "Season", "Series", "Part" or "Volume".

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

## Not supported (yet)

Bumble (export format not documented publicly), Snapchat, Apple Health, Garmin, Facebook, X/Twitter, Reddit, Steam (no export file), Kindle. If such a download contains a CSV or a JSON list with dates, `--app generic` still makes a recap.
