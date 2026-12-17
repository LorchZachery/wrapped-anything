"""Letterboxd: the export zip (Settings > Data > Export your data): diary.csv, else watched.csv; ratings.csv."""
import recap as R
from wrappedkit import clean, dict_rows, event, parse_loose_date, to_float

ID = "letterboxd"
LABEL = "Letterboxd"
COLORS = ("#00e054", "#14181c")


def detect(src):
    out = []
    for f in src.find(r"(^|/)(diary|watched)\.csv$"):
        head = src.head(f, 400).decode("utf-8", "ignore")
        if "Letterboxd URI" in head:
            out.append(f)
    return out


def parse(src, files, ctx):
    diary = [f for f in files if f.endswith("diary.csv")]
    use = diary or files
    events = []
    for f in use:
        _, rows = dict_rows(src.read_csv(f))
        for r in rows:
            at, _ = parse_loose_date(r.get("Watched Date") or r.get("Date"))
            if not at:
                continue
            rating = to_float(r.get("Rating"))
            events.append(event(ID, "watch", at, clean(r.get("Name")), clean(r.get("Year")), None,
                                extra={"rating": rating, "rewatch": clean(r.get("Rewatch")).lower() == "yes"},
                                date_only=True))
    notes = [] if diary else ["No diary.csv, so dates are when you marked films watched, not when you saw them."]
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    rew = sum(1 for e in ev if e["extra"].get("rewatch"))
    cs = [R.big("Films logged", R.n(len(ev)), f"{R.plural(rew, 'rewatch', 'rewatches')}" if rew else "", "🎬")]
    rated = [e for e in ev if e["extra"].get("rating")]
    if rated:
        avg = sum(e["extra"]["rating"] for e in rated) / len(rated)
        cs.append(R.big("Average rating", f"{avg:.1f} ★", f"over {R.plural(len(rated), 'rated film')}"))
        best, seen = [], set()
        for e in sorted(rated, key=lambda e: (-e["extra"]["rating"], e["at"])):
            if (e["title"], e["group"]) not in seen:
                seen.add((e["title"], e["group"]))
                best.append(e)
        cs.append(R.top("Highest rated", [(f"{e['title']} ({e['group']})", f"{e['extra']['rating']:g} ★") for e in best[:5]]))
    decades = R.counter(ev, lambda e: (e["group"][:3] + "0s") if e["group"][:4].isdigit() else "")
    if decades:
        cs.append(R.top("Decades", [(k, R.plural(v, "film"), v / len(ev)) for k, v in decades.most_common(5)]))
    cs.append(R.heat("When you watch", ev))
    cs.append(R.bars("Films by month", R.MONTHS, R.by_month(ev)))
    d, v = R.biggest_day(ev)
    if d and v >= 2:
        cs.append(R.big("Biggest day", R.day_text(d), R.plural(v, "film")))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    for name, text in R.time_personality(ev, "watching"):
        cs.append(R.line(name, text))
    return cs
