"""Any CSV or JSON list with a date column: the 'Wrapped for anything' fallback.

Columns are guessed (a date/time column, a name column, an optional group, duration and amount) and can
be set with --date-col, --title-col, --group-col, --duration-col and --amount-col. Only used when no
specific app matched, or with --app generic.
"""
import json
import os
import re

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, guess_dmy, parse_duration, parse_epoch, parse_loose_date, to_float

ID = "generic"
LABEL = "Your data"
COLORS = ("#7c5cff", "#120d26")

DATE_HINT = re.compile(r"date|time|when|timestamp|created|played|watched|started|start|day|^ts$|endtime", re.I)
TITLE_HINT = re.compile(r"title|name|track|song|item|book|film|movie|episode|description|product|subject", re.I)
GROUP_HINT = re.compile(r"artist|author|channel|show|category|type|group|genre|series|brand|store|merchant|sport|place", re.I)
DUR_HINT = re.compile(r"duration|length|elapsed|minutes|seconds|ms_?played|time spent|runtime", re.I)
PRIVATE = re.compile(r"payment|card|address|\bip\b|ip address|e-?mail|phone|tracking|account (number|id)|iban|"
                     r"routing|ssn|password|serial|gift (message|recipient|sender)|billing|shipping address|lat(itude)?$|"
                     r"lng|lon(gitude)?$|coordinates", re.I)
AMT_HINT = re.compile(r"amount|total|price|cost|distance|pages|steps|calories|quantity|qty|value", re.I)


def detect(src):
    return src.find(r"\.(csv|tsv|json)$")


