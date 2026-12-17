"""Apple Music: privacy.apple.com > Request a copy of your data > Apple Media Services information.
Reads "Apple Music Play Activity.csv" (one row per playback event: Song Name or Content Name, Artist Name
or Container Artist Name, Album Name, Event Start Timestamp, Play Duration Milliseconds, Event Type,
Media Type, UTC Offset In Seconds) and, when that is missing, "Apple Music - Play History Daily Tracks.csv"
(Track Description 'Artist - Title', Date Played YYYYMMDD, Play Duration Milliseconds, Play Count).

A play counts from 30 seconds, like Spotify. Newer exports dropped the artist column from Play Activity;
the artist then comes from Container Artist Name, or from the daily file's Track Description when the
same song appears there.

Same-day option: the Music app (Mac, or Apple Music / iTunes on Windows) > File > Library > Export Library
writes Library.xml at once. It has all-time play counts per song (no date for each play), so it makes an
all-time recap of top songs, artists and estimated listening time while the privacy request is pending.
"""
import collections
import datetime as dt
import re

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, parse_iso, to_float

ID = "apple_music"
LABEL = "Apple Music"
COLORS = ("#fa2d48", "#1c0a10")
MIN_MS = 30000


def detect(src):
    out = src.find(r"(^|/)Apple Music Play Activity[^/]*\.csv$") + src.find(r"(^|/)Apple Music - Play History Daily Tracks[^/]*\.csv$")
    if not out:
        for f in src.find(r"\.csv$"):
            head = src.head(f, 4096).decode("utf-8", "replace").split("\n", 1)[0]
            if ("Play Duration Milliseconds" in head and ("Song Name" in head or "Content Name" in head)) or \
                    ("Track Description" in head and "Date Played" in head):
                out.append(f)
    for f in src.find(r"\.xml$"):
        head = src.head(f, 4096).decode("utf-8", "replace")
        if "<plist" in head and ("<key>Tracks</key>" in head or "<key>Music Folder</key>" in head
                                 or "<key>Application Version</key>" in head):
            out.append(f)
    return out


def _g(r, *names):
    for n in names:
        v = clean(r.get(n))
        if v:
            return v
    return ""


def _library(src, f):
    """Music / iTunes Library.xml (a plist): one event per song with its all-time play count."""
    import plistlib
    try:
        d = plistlib.loads(src.read_bytes(f))
    except Exception as e:  # malformed or not a plist
        raise WrappedError(f"{f} could not be read as a Music library file ({type(e).__name__}). Export it again "
                           "with File > Library > Export Library.")
    out, skipped = [], 0
    tracks = d.get("Tracks") if isinstance(d, dict) else None
    for t in (tracks.values() if isinstance(tracks, dict) else []):
        if not isinstance(t, dict):
            continue
        if t.get("Podcast") or t.get("Movie") or t.get("TV Show") or t.get("Music Video") or t.get("Audiobook"):
            skipped += 1
            continue
        plays = t.get("Play Count")
        if not isinstance(plays, int) or not (0 < plays < 1_000_000):
            continue
        ms = t.get("Total Time") if isinstance(t.get("Total Time"), int) and 0 < t.get("Total Time") < 86_400_000 else 0
        when = t.get("Play Date UTC") or t.get("Date Added")
        if not isinstance(when, dt.datetime):
            when = dt.datetime(2000, 1, 1)
        when = when.replace(tzinfo=dt.timezone.utc) if when.tzinfo is None else when
        added = t.get("Date Added") if isinstance(t.get("Date Added"), dt.datetime) else None
        out.append(event(ID, "library", when, clean(t.get("Name")), clean(t.get("Artist") or t.get("Album Artist")),
                         plays * ms / 1000.0, count=plays, date_only=True,
                         extra={"album": clean(t.get("Album")), "skips": t.get("Skip Count") if isinstance(t.get("Skip Count"), int) else 0,
                                "added": added.year if added else None}))
    return out, skipped


