#!/usr/bin/env python3
"""Make a Wrapped-style recap from an app's data download: Netflix, YouTube, YouTube Music, Spotify, Apple Music,
Strava, Apple Health, Goodreads, Letterboxd, Tinder, Hinge, Instagram, Facebook/Messenger, TikTok, Snapchat, X,
Reddit, WhatsApp, Telegram, Discord, Amazon, Uber, or any CSV/JSON with dates.

Writes a self-contained HTML page of story cards (each can be saved as a 1080x1920 image), prints a
markdown summary (or JSON with --json), and can also write SVG or PNG cards. Runs offline, standard
library only. Nothing is uploaded.

Examples:
  python3 wrapped.py ~/Downloads/netflix-report.zip
  python3 wrapped.py ~/Downloads/takeout-2026.zip --app youtube --year 2025
  python3 wrapped.py "WhatsApp Chat with Sam.txt" --me "Alex" --hide-names
  python3 wrapped.py my-runs.csv --app generic --date-col Date --title-col Route
"""
import argparse
import datetime as dt
import os
import re
import shutil
import tempfile
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import adapters  # noqa: E402
import compare  # noqa: E402
import recap as R  # noqa: E402
import render  # noqa: E402
from wrappedkit import VERSION, Source, WrappedError, dumps, get_tz, run  # noqa: E402

KNOWN = ", ".join(a.LABEL for a in adapters.ALL)


def build_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 2)[2])
    ap.add_argument("paths", nargs="+", help="The export: a .zip, an unzipped folder, or files from it")
    ap.add_argument("--app", action="append", help="Only these apps (repeat or comma-separate): " +
                    ", ".join(sorted(adapters.BY_ID)) + ". 'generic' treats any CSV/JSON as a log of dated rows.")
    when = ap.add_mutually_exclusive_group()
    when.add_argument("--year", type=int, help="Calendar year to recap (default: the latest year in the data)")
    when.add_argument("--all-time", action="store_true", help="Everything in the export, with year-by-year cards")
    when.add_argument("--from", dest="start", help="Start date YYYY-MM-DD (use with --to)")
    ap.add_argument("--to", dest="end", help="End date YYYY-MM-DD, inclusive")
    ap.add_argument("--tz", default="local", help="Time zone for days and hours: 'local' (default: keep a zone the export "
                    "itself stores, else this computer's), 'UTC', a name like America/Denver, or an offset like -07:00")
    ap.add_argument("-o", "--out", help="HTML file to write (default: wrapped-<apps>-<period>.html in the current folder)")
    ap.add_argument("--no-html", action="store_true", help="Don't write the HTML page")
    ap.add_argument("--svg-dir", help="Also write every card as an SVG file into this folder")
    ap.add_argument("--png-dir", help="Also write every card as a 1080x1920 PNG (needs Chrome, Chromium or Edge installed)")
    ap.add_argument("--video-dir", help="Also write one 9:16 story video per app into this folder (needs ffmpeg and Chrome, "
                    "Chromium or Edge; without them, use 'Make a video' on the HTML page)")
    ap.add_argument("--video-format", choices=["mp4", "gif"], default="mp4", help="Story video format (default mp4)")
    ap.add_argument("--seconds-per-card", type=float, default=render.VIDEO_SECONDS, help="Story video: seconds each card stays on screen (1.5-8, default 3)")
    ap.add_argument("--hide-names", action="store_true", help="Replace people's and chats' names with 'Person 1', 'Chat 1'...")
    ap.add_argument("--me", help="Your name as it appears in WhatsApp or Instagram chats (to split sent and received)")
    ap.add_argument("--profile", help="Netflix: only this profile")
    ap.add_argument("--date-order", choices=["mdy", "dmy"], help="How to read dates like 03/04/24 when the file can't tell")
    ap.add_argument("--units", choices=["km", "mi"], help="Distance units (default: km for Strava, miles for Uber, what your Health app uses)")
    ap.add_argument("--file", help="Any other app: which file (or files) to read, by part of the name or a regex; detect.py lists them")
    ap.add_argument("--unit", help="Any other app: what one row is, for the cards (for example 'message', 'reading session', 'workout')")
    ap.add_argument("--amount-divide", type=float, help="Any other app: divide the amount column by this (for example 100000 for centimeters to km)")
    ap.add_argument("--amount-label", help="Any other app: what the amount is after dividing (for example 'km')")
    ap.add_argument("--date-col", help="generic: the date column")
    ap.add_argument("--title-col", help="generic: the name column (what the thing is)")
    ap.add_argument("--group-col", help="generic: the grouping column (artist, category, type...)")
    ap.add_argument("--duration-col", help="generic: a duration column")
    ap.add_argument("--amount-col", help="generic: a number to add up (distance, price, pages...)")
    ap.add_argument("--title", help="generic: what to call the app on the cards (default from the file name)")
    ap.add_argument("--no-credit", action="store_true", help="Leave the small 'made with wrapped-anything' line off the cards and page")
    ap.add_argument("--compare-preview", action="store_true", help="Show exactly what --compare would send (rounded totals and top 10), "
                    "and add public-number cards. Sends nothing")
    ap.add_argument("--compare", action="store_true", help="OPT-IN: send that small anonymous summary to stats.lorchlabs.com and add "
                    "'how you compare' cards (top X%%). Only after the user has seen --compare-preview and said yes")
    ap.add_argument("--json", action="store_true", help="Print JSON instead of markdown")
    ap.add_argument("--version", action="version", version=f"wrapped-anything {VERSION}")
    argv = list(sys.argv[1:] if argv is None else argv)
    for i in range(len(argv) - 1):  # '--tz -07:00' would read as a new option; join it
        if argv[i] == "--tz" and re.fullmatch(r"[+-]\d{1,2}(:?\d{2})?", argv[i + 1]):
            argv[i:i + 2] = [f"--tz={argv[i + 1]}", ""]
    a = ap.parse_args([x for x in argv if x != ""])
    if a.end and not a.start:
        ap.error("--to needs --from")
    return a


