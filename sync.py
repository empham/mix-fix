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
from database import connect, create_tables, add_track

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


def sync_saved_tracks(sp):
    """Copy every saved track from Spotify into the database. Returns how many were processed."""
    count = 0                       # running total, used for progress messages
    conn = connect()                # open the database connection (foreign keys on)
    try:
        cursor = conn.cursor()      # the cursor is what actually runs SQL

        # Spotify returns saved tracks in pages; 50 is the maximum per request.
        # Each page is a dictionary with an "items" list and a "next" link.
        page = sp.current_user_saved_tracks(limit=50)

        while page:                 # keep going until there are no more pages
            for item in page["items"]:
                # Each item wraps the song: item["track"] is the track itself,
                # and item["added_at"] is when YOU saved it.
                track = item["track"]
                if not track:               # skip entries Spotify returns empty
                    continue
                add_track(cursor, track)
                count += 1

            conn.commit()                   # save after each page so progress isn't lost on a crash
            print(f"Saved {count} tracks...")

            # page["next"] is a URL if more pages exist, otherwise None.
            # sp.next(page) fetches the following page; None ends the loop.
            page = sp.next(page) if page["next"] else None
    finally:
        # finally always runs, even if an error happened above,
        # so the connection is never left open
        conn.close()

    return count


# This block only runs when you run sync.py directly (python sync.py),
# not when another file imports it.
if __name__ == "__main__":
    create_tables()                         # make sure the tables exist (safe to repeat)
    total = sync_saved_tracks(get_spotify())
    print(f"Done. {total} tracks synced.")