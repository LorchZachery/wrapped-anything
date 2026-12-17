"""Discord: Settings > Data & Privacy > Request all of my data (package.zip).

Messages you sent are in messages/c<channel id>/messages.json (older packages: messages.csv), with
channel.json naming the server or DM and messages/index.json mapping ids to names. Newer packages use
'Messages/' with a capital M. Message text is used only to count words; it is never printed.
"""
import re

import recap as R
from wrappedkit import clean, dict_rows, event, parse_iso

ID = "discord"
LABEL = "Discord"
COLORS = ("#5865f2", "#1e1f22")
PEOPLE = True


def detect(src):
    return src.find(r"(^|/)messages/(c?\d+)/(messages\.(json|csv)|channel\.json)$") + src.find(r"(^|/)messages/index\.json$")


def parse(src, files, ctx):
    index = {}
    for f in files:
        if f.lower().endswith("messages/index.json"):
            d = src.read_json(f)
            if isinstance(d, dict):
                index.update({str(k): v for k, v in d.items()})
    chans = {}
    for f in files:
        m = re.search(r"messages/c?(\d+)/channel\.json$", f, re.I)
        if m:
            d = src.read_json(f)
            if isinstance(d, dict):
                chans[m.group(1)] = d
    events, notes = [], []
    for f in files:
        m = re.search(r"messages/c?(\d+)/messages\.(json|csv)$", f, re.I)
        if not m:
            continue
        cid = m.group(1)
        ch = chans.get(cid, {})
        guild = (ch.get("guild") or {}).get("name") if isinstance(ch.get("guild"), dict) else None
        name = clean(ch.get("name"))
        label = clean(index.get(cid) or "")
        dm = (ch.get("type") in (1, 3, "DM", "GROUP_DM")) or label.startswith("Direct Message")
        if guild:
            where, chan = clean(guild), name or label
        elif dm:
            where = "Direct messages"
            chan = re.sub(r"^Direct Message with\s+", "", label) or name or "a DM"
        else:
            where = label.split(" in ", 1)[1] if " in " in label else (label or "Unknown server")
            chan = label.split(" in ", 1)[0] if " in " in label else name
        if m.group(2).lower() == "json":
            rows = src.read_json(f)
            rows = rows if isinstance(rows, list) else []
        else:
            _, rows = dict_rows(src.read_csv(f))
        for r in rows:
            if not isinstance(r, dict):
                continue
            at = parse_iso(r.get("Timestamp") or r.get("timestamp"))
            if not at:
                continue
            text = str(r.get("Contents") or r.get("contents") or "")
            att = r.get("Attachments") or r.get("attachments") or ""
            events.append(event(ID, "message", at, chan, where,
                                extra={"dm": dm, "words": len(text.split()), "attachment": bool(str(att).strip())}))
    if not events and files:
        notes.append("No messages found in this package.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    cs = [R.big("Messages sent", R.n(len(ev)), f"{R.n(sum(e['extra']['words'] for e in ev))} words", "💬")]
    servers = [e for e in ev if not e["extra"]["dm"]]
    dms = [e for e in ev if e["extra"]["dm"]]
    if servers:
        cs.append(R.top("Top servers", R.top_items(servers, "group", 5, None, lambda v: R.plural(v, "message"))))
        cs.append(R.top("Top channels", R.top_items(servers, lambda e: f"#{e['title']} · {e['group']}" if e["title"] else e["group"],
                                                    5, None, lambda v: R.plural(v, "message"))))
    if dms:
        cs.append(R.top("Top DMs", R.top_items(dms, "title", 5, None, lambda v: R.plural(v, "message"))))
    if servers and dms:
        cs.append(R.big("DMs vs servers", f"{R.pct(len(dms), len(ev)):.0f}% DMs", f"{R.n(len(dms))} in DMs · {R.n(len(servers))} in servers"))
    att = sum(1 for e in ev if e["extra"]["attachment"])
    if att:
        cs.append(R.big("Files and images sent", R.n(att), "", "📎"))
    cs.append(R.heat("When you're on Discord", ev))
    cs.append(R.bars("Messages by month", R.MONTHS, R.by_month(ev)))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    d, v = R.biggest_day(ev)
    if d:
        cs.append(R.big("Biggest day", R.day_text(d), R.plural(v, "message")))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
        first = R.first_last(ev, "first")
        cs.append(R.big("Your first message", R.day_text(first["at"]), f"in {first['group']}"))
    for name, text in R.time_personality(ev, "messaging"):
        cs.append(R.line(name, text))
    return cs
