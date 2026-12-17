"""Snapchat: Settings > My Data (accounts.snapchat.com > My Data), with JSON files ticked. Reads
json/chat_history.json and json/snap_history.json. Current exports key both by conversation
({"friend": [{"From", "Media Type", "Created": "2026-10-03 15:34:15 UTC", "Content", "Conversation Title",
"IsSender", ...}]}); older ones use "Received Saved Chat History" / "Sent Snap History" lists.

Chat text is never shown or counted beyond whether a message exists. Snapchat keeps snap history only
for about a month, so snap counts usually cover a short window; the recap says so.
"""
import re

import recap as R
from wrappedkit import clean, dct, event, lst, parse_iso, txt

ID = "snapchat"
LABEL = "Snapchat"
COLORS = ("#fffc00", "#111111")
PEOPLE = True


def detect(src):
    return src.find(r"(^|/)(json/)?(chat_history|snap_history)\.json$")


def _rows(d):
    """(conversation, row, sent?) from either export layout."""
    for k, v in dct(d).items():
        old = re.match(r"(Received|Sent)\b", k)
        for r in lst(v):
            r = dct(r)
            if old:
                sent = k.startswith("Sent")
                yield clean(r.get("To") if sent else r.get("From")), r, sent
            else:
                title = clean(r.get("Conversation Title"))
                yield title or clean(k), r, r.get("IsSender") is True or txt(r.get("IsSender")).lower() == "true"


def parse(src, files, ctx):
    events, notes = [], []
    snaps_span = None
    for f in files:
        snap = "snap_history" in f
        for conv, r, sent in _rows(src.read_json(f)):
            at = parse_iso(r.get("Created"))
            if not at:
                continue
            mt = clean(r.get("Media Type")).upper()
            if not snap and mt in ("STATUS", "STATUSERASEDMESSAGE", "STATUSERASEDSNAP", "STATUSPARTICIPANTREMOVED"):
                continue
            kind = ("snap_" if snap else "chat_") + ("sent" if sent else "received")
            events.append(event(ID, kind, at, "", conv or "Unknown", extra={"media": mt, "sender": "You" if sent else conv}))
    snaps = [e for e in events if e["kind"].startswith("snap")]
    if snaps:
        lo, hi = min(e["at"] for e in snaps), max(e["at"] for e in snaps)
        snaps_span = (hi - lo).days + 1
        if snaps_span <= 45:
            notes.append(f"Snapchat only keeps about a month of snap history: the snap counts cover {snaps_span} days "
                         f"({R.date_text(lo.date())} to {R.date_text(hi.date())}).")
    return {"events": events, "notes": notes, "facts": {"me": "You", "snap_days": snaps_span}}


def cards(ev, ctx, parsed):
    chats = [e for e in ev if e["kind"].startswith("chat")]
    snaps = [e for e in ev if e["kind"].startswith("snap")]
    cs = []
    if snaps:
        sent = sum(1 for e in snaps if e["kind"] == "snap_sent")
        days = parsed["facts"].get("snap_days")
        cs.append(R.big("Snaps", R.n(len(snaps)), f"{R.n(sent)} sent · {R.n(len(snaps) - sent)} received"
                        + (f" · last {days} days of history" if days and days <= 45 else ""), "👻"))
        cs.append(R.top("Your snap besties", R.top_items(snaps, "group", 5, None, lambda v: R.plural(v, "snap"))))
    if chats:
        sent = sum(1 for e in chats if e["kind"] == "chat_sent")
        cs.append(R.big("Chats", R.n(len(chats)), f"{R.n(sent)} sent · {R.n(len(chats) - sent)} received", "💬"))
        cs.append(R.top("Top chats", R.top_items(chats, "group", 5, None, lambda v: R.plural(v, "message")),
                        note=f"{R.plural(len(R.counter(chats, 'group')), 'conversation')} in all"))
    act = chats or snaps
    cs.append(R.heat("When you snap" if not chats else "When you chat", act))
    if chats:
        cs.append(R.bars("Chats by month", R.MONTHS, R.by_month(chats)))
        s = R.streak(chats)
        if s[0] >= 2:
            cs.append(R.big("Longest chat streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(act, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(act, "chatting" if chats else "snapping"):
        cs.append(R.line(name, text))
    return cs
