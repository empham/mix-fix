"""
Python module to connect to a SQL database using sqlite3.
Reference: https://www.sqlitetutorial.net/sqlite-python/
"""

import sqlite3

DATABASE = f'Data/library.db'

sql_statements = [
    """CREATE TABLE IF NOT EXISTS tracks (
        id           TEXT PRIMARY KEY,   -- Spotify track ID
        isrc         TEXT,               -- universal recording code
        name         TEXT NOT NULL,
        album        TEXT,
        release_date TEXT,
        duration_ms  INTEGER,
        uri          TEXT,               -- necessary to export playlist to Spotify
        added_at     TEXT,               -- when you saved it
        removed      INTEGER DEFAULT 0   -- 1 = no longer in your Spotify library
    );""",

    """CREATE TABLE IF NOT EXISTS artists (
        id   TEXT PRIMARY KEY,
        name TEXT NOT NULL
    );""",

    """CREATE TABLE IF NOT EXISTS tracks_artists (
        track_id  TEXT NOT NULL,
        artist_id TEXT NOT NULL,
        PRIMARY KEY (track_id, artist_id),
        FOREIGN KEY (track_id)  REFERENCES tracks (id),
        FOREIGN KEY (artist_id) REFERENCES artists (id)
    );""",  
]

try:
    # Connect to the "library.db" database
    # with ensures the connection is properly 
    with sqlite3.connect(DATABASE) as conn:
        print(f"Opened SQLite database with version {sqlite3.sqlite_version} successfully.")

        cursor = conn.cursor()

        # Build each table defined in the statements list
        for statement in sql_statements:
            cursor.execute(statement)

        # Apply the changes to the DATABASE
        conn.commit()
        print("Tables successfully created.")


except sqlite3.OperationalError as e:
    print("Failure: ", e)