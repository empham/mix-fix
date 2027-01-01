"""
Python module to render web interface.

Coding Assistance: Claude
Coding Review:
"""

import sys
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, url_for

# The project root is the folder above front-end/
ROOT = Path(__file__).resolve().parent.parent
# Let Python find our modules in back-end/
sys.path.append(str(ROOT / "back-end"))

import database
import mixer
import mixes

# Use the full path, so it doesn't matter which folder you start the app from
database.DATABASE = str(ROOT / "Data" / "library.db")

database.create_tables()   # makes any tables that don't exist yet

app = Flask(__name__)

# One row per track. Each (SELECT ...) looks up one column for that track.
# For numbers, the winner is your value first, then the highest confidence.
NUMBER = """(SELECT CAST(value AS REAL) FROM attributes
             WHERE track_id = t.id AND attribute = '{name}'
             ORDER BY (source = 'user') DESC, confidence DESC, source
             LIMIT 1) AS {name}"""

TRACKS_SQL = f"""
    SELECT t.id, t.name, t.album,
           (SELECT group_concat(ar.name, ', ') FROM tracks_artists ta
            JOIN artists ar ON ar.id = ta.artist_id
            WHERE ta.track_id = t.id) AS artists,
           (SELECT group_concat(value, ', ') FROM
               (SELECT DISTINCT value FROM attributes
                WHERE track_id = t.id AND attribute = 'genre')) AS genres,
           {NUMBER.format(name="tempo")},
           {NUMBER.format(name="loudness")},
           {NUMBER.format(name="energy")}
    FROM tracks t
    WHERE t.removed = 0
    ORDER BY t.name COLLATE NOCASE
"""


def get_tracks():
    """Read every track in your library as a list of rows."""
    conn = database.connect()
    conn.row_factory = database.sqlite3.Row     # lets us write track["name"]
    try:
        return conn.execute(TRACKS_SQL).fetchall()
    finally:
        conn.close()


@app.route("/")          # the home page address
def library():
    # "tracks" becomes a variable you can use inside index.html
    return render_template("index.html", tracks=get_tracks())


@app.route("/api/filter")
def filter_tracks():
    """Return the ids of the tracks that pass the filters (uses mixer.py)."""
    filters = {}
    if request.args.get("language"):
        filters["language"] = [request.args["language"]]
    genres = [g.strip() for g in request.args.get("genre", "").split(",") if g.strip()]
    if genres:
        filters["genres_any"] = genres
    for key in ("tempo_max", "energy_max"):
        value = request.args.get(key, type=float)    # None if empty
        if value is not None:
            filters[key] = value
    return {"ids": [track["id"] for track in mixer.find_tracks(filters)]}


@app.route("/api/mixes", methods=["POST"])
def create_mix():
    data = request.get_json()
    name = data.get("name", "").strip()
    if not name or not data.get("track_ids"):
        return {"error": "Give your mix a name and at least one track."}, 400
    return {"url": url_for("show_mix", mix_id=mixes.save_mix(name, data["track_ids"]))}


@app.route("/mixes")
def mix_list():
    return render_template("mixes.html", mixes=mixes.list_mixes())


def find_mix(kind, item_id):
    """Find one entry from the list, or show a 404 page."""
    for row in mixes.list_mixes():
        if (row[0] == "playlist") == (kind == "playlist") and str(row[1]) == str(item_id):
            return row
    abort(404)


@app.route("/mixes/<int:mix_id>")
def show_mix(mix_id):
    return render_template("mix.html", mix=find_mix("mix", mix_id), tracks=mixes.draft_tracks(mix_id))


@app.route("/playlists/<playlist_id>")
def show_playlist(playlist_id):
    return render_template("mix.html", mix=find_mix("playlist", playlist_id),
                           tracks=mixes.playlist_tracks(playlist_id))


@app.route("/playlists/<playlist_id>/copy", methods=["POST"])
def copy_playlist(playlist_id):
    name = find_mix("playlist", playlist_id)[2] + " (copy)"
    ids = [row[0] for row in mixes.playlist_tracks(playlist_id)]
    return redirect(url_for("show_mix", mix_id=mixes.save_mix(name, ids)))


@app.route("/mixes/<int:mix_id>/remove/<track_id>", methods=["POST"])
def remove_track(mix_id, track_id):
    mixes.change("DELETE FROM tracks_mixes WHERE mix_id = ? AND track_id = ?", (mix_id, track_id))
    return redirect(url_for("show_mix", mix_id=mix_id))


@app.route("/mixes/<int:mix_id>/delete", methods=["POST"])
def delete_mix(mix_id):
    mixes.change("DELETE FROM mixes WHERE id = ?", (mix_id,))
    return redirect(url_for("mix_list"))


if __name__ == "__main__":
    app.run(debug=True)  # restarts when Python files change