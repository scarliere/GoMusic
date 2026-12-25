"""MP3 library ingestion."""

import logging
import os
import re
from pathlib import Path

from mutagen.easyid3 import EasyID3
from mutagen.mp3 import MP3

from gomusic.core.storage.store import Store
from gomusic.core.library.albums import album_tags

SOURCE_ID = re.compile(r"\[([\w-]{11})\]\.mp3$", re.IGNORECASE)


def safe_filename(name: str) -> str:
    stem = re.sub(r"[^\w .()-]", "", Path(name).stem, flags=re.UNICODE).strip() or "track"
    return f"{stem}.mp3"


def inspect_mp3(path: Path) -> tuple[str, str, float]:
    audio = MP3(path)
    try:
        tags = EasyID3(path)
    except OSError:
        raise
    except Exception:
        tags = {}
    title = str(tags.get("title", [path.stem])[0])
    artist = str(tags.get("artist", ["Unknown artist"])[0])
    return title, artist, float(audio.info.length)


def file_key(path: Path) -> str | None:
    info = path.stat()
    if not info.st_ino:
        return None
    return f"{info.st_dev}:{info.st_ino}:{info.st_size}:{info.st_mtime_ns}"


def scan_library(store: Store, music_dir: Path, *, full: bool = False) -> int:
    def fail(error):
        raise error

    full = full or store.setting("library.album_scan") == "pending"
    previous = store.library_files()
    files = {}
    try:
        for directory, _, names in os.walk(music_dir, onerror=fail):
            for name in names:
                path = Path(directory) / name
                if path.suffix.lower() != ".mp3":
                    continue
                relative = path.relative_to(music_dir).as_posix()
                key = file_key(path)
                if not full and key and previous.get(relative) == key:
                    files[relative] = key, None
                    continue
                try:
                    title, artist, duration = inspect_mp3(path)
                    album, album_artist = album_tags(path)
                except OSError:
                    raise
                except Exception:
                    title, artist, duration = path.stem, "Unknown artist", 0
                    album, album_artist = "", ""
                match = SOURCE_ID.search(relative)
                files[relative] = key, (title, artist, relative, duration, match[1] if match else None, album, album_artist)
    except OSError:
        logging.warning("Library scan incomplete, keeping the previous index", exc_info=True)
        return 0
    store.reconcile_library(files, previous)
    return len(files)
