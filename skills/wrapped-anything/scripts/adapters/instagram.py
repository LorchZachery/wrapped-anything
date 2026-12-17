"""Instagram: Accounts Center > Your information and permissions > Download your information (format JSON).

Reads direct messages (messages/inbox/*/message_*.json), liked posts, comments, your posts and stories,
and accounts you followed. Meta's JSON stores text as broken UTF-8 ('Ã©'); it is repaired. Message text is
never printed. The HTML format is not supported; request JSON.
"""
import collections
import re

import recap as R
from wrappedkit import clean, dct, event, fix_mojibake, lst, parse_epoch, txt

ID = "instagram"
LABEL = "Instagram"
COLORS = ("#d62976", "#1a0a1f")
PEOPLE = True


def detect(src):
    pats = [r"messages/inbox/[^/]+/message_\d+\.json$", r"likes/liked_posts\.json$", r"comments/post_comments_?\d*\.json$",
            r"content/posts_\d+\.json$", r"content/stories\.json$", r"followers_and_following/following\.json$",
            r"content/reels\.json$"]
    out = []
    for p in pats:
        out += src.find(r"(^|/)" + p)
    # Facebook Messenger uses the same message format; only claim folders that look like Instagram.
    if out and not any(re.search(r"instagram|your_instagram_activity|likes/liked_posts", f, re.I) for f in out):
        if not src.find(r"(^|/)personal_information/personal_information/personal_information\.json$"):
            return []
    if not out and src.find(r"(^|/)messages/inbox/.*\.html$"):
        return src.find(r"(^|/)messages/inbox/.*\.html$")[:1]
    return out


def _json(src, f):
    return fix_mojibake(src.read_json(f))


def _entries(d, keys):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for k in keys:
            if isinstance(d.get(k), list):
                return d[k]
        if "0" in d:
            out, i = [], 0
            while str(i) in d:
                out.append(d[str(i)])
                i += 1
            return out
        if isinstance(d.get("label_values"), list):
            return [d]
    return []


def _ts(e):
    if not isinstance(e, dict):
        return None
    for k in ("timestamp", "creation_timestamp", "timestamp_ms"):
        if e.get(k):
            return parse_epoch(e[k])
    for s in lst(e.get("string_list_data")):
        if isinstance(s, dict) and s.get("timestamp"):
            return parse_epoch(s["timestamp"])
    for v in dct(e.get("string_map_data")).values():
        if isinstance(v, dict) and v.get("timestamp"):
            return parse_epoch(v["timestamp"])
    for m in lst(e.get("media")):
        if isinstance(m, dict) and m.get("creation_timestamp"):
            return parse_epoch(m["creation_timestamp"])
    for lv in lst(e.get("label_values")):
        if isinstance(lv, dict) and lv.get("timestamp_value"):
            return parse_epoch(lv["timestamp_value"])
    return None


def _owner(e):
    if not isinstance(e, dict):
        return ""
    if isinstance(e.get("title"), str) and e["title"].strip():
        return clean(e["title"])
    for s in lst(e.get("string_list_data")):
        if isinstance(s, dict):
            if isinstance(s.get("value"), str) and re.fullmatch(r"[A-Za-z0-9._]{1,30}", s["value"]):
                return s["value"]
            m = re.search(r"instagram\.com/(?:_u/)?([A-Za-z0-9._]{1,30})/?(?:$|\?)", str(s.get("href") or ""))
            if m:
                return m.group(1)
    for lv in lst(e.get("label_values")):
        if not isinstance(lv, dict):
            continue
        for grp in lst(lv.get("dict")):
            fields = lst(dct(grp).get("dict"))
            for fld in fields:
                if isinstance(fld, dict) and fld.get("label") == "Username" and txt(fld.get("value")):
                    return txt(fld["value"])
    return ""


