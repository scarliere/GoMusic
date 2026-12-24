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
