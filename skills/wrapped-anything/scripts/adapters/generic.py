"""Any app's export: the 'Wrapped for anything' fallback for apps with no adapter of their own.

Reads CSV/TSV, JSON (a list of records anywhere inside, nested fields flattened to 'a.b'), JSON Lines and
JavaScript-wrapped JSON. Files with the same columns are read as one table (a folder of daily chat files,
one-session-per-file fitness exports), and the table with the most dated rows is used; --file picks another.
Columns are guessed (date, name, group, person, duration, amount) and can be set with --date-col,
--title-col, --group-col, --duration-col and --amount-col. detect.py prints the guessed mapping so the user
can confirm it before the recap is made. Message text is never used as a name.
"""
import json
import os
import re
import statistics

import recap as R
from wrappedkit import WrappedError, clean, dict_rows, event, guess_dmy, parse_duration, parse_epoch, parse_loose_date, to_float

ID = "generic"
LABEL = "Your data"
COLORS = ("#7c5cff", "#120d26")
PEOPLE = True  # only groups taken from a person column are hidden by --hide-names

DATE_HINT = re.compile(r"date|time|when|timestamp|created|played|watched|started|start|day|^ts$|endtime", re.I)
END_HINT = re.compile(r"(^|[._ ])(end|stop|finish|ended|stopped|finished)", re.I)
TITLE_HINT = re.compile(r"title|name|track|song|item|book|film|movie|episode|description|product|subject|game|course|lesson", re.I)
GROUP_HINT = re.compile(r"artist|author|channel|show|category|type|group|genre|series|brand|store|merchant|sport|place|"
                        r"activity|device|language|playlist|folder|board|label|kind", re.I)
PERSON_HINT = re.compile(r"(^|[._ ])(sender(_?name)?|from|participants?|real_?name|display_?name|user_?name|username|user|"
                         r"friends?|contacts?|match(_?name)?|recipients?|to|with|person|people|members?)$", re.I)
DUR_HINT = re.compile(r"duration|length|elapsed|minutes|seconds|ms_?played|time spent|runtime|milliseconds|reading_?time", re.I)
PRIVATE = re.compile(r"payment|card|address|\bip\b|ip address|e-?mail|phone|tracking|account (number|id)|iban|"
                     r"routing|ssn|password|serial|gift (message|recipient|sender)|billing|shipping address|lat(itude)?$|"
                     r"lng|lon(gitude)?$|coordinates|token|secret|cookie|session_?id|device_?id|user_?agent", re.I)
MESSAGE = re.compile(r"(^|[._ ])(text|message|messages|body|content|msg|caption|comment|comments|note|notes|reply|"
                     r"transcript|query|search)s?$", re.I)
IDLIKE = re.compile(r"(^|[._ ])(id|uuid|guid|asin|isbn|key|hash|url|uri|link|path|href|src|file|filename|ts)$", re.I)
AMT_HINT = re.compile(r"amount|total|price|cost|distance|pages|steps|calories|quantity|qty|value|score|xp|points|count|flips", re.I)
EPOCH = re.compile(r"\s*\d{10}(\d{3})?(\.\d+)?\s*")
MAX_ROWS = 2_000_000


def detect(src):
    return src.find(r"\.(csv|tsv|json|jsonl|ndjson|js)$")


def _flat(d, pre="", depth=0, out=None):
    out = {} if out is None else out
    for k, v in d.items():
        key = f"{pre}{k}"
        if isinstance(v, dict) and depth < 3:
            _flat(v, key + ".", depth + 1, out)
        elif isinstance(v, list):
            if v and all(isinstance(x, (str, int, float)) for x in v[:20]) and len(v) <= 20:
                out[key] = ", ".join(str(x) for x in v)
        elif v is not None and not isinstance(v, bool):
            out[key] = v
    return out


def _lists(o, depth=0):
    """Every list of objects inside a JSON value (records can sit a few levels down)."""
    if depth > 6:
        return
    if isinstance(o, list):
        dicts = [x for x in o[:50] if isinstance(x, dict)]
        if dicts and len(dicts) >= len(o[:50]) * 0.8:
            yield o
            for x in o[:3]:
                yield from _lists(x, depth + 1)
        else:
            for x in o[:200]:
                yield from _lists(x, depth + 1)
    elif isinstance(o, dict):
        for v in o.values():
            yield from _lists(v, depth + 1)


