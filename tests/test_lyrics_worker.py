import json
import time
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import requests

from gomusic.core.downloads.lyrics import LyricsWorker, rank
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
        return dict(text="[00:01]Ready", score=90, delta=0)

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
            _, _, second, _ = worker.pending.get(timeout=5)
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
        record = dict(trackName="Song", artistName="Artist", duration=180, syncedLyrics="[00:01]Line\n[02:00]End")
        for change in ({"duration": 195}, {"trackName": "Live"}, {"syncedLyrics": "Plain"}, {}):
            worker.retry_missing()
            response.iter_content.return_value = [json.dumps(record | change).encode()]
            worker.next_request = 0
            worker.submit(track)
            worker.process_next()
            assert lrc.exists() == (not change)
        assert lrc.read_text() == "[00:01]Line\n[02:00]End"
        lrc.write_text("Manual")
        get.reset_mock()
        worker.next_request = 0
        worker.submit(track)
        worker.process_next()
        get.assert_not_called()
        assert lrc.read_text() == "Manual"


RECORD = dict(trackName="Song", artistName="Artist", duration=180, albumName="Album",
              syncedLyrics="[00:01]Start\n[02:30]End")


@pytest.mark.parametrize("title", [
    "Remembering Sunday feat. Lindsey Stirling & Lisa Gaskarth (ATL\u2019s Version)",
    "Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) - ATL's Version",
])
def test_remembering_sunday(title):
    track = dict(title=title,
                 artist="All Time Low", duration=180)
    original = dict(RECORD, trackName="Remembering Sunday", artistName=track["artist"])
    assert rank(track, original)[1] == "recording version mismatch"
    rerecorded = "Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) [Rerecorded]"
    assert rank(track, dict(original, trackName=rerecorded))[0]["score"] == 90
    assert rank(track, dict(original, trackName=track["title"]))[0]["score"] == 90
    assert not rank(track, dict(original, trackName=track["title"].replace("Lisa", "Other")))[0]


@pytest.mark.parametrize("delta,album,score", [(2,"",90),(5,"",85),(6,"",78),(8,"Album (Deluxe)",88),(9,"Album",79)])
def test_timing_bands(delta, album, score):
    track = dict(title="Song", artist="Artist", album=album, duration=180)
    assert rank(track, dict(RECORD, duration=180+delta))[0]["score"] == score
    for change in (dict(instrumental=True), dict(artistName="Other"), dict(trackName="Song (Live)"),
                   dict(syncedLyrics="[02:00]A\n[00:01]B"), dict(syncedLyrics="[00:01]A\n[00:02]B")):
        assert not rank(track, RECORD | change)[0]


def test_backfill_and_suggestions(room, tmp_path):
    client, _, store, worker = room
    worker.configure("test@example.org")
    song = tmp_path / "music" / "sample.mp3"
    song.touch()
    key = store.add_track("Song", "Artist", song.name, 180, album="Album")
    with patch.object(worker, "_request", side_effect=[None, None, [RECORD, dict(RECORD,
                       syncedLyrics="[00:03]Other\n[02:31]End")]]) as lookup:
        worker.process_next()
    assert [c.args[0] for c in lookup.call_args_list] == ["get", "get", "search"]
    assert lookup.call_args_list[0].args[1]["album_name"] == "Album"
    assert "album_name" not in lookup.call_args_list[1].args[1]
    assert not song.with_suffix(".lrc").exists()
    assert worker.next_job() is None
    url = "/api/admin/lyrics?jobs&review&q=Song"
    assert client.get(url).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="token")
    result = client.get(url).json
    assert result["counts"] == {"suggested": 1}
    assert result["jobs"][0]["reason"] == "ambiguous matches"
    assert "Start" not in json.dumps(result)
    state = client.get(f"/api/tracks/{key}/lyrics/edit").json["automatic"]
    assert state["choice"]["lines"][0] == [1000, "Start"]
    assert client.post(url).status_code == 403
    assert client.post(url, headers={"X-GoMusic-CSRF":"token"}).status_code == 200
    assert worker.next_job() == key
    with patch.object(worker, "_request", return_value=RECORD):
        worker.process_next()
    assert song.with_suffix(".lrc").read_text() == RECORD["syncedLyrics"]


