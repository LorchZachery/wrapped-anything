"""YouTube (Google Takeout > YouTube and YouTube Music > history > watch-history.json or .html).

The watch history has no watch time, so YouTube recaps count videos, not hours.
YouTube Music plays are in the same file; the youtube_music adapter reports those.
"""
import html
import re

import recap as R
from wrappedkit import clean, dct, event, lst, parse_iso, parse_loose_date, txt

ID = "youtube"
LABEL = "YouTube"
COLORS = ("#ff0033", "#0f0f0f")

# Fixed offsets for the zone abbreviations Takeout writes in the HTML file.
TZ_ABBR = {"UTC": 0, "GMT": 0, "EST": -5, "EDT": -4, "CST": -6, "CDT": -5, "MST": -7, "MDT": -6, "PST": -8,
           "PDT": -7, "AKST": -9, "AKDT": -8, "HST": -10, "BST": 1, "IST": 5.5, "CET": 1, "CEST": 2,
           "EET": 2, "EEST": 3, "WET": 0, "WEST": 1, "AEST": 10, "AEDT": 11, "ACST": 9.5, "ACDT": 10.5,
           "AWST": 8, "NZST": 12, "NZDT": 13, "JST": 9, "KST": 9, "SGT": 8, "HKT": 8, "MSK": 3}

_CACHE_KEY = "_youtube_cache"


def detect(src):
    return src.find(r"(^|/)(watch-history|historique-des-vid.os-regard.es|historial-de-reproducciones|"
                    r"wiedergabeverlauf|cronologia-visualizzazioni|hist.rico-de-visualiza..o)\.(json|html)$")


def _music(header, url):
    return txt(header) == "YouTube Music" or "music.youtube.com" in txt(url)


def _strip_watched(t):
    # 'Watched X' (en), 'Visto X' (es/pt), 'Vous avez regardé X' (fr), 'X angesehen' (de)...
    t = clean(t)
    for pre in ("Watched ", "Visto ", "Has visto ", "Vous avez regardé ", "Hai guardato ", "Assistiu a ", "Assistiu ",
                "Bekeken: ", "Obejrzano: ", "Просмотрено: "):
        if t.startswith(pre):
            return t[len(pre):]
    if t.endswith(" angesehen"):
        return t[:-len(" angesehen")]
    return t


def _parse_json(src, f, out):
    data = src.read_json(f)
    if not isinstance(data, list):
        return
    for r in data:
        if not isinstance(r, dict):
            continue
        at = parse_iso(r.get("time"))
        if not at:
            continue
        url = txt(r.get("titleUrl"))
        title = _strip_watched(html.unescape(txt(r.get("title"))))
        removed = not url or title.startswith("https://") or title == url
        subs = lst(r.get("subtitles"))
        channel = clean(dct(subs[0]).get("name")) if subs else ""
        ad = any("Google Ads" in txt(dct(d).get("name")) for d in lst(r.get("details")))
        out.append((at, title, channel, url, _music(r.get("header"), url), ad, removed))


_CELL = re.compile(r'<div class="outer-cell[^"]*">(.*?)(?=<div class="outer-cell|\Z)', re.S)
_HEADER = re.compile(r'<p class="mdl-typography--title">(.*?)<', re.S)
_CONTENT = re.compile(r'<div class="content-cell[^"]*mdl-typography--body-1">(.*?)</div>', re.S)
_A = re.compile(r'<a href="([^"]*)">(.*?)</a>', re.S)


