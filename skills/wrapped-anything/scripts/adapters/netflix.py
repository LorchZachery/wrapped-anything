"""Netflix: NetflixViewingHistory.csv (Title, Date; instant download) and the full data request's
CONTENT_INTERACTION/ViewingActivity.csv (Profile Name, Start Time, Duration, Title, ...)."""
import re

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, guess_dmy, parse_duration, parse_iso, parse_loose_date

ID = "netflix"
LABEL = "Netflix"
COLORS = ("#e50914", "#141414")
HOW_TO = "references/apps.md#netflix"

_EP = re.compile(r"^(?P<show>.+?):\s*(?:(?:Season|Series|Part|Volume|Chapter|Book|Collection|Limited Series|Temporada|Staffel|Saison)\s*[^:]*|[^:]*\b(?:Season|Series)\b[^:]*)\s*:\s*(?P<ep>.+)$", re.I)


def detect(src):
    full = [f for f in src.find(r"(^|/)ViewingActivity\.csv$")]
    if full:
        return full
    out = []
    for f in src.find(r"\.csv$"):
        if re.search(r"NetflixViewingHistory", f, re.I):
            out.append(f)
            continue
        head = src.head(f, 200).decode("utf-8", "ignore").lstrip("\ufeff").strip().lower()
        if head.startswith('title,date') or head.startswith('"title","date"'):
            out.append(f)
    return out


def split_title(t):
    """'Stranger Things: Season 4: Chapter One' -> ('Stranger Things', 'Chapter One', True)."""
    m = _EP.match(t)
    if m:
        return clean(m.group("show")), clean(m.group("ep")), True
    parts = [p.strip() for p in t.split(":")]
    if len(parts) >= 3:
        return parts[0], parts[-1], True
    return t, t, False


def parse(src, files, ctx):
    events, notes = [], []
    profiles, all_profiles = set(), set()
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        if "Start Time" in head and "Title" in head:
            skipped = 0
            for r in rows:
                if clean(r.get("Supplemental Video Type")):
                    skipped += 1  # trailers, previews, recaps
                    continue
                prof = clean(r.get("Profile Name"))
                if prof:
                    all_profiles.add(prof)
                if ctx.get("profile") and prof.lower() != ctx["profile"].lower():
                    continue
                at = parse_iso(r.get("Start Time"))
                if not at:
                    continue
                profiles.add(prof)
                secs = parse_duration(r.get("Duration"))
                show, ep, is_ep = split_title(clean(r.get("Title")))
                events.append(event(ID, "watch", at, ep, show, secs,
                                    extra={"series": is_ep, "profile": prof, "device": clean(r.get("Device Type"))}))
            if skipped:
                notes.append(f"Left out {skipped:,} trailers, previews and other extras.")
        elif "Title" in head and "Date" in head:
            order = ctx.get("date_order") or guess_dmy([r.get("Date", "") for r in rows])
            if order is None:
                notes.append("Dates like 03/04/24 could be March 4 or 3 April; read them as month/day. "
                             "Use --date-order dmy if that's wrong.")
            for r in rows:
                at, _ = parse_loose_date(r.get("Date"), order)
                if not at:
                    continue
                show, ep, is_ep = split_title(clean(r.get("Title")))
                events.append(event(ID, "watch", at, ep, show, None, extra={"series": is_ep}, date_only=True))
            notes.append("This is the quick viewing-history file: it has dates but no watch time. "
                         "The full Netflix data request (ViewingActivity.csv) adds hours watched and time of day.")
    if ctx.get("profile") and all_profiles:
        if not profiles:
            raise WrappedError(f"No Netflix profile named '{ctx['profile']}'. Profiles in this export: "
                               + ", ".join(sorted(all_profiles)) + ".")
        if len(all_profiles) > 1:
            notes.append(f"Only the {sorted(profiles)[0]} profile is counted (others: "
                         + ", ".join(sorted(all_profiles - profiles)) + ").")
    if len(profiles) > 1 and not ctx.get("profile"):
        notes.append("Several profiles share this account (" + ", ".join(sorted(p for p in profiles if p)) +
                     "); everything is counted together. Use --profile NAME for one person.")
    return {"events": events, "notes": notes, "facts": {"profiles": sorted(p for p in profiles if p)}}


def _mix(series, films):
    uniq = len({e["title"] for e in films})
    text = f"{R.plural(len(series), 'episode')} and {R.plural(uniq, 'movie')}"
    if len(films) > uniq:
        text += f" ({R.plural(len(films), 'movie viewing')})"
    return text


def cards(ev, ctx, parsed):
    series = [e for e in ev if e["extra"].get("series")]
    films = [e for e in ev if not e["extra"].get("series")]
    timed = R.has_seconds(ev)
    w = (lambda e: e["seconds"] or 0) if timed else None
    fmt = R.hours_text if timed else (lambda v: R.plural(v, "episode"))
    cs = []
    if timed:
        secs = R.total(ev, "seconds")
        cs.append(R.big("You watched", R.hours_text(secs),
                        _mix(series, films), "🍿"))
    else:
        cs.append(R.big("You watched", R.plural(len(ev), "title"),
                        _mix(series, films), "🍿"))
    shows = R.counter(series, "group", w)
    if shows:
        tot = sum(shows.values()) or 1
        cs.append(R.top("Top shows", [(k, fmt(v), v / tot) for k, v in shows.most_common(5)],
                        note=f"{R.plural(len(shows), 'different show')}" if len(shows) > 5 else ""))
    if films and timed:
        mv = R.counter(films, "title", w)
        tot = sum(mv.values()) or 1
        cs.append(R.top("Top movies", [(k, fmt(v), v / tot) for k, v in mv.most_common(5)],
                        note=f"{R.plural(len(mv), 'different movie')}" if len(mv) > 5 else ""))
    elif films:
        last = {}
        for e in films:
            if e["title"] not in last or e["at"] > last[e["title"]]:
                last[e["title"]] = e["at"]
        latest = sorted(last.items(), key=lambda kv: kv[1], reverse=True)[:5]
        cs.append(R.top("Latest movies", [(t, R.date_text(a)) for t, a in latest],
                        note=f"{R.plural(len(last), 'movie')} in all"))
    # binge: most episodes of one show in a day
    per_day = {}
    for e in series:
        k = (e["at"].date(), e["group"])
        per_day[k] = per_day.get(k, 0) + 1
    if per_day:
        (d, show), k = max(per_day.items(), key=lambda kv: (kv[1], kv[0][0]))
        if k >= 3:
            cs.append(R.big("Biggest binge", R.plural(k, "episode"), f"of {show} on {R.day_text(d)}", "📺"))
    cs.append(R.heat("When you watch", ev, w))
    cs.append(R.bars("By month", R.MONTHS, R.by_month(ev, w),
                     [R.hours_text(v) if timed else R.n(v) for v in R.by_month(ev, w)]))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, w, timed)
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "watching", w):
        cs.append(R.line(name, text))
    if series and shows:
        top_show, v = shows.most_common(1)[0]
        share = v / (sum(shows.values()) or 1)
        if share >= 0.3 and len(shows) >= 3:
            cs.append(R.line("Loyal viewer", f"{share:.0%} of your series {'time' if timed else 'episodes'} went to {top_show}."))
    return cs
