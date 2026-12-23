#!/usr/bin/env python3
"""Recap building blocks: turn Events into "cards" (big numbers, top lists, heatmaps, streaks, labels).

This file is a library used by wrapped.py; it has no command line of its own.
Every number on a card comes from counting Events. Nothing is estimated unless the card says so.
"""
import collections
import datetime as dt

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# --------------------------------------------------------------------------- formatting

def n(x):
    """1234 -> '1,234'; 12.5 -> '12.5'."""
    if x is None:
        return "?"
    if isinstance(x, float) and not x.is_integer():
        return f"{x:,.1f}"
    return f"{int(round(x)):,}"


def hours_text(seconds):
    if seconds is None:
        return "?"
    h = seconds / 3600
    if h >= 100:
        return f"{h:,.0f} hours"
    if h >= 1:
        return f"{h:,.1f} hours".replace(".0 hours", " hours")
    m = seconds / 60
    return f"{m:,.0f} minutes" if m >= 1 else f"{seconds:,.0f} seconds"


_SYM = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$", "AUD": "A$", "JPY": "¥", "INR": "₹", "NZD": "NZ$",
        "MXN": "MX$", "BRL": "R$"}


def money(v, cur="USD"):
    """'$1,234' (whole units from 1,000 up) or '$12.50'; unknown currencies get the code after the number."""
    cur = (cur or "").upper()
    body = f"{v:,.0f}" if abs(v) >= 1000 or cur == "JPY" else f"{v:,.2f}"
    sym = _SYM.get(cur)
    if sym:
        return ("-" if v < 0 else "") + sym + body.lstrip("-")
    return f"{body} {cur}".strip()


def main_currency(ev, key="currency"):
    """(currency, events in it, other currencies) by number of events."""
    import collections as _c
    c = _c.Counter(e["extra"].get(key) or "" for e in ev)
    if not c:
        return "", [], []
    cur = c.most_common(1)[0][0]
    return cur, [e for e in ev if (e["extra"].get(key) or "") == cur], [k for k in c if k != cur and k]


