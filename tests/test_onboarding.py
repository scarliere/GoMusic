import re
from unittest.mock import patch

import pytest
from werkzeug.security import check_password_hash

from gomusic import launcher, platforms
from gomusic.app import create_app
from gomusic.core.storage.store import Store


@pytest.mark.parametrize("legacy", [False, True])
def test_first_run_local_only_and_persistent(tmp_path, legacy):
    if legacy:
        Store(tmp_path / "gomusic.db").save_setting("room.name", "Legacy")

    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1", "192.168.1.9"}):
        app, _ = create_app(tmp_path, testing=True, port=5556)
        host = app.test_client()
        guest = app.test_client()
        guest.environ_base["REMOTE_ADDR"] = "192.168.1.80"
        page = host.get("/").text
        assert "192.168.1.9:5556" in page and str(tmp_path) in page
        assert "new-admin" not in guest.get("/").text and str(tmp_path) not in guest.get("/").text
        token = re.search('id="new-admin"[^>]*data-token="([^"]+)"', page)[1]
        headers = {"X-GoMusic-Setup": token}
        body = {"password": "temporary-test-only"}
        url = "/api/host/admin-setup"
        assert guest.post(url, json=body, headers=headers).status_code == 403
        assert host.post(url, json=body).status_code == 403
        assert host.post(url, json=body, headers=headers, base_url="http://foreign.invalid").status_code == 403
        assert host.post(url, json={"password": "short"}, headers=headers).status_code == 400
        assert host.post(url, json=body, headers=headers).status_code == 204
        assert host.post(url, json=body, headers=headers).status_code == 403
        assert check_password_hash(Store(tmp_path / "gomusic.db").setting("admin.password"), body["password"])
        restored, _ = create_app(tmp_path, testing=True, port=5556)
        client = restored.test_client()
        assert "new-admin" not in client.get("/").text
        assert client.post("/api/admin/session", json=body).status_code == 200


@pytest.mark.parametrize("version,ok", [("deno 2.2.9", False), ("deno 2.3.0", True),
                                        ("deno 2.10.1", True), ("unknown", False), (None, False)])
def test_deno_minimum(version, ok):
    with patch.object(platforms, "deno_path", return_value="deno"), patch.object(
        platforms, "tool_version", return_value=version
    ):
        assert platforms.javascript_runtime_available() is ok


def test_missing_tools_allow_startup():
    with patch("sys.argv", ["gomusic"]), patch("sys.stdin.isatty", return_value=False), patch(
        "gomusic.launcher.ffmpeg_available", return_value=False
    ), patch("gomusic.launcher.javascript_runtime_available", return_value=False), patch(
        "gomusic.launcher.tool_version", return_value=None
    ), patch("gomusic.launcher.installer_command", return_value=["install"]), patch(
        "gomusic.launcher.deno_installer_command", return_value=None
    ), patch("gomusic.app.main") as start:
        launcher.main()
        start.assert_called_once()
