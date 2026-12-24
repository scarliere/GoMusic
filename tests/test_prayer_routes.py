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
