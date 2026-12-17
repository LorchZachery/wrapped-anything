"""Goodreads: goodreads_library_export.csv (My Books > Import and export > Export library)."""
import recap as R
from wrappedkit import clean, dict_rows, event, parse_loose_date, to_float

ID = "goodreads"
LABEL = "Goodreads"
COLORS = ("#b7ad98", "#372213")


def detect(src):
    out = []
    for f in src.find(r"\.csv$"):
        head = src.head(f, 800).decode("utf-8", "ignore")
        if "Exclusive Shelf" in head and "Book Id" in head:
            out.append(f)
    return out


def parse(src, files, ctx):
    events, notes = [], []
    no_date = 0
    for f in files:
        _, rows = dict_rows(src.read_csv(f))
        for r in rows:
            if clean(r.get("Exclusive Shelf")).lower() != "read":
                continue
            at, _ = parse_loose_date(r.get("Date Read"))
            if not at:
                no_date += 1
                at, _ = parse_loose_date(r.get("Date Added"))
                if not at:
                    continue
            pages = to_float(r.get("Number of Pages"))
            rating = to_float(r.get("My Rating")) or 0
            events.append(event(ID, "read", at, clean(r.get("Title")), clean(r.get("Author")), None,
                                {"pages": pages} if pages else {},
                                extra={"rating": rating, "year": clean(r.get("Original Publication Year") or r.get("Year Published"))},
                                date_only=True))
    if no_date:
        notes.append(f"{no_date:,} read books have no 'Date Read'; they are placed on the date you added them.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    pages = R.total(ev, "pages")
    cs = [R.big("Books read", R.n(len(ev)), f"{R.n(pages)} pages" if pages else "", "📚")]
    authors = R.counter(ev, "group")
    multi = [(k, R.plural(v, "book")) for k, v in authors.most_common(5) if v >= 2]
    if multi:
        cs.append(R.top("Most-read authors", multi))
    rated = [e for e in ev if e["extra"].get("rating")]
    if rated:
        avg = sum(e["extra"]["rating"] for e in rated) / len(rated)
        cs.append(R.big("Average rating", f"{avg:.1f} ★", f"over {R.plural(len(rated), 'rated book')}"))
        fives = [e for e in rated if e["extra"]["rating"] >= 5]
        if fives:
            cs.append(R.top("Your 5-star books", [(e["title"], e["group"]) for e in fives[:5]]))
    with_pages = [e for e in ev if e["amount"].get("pages")]
    if with_pages:
        lng = max(with_pages, key=lambda e: e["amount"]["pages"])
        cs.append(R.big("Longest book", lng["title"], f"{R.n(lng['amount']['pages'])} pages · {lng['group']}"))
        if len(with_pages) >= 3:
            sht = min(with_pages, key=lambda e: e["amount"]["pages"])
            cs.append(R.big("Shortest book", sht["title"], f"{R.n(sht['amount']['pages'])} pages · {sht['group']}"))
    cs.append(R.bars("Books by month", R.MONTHS, R.by_month(ev)))
    if ctx.get("all_time"):
        y = R.years_card(ev, {})
        if y:
            cs.append(y)
    yrs = [int(e["extra"]["year"]) for e in ev if str(e["extra"].get("year", "")).isdigit()]
    if yrs:
        old = min(yrs)
        cs.append(R.line("Time traveler" if old < 1950 else "Oldest book", f"the oldest book you read was first published in {old}."))
    return cs