@pytest.mark.parametrize("change", ["edit", "metadata", "file", "cancel", "local"])
def test_inflight_changes(room, tmp_path, change):
    _, _, store, worker = room
    worker.configure("test@example.org")
    song = tmp_path / "music" / "sample.mp3"
    song.touch()
    key = store.add_track("Song", "Artist", song.name, 180)
    path = song.with_suffix(".lrc")

    def lookup(*args):
        if change == "edit":
            assert store.save_lyric_edit(key, 200, "Needs correction", "saved", "signature", 0)
        elif change == "metadata":
            store.update_metadata(key, "New", "Artist", "manual", 1)
        elif change == "file":
            song.write_bytes(b"changed")
        elif change == "local":
            path.write_text("Local")
        else:
            worker.configure("")
            worker.configure("test@example.org")
        return RECORD

    with patch.object(worker, "_request", side_effect=lookup):
        worker.process_next()
    if change == "local":
        assert path.read_text() == "Local"
    else:
        assert not path.exists()
    if change == "edit":
        assert store.lyric_edit(key)["offset_ms"] == 200


@pytest.mark.parametrize("status,delay", [(429,123),(503,3600),(0,1800),(404,604800)])
def test_persistent_retry(room, tmp_path, status, delay):
    _, _, store, worker = room
    worker.configure("test@example.org")
    (tmp_path / "music" / "sample.mp3").touch()
    key = store.add_track("Song", "Artist", "sample.mp3", 180)
    with patch("gomusic.core.downloads.lyrics.requests.get") as get:
        if status:
            response = get.return_value.__enter__.return_value
            response.status_code = status
            response.headers = {"Retry-After":"123"}
        else:
            get.side_effect = requests.ConnectionError("private")
        worker.process_next()
    fresh = LyricsWorker(Store(tmp_path / "gomusic.db"), worker.music_dir, worker.socketio)
    assert fresh.next_job() is None
    job = fresh.progress("", False)["jobs"][0]
    assert abs(job["due"] - time.time() - delay) < 5
    assert "private" not in str(job)
    if status in (429, 503):
        assert fresh.cooldown == job["due"]
    with store.connect() as db:
        db.execute("UPDATE tracks SET album='Found' WHERE id=?", (key,))
    assert fresh.next_job() == key


def test_priority_and_upgrade(room, tmp_path):
    _, _, store, worker = room
    worker.configure("test@example.org")
    first, queued, current = [store.add_track(name, "Artist", name+".mp3", 180)
                              for name in ("First", "Queued", "Current")]
    with store.connect() as db:
        db.execute("DELETE FROM lyric_jobs")
    Store(tmp_path / "gomusic.db")
    assert worker.next_job() == first
    store.enqueue(queued, "a")
    assert worker.next_job() == queued
    worker.room.player_state = {"track": {"track_id": current}}
    assert worker.next_job() == current
    worker.submit(first)
    key = worker.search(first, "manual")
    with patch.object(worker, "_request", return_value=[]):
        worker.process_next()
    assert not worker.results(first, key)["pending"]


def test_disable_while_selecting_job(room, tmp_path):
    _, _, store, worker = room
    worker.configure("test@example.org")
    (tmp_path / "music" / "test.mp3").touch()
    key = store.add_track("Song", "Artist", "test.mp3", 180)

    def disable():
        worker.configure("")
        return key

    with patch.object(worker, "next_job", side_effect=disable), patch.object(worker, "_request") as request:
        worker.process_next()
        request.assert_not_called()
    assert worker.progress("", False)["jobs"][0]["attempts"] == 0
