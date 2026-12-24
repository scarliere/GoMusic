"""SQLite queue operations for Store."""

class QueueQueries:
    def enqueue(self, track_id: int, device_id: str) -> None:
        self.enqueue_many([track_id], device_id)

    def enqueue_many(self, track_ids: list[int], device_id: str) -> None:
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            start = db.execute("SELECT COALESCE(MAX(position),0)+1 FROM queue").fetchone()[0]
            added = db.executemany(
                "INSERT INTO queue(track_id,device_id,position) "
                "SELECT id,?,? FROM available_tracks WHERE id=?",
                ((device_id, position, key) for position, key in enumerate(track_ids, start)),
            )
            if added.rowcount != len(track_ids):
                raise ValueError("Track unavailable")

    def queue(self) -> list[dict]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT q.id, t.id track_id, t.title, t.artist, t.filename, t.duration,
                d.name added_by FROM queue q JOIN available_tracks t ON t.id=q.track_id
                JOIN devices d ON d.id=q.device_id ORDER BY q.position,q.id"""
            ).fetchall()
        return [dict(row) for row in rows]

    def remove_queue_item(self, queue_id: int) -> None:
        with self.connect() as db:
            db.execute("DELETE FROM queue WHERE id=?", (queue_id,))

    def reorder_queue(self, base_ids: list[int], ordered_ids: list[int]) -> bool:
        """Atomically reorder only when the client started from the current queue."""
        if (len(base_ids) != len(ordered_ids) or len(set(base_ids)) != len(base_ids)
                or len(set(ordered_ids)) != len(ordered_ids) or set(base_ids) != set(ordered_ids)):
            raise ValueError("Queue order must contain each current item exactly once")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT id,position FROM available_queue ORDER BY position,id").fetchall()
            if [row["id"] for row in current] != base_ids:
                return False
            db.executemany("UPDATE queue SET position=? WHERE id=?",
                           ((row["position"], queue_id) for row, queue_id in zip(current, ordered_ids)))
        return True
