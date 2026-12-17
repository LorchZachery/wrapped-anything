"""WhatsApp: a chat exported with 'Export chat' (Without media is fine): 'WhatsApp Chat with NAME.txt',
or '_chat.txt' inside the zip the iPhone makes. Several chats can be given at once.

Line formats differ by phone and region, for example:
  Android  12/31/23, 9:15 PM - Sam: hi        31/12/2023, 21:15 - Sam: hi
  iPhone   [12/31/23, 9:15:03 PM] Sam: hi     [31.12.23, 21:15:03] Sam: hi
Message text is used only to count words, emoji and media; it is never printed.
"""
import collections
import os
import re
import unicodedata

import recap as R
from wrappedkit import clean, event, guess_dmy, parse_loose_date

ID = "whatsapp"
LABEL = "WhatsApp"
COLORS = ("#25d366", "#0b141a")
PEOPLE = True

_LINE = re.compile(
    r"^\u200e?\[?(?P<date>\d{1,4}[/.\-]\d{1,2}[/.\-]\d{1,4}),?\s+(?P<time>\d{1,2}[:.]\d{2}(?:[:.]\d{2})?\s*(?:[AaPp]\.?\s?[Mm]\.?)?)\]?"
    r"\s*(?:-|–|:)?\s+(?P<rest>.*)$")
_SYSTEM = re.compile(r"end-to-end encrypted|Messages to this (group|chat) are now|created (this )?group|changed (the|this group's) "
                     r"(subject|group description|group icon|settings)|joined using (this|an) (group's )?invite link|"
                     r"(security code|phone number) (changed|with)|changed their phone number|^\s*(added|removed) |"
                     r" (added|removed) |\bleft$|is a contact\.?$|turned on disappearing|turned off disappearing|"
                     r"pinned a message|You're now an admin|Waiting for this message", re.I)
_MEDIA = re.compile(r"<Media omitted>|<Multimedia omitido>|<Médias omis>|<Medien ausgeschlossen>|"
                    r"<Media omessi>|<Media weggelaten>|<attached: [^>]+>|"
                    r"\b(image|video|audio|sticker|GIF|document|Contact card|Bild|Audio|Dokument|Kontaktkarte|imagen|"
                    r"vídeo|imagem|immagine|foto|photo|audio|vidéo|documento)\s+(omitted|weggelassen|omitido|omitida|omis|"
                    r"omise|omessa|omesso|weggelaten|ausgeschlossen)", re.I)


def detect(src):
    out = []
    for f in src.find(r"\.txt$"):
        base = os.path.basename(f)
        if re.search(r"whatsapp|^_chat\.txt$", f, re.I) or base == "_chat.txt":
            out.append(f)
            continue
        head = src.head(f, 2000).decode("utf-8", "ignore").splitlines()[:5]
        if sum(1 for ln in head if _LINE.match(ln.lstrip("\ufeff"))) >= 2:
            out.append(f)
    return out


def _chat_name(f):
    m = re.search(r"WhatsApp Chat (?:with|-|mit|con|avec|com)\s+(.+?)(?:\.txt|\.zip|/|$)", f, re.I)
    if m:
        return clean(m.group(1))
    parent = f.split("/")[-2] if "/" in f else ""
    return clean(re.sub(r"\.zip$", "", parent)) or os.path.basename(f)


def _is_emoji(ch):
    return unicodedata.category(ch) == "So" or 0x1F300 <= ord(ch) <= 0x1FAFF


