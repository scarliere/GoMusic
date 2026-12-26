import base64
import errno
from unittest.mock import Mock, patch

import pytest
from filelock import FileLock

from gomusic.app import create_app, main
from gomusic.launcher import main as launch
from gomusic.core.network import available_port
from gomusic.room import invitations


def test_rescan_help_does_not_install_dependencies(capsys):
    with patch("gomusic.launcher.ensure_ffmpeg") as ffmpeg, patch(
        "gomusic.launcher.ensure_javascript_runtime"
    ) as javascript:
        with patch("sys.argv", ["gomusic", "--help"]), pytest.raises(SystemExit) as result:
            launch()
        assert result.value.code == 0
        assert "--full-rescan" in capsys.readouterr().out
        ffmpeg.assert_not_called()
        javascript.assert_not_called()
        with patch("sys.argv", ["gomusic", "--full-rescan"]), patch("gomusic.app.main"):
            launch()
        ffmpeg.assert_called_once()
        javascript.assert_called_once()


def make_room(path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1", "192.168.1.20"}):
        return create_app(path, testing=True, port=5556)


@pytest.mark.parametrize("remote,lan,expected", [
    ("127.0.0.1", "192.168.1.20", "192.168.1.20"),
    ("::1", "192.168.1.20", "192.168.1.20"),
    ("::ffff:127.0.0.1", "192.168.1.20", "192.168.1.20"),
    ("192.168.1.99", "192.168.1.20", "192.168.1.99"),
    ("127.0.0.1", "169.254.1.2", "127.0.0.1"),
    ("::1", "fd00::20", "fd00::20"),
])
def test_device_display_ip(tmp_path, remote, lan, expected):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1", "::1", lan}):
        app, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    with patch("gomusic.app.resolve_mac", return_value=None):
        response = app.test_client().post("/api/devices", json={"id": "device"},
                                          environ_overrides={"REMOTE_ADDR": remote})
    assert response.json == {"id": "device", "ip": remote, "display_ip": expected}


def test_room_gate_and_rotation(tmp_path):
    app, sockets = make_room(tmp_path)
    admin = app.test_client()
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.168.1.99"
    path = "/api/admin/room"
    assert guest.get(path).status_code == 403
    assert admin.get(path).status_code == 401
    with admin.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="token")
    headers = {"X-GoMusic-CSRF": "token"}
    def save(**changes):
        return admin.post(path, json={"name":"Finance", **changes}, headers=headers)
    assert admin.post(path, json={"name":"X"}).status_code == 403
    assert save(pin="abc").status_code == 400
    assert save(name="  ").status_code == 400
    before = sockets.test_client(app, flask_test_client=guest)
    assert before.is_connected()
    saved = save(pin="023456")
    assert saved.json == dict(name="Finance", protected=True, qr_enabled=False, prayer_active=True, urls=["http://192.168.1.20:5556/"])
    assert not before.is_connected()
    assert admin.get(path+"/qr/0").status_code == 404
    assert admin.get("/api/display/qr").status_code == 204
    assert save(qr_enabled="false").status_code == 400
    assert save(qr_enabled=True).json["protected"]
    assert admin.get(path+"/qr/0").data.startswith(b"\x89PNG")
    assert app.test_client().get("/api/display/qr").data == admin.get(path+"/qr/0").data
    assert admin.get(path+"/qr/1").status_code == 404
    assert guest.get("/").location == "/join"
    assert b"Finance" in guest.get("/join").data
    for url in ["/api/queue", "/media/file.mp3", path+"/qr/0"]:
        assert guest.get(url).status_code == 401
    assert guest.post("/api/devices", json={}).status_code == 401
    assert not sockets.test_client(app, flask_test_client=guest).is_connected()
    assert guest.post("/join", data={"pin":"9999"}).status_code == 401
    assert guest.post("/join", data={"pin":"023456"}).status_code == 303
    assert guest.get("/api/display/qr").status_code == 403
    html = guest.get("/").data
    assert b'id="open-display" type="button" aria-haspopup="dialog" hidden' in html
    assert b'id="display-invite" hidden' in html
    assert b'id="display-qr" alt="Scan to join this room">' in html
    assert guest.get("/api/queue").status_code == 200
    assert guest.get(path).status_code == 403
    live = sockets.test_client(app, flask_test_client=guest)
    assert live.is_connected()
    live.emit("join_player", {"name": "TV", "device_id": "tv"}, callback=True)
    def invite():
        return live.emit("display_qr", callback=True)
    assert invite() is False
    player = "/api/admin/player"
    sid = admin.get(player).json["devices"][0]["sid"]
    assert admin.post(player, headers=headers, json={"sid": sid}).status_code == 200
    assert invite() == "data:image/png;base64," + base64.b64encode(admin.get(path+"/qr/0").data).decode()
    assert guest.get("/api/display/qr").status_code == 403
    assert save(qr_enabled=False).status_code == 200
    assert invite() is False
    assert save(qr_enabled=True).status_code == 200
    assert invite()
    other = sockets.test_client(app, flask_test_client=guest)
    other.emit("join_player", {"name": "Phone", "device_id": "phone"}, callback=True)
    target = next(d for d in admin.get(player).json["devices"] if d["name"] == "Phone")
    assert admin.post(player, headers=headers, json={"sid": target["sid"]}).status_code == 200
    assert invite() is False
    other.disconnect()
    assert invite() is False
    assert save(name="Accounts").json["protected"]
    assert live.is_connected()
    assert b"Accounts" in guest.get("/").data
    assert save(pin="123456").status_code == 200
    assert not live.is_connected()
    assert guest.get("/api/queue").status_code == 401
    for _ in range(5):
        assert guest.post("/join", data={"pin":"9999"}).status_code == 401
    assert guest.post("/join", data={"pin":"123456"}).status_code == 429
    restored, _ = make_room(tmp_path)
    assert restored.jinja_env.globals["room_name"] == "Finance"
    assert restored.test_client().get("/", environ_overrides={"REMOTE_ADDR":"192.168.1.99"}).location == "/join"
    with restored.test_client() as host:
        with host.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf="token")
        assert host.get(path).json["qr_enabled"] is True
        assert host.post(path, json={"name":"Finance","qr_enabled":False}, headers=headers).json["protected"]
        assert host.get("/api/display/qr").status_code == 204
        assert host.get(path+"/qr/0").status_code == 404
    assert save(pin="").json["protected"] is False
    assert guest.get("/api/display/qr").status_code == 403
    html = guest.get("/").data
    assert b'id="open-display" type="button" aria-haspopup="dialog" hidden' in html
    assert b'id="display-invite" hidden' in html
    assert b'id="display-qr" alt="Scan to join this room">' in html
    assert guest.get("/api/queue").status_code == 200


