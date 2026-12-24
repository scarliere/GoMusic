import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gomusic.app import create_app
from gomusic.core.library.duplicates import matches
from gomusic.core.storage.store import Store


class DuplicateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            self.app, _ = create_app(root, testing=True)
        self.client = self.app.test_client()
        self.store = Store(root / "gomusic.db")
        self.store.add_track("Yellow", "Coldplay", "old.mp3", 266, "aaa_bbbbbbb")
        self.body = {"title": "Coldplay – Yellow (Official Video)", "duration": 268,
                     "url": "https://youtu.be/ccccccccccc"}

    @patch("gomusic.app.DownloadManager.enqueue", return_value={"id":"job"})
    def test_other_upload_requires_confirmation(self, enqueue):
        result = self.client.post('/api/downloads', json=self.body)
        self.assertEqual(result.status_code, 409)
        self.assertEqual(result.json["duplicate"]["title"], "Yellow")
        self.assertEqual(self.client.post('/api/downloads', json=dict(self.body, allow_duplicate="false")).status_code,409)
        enqueue.assert_not_called()
        self.assertEqual(self.client.post('/api/downloads', json=dict(self.body,allow_duplicate=True)).status_code,202)
        enqueue.assert_called_once()

    @patch("gomusic.app.DownloadManager.enqueue")
    def test_same_id_block_and_literal_filename(self, enqueue):
        body = dict(self.body, url="https://www.youtube.com/watch?v=aaa_bbbbbbb",allow_duplicate=True)
        self.assertEqual(self.client.post('/api/downloads',json=body).json["error"],"Already downloaded")
        enqueue.assert_not_called()
        self.store.add_track("Else", "Artist", "Else [abc_DEfgHIJ].mp3")
        self.assertTrue(self.store.track_for_source_id("abc_DEfgHIJ"))
        self.assertIsNone(self.store.track_for_source_id("abcXDEfgHIJ"))
        self.assertIsNone(self.store.track_for_source_id("abc_defghij"))

    def test_normalization_and_different_versions(self):
        tracks=self.store.tracks()
        for video in [dict(title='Yellow (Lyrics)', channel='Coldplay - Topic'),
                      dict(title='Coldplay - Yellow (Official Music Video)'),
                      dict(title='Coldplay - Yelloww'),dict(title='Coldplai - Yellow')]:
            with self.subTest(video=video):
                self.assertTrue(list(matches(tracks,video)))
        for title in ['Other Artist - Yellow','Coldplay - Yellow (Live)','Coldplay - Yellow Remix',
                      'Coldplay - Yellow | Cover','Yellow','Coldplay - Clocks']:
            self.assertFalse(list(matches(tracks,dict(title=title))))
        self.assertFalse(list(matches(tracks,dict(self.body,duration=120))))

    def test_admin_scan_is_protected_and_read_only(self):
        self.store.add_track("Coldplay - Yellow (Lyrics)", "Unknown artist", "other.mp3", 265, "ccccccccccc")
        self.store.add_track("Wrong name","Other", "copy.mp3", 100,"aaa_bbbbbbb")
        before=self.store.tracks()
        url='/api/admin/duplicates'
        self.assertEqual(self.client.get(url).status_code,401)
        with self.client.session_transaction() as session:
            session['admin_authenticated']=True
        self.assertEqual(self.client.get(url,environ_overrides={'REMOTE_ADDR':'192.168.1.4'}).status_code,403)
        pairs=self.client.get(url).json
        self.assertCountEqual([p['reason'] for p in pairs],['Same YouTube video','Matching title and artist'])
        self.assertEqual(before,self.store.tracks())

    def test_health_and_manual_reviews(self):
        health = "/api/admin/library-health"
        url = "/api/admin/duplicates"
        self.assertEqual(self.client.get(health).status_code, 401)
        with self.client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf="room-token")
        headers = {"X-GoMusic-CSRF": "room-token"}
        guest = {"REMOTE_ADDR": "192.168.1.8"}
        self.assertEqual(self.client.get(health, environ_overrides=guest).status_code, 403)
        other = self.store.add_track("Yellow", "Coldplay", "other.mp3", 266)
        self.store.update_metadata(other, "Yellow", "Coldplay", "manual", 1)
        self.store.add_track("Unknown", "Unknown artist", "no-duration.mp3")
        gone = self.store.add_track("Gone", "Unknown artist", "missing.mp3")
        with self.store.connect() as db:
            db.execute("UPDATE track_files SET missing=1 WHERE track_id=?", (gone,))
        data = self.client.get(health).json
        self.assertEqual(data["available"], 3)
        self.assertEqual(data["missing"], {"count": 1, "files": ["missing.mp3"]})
        self.assertEqual(data["duration"]["files"], ["no-duration.mp3"])
        self.assertEqual(data["metadata"]["count"], len(self.store.needs_review()))
        self.store = Store(self.store.path)
        before = self.store.tracks()
        pair, = self.client.get(url).json
        path = f"{url}/{pair['left']['id']}/{pair['right']['id']}"
        body = dict(signature=pair["signature"], previous="pending", choice="right")
        self.assertEqual(self.client.put(path, json=body).status_code, 403)
        def save(**changes):
            return self.client.put(path, headers=headers, json=dict(body, **changes)).status_code
        self.assertEqual(save(choice="delete"), 400)
        self.assertEqual(save(), 204)
        self.assertEqual(save(choice="both"), 409)
        self.assertEqual(Store(self.store.path).duplicate_pairs()[0]["choice"], "right")
        self.assertEqual(save(previous="right", choice="pending"), 204)
        self.assertEqual(save(choice="both"), 204)
        self.assertEqual(self.store.tracks(), before)
        self.store.update_metadata(other, "Yellow (Lyrics)", "Coldplay", "manual", 1)
        self.assertEqual(self.client.get(url).json[0]["choice"], "pending")
        self.assertEqual(save(), 409)
        self.store.delete_track(other)
        with self.store.connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM duplicate_reviews").fetchone()[0], 0)
