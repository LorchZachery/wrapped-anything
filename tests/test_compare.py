"""Opt-in comparisons: nothing is sent without --compare, the preview matches what is sent,
only rounded buckets leave the computer, and cards follow the server's answer."""
import http.server
import json
import os
import threading
import unittest

import fakedata as F
from helpers import SCRIPTS, run, tmpdir
import sys

sys.path.insert(0, SCRIPTS)
import compare  # noqa: E402

YEAR = F.YEAR


class FakeServer(http.server.BaseHTTPRequestHandler):
    bodies = []
    answer = {}

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])).decode())
        FakeServer.bodies.append(body)
        out = dict(FakeServer.answer, ok=True, counted=body.get("contribute", False))
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def netflix_zip(**kw):
    d = tmpdir()
    return F.write_zip(os.path.join(d, "netflix.zip"), F.BUILDERS["netflix"](**kw)), d


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), FakeServer)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/v1/compare"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakeServer.bodies = []
        self.home = tmpdir()
        self.env = {"WRAPPED_STATS_URL": self.url, "WRAPPED_ANYTHING_HOME": self.home}

    def wrapped(self, *args):
        old = dict(os.environ)
        os.environ.update(self.env)
        try:
            p = run("wrapped.py", *args, "--json", "--no-html", "--tz", "UTC")
        finally:
            os.environ.clear()
            os.environ.update(old)
        return json.loads(p.stdout)

    def test_buckets_match_server(self):
        self.assertEqual([compare.bucket(x) for x in (0.5, 1, 1.24, 1.25, 8784)], [0, 1, 1, 2, 41])

    def test_nothing_sent_by_default_or_on_preview(self):
        path, _ = netflix_zip()
        out = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex")
        self.assertNotIn("compare_preview", out["recaps"][0])
        out = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare-preview")
        self.assertEqual(FakeServer.bodies, [])
        pv = out["recaps"][0]["compare_preview"]
        self.assertEqual(pv["source"], "netflix")
        self.assertEqual(pv["period"], str(YEAR))
        self.assertLessEqual(len(pv["titles"]), 10)
        self.assertFalse(os.path.exists(os.path.join(self.home, "install-id")))

    def test_send_matches_preview_and_has_only_buckets(self):
        path, _ = netflix_zip()
        pv = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare-preview")["recaps"][0]["compare_preview"]
        FakeServer.answer = {"total": {"n": 3, "top_pct": None}, "titles": [{"t": pv["titles"][0]["t"], "n": 3, "top_pct": None}],
                             "also": None, "thresholds": {"title": 100}}
        out = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare")
        self.assertEqual(len(FakeServer.bodies), 1)
        sent = FakeServer.bodies[0]
        self.assertEqual(set(sent), {"v", "source", "period", "metric", "total", "titles", "contribute", "dedupe"})
        self.assertEqual({k: sent[k] for k in pv}, pv)
        for t in sent["titles"]:
            self.assertEqual(set(t), {"t", "b"})
            self.assertIsInstance(t["b"], int)
        self.assertNotIn("Alex", json.dumps(sent))
        labels = [c["label"] for c in out["recaps"][0]["cards"]]
        self.assertIn("Early fan", labels)
        # the same computer gets the same dedupe hash for the same year
        self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare")
        self.assertEqual(FakeServer.bodies[0]["dedupe"], FakeServer.bodies[1]["dedupe"])

    def test_percentile_and_also_cards(self):
        path, _ = netflix_zip()
        pv = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare-preview")["recaps"][0]["compare_preview"]
        first = pv["titles"][0]["t"]
        FakeServer.answer = {"total": {"n": 900, "top_pct": 10},
                             "titles": [{"t": first, "n": 400, "top_pct": 3}],
                             "also": {"of": first, "others": [{"k": "parks and recreation", "share": 41}]}}
        out = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare")
        cards = {c["label"]: c for c in out["recaps"][0]["cards"]}
        self.assertEqual(cards[f"{first} watchers"]["value"], "Top 3%")
        self.assertTrue(any(c.get("value") == "Top 10%" for c in cards.values()))
        also = cards[f"People who love {first} also have"]
        self.assertEqual(also["items"][0]["name"], "Parks and Recreation")

    def test_kids_dropped_and_shared_account_needs_profile(self):
        FakeServer.answer = {"total": {"n": 1}, "titles": []}
        path, _ = netflix_zip()
        self.wrapped(path, "--year", str(YEAR), "--compare")  # Alex + Kids: kids dropped, one person left
        self.assertEqual(len(FakeServer.bodies), 1)
        self.assertNotIn("Moonbase Diner", json.dumps(FakeServer.bodies[0]))
        d = tmpdir()
        files = F.BUILDERS["netflix"]()
        k = next(iter(files))
        files[k] = files[k] + "Sam,%d-05-05 20:00:00,00:40:00,,Some Show: Season 1: Episode 1,,TV,,,US\r\n" % YEAR
        out = self.wrapped(F.write_zip(os.path.join(d, "n.zip"), files), "--year", str(YEAR), "--compare")
        self.assertEqual(len(FakeServer.bodies), 1)
        self.assertTrue(any("--profile" in n for n in out["recaps"][0]["notes"]))

    def test_people_apps_are_never_compared(self):
        d = tmpdir()
        z = F.write_zip(os.path.join(d, "wa.zip"), F.BUILDERS["whatsapp"]())
        out = self.wrapped(z, "--compare")
        self.assertEqual(FakeServer.bodies, [])
        self.assertTrue(any("only for" in n for n in out["recaps"][0]["notes"]))

    def test_custom_range_is_refused(self):
        path, _ = netflix_zip()
        out = self.wrapped(path, "--from", f"{YEAR}-03-01", "--to", f"{YEAR}-05-01", "--profile", "Alex", "--compare")
        self.assertEqual(FakeServer.bodies, [])
        self.assertTrue(any("whole year" in n for n in out["recaps"][0]["notes"]))

    def test_server_down_is_a_warning(self):
        path, _ = netflix_zip()
        self.env["WRAPPED_STATS_URL"] = "http://127.0.0.1:9/v1/compare"
        out = self.wrapped(path, "--year", str(YEAR), "--profile", "Alex", "--compare")
        self.assertTrue(any("Couldn't reach" in w for w in out["warnings"]))

    def test_netflix_baseline_card(self):
        s = {"titles": [{"t": "bridgerton", "b": 20, "_v": 42.0}]}
        c = compare.baseline_cards("netflix", s)
        self.assertIn("1.4 billion hours of Bridgerton", c[0]["text"])
        self.assertIn("42 hours", c[0]["text"])


if __name__ == "__main__":
    unittest.main()