def test_ports_and_addresses(tmp_path):
    assert invitations("127.0.0.1", 5556, {"192.168.1.10"}) == []
    assert invitations("0.0.0.0", 5556, {"::1","127.0.0.1","192.168.1.10","8.8.8.8"}) == ["http://192.168.1.10:5556/"]
    with patch("gomusic.core.network.socket.socket") as factory:
        probe = factory.return_value.__enter__.return_value
        probe.bind.side_effect = [OSError(errno.EADDRINUSE, "busy"), None]
        assert available_port("127.0.0.1", 5556) == 5557
        probe.bind.side_effect = OSError(errno.EACCES, "denied")
        with pytest.raises(PermissionError):
            available_port("127.0.0.1", 5556)
    with FileLock(tmp_path / ".server.lock"), patch("sys.argv", ["gomusic", "--data-dir", str(tmp_path)]):
        with pytest.raises(SystemExit) as error:
            main()
        assert error.value.code == 2
    assert not (tmp_path / "gomusic.db").exists()


def test_separate_rooms_and_port_fallback(tmp_path):
    args = ["gomusic", "--data-dir", str(tmp_path), "--host", "127.0.0.1", "--port", "5556"]
    with patch("gomusic.app.available_port", return_value=5557), patch("gomusic.app.create_app") as create:
        with patch("sys.argv", args), patch("sys.stdin.isatty", return_value=False):
            with pytest.raises(SystemExit):
                main()
        create.assert_not_called()
        app, sockets = Mock(config={"GUEST_URLS":[]}), Mock()
        create.return_value = app, sockets
        with patch("sys.argv", args+["--next-port", "--full-rescan"]):
            main()
        assert create.call_args.kwargs["full_rescan"] is True
        assert sockets.run.call_args.kwargs["port"] == 5557
    first, _ = make_room(tmp_path / "one")
    second, _ = make_room(tmp_path / "two")
    assert first.secret_key != second.secret_key
    assert first.config["SESSION_COOKIE_NAME"] == "gomusic_5556"


def test_no_implicit_bluetooth_target(tmp_path, monkeypatch):
    from gomusic.core.storage.store import Store
    from gomusic.platforms.macos.bluetooth import BluetoothManager

    monkeypatch.delenv("GOMUSIC_BLUETOOTH_SPEAKER_NAME", raising=False)
    store = Store(tmp_path / "gomusic.db")
    run = Mock()
    manager = BluetoothManager(store, Mock(), Mock(), system="Darwin", which=lambda name:name, run=run)
    manager.auto_configure_default()
    assert manager.target() is None
    store.save_setting("bluetooth.name", "Office")
    store.save_setting("bluetooth.address", "sample")
    manager.auto_configure_default()
    assert manager.target()["name"] == "Office"
    run.assert_not_called()
