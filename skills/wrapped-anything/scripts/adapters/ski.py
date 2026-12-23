"""Ski and snowboard season, one event per run, from a watch's laps. Two sources:

- Garmin's account export (only when asked for with --app ski, because the same zip also holds every other
  sport): DI-Connect-Fitness/*summarizedActivities*.json has one row per ski day (elevation in cm, speed in
  cm/ms, times in epoch ms), and the original FIT files in DI-Connect-Uploaded-Files/*.zip have one lap per run.
- ski-runs.csv (start, place, descent_m, top_speed_mps), one row per lap, which the agent writes when the laps
  come from a connector instead of a file. See references/generic.md#ski.
"""
import datetime as dt
import re
import struct

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, lst, parse_loose_date, to_float

ID = "ski"
LABEL = "Ski"
COLORS = ("#38bdf8", "#0b1b33")
EVEREST_M = 8849
MIN_DESCENT_M = 50  # a lap below this is a lift on its own, a pause or a climb
NEEDED = {"start", "place", "descent_m"}
ACTIVITIES = r"summarizedactivities[^/]*\.json$"
SNOW = re.compile(r"ski|snowboard", re.I)
NOT_DOWNHILL = re.compile(r"cross_?country|skate|nordic|water|roller|indoor", re.I)
FIT_EPOCH = 631065600  # 1989-12-31 UTC


def _head(s):
    return {clean(h).strip('"').lower() for h in s.split(",")}


def detect(src):
    return [f for f in src.find(r"\.csv$") if NEEDED <= _head(src.head(f, 600).decode("utf-8-sig", "ignore").split("\n")[0])]


def detect_asked(src):
    """Garmin's export, used only with --app ski."""
    return src.find(ACTIVITIES) + src.find(r"\.fit$")


# --------------------------------------------------------------------------- FIT laps

def _fit_messages(data, want, limit=None):
    """(global message number, {field: unsigned int}) for the wanted messages, skipping the per-second records."""
    pos, seen = data[0], 0
    end = min(len(data), pos + struct.unpack_from("<I", data, 4)[0])
    defs = {}
    while pos < end:
        h = data[pos]
        pos += 1
        if h & 0x40 and not h & 0x80:  # definition
            order = ">" if data[pos + 1] else "<"
            num, nf = struct.unpack_from(order + "HB", data, pos + 2)
            pos += 5
            fields, size = [], 0
            for _ in range(nf):
                if num in want and data[pos] in want[num]:
                    fields.append((data[pos], size, data[pos + 1]))
                size += data[pos + 1]
                pos += 3
            if h & 0x20:  # developer fields
                nd = data[pos]
                size += sum(data[pos + 2 + 3 * k] for k in range(nd))
                pos += 1 + 3 * nd
            defs[h & 0x0F] = (num, order, fields, size)
            continue
        num, order, fields, size = defs[(h >> 5) & 0x3 if h & 0x80 else h & 0x0F]
        if pos + size > end:
            return
        if num in want:
            vals = {}
            for fnum, off, n in fields:
                code = {1: "B", 2: "H", 4: "I"}.get(n)
                if code:
                    v = struct.unpack_from(order + code, data, pos + off)[0]
                    if v != (1 << (8 * n)) - 1:  # all ones = no value
                        vals[fnum] = v
            yield num, vals
            seen += 1
            if limit and seen >= limit:
                return
        pos += size


def _when(v):
    return dt.datetime.fromtimestamp(v + FIT_EPOCH, dt.timezone.utc)


def _created(src, f):
    """Start time from the first message of a FIT file, without reading the rest."""
    head = src.head(f, 1024)
    if head[8:12] != b".FIT":
        return None
    for _, v in _fit_messages(head, {0: (4,)}, limit=1):
        return _when(v[4]) if 4 in v else None


