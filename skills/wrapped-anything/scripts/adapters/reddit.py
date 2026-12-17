"""Reddit: reddit.com/settings/data-request. The zip holds CSVs: comments.csv
(id, permalink, date, ip, subreddit, gildings, link, parent, body, media), posts.csv
(id, permalink, date, ip, subreddit, gildings, title, url, body), post_votes.csv / comment_votes.csv
(id, permalink, direction; no dates), subscribed_subreddits.csv and more.

Comment and post text is never shown; only dates, subreddits and word counts are used. IP addresses
in the same files are never read into the recap.
"""
import re

import recap as R
from wrappedkit import clean, dict_rows, event, parse_iso

ID = "reddit"
LABEL = "Reddit"
COLORS = ("#ff4500", "#1a1a1b")
NAMES = r"(comments|posts|post_votes|comment_votes|subscribed_subreddits|saved_posts|saved_comments|messages|chat_history)"


def detect(src):
    out = []
    for f in src.find(r"(^|/)" + NAMES + r"\.csv$"):
        head = src.head(f, 1024).decode("utf-8", "replace").split("\n", 1)[0].lower()
        if re.search(r"comment text|video id", head):  # YouTube's comments.csv in Google Takeout
            continue
        if "permalink" in head or "subreddit" in head or "direction" in head:
            out.append(f)
    return out if any(re.search(r"(^|/)(comments|posts)\.csv$", f) for f in out) else []


def _sub(v):
    s = clean(v)
    return ("r/" + s) if s and not s.lower().startswith(("r/", "u/")) else s


def parse(src, files, ctx):
    events, notes, facts = [], [], {"upvotes": 0, "downvotes": 0, "subscribed": 0}
    removed = 0
    for f in files:
        name = f.rsplit("/", 1)[-1].lower()
        head, rows = dict_rows(src.read_csv(f))
        if name in ("comments.csv", "posts.csv"):
            kind = "comment" if name == "comments.csv" else "post"
            for r in rows:
                at = parse_iso(r.get("date"))
                if not at:
                    continue
                body = r.get("body") or ""
                if body.strip() in ("[deleted]", "[removed]"):
                    removed += 1
                words = len(re.findall(r"\w+", body)) if body.strip() not in ("[deleted]", "[removed]") else 0
                events.append(event(ID, kind, at, "", _sub(r.get("subreddit")),
                                    extra={"words": words, "removed": body.strip() in ("[deleted]", "[removed]")}))
        elif name in ("post_votes.csv", "comment_votes.csv"):
            for r in rows:
                d = clean(r.get("direction")).lower()
                if d == "up":
                    facts["upvotes"] += 1
                elif d == "down":
                    facts["downvotes"] += 1
        elif name == "subscribed_subreddits.csv":
            facts["subscribed"] = sum(1 for r in rows if any(clean(v) for v in r.values()))
    if removed:
        notes.append(f"{removed:,} of your comments or posts show as [deleted] or [removed]; they count, with no words.")
    if facts["upvotes"] or facts["downvotes"]:
        notes.append("Reddit's vote files have no dates, so the vote card covers your whole account, not just this period.")
    return {"events": events, "notes": notes, "facts": facts}


def cards(ev, ctx, parsed):
    f = parsed["facts"]
    com = [e for e in ev if e["kind"] == "comment"]
    posts = [e for e in ev if e["kind"] == "post"]
    cs = []
    words = sum(e["extra"].get("words", 0) for e in com)
    if com:
        cs.append(R.big("Comments", R.n(len(com)), f"{R.n(words)} words in all" if words else "", "💬"))
    if posts:
        cs.append(R.big("Posts", R.n(len(posts)), "", "📝"))
    subs = R.counter(ev, "group")
    if subs:
        tot = sum(subs.values())
        cs.append(R.top("Your top subreddits", [(k, R.plural(v, "post or comment", "posts and comments"), v / tot)
                                                for k, v in subs.most_common(5)],
                        note=f"{R.plural(len(subs), 'subreddit')} in all" if len(subs) > 5 else ""))
    if f.get("upvotes") or f.get("downvotes"):
        up, down = f["upvotes"], f["downvotes"]
        cs.append(R.big("Votes cast", R.n(up + down), f"{R.pct(up, up + down):.0f}% upvotes · all time", "⬆️"))
    cs.append(R.heat("When you're on Reddit", ev))
    cs.append(R.bars("Activity by month", R.MONTHS, R.by_month(ev)))
    s = R.streak(ev)
    if s[0] >= 2:
        cs.append(R.big("Longest streak", R.plural(s[0], "day"), f"in a row, {R.day_text(s[1])} to {R.day_text(s[2])}", "🔥"))
    d, v = R.biggest_day(ev)
    if d and v >= 3:
        cs.append(R.big("Biggest day", R.day_text(d), R.plural(v, "post or comment", "posts and comments") + R.tie_text(ev, v)))
    kept = [e for e in com if not e["extra"].get("removed")]
    if kept and words and len(kept) >= 10:
        avg = words / len(kept)
        cs.append(R.line("Short and sweet" if avg < 25 else "Essayist", f"your comments average {avg:,.0f} words."))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "redditing"):
        cs.append(R.line(name, text))
    return cs