def _json_value(src, f):
    if f.lower().endswith((".jsonl", ".ndjson")):
        out = []
        for line in src.read_text(f).splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return out
    return src.read_json(f)


def _table(src, f):
    """One file -> (columns, rows of strings)."""
    if f.lower().endswith((".json", ".jsonl", ".ndjson", ".js")):
        d = _json_value(src, f)
        lists = [lst for lst in _lists(d) if len(lst) > 1]
        if lists:
            # the biggest list of records; ties go to the one whose records carry the most fields
            best = max(lists, key=lambda lst: (len(lst), len(lst[0]) if isinstance(lst[0], dict) else 0))
            rows = [_flat(r) for r in best[:MAX_ROWS] if isinstance(r, dict)]
        elif isinstance(d, dict):
            rows = [_flat(d)]  # one record per file (for example one workout per file)
        elif isinstance(d, list) and d and isinstance(d[0], dict):
            rows = [_flat(d[0])]
        else:
            return [], []
        head = []
        for r in rows[:300]:
            for k in r:
                if k not in head:
                    head.append(k)
        return head, [{k: ("" if r.get(k) is None else str(r.get(k))) for k in head} for r in rows]
    return dict_rows(src.read_csv(f))


def _when(v, order=None, tz=None):
    v = v or ""
    if EPOCH.fullmatch(v):
        return parse_epoch(v)
    return parse_loose_date(v, order, assume=tz)[0] if tz else parse_loose_date(v, order)[0]


def _date_score(vals):
    return sum(1 for v in vals if _when(v)) / len(vals) if vals else 0


def _dur(v):
    v = (v or "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*s", v)  # "1234.5s" (Google's style)
    return float(m.group(1)) if m else parse_duration(v)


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
            ds = _date_score(vals)
            if ds < 0.6:
                continue
            s = ds + (0.3 if hint.search(h) else 0) - (0.4 if END_HINT.search(h) else 0)
        elif want in ("text", "group", "person"):
            if MESSAGE.search(h) or IDLIKE.search(h):
                continue  # never message text, never an id or a link
            numeric = sum(1 for v in vals if to_float(v) is not None) / len(vals)
            distinct = len(set(vals)) / len(vals)
            longest = statistics.median(len(v) for v in vals)
            durs = sum(1 for v in vals[:50] if _dur(v) is not None) / len(vals[:50])
            if numeric > 0.5 or durs > 0.8 or longest > 80 or _date_score(vals[:30]) > 0.5:
                continue
            if want == "text":
                if distinct < 0.02:
                    continue
                s = (1 if hint.search(h) else 0) + min(distinct, 1) * 0.5
            else:
                if distinct > 0.6 or len(set(vals)) < 2 or not hint.search(h):
                    continue
                s = 1 + (1 - distinct) + (0.5 if want == "person" and re.search(r"name", h, re.I) else 0)
        else:  # duration or number
            nums = sum(1 for v in vals if (_dur(v) if want == "duration" else to_float(v)) is not None) / len(vals)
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


def _tables(src, files, ctx):
    """Read every file and join files that share columns. Returns [{files, head, rows}] and notes."""
    pick = ctx.get("file")
    if pick:
        rx = re.compile(pick, re.I) if any(c in pick for c in "*?[(|\\^$") else None
        files = [f for f in files if (rx.search(f) if rx else pick.lower() in f.lower())]
        if not files:
            raise WrappedError(f"No file matches --file '{pick}'.")
    tables, notes = [], []
    for f in files:
        try:
            head, rows = _table(src, f)
        except WrappedError as e:
            notes.append(str(e))
            continue
        if not rows:
            continue
        hs = set(head)
        for t in tables:
            if len(hs & t["keys"]) >= 0.6 * len(hs | t["keys"]):
                t["files"].append(f)
                t["rows"].extend(rows)
                t["keys"] |= hs
                t["head"] += [h for h in head if h not in t["head"]]
                break
        else:
            tables.append({"files": [f], "head": list(head), "keys": set(hs), "rows": list(rows)})
    return tables, notes


