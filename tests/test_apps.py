"""Each app's recap, checked against numbers computed independently from the synthetic export itself."""
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import unittest

import fakedata as F
from helpers import cards_by_label, run_json, tmpdir

YEAR = F.YEAR


def build(name, **kw):
    d = tmpdir()
    files = F.BUILDERS[name](**kw)
    path = F.write_zip(os.path.join(d, f"{name}.zip"), files)
    return path, files


def num(s):
    return float(re.sub(r"[^\d.]", "", str(s).split(" ")[0]))


def one(out, app):
    rs = [r for r in out["recaps"] if r["app"] == app]
    assert len(rs) == 1, [r["app"] for r in out["recaps"]]
    return rs[0]


class Netflix(unittest.TestCase):
    def test_full_activity_hours_and_shows(self):
        path, files = build("netflix")
        rows = list(csv.DictReader(io.StringIO(next(iter(files.values())))))
        real = [r for r in rows if not r["Supplemental Video Type"] and r["Start Time"].startswith(str(YEAR))]
        secs = sum(int(h) * 3600 + int(m) * 60 + int(s) for h, m, s in (r["Duration"].split(":") for r in real))
        shows = collections.Counter()
        for r in real:
            if ": Season" in r["Title"]:
                shows[r["Title"].split(":")[0]] += 1
        out = run_json(path, "--year", str(YEAR))
        c = cards_by_label(one(out, "netflix"))
        self.assertAlmostEqual(num(c["You watched"]["value"]), round(secs / 3600), delta=0.6)
        top = c["Top shows"]["items"][0]["name"]
        # Top show by hours should also be among the top 2 by episodes in this data
        self.assertIn(top, [k for k, _ in shows.most_common(2)])
        self.assertIn(f"{sum(shows.values())} episodes", c["You watched"]["sub"])
        self.assertTrue(any("trailers" in n for n in one(out, "netflix")["notes"]))
        self.assertTrue(any("Several profiles" in n for n in one(out, "netflix")["notes"]))

    def test_profile_filter(self):
        path, _ = build("netflix")
        out = run_json(path, "--year", str(YEAR), "--profile", "Kids")
        c = cards_by_label(one(out, "netflix"))
        self.assertEqual(c["You watched"]["value"], "22 minutes")

    def test_quick_csv_us_and_eu_dates_agree(self):
        p1, f1 = build("netflix_quick")
        p2, _ = build("netflix_quick", dmy=True)
        n = len(list(csv.DictReader(io.StringIO(next(iter(f1.values()))))))
        a = cards_by_label(one(run_json(p1, "--year", str(YEAR)), "netflix"))
        b = cards_by_label(one(run_json(p2, "--year", str(YEAR)), "netflix"))
        self.assertEqual(a["You watched"]["value"], f"{n} titles")
        self.assertEqual(a["You watched"]["value"], b["You watched"]["value"])
        self.assertEqual(a["By month"]["values"], b["By month"]["values"])
        # date-only data: weekday bars, not an hour heatmap
        self.assertIn("Which days you watch", a)


class YouTube(unittest.TestCase):
    def test_json_counts(self):
        path, files = build("youtube")
        items = next(iter(files.values()))
        vids = [i for i in items if i["header"] == "YouTube" and not i.get("details") and i["time"].startswith(str(YEAR))]
        music = [i for i in items if i["header"] == "YouTube Music" and i["time"].startswith(str(YEAR))]
        chans = collections.Counter(i["subtitles"][0]["name"] for i in vids if i.get("subtitles"))
        out = run_json(path, "--year", str(YEAR))
        yt = cards_by_label(one(out, "youtube"))
        self.assertEqual(yt["You watched"]["value"], f"{len(vids):,} videos")
        self.assertEqual(yt["Top channels"]["items"][0]["name"], chans.most_common(1)[0][0])
        ym = cards_by_label(one(out, "youtube_music"))
        self.assertEqual(ym["You played"]["value"], f"{len(music):,} songs")
        self.assertNotIn("Topic", ym["Top artists"]["items"][0]["name"])

    def test_html_matches_json(self):
        pj, _ = build("youtube")
        ph, _ = build("youtube", fmt="html")
        a = cards_by_label(one(run_json(pj, "--year", str(YEAR)), "youtube"))
        b = cards_by_label(one(run_json(ph, "--year", str(YEAR)), "youtube"))
        for k in ("You watched", "Top channels"):
            self.assertEqual(a[k], b[k], k)


