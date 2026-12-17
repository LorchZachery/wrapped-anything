"""Browser history: a same-day source while an app's data request is pending. Reads a copy of the browser's
own history database, which is on the computer already:

  Chrome / Edge / Brave / Arc / Vivaldi: the 'History' file in the browser profile folder
  Firefox: 'places.sqlite' in the profile folder
  Safari: '~/Library/Safari/History.db' (macOS asks for Full Disk Access to copy it)

Copy the file first (the browser locks it while open) and give the copy to wrapped.py. Chrome keeps about
90 days of history; Firefox and Safari keep longer. Only visits on this browser and computer are there.

The recap covers YouTube videos watched in the browser (titles come from the page title), Netflix viewing
sessions, Reddit communities visited and the sites you visit most. Browser history is sensitive: only the top
sites and those three apps are shown, never full addresses or other page titles.
"""
import collections
import datetime as dt
import os
import re
import sqlite3
import tempfile
from urllib.parse import parse_qs, urlparse

import recap as R
from wrappedkit import WrappedError, clean, event

ID = "browser"
LABEL = "Browser history"
COLORS = ("#7c9cff", "#0d1230")
CHROME_EPOCH = dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc)
SAFARI_EPOCH = dt.datetime(2001, 1, 1, tzinfo=dt.timezone.utc)
MAX_BYTES = 2 * 1024 ** 3
SKIP_HOSTS = re.compile(r"(^|\.)(google\.[a-z.]+|bing\.com|duckduckgo\.com|localhost|accounts\.[a-z.]+|login\.[a-z.]+)$|^\d+\.\d+\.\d+\.\d+$")


def detect(src):
    out = []
    for f in src.find(r"(^|/)(History|places\.sqlite|History\.db)$"):
        if src.head(f, 16).startswith(b"SQLite format 3"):
            out.append(f)
    return out


def _when(f):
    try:
        return f()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _rows(path):
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    con.text_factory = lambda b: b.decode("utf-8", "replace")
    try:
        tables = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if {"urls", "visits"} <= tables:  # Chromium
            q = ("select u.url, u.title, v.visit_time from visits v join urls u on u.id = v.url "
                 "where v.visit_time > 0")
            for url, title, t in con.execute(q):
                yield url, title, _when(lambda: CHROME_EPOCH + dt.timedelta(microseconds=t))
        elif {"moz_places", "moz_historyvisits"} <= tables:  # Firefox
            q = ("select p.url, p.title, v.visit_date from moz_historyvisits v join moz_places p on p.id = v.place_id "
                 "where v.visit_date > 0")
            for url, title, t in con.execute(q):
                yield url, title, _when(lambda: dt.datetime.fromtimestamp(t / 1e6, dt.timezone.utc))
        elif {"history_items", "history_visits"} <= tables:  # Safari
            cols = {r[1] for r in con.execute("pragma table_info(history_visits)")}
            q = "select i.url, v.title, v.visit_time from history_visits v join history_items i on i.id = v.history_item"
            if {"redirect_destination", "load_successful"} <= cols:
                # A page that redirected (sign-in hops, short links) or failed to load isn't a page someone saw.
                q += " where v.redirect_destination is null and v.load_successful != 0"
            for url, title, t in con.execute(q):
                yield url, title, _when(lambda: SAFARI_EPOCH + dt.timedelta(seconds=t))
        else:
            raise WrappedError("This SQLite file isn't a Chrome, Edge, Firefox or Safari history database.")
    finally:
        con.close()


def _synced(path):
    """Safari marks visits that came from the user's other devices through iCloud with origin 1."""
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    try:
        return con.execute("select 1 from history_visits where origin = 1 limit 1").fetchone() is not None
    except sqlite3.DatabaseError:
        return False
    finally:
        con.close()


