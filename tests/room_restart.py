"""Exercise the installed package in fresh processes with a disposable legacy room."""
import multiprocessing
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch

import requests
from werkzeug.serving import make_server

from gomusic.app import create_app


AUDIO = (bytes.fromhex("fffb9000") + bytes(413)) * 6


def seed(room):
    (room / "music").mkdir(parents=True)
    (room / "music" / "test.mp3").write_bytes(AUDIO)
    with closing(sqlite3.connect(room / "gomusic.db")) as db:
        db.executescript("""
            CREATE TABLE tracks(id INTEGER PRIMARY KEY, title TEXT, artist TEXT,
                filename TEXT UNIQUE, duration REAL, source_id TEXT, added_at TEXT);
            CREATE TABLE devices(id TEXT PRIMARY KEY, name TEXT, ip TEXT, mac TEXT,
                user_agent TEXT, last_seen TEXT);
            CREATE TABLE queue(id INTEGER PRIMARY KEY, track_id INTEGER,
                device_id TEXT, added_at TEXT);
            INSERT INTO tracks VALUES(42,'Test','Artist','test.mp3',1,'test-source',CURRENT_TIMESTAMP);
            INSERT INTO devices VALUES('a','Alice','127.0.0.1',NULL,'',CURRENT_TIMESTAMP);
            INSERT INTO queue VALUES(17,42,'a',CURRENT_TIMESTAMP);
            INSERT INTO queue VALUES(23,42,'a',CURRENT_TIMESTAMP);
        """)


def check(room, phase):
    host, port = "127.0.0.1", 5556
    with patch("gomusic.app.host_addresses", return_value={host}):
        app, _ = create_app(room, testing=True, host=host, port=port)
    base = f"http://{host}:{port}"
    with make_server(host, port, app) as server, requests.Session() as client:
        client.trust_env = False
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            assert client.get(base + "/", timeout=5).ok
            tracks = client.get(base + "/api/tracks", timeout=5).json()
            assert [t["id"] for t in tracks] == [42]
            assert client.get(base + "/media/test.mp3", timeout=5).content == AUDIO
            queue = client.get(base + "/api/queue", timeout=5).json()
            expected = [23] if phase == "restart" else [17, 23]
            assert [(q["id"], q["track_id"], q["added_by"]) for q in queue] == [
                (key, 42, "Alice") for key in expected
            ]
            if phase == "upgrade":
                assert client.delete(base + "/api/queue/17", timeout=5).status_code == 204
        finally:
            server.shutdown()
            thread.join()
    with closing(sqlite3.connect(room / "gomusic.db")) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute("SELECT position FROM queue WHERE id=23").fetchone() == (23,)
        assert db.execute("SELECT source_url FROM tracks").fetchone() == (
            "https://www.youtube.com/watch?v=test-source",
        )


if __name__ == "__main__":
    os.environ["GOMUSIC_ONLINE_ARTWORK"] = "0"
    context = multiprocessing.get_context("spawn")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        room = root / "room"
        seed(room)
        backup = shutil.copytree(room, root / "backup")
        for phase in ("upgrade", "restart", "restore"):
            if phase == "restore":
                room = shutil.copytree(backup, root / "restored")
            process = context.Process(target=check, args=(room, phase))
            process.start()
            process.join(45)
            if process.is_alive():
                process.kill()
                process.join()
                raise TimeoutError(phase)
            if process.exitcode:
                raise SystemExit(f"{phase} failed with exit code {process.exitcode}")
            print(f"{phase} passed")
