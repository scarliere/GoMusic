import json
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store


@pytest.fixture
def room(tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, sockets = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    store = Store(tmp_path / "gomusic.db")
    store.register_device("a", "Listener", "127.0.0.1", None, "")
    return app.test_client(), sockets.test_client(app), store, app.extensions["lyrics_worker"]


def test_download_published_before_lookup_and_queue_is_independent(room, tmp_path):
    client, listener, store, worker = room
    worker.configure("https://example.org/music")
    started, release = Event(), Event()

    def lookup(track, contact):
        started.set()
        if not release.wait(10):
            raise TimeoutError
        return "[00:01]Ready"

    process = Mock(stdout=[])
    process.wait.return_value = 0
    result = SimpleNamespace(title="Matched", artist="Artist", source="test", confidence=1.0, album="", album_artist="")
    with (
        patch.object(worker, "_lookup", side_effect=lookup),
        patch("gomusic.app.downloader_version", return_value="test"),
        patch("gomusic.app.deno_path", return_value="deno"),
        patch("gomusic.app.javascript_runtime_available", return_value=True),
        patch("gomusic.app.ffmpeg_available", return_value=True),
        patch("gomusic.app.subprocess.Popen", return_value=process),
        patch("gomusic.core.library.files.inspect_mp3", return_value=("Raw", "Artist", 180)),
        patch("gomusic.library_routes.resolve_title_from_cache", return_value=None),
        patch("gomusic.library_routes.resolve_metadata", return_value=result),
        patch("gomusic.library_routes.resolve_artist", return_value=SimpleNamespace(id=None, name="Artist")),
        patch("gomusic.library_routes.catalog_video_match", return_value=None),
        patch("gomusic.library_routes.write_tags"),
    ):
        def download(source):
            (tmp_path / "music" / f"Raw [{source}].mp3").write_bytes(b"sample")
            assert client.post("/api/downloads", json={"url": f"https://youtu.be/{source}"}).status_code == 202

        thread = Thread(target=worker.process_next, daemon=True)
        thread.start()
        try:
            download("abcdefghijk")
            assert started.wait(5)
            events = listener.get_received()
            assert any(e["name"] == "library_changed" for e in events)
            assert any(e["name"] == "downloads_changed" and e["args"][0][0]["status"] == "completed"
                       for e in events)
            track = client.get("/api/tracks").json[0]
            assert track["title"] == "Matched"
            assert client.post("/api/queue", json={"track_id": track["id"], "device_id": "a"}).status_code == 204
            assert client.get("/api/queue").json[0]["track_id"] == track["id"]
            url = f"/api/tracks/{track['id']}/lyrics"
            assert client.get(url).json == []
            assert worker.pending.empty()
            download("lmnopqrstuv")
            second, _ = worker.pending.get(timeout=5)
            assert second != track["id"] and thread.is_alive()
        finally:
            release.set()
            thread.join(5)
    assert client.get(url).json == [[1000, "Ready"]]
    assert any(e["name"] == "lyrics_ready" and e["args"] == [track["id"]] for e in listener.get_received())


def test_admin_lyrics_opt_in(room):
    client, _, store, worker = room
    url = "/api/admin/lyrics"
    worker.submit(1)
    assert worker.pending.empty()
    assert client.get(url).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="token")
    assert client.get(url).json == {"contact": ""}
    assert client.post(url, json={"contact": "test@example.org"}).status_code == 403
    headers = {"X-GoMusic-CSRF": "token"}
    assert client.post(url, headers=headers, json={"contact": "bad\nvalue"}).status_code == 400
    assert client.post(url, headers=headers, json={"contact": "test@example.org"}).status_code == 200
    assert store.setting("lyrics.contact") == "test@example.org"
    worker.submit(1)
    assert client.post(url, headers=headers, json={"contact": ""}).status_code == 200
    with patch.object(worker, "_download") as download:
        worker.process_next()
        download.assert_not_called()


def test_matching_and_manual_files(room, tmp_path):
    _, _, store, worker = room
    worker.configure("test@example.org")
    song = tmp_path / "music" / "test.mp3"
    song.touch()
    track = store.add_track("Song", "Artist", song.name, 180)
    lrc = song.with_suffix(".lrc")
    with patch("gomusic.core.downloads.lyrics.requests.get") as get:
        response = get.return_value.__enter__.return_value
        response.status_code = 200
        record = dict(trackName="Song", artistName="Artist", duration=180, syncedLyrics="[00:01]Line")
        for change in ({"duration": 195}, {"trackName": "Live"}, {"syncedLyrics": "Plain"}, {}):
            response.iter_content.return_value = [json.dumps(record | change).encode()]
            worker.next_request = 0
            worker.submit(track)
            worker.process_next()
            assert lrc.exists() == (not change)
        assert lrc.read_text() == "[00:01]Line"
        lrc.write_text("Manual")
        get.reset_mock()
        worker.next_request = 0
        worker.submit(track)
        worker.process_next()
        get.assert_not_called()
        assert lrc.read_text() == "Manual"
