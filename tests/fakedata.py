"""Synthetic data downloads in each app's real file format, for tests and the example recaps.

All names (shows, artists, people, servers) are made up. Run directly to build every example export:
    python3 tests/fakedata.py OUTDIR
"""
import csv
import datetime as dt
import io
import json
import os
import random
import sys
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


BUILDERS = {
    "netflix": netflix_full, "netflix_quick": netflix_quick, "youtube": youtube, "spotify": spotify, "strava": strava,
    "goodreads": goodreads, "letterboxd": letterboxd, "tinder": tinder, "hinge": hinge, "instagram": instagram,
    "tiktok": tiktok, "whatsapp": whatsapp, "discord": discord, "generic": generic_csv,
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
