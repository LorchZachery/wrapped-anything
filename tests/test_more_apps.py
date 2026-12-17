"""The second batch of apps, each checked against numbers computed independently from the synthetic export."""
import collections
import csv
import datetime as dt
import io
import json
import os
import re
import unittest
import xml.etree.ElementTree as ET

import fakedata as F
from helpers import cards_by_label, run, run_json, tmpdir

YEAR = F.YEAR
UTC = dt.timezone.utc


def build(name, **kw):
    files = F.BUILDERS[name](**kw)
    return F.write_zip(os.path.join(tmpdir(), f"{name}.zip"), files), files


def one(out, app):
    rs = [r for r in out["recaps"] if r["app"] == app]
    assert len(rs) == 1, [r["app"] for r in out["recaps"]]
    return rs[0]


def num(s):
    return float(re.sub(r"[^\d.]", "", str(s).split(" ")[0]))


def rows_of(text):
    return list(csv.DictReader(io.StringIO(text)))


class Amazon(unittest.TestCase):
    def test_orders_items_and_spend(self):
        path, files = build("amazon")
        rows = [r for r in rows_of(next(iter(files.values()))) if r["Order Date"].startswith(str(YEAR)) and r["Order Status"] != "Cancelled"]
        orders = {r["Order ID"] for r in rows}
        items = sum(int(r["Quantity"]) for r in rows)
        spent = sum(float(r["Total Owed"]) for r in rows if r["Total Owed"] != "Not Available")
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "amazon"))
        self.assertEqual(c["Orders"]["value"], f"{len(orders)}")
        self.assertEqual(c["Orders"]["sub"], f"{items} items")
        self.assertEqual(c["You spent"]["value"], f"${spent:,.0f}" if spent >= 1000 else f"${spent:,.2f}")
        names = [i["name"] for i in c["Biggest buys"]["items"]]
        self.assertEqual(len(names), len(set(names)), "a product appears twice in Biggest buys")

    def test_addresses_and_payment_never_shown(self):
        path, _ = build("amazon")
        text = json.dumps(run_json(path, "--year", str(YEAR)))
        for secret in ("Main St", "Visa", "TBA000000", "Alex Doe"):
            self.assertNotIn(secret, text)

    def test_old_order_report(self):
        rows = [["01/05/26", "111-1", "Paper Towels", "Household", "$28.99", "1"],
                ["02/10/26", "111-2", "AA Batteries", "Electronics", "$17.99", "2"],
                ["02/11/26", "111-3", "AA Batteries", "Electronics", "$17.99", "1"]]
        p = F.write_zip(os.path.join(tmpdir(), "old.zip"),
                        {"01_Jan_2026_to_31_Dec_2026.csv": F.csv_text(["Order Date", "Order ID", "Title", "Category", "Item Total", "Quantity"], rows)})
        r = one(run_json(p, "--year", str(YEAR)), "amazon")
        c = cards_by_label(r)
        self.assertEqual(c["You spent"]["value"], "$64.97")
        self.assertIn("Top categories", c)
        self.assertTrue(any("no times" in n for n in r["notes"]))


class Uber(unittest.TestCase):
    def test_completed_rides_miles_fares(self):
        path, files = build("uber")
        rows = [r for r in rows_of(next(iter(files.values()))) if r["Begin Trip Time"].startswith(str(YEAR))]
        done = [r for r in rows if r["Trip or Order Status"] == "COMPLETED" and "EATS" not in r["Product Type"]]
        eats = [r for r in rows if r["Trip or Order Status"] == "COMPLETED" and "EATS" in r["Product Type"]]
        miles = sum(float(r["Distance (miles)"]) for r in done)
        fare = sum(float(r["Fare Amount"]) for r in done)
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "uber"))
        self.assertEqual(c["Rides"]["value"], str(len(done)))
        self.assertIn(f"{miles:,.0f} miles", c["Rides"]["sub"])
        self.assertEqual(c["Spent on rides"]["value"], f"${fare:,.2f}" if fare < 1000 else f"${fare:,.0f}")
        self.assertEqual(c["Uber Eats orders"]["value"], str(len(eats)))
        c2 = cards_by_label(one(run_json(path, "--year", str(YEAR), "--units", "km"), "uber"))
        self.assertIn(f"{miles * 1.609344:,.0f} km", c2["Rides"]["sub"])

    def test_addresses_never_shown(self):
        path, _ = build("uber")
        text = json.dumps(run_json(path, "--all-time"))
        self.assertNotIn("Main St", text)
        self.assertNotIn("Elm St", text)
        self.assertNotIn("39.7", text)