def parse(src, files, ctx):
    events, notes = [], []
    me = (ctx.get("me") or "").strip()
    senders_per_chat = {}
    for f in files:
        lines = src.read_text(f).replace("\r\n", "\n").split("\n")
        order = ctx.get("date_order") or guess_dmy([ln.lstrip("\u200e[") for ln in lines[:5000]])
        chat = _chat_name(f)
        senders = collections.Counter()
        cur = None
        for raw in lines:
            ln = raw.lstrip("\ufeff")
            m = _LINE.match(ln)
            if not m:
                if cur is not None:
                    cur["extra"]["words"] += len(ln.split())
                continue
            raw_rest = m.group("rest")
            rest = clean(raw_rest)
            if ": " not in rest:
                cur = None  # system message (joined, changed subject, security code...)
                continue
            sender, text = rest.split(": ", 1)
            raw_text = raw_rest.split(": ", 1)[1] if ": " in raw_rest else ""
            if raw_text.startswith("\u200e") and _SYSTEM.search(text) and not _MEDIA.search(text):
                cur = None  # iPhone writes system notices as if the chat had sent them
                continue
            if len(sender) > 60:
                cur = None
                continue
            t = m.group("time").replace(".", ":", 2) if re.match(r"^\d{1,2}\.\d{2}", m.group("time")) else m.group("time")
            at, _ = parse_loose_date(f"{m.group('date')} {t}", order or "mdy", assume=ctx["tz"])
            if not at:
                cur = None
                continue
            senders[sender] += 1
            media = bool(_MEDIA.search(text))
            emoji = [ch + ("\ufe0f" if text[i + 1:i + 2] == "\ufe0f" else "") for i, ch in enumerate(text) if _is_emoji(ch)]
            cur = event(ID, "message", at, "", chat,
                        extra={"sender": sender, "media": media, "words": 0 if media else len(text.split()),
                               "emoji": emoji, "deleted": "message was deleted" in text or "deleted this message" in text})
            events.append(cur)
        senders_per_chat[chat] = senders
        if order is None and lines:
            notes.append(f"{chat}: dates like 03/04/24 were read as month/day. Use --date-order dmy if that's wrong.")
    all_senders = collections.Counter()
    for c in senders_per_chat.values():
        all_senders.update(c)
    if me and all_senders and me not in all_senders:
        low = {k.lower(): k for k in all_senders}
        if me.lower() in low:
            me = low[me.lower()]
        else:
            notes.append(f"No sender named '{me}' in these chats, so sent and received aren't split. Senders found: "
                         + ", ".join(k for k, _ in all_senders.most_common(8)) + ".")
            me = ""
    if not me and senders_per_chat and not ctx.get("me"):
        # You are the sender present in every chat (when there are several chats).
        common = None
        for s in senders_per_chat.values():
            common = set(s) if common is None else common & set(s)
        if len(senders_per_chat) >= 2 and common and len(common) == 1:
            me = common.pop()
    for e in events:
        e["kind"] = "sent" if me and e["extra"]["sender"] == me else ("received" if me else "message")
    if not me and not ctx.get("me"):
        notes.append("Pass --me 'Your Name' (as it appears in the chat) to split what you sent from what you received.")
    return {"events": events, "notes": notes, "facts": {"me": me, "chats": len(senders_per_chat)}}


def cards(ev, ctx, parsed):
    me = parsed["facts"].get("me")
    chats = R.counter(ev, "group")
    cs = [R.big("Messages", R.n(len(ev)), f"in {R.plural(len(chats), 'chat')}", "💬")]
    if len(chats) > 1:
        cs.append(R.top("Top chats", R.top_items(ev, "group", 5, None, lambda v: R.plural(v, "message"))))
    people = R.counter(ev, lambda e: e["extra"]["sender"])
    if len(people) > 1:
        cs.append(R.top("Who talks most", [(k + (" (you)" if k == me and k != "You" else ""), R.plural(v, "message"), v / len(ev))
                                           for k, v in people.most_common(5)]))
    words = sum(e["extra"]["words"] for e in ev)
    mine = [e for e in ev if e["extra"]["sender"] == me] if me else []
    cs.append(R.big("Words", R.n(words), f"{R.n(sum(e['extra']['words'] for e in mine))} of them yours" if mine else "", "✍️"))
    media = sum(1 for e in ev if e["extra"]["media"])
    if media:
        cs.append(R.big("Photos, videos and voice notes", R.n(media), "", "📎"))
    em = collections.Counter(ch for e in (mine or ev) for ch in e["extra"]["emoji"])
    if em:
        cs.append(R.top("Your top emoji" if mine else "Top emoji", [(k, R.plural(v, "time")) for k, v in em.most_common(5)]))
    # Who starts conversations: first message after 6+ hours of quiet, per chat.
    starts = collections.Counter()
    last = {}
    for e in sorted(ev, key=lambda e: e["at"]):
        g = e["group"]
        if g not in last or (e["at"] - last[g]).total_seconds() >= 6 * 3600:
            starts[e["extra"]["sender"]] += 1
        last[g] = e["at"]
    if len(starts) > 1 and sum(starts.values()) >= 5:
        who, k = starts.most_common(1)[0]
        cs.append(R.line("Conversation starter", f"{'you' if who == me else who} started {R.pct(k, sum(starts.values())):.0f}% of conversations."))
    cs.append(R.heat("When you chat", ev))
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
    for name, text in R.time_personality(ev, "chatting"):
        cs.append(R.line(name, text))
    return cs
