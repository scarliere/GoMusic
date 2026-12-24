"""Playback and queue contracts across HTTP and Socket.IO clients."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock, patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store
from gomusic.playback_events import register_playback_events


@pytest.fixture
def room(tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, sockets = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    store = Store(tmp_path / "gomusic.db")
    store.register_device("a", "Alice", "127.0.0.1", None, "")
    for name in ("One", "Two"):
        store.add_track(name, "Artist", name + ".mp3", 60)
    return app, sockets, store


def test_queue_changes_broadcast_only_on_success(room):
    app, sockets, store = room
    client = app.test_client()
    listener = sockets.test_client(app)
    url = "/api/queue"
    assert not listener.emit("queue_reorder", {}, callback=True)["ok"]
    assert client.post(url, json={}).status_code == 400
    assert client.post(url + "/random", json={"count": 0}).status_code == 400
    result = client.post(url + "/random", json={"device_id": "a", "count": 3})
    items = client.get(url).json
    assert result.json == {"added": 2, "queue": items}
    assert {row["track_id"] for row in items} == {track["id"] for track in store.tracks()}
    assert client.post(url + "/random", json={"device_id": "a"}).status_code == 409
    assert client.delete(f"{url}/{items[0]['id']}").status_code == 204
    assert client.post(url, json={"track_id": items[0]["track_id"], "device_id": "a"}).status_code == 204
    updates = [event["args"][0] for event in listener.get_received() if event["name"] == "queue_changed"]
    assert updates == [items, items[1:], store.queue()]
    listener.disconnect()


def test_commands_and_state_follow_playback_owner(room):
    app, sockets, store = room
    owner, remote = sockets.test_client(app), sockets.test_client(app)
    for client, name in ((owner, "Alice"), (remote, "Bob")):
        status = client.emit("join_player", {"device_id": name, "name": name}, callback=True)
        assert status["is_master"] == (client is owner)
    assert owner.emit("playback_lease", callback=True)
    assert not remote.emit("playback_lease", callback=True)
    owner.get_received()
    remote.get_received()
    state = {"track": store.tracks()[0], "time": 12, "paused": True}
    remote.emit("player_state", state)
    owner.emit("player_state", state)
    received, = remote.get_received()
    assert received["name"] == "player_state" and received["args"][0]["time"] == 12
    skip = {"type": "next", "confirmation": "SKIP"}
    remote.emit("player_command", {"type": "next"})
    owner.emit("player_command", skip)
    remote.emit("player_command", skip)
    app.extensions["prayer_scheduler"].room.start_prayer_lock("Test")
    for command in (skip, {"type": "toggle"}, {"type": "seek", "value": 15}):
        remote.emit("player_command", command)
    volume = {"type": "volume", "value": 0.5}
    remote.emit("player_command", volume)
    assert [(e["name"], e["args"]) for e in owner.get_received()] == [
        ("player_command", [skip]), ("player_command", [volume])
    ]
    assert remote.get_received() == []
    owner.emit("playback_stopped")
    owner.disconnect()
    assert remote.emit("playback_lease", callback=True)
    remote.disconnect()


def test_overlapping_handoffs_finish_with_current_owner(room):
    app, _, store = room
    playback = app.extensions["prayer_scheduler"].room
    playback.join("a", "a", "Alice", True)
    playback.join("b", "b", "Bob", True)
    assert playback.renew("a")
    sockets = Mock()
    broadcast = register_playback_events(sockets, store, playback, None,
                                         request_is_host=None, forget_guest=None, flush_pending_tags=None)
    paused, overtaken = Event(), Event()
    owners = {}

    def deliver(event, status, to):
        if to == "a" and not status["is_master"]:
            paused.set()
            overtaken.wait(0.5)
        if to == "a" and status["is_master"]:
            overtaken.set()
        owners[to] = status["is_master"]

    sockets.emit.side_effect = deliver
    assert playback.assume_control("b")
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(broadcast)
        assert paused.wait(5)
        assert playback.assume_control("a")
        broadcast()
        first.result()
    assert owners == {"a": True, "b": False}
    assert playback.renew("a") and not playback.renew("b")
