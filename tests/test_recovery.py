import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from gomusic.app import create_app
from gomusic.core.downloads.manager import DownloadManager
from gomusic.core.storage.store import Store


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "gomusic.db")

    def test_cancel_and_retry(self):
        started, release = threading.Event(), threading.Event()
        attempts = []

        def download(job, update):
            attempts.append(job.title)
            if len(attempts) == 1:
                started.set()
                release.wait(5)
                raise RuntimeError("offline")
            return 1

        manager = DownloadManager(download, lambda jobs: None, store=self.store)
        first = manager.enqueue("url", "first")["id"]
        self.assertTrue(started.wait(5))
        second = manager.enqueue("url2", "second")["id"]
        self.assertFalse(manager.cancel(first))
        self.assertTrue(manager.cancel(second))
        release.set()
        manager.pending.join()
        self.assertEqual(attempts, ["first"])
        restored = DownloadManager(download, lambda jobs: None, store=self.store)
        self.assertTrue(restored.retry(first))
        self.assertIsNone(restored.retry(first))
        restored.pending.join()
        self.assertEqual(attempts, ["first", "first"])
        self.assertEqual({r["status"] for r in restored.history()}, {"cancelled", "completed"})

    def test_interrupted_and_dismissed(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO download_history(id,title,url,status) VALUES ('x','song','url','queued')")
        manager = DownloadManager(None, lambda jobs: None, store=self.store)
        self.assertEqual(manager.snapshot()[0]["status"], "failed")
        self.assertTrue(manager.dismiss("x"))
        restored = DownloadManager(None, lambda jobs: None, store=self.store)
        self.assertEqual(restored.snapshot(), [])
        self.assertEqual(restored.history()[0]["title"], "song")

    def test_queued_download_routes_and_notifications(self):
        # Hold the queue still so cancellation cannot race the worker.
        with patch.object(DownloadManager, "_worker"), patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, sockets = create_app(self.root, testing=True, host="127.0.0.1", port=5556)
        client = app.test_client()
        listener = sockets.test_client(app)
        url = "/api/downloads"
        self.assertEqual(client.post(url, json={"url": "invalid"}).status_code, 400)
        result = client.post(url, json={"url": "https://youtu.be/abcdefghijk", "title": "Test"})
        self.assertEqual(result.status_code, 202)
        job = result.json
        self.assertEqual(job["status"], "queued")
        self.assertEqual(client.get(url).json, [job])
        self.assertEqual(client.get(url + "/history").json, [])
        item = url + "/" + job["id"]
        self.assertEqual(client.delete(item).status_code, 409)
        self.assertEqual(client.post(item + "/retry").status_code, 409)
        self.assertEqual(client.post(item + "/cancel").status_code, 204)
        self.assertEqual(client.get(url).json, [])
        self.assertEqual(client.get(url + "/history").json[0]["status"], "cancelled")
        self.assertEqual([(e["name"], e["args"]) for e in listener.get_received()],
                         [("downloads_changed", [[job]]), ("downloads_changed", [[]])])
        listener.disconnect()

    def test_search_blocks_update_and_restart_then_update_clears_cache(self):
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, sockets = create_app(self.root, testing=True, host="127.0.0.1", port=5556)
        app.config["ALLOW_RESTART"] = True
        listener = sockets.test_client(app)
        admin = app.test_client()
        with admin.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf="token")
        headers = {"X-GoMusic-CSRF": "token"}
        update = "/api/admin/yt-dlp/update"
        search = "/api/youtube/search?q=Song"

        def during_search(command, **kwargs):
            self.assertIn("--flat-playlist", command)
            self.assertEqual(admin.post(update, headers=headers).status_code, 409)
            self.assertEqual(admin.post("/api/admin/restart", headers=headers).status_code, 409)
            return Mock(returncode=0, stdout='{"id":"first"}')

        client = app.test_client()
        with patch("gomusic.download_routes.subprocess.run", side_effect=during_search), patch.object(sockets, "start_background_task") as start:
            self.assertEqual(client.get(search).json[0]["id"], "first")
            start.assert_not_called()
        with patch("gomusic.download_routes.subprocess.run", return_value=Mock(stdout="new-version")):
            self.assertEqual(admin.post(update, headers=headers).json, {"version": "new-version"})
        with patch("gomusic.download_routes.subprocess.run", return_value=Mock(returncode=0, stdout='{"id":"second"}')):
            self.assertEqual(client.get(search).json[0]["id"], "second")
        self.assertEqual([(e["name"], e["args"]) for e in listener.get_received()],
                         [("downloader_version", ["new-version"])])
        listener.disconnect()

    def test_update_and_network_retry(self):
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, socketio = create_app(self.root, testing=True)
        client = app.test_client()
        self.assertIn(b'download-history', client.get('/add').data)
        url = '/api/admin/yt-dlp/update'
        self.assertEqual(client.post(url).status_code, 401)
        self.assertEqual(client.post(url, environ_overrides={'REMOTE_ADDR': '192.168.1.17'}).status_code, 403)
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf='token')
        self.assertEqual(client.post(url).status_code, 403)
        headers = {'X-GoMusic-CSRF': 'token'}
        with patch('gomusic.download_routes.subprocess.run') as run:
            run.return_value.stdout = '2026.12.12\n'
            self.assertEqual(client.post(url, headers=headers).json, {'version':'2026.12.12'})
            self.assertIn('yt-dlp[default]', run.call_args_list[0].args[0])
        done = threading.Event()
        def changed(event, jobs, **kwargs):
            if event == 'downloads_changed' and jobs and jobs[0]['status'] == 'failed':
                done.set()
        process = Mock(stdout=["ERROR: connection timed out"])
        process.wait.return_value = 1
        with (
            patch('gomusic.app.subprocess.Popen', return_value=process) as launch,
            patch("gomusic.app.downloader_version", return_value="test"),
            patch("gomusic.app.deno_path", return_value="deno"),
            patch("gomusic.app.javascript_runtime_available", return_value=True),
            patch("gomusic.app.ffmpeg_available", return_value=True),
            patch('gomusic.app.time') as clock,
            patch.object(socketio, 'emit', changed),
        ):
            response = client.post('/api/downloads', json={'url':'https://youtu.be/abcdefghijk'})
            self.assertEqual(response.status_code, 202)
            self.assertTrue(done.wait(5))
            self.assertEqual(launch.call_count, 3)
            self.assertEqual([c.args[0] for c in clock.sleep.call_args_list], [2, 4])
            self.assertEqual(client.get('/api/downloads/history').json[0]['status'], 'failed')
            job_url = '/api/downloads/' + response.json['id']
            self.assertEqual(client.post(job_url + '/cancel').status_code, 409)
            done.clear()
            launch.reset_mock()
            process.stdout = ['ERROR: HTTP Error 403']
            self.assertEqual(client.post(job_url + '/retry').status_code, 202)
            self.assertTrue(done.wait(5))
            self.assertEqual(launch.call_count, 3)
            self.assertIn('youtube:player_client=android_vr', launch.call_args_list[1].args[0])
            self.assertIn('youtube:player_client=web_embedded', launch.call_args_list[2].args[0])
            self.assertEqual(client.delete(job_url).status_code, 204)
            self.assertEqual(client.post(job_url + '/retry').status_code, 409)


if __name__ == "__main__":
    unittest.main()
