"""
Python module to connect to a SQL database using sqlite3.
Reference: https://www.sqlitetutorial.net/sqlite-python/

Coding Assistance: Claude
Coding Review: Emily 2026/12/26
"""

import sqlite3

DATABASE = f'Data/library.db'

# Define Database structure

sql_statements = [
    # Base tables (entity tables) 
    """CREATE TABLE IF NOT EXISTS tracks (
        id           TEXT PRIMARY KEY,   -- Spotify track ID
        isrc         TEXT,               -- universal recording code
        name         TEXT NOT NULL,
        album        TEXT,
        release_date TEXT,
        duration_ms  INTEGER,
        uri          TEXT,               -- necessary to export playlist to Spotify
        removed      INTEGER DEFAULT 0   -- 1 = no longer in your Spotify library
    );""",

    """CREATE TABLE IF NOT EXISTS artists (
        id   TEXT PRIMARY KEY,
        name TEXT NOT NULL
    );""",

    """CREATE TABLE IF NOT EXISTS playlists (
        id          TEXT PRIMARY KEY,   -- Spotify playlist ID
        name        TEXT NOT NULL,
        snapshot_id TEXT                -- changes whenever the playlist is edited
    );""",

    """CREATE TABLE IF NOT EXISTS attributes (
        track_id   TEXT NOT NULL,
        attribute  TEXT NOT NULL,       -- e.g. 'bpm', 'language', 'mood', 'genre'
        value      TEXT NOT NULL,       -- e.g. '95', 'ja', 'chill'
        source     TEXT NOT NULL,       -- e.g. 'lastfm', 'llm', 'musicbrainz'
        confidence REAL DEFAULT 1.0,
        PRIMARY KEY (track_id, attribute, value, source),
        FOREIGN KEY (track_id) REFERENCES tracks (id)
    );""",

    # Junction tables: map many-to-many relationships
    """CREATE TABLE IF NOT EXISTS tracks_artists (
        track_id  TEXT NOT NULL,
        artist_id TEXT NOT NULL,
        PRIMARY KEY (track_id, artist_id),
        FOREIGN KEY (track_id)  REFERENCES tracks (id),
        FOREIGN KEY (artist_id) REFERENCES artists (id)
    );""",

    """CREATE TABLE IF NOT EXISTS tracks_playlists (
        track_id    TEXT NOT NULL,
        playlist_id TEXT NOT NULL,
        PRIMARY KEY (track_id, playlist_id),
        FOREIGN KEY (track_id)    REFERENCES tracks (id),
        FOREIGN KEY (playlist_id) REFERENCES playlists (id)
    );""",

    # Indicies: used to expedite search time for commonly searched values
    """CREATE INDEX IF NOT EXISTS idx_attributes_lookup
        ON attributes (attribute, value);""",

    """CREATE INDEX IF NOT EXISTS idx_tracks_isrc
        ON tracks (isrc);""",
      
]

# Define functions for Database operations

def connect():
    """Open a connection to the library.db database with foreign keys enforced."""
    conn = sqlite3.connect(DATABASE)
    conn.execute("PRAGMA foreign_keys = ON")    # must be set on every connection
    return conn


def create_tables():
    # Connect to the "library.db" database
    conn = connect()
    try:
        print(f"Opened SQLite database with version {sqlite3.sqlite_version} successfully.")

        cursor = conn.cursor()

        # Build each table/index defined in the statements list
        for statement in sql_statements:
            cursor.execute(statement)

        # Apply the changes to the DATABASE
        conn.commit()
        print("Tables successfully created.")
    finally:
        conn.close()    # always runs, even if something above raised an error

def add_track(cursor, track):
    """Save one Spotify track object into tracks, artists and tracks_artists."""

    # Step 1: upsert the track itself (upsert: insert, or update if the id already exists)
    cursor.execute(
        """
        INSERT INTO tracks
            (id, isrc, name, album, release_date, duration_ms, uri, removed)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
        ON CONFLICT(id) 
        DO
            UPDATE
            SET
                isrc         = excluded.isrc,
                name         = excluded.name,
                album        = excluded.album,
                release_date = excluded.release_date,
                duration_ms  = excluded.duration_ms,
                uri          = excluded.uri,
                removed      = 0 
        """,
        (
            track["id"],
            (track.get("external_ids") or {}).get("isrc"),
            track["name"],
            track["album"]["name"],
            track["album"]["release_date"],
            track["duration_ms"],
            track["uri"],
        ),
    )

    # Step 2: For the given track, insert each artist and create the corresponding link
    # *IF the artist or track-artist link already exists, skip this step

    for artist in track["artists"]:
        if not artist.get("id"):        # skip artists without a Spotify ID
            print(f"{artist.get('name', 'Unknown artist')} on '{track['name']}' has no Spotify ID. Skipping...")
            continue
        cursor.execute(
            "INSERT OR IGNORE INTO artists (id, name) VALUES (?, ?)",
            (artist["id"], artist["name"]),
        )
        cursor.execute(
            "INSERT OR IGNORE INTO tracks_artists (track_id, artist_id) VALUES (?, ?)",
            (track["id"], artist["id"]),
        )

    return


if __name__ == "__main__":      # only runs when you run database.py directly
    try:
        create_tables()
        print(f"Tables ready (SQLite {sqlite3.sqlite_version}).")
    except sqlite3.OperationalError as e:
        print("Failure:", e)
