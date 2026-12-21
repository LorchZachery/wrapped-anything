"""Rebuild examples/: one HTML page and one 4-card preview PNG per app, from synthetic exports.

Needs Chrome, Chromium or Edge for the PNGs. Run from the repo root:  python3 tests/make_examples.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "skills", "wrapped-anything", "scripts")
sys.path.insert(0, SCRIPTS)
sys.path.insert(0, HERE)

import fakedata as F  # noqa: E402
import render  # noqa: E402

OUT = os.path.join(ROOT, "examples")
APPS = {"netflix": ("netflix", []), "youtube": ("youtube", ["--app", "youtube"]), "youtube-music": ("youtube", ["--app", "youtube_music"]),
        "spotify": ("spotify", []), "strava": ("strava", []), "goodreads": ("goodreads", []), "letterboxd": ("letterboxd", []),
        "tinder": ("tinder", []), "hinge": ("hinge", []), "instagram": ("instagram", []), "tiktok": ("tiktok", []),
        "whatsapp": ("whatsapp", ["--me", "Alex"]), "discord": ("discord", []), "any-csv": ("generic", ["--title", "Coffee"]),
        "apple-music": ("apple_music", ["--tz=-07:00"]), "apple-health": ("apple_health", ["--tz=-07:00"]), "browser-history": ("browser", ["--tz=-07:00"]),
        "apple-music-library": ("apple_music_library", []), "amazon": ("amazon", []), "uber": ("uber", []),
        "x": ("x", []), "reddit": ("reddit", []), "snapchat": ("snapchat", []), "telegram": ("telegram", []),
        "facebook": ("facebook", []), "github": ("github_gql", []), "peacock": ("peacock", [])}
ONLY = set(sys.argv[1:])
PICK = {"heat", "top", "big", "line"}


def sheet(svgs, png, browser):
    cells = "".join(f"<div>{s}</div>" for s in svgs)
    page = ("<!DOCTYPE html><html><head><style>html,body{margin:0;background:#0b0b0f}"
            "body{display:flex;gap:16px;padding:16px}div{width:270px}svg{width:270px;height:480px;border-radius:14px;display:block}"
            f"</style></head><body>{cells}</body></html>")
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "s.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write(page)
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
                        f"--user-data-dir={tmp}/prof", f"--window-size={16 + len(svgs) * 286},512",
                        f"--screenshot={png}", "file://" + p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)


def main():
    import json
    os.makedirs(OUT, exist_ok=True)
    browser = render.find_browser()
    tmp = tempfile.mkdtemp()
    for name, (builder, args) in APPS.items():
        if ONLY and name not in ONLY:
            continue
        z = F.write_zip(os.path.join(tmp, f"{builder}.zip"), F.BUILDERS[builder]())
        html_out = os.path.join(OUT, f"{name}-example.html")
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrapped.py"), z, "--year", str(F.YEAR), "--tz", "UTC",
                            "-o", html_out, "--json", *args], capture_output=True, text=True, check=True)
        recap = json.loads(r.stdout)["recaps"][0]
        svgs = render.build_svgs(recap)
        chosen = [svgs[0][1]]
        seen = set()
        for (_, s), c in zip(svgs[1:], recap["cards"]):
            if c["type"] in PICK and c["type"] not in seen and len(chosen) < 4:
                chosen.append(s)
                seen.add(c["type"])
        if browser:
            sheet(chosen, os.path.join(OUT, f"{name}-cards.png"), browser)
        print(name, "ok")


if __name__ == "__main__":
    main()
