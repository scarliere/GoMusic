import hashlib
from io import BytesIO
from unittest.mock import Mock, patch
from zipfile import ZipFile

import pytest
import requests
from Cryptodome.PublicKey import ECC
from Cryptodome.Signature import eddsa

from gomusic import __version__, update_worker as worker, updates
from gomusic.app import create_app
from gomusic.core.storage.store import Store


def test_update_history(tmp_path, monkeypatch):
    root = tmp_path / "room"
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "gomusic/updates.py"))
    for _ in range(2):
        app, _ = create_app(root, testing=True, host="127.0.0.1", port=5556)
    client = app.test_client()
    url = "/api/admin/updates/history"
    assert client.get(url).status_code == 401
    with client.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="test")
    rows = client.get(url).json
    assert len(rows) == 1 and rows[0]["version"] == __version__ and not rows[0]["tracked"]
    backup = tmp_path / ".gomusic-backup-test/room"
    old = tmp_path / ".gomusic-update-test/stage/previous"
    backup.mkdir(parents=True)
    old.mkdir(parents=True)
    (backup / "gomusic.db").touch()
    (old / "__init__.py").touch()
    with Store(root / "gomusic.db").connect() as db:
        db.execute("UPDATE update_history SET backup=?,previous=?", (backup.parent.name, old.parents[1].name))
    assert client.get(url).json[0]["rollback"]
    (old / "__init__.py").unlink()
    assert not client.get(url).json[0]["rollback"]


def test_release_checks(tmp_path):
    app, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    host = app.test_client()
    url = "/api/admin/updates"
    assert host.get("/api/version").json["version"] == __version__
    assert host.get(url).status_code == 401
    with host.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="test")
    headers = {"X-GoMusic-CSRF": "test"}
    assert host.get(url, environ_base={"REMOTE_ADDR": "192.168.0.5"}).status_code == 403
    assert host.get(url).json["channel"] == "stable"
    assert host.get(url).json["progress"] is None
    assert host.post(url, json={}).status_code == 403
    assert host.post(url, json={"channel": "dev"}, headers=headers).status_code == 400
    with patch("gomusic.updates.requests.get") as get:
        get.return_value.json.return_value = [
            {"tag_name": "v7.0.0", "draft": True}, {"tag_name": "v9.0.0/invalid"},
            {"tag_name": "v2.0.0-beta.10", "prerelease": True}, {"tag_name": "v2.0.0-beta.2"},
            {"tag_name": "v1.0.0", "html_url": "https://example.org/"}]
        stable = host.post(url, json={"channel": "stable"}, headers=headers).json
        assert stable["release"]["url"] == updates.RELEASES + "/tag/v1.0.0"
        beta = host.post(url, json={"channel": "beta"}, headers=headers).json
        assert beta["release"]["version"] == "2.0.0-beta.10"
        assert not beta["enabled"]
        assert host.post(url+"/install", json={}).status_code == 403
        assert host.post(url+"/install", headers=headers, json={"interrupt": True}).status_code == 409
        get.side_effect = requests.Timeout()
        assert host.post(url, json={"channel": "beta"}, headers=headers).json["error"]
        assert host.get(url).json["channel"] == "beta"
    assert updates.version_key("2.0.0") > updates.version_key("2.0.0-beta.10")


def test_install_progress_during_request_and_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "site-packages/gomusic/updates.py"))
    monkeypatch.setattr(updates.sys, "base_prefix", "fixture")
    app, _ = create_app(tmp_path, testing=True, host="127.0.0.1", port=5556)
    app.config["ALLOW_RESTART"] = True
    host, observer = app.test_client(), app.test_client()
    for client in (host, observer):
        with client.session_transaction() as session:
            session.update(admin_authenticated=True, admin_csrf="test")
    headers = {"X-GoMusic-CSRF": "test"}
    url = "/api/admin/updates"
    with patch.object(updates, "latest", return_value=dict(version="9.0.0", compatible=True)):
        assert host.post(url, headers=headers, json={"channel":"stable"}).json["enabled"]
    snapshots = []

    def stage(*args, progress, **kwargs):
        progress("Downloading update", 32, 64)
        snapshots.append(observer.get(url).json["progress"])
        raise ValueError("bad signature")

    with patch.object(updates, "stage_update", stage):
        result = host.post(url+"/install", headers=headers, json={"version":"9.0.0", "interrupt":True})
    assert result.status_code == 502
    assert snapshots == [dict(stage="Downloading update", received=32, total=64)]
    assert observer.get(url).json["progress"] is None