def _mapping(t, ctx):
    head, rows = t["head"], t["rows"]
    sample = rows[:: max(1, len(rows) // 2000)][:2000]  # spread over the whole table, not just the first file
    dc = _col(head, ctx.get("date_col"), "--date-col") or _pick(head, sample, DATE_HINT, "date", set())
    if not dc:
        return None
    ec = None
    if not ctx.get("duration_col"):
        ends = [h for h in head if h != dc and END_HINT.search(h) and _date_score([r.get(h, "") for r in sample[:100] if r.get(h)]) > 0.6]
        ec = ends[0] if ends else None
    uc = _col(head, ctx.get("duration_col"), "--duration-col") or _pick(head, sample, DUR_HINT, "duration", {dc, ec})
    gc = _col(head, ctx.get("group_col"), "--group-col")
    person = False
    if not gc:
        gc = _pick(head, sample, PERSON_HINT, "person", {dc, ec, uc})
        person = bool(gc)  # who a chat or log is with beats a category
    people_cols = {h for h in head if PERSON_HINT.search(h)}
    tc = _col(head, ctx.get("title_col"), "--title-col") or _pick(head, sample, TITLE_HINT, "text", {dc, ec, uc, gc} | people_cols)
    if not gc:
        gc = _pick(head, sample, GROUP_HINT, "group", {dc, ec, tc, uc})
    ac = _col(head, ctx.get("amount_col"), "--amount-col") or _pick(head, sample, AMT_HINT, "number", {dc, ec, tc, gc, uc})
    unit = 1.0
    if uc:
        if re.search(r"(^|[^a-z])ms|milli", uc, re.I):
            unit = 0.001
        elif re.search(r"minute|mins", uc, re.I):
            unit = 60.0
        else:
            vals = [_dur(r.get(uc)) for r in sample if r.get(uc)]
            vals = [v for v in vals if v is not None]
            if vals and statistics.median(vals) > 50000 and not any(":" in (r.get(uc) or "") for r in sample[:50]):
                unit = 0.001  # a median of 14 hours per entry is really milliseconds
    if uc:
        ec = None
    dated = sum(1 for r in sample if _when(r.get(dc)))
    return {"date": dc, "end": ec, "title": tc, "group": gc, "person": person, "duration": uc, "unit": unit, "amount": ac,
            "score": dated / max(1, len(sample)) * len(rows)}


def plan(src, files, ctx):
    """The guessed mapping for each table, best first (used by detect.py to show the user before a recap)."""
    tables, notes = _tables(src, files, ctx)
    out = []
    for t in tables:
        m = _mapping(t, ctx)
        if not m:
            continue
        ats = sorted(a for a in (_when(r.get(m["date"])) for r in t["rows"][:200000]) if a)
        out.append(dict(m, files=t["files"], rows=len(t["rows"]), columns=t["head"],
                        first=ats[0].date().isoformat() if ats else None, last=ats[-1].date().isoformat() if ats else None))
    out.sort(key=lambda m: -m["score"])
    return out, notes


def parse(src, files, ctx):
    tables, notes = _tables(src, files, ctx)
    maps = [(t, _mapping(t, ctx)) for t in tables]
    skipped = [t for t, m in maps if not m]
    maps = sorted(((t, m) for t, m in maps if m), key=lambda x: -x[1]["score"])
    if not maps:
        hint = " Name the date column with --date-col." if tables else ""
        raise WrappedError("No file with a date on each row was found." + hint)
    t, m = maps[0]
    others = [x for x in maps[1:] if x[1]["score"] >= 10]
    if others:
        notes.append(f"Used {_files_text(t['files'])} ({R.plural(len(t['rows']), 'row')}). Also found " +
                     "; ".join(f"{_files_text(o['files'])} ({R.plural(len(o['rows']), 'row')})" for o, _ in others[:4]) +
                     ". Pick one with --file.")
    if skipped and not others and len(tables) > 1:
        notes.append(f"{R.plural(len(skipped), 'other file')} had no dates and were not used.")
    rows = t["rows"]
    dc, ec, tc, gc, uc, ac = m["date"], m["end"], m["title"], m["group"], m["duration"], m["amount"]
    order = ctx.get("date_order") or guess_dmy([r.get(dc, "") for r in rows[:2000]])
    events, bad = [], 0
    for r in rows:
        v = r.get(dc, "")
        at = _when(v, order, ctx["tz"])  # a personal log is in local time
        if not at:
            bad += 1
            continue
        date_only = not re.search(r"\d:\d{2}", v) and not EPOCH.fullmatch(v)
        secs = None
        if uc:
            secs = _dur(r.get(uc))
            if secs is not None and not (":" in str(r.get(uc)) or str(r.get(uc)).strip().endswith("s")):
                secs *= m["unit"]
        elif ec:
            end = _when(r.get(ec, ""), order, ctx["tz"])
            if end and 0 < (end - at).total_seconds() < 86400:
                secs = (end - at).total_seconds()
        amount = {}
        if ac and to_float(r.get(ac)) is not None:
            amount["amount"] = to_float(r.get(ac)) / (ctx.get("amount_divide") or 1)
        events.append(event(ID, "item", at, r.get(tc, "") if tc else "", r.get(gc, "") if gc else "", secs, amount,
                            extra={"person": True} if m["person"] else None, date_only=date_only))
    used = {"file": t["files"][0], "files": len(t["files"]), "date": dc, "end": ec, "title": tc, "group": gc,
            "person": m["person"], "duration": uc, "amount": ac, "rows": len(rows)}
    notes.append(f"{_files_text(t['files'])}: dates from '{dc}'" + (f", names from '{tc}'" if tc else "") +
                 (f", {'people' if m['person'] else 'groups'} from '{gc}'" if gc else "") +
                 (f", time from '{uc}'" + (" (milliseconds)" if m["unit"] == 0.001 else "") if uc else "") +
                 (f", time from '{dc}' to '{ec}'" if ec and not uc else "") +
                 (f", amounts from '{ac}'" if ac else "") + ". Change with --date-col/--title-col/--group-col/"
                 "--duration-col/--amount-col.")
    if bad:
        notes.append(f"{bad:,} rows had no readable date and were skipped.")
    return {"events": events, "notes": notes, "facts": {"columns": [used]}}


def _files_text(files):
    if len(files) == 1:
        return os.path.basename(files[0])
    d = os.path.dirname(files[0])
    return f"{len(files)} files" + (f" in {d}" if d and all(os.path.dirname(f) == d for f in files) else "")


def cards(ev, ctx, parsed):
    cols = parsed["facts"].get("columns") or [{}]
    c = cols[0]
    tname = _label(c.get("title")) or "item"
    gname = "people" if c.get("person") else (_label(c.get("group")) or "group")
    unit = clean(ctx.get("unit") or "").lower()
    units = (unit[:-1] + "ies" if unit.endswith("y") and unit[-2:-1] not in "aeiou" else unit + ("es" if unit.endswith(("s", "sh", "ch", "x")) else "s")) if unit else ""
    theme = {"verb": "logged", "unit": unit or "entry", "units": units or "entries",
             "activity": f"on {units}" if units else "logging entries",
             "noun": f"{unit} activity" if unit else "entry activity",
             "group_label": f"Top {gname}", "title_label": f"Top {tname}", "verb_base": "log things",
             "unique_label": f"Different {gname}", "no_groups": not c.get("group"), "no_titles": not c.get("title"),
             "emoji": "✨"}
    if units:
        theme.update(verb="had", verb_base="are active")
    cs = R.generic_cards(ev, theme)
    amt = R.total(ev, "amount")
    if c.get("amount") and amt:
        label = clean(ctx.get("amount_label") or "")
        cs.insert(1, R.big(f"Total {_label(c['amount'])}", R.n(amt) + (f" {label}" if label else ""), ""))
    if ctx.get("all_time"):
        y = R.years_card(ev, theme)
        if y:
            cs.append(y)
    return cs


def _label(col):
    """'user_profile.real_name' -> 'real name' for card titles."""
    if not col:
        return ""
    last = re.sub(r"([a-z])([A-Z])", r"\1 \2", col.split(".")[-1])
    return re.sub(r"[_.]+", " ", last).strip().lower()