def _read_fit(data):
    """(start, is backcountry, laps) of a downhill ski or snowboard file, else None."""
    ses, laps = None, []
    for num, v in _fit_messages(data, {18: (2, 5, 6), 19: (2, 14, 22, 111, 113, 114)}):
        if num == 18:
            ses = ses or v
        elif 2 in v:
            laps.append({"at": _when(v[2]), "down": v.get(22, 0), "speed": v.get(111, v.get(14, 0)) / 1000,
                         "range": (v[114] - v[113]) / 5 if 113 in v and 114 in v else None})
    if not ses or ses.get(5) not in (13, 14) or ses.get(6) == 25 or 2 not in ses:  # alpine skiing, snowboarding; not indoor
        return None
    return _when(ses[2]), ses.get(6) == 37, laps


def _one_run_per_lap(laps):
    """False when a lap goes down much farther than its own top-to-bottom height: several runs in one lap."""
    return not any(x["range"] is not None and x["down"] > 1.5 * x["range"] + MIN_DESCENT_M for x in laps)


# --------------------------------------------------------------------------- Garmin export

def _place(a):
    if re.search(r"backcountry", a.get("activityType") or "", re.I):
        return "Backcountry"  # the name says where; keep that off the cards
    name = clean(a.get("name"))
    m = re.match(r"(.+?)\s+(backcountry )?(ski|skiing|snowboard|snowboarding)$", name, re.I)
    name = m.group(1) if m else clean(a.get("locationName")) or name
    return re.sub(r"\s+(ski (resort|area)|(mountain )?resort)$", "", name, flags=re.I) or "Unknown"


def _garmin_days(src, files):
    days = {}
    for f in files:
        d = src.read_json(f)
        for block in d if isinstance(d, list) else [d]:
            for a in lst(block.get("summarizedActivitiesExport") if isinstance(block, dict) else None):
                kind = str(a.get("activityType") or "")
                ms = to_float(a.get("startTimeGmt") or a.get("beginTimestamp"))
                if ms and SNOW.search(kind) and not NOT_DOWNHILL.search(kind):
                    days[a.get("activityId") or ms] = {
                        "at": dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc), "place": _place(a),
                        "down": (to_float(a.get("elevationLoss")) or 0) / 100, "speed": (to_float(a.get("maxSpeed")) or 0) * 10}
    return list(days.values())


def _parse_garmin(src, files, notes):
    have_list = [f for f in files if f.lower().endswith(".json")]
    days = _garmin_days(src, have_list)
    bad = 0
    for f in files:
        if not f.lower().endswith(".fit"):
            continue
        try:
            if have_list:  # only open the ski days
                t = _created(src, f)
                if not t or not any(abs((t - d["at"]).total_seconds()) < 600 for d in days):
                    continue
            got = _read_fit(src.read_bytes(f))
        except (KeyError, IndexError, struct.error, OSError, ValueError):
            bad += 1
            continue
        if not got:
            continue
        start, back, laps = got
        day = next((d for d in days if abs((start - d["at"]).total_seconds()) < 120), None)
        if day is None:
            day = {"at": start, "place": "Backcountry" if back else "", "down": sum(x["down"] for x in laps),
                   "speed": max([x["speed"] for x in laps] or [0])}
            days.append(day)
        if _one_run_per_lap(laps):
            day["laps"] = [x for x in laps if x["down"] >= MIN_DESCENT_M]
    events, whole = [], 0
    for d in days:
        if d.get("laps"):
            events += [_run(x["at"], d["place"], x["down"], x["speed"]) for x in d["laps"]]
        elif d["down"] >= MIN_DESCENT_M:
            whole += 1
            events.append(_run(d["at"], d["place"], d["down"], d["speed"], whole=True))
    if whole:
        notes.append(f"{R.plural(whole, 'ski day')} had daily totals only, so the runs on {'it' if whole == 1 else 'them'} "
                     "can't be counted. Runs come from the original FIT files (DI-Connect-Uploaded-Files in the full export).")
    if bad:
        notes.append(f"{R.plural(bad, 'FIT file')} could not be read.")
    return events


def _run(at, place, down, speed, whole=False):
    return event(ID, "day" if whole else "run", at, "", place, None, {"descent_m": down, "speed": speed or 0})


# --------------------------------------------------------------------------- parse and cards

