"""
Quick check of which Spotify Web API calls work for a new Development Mode app.
Run: python spotify_check.py
First run opens a browser for login/consent; the token is cached in .cache.
"""
import os
import traceback

from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyPKCE

load_dotenv()

SCOPES = " ".join([
    "user-library-read",
    "playlist-read-private",
    "playlist-read-collaborative",
    "playlist-modify-private",
    "playlist-modify-public",
])

auth = SpotifyPKCE(
    client_id=os.environ["SPOTIPY_CLIENT_ID"],
    redirect_uri=os.environ["SPOTIPY_REDIRECT_URI"],
    scope=SCOPES,
    open_browser=True,
)
sp = spotipy.Spotify(auth_manager=auth)

results = []


def check(name, fn):
    try:
        out = fn()
        print(f"[ OK ] {name}: {out}")
        results.append((name, True))
        return out
    except Exception as e:
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")
        results.append((name, False))
        return None


me = check("current user", lambda: sp.current_user()["display_name"])

saved = check(
    "saved tracks (first 5)",
    lambda: [
        f'{i["track"]["name"]} - {i["track"]["artists"][0]["name"]} '
        f'(isrc={i["track"].get("external_ids", {}).get("isrc")})'
        for i in sp.current_user_saved_tracks(limit=5)["items"]
    ],
)

playlists = check(
    "your playlists (first 5)",
    lambda: [(p["name"], p["id"]) for p in sp.current_user_playlists(limit=5)["items"]],
)

# Playlist contents are only readable for playlists you own (Feb 2026 change),
# so test one you own AND one you merely follow.
def all_playlists():
    out, offset = [], 0
    while True:
        page = sp.current_user_playlists(limit=50, offset=offset)
        out += page["items"]
        if not page["next"]:
            return out
        offset += 50


my_id = sp.current_user()["id"]
every = check("all playlists (count)", lambda: len(all_playlists()))
pls = all_playlists()
owned = next((p for p in pls if p["owner"]["id"] == my_id), None)
followed = next((p for p in pls if p["owner"]["id"] != my_id), None)

for label, p in (("OWNED", owned), ("FOLLOWED", followed)):
    if p:
        # New endpoint: /playlists/{id}/items (old /tracks was removed)
        def read_items(p=p):
            page = sp._get(f"playlists/{p['id']}/items", limit=3)
            first = page["items"][0] if page["items"] else {}
            return f"{len(page['items'])} items; first item keys: {list(first.keys())}"
        check(f"{label} playlist '{p['name']}' items", read_items)

check(
    "artist genres (first saved track's artist)",
    lambda: sp.artist(
        sp.current_user_saved_tracks(limit=1)["items"][0]["track"]["artists"][0]["id"]
    ).get("genres", "field missing"),
)

# Creating a playlist changes your account: only runs if you type 'y'.
if input("\nCreate a private test playlist 'API TEST (delete me)'? [y/N] ").lower() == "y":
    def make_playlist():
        # New endpoint: POST /me/playlists (old /users/{id}/playlists removed)
        pl = sp._post(
            "me/playlists",
            payload={"name": "API TEST (delete me)", "public": False,
                     "description": "created by spotify_check.py"},
        )
        track_uris = [
            i["track"]["uri"] for i in sp.current_user_saved_tracks(limit=3)["items"]
        ]
        # New endpoint: POST /playlists/{id}/items (old /tracks removed)
        sp._post(f"playlists/{pl['id']}/items", payload={"uris": track_uris})
        return f'created {pl["id"]} with {len(track_uris)} tracks'

    check("create playlist + add tracks", make_playlist)

print("\nSummary:")
for name, ok in results:
    print(("  OK   " if ok else "  FAIL ") + name)