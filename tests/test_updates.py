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


def test_verify_and_stage(tmp_path, monkeypatch):
    package = tmp_path / "gomusic"
    room = tmp_path / "room"
    key = ECC.generate(curve="Ed25519")
    monkeypatch.setattr(worker, "PUBLIC_KEY", key.public_key().export_key(format="PEM").encode())
    name = "GoMusic-1.0.0-app1.zip"
    blob = BytesIO()
    with ZipFile(blob, "w") as z:
        z.writestr("gomusic/__init__.py", '__version__ = "1.0.0"')
    checksum = f"{hashlib.sha256(blob.getvalue()).hexdigest()}  {name}\n".encode()
    sig = eddsa.new(key, "rfc8032").sign(checksum)
    files = {name: blob.getvalue(), name+".sha256": checksum, name+".sig": sig}

    def download(url, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response.raw = BytesIO(files[url.split("/")[-1]])
        return response

    monkeypatch.setattr(requests, "get", download)
    path = worker.stage_update(updates.RELEASES, "1.0.0", package, room)
    assert (path.parent / "candidate/__init__.py").exists()
    files[name+".sig"] = bytes(64)
    with pytest.raises(ValueError):
        worker.stage_update(updates.RELEASES, "1.0.0", package, room)
    files[name] += b"!"
    with pytest.raises(ValueError, match="Checksum"):
        worker.stage_update(updates.RELEASES, "1.0.0", package, room)


@pytest.mark.parametrize("fail", [True, False])
def test_room_rollback(tmp_path, monkeypatch, fail):
    work, package, room = [tmp_path / name for name in ("work", "gomusic", "room")]
    for folder in (work / "candidate", package, room):
        folder.mkdir(parents=True)
    (package / "old").touch()
    (room / ".admin").write_text("fixture")
    (room / "gomusic.db").write_text("before")

    def start(*args):
        (room / "gomusic.db").write_text("migrated")
        if fail:
            raise RuntimeError("startup")
        return "new"

    monkeypatch.setattr(worker, "launch", start)
    monkeypatch.setattr(worker.subprocess, "Popen", Mock(return_value="previous"))
    result = worker.install(work, package, room, ["test"], 5556, "1.0.0")
    assert result == ("previous" if fail else "new")
    assert (package / "old").exists() == fail
    assert (room / ".admin").read_text() == "fixture"
    assert (room / "gomusic.db").read_text() == ("before" if fail else "migrated")
