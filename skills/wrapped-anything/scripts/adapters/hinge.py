"""Hinge: matches.json from Settings > Download My Data (arrives in 24-48 hours).

Each entry is one person. Keys that may appear: 'like' (you liked them, maybe with a comment), 'match',
'chats' (messages you sent), 'block' (unmatched or removed), 'we_met'. Timestamps look like
'2025-04-23 14:53:01' (UTC). Message text is never printed.
"""
import recap as R
from wrappedkit import dct, event, lst, parse_iso, parse_loose_date, txt

ID = "hinge"
LABEL = "Hinge"
COLORS = ("#f4f0e8", "#000000")
PEOPLE = True


def detect(src):
    out = []
    for f in src.find(r"(^|/)matches\.json$"):
        head = src.head(f, 4000).decode("utf-8", "ignore")
        if head.lstrip().startswith("[") and any(k in head for k in ('"match"', '"like"', '"chats"', '"block"', '"we_met"')):
            out.append(f)
        elif head.strip() == "[]":
            out.append(f)
    return out


def _ts(x):
    if not isinstance(x, dict):
        return None
    t = parse_iso(txt(x.get("timestamp")))
    if not t:
        t, _ = parse_loose_date(txt(x.get("timestamp")))
    return t


def parse(src, files, ctx):
    events, facts = [], {"people": 0}
    for f in files:
        data = src.read_json(f)
        if not isinstance(data, list):
            continue
        for i, p in enumerate(data):
            if not isinstance(p, dict):
                continue
            facts["people"] += 1
            pid = f"person {i + 1}"
            likes = lst(p.get("like"))
            matches = lst(p.get("match"))
            chats = lst(p.get("chats"))
            blocks = lst(p.get("block"))
            met = lst(p.get("we_met"))
            for lk in likes:
                at = _ts(lk)
                inner = lst(dct(lk).get("like"))
                comment = any(dct(c).get("comment") for c in inner)
                if at:
                    events.append(event(ID, "like_sent", at, "", pid, extra={"comment": bool(comment)}))
            for m in matches:
                at = _ts(m)
                if at:
                    events.append(event(ID, "match", at, "", pid, extra={"they_liked_first": not likes}))
            first = None
            for c in chats:
                at = _ts(c)
                if at:
                    events.append(event(ID, "message_sent", at, "", pid,
                                        extra={"words": len(txt(dct(c).get("body")).split())}))
                    first = at if first is None or at < first else first
            if matches and first:
                mt = min((t for t in (_ts(m) for m in matches) if t), default=None)
                if mt:
                    events.append(event(ID, "reply_gap", first, "", pid, seconds=max(0.0, (first - mt).total_seconds())))
            for b in blocks:
                at = _ts(b)
                if at:
                    kind = "unmatch" if matches else "removed_like"
                    events.append(event(ID, kind, at, "", pid))
            for w in met:
                at = _ts(w)
                if at:
                    yes = str(dct(w).get("did_meet_subject", "")).lower() in ("yes", "true", "1")
                    events.append(event(ID, "we_met", at, "", pid, extra={"met": yes}))
    return {"events": events, "notes": ["Hinge's export lists messages you sent, not ones you received."] if events else [],
            "facts": facts}


def cards(ev, ctx, parsed):
    by = lambda k: [e for e in ev if e["kind"] == k]
    likes, matches, msgs = by("like_sent"), by("match"), by("message_sent")
    cs = []
    if likes:
        com = sum(1 for e in likes if e["extra"].get("comment"))
        cs.append(R.big("Likes sent", R.n(len(likes)), f"{R.pct(com, len(likes)):.0f}% with a comment" if com else "no comments, just likes", "❤️"))
    if matches:
        first = sum(1 for e in matches if e["extra"].get("they_liked_first"))
        cs.append(R.big("Matches", R.n(len(matches)), f"{R.n(first)} liked you first", "💘"))
        if likes:
            mine = len(matches) - first
            cs.append(R.big("Your likes that matched", f"{R.pct(mine, len(likes)):.0f}%", f"{R.n(mine)} of {R.n(len(likes))}"))
    if msgs:
        people = len({e["group"] for e in msgs})
        cs.append(R.big("Messages sent", R.n(len(msgs)), f"to {R.plural(people, 'person', 'people')}", "💬"))
        avg_words = sum(e["extra"].get("words", 0) for e in msgs) / len(msgs)
        cs.append(R.big("Average message", f"{avg_words:.0f} words", "", "✍️"))
    gaps = [e["seconds"] for e in by("reply_gap") if e["seconds"] is not None]
    if len(gaps) >= 3:
        gaps.sort()
        med = gaps[len(gaps) // 2]
        cs.append(R.big("First message after a match", R.hours_text(med), "typical wait (median)", "⏱️"))
    if matches:
        ghosted = len({e["group"] for e in matches} - {e["group"] for e in msgs})
        if ghosted:
            cs.append(R.big("Matches you never messaged", R.n(ghosted), f"{R.pct(ghosted, len(matches)):.0f}% of your matches"))
    un = by("unmatch")
    if un:
        cs.append(R.big("Unmatched", R.n(len(un)), ""))
    met = [e for e in by("we_met") if e["extra"].get("met")]
    if met:
        cs.append(R.big("We Met", R.plural(len(met), "date"), "you told Hinge you met up", "🥂"))
    act = likes + matches + msgs
    if act:
        cs.append(R.heat("When you're on Hinge", act))
        cs.append(R.bars("Likes and matches by month", R.MONTHS, R.by_month(likes + matches)))
        d, v = R.biggest_day(matches)
        if d and v >= 2:
            cs.append(R.big("Best day", R.day_text(d), R.plural(v, "match", "matches"), "🎉"))
        if ctx.get("all_time"):
            y = R.years_card(likes + matches, {})
            if y:
                y["label"] = "Likes and matches by year"
                cs.append(y)
        for name, text in R.time_personality(act, "dating-app time"):
            cs.append(R.line(name, text))
    return cs