@pytest.mark.parametrize("portable", [True, False])
def test_verify_and_stage(tmp_path, monkeypatch, portable):
    package = tmp_path / "gomusic"
    room = tmp_path / "room"
    key = ECC.generate(curve="Ed25519")
    monkeypatch.setattr(worker, "PUBLIC_KEY", key.public_key().export_key(format="PEM").encode())
    name = worker.archive_name("1.0.0", portable)
    app = "gomusic/__init__.py"
    if portable:
        package = tmp_path / "Runtime"
        package.mkdir()
        app = "GoMusic/Runtime/Lib/site-packages/" + app
    blob = BytesIO()
    with ZipFile(blob, "w") as z:
        if portable:
            for file in (*worker.PORTABLE_FILES[1:], "Runtime/python.exe", "Runtime/portable.py"):
                z.writestr("GoMusic/" + file, "fixture")
        z.writestr(app, '__version__ = "1.0.0"')
        z.writestr(app.replace("__init__.py", "fixture.bin"), bytes(70000))
    checksum = f"{hashlib.sha256(blob.getvalue()).hexdigest()}  {name}\n".encode()
    sig = eddsa.new(key, "rfc8032").sign(checksum)
    files = {name: blob.getvalue(), name+".sha256": checksum, name+".sig": sig}

    def download(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        data = files[url.split("/")[-1]]
        response.raw = BytesIO(data)
        if portable:
            response.headers["Content-Length"] = str(len(data))
        return response

    monkeypatch.setattr(requests, "get", download)
    events = []
    path = worker.stage_update(updates.RELEASES, "1.0.0", package, room, portable=portable,
                               progress=lambda *event: events.append(event))
    total = len(files[name]) if portable else 0
    assert events[:3] == [("Downloading update", received, total) for received in (0, 65536, len(files[name]))]
    assert events[3:] == [("Verifying update",), ("Extracting update",), ("Preparing restart",)]
    assert (path.parent / "candidate" / app.split("/", 1)[1]).exists()
    files[name+".sig"] = bytes(64)
    with pytest.raises(ValueError):
        worker.stage_update(updates.RELEASES, "1.0.0", package, room, portable=portable)
    files[name] += b"!"
    with pytest.raises(ValueError, match="Checksum"):
        worker.stage_update(updates.RELEASES, "1.0.0", package, room, portable=portable)


@pytest.mark.parametrize("fail", [True, False])
def test_room_rollback(tmp_path, monkeypatch, fail):
    work, package, room = [tmp_path / name for name in ("work", "gomusic", "room")]
    for folder in (work / "candidate", package, room):
        folder.mkdir(parents=True)
    (package / "old").touch()
    (room / ".admin").write_text("fixture")
    store = Store(room / "gomusic.db")
    store.save_setting("test", "before")

    def start(*args):
        store.save_setting("test", "migrated")
        if fail:
            raise RuntimeError("startup")
        return "new"

    monkeypatch.setattr(worker, "launch", start)
    monkeypatch.setattr(worker.subprocess, "Popen", Mock(return_value="previous"))
    result = worker.install(work, package, room, ["test"], 5556, "1.0.0")
    assert result == ("previous" if fail else "new")
    assert (package / "old").exists() == fail
    assert (room / ".admin").read_text() == "fixture"
    assert store.setting("test") == ("before" if fail else "migrated")
    with store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM update_history").fetchone()[0] == int(not fail)


@pytest.mark.parametrize("failure", ["locked", "startup", None])
def test_portable_swap(tmp_path, monkeypatch, failure):
    work = tmp_path / "stage"
    candidate = work / "candidate"
    candidate.mkdir(parents=True)
    room = tmp_path / "Data"
    room.mkdir()
    (room / "music").write_text("original")
    for base, value in [(tmp_path, "old"), (candidate, "new")]:
        (base / "Runtime").mkdir()
        (base / "Runtime/python.exe").write_text(value)
        for name in worker.PORTABLE_FILES[1:]:
            (base / name).write_text(value)
    if failure == "locked":
        rename = type(tmp_path).rename

        def locked(path, destination):
            if path == tmp_path / "Start GoMusic LAN.cmd":
                raise PermissionError()
            return rename(path, destination)

        monkeypatch.setattr(type(tmp_path), "rename", locked)

    def launch(*args):
        if failure == "startup":
            (room / "music").write_text("changed")
            raise RuntimeError()
        return "new"

    monkeypatch.setattr(worker, "launch", launch)
    monkeypatch.setattr(worker.subprocess, "Popen", Mock(return_value="old"))
    expected = "old" if failure else "new"
    assert worker.install(work, tmp_path / "Runtime", room, ["test"], 5556, "1.0.0",
                          portable=True) == expected
    assert (room / "music").read_text() == "original"
    for name in ("Runtime/python.exe", *worker.PORTABLE_FILES[1:]):
        assert (tmp_path / name).read_text() == expected


@pytest.mark.skipif(updates.os.name != "nt", reason="Windows portable layout")
@pytest.mark.parametrize("mode", ["portable", "installed", "local"])
def test_portable_offer(tmp_path, monkeypatch, mode):
    runtime = tmp_path / "Runtime"
    runtime.mkdir()
    (runtime / "portable.py").touch()
    room = tmp_path / ("Local" if mode == "local" else "Data")
    monkeypatch.setattr(updates.sys, "executable", str(runtime / "python.exe"))
    monkeypatch.setattr(updates.sys, "orig_argv", ["--installed"] if mode == "installed" else [])
    monkeypatch.setattr(updates, "__file__", str(runtime / "Lib/site-packages/gomusic/updates.py"))
    monkeypatch.setattr(updates, "PUBLIC_KEY", b"fixture")
    app, _ = create_app(room, testing=True, host="127.0.0.1", port=5556)
    app.config["ALLOW_RESTART"] = True
    host = app.test_client()
    with host.session_transaction() as session:
        session.update(admin_authenticated=True, admin_csrf="test")
    name = "GoMusic-9.0.0-Windows-x64-Portable.zip"
    assets = [{"name": name + suffix} for suffix in ("", ".sha256", ".sig")]
    with patch("gomusic.updates.requests.get") as get:
        get.return_value.json.return_value = [{"tag_name": "v9.0.0", "assets": assets}]
        for signed in (True, False):
            result = host.post("/api/admin/updates", json={"channel": "stable"},
                               headers={"X-GoMusic-CSRF": "test"}).json
            assert result["portable"] == (mode == "portable")
            assert result["enabled"] == (signed and mode == "portable")
            assets.pop()