def parse_day(s, what):
    try:
        return dt.date.fromisoformat(s)
    except (TypeError, ValueError):
        raise WrappedError(f"{what} must look like 2026-01-31, got '{s}'.")


def pick_adapters(src, args):
    wanted = []
    for item in args.app or []:
        for name in re.split(r"[,\s]+", item.strip()):
            if not name:
                continue
            a = adapters.get(name)
            if not a:
                raise WrappedError(f"Unknown app '{name}'. Known: {', '.join(sorted(adapters.BY_ID))}.")
            wanted.append(a)
    found = []
    for a in (wanted or adapters.ALL):
        files = a.detect(src) or (a.detect_asked(src) if wanted and hasattr(a, "detect_asked") else [])
        if files:
            found.append((a, files))
        elif wanted and a.ID != "generic":
            raise WrappedError(f"No {a.LABEL} files found in that export. See references/apps.md for what to download.")
    if not found and not wanted:
        g = adapters.generic
        files = g.detect(src)
        if files:
            found.append((g, files))
    if not found:
        listing = ", ".join(sorted(src.names())[:15]) + (" ..." if len(src.names()) > 15 else "")
        raise WrappedError("Couldn't recognize this export. Supported: " + KNOWN + ", or any CSV/JSON with dates "
                           "(--app generic). Files seen: " + listing)
    # YouTube and YouTube Music share a file: only keep the ones that produce events (decided later).
    return found


def anonymize(adapter, events, me):
    names = {}
    if not getattr(adapter, "PEOPLE", False) and adapter.ID != "github":
        return names

    def alias(name, prefix):
        if not name:
            return name
        if me and name == me:
            return "You"
        if (prefix, name) not in names:
            names[(prefix, name)] = f"{prefix} {sum(1 for k in names if k[0] == prefix) + 1}"
        return names[(prefix, name)]

    for e in events:
        if adapter.ID == "generic":
            if e["extra"].get("person"):
                e["group"] = alias(e["group"], "Person")
            continue
        if adapter.ID == "github":
            # Repo names can be private projects: number them, and drop commit/PR titles.
            e["group"] = alias(e["group"], "Repo")
            e["title"] = ""
            continue
        if adapter.ID == "discord":
            if e["extra"].get("dm"):
                e["title"] = alias(e["title"], "Person")
            continue
        if adapter.ID in ("hinge", "tinder"):
            continue  # already anonymous ids
        chat_apps = ("whatsapp", "instagram", "facebook", "telegram", "snapchat")
        prefix = "Chat" if (adapter.ID in chat_apps and e["kind"] not in ("like", "comment", "follow")) or \
            e["kind"].startswith("dm") else "Account"
        e["group"] = alias(e["group"], prefix)
        if "sender" in e["extra"]:
            e["extra"]["sender"] = alias(e["extra"]["sender"], "Person")
    return names


