"""Admin session and device controls in an isolated room."""

from unittest.mock import patch

import pytest
from werkzeug.security import generate_password_hash

from gomusic.app import create_app
from gomusic.core.storage.store import Store


@pytest.fixture
def room(tmp_path):
    Store(tmp_path / "gomusic.db")
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}), patch(
        "gomusic.app.ADMIN_PASSWORD_HASH", generate_password_hash("test-room-only")
    ):
        yield create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)


def test_admin_session_and_host_visibility(room):
    app, _ = room
    host = app.test_client()
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.168.1.20"
    url = "/api/admin/session"
    assert guest.get("/api/host-capabilities").json == {"is_host": False, "admin_authenticated": False}
    assert guest.get("/admin").status_code == 403
    assert guest.get(url).status_code == 403
    assert guest.post(url, json={"password": "test-room-only"}).status_code == 403
    assert host.get("/admin").status_code == 200
    assert host.get(url).json == {"authenticated": False, "csrf": None}
    assert host.get("/api/admin/player").status_code == 401
    assert host.post(url, json={"password": "incorrect"}).status_code == 401
    login = host.post(url, json={"password": "test-room-only"})
    assert login.status_code == 200 and login.json["authenticated"]
    assert host.get(url).json == login.json
    assert host.get("/api/host-capabilities").json == {"is_host": True, "admin_authenticated": True}
    assert host.get("/api/admin/room").status_code == 200
    assert host.delete(url).status_code == 403
    assert host.delete(url, headers={"X-GoMusic-CSRF": login.json["csrf"]}).status_code == 204
    assert host.get("/api/admin/room").status_code == 401


def test_admin_bluetooth_target_requires_csrf_and_broadcasts(room):
    app, sockets = room
    host = app.test_client()
    with host.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="test-token")
    listener = sockets.test_client(app)
    target = "/api/admin/bluetooth/target"
    body = {"address": "test-address", "output_name": "Test speaker"}
    status = {"configured": True}
    manager = app.extensions["bluetooth_manager"]
    with patch.object(manager, "configure", return_value=status) as configure, patch.object(
        manager, "request_from_admin", return_value=(True, "Connecting")
    ), patch.object(manager, "status", return_value=status), patch.object(sockets, "start_background_task") as start:
        assert host.post(target, json=body).status_code == 403
        configure.assert_not_called()
        response = host.post(target, json=body, headers={"X-GoMusic-CSRF": "test-token"})
        assert response.status_code == 200
        assert response.json == {"status": status, "started": True, "message": "Connecting"}
        configure.assert_called_once_with("test-address", "Test speaker")
        start.assert_called_once_with(manager.reconnect)
    assert [(e["name"], e["args"]) for e in listener.get_received()] == [("bluetooth_status", [status])]
    listener.disconnect()
