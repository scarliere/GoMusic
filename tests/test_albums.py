
import io
import sqlite3
from unittest.mock import Mock, patch

import pytest
import requests
from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3, APIC, TALB, TPE2
from PIL import Image

from gomusic.core.library.albums import album_key
from gomusic.core.library.artwork import Artwork, catalog_candidates, catalog_image, sizes
from gomusic.core.library.files import scan_library
from gomusic.core.storage.store import Store


def picture():
    output = io.BytesIO()
    Image.new("RGB", (30, 30), "blue").save(output, "PNG")
    return output.getvalue()


@pytest.fixture
def room(tmp_path):
    store = Store(tmp_path / "room.db")
    music = tmp_path / "music"
    music.mkdir()
    art = Artwork(store, music, Mock())
    art.online = True
    with patch("gomusic.core.library.artwork.candidates", return_value=[]):
        yield store, music, art


def add(store, filename, album="Album", artist="Artist", album_artist=""):
    return store.add_track(filename, artist, filename + ".mp3", 180,
                           album=album, album_artist=album_artist)


def cover(store, track):
    with store.connect() as db:
        return dict(db.execute("SELECT * FROM covers WHERE track_id=?", (track,)).fetchone())


def test_album_identity():
    assert album_key("  Ａlbum  ", "ARTIST") == album_key("Album", "artist")
    assert album_key("Album (Deluxe)", "Artist") != album_key("Album", "Artist")
    assert album_key("Album", "Other") != album_key("Album", "Artist")
    assert not album_key("", "Artist")
    assert not album_key("Album", "Unknown artist")


def test_scan_collects_album_and_preserves_corrected_artist(room):
    store, music, art = room
    path = music / "track.mp3"
    tags = EasyID3()
    tags["album"], tags["albumartist"] = "Release", "Band"
    tags.save(path)
    with patch("gomusic.core.library.files.inspect_mp3", return_value=("Song", "Singer", 180)):
        scan_library(store, music)
        track = store.tracks()[0]
        assert (track["album"], track["album_artist"]) == ("Release", "Band")
        assert track["album_key"] == album_key("Release", "Band")
        assert store.tracks(limit=1)[0]["album"] == "Release"
        store.update_metadata(track["id"], "Corrected", "Band", "manual", 1)
        del tags["albumartist"]
        tags.save(path)
        scan_library(store, music)
        assert store.track(track["id"])["album_key"] == album_key("Release", "Band")
        with patch("gomusic.core.library.files.album_tags") as read:
            scan_library(store, music)
            read.assert_not_called()


