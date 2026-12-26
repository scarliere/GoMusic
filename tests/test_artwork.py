import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from mutagen.id3 import ID3, APIC
from PIL import Image

from gomusic.app import create_app
from gomusic.core.library.artwork import Artwork, candidates
from gomusic.core.storage.store import Store


def picture(color):
    data = io.BytesIO()
    Image.new("RGB", (640, 640), color).save(data, "PNG")
    return data.getvalue()


class ArtTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, socket = create_app(root, testing=True)
        self.client = app.test_client()
        self.store = Store(root / "gomusic.db")
        self.music = root / "music"
        self.art = Artwork(self.store, self.music, socket)
        self.art.online = True
        catalog = patch("gomusic.core.library.artwork.catalog_candidates", return_value=[])
        catalog.start()
        self.addCleanup(catalog.stop)
        self.id = self.store.add_track("Song", "Artist", "song.mp3", 180, album="Album")
        self.url = f"/api/tracks/{self.id}/artwork"

    def edit(self, action, data=None):
        return self.client.post(self.url+"?action="+action, data=data, headers={"X-GoMusic-Artwork":"1"})

    def test_manual_override_reset_and_stale_worker(self):
        self.assertEqual(self.client.get(self.url).status_code, 204)
        self.assertEqual(self.client.post(self.url+"?action=reset").status_code, 403)
        self.assertEqual(self.edit("upload", b"not an image").status_code, 400)
        with self.store.connect() as db:
            token = db.execute("SELECT token FROM covers").fetchone()[0]
        self.assertEqual(self.edit("upload", picture("red")).status_code, 204)
        self.assertFalse(self.art.save(self.id, "missing", token=token))
        with self.store.connect() as db:
            db.execute("UPDATE tracks SET title='New name'")
        self.assertFalse(self.art.process())
        self.assertEqual(self.edit("refresh").status_code,409)
        for edge in (250, 500):
            data = self.client.get(self.url+f"?size={edge}").data
            self.assertEqual(Image.open(io.BytesIO(data)).width, edge)
        self.assertEqual(self.edit("reset").status_code, 204)
        self.assertEqual(self.client.get(self.url).status_code,204)

    def test_embedded_and_shared_cleanup(self):
        for name in ("song.mp3","other.mp3"):
            tags = ID3()
            tags.add(APIC(mime="image/png", type=3, data=picture("blue")))
            tags.save(self.music/name)
        second = self.store.add_track("Other", "Artist", "other.mp3", album="Album")
        with patch("gomusic.core.library.artwork.candidates") as lookup:
            self.assertTrue(self.art.process())
            self.assertTrue(self.art.process())
            lookup.assert_not_called()
        self.store.delete_track(second)
        self.assertEqual(self.client.get(self.url).status_code,200)
        self.store.delete_track(self.id)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM cover_images").fetchone()[0],0)

    def test_recording_selection(self):
        album, single = "a"*8+"-0000-0000-0000-000000000000","b"*8+"-0000-0000-0000-000000000000"
        def release(key, kind, status="Official"):
            return {"status":status,"release-group":{"primary-type":kind,"id":key}}
        match = {"title":"Song","length":180000,"artist-credit":[{"name":"Artist"}],
                 "releases":[release(single,"Single"),release(album,"Album")]}
        response = Mock()
        with patch("gomusic.core.library.artwork.musicbrainz_get",return_value=response):
            response.json.return_value={"recordings":[match]}
            track = dict(self.store.track(self.id), album="")
            self.assertEqual(candidates(track),[album,single])
            response.json.return_value={"recordings":[dict(match,length=210000)]}
            self.assertEqual(candidates(track), [])
            self.assertEqual(track.pop("_lengths"), [210])
            standard = dict(release(album, "Album"), title="Homesick")
            special = dict(standard, title="Homesick (Expanded Edition)")
            for pair in ([standard, special], [special, standard]):
                response.json.return_value = {"recordings": [dict(match, releases=pair)]}
                fresh = dict(track, _archive_albums={})
                self.assertEqual(candidates(fresh), [album])
                self.assertEqual(fresh["_archive_albums"][album], "Homesick")
            response.json.return_value={"recordings":[dict(match,length=300000),dict(match,title="Song (live)"),
                dict(match,disambiguation="live"),dict(match,releases=[release(album,"Album","Bootleg")]),
                dict(match,**{"artist-credit":[{"name":"Other"}]})]}
            self.assertEqual(candidates(track),[])

    def test_archive_reuse_and_negative_cache(self):
        with patch("gomusic.core.library.artwork.candidates",return_value=["same"]),patch("gomusic.core.library.artwork.download",return_value=picture("red")) as fetch:
            self.store.add_track("Other","Artist","other.mp3")
            self.art.process()
            self.art.process()
            fetch.assert_called_once()
        self.store.add_track("Unknown","Unknown artist","new.mp3")
        self.assertTrue(self.art.process())
        self.assertFalse(self.art.process())

    def test_rematch_and_refresh(self):
        with patch("gomusic.core.library.artwork.candidates",return_value=["release"]),patch("gomusic.core.library.artwork.download",side_effect=[picture("red"),picture("blue")]):
            self.art.process()
            red = self.client.get(self.url)
            self.assertEqual(self.client.get(self.url+"/status").json["source"],"archive")
            self.assertEqual(self.edit("refresh").status_code,204)
            self.assertEqual(self.client.get(self.url).data,red.data)
            self.art.process()
            blue = self.client.get(self.url,headers={"If-None-Match":red.headers["ETag"]})
            self.assertEqual(blue.status_code,200)
            self.assertNotEqual(red.data,blue.data)
        with self.store.connect() as db:
            db.execute("UPDATE tracks SET title='Corrected'")
        self.assertEqual(self.client.get(self.url).status_code,204)
        self.assertEqual(self.client.get(self.url+"/status").json["source"],"pending")

    def test_disabled_remote(self):
        self.art.online = False
        with patch("gomusic.core.library.artwork.candidates") as lookup:
            self.art.process()
            lookup.assert_not_called()
        self.assertEqual(self.client.get(self.url+"/status").json["source"],"missing")

    def test_priority_follows_room_and_respects_retries(self):
        ids = [self.store.add_track(str(i), "Artist", f"{i}.mp3") for i in range(7)]
        playing, queued, moved, added, popular, less, dj = ids
        self.store.register_device("id", "Sam", "127.0.0.1", None, "")
        for track in (queued, moved):
            self.store.enqueue(track, "id")
        for track, count in ((popular, 2), (less, 1), (dj, 3)):
            for i in range(count):
                self.store.record_play(dict(self.store.track(track), track_id=track, play_id=f"{track}-{i}",
                                            added_by=None if track == dj else "Sam", from_dj=track == dj))
        self.art.room = Mock(player_state={"track":{"track_id":playing}})
        self.art.new_track(added)
        self.assertEqual(self.edit("reset").status_code,204)
        def take(expected):
            self.assertEqual(self.art.next_track()["id"], expected)
            self.art.save(expected, "missing", retry=10**10)
        take(self.id)
        take(playing)
        self.assertEqual(self.art.next_track()["id"],queued)
        order = [r["id"] for r in self.store.queue()]
        self.assertTrue(self.store.reorder_queue(order, order[::-1]))
        for track in (moved, queued, added, popular, less, dj):
            take(track)
        self.assertIsNone(self.art.next_track())
        self.assertEqual([r["id"] for r in self.store.queue()],order[::-1])

    def test_idle_deadline_and_new_track_wakeup(self):
        self.edit("upload", picture("red"))
        self.assertIsNone(self.art.progress()["next_check"])
        self.assertFalse(self.art.process())
        track = self.store.add_track("New", "Artist", "new.mp3")
        self.art.new_track(track)
        self.assertTrue(self.art.wake.is_set())
        self.assertEqual(self.art.progress()["next_check"], 0)
        self.assertEqual(self.art.next_track()["id"], track)
        self.art.save(track, "missing", retry=2000, album_due=1500)
        with patch("gomusic.core.library.artwork.time.time", return_value=1000):
            self.assertEqual(self.art.progress()["next_check"], 500)
            self.assertIsNone(self.art.next_track())

    def test_admin_artwork_progress(self):
        path = "/api/admin/artwork"
        self.assertEqual(self.client.get(path).status_code,401)
        with self.client.session_transaction() as session:
            session["admin_authenticated"] = True
        self.assertEqual(self.client.get(path, environ_base={"REMOTE_ADDR":"192.168.1.2"}).status_code,403)
        self.assertEqual(self.client.get(path).json["pending"],1)
        self.assertNotIn("log", self.client.get(path).json)
        self.assertEqual(self.client.get(path+"?log=", environ_base={"REMOTE_ADDR":"192.168.1.2"}).status_code,403)
        self.assertEqual(self.client.get(path+"?log=Song").json["log"],[])
        self.edit("upload", picture("red"))
        for source in ("missing","pending"):
            track = self.store.add_track(source,"Artist",source+".mp3")
            self.art.save(track,source,retry=10**10)
        upload = self.client.post("/api/tracks",data={"file":(io.BytesIO(b"sample"),"new.mp3")})
        self.assertEqual(upload.status_code,201)
        self.assertEqual(self.art.next_track()["source"],"new")
        response = self.client.get(path)
        self.assertEqual(response.headers["Cache-Control"],"no-store")
        self.assertEqual([response.json[k] for k in ("total","found","pending","missing","delayed")],[4,1,1,1,1])
