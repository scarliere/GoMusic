import re
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from gomusic.app import create_app
from gomusic.core.storage.store import Store
from gomusic.platforms.linux import audio as linux
from gomusic.platforms.macos.bluetooth import BluetoothManager
from gomusic.platforms.windows import audio as windows


def test_windows_render_endpoints_only(monkeypatch):
    constants = SimpleNamespace(
        DEVICE_STATE=SimpleNamespace(ACTIVE=SimpleNamespace(value=1), UNPLUGGED=SimpleNamespace(value=8)),
        EDataFlow=SimpleNamespace(eRender=SimpleNamespace(value=0)),
        ERole=SimpleNamespace(eConsole=0, eMultimedia=1),
    )
    audio = Mock()
    audio.GetAllDevices.return_value = [
        SimpleNamespace(id="usb", FriendlyName="Studio", state=constants.DEVICE_STATE.ACTIVE),
        SimpleNamespace(id="bt", FriendlyName="Travel", state=constants.DEVICE_STATE.UNPLUGGED),
    ]
    audio.GetSpeakers.return_value.id = "usb"
    com = Mock()
    monkeypatch.setitem(sys.modules, "comtypes", com)
    monkeypatch.setitem(sys.modules, "pycaw.constants", constants)
    monkeypatch.setitem(sys.modules, "pycaw.utils", SimpleNamespace(AudioUtilities=audio))
    devices, current = windows.outputs("usb")
    audio.GetAllDevices.assert_called_once_with(data_flow=0, device_state=9)
    assert current == "usb" and not devices[1]["available"]
    for value in ("bt", "missing"):
        with pytest.raises(ValueError):
            windows.outputs(value)
    audio.SetDefaultDevice.assert_called_once_with("usb", roles=[0, 1])
    assert com.CoInitialize.call_count == com.CoUninitialize.call_count == 3


def test_linux_output_validation():
    sinks = '[{"name":"usb","description":"USB Speakers"}]'
    with patch.object(linux, "_pactl", side_effect=[sinks, "", "usb", sinks]) as run:
        devices, current = linux.outputs("usb")
        assert current == "usb" and devices[0]["name"] == "USB Speakers"
        run.assert_any_call("set-default-sink", "usb")
        with pytest.raises(ValueError):
            linux.outputs("unknown")
        assert run.call_count == 4


def test_mac_output_validation():
    run = Mock()
    run.return_value = SimpleNamespace(returncode=0, stdout="Desk")
    manager = BluetoothManager(Mock(), Mock(), Mock(), system="Darwin", which=lambda name:name, run=run)
    assert manager.system_outputs("Desk")[1] == "Desk"
    assert run.call_args_list[1].args[0] == ["SwitchAudioSource", "-s", "Desk", "-t", "output"]
    with pytest.raises(ValueError):
        manager.system_outputs("unknown")
    assert run.call_count == 4


def test_host_setup_and_admin(tmp_path):
    path = "/api/host/audio"
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}), \
            patch("gomusic.host_audio.platform.system", return_value="Linux"), \
            patch.object(linux, "outputs") as outputs:
        outputs.return_value = ([dict(id="usb", name="Desk", available=True)], "usb")
        app, _ = create_app(tmp_path, testing=True)
        client = app.test_client()
        guest = app.test_client()
        guest.environ_base["REMOTE_ADDR"] = "192.168.1.8"
        token = re.search('data-setup="([^"]+)"', client.get("/").text)[1]
        headers = {"X-GoMusic-Setup": token}
        assert "host-output" not in guest.get("/").text
        assert guest.get(path, headers=headers).status_code == 403
        assert guest.post(path, headers=headers, json={"id":"usb"}).status_code == 403
        assert client.post(path, json={"id":"usb"}).status_code == 401
        assert client.post(path, headers=headers, json={"id":[]}).status_code == 400
        outputs.assert_not_called()
        assert client.get(path, headers=headers).json["saved"] is None
        assert client.post(path, headers=headers, json={"id":"usb"}).json["saved"]["id"] == "usb"
        with patch("gomusic.app.resolve_mac", return_value=None):
            assert client.post("/api/devices", json={"name":"Host"}).status_code == 200
        assert client.get(path, headers=headers).status_code == 401
        restored, _ = create_app(tmp_path, testing=True)
        client = restored.test_client()
        assert 'id="host-output"' not in client.get("/").text
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf="token")
        assert client.get(path).json["saved"]["name"] == "Desk"
        assert client.post(path, json={"id":"usb"}).status_code == 403
        headers = {"X-GoMusic-CSRF":"token"}
        assert client.post(path, headers=headers, json={"id":"changed"}).status_code == 409
        outputs.side_effect = FileNotFoundError()
        assert client.get(path).status_code == 503
        outputs.side_effect = None
        assert client.get(path).json["saved"]["name"] == "Desk"


def test_existing_room_skips_setup(tmp_path):
    Store(tmp_path / "gomusic.db")
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, _ = create_app(tmp_path, testing=True)
    assert 'id="host-output"' not in app.test_client().get("/").text
