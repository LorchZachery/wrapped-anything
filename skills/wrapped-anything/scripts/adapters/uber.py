"""Uber rides: help.uber.com > Request your data (or myprivacy.uber.com > Download your data).
Reads Rider/trips_data.csv: City, Product Type, Trip or Order Status, Request Time, Begin Trip Time,
Dropoff Time, Distance (miles), Fare Amount, Fare Currency (newer files may add '(UTC)' to time headers).

Pickup and drop-off addresses and coordinates are in the file but are never used, so the recap can't
reveal where someone lives or works. Uber Eats rows that appear in older trip files are counted apart.
"""
import collections
import re

import recap as R
from wrappedkit import clean, dict_rows, event, parse_iso, to_float

ID = "uber"
LABEL = "Uber"
COLORS = ("#ffffff", "#000000")
MILE_M = 1609.344


def detect(src):
    out = []
    for f in src.find(r"\.csv$"):
        if re.search(r"(^|/)trips?_data[^/]*\.csv$", f, re.I):
            out.append(f)
            continue
        head = src.head(f, 2048).decode("utf-8", "replace")
        if "Begin Trip Time" in head and ("Fare Amount" in head or "Product Type" in head):
            out.append(f)
    return out


def _col(r, *names):
    for n in names:
        for k in (n, n + " (UTC)", n + " (utc)"):
            if k in r and r[k] not in (None, ""):
                return r[k]
    return None


def _t(v):
    if not v:
        return None
    v = re.sub(r"\s+UTC$", "", str(v).strip())  # '2018-08-17 03:50:18 +0000 UTC'
    return parse_iso(v)


def parse(src, files, ctx):
    events, notes = [], []
    skipped = collections.Counter()
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        for r in rows:
            status = clean(_col(r, "Trip or Order Status", "Status")).upper()
            product = clean(_col(r, "Product Type", "Product"))
            if status and status not in ("COMPLETED", "FARE_SPLIT"):
                skipped[status.lower().replace("_", " ")] += 1
                continue
            at = _t(_col(r, "Begin Trip Time", "Request Time"))
            if not at:
                continue
            end = _t(_col(r, "Dropoff Time", "Drop Off Time"))
            secs = (end - at).total_seconds() if end and 0 < (end - at).total_seconds() < 86400 else None
            miles = to_float(_col(r, "Distance (miles)", "Distance (mi)", "Distance"))
            if miles is None:
                km = to_float(_col(r, "Distance (km)", "Distance (kilometers)"))
                miles = km / 1.609344 if km is not None else None
            if miles is not None and not (0 <= miles < 5000):
                miles = None
            fare = to_float(_col(r, "Fare Amount", "Fare"))
            if fare is not None and not (0 <= fare < 1e6):
                fare = None
            kind = "eats" if re.search(r"eats", product, re.I) else "ride"
            events.append(event(ID, kind, at, product, clean(_col(r, "City")), secs,
                                amount={"miles": miles or 0.0, "fare": fare or 0.0},
                                extra={"currency": clean(_col(r, "Fare Currency", "Currency")).upper() or "USD"}))
    if skipped:
        notes.append("Left out " + ", ".join(f"{v:,} {k}" for k, v in skipped.most_common()) + " trips (only completed ones count).")
    if not any(e["kind"] == "ride" for e in events) and events:
        notes.append("Only Uber Eats orders were found in the trips file.")
    return {"events": events, "notes": notes, "facts": {}}


def _dist(miles, ctx):
    if ctx.get("units") == "km":
        return f"{miles * MILE_M / 1000:,.0f} km" if miles >= 10 else f"{miles * MILE_M / 1000:,.1f} km"
    return f"{miles:,.0f} miles" if miles >= 10 else f"{miles:,.1f} miles"


def cards(ev, ctx, parsed):
    rides = [e for e in ev if e["kind"] == "ride"]
    eats = [e for e in ev if e["kind"] == "eats"]
    cs = []
    if rides:
        miles = sum(e["amount"]["miles"] for e in rides)
        secs = sum(e["seconds"] or 0 for e in rides)
        sub = " · ".join(x for x in (_dist(miles, ctx) if miles else "", R.hours_text(secs) + " in the car" if secs else "") if x)
        cs.append(R.big("Rides", R.n(len(rides)), sub, "🚗"))
        cur, main, others = R.main_currency(rides)
        spent = sum(e["amount"]["fare"] for e in main)
        if spent:
            cs.append(R.big("Spent on rides", R.money(spent, cur),
                            f"about {R.money(spent / len(main), cur)} a ride" + (f" · plus rides paid in {', '.join(others)}" if others else ""), "💸"))
        cities = R.counter(rides, "group")
        if len(cities) >= 2:
            cs.append(R.top("Top cities", R.top_items(rides, "group", 5, None, lambda v: R.plural(v, "ride"))))
        elif cities:
            cs.append(R.big("Home turf", next(iter(cities)), f"all {R.plural(len(rides), 'ride')}"))
        prods = R.counter(rides, "title")
        if len(prods) >= 2:
            cs.append(R.top("How you ride", R.top_items(rides, "title", 5, None, lambda v: R.plural(v, "ride"))))
        far = max(rides, key=lambda e: e["amount"]["miles"])
        if far["amount"]["miles"] >= 1:
            cs.append(R.big("Longest ride", _dist(far["amount"]["miles"], ctx), f"on {R.day_text(far['at'].date())}"))
        cs.append(R.heat("When you ride", rides))
        cs.append(R.bars("Rides by month", R.MONTHS, R.by_month(rides)))
        if ctx.get("all_time"):
            y = R.years_card(rides, {})
            if y:
                y["label"] = "Rides by year"
                cs.append(y)
        if len(rides) >= 20:
            for name, text in R.time_personality(rides, "riding"):
                cs.append(R.line(name, text))
    if eats:
        cs.append(R.big("Uber Eats orders", R.n(len(eats)), "from the same trips file", "🍔"))
    return cs
