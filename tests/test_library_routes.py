"""Library HTTP and player interactions in a disposable room."""

import re
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setenv("GOMUSIC_TUNING_HOME", str(tmp_path / "tuning"))
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, sockets = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    listener = sockets.test_client(app)
    yield app.test_client(), listener, Store(tmp_path / "gomusic.db")
    listener.disconnect()


def test_upload_range_and_delete_notifications(room):
    client, listener, store = room
    assert client.post("/api/tracks", data={"file": (BytesIO(b"x"), "x.txt")}).status_code == 400
    response = client.post("/api/tracks", data={"file": (BytesIO(b"sample"), "sample.mp3")})
    assert response.status_code == 201
    track = response.json["id"]
    with client.get("/media/sample.mp3", headers={"Range": "bytes=1-3"}) as partial:
        assert partial.status_code == 206
        assert partial.data == b"amp"
    store.register_device("a", "Listener", "127.0.0.1", None, "")
    store.enqueue(track, "a")
    playlist = store.create_playlist("Mix", [track], "a")
    deleted = client.delete(f"/api/tracks/{track}")
    assert deleted.status_code == 200
    assert deleted.json == {"deleted": track, "removed_queue_items": 1, "affected_playlist_ids": [playlist["id"]]}
    assert client.get("/media/sample.mp3").status_code == 404
    assert [(e["name"], e["args"]) for e in listener.get_received()] == [
        ("library_changed", []), ("library_changed", []), ("queue_changed", [[]]),
        ("playlists_changed", [{"track_id": track, "deleted": True}]),
    ]


def test_playing_track_defers_tags_and_rejects_deletion(room, tmp_path):
    client, player, store = room
    (tmp_path / "music" / "one.mp3").touch()
    track = store.add_track("Old", "Artist", "one.mp3", 120)
    other = store.add_track("Next", "Artist", "two.mp3", 120)
    player.emit("join_player", {"name": "Test", "device_id": "a"}, callback=True)
    assert player.emit("playback_lease", callback=True)
    player.emit("player_state", {"track": store.track(track), "paused": False})
    url = f"/api/tracks/{track}"
    with patch("gomusic.library_routes.write_tags") as write, patch("gomusic.library_routes.resolve_artist") as artist:
        artist.return_value.id = None
        artist.return_value.name = "Artist"
        edited = client.patch(url, json={"title": "Updated", "artist": "Artist"})
        assert edited.status_code == 200 and edited.json["title"] == "Updated"
        assert client.delete(url).status_code == 409
        write.assert_not_called()
        player.emit("player_state", {"track": store.track(other), "paused": False})
        write.assert_called_once_with(tmp_path / "music" / "one.mp3", "Updated", "Artist")


def test_download_and_rescan_share_metadata_lookup(tmp_path):
    with (
        patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}),
        patch("gomusic.app.DownloadManager") as manager,
    ):
        app, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    download = manager.call_args.args[0]
    source = "abcdefghijk"
    path = tmp_path / "music" / f"Original [{source}].mp3"
    path.write_bytes(b"sample")
    process = Mock(stdout=[])
    process.wait.return_value = 0
    result = SimpleNamespace(title="Matched", artist="Artist", source="test", confidence=1.0, album="Release", album_artist="Artist")
    with (
        patch("gomusic.app.downloader_version", return_value="test"),
        patch("gomusic.app.deno_path", return_value="deno"),
        patch("gomusic.app.javascript_runtime_available", return_value=True),
        patch("gomusic.app.ffmpeg_available", return_value=True),
        patch("gomusic.app.subprocess.Popen", return_value=process),
        patch("gomusic.library_routes.resolve_title_from_cache", return_value=None) as cached,
        patch("gomusic.library_routes.resolve_metadata", return_value=result) as lookup,
        patch("gomusic.library_routes.resolve_artist", return_value=SimpleNamespace(id=None, name="Artist")),
        patch("gomusic.library_routes.catalog_video_match", return_value=None),
        patch("gomusic.library_routes.write_tags") as write,
    ):
        track_id = download(SimpleNamespace(url=f"https://youtu.be/{source}"), Mock())
        lookup.assert_called_once_with(path, source, path.stem)
        write.assert_called_once_with(path, "Matched", "Artist")
        cached.reset_mock()
        lookup.reset_mock()
        response = app.test_client().post("/api/tracks/resolve?force=1")
        assert response.json["resolved"] == 1
        assert [c.args[1] for c in cached.call_args_list] == [path.stem, "Matched"]
        lookup.assert_called_once_with(path, source, "Matched")
    track = Store(tmp_path / "gomusic.db").track(track_id)
    assert track["source_id"] == source
    assert (track["album"], track["album_artist"]) == ("Release", "Artist")

