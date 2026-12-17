"""Apple Health: iPhone Health app > your picture > Export All Health Data. The zip holds
apple_health_export/export.xml (name can be localized), read as a stream so multi-gigabyte files work.

Uses steps, walking and running distance, flights climbed, sleep and workouts. When an iPhone and an
Apple Watch both count the same steps, Health stores both; the recap takes the higher source for each
day instead of adding them (Health's own app does something similar). Dates use the time zone stored
with each record. Heart rate, medical records and everything else are not read.
"""
import collections
import datetime as dt
import re
import xml.etree.ElementTree as ET

import recap as R
from wrappedkit import WrappedError, event, parse_iso, to_float

ID = "apple_health"
LABEL = "Apple Health"
COLORS = ("#ff375f", "#1a0b10")
DAILY = {"HKQuantityTypeIdentifierStepCount": "steps", "HKQuantityTypeIdentifierDistanceWalkingRunning": "distance",
         "HKQuantityTypeIdentifierFlightsClimbed": "flights"}
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
TO_M = {"m": 1.0, "km": 1000.0, "mi": 1609.344, "ft": 0.3048, "yd": 0.9144, "cm": 0.01}


def detect(src):
    out = []
    for f in src.find(r"\.xml$"):
        if re.search(r"(^|/)export_cda\.xml$", f, re.I):
            continue
        head = src.head(f, 8192).decode("utf-8", "replace")
        if "<!DOCTYPE HealthData" in head or "<HealthData" in head:
            out.append(f)
    return out


def _t(s):
    return parse_iso(s) if s else None


def _pretty(t):
    t = re.sub(r"^HKWorkoutActivityType", "", t or "")
    t = {"TraditionalStrengthTraining": "Strength Training", "FunctionalStrengthTraining": "Functional Strength",
         "HighIntensityIntervalTraining": "HIIT", "MixedCardio": "Mixed Cardio", "Other": "Other workout"}.get(t, t)
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t) or "Workout"


def _sleep_value(v):
    return bool(re.match(r"HKCategoryValueSleepAnalysisAsleep", v or ""))


def parse(src, files, ctx):
    daily = {k: collections.defaultdict(lambda: collections.defaultdict(float)) for k in DAILY.values()}
    sleep = collections.defaultdict(lambda: collections.defaultdict(float))
    segs = collections.defaultdict(list)
    events, notes = [], []
    dist_units = collections.Counter()
    sources = collections.defaultdict(set)
    workouts = 0
    for f in files:
        try:
            it = ET.iterparse(src.open(f), events=("start", "end"))
            root = None
            for ev_kind, el in it:
                if root is None and ev_kind == "start":
                    root = el
                    continue
                if ev_kind != "end":
                    continue
                tag = el.tag
                if tag == "Record":
                    a = el.attrib
                    kind = DAILY.get(a.get("type"))
                    if kind:
                        start = _t(a.get("startDate"))
                        v = to_float(a.get("value"))
                        if start and v is not None and 0 <= v < 1e6:
                            if kind == "distance":
                                unit = a.get("unit", "km")
                                dist_units[unit] += 1
                                v *= TO_M.get(unit, 1000.0)
                            src_name = a.get("sourceName") or "?"
                            daily[kind][start.date()][src_name] += v
                            sources[kind].add(src_name)
                    elif a.get("type") == SLEEP and _sleep_value(a.get("value")):
                        s, e = _t(a.get("startDate")), _t(a.get("endDate"))
                        if s and e and 0 < (e - s).total_seconds() < 16 * 3600:
                            segs[a.get("sourceName") or "?"].append((s, e))
                    el.clear()
                elif tag == "Workout":
                    a = el.attrib
                    s, e = _t(a.get("startDate")), _t(a.get("endDate"))
                    if s:
                        dur = to_float(a.get("duration"))
                        unit = (a.get("durationUnit") or "min").lower()
                        secs = dur * (60 if unit.startswith("min") else 3600 if unit.startswith("h") else 1) if dur else (
                            (e - s).total_seconds() if e else None)
                        dist = to_float(a.get("totalDistance"))
                        dist_m = dist * TO_M.get(a.get("totalDistanceUnit") or "km", 1000.0) if dist else 0.0
                        kcal = to_float(a.get("totalEnergyBurned")) or 0.0
                        for st in el.findall("WorkoutStatistics"):
                            t = st.get("type", "")
                            if not dist_m and "Distance" in t:
                                v = to_float(st.get("sum"))
                                if v:
                                    dist_m = v * TO_M.get(st.get("unit") or "km", 1000.0)
                            if not kcal and t == "HKQuantityTypeIdentifierActiveEnergyBurned":
                                kcal = to_float(st.get("sum")) or 0.0
                        if secs is not None and not (0 <= secs < 2 * 86400):
                            secs = None
                        if not (0 <= dist_m < 1e7):
                            dist_m = 0.0
                        events.append(event(ID, "workout", s, "", _pretty(a.get("workoutActivityType")), secs,
                                            amount={"distance_m": dist_m, "kcal": kcal if 0 <= kcal < 1e5 else 0.0}))
                        workouts += 1
                    el.clear()
                elif tag in ("ActivitySummary", "Correlation", "ClinicalRecord", "Audiogram", "VisionPrescription"):
                    el.clear()
                if root is not None and len(root) > 1000:
                    del root[:-1]
        except ET.ParseError as e:
            if not events and not any(daily[k] for k in daily):
                raise WrappedError(f"{f} could not be read as XML ({e}). The export may be cut off; export it again.")
            notes.append(f"{f} ends early (cut off?); the recap uses what was read before that point.")
    for src_name, lst_ in segs.items():
        # A night is a run of asleep segments with gaps under 3 hours; it belongs to the day you woke up.
        lst_.sort()
        night_end, total = None, 0.0
        for s, e in lst_ + [(None, None)]:
            if night_end is not None and (s is None or (s - night_end).total_seconds() > 3 * 3600):
                sleep[night_end.date()][src_name] += total
                night_end, total = None, 0.0
            if s is None:
                break
            total += max(0.0, (e - max(s, night_end)).total_seconds()) if night_end and s < night_end else (e - s).total_seconds()
            night_end = max(night_end, e) if night_end else e
    for kind, per_day in daily.items():
        for d, by_src in per_day.items():
            v = max(by_src.values())
            if v <= 0:
                continue
            at = dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc)
            events.append(event(ID, kind, at, "", "", amount={"value": v}, date_only=True))
    for d, by_src in sleep.items():
        v = max(by_src.values())
        if 0 < v < 20 * 3600:
            events.append(event(ID, "sleep", dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc), "", "", v, date_only=True))
    if any(len(s) > 1 for s in sources.values()):
        n_dev = len(set().union(*sources.values()))
        notes.append(f"Steps, distance and flights come from {n_dev} devices or apps; each day uses the one that counted "
                     "the most, so overlaps (an iPhone and a watch counting the same walk) aren't counted twice.")
    if sleep:
        notes.append("Sleep is the time marked asleep by your watch or sleep apps, credited to the morning you woke up.")
    mi = dist_units.get("mi", 0) > dist_units.get("km", 0)
    return {"events": events, "notes": notes, "facts": {"miles": mi, "workouts": workouts}}


