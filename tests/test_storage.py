import sqlite3
import subprocess
import sys
from unittest.mock import patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store


def test_connection_commits_rolls_back_and_closes(tmp_path):
    store = Store(tmp_path / "gomusic.db")
    with store.connect() as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        db.execute("INSERT INTO settings(key,value) VALUES('test','saved')")
    with pytest.raises(sqlite3.ProgrammingError):
        db.execute("SELECT 1")

    with pytest.raises(ValueError, match="abort"):
        with store.connect() as failed:
            failed.execute("UPDATE settings SET value='discard' WHERE key='test'")
            raise ValueError("abort")
    with pytest.raises(sqlite3.ProgrammingError):
        failed.execute("SELECT 1")
    assert store.setting("test") == "saved"


def test_database_can_move_immediately_after_use(tmp_path):
    path = tmp_path / "gomusic.db"
    store = Store(path)
    for i in range(3):
        store.save_setting("test", str(i))
        assert store.queue() == []
    moved = path.rename(tmp_path / "moved.db")
    assert Store(moved).setting("test") == "2"
    moved.unlink()


@pytest.fixture
def room(tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, sockets = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    store = Store(tmp_path / "gomusic.db")
    store.register_device("a", "Alice", "127.0.0.1", None, "")
    tracks = [store.add_track(name, "Artist", name + ".mp3", 60) for name in "ABC"]
    return app, sockets, store, tracks


def test_playlist_routes_and_broadcasts(room):
    app, sockets, store, tracks = room
    client = app.test_client()
    listener = sockets.test_client(app)
    assert b'id="admin-link"' in client.get("/playlists").data
    guest = client.get("/playlists", environ_overrides={"REMOTE_ADDR": "192.168.1.20"})
    assert guest.status_code == 200 and b'id="admin-link"' not in guest.data

    url = "/api/playlists"
    data = {"name": "Mix", "track_ids": tracks, "device_id": "a"}
    created = client.post(url, json=data)
    assert created.status_code == 201
    key = created.json["id"]
    item = f"{url}/{key}"
    assert client.get(url).json[0]["id"] == key
    assert client.get(item).json == created.json
    assert client.post(url, json=data).status_code == 409
    invalid = client.post(url, json={**data, "track_ids": [True]})
    assert invalid.status_code == 400
    assert invalid.json == {"error": "Every playlist track ID must be a number"}

    updated = client.put(item, json={**data, "name": "New", "revision": created.json["revision"]})
    assert updated.status_code == 200
    assert updated.json["name"] == "New"
    queued = client.post(item + "/queue", json={"device_id": "a"})
    assert queued.status_code == 200
    assert queued.json == {"added": len(tracks), "queue": store.queue()}
    deleted = client.delete(item, json={"revision": updated.json["revision"]})
    assert deleted.status_code == 204 and not deleted.data
    assert client.get(item).status_code == 404
    assert [(e["name"], e["args"][0]) for e in listener.get_received()] == [
        ("playlists_changed", {"id": key}),
        ("playlists_changed", {"id": key}),
        ("queue_changed", queued.json["queue"]),
        ("playlists_changed", {"id": key, "deleted": True}),
    ]
    listener.disconnect()


def test_stale_playlist_edit_and_delete_return_current_revision(room):
    app, _, store, tracks = room
    playlist = store.create_playlist("Mix", tracks, "a")
    url = f"/api/playlists/{playlist['id']}"
    edit = dict(name="Updated", track_ids=tracks[::-1], revision=playlist["revision"])
    client = app.test_client()
    saved = client.put(url, json=edit)
    assert saved.status_code == 200
    for response in (client.put(url, json={**edit, "name": "Stale"}),
                     client.delete(url, json={"revision": playlist["revision"]})):
        assert response.status_code == 409
        assert response.json["playlist"] == saved.json
    assert client.get(url).json == saved.json


def test_stale_reorder_keeps_winning_queue_for_both_clients(room):
    app, sockets, store, tracks = room
    for track in tracks:
        store.enqueue(track, "a")
    clients = [sockets.test_client(app) for _ in range(2)]
    for client, name in zip(clients, ("a", "b")):
        client.emit("join_player", {"device_id": name, "name": name}, callback=True)
    base = [row["id"] for row in store.queue()]
    winner = clients[0].emit("queue_reorder", {"base_ids": base, "ordered_ids": base[::-1]}, callback=True)
    assert winner["ok"]
    assert [row["id"] for row in winner["queue"]] == base[::-1]
    stale = clients[1].emit("queue_reorder", {"base_ids": base, "ordered_ids": base[1:] + base[:1]}, callback=True)
    assert not stale["ok"] and stale["conflict"]
    assert stale["queue"] == winner["queue"] == store.queue()
    for client in clients:
        updates = [e["args"][0] for e in client.get_received() if e["name"] == "queue_changed"]
        assert updates == [winner["queue"]]
        client.disconnect()


def test_abrupt_exit_discards_only_uncommitted_changes(tmp_path):
    path = tmp_path / "room.db"
    Store(path).save_setting("test", "committed")
    child = """import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1])
db.execute("UPDATE settings SET value='partial' WHERE key='test'")
db.execute("INSERT INTO settings VALUES('unfinished', zeroblob(4000000))")
os._exit(23)"""
    assert subprocess.run([sys.executable, "-c", child, str(path)], timeout=20).returncode == 23
    store = Store(path)
    assert store.setting("test") == "committed"
    assert store.setting("unfinished") is None
    with store.connect() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
