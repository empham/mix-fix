"""
Python module to connect to a SQL database using sqlite3.
Reference: https://www.sqlitetutorial.net/sqlite-python/
"""

import sqlite3

DATABASE = f'Data/library.db'

sql_statements = [
    """CREATE TABLE IF NOT EXISTS tracks (
        id      TEXT PRIMARY KEY,   -- Spotify track ID
        isrc    TEXT,               -- universal recording code
        name
        album
        release_date
        duration_ms
        uri                         -- necessary to export playlist to Spotify
        added_at
        removed
    );"""
]

try:
    # Connect to the "library.db" database
    # with ensures the connection is properly 
    with sqlite3.connect(DATABASE) as conn:
        print(f"Opened SQLite database with version {sqlite3.sqlite_version} successfully.")

        cursor = conn.cursor()


except sqlite3.OperationalError as e:
    print("Failed to open database: ", e)