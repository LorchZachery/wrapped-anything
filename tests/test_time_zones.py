"""Local times: a personal log's clock times stay as written, and the computer's zone keeps daylight saving."""
import datetime as dt
import json
import os
import subprocess
import sys
import unittest

from helpers import SCRIPTS, cards_by_label, tmpdir
from wrappedkit import get_tz


def wrapped(path, tz_env, *args):
    p = subprocess.run([sys.executable, os.path.join(SCRIPTS, "wrapped.py"), path, "--app", "generic", "--year", "2025",
                        "--json", "--no-html", *args], capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, TZ=tz_env, PYTHONIOENCODING="utf-8"))
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["recaps"][0]


class LocalTimes(unittest.TestCase):
    def setUp(self):
        self.csv = os.path.join(tmpdir(), "coffee.csv")
        with open(self.csv, "w", encoding="utf-8") as f:
            f.write("Date,Drink\n" + "".join(f"2025-{m:02d}-{d:02d} 07:30,Latte\n" for m in range(1, 13) for d in range(1, 26)))

    def peak_hours(self, recap):
        grid = cards_by_label(recap)["When you log things"]["grid"]
        return {h for row in grid for h, v in enumerate(row) if v}

    def test_generic_clock_times_are_not_shifted(self):
        for args in ([], ["--tz", "America/Denver"]):
            r = wrapped(self.csv, "America/Denver", *args)
            self.assertEqual(self.peak_hours(r), {7}, args)
            self.assertFalse(any("stored in the export" in n for n in r["notes"]), r["notes"])

    def test_local_zone_keeps_daylight_saving(self):
        old = os.environ.get("TZ")
        os.environ["TZ"] = "America/Denver"
        try:
            tz = get_tz("local")
        finally:
            os.environ.pop("TZ") if old is None else os.environ.update(TZ=old)
        self.assertEqual(dt.datetime(2025, 1, 15, 12, tzinfo=tz).utcoffset(), dt.timedelta(hours=-7))
        self.assertEqual(dt.datetime(2025, 7, 15, 12, tzinfo=tz).utcoffset(), dt.timedelta(hours=-6))


if __name__ == "__main__":
    unittest.main()