def _dist(m, ctx, facts):
    mi = ctx.get("units") == "mi" or (ctx.get("units") != "km" and facts.get("miles"))
    v = m / (1609.344 if mi else 1000.0)
    return f"{v:,.0f} {'mi' if mi else 'km'}" if v >= 10 else f"{v:,.1f} {'mi' if mi else 'km'}"


def cards(ev, ctx, parsed):
    facts = parsed["facts"]
    by = lambda k: [e for e in ev if e["kind"] == k]
    steps, dist, flights, sleep, wo = by("steps"), by("distance"), by("flights"), by("sleep"), by("workout")
    cs = []
    if steps:
        tot = sum(e["amount"]["value"] for e in steps)
        cs.append(R.big("Steps", R.n(round(tot)), f"about {R.n(round(tot / len(steps)))} a day on {R.plural(len(steps), 'day')} with data", "👟"))
        best = max(steps, key=lambda e: (e["amount"]["value"], e["at"]))
        cs.append(R.big("Most steps in a day", R.n(round(best["amount"]["value"])), f"on {R.day_text(best['at'].date())}", "🏆"))
        ten = [e for e in steps if e["amount"]["value"] >= 10000]
        if ten:
            s = R.streak(ten)
            cs.append(R.big("10,000-step days", R.n(len(ten)),
                            f"longest run: {R.plural(s[0], 'day')} in a row" if s[0] >= 2 else "", "🔟"))
        w = lambda e: e["amount"]["value"]
        vals = R.by_month(steps, w)
        cnt = R.by_month(steps)
        avg = [v / c if c else 0 for v, c in zip(vals, cnt)]
        cs.append(R.bars("Average steps a day, by month", R.MONTHS, avg, [R.n(round(v)) if v else "" for v in avg]))
    if dist:
        m = sum(e["amount"]["value"] for e in dist)
        cs.append(R.big("Walked and ran", _dist(m, ctx, facts), f"about {m / 42195:,.1f} marathons", "🗺️"))
    if flights:
        fl = sum(e["amount"]["value"] for e in flights)
        cs.append(R.big("Flights climbed", R.n(round(fl)), f"about {fl * 3 / 828:,.1f} Burj Khalifas" if fl >= 276 else "", "🪜"))
    if wo:
        secs = sum(e["seconds"] or 0 for e in wo)
        cs.append(R.big("Workouts", R.n(len(wo)), R.hours_text(secs) + " of exercise" if secs else "", "💪"))
        cs.append(R.top("Top workouts", R.top_items(wo, "group", 5, None, lambda v: R.plural(v, "workout"))))
        longest = max(wo, key=lambda e: e["seconds"] or 0)
        if longest["seconds"]:
            cs.append(R.big("Longest workout", R.hours_text(longest["seconds"]),
                            f"{longest['group']} on {R.day_text(longest['at'].date())}"))
        cs.append(R.heat("When you work out", wo))
        for name, text in R.time_personality(wo, "working out"):
            cs.append(R.line(name, text))
    if sleep:
        avg = sum(e["seconds"] for e in sleep) / len(sleep)
        cs.append(R.big("Average sleep", R.hours_text(avg), f"a night, over {R.plural(len(sleep), 'night')} with data", "😴"))
    if ctx.get("all_time") and steps:
        y = R.years_card(steps, {}, lambda e: e["amount"]["value"])
        if y:
            y["label"] = "Steps by year"
            cs.append(y)
    return cs