def short_title(s, limit=48):
    """Long product names ('Brand Widget, 2 Pack, Stainless Steel, for Kitchen ...') cut at a comma,
    dash or word boundary."""
    s = (s or "").strip()
    if len(s) <= limit:
        return s
    for sep in (", ", " - ", " | ", " (", " – "):
        i = s.find(sep)
        if 12 <= i <= limit:
            return s[:i]
    cut = s[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:-–") + "…"


def plural(k, word, words=None):
    return f"{n(k)} {word if k == 1 else (words or word + 's')}"


def pct(a, b):
    try:
        return 100.0 * a / b if b else 0.0
    except OverflowError:
        return 0.0


def day_text(d):
    return f"{WEEKDAYS[d.weekday()]}, {MONTHS[d.month - 1]} {d.day}, {d.year}"


def date_text(d):
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


# --------------------------------------------------------------------------- cards

def big(label, value, sub="", emoji=""):
    return {"type": "big", "label": label, "value": value, "sub": sub, "emoji": emoji}


def top(label, items, note=""):
    """items: list of (name, value_text) or (name, value_text, share 0..1)."""
    rows = []
    for it in items:
        rows.append({"name": it[0], "value": it[1], "share": it[2] if len(it) > 2 else None})
    return {"type": "top", "label": label, "items": rows, "note": note}


def line(label, text, emoji=""):
    return {"type": "line", "label": label, "text": text, "emoji": emoji}


def heat(label, ev, weight=None):
    """Weekday x hour grid (7 x 24) of counts (or weights). Falls back to weekday bars for date-only data."""
    timed = [e for e in ev if not e.get("date_only")]
    if len(timed) < max(5, len(ev) // 2):
        vals = [0.0] * 7
        for e in ev:
            vals[e["at"].weekday()] += weight(e) if weight else e["count"]
        return bars(label.replace("When", "Which days"), WEEKDAYS, vals)
    grid = [[0.0] * 24 for _ in range(7)]
    for e in timed:
        w = weight(e) if weight else e["count"]
        grid[e["at"].weekday()][e["at"].hour] += w
    return {"type": "heat", "label": label, "grid": grid}


def bars(label, labels, values, value_texts=None, note=""):
    return {"type": "bars", "label": label, "labels": labels, "values": values,
            "texts": value_texts or [n(v) for v in values], "note": note}


# --------------------------------------------------------------------------- stats helpers

def total(ev, field=None):
    if field is None:
        return sum(e["count"] for e in ev)
    if field == "seconds":
        return sum(e["seconds"] or 0 for e in ev)
    return sum((e["amount"].get(field) or 0) for e in ev)


def has_seconds(ev, min_share=0.5):
    if not ev:
        return False
    return sum(1 for e in ev if e["seconds"]) / len(ev) >= min_share


def counter(ev, key="group", weight=None):
    c = collections.Counter()
    for e in ev:
        k = e[key] if isinstance(key, str) else key(e)
        if k:
            c[k] += weight(e) if weight else e["count"]
    return c


def top_items(ev, key="group", k=5, weight=None, fmt=None):
    c = counter(ev, key, weight)
    tot = sum(c.values()) or 1
    fmt = fmt or (lambda v: n(v))
    return [(name, fmt(v), v / tot) for name, v in c.most_common(k)]


def days(ev):
    return sorted({e["at"].date() for e in ev})


def streak(ev):
    """Longest run of consecutive days with at least one event: (days, first, last)."""
    ds = days(ev)
    best = (0, None, None)
    run, start, prev = 0, None, None
    for d in ds:
        if prev is not None and (d - prev).days == 1:
            run += 1
        else:
            run, start = 1, d
        if run > best[0]:
            best = (run, start, d)
        prev = d
    return best


def longest_gap(ev):
    ds = days(ev)
    best = (0, None, None)
    for a, b in zip(ds, ds[1:]):
        g = (b - a).days - 1
        if g > best[0]:
            best = (g, a, b)
    return best


def biggest_day(ev, weight=None):
    c = collections.Counter()
    for e in ev:
        c[e["at"].date()] += weight(e) if weight else e["count"]
    if not c:
        return None, 0
    d, v = max(c.items(), key=lambda kv: (kv[1], kv[0]))
    return d, v


def tie_text(ev, v, weight=None):
    """' (tied with 2 other days)' when other days match the biggest day's total."""
    c = collections.Counter()
    for e in ev:
        c[e["at"].date()] += weight(e) if weight else e["count"]
    k = sum(1 for x in c.values() if abs(x - v) < 1e-9) - 1
    return f" (tied with {plural(k, 'other day')})" if k > 0 else ""


def by_month(ev, weight=None):
    vals = [0.0] * 12
    for e in ev:
        vals[e["at"].month - 1] += weight(e) if weight else e["count"]
    return vals


def by_year(ev, weight=None):
    c = collections.Counter()
    for e in ev:
        c[e["at"].year] += weight(e) if weight else e["count"]
    return sorted(c.items())


def share_between_hours(ev, hours, weight=None):
    ev = [e for e in ev if not e.get("date_only")]
    tot = sum((weight(e) if weight else e["count"]) for e in ev)
    part = sum((weight(e) if weight else e["count"]) for e in ev if e["at"].hour in hours)
    return part / tot if tot else 0.0


def weekend_share(ev, weight=None):
    tot = sum((weight(e) if weight else e["count"]) for e in ev)
    part = sum((weight(e) if weight else e["count"]) for e in ev if e["at"].weekday() >= 5)
    return part / tot if tot else 0.0


def peak_hour(ev, weight=None):
    c = collections.Counter()
    for e in ev:
        if e.get("date_only"):
            continue
        c[e["at"].hour] += weight(e) if weight else e["count"]
    if not c:
        return None
    return max(c.items(), key=lambda kv: kv[1])[0]


def hour_text(h):
    if h is None:
        return "?"
    suffix = "am" if h < 12 else "pm"
    hh = h % 12 or 12
    return f"{hh} {suffix}"


def time_personality(ev, noun, weight=None):
    """Plain labels from when things happen. Each label states the number it comes from."""
    out = []
    if len(ev) < 10:
        return out
    timed = [e for e in ev if not e.get("date_only")]
    if len(timed) < len(ev) / 2:
        timed = []
    night = share_between_hours(ev, {22, 23, 0, 1, 2, 3}, weight)
    morning = share_between_hours(ev, {5, 6, 7, 8}, weight)
    wk = weekend_share(ev, weight)
    if timed and night >= 0.25:
        out.append(("Night owl", f"{night:.0%} of your {noun} happens between 10 pm and 4 am."))
    if timed and morning >= 0.2:
        out.append(("Early riser", f"{morning:.0%} of your {noun} happens between 5 and 9 am."))
    if wk >= 0.45:
        out.append(("Weekend warrior", f"{wk:.0%} of your {noun} is on Saturdays and Sundays."))
    elif wk <= 0.15 and len(days(ev)) >= 30:
        out.append(("Weekday regular", f"only {wk:.0%} of your {noun} is on weekends."))
    return out


def generic_cards(ev, theme):
    """Cards any app gets: total, time, top groups/titles, when, streak, biggest day, personality.

    theme keys: verb ('watched'), noun ('titles'), unit/units ('play'/'plays'), group_label ('Top shows'),
    title_label ('Top episodes'), activity ('watching'), and optional 'no_titles' / 'no_groups'.
    """
    cards = []
    if not ev:
        return cards
    cnt = total(ev)
    unit, units = theme.get("unit", "time"), theme.get("units", "times")
    secs = total(ev, "seconds") if has_seconds(ev) else None
    w = (lambda e: e["seconds"] or 0) if secs else None
    if secs:
        cards.append(big(f"Time spent {theme.get('activity', 'on it')}", hours_text(secs),
                         f"across {plural(cnt, unit, units)}" + (f" ({secs / 86400:.1f} full days)" if secs >= 86400 else ""),
                         theme.get("emoji", "")))
    else:
        cards.append(big(f"You {theme.get('verb', 'did')}", plural(cnt, unit, units), theme.get("count_sub", ""),
                         theme.get("emoji", "")))
    fmt = (lambda v: hours_text(v)) if secs else (lambda v: plural(v, unit, units))
    if not theme.get("no_groups"):
        g = top_items(ev, "group", 5, w, fmt)
        if g and not secs and max(counter(ev, "group").values()) <= 1:
            g = []  # every entry is different: a "top" list would just be the first five
        if g:
            uniq = len(counter(ev, "group"))
            cards.append(top(theme.get("group_label", "Top"), g,
                             note=f"{n(uniq)} {theme.get('unique_label', 'different ones').lower()}" if uniq > 5 else ""))
    if not theme.get("no_titles"):
        t = top_items(ev, "title", 5, w, fmt)
        if t and not secs and max(counter(ev, "title").values()) <= 1:
            t = []
        if t and (theme.get("no_groups") or [x[0] for x in t] != [x[0] for x in top_items(ev, "group", 5, w)]):
            cards.append(top(theme.get("title_label", "Top titles"), t))
    if len(ev) >= 20:
        cards.append(heat(f"When you {theme.get('verb_base', 'do it')}", ev, w))
    ph = peak_hour(ev, w)
    cards.append(bars("By month", MONTHS, by_month(ev, w),
                      [hours_text(v) if secs else n(v) for v in by_month(ev, w)]))
    s = streak(ev)
    if s[0] >= 2:
        cards.append(big("Longest streak", plural(s[0], "day"),
                         f"in a row, {day_text(s[1])} to {day_text(s[2])}", "🔥"))
    d, v = biggest_day(ev, w)
    if d and (secs or v >= 2):
        cards.append(big("Biggest day", day_text(d), (hours_text(v) if secs else plural(v, unit, units)) + tie_text(ev, v, w)))
    labels = time_personality(ev, theme.get("noun") or theme.get("activity", "activity"), w) if len(ev) >= 20 else []
    if ph is not None and len(ev) >= 20:
        labels.append(("Peak hour", f"you {theme.get('verb_base', 'are most active')} most around {hour_text(ph)}."))
    for name, text in labels:
        cards.append(line(name, text))
    return cards


def years_card(ev, theme, weight=None, secs=False):
    ys = by_year(ev, weight)
    if len(ys) < 2:
        return None
    return bars("Year by year", [str(y) for y, _ in ys], [v for _, v in ys],
                [hours_text(v) if secs else n(v) for _, v in ys])


def first_last(ev, what="first"):
    if not ev:
        return None
    e = min(ev, key=lambda e: e["at"]) if what == "first" else max(ev, key=lambda e: e["at"])
    return e


def clip(ev, start=None, end=None):
    """Keep events with start <= local date <= end (dates are datetime.date)."""
    out = []
    for e in ev:
        d = e["at"].date()
        if start and d < start:
            continue
        if end and d > end:
            continue
        out.append(e)
    return out


def localize(ev, tz, keep_offsets=False):
    """Move events to tz. With keep_offsets, an event stamped with a fixed non-UTC offset in the
    export (like YouTube's 'MST' stamps) keeps its own clock time. An event whose extra has own_clock
    (a ski day, on the mountain's time) always keeps it, whatever tz is."""
    for e in ev:
        if e["extra"].get("own_clock"):
            continue
        if e.get("date_only"):
            a = e["at"]
            e["at"] = dt.datetime(a.year, a.month, a.day, 12, 0, tzinfo=tz)
            continue
        if e["at"].tzinfo is None:
            e["at"] = e["at"].replace(tzinfo=dt.timezone.utc)
        if keep_offsets and e["at"].utcoffset() not in (None, dt.timedelta(0)):
            continue
        e["at"] = e["at"].astimezone(tz)
    return ev


def own_offsets(ev, tz=None):
    """Distinct non-UTC offsets carried by the export itself, e.g. ['-07:00']. Times an adapter read
    as local (stamped with tz) are not the export's own."""
    seen = set()
    for e in ev:
        if e.get("date_only") or e["at"].tzinfo is tz or e["extra"].get("own_clock"):
            continue
        off = e["at"].utcoffset() if e["at"].tzinfo else None
        if off not in (None, dt.timedelta(0)):
            mins = int(off.total_seconds() // 60)
            seen.add(f"{'-' if mins < 0 else '+'}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}")
    return sorted(seen)
