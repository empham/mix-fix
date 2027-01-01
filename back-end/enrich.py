"""
Python module to enrich the SQL database with data from outside sources.

Run one stage at a time:
    python enrich.py playlists            language labels from playlist names (instant)
    python enrich.py reccobeats [limit]   audio features: tempo, energy, valence, ...
    python enrich.py musicbrainz [limit]  genres
    python enrich.py all [limit]          all three, in that order
"limit" = how many tracks to process this run (handy for a small first try).
It is safe to stop (Ctrl+C) and run again: finished work is skipped, failures are retried.

Coding: Claude
Coding Review: 
"""

import os
import sys
import time
import requests                             # sends HTTP requests to web APIs
from dotenv import load_dotenv              # loads the values in your .env file

# our own functions from database.py
from database import (
    connect, create_tables,
    pending_tracks, record_lookup, replace_source_attributes,
)

load_dotenv()

# ------------------------------------------------------------------ settings
RB = "https://api.reccobeats.com/v1"        # ReccoBeats base address
MB = "https://musicbrainz.org/ws/2"         # MusicBrainz base address
MB_CONTACT = os.environ.get("MB_CONTACT", "")   # your email, from .env (MusicBrainz asks for it)
MB_HEADERS = {"User-Agent": f"MoodMixer/0.1 ( {MB_CONTACT} )"}

MIN_GAP = 2.0                               # minimum seconds between requests to one service

# Confidence is on a 0-1 scale. Automatic sources stay below 1.0
# so that a value you type in yourself (1.0 = 100%) always outranks them.
CONF = {"playlist": 0.9, "reccobeats": 0.9, "mb_recording": 0.8, "mb_artist": 0.6}

# Playlist name -> language code. Only names that clearly mean "songs in this language".
# The commented lines are guesses for YOU to decide: uncomment those that are really true.
PLAYLIST_LANGUAGE = {
    "日本語": "ja",
    "한국어": "ko",
    "ニコ＊かわ": "ja",
    "チル": "ja",
    "インディーズ": "ja",
    "声優": "ja",
    "レトロ": "ja",
    "ポップス": "ja",
}

# The audio features we keep from ReccoBeats, each stored as its own attribute
FEATURES = ["tempo", "energy", "valence", "danceability", "instrumentalness",
            "acousticness", "speechiness", "liveness", "loudness"]


# ------------------------------------------------------------------ talking to the web
_last_request = {}                          # remembers when each service was last called


def wait_turn(service):
    """Sleep just long enough to keep MIN_GAP seconds between requests to `service`."""
    elapsed = time.monotonic() - _last_request.get(service, 0)
    if elapsed < MIN_GAP:
        time.sleep(MIN_GAP - elapsed)
    _last_request[service] = time.monotonic()


def fetch(service, url, params=None, headers=None):
    """One web request with retries. Returns (state, data).
    state is 'ok', 'not_found' (HTTP 404: the service really has no such thing)
    or 'error' (still failing after the retries: busy, throttled, network down...)."""
    for pause in (0, 5, 15, 30):            # seconds to wait before each attempt
        if pause:
            print(f"   {service} busy, retrying in {pause}s...")
            time.sleep(pause)
        wait_turn(service)
        try:
            r = requests.get(url, params=params, headers=headers, timeout=20)
        except requests.RequestException:
            continue                        # network hiccup: try again
        if r.status_code == 200:
            return "ok", r.json()
        if r.status_code == 404:
            return "not_found", None
        # 429/503 (throttled or busy) and anything else: loop and retry
    return "error", None