def test_local_lyrics(room, tmp_path):
    client, _, store = room
    track = store.add_track("Song", "Artist", "song.mp3")
    url = f"/api/tracks/{track}/lyrics"
    assert client.get(url).json == []
    path = tmp_path / "music" / "song.lrc"
    path.write_text("[offset:+100]\n[00:03.50][00:01.2]Hello\n[00:02.125]Again\n[99:66]bad", encoding="utf-8-sig")
    assert client.get(url).json == [[1100, "Hello"], [2025, "Again"], [3400, "Hello"]]
    path.write_bytes(b"x" * (256 * 1024 + 1))
    assert client.get(url).json == []
    (tmp_path / "outside.lrc").write_text("[00:01]Private")
    outside = store.add_track("Other", "Artist", "../outside.mp3")
    assert client.get(f"/api/tracks/{outside}/lyrics").json == []
    assert client.get("/api/tracks/9999/lyrics").status_code == 404


def test_select_filtered_across_pages_and_queue_atomically(room):
    client, player, store = room
    store.register_device("a", "Alice", "127.0.0.1", None, "")
    with store.connect() as db:
        db.executemany("INSERT INTO tracks(title,artist,filename) VALUES(?,?,?)",
                       [(str(i), "Band", f"{i}.mp3") for i in range(85)])
    extra = store.add_track("Other", "Artist", "extra.mp3")
    ids = client.get("/api/tracks?ids=1&q=Band&direction=desc").json
    assert ids == [t["id"] for t in store.tracks("Band", direction="desc")]
    assert len(ids) == 85 and extra not in ids
    def queue(keys):
        return client.post("/api/queue", json={"device_id": "a", "track_ids": keys})
    for invalid in ([], [1, 1], [True], [1, None], [1, 99999], "1"):
        assert queue(invalid).status_code == 400
    assert not store.queue() and not player.get_received()
    assert queue([extra, *ids]).status_code == 204
    event, = player.get_received()
    assert event["name"] == "queue_changed"
    assert [row["track_id"] for row in event["args"][0]] == [extra, *ids]


def test_host_selection_preview_edit_and_confirmed_removal(room, tmp_path):
    client, player, store = room
    url = "/api/tracks/selection"
    ids = []
    for name in ("one", "two"):
        (tmp_path / "music" / f"{name}.mp3").touch()
        ids.append(store.add_track(name, "Artist", f"{name}.mp3"))
    headers = {"X-GoMusic-Selection": "1"}
    def submit(action, **kwargs):
        return client.post(url, headers=headers, json=dict(track_ids=ids, action=action, **kwargs))
    assert client.post(url, json={}).status_code == 403
    assert client.post(url, json={}, headers=headers, environ_overrides={"REMOTE_ADDR": "192.168.1.7"}).status_code == 403
    preview = submit("preview").json
    assert submit("remove", preview=preview).status_code == 400
    assert submit("edit", fields={"filename": "bad"}, preview=preview).status_code == 400
    with patch("gomusic.library_routes.resolve_artist", return_value=SimpleNamespace(name="Band", id=None)):
        result = submit("edit", preview=preview, fields={"artist": "Band"})
    assert result.json == {"failed": []}
    assert [(t["title"], t["artist"]) for t in store.tracks()] == [("one", "Band"), ("two", "Band")]
    assert submit("remove", preview=preview, confirm="DELETE").status_code == 409
    preview = submit("preview").json
    player.emit("join_player", {"name": "Test", "device_id": "a"}, callback=True)
    assert player.emit("playback_lease", callback=True)
    player.emit("player_state", {"track": store.track(ids[0]), "paused": False})
    assert submit("remove", preview=preview, confirm="DELETE").json == {"failed": [ids[0]]}
    assert (tmp_path / "music" / "one.mp3").exists()
    assert not (tmp_path / "music" / "two.mp3").exists()
    assert store.track(ids[1]) is None


