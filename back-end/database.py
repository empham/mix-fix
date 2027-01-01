"""
Python module to connect to a SQL database using sqlite3.
Reference: https://www.sqlitetutorial.net/sqlite-python/

Coding Assistance: Claude
Coding Review: Emily 2026/12/26
"""

import sqlite3

DATABASE = f'Data/library.db'
LIKED_ID = "liked_songs" # Custom ID for liked songs since Spotify doesn't treat it like a playlist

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

        # Mixes made in the app
    """CREATE TABLE IF NOT EXISTS mixes (
        id         INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        spotify_id TEXT                 -- filled in when exported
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

    # Which tracks are in each mix, and in what order
    """CREATE TABLE IF NOT EXISTS tracks_mixes (
        mix_id   INTEGER NOT NULL,
        track_id TEXT NOT NULL,
        position INTEGER NOT NULL,
        PRIMARY KEY (mix_id, track_id),
        FOREIGN KEY (mix_id)   REFERENCES mixes (id) ON DELETE CASCADE,
        FOREIGN KEY (track_id) REFERENCES tracks (id)
    );""",

    # Indicies: used to expedite search time for commonly searched values
    """CREATE INDEX IF NOT EXISTS idx_attributes_lookup
        ON attributes (attribute, value);""",

    """CREATE INDEX IF NOT EXISTS idx_tracks_isrc
        ON tracks (isrc);""",

    # Bookkeeping: remembers what we already asked each source in enrich.py, so we never repeat work
    """CREATE TABLE IF NOT EXISTS lookups (
        track_id  TEXT NOT NULL,
        source    TEXT NOT NULL,        -- 'musicbrainz' or 'reccobeats'
        status    TEXT NOT NULL,        -- 'ok', 'not_found' or 'error'
        tried_at  TEXT NOT NULL,        -- when we last asked
        PRIMARY KEY (track_id, source),
        FOREIGN KEY (track_id) REFERENCES tracks (id)
    );""",
      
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

def save_playlist(cursor, playlist_id, name, snapshot_id):
    """Insert a playlist, or update its name and snapshot_id if it already exists (upsert)."""
    cursor.execute(
        """INSERT INTO playlists (id, name, snapshot_id)
           VALUES (?, ?, ?)
           ON CONFLICT(id) 
           DO 
            UPDATE 
            SET
                name        = excluded.name,
                snapshot_id = excluded.snapshot_id""",
        (playlist_id, name, snapshot_id),
    )

def set_playlist_tracks(cursor, playlist_id, track_ids):
    """Replace a playlist's rows in tracks_playlists with the current list of tracks."""
    # Delete the old rows first, so tracks you removed from the playlist disappear
    cursor.execute("DELETE FROM tracks_playlists WHERE playlist_id = ?", (playlist_id,))
    # executemany runs one statement once per tuple in the list.
    # OR IGNORE because a playlist can contain the same track twice.
    cursor.executemany(
        "INSERT OR IGNORE INTO tracks_playlists (track_id, playlist_id) VALUES (?, ?)",
        [(track_id, playlist_id) for track_id in track_ids],
    )

def get_playlist_snapshot(cursor, playlist_id):
    """Return the snapshot_id we stored last sync, or None if the playlist is new."""
    cursor.execute("SELECT snapshot_id FROM playlists WHERE id = ?", (playlist_id,))
    row = cursor.fetchone()             # one result row (a tuple), or None if no match
    return row[0] if row else None

def delete_missing_playlists(cursor, keep_ids):
    """Delete playlists (and their links) that are no longer in your Spotify account."""
    # Builds "?,?,?" with one question mark per ID we want to keep
    marks = ",".join("?" * len(keep_ids))
    # Links go first: the foreign key says they point at playlists
    cursor.execute(f"DELETE FROM tracks_playlists WHERE playlist_id NOT IN ({marks})", keep_ids)
    cursor.execute(f"DELETE FROM playlists WHERE id NOT IN ({marks})", keep_ids)

def mark_removed(cursor):
    """removed = 1 for tracks in no playlist, removed = 0 for tracks in at least one."""
    cursor.execute(
        """UPDATE tracks
           SET removed = CASE
               WHEN id IN (SELECT track_id FROM tracks_playlists) THEN 0
               ELSE 1
           END"""
    )

def pending_tracks(cursor, source, limit=None, need_isrc=False):
    """Tracks still to look up in `source`: never tried, or the last try ended in an error."""
    sql = """SELECT t.id, t.isrc
             FROM tracks t
             LEFT JOIN lookups l ON l.track_id = t.id AND l.source = ?
             WHERE t.removed = 0
               AND (l.status IS NULL OR l.status = 'error')"""
    if need_isrc:
        sql += " AND t.isrc IS NOT NULL"
    params = [source]
    if limit:
        sql += " LIMIT ?"
        params.append(limit)
    cursor.execute(sql, params)
    return cursor.fetchall()


def record_lookup(cursor, track_id, source, status):
    """Remember that we asked `source` about this track, and how it went."""
    cursor.execute(
        """INSERT INTO lookups (track_id, source, status, tried_at)
           VALUES (?, ?, ?, datetime('now'))
           ON CONFLICT(track_id, source) DO UPDATE SET
               status   = excluded.status,
               tried_at = excluded.tried_at""",
        (track_id, source, status),
    )


def replace_source_attributes(cursor, track_id, source, rows):
    """Replace everything `source` says about a track. Other sources' rows are untouched."""
    cursor.execute(
        "DELETE FROM attributes WHERE track_id = ? AND source = ?", (track_id, source)
    )
    cursor.executemany(
        """INSERT OR REPLACE INTO attributes (track_id, attribute, value, source, confidence)
           VALUES (?, ?, ?, ?, ?)""",
        [(track_id, attribute, str(value), source, confidence)
         for attribute, value, confidence in rows],
    )



if __name__ == "__main__":      # only runs when you run database.py directly
    try:
        create_tables()
        print(f"Tables ready (SQLite {sqlite3.sqlite_version}).")
    except sqlite3.OperationalError as e:
        print("Failure:", e)
