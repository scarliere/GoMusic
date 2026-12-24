import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from gomusic.app import create_app
from gomusic.core.playback.ownership import PlaybackRoom
from gomusic.core.playback.prayer import TIMEZONE
from gomusic.core.storage.store import Store


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root / "gomusic.db")
        self.store.register_device("id", "Sam", "127.0.0.1", None, "")
        self.track = self.store.add_track("Song <one>", "Artist", "one.mp3", 120)

    def play(self, play_id, track_id=None, dj=False):
        track = self.store.track(track_id or self.track)
        self.store.record_play(dict(track, track_id=track["id"], play_id=play_id,
                                    from_dj=dj, added_by=None if dj else "Sam"))

    def client(self):
        music = self.root / "music"
        music.mkdir(exist_ok=True)
        durations = {t["filename"]: t["duration"] for t in self.store.tracks()}
        for name in durations:
            (music / name).touch()
        with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}), patch(
            "gomusic.core.library.files.inspect_mp3", side_effect=lambda path: (path.stem, "Artist", durations[path.name])
        ):
            app, _ = create_app(self.root, testing=True)
        return app.test_client()

    def test_confirmed_play_handoff_restart_and_repeat(self):
        room = PlaybackRoom(self.store)
        room.join("a", "id", "Mac")
        track = dict(self.store.track(self.track), play_id="one", added_by="Sam")
        state = dict(track=track, paused=False, started=False)
        self.assertTrue(room.accept_state("a", state))
        self.assertFalse(self.store.history("", 100))
        state["started"] = True
        for paused in (False, True, False):
            self.assertTrue(room.accept_state("a", dict(state, paused=paused)))
        room.join("b", "b", "Tablet")
        room.leave("a")
        self.assertTrue(room.accept_state("b", room.player_state))
        room = PlaybackRoom(self.store)
        room.join("c", "id", "Mac")
        room.accept_state("c", room.player_state)
        room.accept_state("c", dict(state, track=dict(track, play_id="two", from_dj=True)))
        plays = self.store.history("", 100)
        self.assertEqual(len(plays), 2)
        self.assertTrue(plays[0]["from_dj"])
        self.assertIsNone(plays[0]["added_by"])
        self.assertEqual(plays[1]["added_by"], "Sam")

    def test_history_filters_requeue_and_deletion(self):
        self.play("first")
        self.play("second", dj=True)
        now = datetime(2026,12,15,9,tzinfo=TIMEZONE)
        monday = (now-timedelta(days=1)).replace(hour=0).astimezone(timezone.utc)
        with self.store.connect() as db:
            for key, offset in (("first",-1),("second",0)):
                stamp = (monday+timedelta(seconds=offset)).strftime("%Y-%m-%d %H:%M:%S")
                db.execute("UPDATE play_history SET played_at=? WHERE play_id=?", (stamp,key))
        client = self.client()
        with patch("gomusic.history_routes.datetime", wraps=datetime) as clock:
            clock.now.return_value = now
            week = client.get('/history?period=week').data
            self.assertIn(b"Auto DJ",week)
            self.assertNotIn(b"Requested by Sam",week)
            self.assertIn(b"No songs",client.get('/history?period=today').data)
        page = client.get('/history').data
        self.assertIn(b"Requested by Sam",page)
        self.assertIn(b'Song &lt;one&gt;',page)
        self.assertEqual(client.get('/history?period=invalid').status_code,400)
        body = dict(track_id=self.track, device_id="id")
        self.assertEqual(client.post('/api/queue',json=body).status_code,204)
        self.assertEqual(self.store.queue()[0]["added_by"],"Sam")
        self.store.delete_track(self.track)
        page = client.get('/history').data
        self.assertIn(b"Removed",page)
        self.assertNotIn(b"data-track=",page)
        self.assertEqual(client.post('/api/queue',json=body).status_code,400)

    def test_dj_weights_and_exclusions(self):
        ids = [self.track] + [self.store.add_track(name, name, name+".mp3") for name in "BCDEF"]
        for index in [0,1,3,4,5]:
            self.play(str(index), ids[index], dj=index!=0)
        for title in ("Morning","Evening"):
            self.store.create_playlist(title, [self.track], "id")
        with patch('gomusic.core.storage.history.random.choices', side_effect=lambda items, **kw:items[:1]) as choose:
            self.store.dj_pick()
            call = choose.call_args
            scores = {r["track_id"]:w for (_,r),w in zip(call.args[0],call.kwargs["weights"])}
            self.assertEqual(scores, {ids[0]:90, ids[1]:20, ids[2]:35})
            with self.store.connect() as db:
                db.execute("UPDATE play_history SET played_at=datetime('now','-8 days')")
            self.store.dj_pick()
            self.assertEqual(max(choose.call_args.kwargs["weights"]),75)

    def test_request_arriving_during_selection_wins(self):
        def choose(rows):
            self.store.enqueue(self.track, "id")
            return rows[0]["track_id"]

        with patch.object(self.store, "_choose_dj", side_effect=choose):
            self.assertIsNone(self.store.dj_pick())
        self.assertEqual(self.store.queue()[0]["track_id"], self.track)

    def test_dj_small_library_and_artist_fallback(self):
        self.play("one")
        self.assertEqual(self.store.dj_pick()["track_id"],self.track)
        second = self.store.add_track("Two","Artist","two.mp3")
        self.assertEqual(self.store.dj_pick()["track_id"],second)
        other = self.store.add_track("Other","Another artist","other.mp3")
        self.store.add_track("Three","ARTIST","three.mp3")
        self.play("two", other)
        self.play("three", second)
        self.assertEqual(self.store.dj_pick()["track_id"],other)

    def test_playlist_summary_and_shuffle(self):
        second = self.store.add_track("Two","B","two.mp3",60)
        saved = self.store.create_playlist("Mix", [self.track,second], "id")
        client = self.client()
        item = client.get('/api/playlists').json[0]
        self.assertEqual((item['created_by_name'],item['track_count'],item['total_duration']),('Sam',2,180))
        url = f"/api/playlists/{saved['id']}/queue"
        with patch('gomusic.core.storage.playlists.random.shuffle', side_effect=lambda songs:songs.reverse()):
            response = client.post(url, json={'device_id':'id','randomized':True})
        self.assertEqual([t['track_id'] for t in response.json['queue']],[second,self.track])
        self.assertIsNone(self.store.dj_pick())

    def test_history_loading_shell_and_rows(self):
        self.play("one")
        client = self.client()
        player = client.get('/').data
        self.assertIn(b'id="history-view" hidden', player)
        self.assertIn(b'history-placeholder', player)
        self.assertNotIn(b'Requested by Sam', player)
        rows = client.get('/history?period=all&rows=1').data
        self.assertIn(b'Requested by Sam', rows)
        self.assertIn(b'data-track=', rows)
        self.assertNotIn(b'<html', rows)
        self.assertNotIn(b'<script', rows)
        self.assertIn(b'id="history-filters"', client.get('/history').data)

def test_stats_group_plays_by_brunei_week(tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, _ = create_app(tmp_path, testing=True, port=5556)
    store = Store(tmp_path / "gomusic.db")
    with store.connect() as db:
        db.executemany("""INSERT INTO play_history(play_id,title,artist,from_dj,added_by,played_at)
            VALUES (?, 'Song <x>', 'Artist', ?, ?, ?)""", [
            ("one", 0, "A", "2026-12-13 15:59:59"),
            ("two", 0, "A", "2026-12-13 16:00:00"),
            ("three", 1, None, "2026-12-13 16:01:00"),
        ])
    stats = store.statistics("")
    assert dict(stats["totals"]) == {"plays": 3, "dj": 1, "requests": 2}
    assert [r["label"] for r in stats["charts"]["Weekly requests"]] == ["2026-12-14", "2026-12-07"]
    assert stats["charts"]["Active requesters"][0]["amount"] == 2
    assert store.statistics("2026-12-13 16:00:00")["totals"]["requests"] == 1
    page = app.test_client().get("/history?stats=1")
    assert page.status_code == 200 and "Song &lt;x&gt;" in page.text and "1 Auto DJ" in page.text
