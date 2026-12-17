"""Amazon orders: Account > Privacy > Request your data ("Your Orders"). Newer downloads (2025 on) hold
Your Amazon Orders/Order History.csv (Total Amount, Original Quantity, Department); older ones
Retail.OrderHistory.1/Retail.OrderHistory.1.csv (Total Owed, Quantity). One row per item shipped.
The old "Order History Reports" CSV (Order Date, Title, Item Total) is read too.

Only dates, product names, quantities and amounts are used. Addresses, payment methods and tracking
numbers in the same file are never read into the recap.
"""
import collections
import re

import recap as R
from wrappedkit import clean, dict_rows, event, parse_iso, parse_loose_date, to_float

ID = "amazon"
LABEL = "Amazon"
COLORS = ("#ff9900", "#131921")
SKIP_STATUS = re.compile(r"cancel", re.I)


def detect(src):
    return src.find(r"(^|/)(Retail\.OrderHistory\.\d+|Your Amazon Orders/Order History)\.csv$") or [
        f for f in src.find(r"\.csv$") if _old_report(src, f)]


def _old_report(src, f):
    head = src.head(f, 2048).decode("utf-8", "replace")
    return "Order Date" in head and "Item Total" in head and "Title" in head


def _money(v):
    if v is None:
        return None
    s = re.sub(r"[^\d.,\-]", "", str(v))
    return to_float(s) if s else None


def parse(src, files, ctx):
    events, notes = [], []
    cancelled = no_price = 0
    for f in files:
        head, rows = dict_rows(src.read_csv(f))
        new = "Total Owed" in head or "Total Amount" in head or ("Order ID" in head and "Product Name" in head)
        for r in rows:
            status = clean(r.get("Order Status")) + " " + clean(r.get("Shipment Status"))
            if SKIP_STATUS.search(status):
                cancelled += 1
                continue
            if new:
                at = parse_iso(r.get("Order Date"))
                if not at:
                    at, _ = parse_loose_date(r.get("Order Date"), ctx.get("date_order"))
                title = clean(r.get("Product Name"))
                amt = _money(r.get("Total Owed") if r.get("Total Owed") not in (None, "") else r.get("Total Amount"))
                cur = clean(r.get("Currency")).upper() or "USD"
                qty = to_float(r.get("Quantity") or r.get("Original Quantity")) or 1
                date_only = False
            else:
                at, _ = parse_loose_date(r.get("Order Date"), ctx.get("date_order") or "mdy")
                title = clean(r.get("Title"))
                amt = _money(r.get("Item Total"))
                cur = "USD"
                qty = to_float(r.get("Quantity")) or 1
                date_only = True
            if not at:
                continue
            if amt is None:
                no_price += 1
            oid = clean(r.get("Order ID"))
            events.append(event(ID, "item", at, title, "", amount={"spent": amt or 0.0}, count=max(1, int(qty)),
                                extra={"order": oid, "currency": cur, "qty": max(1, int(qty)),
                                       "category": clean(r.get("Category") or r.get("Department"))},
                                date_only=date_only))
    if cancelled:
        notes.append(f"Left out {R.plural(cancelled, 'cancelled item')}.")
    if no_price:
        notes.append(f"{R.plural(no_price, 'item')} had no price in the file (shown as 'Not Available'); they count as items but add nothing to spending.")
    if events:
        notes.append("Spending is what each order line cost when bought (with tax). Returns and refunds are not "
                     "subtracted, and Kindle, app and other digital orders are in a separate file that isn't counted.")
    if any(e["date_only"] for e in events):
        notes.append("This order report has dates but no times, so there is no time-of-day card.")
    return {"events": events, "notes": notes, "facts": {}}


def cards(ev, ctx, parsed):
    cs = []
    cur, main, others = R.main_currency(ev)
    orders = {e["extra"]["order"] or f"{e['at'].date()}-{i}" for i, e in enumerate(ev)}
    items = R.total(ev)
    spent = sum(e["amount"].get("spent", 0) for e in main)
    cs.append(R.big("Orders", R.n(len(orders)), f"{R.plural(items, 'item')}", "📦"))
    if spent:
        main_orders = {e["extra"]["order"] or f"{e['at'].date()}-{i}" for i, e in enumerate(main)}
        extra = []
        for oc in others:
            amt = sum(e["amount"].get("spent", 0) for e in ev if e["extra"].get("currency") == oc)
            if amt:
                extra.append(R.money(amt, oc))
        note = f" · plus {' and '.join(extra)}" if extra else ""
        cs.append(R.big("You spent", R.money(spent, cur), f"about {R.money(spent / max(1, len(main_orders)), cur)} per order" + note, "💳"))
    # most reordered: product names in the most different orders
    per = collections.defaultdict(set)
    for e in ev:
        if e["title"]:
            per[e["title"]].add(e["extra"]["order"] or e["at"].date())
    again = sorted(((k, len(v)) for k, v in per.items() if len(v) >= 2), key=lambda kv: (-kv[1], kv[0]))[:5]
    if again:
        cs.append(R.top("Bought again and again", [(R.short_title(k), R.plural(v, "order"), None) for k, v in again]))
    best = {}
    unit = lambda e: e["amount"].get("spent", 0) / e["extra"].get("qty", 1)
    for e in main:
        if unit(e) and (e["title"] not in best or unit(e) > unit(best[e["title"]])):
            best[e["title"]] = e
    pricey = sorted(best.values(), key=lambda e: -unit(e))[:5]
    if pricey:
        cs.append(R.top("Biggest buys", [(R.short_title(e["title"]) or "(no name)",
                                           R.money(e["amount"]["spent"] / e["extra"].get("qty", 1), cur), None) for e in pricey]))
    cat = collections.Counter()
    for e in ev:
        if e["extra"].get("category"):
            cat[e["extra"]["category"]] += e["count"]
    if len(cat) >= 2:
        tot = sum(cat.values())
        cs.append(R.top("Top categories", [(k, R.plural(v, "item"), v / tot) for k, v in cat.most_common(5)]))
    first = {}
    for e in ev:
        k = e["extra"]["order"] or (e["at"].date(), e["title"])
        if k not in first:
            first[k] = e
    ords = list(first.values())
    if spent:
        w = lambda e: e["amount"].get("spent", 0) if (e["extra"].get("currency") or "") == cur else 0
        vals = R.by_month(main, w)
        cs.append(R.bars("Spending by month", R.MONTHS, vals, [R.money(v, cur) if v else "" for v in vals]))
    else:
        cs.append(R.bars("Orders by month", R.MONTHS, R.by_month(ords)))
    cs.append(R.heat("When you shop", ords))
    d, v = R.biggest_day(ords)
    if d and v >= 2 and not R.tie_text(ords, v):
        cs.append(R.big("Busiest shopping day", R.day_text(d), R.plural(v, "order") + R.tie_text(ords, v)))
    if ctx.get("all_time"):
        y = R.years_card(ords, {})
        if y:
            y["label"] = "Orders by year"
            cs.append(y)
    if len(ords) >= 20:
        for name, text in R.time_personality(ords, "shopping"):
            cs.append(R.line(name, text))
    return cs