class Reddit(unittest.TestCase):
    def test_counts_subreddits_votes(self):
        path, files = build("reddit")
        com = [r for r in rows_of(files["export_alexdoe_20261216/comments.csv"]) if r["date"].startswith(str(YEAR))]
        posts = [r for r in rows_of(files["export_alexdoe_20261216/posts.csv"]) if r["date"].startswith(str(YEAR))]
        votes = rows_of(files["export_alexdoe_20261216/post_votes.csv"])
        subs = collections.Counter("r/" + r["subreddit"] for r in com + posts)
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "reddit"))
        self.assertEqual(c["Comments"]["value"], f"{len(com):,}")
        self.assertEqual(c["Posts"]["value"], f"{len(posts):,}")
        self.assertEqual(c["Your top subreddits"]["items"][0]["name"], subs.most_common(1)[0][0])
        up = sum(1 for v in votes if v["direction"] == "up")
        self.assertIn(f"{round(100 * up / len(votes))}% upvotes", c["Votes cast"]["sub"])
        self.assertNotIn("203.0.113.5", json.dumps(run_json(path, "--year", str(YEAR))))

    def test_youtube_comments_csv_is_not_reddit(self):
        p = F.write_zip(os.path.join(tmpdir(), "yt.zip"), {"Takeout/YouTube and YouTube Music/comments/comments.csv":
                                                          F.csv_text(["Comment ID", "Channel ID", "Comment create timestamp", "Comment Text", "Video ID"],
                                                                     [["1", "c", f"{YEAR}-01-01T00:00:00Z", "{}", "v"]])})
        out = run("detect.py", p, check=False)
        self.assertNotIn("Reddit", out.stdout)


class X(unittest.TestCase):
    def test_posts_replies_reposts_likes(self):
        path, files = build("x")
        tw = []
        for k in ("twitter-2026-12-16/data/tweets.js", "twitter-2026-12-16/data/tweets-part1.js"):
            tw += [t["tweet"] for t in json.loads(files[k].split("=", 1)[1])]
        tw = [t for t in tw if dt.datetime.strptime(t["created_at"], "%a %b %d %H:%M:%S %z %Y").year == YEAR]
        rt = [t for t in tw if t["full_text"].startswith("RT @")]
        rep = [t for t in tw if t not in rt and t.get("in_reply_to_status_id_str")]
        likes = sum(int(t["favorite_count"]) for t in tw if t not in rt)
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "x"))
        self.assertEqual(c["You posted"]["value"], f"{len(tw):,}")
        self.assertIn(f"{len(rep)} replies", c["You posted"]["sub"])
        self.assertIn(f"{len(rt)} reposts", c["You posted"]["sub"])
        self.assertEqual(c["Likes you got"]["value"], f"{likes:,}")
        self.assertEqual(c["Posts you liked"]["value"], "321")
        top = collections.Counter(t["in_reply_to_screen_name"] for t in rep).most_common(1)[0][0]
        self.assertEqual(c["Who you replied to most"]["items"][0]["name"], "@" + top)

    def test_dm_text_never_shown(self):
        path, _ = build("x")
        text = json.dumps(run_json(path, "--year", str(YEAR)))
        self.assertNotIn("see you there", text)
        self.assertNotIn("everything bagel", text)


