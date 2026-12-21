#!/usr/bin/env python3
"""How you compare: opt-in community comparisons and public baselines.

This file is a library used by wrapped.py; it has no command line of its own.

Nothing here sends anything unless wrapped.py runs with --compare, which the user has to ask for
after seeing exactly what will be sent (--compare-preview prints it and sends nothing).

What is sent, for a few apps only (no chat, dating or people apps):
  the app, the year (or "all"), a rounded bucket (25% steps) for the total, and the top 10 titles
  (shows, artists, channels, activity types, authors) each with a rounded bucket. Plus a random hash
  so the same computer can't add the same year twice. No names, accounts, dates, history or files.
The server only adds 1 to tallies; it keeps no row about a person (see lorchlabs.com/privacy).
"""
import hashlib
import json
import math
import os
import secrets
import urllib.error
import urllib.request

import recap as R

STATS_URL = os.environ.get("WRAPPED_STATS_URL", "https://stats.lorchlabs.com/v1/compare")
PRIVACY_URL = "https://lorchlabs.com/privacy#wrapped-compare"
RATIO = 1.25
MAX_BUCKET = 62
TOP_TITLES = 10
HERE = os.path.dirname(os.path.abspath(__file__))
BASELINES = os.path.join(HERE, "..", "references", "baselines.json")

# app id -> (metric, unit word, which events count, whether titles are sent)
# Titles are the event's "group": show, artist, channel, activity type, author.
_IS = lambda kind: (lambda e: e["kind"] == kind)
APPS = {
    "netflix": ("hours", "hours watched", None, True),
    "peacock": ("hours", "hours watched", None, True),
    "spotify": ("hours", "hours of music", _IS("listen"), True),
    "apple_music": ("hours", "hours of music", None, True),
    "youtube_music": ("plays", "plays", None, True),
    "youtube": ("videos", "videos watched", _IS("watch"), True),
    "strava": ("hours", "hours of activities", None, True),
    "goodreads": ("books", "books", _IS("read"), True),
    "letterboxd": ("films", "films logged", _IS("watch"), False),
    "tiktok": ("videos", "videos watched", _IS("watch"), False),
}
TITLE_WORD = {"netflix": "watchers", "peacock": "watchers", "spotify": "listeners", "apple_music": "listeners", "youtube_music": "listeners",
              "youtube": "viewers", "strava": "athletes", "goodreads": "readers"}


def bucket(v):
    """25% steps: bucket b holds amounts from 1.25^(b-1) up to 1.25^b. Matches the server."""
    if not v or v < 1:
        return 0
    return min(MAX_BUCKET, int(math.floor(math.log(v) / math.log(RATIO) + 1e-9)) + 1)


def bucket_text(b, unit):
    lo, hi = RATIO ** (b - 1), RATIO ** b
    f = lambda x: f"{x:,.0f}" if x >= 10 else f"{x:,.1f}".rstrip("0").rstrip(".")
    return f"{f(lo)} to {f(hi)} {unit}"


def summarize(app, events, period_key):
    """The exact summary --compare would send, or (None, reason)."""
    spec = APPS.get(app)
    if not spec:
        return None, "Comparisons are only for Netflix, Peacock, Spotify, Apple Music, YouTube, YouTube Music, Strava, Goodreads, Letterboxd and TikTok."
    if not period_key:
        return None, "Comparisons need a whole year (--year) or all time (--all-time), not a custom date range."
    metric, unit, keep, with_titles = spec
    ev = [e for e in events if keep is None or keep(e)]
    if app == "netflix":
        # Kids profiles are never sent, and a shared account would compare a household with one person.
        ev = [e for e in ev if "kid" not in str((e.get("extra") or {}).get("profile") or "").lower()]
        profs = {(e.get("extra") or {}).get("profile") for e in ev} - {None, ""}
        if len(profs) > 1:
            return None, (f"This account has {len(profs)} profiles. Pick yours with --profile NAME so you're compared "
                          "as one person, not a household.")
    if metric == "hours":
        if not R.has_seconds(ev):
            return None, "This export has no watch or listen time, so there's nothing fair to compare."
        weight = lambda e: (e.get("seconds") or 0) / 3600.0
    else:
        weight = lambda e: e.get("count") or 1
    total = sum(weight(e) for e in ev)
    if total < 1:
        return None, "Not enough activity in this period to compare."
    titles = []
    if with_titles:
        per = {}
        for e in ev:
            g = (e.get("group") or "").strip()
            if g and not g.startswith("("):
                per[g] = per.get(g, 0) + weight(e)
        for g, v in sorted(per.items(), key=lambda kv: -kv[1]):
            if len(titles) >= TOP_TITLES:
                break
            if bucket(v) >= 1 and g.lower() not in {t["t"].lower() for t in titles}:
                titles.append({"t": g[:120], "b": bucket(v), "_v": v})
    return {"v": 1, "source": app, "period": period_key, "metric": metric, "unit": unit,
            "total": bucket(total), "_total": total, "titles": titles}, None


def wire(summary):
    """What actually goes over the network (no exact numbers, only buckets)."""
    return {"v": 1, "source": summary["source"], "period": summary["period"], "metric": summary["metric"],
            "total": summary["total"], "titles": [{"t": t["t"], "b": t["b"]} for t in summary["titles"]]}


