"""Facebook and Messenger: Accounts Center > Your information and permissions > Download your information
(Facebook, format JSON). Reads your_facebook_activity/messages/inbox/*/message_*.json (older: messages/inbox),
posts (your_posts__check_ins__photos_and_videos_*.json), comments.json and likes_and_reactions_*.json.

End-to-end encrypted Messenger chats are not in that download: Messenger > Settings > Privacy & safety >
End-to-end encrypted chats > Message storage > Download secure storage data gives one JSON file per chat
(senderName, timestamp, text); those files are read too.

Meta stores text as broken UTF-8 ('Ã©'); it is repaired. Message, post and comment text is never shown.
"""
import collections
import re

import recap as R
from adapters.instagram import _entries, _json, _ts
from wrappedkit import clean, dct, event, lst, parse_epoch, txt

ID = "facebook"
LABEL = "Facebook"
COLORS = ("#1877f2", "#0b1a33")
PEOPLE = True
_INBOX = r"(your_facebook_activity/)?messages/(inbox|archived_threads|e2ee_cutover)/[^/]+/message_\d+\.json$"


def detect(src):
    if src.find(r"(^|/)(your_instagram_activity|personal_information/personal_information/personal_information\.json)"):
        return []
    out = src.find(r"(^|/)" + _INBOX)
    if out and not src.find(r"(^|/)(your_facebook_activity|profile_information|facebook)"):
        # a bare messages/inbox could be Instagram's older layout; Instagram claims it when it has likes
        if src.find(r"(^|/)likes/liked_posts\.json$"):
            return []
    out += src.find(r"(^|/)(your_facebook_activity/)?posts/your_posts[^/]*\.json$")
    out += src.find(r"(^|/)(your_facebook_activity/)?comments_and_reactions/(comments|likes_and_reactions(_\d+)?)\.json$")
    for f in src.find(r"\.json$")[:3000]:  # E2EE chat files have no fixed name; look at a bounded number
        if f in out or re.search(r"(^|/)(messages/inbox|Takeout|data/|json/)", f):
            continue
        head = src.head(f, 1500).decode("utf-8", "replace")
        if '"senderName"' in head and '"timestamp"' in head and ('"threadName"' in head or '"participants"' in head):
            out.append(f)
    return out


