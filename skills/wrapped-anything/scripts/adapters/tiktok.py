"""TikTok: Settings and privacy > Account > Download your data, format JSON (user_data_tiktok.json or user_data.json).

Key names changed over the years ('Activity' > 'Video Browsing History' in older files, 'Your Activity' >
'Watch History' in newer ones), so lists are found by name anywhere in the file. Dates are UTC.
TikTok's history has no watch time; 'scrolling sessions' are runs of videos less than 10 minutes apart.
"""
import recap as R
from wrappedkit import clean, event, parse_iso, parse_loose_date

ID = "tiktok"
LABEL = "TikTok"
COLORS = ("#25f4ee", "#000000")
SESSION_GAP_S = 600

LISTS = {
    "watch": ("VideoList", ("Watch History", "Video Browsing History", "Browsing History")),
    "like": ("ItemFavoriteList", ("Like List", "Likes")),
    "favorite": ("FavoriteVideoList", ("Favorite Videos",)),
    "search": ("SearchList", ("Search History", "Searches")),
    "share": ("ShareHistoryList", ("Share History",)),
    "comment": ("CommentsList", ("Comments",)),
    "login": ("LoginHistoryList", ("Login History",)),
}


def detect(src):
    out = []
    for f in src.find(r"(^|/)user_data(_tiktok)?\.json$"):
        out.append(f)
    if not out:
        for f in src.find(r"\.json$"):
            head = src.head(f, 3000).decode("utf-8", "ignore")
            if ("Video Browsing History" in head or "Watch History" in head or "ProfileMap" in head) and "VideoList" in src.read_text(f)[:2_000_000]:
                out.append(f)
    return out


def _find(obj, parent_names, list_key, depth=0):
    """Find obj[...][parent][list_key] anywhere (case-insensitive parent names)."""
    if depth > 6 or not isinstance(obj, dict):
        return None
    for k, v in obj.items():
        if isinstance(v, dict):
            if k.lower() in {p.lower() for p in parent_names}:
                for kk, vv in v.items():
                    if kk.lower() == list_key.lower() and isinstance(vv, list):
                        return vv
            r = _find(v, parent_names, list_key, depth + 1)
            if r is not None:
                return r
    return None


def _at(e):
    for k in ("Date", "date", "Time", "time"):
        if e.get(k):
            t = parse_iso(e[k])
            if not t:
                t, _ = parse_loose_date(e[k])
            return t
    return None


def parse(src, files, ctx):
    events, notes = [], []
    for f in files:
        data = src.read_json(f)
        if not isinstance(data, dict):
            continue
        for kind, (key, parents) in LISTS.items():
            lst = _find(data, parents, key) or []
            for e in lst:
                if not isinstance(e, dict):
                    continue
                at = _at(e)
                if not at:
                    continue
                title = ""
                if kind == "search":
                    title = clean(e.get("SearchTerm") or e.get("searchTerm"))
                events.append(event(ID, kind, at, title, "",
                                    extra={"link": clean(e.get("Link") or e.get("link") or e.get("VideoLink"))}))
    if not any(e["kind"] == "watch" for e in events):
        notes.append("No watch history found. If the file is .txt or HTML, request the TikTok data again as JSON.")
    return {"events": events, "notes": notes, "facts": {}}


def sessions(ev):
    ev = sorted(ev, key=lambda e: e["at"])
    out = []
    start = prev = None
    k = 0
    for e in ev:
        if prev is None or (e["at"] - prev).total_seconds() > SESSION_GAP_S:
            if start is not None:
                out.append((start, prev, k))
            start, k = e["at"], 0
        prev = e["at"]
        k += 1
    if start is not None:
        out.append((start, prev, k))
    return out


def cards(ev, ctx, parsed):
    by = lambda k: [e for e in ev if e["kind"] == k]
    watch, likes, shares, com, search, logins = by("watch"), by("like"), by("share"), by("comment"), by("search"), by("login")
    cs = []
    if watch:
        cs.append(R.big("Videos watched", R.n(len(watch)),
                        f"about {len(watch) / max(1, len(R.days(watch))):,.0f} a day on days you opened TikTok", "📱"))
        ss = sessions(watch)
        long = max(ss, key=lambda s: (s[1] - s[0]).total_seconds())
        dur = (long[1] - long[0]).total_seconds()
        if dur >= 300:
            cs.append(R.big("Longest scroll", R.hours_text(dur), f"{R.plural(long[2], 'video')} in one sitting, {R.day_text(long[0])}", "🌀"))
        timed = sum((b - a).total_seconds() for a, b, _ in ss)
        if timed >= 3600:
            cs.append(R.big("Time in scrolling sessions", R.hours_text(timed),
                            "counted from first to last video of each sitting, so the real total is higher"))
    if likes:
        cs.append(R.big("Videos liked", R.n(len(likes)), f"{R.pct(len(likes), len(watch)):.0f}% of what you watched" if watch else "", "❤️"))
    if shares or com:
        cs.append(R.big("Shared and commented", R.n(len(shares) + len(com)), f"{R.plural(len(shares), 'share')} · {R.plural(len(com), 'comment')}"))
    if search:
        cs.append(R.top("Top searches", R.top_items(search, "title", 5, None, lambda v: R.plural(v, "time"))))
    if logins:
        cs.append(R.big("App opens", R.n(len(logins)), "logins recorded by TikTok"))
    base = watch or likes or ev
    if base:
        cs.append(R.heat("When you scroll", base))
        cs.append(R.bars("Videos by month" if watch else "Activity by month", R.MONTHS, R.by_month(base)))
        d, v = R.biggest_day(base)
        if d:
            cs.append(R.big("Biggest day", R.day_text(d), R.plural(v, "video")))
        s = R.streak(base)
        if s[0] >= 2:
            cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
        if ctx.get("all_time"):
            y = R.years_card(base, {})
            if y:
                cs.append(y)
        for name, text in R.time_personality(base, "scrolling"):
            cs.append(R.line(name, text))
    return cs
