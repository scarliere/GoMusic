"""Confidence-ranked music metadata resolution."""

import os
import re
import shutil
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from gomusic.platforms import deno_path

from mutagen.easyid3 import EasyID3


@dataclass(frozen=True)
class Resolution:
    title: str
    artist: str
    source: str
    confidence: float
    album: str = ""
    album_artist: str = ""


NOISE = re.compile(r"\s*[\[(](?:official\s*)?(?:music\s*)?(?:video|audio|lyrics?|lyric video|mv|hd|4k)[^\])]*[\])]", re.IGNORECASE)
COLOR_CODED = re.compile(
    r"\s*[\[(]\s*color\s*coded\b[^\])]*(?:lyrics?|가사)[^\])]*[\])]",
    re.IGNORECASE,
)
COLOR_CODED_SUFFIX = re.compile(
    r"\s+color\s*coded(?:\s+lyrics?)?(?:\s*[/|｜⧸]\s*(?:한국어\s*)?가사)?(?:\s*[\[(][^\])]*[\])])?\s*$",
    re.IGNORECASE,
)
EMPTY_GROUP = re.compile(r"\s*[\[(]\s*[\])]")
LANGUAGE_GROUP = re.compile(
    r"\s*[\[(](?:han|rom|eng)(?:\s*[|｜/⧸]\s*(?:han|rom|eng))+[\])]",
    re.IGNORECASE,
)
TRAILING = re.compile(r"\s*(?:\||｜)\s*[^|｜]+$|\s*\[[\w-]{11}\]$", re.IGNORECASE)
LYRIC_SUFFIX = re.compile(r"\s+lyrics?(?:\s*\([^)]*\))?\s*$", re.IGNORECASE)


def clean_video_title(value: str) -> str:
    """Remove common YouTube lyric/video decorations without splitting artist."""
    cleaned = EMPTY_GROUP.sub("", NOISE.sub("", value))
    cleaned = LANGUAGE_GROUP.sub("", cleaned)
    cleaned = COLOR_CODED.sub("", cleaned)
    cleaned = COLOR_CODED_SUFFIX.sub("", cleaned)
    return LYRIC_SUFFIX.sub("", TRAILING.sub("", cleaned)).strip(" -–—|｜")


def title_heuristic(value: str) -> Resolution | None:
    cleaned = clean_video_title(value)
    parts = re.split(r"\s+[-–—]\s+", cleaned, maxsplit=1)
    if len(parts) != 2 or min(map(len, parts)) < 2:
        return None
    return Resolution(parts[1].strip(), parts[0].strip(), "title", 0.68)


def youtube_music(source_id: str) -> Resolution | None:
    try:
        from ytmusicapi import YTMusic
        playlist = YTMusic().get_watch_playlist(videoId=source_id, limit=5)
        tracks = playlist.get("tracks") or []
        item = next((track for track in tracks if track.get("videoId") == source_id), tracks[0] if tracks else None)
        if item:
            artists = ", ".join(artist["name"] for artist in item.get("artists") or [] if artist.get("name"))
            if item.get("title") and artists:
                parsed = title_heuristic(item["title"])
                normalized_artists = re.sub(r"\W", "", artists).casefold()
                if parsed and re.sub(r"\W", "", parsed.artist).casefold() not in normalized_artists:
                    return Resolution(parsed.title, parsed.artist, "youtube_title_validated", 0.82)
                return Resolution(item["title"], artists, "youtube_music", 0.92,
                                  (item.get("album") or {}).get("name") or "")
    except Exception:
        pass
    return None


def yt_dlp_metadata(source_id: str) -> Resolution | None:
    deno = deno_path()
    command = [sys.executable, "-m", "yt_dlp", "--skip-download", "--dump-single-json", "--no-warnings"]
    if deno:
        command.extend(["--js-runtimes", f"deno:{deno}", "--remote-components", "ejs:npm"])
    command.append(f"https://www.youtube.com/watch?v={source_id}")
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)
        if result.returncode == 0:
            info = json.loads(result.stdout)
            title = info.get("track")
            artists = info.get("artists") or []
            artist = info.get("artist") or (", ".join(artists) if artists else None)
            if title and artist:
                return Resolution(str(title), str(artist), "youtube_content_id", 0.97,
                                  str(info.get("album") or ""), str(info.get("album_artist") or ""))
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        pass
    return None


def acoustid_match(path: Path) -> Resolution | None:
    key = os.environ.get("ACOUSTID_API_KEY")
    if not key or not shutil.which("fpcalc"):
        return None
    try:
        import acoustid
        matches = list(acoustid.match(key, str(path)))
        if matches and matches[0][0] >= 0.85:
            score, _, title, artist = matches[0]
            return Resolution(title, artist, "acoustid", float(score))
    except Exception:
        pass
    return None


def resolve(path: Path, source_id: str | None, fallback_title: str) -> Resolution | None:
    return (
        acoustid_match(path)
        or (yt_dlp_metadata(source_id) if source_id else None)
        or (youtube_music(source_id) if source_id else None)
        or title_heuristic(fallback_title)
    )


def write_tags(path: Path, title: str, artist: str) -> None:
    try:
        tags = EasyID3(path)
    except Exception:
        tags = EasyID3()
    tags["title"] = title
    tags["artist"] = artist
    tags.save(path)
