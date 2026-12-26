import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gomusic.app import create_app
from gomusic.core.playback.ownership import PlaybackRoom
from gomusic.core.storage.store import Store


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Store(self.root / "gomusic.db")
        (self.root / "music").mkdir()
        for name in ("1.mp3", "2.mp3"):
            (self.root / "music" / name).touch()
        self.first = self.store.add_track("One", "Test", "1.mp3", 150)
        self.second = self.store.add_track("Two", "Test", "2.mp3", 150)

    def test_recovery_and_queue_priority(self):
        room = PlaybackRoom(self.store)
        room.join("a", "A", "Phone")
        self.assertFalse(room.auto_dj)
        self.assertFalse(room.set_auto_dj("guest", True))
        self.assertFalse(room.set_auto_dj("a", "false"))
        self.assertTrue(room.set_auto_dj("a", True))
        with patch("gomusic.core.playback.ownership.time.monotonic", return_value=10):
            self.assertTrue(room.renew("a"))
            self.assertTrue(room.accept_state("a", {"track": dict(self.store.track(self.first), from_dj=True), "time": 42,
                                                    "volume": 0.6, "paused": False}))
        with patch("gomusic.core.playback.ownership.time.monotonic", return_value=13):
            room.leave("a")
        restored = PlaybackRoom(self.store)
        restored.join("b", "B", "Mac", True)
        state = restored.statuses()[0][1]["state"]
        self.assertTrue(state["track"]["from_dj"])
        self.assertTrue(restored.accept_state("b", {"track":self.store.track(self.first), "paused":False}))
        self.assertFalse(restored.player_state["track"]["from_dj"])
        self.assertEqual(state["time"], 45)
        self.assertFalse(state["paused"])
        self.assertEqual(state["volume"], 0.6)
        self.assertTrue(restored.auto_dj)
        self.assertEqual(self.store.dj_pick()["track_id"], self.second)
        self.store.register_device("B", "Mac", "127.0.0.1", None, "")
        self.store.enqueue(self.first, "B")
        self.assertIsNone(self.store.dj_pick())
        self.store.delete_track(self.first)
        self.assertIsNone(PlaybackRoom(self.store).player_state["track"])

    def test_guest_loss_and_host_rejoin_are_distinct(self):
        room = PlaybackRoom(self.store)
        room.set_preference(True)
        room.join("host", "1", "Host", True)
        room.join("phone", "2", "Phone")
        room.leave("phone", "transport close")
        self.assertTrue(room.is_master("host"))
        room.join("phone", "2", "Phone")
        room.leave("host", "ping timeout")
        self.assertTrue(room.is_master("phone"))
        room.join("back", "1", "Host", True)
        self.assertTrue(room.is_master("back"))
        events = str(room.diagnostics()["events"])
        self.assertIn("ping timeout", events)
        self.assertIn("Preferred host joined", events)

    def test_handoff_and_expiry(self):
        room = PlaybackRoom(self.store)
        room.set_preference(True)
        room = PlaybackRoom(self.store)
        room.join("phone", "1", "Phone")
        self.assertTrue(room.renew("phone"))
        room.join("mac", "2", "Mac", True)
        self.assertTrue(room.is_master("mac"))
        self.assertFalse(room.renew("mac"))
        room.release("phone")
        self.assertTrue(room.renew("mac"))
        self.assertTrue(room.promote("phone"))
        self.assertFalse(room.renew("mac"))
        self.assertFalse(room.renew("phone"))
        with patch("gomusic.core.playback.ownership.time.monotonic", return_value=room.expires+1):
            self.assertTrue(room.renew("phone"))

    def test_fullscreen_assignment_ends_on_handoff(self):
        room = PlaybackRoom()
        room.join("a", "1", "First")
        room.join("b", "2", "Second")
        self.assertFalse(dict(room.statuses())["a"]["assigned_playback"])
        room.promote("b")
        self.assertTrue(dict(room.statuses())["b"]["assigned_playback"])
        self.assertFalse(dict(room.statuses())["a"]["assigned_playback"])
        room.promote("a")
        room.leave("a")
        self.assertTrue(room.is_master("b"))
        self.assertFalse(dict(room.statuses())["b"]["assigned_playback"])

    def test_room_restart_preserves_dj_position_and_requests(self):
        self.store.register_device("guest", "Guest", "192.168.1.20", None, "")
        (self.root / "music" / "3.mp3").touch()
        third = self.store.add_track("Three", "Test", "3.mp3", 150)
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, sockets = create_app(self.root, testing=True, host="127.0.0.1", port=5556)
            owner = sockets.test_client(app)
            identity = {"device_id": "host", "name": "Host"}
            owner.emit("join_player", identity, callback=True)
            self.assertTrue(owner.emit("playback_lease", callback=True))
            self.assertTrue(owner.emit("set_auto_dj", True, callback=True))
            track = dict(self.store.track(self.first), from_dj=True, play_id="dj-one")
            owner.emit("player_state", {"track": track, "time": 42, "paused": False})
            for song in (third, self.second):
                self.store.enqueue(song, "guest")
            for paused in (False, True):
                with self.subTest(paused=paused):
                    with patch("gomusic.core.playback.ownership.time.monotonic", return_value=10):
                        owner.emit("player_state", {"track": track, "time": 43, "paused": paused})
                        owner.disconnect()
                    app, sockets = create_app(self.root, testing=True, host="127.0.0.1", port=5556)
                    owner = sockets.test_client(app)
                    status = owner.emit("join_player", identity, callback=True)
                    self.assertTrue(status["auto_dj"])
                    self.assertTrue(status["state"]["track"]["from_dj"])
                    self.assertEqual(status["state"]["track"]["play_id"], "dj-one")
                    self.assertEqual(status["state"]["time"], 43)
                    self.assertEqual(status["state"]["paused"], paused)
                    self.assertTrue(owner.emit("playback_lease", callback=True))
                    self.assertFalse(owner.emit("dj_next", callback=True))
                    queue = app.test_client().get("/api/queue").json
                    self.assertEqual([item["track_id"] for item in queue], [third, self.second])
            owner.disconnect()

    def test_prayer_handoff_resumes_only_previously_playing_track(self):
        from datetime import datetime, timedelta
        from unittest.mock import Mock
        from gomusic.core.playback.prayer import PrayerScheduler, TIMEZONE

        self.store.save_prayer_settings({"enabled": True, "district": "Brunei-Muara", "duration_minutes": 10})
        with self.store.connect() as db:
            db.execute("INSERT INTO prayer_times(prayer_date,prayer,time) VALUES ('2026-12-15','Zohor','12:00')")
        for paused in (False, True):
            with self.subTest(paused=paused):
                now = datetime(2026, 12, 15, 12, 0, tzinfo=TIMEZONE)
                room = PlaybackRoom(self.store)
                events = Mock()
                scheduler = PrayerScheduler(self.store, room, events, now=lambda: now)
                room.join("a", "1", "First")
                room.join("b", "2", "Second")
                self.assertTrue(room.renew("a"))
                state = {"track": self.store.track(self.first), "time": 20, "paused": paused}
                self.assertTrue(room.accept_state("a", state))
                scheduler.tick()
                self.assertTrue(room.prayer_locked)
                self.assertTrue(room.promote("b"))
                self.assertFalse(room.renew("b"))
                room.release("a")
                self.assertTrue(room.renew("b"))
                self.assertFalse(room.accept_state("a", state))
                self.assertTrue(room.player_state["paused"])
                events.reset_mock()
                now += timedelta(minutes=11)
                scheduler.tick()
                self.assertFalse(room.prayer_locked)
                self.assertEqual(room.player_state["paused"], paused)
                commands = [c for c in events.emit.call_args_list if c.args[0] == "prayer_command"]
                self.assertEqual(len(commands), 0 if paused else 1)
                if not paused:
                    events.emit.assert_any_call("prayer_command", {"type": "resume"}, to="b")

    def test_room_controls(self):
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, socketio = create_app(self.root, testing=True)
        client = app.test_client()
        self.assertIn(b'id="auto-dj"', client.get('/').data)
        self.assertEqual(client.get('/api/admin/player').status_code, 401)
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf='token')
        headers = {'X-GoMusic-CSRF':'token'}
        self.assertEqual(client.post('/api/admin/restart').status_code, 403)
        self.assertEqual(client.post('/api/admin/restart', headers=headers).status_code, 409)
        a, b = socketio.test_client(app), socketio.test_client(app)
        self.assertFalse(a.emit('set_auto_dj', True, callback=True))
        for socket, name in [(a,'One'), (b,'Two')]:
            socket.emit('join_player', {'name':name, 'device_id':name}, callback=True)
        self.assertTrue(a.emit('playback_lease', callback=True))
        self.assertTrue(b.emit('set_auto_dj', True, callback=True))
        self.assertTrue(any(e['name']=='auto_dj' for e in a.get_received()))
        self.assertFalse(b.emit('dj_next', callback=True))
        self.assertTrue(a.emit('dj_next', callback=True))
        app.extensions['prayer_scheduler'].room.start_prayer_lock('Test')
        self.assertFalse(a.emit('dj_next', callback=True))
        devices = client.get('/api/admin/player').json['devices']
        response = client.post('/api/admin/player', headers=headers, json={'sid':devices[1]['sid']})
        self.assertEqual(response.json['devices'][0]['name'], 'Two')
        self.assertTrue(b.emit('set_auto_dj', False, callback=True))
        self.assertFalse(PlaybackRoom(self.store).auto_dj)

    def test_prayer_restart(self):
        from datetime import datetime, timedelta
        from unittest.mock import Mock
        from gomusic.core.playback.prayer import PrayerScheduler, TIMEZONE
        now = datetime(2026, 12, 15, 12, 0, tzinfo=TIMEZONE)
        self.store.save_prayer_settings({"enabled":True,"district":"Brunei-Muara","duration_minutes":10})
        with self.store.connect() as db:
            db.execute("INSERT INTO prayer_times(prayer_date,prayer,time) VALUES ('2026-12-15','Zohor','12:00')")
        room = PlaybackRoom(self.store)
        room.join("a","1","Player")
        room.accept_state("a", {"track": self.store.track(self.first), "paused":False, "time":10})
        PrayerScheduler(self.store, room, Mock(), now=lambda:now).tick()
        restored = PlaybackRoom(self.store)
        scheduler = PrayerScheduler(self.store, restored, Mock(), now=lambda:now)
        self.assertTrue(restored.prayer_locked)
        self.assertTrue(restored.player_state["paused"])
        now += timedelta(minutes=11)
        scheduler.tick()
        self.assertFalse(restored.prayer_locked)
        self.assertFalse(restored.player_state["paused"])

    def test_restart_is_host_only(self):
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, socketio = create_app(self.root, testing=True)
        client = app.test_client()
        app.config['ALLOW_RESTART'] = True
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf='token')
        headers = {'X-GoMusic-CSRF':'token'}
        with patch.object(socketio, 'start_background_task') as start:
            url = '/api/admin/restart'
            remote = client.post(url, headers=headers, environ_overrides={'REMOTE_ADDR':'192.168.1.2'})
            self.assertEqual(remote.status_code, 403)
            start.assert_not_called()
            self.assertEqual(client.post(url, headers=headers).status_code, 202)
            start.assert_called_once()

    def test_handoff_diagnostics(self):
        room = PlaybackRoom(self.store)
        room.join("mac", "private-device-id", "Mac", True)
        room.join("guest", "2", "Phone")
        room.section("mac", "/playlists")
        room.section("mac", "/add?q=private-search")
        room.section("guest", "/admin")
        with patch("gomusic.core.playback.ownership.time.monotonic", return_value=10):
            self.assertTrue(room.renew("mac"))
        with patch("gomusic.core.playback.ownership.time.monotonic", return_value=16):
            self.assertEqual(room.diagnostics()["renewal_age"], 6)
            self.assertTrue(room.renew("mac"))
            self.assertEqual(room.master_sid(), "mac")
            room.leave("mac", "ping timeout")
            self.assertFalse(room.renew("guest"))
            report = room.diagnostics()
        self.assertIsNone(report["renewal_age"])
        self.assertFalse(report["host_connected"])
        self.assertEqual(report["owner"], "Phone (#2)")
        self.assertIn("Playlists) → Phone (#2) · Disconnected · ping timeout", report["events"][0]["detail"])
        self.assertIn("6.0s gap", report["events"][1]["detail"])
        self.assertNotIn("private-", str(report))
        room.join("mac2", "private-device-id", "Mac", True)
        self.assertIn("joined as a remote", room.diagnostics()["events"][0]["detail"])
        room.assume_control("mac2")
        room.promote("guest")
        room.set_preference(True)
        events = [e["detail"] for e in room.diagnostics()["events"]]
        self.assertTrue(any("Host assumed control" in e for e in events))
        self.assertTrue(any("Admin moved playback" in e for e in events))
        self.assertTrue(any("Host preference enabled" in e for e in events))
        for _ in range(30):
            room.promote("guest")
            room.promote("mac2")
        self.assertEqual(len(room.diagnostics()["events"]), 50)

    def test_diagnostics_api_and_socket_disconnect(self):
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
            app, socketio = create_app(self.root, testing=True)
        client = app.test_client()
        url = "/api/admin/playback-diagnostics"
        self.assertEqual(client.get(url).status_code, 401)
        with client.session_transaction() as session:
            session["admin_authenticated"] = True
        self.assertEqual(client.get(url, environ_base={"REMOTE_ADDR":"192.168.1.2"}).status_code, 403)
        player = socketio.test_client(app)
        player.emit("join_player", {"name":"Mac", "device_id":"1", "section":"/"})
        player.emit("playback_section", "/history")
        self.assertTrue(player.emit("playback_lease", callback=True))
        guest = socketio.test_client(app)
        guest.emit("join_player", {"name":"Phone", "device_id":"2"})
        tool = socketio.test_client(app)
        before = client.get(url).json
        tool.disconnect()
        self.assertEqual(client.get(url).json["events"], before["events"])
        player.disconnect()
        response = client.get(url)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertIn("Phone", response.json["owner"])
        self.assertIn("Disconnected", response.json["events"][0]["detail"])
        self.assertNotIn("reason unavailable", response.json["events"][0]["detail"])
