"""
Scratch script for checking the contents of library.db.
Edit the CHECKS list to add or change queries.
"""

from database import connect

# Each check is (label, SQL). Add more lines to run more queries.
# CHECKS = [
#     ("Total tracks",           "SELECT COUNT(*) FROM tracks;"),
#     ("Removed tracks",         "SELECT COUNT(*) FROM tracks WHERE removed = 1;"),
#     ("Tracks with no ISRC",    "SELECT COUNT(*) FROM tracks WHERE isrc IS NULL;"),
#     ("Total artists",          "SELECT COUNT(*) FROM artists;"),
#     ("Playlists",              "SELECT id, name, snapshot_id FROM playlists;"),
#     # One row per playlist with its track count. Compare these to the counts in Spotify.
#     ("Tracks per playlist",    """SELECT p.name, COUNT(*)
#                                  FROM tracks_playlists tp
#                                  JOIN playlists p ON p.id = tp.playlist_id
#                                  GROUP BY p.id;"""),
#     # Tracks that appear in more than one playlist (Liked Songs counts as one)
#     ("Tracks in 2+ playlists", """SELECT COUNT(*) FROM (
#                                     SELECT track_id FROM tracks_playlists
#                                     GROUP BY track_id HAVING COUNT(*) > 1);"""),
#     # Sanity check: every track should have at least one artist link
#     ("Tracks with no artist",  """SELECT COUNT(*) FROM tracks t
#                                  WHERE NOT EXISTS (
#                                      SELECT 1 FROM tracks_artists ta WHERE ta.track_id = t.id);"""),
# ]
CHECKS = [
    ("Track with no ISRC",     "SELECT id, name, album FROM tracks WHERE isrc IS NULL;"),
    ("ISRCs shared by 2+ tracks", """SELECT COUNT(*) FROM (
                                       SELECT isrc FROM tracks
                                       WHERE isrc IS NOT NULL
                                       GROUP BY isrc HAVING COUNT(*) > 1);"""),
]

conn = connect()
try:
    cursor = conn.cursor()
    for label, sql in CHECKS:
        cursor.execute(sql)
        rows = cursor.fetchall()            # list of result rows (tuples)
        print(f"\n{label}:")
        for row in rows:
            print("  ", row)
finally:
    conn.close()