class Telegram(unittest.TestCase):
    def test_full_export_counts_and_me(self):
        path, files = build("telegram")
        chats = files["DataExport_2026-12-16/result.json"]["chats"]["list"]
        msgs = [m for c in chats for m in c["messages"] if m["type"] == "message"
                and dt.datetime.fromtimestamp(int(m["date_unixtime"]), UTC).year == YEAR]
        mine = [m for m in msgs if m["from_id"] == "user42"]
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "telegram"))
        self.assertEqual(c["Messages"]["value"], f"{len(msgs):,}")
        self.assertEqual(c["Messages"]["sub"], f"{len(mine):,} sent · {len(msgs) - len(mine):,} received")
        stickers = sum(1 for m in mine if m.get("media_type") == "sticker")
        self.assertIn(f"{stickers} stickers", c["Said without typing"]["value"] + c["Said without typing"]["sub"])

    def test_single_chat_needs_me(self):
        path, _ = build("telegram", single=True)
        r = one(run_json(path, "--year", str(YEAR)), "telegram")
        self.assertTrue(any("--me" in n for n in r["notes"]))
        r = one(run_json(path, "--year", str(YEAR), "--me", "alex"), "telegram")
        self.assertIn("sent", cards_by_label(r)["Messages"]["sub"])

    def test_hide_names(self):
        path, _ = build("telegram")
        text = json.dumps(run_json(path, "--year", str(YEAR), "--hide-names"))
        for name in ("Sam Rivera", "Climbing crew", "Mom", "Jo", "Kai"):
            self.assertNotIn(f'"{name}', text)
        self.assertNotIn("on my way", text)


class Snapchat(unittest.TestCase):
    def test_chats_snaps_and_short_window_note(self):
        path, files = build("snapchat")
        chat = files["mydata~1702/json/chat_history.json"]
        msgs = [m for v in chat.values() for m in v if m["Media Type"] != "STATUS" and m["Created"].startswith(str(YEAR))]
        snaps = [m for v in files["mydata~1702/json/snap_history.json"].values() for m in v]
        r = one(run_json(path, "--year", str(YEAR)), "snapchat")
        c = cards_by_label(r)
        self.assertEqual(c["Chats"]["value"], f"{len(msgs):,}")
        self.assertEqual(c["Snaps"]["value"], f"{len(snaps):,}")
        self.assertTrue(any("month of snap history" in n for n in r["notes"]))
        self.assertNotIn("lol", json.dumps(r))

    def test_old_layout(self):
        path, files = build("snapchat", old=True)
        d = files["mydata~1702/json/chat_history.json"]
        n = sum(1 for k in d for m in d[k] if m["Media Type"] != "STATUS" and m["Created"].startswith(str(YEAR)))
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "snapchat"))
        self.assertEqual(c["Chats"]["value"], f"{n:,}")


class Facebook(unittest.TestCase):
    def test_messenger_including_e2ee_and_mojibake(self):
        path, files = build("facebook")
        n = sent = 0
        for k, v in files.items():
            if "/messages/inbox/" in k:
                for m in v["messages"]:
                    if m.get("is_unsent") or m.get("type") == "Call":
                        continue
                    if dt.datetime.fromtimestamp(m["timestamp_ms"] / 1000, UTC).year == YEAR:
                        n += 1
                        sent += F._moji("Alex Doe") == m["sender_name"]
        e2 = files["messenger-secure-storage/morgan_lee_10229.json"]["messages"]
        n += sum(1 for m in e2 if dt.datetime.fromtimestamp(m["timestamp"] / 1000, UTC).year == YEAR)
        sent += sum(1 for m in e2 if m["senderName"] == "Alex Doe" and dt.datetime.fromtimestamp(m["timestamp"] / 1000, UTC).year == YEAR)
        r = one(run_json(path, "--year", str(YEAR)), "facebook")
        c = cards_by_label(r)
        self.assertEqual(c["Messenger messages"]["value"], f"{n:,}")
        self.assertTrue(c["Messenger messages"]["sub"].startswith(f"{sent:,} sent"))
        names = [i["name"] for i in c["Top chats"]["items"]]
        self.assertIn("Renée Park", names)
        self.assertIn("Morgan Lee", names)
        self.assertNotIn("Café", json.dumps(r))

    def test_instagram_is_not_facebook(self):
        p = F.write_zip(os.path.join(tmpdir(), "ig.zip"), F.instagram())
        apps = [r["app"] for r in run_json(p, "--all-time")["recaps"]]
        self.assertNotIn("facebook", apps)
        p = F.write_zip(os.path.join(tmpdir(), "fb.zip"), F.facebook())
        apps = [r["app"] for r in run_json(p, "--all-time")["recaps"]]
        self.assertEqual(apps, ["facebook"])


