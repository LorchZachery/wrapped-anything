"""Apps with no adapter of their own: real export layouts from Kindle, Garmin, Google Fit and Slack go through
the generic path, and every number is checked against the synthetic files."""
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import unittest

import fakedata as F
from helpers import cards_by_label, run, run_json, tmpdir

YEAR = F.YEAR


def zip_of(name, **kw):
    files = F.BUILDERS[name](**kw)
    return F.write_zip(os.path.join(tmpdir(), f"{name}.zip"), files), files


def generic(out):
    [r] = [x for x in out["recaps"] if x["app"] == "generic"]
    return r


def hours(secs):
    return secs / 3600


def num(s):
    return float(re.sub(r"[^\d.]", "", s.split(" ")[0]))


class Kindle(unittest.TestCase):
    def test_reading_time_devices_and_page_flips(self):
        p, files = zip_of("kindle")
        rows = list(csv.DictReader(io.StringIO(files["Kindle/Kindle.Devices.ReadingSession/Kindle.Devices.ReadingSession.csv"])))
        r = generic(run_json(p, "--year", str(YEAR), "--unit", "reading session"))
        c = cards_by_label(r)
        secs = sum(int(x["total_reading_milliseconds"]) for x in rows) / 1000
        self.assertIn(f"across {len(rows)} reading sessions", c["Time spent on reading sessions"]["sub"])
        self.assertAlmostEqual(num(c["Time spent on reading sessions"]["value"]), round(hours(secs)), delta=1)
        self.assertEqual(c["Total number of page flips"]["value"], f"{sum(int(x['number_of_page_flips']) for x in rows):,}")
        dev = collections.Counter()
        for x in rows:
            dev[x["device_family"]] += int(x["total_reading_milliseconds"])
        self.assertEqual(c["Top device family"]["items"][0]["name"], dev.most_common(1)[0][0])
        self.assertFalse(any("Also found" in n for n in r["notes"]))  # one registration row is not worth naming
        self.assertNotIn("203.0.113.4", json.dumps(r))

    def test_file_picks_the_other_table(self):
        p, _ = zip_of("kindle")
        r = generic(run_json(p, "--all-time", "--file", "Registration"))
        self.assertEqual(r["events_total"], 1)


class Garmin(unittest.TestCase):
    def test_nested_activities_ms_and_distance(self):
        p, files = zip_of("garmin")
        acts = files["DI_CONNECT/DI-Connect-Fitness/user@example.com_0_summarizedActivities.json"][0]["summarizedActivitiesExport"]
        r = generic(run_json(p, "--year", str(YEAR), "--unit", "workout", "--amount-divide", "100000", "--amount-label", "km"))
        c = cards_by_label(r)
        self.assertIn(f"across {len(acts)} workouts", c["Time spent on workouts"]["sub"])
        self.assertAlmostEqual(num(c["Time spent on workouts"]["value"]), hours(sum(a["duration"] for a in acts) / 1000), delta=1)
        km = sum(a["distance"] for a in acts) / 100000
        self.assertAlmostEqual(num(c["Total distance"]["value"]), km, delta=0.1)
        self.assertTrue(c["Total distance"]["value"].endswith(" km"))
        kinds = collections.Counter()
        for a in acts:
            kinds[a["activityType"]] += a["duration"]
        self.assertEqual([i["name"] for i in c["Top activity type"]["items"]], [k for k, _ in kinds.most_common(5)])
        text = json.dumps(r)
        self.assertNotIn("39.7", text)  # coordinates are never used
        self.assertTrue(any("(milliseconds)" in n for n in r["notes"]))


class GoogleFit(unittest.TestCase):
    def test_one_session_per_file(self):
        p, files = zip_of("google_fit")
        r = generic(run_json(p, "--year", str(YEAR), "--unit", "workout"))
        c = cards_by_label(r)
        self.assertIn(f"across {len(files)} workouts", c["Time spent on workouts"]["sub"])
        secs = sum(float(v["duration"][:-1]) for v in files.values())
        self.assertAlmostEqual(num(c["Time spent on workouts"]["value"]), hours(secs), delta=1)
        self.assertTrue(any(f"{len(files)} files" in n for n in r["notes"]))


class Slack(unittest.TestCase):
    def setUp(self):
        self.p, self.files = zip_of("slack")
        self.msgs = [m for k, v in self.files.items() if "/" in k for m in v]

    def test_messages_by_person(self):
        r = generic(run_json(self.p, "--year", str(YEAR), "--unit", "message"))
        c = cards_by_label(r)
        self.assertEqual(c["You had"]["value"], f"{len(self.msgs):,} messages")
        who = collections.Counter(m["user_profile"]["real_name"] for m in self.msgs)
        self.assertEqual([(i["name"], num(i["value"])) for i in c["Top people"]["items"]],
                         [(k, float(v)) for k, v in who.most_common(5)])
        dates = sorted(dt.datetime.fromtimestamp(float(m["ts"]), dt.timezone.utc).date() for m in self.msgs)
        self.assertEqual(r["data_first"], dates[0].isoformat())

    def test_message_text_never_shown_and_names_hidden(self):
        d = tmpdir()
        out = run("wrapped.py", self.p, "--year", str(YEAR), "--tz", "UTC", "--json", "--hide-names", "-o", os.path.join(d, "p.html")).stdout
        page = open(os.path.join(d, "p.html"), encoding="utf-8").read()
        for text in (out, page):
            self.assertNotIn("SECRET-MESSAGE-TEXT", text)
            for _, name in F.SLACK_PEOPLE:
                self.assertNotIn(name, text)
        self.assertIn("Person 1", out)

    def test_detect_shows_the_mapping(self):
        out = run("detect.py", self.p, "--tz", "UTC").stdout
        self.assertIn("Proposed mapping", out)
        self.assertIn("person = 'user_profile.real_name'", out)
        self.assertIn("356 files", out)
        js = json.loads(run("detect.py", self.p, "--tz", "UTC", "--json").stdout)
        best = js["generic_plan"][0]
        self.assertEqual((best["date"], best["group"], best["person"], best["title"]), ("ts", "user_profile.real_name", True, None))


class Shapes(unittest.TestCase):
    def test_json_lines_and_js_wrapped(self):
        d = tmpdir()
        lines = "\n".join(json.dumps({"played_at": f"{YEAR}-03-{i % 28 + 1:02d}T20:00:00Z", "game": f"Game {i % 3}",
                                      "minutes_played": 30}) for i in range(60))
        p = F.write_zip(os.path.join(d, "x.zip"), {"history.jsonl": lines,
                                                   "data/log.js": "window.YTD.log.part0 = " + json.dumps([{"when": f"{YEAR}-01-01", "what": "x"}])})
        r = generic(run_json(p, "--year", str(YEAR)))
        c = cards_by_label(r)
        self.assertEqual(c["Time spent logging entries"]["value"], "30 hours")
        self.assertEqual(c["Top game"]["items"][0]["value"], "10 hours")

    def test_nothing_dated_is_a_clear_error(self):
        d = tmpdir()
        p = F.write_zip(os.path.join(d, "x.zip"), {"settings.json": {"theme": "dark", "items": [{"a": 1}, {"a": 2}]}})
        r = run("wrapped.py", p, "--no-html", check=False)
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