def test_legacy_migration_schedules_scan_without_losing_file_identity(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE tracks (
                id INTEGER PRIMARY KEY,title TEXT NOT NULL,artist TEXT NOT NULL,
                filename TEXT NOT NULL UNIQUE,duration REAL NOT NULL DEFAULT 0,
                added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO tracks(title,artist,filename) VALUES ('Song','Artist','song.mp3');
            CREATE TABLE track_files(track_id INTEGER PRIMARY KEY,file_key TEXT,missing INTEGER DEFAULT 0);
            INSERT INTO track_files VALUES(1,'old-key',0);
        """)
    store = Store(path)
    assert store.track(1)["album"] == ""
    assert store.library_files()["song.mp3"] == "old-key"
    assert store.setting("library.album_scan") == "pending"
    store.reconcile_library({"song.mp3": ("old-key", None)}, store.library_files())
    assert Store(path).setting("library.album_scan") is None


def test_unprocessed_embedded_peer_works_offline(room):
    store, music, art = room
    first, second = add(store, "first"), add(store, "second", album=" ALBUM ")
    tags = ID3()
    tags.add(APIC(mime="image/png", type=3, data=picture()))
    tags.save(music / "first.mp3")
    art.online = False
    with patch("gomusic.core.library.artwork.requests.get") as request:
        assert art.process()
        assert art.process()
        request.assert_not_called()
    assert cover(store, first)["key"] == cover(store, second)["key"]
    assert cover(store, second)["source"] == "album"


def test_one_lookup_per_album_and_restart_reuses_cover(room):
    store, music, art = room
    first, second = add(store, "first"), add(store, "second")
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "", "deezer:7", "https://cdn.dzcdn.net/a.jpg")]) as lookup, \
            patch("gomusic.core.library.artwork.catalog_image", return_value=picture()) as image:
        assert art.process()
        art = Artwork(Store(store.path), music, Mock())
        art.online = True
        assert art.process()
        lookup.assert_called_once()
        image.assert_called_once()
    assert cover(store, first)["key"] == cover(store, second)["key"] == "deezer:7"


def test_same_recording_inherits_local_album_without_request(room):
    store, music, art = room
    known = store.add_track("Song", "Artist", "known.mp3", 180, album="Album")
    art.save(known, "embedded", "local", sizes(picture()))
    new = store.add_track("Song", "Artist", "new.mp3", 181)
    with patch("gomusic.core.library.artwork.requests.get") as request:
        assert art.process()
        request.assert_not_called()
    assert store.track(new)["album"] == "Album"
    assert cover(store, new)["key"] == "local"


@pytest.mark.parametrize("album,artist", [("Album (Deluxe)", "Artist"), ("Album", "Other"), ("", "Artist")])
def test_different_editions_artists_and_unknown_albums_stay_separate(room, album, artist):
    store, music, art = room
    first = add(store, "first")
    art.save(first, "embedded", "original", sizes(picture()))
    second = add(store, "second", album, artist)
    art.online = False
    assert art.process()
    assert cover(store, second)["key"] is None


def test_compilation_uses_explicit_album_artist(room):
    store, music, art = room
    first = add(store, "first", artist="Singer A", album_artist="Various Artists")
    art.save(first, "embedded", "compilation", sizes(picture()))
    second = add(store, "second", artist="Singer B", album_artist="Various Artists")
    art.online = False
    assert art.process()
    assert cover(store, second)["key"] == "compilation"


def test_manual_cover_stays_per_track(room):
    store, music, art = room
    first = add(store, "first")
    art.save(first, "manual", "custom", sizes(picture()))
    second = add(store, "second")
    art.online = False
    assert art.process()
    assert cover(store, second)["key"] is None
    assert cover(store, first)["source"] == "manual"


def test_album_negative_cache_preserves_original_deadline(room):
    store, music, art = room
    first, second = add(store, "first"), add(store, "second")
    with patch("gomusic.core.library.artwork.catalog_candidates", return_value=[]) as lookup:
        assert art.process()
        deadline = cover(store, second)["due"]
        assert art.process()
        assert lookup.call_count == 2  # One request to each catalog for the album.
        assert cover(store, first)["due"] == deadline
        with patch("gomusic.core.library.artwork.time.time", return_value=deadline + 1):
            assert art.process()
        assert lookup.call_count == 4


def test_album_error_backoff_shared(room):
    store, music, art = room
    first, second = add(store, "first"), add(store, "second")
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=ValueError("bad JSON")) as lookup:
        assert art.process()
        deadline = cover(store, second)["due"]
        assert art.process()
        assert lookup.call_count == 2
    assert cover(store, first)["due"] == deadline
    assert cover(store, first)["source"] == "pending"


def test_provider_failure_falls_back_and_collects_metadata(room):
    store, music, art = room
    track = add(store, "Song", album="")
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=[
        requests.Timeout(), [("Album", "Band", "itunes:9", "https://a.mzstatic.com/a.jpg")]
    ]) as lookup, patch("gomusic.core.library.artwork.catalog_image", return_value=picture()):
        assert art.process()
    assert [call.args[1] for call in lookup.call_args_list] == ["deezer", "itunes"]
    assert store.track(track)["album"] == "Album"
    assert store.track(track)["album_artist"] == "Band"
    assert cover(store, track)["source"] == "itunes"


def test_stale_lookup_cannot_overwrite_album_or_custom_cover(room):
    store, music, art = room
    track = add(store, "Song", album="")
    def changed(*args):
        art.save(track, "manual", "custom", sizes(picture()))
        return picture()
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Wrong now", "", "deezer:7", "https://cdn.dzcdn.net/a.jpg")]), \
            patch("gomusic.core.library.artwork.catalog_image", side_effect=changed):
        assert art.process()
    assert store.track(track)["album"] == ""
    assert cover(store, track)["key"] == "custom"


def test_cached_key_survives_album_metadata_trigger(room):
    store, music, art = room
    track = add(store, "Song", album="")
    art.save(track, "archive", "cached", sizes(picture()))
    token = cover(store, track)["token"]
    assert art.save(track, "album", "cached", token=token, album=("Album", "Artist"))
    assert cover(store, track)["key"] == "cached"


def test_deleted_shared_image_retries_without_foreign_key_failure(room):
    store, music, art = room
    first, second = add(store, "first"), add(store, "second")
    art.save(first, "embedded", "local", sizes(picture()))
    store.delete_track(first)
    assert not art.save(second, "album", "local")
    assert cover(store, second)["source"] == "pending"


def deezer_item(**updates):
    item = dict(title="Song", artist={"name": "Artist"}, duration=180,
                album={"id": 7, "title": "Album", "cover_big": "https://cdn.dzcdn.net/a.jpg"})
    return dict(item, **updates)


@pytest.mark.parametrize("provider", ["deezer", "itunes"])
def test_catalog_matching_and_parameters(provider):
    track = dict(title="Song", artist="Artist", duration=180, album="Album", album_artist="")
    item = deezer_item() if provider == "deezer" else dict(
        kind="song", trackName="Song", artistName="Artist", trackTimeMillis=180000,
        collectionName="Album", collectionId=7, artworkUrl100="https://a.mzstatic.com/100x100bb.jpg")
    response = Mock()
    field = "data" if provider == "deezer" else "results"
    response.json.return_value = {field: [item]}
    with patch("gomusic.core.library.artwork.requests.get", return_value=response) as get, \
            patch("gomusic.core.library.artwork.time.sleep"):
        matches = catalog_candidates(track, provider)
        assert len(matches) == 1 and matches[0][0] == "Album"
        assert get.call_args.kwargs["timeout"] == 10
        assert "preview" not in get.call_args.args[0]
        for change in (
            {"title": "Song (Live)"} if provider == "deezer" else {"trackName": "Song (Live)"},
            {"duration": 250} if provider == "deezer" else {"trackTimeMillis": 250000},
            {"artist": {"name": "Other"}} if provider == "deezer" else {"artistName": "Other"},
            {"album": {"id": 8, "title": "Album Deluxe"}} if provider == "deezer" else {"collectionName": "Album Deluxe"},
        ):
            response.json.return_value = {field: [dict(item, **change)]}
            assert catalog_candidates(track, provider) == []


def test_ambiguous_releases_and_malformed_data_are_not_guessed():
    track = dict(title="Song", artist="Artist", duration=180, album="", album_artist="")
    response = Mock()
    response.json.return_value = {"data": [None, {}, deezer_item(),
        deezer_item(album={"id": 8, "title": "Compilation", "cover_big": "https://cdn.dzcdn.net/b.jpg"})]}
    with patch("gomusic.core.library.artwork.requests.get", return_value=response), \
            patch("gomusic.core.library.artwork.time.sleep"):
        assert catalog_candidates(track, "deezer") == []
        response.json.return_value = {"error": {"message": "Quota"}}
        with pytest.raises(ValueError):
            catalog_candidates(track, "deezer")


@pytest.mark.parametrize("url", ["http://a.mzstatic.com/a", "https://evil.test/a",
                                "https://a.mzstatic.com.evil.test/a", "https://user@a.mzstatic.com/a",
                                "https://a.mzstatic.com:444/a"])
def test_artwork_urls_are_restricted(url):
    with patch("gomusic.core.library.artwork.requests.get") as get, pytest.raises(ValueError):
        catalog_image(url, "itunes")
    get.assert_not_called()


def test_catalog_image_limits_and_redirects():
    response = Mock(status_code=200)
    response.iter_content.return_value = [picture()]
    with patch("gomusic.core.library.artwork.requests.get") as get:
        get.return_value.__enter__.return_value = response
        assert catalog_image("https://a.mzstatic.com/100x100bb.jpg", "itunes") == picture()
        assert get.call_args.args[0] == "https://a.mzstatic.com/600x600bb.jpg"
        assert get.call_args.kwargs["allow_redirects"] is False
        response.status_code = 302
        with pytest.raises(ValueError):
            catalog_image("https://a.mzstatic.com/a", "itunes")
        response.status_code = 200
        response.iter_content.return_value = [b"x" * (8 * 1024 * 1024 + 1)]
        with pytest.raises(ValueError):
            catalog_image("https://a.mzstatic.com/a", "itunes")



def test_album_backfill_keeps_existing_cover_and_refresh_notifies_peers(room):
    store, music, art = room
    first = add(store, "first", album="")
    art.save(first, "embedded", "shared", sizes(picture()))
    store.update_metadata(first, "first", "Artist", "test", 1, album="Album")
    assert cover(store, first)["key"] == "shared"
    second = add(store, "second")
    art.online = False
    assert art.process()
    art.socket.reset_mock()
    art.save(first, "archive", "shared", sizes(picture()))
    assert {call.args[1] for call in art.socket.emit.call_args_list} == {first, second}


def test_refresh_bypasses_album_cache(room):
    store, music, art = room
    first = add(store, "first")
    second = add(store, "second")
    art.save(first, "embedded", "old", sizes(picture()))
    art.save(second, "album", "old")
    art.save(second, "refresh", retry=-1)
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "", "deezer:8", "https://cdn.dzcdn.net/a.jpg")]) as lookup, \
            patch("gomusic.core.library.artwork.catalog_image", return_value=picture()):
        assert art.process()
        lookup.assert_called_once()
    assert cover(store, second)["key"] == "deezer:8"


def test_upload_collects_tags_and_displays_album(tmp_path):
    from gomusic.app import create_app
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    content = io.BytesIO()
    tags = ID3()
    tags.add(TALB(text=["Album"]))
    tags.add(TPE2(text=["Band"]))
    tags.save(content)
    with patch("gomusic.library_routes.inspect_mp3", return_value=("Song", "Artist", 180)):
        response = app.test_client().post("/api/tracks", data={"file": (io.BytesIO(content.getvalue()), "song.mp3")})
    assert response.status_code == 201
    track = Store(tmp_path / "gomusic.db").track(response.json["id"])
    assert (track["album"], track["album_artist"]) == ("Album", "Band")
    assert b"Album: Album" in app.test_client().get("/library/edit").data


def test_existing_metadata_providers_keep_album():
    import json
    import sys
    from types import SimpleNamespace
    from gomusic.core.library.resolver import yt_dlp_metadata, youtube_music
    info = dict(track="Song", artist="Artist", album="Album", album_artist="Band")
    with patch("gomusic.core.library.resolver.deno_path", return_value=None), \
            patch("gomusic.core.library.resolver.subprocess.run",
                  return_value=SimpleNamespace(returncode=0, stdout=json.dumps(info))):
        result = yt_dlp_metadata("test")
        assert (result.album, result.album_artist) == ("Album", "Band")
    module = Mock()
    module.YTMusic.return_value.get_watch_playlist.return_value = {
        "tracks": [{"videoId": "test", "title": "Song", "artists": [{"name": "Artist"}],
                    "album": {"name": "Album"}}]}
    with patch.dict(sys.modules, {"ytmusicapi": module}):
        assert youtube_music("test").album == "Album"



def test_artist_tag_change_rekeys_retained_album(room):
    store, music, art = room
    path = music / "song.mp3"
    path.touch()
    track = store.add_track("Song", "Old artist", "song.mp3", 180, album="Album")
    with patch("gomusic.core.library.files.inspect_mp3", return_value=("Song", "New artist", 180)):
        scan_library(store, music, full=True)
    assert store.track(track)["album"] == "Album"
    assert store.track(track)["album_key"] == album_key("Album", "New artist")


def test_new_album_does_not_keep_previous_album_artist(room):
    store, music, art = room
    track = add(store, "Song", album_artist="Old band")
    store.update_metadata(track, "Song", "New artist", "test", 1, album="New album")
    assert store.track(track)["album_artist"] == ""
    assert store.track(track)["album_key"] == album_key("New album", "New artist")


def test_known_album_mismatch_in_musicbrainz_is_rejected():
    from gomusic.core.library.artwork import candidates
    response = Mock()
    response.json.return_value = {"recordings": [{
        "title": "Song", "length": 180000, "artist-credit": [{"name": "Artist"}],
        "releases": [{"title": "Other album", "status": "Official",
                      "release-group": {"primary-type": "Album", "id": "aaaaaaaa-0000-0000-0000-000000000000"}}]}]}
    with patch("gomusic.core.library.artwork.musicbrainz_get", return_value=response):
        assert candidates(dict(title="Song", artist="Artist", duration=180, album="Album")) == []



def test_cosmetic_album_tag_change_preserves_cached_cover(room):
    store, music, art = room
    track = add(store, "Song")
    art.save(track, "archive", "cached", sizes(picture()))
    store.update_metadata(track, "Song", "Artist", "test", 1, album=" ALBUM ")
    assert cover(store, track)["key"] == "cached"
    assert not art.process()


@pytest.mark.parametrize("existing_source", ["embedded", "archive", "manual"])
def test_album_backfill_preserves_existing_art_and_uses_one_song_lookup(room, existing_source):
    store, music, art = room
    track = add(store, "Song", album="")
    art.save(track, existing_source, "existing", sizes(picture()))
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "Band", "itunes:7", "https://a.mzstatic.com/a.jpg")]) as lookup, \
            patch("gomusic.core.library.artwork.catalog_image") as image:
        assert art.process()
        lookup.assert_called_once()
        assert not lookup.call_args.kwargs.get("by_album")
        image.assert_not_called()
    assert store.track(track)["album"] == "Album"
    assert store.track(track)["album_artist"] == "Band"
    assert cover(store, track)["key"] == "existing"
    assert cover(store, track)["source"] == existing_source
    assert not art.process()


def test_embedded_picture_does_not_skip_album_resolution(room):
    store, music, art = room
    track = add(store, "Song", album="")
    tags = ID3()
    tags.add(APIC(mime="image/png", type=3, data=picture()))
    tags.save(music / "Song.mp3")
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "", "deezer:7", None)]) as lookup, \
            patch("gomusic.core.library.artwork.catalog_image") as image:
        assert art.process()
        lookup.assert_called_once()
        image.assert_not_called()
    assert store.track(track)["album"] == "Album"
    assert cover(store, track)["source"] == "embedded"


def test_resolved_album_survives_all_image_provider_failures(room):
    store, music, art = room
    track = add(store, "Song", album="")
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "", "deezer:7", "https://cdn.dzcdn.net/a")]), \
            patch("gomusic.core.library.artwork.catalog_image", side_effect=requests.Timeout):
        assert art.process()
    assert store.track(track)["album"] == "Album"
    assert store.track(track)["album_due"] is None
    assert cover(store, track)["key"] is None
    assert cover(store, track)["due"] > 0


def test_resolved_album_reuses_peer_without_fetching_image(room):
    store, music, art = room
    known = add(store, "Other song", album="Album", album_artist="Band")
    art.save(known, "embedded", "shared", sizes(picture()))
    new = add(store, "Song", album="")
    with patch("gomusic.core.library.artwork.catalog_candidates",
               return_value=[("Album", "Band", "deezer:7", "https://cdn.dzcdn.net/a")]) as lookup, \
            patch("gomusic.core.library.artwork.catalog_image") as image:
        assert art.process()
        lookup.assert_called_once()
        image.assert_not_called()
    assert store.track(new)["album"] == "Album"
    assert cover(store, new)["key"] == "shared"


@pytest.mark.parametrize("provider", ["deezer", "itunes"])
def test_album_art_query_uses_album_and_album_artist_not_song(provider):
    track = dict(title="Unrelated song name", artist="Guest singer", duration=180,
                 album="Album", album_artist="Band")
    item = dict(title="Album", artist={"name": "Band"}, id=7, cover_big="https://cdn.dzcdn.net/a") if provider == "deezer" else dict(
        wrapperType="collection", collectionName="Album", artistName="Band",
        collectionId=7, artworkUrl100="https://a.mzstatic.com/100x100bb.jpg")
    response = Mock()
    field = "data" if provider == "deezer" else "results"
    response.json.return_value = {field: [item]}
    with patch("gomusic.core.library.artwork.requests.get", return_value=response) as get, \
            patch("gomusic.core.library.artwork.time.sleep"):
        assert catalog_candidates(track, provider, by_album=True)[0][:2] == ("Album", "Band")
        params = get.call_args.kwargs["params"]
        assert params.get("q", params.get("term")) == "Band Album"
        if provider == "deezer":
            assert get.call_args.args[0].endswith("/search/album")
        else:
            assert params["entity"] == "album"
        wrong_artist = dict(item, artist={"name": "Other"}) if provider == "deezer" else dict(item, artistName="Other")
        response.json.return_value = {field: [wrong_artist]}
        assert catalog_candidates(track, provider, by_album=True) == []
        wrong_album = dict(item, title="Album (Deluxe)") if provider == "deezer" else dict(item, collectionName="Album (Deluxe)")
        response.json.return_value = {field: [wrong_album]}
        assert catalog_candidates(track, provider, by_album=True) == []


def test_musicbrainz_resolves_album_before_image_download(room):
    store, music, art = room
    track = add(store, "Song", album="")
    key = "aaaaaaaa-0000-0000-0000-000000000000"
    def metadata(row):
        row["_archive_albums"] = {key: "Album"}
        return [key]
    with patch("gomusic.core.library.artwork.catalog_candidates", return_value=[]), \
            patch("gomusic.core.library.artwork.candidates", side_effect=metadata) as lookup, \
            patch("gomusic.core.library.artwork.download", side_effect=requests.Timeout):
        assert art.process()
        lookup.assert_called_once()
    assert store.track(track)["album"] == "Album"


def test_musicbrainz_album_art_query_uses_release_group():
    from gomusic.core.library.artwork import candidates
    key = "aaaaaaaa-0000-0000-0000-000000000000"
    group = dict(id=key, title="Album", **{"primary-type": "Album", "artist-credit": [{"name": "Band"}]})
    response = Mock()
    response.json.return_value = {"release-groups": [group]}
    with patch("gomusic.core.library.artwork.musicbrainz_get", return_value=response) as get:
        assert candidates(dict(title="Song", artist="Guest", album="Album", album_artist="Band"), by_album=True) == [key]
        assert get.call_args.args[0].endswith("/release-group")
        assert get.call_args.kwargs["params"]["query"] == 'releasegroup:"Album" AND artist:"Band"'
        response.json.return_value = {"release-groups": [dict(group, **{"secondary-types": ["Compilation"]})]}
        assert candidates(dict(title="Song", artist="Guest", album="Album", album_artist="Band"), by_album=True) == []


def test_metadata_failure_retries_independently_without_losing_custom_cover(room):
    store, music, art = room
    track = add(store, "Song", album="")
    art.save(track, "manual", "custom", sizes(picture()))
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=requests.Timeout) as lookup:
        assert art.process()
        deadline = store.track(track)["album_due"]
        assert deadline > 0
        art = Artwork(Store(store.path), music, Mock())
        art.online = True
        assert not art.process()
        assert lookup.call_count == 2
        with patch("gomusic.core.library.artwork.time.time", return_value=deadline + 1):
            assert art.process()
        assert lookup.call_count == 4
    assert cover(store, track)["key"] == "custom"
    assert cover(store, track)["due"] is None


def test_stale_album_lookup_cannot_overwrite_manual_cover_metadata_edit(room):
    store, music, art = room
    track = add(store, "Song", album="")
    art.save(track, "manual", "custom", sizes(picture()))
    def changed(*args, **kwargs):
        store.update_metadata(track, "Corrected", "Artist", "manual", 1)
        return [("Old song album", "", "deezer:7", None)]
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=changed):
        assert art.process()
    assert store.track(track)["album"] == ""
    assert store.track(track)["title"] == "Corrected"
    assert cover(store, track)["key"] == "custom"


def test_offline_album_backfill_does_not_contact_providers(room):
    store, music, art = room
    track = add(store, "Song", album="")
    art.save(track, "manual", "custom", sizes(picture()))
    art.online = False
    with patch("gomusic.core.library.artwork.requests.get") as get:
        assert art.process()
        assert not art.process()
        get.assert_not_called()
    assert cover(store, track)["key"] == "custom"
    assert store.track(track)["album"] == ""


def test_album_search_accepts_compilation_artist():
    response = Mock()
    response.json.return_value = {"data": [
        {"id": 7, "title": "Compilation", "artist": {"name": "Various Artists"}, "cover_big": None}]}
    with patch("gomusic.core.library.artwork.requests.get", return_value=response), \
            patch("gomusic.core.library.artwork.time.sleep"):
        assert catalog_candidates(dict(title="Song", artist="Guest", album="Compilation",
                                       album_artist="Various Artists"), "deezer", by_album=True)



def test_album_lookup_supplies_art_when_song_metadata_has_no_image(room):
    store, music, art = room
    track = add(store, "Song", album="")
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=[
        [("Album", "Band", "deezer:7", None)],
        [("Album", "Band", "deezer:7", "https://cdn.dzcdn.net/a")]
    ]) as lookup, patch("gomusic.core.library.artwork.catalog_image", return_value=picture()):
        assert art.process()
    assert len(lookup.call_args_list) == 2
    assert not lookup.call_args_list[0].kwargs.get("by_album")
    assert lookup.call_args_list[1].kwargs["by_album"] is True
    assert store.track(track)["album"] == "Album"
    assert cover(store, track)["key"] == "deezer:7"


def test_unique_local_song_match_needs_no_duration_or_api(room):
    store, music, art = room
    known = store.add_track("Song", "Artist", "known.mp3", 180, album="Album")
    art.save(known, "embedded", "local", sizes(picture()))
    new = store.add_track("Song", "Artist", "new.mp3")
    with patch("gomusic.core.library.artwork.requests.get") as get:
        assert art.process()
        get.assert_not_called()
    assert store.track(new)["album"] == "Album"
    assert cover(store, new)["key"] == "local"


def test_lookup_summary_names_all_failed_providers(room):
    store, music, art = room
    add(store, "Song", album="")
    error = requests.HTTPError("private URL", response=Mock(status_code=503))
    with patch("gomusic.core.library.artwork.catalog_candidates", side_effect=[requests.Timeout(), error]), \
            patch("gomusic.core.library.artwork.candidates", side_effect=error):
        assert art.process()
    entry, = art.history("song")
    assert entry["result"] == "Lookup failed (Deezer Timeout, iTunes HTTP 503, MusicBrainz HTTP 503)"


def test_lookup_log_explains_provider_failures_and_survives_restart(tmp_path):
    store = Store(tmp_path / "room.db")
    track = add(store, "Song", album="")
    art = Artwork(store, tmp_path, Mock())
    art.online = True
    deezer, itunes = Mock(), Mock()
    deezer.json.return_value = {"data": [deezer_item(title="Song (Live)"),
                                          deezer_item(artist={"name": "Artist ft. Guest"})]}
    itunes.json.return_value = {"results": [
        dict(kind="song", trackName="Song", artistName="Artist", trackTimeMillis=180000,
             collectionName=name, collectionId=i) for i, name in enumerate(("Album", "Unrelated compilation"))]}
    error = requests.HTTPError("private URL", response=Mock(status_code=503))
    with patch("gomusic.core.library.artwork.requests.get", side_effect=[deezer, itunes]), \
            patch("gomusic.core.library.artwork.musicbrainz_get", side_effect=error), \
            patch("gomusic.core.library.artwork.time.sleep"):
        assert art.process()
    reopened = Artwork(Store(tmp_path / "room.db"), tmp_path, Mock())
    entry, = reopened.history("song")
    assert entry["track_id"] == track and entry["album_due"] and entry["cover_due"]
    assert entry["result"] == "Lookup failed (MusicBrainz HTTP 503)"
    steps = entry["steps"]
    assert steps.index("Deezer") < steps.index("iTunes") < steps.index("MusicBrainz")
    for reason in ("title mismatch", "artist mismatch", "ambiguous album", "HTTP 503", "No album identified"):
        assert reason in steps
    assert "private URL" not in steps and not reopened.history("unrelated")
    assert not reopened.history("", entry["id"])
    store.delete_track(track)
    assert not reopened.history("")


def test_lookup_log_keeps_latest_thousand_and_shows_image_success(room):
    store, music, art = room
    track = add(store, "Song", album="")
    with store.connect() as db:
        db.executemany("""INSERT INTO artwork_log(track_id,at,title,artist,album,result,steps)
                          VALUES (?,1,'Song','Artist','','No cover','')""", [(track,)] * 1000)
    response = Mock()
    response.json.return_value = {"data": [deezer_item()]}
    with patch("gomusic.core.library.artwork.requests.get", return_value=response), \
            patch("gomusic.core.library.artwork.catalog_image", return_value=picture()):
        assert art.process()
    entries = art.history(str(track))
    assert len(entries) == 50 and entries[0]["album"] == "Album"
    assert "Deezer: validated cover" in entries[0]["steps"] and "iTunes" not in entries[0]["steps"]
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM artwork_log").fetchone()[0] == 1000


@pytest.mark.parametrize("title,artist,name,credit", [
    ("Song (Feat. Guest)", "Artist", "Song (feat. Guest) (Album Version)", "Artist"),
    ("Song", "Artist ft. Guest", "Song", "Artist"),
    ("Song", "Artist ft. Guest", "Song (feat. Guest)", "Artist"),
    ("Song (feat. Guest)", "Artist", "Song", "Artist featuring Guest"),
])
def test_primary_credit_lookup_keeps_version_and_guest_guards(title, artist, name, credit):
    track = dict(title=title, artist=artist, duration=182, album="")
    response = Mock()
    response.json.return_value = {"data": [
        deezer_item(title=name, artist={"name": credit}),
        deezer_item(title="Song (feat. Other)"),
        deezer_item(title="Song (feat. Guest) [Live]"),
        deezer_item(title="Song (Remix)"), deezer_item(title="Song (Karaoke)"),
        deezer_item(title="Song (Instrumental)"), deezer_item(title=name, duration=120)]}
    with patch("requests.get", return_value=response) as get, patch("time.sleep"):
        assert len(catalog_candidates(track, "deezer")) == 1
        assert get.call_args.kwargs["params"]["q"] == "Artist Song"
    assert (track["title"], track["artist"]) == (title, artist)


@pytest.mark.parametrize("second_code,kind,expected", [
    ("same", "single", ["Hate This Song"]), ("other", "single", []), ("same", "album", []),
])
def test_deezer_co_leads_and_single(second_code, kind, expected):
    track = dict(title="Hate This Song", artist="All Time Low, I Prevail", duration=175, album="")
    items = [deezer_item(id=i, title=track["title"], artist={"name": "All Time Low"},
                         duration=175, album={"id": i + 10, "title": name})
             for i, name in enumerate(["TRUE POWER (EXPANDED)", "Hate This Song"])]
    leads = [{"name": name, "role": "Main"} for name in ("All Time Low", "I Prevail")]
    payloads = [{"data": items},
                {"id": 0, "album": {"id": 10}, "contributors": leads, "isrc": second_code},
                {"id": 1, "album": {"id": 11}, "contributors": leads, "isrc": "same"},
                {"id": 11, "record_type": kind, "nb_tracks": 1}]
    with patch("gomusic.core.library.artwork.catalog_requests.deezer.get") as get:
        get.return_value.json.side_effect = payloads
        assert [m[0] for m in catalog_candidates(track, "deezer")] == expected
        assert get.call_count == (4 if second_code == "same" else 3)
        leads[1]["name"] = "Different artist"
        get.return_value.json.side_effect = payloads
        assert catalog_candidates(track, "deezer") == []


@pytest.mark.parametrize("duration,expected", [(208, True), (224, True), (224.01, False), (207.99, False), (229, False)])
def test_title_track_keeps_strict_duration_limit(duration, expected):
    track = dict(title="Love Drunk", artist="Boys Like Girls", duration=216, album="")
    hit = deezer_item(id=42, title=track["title"], artist={"name": track["artist"]},
                      duration=duration, album={"id": 7, "title": track["title"]})
    with patch("gomusic.core.library.artwork.catalog_requests.deezer.get") as get:
        get.return_value.json.return_value = {"data": [hit]}
        assert bool(catalog_candidates(track, "deezer")) == expected
        assert get.call_count == 1


@pytest.mark.parametrize("mode", ["agreement", "conflict", "closer", "title", "unverified"])
def test_duration_pill_persists_and_does_not_block_cover(room, mode):
    store, music, art = room
    track_id = add(store, "Song", album="")
    title_track = mode in ("title", "unverified")
    album = "Song" if title_track else "Album"
    song = deezer_item(id=1, duration=192, album={"id": 7, "title": album, "cover_big": "fixture"})
    other = dict(kind="song", trackName="Song", artistName="Artist", collectionId=8,
                 collectionName="Other" if mode == "conflict" else album,
                 trackTimeMillis=180000 if mode == "closer" else 192000, artworkUrl100="fixture")
    if title_track:
        song["duration"] = 190
    with patch("gomusic.core.library.artwork.requests.get") as get, patch("time.sleep"), \
            patch("gomusic.core.library.artwork.catalog_image", return_value=picture()):
        replies = [{"data": [song]}, {"results": [] if title_track else [other]}]
        if title_track:
            replies.append(dict(id=7, record_type="album", title=album, artist={"name": "Artist"},
                                tracks={"data": [{"id": 1 if mode == "title" else 2}]}))
        get.return_value.json.side_effect = replies
        assert art.process()
    reopened = Store(store.path)
    row, = reopened.tracks(limit=80)
    assert row["catalog_duration"] == (None if mode == "closer" else song["duration"])
    resolved = mode in ("agreement", "title", "closer")
    assert row["album"] == (album if resolved else "")
    assert bool(cover(reopened, track_id)["key"]) == resolved
    with reopened.connect() as db:
        db.execute("UPDATE tracks SET duration=192 WHERE id=?", (track_id,))
    assert reopened.track(track_id)["catalog_duration"] is None


@pytest.mark.parametrize("candidate,eligible", [
    ("Remembering Sunday (ATL's Version)", True),
    ("Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) [Rerecorded]", True),
    ("Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) [Re-recorded]", True),
    ("Remembering Sunday", False),
    ("Remembering Sunday (feat. Juliet Simms)", False),
    ("Remembering Sunday [Rerecorded]", False),
    ("Remembering Sunday (feat. Other) [Rerecorded]", False),
    ("Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) (Other's Version)", False),
    ("Remembering Sunday (Live)", False),
])
@pytest.mark.parametrize("title,query", [
    ("Remembering Sunday feat. Lindsey Stirling & Lisa Gaskarth (ATL\u2019s Version)",
     "Remembering Sunday (ATL\u2019s Version)"),
    ("Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) - ATL's Version",
     "Remembering Sunday (ATL's Version)"),
    ("Remembering Sunday (feat. Lindsey Stirling & Lisa Gaskarth) \u2014 ATL\u2019s Version",
     "Remembering Sunday (ATL\u2019s Version)"),
])
def test_feature_credit_before_recording_version(candidate, eligible, title, query):
    from gomusic.core.library.artwork import search_terms, song_mismatch
    track = dict(title=title, artist="All Time Low", duration=256.8)
    assert search_terms(track, False) == (query, "All Time Low")
    assert (song_mismatch(track, candidate, track["artist"]) is None) == eligible
    original = dict(track, title="Remembering Sunday")
    assert song_mismatch(original, track["title"], track["artist"]) == "recording version mismatch"


def test_comma_credit_requires_explicit_matching_guest():
    track = dict(title="December (Again)", artist="Neck Deep, Mark Hoppus", duration=180, album="")
    response = Mock()
    for name, artist, eligible in [
        ("December (again) [feat. Mark Hoppus]", "Neck Deep", True),
        ("December (Again)", "Neck Deep, Mark Hoppus", True),
        ("December (Again)", "Neck Deep", False),
        ("December (Again) [feat. Other]", "Neck Deep", False),
        ("December (Again) [feat. Mark Hoppus]", "Another Band", False),
        ("December (Again) (Live) [feat. Mark Hoppus]", "Neck Deep", False),
    ]:
        response.json.return_value = {"data": [deezer_item(title=name, artist={"name": artist})]}
        with patch("requests.get", return_value=response), patch("time.sleep"):
            assert bool(catalog_candidates(track, "deezer")) == eligible


@pytest.mark.parametrize("provider", ["deezer", "itunes"])
def test_homesick_prefers_standard_over_special_edition(provider):
    title, artist = "If It Means A Lot To You", "A Day To Remember"
    track = dict(title=title, artist=artist, duration=180, album="")
    response = Mock()
    special = "Homesick (Special Edition)"
    with patch("requests.get", return_value=response), patch("time.sleep"):
        for albums, expected in [([special, "Homesick"], ["Homesick"]),
                                 ([special], [special]), ([special, "Other"], [])]:
            if provider == "deezer":
                response.json.return_value = {"data": [
                    deezer_item(title=title, artist={"name": artist}, album={"id": i, "title": album})
                    for i, album in enumerate(albums, 1)]}
            else:
                response.json.return_value = {"results": [
                    dict(kind="song", trackName=title, artistName=artist, trackTimeMillis=180000,
                         collectionName=album, collectionId=i)
                    for i, album in enumerate(reversed(albums), 1)]}
            assert [m[0] for m in catalog_candidates(track, provider)] == expected


@pytest.mark.parametrize("suffix", [
    "(Super Deluxe Edition)", "[Expanded Edition]", "- Platinum Edition",
    "(10th Anniversary Edition)", "(25th Anniversary Deluxe Edition)",
    "(Collector's Edition)", "[Japan Bonus Track Version]", "(Tour Edition)",
    "(Limited Edition)", "(International Version)", "Deluxe", "(Deluxe) [Bonus Tracks]",
])
def test_alternate_edition_only_ranked_against_matching_standard(suffix):
    from gomusic.core.library.artwork import standard_key
    album = "Album " + suffix
    assert standard_key(album, "Artist") == album_key("Album", "Artist")
    assert standard_key(album, "Artist") != album_key("Album", "Other")
    assert album_key(album, "Artist") != album_key("Album", "Artist")


@pytest.mark.parametrize("suffix", [
    "(Live)", "(Remastered 2020)", "(Acoustic)", "(Remixes)", "(Re-Recorded)",
    "(Instrumental)", "(Deluxe Edition Live)", "(Tour)", "Part 2", "(Single)",
])
def test_distinct_release_is_not_an_edition(suffix):
    from gomusic.core.library.artwork import standard_key
    assert standard_key("Album " + suffix, "Artist") is None


def test_itunes_prefers_standard_without_guessing_an_edition():
    track = dict(title="Song (Feat. Guest)", artist="Artist", duration=182, album="")
    response = Mock()
    items = [dict(kind="song", trackName="Song (feat. Guest)", artistName="Artist",
                  trackTimeMillis=180000, collectionName=name, collectionId=i)
             for i, name in enumerate(("Album (Bonus Track Version)",
                                       "Album (Deluxe Version) [Bonus Track Version]", "Album"))]
    response.json.return_value = {"results": items}
    with patch("requests.get", return_value=response), patch("time.sleep"):
        assert [m[0] for m in catalog_candidates(track, "itunes")] == ["Album"]
        assert len(catalog_candidates(track, "itunes", review=True)) == 3
        items.pop()
        assert catalog_candidates(track, "itunes") == []


def test_upgrade_requeues_once_and_preserves_covers(room):
    store, music, art = room
    missed = add(store, "Missed", album="")
    missing_art = add(store, "Art", album="Known")
    manual = add(store, "Manual", album="")
    existing = add(store, "Existing", album="Saved")
    art.save(missed, "missing", retry=10**10)
    art.save(missing_art, "missing", retry=10**10)
    art.save(manual, "manual", "custom", sizes(picture()), album_due=10**10)
    art.save(existing, "archive", "saved", sizes(picture()))
    store.save_setting("artwork.version", "previous")
    with patch.dict("os.environ", GOMUSIC_ONLINE_ARTWORK="0"):
        assert not Artwork(store, music, Mock()).next_track()
    assert store.setting("artwork.version") == "previous"
    with patch.dict("os.environ", GOMUSIC_ONLINE_ARTWORK="1"), \
            patch("gomusic.core.library.artwork.catalog_candidates", return_value=[]):
        art = Artwork(store, music, Mock())
        assert art.progress()["albums_pending"] == 2
        assert art.process()
        first = art.history("")[0]["track_id"]
        deadline = cover(store, first)["due"]
        assert deadline > 0
        resumed = Artwork(Store(store.path), music, Mock())
        assert cover(store, first)["due"] == deadline
        assert resumed.process() and resumed.process() and not resumed.process()
        assert {e["track_id"] for e in resumed.history("")} == {missed, missing_art, manual}
        assert resumed.progress()["albums_pending"] == 0
    assert cover(store, manual)["key"] == "custom"
    assert cover(store, existing)["key"] == "saved"


def test_limits_space_requests_and_skip_only_throttled_provider():
    from gomusic.core.library.catalog_requests import CatalogCooldown, RequestLimit
    limit, other = RequestLimit(3.1), RequestLimit(0.2)
    throttled = Mock(status_code=429, headers={"Retry-After": "120"})
    with patch("requests.get", side_effect=[Mock(status_code=200), throttled, Mock(status_code=200),
                                           Mock(status_code=200)]) as get, \
            patch("time.monotonic", return_value=100) as clock, patch("time.sleep") as sleep:
        limit.get("test")
        limit.get("test")
        sleep.assert_called_once_with(pytest.approx(3.1))
        clock.return_value = 219
        with pytest.raises(CatalogCooldown):
            limit.get("test")
        other.get("test")
        clock.return_value = 220
        limit.get("test")
        assert get.call_count == 4