def parse(src, files, ctx):
    events, notes = [], []
    threads = collections.defaultdict(list)
    for f in files:
        m = re.search(r"messages/[^/]+/([^/]+)/message_\d+\.json$", f)
        if m:
            threads[m.group(1)].append(f)
    loaded = {}
    names_in = collections.Counter()
    for t, fs in threads.items():
        msgs, parts, title = [], set(), ""
        for f in fs:
            d = dct(_json(src, f))
            title = title or clean(d.get("title"))
            parts |= {clean(dct(p).get("name")) for p in lst(d.get("participants")) if dct(p).get("name")}
            msgs += [{"sender": clean(m.get("sender_name")), "at": parse_epoch(m.get("timestamp_ms")),
                      "type": txt(m.get("type")), "unsent": bool(m.get("is_unsent"))}
                     for m in lst(d.get("messages")) if isinstance(m, dict)]
        loaded[t] = (msgs, parts, title)
    e2ee = [f for f in files if not re.search(_INBOX, f) and not re.search(r"posts/|comments_and_reactions/", f)]
    for f in e2ee:
        d = _json(src, f)
        d = dct(d)
        title = clean(d.get("threadName"))
        parts = {clean(p if isinstance(p, str) else dct(p).get("name")) for p in lst(d.get("participants"))} - {""}
        msgs = [{"sender": clean(m.get("senderName")), "at": parse_epoch(m.get("timestamp")), "type": "",
                 "unsent": bool(m.get("isUnsent"))} for m in lst(d.get("messages")) if isinstance(m, dict)]
        parts |= {m["sender"] for m in msgs if m["sender"]}
        loaded["e2ee:" + f] = (msgs, parts, title)
    for msgs, parts, _ in loaded.values():
        names_in.update(parts)
    me = ctx.get("me") or ""
    if me and names_in and me not in names_in:
        low = {k.lower(): k for k in names_in}
        if me.lower() in low:
            me = low[me.lower()]
        else:
            notes.append(f"No chat member named '{me}', so sent and received aren't split. Names found: "
                         + ", ".join(k for k, _ in names_in.most_common(8)) + ".")
            me = ""
    elif not me and len(loaded) >= 2 and names_in:
        top, k = names_in.most_common(1)[0]
        if k >= 2:
            me = top
    unsent = calls = 0
    for t, (msgs, parts, title) in loaded.items():
        others = sorted(p for p in parts if p != me)
        label = title or ", ".join(others[:3]) or "Chat"
        group_chat = len(parts) > 2
        for m in msgs:
            if not m["at"]:
                continue
            if m["unsent"]:
                unsent += 1
                continue
            if m["type"] == "Call":
                calls += 1
                continue
            if m["type"] in ("Subscribe", "Unsubscribe"):
                continue
            kind = "dm_sent" if me and m["sender"] == me else "dm_received"
            events.append(event(ID, kind, m["at"], "", label, extra={"sender": m["sender"], "group_chat": group_chat}))
    for f in files:
        if re.search(r"posts/your_posts[^/]*\.json$", f):
            for e in _entries(_json(src, f), ["status_updates_v2", "posts"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "post", at))
        elif re.search(r"comments_and_reactions/comments\.json$", f):
            for e in _entries(_json(src, f), ["comments_v2", "comments"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "comment", at))
        elif re.search(r"likes_and_reactions(_\d+)?\.json$", f):
            for e in _entries(_json(src, f), ["reactions_v2", "reactions"]):
                at = _ts(e)
                if not at:
                    continue
                kind = ""
                for x in lst(dct(e).get("data")):
                    kind = kind or clean(dct(dct(x).get("reaction")).get("reaction"))
                for lv in lst(dct(e).get("label_values")):
                    if dct(lv).get("label") == "Reaction":
                        kind = kind or clean(dct(lv).get("value"))
                events.append(event(ID, "reaction", at, kind.title() or "Like"))
    if unsent:
        notes.append(f"Left out {R.plural(unsent, 'unsent message')}.")
    if calls:
        notes.append(f"Left out {R.plural(calls, 'call record')}.")
    if loaded and not me and not ctx.get("me"):
        notes.append("Couldn't tell which messages are yours. Pass --me 'Your Name' to split sent and received.")
    return {"events": events, "notes": notes, "facts": {"me": me, "chats": len(loaded)}}


def cards(ev, ctx, parsed):
    by = lambda *k: [e for e in ev if e["kind"] in k]
    dms, sent = by("dm_sent", "dm_received"), by("dm_sent")
    posts, com, rx = by("post"), by("comment"), by("reaction")
    cs = []
    if dms:
        cs.append(R.big("Messenger messages", R.n(len(dms)),
                        f"{R.n(len(sent))} sent · {R.n(len(dms) - len(sent))} received" if parsed["facts"].get("me") else
                        f"in {R.plural(len(R.counter(dms, 'group')), 'chat')}", "💬"))
        cs.append(R.top("Top chats", R.top_items(dms, "group", 5, None, lambda v: R.plural(v, "message")),
                        note=f"{R.plural(len(R.counter(dms, 'group')), 'chat')} in all"))
    if posts or com:
        parts = [R.plural(len(x), w) for x, w in ((posts, "post"), (com, "comment")) if x]
        cs.append(R.big("You shared", parts[0], " · ".join(parts[1:]), "📣"))
    if rx:
        kinds = collections.Counter(e["title"] for e in rx)
        cs.append(R.big("Reactions", R.n(len(rx)), "your favorite: " + kinds.most_common(1)[0][0], "👍"))
    act = dms or (posts + com + rx)
    if act:
        cs.append(R.heat("When you're on Facebook" if not dms else "When you message", act))
        cs.append(R.bars("Messages by month" if dms else "Activity by month", R.MONTHS, R.by_month(act)))
        s = R.streak(act)
        if s[0] >= 2:
            cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
        if ctx.get("all_time"):
            y = R.years_card(act, {})
            if y:
                cs.append(y)
        for name, text in R.time_personality(act, "messaging" if dms else "activity"):
            cs.append(R.line(name, text))
    return cs
