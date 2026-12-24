"""Demand-populated canonical artist and alias cache."""

from __future__ import annotations

import re
import time
import threading
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

import requests

if TYPE_CHECKING:
    from gomusic.core.storage.store import Store


_request_lock = threading.Lock()
_next_request = 0.0


def musicbrainz_get(url, **options):
    global _next_request
    with _request_lock:
        time.sleep(max(0, _next_request - time.monotonic()))
        _next_request = time.monotonic() + 1.05
    options["headers"] = {"User-Agent": "GoMusic/0.15 (local collaborative player)"}
    return requests.get(url, **options)


@dataclass(frozen=True)
class CachedArtist:
    id: int
    name: str
    musicbrainz_id: str | None
    confidence: float


def catalog_complete(store: Store, artist_id: int) -> bool:
    with store.connect() as db:
        row = db.execute(
            "SELECT complete FROM artist_catalog_state WHERE artist_id=?", (artist_id,)
        ).fetchone()
    return bool(row and row["complete"])


def cache_artist_catalog(
    store: Store, artist: CachedArtist, get=musicbrainz_get, sleep=time.sleep
) -> int:
    """Download and persist every MusicBrainz recording title for an artist."""
    if not artist.musicbrainz_id or catalog_complete(store, artist.id):
        with store.connect() as db:
            row = db.execute(
                "SELECT song_count FROM artist_catalog_state WHERE artist_id=?", (artist.id,)
            ).fetchone()
        return int(row["song_count"]) if row else 0
    offset = 0
    titles: dict[str, tuple[str, str | None]] = {}
    try:
        while True:
            response = get(
                "https://musicbrainz.org/ws/2/recording",
                params={"artist": artist.musicbrainz_id, "fmt": "json", "limit": 100, "offset": offset},
                headers={"User-Agent": "GoMusic/0.1 (local collaborative player)"},
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
            recordings = payload.get("recordings") or []
            for recording in recordings:
                title = str(recording.get("title") or "").strip()
                if title:
                    titles.setdefault(normalize(title), (title, recording.get("id")))
            offset += len(recordings)
            if not recordings or offset >= int(payload.get("recording-count", offset)):
                break
            sleep(1.05)
    except (requests.RequestException, ValueError, KeyError, TypeError):
        with store.connect() as db:
            db.execute(
                """INSERT INTO artist_catalog_state(artist_id,complete,song_count) VALUES(?,0,0)
                ON CONFLICT(artist_id) DO UPDATE SET fetched_at=CURRENT_TIMESTAMP,complete=0""",
                (artist.id,),
            )
        return 0
    with store.connect() as db:
        for normalized_title, (title, recording_id) in titles.items():
            db.execute(
                """INSERT INTO artist_songs(artist_id,normalized_title,title,recording_id)
                VALUES(?,?,?,?) ON CONFLICT(artist_id,normalized_title) DO UPDATE SET
                title=excluded.title,recording_id=COALESCE(excluded.recording_id,artist_songs.recording_id)""",
                (artist.id, normalized_title, title, recording_id),
            )
        db.execute(
            """INSERT INTO artist_catalog_state(artist_id,complete,song_count) VALUES(?,1,?)
            ON CONFLICT(artist_id) DO UPDATE SET fetched_at=CURRENT_TIMESTAMP,complete=1,
            song_count=excluded.song_count""",
            (artist.id, len(titles)),
        )
    return len(titles)


def catalog_title_match(store: Store, artist_id: int, video_title: str):
    """Return the longest cached song title occurring as tokens in a video title."""
    from gomusic.core.library.resolver import Resolution

    tokens = normalize(video_title).split()[:40]
    candidates = {
        " ".join(tokens[start:end])
        for start in range(len(tokens))
        for end in range(start + 1, len(tokens) + 1)
        if len(" ".join(tokens[start:end])) >= 3
    }
    if not candidates:
        return None
    candidate_list = sorted(candidates)
    placeholders = ",".join("?" for _ in candidate_list)
    with store.connect() as db:
        artist = db.execute(
            "SELECT canonical_name FROM artist_cache WHERE id=?", (artist_id,)
        ).fetchone()
        match = db.execute(
            f"""SELECT title,normalized_title FROM artist_songs
            WHERE artist_id=? AND normalized_title IN ({placeholders})
            ORDER BY LENGTH(normalized_title) DESC LIMIT 1""",
            (artist_id, *candidate_list),
        ).fetchone()
    if not artist:
        return None
    return Resolution(match["title"], artist["canonical_name"], "artist_catalog", 0.98) if match else None


def catalog_video_match(store: Store, artist_id: int, video_title: str):
    """Match within the title side when an Artist - Title split is trustworthy."""
    from gomusic.core.library.resolver import title_heuristic

    parsed = title_heuristic(video_title)
    if parsed:
        parsed_artist = find(store, parsed.artist)
        if parsed_artist and parsed_artist.id == artist_id:
            return catalog_title_match(store, artist_id, parsed.title)
    return catalog_title_match(store, artist_id, video_title)


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", value).split())


def alias_variants(value: str) -> set[str]:
    variants = {value.strip()}
    for group in re.findall(r"[（(]([^）)]+)[）)]", value):
        variants.add(group.strip())
    without_groups = re.sub(r"\s*[（(][^）)]+[）)]", "", value).strip()
    if without_groups:
        variants.add(without_groups)
    return {variant for variant in variants if variant}


def find(store: Store, name: str) -> CachedArtist | None:
    keys = [normalize(alias) for alias in alias_variants(name)]
    with store.connect() as db:
        for key in keys:
            row = db.execute(
                """SELECT a.id,a.canonical_name,a.musicbrainz_id,a.confidence
                FROM artist_aliases x JOIN artist_cache a ON a.id=x.artist_id
                WHERE x.normalized_alias=?""",
                (key,),
            ).fetchone()
            if row:
                return CachedArtist(int(row["id"]), row["canonical_name"], row["musicbrainz_id"], float(row["confidence"]))
    return None


def resolve_title_from_cache(store: Store, video_title: str):
    """Use a known artist alias embedded in a video title to extract its song name."""
    from gomusic.core.library.resolver import Resolution, clean_video_title, title_heuristic

    parsed = title_heuristic(video_title)
    if parsed:
        parsed_artist = find(store, parsed.artist)
        if parsed_artist:
            catalog_match = catalog_video_match(store, parsed_artist.id, video_title)
            if catalog_match:
                return catalog_match
            return Resolution(
                clean_video_title(parsed.title), parsed_artist.name, "artist_cache_title", 0.94
            )

    normalized_title = f" {normalize(video_title)} "
    with store.connect() as db:
        rows = db.execute(
            """SELECT x.display_alias,a.id,a.canonical_name,a.musicbrainz_id,a.confidence
            FROM artist_aliases x JOIN artist_cache a ON a.id=x.artist_id
            WHERE a.confidence>=0.8 ORDER BY LENGTH(x.normalized_alias) DESC"""
        ).fetchall()
    match = next((row for row in rows if f" {normalize(row['display_alias'])} " in normalized_title), None)
    if match is None:
        return None
    artist_id = int(match["id"])
    catalog_match = catalog_video_match(store, artist_id, video_title)
    if catalog_match:
        return catalog_match
    aliases = [row["display_alias"] for row in rows if int(row["id"]) == artist_id]
    song = video_title
    for alias in sorted(aliases, key=len, reverse=True):
        song = re.sub(rf"(?<!\w){re.escape(alias)}(?!\w)", " ", song, flags=re.IGNORECASE)
    song = clean_video_title(" ".join(song.split()))
    if len(song) < 2:
        return None
    return Resolution(song, match["canonical_name"], "artist_cache_title", 0.94)


def store_artist(
    store: Store, canonical_name: str, aliases: set[str], musicbrainz_id: str | None,
    source: str, confidence: float, existing_id: int | None = None,
) -> CachedArtist:
    all_aliases = aliases | alias_variants(canonical_name)
    with store.connect() as db:
        if existing_id is not None:
            db.execute(
                """UPDATE artist_cache SET canonical_name=?,musicbrainz_id=?,source=?,confidence=?,
                last_verified=CURRENT_TIMESTAMP WHERE id=?""",
                (canonical_name, musicbrainz_id, source, confidence, existing_id),
            )
            row = db.execute("SELECT id FROM artist_cache WHERE id=?", (existing_id,)).fetchone()
        elif musicbrainz_id:
            db.execute(
                """INSERT INTO artist_cache(canonical_name,musicbrainz_id,source,confidence) VALUES(?,?,?,?)
                ON CONFLICT(musicbrainz_id) DO UPDATE SET canonical_name=excluded.canonical_name,
                source=excluded.source,confidence=MAX(artist_cache.confidence,excluded.confidence),last_verified=CURRENT_TIMESTAMP""",
                (canonical_name, musicbrainz_id, source, confidence),
            )
            row = db.execute("SELECT id FROM artist_cache WHERE musicbrainz_id=?", (musicbrainz_id,)).fetchone()
        else:
            row = None
        if row is None:
            cursor = db.execute(
                "INSERT INTO artist_cache(canonical_name,source,confidence) VALUES(?,?,?)",
                (canonical_name, source, confidence),
            )
            artist_id = int(cursor.lastrowid)
        else:
            artist_id = int(row["id"])
        for alias in all_aliases:
            db.execute(
                """INSERT INTO artist_aliases(normalized_alias,display_alias,artist_id) VALUES(?,?,?)
                ON CONFLICT(normalized_alias) DO UPDATE SET display_alias=excluded.display_alias,
                artist_id=excluded.artist_id""",
                (normalize(alias), alias, artist_id),
            )
        row = db.execute("SELECT * FROM artist_cache WHERE id=?", (artist_id,)).fetchone()
    return CachedArtist(artist_id, row["canonical_name"], row["musicbrainz_id"], float(row["confidence"]))


def resolve_artist(store: Store, name: str, manual: bool = False) -> CachedArtist:
    cached = find(store, name)
    if cached and (cached.confidence >= 0.8 or manual):
        cache_artist_catalog(store, cached)
        return cached
    if not manual:
        try:
            variants = alias_variants(name)
            query_name = min((value for value in variants if value.isascii()), key=len, default=name)
            response = musicbrainz_get(
                "https://musicbrainz.org/ws/2/artist/",
                params={"query": f'artist:"{query_name}"', "fmt": "json", "limit": 5},
                headers={"User-Agent": "GoMusic/0.1 (local collaborative player)"}, timeout=12,
            )
            response.raise_for_status()
            candidates = response.json().get("artists") or []
            if candidates:
                candidate = candidates[0]
                aliases = alias_variants(name) | {item["name"] for item in candidate.get("aliases") or [] if item.get("name")}
                resolved = store_artist(store, candidate["name"], aliases, candidate["id"], "musicbrainz", float(candidate.get("score", 0)) / 100, cached.id if cached else None)
                cache_artist_catalog(store, resolved)
                return resolved
        except (requests.RequestException, ValueError, KeyError):
            pass
    resolved = cached or store_artist(store, name, alias_variants(name), None, "manual" if manual else "local", 1.0 if manual else 0.7)
    cache_artist_catalog(store, resolved)
    return resolved
