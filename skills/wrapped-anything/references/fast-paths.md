# Getting a recap today, without waiting for a data request

Most privacy downloads take days, and some say "up to 30 days". People want their recap now, often in December. This page lists, for each app, the fastest source that gives a real recap the same day, what it can and can't show, and what to request in parallel. Waits are what the app's help pages state or what is commonly reported; they change, so say "usually" when you quote them.

**The rule:** start the full request right away (it costs nothing), make a recap today from the fastest source, then run `wrapped.py` again on the full download when it arrives. The recap always says which days the data covers ("Partial data: this export covers 88 days...").

## Same day, full recap

| App | Fastest source | Wait |
|---|---|---|
| Netflix | Account > Profiles > a profile > Viewing activity > Download all (`NetflixViewingHistory.csv`) | Instant. Titles and dates only (counts, not hours). The full request with hours is up to 30 days. |
| Goodreads | My Books > Import and export > Export library | Instant |
| Peacock | No download. An agent with the user's signed-in browser reads each show page's progress bars (`browser-collect.md#peacock`) | Minutes. All time, no dates. NBCUniversal's privacy request takes 45 days or more. |
| Letterboxd | Settings > Data > Export your data | Instant |
| WhatsApp | Export chat > Without media, per chat | Instant |
| Telegram | Telegram Desktop > Export Telegram data (JSON) | Instant, but Telegram may make a first export wait 24 hours |
| Apple Health | Health app > your picture > Export All Health Data | Minutes, on the phone. It also holds workouts that Strava, Garmin or other apps synced to Health. |
| YouTube, YouTube Music | Google Takeout with **only** YouTube selected, and only "history" in its options | Usually minutes to a few hours when nothing else is selected |
| GitHub | A folder of the user's git repos (`wrapped.py ~/code`), and/or `gh api graphql` with `references/github-contributions.graphql` (one year per run) | Instant. The account export (Settings > Account > Export account data) is emailed when ready and adds issues, comments and releases. |
| Strava | Settings > My Account > Request your archive | Usually a few hours. Same day: the Apple Health export, if Strava syncs to Health. |

## Same day, partial recap

| App | Fastest source | What it shows | Full request |
|---|---|---|---|
| Apple Music | Mac or PC: Music app (or iTunes) > File > Library > Export Library, which writes `Library.xml` | All-time plays per song, top artists, songs and albums, skips, estimated minutes. No dates per play, so always "all time" and no time of day. | privacy.apple.com, up to 7 days, adds a date for each play |
| YouTube (no Takeout yet) | Browser history file (below) | Videos opened in that browser, most rewatched, Shorts, time of day | Takeout |
| Netflix (want time of day) | Browser history file | Viewing sessions and time of day in that browser (Netflix pages don't name titles) | The viewing activity CSV has titles |
| Reddit | Browser history file | Communities visited and when | reddit.com/settings/data-request, up to 30 days, adds comments and posts |
| Snapchat | Settings > My Data, tick only the categories needed and a short date range | Chats and snaps for that range (Snapchat keeps only about a month of snaps anyway) | Same request, wider range |
| Instagram, Facebook | Download your information > Some of your information, pick only Messages (or Likes) and a date range, JSON | That category and range | Meta says a download can take up to 30 days; small, narrow requests are usually much faster |

## No same-day source

| App | Why | What to say |
|---|---|---|
| Spotify extended history | Only the "Extended streaming history" request has every play; it states up to 30 days. "Account data" (about the last year) usually arrives in about 5 days. | Request both now; the 1-year file makes a recap first and the recap says it is one year only. Spotify's own Wrapped covers the current year. |
| Discord | Discord states up to 30 days. | Request now. Don't suggest third-party chat exporters: they need the account token, which breaks Discord's terms and risks the account. |
| Tinder, Hinge, X, Uber, Amazon | Usually 1 to 3 days (Amazon can be longer). | Request now and make the recap when the email arrives. Uber's is often minutes. |
| TikTok | Usually a few days. | Request JSON format now. |

## Browser history (the same-day fallback for web apps)

`wrapped.py` reads the browser's own history database. It is on the computer already:

- **Chrome, Edge, Brave, Arc, Vivaldi:** the file named `History` in the profile folder. Find it on `chrome://version` ("Profile Path"). Chrome keeps about 90 days.
- **Firefox:** `places.sqlite` in the profile folder (about:support > Profile Folder). Keeps longer.
- **Safari:** `~/Library/Safari/History.db`. macOS asks for Full Disk Access to copy it. Keeps about a year by default.

Copy the file somewhere else first (the browser locks it while it runs), then run `python3 scripts/wrapped.py ~/Desktop/History`. The recap shows pages visited, top sites, YouTube videos opened and most rewatched, Netflix sessions, Reddit communities and time of day. It covers this browser on this computer only (Safari also includes iPhone and iPad pages when Safari syncs through iCloud; the recap says when), not TVs; say so. Full addresses, search terms and other page titles are never shown, but the top sites card names the sites, so the user should look at it before sharing.