# ------------------------------------------------------------------ stage 1: playlists
def enrich_from_playlists(conn):
    """Add 'language' labels to tracks in the playlists listed in PLAYLIST_LANGUAGE.

    Add-only and incremental: each track is labeled once per language, and the lookups
    table remembers it ('playlist:ja' = "already handled for Japanese"). So a later run
    only touches tracks it hasn't handled yet, and never re-adds or rewrites a label you
    edited or deleted. A track you gave a language yourself is skipped entirely."""
    cursor = conn.cursor()

    for playlist_name, language in PLAYLIST_LANGUAGE.items():
        marker = f"playlist:{language}"         # the 'source' name stored in lookups

        cursor.execute("SELECT COUNT(*) FROM playlists WHERE name = ?", (playlist_name,))
        if cursor.fetchone()[0] == 0:           # catches typos and full-width character mix-ups
            print(f"Warning: no playlist named '{playlist_name}' in the database")
            continue

        # Tracks in this playlist that: are still in your library, were never handled
        # for this language (the LEFT JOIN finds no lookups row), and have no
        # language set by you.
        cursor.execute(
            """SELECT DISTINCT tp.track_id
               FROM tracks_playlists tp
               JOIN playlists p    ON p.id = tp.playlist_id
               JOIN tracks t       ON t.id = tp.track_id
               LEFT JOIN lookups l ON l.track_id = tp.track_id AND l.source = ?
               WHERE p.name = ?
                 AND t.removed = 0
                 AND l.track_id IS NULL
                 AND NOT EXISTS (SELECT 1 FROM attributes a
                                 WHERE a.track_id = tp.track_id
                                   AND a.attribute = 'language'
                                   AND a.source = 'user')""",
            (marker, playlist_name),
        )
        new_tracks = [row[0] for row in cursor.fetchall()]   # read them all before writing

        for track_id in new_tracks:
            # OR IGNORE: if the row somehow exists already, leave it exactly as it is
            cursor.execute(
                """INSERT OR IGNORE INTO attributes (track_id, attribute, value, source, confidence)
                   VALUES (?, 'language', ?, 'playlist', ?)""",
                (track_id, language, CONF["playlist"]),
            )
            record_lookup(cursor, track_id, marker, "ok")    # remember: handled for this language
        print(f"Playlist '{playlist_name}' -> '{language}': {len(new_tracks)} new tracks labeled")

    conn.commit()


# ------------------------------------------------------------------ stage 2: ReccoBeats
def as_list(data):
    """ReccoBeats may answer with a plain list or a dict holding the list under 'content'."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("content") or []
    return []


def enrich_reccobeats(conn, limit=None):
    """Fetch audio features for tracks we haven't asked ReccoBeats about yet."""
    cursor = conn.cursor()
    rows = pending_tracks(cursor, "reccobeats", limit)
    print(f"ReccoBeats: {len(rows)} tracks to look up")

    for i in range(0, len(rows), 40):                       # the lookup accepts 40 IDs at once
        chunk = rows[i:i + 40]
        spotify_ids = [track_id for track_id, isrc in chunk]
        by_isrc = {isrc: track_id for track_id, isrc in chunk if isrc}

        # Step 1: which of these tracks does ReccoBeats know? (it only returns the ones it does)
        state, data = fetch("reccobeats", f"{RB}/track", {"ids": ",".join(spotify_ids)})
        if state != "ok":
            for track_id in spotify_ids:                    # the whole request failed: retry later
                record_lookup(cursor, track_id, "reccobeats", "error")
            conn.commit()
            continue

        uuid_by_spotify = {}                                # Spotify ID -> ReccoBeats' own ID
        for item in as_list(data):
            # The item's link ends in the Spotify ID; fall back to matching by ISRC
            sid = (item.get("href") or "").rstrip("/").split("/")[-1]
            if sid not in spotify_ids:
                sid = by_isrc.get(item.get("isrc"))
            if sid and item.get("id"):
                uuid_by_spotify[sid] = item["id"]

        # Step 2: the audio features of each track that was found
        for track_id in spotify_ids:
            uuid = uuid_by_spotify.get(track_id)
            if not uuid:                                    # not in the response = not known
                record_lookup(cursor, track_id, "reccobeats", "not_found")
                continue
            state, feats = fetch("reccobeats", f"{RB}/track/{uuid}/audio-features")
            if state == "ok" and feats.get("tempo"):        # a tempo of 0/None = no real analysis
                rows_to_save = [(name, feats[name], CONF["reccobeats"])
                                for name in FEATURES if feats.get(name) is not None]
                replace_source_attributes(cursor, track_id, "reccobeats", rows_to_save)
                record_lookup(cursor, track_id, "reccobeats", "ok")
            elif state == "error":
                record_lookup(cursor, track_id, "reccobeats", "error")
            else:
                record_lookup(cursor, track_id, "reccobeats", "not_found")

        conn.commit()                                       # save after every batch of 40
        print(f"ReccoBeats: {min(i + 40, len(rows))}/{len(rows)} done")