class Spotify(unittest.TestCase):
    def test_extended_minutes_and_plays(self):
        path, files = build("spotify")
        rows = [r for part in files.values() for r in part if r["ts"].startswith(str(YEAR))]
        ms = sum(r["ms_played"] for r in rows)
        plays = sum(1 for r in rows if r["ms_played"] >= 30000)
        out = run_json(path, "--year", str(YEAR))
        c = cards_by_label(one(out, "spotify"))
        self.assertEqual(c["Minutes listened"]["value"], f"{ms / 60000:,.0f}")
        self.assertIn(f"{plays:,} plays", c["Minutes listened"]["sub"])
        music = [r for r in rows if r["master_metadata_track_name"]]
        top = collections.Counter()
        for r in music:
            top[r["master_metadata_album_artist_name"]] += r["ms_played"]
        self.assertEqual(c["Top artists"]["items"][0]["name"], top.most_common(1)[0][0])

    def test_all_time_has_years(self):
        path, _ = build("spotify")
        c = cards_by_label(one(run_json(path, "--all-time"), "spotify"))
        self.assertIn("Year by year", c)
        self.assertEqual(c["Year by year"]["labels"], [str(YEAR - 2), str(YEAR - 1), str(YEAR)])

    def test_account_data(self):
        path, files = build("spotify", extended=False)
        rows = [r for r in next(iter(files.values())) if r["endTime"].startswith(str(YEAR))]
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "spotify"))
        self.assertEqual(c["Minutes listened"]["value"], f"{sum(r['msPlayed'] for r in rows) / 60000:,.0f}")


class Strava(unittest.TestCase):
    def test_distance_uses_meters_column(self):
        path, files = build("strava")
        rows = list(csv.reader(io.StringIO(next(iter(files.values())))))
        head = rows[0]
        meters_idx = [i for i, h in enumerate(head) if h == "Distance"][1]
        elev_idx = head.index("Elevation Gain")
        km = sum(float(r[meters_idx]) for r in rows[1:]) / 1000
        elev = sum(float(r[elev_idx]) for r in rows[1:])
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "strava"))
        self.assertEqual(c["Activities"]["value"], str(len(rows) - 1))
        self.assertEqual(c["Distance"]["value"], f"{km:,.0f} km")
        self.assertEqual(c["Climbing"]["value"], f"{elev:,.0f} m")
        mi = cards_by_label(one(run_json(path, "--year", str(YEAR), "--units", "mi"), "strava"))
        self.assertEqual(mi["Distance"]["value"], f"{km * 1000 / 1609.344:,.0f} mi")


class Books(unittest.TestCase):
    def test_goodreads(self):
        path, _ = build("goodreads")
        r = one(run_json(path, "--year", str(YEAR)), "goodreads")
        c = cards_by_label(r)
        read = [b for i, b in enumerate(F.BOOKS) if i < 10]
        self.assertEqual(c["Books read"]["value"], "10")
        self.assertEqual(c["Books read"]["sub"], f"{sum(b[2] for b in read):,} pages")
        self.assertEqual(c["Longest book"]["value"], "Copper and Ash")
        self.assertEqual(c["Most-read authors"]["items"][0]["name"], "Mara Ellison")
        self.assertTrue(any("no 'Date Read'" in n for n in r["notes"]))

    def test_letterboxd(self):
        path, files = build("letterboxd")
        rows = list(csv.DictReader(io.StringIO(next(iter(files.values())))))
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "letterboxd"))
        self.assertEqual(c["Films logged"]["value"], str(len(rows)))
        names = [it["name"] for it in c["Highest rated"]["items"]]
        self.assertEqual(len(names), len(set(names)))