def _parse_html(src, f, out, notes):
    txt = src.read_text(f)
    unknown_zone = 0
    for m in _CELL.finditer(txt):
        cell = m.group(1)
        hm = _HEADER.search(cell)
        header = clean(html.unescape(hm.group(1))) if hm else "YouTube"
        cm = _CONTENT.search(cell)
        if not cm:
            continue
        body = cm.group(1)
        links = _A.findall(body)
        parts = [clean(html.unescape(re.sub(r"<[^>]+>", "", p))) for p in re.split(r"<br\s*/?>", body)]
        parts = [p for p in parts if p]
        if not parts:
            continue
        stamp = parts[-1]
        zm = re.search(r"\s([A-Z]{2,5})$", stamp)
        off = None
        if zm:
            off = TZ_ABBR.get(zm.group(1))
            stamp = stamp[: zm.start()]
            if off is None:
                unknown_zone += 1
        at, _ = parse_loose_date(stamp)
        if not at:
            continue
        if off is not None:
            import datetime as dt
            at = at.replace(tzinfo=dt.timezone(dt.timedelta(hours=off)))
        url, title = (links[0][0], clean(html.unescape(links[0][1]))) if links else ("", parts[0])
        channel = clean(html.unescape(links[1][1])) if len(links) > 1 else ""
        removed = not links or title.startswith("https://")
        ad = "From Google Ads" in cell
        out.append((at, _strip_watched(title), channel, url, _music(header, url), ad, removed))
    if unknown_zone:
        notes.append(f"{unknown_zone:,} times had an unknown time zone and were read as UTC.")


def load(src, files, ctx):
    if _CACHE_KEY in ctx:
        return ctx[_CACHE_KEY]
    rows, notes = [], []
    jsons = [f for f in files if f.lower().endswith(".json")]
    for f in (jsons or files):  # prefer JSON when both exist
        if f.lower().endswith(".json"):
            _parse_json(src, f, rows)
        else:
            _parse_html(src, f, rows, notes)
    if not jsons and files:
        notes.append("Read the HTML history. If dates look wrong or are missing (non-English Takeout), export again "
                     "with the history format set to JSON.")
    ctx[_CACHE_KEY] = (rows, notes)
    return rows, notes


def parse(src, files, ctx):
    rows, notes = load(src, files, ctx)
    events, ads, removed = [], 0, 0
    for at, title, channel, url, music, ad, rem in rows:
        if music:
            continue
        if ad:
            ads += 1
            continue
        if rem:
            removed += 1
        events.append(event(ID, "watch", at, "(removed video)" if rem else title, channel, None,
                            extra={"url": url, "short": "/shorts/" in url}))
    n = list(notes)
    if ads:
        n.append(f"Left out {ads:,} ads that were logged as watched.")
    if removed:
        n.append(f"{removed:,} videos have since been removed or made private; they count, but have no title.")
    return {"events": events, "notes": n, "facts": {"ads": ads}}


def cards(ev, ctx, parsed):
    cs = []
    shorts = sum(1 for e in ev if e["extra"].get("short"))
    cs.append(R.big("You watched", R.plural(len(ev), "video"),
                    (f"including {R.plural(shorts, 'Short')}" if shorts else ""), "▶️"))
    named = [e for e in ev if e["group"]]
    if named:
        cs.append(R.top("Top channels", R.top_items(named, "group", 5, None, lambda v: R.plural(v, "video")),
                        note=f"{R.plural(len(R.counter(named, 'group')), 'different channel')}"))
    rew = R.counter([e for e in ev if e["title"] != "(removed video)"], "title")
    rew = [(k, R.plural(v, "time")) for k, v in rew.most_common(5) if v >= 2]
    if rew:
        cs.append(R.top("Most rewatched", rew))
    cs.append(R.heat("When you watch", ev))
    cs.append(R.bars("By month", R.MONTHS, R.by_month(ev)))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    d, v = R.biggest_day(ev)
    if d:
        cs.append(R.big("Biggest day", R.day_text(d), R.plural(v, "video")))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "watching"):
        cs.append(R.line(name, text))
    if ev and shorts / len(ev) >= 0.5:
        cs.append(R.line("Shorts scroller", f"{shorts / len(ev):.0%} of what you watched were Shorts."))
    if parsed["facts"].get("ads"):
        cs.append(R.big("Ads in your history", R.n(parsed["facts"]["ads"]), "videos YouTube logged as ads you watched"))
    return cs