def _table(src, f):
    if f.lower().endswith(".json"):
        d = src.read_json(f)
        if isinstance(d, dict):
            lists = [v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
            d = max(lists, key=len) if lists else []
        if not isinstance(d, list):
            return [], []
        rows = [r for r in d if isinstance(r, dict)]
        head = []
        for r in rows[:200]:
            for k, v in r.items():
                if k not in head and not isinstance(v, (dict, list)):
                    head.append(k)
        return head, [{k: ("" if r.get(k) is None else str(r.get(k))) for k in head} for r in rows]
    return dict_rows(src.read_csv(f))


def _date_score(vals):
    ok = 0
    for v in vals:
        if parse_loose_date(v)[0] or (re.fullmatch(r"\d{10}(\d{3})?", v.strip()) and parse_epoch(v)):
            ok += 1
    return ok / len(vals) if vals else 0


def _pick(head, rows, hint, want, exclude):
    best, score = None, 0
    sample = rows[:200]
    for h in head:
        if h in exclude or PRIVATE.search(h):
            continue
        vals = [r.get(h, "") for r in sample if r.get(h, "").strip()]
        if not vals:
            continue
        if want == "date":
            s = _date_score(vals) + (0.3 if hint.search(h) else 0)
            if _date_score(vals) < 0.6:
                continue
        elif want == "text":
            numeric = sum(1 for v in vals if to_float(v) is not None) / len(vals)
            distinct = len(set(vals)) / len(vals)
            if numeric > 0.5 or distinct < 0.02:
                continue
            s = (1 if hint.search(h) else 0) + min(distinct, 1) * 0.5
        elif want == "group":
            numeric = sum(1 for v in vals if to_float(v) is not None) / len(vals)
            distinct = len(set(vals)) / len(vals)
            if numeric > 0.5 or distinct > 0.6 or not hint.search(h):
                continue
            s = 1 + (1 - distinct)
        else:  # number
            nums = sum(1 for v in vals if (parse_duration(v) if want == "duration" else to_float(v)) is not None) / len(vals)
            if nums < 0.8 or not hint.search(h):
                continue
            s = nums + 1
        if s > score:
            best, score = h, s
    return best


def _col(head, name, what):
    if not name:
        return None
    for h in head:
        if h.lower() == name.lower():
            return h
    raise WrappedError(f"No column named '{name}' for {what}. Columns are: " + ", ".join(head))


def parse(src, files, ctx):
    events, notes, used = [], [], []
    for f in files:
        try:
            head, rows = _table(src, f)
        except WrappedError as e:
            notes.append(str(e))
            continue
        if not rows:
            continue
        dc = _col(head, ctx.get("date_col"), "--date-col") or _pick(head, rows, DATE_HINT, "date", set())
        if not dc:
            notes.append(f"{f}: no date column found; skipped. Name it with --date-col.")
            continue
        tc = _col(head, ctx.get("title_col"), "--title-col") or _pick(head, rows, TITLE_HINT, "text", {dc})
        gc = _col(head, ctx.get("group_col"), "--group-col") or _pick(head, rows, GROUP_HINT, "group", {dc, tc})
        uc = _col(head, ctx.get("duration_col"), "--duration-col") or _pick(head, rows, DUR_HINT, "duration", {dc, tc, gc})
        ac = _col(head, ctx.get("amount_col"), "--amount-col") or _pick(head, rows, AMT_HINT, "number", {dc, tc, gc, uc})
        ms = bool(uc and re.search(r"ms|milli", uc, re.I))
        mins = bool(uc and re.search(r"minute|mins", uc, re.I))
        order = ctx.get("date_order") or guess_dmy([r.get(dc, "") for r in rows[:2000]])
        bad = 0
        for r in rows:
            v = r.get(dc, "")
            at = None
            if re.fullmatch(r"\s*\d{10}(\d{3})?\s*", v or ""):
                at = parse_epoch(v)
            if not at:
                at, _ = parse_loose_date(v, order, assume=ctx["tz"])  # a personal log is in local time
            if not at:
                bad += 1
                continue
            date_only = not re.search(r"\d:\d{2}", v) and not re.fullmatch(r"\s*\d{10}(\d{3})?\s*", v)
            secs = parse_duration(r.get(uc)) if uc else None
            if secs is not None and ms:
                secs /= 1000.0
            elif secs is not None and mins and ":" not in str(r.get(uc)):
                secs *= 60
            amount = {}
            if ac and to_float(r.get(ac)) is not None:
                amount["amount"] = to_float(r.get(ac))
            events.append(event(ID, "item", at, r.get(tc, "") if tc else "", r.get(gc, "") if gc else "", secs, amount,
                                date_only=date_only))
        used.append({"file": f, "date": dc, "title": tc, "group": gc, "duration": uc, "amount": ac, "rows": len(rows)})
        notes.append(f"{os.path.basename(f)}: dates from '{dc}'" + (f", names from '{tc}'" if tc else "") +
                     (f", groups from '{gc}'" if gc else "") + (f", time from '{uc}'" if uc else "") +
                     (f", amounts from '{ac}'" if ac else "") + ". Change with --date-col/--title-col/--group-col/"
                     "--duration-col/--amount-col.")
        if bad:
            notes.append(f"{os.path.basename(f)}: {bad:,} rows had no readable date and were skipped.")
    return {"events": events, "notes": notes, "facts": {"columns": used}}


def cards(ev, ctx, parsed):
    cols = parsed["facts"].get("columns") or [{}]
    c = cols[0]
    tname = (c.get("title") or "item").lower()
    gname = (c.get("group") or "group").lower()
    theme = {"verb": "logged", "unit": "entry", "units": "entries", "activity": "logging entries",
             "group_label": f"Top {gname}", "title_label": f"Top {tname}", "verb_base": "log things",
             "unique_label": f"Different {gname}", "no_groups": not c.get("group"), "no_titles": not c.get("title"),
             "emoji": "✨"}
    cs = R.generic_cards(ev, theme)
    amt = R.total(ev, "amount")
    if c.get("amount") and amt:
        cs.insert(1, R.big(f"Total {c['amount'].lower()}", R.n(amt), ""))
    if ctx.get("all_time"):
        y = R.years_card(ev, theme)
        if y:
            cs.append(y)
    return cs
