import json
import os
from unittest.mock import patch

import pytest
from mutagen.easyid3 import EasyID3

from gomusic.core.library.artwork import Artwork
from gomusic.core.library.files import inspect_mp3, scan_library
from gomusic.core.playback.ownership import PlaybackRoom
from gomusic.core.storage.store import Store


def test_incremental_tags_and_full_rescan(tmp_path):
    store = Store(tmp_path / "gomusic.db")
    music = tmp_path / "music"
    music.mkdir()
    song = music / "song.mp3"
    other = music / "other.mp3"
    for path in (song, other):
        path.write_bytes((bytes.fromhex("fffb9000") + bytes(413)) * 6)
    assert scan_library(store, music) == 2
    track_id = store.playback_track(song.name)["track_id"]
    with patch("gomusic.core.library.files.inspect_mp3", wraps=inspect_mp3) as inspect:
        assert scan_library(store, music) == 2
        inspect.assert_not_called()
        tags = EasyID3()
        tags["title"], tags["artist"] = "First", "Singer"
        tags.save(song)
        scan_library(store, music)
        inspect.assert_called_once_with(song)
        assert store.track(track_id)["title"] == "First"
        assert store.track(track_id)["artist"] == "Singer"

        before = song.stat()
        tags["title"] = "Later"
        tags.save(song)
        os.utime(song, ns=(before.st_atime_ns, before.st_mtime_ns))
        assert song.stat().st_size == before.st_size
        scan_library(store, music)
        assert store.track(track_id)["title"] == "First"
        scan_library(store, music, full=True)
        assert store.track(track_id)["title"] == "Later"

    store.update_metadata(track_id, "Manual", "Artist", "manual", 1)
    tags["title"] = "External"
    tags.save(song)
    scan_library(store, music, full=True)
    assert store.track(track_id)["title"] == "Manual"
    assert store.track(track_id)["artist"] == "Artist"


def test_no_file_identity_always_inspects(tmp_path):
    store = Store(tmp_path / "gomusic.db")
    (tmp_path / "song.mp3").touch()
    with patch("gomusic.core.library.files.file_key", return_value=None), patch(
        "gomusic.core.library.files.inspect_mp3", return_value=("Song", "Artist", 100)
    ) as inspect:
        scan_library(store, tmp_path)
        scan_library(store, tmp_path)
        assert inspect.call_count == 2


def test_move_remove_restore(tmp_path):
    store = Store(tmp_path / "gomusic.db")
    music = tmp_path / "music"
    music.mkdir()
    original = music / "Song [abcdefghijk].mp3"
    original.write_bytes(b"sample")
    assert scan_library(store, music) == 1
    track = store.tracks()[0]["id"]
    store.update_metadata(track, "Corrected", "Artist", "manual", 1)
    store.register_device("a", "Listener", "127.0.0.1", None, "")
    store.enqueue(track, "a")
    queued = store.queue()[0]["id"]
    playlist = store.create_playlist("Mix", [track], "a")["id"]
    store.save_setting("playback.state", json.dumps({
        "track": store.playback_track(original.name), "paused": True, "time": 15
    }))
    (music / "album").mkdir()
    moved = original.rename(music / "album" / "renamed.mp3")
    scan_library(store, music)
    assert [t["id"] for t in store.tracks()] == [track]
    assert store.track(track)["title"] == "Corrected"
    assert store.queue()[0]["filename"] == "album/renamed.mp3"
    assert PlaybackRoom(store).player_state["track"]["filename"] == "album/renamed.mp3"
    assert store.playlist(playlist)["tracks"][0]["id"] == track

    moved.unlink()
    assert scan_library(store, music) == 0
    assert not store.tracks() and not store.queue()
    assert not store.tracks("Artist", limit=10)
    assert not store.needs_review()
    assert not store.track_for_source_id("abcdefghijk")
    assert not store.playback_track("album/renamed.mp3")
    assert not store.dj_pick()
    assert not Artwork(store, music, None).next_track()
    assert store.enqueue_playlist(playlist, "a") == 0
    with pytest.raises(ValueError):
        store.enqueue(track, "a")
    (music / "other.mp3").touch()
    scan_library(store, music)
    other = store.tracks()[0]["id"]
    assert store.dj_pick()["track_id"] == other
    store.enqueue(other, "a")
    visible = [row["id"] for row in store.queue()]
    assert store.reorder_queue(visible, visible)
    moved.write_bytes(b"sample")
    scan_library(store, music)
    assert [row["id"] for row in store.queue()] == [queued, *visible]
    assert store.track(track)["title"] == "Corrected"
    assert store.enqueue_playlist(playlist, "a") == 1


def test_incomplete_scan_and_ambiguous_identity(tmp_path):
    store = Store(tmp_path / "gomusic.db")
    music = tmp_path / "music"
    music.mkdir()
    first = music / "first.mp3"
    second = music / "second.mp3"
    first.touch()
    with patch("gomusic.core.library.files.file_key", return_value="same"):
        second.touch()
        scan_library(store, music)
        old = store.tracks()
        first.rename(music / "new.mp3")
        scan_library(store, tmp_path / "absent")
        assert store.tracks() == old
        with patch("gomusic.core.library.files.inspect_mp3", side_effect=PermissionError):
            scan_library(store, music)
        assert store.tracks() == old
        scan_library(store, music)
        assert store.track(old[0]["id"]) is None
        assert store.track(old[1]["id"])["filename"] == second.name
        assert len(store.tracks()) == 2
