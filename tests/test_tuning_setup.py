"""Local-only installer and authorization checks with synthetic package files."""
import hashlib
import threading
import time
from unittest.mock import Mock, patch

import pytest
import requests

from gomusic.app import create_app
from gomusic.core.library import tuning_setup as setup


@pytest.fixture
def home(tmp_path, monkeypatch):
    root = tmp_path / "tuning"
    monkeypatch.setenv("GOMUSIC_TUNING_HOME", str(root))
    monkeypatch.setattr(setup, "ffmpeg_paths", lambda home: [home / "ffmpeg"])
    monkeypatch.setattr(setup, "decodes", lambda path: path.is_file())
    monkeypatch.setattr(setup, "MODEL", {name: hashlib.sha256(name.encode()).hexdigest()
                                         for name in ("config.json", "model.bin")})
    monkeypatch.setattr(setup, "probe", lambda exe, model: 0 if not exe.exists() else 2 if model == "-" else 3)
    monkeypatch.setattr(setup, "download", Mock(side_effect=AssertionError("Unexpected download")))
    return root


def finish(job, install=False):
    status = job.status(install)
    for _ in range(500):
        if not status["busy"]:
            return status
        time.sleep(.01)
        status = job.status()
    pytest.fail("Setup timed out")


def manual(home):
    python = setup.interpreter(home)
    python.parent.mkdir(parents=True)
    python.touch()
    (home / "ffmpeg").touch()
    (home / "model").mkdir()
    for name in setup.MODEL:
        (home / "model" / name).write_bytes(name.encode())


def test_existing_and_partial_repair(home, monkeypatch):
    manual(home)
    job = setup.TuningSetup()
    assert finish(job)["ready"]
    assert finish(job, True)["ready"]
    setup.download.assert_not_called()
    model = home / "model/model.bin"
    model.write_bytes(b"corrupt")
    assert not finish(job)["ready"]
    monkeypatch.setattr(setup, "host", lambda: "Linux-arm64")
    setup.download.side_effect = requests.ConnectionError()
    assert finish(job, True)["error"]
    assert model.read_bytes() == b"corrupt"
    setup.download.side_effect = lambda url, path, digest: path.write_bytes(path.name.encode())
    assert finish(job, True)["ready"]
    assert [c.args[1] for c in setup.download.call_args_list] == [model, model]
    assert finish(setup.TuningSetup())["ready"]
    model.unlink()
    assert not finish(job)["ready"]


def test_single_install_and_host_detection(home, monkeypatch):
    home.mkdir()
    (home / "ffmpeg").touch()
    gate = threading.Event()
    started = threading.Event()

    def packages(root, progress):
        started.set()
        assert gate.wait(5)
        manual(root)

    monkeypatch.setattr(setup, "packages", Mock(side_effect=packages))
    setup.download.side_effect = lambda *args: None
    monkeypatch.setattr(setup, "platform", Mock(system=lambda: "Darwin", machine=lambda: "arm64"))
    job = setup.TuningSetup()
    assert finish(job)["platform"] == "macOS-arm64"
    assert job.status(True)["busy"]
    assert started.wait(3)
    assert job.status(True)["busy"]
    gate.set()
    assert finish(job)["ready"]
    setup.packages.assert_called_once()


def test_bad_digest_preserves_previous_file(tmp_path):
    target = tmp_path / "bad.bin"
    target.write_bytes(b"original")
    with patch.object(requests, "get") as get:
        get.return_value.__enter__.return_value.iter_content.return_value = [b"wrong"]
        with pytest.raises(ValueError, match="Checksum"):
            setup.download("https://example.invalid", target, "wrong")
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("system,machine,target", [
    ("Windows", "AMD64", "Windows-x86_64"),
    ("Darwin", "x86_64", "Darwin-x86_64"),
    ("Darwin", "arm64", "Darwin-arm64"),
    ("Linux", "x86_64", "Linux-x86_64"),
    ("Linux", "aarch64", "Linux-arm64"),
])
def test_package_selection(monkeypatch, system, machine, target):
    monkeypatch.setattr(setup, "platform", Mock(system=lambda: system, machine=lambda: machine))
    assert setup.host() == target
    assert all(len(value) == 64 for value in setup.WHEELS[target])


def test_no_space_or_unsupported_platform(home, monkeypatch):
    monkeypatch.setattr(setup, "host", lambda: "Windows-x86_64")
    monkeypatch.setattr(setup.shutil, "disk_usage", lambda _: Mock(free=10))
    status = finish(setup.TuningSetup(), True)
    assert status["error"] and "space" in status["message"]
    monkeypatch.setattr(setup, "host", lambda: "Linux-other")
    assert "manual" in finish(setup.TuningSetup(), True)["message"]
    setup.download.assert_not_called()


def test_admin_only_and_not_ready(home, tmp_path):
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, _ = create_app(tmp_path / "room", testing=True, host="127.0.0.1", port=5556)
    c = app.test_client()
    path = "/api/admin/lyrics/tuning"
    url = path + "/setup"
    headers = {"X-GoMusic-CSRF": "token"}
    assert c.post(url).status_code == 401
    with c.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="token")
    assert c.post(url).status_code == 403
    assert c.post(url, headers=headers, environ_overrides={"REMOTE_ADDR": "192.168.1.3"}).status_code == 403
    assert c.post(path, headers=headers, json={"provider": "stable-ts", "id": 1}).status_code == 409
    with patch.object(setup.TuningSetup, "status", return_value={"busy": True}) as check:
        assert c.post(url, headers=headers).status_code == 202
        check.assert_called_once_with(install=True)
    assert not home.exists()
