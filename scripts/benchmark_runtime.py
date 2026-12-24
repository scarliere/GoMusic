"""Offline query and playback benchmarks using temporary GoMusic databases."""

import json
import platform
import random
import sqlite3
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from gomusic.app import create_app
from gomusic.core.library.artwork import Artwork
from gomusic.core.playback.ownership import PlaybackRoom
from gomusic.core.storage.store import Store


def emit(**data):
    print(json.dumps(data), flush=True)


def populate(store, count):
    store.register_device("test", "Listener", "127.0.0.1", None, "")
    with store.connect() as db:
        db.executemany(
            "INSERT INTO tracks(title,artist,filename,duration) VALUES(?,?,?,180)",
            ((f"Song {i:05}", f"Artist {i % 100:02}", f"{i:05}.mp3") for i in range(count)),
        )
        db.execute("INSERT INTO playlists(name,created_by) VALUES('Mix','test')")
        db.execute("INSERT INTO playlist_tracks SELECT 1,id,id FROM tracks WHERE id%5=0")
        db.execute("INSERT INTO last_played(track_id) SELECT id FROM tracks ORDER BY id")
        for batch in range(4):
            db.execute("""
                INSERT INTO play_history(play_id,track_id,title,artist,added_by,from_dj,played_at)
                SELECT ? || '-' || id,id,title,artist,'Listener',(id+?)%4=0,
                       datetime('now','-' || ? || ' days') FROM tracks
            """, (batch, batch, batch * 4))


def measure(fn, repeats):
    fn()
    samples = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return [round(t, 3) for t in samples]


def queries(store, app, count):
    client = app.test_client()
    for name, params, expected in [
        ("first", {}, 80),
        ("last", {"offset": count - 80}, 80),
        ("artist", {"q": "Artist 99"}, min(80, count // 100)),
        ("miss", {"q": "absent"}, 0),
        ("date", {"sort": "date", "direction": "desc"}, 80),
    ]:
        def request():
            response = client.get("/api/tracks", query_string={"limit": 80, **params})
            assert response.status_code == 200 and len(response.json["tracks"]) == expected

        times = measure(request, 15)
        emit(tracks=count, query=name, median_ms=statistics.median(times), samples_ms=times)

    def pick():
        track = store.dj_pick()
        assert track["track_id"] <= count - 10 and track["artist"] != "Artist 99"

    rows = store._dj_rows()
    assert len(rows) == count
    emit(tracks=count, sql_ms=statistics.median(measure(store._dj_rows, 5)),
         selection_ms=statistics.median(measure(lambda: store._choose_dj(rows), 5)))
    del rows
    times = measure(pick, 5)
    emit(tracks=count, history=count * 4, dj_ms=statistics.median(times), samples_ms=times)
    # Capture the SQL actually executed so the query plan follows future changes.
    with store.connect() as db:
        statements = []
        db.set_trace_callback(statements.append)
        with patch.object(store, "connect", return_value=db):
            pick()
        db.set_trace_callback(None)
        plan = [row[3] for row in db.execute("EXPLAIN QUERY PLAN " + statements[0])]
        emit(tracks=count, plan=plan)
    store.enqueue(1, "test")
    assert store.dj_pick() is None
    times = measure(store.dj_pick, 5)
    emit(tracks=count, queued_dj_ms=statistics.median(times), samples_ms=times)
    store.remove_queue_item(store.queue()[0]["id"])


def playback(store, root, count, backfill):
    room = PlaybackRoom(store)
    room.join("owner", "test", "Listener")
    track = dict(store.track(1), play_id="baseline")
    assert room.renew("owner")
    assert room.accept_state("owner", {"track": track, "paused": False, "time": 0})
    art = Artwork(store, root / "music", None, room)
    art.online = False
    stop = threading.Event()

    def worker():
        completed = 0
        while not stop.is_set() and art.process():
            completed += 1
            stop.wait(.15)
        return completed

    samples = []
    with ThreadPoolExecutor(max_workers=1) as pool, patch.object(
        store, "save_setting", wraps=store.save_setting
    ) as saved:
        job = pool.submit(worker) if backfill else None
        try:
            start = time.perf_counter()
            for i in range(20):
                time.sleep(max(0, start + i - time.perf_counter()))
                if i % 2 == 0:
                    assert room.renew("owner")
                before = time.perf_counter()
                assert room.accept_state("owner", {"track": track, "paused": False, "time": i + 1})
                samples.append((time.perf_counter() - before) * 1000)
        finally:
            stop.set()
        processed = job.result() if job else 0
    assert not backfill or processed
    writes = sum(c.args[0] == "playback.state" for c in saved.call_args_list)
    assert writes == len(samples)
    assert PlaybackRoom(store).player_state["time"] == 20
    emit(tracks=count, backfill=processed, writes=writes, median_ms=round(statistics.median(samples), 3),
         max_ms=round(max(samples), 3), samples_ms=[round(t, 3) for t in samples])


def contention(store, count):
    """Time a handoff requested while another SQLite writer delays a snapshot."""
    for delay in (0, 0.1):
        timings = []
        for _ in range(3):
            room = PlaybackRoom(store)
            room.join("old", "a", "First")
            room.join("new", "b", "Second")
            assert room.renew("old")
            state = {"track": store.track(1), "time": 42, "paused": True}
            saving = threading.Event()
            original = store.save_setting

            def signal_save(key, value):
                saving.set()
                original(key, value)

            with ThreadPoolExecutor(max_workers=2) as pool, patch.object(store, "save_setting", signal_save):
                with store.connect() as writer:
                    if delay:
                        writer.execute("BEGIN IMMEDIATE")
                    write = pool.submit(room.accept_state, "old", state)
                    assert saving.wait(5)
                    start = time.perf_counter()
                    promote = pool.submit(room.promote, "new")
                    if delay:
                        time.sleep(delay)
                assert write.result() and promote.result()
                room.release("old")
                assert room.renew("new")
                timings.append(round((time.perf_counter() - start) * 1000, 3))
            assert PlaybackRoom(store).player_state["time"] == 42
        emit(tracks=count, writer_hold_ms=int(delay * 1000), handoff_ms=timings)


def main():
    random.seed(42)
    emit(os=platform.platform(), python=platform.python_version(), sqlite=sqlite3.sqlite_version)
    for count in (1000, 10000, 50000):
        with tempfile.TemporaryDirectory() as tmp, patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            root = Path(tmp)
            app, _ = create_app(root, testing=True, host="127.0.0.1", port=5556)
            store = Store(root / "gomusic.db")
            populate(store, count)
            queries(store, app, count)
            for backfill in (False, True):
                playback(store, root, count, backfill)
            contention(store, count)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run benchmarks with Python assertions enabled.")
    main()
