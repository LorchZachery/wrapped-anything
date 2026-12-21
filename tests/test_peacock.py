"""Peacock: peacock-watched.csv made by scripts/collect/peacock.js from the user's own show pages. Numbers are
checked against totals computed here from the same synthetic rows."""
import csv
import json
import os
import re
import subprocess
import unittest

from helpers import SCRIPTS, cards_by_label, run, run_json, tmpdir

COLS = ["show", "season", "episode", "episode_title", "runtime_minutes", "watched_percent", "show_episodes"]


def rows():
    out = []
    for s in range(1, 3):                       # The Office: 2 seasons x 10 episodes, all finished
        for e in range(1, 11):
            out.append(["The Office", s, e, f"Office {s}-{e}", 22, 98, 20])
    for e in range(1, 11):                      # the extended cuts: 8 finished, 2 left early
        out.append(["The Office: Superfan Episodes", 1, e, f"Ext {e}", 30, 99 if e <= 8 else 10, ""])
    for e in range(1, 6):                       # a show half watched, one longer finale
        out.append(["Community", 1, e, f"C {e}", 21 if e < 5 else 50, 100 if e < 4 else 40, 25])
    out.append(["Community", 1, 1, "C 1", 21, 100, 25])   # a duplicate row counts once
    return out


def write(path, data, cols=COLS):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(data)
    return path


class PeacockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = write(os.path.join(tmpdir(), "peacock-watched.csv"), rows())
        cls.out = run_json(cls.path)
        cls.recap = [r for r in cls.out["recaps"] if r["app"] == "peacock"][0]
        cls.cards = cards_by_label(cls.recap)

    def test_detected_and_all_time(self):
        self.assertEqual(self.recap["headline"], "All-time Peacock Wrapped")
        p = run("detect.py", self.path)
        self.assertIn("Peacock", p.stdout)
        self.assertIn("no dates (all time)", p.stdout)
        self.assertNotIn("2000", p.stdout)
        self.assertFalse(any("2000" in n for n in self.recap["notes"]), self.recap["notes"])

    def test_hours_and_episodes(self):
        uniq = {}
        for r in rows():
            uniq[(r[0], r[1], r[2])] = r
        minutes = sum(r[4] * min(r[5], 100) / 100 for r in uniq.values())
        finished = sum(1 for r in uniq.values() if r[5] >= 90)
        c = self.cards["Hours watched"]
        self.assertEqual(c["value"], str(round(minutes / 60)))
        self.assertIn(f"{finished} episodes finished", c["sub"])
        self.assertIn("2 shows", c["sub"])          # the two Office versions are one show

    def test_versions_merged(self):
        top = self.cards["Top shows"]["items"]
        self.assertEqual(top[0]["name"], "The Office")
        self.assertEqual([i["name"] for i in top], ["The Office", "Community"])
        eps = {i["name"]: i["value"] for i in self.cards["Episodes finished"]["items"]}
        self.assertEqual(eps["The Office"], "28 episodes")
        self.assertIn("2 versions", self.cards["Rewatch energy"]["text"])
        self.assertTrue(any("counted together as The Office" in n for n in self.recap["notes"]))

    def test_left_early_and_longest(self):
        self.assertEqual(self.cards["Started and bailed"]["value"], "4")
        self.assertEqual(self.cards["Longest episode"]["value"], "50 min")
        self.assertIn("Community: C 5", self.cards["Longest episode"]["sub"])

    def test_finished_shows_need_totals(self):
        # The Office lists 20 episodes and all 20 regular ones are finished; Community lists 25 and isn't done
        names = [i["name"] for i in self.cards["Shows you finished"]["items"]]
        self.assertEqual(names, ["The Office"])

    def test_bad_rows_ignored_and_empty_file_errors(self):
        d = tmpdir()
        bad = write(os.path.join(d, "peacock-watched.csv"),
                    [["X", 1, 1, "", "abc", 50, ""], ["Y", 1, 1, "", 22, 0, ""], ["Z", 1, 1, "", 9999, 50, ""]])
        p = run("wrapped.py", bad, "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("no episodes with watch progress", p.stderr + p.stdout)

    def test_year_flag_note(self):
        out = run_json(self.path, "--year", "2026")
        rec = [r for r in out["recaps"] if r["app"] == "peacock"][0]
        self.assertTrue(any("covers all time" in n for n in rec["notes"]))


class CollectorTest(unittest.TestCase):
    """The browser collector is plain JavaScript; check that it parses and keeps its read-only promises."""

    def test_collector(self):
        with open(os.path.join(SCRIPTS, "collect", "peacock.js"), encoding="utf-8") as f:
            src = f.read()
        for word in ("collectShow", "continueWatching", "download", "reset", "peacock-watched.csv"):
            self.assertIn(word, src)
        self.assertNotRegex(src, r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket")   # nothing is sent anywhere
        header = re.search(r'const cols = \[(.*?)\]', src).group(1)
        self.assertEqual([c.strip().strip('"') for c in header.split(",")], COLS)
        try:
            p = subprocess.run(["node", "-e", "new Function(require('fs').readFileSync(process.argv[1], 'utf8'))",
                                os.path.join(SCRIPTS, "collect", "peacock.js")], capture_output=True, text=True, timeout=60)
        except FileNotFoundError:
            self.skipTest("node not installed")
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
