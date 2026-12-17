"""Adapters: one module per app. Each has ID, LABEL, COLORS, detect(src) -> files, parse(src, files, ctx)
-> {'events', 'notes', 'facts'} and cards(events, ctx, parsed) -> list of cards. PEOPLE = True marks apps
whose groups are people's names (hidden with --hide-names)."""
from adapters import (discord, generic, goodreads, hinge, instagram, letterboxd, netflix, spotify, strava, tiktok,
                      tinder, whatsapp, youtube, youtube_music)

ALL = [netflix, youtube, youtube_music, spotify, strava, goodreads, letterboxd, tinder, hinge, instagram, tiktok,
       whatsapp, discord]
BY_ID = {a.ID: a for a in ALL + [generic]}
ALIASES = {"yt": "youtube", "ytmusic": "youtube_music", "youtube-music": "youtube_music", "ig": "instagram",
           "csv": "generic", "json": "generic", "any": "generic", "custom": "generic"}


def get(name):
    key = name.lower().replace(" ", "_")
    key = ALIASES.get(key, key)
    return BY_ID.get(key)
