"""Strava bulk export: activities.csv (Settings > My Account > Download or Delete Your Account > Request archive).

activities.csv repeats some headers: the first 'Distance' is in your display units (km or mi), a later
'Distance' is in meters; 'Elevation Gain' is meters. Dates are UTC, like 'Jan 5, 2023, 3:04:05 PM'.
"""
import recap as R
from wrappedkit import clean, dict_rows, event, parse_duration, parse_loose_date, to_float

ID = "strava"
LABEL = "Strava"
COLORS = ("#fc5200", "#1b1b1b")
EVEREST_M = 8849
MARATHON_M = 42195


def detect(src):
    out = []
    for f in src.find(r"(^|/)activities\.csv$"):
        head = src.head(f, 600).decode("utf-8", "ignore")
        if "Activity Date" in head and "Activity Type" in head:
            out.append(f)
    return out


def _meters(r, head):
    # Prefer the meters column (the second 'Distance'), else the first one with a units guess.
    if "Distance #2" in r:
        v = to_float(r.get("Distance #2"))
        if v is not None:
            return v, True
    v = to_float(r.get("Distance"))
    return (v * 1000 if v is not None else None), False


def parse(src, files, ctx):
    events, notes = [], []
    guessed = False
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        for r in rows:
            at, _ = parse_loose_date(r.get("Activity Date"))
            if not at:
                continue
            dist, exact = _meters(r, head)
            guessed |= not exact and dist is not None
            secs = parse_duration(r.get("Moving Time") or r.get("Elapsed Time #2") or r.get("Elapsed Time"))
            elev = to_float(r.get("Elevation Gain"))
            amount = {}
            if dist:
                amount["distance_m"] = dist
            if elev:
                amount["elevation_m"] = elev
            events.append(event(ID, "activity", at, clean(r.get("Activity Name")), clean(r.get("Activity Type")) or "Activity",
                                secs, amount, extra={"kudos": to_float(r.get("Kudos")) or 0}))
    if guessed:
        notes.append("Distances came from the display-units column and were read as kilometers. If your Strava is "
                     "set to miles, multiply by 0.62 (the export's meters column was missing).")
    return {"events": events, "notes": notes, "facts": {}}


def _km(m, ctx):
    if ctx.get("units") == "mi":
        return f"{m / 1609.344:,.0f} mi"
    return f"{m / 1000:,.0f} km"


def cards(ev, ctx, parsed):
    cs = []
    dist = R.total(ev, "distance_m")
    elev = R.total(ev, "elevation_m")
    secs = R.total(ev, "seconds")
    cs.append(R.big("Activities", R.n(len(ev)), f"{R.hours_text(secs)} moving", "🏃"))
    if dist:
        cs.append(R.big("Distance", _km(dist, ctx), f"about {dist / MARATHON_M:,.1f} marathons", "📏"))
    if elev:
        cs.append(R.big("Climbing", f"{elev:,.0f} m" if ctx.get("units") != "mi" else f"{elev * 3.28084:,.0f} ft",
                        f"{elev / EVEREST_M:,.1f} times up Everest", "⛰️"))
    types = R.counter(ev, "group")
    if len(types) > 1:
        cs.append(R.top("Your sports", [(k, R.plural(v, "activity", "activities"), v / len(ev)) for k, v in types.most_common(5)]))
    longest = max((e for e in ev if e["amount"].get("distance_m")), key=lambda e: e["amount"]["distance_m"], default=None)
    if longest:
        cs.append(R.big("Longest effort", _km(longest["amount"]["distance_m"], ctx),
                        f"{longest['title'] or longest['group']} · {R.day_text(longest['at'])}", "🏅"))
    kudos = sum(e["extra"].get("kudos") or 0 for e in ev)
    if kudos:
        cs.append(R.big("Kudos received", R.n(kudos), ""))
    cs.append(R.heat("When you move", ev))
    cs.append(R.bars("Distance by month", R.MONTHS, R.by_month(ev, lambda e: e["amount"].get("distance_m", 0)),
                     [_km(v, ctx) for v in R.by_month(ev, lambda e: e["amount"].get("distance_m", 0))]))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, lambda e: e["amount"].get("distance_m", 0))
        if y:
            y["texts"] = [_km(v, ctx) for v in y["values"]]
            y["label"] = "Distance by year"
            cs.append(y)
    for name, text in R.time_personality(ev, "training"):
        cs.append(R.line(name, text))
    return cs