class AppleMusic(unittest.TestCase):
    def test_plays_minutes_artists(self):
        path, files = build("apple_music")
        rows = rows_of(next(v for k, v in files.items() if "Play Activity" in k))
        plays = [r for r in rows if r["Event Type"] == "PLAY_END" and int(r["Play Duration Milliseconds"]) >= 30000
                 and r["Event Start Timestamp"].startswith(str(YEAR))]  # run_json forces --tz UTC
        ms = sum(int(r["Play Duration Milliseconds"]) for r in plays)
        top = collections.Counter()
        for r in plays:
            top[r["Container Artist Name"]] += int(r["Play Duration Milliseconds"])
        r = one(run_json(path, "--year", str(YEAR)), "apple_music")
        c = cards_by_label(r)
        self.assertEqual(c["Minutes listened"]["value"], f"{round(ms / 60000):,}")
        self.assertIn(f"{len(plays):,} plays", c["Minutes listened"]["sub"])
        self.assertEqual(c["Top artists"]["items"][0]["name"], top.most_common(1)[0][0])

    def test_daily_file_only(self):
        path, files = build("apple_music", daily_only=True)
        r = one(run_json(path, "--all-time"), "apple_music")
        c = cards_by_label(r)
        self.assertTrue(any("daily summary" in n for n in r["notes"]))
        self.assertIn("Which days you listen", c)
        self.assertEqual(c["Top artists"]["items"][0]["name"], "Velvet Harbor")


