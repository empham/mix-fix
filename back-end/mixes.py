"""
Saved mixes (drafts made in the app) and read access to your synced playlists.

Coding: Claude
Coding Review:
"""

from database import connect


def run(sql, params=()):
    """Run one query and return all its rows."""
    conn = connect()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def save_mix(name, track_ids):
    """Save a new draft, keeping the order of track_ids. Returns its id."""
    conn = connect()
    try:
        mix_id = conn.execute("INSERT INTO mixes (name) VALUES (?)", (name,)).lastrowid
        conn.executemany(
            "INSERT OR IGNORE INTO tracks_mixes (mix_id, track_id, position) VALUES (?, ?, ?)",
            [(mix_id, track_id, i) for i, track_id in enumerate(track_ids)])
        conn.commit()       # both inserts are saved together, or not at all
        return mix_id
    finally:
        conn.close()


def change(sql, params):
    """Run one statement that changes data."""
    conn = connect()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def list_mixes():
    """Drafts first, then playlists: (kind, id, name, number of tracks)."""
    return run("""
        SELECT CASE WHEN m.spotify_id IS NULL THEN 'draft' ELSE 'exported' END,
               m.id, m.name, COUNT(mt.track_id)
        FROM mixes m LEFT JOIN tracks_mixes mt ON mt.mix_id = m.id
        GROUP BY m.id ORDER BY m.created_at DESC""") + run("""
        SELECT 'playlist', p.id, p.name, COUNT(tp.track_id)
        FROM playlists p LEFT JOIN tracks_playlists tp ON tp.playlist_id = p.id
        GROUP BY p.id ORDER BY p.name COLLATE NOCASE""")


# Shared SELECT for the track list on a mix page
SELECT = """SELECT t.id, t.name,
    (SELECT group_concat(ar.name, ', ') FROM tracks_artists ta
     JOIN artists ar ON ar.id = ta.artist_id WHERE ta.track_id = t.id)
    FROM tracks t """


def draft_tracks(mix_id):
    return run(SELECT + "JOIN tracks_mixes mt ON mt.track_id = t.id "
               "WHERE mt.mix_id = ? ORDER BY mt.position", (mix_id,))


def playlist_tracks(playlist_id):
    return run(SELECT + "JOIN tracks_playlists tp ON tp.track_id = t.id "
               "WHERE tp.playlist_id = ? ORDER BY t.name COLLATE NOCASE", (playlist_id,))