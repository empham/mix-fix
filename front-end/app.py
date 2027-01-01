"""
Python module to render web interface.

Coding Assistance: Claude
Coding Review:
"""

import sys
from pathlib import Path

from flask import Flask, render_template

# The project root is the folder above front-end/
ROOT = Path(__file__).resolve().parent.parent
# Look for database.py in the root (now) and in back-end/ (after you move it)
sys.path += [str(ROOT), str(ROOT / "back-end")]

import database

# Use the full path, so it doesn't matter which folder you start the app from
database.DATABASE = str(ROOT / "Data" / "library.db")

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


if __name__ == "__main__":
    app.run(debug=True)  # restarts when Python files change