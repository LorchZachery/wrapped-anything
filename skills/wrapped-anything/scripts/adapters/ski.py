"""Ski and snowboard season, one event per run, from a watch's laps. Two sources:

- Garmin's account export (only when asked for with --app ski, because the same zip also holds every other
  sport): DI-Connect-Fitness/*summarizedActivities*.json has one row per ski day (elevation in cm, speed in
  cm/ms, times in epoch ms), and the original FIT files in DI-Connect-Uploaded-Files/*.zip have one lap per run
  and one split per lift ride.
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
MIN_LIFT_M = 20  # a "lift" split that climbs less is the watch guessing while you stand around
LIFT_SPLIT = 28  # split_type ski_lift_split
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
    """(start, is backcountry, laps, lifts, UTC offset) of a downhill ski or snowboard file, else None.
    lifts is None when the watch logged no lift or run splits."""
    ses, laps, rides, has_splits, offset = None, [], [], False, None
    for num, v in _fit_messages(data, {18: (2, 5, 6, 7), 19: (2, 14, 22, 111, 113, 114), 34: (5, 253), 312: (0, 2, 13)}):
        if num == 18:
            ses = ses or v
        elif num == 34:
            if 5 in v and 253 in v:
                offset = _offset(v[5] - v[253])
        elif num == 312:
            if v.get(0) in (LIFT_SPLIT, LIFT_SPLIT + 1):
                has_splits = True
            if v.get(0) == LIFT_SPLIT and v.get(13, 0) >= MIN_LIFT_M:
                rides.append(v.get(2, 0) / 1000)
        elif 2 in v:
            laps.append({"at": _when(v[2]), "down": v.get(22, 0), "speed": v.get(111, v.get(14, 0)) / 1000,
                         "range": (v[114] - v[113]) / 5 if 113 in v and 114 in v else None})
    if not ses or ses.get(5) not in (13, 14) or ses.get(6) == 25 or 2 not in ses:  # alpine skiing, snowboarding; not indoor
        return None
    back = ses.get(6) == 37
    lifts = {"lift_s": sum(rides), "rides": len(rides), "out_s": ses.get(7, 0) / 1000} if has_splits and not back else None
    return _when(ses[2]), back, laps, lifts, offset


def _offset(seconds):
    """A time zone from local minus UTC seconds, or None when that isn't a real UTC offset."""
    s = round(seconds / 900) * 900
    return dt.timezone(dt.timedelta(seconds=s)) if abs(s) <= 14 * 3600 else None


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
                    local = to_float(a.get("startTimeLocal"))
                    days[a.get("activityId") or ms] = {
                        "tz": _offset((local - ms) / 1000) if local else None,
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
        start, back, laps, lifts, offset = got
        day = next((d for d in days if abs((start - d["at"]).total_seconds()) < 120), None)
        if day is None:
            day = {"at": start, "place": "Backcountry" if back else "", "down": sum(x["down"] for x in laps),
                   "speed": max([x["speed"] for x in laps] or [0])}
            days.append(day)
        day["tz"] = day.get("tz") or offset
        day["lifts"] = None if day["place"] == "Backcountry" else lifts  # skinning up is not a lift
        if _one_run_per_lap(laps):
            day["laps"] = [x for x in laps if x["down"] >= MIN_DESCENT_M]
    events, whole = [], 0
    for d in days:
        day_ev = []
        if d.get("laps"):
            day_ev = [_run(x["at"], d["place"], x["down"], x["speed"]) for x in d["laps"]]
        elif d["down"] >= MIN_DESCENT_M:
            whole += 1
            day_ev = [_run(d["at"], d["place"], d["down"], d["speed"], whole=True)]
        if day_ev:
            # facts about the whole outing travel on its first event, so a date range keeps or drops them together
            first = min(day_ev, key=lambda e: e["at"])
            first["extra"]["before_s"] = max(0, (first["at"] - d["at"]).total_seconds())
            first["extra"].update(d.get("lifts") or {})
        for e in day_ev:
            if d.get("tz"):
                e["at"] = e["at"].astimezone(d["tz"])
                e["extra"]["own_clock"] = True
        events += day_ev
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
    outings = {}  # (day, place) -> first lap of any kind, lift seconds, lift rides
    for f in files:
        for r in dict_rows(src.read_csv(f))[1]:
            r = {k.lower(): v for k, v in r.items()}
            at, _ = parse_loose_date(r.get("start"), ctx.get("date_order"), assume=ctx["tz"])
            down = to_float(r.get("descent_m"))
            if not at or down is None:
                bad += 1
                continue
            place = clean(r.get("place"))
            o = outings.setdefault((at.date(), place), {"at": at, "lift_s": 0, "rides": 0, "known": False})
            o["at"] = min(o["at"], at)
            lift = to_float(r.get("lift_s"))
            if lift is not None and place != "Backcountry":
                o["known"] = True
                o["lift_s"] += lift
                o["rides"] += lift > 0
            if down < MIN_DESCENT_M:
                small += 1
            else:
                e = _run(at, place, down, to_float(r.get("top_speed_mps")))
                e["extra"]["own_clock"] = at.utcoffset() not in (None, dt.timedelta(0)) and at.tzinfo is not ctx["tz"]
                events.append(e)
                o["first"] = min(o.get("first") or e, e, key=lambda x: x["at"])
    for o in outings.values():
        if o.get("first"):
            o["first"]["extra"]["before_s"] = (o["first"]["at"] - o["at"]).total_seconds()
            if o["known"]:
                o["first"]["extra"].update({"lift_s": o["lift_s"], "rides": o["rides"], "out_s": 0})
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
    if any(e["extra"].get("lift_s") for e in events):
        notes.append("Time on lifts is what the watch logged at resorts. It can include a line or a change of lifts, and "
                     "back-to-back lifts can count as one ride. Backcountry days have none.")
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
    lifts = [e["extra"] for e in ev if "lift_s" in e["extra"]]
    on_lift, out = sum(x["lift_s"] for x in lifts), sum(x["out_s"] for x in lifts)
    if on_lift >= 60:
        with_lifts = {e["at"].date() for e in ev if "lift_s" in e["extra"]}
        resort = {e["at"].date() for e in ev if e["group"] != "Backcountry"}
        h, m = divmod(round(on_lift / 60), 60)
        cs.append(R.big("Time on lifts", f"{h} hr {m} min" if h else f"{m} min",
                        join(R.plural(sum(x["rides"] for x in lifts), "ride"),
                             f"{100 * on_lift / out:.0f}% of your resort time" if out else "",
                             f"on {len(with_lifts)} of {len(resort)} resort days" if len(with_lifts) < len(resort) else ""), "🚡"))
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
        # when you set out, not when the first descent began: on a skin-up day those are hours apart
        out_at = {id(e): e["at"] - dt.timedelta(seconds=e["extra"].get("before_s", 0)) for e in timed}
        first = min(timed, key=lambda e: (out_at[id(e)].hour, out_at[id(e)].minute))
        t = out_at[id(first)]
        cs.append(R.line("Earliest start", f"{t.hour % 12 or 12}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}, {where(first)}."))
    if ctx.get("all_time"):
        y = R.years_card(ev, {}, down)
        if y:
            y["texts"] = [height(x) for x in y["values"]]
            y["label"] = "Vertical by year"
            cs.append(y)
    return cs
