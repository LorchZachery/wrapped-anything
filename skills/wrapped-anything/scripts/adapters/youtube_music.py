"""YouTube Music plays, from the same Takeout watch history as YouTube."""
import re

import recap as R
from adapters import youtube
from wrappedkit import event

ID = "youtube_music"
LABEL = "YouTube Music"
COLORS = ("#ff0033", "#030303")


def detect(src):
    return youtube.detect(src)


def _artist(channel):
    return re.sub(r"\s+-\s+Topic$", "", channel or "")


def parse(src, files, ctx):
    rows, notes = youtube.load(src, files, ctx)
    events = [event(ID, "listen", at, title, _artist(ch), None, extra={"url": url})
              for at, title, ch, url, music, ad, rem in rows if music and not ad and not rem]
    return {"events": events, "notes": list(notes) + (
        ["YouTube Music history has no listening time, so this counts plays."] if events else []), "facts": {}}


def cards(ev, ctx, parsed):
    cs = [R.big("You played", R.plural(len(ev), "song"), "on YouTube Music", "🎧")]
    named = [e for e in ev if e["group"]]
    if named:
        cs.append(R.top("Top artists", R.top_items(named, "group", 5, None, lambda v: R.plural(v, "play")),
                        note=f"{R.plural(len(R.counter(named, 'group')), 'different artist')}"))
    cs.append(R.top("Top songs", R.top_items(ev, lambda e: f"{e['title']} · {e['group']}" if e["group"] else e["title"],
                                             5, None, lambda v: R.plural(v, "play"))))
    cs.append(R.heat("When you listen", ev))
    cs.append(R.bars("By month", R.MONTHS, R.by_month(ev)))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "listening"):
        cs.append(R.line(name, text))
    return cs
