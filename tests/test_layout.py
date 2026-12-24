from unittest.mock import Mock, patch

import pytest
from gomusic import launcher

from gomusic.app import create_app
from gomusic.core.storage.store import Store
from gomusic.launcher import deno_installer_command, installer_command
from gomusic.store import Store as LegacyStore


def test_platform_installers():
    available = {"winget", "brew", "apt-get"}.__contains__
    assert installer_command("Windows", available)[3] == "Gyan.FFmpeg"
    assert deno_installer_command("Windows", available)[3] == "DenoLand.Deno"
    assert installer_command("Darwin", available) == ["brew", "install", "ffmpeg"]
    assert installer_command("Linux", available)[-4:] == ["apt-get", "install", "-y", "ffmpeg"]
    assert deno_installer_command("Linux", available) == ["brew", "install", "deno"]
    assert installer_command("unknown", available) is None


@pytest.mark.parametrize("ensure,check,installer", [
    (launcher.ensure_ffmpeg, "ffmpeg_available", "installer_command"),
    (launcher.ensure_javascript_runtime, "javascript_runtime_available", "deno_installer_command"),
])
def test_launcher_dependencies(ensure, check, installer):
    run = Mock()
    with patch.object(launcher, check, side_effect=[True, False, True, False, False, False]), patch.object(
        launcher, installer, side_effect=[["install"], ["install"], None]
    ), patch.object(launcher, "refresh_path") as refresh:
        ensure(run)
        run.assert_not_called()
        ensure(run)
        run.assert_called_once_with(["install"], check=True)
        refresh.assert_called_once()
        with pytest.raises(RuntimeError, match="PATH"):
            ensure(run)
        with pytest.raises(RuntimeError, match="Install"):
            ensure(run)


def test_player_assets(tmp_path):
    assert Store is LegacyStore
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}):
        app, _ = create_app(tmp_path, testing=True)
    client = app.test_client()
    assert b'<audio id="audio"' in client.get("/").data
    html = client.get("/").data
    assert b'id="open-display"' in html and html.count(b"<audio ") == 1
    for path in ("/static/app.js", "/static/app.css", "/static/player-state.js",
                 "/static/display.js", "/static/display.css", "/static/library.js",
                 "/static/queue.js", "/static/auto-dj.js", "/static/devices.js"):
        assert client.get(path).status_code == 200
