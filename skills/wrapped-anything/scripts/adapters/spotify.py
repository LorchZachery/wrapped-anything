"""Spotify: Extended streaming history (Streaming_History_Audio_*.json, older endsong_*.json) or the
one-year account data (StreamingHistory_music_*.json / StreamingHistory0.json, StreamingHistory_podcast_*.json).

For deeper Spotify stats (one artist's history, skip rates, podcasts), the spotify-all-time-stats skill
goes further; this adapter gives the same Wrapped-style cards as every other app.
"""
import re

import recap as R
from wrappedkit import clean, event, parse_iso

ID = "spotify"
LABEL = "Spotify"
COLORS = ("#1ed760", "#121212")
MIN_MS = 30000


def detect(src):
    return [f for f in src.find(r"(^|/)(Streaming_History_(Audio|Video)[^/]*|endsong_?\d*|StreamingHistory[^/]*)\.json$")
            if "Video_Downloads" not in f]


def parse(src, files, ctx):
    ext = [f for f in files if re.search(r"Streaming_History_|endsong", f)]
    use = ext or files  # extended history already contains everything in the 1-year files
    events, short, notes = [], 0, []
    for f in use:
        data = src.read_json(f)
        if not isinstance(data, list):
            continue
        for r in data:
            if not isinstance(r, dict):
                continue
            if "ts" in r:
                at = parse_iso(r.get("ts"))
                ms = r.get("ms_played") or 0
                track, artist = r.get("master_metadata_track_name"), r.get("master_metadata_album_artist_name")
                ep, show = r.get("episode_name"), r.get("episode_show_name")
                if track:
                    kind, title, group = "listen", track, artist
                elif ep:
                    kind, title, group = "podcast", ep, show
                elif r.get("audiobook_title"):
                    kind, title, group = "audiobook", r.get("audiobook_chapter_title") or r.get("audiobook_title"), r.get("audiobook_title")
                else:
                    continue
                album = clean(r.get("master_metadata_album_album_name"))
            elif "endTime" in r:
                at = parse_iso(r.get("endTime"))
                ms = r.get("msPlayed") or 0
                if r.get("podcastName"):
                    kind, title, group = "podcast", r.get("episodeName"), r.get("podcastName")
                else:
                    kind, title, group = "listen", r.get("trackName"), r.get("artistName")
                album = ""
                if title in ("Unknown Track",) and group in ("Unknown Artist",):
                    continue
            else:
                continue
            if not at or not isinstance(ms, (int, float)) or ms <= 0:
                continue
            counted = ms >= MIN_MS
            if not counted:
                short += 1
            events.append(event(ID, kind, at, title, group, ms / 1000.0, count=1 if counted else 0,
                                extra={"album": album}))
    if short:
        notes.append(f"{short:,} plays under 30 seconds add to minutes but not to play counts.")
    if not ext and files:
        notes.append("This is the one-year account data. For all time, request Extended streaming history "
                     "in Spotify's privacy settings.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    music = [e for e in ev if e["kind"] == "listen"]
    pods = [e for e in ev if e["kind"] == "podcast"]
    w = lambda e: e["seconds"] or 0
    secs = R.total(ev, "seconds")
    cs = [R.big("Minutes listened", f"{secs / 60:,.0f}", f"{R.hours_text(secs)} · {R.plural(R.total(ev), 'play')}", "🎧")]
    if music:
        cs.append(R.top("Top artists", R.top_items(music, "group", 5, w, R.hours_text),
                        note=f"{R.plural(len(R.counter(music, 'group')), 'different artist')}"))
        plays = R.counter(music, lambda e: f"{e['title']} · {e['group']}")
        cs.append(R.top("Top songs", [(k, R.plural(v, "play")) for k, v in plays.most_common(5)],
                        note=f"{R.plural(len(plays), 'different song')}"))
    if pods:
        cs.append(R.top("Top podcasts", R.top_items(pods, "group", 3, w, R.hours_text)))
    cs.append(R.heat("When you listen", ev, w))
    cs.append(R.bars("By month", R.MONTHS, R.by_month(ev, w), [R.hours_text(v) for v in R.by_month(ev, w)]))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, w, True)
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "listening", w):
        cs.append(R.line(name, text))
    if music:
        a, v = R.counter(music, "group", w).most_common(1)[0]
        share = v / (R.total(music, "seconds") or 1)
        if share >= 0.15:
            cs.append(R.line("Superfan", f"{share:.0%} of your music time was {a}."))
    return cs
