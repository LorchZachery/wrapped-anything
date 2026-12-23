"""Ski season from a Garmin export or from watch laps in a CSV (made-up data)."""
import datetime as dt
import io
import json
import os
import struct
import unittest
import zipfile

from helpers import cards_by_label, run, run_json, tmpdir
from test_apps import one

ROWS = """start,place,descent_m,top_speed_mps
2026-01-10T17:09:09Z,Pine Peak,500,14.0
2026-01-10T17:40:00Z,Pine Peak,2,4.0
2026-01-10T18:00:00Z,Pine Peak,700,20.0
2026-01-17T16:30:00Z,Backcountry,300,8.0
2026-01-17T17:30:00Z,Backcountry,,8.0
"""
FIT0 = dt.datetime(1989, 12, 31, tzinfo=dt.timezone.utc)


def at(*a):
    return dt.datetime(*a, tzinfo=dt.timezone.utc)


def fit(start, laps, sport=13, sub=0, splits=(), hours=None):
    """A FIT file. laps: (minutes after start, descent m, m/s, low altitude, high altitude).
    splits: (split type, seconds, ascent m). hours: UTC offset stored in the file."""
    t0 = int((start - FIT0).total_seconds())

    def define(local, num, fields):
        return bytes([0x40 | local, 0, 0]) + struct.pack("<HB", num, len(fields)) + b"".join(bytes([f, n, 0x86]) for f, n in fields)

    body = define(0, 0, [(4, 4)]) + bytes([0]) + struct.pack("<I", t0)
    body += define(1, 20, [(253, 4), (5, 4)]) + b"".join(bytes([1]) + struct.pack("<II", t0 + i, i) for i in range(500))
    body += define(2, 19, [(2, 4), (22, 2), (111, 4), (113, 4), (114, 4)])
    for m, down, v, lo, hi in laps:
        body += bytes([2]) + struct.pack("<IHIII", t0 + m * 60, down, int(v * 1000), (lo + 500) * 5, (hi + 500) * 5)
    if splits:
        body += define(4, 312, [(0, 1), (2, 4), (13, 2)])
        body += b"".join(bytes([4]) + struct.pack("<BIH", k, s * 1000, up) for k, s, up in splits)
    if hours is not None:
        body += define(5, 34, [(253, 4), (5, 4)]) + bytes([5]) + struct.pack("<II", t0, t0 + int(hours * 3600))
    body += define(3, 18, [(2, 4), (5, 1), (6, 1), (7, 4)]) + bytes([3]) + struct.pack("<IBBI", t0, sport, sub, 7200 * 1000)
    return struct.pack("<BBHI4sH", 14, 0x20, 2132, len(body), b".FIT", 0) + body + b"\0\0"


def activity(i, start, kind, name, down, v, **kw):
    return dict({"activityId": i, "name": name, "activityType": kind, "startTimeGmt": start.timestamp() * 1000.0,
                 "elevationLoss": down * 100.0, "maxSpeed": v / 10}, **kw)


D1, D2, D3, D4, D5 = at(2026, 1, 10, 17), at(2026, 1, 17, 17), at(2026, 2, 1, 17), at(2026, 2, 2, 17), at(2026, 2, 3, 17)
ACTS = [activity(1, D1, "resort_skiing_snowboarding_ws", "Pine Peak Ski", 1200, 20.0),
        activity(2, D2, "backcountry_skiing_snowboarding_ws", "Secret County Backcountry Skiing", 300, 8.0),
        activity(3, D3, "resort_skiing_snowboarding_ws", "Mt Elm Ski Resort Ski", 4000, 15.0),
        activity(4, D4, "cross_country_skiing_ws", "Elm Nordic", 200, 5.0), activity(5, D5, "running", "Elm Running", 90, 4.0)]


def export(acts=ACTS, fits=()):
    inner = io.BytesIO()
    with zipfile.ZipFile(inner, "w") as z:
        for i, f in enumerate(fits):
            z.writestr(f"me_{i}.fit", f)
    path = os.path.join(tmpdir(), "garmin.zip")
    with zipfile.ZipFile(path, "w") as z:
        if acts:
            z.writestr("DI_CONNECT/DI-Connect-Fitness/me_0_summarizedActivities.json", json.dumps([{"summarizedActivitiesExport": acts}]))
        z.writestr("DI_CONNECT/DI-Connect-Uploaded-Files/UploadedFiles_0-_Part1.zip", inner.getvalue())
    return path


