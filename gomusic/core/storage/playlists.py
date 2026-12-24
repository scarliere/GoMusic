"""SQLite playlists operations for Store."""

import random
import sqlite3


class PlaylistsQueries:
    @staticmethod
    def _validate_playlist_values(name: str, track_ids: list[int]) -> tuple[str, list[int]]:
        clean_name = name.strip()
        if not clean_name or len(clean_name) > 100:
            raise ValueError("Playlist name must contain between 1 and 100 characters")
        if not track_ids or len(track_ids) > 500 or len(set(track_ids)) != len(track_ids):
            raise ValueError("A playlist must contain between 1 and 500 unique tracks")
        return clean_name, track_ids

    @staticmethod
    def _playlist_from_db(db: sqlite3.Connection, playlist_id: int) -> dict | None:
        row = db.execute(
            """SELECT p.*,d.name created_by_name,
            COUNT(pt.track_id) track_count,COALESCE(SUM(t.duration),0) total_duration
            FROM playlists p JOIN devices d ON d.id=p.created_by
            LEFT JOIN playlist_tracks pt ON pt.playlist_id=p.id
            LEFT JOIN tracks t ON t.id=pt.track_id WHERE p.id=? GROUP BY p.id""",
            (playlist_id,),
        ).fetchone()
        if row is None:
            return None
        playlist = dict(row)
        playlist["tracks"] = [dict(track) for track in db.execute(
            """SELECT t.*,pt.position FROM playlist_tracks pt
            JOIN tracks t ON t.id=pt.track_id WHERE pt.playlist_id=?
            ORDER BY pt.position""",
            (playlist_id,),
        ).fetchall()]
        return playlist

    def playlists(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT p.*,d.name created_by_name,COUNT(pt.track_id) track_count,
                COALESCE(SUM(t.duration),0) total_duration
                FROM playlists p JOIN devices d ON d.id=p.created_by
                LEFT JOIN playlist_tracks pt ON pt.playlist_id=p.id
                LEFT JOIN tracks t ON t.id=pt.track_id
                GROUP BY p.id ORDER BY p.name COLLATE NOCASE,p.id"""
            ).fetchall()
        return [dict(row) for row in rows]

    def playlist(self, playlist_id: int) -> dict | None:
        with self.connect() as db:
            return self._playlist_from_db(db, playlist_id)

    def create_playlist(self, name: str, track_ids: list[int], device_id: str) -> dict:
        clean_name, track_ids = self._validate_playlist_values(name, track_ids)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone() is None:
                raise ValueError("Register this device before creating a playlist")
            found = {row[0] for row in db.execute(
                f"SELECT id FROM tracks WHERE id IN ({','.join('?' for _ in track_ids)})", track_ids
            )}
            if found != set(track_ids):
                raise ValueError("Playlist contains a track that is not in the library")
            cursor = db.execute(
                "INSERT INTO playlists(name,created_by) VALUES(?,?)", (clean_name, device_id)
            )
            playlist_id = int(cursor.lastrowid)
            db.executemany(
                "INSERT INTO playlist_tracks(playlist_id,track_id,position) VALUES(?,?,?)",
                ((playlist_id, track_id, position) for position, track_id in enumerate(track_ids, 1)),
            )
            return self._playlist_from_db(db, playlist_id)  # type: ignore[return-value]

    def update_playlist(self, playlist_id: int, name: str, track_ids: list[int], revision: int) -> dict | None:
        clean_name, track_ids = self._validate_playlist_values(name, track_ids)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            if current is None:
                return None
            if int(current["revision"]) != revision:
                raise RuntimeError("Playlist changed since you opened it")
            found = {row[0] for row in db.execute(
                f"SELECT id FROM tracks WHERE id IN ({','.join('?' for _ in track_ids)})", track_ids
            )}
            if found != set(track_ids):
                raise ValueError("Playlist contains a track that is not in the library")
            db.execute(
                """UPDATE playlists SET name=?,revision=revision+1,updated_at=CURRENT_TIMESTAMP
                WHERE id=?""", (clean_name, playlist_id)
            )
            db.execute("DELETE FROM playlist_tracks WHERE playlist_id=?", (playlist_id,))
            db.executemany(
                "INSERT INTO playlist_tracks(playlist_id,track_id,position) VALUES(?,?,?)",
                ((playlist_id, track_id, position) for position, track_id in enumerate(track_ids, 1)),
            )
            return self._playlist_from_db(db, playlist_id)

    def delete_playlist(self, playlist_id: int, revision: int) -> bool | None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT revision FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            if current is None:
                return None
            if int(current["revision"]) != revision:
                return False
            db.execute("DELETE FROM playlists WHERE id=?", (playlist_id,))
            return True

    def enqueue_playlist(self, playlist_id: int, device_id: str, randomized: bool = False) -> int | None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone() is None:
                raise ValueError("Register this device before queueing a playlist")
            exists = db.execute("SELECT 1 FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            if exists is None:
                return None
            track_ids = [int(row[0]) for row in db.execute(
                "SELECT track_id FROM playlist_tracks JOIN available_tracks ON id=track_id "
                "WHERE playlist_id=? ORDER BY position",
                (playlist_id,),
            ).fetchall()]
            if randomized:
                random.shuffle(track_ids)
            start = int(db.execute("SELECT COALESCE(MAX(position),0) FROM queue").fetchone()[0])
            db.executemany(
                "INSERT INTO queue(track_id,device_id,position) VALUES(?,?,?)",
                ((track_id, device_id, start + offset) for offset, track_id in enumerate(track_ids, 1)),
            )
            return len(track_ids)
