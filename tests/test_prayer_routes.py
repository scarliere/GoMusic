"""Prayer settings and schedule refresh with a fixed clock and offline data."""

from datetime import datetime
from unittest.mock import patch

import pytest

from gomusic.app import create_app
from gomusic.core.playback.prayer import PRAYERS, TIMEZONE


@pytest.fixture
def room(tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, sockets = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    scheduler = app.extensions["prayer_scheduler"]
    scheduler.now = lambda: datetime(2026, 6, 1, 11, 30, tzinfo=TIMEZONE)
    listener = sockets.test_client(app)
    yield app.test_client(), listener, scheduler
    listener.disconnect()


def test_prayer_settings_validation_and_broadcast(room):
    client, listener, _ = room
    assert b'id="admin-link"' in client.get("/settings/prayer").data
    guest = client.get("/settings/prayer", environ_overrides={"REMOTE_ADDR": "192.168.1.20"})
    assert guest.status_code == 200 and b'id="admin-link"' not in guest.data
    url = "/api/prayer-settings"
    defaults = {"enabled": True, "district": "brunei-muara", "duration_minutes": 20}
    for invalid in ({"district": "unknown"}, {"duration_minutes": "bad"},
                    {"duration_minutes": 0}, {"duration_minutes": 121}):
        assert client.patch(url, json=invalid).status_code == 400
    assert client.get(url).json == defaults
    assert listener.get_received() == []
    settings = {"enabled": False, "district": "tutong", "duration_minutes": 120}
    assert client.patch(url, json=settings).json == settings
    assert client.get(url).json == settings
    event, = listener.get_received()
    assert event["name"] == "prayer_status"
    assert event["args"] == [client.get("/api/prayer-status").json]


def test_refresh_applies_district_offset_and_keeps_cache_on_failure(room):
    client, listener, scheduler = room
    client.patch("/api/prayer-settings", json={"district": "belait"})
    listener.get_received()
    times = ("05:00", "12:00", "15:30", "18:00", "19:30")
    scheduler.fetcher = lambda year: [
        {"date": f"{year}-06-01", "prayer": prayer, "time": time}
        for prayer, time in zip(PRAYERS, times)
    ]
    url = "/api/prayer-schedule/refresh"
    response = client.post(url)
    status = client.get("/api/prayer-status").json
    assert response.status_code == 200 and response.json == {"rows": 5, "status": status}
    assert status["next"]["time"] == "12:03"
    event, = listener.get_received()
    assert event["name"] == "prayer_status" and event["args"] == [status]
    with patch.object(scheduler, "fetcher", side_effect=OSError("offline")):
        failed = client.post(url)
    assert failed.status_code == 502 and failed.json == {"error": "offline"}
    assert client.get("/api/prayer-status").json == {**status, "source_error": "offline"}
    assert listener.get_received() == []


def test_room_switch_blocks_lookup_and_preserves_preferences(room, tmp_path):
    client, listener, scheduler = room
    path = "/api/admin/room"
    payload = {"name": "Music", "prayer_active": False}
    headers = {"X-GoMusic-CSRF": "test"}
    assert client.post(path, json=payload).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="test")
    assert client.get(path).json["prayer_active"] is True
    assert client.post(path, json=payload).status_code == 403
    assert client.post(path, json=dict(payload, prayer_active="false"), headers=headers).status_code == 400
    prefs = {"enabled": False, "district": "belait", "duration_minutes": 12}
    scheduler.store.save_prayer_settings(prefs)
    assert client.post(path, json=payload, headers=headers).json["prayer_active"] is False
    assert any(e["name"] == "prayer_status" and not e["args"][0]["active"] for e in listener.get_received())
    with patch.object(scheduler, "fetcher") as fetch, patch.object(scheduler.store, "prayer_times") as cached:
        assert client.get("/settings/prayer").location == "/"
        assert b'href="/settings/prayer" hidden' in client.get("/").data
        assert client.post("/api/prayer-schedule/refresh").status_code == 409
        assert client.patch("/api/prayer-settings", json={"enabled": True}).status_code == 409
        assert client.get("/api/prayer-status").json["next"] is None
        assert scheduler.refresh() == 0
        with patch.object(scheduler._stop, "wait", side_effect=[False, True]):
            scheduler.run()
        scheduler.tick()
        fetch.assert_not_called()
        cached.assert_not_called()
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        restored, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    assert not restored.extensions["prayer_scheduler"].active
    assert client.post(path, json=dict(payload, prayer_active=True), headers=headers).json["prayer_active"]
    assert client.get("/api/prayer-settings").json == prefs
    assert client.get("/settings/prayer").status_code == 200
    assert b'href="/settings/prayer" hidden' not in client.get("/").data


@pytest.mark.parametrize("paused", [True, False])
def test_turning_off_during_pause_preserves_playback(room, paused):
    _, _, scheduler = room
    player = scheduler.room
    track = scheduler.store.add_track("Song", "Artist", "track.mp3", 180)
    player.join("a", "1", "Test")
    assert player.renew("a")
    assert player.accept_state("a", {"track": scheduler.store.track(track), "time": 5, "paused": paused})
    scheduler.store.replace_prayer_times([{"date": "2026-06-01", "prayer": "Zohor", "time": "11:30"}])
    scheduler.tick()
    assert player.prayer_locked
    scheduler.set_active(False)
    assert not player.prayer_locked and player.player_state["paused"] is paused
    assert scheduler.store.setting("prayer.active_lock") == "null"
    scheduler.set_active(True)
    scheduler.tick()
    assert not player.prayer_locked


def test_discard_refresh_after_switch_off(room):
    _, _, scheduler = room

    def fetch(year):
        scheduler.set_active(False)
        return [{"date": "2026-06-01", "prayer": prayer, "time": "12:00"} for prayer in PRAYERS]

    scheduler.fetcher = fetch
    assert scheduler.refresh() == 0
    assert scheduler.store.prayer_times() == []