def parse(src, files, ctx):
    events, notes = [], []
    xml = [f for f in files if f.lower().endswith(".xml")]
    if xml and len(xml) == len(files):
        skipped = 0
        for f in xml:
            ev, sk = _library(src, f)
            events += ev
            skipped += sk
        notes.append("Made from the Music app's library file: all-time play counts per song, with no date for each "
                     "play, so there is no time of day, streak or by-month card. Minutes are play counts times song length "
                     "(an estimate: skipped plays count in full). The privacy download (Apple Music Play Activity.csv) adds dates.")
        if skipped:
            notes.append(f"Left out {R.plural(skipped, 'podcast, video or audiobook')}.")
        return {"events": events, "notes": notes, "facts": {"all_time_only": True, "library": True}}
    files = [f for f in files if not f.lower().endswith(".xml")]
    activity, daily = [], []
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        if "Track Description" in head and "Date Played" in head:
            daily += rows
        elif "Play Duration Milliseconds" in head:
            activity += rows
    artist_of = {}
    for r in daily:
        desc = clean(r.get("Track Description"))
        if " - " in desc:
            a, t = desc.split(" - ", 1)
            artist_of.setdefault(t.strip().lower(), a.strip())
    short = video = 0
    if activity:
        no_artist = 0
        for r in activity:
            et = clean(r.get("Event Type")).upper()
            if et and et not in ("PLAY_END", "PLAY_END_EVENT"):
                continue
            if re.search(r"video", clean(r.get("Media Type")), re.I):
                video += 1
                continue
            ms = to_float(r.get("Play Duration Milliseconds")) or 0
            if not (0 <= ms < 86400000):
                continue
            if ms < MIN_MS:
                short += 1
                continue
            at = parse_iso(_g(r, "Event Start Timestamp", "Event End Timestamp", "Event Received Timestamp"))
            if not at:
                continue
            off = to_float(r.get("UTC Offset In Seconds"))
            if off is not None and abs(off) <= 14 * 3600 and int(off) % 900 == 0:
                at = at.astimezone(dt.timezone(dt.timedelta(seconds=int(off))))
            song = _g(r, "Song Name", "Content Name")
            artist = _g(r, "Artist Name", "Container Artist Name") or artist_of.get(song.lower(), "")
            if not artist:
                no_artist += 1
            if not song:
                continue
            events.append(event(ID, "play", at, song, artist, ms / 1000.0, extra={"album": _g(r, "Album Name", "Container Album Name")}))
        if no_artist:
            notes.append(f"{no_artist:,} plays have no artist in Apple's file (newer exports dropped that column), "
                         "so they are missing from the artist cards.")
        if short:
            notes.append(f"Left out {R.plural(short, 'play')} shorter than 30 seconds (skips and previews).")
        if video:
            notes.append(f"Left out {R.plural(video, 'music video play')}.")
    elif daily:
        for r in daily:
            d = re.sub(r"\D", "", clean(r.get("Date Played")))
            try:
                day = dt.datetime(int(d[:4]), int(d[4:6]), int(d[6:8]), tzinfo=dt.timezone.utc)
            except (ValueError, IndexError):
                continue
            desc = clean(r.get("Track Description"))
            artist, song = (desc.split(" - ", 1) + [""])[:2] if " - " in desc else ("", desc)
            ms = to_float(r.get("Play Duration Milliseconds")) or 0
            plays = int(to_float(r.get("Play Count")) or 1)
            if not (0 <= ms < 86400000 * 31) or plays <= 0:
                continue
            if ms / plays < MIN_MS:
                short += plays
                continue
            events.append(event(ID, "play", day, song.strip(), artist.strip(), ms / 1000.0, count=min(plays, 10000), date_only=True))
        notes.append("Only the daily summary file was found: it has days but no times of day. "
                     "Apple Music Play Activity.csv (same download) adds time-of-day cards.")
        if short:
            notes.append(f"Left out {short:,} plays that averaged under 30 seconds.")
    return {"events": events, "notes": notes, "facts": {}}


