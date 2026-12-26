import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gomusic.app import create_app
from gomusic.core.storage.store import Store


class PolishTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.store = Store(root / "gomusic.db")
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, _ = create_app(root, testing=True)
        self.client = app.test_client()

    def test_paged_tracks(self):
        ids = [self.store.add_track("Same", "Artist", f"{i}.mp3") for i in range(83)]
        for order in ("alpha", "date"):
            url = "/api/tracks?sort=" + order + "&direction=desc&q=Artist"
            original = self.client.get(url).json
            first = self.client.get(url + "&limit=80").json
            last = self.client.get(url + "&limit=80&offset=80").json
            self.assertTrue(first["more"])
            self.assertFalse(last["more"])
            self.assertEqual([r["id"] for r in original], [r["id"] for r in first["tracks"] + last["tracks"]])
            self.assertNotIn("filename", first["tracks"][0])
        focused = self.client.get(f"/api/tracks?limit=1&focus={ids[-1]}").json
        self.assertEqual(ids[-1], focused["tracks"][0]["id"])
        for args in ("limit=201", "limit=0", "limit=1&offset=-1"):
            self.assertEqual(400, self.client.get("/api/tracks?" + args).status_code)

    def test_search_retry_and_current_availability(self):
        url = "/api/youtube/search?q=Song"
        result = subprocess.CompletedProcess([], 0, '{"id":"abc","title":"Song"}')
        with patch("gomusic.download_routes.subprocess.run", side_effect=[OSError(), result]) as run:
            self.assertEqual(502, self.client.get(url).status_code)
            self.assertFalse(self.client.get(url).json[0]["downloaded"])
            track = self.store.add_track("Song", "Artist", "song.mp3", source_id="abc")
            self.assertTrue(self.client.get(url.lower()).json[0]["downloaded"])
            self.store.delete_track(track)
            self.assertFalse(self.client.get(url).json[0]["downloaded"])
            self.assertEqual(run.call_count, 2)

    def test_views_and_shared_assets(self):
        for path in ("/", "/history", "/add", "/playlists", "/library/edit", "/admin", "/settings/prayer"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(200, response.status_code)
                self.assertIn(b'role="status"', response.data)
                self.assertIn(b'app.css?v=type1', response.data)
                self.assertIn(b'feedback.js', response.data)
                if path == "/":
                    self.assertIn(b'display.css?v=3', response.data)
                    self.assertIn(b'navigation.js', response.data)
                    self.assertIn(b'id="audio"', response.data)
                else:
                    self.assertIn(b'tool_nav.js', response.data)
