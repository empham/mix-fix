"""
Python module that builds a "mix": the tracks in your library that match a set of filters.
Reference: https://www.sqlitetutorial.net/sqlite-exists/

Try it: edit EXAMPLE at the bottom, then run  python mixer.py

Coding: Claude
Coding Review:
"""

from database import connect

# Number attributes you can set a range on, e.g. "tempo_max": 100 or "energy_min": 0.5
NUMERIC = ["tempo", "energy", "valence", "danceability", "instrumentalness",
           "acousticness", "speechiness", "liveness", "loudness"]

# List filters: filter name -> (attribute it checks, should a match EXIST or NOT EXIST)
TAG_FILTERS = {
    "genres_any":     ("genre", "EXISTS"),
    "genres_exclude": ("genre", "NOT EXISTS"),
    "language":       ("language", "EXISTS"),
}
PLAYLIST_FILTERS = {
    "playlists_any":     "EXISTS",
    "exclude_playlists": "NOT EXISTS",
}


def question_marks(values):
    """Return '?,?,?' with one ? per value, for use inside IN (...)."""
    return ",".join("?" * len(values))


def build_query(filters):
    """Turn a filter dictionary into (sql, params). Every filter added must pass (AND)."""
    conditions = ["t.removed = 0"]      # pieces of the WHERE clause
    params = []                         # values for the ? marks, in the same order

    for key, wanted in filters.items():
        if key == "limit" or wanted is None or wanted == []:
            continue                    # not a filter, or left empty

        if key in TAG_FILTERS:
            attribute, exists = TAG_FILTERS[key]
            # EXISTS is true if the subquery finds at least one row, so ANY value can match
            conditions.append(
                f"""{exists} (SELECT 1 FROM attributes a
                              WHERE a.track_id = t.id AND a.attribute = ?
                                AND lower(a.value) IN ({question_marks(wanted)}))""")
            params += [attribute] + [value.lower() for value in wanted]

        elif key in PLAYLIST_FILTERS:
            conditions.append(
                f"""{PLAYLIST_FILTERS[key]} (SELECT 1 FROM tracks_playlists tp
                              JOIN playlists p ON p.id = tp.playlist_id
                              WHERE tp.track_id = t.id AND p.name IN ({question_marks(wanted)}))""")
            params += wanted

        else:
            # Range filter: split "tempo_max" into "tempo" and "max"
            attribute, _, bound = key.rpartition("_")
            if attribute not in NUMERIC or bound not in ("min", "max"):
                raise ValueError(f"Unknown filter: {key}")      # catches typos
            compare = ">=" if bound == "min" else "<="
            # Pick the ONE winning value: yours first, then the highest confidence.
            # A track with no value gives NULL, which never passes, so it is left out.
            conditions.append(
                f"""(SELECT CAST(a.value AS REAL) FROM attributes a
                     WHERE a.track_id = t.id AND a.attribute = ?
                     ORDER BY (a.source = 'user') DESC, a.confidence DESC, a.source
                     LIMIT 1) {compare} ?""")
            params += [attribute, wanted]

    sql = f"""SELECT t.id, t.uri, t.name,
                     (SELECT group_concat(ar.name, ', ') FROM tracks_artists ta
                      JOIN artists ar ON ar.id = ta.artist_id
                      WHERE ta.track_id = t.id) AS artists
              FROM tracks t
              WHERE {" AND ".join(conditions)}
              ORDER BY random()"""      # shuffled, so a limit gives a different mix each time

    if filters.get("limit"):
        sql += " LIMIT ?"
        params.append(filters["limit"])
    return sql, params


def find_tracks(filters):
    """Return the matching tracks as a list of dictionaries."""
    sql, params = build_query(filters)
    conn = connect()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [{"id": i, "uri": uri, "name": name, "artists": artists}
            for i, uri, name, artists in rows]


# Change these to try different mixes. Delete a line to drop that filter.
EXAMPLE = {
    "language": ["ja"],
    "tempo_max": 100,
    "energy_max": 0.45,
    # "genres_any": ["j-pop", "vocaloid"],
    # "genres_exclude": ["rock"],
    # "playlists_any": ["チル"],
    # "exclude_playlists": ["カラオケ"],
    "limit": 50,
}


if __name__ == "__main__":
    tracks = find_tracks(EXAMPLE)
    for track in tracks:
        print(f"{track['name']}  -  {track['artists']}")
    print(f"\n{len(tracks)} tracks")