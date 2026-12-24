"""Lyric review and alternative matching in a disposable room."""
from unittest.mock import patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store


def reopen(root):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        return create_app(root, testing=True, host="127.0.0.1", port=5556)


@pytest.fixture
def room(tmp_path):
    app, socket = reopen(tmp_path)
    store = Store(tmp_path / "gomusic.db")
    (tmp_path / "music" / "song.mp3").write_bytes((bytes.fromhex("fffb9000") + bytes(413)) * 6)
    track_id = store.add_track("Song", "Singer", "song.mp3", 80)
    path = tmp_path / "music" / "song.lrc"
    path.write_text("[offset:+200]\n[00:02.5]A\n[00:04]B", encoding="utf8")
    return app.test_client(), socket.test_client(app), f"/api/tracks/{track_id}/lyrics", path


HEADERS = {"X-GoMusic-Lyrics": "1"}


def test_review_persistence_conflicts_and_file_change(room, tmp_path):
    client, listener, url, path = room
    state = client.get(url + "/edit").json
    assert state["status"] == "Downloaded"
    body = dict(revision=state["revision"], signature=state["signature"], offset=-500, status="Verified")
    assert client.put(url + "/edit", json=body, headers=HEADERS).status_code == 200
    assert listener.get_received()[0]["name"] == "lyrics_ready"
    assert client.get(url).json == [[1800, "A"], [3300, "B"]]
    assert client.put(url + "/edit", json=body, headers=HEADERS).status_code == 409
    restored = reopen(tmp_path)[0].test_client()
    state = restored.get(url + "/edit").json
    assert state["status"] == "Verified" and state["offset"] == -500
    body.update(revision=state["revision"], offset=0, status="Needs correction")
    assert restored.put(url + "/edit", json=body, headers=HEADERS).json["status"] == "Needs correction"
    assert restored.get(url).json == [[2300, "A"], [3800, "B"]]
    path.write_text("[00:09]Changed")
    assert restored.get(url + "/edit").json["status"] == "Downloaded"
    path.unlink()
    assert restored.get(url + "/edit").json["status"] == "Missing"


def test_editor_limits_and_access(room):
    client, _, url, _ = room
    guest = {"REMOTE_ADDR": "192.168.1.45"}
    assert b"lyric-editor" not in client.get("/library/edit", environ_overrides=guest).data
    assert client.get(url + "/edit", environ_overrides=guest).status_code == 403
    assert client.put(url + "/edit", headers=HEADERS, json={}, environ_overrides=guest).status_code == 403
    assert client.put(url + "/edit", json={}).status_code == 403
    assert client.post(url + "/search", headers=HEADERS, json={"query": "Song"}).status_code == 409
    for offset in ("100", 1, True, 60100, -60500):
        assert client.put(url + "/edit", headers=HEADERS,
                          json={"offset": offset, "status": "Verified"}).status_code == 400


def test_background_search_preview_and_undo(room):
    client, _, url, path = room
    worker = client.application.extensions["lyrics_worker"]
    worker.configure("test@example.org")
    original = path.read_bytes()
    with patch.object(worker, "_request", return_value=[
        {"trackName": "No timing", "plainLyrics": "plain"},
        {"trackName": "Alt", "artistName": "Singer", "albumName": "Album",
         "duration": 80, "syncedLyrics": "[00:01]New"},
    ]) as lookup:
        job = client.post(url + "/search", headers=HEADERS, json={"query": "Singer Alt"})
        assert job.status_code == 202
        key = job.json["key"]
        result = url + "/search?key=" + key
        assert client.get(result).json["pending"]
        lookup.assert_not_called()
        worker.process_next()
        lookup.assert_called_once_with("search", {"q": "Singer Alt"}, "test@example.org")
    assert len(client.get(result).json["choices"]) == 1
    assert client.get(url).json[0] == [2300, "A"]
    data = client.get(url + "/edit").json
    data.update(choice=0, search=key, offset=100, status="Verified")
    saved = client.put(url + "/edit", headers=HEADERS, json=data).json
    assert client.get(url).json == [[1100, "New"]]
    saved.update(choice="local", offset=0, status="Downloaded")
    assert client.put(url + "/edit", headers=HEADERS, json=saved).status_code == 200
    assert client.get(url).json[0] == [2300, "A"]
    assert path.read_bytes() == original