def preview_markdown(label, summary):
    unit = summary["unit"]
    lines = [f"**{label}: what --compare would send** (rounded; nothing else leaves this computer)", "",
             f"- App: {label}, period: {'all time' if summary['period'] == 'all' else summary['period']}",
             f"- Your total: {bucket_text(summary['total'], unit)}"]
    if summary["titles"]:
        lines.append(f"- Your top {len(summary['titles'])}: " +
                     "; ".join(f"{t['t']} ({bucket_text(t['b'], unit.split()[0])})" for t in summary["titles"]))
    lines.append("- A random code made on this computer, so the same year isn't counted twice")
    lines.append(f"Not sent: your name, account, profiles, dates, history, files or anything else. "
                 f"It is added to anonymous tallies and can't be traced back or removed later. Details: {PRIVACY_URL}")
    return "\n".join(lines)


def _install_secret():
    base = os.environ.get("WRAPPED_ANYTHING_HOME") or os.path.join(os.path.expanduser("~"), ".config", "wrapped-anything")
    p = os.path.join(base, "install-id")
    try:
        with open(p, encoding="utf-8") as f:
            s = f.read().strip()
            if len(s) >= 32:
                return s
    except OSError:
        pass
    s = secrets.token_hex(32)
    try:
        os.makedirs(base, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
    except OSError:
        pass  # read-only home: still works, just can't stop a repeat from this computer
    return s


def dedupe_hash(source, period):
    return hashlib.sha256(f"{_install_secret()}|{source}|{period}".encode()).hexdigest()


def send(summary, contribute=True, url=None, timeout=15):
    body = wire(summary)
    body["contribute"] = bool(contribute)
    if contribute:
        body["dedupe"] = dedupe_hash(summary["source"], summary["period"])
    req = urllib.request.Request(url or STATS_URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "user-agent": "wrapped-anything"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode()), None
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error")
        except Exception:
            msg = None
        return None, f"The comparison server said no ({e.code}{': ' + msg if msg else ''})."
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, f"Couldn't reach the comparison server ({getattr(e, 'reason', e)}). The rest of your recap is unaffected."


_SMALL = {"a", "an", "and", "the", "of", "in", "on", "to", "for", "at", "by", "or", "with"}


def nice_title(k):
    words = k.split(" ")
    return " ".join(w if any(c.isupper() for c in w) else (w if i and w in _SMALL else w[:1].upper() + w[1:])
                    for i, w in enumerate(words))


def _load_baselines():
    try:
        with open(BASELINES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def big_hours(h):
    if h >= 1e9:
        return f"{h / 1e9:,.1f} billion hours"
    return f"{h / 1e6:,.0f} million hours"


def baseline_cards(app, summary):
    """Public numbers: no network, nothing sent."""
    if app != "netflix" or not summary or not summary.get("titles"):
        return []
    b = _load_baselines().get("netflix_shows") or {}
    hours = {k.lower(): (k, v) for k, v in (b.get("hours") or {}).items()}
    for t in summary["titles"]:
        hit = hours.get(t["t"].lower())
        if hit:
            mine = t["_v"]
            return [R.line("You and the world",
                           f"Netflix viewers everywhere watched {big_hours(hit[1])} of {hit[0]} from {b.get('period', 'one half-year')}. "
                           f"You put in {R.hours_text(mine * 3600)} of your own. (Source: Netflix's What We Watched report.)",
                           "🌍")]
    return []


def result_cards(label, summary, res):
    """Cards from the server's answer. Percentiles only appear once enough people have shared."""
    cards = []
    if not res or not res.get("ok"):
        return cards
    word = TITLE_WORD.get(summary["source"], "fans")
    period = "all-time" if summary["period"] == "all" else summary["period"]
    tot = res.get("total") or {}
    if tot.get("top_pct"):
        cards.append(R.big(f"You vs everyone who shared their {period} {label} Wrapped",
                           f"Top {tot['top_pct']}%", f"by {summary['unit']}, out of {R.n(tot['n'])} people", "🏆"))
    ranked = [t for t in res.get("titles") or [] if t.get("top_pct")]
    if ranked:
        best = min(ranked, key=lambda t: t["top_pct"])
        cards.append(R.big(f"{best['t']} {word}", f"Top {best['top_pct']}%",
                           f"of {R.n(best['n'])} {best['t']} {word} who shared, by {summary['unit'].split()[0]}", "⭐"))
    elif res.get("titles"):
        first = res["titles"][0]
        n = max(1, first.get("n") or 1)
        cards.append(R.line("Early fan",
                            f"You're one of the first {R.n(n)} people to share {first['t']} here. "
                            f"Once {R.n(res.get('thresholds', {}).get('title', 100))} have, you'll see where you rank.", "🌱"))
    elif not tot.get("top_pct"):
        cards.append(R.line("Early fan", f"You're one of the first {R.n(max(1, tot.get('n') or 1))} people to compare a "
                                         f"{label} Wrapped here. Rankings unlock as more people share.", "🌱"))
    also = res.get("also")
    if also and also.get("others"):
        cards.append(R.top(f"People who love {also['of']} also have",
                           [(nice_title(o["k"]), f"in {o['share']}% of their top 5s", min(1, o["share"] / 100)) for o in also["others"]],
                           "From anonymous counts, never anyone's list"))
    return cards
