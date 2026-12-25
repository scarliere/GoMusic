from unittest.mock import patch

from werkzeug.security import check_password_hash

from scripts.windows.portable import admin_hash


def test_portable_credential_moves_with_drive(tmp_path):
    data = tmp_path / "USB drive"
    data.mkdir()
    with patch("scripts.windows.portable.getpass", side_effect=[
        "short", "test-one", "mismatch", "test-two", "test-two"
    ]) as prompt:
        digest = admin_hash(data)
        assert check_password_hash(digest, "test-two")
        assert "test-two" not in (data / ".admin").read_text()
        moved = data.rename(tmp_path / "New drive")
        assert admin_hash(moved) == digest
        assert prompt.call_count == 5


def test_write_protection_requires_explicit_local_choice(tmp_path, monkeypatch):
    import pytest
    from scripts.windows.portable import select_storage

    usb = tmp_path / "USB" / "Data"
    local = tmp_path / "PC" / "GoMusicPortable" / "Data"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "PC"))
    assert select_storage(usb) == usb
    assert not list(usb.iterdir())
    blocked = OSError("Write protected")
    blocked.winerror = 19
    with patch("scripts.windows.portable.check_storage", side_effect=[blocked, blocked, None]) as check:
        with patch("builtins.input", side_effect=["", "LOCAL"]):
            with pytest.raises(SystemExit):
                select_storage(usb)
            assert check.call_count == 1
            assert select_storage(usb) == local
            check.assert_called_with(local)


def test_browser_uses_neutral_directory(tmp_path, monkeypatch):
    import os
    from scripts.windows import portable

    runtime = tmp_path / "Portable copy" / "Runtime"
    runtime.mkdir(parents=True)
    neutral = tmp_path / "Windows"
    neutral.mkdir()
    monkeypatch.chdir(runtime)
    monkeypatch.setenv("SystemRoot", str(neutral))
    monkeypatch.setattr(portable.sys, "executable", str(runtime / "python.exe"))
    with patch.dict(os.environ), patch.object(portable, "admin_hash", return_value="fixture"), \
            patch("gomusic.app.ADMIN_PASSWORD_HASH", None), patch("gomusic.app.main"), \
            patch.object(portable.socket, "create_connection"), patch.object(os, "startfile", create=True) as start:
        portable.main()
        assert os.getcwd() == str(neutral)
        assert os.environ["GOMUSIC_DATA"] == str(runtime.parent / "Data")
        portable.open_player(5556)
        start.assert_called_once_with("http://localhost:5556/", cwd=str(neutral))


def test_installed_room_is_separate_from_program(tmp_path, monkeypatch):
    import os
    from scripts.windows import portable

    runtime = tmp_path / "Programs" / "GoMusic" / "Runtime"
    runtime.mkdir(parents=True)
    monkeypatch.chdir(runtime)
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(portable.sys, "executable", str(runtime / "python.exe"))
    monkeypatch.setattr(portable.sys, "argv", ["portable.py", "--installed", "--port", "5556"])
    with patch.dict(os.environ), patch("gomusic.app.main"), patch.object(portable, "admin_hash") as prompt:
        portable.main()
        room = tmp_path / "GoMusic" / "Data"
        assert room.is_dir() and os.environ["GOMUSIC_DATA"] == str(room)
        assert portable.sys.argv == ["portable.py", "--port", "5556"]
        assert not (runtime.parent / "Data").exists()
        prompt.assert_not_called()