FITS = [fit(D1, [(0, 500, 14, 2000, 2500), (20, 3, 2, 2000, 2500), (40, 700, 20, 1800, 2500)]),
        fit(D2, [(5, 300, 8, 3000, 3300)], sub=37), fit(D5, [(0, 90, 4, 0, 90)], sport=1)]


class GarminExport(unittest.TestCase):
    def cards(self, path, *args):
        r = one(run_json(path, "--app", "ski", "--units", "mi", *args), "ski")
        return cards_by_label(r), " ".join(r["notes"]), json.dumps(r)

    def test_runs_from_fit_files(self):
        c, notes, _ = self.cards(export(ACTS[:2] + ACTS[3:], FITS))
        self.assertEqual((c["Days on snow"]["value"], c["Days on snow"]["sub"]), ("2 days", "3 runs"))
        self.assertEqual(c["Vertical skied"]["value"], "4,921 ft")
        self.assertEqual(c["Top speed"]["value"], "45 mph")
        self.assertEqual(c["Longest run"]["value"], "2,297 ft")
        self.assertNotIn("daily totals", notes)

    def test_daily_totals_only(self):
        c, notes, raw = self.cards(export())
        self.assertEqual((c["Days on snow"]["value"], c["Days on snow"]["sub"]), ("3 days", ""))
        self.assertEqual(c["Vertical skied"]["value"], "18,045 ft")
        self.assertEqual([i["name"] for i in c["Your mountains"]["items"]], ["Mt Elm", "Pine Peak", "Backcountry"])
        self.assertNotIn("Longest run", c)
        self.assertIn("3 ski days had daily totals only", notes)
        self.assertNotIn("Secret County", raw)

    def test_mixed_days_claim_no_run_total(self):
        c, notes, _ = self.cards(export(fits=FITS))
        self.assertEqual(c["Days on snow"]["sub"], "")
        self.assertEqual(c["Your mountains"]["items"][1]["value"], "3,937 ft · 2 runs")
        self.assertIn("1 ski day had daily totals only", notes)

    def test_one_lap_for_a_whole_day_is_not_a_run(self):
        c, notes, _ = self.cards(export(ACTS[:3], FITS + [fit(D3, [(0, 4000, 15, 2000, 2500)])]))
        self.assertEqual(c["Longest run"]["value"], "2,297 ft")
        self.assertIn("1 ski day had daily totals only", notes)

    def test_only_fit_files(self):
        c, _, _ = self.cards(export([], FITS))
        self.assertEqual((c["Days on snow"]["value"], c["Days on snow"]["sub"]), ("2 days", "3 runs"))

    def test_damaged_fit_keeps_the_day(self):
        c, notes, _ = self.cards(export(ACTS[:1], [FITS[0][:60] + b"\x07" * 40]))
        self.assertEqual(c["Days on snow"]["value"], "1 day")

    def test_each_day_keeps_its_own_local_time(self):
        alps = at(2026, 2, 11, 8, 4)  # 9:04 in the Alps, 1:04 am in Denver
        home = at(2026, 1, 10, 17)  # 10:00 in Denver
        fits = [fit(alps, [(0, 500, 14, 2000, 2500)]), fit(home, [(0, 500, 14, 2000, 2500)])]
        acts = [activity(1, alps, "resort_skiing", "Alp Ski", 500, 14, startTimeLocal=(alps.timestamp() + 3600) * 1000),
                activity(2, home, "resort_skiing", "Pine Peak Ski", 500, 14, startTimeLocal=(home.timestamp() - 7 * 3600) * 1000)]
        for tz in ("America/Denver", "UTC"):
            c, notes, _ = self.cards(export(acts, fits), "--tz", tz)
            self.assertIn("9:04 am, Alp", c["Earliest start"]["text"])
            self.assertIn("local to each place", notes)
            self.assertNotIn(tz, notes)
        c, _, _ = self.cards(export([], [fit(alps, [(0, 500, 14, 2000, 2500)], hours=1)]), "--tz", "America/Denver")
        self.assertIn("9:04 am", c["Earliest start"]["text"])  # from the FIT file alone

    def test_local_midnight_decides_the_day(self):
        t = at(2026, 1, 31, 23, 30)  # Feb 1, 8:30 am in Japan
        a = activity(1, t, "resort_skiing", "Yuki Ski", 500, 14, startTimeLocal=(t.timestamp() + 9 * 3600) * 1000)
        c, _, _ = self.cards(export([a], [fit(t, [(0, 500, 14, 2000, 2500)])]), "--tz", "America/Denver", "--from", "2026-02-01", "--to", "2026-02-01")
        self.assertEqual(c["Days on snow"]["value"], "1 day")

    def test_earliest_start_is_when_you_set_out(self):
        early = fit(D2, [(0, 0, 1, 3000, 3300), (150, 300, 8, 3000, 3300)], sub=37)  # 2.5 hours of climbing first
        c, _, _ = self.cards(export(ACTS[:2], [early]), "--tz", "America/Denver", "--from", "2026-01-17", "--to", "2026-01-17")
        self.assertIn("10:00 am, Backcountry", c["Earliest start"]["text"])

    def test_time_on_lifts(self):
        lap = [(0, 500, 14, 2000, 2500)]
        rides = [(28, 1200, 400), (28, 85, 6), (29, 600, 0), (28, 600, 300)]  # the 6 m one is standing around
        fits = [fit(D1, lap, splits=rides), fit(D2, lap, sub=37, splits=rides)]
        c, notes, _ = self.cards(export(ACTS[:2], fits))
        self.assertEqual((c["Time on lifts"]["value"], c["Time on lifts"]["sub"]), ("30 min", "2 rides · 25% of your resort time"))
        self.assertIn("Backcountry days have none", notes)
        c, _, _ = self.cards(export(ACTS[:3], fits))  # Mt Elm has no recording
        self.assertIn("on 1 of 2 resort days", c["Time on lifts"]["sub"])

    def test_no_lift_card_without_lift_data(self):
        c, notes, _ = self.cards(export(ACTS[:2], FITS))
        self.assertNotIn("Time on lifts", c)
        self.assertNotIn("lifts is", notes)

    def test_not_picked_unless_asked(self):
        self.assertNotIn("ski", [r["app"] for r in run_json(export())["recaps"]])

    def test_no_ski_days(self):
        self.assertIn("No downhill ski", run("wrapped.py", export(ACTS[3:]), "--app", "ski", "--no-html", check=False).stderr)


