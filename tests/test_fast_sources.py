"""Same-day sources (browser history, Apple Music Library.xml) and partial-data notes, each checked against numbers
computed independently from the synthetic file."""
import collections
import datetime as dt
import json
import os
import plistlib
import re
import sqlite3
import unittest
from urllib.parse import urlparse

import fakedata as F
from helpers import cards_by_label, run, run_json, tmpdir

YEAR = F.YEAR
UTC = dt.timezone.utc


def zip_of(files, name="x"):
    return F.write_zip(os.path.join(tmpdir(), f"{name}.zip"), files)


def one(out, app):
    rs = [r for r in out["recaps"] if r["app"] == app]
    assert len(rs) == 1, [r["app"] for r in out["recaps"]]
    return rs[0]


def num(s):
    return int(re.sub(r"[^\d]", "", str(s)))


def expected_browser(visits):
    """Count the way the README promises: same page within 30 minutes counts once; search pages left out."""
    last, kept = {}, []
    for url, title, at in sorted(visits, key=lambda v: v[2]):
        u = urlparse(url)
        host = u.hostname[4:] if u.hostname.startswith("www.") else u.hostname
        if host.startswith("google."):
            continue
        key = (host, u.path, u.query)
        if key in last and (at - last[key]).total_seconds() < 1800:
            continue
        last[key] = at
        kept.append((host, u, title, at))
    return kept


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.visits = F.browser_visits(F.rng(29))
        cls.kept = expected_browser(cls.visits)
        cls.path = zip_of(F.browser(visits=cls.visits), "chrome")
        cls.out = run_json(cls.path, "--year", str(YEAR))
        cls.rec = one(cls.out, "browser")
        cls.c = cards_by_label(cls.rec)

    def test_pages_and_sites(self):
        self.assertEqual(num(self.c["Pages visited"]["value"]), len(self.kept))
        sites = collections.Counter(h for h, *_ in self.kept)
        top = [(i["name"], num(i["value"])) for i in self.c["Your top sites"]["items"]]
        self.assertEqual(top, sites.most_common(5))

    def test_reloads_counted_once(self):
        self.assertLess(len(self.kept), len([v for v in self.visits if "google." not in v[0]]), "fake data has no reloads")

    def test_youtube_counts_and_rewatches(self):
        yt = [(u, t) for h, u, t, _ in self.kept if h == "youtube.com"]
        self.assertEqual(num(self.c["YouTube videos opened"]["value"]), len(yt))
        shorts = sum(1 for u, _ in yt if u.path.startswith("/shorts/"))
        self.assertEqual(self.c["YouTube videos opened"]["sub"], f"{shorts} of them Shorts")
        titles = collections.Counter(re.sub(r" - YouTube$", "", t) for _, t in yt)
        want = [(k, v) for k, v in titles.most_common(5) if v >= 2]
        got = [(i["name"], num(i["value"])) for i in self.c["Most rewatched"]["items"]]
        self.assertEqual(got, want)

    def test_reddit_communities(self):
        subs = collections.Counter("r/" + u.path.split("/")[2] for h, u, _, _ in self.kept if h == "reddit.com")
        got = [(i["name"], num(i["value"])) for i in self.c["Reddit communities you visited"]["items"]]
        self.assertEqual(got, subs.most_common(5))

    def test_netflix_sessions(self):
        times = sorted(at for h, u, _, at in self.kept if h == "netflix.com")
        sessions = sum(1 for i, t in enumerate(times) if i == 0 or (t - times[i - 1]).total_seconds() > 3 * 3600)
        self.assertTrue(self.c["Netflix in the browser"]["value"].startswith(f"{sessions} viewing session"))

    def test_never_shows_addresses_searches_or_page_titles(self):
        d = tmpdir()
        run("wrapped.py", self.path, "--year", str(YEAR), "--tz", "UTC", "-o", os.path.join(d, "r.html"), "--svg-dir", os.path.join(d, "svg"))
        texts = [json.dumps(self.out), open(os.path.join(d, "r.html"), encoding="utf-8").read()]
        texts += [open(os.path.join(d, "svg", f), encoding="utf-8").read() for f in os.listdir(os.path.join(d, "svg"))]
        for text in texts:
            for secret in ("TOKEN123", "session=", "Private Page Title", "secret search", "/page/", "google.com", "watch?v=", "trackId"):
                self.assertNotIn(secret, text)

    def test_partial_data_note(self):
        notes = " ".join(self.rec["notes"])
        self.assertIn("Partial data: the data covers", notes)
        self.assertIn("90 days", notes)
        self.assertTrue(self.rec["partial"])
        self.assertNotIn("earlier months are empty", notes)  # the partial note already says it

    def test_firefox_and_safari_match_chrome(self):
        for kind in ("firefox", "safari"):
            c = cards_by_label(one(run_json(zip_of(F.browser(visits=self.visits, kind=kind), kind), "--year", str(YEAR)), "browser"))
            for label in ("Pages visited", "YouTube videos opened", "Your top sites", "Reddit communities you visited"):
                self.assertEqual(c[label], self.c[label], f"{kind}: {label}")

    def test_safari_real_schema_skips_redirects_and_failed_loads(self):
        # Real Safari History.db: redirect hops (sign-in pages, short links) and failed loads are rows too.
        ep = dt.datetime(2001, 1, 1, tzinfo=UTC)
        t = lambda h: (dt.datetime(YEAR, 5, 1, h, tzinfo=UTC) - ep).total_seconds()
        rows = [  # url, title, hour, load_successful, redirect_destination, origin
            ("https://www.youtube.com/watch?v=abcdefghijk", "(3) Good One - YouTube", 10, 1, None, 0),
            ("https://www.youtube.com/watch?v=abcdefghijk", "Good One - YouTube", 13, 1, None, 1),
            ("https://id.example.com/login?next=x", "Sign in", 11, 1, 99, 0),
            ("https://example.org/a", "A", 12, 0, None, 0),
            ("https://example.org/b", "B", 12, 1, None, 0)]

        def build(con):
            con.execute("create table history_items (id integer primary key, url text)")
            con.execute("create table history_visits (id integer primary key, history_item integer, visit_time real, "
                        "title text, load_successful boolean default 1, redirect_destination integer, origin integer default 0)")
            for i, (url, title, h, ok, red, origin) in enumerate(rows, 1):
                con.execute("insert into history_items values (?,?)", (i, url))
                con.execute("insert into history_visits (history_item, visit_time, title, load_successful, "
                            "redirect_destination, origin) values (?,?,?,?,?,?)", (i, t(h), title, ok, red, origin))
        rec = one(run_json(zip_of({"Safari/History.db": F._sqlite_bytes(build)}, "safari"), "--year", str(YEAR)), "browser")
        c = cards_by_label(rec)
        self.assertEqual(num(c["Pages visited"]["value"]), 3)  # two YouTube visits and example.org/b
        self.assertEqual([(i["name"], num(i["value"])) for i in c["Most rewatched"]["items"]], [("Good One", 2)])
        self.assertIn("other Apple devices", " ".join(rec["notes"]))
        self.assertNotIn("Chrome keeps", " ".join(rec["notes"]))

    def test_bare_history_file_and_alias(self):
        d = tmpdir()
        p = os.path.join(d, "History")
        with open(p, "wb") as f:
            f.write(next(iter(F.browser(visits=self.visits).values())))
        out = run_json(p, "--app", "chrome", "--year", str(YEAR))
        self.assertEqual(cards_by_label(one(out, "browser"))["Pages visited"], self.c["Pages visited"])

    def test_other_sqlite_named_history_is_a_clear_error(self):
        d = tmpdir()
        p = os.path.join(d, "History")
        con = sqlite3.connect(p)
        con.execute("create table notes (id integer, body text)")
        con.commit()
        con.close()
        r = run("wrapped.py", p, "--no-html", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("isn't a Chrome", r.stderr + r.stdout)

    def test_truncated_file_is_a_clear_error(self):
        data = next(iter(F.browser(visits=self.visits).values()))
        r = run("wrapped.py", zip_of({"Default/History": data[:5000]}), "--no-html", check=False)
        self.assertIn(r.returncode, (0, 1))
        self.assertNotIn("Traceback", r.stderr)

    def test_bad_rows_are_skipped(self):
        visits = [("https://www.youtube.com/watch?v=abcdefghijk", "Good One - YouTube", dt.datetime(YEAR, 5, 1, 20, tzinfo=UTC)),
                  ("http://[broken/", "x", dt.datetime(YEAR, 5, 1, 21, tzinfo=UTC)),
                  ("chrome://settings", "Settings", dt.datetime(YEAR, 5, 1, 22, tzinfo=UTC)),
                  ("https://www.youtube.com/watch?v=abcdefghijk", "Good One - YouTube", dt.datetime(YEAR, 5, 2, 20, tzinfo=UTC))]
        c = cards_by_label(one(run_json(zip_of(F.browser(visits=visits)), "--year", str(YEAR)), "browser"))
        self.assertEqual(c["YouTube videos opened"]["value"], "2")
        self.assertEqual(c["Most rewatched"]["items"][0]["name"], "Good One")


class AppleMusicLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = F.apple_music_library()
        doc = plistlib.loads(cls.files["Library.xml"].encode())
        cls.tracks = [t for t in doc["Tracks"].values() if not t.get("Podcast") and not t.get("Movie") and t.get("Play Count")]

    def test_counts_and_all_time_override(self):
        rec = one(run_json(zip_of(self.files), "--year", str(YEAR)), "apple_music")
        self.assertTrue(rec["headline"].startswith("All-time"))
        self.assertIn("covers all time, not 2026", " ".join(rec["notes"]))
        c = cards_by_label(rec)
        plays = sum(t["Play Count"] for t in self.tracks)
        self.assertEqual(num(c["Plays"]["value"]), plays)
        mins = round(sum(t["Play Count"] * t["Total Time"] for t in self.tracks) / 60000)
        self.assertIn(f"about {mins:,} minutes", c["Plays"]["sub"])
        self.assertIn(f"{len(self.tracks)} songs played", c["Plays"]["sub"])
        by_artist = collections.Counter()
        for t in self.tracks:
            by_artist[t["Artist"]] += t["Play Count"]
        self.assertEqual([(i["name"], num(i["value"])) for i in c["Top artists"]["items"]], by_artist.most_common(5))
        top = sorted(self.tracks, key=lambda t: (-t["Play Count"], t["Name"]))[0]
        self.assertTrue(c["Top songs"]["items"][0]["name"].startswith(top["Name"]))
        skips = sum(t.get("Skip Count", 0) for t in self.tracks)
        self.assertEqual(num(c["Skips"]["value"]), skips)
        self.assertNotIn("Since", c)
        self.assertIsNone(rec["days_covered"])
        self.assertNotIn("Episode 12", json.dumps(rec))  # podcasts left out

    def test_csv_wins_over_library(self):
        files = dict(F.apple_music(), **self.files)
        c = cards_by_label(one(run_json(zip_of(files), "--year", str(YEAR)), "apple_music"))
        self.assertIn("Minutes listened", c)
        self.assertNotIn("Plays", c)

    def test_other_plist_xml_is_ignored(self):
        files = {"Info.xml": plistlib.dumps({"CFBundleName": "Something"}).decode()}
        r = run("wrapped.py", zip_of(files), "--no-html", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)


class PartialData(unittest.TestCase):
    def test_full_year_has_no_partial_note(self):
        rec = one(run_json(zip_of(F.netflix_full()), "--year", str(YEAR)), "netflix")
        self.assertFalse(rec["partial"])
        self.assertNotIn("Partial data", " ".join(rec["notes"]))

    def test_short_all_time_export_says_so(self):
        visits = [v for v in F.browser_visits(F.rng(5)) if v[2].date() >= dt.date(YEAR, 11, 20)]
        rec = one(run_json(zip_of(F.browser(visits=visits)), "--all-time"), "browser")
        self.assertIn("'all time' here means those days", " ".join(rec["notes"]))


if __name__ == "__main__":
    unittest.main()