def scrub(text, names, me):
    """Swap real names for their aliases in free text (notes quote chat and sender names)."""
    swap = {n: a for (_, n), a in names.items()}
    if me:
        swap[me] = "You"
    for n in sorted(swap, key=len, reverse=True):
        text = text.replace(n, swap[n])
    return text


def period_for(events, args, tz):
    """Returns (start, end, label, all_time)."""
    if args.all_time:
        return None, None, "All time", True
    if args.start:
        s = parse_day(args.start, "--from")
        e = parse_day(args.end, "--to") if args.end else dt.date.today()
        if e < s:
            raise WrappedError("--to is before --from.")
        return s, e, f"{s.isoformat()} to {e.isoformat()}", False
    year = args.year or default_year(events)
    return dt.date(year, 1, 1), dt.date(year, 12, 31), str(year), False


def default_year(events):
    """The latest year, unless it has only a sliver of data (an export made in early January)."""
    per = {}
    for e in events:
        per[e["at"].year] = per.get(e["at"].year, 0) + e["count"]
    years = sorted(per)
    last = years[-1]
    if len(years) > 1 and per[last] < 0.1 * per[years[-2]]:
        return years[-2]
    return last


def make_recap(adapter, src, files, args, tz, ctx):
    parsed = adapter.parse(src, files, ctx)
    auto = (args.tz or "local").lower() == "local"
    offsets = R.own_offsets(parsed["events"], tz) if auto else []
    events = R.localize(parsed["events"], tz, keep_offsets=bool(offsets))
    tz_note = (f"Times use the time zone stored in the export (UTC{', UTC'.join(offsets)})." if offsets else
               f"Times are shown in {tz_label(tz)}" + (" (this computer's time zone; pass --tz to change it)." if auto else "."))
    if not events:
        return None, parsed
    own = [bool(e["extra"].get("own_clock")) for e in events]
    if any(own):
        tz_note = ("Times are local to each place, as the device recorded them." if all(own) else
                   f"Times are local to each place where the device recorded that. {tz_note}")
    events.sort(key=lambda e: e["at"])
    if args.hide_names:
        me = (parsed.get("facts") or {}).get("me") or args.me
        names = anonymize(adapter, events, me)
        facts = parsed.get("facts") if isinstance(parsed.get("facts"), dict) else {}
        def repo_alias(k):
            if ("Repo", k) not in names:
                names[("Repo", k)] = f"Repo {sum(1 for x in names if x[0] == 'Repo') + 1}"
            return names[("Repo", k)]

        if adapter.ID == "github":   # per-repo totals from the API
            for y, c in list((facts.get("repo_commits_by_year") or {}).items()):
                facts["repo_commits_by_year"][y] = type(c)({repo_alias(k): v for k, v in c.items()})
            if isinstance(facts.get("repo_lang"), dict):
                facts["repo_lang"] = {repo_alias(k): v for k, v in facts["repo_lang"].items()}
        if names or me:
            parsed["notes"] = [scrub(n, names, me) for n in parsed.get("notes") or []]
        if me and isinstance(parsed.get("facts"), dict) and getattr(adapter, "PEOPLE", False):
            parsed["facts"]["me"] = "You"
    start, end, label, all_time = period_for(events, args, tz)
    notes = list(src.notes) + list(parsed.get("notes") or [])
    if (parsed.get("facts") or {}).get("all_time_only") and not all_time:
        # e.g. a music library file: all-time play counts with no date per play, so a year can't be cut out
        if args.year or args.start:
            notes.append(f"This file only has all-time totals (no date for each play), so the recap covers all time, not {label}.")
        start, end, label, all_time = None, None, "All time", True
    sel = R.clip(events, start, end)
    if any(not e.get("date_only") for e in events):
        notes.append(tz_note)
        if auto and not offsets and not all(own) and (events[0]["at"].utcoffset() or dt.timedelta(0)) == dt.timedelta(0):
            notes.append("This computer is set to UTC (common on cloud machines). If you live elsewhere, run again with "
                         "--tz and your zone (for example --tz America/Denver): hours, days and streaks all shift.")
    first, last = events[0]["at"].date(), events[-1]["at"].date()
    if not sel:
        years = sorted({e["at"].year for e in events})
        raise WrappedError(f"No {adapter.LABEL} data in {label}. The export covers {first} to {last} "
                           f"(years: {', '.join(map(str, years))}).")
    s0, s1 = sel[0]["at"].date(), sel[-1]["at"].date()
    cov = (parsed.get("facts") or {}).get("covers")
    if cov:  # quiet days aren't events; use the range the source says it covers
        s0, s1 = min(s0, max(cov[0], start or cov[0])), max(s1, min(cov[1], end or cov[1], dt.date.today()))
    covered = (s1 - s0).days + 1
    only_totals = bool((parsed.get("facts") or {}).get("all_time_only"))
    partial = bool(start and end and not all_time and covered < 0.6 * ((min(end, dt.date.today()) - start).days + 1))
    if start and s0 > start + dt.timedelta(days=31) and not partial:
        notes.append(f"Your {adapter.LABEL} data for this period starts on {s0}, so earlier months are empty.")
    if not args.year and not args.start and not all_time and last.year > end.year:
        notes.append(f"Recapping {end.year}: {last.year} has only a few days of data so far. Use --year {last.year} for it.")
    if end and s1 < end - dt.timedelta(days=1) and not all_time and not partial:
        notes.append(f"Data runs through {s1}.")
    if partial:
        notes.append(f"Partial data: the data covers {R.plural(covered, 'day')} of the period ({s0} to {s1}), "
                     "so totals are for those days only. If this came from a quick or narrowed download, run again on the full download "
                     "when it arrives.")
    elif all_time and covered < 120 and not only_totals:
        notes.append(f"Partial data: this export covers only {R.plural(covered, 'day')} ({s0} to {s1}), "
                     "so 'all time' here means those days.")
    ctx2 = dict(ctx, all_time=all_time, period_start=start, period_end=end, period_filtered=not all_time and (first < (start or first) or last > (end or last)))
    cards = adapter.cards(sel, ctx2, parsed)
    if all_time:
        for c in cards:
            if c.get("type") == "bars" and list(c.get("labels") or []) == list(R.MONTHS) and s0.year != s1.year:
                c["note"] = "; ".join(x for x in ("All years added together", c.get("note")) if x)
    if all_time and sel and not only_totals:
        cards.insert(1, R.big("Since", R.day_text(s0), f"{R.plural((s1 - s0).days + 1, 'day')} of history"))
    label_app = adapter.LABEL
    if adapter.ID == "generic":
        label_app = args.title or _pretty_name(files)
    headline = f"{label} {label_app} Wrapped" if not all_time else f"All-time {label_app} Wrapped"
    if args.start:
        headline = f"{label_app} Wrapped"
    sub = f"{R.date_text(s0)} to {R.date_text(s1)}" if not only_totals else ((parsed.get("facts") or {}).get("sub") or "All-time play counts from your library")
    cmp_summary, cmp_why = None, None
    if args.compare or args.compare_preview:
        key = "all" if all_time else (label if label.isdigit() and not args.start else None)
        if partial:
            key, cmp_why = None, "Comparisons need a full year of data; this is partial."
        if key or not cmp_why:
            cmp_summary, cmp_why = compare.summarize(adapter.ID, sel, key)
    extra = {"compare_summary": cmp_summary, "compare_note": cmp_why} if (args.compare or args.compare_preview) else {}
    return {**extra, "app": adapter.ID, "label": label_app, "colors": adapter.COLORS, "period": label, "headline": headline,
            "sub": sub, "cards": cards, "notes": notes, "events_in_period": len(sel), "events_total": len(events),
            "data_first": first.isoformat(), "data_last": last.isoformat(), "days_covered": None if only_totals else covered, "partial": partial,
            "files": [f"file {i + 1}" for i in range(len(files))] if args.hide_names else files}, parsed


