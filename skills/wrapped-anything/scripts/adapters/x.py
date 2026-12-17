"""X (Twitter): Settings > Your account > Download an archive of your data. The zip's data/ folder has
tweets.js (tweets-part1.js ... for big accounts), like.js, direct-messages.js, follower.js, account.js.
Each is JavaScript ('window.YTD.tweets.part0 = [ ... ]') around JSON; the script only reads it as text.

Uses dates, likes and retweets your posts got, hashtags and who you replied to. Post and DM text is
never shown. like.js has no dates, so liked posts are counted for the whole account.
"""
import collections
import datetime as dt
import re

import recap as R
from wrappedkit import clean, dct, event, lst, parse_iso, to_float, txt

ID = "x"
LABEL = "X"
COLORS = ("#e7e9ea", "#000000")
PEOPLE = True


def detect(src):
    return src.find(r"(^|/)data/(tweets?(-part\d+)?|like(-part\d+)?|direct-messages(-group)?(-part\d+)?|account|follower|following)\.js$")


def _items(src, f, key):
    d = src.read_json(f)
    out = []
    for it in lst(d):
        it = dct(it)
        out.append(dct(it.get(key)) if key in it else it)
    return out


def _created(s):
    s = txt(s).strip()
    if not s:
        return None
    try:
        return dt.datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y")
    except ValueError:
        return parse_iso(s)


def parse(src, files, ctx):
    events, notes, facts = [], [], {"likes_given": 0, "followers": 0, "following": 0, "me_id": "", "handle": ""}
    for f in files:
        if re.search(r"/account\.js$", f):
            for a in _items(src, f, "account"):
                facts["me_id"] = txt(a.get("accountId")) or facts["me_id"]
                facts["handle"] = clean(a.get("username")) or facts["handle"]
    me = facts["me_id"]
    for f in sorted(files):
        base = f.rsplit("/", 1)[-1]
        if re.match(r"tweets?(-part\d+)?\.js$", base):
            for t in _items(src, f, "tweet"):
                at = _created(t.get("created_at"))
                if not at:
                    continue
                text = txt(t.get("full_text") or t.get("text"))
                ents = dct(t.get("entities"))
                tags = [clean(h.get("text")) for h in lst(ents.get("hashtags")) if isinstance(h, dict) and h.get("text")]
                reply_to = clean(t.get("in_reply_to_screen_name"))
                if text.startswith("RT @"):
                    kind = "repost"
                elif t.get("in_reply_to_status_id_str") or t.get("in_reply_to_status_id"):
                    kind = "reply"
                else:
                    kind = "post"
                likes = to_float(t.get("favorite_count")) or 0
                rts = to_float(t.get("retweet_count")) or 0
                events.append(event(ID, kind, at, "", ("@" + reply_to) if reply_to and kind == "reply" else "",
                                    amount={"likes": likes if kind != "repost" else 0, "reposts": rts if kind != "repost" else 0},
                                    extra={"tags": tags, "self_reply": bool(facts["handle"]) and reply_to.lower() == facts["handle"].lower()}))
        elif re.match(r"like(-part\d+)?\.js$", base):
            facts["likes_given"] += len(_items(src, f, "like"))
        elif re.match(r"follower\.js$", base):
            facts["followers"] = len(_items(src, f, "follower"))
        elif re.match(r"following\.js$", base):
            facts["following"] = len(_items(src, f, "following"))
        elif base.startswith("direct-messages"):
            group = "group" in base
            for c in _items(src, f, "dmConversation"):
                cid = txt(c.get("conversationId"))
                msgs = [dct(dct(m).get("messageCreate")) for m in lst(c.get("messages")) if dct(m).get("messageCreate")]
                others = sorted({txt(m.get("senderId")) for m in msgs} - {me, ""})
                label = ("Group chat " if group else "Chat with ") + (others[0] if len(others) == 1 and not group else cid[-6:])
                for m in msgs:
                    at = parse_iso(m.get("createdAt"))
                    if not at:
                        continue
                    kind = "dm_sent" if me and txt(m.get("senderId")) == me else "dm_received"
                    events.append(event(ID, kind, at, "", label, extra={"sender": txt(m.get("senderId"))}))
    if any(e["kind"].startswith("dm") for e in events):
        notes.append("The archive names DM partners only by number, so chats are labeled by account id, not name.")
    if facts["likes_given"]:
        notes.append("like.js has no dates, so 'Posts you liked' covers your whole account, not just this period.")
    return {"events": events, "notes": notes, "facts": facts}


def cards(ev, ctx, parsed):
    f = parsed["facts"]
    own = [e for e in ev if e["kind"] in ("post", "reply", "repost")]
    posts = [e for e in ev if e["kind"] == "post"]
    replies = [e for e in ev if e["kind"] == "reply"]
    reposts = [e for e in ev if e["kind"] == "repost"]
    dms = [e for e in ev if e["kind"].startswith("dm")]
    cs = []
    if own:
        parts = [R.plural(len(x), w, ws) for x, w, ws in ((posts, "post", "posts"), (replies, "reply", "replies"),
                                                          (reposts, "repost", "reposts")) if x]
        cs.append(R.big("You posted", R.n(len(own)), " · ".join(parts), "✍️"))
        likes = sum(e["amount"].get("likes", 0) for e in own)
        rts = sum(e["amount"].get("reposts", 0) for e in own)
        if likes or rts:
            cs.append(R.big("Likes you got", R.n(likes), f"{R.plural(rts, 'repost')} of your posts", "❤️"))
        best = max(own, key=lambda e: (e["amount"].get("likes", 0), e["amount"].get("reposts", 0)))
        if best["amount"].get("likes", 0) >= 2:
            cs.append(R.big("Your biggest hit", R.plural(best["amount"]["likes"], "like"),
                            f"a {best['kind']} on {R.day_text(best['at'].date())}", "🚀"))
        tags = collections.Counter(t.lower() for e in posts + replies for t in e["extra"].get("tags", []))
        if tags:
            cs.append(R.top("Top hashtags", [("#" + k, R.plural(v, "time"), None) for k, v in tags.most_common(5)]))
        rep = [e for e in replies if e["group"] and not e["extra"].get("self_reply")]
        if len(R.counter(rep, "group")) >= 2:
            cs.append(R.top("Who you replied to most", R.top_items(rep, "group", 5, None, lambda v: R.plural(v, "reply", "replies"))))
    if f.get("likes_given"):
        cs.append(R.big("Posts you liked", R.n(f["likes_given"]), "all time", "👍"))
    if dms:
        sent = [e for e in dms if e["kind"] == "dm_sent"]
        cs.append(R.big("Direct messages", R.n(len(dms)),
                        f"{R.n(len(sent))} sent · {R.n(len(dms) - len(sent))} received" if f.get("me_id") else "", "✉️"))
    act = own or dms
    if act:
        cs.append(R.heat("When you post" if own else "When you message", act))
        cs.append(R.bars("Posts by month" if own else "Messages by month", R.MONTHS, R.by_month(act)))
        s = R.streak(act)
        if s[0] >= 2:
            cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
        if ctx.get("all_time"):
            y = R.years_card(act, {})
            if y:
                cs.append(y)
        for name, text in R.time_personality(act, "posting" if own else "messaging"):
            cs.append(R.line(name, text))
        if own and len(own) >= 20:
            share = len(replies) / len(own)
            if share >= 0.5:
                cs.append(R.line("In the replies", f"{share:.0%} of your posts were replies."))
    return cs