# ------------------------------------------------------------------ stage 3: MusicBrainz
def musicbrainz_lookup(isrc, artist_cache):
    """Look up one ISRC. Returns (status, attribute_rows).
    Genres come from the recording itself; if it has none, from its artist (less specific)."""
    state, data = fetch("musicbrainz", f"{MB}/isrc/{isrc}", {"fmt": "json"}, MB_HEADERS)
    if state != "ok":
        return state, []                                    # 'not_found' or 'error'
    recordings = data.get("recordings") or []
    if not recordings:
        return "not_found", []

    rows = [("mbid", recordings[0]["id"], 1.0)]             # MusicBrainz ID, useful for later lookups
    status = "ok"
    artist_id = None
    got_genres = False

    for stub in recordings[:3]:                             # an ISRC can match several recordings
        state, rec = fetch("musicbrainz", f"{MB}/recording/{stub['id']}",
                           {"fmt": "json", "inc": "genres+artist-credits"}, MB_HEADERS)
        if state != "ok":
            status = "error"
            continue
        credit = rec.get("artist-credit") or []
        if artist_id is None and credit:
            artist_id = credit[0]["artist"]["id"]
        genres = rec.get("genres") or []
        if genres:                                          # first recording with genres wins
            rows += [("genre", g["name"].lower(), CONF["mb_recording"]) for g in genres]
            got_genres = True
            break

    if not got_genres and artist_id:                        # fall back to the artist's genres
        genres = artist_cache.get(artist_id)
        if genres is None:
            state, art = fetch("musicbrainz", f"{MB}/artist/{artist_id}",
                               {"fmt": "json", "inc": "genres"}, MB_HEADERS)
            if state == "ok":
                genres = [g["name"].lower() for g in art.get("genres") or []]
                artist_cache[artist_id] = genres            # cache successes only
            else:
                status = "error"
                genres = []
        rows += [("genre", g, CONF["mb_artist"]) for g in genres]
    return status, rows


def enrich_musicbrainz(conn, limit=None):
    """Fetch genres for tracks we haven't asked MusicBrainz about yet."""
    if not MB_CONTACT:
        print("Add MB_CONTACT=your-email to .env first (MusicBrainz asks for contact details).")
        return
    cursor = conn.cursor()
    rows = pending_tracks(cursor, "musicbrainz", limit, need_isrc=True)
    print(f"MusicBrainz: {len(rows)} tracks to look up")

    isrc_cache, artist_cache = {}, {}       # the same recording can appear on several tracks
    for n, (track_id, isrc) in enumerate(rows, 1):
        if isrc not in isrc_cache:
            status, attrs = musicbrainz_lookup(isrc, artist_cache)
            if status != "error":                           # never reuse a failed answer
                isrc_cache[isrc] = (status, attrs)
        else:
            status, attrs = isrc_cache[isrc]

        replace_source_attributes(cursor, track_id, "musicbrainz", attrs)
        record_lookup(cursor, track_id, "musicbrainz", status)

        if n % 10 == 0:                                     # save and report every 10 tracks
            conn.commit()
            print(f"MusicBrainz: {n}/{len(rows)} done")
    conn.commit()
    print(f"MusicBrainz: {len(rows)}/{len(rows)} done")


# ------------------------------------------------------------------ run
def main():
    stages = ("playlists", "reccobeats", "musicbrainz", "all")
    if len(sys.argv) < 2 or sys.argv[1] not in stages:
        print(__doc__)
        return
    stage = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None

    create_tables()                         # makes sure the new lookups table exists
    conn = connect()
    try:
        if stage in ("playlists", "all"):
            enrich_from_playlists(conn)
        if stage in ("reccobeats", "all"):
            enrich_reccobeats(conn, limit)
        if stage in ("musicbrainz", "all"):
            enrich_musicbrainz(conn, limit)
    except KeyboardInterrupt:
        print("\nStopped. Progress is saved; run the same command to continue.")
    finally:
        conn.commit()                       # keep whatever finished
        conn.close()


# Only runs when you run enrich.py directly (python enrich.py ...)
if __name__ == "__main__":
    main()