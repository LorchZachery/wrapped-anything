"""Tinder: data.json (or tinder.json) from account.gotinder.com/data.

'Usage' holds daily totals: app_opens, swipes_likes, swipes_passes, superlikes, matches, messages_sent,
messages_received. 'Messages' holds your sent messages per match with a sent_date. Message text is never
printed or stored by this script.
"""
import recap as R
from wrappedkit import dct, event, lst, parse_loose_date, txt

ID = "tinder"
LABEL = "Tinder"
COLORS = ("#fd267a", "#1a0b12")
PEOPLE = True

USAGE = {"app_opens": "app_open", "swipes_likes": "swipe_right", "swipes_passes": "swipe_left",
         "superlikes": "superlike", "matches": "match", "messages_sent": "message_sent",
         "messages_received": "message_received"}


def detect(src):
    out = []
    for f in src.find(r"\.json$"):
        if src.sizes.get(f, 0) < 20:
            continue
        head = src.head(f, 6000).decode("utf-8", "ignore")
        if '"Usage"' in head and ("swipes_likes" in head or "app_opens" in head) or \
                ('"Usage"' in head and '"Messages"' in head and '"User"' in head):
            out.append(f)
        elif f.lower().endswith(("data.json", "tinder.json")) and '"swipes_likes"' in src.read_text(f):
            out.append(f)
    return out


def parse(src, files, ctx):
    events, notes, facts = [], [], {"conversations": 0, "matches_listed": 0}
    for f in files:
        data = src.read_json(f)
        if not isinstance(data, dict):
            continue
        usage = dct(data.get("Usage"))
        for key, kind in USAGE.items():
            daily = dct(usage.get(key))
            for day, v in daily.items():
                at, _ = parse_loose_date(day)
                if isinstance(v, bool) or not isinstance(v, (int, float, str)):
                    continue
                try:
                    v = int(float(v))
                except (TypeError, ValueError, OverflowError):
                    continue
                if at and 0 < v < 1_000_000:
                    events.append(event(ID, kind, at, count=v, date_only=True))
        for m in lst(data.get("Messages")):
            if not isinstance(m, dict):
                continue
            facts["matches_listed"] += 1
            msgs = lst(m.get("messages"))
            if msgs:
                facts["conversations"] += 1
            for msg in msgs:
                if not isinstance(msg, dict):
                    continue
                at, _ = parse_loose_date(txt(msg.get("sent_date")))
                if at:
                    events.append(event(ID, "sent_timed", at, "", txt(m.get("match_id")), count=1,
                                        extra={"chars": len(txt(msg.get("message")))}))
        purch = dct(data.get("Purchases"))
        subs = lst(purch.get("subscription"))
        if isinstance(subs, list) and subs:
            facts["subscriptions"] = len(subs)
    if not any(e["kind"] == "swipe_right" for e in events):
        notes.append("No swipe totals in this file. Tinder sometimes leaves Usage empty for old or deleted accounts.")
    if any(e["kind"] == "sent_timed" for e in events) and any(e.get("date_only") for e in events):
        notes.append("Swipe, match and message totals come from Tinder's daily Usage counts, which have no times. "
                     "The time-of-day cards use the timestamps on the messages you sent.")
    return {"events": events, "notes": notes, "facts": facts}


def _sum(ev, kind):
    return sum(e["count"] for e in ev if e["kind"] == kind)


def cards(ev, ctx, parsed):
    right, left, sup = _sum(ev, "swipe_right"), _sum(ev, "swipe_left"), _sum(ev, "superlike")
    matches, opens = _sum(ev, "match"), _sum(ev, "app_open")
    sent, recv = _sum(ev, "message_sent"), _sum(ev, "message_received")
    swipes = right + left
    cs = []
    if opens:
        cs.append(R.big("You opened Tinder", R.plural(opens, "time"),
                        f"about {opens / max(1, len(R.days([e for e in ev if e['kind'] == 'app_open']))):.1f} times on days you used it", "📱"))
    if swipes:
        cs.append(R.big("Swipes", R.n(swipes), f"{R.n(right)} right · {R.n(left)} left" + (f" · {R.n(sup)} super likes" if sup else ""), "👆"))
        rate = R.pct(right, swipes)
        cs.append(R.big("Right-swipe rate", f"{rate:.0f}%", "of profiles got a right swipe from you"))
    if matches:
        cs.append(R.big("Matches", R.n(matches), f"{R.pct(matches, right):.1f}% of your right swipes matched" if right else "", "💘"))
    if sent or recv:
        cs.append(R.big("Messages", R.n(sent + recv), f"{R.n(sent)} sent · {R.n(recv)} received", "💬"))
    conv, listed = parsed["facts"].get("conversations", 0), parsed["facts"].get("matches_listed", 0)
    if listed and not ctx.get("period_filtered"):
        cs.append(R.big("Matches you messaged", f"{R.pct(conv, listed):.0f}%", f"{R.n(conv)} of {R.n(listed)} matches got a message from you"))
    d, v = R.biggest_day([e for e in ev if e["kind"] == "match"])
    if d and v >= 2:
        cs.append(R.big("Best day", R.day_text(d), R.plural(v, "match", "matches"), "🎉"))
    d, v = R.biggest_day([e for e in ev if e["kind"] in ("swipe_right", "swipe_left")])
    if d:
        cs.append(R.big("Busiest swiping day", R.day_text(d), R.plural(v, "swipe")))
    sw = [e for e in ev if e["kind"] in ("swipe_right", "swipe_left")]
    if sw:
        cs.append(R.bars("Swipes by month", R.MONTHS, R.by_month(sw)))
    if ctx.get("all_time") and sw:
        y = R.years_card(sw, {})
        if y:
            y["label"] = "Swipes by year"
            cs.append(y)
    timed = [e for e in ev if e["kind"] == "sent_timed"]
    if len(timed) >= 10:
        cs.append(R.heat("When you message", timed))
        for name, text in R.time_personality(timed, "messaging"):
            cs.append(R.line(name, text))
    if swipes >= 50:
        rate = R.pct(right, swipes)
        if rate < 20:
            cs.append(R.line("Picky", f"you swiped right on only {rate:.0f}% of profiles."))
        elif rate > 70:
            cs.append(R.line("Optimist", f"you swiped right on {rate:.0f}% of profiles."))
    if right >= 50 and matches:
        cs.append(R.line("Odds", f"one match for every {right / matches:.0f} right swipes."))
    return cs
