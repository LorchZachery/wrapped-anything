"""Low-level parsing: dates, durations, numbers, CSV sniffing, Meta mojibake, reading zips and folders."""
import datetime as dt
import io
import os
import unittest
import zipfile

from helpers import tmpdir
from wrappedkit import (Source, WrappedError, csv_rows, decode, dict_rows, fix_mojibake, get_tz, guess_dmy,
                        parse_duration, parse_epoch, parse_iso, parse_loose_date, to_float)

UTC = dt.timezone.utc


class Dates(unittest.TestCase):
    def test_iso_variants(self):
        want = dt.datetime(2026, 3, 4, 5, 6, 7, tzinfo=UTC)
        for s in ["2026-03-04T05:06:07Z", "2026-03-04 05:06:07", "2026-03-04T05:06:07.123Z", "2026-03-04 05:06:07 UTC",
                  "2026-03-04T05:06:07+00:00", "2026-03-04 05:06:07.123456789+00:00", "2026-03-04T05:06:07.000+0000"]:
            got = parse_iso(s)
            self.assertIsNotNone(got, s)
            self.assertEqual(got.replace(microsecond=0), want, s)
        self.assertEqual(parse_iso("2026-03-04 5:06"), dt.datetime(2026, 3, 4, 5, 6, tzinfo=UTC))
        self.assertEqual(parse_iso("2026-03-04T05:06:07-07:00").astimezone(UTC).hour, 12)
        self.assertEqual(parse_iso("2026-03-04"), dt.datetime(2026, 3, 4, tzinfo=UTC))
        for bad in ["", None, "yesterday", "2026-13-01", "2026-02-30 10:00", "12/31/23"]:
            self.assertIsNone(parse_iso(bad), bad)

    def test_loose_formats(self):
        cases = {
            "2023/01/15": (2023, 1, 15, 0, 0),
            "1/31/23": (2023, 1, 31, 0, 0),
            "31/01/2023": (2023, 1, 31, 0, 0),
            "31.01.23": (2023, 1, 31, 0, 0),
            "Jan 5, 2023, 3:04:05 PM": (2023, 1, 5, 15, 4),
            "Jan 5, 2023, 12:04:05 AM": (2023, 1, 5, 0, 4),
            "Jan 5, 2023, 12:04:05 PM": (2023, 1, 5, 12, 4),
            "5 Jan 2023": (2023, 1, 5, 0, 0),
            "Sun, 20 Jun 2021 03:08:16 GMT": (2021, 6, 20, 3, 8),
            "September 9, 2024 at 7:30 PM": (2024, 9, 9, 19, 30),
            "12/31/23, 9:15\u202fPM": (2023, 12, 31, 21, 15),
            "2/3/24 9:15 p.m.": (2024, 2, 3, 21, 15),
        }
        for s, (y, mo, d, h, mi) in cases.items():
            t, _ = parse_loose_date(s)
            self.assertIsNotNone(t, s)
            self.assertEqual((t.year, t.month, t.day, t.hour, t.minute), (y, mo, d, h, mi), s)

    def test_day_month_order(self):
        self.assertEqual(parse_loose_date("03/04/24", "dmy")[0].month, 4)
        self.assertEqual(parse_loose_date("03/04/24", "mdy")[0].month, 3)
        self.assertEqual(parse_loose_date("13/04/24", "mdy")[0].month, 4)  # impossible month: flips
        self.assertEqual(guess_dmy(["13/01/24", "02/01/24"]), "dmy")
        self.assertEqual(guess_dmy(["01/13/24", "02/01/24"]), "mdy")
        self.assertIsNone(guess_dmy(["01/02/24", "03/04/24"]))
        self.assertEqual(guess_dmy(["[25.12.23, 10:00:00] a: b"]), "dmy")

    def test_two_digit_years(self):
        self.assertEqual(parse_loose_date("1/2/69")[0].year, 2069)
        self.assertEqual(parse_loose_date("1/2/70")[0].year, 1970)

    def test_rejects_impossible(self):
        for bad in ["2/30/24", "13/13/2024", "25:00", "Foo 5, 2023", "2023/02/30", "Jan 5, 2023, 25:00:00"]:
            self.assertIsNone(parse_loose_date(bad)[0], bad)

    def test_epoch(self):
        self.assertEqual(parse_epoch(1700000000), dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC))
        self.assertEqual(parse_epoch("1700000000000"), dt.datetime(2023, 11, 14, 22, 13, 20, tzinfo=UTC))
        for bad in [None, "", "x", 0, -5, 1e30]:
            self.assertIsNone(parse_epoch(bad), bad)

    def test_tz(self):
        self.assertEqual(get_tz("UTC"), UTC)
        self.assertEqual(get_tz("-07:00").utcoffset(None), dt.timedelta(hours=-7))
        self.assertEqual(get_tz("+5:30").utcoffset(None), dt.timedelta(hours=5, minutes=30))
        self.assertIsNotNone(get_tz("local"))
        with self.assertRaises(WrappedError):
            get_tz("Mars/Olympus")


