# Getting the data with the user's signed-in browser

When you (the agent) can drive a browser the user is signed in to, such as Claude in Chrome, the Claude desktop app's built-in browser, or another browser tool, you can do the "get your data" step for the user instead of handing them menu directions. This makes the recap close to one ask: "make my Netflix Wrapped".

## Rules

- **The user signs in.** Never type a password, a one-time code or an answer to a security question. If a page asks for one, stop and ask the user to sign in themselves, then carry on.
- **Ask before anything that sends or can't be undone**: submitting a data request form, accepting terms, downloading a file. One "yes, go ahead" from the user covers the steps they asked for.
- **Read only.** Don't press Play, Watch, Resume, Like, Follow, Add to list or anything that changes the account. Don't change settings, profiles or privacy choices.
- **Stay on the app's own site.** Only open the pages this file names, on the app's own domain. Don't follow links found in emails or pages to other sites.
- **Keep the data local.** Save files to the user's computer and run `scripts/wrapped.py` on them. Don't paste the rows into chat or upload them anywhere.
- If a site blocks automated browsing or the page doesn't match these steps, give the user the manual steps from `references/apps.md` instead of working around it.

## Instant exports (agent clicks the download)

| App | Page to open | What to click | File |
|---|---|---|---|
| Netflix | netflix.com/viewingactivity (pick the profile first at netflix.com/browse) | **Download all** at the bottom | `NetflixViewingHistory.csv` |
| Goodreads | goodreads.com/review/import | **Export Library**, wait for the link, click it | `goodreads_library_export.csv` |
| Letterboxd | letterboxd.com/settings/data/ | **Export your data** | a zip with `diary.csv` |
| GitHub | no browser needed: `gh api graphql` with `references/github-contributions.graphql`, or a folder of git repos | | `github-YEAR.json` |

## Requests the agent can start (data arrives later)

Fill and submit only after the user says yes. Pick only the categories the recap needs, which makes the download arrive sooner.

| App | Page to open | What to pick |
|---|---|---|
| YouTube, YouTube Music | takeout.google.com | Deselect all, tick YouTube and YouTube Music, "All YouTube data included": only history, "Multiple formats": history as JSON, then Next and Create export |
| Netflix (full, with hours) | netflix.com/account/getmyinfo | Submit request; Netflix emails a confirmation link the user must click |
| Spotify | spotify.com/account/privacy | Tick Extended streaming history (and Account data for a faster 1-year file), Request data; the user confirms by email |
| Strava | strava.com > Settings > My Account > Download or Delete Your Account | Request your archive (the same page deletes accounts: never press that) |
| Instagram, Facebook | Accounts Center > Your information and permissions > Download your information | Some of your information, only Messages or Likes, a date range, format JSON |
| Amazon | amazon.com/hz/privacy-central/data-requests | Your Orders |
| Reddit | reddit.com/settings/data-request | Submit |
| Tinder | account.gotinder.com/data | Request |
| X (Twitter) | Settings > Your account > Download an archive of your data | Request archive (asks for the password: the user types it) |
| Uber | myprivacy.uber.com | Download your data |
| Snapchat | Snapchat on the web > Settings > My Data | Export JSON files, only the categories needed, a short date range |
| TikTok, Hinge, Discord, WhatsApp, Telegram, Apple Health, Apple Music | in the phone or desktop app, not the website | Give the user the steps in `references/apps.md` |

## Apps with no download: read the user's own pages

### Peacock

Peacock has no export. Its show pages draw a progress bar under every episode the profile has watched, so `scripts/collect/peacock.js` reads those bars season by season. No dates are shown, so the recap is all time.

1. Open peacocktv.com. If it shows Sign in, ask the user to sign in and pick the profile to recap. Profile names are personal; don't put them in the recap.
2. On peacocktv.com/watch/home, run the whole of `scripts/collect/peacock.js` in the page (with a page-evaluate tool, drop the first comment lines and the final semicolon if the tool wants one expression), then `await wrappedPeacock.continueWatching()` to list the shows the profile is partway through. Ask the user if there are other shows they finished (finished shows leave Continue Watching).
3. For each show: open its page (search for it, or click its tile in a row other than Continue Watching, because Continue Watching tiles start playback). Its address looks like `/watch/asset/tv/<name>/<id>`. Run `peacock.js` again on that page (a page load clears it), then `await wrappedPeacock.collectShow()`. It returns the show name, total episodes, and how many were watched. Rows are kept in the browser's storage for peacocktv.com between pages.
4. When every show is done, `wrappedPeacock.download()` saves `peacock-watched.csv` to the browser's download folder (ask before downloading), or `wrappedPeacock.csv()` returns the text for you to write to a file yourself.
5. `python3 scripts/wrapped.py peacock-watched.csv`. Then `wrappedPeacock.reset()` clears the rows from the browser.

What it shows: hours watched (episode length times the share watched), episodes finished (90% or more), top shows, finished shows, the deepest season reached, episodes started and left before halfway, and a rewatch line when the same show was watched in two versions (The Office and The Office: Superfan Episodes count as one show). It can't show dates, time of day, streaks, or how many times one episode was rewatched (Peacock keeps only the latest progress). Movies don't show progress on these pages and are left out.

A full data request is possible through NBCUniversal's privacy form (the "Your Privacy Choices" link at the bottom of peacocktv.com), but it can take 45 days or more, and Wrapped Anything doesn't read that file yet.

## Apps not covered here

For any other app, look for "Download your data", "Export", "Privacy" or "Your information" in the account settings, start the request with the user's OK, and run `scripts/detect.py` on what arrives. If the site has no download at all, tell the user plainly rather than scraping pages this file doesn't describe.
