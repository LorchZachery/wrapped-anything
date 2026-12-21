"""Synthetic data downloads in each app's real file format, for tests and the example recaps.

All names (shows, artists, people, servers) are made up. Run directly to build every example export:
    python3 tests/fakedata.py OUTDIR
"""
import csv
import datetime as dt
import io
import json
import os
import plistlib
import random
import sqlite3
import sys
import tempfile
import zipfile

UTC = dt.timezone.utc
YEAR = 2026


def rng(seed):
    return random.Random(seed)


def evening_time(r, day, peak=21, spread=3.0):
    h = int(r.gauss(peak, spread)) % 24
    return dt.datetime(day.year, day.month, day.day, h, r.randrange(60), r.randrange(60), tzinfo=UTC)


def days_of(year, r, p=0.7, start=None, end=None):
    d = start or dt.date(year, 1, 1)
    end = end or dt.date(year, 12, 15)
    while d <= end:
        if r.random() < p:
            yield d
        d += dt.timedelta(days=1)


def weighted(r, items, skew=1.3):
    ws = [1 / (i + 1) ** skew for i in range(len(items))]
    return r.choices(items, ws)[0]


def write_zip(path, files):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data if isinstance(data, (bytes, str)) else json.dumps(data, indent=1))
    return path


def csv_text(head, rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(head)
    w.writerows(rows)
    return buf.getvalue()


SHOWS = [("The Lantern House", 3), ("Salt & Static", 2), ("Ninth Precinct", 5), ("Moonbase Diner", 1),
         ("Glass Orchard", 2), ("Kitchen Wars: Coastal", 4), ("The Quiet Hour", 1), ("Paper Kingdoms", 2)]
FILMS = ["Northbound", "The Long Exposure", "Copper Sky", "Small Hours", "Fever Garden", "Tidewater", "Last Ferry Home"]


def netflix_full(r=None):
    r = r or rng(1)
    rows = []
    for d in days_of(YEAR, r, 0.62, dt.date(YEAR - 1, 11, 1)):
        for _ in range(r.choice([1, 1, 2, 3, 4])):
            t = evening_time(r, d, 21, 2)
            if r.random() < 0.8:
                show, seasons = weighted(r, SHOWS)
                title = f"{show}: Season {r.randint(1, seasons)}: Episode {r.randint(1, 10)}"
                secs = r.randint(1500, 3400)
            else:
                title, secs = r.choice(FILMS), r.randint(5400, 8000)
            dur = f"{secs // 3600:02d}:{secs % 3600 // 60:02d}:{secs % 60:02d}"
            rows.append(["Alex", t.strftime("%Y-%m-%d %H:%M:%S"), dur, "", title, "", "Apple iPhone 15", dur, dur, "US (United States)"])
            if r.random() < 0.1:
                rows.append(["Alex", t.strftime("%Y-%m-%d %H:%M:%S"), "00:00:31", "", title + " (Trailer)", "TRAILER", "Chrome PC", "", "", "US (United States)"])
    rows.append(["Kids", f"{YEAR}-03-03 16:00:00", "00:22:00", "", "Moonbase Diner: Season 1: Episode 2", "", "TV", "", "", "US"])
    head = ["Profile Name", "Start Time", "Duration", "Attributes", "Title", "Supplemental Video Type", "Device Type",
            "Bookmark", "Latest Bookmark", "Country"]
    return {"netflix-report/CONTENT_INTERACTION/ViewingActivity.csv": csv_text(head, rows)}


def netflix_quick(r=None, dmy=False):
    r = r or rng(2)
    rows = []
    for d in days_of(YEAR, r, 0.5):
        show, seasons = weighted(r, SHOWS)
        date = d.strftime("%d/%m/%Y") if dmy else f"{d.month}/{d.day}/{d.strftime('%y')}"
        rows.append([f"{show}: Season {r.randint(1, seasons)}: Episode {r.randint(1, 10)}", date])
    return {"NetflixViewingHistory.csv": csv_text(["Title", "Date"], rows)}


CHANNELS = ["Pixel Garden", "Hank's Workshop", "Ocean Lab", "Daily Dose of Maps", "Cozy Kitchen", "Retro Bytes",
            "Trail Notes", "Late Night Science"]
ARTISTS = ["The Velvet Coast", "Mira Sol", "Northern Static", "DJ Paperplane", "Juniper & the Owls", "Kofi Lane",
           "Glass Animals Club", "Ruby Arcade", "Sunset Committee", "Low Tide"]
SONGS = ["Golden Hour Drive", "Paper Moons", "Neon Rain", "Slow Burn", "Afterglow", "Northern Lights", "Hollow",
         "Static Hearts", "Wildflower", "Run It Back", "Blue Lines", "Echo Park"]


def youtube(r=None, fmt="json"):
    r = r or rng(3)
    items = []
    for d in days_of(YEAR, r, 0.8):
        for _ in range(r.randint(1, 9)):
            t = evening_time(r, d, 20, 4)
            if r.random() < 0.25:
                a = weighted(r, ARTISTS)
                items.append({"header": "YouTube Music", "title": f"Watched {r.choice(SONGS)}", "titleUrl": "https://music.youtube.com/watch?v=abc",
                              "subtitles": [{"name": f"{a} - Topic", "url": "https://www.youtube.com/channel/x"}],
                              "time": t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "products": ["YouTube"],
                              "activityControls": ["YouTube watch history"]})
                continue
            ch = weighted(r, CHANNELS)
            short = r.random() < 0.3
            vid = f"https://www.youtube.com/{'shorts/' if short else 'watch?v='}{r.randrange(10**9)}"
            it = {"header": "YouTube", "title": f"Watched {ch} video #{r.randint(1, 60)}", "titleUrl": vid,
                  "subtitles": [{"name": ch, "url": "https://www.youtube.com/channel/y"}],
                  "time": t.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z", "products": ["YouTube"], "activityControls": ["YouTube watch history"]}
            if r.random() < 0.03:
                it = {"header": "YouTube", "title": "Watched https://www.youtube.com/watch?v=gone", "titleUrl": "https://www.youtube.com/watch?v=gone",
                      "time": it["time"], "products": ["YouTube"]}
            if r.random() < 0.04:
                it["details"] = [{"name": "From Google Ads"}]
            items.append(it)
    if fmt == "json":
        return {"Takeout/YouTube and YouTube Music/history/watch-history.json": items}
    cells = []
    for it in items:
        t = dt.datetime.fromisoformat(it["time"].replace("Z", "+00:00")).astimezone(dt.timezone(dt.timedelta(hours=-7)))
        stamp = t.strftime("%b %-d, %Y, %-I:%M:%S %p") + " MST"
        sub = it.get("subtitles")
        link = f'<a href="{it["titleUrl"]}">{it["title"][8:]}</a>'
        chan = f'<br><a href="{sub[0]["url"]}">{sub[0]["name"]}</a>' if sub else ""
        det = "<b>Details:</b><br>&emsp;From Google Ads<br>" if it.get("details") else ""
        cells.append(f'<div class="outer-cell mdl-cell mdl-cell--12-col mdl-shadow--2dp"><div class="mdl-grid"><div class="header-cell mdl-cell mdl-cell--12-col"><p class="mdl-typography--title">{it["header"]}<br></p></div>'
                     f'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1">Watched\u00a0{link}{chan}<br>{stamp}<br></div>'
                     f'<div class="content-cell mdl-cell mdl-cell--6-col mdl-typography--body-1 mdl-typography--text-right"></div>'
                     f'<div class="content-cell mdl-cell mdl-cell--12-col mdl-typography--caption"><b>Products:</b><br>&emsp;YouTube<br>{det}</div></div></div>')
    page = "<html><head><style>body{}</style></head><body><div class=\"mdl-grid\">" + "".join(cells) + "</div></body></html>"
    return {"Takeout/YouTube and YouTube Music/history/watch-history.html": page}


def spotify(r=None, extended=True):
    r = r or rng(4)
    rows = []
    for d in days_of(YEAR, r, 0.9, dt.date(YEAR - 2, 1, 1) if extended else dt.date(YEAR - 1, 12, 20)):
        for _ in range(r.randint(3, 30)):
            t = evening_time(r, d, 17, 5)
            a = weighted(r, ARTISTS)
            s = weighted(r, SONGS, 0.8)
            ms = r.choice([r.randint(1000, 25000), r.randint(120000, 240000), r.randint(150000, 230000)])
            if extended:
                pod = r.random() < 0.06
                rows.append({"ts": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "platform": "ios", "ms_played": ms if not pod else ms * 8,
                             "conn_country": "US", "master_metadata_track_name": None if pod else s,
                             "master_metadata_album_artist_name": None if pod else a,
                             "master_metadata_album_album_name": None if pod else f"{a} LP",
                             "spotify_track_uri": None, "episode_name": "Episode 12" if pod else None,
                             "episode_show_name": "The Small Questions" if pod else None, "reason_start": "trackdone",
                             "reason_end": "trackdone", "shuffle": False, "skipped": ms < 30000, "offline": False,
                             "incognito_mode": False})
            else:
                rows.append({"endTime": t.strftime("%Y-%m-%d %H:%M"), "artistName": a, "trackName": s, "msPlayed": ms})
    if extended:
        half = len(rows) // 2
        return {"Spotify Extended Streaming History/Streaming_History_Audio_2024-2025_0.json": rows[:half],
                "Spotify Extended Streaming History/Streaming_History_Audio_2025-2026_1.json": rows[half:]}
    return {"Spotify Account Data/StreamingHistory_music_0.json": rows}


def strava(r=None):
    r = r or rng(5)
    head = ["Activity ID", "Activity Date", "Activity Name", "Activity Type", "Activity Description", "Elapsed Time",
            "Distance", "Max Heart Rate", "Relative Effort", "Commute", "Activity Private Note", "Activity Gear",
            "Filename", "Athlete Weight", "Bike Weight", "Elapsed Time", "Moving Time", "Distance", "Max Speed",
            "Average Speed", "Elevation Gain", "Elevation Loss", "Kudos"]
    rows = []
    i = 10**9
    for d in days_of(YEAR, r, 0.45):
        t = dt.datetime(d.year, d.month, d.day, r.choice([6, 7, 12, 17, 18]), r.randrange(60), r.randrange(60))
        typ = r.choices(["Run", "Ride", "Hike", "Walk"], [5, 3, 1, 1])[0]
        dist = {"Run": r.uniform(4000, 16000), "Ride": r.uniform(15000, 80000), "Hike": r.uniform(6000, 20000), "Walk": r.uniform(2000, 6000)}[typ]
        if typ == "Run" and d.month == 10 and d.day == 12:
            dist = 42300
        mov = dist / {"Run": 2.9, "Ride": 7.5, "Hike": 1.2, "Walk": 1.4}[typ]
        elev = dist * r.uniform(0.002, 0.03)
        name = {"Run": "Morning Run" if t.hour < 10 else "Evening Run", "Ride": "Lunch Ride", "Hike": "Afternoon Hike", "Walk": "Walk"}[typ]
        i += 1
        stamp = t.strftime("%b %-d, %Y, %-I:%M:%S %p")
        rows.append([i, stamp, name, typ, "", round(mov * 1.1), f"{dist / 1000:.2f}", "", "", "false", "", "", "", "", "",
                     f"{mov * 1.1:.1f}", f"{mov:.1f}", f"{dist:.1f}", "", "", f"{elev:.1f}", f"{elev:.1f}", r.randint(0, 25)])
    return {"export_12345/activities.csv": csv_text(head, rows)}


BOOKS = [("The Salt Road", "Mara Ellison", 412, 2019), ("Small Gods of Ohio", "Dev Patel-Reyes", 288, 2021),
         ("Winter Engines", "Mara Ellison", 356, 2022), ("A Field Guide to Leaving", "June Okafor", 198, 2018),
         ("Copper and Ash", "T. L. Brandt", 640, 2015), ("Seven Kitchens", "Lina Moreau", 240, 2023),
         ("The Night Ferry", "June Okafor", 310, 2020), ("Pocket Universe", "Sam Hollis", 176, 2024),
         ("Moths of the Old Quarter", "R. Castellan", 420, 1937), ("North of Quiet", "Mara Ellison", 380, 2025),
         ("Lighthouse Math", "Priya Raman", 262, 2016), ("The Long Table", "Lina Moreau", 300, 2019)]


def goodreads(r=None):
    r = r or rng(6)
    head = ["Book Id", "Title", "Author", "Author l-f", "Additional Authors", "ISBN", "ISBN13", "My Rating", "Average Rating",
            "Publisher", "Binding", "Number of Pages", "Year Published", "Original Publication Year", "Date Read", "Date Added",
            "Bookshelves", "Bookshelves with positions", "Exclusive Shelf", "My Review", "Spoiler", "Private Notes",
            "Read Count", "Owned Copies"]
    rows = []
    for i, (t, a, p, y) in enumerate(BOOKS):
        d = dt.date(YEAR, 1, 10) + dt.timedelta(days=i * 28 + r.randint(0, 10))
        shelf = "read" if i < 10 else "to-read"
        rows.append([1000 + i, t, a, "", "", '=""', '=""', r.choice([3, 4, 4, 5, 5]) if shelf == "read" else 0, "4.01", "Pub", "Paperback",
                     p, y, y, d.strftime("%Y/%m/%d") if shelf == "read" and i != 3 else "", d.strftime("%Y/%m/%d"), "", "", shelf, "", "", "", 1, 0])
    return {"goodreads_library_export.csv": csv_text(head, rows)}


def letterboxd(r=None):
    r = r or rng(7)
    films = [("Northbound", 2024), ("The Long Exposure", 1998), ("Copper Sky", 2026), ("Small Hours", 1974),
             ("Fever Garden", 2025), ("Tidewater", 2011), ("Last Ferry Home", 1956), ("Paper Moon Motel", 2003),
             ("Signal Fire", 2019), ("Gentle Machines", 2022)]
    rows = []
    for d in days_of(YEAR, r, 0.18):
        f, y = r.choice(films)
        rows.append([d.isoformat(), f, y, f"https://boxd.it/{r.randrange(10**6)}", r.choice(["", "2.5", "3", "3.5", "4", "4.5", "5"]),
                     r.choice(["", "", "", "Yes"]), "", d.isoformat()])
    return {"letterboxd-alex-2026-12-15-10-00-utc/diary.csv": csv_text(
        ["Date", "Name", "Year", "Letterboxd URI", "Rating", "Rewatch", "Tags", "Watched Date"], rows)}


def tinder(r=None):
    r = r or rng(8)
    usage = {k: {} for k in ["app_opens", "swipes_likes", "swipes_passes", "superlikes", "matches", "messages_sent", "messages_received", "advertising_id"]}
    msgs = []
    for d in days_of(YEAR, r, 0.75, dt.date(YEAR - 1, 9, 1)):
        k = d.isoformat()
        likes, passes = r.randint(0, 40), r.randint(0, 90)
        m = sum(1 for _ in range(likes) if r.random() < 0.06)
        usage["app_opens"][k] = r.randint(1, 12)
        usage["swipes_likes"][k] = likes
        usage["swipes_passes"][k] = passes
        usage["superlikes"][k] = 1 if r.random() < 0.05 else 0
        usage["matches"][k] = m
        usage["messages_sent"][k] = m * r.randint(0, 6)
        usage["messages_received"][k] = m * r.randint(0, 7)
        usage["advertising_id"][k] = "x"
        for j in range(m):
            sent = []
            for q in range(r.choice([0, 0, 1, 3, 6])):
                t = evening_time(r, d, 22, 2)
                sent.append({"to": 1, "from": "You", "message": "hey! how's your week going?", "sent_date": t.strftime("%a, %d %b %Y %H:%M:%S GMT")})
            msgs.append({"match_id": f"Match {len(msgs) + 1}", "messages": sent})
    data = {"Usage": usage, "Messages": msgs, "User": {"birth_date": "1998-01-01", "gender": "M"},
            "Purchases": {"subscription": [], "boost_usage": {"purchased": 0}}}
    return {"myData/data.json": data}


def hinge(r=None):
    r = r or rng(9)
    out = []
    def ts(t):
        return t.strftime("%Y-%m-%d %H:%M:%S")
    for d in days_of(YEAR, r, 0.55, dt.date(YEAR - 1, 10, 1)):
        for _ in range(r.randint(1, 6)):
            t = evening_time(r, d, 21, 2.5)
            p = {}
            roll = r.random()
            if roll < 0.55:
                p["like"] = [{"timestamp": ts(t), "like": [{"timestamp": ts(t), **({"comment": "Love that hike photo"} if r.random() < 0.4 else {})}]}]
                if r.random() < 0.2:
                    p["match"] = [{"timestamp": ts(t + dt.timedelta(hours=r.randint(1, 40)))}]
            elif roll < 0.75:
                p["match"] = [{"timestamp": ts(t)}]
            else:
                p["block"] = [{"block_type": "remove", "timestamp": ts(t)}]
            if "match" in p:
                mt = dt.datetime.fromisoformat(p["match"][0]["timestamp"])
                if r.random() < 0.7:
                    p["chats"] = [{"body": "Hi! What's the best taco spot you've found?", "timestamp": ts(mt + dt.timedelta(minutes=r.randint(5, 3000) * (q + 1)))}
                                  for q in range(r.randint(1, 12))]
                if r.random() < 0.15:
                    p["block"] = [{"block_type": "remove", "timestamp": ts(mt + dt.timedelta(days=4))}]
                if r.random() < 0.08:
                    p["we_met"] = [{"timestamp": ts(mt + dt.timedelta(days=10)), "did_meet_subject": "Yes", "was_my_type": True}]
            out.append(p)
    return {"export/matches.json": out, "export/user.json": {"profile": {"first_name": "Alex"}}}


PEOPLE_NAMES = ["Jordan Lee", "Sam Rivera", "Priya Shah", "Chris Okoye", "Taylor Kim", "Morgan Diaz", "Riley Chen"]


def _moji(s):
    """Encode like Meta does: UTF-8 bytes written as \\u00XX escapes."""
    return s.encode("utf-8").decode("latin-1")


def instagram(r=None, new_likes=False):
    r = r or rng(10)
    files = {}
    me = "Alex Morgan"
    for i, who in enumerate(PEOPLE_NAMES[:5] + ["Weekend Crew"]):
        parts = [{"name": me}] + ([{"name": who}] if who != "Weekend Crew" else [{"name": n} for n in PEOPLE_NAMES[:3]])
        msgs = []
        for d in days_of(YEAR, r, 0.5 / (i + 1) + 0.1):
            for _ in range(r.randint(1, 14)):
                t = evening_time(r, d, 20, 4)
                sender = r.choice([me, parts[1]["name"]])
                msgs.append({"sender_name": _moji(sender), "timestamp_ms": int(t.timestamp() * 1000),
                             "content": _moji("haha yes 😂 café later?"), "is_geoblocked_for_viewer": False})
        msgs.sort(key=lambda m: -m["timestamp_ms"])
        folder = who.lower().replace(" ", "") + f"_{1000 + i}"
        files[f"instagram-alex-2026-12-15/your_instagram_activity/messages/inbox/{folder}/message_1.json"] = {
            "participants": [{"name": _moji(p["name"])} for p in parts], "messages": msgs,
            "title": _moji(who), "is_still_participant": True, "thread_path": f"inbox/{folder}"}
    likes = []
    accts = ["natgeo_fan", "cozy.kitchen", "trailnotes", "pixel.garden", "jordanlee", "moonbase.diner"]
    for d in days_of(YEAR, r, 0.6):
        for _ in range(r.randint(1, 8)):
            t = evening_time(r, d, 21, 3)
            a = weighted(r, accts)
            if new_likes:
                likes.append({"timestamp": int(t.timestamp()), "media": [], "label_values": [
                    {"label": "URL", "value": "https://www.instagram.com/p/abc/"},
                    {"title": "Owner", "dict": [{"dict": [{"label": "URL", "value": f"https://www.instagram.com/{a}"},
                                                          {"label": "Name", "value": a.title()},
                                                          {"label": "Username", "value": a}]}]}], "fbid": "1"})
            else:
                likes.append({"title": a, "string_list_data": [{"href": "https://www.instagram.com/p/abc/", "value": "👍", "timestamp": int(t.timestamp())}]})
    files["instagram-alex-2026-12-15/your_instagram_activity/likes/liked_posts.json"] = likes if new_likes else {"likes_media_likes": likes}
    posts = [{"media": [{"uri": "media/posts/1.jpg", "creation_timestamp": int(dt.datetime(YEAR, m, 14, 18, tzinfo=UTC).timestamp()), "title": ""}]}
             for m in range(1, 13, 2)]
    files["instagram-alex-2026-12-15/your_instagram_activity/content/posts_1.json"] = posts
    files["instagram-alex-2026-12-15/your_instagram_activity/content/stories.json"] = {"ig_stories": [
        {"uri": "media/stories/1.jpg", "creation_timestamp": int(dt.datetime(YEAR, m, d, 20, tzinfo=UTC).timestamp()), "title": ""}
        for m in range(1, 13) for d in (3, 17)]}
    files["instagram-alex-2026-12-15/connections/followers_and_following/following.json"] = {"relationships_following": [
        {"title": "", "media_list_data": [], "string_list_data": [{"href": f"https://www.instagram.com/{a}", "value": a,
                                                                   "timestamp": int(dt.datetime(YEAR, 1 + i, 2, tzinfo=UTC).timestamp())}]}
        for i, a in enumerate(accts)]}
    return files


def tiktok(r=None, new=True):
    r = r or rng(11)
    watch, likes, search, logins = [], [], [], []
    for d in days_of(YEAR, r, 0.85):
        for _s in range(r.randint(1, 4)):
            t = evening_time(r, d, 22, 3)
            for _ in range(r.randint(5, 90)):
                t += dt.timedelta(seconds=r.randint(8, 70))
                watch.append({"Date": t.strftime("%Y-%m-%d %H:%M:%S") + (" UTC" if new else ""), "Link": f"https://www.tiktokv.com/share/video/{r.randrange(10**12)}/"})
                if r.random() < 0.08:
                    likes.append({"date": t.strftime("%Y-%m-%d %H:%M:%S"), "link": "https://www.tiktokv.com/share/video/1/"})
        if r.random() < 0.3:
            search.append({"Date": f"{d} 12:00:00", "SearchTerm": weighted(r, ["pasta recipe", "running shoes", "cat videos", "nyc apartments", "how to crochet"])})
        logins.append({"Date": f"{d} 08:00:00", "IP": "0.0.0.0", "DeviceModel": "iPhone", "NetworkType": "Wi-Fi"})
    watch.reverse()
    if new:
        data = {"Profile": {"Profile Info": {"ProfileMap": {"userName": "alex.example"}}},
                "Your Activity": {"Watch History": {"VideoList": watch}, "Like List": {"ItemFavoriteList": likes},
                                  "Searches": {"SearchList": search}, "Login History": {"LoginHistoryList": logins}},
                "Comment": {"Comments": {"CommentsList": [{"date": f"{YEAR}-05-05 10:00:00", "comment": "so good"}]}}}
        return {"TikTok_Data/user_data_tiktok.json": data}
    data = {"Activity": {"Video Browsing History": {"VideoList": watch}, "Like List": {"ItemFavoriteList": likes},
                         "Search History": {"SearchList": search}, "Login History": {"LoginHistoryList": logins}},
            "Profile": {"Profile Information": {"ProfileMap": {"userName": "alex.example"}}}}
    return {"user_data.json": data}


def whatsapp(r=None, style="android_us"):
    r = r or rng(12)
    me, other = "Alex", "Sam Rivera"
    lines = []
    if style.startswith("ios"):
        lines.append("[1/2/26, 9:00:00 AM] Sam Rivera: \u200eMessages and calls are end-to-end encrypted.")
    else:
        lines.append("1/2/26, 9:00 AM - Messages and calls are end-to-end encrypted. No one outside of this chat can read them.")
    for d in days_of(YEAR, r, 0.7):
        t = evening_time(r, d, 19, 4).replace(tzinfo=None)
        for _ in range(r.randint(1, 25)):
            t += dt.timedelta(minutes=r.randint(0, 20))
            who = r.choice([me, other, other])
            text = r.choice(["on my way 🚗", "lol 😂😂", "did you see the game?", "<Media omitted>", "sounds good 👍",
                             "what time tomorrow", "❤️", "ok see you there\nbring snacks"])
            if style == "android_us":
                stamp = f"{t.month}/{t.day}/{t.strftime('%y')}, {t.strftime('%-I:%M')}\u202f{t.strftime('%p')} - "
                lines.append(f"{stamp}{who}: {text}")
            elif style == "android_eu":
                stamp = f"{t.strftime('%d/%m/%Y')}, {t.strftime('%H:%M')} - "
                lines.append(f"{stamp}{who}: {text}")
            elif style == "ios_us":
                if text == "<Media omitted>":
                    text = "\u200eimage omitted"
                lines.append(f"[{t.month}/{t.day}/{t.strftime('%y')}, {t.strftime('%-I:%M:%S %p')}] {who}: {text}")
            elif style == "ios_de":
                if text == "<Media omitted>":
                    text = "\u200eBild weggelassen"
                lines.append(f"[{t.strftime('%d.%m.%y')}, {t.strftime('%H:%M:%S')}] {who}: {text}")
    txt = "\n".join(lines) + "\n"
    if style.startswith("ios"):
        return {"WhatsApp Chat - Sam Rivera/_chat.txt": txt}
    return {"WhatsApp Chat with Sam Rivera.txt": txt}


def discord(r=None, new=True):
    r = r or rng(13)
    files = {}
    root = "package/Messages" if new else "package/messages"
    index = {}
    chans = [("111", {"id": "111", "type": 0, "name": "general", "guild": {"id": "9", "name": "Pixel Builders"}}),
             ("112", {"id": "112", "type": 0, "name": "screenshots", "guild": {"id": "9", "name": "Pixel Builders"}}),
             ("113", {"id": "113", "type": 0, "name": "raids", "guild": {"id": "8", "name": "Night Shift Gaming"}}),
             ("114", {"id": "114", "type": 1, "recipients": ["1", "2"]}),
             ("115", {"id": "115", "type": 0, "name": "book-club", "guild": {"id": "7", "name": "Quiet Readers"}})]
    index = {"111": "general in Pixel Builders", "112": "screenshots in Pixel Builders", "113": "raids in Night Shift Gaming",
             "114": "Direct Message with riley#0", "115": "book-club in Quiet Readers"}
    for i, (cid, ch) in enumerate(chans):
        rows = []
        for d in days_of(YEAR, r, 0.5 / (i + 1) + 0.15):
            for _ in range(r.randint(1, 15)):
                t = evening_time(r, d, 22, 3)
                rows.append({"ID": str(r.randrange(10**17)), "Timestamp": t.strftime("%Y-%m-%d %H:%M:%S"), "Contents": "gg that was close",
                             "Attachments": "https://cdn.discordapp.com/x.png" if r.random() < 0.05 else ""})
        folder = f"{root}/c{cid}"
        files[f"{folder}/channel.json"] = ch
        if new:
            files[f"{folder}/messages.json"] = rows
        else:
            files[f"{folder}/messages.csv"] = csv_text(["ID", "Timestamp", "Contents", "Attachments"],
                                                       [[x["ID"], x["Timestamp"] + ".123000+00:00", x["Contents"], x["Attachments"]] for x in rows])
    files[f"{root}/index.json"] = index
    return files


def generic_csv(r=None):
    r = r or rng(14)
    rows = []
    for d in days_of(YEAR, r, 0.3):
        rows.append([d.isoformat(), r.choice(["Espresso", "Latte", "Cold brew", "Cappuccino"]),
                     weighted(r, ["Corner Cafe", "Bean There", "Grind House"]), f"{r.uniform(3, 7):.2f}"])
    return {"coffee-log.csv": csv_text(["Date", "Drink", "Cafe", "Price"], rows)}


PRODUCTS = [("Oat Milk Barista Edition, 32 fl oz (Pack of 6)", 21.48), ("USB-C Charging Cable 6ft, Braided, 2 Pack", 11.99),
            ("Paper Towels, Select-A-Size, 12 Double Rolls", 28.99), ("Wireless Earbuds with Charging Case, Bluetooth 5.3", 39.99),
            ("Dog Treats, Chicken Jerky, 24 oz", 18.47), ("Stainless Steel Water Bottle 32 oz - Insulated, Leak Proof", 24.95),
            ("Sourdough Starter Kit with Jar and Thermometer", 32.00), ("Ergonomic Office Chair with Lumbar Support, Mesh Back", 189.99),
            ("AA Batteries, 48 Count", 17.99), ("Coffee Beans Whole Bean Medium Roast, 2 lb Bag", 15.49)]


def amazon(r=None):
    r = r or rng(20)
    head = ["Website", "Order ID", "Order Date", "Purchase Order Number", "Currency", "Unit Price", "Unit Price Tax",
            "Shipping Charge", "Total Discounts", "Total Owed", "Shipment Item Subtotal", "Shipment Item Subtotal Tax", "ASIN",
            "Product Condition", "Quantity", "Payment Instrument Type", "Order Status", "Shipment Status", "Ship Date",
            "Shipping Option", "Shipping Address", "Billing Address", "Carrier Name & Tracking Number", "Product Name",
            "Gift Message", "Gift Sender Name", "Gift Recipient Contact Details", "Item Serial Number"]
    rows = []
    for d in days_of(YEAR, r, 0.18, dt.date(YEAR - 1, 10, 1)):
        oid = f"11{r.randrange(10)}-{r.randrange(10**7):07d}-{r.randrange(10**7):07d}"
        t = evening_time(r, d, 20, 4)
        for _ in range(r.choice([1, 1, 1, 2, 3])):
            name, price = weighted(r, PRODUCTS, 0.8)
            q = r.choice([1, 1, 1, 2])
            tax = round(price * q * 0.07, 2)
            status = "Closed" if r.random() > 0.04 else "Cancelled"
            rows.append(["Amazon.com", oid, t.strftime("%Y-%m-%dT%H:%M:%SZ") if r.random() < 0.5 else t.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                         "Not Applicable", "USD", f"{price:.2f}", f"{price * 0.07:.2f}", "0", "0", f"{price * q + tax:.2f}",
                         f"{price * q:.2f}", f"{tax:.2f}", "B0" + str(r.randrange(10**8)), "New", str(q), "Visa - 1234", status,
                         "Shipped" if status == "Closed" else "Not Available", t.strftime("%Y-%m-%dT%H:%M:%SZ"), "standard",
                         "Alex Doe 1 Main St Springfield", "Alex Doe 1 Main St Springfield", "AMZN_US(TBA000000)", name,
                         "Not Available", "Not Available", "Not Available", "Not Available"])
    rows.append(["Amazon.com", "112-0000000-0000001", f"{YEAR}-05-05T10:00:00Z", "", "USD", "Not Available", "", "", "",
                 "Not Available", "", "", "B0X", "New", "1", "", "Closed", "Shipped", "", "", "", "", "", "Gift Card Reload", "", "", "", ""])
    return {"Your Orders/Retail.OrderHistory.1/Retail.OrderHistory.1.csv": csv_text(head, rows)}


def uber(r=None):
    r = r or rng(21)
    head = ["City", "Product Type", "Trip or Order Status", "Request Time", "Begin Trip Time", "Begin Trip Lat", "Begin Trip Lng",
            "Begin Trip Address", "Dropoff Time", "Dropoff Lat", "Dropoff Lng", "Dropoff Address", "Distance (miles)",
            "Fare Amount", "Fare Currency"]
    rows = []
    fmt = lambda t: t.strftime("%Y-%m-%d %H:%M:%S +0000 UTC")
    for d in days_of(YEAR, r, 0.12):
        t = evening_time(r, d, 23, 4)
        city = weighted(r, ["Denver", "Chicago", "Austin"], 2)
        prod = weighted(r, ["UberX", "Comfort", "UberXL", "UberEATS Marketplace"], 1.5)
        status = "COMPLETED" if r.random() > 0.08 else r.choice(["CANCELED", "DRIVER_CANCELED"])
        miles = round(r.uniform(1, 14), 2)
        dur = dt.timedelta(minutes=miles * 2.5 + r.randint(2, 9))
        rows.append([city, prod, status, fmt(t - dt.timedelta(minutes=4)), fmt(t), "39.7", "-104.9", "100 Main St, Denver, CO",
                     fmt(t + dur), "39.8", "-104.8", "200 Elm St, Denver, CO", f"{miles:.2f}", f"{miles * 2.1 + 5:.2f}", "USD"])
    return {"Uber Data/Rider/trips_data.csv": csv_text(head, rows)}


SUBS = ["AskCooking", "denverbroncos", "personalfinance", "boardgames", "houseplants", "hiking"]


def reddit(r=None):
    r = r or rng(22)
    com, posts = [], []
    for d in days_of(YEAR, r, 0.5):
        for _ in range(r.randint(1, 5)):
            t = evening_time(r, d, 21, 3)
            body = r.choice(["[deleted]"] + ["I tried this last week and it worked great, thanks for posting."] * 30)
            com.append([f"k{r.randrange(10**6)}", "https://www.reddit.com/r/x/comments/a/b/c/", t.strftime("%Y-%m-%d %H:%M:%S UTC"),
                        "203.0.113.5", weighted(r, SUBS), "0", "https://www.reddit.com/r/x/comments/a/", "t1_x", body, ""])
        if r.random() < 0.08:
            t = evening_time(r, d, 19, 2)
            posts.append([f"p{r.randrange(10**6)}", "https://www.reddit.com/r/x/comments/p/", t.strftime("%Y-%m-%d %H:%M:%S UTC"),
                          "203.0.113.5", weighted(r, SUBS), "0", "My first sourdough loaf", "https://i.redd.it/x.jpg", ""])
    votes = [[f"t3_{i}", "https://www.reddit.com/r/x/", r.choice(["up"] * 9 + ["down"])] for i in range(400)]
    return {"export_alexdoe_20261216/comments.csv": csv_text(["id", "permalink", "date", "ip", "subreddit", "gildings", "link", "parent", "body", "media"], com),
            "export_alexdoe_20261216/posts.csv": csv_text(["id", "permalink", "date", "ip", "subreddit", "gildings", "title", "url", "body"], posts),
            "export_alexdoe_20261216/post_votes.csv": csv_text(["id", "permalink", "direction"], votes),
            "export_alexdoe_20261216/subscribed_subreddits.csv": csv_text(["subreddit"], [[s] for s in SUBS])}


def x(r=None):
    r = r or rng(23)
    tweets = []
    for d in days_of(YEAR, r, 0.45):
        for _ in range(r.randint(1, 4)):
            t = evening_time(r, d, 13, 4)
            kind = r.random()
            tw = {"id_str": str(r.randrange(10**18)), "created_at": t.strftime("%a %b %d %H:%M:%S +0000 %Y"),
                  "favorite_count": str(int(r.paretovariate(1.2)) - 1), "retweet_count": str(int(r.paretovariate(2)) - 1),
                  "full_text": "Hot take: the best bagel is everything bagel #breakfast",
                  "entities": {"hashtags": [{"text": r.choice(["breakfast", "Denver", "gamedev"])}] if r.random() < 0.3 else [],
                               "user_mentions": []}}
            if kind < 0.35:
                who = weighted(r, ["pixelpat", "morgan_codes", "rivercity_news"])
                tw["in_reply_to_status_id_str"] = "1"
                tw["in_reply_to_screen_name"] = who
                tw["full_text"] = f"@{who} totally agree"
            elif kind < 0.5:
                tw["full_text"] = "RT @rivercity_news: Road closures this weekend"
                tw["favorite_count"] = "0"
            tweets.append({"tweet": tw})
    dms = [{"dmConversation": {"conversationId": "100-200", "messages": [
        {"messageCreate": {"senderId": r.choice(["100", "200"]), "recipientId": "x", "text": "see you there",
                           "createdAt": evening_time(r, d, 20, 2).strftime("%Y-%m-%dT%H:%M:%S.000Z")}}
        for d in days_of(YEAR, r, 0.2)]}}]
    likes = [{"like": {"tweetId": str(i), "fullText": "nice", "expandedUrl": "https://x.com/i/web/status/1"}} for i in range(321)]
    js = lambda name, obj: f"window.YTD.{name}.part0 = " + json.dumps(obj, indent=1)
    half = len(tweets) // 2
    return {"twitter-2026-12-16/data/account.js": js("account", [{"account": {"accountId": "100", "username": "alexdoe"}}]),
            "twitter-2026-12-16/data/tweets.js": js("tweets", tweets[:half]),
            "twitter-2026-12-16/data/tweets-part1.js": "window.YTD.tweets.part1 = " + json.dumps(tweets[half:]),
            "twitter-2026-12-16/data/like.js": js("like", likes),
            "twitter-2026-12-16/data/direct-messages.js": js("direct_messages", dms)}


def telegram(r=None, single=False):
    r = r or rng(24)
    chats = []
    specs = [("Sam Rivera", "personal_chat", 1001), ("Climbing crew", "private_supergroup", None), ("Mom", "personal_chat", 1003)]
    for ci, (name, typ, other) in enumerate(specs):
        msgs, mid = [], 1
        if typ != "personal_chat":
            msgs.append({"id": mid, "type": "service", "date": f"{YEAR}-01-01T10:00:00", "date_unixtime": str(int(dt.datetime(YEAR, 1, 1, 10, tzinfo=UTC).timestamp())),
                         "actor": "Alex", "actor_id": "user42", "action": "create_group", "title": name, "text": "", "text_entities": []})
        for d in days_of(YEAR, r, 0.5 / (ci + 1) + 0.1):
            for _ in range(r.randint(1, 9)):
                mid += 1
                t = evening_time(r, d, 20, 3)
                mine = r.random() < 0.45
                sender = ("Alex", "user42") if mine else ((name, f"user{other}") if other else r.choice([("Jo", "user7"), ("Kai", "user8")]))
                m = {"id": mid, "type": "message", "date": t.strftime("%Y-%m-%dT%H:%M:%S"), "date_unixtime": str(int(t.timestamp())),
                     "from": sender[0], "from_id": sender[1], "text": "on my way 😂" if r.random() < 0.3 else
                     ["see ", {"type": "bold", "text": "you"}, " soon 👍"], "text_entities": []}
                if r.random() < 0.06:
                    m.update({"media_type": "sticker", "sticker_emoji": "🔥", "file": "stickers/s.webp", "text": ""})
                elif r.random() < 0.04:
                    m.update({"media_type": "voice_message", "file": "voice/v.ogg", "duration_seconds": 7, "text": ""})
                msgs.append(m)
        chats.append({"name": name, "type": typ, "id": 9000 + ci, "messages": msgs})
    if single:
        return {"ChatExport_2026-12-16/result.json": chats[0]}
    return {"DataExport_2026-12-16/result.json": {"about": "Here is the data you requested.",
                                                  "personal_information": {"user_id": 42, "first_name": "Alex"},
                                                  "chats": {"about": "chats", "list": chats}}}


def snapchat(r=None, old=False):
    r = r or rng(25)
    friends = ["sammy.r", "jojo22", "kai_m", "taylorbee"]
    chat, snaps = {}, {}
    for d in days_of(YEAR, r, 0.6):
        for _ in range(r.randint(1, 6)):
            f = weighted(r, friends)
            t = evening_time(r, d, 21, 3)
            sent = r.random() < 0.5
            chat.setdefault(f, []).append({"From": "alexdoe" if sent else f, "Media Type": r.choice(["TEXT"] * 8 + ["MEDIA", "STATUS"]),
                                           "Created": t.strftime("%Y-%m-%d %H:%M:%S UTC"), "Content": "lol" if r.random() < 0.7 else None,
                                           "Conversation Title": None, "IsSender": sent, "Created(microseconds)": int(t.timestamp() * 1000),
                                           "IsSaved": False, "Media IDs": ""})
    for d in days_of(YEAR, r, 0.9, dt.date(YEAR, 11, 16), dt.date(YEAR, 12, 15)):
        for _ in range(r.randint(1, 8)):
            f = weighted(r, friends)
            t = evening_time(r, d, 18, 4)
            sent = r.random() < 0.5
            snaps.setdefault(f, []).append({"From": "alexdoe" if sent else f, "Media Type": r.choice(["IMAGE", "VIDEO"]),
                                            "Created": t.strftime("%Y-%m-%d %H:%M:%S UTC"), "Conversation Title": None, "IsSender": sent,
                                            "Created(microseconds)": int(t.timestamp() * 1000)})
    if old:
        rec = [dict(From=m["From"], **{"Media Type": m["Media Type"], "Created": m["Created"]}) for v in chat.values() for m in v if not m["IsSender"]]
        snt = [{"To": k, "Media Type": m["Media Type"], "Created": m["Created"]} for k, v in chat.items() for m in v if m["IsSender"]]
        return {"mydata~1702/json/chat_history.json": {"Received Saved Chat History": rec, "Sent Saved Chat History": snt}}
    return {"mydata~1702/json/chat_history.json": chat, "mydata~1702/json/snap_history.json": snaps}


def _moji_obj(o):
    if isinstance(o, str):
        return _moji(o)
    if isinstance(o, list):
        return [_moji_obj(v) for v in o]
    if isinstance(o, dict):
        return {k: _moji_obj(v) for k, v in o.items()}
    return o


def facebook(r=None):
    r = r or rng(26)
    files = {}
    root = "facebook-alexdoe-2026-12-16/your_facebook_activity"
    threads = [("renee_123", ["Renée Park", "Alex Doe"], ""), ("bookclub_456", ["Alex Doe", "Jo", "Kai", "Renée Park"], "Book Club"),
               ("dad_789", ["Dad", "Alex Doe"], "")]
    for i, (tid, parts, title) in enumerate(threads):
        msgs = []
        for d in days_of(YEAR, r, 0.4 / (i + 1) + 0.1):
            for _ in range(r.randint(1, 7)):
                t = evening_time(r, d, 20, 3)
                m = {"sender_name": r.choice(parts), "timestamp_ms": int(t.timestamp() * 1000), "content": "Café at 7?", "is_geoblocked_for_viewer": False}
                if r.random() < 0.03:
                    m["is_unsent"] = True
                if r.random() < 0.02:
                    m.update({"type": "Call", "call_duration": 120})
                msgs.append(m)
        msgs.sort(key=lambda m: -m["timestamp_ms"])
        half = len(msgs) // 2
        for k, part in enumerate((msgs[:half], msgs[half:]), 1):
            files[f"{root}/messages/inbox/{tid}/message_{k}.json"] = _moji_obj(
                {"participants": [{"name": p} for p in parts], "messages": part, "title": title or parts[0], "is_still_participant": True,
                 "thread_path": f"inbox/{tid}"})
    posts = [{"timestamp": int(evening_time(r, d, 12, 3).timestamp()), "data": [{"post": "Great hike today"}], "title": "Alex Doe updated status."}
             for d in days_of(YEAR, r, 0.05)]
    files[f"{root}/posts/your_posts__check_ins__photos_and_videos_1.json"] = posts
    files[f"{root}/comments_and_reactions/comments.json"] = {"comments_v2": [
        {"timestamp": int(evening_time(r, d, 21, 2).timestamp()), "data": [{"comment": {"comment": "congrats!", "author": "Alex Doe"}}],
         "title": "Alex Doe commented on Jo's post."} for d in days_of(YEAR, r, 0.1)]}
    files[f"{root}/comments_and_reactions/likes_and_reactions_1.json"] = [
        {"timestamp": int(evening_time(r, d, 21, 2).timestamp()), "data": [{"reaction": {"reaction": r.choice(["LIKE", "LIKE", "LOVE", "HAHA"]), "actor": "Alex Doe"}}],
         "title": "Alex Doe liked Jo's post."} for d in days_of(YEAR, r, 0.3)]
    e2ee = {"participants": ["Alex Doe", "Morgan Lee"], "threadName": "Morgan Lee", "messages": [
        {"isUnsent": False, "media": [], "reactions": [], "senderName": r.choice(["Alex Doe", "Morgan Lee"]),
         "text": "running late", "timestamp": int(evening_time(r, d, 19, 2).timestamp() * 1000), "type": "text"}
        for d in days_of(YEAR, r, 0.3)]}
    files["messenger-secure-storage/morgan_lee_10229.json"] = e2ee
    return files


def apple_music(r=None, daily_only=False):
    r = r or rng(27)
    head = ["Apple Id Number", "Apple Music Subscription", "Build Version", "Client IP Address", "Content Name", "Content Provider",
            "Event Type", "Event Start Timestamp", "Event End Timestamp", "Media Duration In Milliseconds", "Media Type",
            "Play Duration Milliseconds", "Song Name", "Album Name", "Container Artist Name", "End Reason Type", "UTC Offset In Seconds"]
    rows, daily = [], {}
    for d in days_of(YEAR, r, 0.7):
        for _ in range(r.randint(2, 25)):
            artist, songs = weighted(r, AM_ARTISTS)
            song = r.choice(songs)
            t = evening_time(r, d, 18, 4)
            dur = r.randint(150000, 260000)
            played = dur if r.random() < 0.8 else r.randint(2000, 29000)
            rows.append(["1", "true", "x", "203.0.113.9", "", "", "PLAY_START", t.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "", str(dur), "AUDIO",
                         "0", song, "Album", artist, "", "-25200"])
            rows.append(["1", "true", "x", "203.0.113.9", "", "", "PLAY_END", t.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                         (t + dt.timedelta(milliseconds=played)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), str(dur), "AUDIO",
                         str(played), song, "Album", artist, "NATURAL_END_OF_TRACK" if played == dur else "TRACK_SKIPPED_FORWARDS", "-25200"])
            local = (t - dt.timedelta(hours=7)).strftime("%Y%m%d")
            k = (f"{artist} - {song}", local)
            daily[k] = (daily.get(k, (0, 0))[0] + played, daily.get(k, (0, 0))[1] + 1)
    out = {}
    if not daily_only:
        out["Apple Media Services information/Apple_Media_Services/Apple Music Activity/Apple Music Play Activity.csv"] = csv_text(head, rows)
    out["Apple Media Services information/Apple_Media_Services/Apple Music Activity/Apple Music - Play History Daily Tracks.csv"] = csv_text(
        ["Country", "Track Identifier", "Media type", "Date Played", "Hours", "Play Duration Milliseconds", "End Reason Type",
         "Source Type", "Play Count", "Skip Count", "Ignore For Recommendations", "Track Reference", "Track Description"],
        [["US", "1", "AUDIO", day, "18", str(ms), "NATURAL_END_OF_TRACK", "IPHONE", str(n), "0", "", "1", desc]
         for (desc, day), (ms, n) in sorted(daily.items())])
    return out


AM_ARTISTS = [("Velvet Harbor", ["Low Tide", "Glass Lungs", "Northern Static"]), ("The Paper Moons", ["Satellite Heart", "Bus Stop"]),
           ("Juniper Fox", ["Wildfire Season", "Quiet Roads"]), ("DJ Kettle", ["Steam"]), ("Marisol Vega", ["Siete", "Luna Llena"]),
           ("Hollow Pines", ["Cabin Fever"]), ("Neon Lanterns", ["Arcade Rain"])]


def apple_health(r=None, localized=False):
    r = r or rng(28)
    tz = dt.timezone(dt.timedelta(hours=-7))
    f = lambda t: t.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S %z")
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<!DOCTYPE HealthData [', '<!ELEMENT HealthData (ExportDate,Me,(Record|Workout)*)>',
           '<!ATTLIST HealthData locale CDATA #REQUIRED>', ']>', '<HealthData locale="en_US">',
           f' <ExportDate value="{YEAR}-12-16 09:00:00 -0700"/>',
           ' <Me HKCharacteristicTypeIdentifierDateOfBirth="1990-01-01" HKCharacteristicTypeIdentifierBiologicalSex="HKBiologicalSexNotSet"/>']
    for d in days_of(YEAR, r, 0.97):
        base = dt.datetime(d.year, d.month, d.day, 15, 0, tzinfo=UTC)  # 08:00 local
        for src, share in (("Alex’s iPhone", 0.8), ("Alex’s Apple Watch", 1.0)):
            for h in range(0, 12, 2):
                v = int(r.gauss(900, 300) * share) if r.random() < 0.9 else 0
                if v <= 0:
                    continue
                s = base + dt.timedelta(hours=h)
                out.append(f' <Record type="HKQuantityTypeIdentifierStepCount" sourceName="{src}" sourceVersion="17.0" unit="count" '
                           f'creationDate="{f(s)}" startDate="{f(s)}" endDate="{f(s + dt.timedelta(minutes=50))}" value="{v}"/>')
                out.append(f' <Record type="HKQuantityTypeIdentifierDistanceWalkingRunning" sourceName="{src}" unit="mi" '
                           f'creationDate="{f(s)}" startDate="{f(s)}" endDate="{f(s + dt.timedelta(minutes=50))}" value="{v * 0.00047:.4f}"/>')
        if r.random() < 0.5:
            s = base + dt.timedelta(hours=3)
            out.append(f' <Record type="HKQuantityTypeIdentifierFlightsClimbed" sourceName="Alex’s iPhone" unit="count" '
                       f'creationDate="{f(s)}" startDate="{f(s)}" endDate="{f(s)}" value="{r.randint(1, 12)}"/>')
        bed = dt.datetime(d.year, d.month, d.day, 5, 30, tzinfo=UTC) + dt.timedelta(minutes=r.randint(-60, 60))  # ~22:30 local, the night before
        t = bed
        for stage in ("Core", "Deep", "Core", "REM", "Core"):
            n = dt.timedelta(minutes=r.randint(40, 110))
            out.append(f' <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Alex’s Apple Watch" '
                       f'creationDate="{f(t + n)}" startDate="{f(t)}" endDate="{f(t + n)}" value="HKCategoryValueSleepAnalysisAsleep{stage}"/>')
            t += n
        out.append(f' <Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Alex’s iPhone" creationDate="{f(t)}" '
                   f'startDate="{f(bed)}" endDate="{f(t)}" value="HKCategoryValueSleepAnalysisInBed"/>')
        if r.random() < 0.4:
            kind = weighted(r, ["Running", "TraditionalStrengthTraining", "Cycling", "Yoga", "Hiking"])
            s = dt.datetime(d.year, d.month, d.day, 0, 0, tzinfo=UTC) + dt.timedelta(minutes=r.randint(0, 240))  # 17:00-21:00 local
            mins = r.uniform(20, 75)
            dist = mins / 9.5 if kind in ("Running", "Hiking") else (mins / 3.5 if kind == "Cycling" else 0)
            new_style = r.random() < 0.5
            attrs = (f'workoutActivityType="HKWorkoutActivityType{kind}" duration="{mins:.4f}" durationUnit="min" ' +
                     (f'totalDistance="{dist:.4f}" totalDistanceUnit="mi" totalEnergyBurned="{mins * 9:.1f}" totalEnergyBurnedUnit="Cal" ' if not new_style else "") +
                     f'sourceName="Alex’s Apple Watch" creationDate="{f(s)}" startDate="{f(s)}" endDate="{f(s + dt.timedelta(minutes=mins))}"')
            inner = ""
            if new_style:
                if dist:
                    inner += f'  <WorkoutStatistics type="HKQuantityTypeIdentifierDistanceWalkingRunning" startDate="{f(s)}" endDate="{f(s)}" sum="{dist:.4f}" unit="mi"/>\n'
                inner += f'  <WorkoutStatistics type="HKQuantityTypeIdentifierActiveEnergyBurned" startDate="{f(s)}" endDate="{f(s)}" sum="{mins * 9:.1f}" unit="Cal"/>\n'
                inner += '  <MetadataEntry key="HKIndoorWorkout" value="0"/>\n'
            out.append(f' <Workout {attrs}>\n{inner} </Workout>')
    out.append(' <ActivitySummary dateComponents="2026-01-01" activeEnergyBurned="400"/>')
    out.append('</HealthData>')
    name = "apple_health_export/exportar.xml" if localized else "apple_health_export/export.xml"
    return {name: "\n".join(out) + "\n", "apple_health_export/export_cda.xml": "<ClinicalDocument/>"}


BR_VIDEOS = [("dQw4w9WgXc1", "Lo-fi Beats to Study To"), ("aB3dE5gH7j2", "How Bridges Stay Up"), ("Zz9Yy8Xx7w3", "Cat vs Cucumber"),
             ("Kk1Ll2Mm3n4", "Ten Minute Pasta"), ("Pp5Qq6Rr7s5", "Why Is the Sky Blue")]
BR_SITES = ["news.example.com", "docs.example.org", "shop.example.net", "mail.example.com", "wiki.example.org"]
BR_SUBS = ["AskScience", "Cooking", "hiking", "pics"]


def browser_visits(r):
    """(url, title, utc datetime) visits over the last 90 days of YEAR, with a reload right after some."""
    out = []
    for d in days_of(YEAR, r, 0.85, start=dt.date(YEAR, 9, 17), end=dt.date(YEAR, 12, 15)):
        for _ in range(r.randint(3, 20)):
            t = evening_time(r, d, 20, 4)
            k = r.random()
            if k < 0.3:
                vid, title = weighted(r, BR_VIDEOS)
                url, title = f"https://www.youtube.com/watch?v={vid}&t=42s", f"{title} - YouTube"
            elif k < 0.35:
                url, title = "https://www.youtube.com/shorts/Ss1Tt2Uu3v4", "Funny Dog - YouTube"
            elif k < 0.45:
                url, title = f"https://www.netflix.com/watch/{r.choice([80001, 80002, 80003])}?trackId=1", "Netflix"
            elif k < 0.55:
                url, title = f"https://www.reddit.com/r/{weighted(r, BR_SUBS)}/comments/abc/some_post/", "some post"
            elif k < 0.6:
                url, title = "https://www.google.com/search?q=secret+search+words", "secret search words - Google Search"
            else:
                url, title = f"https://{weighted(r, BR_SITES)}/page/{r.randint(1, 50)}?session=TOKEN123", "Private Page Title"
            out.append((url, title, t))
            if r.random() < 0.15:
                out.append((url, title, t + dt.timedelta(seconds=r.randint(5, 600))))  # reload
    return out


def _sqlite_bytes(build):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "h.db")
        con = sqlite3.connect(p)
        build(con)
        con.commit()
        con.close()
        with open(p, "rb") as f:
            return f.read()


def browser(r=None, kind="chrome", visits=None):
    r = r or rng(29)
    visits = visits if visits is not None else browser_visits(r)
    urls = {}
    for u, title, _ in visits:
        urls.setdefault(u, (len(urls) + 1, title))

    def chrome(con):
        con.execute("create table urls (id integer primary key, url text, title text, visit_count integer, last_visit_time integer)")
        con.execute("create table visits (id integer primary key, url integer, visit_time integer, from_visit integer, transition integer)")
        con.executemany("insert into urls values (?,?,?,0,0)", [(i, u, t) for u, (i, t) in urls.items()])
        ep = dt.datetime(1601, 1, 1, tzinfo=UTC)
        con.executemany("insert into visits (url, visit_time, from_visit, transition) values (?,?,0,0)",
                        [(urls[u][0], (at - ep) // dt.timedelta(microseconds=1)) for u, _, at in visits])

    def firefox(con):
        con.execute("create table moz_places (id integer primary key, url text, title text)")
        con.execute("create table moz_historyvisits (id integer primary key, place_id integer, visit_date integer)")
        con.executemany("insert into moz_places values (?,?,?)", [(i, u, t) for u, (i, t) in urls.items()])
        con.executemany("insert into moz_historyvisits (place_id, visit_date) values (?,?)",
                        [(urls[u][0], int(at.timestamp() * 1e6)) for u, _, at in visits])

    def safari(con):
        con.execute("create table history_items (id integer primary key, url text)")
        con.execute("create table history_visits (id integer primary key, history_item integer, visit_time real, title text)")
        con.executemany("insert into history_items values (?,?)", [(i, u) for u, (i, _) in urls.items()])
        ep = dt.datetime(2001, 1, 1, tzinfo=UTC)
        con.executemany("insert into history_visits (history_item, visit_time, title) values (?,?,?)",
                        [(urls[u][0], (at - ep).total_seconds(), t) for u, t, at in visits])

    name = {"chrome": "Default/History", "firefox": "profile.default/places.sqlite", "safari": "Safari/History.db"}[kind]
    return {name: _sqlite_bytes({"chrome": chrome, "firefox": firefox, "safari": safari}[kind])}


def apple_music_library(r=None):
    """Library.xml from Music > File > Library > Export Library: all-time play counts per track."""
    r = r or rng(30)
    tracks = {}
    tid = 100
    for artist, songs in AM_ARTISTS:
        for song in songs:
            tid += 1
            t = {"Track ID": tid, "Name": song, "Artist": artist, "Album": f"{artist} LP", "Kind": "Apple Music AAC audio file",
                 "Total Time": r.randint(150000, 260000), "Date Added": dt.datetime(r.randint(2019, 2026), r.randint(1, 12), 1, 12)}
            if r.random() < 0.9:
                t["Play Count"] = r.randint(1, 400)
                t["Play Date UTC"] = dt.datetime(YEAR, r.randint(1, 12), r.randint(1, 28), 20)
            if r.random() < 0.5:
                t["Skip Count"] = r.randint(1, 20)
            tracks[str(tid)] = t
    tracks["999"] = {"Track ID": 999, "Name": "Episode 12", "Artist": "Some Podcast", "Podcast": True, "Play Count": 50, "Total Time": 3600000}
    tracks["998"] = {"Track ID": 998, "Name": "A Film", "Kind": "MPEG-4 video file", "Movie": True, "Play Count": 9, "Total Time": 7200000}
    doc = {"Major Version": 1, "Minor Version": 1, "Application Version": "1.4.5.7", "Date": dt.datetime(YEAR, 12, 16),
           "Music Folder": "file:///Users/alex/Music/Music/Media/", "Tracks": tracks, "Playlists": []}
    return {"Library.xml": plistlib.dumps(doc).decode("utf-8")}


# ---- apps with no adapter of their own (the generic path), in their real file layouts


def kindle(r=None):
    """Amazon 'Your Kindle data': reading sessions, plus a small unrelated table."""
    r = r or rng(40)
    rows = []
    for d in days_of(YEAR, r, 0.5):
        for _ in range(r.randint(1, 3)):
            s = evening_time(r, d, 21, 2)
            ms = r.randint(5, 90) * 60000
            rows.append([s.strftime("%Y-%m-%dT%H:%M:%S.000Z"), (s + dt.timedelta(milliseconds=ms)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                         r.choice(["B0ABCDEF01", "B0ABCDEF02", "B0ABCDEF03"]), weighted(r, ["Kindle E-reader", "iPhone", "Android"]),
                         "Amazon.com", str(ms), str(r.randint(3, 120)), "203.0.113.4"])
    head = ["start_timestamp", "end_timestamp", "ASIN", "device_family", "marketplace_name", "total_reading_milliseconds",
            "number_of_page_flips", "ip_address"]
    return {"Kindle/Kindle.Devices.ReadingSession/Kindle.Devices.ReadingSession.csv": csv_text(head, rows),
            "Kindle/Kindle.Devices.Registration/Kindle.Devices.Registration.csv": csv_text(
                ["registration_date", "device_family", "serial_number"], [["2024-02-01T10:00:00Z", "Kindle E-reader", "G000XX"]])}


def garmin(r=None):
    """Garmin Connect export: activities nested two levels down, times in ms since 1970, distance in cm."""
    r = r or rng(41)
    acts = []
    for d in days_of(YEAR, r, 0.45):
        kind = weighted(r, ["running", "cycling", "strength_training", "hiking"])
        s = dt.datetime(d.year, d.month, d.day, r.randint(6, 18), r.randrange(60), tzinfo=UTC)
        ms = r.uniform(20, 120) * 60000
        acts.append({"activityId": r.randint(10 ** 9, 10 ** 10), "name": f"Denver {kind.replace('_', ' ').title()}",
                     "activityType": kind, "sportType": kind.upper(), "startTimeGmt": s.timestamp() * 1000,
                     "startTimeLocal": (s - dt.timedelta(hours=7)).timestamp() * 1000, "duration": ms,
                     "distance": r.uniform(2, 40) * 100000 if kind != "strength_training" else 0.0,
                     "calories": r.uniform(100, 900), "startLatitude": 39.7, "startLongitude": -105.0,
                     "summarizedDiveInfo": {"summarizedDiveGases": []}})
    return {"DI_CONNECT/DI-Connect-Fitness/user@example.com_0_summarizedActivities.json": [{"summarizedActivitiesExport": acts}],
            "DI_CONNECT/DI-Connect-User/user-profile.json": {"userName": "user@example.com", "birthDate": "1990-01-01"}}


def google_fit(r=None):
    """Google Takeout Fit: one JSON object per session file."""
    r = r or rng(42)
    out = {}
    for d in days_of(YEAR, r, 0.4):
        kind = weighted(r, ["walking", "running", "biking"])
        s = dt.datetime(d.year, d.month, d.day, r.randint(12, 23), r.randrange(60), tzinfo=UTC)
        secs = round(r.uniform(600, 5400), 1)
        out[f"Takeout/Fit/All Sessions/{s.strftime('%Y-%m-%dT%H_%M_%S')}_{kind.upper()}.json"] = {
            "fitnessActivity": kind, "startTime": s.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "endTime": (s + dt.timedelta(seconds=secs)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "duration": f"{secs}s",
            "segment": [{"fitnessActivity": kind}], "aggregate": [{"metricName": "com.google.step_count.delta", "intValue": 1200}]}
    return out


SLACK_PEOPLE = [("U01AAAA", "Alex Doe"), ("U02BBBB", "Morgan Lee"), ("U03CCCC", "Sam Rivera"), ("U04DDDD", "Jo Park")]


def slack(r=None):
    """Slack workspace export: a folder per channel, one JSON list of messages per day."""
    r = r or rng(43)
    out = {"channels.json": [{"id": "C1", "name": "general", "created": 1600000000}, {"id": "C2", "name": "random", "created": 1600000001}],
           "users.json": [{"id": u, "real_name": n, "updated": 1700000000} for u, n in SLACK_PEOPLE]}
    for ch in ("general", "random"):
        for d in days_of(YEAR, r, 0.5):
            msgs = []
            for _ in range(r.randint(1, 12)):
                uid, name = weighted(r, SLACK_PEOPLE)
                t = evening_time(r, d, 14, 3)
                msgs.append({"type": "message", "user": uid, "text": "SECRET-MESSAGE-TEXT see you at lunch",
                             "ts": f"{t.timestamp():.6f}", "user_profile": {"real_name": name, "display_name": name.split()[0].lower()},
                             "blocks": [{"type": "rich_text"}]})
            out[f"{ch}/{d.isoformat()}.json"] = msgs
    return out


# --- GitHub ---------------------------------------------------------------------------------------------------

GH_ME = "octo-dev"
GH_EMAIL = "octo@example.com"
GH_REPOS = ["octo-dev/trail-app", "octo-dev/dotfiles", "octo-dev/secret-lab", "acme/widgets"]
GH_PRIVATE = {"octo-dev/secret-lab"}
GH_FILES = [("src/app.py", 5), ("src/util.py", 3), ("web/index.ts", 3), ("web/style.css", 1), ("README.md", 1),
            ("Cargo.lock", 1), ("data/big.json", 1)]


def _gh_time(r, day):
    h = int(r.gauss(22, 3)) % 24     # a night owl
    return dt.datetime(day.year, day.month, day.day, h, r.randrange(60), r.randrange(60), tzinfo=UTC)


def github_export(r=None):
    """Account export layout (Settings > Account > Export account data), field names as in a real export."""
    r = r or rng(41)
    gh = "https://github.com/"
    users = [{"type": "user", "url": gh + "helper-bot", "login": "helper-bot", "name": "Helper", "emails": [],
              "created_at": "2015-01-01T00:00:00Z"},
             {"type": "user", "url": gh + GH_ME, "login": GH_ME, "name": "Octo Dev",
              "emails": [{"address": GH_EMAIL, "primary": True, "verified": True}], "created_at": "2014-05-01T00:00:00Z"}]
    repos = []
    for i, full in enumerate(GH_REPOS):
        owner, name = full.split("/")
        repos.append({"type": "repository", "url": gh + full, "owner": gh + owner, "name": name, "description": None,
                      "private": full in GH_PRIVATE, "created_at": f"{YEAR if i == 0 else YEAR - 3}-0{i + 2}-10T12:00:00Z",
                      "git_url": f"tarball://root/repositories/{full}.git", "default_branch": "main"})
    prs, issues, comments, reviews, releases = [], [], [], [], []
    n = 0
    for day in days_of(YEAR, r, 0.25):
        n += 1
        repo = weighted(r, GH_REPOS[:2] + GH_REPOS[3:])
        by_me = r.random() < 0.8
        at = _gh_time(r, day)
        merged = r.random() < 0.7
        prs.append({"type": "pull_request", "url": f"{gh}{repo}/pull/{n}", "user": gh + (GH_ME if by_me else "helper-bot"),
                    "repository": gh + repo, "title": f"Change {n}", "body": "", "base": {"ref": "main"}, "head": {"ref": f"b{n}"},
                    "merged_at": (at + dt.timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ") if merged else None,
                    "closed_at": None, "created_at": at.strftime("%Y-%m-%dT%H:%M:%SZ")})
        if r.random() < 0.5:
            issues.append({"type": "issue", "url": f"{gh}{repo}/issues/{n}", "repository": gh + repo,
                           "user": gh + (GH_ME if r.random() < 0.6 else "helper-bot"), "title": f"Bug {n}",
                           "created_at": at.strftime("%Y-%m-%dT%H:%M:%SZ")})
        comments.append({"type": "issue_comment", "url": f"{gh}{repo}/issues/{n}#issuecomment-{n}",
                         "issue": f"{gh}{repo}/issues/{n}", "user": gh + GH_ME, "body": "ok", "formatter": "markdown",
                         "created_at": (at + dt.timedelta(minutes=9)).strftime("%Y-%m-%dT%H:%M:%SZ")})
        if not by_me:
            reviews.append({"type": "pull_request_review", "url": f"{gh}{repo}/pull/{n}/files#pullrequestreview-{n}",
                            "pull_request": f"{gh}{repo}/pull/{n}", "user": gh + GH_ME, "state": 40,
                            "created_at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "submitted_at": (at + dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")})
    for m in (3, 7, 11):
        releases.append({"type": "release", "url": f"{gh}{GH_REPOS[0]}/releases/tag/v{m}", "repository": gh + GH_REPOS[0],
                         "user": gh + GH_ME, "name": f"v1.{m}", "tag_name": f"v1.{m}", "state": "published",
                         "published_at": f"{YEAR}-{m:02d}-05T18:00:00Z", "created_at": f"{YEAR}-{m:02d}-05T17:00:00Z"})
    base = "github-export/"
    return {base + "schema.json": {"version": "1.1.0", "github_sha": "0" * 40},
            base + "users_000001.json": users, base + "repositories_000001.json": repos,
            base + "pull_requests_000001.json": prs, base + "issues_000001.json": issues,
            base + "issue_comments_000001.json": comments, base + "pull_request_reviews_000001.json": reviews,
            base + "releases_000001.json": releases}


def github_gql(r=None, year=YEAR, many_prs=False):
    """`gh api graphql` output for references/github-contributions.graphql."""
    r = r or rng(43)
    weeks, week = [], []
    d = dt.date(year, 1, 1)
    while d <= dt.date(year, 12, 31):
        c = 0 if r.random() < 0.3 else int(r.expovariate(1 / 4)) + 1
        week.append({"date": d.isoformat(), "contributionCount": c})
        if d.weekday() == 5:
            weeks.append({"contributionDays": week})
            week = []
        d += dt.timedelta(days=1)
    if week:
        weeks.append({"contributionDays": week})
    total = sum(x["contributionCount"] for w in weeks for x in w["contributionDays"])
    by_repo = [{"repository": {"nameWithOwner": n, "isPrivate": n in GH_PRIVATE,
                               "primaryLanguage": {"name": lang}}, "contributions": {"totalCount": c}}
               for n, lang, c in ((GH_REPOS[0], "Python", 400), (GH_REPOS[2], "Rust", 150), (GH_REPOS[1], "Shell", 50))]
    n_prs = 130 if many_prs else 40
    pr_nodes = []
    for i in range(min(n_prs, 100)):
        day = dt.date(year, 1, 1) + dt.timedelta(days=r.randrange(360))
        at = _gh_time(r, day)
        pr_nodes.append({"occurredAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "pullRequest": {"title": f"PR {i}", "merged": i % 4 != 0, "additions": 30, "deletions": 5,
                                         "repository": {"nameWithOwner": GH_REPOS[i % 2], "isPrivate": False}}})
    cc = {"startedAt": f"{year}-01-01T00:00:00Z", "endedAt": f"{year}-12-31T23:59:59Z",
          "totalCommitContributions": 600, "totalIssueContributions": 12, "totalPullRequestContributions": n_prs,
          "totalPullRequestReviewContributions": 25, "totalRepositoryContributions": 2, "restrictedContributionsCount": 150,
          "contributionCalendar": {"totalContributions": total, "weeks": weeks},
          "commitContributionsByRepository": by_repo,
          "pullRequestContributions": {"totalCount": n_prs, "nodes": pr_nodes},
          "issueContributions": {"totalCount": 12, "nodes": [
              {"occurredAt": f"{year}-0{1 + i % 9}-1{i % 9}T10:00:00Z",
               "issue": {"title": f"Issue {i}", "repository": {"nameWithOwner": GH_REPOS[3], "isPrivate": False}}}
              for i in range(12)]},
          "pullRequestReviewContributions": {"totalCount": 25, "nodes": [
              {"occurredAt": f"{year}-0{1 + i % 9}-0{1 + i % 9}T15:00:00Z",
               "repository": {"nameWithOwner": GH_REPOS[3], "isPrivate": False}} for i in range(25)]},
          "repositoryContributions": {"totalCount": 2, "nodes": [
              {"occurredAt": f"{year}-02-02T00:00:00Z", "repository": {"nameWithOwner": GH_REPOS[0], "isPrivate": False}},
              {"occurredAt": f"{year}-06-02T00:00:00Z", "repository": {"nameWithOwner": GH_REPOS[2], "isPrivate": True}}]}}
    return {f"github-{year}.json": {"data": {"viewer": {"login": GH_ME, "contributionsCollection": cc}}}}


def git_history(r=None, year=YEAR, me_ratio=0.75, n=240, me=("Octo Dev", GH_EMAIL)):
    """A fast-import stream plus the list of commits it makes: dict(at, mine, files={path: (added, deleted)}, msg)."""
    r = r or rng(47)
    lines, commits, sizes = [], [], {}
    days = sorted(dt.date(year, 1, 1) + dt.timedelta(days=r.randrange(350)) for _ in range(n))
    verbs = ["Fix", "Add", "Update", "Fixed", "Refactor", "Merge branch", "fix"]
    for i, day in enumerate(days):
        mine = r.random() < me_ratio
        at = _gh_time(r, day)
        who = me if mine else ("Other Person", "other@example.com")
        changed = {}
        for path, w in GH_FILES:
            if r.random() < 0.25 * w / 3:
                old = sizes.get(path, 0)
                new = max(0, old + r.randrange(-min(old, 5), 12))
                changed[path] = new
        if not changed:
            changed["src/app.py"] = sizes.get("src/app.py", 0) + 1
        stats = {}
        for path, new in changed.items():
            old = sizes.get(path, 0)
            stats[path] = (max(0, new - old), max(0, old - new))
            sizes[path] = new
        msg = f"{r.choice(verbs)} thing {i}"
        ts = int(at.timestamp())
        lines.append(f"commit refs/heads/main\nauthor {who[0]} <{who[1]}> {ts} +0000\ncommitter {who[0]} <{who[1]}> {ts} +0000\n"
                     f"data {len(msg.encode())}\n{msg}\n")
        for path, new in changed.items():
            body = "".join(f"line {k}\n" for k in range(new))
            lines.append(f"M 644 inline {path}\ndata {len(body.encode())}\n{body}\n")
        commits.append({"at": at, "mine": mine, "files": stats, "msg": msg})
    return "".join(lines), commits


def make_git_repo(path, stream, bare=False):
    import subprocess
    os.makedirs(path, exist_ok=True)
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", HOME=path, GIT_CONFIG_GLOBAL=os.devnull)
    subprocess.run(["git", "init", "-q"] + (["--bare"] if bare else []) + [path], check=True, env=env)
    subprocess.run(["git", "-C", path, "fast-import", "--quiet"], input=stream.encode(), check=True, env=env)
    if not bare:
        subprocess.run(["git", "-C", path, "checkout", "-q", "main"], check=True, env=env, capture_output=True)
    return path


def github_tar(path, r=None, with_repo=True):
    """The export as GitHub sends it: one .tar.gz with the JSON files and bare repositories."""
    import tarfile
    files = github_export(r)
    commits = []
    with tarfile.open(path, "w:gz") as t:
        for rel, data in files.items():
            b = (data if isinstance(data, str) else json.dumps(data)).encode()
            info = tarfile.TarInfo(rel.split("/", 1)[1])
            info.size = len(b)
            t.addfile(info, io.BytesIO(b))
        if with_repo:
            stream, commits = git_history(rng(53), n=60)
            bare = make_git_repo(tempfile.mkdtemp(prefix="gh-bare-") + "/trail-app.git", stream, bare=True)
            t.add(bare, arcname="repositories/octo-dev/trail-app.git")
    return path, files, commits


def peacock(r=None):
    """peacock-watched.csv as scripts/collect/peacock.js saves it: watch progress per episode, no dates."""
    r = r or rng(31)
    shows = [("Ninth Precinct", 5, 22, 0.95), ("Ninth Precinct: Extended Cuts", 3, 29, 0.8), ("The Lantern House", 3, 44, 0.7),
             ("Moonbase Diner", 2, 21, 0.5), ("Salt & Static", 2, 51, 0.3)]
    rows = []
    for show, seasons, mins, reach in shows:
        total = seasons * 10
        last = max(1, int(total * reach))
        for i in range(last):
            s, e = i // 10 + 1, i % 10 + 1
            pct = r.choice([98, 99, 100]) if r.random() > 0.08 or i == last - 1 else r.randint(2, 45)
            rows.append([show, s, e, f"Episode {e}", mins + r.randint(-2, 2) + (20 if i == total - 1 else 0), pct, total])
    head = ["show", "season", "episode", "episode_title", "runtime_minutes", "watched_percent", "show_episodes"]
    return {"peacock-watched.csv": csv_text(head, rows)}


BUILDERS = {
    "netflix": netflix_full, "netflix_quick": netflix_quick, "youtube": youtube, "spotify": spotify, "strava": strava,
    "goodreads": goodreads, "letterboxd": letterboxd, "tinder": tinder, "hinge": hinge, "instagram": instagram,
    "tiktok": tiktok, "whatsapp": whatsapp, "discord": discord, "generic": generic_csv,
    "amazon": amazon, "uber": uber, "reddit": reddit, "x": x, "telegram": telegram, "snapchat": snapchat,
    "facebook": facebook, "apple_music": apple_music, "apple_health": apple_health,
    "browser": browser, "apple_music_library": apple_music_library,
    "kindle": kindle, "garmin": garmin, "google_fit": google_fit, "slack": slack,
    "github": github_export, "github_gql": github_gql, "peacock": peacock,
}


def build(name, outdir, as_zip=True, **kw):
    files = BUILDERS[name](**kw)
    os.makedirs(outdir, exist_ok=True)
    if as_zip:
        return write_zip(os.path.join(outdir, f"{name}-export.zip"), files)
    for rel, data in files.items():
        p = os.path.join(outdir, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data, indent=1))
    return outdir


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "fake-exports"
    for n in BUILDERS:
        print(build(n, out))