def _library_cards(ev, ctx, parsed):
    plays = R.total(ev)
    secs = R.total(ev, "seconds")
    cs = [R.big("Plays", R.n(plays), f"about {R.n(round(secs / 60))} minutes · {R.plural(len(ev), 'song')} played", "🎧")]
    by_plays = lambda v: R.plural(v, "play")
    artists = [e for e in ev if e["group"]]
    if artists:
        cs.append(R.top("Top artists", R.top_items(artists, "group", 5, None, by_plays),
                        note=f"{R.plural(len(R.counter(artists, 'group')), 'artist')} in all"))
    top = sorted(ev, key=lambda e: (-e["count"], e["title"]))[:5]
    cs.append(R.top("Top songs", [(e["title"] + (f" · {e['group']}" if e["group"] else ""), by_plays(e["count"]), None) for e in top]))
    albums = [dict(e, group=e["extra"]["album"]) for e in ev if e["extra"].get("album")]
    if albums:
        cs.append(R.top("Top albums", R.top_items(albums, "group", 5, None, by_plays)))
    skips = sum(e["extra"].get("skips", 0) for e in ev)
    if skips:
        cs.append(R.big("Skips", R.n(skips), f"{R.pct(skips, plays + skips):.0f}% of the times a song started", "⏭️"))
    yrs = {}
    for e in ev:
        if e["extra"].get("added"):
            yrs[e["extra"]["added"]] = yrs.get(e["extra"]["added"], 0) + 1
    if len(yrs) >= 2:
        ks = sorted(yrs)
        cs.append(R.bars("Songs added by year", [str(k) for k in ks], [yrs[k] for k in ks]))
    if artists:
        c = R.counter(artists, "group")
        a, v = c.most_common(1)[0]
        if v / (sum(c.values()) or 1) >= 0.2 and len(c) >= 5:
            cs.append(R.line("Superfan", f"{v / sum(c.values()):.0%} of your plays went to {a}."))
    return cs


def cards(ev, ctx, parsed):
    if (parsed.get("facts") or {}).get("library"):
        return _library_cards(ev, ctx, parsed)
    secs = R.total(ev, "seconds")
    plays = R.total(ev)
    w = lambda e: e["seconds"] or 0
    cs = [R.big("Minutes listened", R.n(round(secs / 60)), f"{R.plural(plays, 'play')} · {R.hours_text(secs)}", "🎧")]
    artists = [e for e in ev if e["group"]]
    if artists:
        cs.append(R.top("Top artists", R.top_items(artists, "group", 5, w, lambda v: f"{R.n(round(v / 60))} min"),
                        note=f"{R.plural(len(R.counter(artists, 'group')), 'artist')} in all"))
    songs = collections.Counter()
    for e in ev:
        songs[(e["title"], e["group"])] += e["count"]
    if songs:
        cs.append(R.top("Top songs", [(t + (f" · {a}" if a else ""), R.plural(v, "play"), None) for (t, a), v in songs.most_common(5)]))
    cs.append(R.heat("When you listen", ev, w))
    vals = R.by_month(ev, w)
    cs.append(R.bars("Minutes by month", R.MONTHS, vals, [R.n(round(v / 60)) for v in vals]))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    d, v = R.biggest_day(ev, w)
    if d:
        cs.append(R.big("Biggest day", R.day_text(d), R.hours_text(v) + R.tie_text(ev, v, w)))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, w, True)
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "listening", w):
        cs.append(R.line(name, text))
    if artists:
        c = R.counter(artists, "group", w)
        top, v = c.most_common(1)[0]
        share = v / (sum(c.values()) or 1)
        if share >= 0.2 and len(c) >= 5:
            cs.append(R.line("Superfan", f"{share:.0%} of your listening went to {top}."))
    return cs
