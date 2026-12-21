"""Peacock: peacock-watched.csv, made from the user's own signed-in Peacock pages (Peacock has no download).
One row per episode that shows watch progress: show, season, episode, episode_title, runtime_minutes,
watched_percent, and optionally show_episodes (the show's total episode count) and profile.

How the file is made: references/browser-collect.md#peacock. An agent with a browser the user is signed in to
opens each show from Continue Watching and reads the progress bar under every episode. Peacock shows no date for a
watch, so the recap is always all time. A data request to NBCUniversal (Your Privacy Choices) can take up to
45 days and is not needed for this.
"""
import collections

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, to_float

ID = "peacock"
LABEL = "Peacock"
COLORS = ("#f5c518", "#0b0b0f")
HOW_TO = "references/browser-collect.md#peacock"
WATCHED = 90     # percent: counts as a finished episode
STARTED = 50     # below this, an episode was started and left


def detect(src):
    out = []
    for f in src.find(r"\.csv$"):
        head = src.head(f, 400).decode("utf-8", "ignore").lstrip("\ufeff").split("\n", 1)[0].lower()
        cols = [c.strip().strip('"') for c in head.split(",")]
        if "show" in cols and "watched_percent" in cols and "runtime_minutes" in cols:
            out.append(f)
    return out


def parse(src, files, ctx):
    import datetime as dt
    when = dt.datetime(2000, 1, 1, tzinfo=dt.timezone.utc)   # no dates in the source; never shown
    events, notes, totals, profiles = [], [], {}, set()
    seen = set()
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        for r in rows:
            show = clean(r.get("show"))
            pct = to_float(r.get("watched_percent"))
            mins = to_float(r.get("runtime_minutes"))
            if not show or pct is None or mins is None or not (0 < mins < 600) or not (0 < pct <= 100):
                continue
            prof = clean(r.get("profile"))
            if ctx.get("profile") and prof and prof.lower() != ctx["profile"].lower():
                continue
            s, e = clean(r.get("season")), clean(r.get("episode"))
            key = (prof, show, s, e)
            if key in seen:
                continue
            seen.add(key)
            if prof:
                profiles.add(prof)
            tot = to_float(r.get("show_episodes"))
            if tot and tot > 0:
                totals[show] = int(tot)
            label = clean(r.get("episode_title")) or (f"S{s} E{e}" if s and e else show)
            events.append(event(ID, "episode", when, label, show, mins * 60 * min(pct, 100) / 100, date_only=True,
                                extra={"season": int(to_float(s) or 0), "episode": int(to_float(e) or 0),
                                       "pct": pct, "runtime": mins}))
    # one show in several versions (The Office and The Office: Superfan Episodes) counts as one show
    variants = collections.defaultdict(set)
    for e in events:
        variants[e["group"].split(":")[0].strip().lower()].add(e["group"])
    merged = {}
    for vs in variants.values():
        if len(vs) >= 2:
            name = min(vs, key=len)
            for v in vs:
                merged[v] = name
    for e in events:
        e["extra"]["version"] = e["group"]
        e["group"] = merged.get(e["group"], e["group"])
    if merged:
        groups = collections.defaultdict(list)
        for v, name in merged.items():
            groups[name].append(v)
        for name, vs in groups.items():
            notes.append(f"{' and '.join(sorted(vs, key=len))} are counted together as {name}.")
    if not events and files:
        raise WrappedError("The Peacock file has no episodes with watch progress. Make it again with the steps in "
                           "references/browser-collect.md#peacock.")
    notes.append("Peacock has no data download, so this was read from the progress bars on your own Peacock show pages. "
                 "It has no dates, so the recap is all time. Minutes are each episode's length times how much of it "
                 f"was watched. An episode counts as watched at {WATCHED}% or more.")
    notes.append("Peacock only marks your latest progress on each episode, so rewatching an episode counts once.")
    if len(profiles) > 1 and not ctx.get("profile"):
        notes.append(f"The file has {len(profiles)} profiles added together; use --profile to pick one.")
    return {"events": events, "notes": notes,
            "facts": {"all_time_only": True, "undated": True, "show_totals": totals,
                      "sub": "All time, from the episodes your profile has watched"}}


def cards(ev, ctx, parsed):
    totals = (parsed.get("facts") or {}).get("show_totals") or {}
    secs = R.total(ev, "seconds")
    done = [e for e in ev if e["extra"]["pct"] >= WATCHED]
    w = lambda e: e["seconds"] or 0
    shows = R.counter(ev, "group", w)
    days = secs / 86400
    cs = [R.big("Hours watched", R.n(round(secs / 3600)),
                f"{R.plural(len(done), 'episode')} finished · {R.plural(len(shows), 'show')}"
                + (f" · {days:.1f} days nonstop" if days >= 1 else ""), "📺")]
    cs.append(R.top("Top shows", R.top_items(ev, "group", 5, w, lambda v: f"{R.n(round(v / 3600))} h")))
    eps = collections.Counter(e["group"] for e in done)
    if len(eps) >= 2:
        most = eps.most_common(1)[0][1]
        cs.append(R.top("Episodes finished", [(k, R.plural(v, "episode"), v / most) for k, v in eps.most_common(5)]))
    by_version = collections.Counter(e["extra"]["version"] for e in done)
    finished = [s for s, t in totals.items() if t and by_version.get(s, 0) >= t]
    if finished:
        cs.append(R.top("Shows you finished", [(s, R.plural(totals[s], "episode"), None) for s in sorted(finished)[:5]]))
    deep = {}
    for e in done:
        deep[e["group"]] = max(deep.get(e["group"], 0), e["extra"]["season"])
    if deep:
        s, n = max(deep.items(), key=lambda kv: (kv[1], shows[kv[0]]))
        if n >= 3:
            cs.append(R.big("Deepest dive", f"Season {n}", f"of {s}", "🤿"))
    top_show, v = shows.most_common(1)[0]
    share = v / (sum(shows.values()) or 1)
    if share >= 0.3 and len(shows) >= 3:
        cs.append(R.line("Superfan", f"{share:.0%} of your Peacock time went to {top_show}."))
    # same show in two versions (The Office and The Office: Superfan Episodes): most likely a rewatch
    versions = collections.defaultdict(set)
    for e in done:
        versions[e["group"]].add(e["extra"]["version"])
    for name, vs in sorted(versions.items(), key=lambda kv: -eps[kv[0]]):
        if len(vs) >= 2:
            cs.append(R.line("Rewatch energy", f"You watched {name} in {len(vs)} versions: {R.plural(eps[name], 'episode')} in all."))
            break
    left = [e for e in ev if e["extra"]["pct"] < STARTED]
    if left:
        cs.append(R.big("Started and bailed", R.n(len(left)), "episodes left before the halfway point", "🚪"))
    longest = max(ev, key=lambda e: e["extra"]["runtime"])
    if longest["extra"]["runtime"] >= 45:
        cs.append(R.big("Longest episode", f"{R.n(round(longest['extra']['runtime']))} min", f"{longest['group']}: {longest['title']}", "⏱️"))
    return cs