def _host(u):
    h = (u.hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def parse(src, files, ctx):
    events, notes = [], []
    browsers, synced = set(), False
    for f in files:
        if src.sizes.get(f, 0) > MAX_BYTES:
            notes.append(f"Skipped {f}: larger than 2 GB.")
            continue
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "h.sqlite")
            with src.open(f) as fin, open(path, "wb") as fout:
                while True:
                    b = fin.read(1 << 20)
                    if not b:
                        break
                    fout.write(b)
            browsers.add("Firefox" if f.endswith("places.sqlite") else "Safari" if f.endswith("History.db") else "Chromium")
            synced = synced or (f.endswith("History.db") and _synced(path))
            last = {}
            try:
                rows = sorted((x for x in _rows(path) if x[2] is not None), key=lambda x: x[2])
            except (sqlite3.DatabaseError, UnicodeDecodeError) as e:
                raise WrappedError(f"{f} could not be read ({e}). Close the browser, copy the file again and retry.")
            for url, title, at in rows:
                if not isinstance(url, str) or not url.startswith(("http://", "https://")):
                    continue
                if at is None or not (dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc) < at < dt.datetime(2100, 1, 1, tzinfo=dt.timezone.utc)):
                    continue
                try:
                    u = urlparse(url)
                    host = _host(u)
                except ValueError:
                    continue
                if not host or SKIP_HOSTS.search(host):
                    continue
                key = (host, u.path, u.query)
                if key in last and (at - last[key]).total_seconds() < 1800 and at >= last[key]:
                    continue  # reloads and redirects within half an hour count once
                last[key] = at
                title = clean(title) if isinstance(title, str) else ""
                kind, t, g = "visit", "", host
                if host.endswith("youtube.com") and (u.path == "/watch" or u.path.startswith("/shorts/")):
                    vid = (parse_qs(u.query).get("v") or [u.path[8:]])[0]
                    # "(3) " is YouTube's unread-notification count, not part of the video's name.
                    name = re.sub(r"^\(\d+\)\s*", "", re.sub(r"\s*-\s*YouTube$", "", title))
                    kind, t, g = "youtube", name or vid, "Shorts" if u.path.startswith("/shorts/") else ""
                    if re.fullmatch(r"(\(\d+\)\s*)?YouTube", title or "YouTube"):
                        t = vid
                elif host.endswith("netflix.com") and u.path.startswith("/watch/"):
                    kind, t = "netflix", u.path.split("/")[2]
                elif host.endswith("reddit.com"):
                    m = re.match(r"^/r/([A-Za-z0-9_]{2,21})", u.path)
                    if m:
                        kind, t, g = "reddit", "", "r/" + m.group(1)
                events.append(event(ID, kind, at, t, g, extra={"host": host}))
    if events:
        span = (max(e["at"] for e in events) - min(e["at"] for e in events)).days + 1
        where = ("on this Mac and your other Apple devices that sync Safari through iCloud" if synced
                 else "on this computer only")
        keeps = " (Chrome keeps about 90 days)" if "Chromium" in browsers else ""
        notes.append(f"Browser history from {', '.join(sorted(browsers))} covers {R.plural(span, 'day')} {where}{keeps}. "
                     "Other browsers and TV viewing aren't here.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    yt = [e for e in ev if e["kind"] == "youtube"]
    nf = [e for e in ev if e["kind"] == "netflix"]
    rd = [e for e in ev if e["kind"] == "reddit"]
    cs = []
    sites = collections.Counter(e["extra"]["host"] for e in ev)
    days = len(R.days(ev))
    cs.append(R.big("Pages visited", R.n(len(ev)), f"on {R.plural(len(sites), 'site')} over {R.plural(days, 'day')}", "🌐"))
    tot = sum(sites.values())
    cs.append(R.top("Your top sites", [(k, R.plural(v, "visit"), v / tot) for k, v in sites.most_common(5)]))
    if yt:
        shorts = sum(1 for e in yt if e["group"] == "Shorts")
        cs.append(R.big("YouTube videos opened", R.n(len(yt)), f"{R.n(shorts)} of them Shorts" if shorts else "in this browser", "▶️"))
        titled = [e for e in yt if e["title"] and not re.fullmatch(r"[\w-]{11}", e["title"])]
        again = collections.Counter(e["title"] for e in titled)
        rep = [(k, R.plural(v, "time"), None) for k, v in again.most_common(5) if v >= 2]
        if rep:
            cs.append(R.top("Most rewatched", rep))
    if nf:
        sessions = 0
        lastt = None
        for e in sorted(nf, key=lambda e: e["at"]):
            if not lastt or (e["at"] - lastt).total_seconds() > 3 * 3600:
                sessions += 1
            lastt = e["at"]
        cs.append(R.big("Netflix in the browser", R.plural(sessions, "viewing session"),
                        f"{R.plural(len({e['title'] for e in nf}), 'title')} (Netflix pages don't name them)", "🍿"))
    if rd:
        cs.append(R.top("Reddit communities you visited", R.top_items(rd, "group", 5, None, lambda v: R.plural(v, "visit"))))
    cs.append(R.heat("When you browse", ev))
    cs.append(R.bars("Pages by month", R.MONTHS, R.by_month(ev)))
    for name, text in R.time_personality(ev, "browsing"):
        cs.append(R.line(name, text))
    return cs
