"""SQLite library operations for Store."""

from collections import Counter
from hashlib import sha256
import json

from gomusic.core.library.duplicates import matches
from gomusic.core.library.albums import album_key


REVIEW = "artist='Unknown artist' OR metadata_confidence<0.75"


def _pair(a, b, reason, review):
    left, right = sorted((a, b), key=lambda t: t["id"])
    fields = ("id", "filename", "artist", "title", "duration", "source_id")
    identity = [[track[key] for key in fields] for track in (left, right)]
    signature = sha256(json.dumps(identity).encode()).hexdigest()
    choice = review["choice"] if review and review["signature"] == signature else "pending"
    return dict(left=left, right=right, reason=reason, signature=signature, choice=choice)


class LibraryQueries:
    def tracks(self, query: str = "", sort_by: str = "alpha", direction: str = "asc",
               *, limit=None, offset=0, focus=None, ids_only=False) -> list[dict]:
        order_columns = {
            "alpha": ["title COLLATE NOCASE", "artist COLLATE NOCASE", "id"],
            "date": ["added_at", "id"],
        }
        order_direction = "DESC" if direction.lower() == "desc" else "ASC"
        order = ", ".join(
            f"{column} {order_direction}" for column in order_columns.get(sort_by, order_columns["alpha"])
        )
        columns = "id" if ids_only else ("id,title,artist,duration,album,album_artist,catalog_duration" if limit else "*")
        sql = f"SELECT {columns} FROM available_tracks"
        params = []
        if query:
            sql += " WHERE title LIKE ? OR artist LIKE ?"
            params.extend([f"%{query}%", f"%{query}%"])
        if focus:
            order = "(id=?) DESC, " + order
            params.append(focus)
        sql += " ORDER BY " + order
        if limit:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])
        with self.connect() as db:
            rows = db.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def track_for_source_id(self, source_id: str) -> dict | None:
        """YouTube IDs are case-sensitive and can contain literal underscores."""
        if not source_id:
            return None
        with self.connect() as db:
            row = db.execute("SELECT * FROM available_tracks WHERE source_id=? LIMIT 1", (source_id,)).fetchone()
            if row is None:
                suffix = f"[{source_id}].mp3"
                row = db.execute(
                    "SELECT * FROM available_tracks WHERE COALESCE(source_id,'')='' AND substr(filename,?)=? LIMIT 1",
                    (-len(suffix), suffix),
                ).fetchone()
        return dict(row) if row else None

    def tracks_for_source_ids(self, source_ids: list[str]) -> dict[str, dict]:
        if not source_ids:
            return {}
        placeholders = ",".join("?" for _ in source_ids)
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM available_tracks WHERE source_id IN ({placeholders})", source_ids
            ).fetchall()
        return {row["source_id"]: dict(row) for row in rows}

    def update_source(self, track_id: int, source_id: str, source_url: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE tracks SET source_id=?,source_url=? WHERE id=?",
                (source_id, source_url, track_id),
            )

    _UPSERT_TRACK = """INSERT INTO tracks(title,artist,filename,duration,source_id) VALUES(?,?,?,?,?)
        ON CONFLICT(filename) DO UPDATE SET duration=excluded.duration,
        source_id=COALESCE(excluded.source_id,tracks.source_id)
        WHERE tracks.duration!=excluded.duration
           OR (excluded.source_id IS NOT NULL AND excluded.source_id IS NOT tracks.source_id)"""

    def reconcile_library(self, files: dict, previous: dict[str, str | None]) -> None:
        """Match unique moves and publish the complete scan in one transaction."""
        old_keys = Counter(key for key in previous.values() if key)
        new_keys = Counter(key for key, _ in files.values() if key)
        moved = {key: name for name, key in previous.items()
                 if name not in files and old_keys[key] == new_keys[key] == 1}
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for name, (key, _) in files.items():
                if name not in previous and key in moved:
                    db.execute("UPDATE tracks SET filename=? WHERE filename=?", (name, moved[key]))
            inspected = [row for _, row in files.values() if row is not None]
            db.executemany(self._UPSERT_TRACK, (row[:5] for row in inspected))
            db.executemany("""UPDATE tracks SET title=?,artist=?
                WHERE filename=? AND metadata_source='filename' AND (title!=? OR artist!=?)""",
                ((title, artist, name, title, artist)
                 for title, artist, name, duration, *_ in inspected if duration > 0))
            for title, artist, name, duration, source, album, album_artist in inspected:
                current = db.execute("SELECT artist,album,album_artist FROM tracks WHERE filename=?", (name,)).fetchone()
                if not album:
                    album, album_artist = current["album"], current["album_artist"]
                if album:
                    db.execute("""UPDATE tracks SET album=?,album_artist=?,album_key=? WHERE filename=?
                                  AND id NOT IN (SELECT track_id FROM metadata_reviews WHERE manual_album=1)""",
                               (album, album_artist, album_key(album, album_artist or current["artist"]), name))
            db.executemany("""INSERT INTO track_files(track_id,file_key,missing)
                SELECT id,?,0 FROM tracks WHERE filename=?
                ON CONFLICT(track_id) DO UPDATE SET file_key=excluded.file_key,missing=0
                WHERE file_key IS NOT excluded.file_key OR missing=1""",
                ((key, name) for name, (key, _) in files.items()))
            db.executemany("""INSERT INTO track_files(track_id,missing)
                SELECT id,1 FROM tracks WHERE filename=?
                ON CONFLICT(track_id) DO UPDATE SET missing=1""",
                ((name,) for name in previous.keys() - files.keys()))
            db.execute("DELETE FROM settings WHERE key='library.album_scan'")

    def update_file_key(self, filename: str, key: str | None) -> None:
        with self.connect() as db:
            db.execute("""UPDATE track_files SET file_key=?
                WHERE track_id=(SELECT id FROM tracks WHERE filename=?)""", (key, filename))

    def library_files(self) -> dict[str, str | None]:
        with self.connect() as db:
            return dict(db.execute("""SELECT filename,file_key FROM tracks
                LEFT JOIN track_files ON tracks.id=track_files.track_id"""))

    def add_track(self, title: str, artist: str, filename: str, duration: float = 0,
                  source_id: str | None = None, *, file_key: str | None = None, album: str = "", album_artist: str = "") -> int:
        with self.connect() as db:
            db.execute(self._UPSERT_TRACK, (title, artist, filename, duration, source_id))
            row = db.execute("SELECT id,artist FROM tracks WHERE filename=?", (filename,)).fetchone()
            db.execute("INSERT OR REPLACE INTO track_files(track_id,file_key) VALUES(?,?)",
                       (row["id"], file_key))
            if album:
                db.execute("UPDATE tracks SET album=?,album_artist=?,album_key=? WHERE id=?",
                           (album, album_artist, album_key(album, album_artist or row["artist"]), row["id"]))
            return int(row["id"])

    def track(self, track_id: int) -> dict | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM available_tracks WHERE id=?", (track_id,)).fetchone()
        return dict(row) if row else None

    def previous_metadata(self, track_id):
        with self.connect() as db:
            row = db.execute("SELECT previous FROM metadata_reviews WHERE track_id=?", (track_id,)).fetchone()
            return row["previous"] if row else None

    def metadata_reviews(self, *, dismissals_only=False):
        with self.connect() as db:
            sql = ("SELECT track_id,dismissed FROM metadata_reviews WHERE dismissed IS NOT NULL"
                   if dismissals_only else "SELECT * FROM metadata_reviews")
            return {row["track_id"]: dict(row) for row in db.execute(sql)}

    def artist_suggestions(self):
        with self.connect() as db:
            return dict(db.execute("""SELECT x.normalized_alias,a.canonical_name
                FROM artist_aliases x JOIN artist_cache a ON a.id=x.artist_id
                WHERE a.confidence>=0.8 AND length(a.canonical_name) BETWEEN 1 AND 300"""))

    def dismiss_suggestions(self, track_id, title, artist, dismiss):
        with self.connect() as db:
            return bool(db.execute("""INSERT INTO metadata_reviews(track_id,dismissed)
                SELECT id,? FROM available_tracks WHERE id=? AND title=? AND artist=?
                ON CONFLICT(track_id) DO UPDATE SET dismissed=excluded.dismissed""",
                (json.dumps([title, artist]) if dismiss else None, track_id, title, artist)).rowcount)

    def update_metadata(self, track_id: int, title: str, artist: str, source: str, confidence: float, artist_cache_id: int | None = None,
                        *, expected=None, album=None, album_artist="", choose_album=False, undo=None) -> bool:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM available_tracks WHERE id=?", (track_id,)).fetchone()
            if row is None or (expected is not None and dict(row) != expected):
                return False
            review = db.execute("SELECT * FROM metadata_reviews WHERE track_id=?", (track_id,)).fetchone()
            locked = bool(review and review["manual_album"])
            if undo is not None:
                if not review or review["previous"] != undo:
                    return False
                snapshot = json.loads(undo)
                if [row["title"], row["artist"]] != snapshot["after"][:2]:
                    return False
                title, artist, album, album_artist, source, confidence, artist_cache_id, locked = snapshot["before"]
                if not snapshot["changed_album"]:
                    album, album_artist = row["album"], row["album_artist"]
                elif [row["album"], row["album_artist"]] != snapshot["after"][2:]:
                    return False
                db.execute("UPDATE metadata_reviews SET previous=NULL,manual_album=? WHERE track_id=?",
                           (locked, track_id))
            else:
                if locked and not choose_album:
                    album, album_artist = None, ""
                if not choose_album:
                    album_artist = album_artist or (row["album_artist"] if album in (None, row["album"]) else "")
                album = row["album"] if album is None else album
                before = [row[k] for k in ("title", "artist", "album", "album_artist")]
                after = [title, artist, album, album_artist]
                if before != after or (choose_album and not locked):
                    before.extend([row["metadata_source"], row["metadata_confidence"], row["artist_cache_id"], locked])
                    snapshot = json.dumps(dict(before=before, after=after,
                                               changed_album=choose_album or before[2:4] != after[2:]))
                    db.execute("""INSERT INTO metadata_reviews(track_id,previous,manual_album) VALUES(?,?,?)
                        ON CONFLICT(track_id) DO UPDATE SET previous=excluded.previous,manual_album=excluded.manual_album""",
                        (track_id, snapshot, locked or choose_album))
            if choose_album or (undo is not None and snapshot["changed_album"]):
                db.execute("""UPDATE covers SET token=lower(hex(randomblob(16))),
                    source=CASE WHEN source='manual' THEN source ELSE 'pending' END,
                    key=CASE WHEN source='manual' THEN key ELSE NULL END,
                    due=CASE WHEN source='manual' THEN due ELSE -1 END WHERE track_id=?""", (track_id,))
                db.execute("UPDATE tracks SET album_due=? WHERE id=?", (None if album else 0, track_id))
            return db.execute(
                """UPDATE tracks SET title=?,artist=?,metadata_source=?,metadata_confidence=?,artist_cache_id=?,
                   album=?,album_artist=?,album_key=? WHERE id=?""",
                (title, artist, source, confidence, artist_cache_id, album, album_artist,
                 album_key(album, album_artist or artist), track_id),
            ).rowcount == 1

    def delete_track(self, track_id: int) -> dict | None:
        """Delete a track and remove all queue and playlist references atomically."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            track = db.execute("SELECT * FROM tracks WHERE id=?", (track_id,)).fetchone()
            if track is None:
                return None
            playlist_ids = [int(row[0]) for row in db.execute(
                "SELECT DISTINCT playlist_id FROM playlist_tracks WHERE track_id=?", (track_id,)
            ).fetchall()]
            queued = int(db.execute(
                "SELECT COUNT(*) FROM queue WHERE track_id=?", (track_id,)
            ).fetchone()[0])
            db.execute("DELETE FROM queue WHERE track_id=?", (track_id,))
            db.execute("DELETE FROM playlist_tracks WHERE track_id=?", (track_id,))
            for playlist_id in playlist_ids:
                remaining = db.execute(
                    "SELECT track_id FROM playlist_tracks WHERE playlist_id=? ORDER BY position",
                    (playlist_id,),
                ).fetchall()
                if not remaining:
                    db.execute("DELETE FROM playlists WHERE id=?", (playlist_id,))
                    continue
                db.executemany(
                    "UPDATE playlist_tracks SET position=? WHERE playlist_id=? AND track_id=?",
                    ((position, playlist_id, int(row[0])) for position, row in enumerate(remaining, 1)),
                )
                db.execute(
                    """UPDATE playlists SET revision=revision+1,updated_at=CURRENT_TIMESTAMP
                    WHERE id=?""", (playlist_id,)
                )
            db.execute("DELETE FROM tracks WHERE id=?", (track_id,))
            result = dict(track)
            result.update(removed_queue_items=queued, affected_playlist_ids=playlist_ids)
            return result

    def lyric_edit(self, track_id):
        with self.connect() as db:
            return db.execute("SELECT * FROM lyric_edits WHERE track_id=?", (track_id,)).fetchone()

    def save_lyric_edit(self, track_id, offset, status, replacement, signature, revision):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT revision FROM lyric_edits WHERE track_id=?", (track_id,)).fetchone()
            if (row["revision"] if row else 0) != revision:
                return False
            return bool(db.execute("""INSERT OR REPLACE INTO lyric_edits
                (track_id,offset_ms,status,replacement,signature,revision)
                SELECT id,?,?,?,?,? FROM available_tracks WHERE id=?""",
                (offset, status, replacement, signature, revision + 1, track_id)).rowcount)

    def library_health(self):
        with self.connect() as db:
            db.execute("BEGIN")
            result = {"available": db.execute("SELECT count(*) FROM available_tracks").fetchone()[0]}
            for name, query in (
                ("missing", "tracks JOIN track_files ON tracks.id=track_files.track_id WHERE missing=1"),
                ("metadata", f"available_tracks WHERE {REVIEW}"),
                ("duration", "available_tracks WHERE duration<=0"),
            ):
                count = db.execute(f"SELECT count(*) FROM {query}").fetchone()[0]
                files = db.execute(f"SELECT filename FROM {query} ORDER BY filename LIMIT 50")
                result[name] = {"count": count, "files": [row[0] for row in files]}
        return result

    def duplicate_pairs(self):
        with self.connect() as db:
            reviews = {(r["first_id"], r["second_id"]): r for r in db.execute("SELECT * FROM duplicate_reviews")}
        return [_pair(a, b, reason, reviews.get(tuple(sorted((a["id"], b["id"])))))
                for a, b, reason in matches(self.tracks())]

    def review_duplicate(self, first, second, signature, previous, choice):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            tracks = [dict(r) for r in db.execute("SELECT * FROM available_tracks WHERE id IN (?,?)",
                                                  (first, second))]
            match = next(matches(tracks), None)
            if not match:
                return False
            review = db.execute("SELECT * FROM duplicate_reviews WHERE first_id=? AND second_id=?",
                                (first, second)).fetchone()
            pair = _pair(*match, review)
            if pair["signature"] != signature or pair["choice"] != previous:
                return False
            if choice == "pending":
                db.execute("DELETE FROM duplicate_reviews WHERE first_id=? AND second_id=?", (first, second))
            else:
                db.execute("INSERT OR REPLACE INTO duplicate_reviews VALUES(?,?,?,?)",
                           (first, second, signature, choice))
            return True

    def needs_review(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                f"SELECT * FROM available_tracks WHERE {REVIEW} ORDER BY added_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def playback_track(self, filename: str) -> dict | None:
        with self.connect() as db:
            row = db.execute("""SELECT id track_id, title, artist, filename, duration
                                FROM available_tracks WHERE filename=?""", (filename,)).fetchone()
            return dict(row) if row else None