class LapsCsv(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tmpdir(), "ski-runs.csv")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(ROWS)

    def test_cards(self):
        r = one(run_json(self.path, "--units", "mi"), "ski")  # found without --app
        c = cards_by_label(r)
        self.assertEqual((c["Days on snow"]["value"], c["Days on snow"]["sub"]), ("2 days", "3 runs"))
        self.assertEqual(c["Vertical skied"]["value"], "4,921 ft")
        self.assertIn("Sat, Jan 10, 2026", c["Biggest day"]["sub"])
        self.assertIn("4:30 pm", c["Earliest start"]["text"])
        self.assertIn("1 lap with under 50 m", " ".join(r["notes"]))
        self.assertIn("1 row had no readable", " ".join(r["notes"]))

    def test_offsets_and_lift_seconds(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("start,place,descent_m,top_speed_mps,lift_s\n2026-02-11T09:04:16+01:00,Alp,0,2,600\n"
                    "2026-02-11T09:40:00+01:00,Alp,500,14,3000\n2026-02-12T08:00:00-07:00,Backcountry,300,8,900\n"
                    "2026-02-13T10:00:00-07:00,Pine Peak,300,8,\n")
        c = cards_by_label(one(run_json(self.path, "--tz", "America/Denver", "--units", "mi"), "ski"))
        self.assertIn("8:00 am, Backcountry", c["Earliest start"]["text"])
        self.assertEqual((c["Time on lifts"]["value"], c["Time on lifts"]["sub"]), ("1 hr 0 min", "2 rides · on 1 of 2 resort days"))

    def test_metric(self):
        c = cards_by_label(one(run_json(self.path, "--app", "ski"), "ski"))
        self.assertEqual((c["Vertical skied"]["value"], c["Top speed"]["value"]), ("1,500 m", "72 km/h"))


if __name__ == "__main__":
    unittest.main()
