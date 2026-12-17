"""Hostile, broken and unusual inputs; periods and time zones; privacy; output files."""
import datetime as dt
import html.parser
import json
import os
import re
import time
import unittest
import xml.etree.ElementTree as ET
import zipfile

import fakedata as F
from helpers import SCRIPTS, cards_by_label, run, run_json, tmpdir

YEAR = F.YEAR


def zip_of(files, name="x.zip"):
    return F.write_zip(os.path.join(tmpdir(), name), files)


class Periods(unittest.TestCase):
    def test_year_without_data_explains_range(self):
        p = run("wrapped.py", zip_of(F.goodreads()), "--year", "1999", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("covers", p.stderr)
        self.assertIn(str(YEAR), p.stderr)

    def test_from_to(self):
        out = run_json(zip_of(F.letterboxd()), "--from", f"{YEAR}-03-01", "--to", f"{YEAR}-03-31")
        r = out["recaps"][0]
        self.assertGreaterEqual(r["sub"][:3], "Mar")
        self.assertEqual(sum(cards_by_label(r)["Films by month"]["values"][:2]), 0)
        p = run("wrapped.py", zip_of(F.letterboxd()), "--from", f"{YEAR}-03-31", "--to", f"{YEAR}-03-01", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        p = run("wrapped.py", zip_of(F.letterboxd()), "--to", f"{YEAR}-03-01", "--no-html", check=False)
        self.assertEqual(p.returncode, 2)
        p = run("wrapped.py", zip_of(F.letterboxd()), "--from", "March", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)

    def test_time_zone_moves_new_years_eve(self):
        rows = [{"ts": f"{YEAR}-12-31T23:30:00Z", "ms_played": 200000, "master_metadata_track_name": "Late Song",
                 "master_metadata_album_artist_name": "Night Band", "master_metadata_album_album_name": "A"}] * 3
        rows += [{"ts": f"{YEAR}-06-01T12:00:00Z", "ms_played": 200000, "master_metadata_track_name": "Day Song",
                  "master_metadata_album_artist_name": "Sun Band", "master_metadata_album_album_name": "B"}] * 40
        rows += [{"ts": f"{YEAR + 1}-06-01T12:00:00Z", "ms_played": 200000, "master_metadata_track_name": "Day Song",
                  "master_metadata_album_artist_name": "Sun Band", "master_metadata_album_album_name": "B"}] * 40
        p = zip_of({"Streaming_History_Audio_x.json": rows})
        utc = json.loads(run("wrapped.py", p, "--year", str(YEAR), "--json", "--no-html", "--tz", "UTC").stdout)
        east = json.loads(run("wrapped.py", p, "--year", str(YEAR), "--json", "--no-html", "--tz", "+02:00").stdout)
        u, e = cards_by_label(utc["recaps"][0]), cards_by_label(east["recaps"][0])
        self.assertEqual(u["Minutes listened"]["sub"].split("·")[1].strip(), "43 plays")
        self.assertEqual(e["Minutes listened"]["sub"].split("·")[1].strip(), "40 plays")

    def test_default_year_skips_a_sliver(self):
        out = run_json(zip_of(F.hinge()))
        r = out["recaps"][0]
        self.assertEqual(r["period"], str(YEAR))
        self.assertTrue(any("only a few days" in n for n in r["notes"]))

    def test_all_time(self):
        out = run_json(zip_of(F.tinder()), "--all-time")
        r = out["recaps"][0]
        self.assertEqual(r["period"], "All time")
        c = cards_by_label(r)
        self.assertIn("Since", c)
        self.assertIn("Swipes by year", c)


class Broken(unittest.TestCase):
    def test_unrecognized_export_lists_files(self):
        p = run("wrapped.py", zip_of({"photos/IMG_0001.jpg": "x", "readme.txt": "hello"}), "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Couldn't recognize", p.stderr)
        self.assertIn("IMG_0001", p.stderr)

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs a non-root POSIX user")
    def test_unreadable_file_says_permission(self):
        # Like Safari's History.db on macOS: visible to ls, refused on open.
        path = os.path.join(tmpdir(), "History.db")
        with open(path, "wb") as f:
            f.write(b"SQLite format 3\x00")
        os.chmod(path, 0)
        try:
            for script in ("wrapped.py", "detect.py"):
                p = run(script, path, *(["--no-html"] if script == "wrapped.py" else []), check=False)
                self.assertEqual(p.returncode, 1, script)
                self.assertIn("permission denied", p.stderr + p.stdout, script)
                self.assertNotIn("Couldn't recognize", p.stderr, script)
        finally:
            os.chmod(path, 0o600)

    def test_wrong_app_flag(self):
        p = run("wrapped.py", zip_of(F.goodreads()), "--app", "netflix", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("No Netflix files", p.stderr)
        p = run("wrapped.py", zip_of(F.goodreads()), "--app", "myspace", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Unknown app", p.stderr)

    def test_truncated_json(self):
        files = F.tinder()
        k = next(iter(files))
        txt = json.dumps(files[k])
        p = run("wrapped.py", zip_of({k: txt[: len(txt) // 2]}), "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("not valid JSON", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_empty_and_header_only_files(self):
        for files in ({"NetflixViewingHistory.csv": "Title,Date\n"},
                      {"export/matches.json": "[]"},
                      {"Streaming_History_Audio_1.json": "[]"},
                      {"WhatsApp Chat with Nobody.txt": ""},
                      {"activities.csv": "Activity ID,Activity Date,Activity Name,Activity Type\n"}):
            p = run("wrapped.py", zip_of(files), "--no-html", check=False)
            self.assertEqual(p.returncode, 1, files)
            self.assertNotIn("Traceback", p.stderr, files)

    def test_rows_with_garbage_are_skipped(self):
        txt = "Title,Date\nGood Show: Season 1: Ep 1,1/5/26\nBad,not a date\n,\n\"Quote, Show: Season 2: E\",2/5/26\nOnly title\n"
        out = run_json(zip_of({"NetflixViewingHistory.csv": txt}), "--year", str(YEAR))
        self.assertEqual(cards_by_label(out["recaps"][0])["You watched"]["value"], "2 titles")

    def test_password_zip(self):
        d = tmpdir()
        p = os.path.join(d, "locked.zip")
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("a.csv", "x")
        b = bytearray(open(p, "rb").read())
        # set the 'encrypted' flag bit in both local and central headers
        for sig in (b"PK\x03\x04", b"PK\x01\x02"):
            i = b.find(sig)
            off = 6 if sig == b"PK\x03\x04" else 8
            b[i + off] |= 1
        open(p, "wb").write(bytes(b))
        r = run("wrapped.py", p, "--no-html", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("password", r.stderr)

    def test_bom_crlf_semicolons(self):
        txt = "\ufeffTitle;Date\r\nShow A: Season 1: E1;05/01/2026\r\nShow A: Season 1: E2;13/01/2026\r\n"
        out = run_json(zip_of({"NetflixViewingHistory.csv": txt.encode("utf-8")}), "--year", str(YEAR))
        c = cards_by_label(out["recaps"][0])
        self.assertEqual(c["You watched"]["value"], "2 titles")
        self.assertEqual(c["By month"]["values"][0], 2)  # read as day/month because of 13/01

    def test_html_instagram_asks_for_json(self):
        p = run("wrapped.py", zip_of({"your_instagram_activity/messages/inbox/x_1/message_1.html": "<html></html>"}),
                "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("JSON", p.stderr)

    def test_whatsapp_multiline_and_system_lines(self):
        txt = ("1/2/26, 9:00 AM - Messages and calls are end-to-end encrypted.\n"
               "1/2/26, 9:01 AM - Sam: first line\nsecond line of the same message\n"
               "1/2/26, 9:02 AM - Alex: http://example.com: has a colon\n"
               "1/2/26, 9:03 AM - Sam added Alex\n"
               "1/2/26, 9:04 AM - Alex: <Media omitted>\n")
        out = run_json(zip_of({"WhatsApp Chat with Sam.txt": txt}), "--year", str(YEAR), "--me", "Alex")
        c = cards_by_label(out["recaps"][0])
        self.assertEqual(c["Messages"]["value"], "3")
        self.assertEqual(c["Words"]["value"], "12")  # 2 + 6 + 4


class Privacy(unittest.TestCase):
    SECRET = "ZEBRA-SECRET-7781"

    def _with_secret(self):
        ig = F.instagram()
        for k, v in ig.items():
            if "inbox" in k:
                for m in v["messages"]:
                    m["content"] = self.SECRET
        wa = {k: v.replace("on my way", self.SECRET) for k, v in F.whatsapp().items()}
        ti = F.tinder()
        for m in ti["myData/data.json"]["Messages"]:
            for x in m["messages"]:
                x["message"] = self.SECRET
        hi = F.hinge()
        for p in hi["export/matches.json"]:
            for c in p.get("chats", []):
                c["body"] = self.SECRET
        dc = F.discord()
        for k, v in dc.items():
            if k.endswith("messages.json"):
                for m in v:
                    m["Contents"] = self.SECRET
        return [ig, wa, ti, hi, dc]

    def test_message_text_never_appears(self):
        for files in self._with_secret():
            d = tmpdir()
            p = zip_of(files)
            out = run("wrapped.py", p, "--all-time", "--json", "-o", os.path.join(d, "w.html"), "--svg-dir", os.path.join(d, "svg"))
            self.assertNotIn(self.SECRET, out.stdout)
            md = run("wrapped.py", p, "--all-time", "--no-html").stdout
            self.assertNotIn(self.SECRET, md)
            for root, _, fs in os.walk(d):
                for f in fs:
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        self.assertNotIn(self.SECRET, fh.read(), f)

    def test_hide_names(self):
        d = tmpdir()
        out = os.path.join(d, "w.html")
        p = zip_of(F.instagram())
        r = run("wrapped.py", p, "--year", str(YEAR), "--hide-names", "-o", out, "--json")
        page = open(out, encoding="utf-8").read() + r.stdout
        for name in F.PEOPLE_NAMES[:5] + ["natgeo_fan", "cozy.kitchen", "Weekend Crew"]:
            self.assertNotIn(name, page, name)
        self.assertIn("Chat 1", page)
        wa = zip_of(F.whatsapp())
        r = run("wrapped.py", wa, "--year", str(YEAR), "--hide-names", "--me", "Alex", "--no-html", "--json")
        self.assertNotIn("Sam Rivera", r.stdout.replace("WhatsApp Chat with Sam Rivera", ""))  # file name is listed
        self.assertIn("You", r.stdout)


class Output(unittest.TestCase):
    def test_html_and_svg_are_well_formed_and_escaped(self):
        evil = '<script>alert(1)</script> & "quotes" \'single\''
        rows = "Title,Date\n" + "".join(f"{evil}: Season 1: Ep {i},1/{i}/26\n" for i in range(1, 25))
        d = tmpdir()
        p = zip_of({"NetflixViewingHistory.csv": rows})
        out = os.path.join(d, "w.html")
        run("wrapped.py", p, "--year", str(YEAR), "-o", out, "--svg-dir", os.path.join(d, "svg"))
        page = open(out, encoding="utf-8").read()
        self.assertNotIn("<script>alert", page)
        self.assertEqual(page.count("<script>"), 1)  # only our own script
        parser = html.parser.HTMLParser()
        parser.feed(page)
        svgs = os.listdir(os.path.join(d, "svg"))
        self.assertGreater(len(svgs), 5)
        for f in svgs:
            ET.parse(os.path.join(d, "svg", f))  # raises if not well-formed XML
        for m in re.finditer(r"<svg.*?</svg>", page, re.S):
            ET.fromstring(m.group(0))

    def test_every_app_renders_valid_svg(self):
        d = tmpdir()
        for name in F.BUILDERS:
            p = F.write_zip(os.path.join(d, f"{name}.zip"), F.BUILDERS[name]())
            sd = os.path.join(d, "svg-" + name)
            run("wrapped.py", p, "--all-time", "--no-html", "--svg-dir", sd)
            for f in os.listdir(sd):
                root = ET.parse(os.path.join(sd, f)).getroot()
                self.assertEqual(root.get("viewBox"), "0 0 1080 1920", f)

    def test_default_output_name_and_multi_app(self):
        d = tmpdir()
        files = dict(F.goodreads())
        files.update(F.letterboxd())
        p = zip_of(files)
        r = run("wrapped.py", p, "--year", str(YEAR), "--json", "--tz", "UTC")
        out = json.loads(r.stdout)
        self.assertEqual(sorted(x["app"] for x in out["recaps"]), ["goodreads", "letterboxd"])
        self.assertTrue(os.path.exists(out["outputs"]["html"]))
        os.remove(out["outputs"]["html"])

    def test_detect(self):
        files = dict(F.goodreads())
        files.update(F.youtube())
        r = run("detect.py", zip_of(files))
        self.assertIn("Goodreads", r.stdout)
        self.assertIn("YouTube Music", r.stdout)
        j = json.loads(run("detect.py", zip_of(files), "--json").stdout)
        self.assertEqual(sorted(a["app"] for a in j["apps"]), ["goodreads", "youtube", "youtube_music"])
        r = run("detect.py", zip_of({"a.csv": "Date,Thing\n2026-01-01,x\n"}))
        self.assertIn("generic", r.stdout)
        r = run("detect.py", zip_of({"a.jpg": "x"}), check=False)
        self.assertEqual(r.returncode, 1)

    def test_help_and_version(self):
        for s in ("wrapped.py", "detect.py"):
            self.assertIn("usage", run(s, "--help").stdout)
            self.assertIn("1.2.0", run(s, "--version").stdout)


class Scale(unittest.TestCase):
    def test_large_spotify_history_is_fast(self):
        rows = []
        t0 = dt.datetime(YEAR - 9, 1, 1, tzinfo=dt.timezone.utc)
        for i in range(300_000):
            t = t0 + dt.timedelta(minutes=15 * i)
            rows.append({"ts": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "ms_played": 180000,
                         "master_metadata_track_name": f"Song {i % 5000}", "master_metadata_album_artist_name": f"Artist {i % 700}",
                         "master_metadata_album_album_name": "x"})
        p = zip_of({f"Streaming_History_Audio_{k}.json": rows[k::3] for k in range(3)})
        start = time.time()
        out = run_json(p, "--all-time")
        took = time.time() - start
        c = cards_by_label(out["recaps"][0])
        self.assertIn("300,000 plays", c["Minutes listened"]["sub"])
        self.assertLess(took, 120, f"took {took:.0f}s")

    def test_big_whatsapp(self):
        lines = []
        t = dt.datetime(YEAR, 1, 1, 8, 0)
        for i in range(200_000):
            t += dt.timedelta(minutes=2)
            lines.append(f"{t.month}/{t.day}/{t.strftime('%y')}, {t.strftime('%-I:%M %p')} - {'Alex' if i % 3 else 'Sam'}: msg {i}")
        p = zip_of({"WhatsApp Chat with Sam.txt": "\n".join(lines)})
        out = run_json(p, "--all-time")
        self.assertEqual(cards_by_label(out["recaps"][0])["Messages"]["value"], "200,000")


class ReviewFixes(unittest.TestCase):
    """Behaviours added after the fresh-agent review."""

    def test_export_time_zone_is_kept_by_default(self):
        p = zip_of(F.youtube(fmt="html"))
        # helpers run with TZ=UTC, like a cloud sandbox; no --tz means 'local'
        auto = json.loads(run("wrapped.py", p, "--year", str(YEAR), "--json", "--no-html").stdout)
        r = [x for x in auto["recaps"] if x["app"] == "youtube"][0]
        self.assertTrue(any("stored in the export (UTC-07:00)" in n for n in r["notes"]), r["notes"])
        forced = run_json(p, "--year", str(YEAR), "--tz", "UTC")
        r2 = [x for x in forced["recaps"] if x["app"] == "youtube"][0]
        self.assertTrue(any("Times are shown in UTC" in n for n in r2["notes"]), r2["notes"])
        self.assertNotEqual(cards_by_label(r)["When you watch"]["grid"], cards_by_label(r2)["When you watch"]["grid"])

    def test_netflix_missing_profile_lists_profiles(self):
        p = run("wrapped.py", zip_of(F.netflix_full()), "--profile", "Bob", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Alex", p.stderr)
        self.assertIn("Kids", p.stderr)
        r = run_json(zip_of(F.netflix_full()), "--year", str(YEAR), "--profile", "alex")["recaps"][0]
        self.assertTrue(any("Only the Alex profile" in n for n in r["notes"]), r["notes"])

    def test_netflix_movie_viewings_and_top_movies(self):
        r = run_json(zip_of(F.netflix_full()), "--year", str(YEAR))["recaps"][0]
        c = cards_by_label(r)
        self.assertIn("movie viewing", c["You watched"]["sub"])
        self.assertIn("Top movies", c)
        self.assertNotIn("Latest movies", c)

    def test_all_time_month_bars_say_combined(self):
        r = run_json(zip_of(F.hinge()), "--all-time")["recaps"][0]
        months = [c for c in r["cards"] if c["type"] == "bars" and len(c["labels"]) == 12]
        self.assertTrue(months)
        self.assertTrue(all("All years" in c["note"] for c in months))

    def test_wrong_me_is_reported(self):
        r = run_json(zip_of(F.whatsapp()), "--year", str(YEAR), "--me", "Nobody Here")["recaps"][0]
        self.assertTrue(any("No sender named 'Nobody Here'" in n and "Alex" in n for n in r["notes"]), r["notes"])
        r = run_json(zip_of(F.whatsapp()), "--year", str(YEAR), "--me", "alex")["recaps"][0]
        self.assertFalse(any("No sender named" in n for n in r["notes"]))

    def test_hide_names_keeps_you(self):
        r = run_json(zip_of(F.whatsapp()), "--year", str(YEAR), "--me", "Alex", "--hide-names")["recaps"][0]
        text = json.dumps(r)
        self.assertNotIn("Sam Rivera", text)
        self.assertNotIn("Alex", text)
        self.assertIn("\"You\"", text)
        self.assertIn("of them yours", text)

    def test_tinder_explains_two_sources(self):
        r = run_json(zip_of(F.tinder()), "--year", str(YEAR))["recaps"][0]
        self.assertTrue(any("Usage counts" in n for n in r["notes"]), r["notes"])

    def test_no_credit_and_heading(self):
        d = tmpdir()
        out = os.path.join(d, "w.html")
        p = run("wrapped.py", zip_of(F.goodreads()), "--year", str(YEAR), "-o", out, "--no-credit")
        with open(out, encoding="utf-8") as f:
            page = f.read()
        self.assertNotIn("lorchlabs.com", page)
        self.assertIn("Not affiliated", page)
        self.assertIn(f"## {YEAR} Goodreads Wrapped\n", p.stdout)
        run("wrapped.py", zip_of(F.goodreads()), "--year", str(YEAR), "-o", out)
        with open(out, encoding="utf-8") as f:
            self.assertIn("lorchlabs.com", f.read())

    def test_generic_small_file_skips_filler(self):
        rows = [[f"{YEAR}-0{1 + i % 9}-1{i % 9} 10:00", f"Thing {i}", "3"] for i in range(8)]
        p = zip_of({"log.csv": F.csv_text(["Date", "Item", "Pages"], rows)})
        r = run_json(p, "--year", str(YEAR))["recaps"][0]
        labels = [c["label"] for c in r["cards"]]
        self.assertFalse(any(l.startswith("Top ") for l in labels), labels)
        self.assertFalse(any(l.startswith("When ") or l.startswith("Which days") for l in labels), labels)


if __name__ == "__main__":
    unittest.main()