def test_background_selection_skips_manual_and_rejects_overlap(room):
    client, player, store = room
    first = store.add_track("One", "Artist", "one.mp3")
    second = store.add_track("Two", "Artist", "two.mp3")
    store.update_metadata(first, "Manual", "Artist", "manual", 1)
    url = "/api/tracks/selection"
    headers = {"X-GoMusic-Selection": "1"}
    body = {"action": "preview", "track_ids": [first, second]}
    body["preview"] = client.post(url, json=body, headers=headers).json
    body["action"] = "identify"
    with patch("flask_socketio.SocketIO.start_background_task") as start:
        assert client.post(url, json=body, headers=headers).status_code == 202
        assert client.post(url, json=body, headers=headers).status_code == 409
        worker, rows = start.call_args.args
    with patch("gomusic.library_routes.resolve_metadata", return_value=None) as resolve:
        worker(rows)
    resolve.assert_called_once()
    assert resolve.call_args.args[0].name == "two.mp3"
    assert client.get(url + "/status").json == {"total": 2, "done": 2, "resolved": 0}


@pytest.mark.parametrize("artist", ["All Time Low", "Unknown artist"])
def test_title_suggestion_is_optional_and_clears_after_save(room, tmp_path, artist):
    client, _, store = room
    title = "Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) - ATL's Version"
    expected = "Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) (ATL's Version)"
    (tmp_path / "music" / "sample.mp3").touch()
    key = store.add_track(title, artist, "sample.mp3", 256)
    if artist != "Unknown artist":
        store.update_metadata(key, title, artist, "manual", 1)
    assert client.get("/api/tracks").json[0]["suggested_title"] == expected
    assert client.get("/api/tracks?limit=1").json["tracks"][0]["suggested_title"] == expected
    assert client.get("/api/tracks?ids=1").json == [key]
    page = client.get("/library/edit").get_data(as_text=True)
    assert page.count("Use suggestion") == 1
    assert "Lindsey Stirling &amp; Lisa Gaskarth) (ATL&#39;s Version)" in page
    assert store.track(key)["title"] == title
    with patch("gomusic.library_routes.write_tags") as write, patch("gomusic.library_routes.resolve_artist") as resolve:
        resolve.return_value.id = None
        assert client.patch(f"/api/tracks/{key}", json=dict(title=expected, artist=artist)).status_code == 200
        write.assert_called_once_with(tmp_path / "music" / "sample.mp3", expected, artist)
    assert "suggested_title" not in client.get("/api/tracks").json[0]
    assert "Use suggestion" not in client.get("/library/edit").get_data(as_text=True)


def test_conservative_title_suggestions():
    from gomusic.core.library.artwork import suggested_title
    assert suggested_title("Song feat. Guest (ATL's Version)") == "Song (feat. Guest) (ATL's Version)"
    assert suggested_title("Song - Re-recorded") == "Song (Re-recorded)"
    for title in ("Song", "Song - Live", "Song (feat. Guest) [Rerecorded]", "Song - Live - ATL's Version"):
        assert suggested_title(title) is None


def test_review_actions(room, tmp_path):
    client, _, store = room
    title = "Song - ATL's Version"
    (tmp_path / "music" / "test.mp3").touch()
    key = store.add_track(title, "Artist", "test.mp3", 180)
    url = f"/api/tracks/{key}"
    headers = {"X-GoMusic-Metadata": "1"}

    def revision():
        page = client.get("/library/edit").get_data(as_text=True)
        return re.search('data-revision="([^"]+)"', page)[1]

    def post(action, **kwargs):
        return client.post(url+"/review", headers=headers, json=dict(action=action, revision=revision(), **kwargs))

    assert client.post(url+"/review", json={}).status_code == 403
    assert client.post(url+"/review", headers=headers, json={}, environ_base={"REMOTE_ADDR":"192.168.1.4"}).status_code == 403
    with store.connect() as db:
        db.execute("INSERT INTO artist_cache(id,canonical_name,source,confidence) VALUES(23,'Artist Canon','test',1)")
        db.execute("INSERT INTO artist_aliases VALUES('artist','Artist',23)")
    assert "Use artist" in client.get("/library/edit").get_data(as_text=True)
    assert post("dismiss").status_code == 204
    assert "Use artist" not in client.get("/library/edit").get_data(as_text=True)
    assert "suggested_title" not in client.get("/api/tracks?limit=1").json["tracks"][0]
    assert title in Store(store.path).metadata_reviews()[key]["dismissed"]
    assert post("restore").status_code == 204
    assert client.get("/api/tracks").json[0]["suggested_title"]
    old = revision()
    with patch("gomusic.library_routes.catalog_candidates", return_value=[
        ("Album", "Artist", "id", None), ("Album (Deluxe)", "Artist", "id2", None)
    ]):
        choices = post("albums").json["albums"]
    assert len(choices) == 2
    assert post("choose", token="fake").status_code == 409
    assert post("choose", token=choices[1]["token"]).status_code == 204
    assert post("choose", token=choices[0]["token"]).status_code == 409
    assert client.post(url+"/review", headers=headers, json=dict(action="dismiss",revision=old)).status_code == 409
    assert store.track(key)["album"] == "Album (Deluxe)"
    store.reconcile_library({"test.mp3": ("key", (title,"Artist","test.mp3",180,None,"Other","Artist"))}, {})
    assert store.track(key)["album"] == "Album (Deluxe)"
    assert post("undo", before=[title,"Artist","",""]).status_code == 204
    assert store.track(key)["album"] == ""
    with patch("gomusic.library_routes.write_tags") as write, patch("gomusic.library_routes.resolve_artist") as resolver:
        resolver.return_value.id = None
        assert client.patch(url, json=dict(title="Renamed",artist="New")).status_code == 200
        with store.connect() as db:
            db.execute("UPDATE tracks SET album='Later discovery' WHERE id=?", (key,))
        assert post("undo", before=["stale"]).status_code == 409
        assert post("undo", before=[title,"Artist"]).status_code == 204
        write.assert_called_with(tmp_path / "music/test.mp3", title, "Artist")
        assert store.track(key)["album"] == "Later discovery"
    assert post("undo", before=[title,"Artist","",""]).status_code == 409
    assert store.track(key)["title"] == title


