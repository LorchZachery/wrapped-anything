"""Adapters: one module per app. Each has ID, LABEL, COLORS, detect(src) -> files, parse(src, files, ctx)
-> {'events', 'notes', 'facts'} and cards(events, ctx, parsed) -> list of cards. PEOPLE = True marks apps
whose groups are people's names (hidden with --hide-names)."""
from adapters import (amazon, apple_health, apple_music, browser, discord, facebook, generic, github, goodreads, hinge, instagram,
                      letterboxd, netflix, peacock, reddit, ski, snapchat, spotify, strava, telegram, tiktok, tinder, uber, whatsapp, x,
                      youtube, youtube_music)

ALL = [netflix, peacock, youtube, youtube_music, spotify, apple_music, strava, apple_health, goodreads, letterboxd, tinder, hinge,
       instagram, facebook, tiktok, snapchat, x, reddit, whatsapp, telegram, discord, amazon, uber, github, browser, ski]
BY_ID = {a.ID: a for a in ALL + [generic]}
ALIASES = {"yt": "youtube", "ytmusic": "youtube_music", "youtube-music": "youtube_music", "ig": "instagram",
           "twitter": "x", "fb": "facebook", "messenger": "facebook", "health": "apple_health",
           "applehealth": "apple_health", "apple-health": "apple_health", "applemusic": "apple_music",
           "apple-music": "apple_music", "itunes": "apple_music", "snap": "snapchat", "chrome": "browser", "firefox": "browser", "safari": "browser", "edge": "browser",
           "history": "browser", "browser_history": "browser", "browser-history": "browser", "git": "github", "gh": "github", "snowboard": "ski", "csv": "generic", "json": "generic", "any": "generic", "custom": "generic"}


def get(name):
    key = name.lower().replace(" ", "_")
    key = ALIASES.get(key, key)
    return BY_ID.get(key)