def _parse_csv(src, files, ctx, notes):
    events, bad, small = [], 0, 0
    for f in files:
        for r in dict_rows(src.read_csv(f))[1]:
            r = {k.lower(): v for k, v in r.items()}
            at, _ = parse_loose_date(r.get("start"), ctx.get("date_order"), assume=ctx["tz"])
            down = to_float(r.get("descent_m"))
            if not at or down is None:
                bad += 1
            elif down < MIN_DESCENT_M:
                small += 1
            else:
                events.append(_run(at, r.get("place"), down, to_float(r.get("top_speed_mps"))))
    if small:
        notes.append(f"{R.plural(small, 'lap')} with under {MIN_DESCENT_M} m of descent (lifts, pauses, climbs) not counted as runs.")
    if bad:
        notes.append(f"{R.plural(bad, 'row')} had no readable start or descent_m and were skipped.")
    return events


def parse(src, files, ctx):
    notes = []
    csvs = [f for f in files if f.lower().endswith(".csv")]
    events = _parse_csv(src, csvs, ctx, notes) if csvs else _parse_garmin(src, files, notes)
    if not events:
        raise WrappedError("No downhill ski or snowboard runs found in that data. " + " ".join(notes))
    if any(e["kind"] == "run" for e in events):
        notes.append("A run is one watch lap with at least 50 m of descent.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    mi = ctx.get("units") == "mi"

    def height(m):
        return f"{m * 3.28084:,.0f} ft" if mi else f"{m:,.0f} m"

    def down(e):
        return e["amount"]["descent_m"]

    def where(e):
        return " · ".join(x for x in (e["group"], R.day_text(e["at"])) if x)

    def runs(es):
        """'12 runs', or '' when any of these days only has daily totals."""
        return "" if any(e["kind"] == "day" for e in es) else R.plural(len(es), "run")

    def join(*parts):
        return " · ".join(x for x in parts if x)

    days = R.days(ev)
    tot = sum(map(down, ev))
    cs = [R.big("Days on snow", R.plural(len(days), "day"), runs(ev), "⛷️"),
          R.big("Vertical skied", height(tot), f"{tot / EVEREST_M:,.1f} times the height of Everest", "🏔️")]
    fast = max(ev, key=lambda e: e["amount"]["speed"])
    v = fast["amount"]["speed"]
    if v:
        cs.append(R.big("Top speed", f"{v * 2.236936:.0f} mph" if mi else f"{v * 3.6:.0f} km/h", where(fast), "💨"))
    places = R.counter(ev, "group", down)
    if places:
        cs.append(R.top("Your mountains", [(k, join(height(v), runs([e for e in ev if e["group"] == k])), v / tot)
                                           for k, v in places.most_common(5)]))
    if len(days) > 1:
        d, v = R.biggest_day(ev, down)
        on_day = [e for e in ev if e["at"].date() == d]
        cs.append(R.big("Biggest day", height(v), join(runs(on_day), where(on_day[0])), "🔥"))
    laps = [e for e in ev if e["kind"] == "run"]
    if len(laps) > 1:
        far = max(laps, key=down)
        cs.append(R.big("Longest run", height(down(far)), where(far), "🎿"))
    if 2 <= len(days) <= 8:
        per = [sum(down(e) for e in ev if e["at"].date() == x) for x in days]
        cs.append(R.bars("Vertical by day", [f"{R.MONTHS[x.month - 1]} {x.day}" for x in days], per, [height(x) for x in per]))
    elif len(days) > 8:
        per = R.by_month(ev, down)
        cs.append(R.bars("Vertical by month", R.MONTHS, per, [height(x) for x in per]))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    timed = [e for e in ev if not e.get("date_only")]
    if timed:
        first = min(timed, key=lambda e: (e["at"].hour, e["at"].minute))
        t = first["at"]
        cs.append(R.line("Earliest start", f"{t.hour % 12 or 12}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}, {where(first)}."))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, down)
        if y:
            y["texts"] = [height(x) for x in y["values"]]
            y["label"] = "Vertical by year"
            cs.append(y)
    return cs