class AppleHealth(unittest.TestCase):
    def expected(self, files):
        root = ET.fromstring(files["apple_health_export/export.xml"].split("]>", 1)[1])
        per = collections.defaultdict(lambda: collections.defaultdict(float))
        wo = []
        for el in root:
            a = el.attrib
            if el.tag == "Record" and a.get("type") == "HKQuantityTypeIdentifierStepCount":
                d = a["startDate"][:10]
                per[d][a["sourceName"]] += float(a["value"])
            elif el.tag == "Workout" and a["startDate"].startswith(str(YEAR)):
                wo.append(a)
        steps = {d: max(v.values()) for d, v in per.items() if d.startswith(str(YEAR))}
        return steps, wo

    def test_steps_deduplicated_and_workouts(self):
        path, files = build("apple_health")
        steps, wo = self.expected(files)
        r = one(run_json(path, "--year", str(YEAR)), "apple_health")
        c = cards_by_label(r)
        self.assertEqual(c["Steps"]["value"], f"{round(sum(steps.values())):,}")
        self.assertEqual(c["Most steps in a day"]["value"], f"{round(max(steps.values())):,}")
        self.assertEqual(c["Workouts"]["value"], f"{len(wo)}")
        kinds = collections.Counter(a["workoutActivityType"].replace("HKWorkoutActivityType", "") for a in wo)
        self.assertEqual(c["Top workouts"]["items"][0]["name"], kinds.most_common(1)[0][0])
        self.assertIn("mi", c["Walked and ran"]["value"])
        self.assertTrue(any("2 devices" in n for n in r["notes"]))
        auto = json.loads(run("wrapped.py", path, "--year", str(YEAR), "--json", "--no-html").stdout)
        self.assertTrue(any("UTC-07:00" in n for n in one(auto, "apple_health")["notes"]))

    def test_localized_name_and_cut_off_file(self):
        files = F.apple_health(localized=True)
        p = F.write_zip(os.path.join(tmpdir(), "h.zip"), files)
        self.assertIn("Steps", cards_by_label(one(run_json(p, "--year", str(YEAR)), "apple_health")))
        x = files["apple_health_export/exportar.xml"]
        files["apple_health_export/exportar.xml"] = x[: len(x) * 2 // 3]
        p = F.write_zip(os.path.join(tmpdir(), "cut.zip"), files)
        r = one(run_json(p, "--all-time"), "apple_health")
        self.assertTrue(any("ends early" in n for n in r["notes"]))

    def test_sleep_ignores_in_bed(self):
        path, files = build("apple_health")
        r = one(run_json(path, "--year", str(YEAR)), "apple_health")
        hrs = num(cards_by_label(r)["Average sleep"]["value"])
        self.assertTrue(3 < hrs < 10, hrs)


class Privacy(unittest.TestCase):
    SECRET = "ZEBRA-SECRET-7781"

    def test_text_never_appears_in_any_output(self):
        sets = []
        fb = F.facebook()
        for k, v in fb.items():
            for m in (v.get("messages", []) if isinstance(v, dict) else []):
                m["content" if "content" in m else "text"] = self.SECRET
        sets.append(fb)
        tg = F.telegram()
        for c in tg["DataExport_2026-12-16/result.json"]["chats"]["list"]:
            for m in c["messages"]:
                m["text"] = self.SECRET
        sets.append(tg)
        sc = F.snapchat()
        for v in sc["mydata~1702/json/chat_history.json"].values():
            for m in v:
                m["Content"] = self.SECRET
        sets.append(sc)
        xx = {k: v.replace("see you there", self.SECRET).replace("everything bagel", self.SECRET) for k, v in F.x().items()}
        sets.append(xx)
        rd = {k: v.replace("worked great", self.SECRET) for k, v in F.reddit().items()}
        sets.append(rd)
        am = {k: v.replace("1 Main St Springfield", self.SECRET).replace("Visa - 1234", self.SECRET) for k, v in F.amazon().items()}
        sets.append(am)
        ub = {k: v.replace("100 Main St", self.SECRET) for k, v in F.uber().items()}
        sets.append(ub)
        for files in sets:
            d = tmpdir()
            p = F.write_zip(os.path.join(d, "x.zip"), files)
            out = run("wrapped.py", p, "--all-time", "--json", "-o", os.path.join(d, "w.html"), "--svg-dir", os.path.join(d, "svg"))
            self.assertNotIn(self.SECRET, out.stdout)
            for root, _, fs in os.walk(d):
                for f in fs:
                    if f.endswith(".zip"):
                        continue
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        self.assertNotIn(self.SECRET, fh.read(), f)

    def test_hide_names_on_new_chat_apps(self):
        cases = {"facebook": ["Renée", "Renu00e9e", "Book Club", "Dad", "Morgan Lee"],
                 "snapchat": ["sammy.r", "jojo22", "kai_m", "taylorbee"],
                 "x": ["pixelpat", "morgan_codes", "rivercity_news"]}
        for app, names in cases.items():
            path, _ = build(app)
            d = tmpdir()
            out = os.path.join(d, "w.html")
            r = run("wrapped.py", path, "--year", str(YEAR), "--hide-names", "-o", out, "--json")
            with open(out, encoding="utf-8") as f:
                page = f.read() + r.stdout
            for n in names:
                self.assertNotIn(n, page, (app, n))


class ReviewFixes(unittest.TestCase):
    def test_tz_offset_as_separate_argument(self):
        path, _ = build("telegram")
        out = run("wrapped.py", path, "--tz", "-07:00", "--year", str(YEAR), "--no-html")
        self.assertIn("UTC-07:00", out.stdout)

    def test_hide_names_scrubs_notes(self):
        path, _ = build("telegram")
        out = run("wrapped.py", path, "--hide-names", "--me", "Alexx", "--year", str(YEAR), "--json", "--no-html").stdout
        for n in ("Sam Rivera", "Kai", "Mom"):
            self.assertNotIn(n, out)
        self.assertIn("No sender named", out)

    def test_amazon_2025_file_and_two_currencies(self):
        head = ["ASIN", "Order ID", "Order Date", "Ship Date", "Product Name", "Unit Price", "Unit Price Tax", "Total Amount",
                "Total Discounts", "Original Quantity", "Order Status", "Shipment Status", "Department", "Currency", "Payment Method Type"]
        rows = [["B1", "A1", f"{YEAR}-02-01T10:00:00Z", "", "Kettle", "30", "0", "30.00", "0", "1", "Closed", "Shipped", "Kitchen", "USD", "Visa - 9999"],
                ["B2", "A2", f"{YEAR}-02-02T10:00:00Z", "", "Mugs, Set of 4", "10", "0", "20.00", "0", "2", "Closed", "Shipped", "Kitchen", "USD", "Visa - 9999"],
                ["B3", "A3", f"{YEAR}-03-01T10:00:00Z", "", "Book", "12", "0", "12.00", "0", "1", "Closed", "Shipped", "Books", "EUR", "Visa - 9999"],
                ["B4", "A4", f"{YEAR}-03-02T10:00:00Z", "", "Lamp", "50", "0", "50.00", "0", "1", "Cancelled", "", "Home", "USD", "Visa - 9999"]]
        p = F.write_zip(os.path.join(tmpdir(), "a25.zip"), {"Your Orders/Your Amazon Orders/Order History.csv": F.csv_text(head, rows)})
        r = one(run_json(p, "--year", str(YEAR)), "amazon")
        c = cards_by_label(r)
        self.assertEqual(c["Orders"]["value"], "3")
        self.assertEqual(c["You spent"]["value"], "$50.00")
        self.assertIn("about $25.00 per order", c["You spent"]["sub"])
        self.assertIn("€12.00", c["You spent"]["sub"])
        self.assertEqual(c["Biggest buys"]["items"][0]["value"], "$30.00")
        self.assertEqual(c["Biggest buys"]["items"][1]["value"], "$10.00")
        self.assertNotIn("9999", json.dumps(r))

    def test_generic_never_uses_private_columns(self):
        rows = [[f"{YEAR}-0{1 + i % 9}-1{i % 9}", f"Item {i % 4}", r, "Visa - 4242", "1 Main St"] for i, r in enumerate(["5"] * 40)]
        p = F.write_zip(os.path.join(tmpdir(), "g.zip"), {"orders.csv": F.csv_text(["Date", "Item", "Price", "Payment Instrument Type", "Shipping Address"], rows)})
        text = json.dumps(run_json(p, "--app", "generic", "--year", str(YEAR)))
        self.assertNotIn("4242", text)
        self.assertNotIn("Main St", text)

    def test_x_hashtags_ignore_reposts(self):
        path, files = build("x")
        tw = []
        for k in ("twitter-2026-12-16/data/tweets.js", "twitter-2026-12-16/data/tweets-part1.js"):
            tw += [t["tweet"] for t in json.loads(files[k].split("=", 1)[1])]
        tags = collections.Counter(h["text"].lower() for t in tw if not t["full_text"].startswith("RT @")
                                   and dt.datetime.strptime(t["created_at"], "%a %b %d %H:%M:%S %z %Y").year == YEAR
                                   for h in t["entities"]["hashtags"])
        c = cards_by_label(one(run_json(path, "--year", str(YEAR)), "x"))
        self.assertEqual(c["Top hashtags"]["items"][0]["value"], f"{tags.most_common(1)[0][1]} times")

    def test_sleep_one_night_per_morning(self):
        path, files = build("apple_health")
        nights = {m.group(1) for m in re.finditer(r'endDate="(\d{4}-\d\d-\d\d)[^"]*" value="HKCategoryValueSleepAnalysisInBed', files["apple_health_export/export.xml"])}
        nights = {d for d in nights if d.startswith(str(YEAR))}
        auto = json.loads(run("wrapped.py", path, "--year", str(YEAR), "--json", "--no-html").stdout)
        c = cards_by_label(one(auto, "apple_health"))
        self.assertIn(f"over {len(nights)} nights", c["Average sleep"]["sub"])


class Aliases(unittest.TestCase):
    def test_app_aliases(self):
        path, _ = build("x")
        self.assertEqual([r["app"] for r in run_json(path, "--app", "twitter", "--year", str(YEAR))["recaps"]], ["x"])
        path, _ = build("facebook")
        self.assertEqual([r["app"] for r in run_json(path, "--app", "messenger", "--year", str(YEAR))["recaps"]], ["facebook"])


if __name__ == "__main__":
    unittest.main()