def tz_label(tz):
    key = getattr(tz, "key", None)
    if key:
        return key
    off = dt.datetime.now(tz).utcoffset() or dt.timedelta(0)
    mins = int(off.total_seconds() // 60)
    name = dt.datetime.now(tz).tzname() or ""
    base = "UTC" if mins == 0 else f"UTC{'-' if mins < 0 else '+'}{abs(mins) // 60:02d}:{abs(mins) % 60:02d}"
    return base if not name or name == base or name.startswith("UTC") else f"{name} ({base})"


def _pretty_name(files):
    base = os.path.splitext(os.path.basename(files[0]))[0]
    base = re.sub(r"[_\-]+", " ", base).strip()
    return base[:1].upper() + base[1:] if base else "Your data"


def _since(args):
    """Earliest day worth reading for sources that can filter up front (git log). A day early for time zones."""
    if args.all_time:
        return None
    if args.start:
        return (parse_day(args.start, "--from") - dt.timedelta(days=1)).isoformat()
    if args.year:
        return f"{args.year - 1}-12-31"
    return None


def main(argv=None):
    args = build_args(argv)
    render.CREDIT = not args.no_credit
    tz = get_tz(args.tz)
    src = Source(args.paths)
    found = pick_adapters(src, args)
    ctx = {"tz": tz, "me": args.me, "profile": args.profile, "date_order": args.date_order, "units": args.units,
           "date_col": args.date_col, "file": args.file, "unit": args.unit,
           "amount_divide": args.amount_divide, "amount_label": args.amount_label, "title_col": args.title_col, "group_col": args.group_col,
           "duration_col": args.duration_col, "amount_col": args.amount_col, "since": _since(args)}
    recaps, errors = [], []
    for a, files in found:
        try:
            r, parsed = make_recap(a, src, files, args, tz, ctx)
        except WrappedError as e:
            if len(found) == 1:
                raise
            errors.append(f"{a.LABEL}: {e}")
            continue
        if r:
            recaps.append(r)
        elif len(found) == 1 or (args.app and a.ID != "youtube_music"):
            errors.append(f"{a.LABEL}: no usable records in {', '.join(files[:3])}." +
                          "".join(" " + n for n in (parsed.get("notes") or [])))
    if not recaps:
        raise WrappedError("Nothing to recap. " + " ".join(errors))
    for r in recaps:
        r["notes"] = list(dict.fromkeys(r["notes"]))
    previews = []
    if args.compare or args.compare_preview:
        for r in recaps:
            sm = r.pop("compare_summary", None)
            why = r.pop("compare_note", None)
            if not sm:
                r["notes"].append(f"No comparison for {r['label']}: {why}")
                continue
            new = compare.baseline_cards(r["app"], sm)
            if args.compare:
                res, err = compare.send(sm, contribute=True)
                if err:
                    errors.append(err)
                else:
                    new = compare.result_cards(r["label"], sm, res) + new
                    r["compare"] = {"sent": compare.wire(sm), "counted": bool(res.get("counted"))}
                    if not res.get("counted"):
                        r["notes"].append("This computer already shared this period, so it wasn't counted again.")
            else:
                previews.append(compare.preview_markdown(r["label"], sm))
                r["compare_preview"] = compare.wire(sm)
            r["cards"].extend(new)
    outputs = {}
    title = "Your Wrapped: " + ", ".join(r["label"] for r in recaps)
    if not args.no_html:
        out = args.out or f"wrapped-{'-'.join(r['app'] for r in recaps)}-{re.sub(r'[^A-Za-z0-9]+', '-', recaps[0]['period']).strip('-').lower()}.html"
        d = os.path.dirname(os.path.abspath(out))
        os.makedirs(d, exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(render.html_page(recaps, title))
        outputs["html"] = os.path.abspath(out)
    tmp_png = None
    made_pngs = []
    if args.video_dir and not args.png_dir:
        tmp_png = tempfile.mkdtemp(prefix="wrapped-cards-")
        args.png_dir = tmp_png
    if args.svg_dir or args.png_dir:
        sdir = args.svg_dir or os.path.join(args.png_dir, "svg")
        os.makedirs(sdir, exist_ok=True)
        paths = []
        for r in recaps:
            for name, svg in render.build_svgs(r):
                if tmp_png:  # cards made only for the video: a video doesn't swipe
                    svg = re.sub(r"<text data-swipe='1'.*?</text>", "", svg, flags=re.S)
                p = os.path.join(sdir, f"{r['app']}-{name}.svg")
                with open(p, "w", encoding="utf-8") as f:
                    f.write(svg)
                paths.append(p)
        if args.svg_dir:
            outputs["svg_dir"] = os.path.abspath(sdir)
            outputs["svg_count"] = len(paths)
        if args.png_dir:
            browser = render.find_browser()
            if not browser:
                errors.append("No Chrome, Chromium or Edge found for PNGs; open the HTML page and use 'Save image' instead. "
                              f"SVG cards are in {sdir}.")
            else:
                os.makedirs(args.png_dir, exist_ok=True)
                made = 0
                for p in paths:
                    png = os.path.join(args.png_dir, os.path.basename(p)[:-4] + ".png")
                    if render.svg_to_png(p, png, browser):
                        made += 1
                        made_pngs.append(png)
                if not tmp_png:
                    outputs["png_dir"] = os.path.abspath(args.png_dir)
                    outputs["png_count"] = made
                if made < len(paths):
                    errors.append(f"Only {made} of {len(paths)} PNGs were made; the rest are SVG files in {sdir}.")
                elif not args.svg_dir:
                    shutil.rmtree(sdir, ignore_errors=True)  # only kept as a fallback when PNGs fail
    if args.video_dir:
        ffmpeg = render.find_ffmpeg()
        if not ffmpeg:
            errors.append("ffmpeg isn't installed, so no video file was made. Open the HTML page and use 'Make a video' "
                          "instead, or install ffmpeg (Mac: brew install ffmpeg).")
        elif not made_pngs:
            pass  # the PNG step already said why there are no cards
        else:
            os.makedirs(args.video_dir, exist_ok=True)
            secs = min(8.0, max(1.5, args.seconds_per_card))
            vids, lengths = [], []
            for r in recaps:
                pngs = sorted(p for p in made_pngs if os.path.basename(p).startswith(r["app"] + "-"))
                period = re.sub(r"[^A-Za-z0-9]+", "-", r["period"]).strip("-").lower()
                out = os.path.join(args.video_dir, f"{r['app']}-{period}-story.{args.video_format}")
                if render.make_video(pngs, out, ffmpeg, args.video_format, secs):
                    vids.append(os.path.abspath(out))
                    lengths.append(round(render.video_length(len(pngs), secs), 1))
                else:
                    errors.append(f"ffmpeg couldn't make the {r['label']} video; use 'Make a video' on the HTML page instead.")
            if vids:
                outputs["videos"] = vids
                outputs["video_seconds"] = lengths
    if tmp_png:
        shutil.rmtree(tmp_png, ignore_errors=True)
    if args.json:
        print(dumps({"version": VERSION, "outputs": outputs, "warnings": errors, "recaps": recaps}))
    else:
        print(render.markdown(recaps))
        for pv in previews:
            print(pv + "\n")
        if outputs.get("html"):
            print(f"Wrapped page: {outputs['html']}")
        if outputs.get("svg_dir"):
            print(f"SVG cards: {outputs['svg_dir']} ({R.plural(outputs['svg_count'], 'file')})")
        if outputs.get("png_dir"):
            print(f"PNG cards: {outputs['png_dir']} ({R.plural(outputs['png_count'], 'file')})")
        for v in outputs.get("videos") or []:
            print(f"Story video: {v}")
        for e in errors:
            print(f"Warning: {e}")
    return 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    run(main)