def parse(src, files, ctx):
    events, notes = [], []
    if files and all(f.endswith(".html") for f in files):
        notes.append("This download is in HTML format. Request it again with format set to JSON to get a recap.")
        return {"events": [], "notes": notes, "facts": {}}
    threads = collections.defaultdict(list)
    for f in files:
        m = re.search(r"messages/inbox/([^/]+)/message_\d+\.json$", f)
        if m:
            threads[m.group(1)].append(f)
    # Your own name: the participant present in the most threads.
    names_in = collections.Counter()
    loaded = {}
    for t, fs in threads.items():
        msgs, parts, title = [], set(), ""
        for f in fs:
            d = _json(src, f)
            if not isinstance(d, dict):
                continue
            title = title or clean(d.get("title"))
            for p in lst(d.get("participants")):
                if isinstance(p, dict) and p.get("name"):
                    parts.add(clean(p["name"]))
            msgs += [m for m in lst(d.get("messages")) if isinstance(m, dict)]
        loaded[t] = (msgs, parts, title)
        for p in parts:
            names_in[p] += 1
    me = ctx.get("me") or (names_in.most_common(1)[0][0] if len(threads) >= 2 and names_in else "")
    if ctx.get("me") and names_in and me not in names_in:
        low = {k.lower(): k for k in names_in}
        if me.lower() in low:
            me = low[me.lower()]
        else:
            notes.append(f"No chat member named '{me}', so sent and received aren't split. Names found: "
                         + ", ".join(k for k, _ in names_in.most_common(8)) + ".")
            me = ""
    for t, (msgs, parts, title) in loaded.items():
        others = sorted(p for p in parts if p != me)
        label = title or ", ".join(others) or t.split("_")[0]
        group_chat = len(parts) > 2
        for m in msgs:
            at = parse_epoch(m.get("timestamp_ms"))
            if not at:
                continue
            sender = clean(m.get("sender_name"))
            kind = "dm_sent" if me and sender == me else "dm_received"
            events.append(event(ID, kind, at, "", label, extra={"group_chat": group_chat, "sender": sender,
                                                                  "reaction": bool(m.get("reactions"))}))
    if threads and not me and not ctx.get("me"):
        notes.append("Couldn't tell which messages are yours (only one chat). Pass --me 'Your Name' to split sent and received.")
    for f in files:
        if re.search(r"likes/liked_posts\.json$", f):
            for e in _entries(_json(src, f), ["likes_media_likes"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "like", at, "", _owner(e)))
        elif re.search(r"comments/post_comments_?\d*\.json$", f):
            for e in _entries(_json(src, f), ["comments_media_comments"]):
                at = _ts(e)
                if at:
                    owner = ""
                    sm = dct(dct(e).get("string_map_data"))
                    mo = dct(sm.get("Media Owner"))
                    owner = clean(mo.get("value")) if isinstance(mo, dict) else ""
                    events.append(event(ID, "comment", at, "", owner))
        elif re.search(r"content/posts_\d+\.json$", f):
            for e in _entries(_json(src, f), ["ig_posts"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "post", at, "", "", extra={"media": len(lst(dct(e).get("media"))) or 1}))
        elif re.search(r"content/reels\.json$", f):
            for e in _entries(_json(src, f), ["ig_reels_media"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "reel", at))
        elif re.search(r"content/stories\.json$", f):
            for e in _entries(_json(src, f), ["ig_stories"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "story", at))
        elif re.search(r"followers_and_following/following\.json$", f):
            for e in _entries(_json(src, f), ["relationships_following"]):
                at = _ts(e)
                if at:
                    events.append(event(ID, "follow", at, "", _owner(e)))
    likes = [e for e in events if e["kind"] == "like"]
    if likes:
        span = (max(e["at"] for e in likes) - min(e["at"] for e in likes)).days
        if span <= 31:
            notes.append(f"Instagram's export only included {span + 1} days of likes, so like counts cover that window only.")
    return {"events": events, "notes": notes, "facts": {"me": me, "chats": len(threads)}}


def cards(ev, ctx, parsed):
    by = lambda *k: [e for e in ev if e["kind"] in k]
    dms = by("dm_sent", "dm_received")
    sent = by("dm_sent")
    cs = []
    if dms:
        cs.append(R.big("Direct messages", R.n(len(dms)),
                        f"{R.n(len(sent))} sent · {R.n(len(dms) - len(sent))} received" if parsed["facts"].get("me") else
                        f"in {R.plural(len({e['group'] for e in dms}), 'chat')}", "💬"))
        cs.append(R.top("Top chats", R.top_items(dms, "group", 5, None, lambda v: R.plural(v, "message")),
                        note=f"{R.plural(len({e['group'] for e in dms}), 'chat')} in all"))
    posts, reels, stories = by("post"), by("reel"), by("story")
    if posts or reels or stories:
        parts = [R.plural(k, w, ws) for k, w, ws in ((len(posts), "post", "posts"), (len(reels), "reel", "reels"),
                                                      (len(stories), "story", "stories")) if k]
        cs.append(R.big("You shared", parts[0], " · ".join(parts[1:]), "📸"))
    likes = by("like")
    if likes:
        cs.append(R.big("Posts you liked", R.n(len(likes)), "", "❤️"))
        named = [e for e in likes if e["group"]]
        if named:
            cs.append(R.top("Accounts you liked most", R.top_items(named, "group", 5, None, lambda v: R.plural(v, "like"))))
    com = by("comment")
    if com:
        cs.append(R.big("Comments written", R.n(len(com)), ""))
    fol = by("follow")
    if fol:
        cs.append(R.big("New follows", R.n(len(fol)), "accounts you started following"))
    act = dms + likes + com + posts + reels + stories
    if act:
        cs.append(R.heat("When you're on Instagram", act))
        cs.append(R.bars("Messages by month" if dms else "Activity by month", R.MONTHS, R.by_month(dms or act)))
        s = R.streak(dms or act)
        if s[0] >= 2:
            cs.append(R.big("Longest messaging streak" if dms else "Longest streak", R.plural(s[0], "day"),
                            f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
        if ctx.get("all_time"):
            y = R.years_card(dms or act, {})
            if y:
                cs.append(y)
        for name, text in R.time_personality(dms or act, "messaging" if dms else "activity"):
            cs.append(R.line(name, text))
    if sent and len(dms) >= 20:
        share = len(sent) / len(dms)
        if share >= 0.6:
            cs.append(R.line("Conversation starter", f"you sent {share:.0%} of the messages in your chats."))
        elif share <= 0.35:
            cs.append(R.line("Great listener", f"you sent only {share:.0%} of the messages in your chats."))
    return cs
