#!/usr/bin/env python3
"""Look inside a data download and say which apps it holds, which files will be read, how many records
and what dates they cover. Run this first; it changes nothing and writes nothing.

Example:
  python3 detect.py ~/Downloads/takeout-20261201.zip
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import adapters  # noqa: E402
from wrappedkit import VERSION, Source, WrappedError, dumps, get_tz, md_table, run  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("paths", nargs="+", help="The export: a .zip, an unzipped folder, or files from it")
    ap.add_argument("--tz", default="local", help="Time zone for dates (default this computer's)")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--version", action="version", version=f"wrapped-anything {VERSION}")
    a = ap.parse_args(argv)
    tz = get_tz(a.tz)
    src = Source(a.paths)
    rows, out = [], []
    ctx = {"tz": tz}
    for ad in adapters.ALL:
        files = ad.detect(src)
        if not files:
            continue
        try:
            parsed = ad.parse(src, files, ctx)
        except WrappedError as e:
            out.append({"app": ad.ID, "label": ad.LABEL, "files": files, "error": str(e)})
            rows.append([ad.LABEL, len(files), "error", str(e)])
            continue
        ev = parsed["events"]
        if not ev:
            if ad.ID == "youtube_music":
                continue
            out.append({"app": ad.ID, "label": ad.LABEL, "files": files, "records": 0, "notes": parsed["notes"]})
            rows.append([ad.LABEL, len(files), 0, "no usable records"])
            continue
        ats = sorted(e["at"].astimezone(tz) for e in ev)
        years = sorted({t.year for t in ats})
        out.append({"app": ad.ID, "label": ad.LABEL, "files": files, "records": len(ev),
                    "first": ats[0].date().isoformat(), "last": ats[-1].date().isoformat(), "years": years,
                    "notes": parsed["notes"]})
        rows.append([ad.LABEL, len(files), f"{len(ev):,}", f"{ats[0].date()} to {ats[-1].date()}"])
    generic = None
    if not out:
        g = adapters.generic.detect(src)
        if g:
            generic = g
    if a.json:
        print(dumps({"version": VERSION, "apps": out, "generic_candidates": generic or [],
                     "file_count": len(src.names()), "notes": src.notes}))
        return 0
    print(f"# What's in this export\n\n{len(src.names()):,} file{'' if len(src.names()) == 1 else 's'}.\n")
    if out:
        print(md_table(["App", "Files", "Records", "Dates"], rows))
        for o in out:
            for n in o.get("notes") or []:
                print(f"- {o['label']}: {n}")
        print("\nNext: `python3 scripts/wrapped.py <same path>` (add --year YYYY or --all-time).")
    elif generic:
        print("No app recognized. These files could still work as a generic log of dated rows:\n")
        for f in generic[:20]:
            print(f"- {f}")
        print("\nNext: `python3 scripts/wrapped.py <file> --app generic` (columns are guessed; set them with --date-col etc.).")
    else:
        print("No supported app and no CSV/JSON files found. Files seen:\n")
        for f in sorted(src.names())[:30]:
            print(f"- {f}")
        return 1
    for n in src.notes:
        print(f"- {n}")
    return 0


if __name__ == "__main__":
    run(main)