class Dating(unittest.TestCase):
    def test_tinder_totals(self):
        path, files = build("tinder")
        u = next(iter(files.values()))["Usage"]
        tot = lambda k: sum(v for d, v in u[k].items() if d.startswith(str(YEAR)))
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "tinder"))
        self.assertEqual(c["Swipes"]["value"], f"{tot('swipes_likes') + tot('swipes_passes'):,}")
        self.assertEqual(c["Matches"]["value"], f"{tot('matches'):,}")
        self.assertEqual(c["Right-swipe rate"]["value"], f"{100 * tot('swipes_likes') / (tot('swipes_likes') + tot('swipes_passes')):.0f}%")
        self.assertEqual(c["You opened Tinder"]["value"], f"{tot('app_opens'):,} times")
        self.assertEqual(c["Messages"]["sub"], f"{tot('messages_sent'):,} sent · {tot('messages_received'):,} received")
        # The 'matches you messaged' share is all-time only, so it is hidden for a single year
        self.assertNotIn("Matches you messaged", c)
        allc = cards_by_label(one(run_json(path, "--all-time"), "tinder"))
        self.assertIn("Matches you messaged", allc)

    def test_hinge(self):
        path, files = build("hinge")
        people = files["export/matches.json"]
        y = str(YEAR)
        likes = sum(1 for p in people for lk in p.get("like", []) if lk["timestamp"].startswith(y))
        matches = [p for p in people for m in p.get("match", []) if m["timestamp"].startswith(y)]
        first = sum(1 for p in matches if "like" not in p)
        met = sum(1 for p in people for w in p.get("we_met", []) if w["timestamp"].startswith(y))
        c = cards_by_label(one(run_json(path, "--year", y), "hinge"))
        self.assertEqual(c["Likes sent"]["value"], f"{likes:,}")
        self.assertEqual(c["Matches"]["value"], f"{len(matches):,}")
        self.assertEqual(c["Matches"]["sub"], f"{first:,} liked you first")
        self.assertEqual(c["We Met"]["value"], f"{met} dates")


