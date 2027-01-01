"""
Python module to sync the SQL database with Spotify.

Coding: Claude
Coding Review: 
"""

import os
from dotenv import load_dotenv              # loads the values in your .env file
import spotipy                              # library that wraps the Spotify Web API
from spotipy.oauth2 import SpotifyPKCE      # login method that needs no client secret

# our own functions from database.py
from database import (
    connect, create_tables, add_track, LIKED_ID,
    get_playlist_snapshot, save_playlist, set_playlist_tracks,
    delete_missing_playlists, mark_removed,
)

# Read .env so SPOTIPY_CLIENT_ID and SPOTIPY_REDIRECT_URI become available
load_dotenv()


def get_spotify():
    """Log in to Spotify and return a client object we can make API calls with."""
    auth = SpotifyPKCE(
        client_id=os.environ["SPOTIPY_CLIENT_ID"],         # your app's ID from the dashboard
        redirect_uri=os.environ["SPOTIPY_REDIRECT_URI"],   # must match the dashboard exactly
        # scope = the permissions we ask the user to approve:
        #   user-library-read            -> read saved (liked) tracks
        #   playlist-read-private        -> read your private playlists
        #   playlist-read-collaborative  -> read collaborative playlists
        scope="user-library-read playlist-read-private playlist-read-collaborative",
        open_browser=True,                                 # opens the login page automatically
    )
    # The token is cached on disk, so the browser step only happens on the first run
    return spotipy.Spotify(auth_manager=auth)


def get_all_items(sp, page):
    """Follow Spotify's pages to the end and return every item as one list."""
    items = []
    while page:                                         # keep going until there are no more pages
        items.extend(page["items"])                     # add this page's items to the list
        # page["next"] is a URL if more pages exist, otherwise None.
        # sp.next(page) fetches the following page; None ends the loop.
        page = sp.next(page) if page["next"] else None
    return items


def save_playlist_contents(conn, playlist_id, name, snapshot_id, tracks):
    """Save one playlist and its tracks as a single unit (all saved, or none)."""
    cursor = conn.cursor()                              # the cursor is what actually runs SQL

    save_playlist(cursor, playlist_id, name, snapshot_id)

    track_ids = []                                      # collect IDs to link to the playlist
    for track in tracks:
        add_track(cursor, track)                        # saves the track, its artists and links
        track_ids.append(track["id"])

    set_playlist_tracks(cursor, playlist_id, track_ids)

    conn.commit()


def sync_liked_songs(sp, conn):
    """Treat Liked Songs as a playlist. Returns how many tracks it holds."""
    items = get_all_items(sp, sp.current_user_saved_tracks(limit=50))

    # Saved-track items wrap the song under the key "track".
    # Skip empty entries (unavailable tracks) and any without an ID.
    tracks = [i["track"] for i in items if i.get("track") and i["track"].get("id")]

    # Liked Songs has no snapshot_id, so we pass None and always re-read it fully
    save_playlist_contents(conn, LIKED_ID, "Liked Songs", None, tracks)
    return len(tracks)


def sync_playlists(sp, conn):
    """Sync every playlist you own. Returns the IDs of all playlists you own."""
    cursor = conn.cursor()
    my_id = sp.current_user()["id"]                     # your Spotify user ID
    playlists = get_all_items(sp, sp.current_user_playlists(limit=50))

    # Spotify only returns the contents of playlists you own, so keep just those
    owned = [p for p in playlists if p["owner"]["id"] == my_id]

    for p in owned:
        # Skip playlists unchanged since the last sync (same snapshot_id).
        # If either snapshot is missing we can't compare, so we sync it to be safe.
        stored = get_playlist_snapshot(cursor, p["id"])
        if stored is not None and stored == p.get("snapshot_id"):
            print(f"Unchanged, skipping: {p['name']}")
            continue

        # Feb 2026 endpoint is /items; spotipy's own method still uses the removed /tracks
        entries = get_all_items(sp, sp._get(f"playlists/{p['id']}/items", limit=50))

        # Playlist entries wrap the song under the key "item" (not "track").
        # Keep real tracks only: skip empty entries, podcast episodes and local files.
        tracks = [
            e["item"] for e in entries
            if e.get("item")
            and e["item"].get("type", "track") == "track"
            and e["item"].get("id")
        ]
        save_playlist_contents(conn, p["id"], p["name"], p.get("snapshot_id"), tracks)
        print(f"Synced {len(tracks)} tracks: {p['name']}")

    return [p["id"] for p in owned]


def sync_all(sp):
    """Run the full sync: Liked Songs, owned playlists, then cleanup."""
    conn = connect()                                    # open the database (foreign keys on)
    try:
        liked = sync_liked_songs(sp, conn)
        print(f"Liked Songs: {liked} tracks")

        owned_ids = sync_playlists(sp, conn)

        # Cleanup runs last, and only if everything above succeeded, so a failed
        # sync can't wrongly delete playlists or mark tracks as removed
        cursor = conn.cursor()
        delete_missing_playlists(cursor, [LIKED_ID] + owned_ids)
        mark_removed(cursor)
        conn.commit()
    finally:
        # finally always runs, even if an error happened above,
        # so the connection is never left open
        conn.close()


# This block only runs when you run sync.py directly (python sync.py),
# not when another file imports it.
if __name__ == "__main__":
    create_tables()                                     # make sure the tables exist (safe to repeat)
    sync_all(get_spotify())
    print("Done.")