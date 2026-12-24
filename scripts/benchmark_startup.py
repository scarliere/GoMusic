"""Offline performance baseline. Run from an editable development install."""

import json
import platform
import sqlite3
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from mutagen.id3 import ID3, TIT2, TPE1

from gomusic.app import create_app
from gomusic.core.library.files import inspect_mp3, scan_library


def emit(**row):
    print(json.dumps(row), flush=True)


def generate(folder, count):
    folder.mkdir()
    for i in range(count):
        path = folder / f"{i:05}.mp3"
        path.write_bytes((bytes.fromhex("fffb9000") + bytes(413)) * 6)
        tags = ID3()
        tags.add(TIT2(encoding=3, text=f"Song {i:05}"))
        tags.add(TPE1(encoding=3, text=f"Artist {i % 100:02}"))
        tags.save(path, padding=lambda _: 0)
    title, artist, duration = inspect_mp3(path)
    assert title == f"Song {count-1:05}" and artist == f"Artist {(count-1) % 100:02}" and duration > 0


def startup(root, count, run):
    def measure(store, folder, *, full):
        nonlocal scan_time
        start = time.perf_counter()
        found = scan_library(store, folder, full=full)
        scan_time = time.perf_counter() - start
        assert found == count
        return found

    full_rescan = run in (1, 2)
    scan_time = 0
    with patch("gomusic.app.host_addresses", return_value={"127.0.0.1"}), patch("gomusic.app.scan_library", measure):
        start = time.perf_counter()
        create_app(root, testing=True, host="127.0.0.1", port=5556, full_rescan=full_rescan)
        elapsed = time.perf_counter() - start
    emit(tracks=count, run=run, full_rescan=full_rescan, startup_s=elapsed, scan_s=scan_time)


def main():
    emit(os=platform.platform(), python=platform.python_version(), sqlite=sqlite3.sqlite_version)
    for count in (1000, 10000, 50000):
        with tempfile.TemporaryDirectory(dir=".") as tmp:
            root = Path(tmp).resolve()
            generate(root / "music", count)
            emit(generated=count)
            for run in range(5):
                startup(root, count, run)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run benchmarks with Python assertions enabled.")
    main()