class Social(unittest.TestCase):
    def test_instagram_dms_and_likes(self):
        path, files = build("instagram")
        y = str(YEAR)
        start = dt.datetime(YEAR, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000
        end = dt.datetime(YEAR + 1, 1, 1, tzinfo=dt.timezone.utc).timestamp() * 1000
        msgs = [m for k, v in files.items() if "inbox" in k for m in v["messages"] if start <= m["timestamp_ms"] < end]
        sent = sum(1 for m in msgs if m["sender_name"] == "Alex Morgan")
        likes = [lk for lk in files[[k for k in files if k.endswith("liked_posts.json")][0]]["likes_media_likes"]]
        c = cards_by_label(one(run_json(path, "--year", y), "instagram"))
        self.assertEqual(c["Direct messages"]["value"], f"{len(msgs):,}")
        self.assertEqual(c["Direct messages"]["sub"], f"{sent:,} sent · {len(msgs) - sent:,} received")
        self.assertEqual(c["Posts you liked"]["value"], f"{len(likes):,}")
        self.assertEqual(c["Accounts you liked most"]["items"][0]["name"],
                         collections.Counter(lk["title"] for lk in likes).most_common(1)[0][0])

    def test_instagram_new_like_format_same_result(self):
        a = cards_by_label(one(run_json(build("instagram")[0], "--year", str(YEAR)), "instagram"))
        b = cards_by_label(one(run_json(build("instagram", new_likes=True)[0], "--year", str(YEAR)), "instagram"))
        self.assertEqual(a["Posts you liked"], b["Posts you liked"])
        self.assertEqual(a["Accounts you liked most"], b["Accounts you liked most"])

    def test_instagram_repairs_names(self):
        d = tmpdir()
        files = F.instagram()
        key = [k for k in files if "inbox" in k][0]
        files[key]["title"] = F._moji("Zoë 😂")
        p = F.write_zip(os.path.join(d, "ig.zip"), files)
        c = cards_by_label(one(run_json(p, "--year", str(YEAR)), "instagram"))
        names = [it["name"] for it in c["Top chats"]["items"]] + [c["Top chats"]["note"]]
        self.assertFalse(any("Ã" in n or "ð" in n for n in names), names)

    def test_tiktok_old_and_new_agree(self):
        a_path, files = build("tiktok")
        b_path, _ = build("tiktok", new=False)
        data = next(iter(files.values()))
        n = sum(1 for v in data["Your Activity"]["Watch History"]["VideoList"] if v["Date"].startswith(str(YEAR)))
        a = cards_by_label(one(run_json(a_path, "--year", str(YEAR)), "tiktok"))
        b = cards_by_label(one(run_json(b_path, "--year", str(YEAR)), "tiktok"))
        self.assertEqual(a["Videos watched"]["value"], f"{n:,}")
        for k in ("Videos watched", "Videos liked", "Top searches", "Longest scroll"):
            self.assertEqual(a[k], b[k], k)

    def test_whatsapp_four_styles_agree(self):
        res = {}
        for style in ("android_us", "android_eu", "ios_us", "ios_de"):
            path, files = build("whatsapp", style=style)
            out = one(run_json(path, "--year", str(YEAR), "--me", "Alex"), "whatsapp")
            res[style] = cards_by_label(out)
        base = res["android_us"]
        for style, c in res.items():
            self.assertEqual(c["Messages"]["value"], base["Messages"]["value"], style)
            self.assertEqual(c["Who talks most"], base["Who talks most"], style)
            self.assertEqual(c["Messages by month"]["values"], base["Messages by month"]["values"], style)
            self.assertEqual(c["Photos, videos and voice notes"], base["Photos, videos and voice notes"], style)
        # independent count: lines that start a message from a person
        text = next(iter(F.whatsapp(style="android_us").values()))
        n = sum(1 for ln in text.splitlines() if re.match(r"^\d+/\d+/26, .* - (Alex|Sam Rivera): ", ln))
        self.assertEqual(base["Messages"]["value"], f"{n:,}")
        self.assertIn("(you)", "".join(it["name"] for it in base["Who talks most"]["items"]))

    def test_discord_old_and_new_agree(self):
        a_path, files = build("discord")
        b_path, _ = build("discord", new=False)
        n = sum(len(v) for k, v in files.items() if k.endswith("messages.json"))
        a = cards_by_label(one(run_json(a_path, "--year", str(YEAR)), "discord"))
        b = cards_by_label(one(run_json(b_path, "--year", str(YEAR)), "discord"))
        self.assertEqual(a["Messages sent"]["value"], f"{n:,}")
        for k in ("Messages sent", "Top servers", "Top DMs", "Top channels"):
            self.assertEqual(a[k], b[k], k)
        self.assertEqual(a["Top servers"]["items"][0]["name"], "Pixel Builders")
        self.assertEqual(a["Top DMs"]["items"][0]["name"], "riley#0")


class Generic(unittest.TestCase):
    def test_guessed_columns(self):
        path, files = build("generic")
        rows = list(csv.DictReader(io.StringIO(next(iter(files.values())))))
        r = one(run_json(path, "--year", str(YEAR)), "generic")
        c = cards_by_label(r)
        self.assertEqual(c["You logged"]["value"], f"{len(rows)} entries")
        self.assertEqual(c["Total price"]["value"], f"{sum(float(x['Price']) for x in rows):,.1f}")
        self.assertEqual(r["label"], "Coffee log")
        self.assertTrue(any("dates from 'Date'" in n for n in r["notes"]))

    def test_explicit_columns_and_errors(self):
        path, _ = build("generic")
        r = one(run_json(path, "--app", "generic", "--year", str(YEAR), "--title-col", "Cafe", "--title", "Coffee"), "generic")
        self.assertEqual(r["label"], "Coffee")
        from helpers import run
        p = run("wrapped.py", path, "--app", "generic", "--date-col", "Nope", "--no-html", check=False)
        self.assertEqual(p.returncode, 1)
        self.assertIn("Columns are", p.stderr)

    def test_json_list(self):
        d = tmpdir()
        p = os.path.join(d, "runs.json")
        with open(p, "w") as f:
            json.dump({"items": [{"when": f"{YEAR}-0{m}-0{d}T07:00:00Z", "route": "River loop", "distance": 5.2}
                                 for m in range(1, 10) for d in range(1, 4)]}, f)
        c = cards_by_label(one(run_json(p, "--year", str(YEAR)), "generic"))
        self.assertEqual(c["You logged"]["value"], "27 entries")


if __name__ == "__main__":
    unittest.main()