class Numbers(unittest.TestCase):
    def test_durations(self):
        self.assertEqual(parse_duration("01:02:03"), 3723)
        self.assertEqual(parse_duration("2:03"), 123)
        self.assertEqual(parse_duration("PT1H2M3S"), 3723)
        self.assertEqual(parse_duration("1h 2m"), 3720)
        self.assertEqual(parse_duration("45"), 45)
        self.assertEqual(parse_duration(12.5), 12.5)
        for bad in [None, "", "abc", -1]:
            self.assertIsNone(parse_duration(bad), bad)

    def test_floats(self):
        self.assertEqual(to_float("1,234.5"), 1234.5)
        self.assertEqual(to_float("1.234,5"), 1234.5)
        self.assertEqual(to_float("12,5"), 12.5)
        self.assertEqual(to_float(" 7 "), 7)
        self.assertIsNone(to_float(""))
        self.assertIsNone(to_float("n/a"))


class Text(unittest.TestCase):
    def test_mojibake_repair(self):
        broken = "caf\u00c3\u00a9 \u00f0\u009f\u0098\u0082"  # 'café 😂' as Meta writes it
        self.assertEqual(fix_mojibake(broken), "café 😂")
        self.assertEqual(fix_mojibake({"k\u00c3\u00a9": [broken]}), {"ké": ["café 😂"]})
        self.assertEqual(fix_mojibake("plain"), "plain")
        self.assertEqual(fix_mojibake("already ok é 😂"), "already ok é 😂")
        self.assertEqual(fix_mojibake("Ã"), "Ã")  # not valid UTF-8 bytes: unchanged

    def test_decode(self):
        self.assertEqual(decode("\ufeffhi".encode("utf-8")), "hi")
        self.assertEqual(decode("hé".encode("utf-16")), "hé")
        self.assertEqual(decode("hé".encode("cp1252")), "hé")

    def test_csv_sniff(self):
        self.assertEqual(csv_rows("a;b\n1;2\n"), [["a", "b"], ["1", "2"]])
        self.assertEqual(csv_rows("a\tb\n1\t2\n"), [["a", "b"], ["1", "2"]])
        self.assertEqual(csv_rows('a,b\n"x, y",2\n\n'), [["a", "b"], ["x, y", "2"]])
        head, rows = dict_rows([["Distance", "Time", "Distance"], ["5", "1", "5000"], ["6"]])
        self.assertEqual(head, ["Distance", "Time", "Distance #2"])
        self.assertEqual(rows[0]["Distance #2"], "5000")
        self.assertEqual(rows[1]["Time"], "")


class Sources(unittest.TestCase):
    def test_zip_nested_zip_folder_and_junk(self):
        d = tmpdir()
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            z.writestr("deep/file.json", "[]")
        with zipfile.ZipFile(os.path.join(d, "outer.zip"), "w") as z:
            z.writestr("a/b.csv", "x,y\n")
            z.writestr("__MACOSX/a/._b.csv", "junk")
            z.writestr("a/.DS_Store", "junk")
            z.writestr("parts/part2.zip", inner.getvalue())
        os.makedirs(os.path.join(d, "folder/sub"))
        with open(os.path.join(d, "folder/sub/c.txt"), "w") as f:
            f.write("hello")
        src = Source([os.path.join(d, "outer.zip"), os.path.join(d, "folder")])
        names = sorted(src.names())
        self.assertIn("outer.zip/a/b.csv", names)
        self.assertIn("outer.zip/parts/part2.zip/deep/file.json", names)
        self.assertIn("sub/c.txt", names)
        self.assertFalse(any("MACOSX" in n or "DS_Store" in n for n in names), names)
        self.assertEqual(src.read_json("outer.zip/parts/part2.zip/deep/file.json"), [])
        self.assertEqual(src.read_text("sub/c.txt"), "hello")

    def test_errors_are_friendly(self):
        d = tmpdir()
        with self.assertRaises(WrappedError):
            Source([os.path.join(d, "nope.zip")])
        bad = os.path.join(d, "bad.zip")
        with open(bad, "wb") as f:
            f.write(b"PK\x03\x04 this is not really a zip")
        with self.assertRaises(WrappedError):
            Source([bad])
        empty = os.path.join(d, "empty")
        os.makedirs(empty)
        with self.assertRaises(WrappedError):
            Source([empty])
        tj = os.path.join(d, "t.json")
        with open(tj, "w") as f:
            f.write('{"a": [1, 2')
        with self.assertRaises(WrappedError) as cm:
            Source([tj]).read_json("t.json")
        self.assertIn("cut off", str(cm.exception))

    def test_js_wrapped_json(self):
        d = tmpdir()
        p = os.path.join(d, "x.js")
        with open(p, "w") as f:
            f.write('window.YTD.tweets.part0 = [{"a": 1}];')
        self.assertEqual(Source([p]).read_json("x.js"), [{"a": 1}])


if __name__ == "__main__":
    unittest.main()
