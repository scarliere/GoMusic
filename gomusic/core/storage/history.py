"""SQLite history operations for Store."""

import random
from collections import Counter


class HistoryQueries:
    def statistics(self, since: str) -> dict:
        with self.connect() as db:
            totals = db.execute("""
                SELECT COUNT(*) plays, COUNT(*) FILTER (WHERE from_dj=1) dj,
                       COUNT(*) FILTER (WHERE from_dj=0 AND added_by IS NOT NULL) requests
                FROM play_history WHERE played_at>=?""", (since,)).fetchone()
            charts = {}
            for title, group, requested in (
                ("Top songs", "title || ' · ' || artist", False),
                ("Top artists", "artist", False),
                ("Active requesters", "added_by", True),
                ("Weekly requests", "date(played_at,'+8 hours','-6 days','weekday 1')", True),
            ):
                order = "label DESC" if title == "Weekly requests" else "amount DESC, label"
                condition = "AND from_dj=0 AND added_by IS NOT NULL" if requested else ""
                charts[title] = db.execute(f"""
                    SELECT {group} label, COUNT(*) amount, SUM(from_dj) dj
                    FROM play_history WHERE played_at>=? {condition}
                    GROUP BY label ORDER BY {order} LIMIT 8""", (since,)).fetchall()
        return {"totals": totals, "charts": charts}

    def dj_pick(self) -> dict | None:
        pick = self._choose_dj(self._dj_rows())
        if pick is None:
            return None
        with self.connect() as db:
            row = db.execute("""SELECT id track_id,title,artist,filename,duration FROM available_tracks
                WHERE id=? AND NOT EXISTS (SELECT 1 FROM available_queue)""", (pick,)).fetchone()
            return dict(row) if row else None

    def _dj_rows(self):
        with self.connect() as db:
            return db.execute("""
                WITH plays AS (
                    SELECT track_id, COUNT(*) plays, SUM(from_dj=0 AND added_by IS NOT NULL) requests,
                           SUM(from_dj=0 AND added_by IS NOT NULL AND played_at>=datetime('now','-7 days')) recent
                    FROM play_history GROUP BY track_id
                ), lists AS (
                    SELECT track_id, COUNT(*) appearances FROM playlist_tracks GROUP BY track_id
                )
                SELECT t.id track_id, t.artist, p.sequence,
                       COALESCE(h.plays,0) plays, COALESCE(h.requests,0) requests,
                       COALESCE(h.recent,0) recent, COALESCE(l.appearances,0) appearances
                FROM available_tracks t LEFT JOIN last_played p ON p.track_id=t.id
                LEFT JOIN plays h ON h.track_id=t.id LEFT JOIN lists l ON l.track_id=t.id
                WHERE NOT EXISTS (SELECT 1 FROM available_queue)
                ORDER BY p.sequence DESC
            """).fetchall()

    @staticmethod
    def _choose_dj(rows):
        if not rows:
            return None

        artists = Counter()
        names = [row["artist"].strip().casefold() for row in rows]
        for name, row in zip(names, rows):
            artists[name] += row["recent"]
        max_requests = max(row["requests"] for row in rows) or 1
        max_lists = max(row["appearances"] for row in rows) or 1
        max_artist = max(artists.values()) or 1

        # Keep at least half the library available. Relax recency before repeating an artist.
        recent_limit = min(10, len(rows) // 2)
        previous = names[0] if rows[0]["sequence"] else None
        skip = 1 if rows[0]["sequence"] and len(rows) > 1 else 0
        pool = list(enumerate(rows[skip:], start=skip))
        different = [(i, r) for i, r in pool if names[i] != previous]
        pool = different or pool
        candidates = [(i, r) for i, r in pool if i >= recent_limit or not r["sequence"]] or pool
        weights = []
        for rank, row in candidates:
            recency = rank / max(1, len(rows)-1) if row["sequence"] else 1
            weights.append(
                30 * row["requests"] / max_requests
                + 25 * recency
                + 20 * row["appearances"] / max_lists
                + 15 * artists[names[rank]] / max_artist
                + 10 / (1 + row["plays"])
            )
        _, pick = random.choices(candidates, weights=weights, k=1)[0]
        return pick["track_id"]

    def record_play(self, track: dict):
        with self.connect() as db:
            inserted = db.execute("""
                INSERT INTO play_history(play_id,track_id,title,artist,added_by,from_dj)
                VALUES (:play_id,:track_id,:title,:artist,:added_by,:from_dj)
                ON CONFLICT(play_id) DO NOTHING
            """, track)
            if inserted.rowcount:
                db.execute("INSERT OR REPLACE INTO last_played(track_id) VALUES (?)", (track["track_id"],))

    def history(self, since: str, before: int) -> list[dict]:
        with self.connect() as db:
            rows = db.execute("""
                SELECT id,CASE WHEN track_id NOT IN (SELECT track_id FROM track_files WHERE missing=1)
                               THEN track_id END track_id,title,artist,added_by,from_dj,played_at FROM play_history
                WHERE played_at>=? AND id<? ORDER BY id DESC LIMIT 51
            """, (since, before))
            return [dict(row) for row in rows]