def test_manual_tuning(room, tmp_path, monkeypatch):
    import threading
    import time
    from gomusic.core.library.tuning import PROVIDERS

    client, listener, store = room
    path = "/api/admin/lyrics/tuning"
    headers = {"X-GoMusic-CSRF": "token"}
    audio = tmp_path / "music" / "test.mp3"
    audio.write_bytes(b"fixture")
    lrc = audio.with_suffix(".lrc")
    track = store.add_track("Test", "Demo", audio.name, 60)
    url = f"/api/tracks/{track}/lyrics"
    gate = threading.Event()
    calls = []

    def fake(file, words):
        calls.append((file, words))
        assert gate.wait(5)
        return [1250, 4000]

    monkeypatch.setitem(PROVIDERS, "fake", fake)
    body = {"id": track, "provider": "fake"}
    assert client.get(path).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="token")
    assert client.get(path, environ_overrides={"REMOTE_ADDR": "192.168.1.55"}).status_code == 403
    assert client.post(path, json=body).status_code == 403
    assert client.post(path, json=body, headers=headers).status_code == 409
    lrc.write_text("[00:01]One\n[00:03]Two")
    assert client.get(path+"?q=Demo").json["matches"][0]["id"] == track
    assert client.get(path).json["jobs"] == [] and calls == []
    assert client.post(path, json=body, headers=headers).status_code == 202
    assert client.post(path, json=body, headers=headers).status_code == 409
    gate.set()

    def wait():
        for _ in range(100):
            job = client.get(path).json["jobs"][0]
            if job["state"] not in ("Queued", "Aligning"):
                return job
            time.sleep(.01)
        pytest.fail("tuning job did not finish")

    assert wait()["state"] == "Review"
    assert calls == [(audio, ["One", "Two"])]
    state = client.get(url+"/edit").json
    assert state["tuning"]["lines"] == [[1250, "One"], [4000, "Two"]]
    assert client.get(url).json[0][0] == 1000
    choice = dict(revision=0, signature=state["signature"], offset=0, status="Verified",
                  choice="tuning", tuningKey=state["tuning"]["key"])
    edit = {"X-GoMusic-Lyrics": "1"}
    assert client.put(url+"/edit", json=choice, headers=edit).status_code == 200
    assert client.get(url).json[0][0] == 1250
    assert lrc.read_text().startswith("[00:01]")
    assert client.get(path).json["jobs"] == []
    assert client.post(path, json=body, headers=headers).status_code == 202
    job = wait()
    audio.write_bytes(b"changed audio")
    assert client.get(url+"/edit").json["tuning"] is None
    assert client.delete(path, headers=headers, json=job).status_code == 200
    monkeypatch.setitem(PROVIDERS, "fake", lambda *args: [2000, 2000])
    assert client.post(path, json=body, headers=headers).status_code == 202
    assert wait()["state"].startswith("Incomplete")
    assert client.get(url+"/edit").json["tuning"] is None
