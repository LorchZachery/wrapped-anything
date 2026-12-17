"""Telegram: Telegram Desktop > Settings > Advanced > Export Telegram data (format: Machine-readable JSON),
or one chat's ⋮ menu > Export chat history (JSON). Both write result.json: the full export has
chats.list (plus personal_information with your user id); a single-chat export is one chat object.

Message text is used only to count words and emoji; it is never printed. Service messages (joins, pins,
calls) are left out.
"""
import collections
import datetime as dt
import re

import recap as R
from adapters.whatsapp import _is_emoji
from wrappedkit import clean, dct, event, lst, parse_epoch, parse_iso, txt

ID = "telegram"
LABEL = "Telegram"
COLORS = ("#2aabee", "#0e1621")
PEOPLE = True
KIND_LABEL = {"personal_chat": "chat", "bot_chat": "bot", "private_group": "group", "private_supergroup": "group",
              "public_supergroup": "group", "private_channel": "channel", "public_channel": "channel", "saved_messages": "saved"}


def detect(src):
    out = []
    for f in src.find(r"(^|/)result\.json$"):
        head = src.head(f, 4096).decode("utf-8", "replace")
        if re.search(r'"(chats|messages|personal_information)"\s*:', head) or '"type": "personal_chat"' in head:
            out.append(f)
    return out


def _text(t):
    if isinstance(t, str):
        return t
    return "".join(x if isinstance(x, str) else txt(dct(x).get("text")) for x in lst(t))


def _when(m, ctx):
    """date_unixtime is the instant; 'date' is the same instant in the exporting computer's local time, so
    the gap between them is the user's own UTC offset (kept like a zone stored in the export)."""
    utc = parse_epoch(m.get("date_unixtime"))
    local = parse_iso(m.get("date"), dt.timezone.utc)
    if utc and local:
        mins = round((local.replace(tzinfo=None) - utc.replace(tzinfo=None)).total_seconds() / 900) * 15
        if mins and abs(mins) <= 14 * 60:
            return utc.astimezone(dt.timezone(dt.timedelta(minutes=mins)))
        return utc
    return utc or parse_iso(m.get("date"), ctx["tz"])


def _chats(d):
    d = dct(d)
    if isinstance(d.get("messages"), list):
        return [d], ""
    me = dct(d.get("personal_information")).get("user_id")
    chats = lst(dct(d.get("chats")).get("list")) + lst(dct(d.get("left_chats")).get("list"))
    return [c for c in chats if isinstance(c, dict)], ("user" + txt(me)) if txt(me) else ""


def parse(src, files, ctx):
    events, notes = [], []
    me_id = ""
    loaded = []
    for f in files:
        chats, me = _chats(src.read_json(f))
        me_id = me_id or me
        loaded += chats
    # Without personal_information, you are the sender present in every chat (several chats), or --me.
    senders_in = collections.Counter()
    names = {}
    for c in loaded:
        seen = set()
        for m in lst(c.get("messages")):
            m = dct(m)
            if m.get("type", "message") == "message" and txt(m.get("from_id")):
                seen.add(txt(m["from_id"]))
                names[txt(m["from_id"])] = clean(m.get("from")) or txt(m["from_id"])
        senders_in.update(seen)
    want = (ctx.get("me") or "").strip().lower()
    if want:
        hit = [k for k, v in names.items() if v.lower() == want or k.lower() == want]
        if hit:
            me_id = hit[0]
        else:
            notes.append(f"No sender named '{ctx['me']}', so sent and received aren't split. Senders found: "
                         + ", ".join(names[k] for k, _ in senders_in.most_common(8)) + ".")
            me_id = ""
    elif not me_id and len(loaded) >= 2 and senders_in:
        top, k = senders_in.most_common(1)[0]
        if k == len([c for c in loaded if lst(c.get("messages"))]):
            me_id = top
    skipped = 0
    for c in loaded:
        ctype = KIND_LABEL.get(txt(c.get("type")), "chat")
        if ctype in ("saved",):
            continue
        cname = clean(c.get("name")) or ("Deleted account" if ctype == "chat" else "Unnamed " + ctype)
        for m in lst(c.get("messages")):
            m = dct(m)
            if m.get("type", "message") != "message":
                skipped += 1
                continue
            at = _when(m, ctx)
            if not at:
                continue
            text = _text(m.get("text"))
            sender = clean(m.get("from")) or txt(m.get("from_id"))
            mine = bool(me_id) and txt(m.get("from_id")) == me_id
            media = bool(m.get("photo") or m.get("media_type") or m.get("file"))
            emoji = [ch for ch in text if _is_emoji(ch)]
            if m.get("media_type") == "sticker" and txt(m.get("sticker_emoji")):
                emoji.append(txt(m["sticker_emoji"]))
            kind = "sent" if mine else ("received" if me_id else "message")
            events.append(event(ID, kind, at, "", cname, extra={"sender": sender, "words": len(text.split()), "media": media,
                                                                 "voice": m.get("media_type") in ("voice_message", "video_message"),
                                                                 "sticker": m.get("media_type") == "sticker",
                                                                 "emoji": emoji, "chat_type": ctype}))
    if skipped:
        notes.append(f"Left out {R.plural(skipped, 'service message')} (joins, pins, calls).")
    if not me_id and not want and events:
        notes.append("Couldn't tell which messages are yours. Export all chats (it includes your account) or pass --me 'Your Name'.")
    me_name = names.get(me_id, "")
    return {"events": events, "notes": notes, "facts": {"me": me_name, "chats": len(loaded)}}


def cards(ev, ctx, parsed):
    me = parsed["facts"].get("me")
    sent = [e for e in ev if e["kind"] == "sent"]
    cs = []
    chats = R.counter(ev, "group")
    sub = f"{R.n(len(sent))} sent · {R.n(len(ev) - len(sent))} received" if me else f"in {R.plural(len(chats), 'chat')}"
    cs.append(R.big("Messages", R.n(len(ev)), sub, "✈️"))
    if chats:
        cs.append(R.top("Top chats", R.top_items(ev, "group", 5, None, lambda v: R.plural(v, "message")),
                        note=f"{R.plural(len(chats), 'chat')} in all" if len(chats) > 5 else ""))
    words = sum(e["extra"]["words"] for e in (sent or ev))
    if words:
        cs.append(R.big("Words" if not sent else "Words you wrote", R.n(words), "", "✍️"))
    stickers = sum(1 for e in (sent or ev) if e["extra"]["sticker"])
    voice = sum(1 for e in (sent or ev) if e["extra"]["voice"])
    if stickers or voice:
        parts = [R.plural(k, w) for k, w in ((stickers, "sticker"), (voice, "voice or video note")) if k]
        cs.append(R.big("Said without typing", parts[0], " · ".join(parts[1:]), "🎙️"))
    em = collections.Counter(ch for e in (sent or ev) for ch in e["extra"]["emoji"])
    if em:
        cs.append(R.top("Your top emoji" if sent else "Top emoji", [(k, R.plural(v, "time"), None) for k, v in em.most_common(5)]))
    cs.append(R.heat("When you chat", ev))
    cs.append(R.bars("Messages by month", R.MONTHS, R.by_month(ev)))
    s = R.streak(sent or ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(sent or ev, "messaging"):
        cs.append(R.line(name, text))
    return cs
