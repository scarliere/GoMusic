"""Background cover matching. Never write to audio files or fetch from a client URL."""

import hashlib
import io
import logging
import math
import sqlite3
import os
import re
import threading
import time
import unicodedata
import uuid
from urllib.parse import urlparse

from gomusic import __version__
from gomusic.core.library import catalog_requests
from gomusic.core.library.albums import album_key

import requests
from flask import abort, jsonify, request, send_file
from mutagen.id3 import ID3, ID3NoHeaderError

from gomusic.core.library.artist_cache import musicbrainz_get

MAX_BYTES = 8 * 1024 * 1024
LOG = logging.getLogger(__name__)


PROVIDERS = {"deezer": "Deezer", "itunes": "iTunes", "archive": "MusicBrainz"}


def note(track, detail):
    track.setdefault("_steps", []).append(detail)


def provider_failure(track, label, operation, exc):
    reason = failure(exc)
    note(track, f"{label} {operation} failed: {reason}")
    track.setdefault("_failures", {})[f"{label} {reason}"] = exc


def failure(exc):
    # Exception messages may include request URLs, credentials or local paths.
    if isinstance(exc, catalog_requests.CatalogCooldown):
        return "provider rate limit or cooldown"
    response = getattr(exc, "response", None)
    return f"HTTP {response.status_code}" if response is not None else type(exc).__name__


FEATURE = re.compile(r"(?i)\s+(?:[\[(]\s*)?(?:ft|feat|featuring)\.?\s+([^()\[\]]+?)[)\]]?\s*$")
ALBUM_VERSION = re.compile(r"(?i)\s+(?:[\[(]album version[)\]]|[-\u2013\u2014]\s*album version)\s*$")
RECORDING_VERSION = re.compile(
    r"(?i)\s+(?:(?P<bracket>[\[(])|[-\u2013\u2014]\s*)"
    r"(?P<label>(?P<owner>[^()\[\]]+)['\u2019]s version|re[- ]?recorded)(?(bracket)[)\]])\s*$"
)
# These suffixes rank eligible catalog albums only. Never strip them from library tags.
EDITION = re.compile(
    r"""(?ix)
    \s+ (?: [-\u2013\u2014:]\s* )?
    (?P<bracket>[\[(]\s*)?
    (?:
        (?: (?:super[\s-]+)?deluxe | expanded | (?:japan(?:ese)?\s+)?bonus\s+tracks? )
        (?: \s+ (?:edition|version) )?
      | (?: special | limited | platinum | tour | international | collector['\u2019]?s )
        \s+ (?:edition|version)
      | (?: \d{1,3}(?:st|nd|rd|th)\s+ )? anniversary
        (?: \s+ (?:super\s+)?deluxe )? \s+ edition
    )
    (?(bracket)\s*[\])]) $
    """
)


def recording(title, artist):
    title = ALBUM_VERSION.sub("", title)
    version = RECORDING_VERSION.search(title)
    if version:
        title = title[:version.start()]
    guest = FEATURE.search(title) or FEATURE.search(artist)
    return FEATURE.sub("", title), FEATURE.sub("", artist), normalized(guest[1]) if guest else "", version


def version_suffix(version):
    return version[0] if version["bracket"] else f" ({version['label']})"


def suggested_title(title):
    version = RECORDING_VERSION.search(title)
    if not version:
        return None
    if re.search(r"\s[-\u2013\u2014]\s", version["label"]):
        return None
    base = title[:version.start()]
    feature = FEATURE.search(base)
    if feature and not feature[0].lstrip().startswith(("(", "[")):
        base = base[:feature.start()] + " (" + feature[0].strip() + ")"
    suggestion = base + version_suffix(version)
    if base.strip() and suggestion != title and len(suggestion) <= 300:
        return suggestion


def search_terms(track, by_album):
    if by_album:
        return track["album"], track.get("album_artist") or FEATURE.sub("", track["artist"])
    title, artist, _, version = recording(track["title"], track["artist"])
    if version:
        title += version_suffix(version)
    return title, artist


def song_mismatch(track, name, credit):
    title, artist, guest, version = recording(track["title"], track["artist"])
    other_title, other_artist, other_guest, other_version = recording(name, credit)
    if bool(version) != bool(other_version):
        return "recording version mismatch"
    if version and other_version:
        owner = normalized(version["owner"] or "")
        other_owner = normalized(other_version["owner"] or "")
        if owner != other_owner:
            # A generic rerecording label needs corroborating credits and an artist-specific version.
            primary = normalized(artist)
            initials = "".join(word[0] for word in primary.split())
            if (owner and other_owner or not guest or guest != other_guest
                    or (owner or other_owner) not in (primary, initials)):
                return "recording version mismatch"
    # A comma alone can be part of a band name. Require an explicit matching guest.
    if other_guest and not guest and "," in artist:
        primary, secondary = artist.rsplit(",", 1)
        if normalized(secondary) == other_guest and normalized(primary) == normalized(other_artist):
            artist, guest = primary, other_guest
    reason = mismatch(title, artist, other_title, other_artist)
    if reason:
        return reason
    # Some catalogs omit guests. Never substitute a different featured artist.
    if guest != other_guest and (other_guest or not track["duration"]):
        return "featured artist mismatch"


def standard_key(album, artist):
    base = album
    while match := EDITION.search(base):
        base = base[:match.start()]
    return album_key(base, artist) if base != album else None


def mismatch(title, artist, name, credit):
    if normalized(title) != normalized(name):
        return "title mismatch"
    if normalized(artist) != normalized(credit):
        return "artist mismatch"


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def catalog_payload(response, provider):
    response.raise_for_status()
    payload = response.json()
    error = payload.get("error") if isinstance(payload, dict) else None
    if provider == "deezer" and isinstance(error, dict) and error.get("code") in (4, 700):
        catalog_requests.deezer.defer()
        raise catalog_requests.CatalogCooldown()
    if not isinstance(payload, dict) or error:
        raise ValueError("Invalid catalog response")
    return payload


def deezer_detail(kind, identifier):
    response = catalog_requests.deezer.get(f"https://api.deezer.com/{kind}/{identifier}", timeout=10)
    data = catalog_payload(response, "deezer")
    if data.get("id") != identifier:
        raise requests.RequestException("Unexpected Deezer record")
    return data


def catalog_candidates(track, provider, *, by_album=False, review=False):
    title, artist = search_terms(track, by_album)
    if (not normalized(title) or normalized(artist) in ("", "unknown", "unknown artist")
            or (not by_album and normalized(artist) == "various artists")):
        return []
    note(track, f"{PROVIDERS[provider]}: search {'album' if by_album else 'song'} - {title} / {artist}")
    if provider == "deezer":
        response = catalog_requests.deezer.get("https://api.deezer.com/search/album" if by_album else "https://api.deezer.com/search", params={
            "q": f"{artist} {title}",
            "limit": 25}, timeout=10)
    else:
        response = catalog_requests.itunes.get("https://itunes.apple.com/search", params={
            "term": f"{artist} {title}", "entity": "album" if by_album else "song", "media": "music", "limit": 25}, timeout=10)
    payload = catalog_payload(response, provider)
    recordings = {}
    checks = 0
    matches = []
    rejected = {}
    items = payload.get("data" if provider == "deezer" else "results", [])
    for item in items:
        try:
            if provider == "deezer":
                name, credit = item["title"], item["artist"]["name"]
                release = item if by_album else item["album"]
                album = release["title"]
                album_artist = credit if by_album else (release.get("artist") or {}).get("name", "")
                duration = None if by_album else float(item["duration"])
                key = f"deezer:{int(release['id'])}"
                url = release.get("cover_big") or release.get("cover_medium")
            else:
                if (item.get("wrapperType") != "collection" if by_album else item.get("kind") != "song"):
                    continue
                name = item["collectionName"] if by_album else item["trackName"]
                credit = (item.get("collectionArtistName") or item["artistName"]) if by_album else item["artistName"]
                album = item["collectionName"]
                album_artist = credit if by_album else item.get("collectionArtistName", "")
                duration = None if by_album else float(item["trackTimeMillis"]) / 1000
                key = f"itunes:{int(item['collectionId'])}"
                url = item.get("artworkUrl100")
            if not all(isinstance(value, str) for value in (name, credit, album, album_artist)):
                continue
            reason = mismatch(title, artist, name, credit) if by_album else song_mismatch(track, name, credit)
            verify_leads = (reason == "artist mismatch" and provider == "deezer" and not by_album
                            and "," in artist and normalized(artist.split(",", 1)[0]) == normalized(credit)
                            and type(item.get("id")) is int)
            if reason and not verify_leads:
                rejected.setdefault(reason, f"{name[:90]} / {credit[:90]}")
                continue
            if not by_album:
                if not math.isfinite(duration) or duration <= 0:
                    continue
                gap = abs(duration - track["duration"]) if track["duration"] else 0
                if gap > 8:
                    if (not track.get("album") and album.strip() and not reason
                            and normalized(name) == normalized(track["title"])
                            and normalized(credit) == normalized(track["artist"])
                            and (not track.get("album_artist") or
                                 normalized(track["album_artist"]) == normalized(album_artist))):
                        track.setdefault("_lengths", []).append(duration)
                        match = (album.strip(), album_artist.strip(), key, url)
                        track.setdefault("_alternates", {}).setdefault(provider, []).append(
                            (duration, match, item.get("id")))
                    rejected.setdefault("duration mismatch", f"{duration:g}s vs {track['duration']:g}s")
                    continue
            if not album.strip() or (track.get("album") and
                    album_key(album, artist) != album_key(track["album"], artist)):
                rejected.setdefault("album mismatch", album[:90])
                continue
            if track.get("album_artist") and album_artist and (
                    album_key(album, album_artist) != album_key(album, track["album_artist"])):
                rejected.setdefault("album artist mismatch", album_artist[:90])
                continue
            # Deezer search can omit co-leads. Only verify otherwise eligible primary-artist hits.
            if verify_leads:
                if checks >= 3:
                    note(track, "Deezer: too many possible collaborations to verify")
                    return []
                checks += 1
                detail = deezer_detail("track", item["id"])
                leads = [person["name"] for person in detail["contributors"] if person.get("role") == "Main"]
                if detail["album"]["id"] == release["id"] and not song_mismatch(track, name, ", ".join(leads)):
                    code = detail.get("isrc")
                    recordings[key] = code if isinstance(code, str) else None
                    note(track, f"Deezer: verified main artists for {album}")
                else:
                    rejected.setdefault("main artist mismatch", ", ".join(leads)[:90])
                    continue
            matches.append((album.strip(), album_artist.strip(), key, url))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    label = PROVIDERS[provider]
    note(track, f"{label}: {len(items)} results, {len(matches)} eligible")
    for reason, example in rejected.items():
        note(track, f"{label}: {reason} ({example})")
    if items and not matches and not rejected:
        note(track, f"{label}: no usable catalog records")
    if review:
        return matches
    if not by_album and len(matches) > 1:
        releases = {album_key(album, credit or artist) for album, credit, *_ in matches}
        preferred = [m for m in matches if standard_key(m[0], m[1] or artist) not in releases]
        if len(preferred) < len(matches):
            note(track, f"{label}: preferred standard album over alternate editions")
        matches = preferred
    # Prefer a verified title single only when all alternatives share its recording ID.
    if len(matches) > 1 and recordings and not track.get("album"):
        codes = {recordings.get(m[2]) for m in matches}
        singles = [m for m in matches if normalized(m[0]) == normalized(title)]
        if len(codes) == 1 and all(codes) and len(singles) == 1:
            release = deezer_detail("album", int(singles[0][2].split(":")[1]))
            if release.get("record_type") == "single" and release.get("nb_tracks") == 1:
                note(track, "Deezer: selected verified single for the same recording")
                return singles
    # A song appearing on several releases is not enough evidence to choose its album.
    if len({album_key(album, credit or artist) for album, credit, _, _ in matches}) > 1:
        track["_ambiguous"] = True
        names = list(dict.fromkeys(m[0] for m in matches))
        note(track, f"{label}: ambiguous album or edition ({', '.join(names)[:300]})")
        return []
    return matches[:3]


def catalog_image(url, provider):
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    domain = "dzcdn.net" if provider == "deezer" else "mzstatic.com"
    if (parsed.scheme != "https" or not parsed.hostname or
            not parsed.hostname.endswith("." + domain) or parsed.port not in (None, 443) or
            parsed.username or parsed.password):
        raise ValueError("Invalid artwork host")
    if provider == "itunes":
        url = re.sub(r"/100x100[^/]*$", "/600x600bb.jpg", url)
    limit = catalog_requests.deezer_images if provider == "deezer" else catalog_requests.itunes_images
    with limit.get(url, stream=True, timeout=10, allow_redirects=False) as response:
        if response.status_code == 404:
            return None
        if 300 <= response.status_code < 400:
            raise ValueError("Unexpected artwork redirect")
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Oversized artwork")
        return bytes(data)


def candidates(track, *, by_album=False):
    title, artist = search_terms(track, by_album)
    if (not normalized(title) or normalized(artist) in ("", "unknown", "unknown artist")
            or (not by_album and normalized(artist) == "various artists")):
        return []

    note(track, f"MusicBrainz: search {'album' if by_album else 'song'} - {title} / {artist}")

    def quote(value):
        return value.replace("\\", "\\\\").replace('"', '\\"')

    if by_album:
        response = musicbrainz_get("https://musicbrainz.org/ws/2/release-group", params={
            "query": f'releasegroup:"{quote(title)}" AND artist:"{quote(artist)}"',
            "fmt": "json", "limit": 15}, timeout=10)
        response.raise_for_status()
        groups = []
        records = response.json().get("release-groups", [])
        for group in records:
            credit = "".join((part.get("name") or part["artist"]["name"]) + part.get("joinphrase", "")
                             for part in group.get("artist-credit", []))
            if (album_key(group.get("title", ""), credit) != album_key(title, artist)
                    or group.get("primary-type") not in ("Album", "Single", "EP")
                    or group.get("secondary-types")):
                continue
            groups.append((group.get("first-release-date") or "9999", str(uuid.UUID(group["id"]))))
        note(track, f"MusicBrainz: {len(records)} release groups, {len(groups)} matching album and artist with eligible type")
        return list(dict.fromkeys(key for _, key in sorted(groups)))[:3]

    response = musicbrainz_get(
        "https://musicbrainz.org/ws/2/recording",
        params={"query": f'recording:"{quote(title)}" AND artist:"{quote(artist)}"', "fmt": "json", "limit": 15},
        timeout=10,
    )
    response.raise_for_status()
    matches = []
    rejected = {}
    records = response.json().get("recordings", [])
    for rec in records:
        credit = "".join((part.get("name") or part["artist"]["name"]) + part.get("joinphrase", "")
                         for part in rec.get("artist-credit", []))
        reason = song_mismatch(track, rec["title"], credit)
        if reason:
            rejected.setdefault(reason, f"{rec['title'][:90]} / {credit[:90]}")
            continue
        comment = normalized(rec.get("disambiguation", ""))
        if any(word in comment.split() and word not in normalized(title).split()
               for word in ("live", "cover", "remix", "karaoke", "instrumental", "acoustic", "demo", "edit")):
            rejected.setdefault("different recording version", comment[:90])
            continue
        if track["duration"] and (not rec.get("length") or abs(rec["length"]/1000-track["duration"]) > 8):
            if (rec.get("length") and rec["length"] > 0 and normalized(credit) == normalized(track["artist"])
                    and normalized(rec["title"]) == normalized(track["title"])):
                track.setdefault("_lengths", []).append(rec["length"]/1000)
            rejected.setdefault("duration missing or mismatched", f"{rec.get('length')} ms vs {track['duration']:g}s")
            continue
        for release in rec.get("releases", []):
            group = release.get("release-group", {})
            kind = group.get("primary-type")
            if release.get("status") != "Official" or kind not in ("Album", "Single"):
                continue
            if group.get("secondary-types") or not group.get("id"):
                continue
            album = release.get("title") or group.get("title") or ""
            if track.get("album") and album_key(album, artist) != album_key(track["album"], artist):
                continue
            key = str(uuid.UUID(group["id"]))
            if album:
                names = track.setdefault("_archive_albums", {})
                if key not in names or standard_key(album, artist) != album_key(names[key], artist):
                    names[key] = album
            matches.append((kind != "Album", release.get("date") or "9999", key))
    note(track, f"MusicBrainz: {len(records)} recordings, {len(matches)} eligible official releases")
    if records and not matches and not rejected:
        note(track, "MusicBrainz: no matching official album or single")
    for reason, example in rejected.items():
        note(track, f"MusicBrainz: {reason} ({example})")
    # Limit archive requests while leaving room for singles without an album cover.
    ordered = sorted(matches)
    if not track.get("album") and len(ordered) > 1:
        names = track.get("_archive_albums", {})
        releases = {album_key(album, artist) for album in names.values()}
        ordered = [item for item in ordered if standard_key(names.get(item[2], ""), artist) not in releases]
    albums = list(dict.fromkeys(key for single, _, key in ordered if not single))
    singles = list(dict.fromkeys(key for single, _, key in ordered if single))
    return albums[:3] + singles[:2]


def download(key):
    url = f"https://coverartarchive.org/release-group/{key}/front-500"
    with catalog_requests.cover_archive.get(url, stream=True, timeout=10, headers={"User-Agent": "GoMusic/0.15 (LAN music player)"}) as response:
        if response.status_code == 404:
            return None
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_BYTES:
                raise ValueError("Oversized artwork")
        return bytes(data)


def sizes(data):
    from PIL import Image, ImageOps
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid cover size")
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 16000000:
                raise ValueError("Oversized artwork")
            image.draft("RGB", (500, 500))
            rgb = ImageOps.exif_transpose(image).convert("RGB")
            result = []
            for edge in (500, 250):
                rgb.thumbnail((edge, edge), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                rgb.save(output, "JPEG", quality=86)
                result.append(output.getvalue())
            return result
    except (Image.DecompressionBombError, OSError, SyntaxError) as exc:
        raise ValueError("Invalid cover") from exc


def embedded(path):
    try:
        pictures = ID3(path, load_v1=False).getall("APIC")
    except (ID3NoHeaderError, OSError):
        return None
    for picture in sorted(pictures, key=lambda p: p.type != 3):
        if picture.type in (0, 3):
            try:
                return sizes(picture.data)
            except ValueError:
                continue
    return None


class Artwork:
    def __init__(self, store, music, socket, room=None):
        self.room = room
        self.current = None
        self.store, self.music, self.socket = store, music, socket
        self.wake = threading.Event()
        self.available = True
        self.online = os.getenv("GOMUSIC_ONLINE_ARTWORK", "1") != "0"
        if self.online:
            self.queue_upgrade()

    def queue_upgrade(self):
        # Persist the version with the queue changes so restarts resume without resetting retries.
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            changed = db.execute("""INSERT INTO settings(key,value) VALUES ('artwork.version',?)
                                 ON CONFLICT(key) DO UPDATE SET value=excluded.value
                                 WHERE settings.value!=excluded.value""", (__version__,))
            if changed.rowcount:
                db.execute("UPDATE tracks SET album_due=0 WHERE album=''")
                db.execute("""UPDATE covers SET source='pending',due=0
                              WHERE key IS NULL AND source IN ('missing','pending') AND due>0""")

    def resolve_duration_mismatch(self, track):
        # Album evidence can resolve artwork without accepting a different playback duration.
        alternatives = track.get("_alternates", {})
        deezer = alternatives.get("deezer", [])
        itunes = alternatives.get("itunes", [])
        if len(deezer) != 1:
            return False
        duration, match, song_id = deezer[0]
        album, artist, key, url = match
        if itunes:
            if len(itunes) != 1:
                return False
            other_duration, other, _ = itunes[0]
            if (abs(duration - other_duration) > 2 or
                    album_key(album, artist or track["artist"]) != album_key(other[0], other[1] or track["artist"])):
                return False
            track["_catalog_matches"]["itunes"] = [other]
            note(track, "Deezer and iTunes agree on album and duration despite local mismatch")
        else:
            if (type(song_id) is not int or normalized(album) != normalized(track["title"])
                    or abs(duration - track["duration"]) > min(15, duration * .06)):
                return False
            detail = deezer_detail("album", int(key.split(":")[1]))
            artist = (detail.get("artist") or {}).get("name", "")
            songs = (detail.get("tracks") or {}).get("data", [])
            if (detail.get("record_type") != "album" or normalized(artist) != normalized(track["artist"])
                    or normalized(detail.get("title", "")) != normalized(album)
                    or not any(song.get("id") == song_id for song in songs)):
                return False
            note(track, "Deezer: verified title track in album listing despite duration mismatch")
        track["album"], track["album_artist"] = album, artist
        track["_catalog_matches"]["deezer"] = [(album, artist, key, url)]
        track["_album_provider"] = "deezer"
        return True

    def resolve_album(self, track):
        """Resolve metadata independently of image availability, retaining the same response for artwork."""
        if track.get("album"):
            note(track, f"Album already saved: {track['album']}")
            return
        if normalized(track["artist"]) not in ("", "unknown", "unknown artist"):
            with self.store.connect() as db:
                known = db.execute("""
                    SELECT album,album_artist,album_key FROM tracks
                    WHERE title=? COLLATE NOCASE AND artist=? COLLATE NOCASE AND album_key!=''
                      AND (?<=0 OR duration<=0 OR abs(duration-?)<=8)
                    GROUP BY album_key""", (track["title"], track["artist"],
                                            track["duration"], track["duration"])).fetchall()
            if len(known) == 1:
                track["album"], track["album_artist"] = known[0]["album"], known[0]["album_artist"]
                note(track, f"Album from a matching library track: {track['album']}")
                return
            note(track, f"Local album search: {len(known)} matches")
        if not self.online:
            note(track, "Online album lookup disabled")
            return
        if (track.get("album_due") or 0) > time.time() and track["source"] not in ("refresh", "reset"):
            note(track, "Album retry not due yet")
            return
        if not normalized(track["title"]) or normalized(track["artist"]) in ("", "unknown", "unknown artist", "various artists"):
            note(track, "Online song search skipped: missing title or unsuitable artist")
        track["_catalog_matches"] = {}
        for provider in ("deezer", "itunes"):
            try:
                matches = catalog_candidates(track, provider)
                track["_catalog_matches"][provider] = matches
                if matches:
                    track["album"], track["album_artist"] = matches[0][:2]
                    if not track["album_artist"] and FEATURE.search(track["artist"]):
                        track["album_artist"] = FEATURE.sub("", track["artist"])
                    note(track, f"Album from {PROVIDERS[provider]}: {track['album']}")
                    track["_album_provider"] = provider
                    return
            except (requests.RequestException, ValueError, TypeError) as exc:
                provider_failure(track, PROVIDERS[provider], "album lookup", exc)
                track["_album_error"] = exc
        try:
            track["_archive_keys"] = candidates(track)
            names = track.get("_archive_albums", {})
            for key in track["_archive_keys"]:
                if names.get(key):
                    track["album"] = names[key]
                    if FEATURE.search(track["artist"]):
                        track["album_artist"] = FEATURE.sub("", track["artist"])
                    note(track, f"Album from MusicBrainz: {track['album']}")
                    track["_album_provider"] = "archive"
                    track["_archive_keys"] = [k for k in track["_archive_keys"]
                                              if names.get(k) == track["album"]]
                    return
        except (requests.RequestException, ValueError, TypeError) as exc:
            provider_failure(track, "MusicBrainz", "album lookup", exc)
            track["_album_error"] = exc
        lengths = track.get("_lengths")
        if lengths and not track.get("_ambiguous"):
            track["_catalog_duration"] = min(lengths, key=lambda d: abs(d - track["duration"]))
            note(track, f"Duration mismatch: local {track['duration']:g}s, catalog {track['_catalog_duration']:g}s")
            try:
                if self.resolve_duration_mismatch(track):
                    return
            except (requests.RequestException, ValueError, TypeError, AttributeError) as exc:
                provider_failure(track, "Deezer", "album verification", exc)
                track["_album_error"] = exc
        note(track, "No album identified")

    def resolve(self, track):
        if track.get("key") and track["source"] not in ("refresh", "reset"):
            note(track, f"Kept existing cover ({track['source']})")
            return track["source"], track["key"], None
        path = (self.music / track["filename"]).resolve()
        if self.music in path.parents and path.is_file() and track["source"] != "refresh":
            try:
                images = embedded(path)
            except Exception:
                note(track, "Unreadable embedded picture")
                LOG.warning("Unreadable picture tag on track %s", track["id"])
                images = None
            if images:
                note(track, "Used embedded picture")
                return "embedded", hashlib.sha256(images[0]).hexdigest(), images
        if track["source"] != "refresh":
            local = self.album_cover(track)
            if local:
                note(track, "Reused album cover" if local[1] else "Waiting for shared album retry")
                return local
        if self.online:
            errors = []
            providers = dict.fromkeys((track.get("_album_provider"), "deezer", "itunes", "archive"))
            for provider in providers:
                if not provider:
                    continue
                label = PROVIDERS[provider]
                try:
                    if provider == "archive":
                        keys = track.get("_archive_keys")
                        if keys is None:
                            keys = candidates(track, by_album=True) if track.get("album") else []
                        matches = [(track.get("album", ""), "", key, None) for key in keys]
                    else:
                        matches = track.get("_catalog_matches", {}).get(provider)
                        if matches is None or (track.get("album") and not any(match[3] for match in matches)):
                            matches = catalog_candidates(track, provider, by_album=True) if track.get("album") else []
                    for album, artist, key, url in matches:
                        track["album_artist"] = track.get("album_artist") or artist
                        with self.store.connect() as db:
                            cached = track["source"] != "refresh" and db.execute(
                                "SELECT 1 FROM cover_images WHERE key=?", (key,)).fetchone()
                        if cached:
                            note(track, f"{label}: reused cached image")
                            return provider, key, None
                        label = "Cover Art Archive" if provider == "archive" else PROVIDERS[provider]
                        if provider != "archive" and not isinstance(url, str):
                            note(track, f"{label}: no artwork URL for {album}")
                            continue
                        note(track, f"{label}: requesting cover for {album} ({key})")
                        data = download(key) if provider == "archive" else catalog_image(url, provider)
                        if data:
                            images = sizes(data)
                            note(track, f"{label}: validated cover")
                            return provider, key, images
                        note(track, f"{label}: HTTP 404, cover not found" if data is None else f"{label}: empty cover response")
                except (requests.RequestException, ValueError, TypeError) as exc:
                    provider_failure(track, label, "artwork", exc)
                    errors.append(exc)
            if not track.get("album") and track.get("_album_error"):
                errors.append(track["_album_error"])
            if errors:
                raise errors[0]
        else:
            note(track, "Online artwork disabled")
        return "missing", None, None

    def album_cover(self, track):
        key = album_key(track.get("album", ""), track.get("album_artist") or track["artist"])
        if not key:
            return None
        with self.store.connect() as db:
            peers = db.execute("""
                SELECT t.filename,c.source,c.key,c.due FROM tracks t JOIN covers c ON c.track_id=t.id
                WHERE t.album_key=? AND t.id!=? AND c.source NOT IN ('manual','refresh','reset')
                ORDER BY c.key IS NULL,t.id""", (key, track["id"])).fetchall()
        for peer in peers:
            if peer["key"]:
                return "album", peer["key"], None
        for peer in peers:
            path = (self.music / peer["filename"]).resolve()
            if self.music in path.parents and path.is_file():
                try:
                    images = embedded(path)
                except Exception:
                    continue
                if images:
                    return "album", hashlib.sha256(images[0]).hexdigest(), images
        if self.online:
            for peer in peers:
                if (peer["due"] or 0) > time.time():
                    track["_album_due"] = peer["due"]
                    return ("missing" if peer["source"] == "missing" else "pending"), None, None
        return None

    def save(self, track_id, source, key=None, images=None, token=None, retry=None, album=None, album_due=None,
             lookup=None):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT token,key FROM covers WHERE track_id=?", (track_id,)).fetchone()
            if not row or (token and row["token"] != token):
                return False
            if key and not images:
                cached = db.execute("SELECT large,small FROM cover_images WHERE key=?", (key,)).fetchone()
                if not cached:
                    return False
                if album:
                    images = tuple(cached)
            if album:
                name, artist = album
                current = db.execute("SELECT artist FROM tracks WHERE id=?", (track_id,)).fetchone()
                db.execute("UPDATE tracks SET album=?,album_artist=?,album_key=?,album_due=NULL WHERE id=?",
                           (name, artist, album_key(name, artist or current["artist"]), track_id))
            elif album_due is not None or retry is not None:
                db.execute("UPDATE tracks SET album_due=? WHERE id=? AND album=''",
                           (album_due if album_due is not None else retry, track_id))
            if images:
                db.execute("""INSERT INTO cover_images VALUES (?,?,?) ON CONFLICT(key)
                              DO UPDATE SET large=excluded.large,small=excluded.small""", (key, *images))
            if source == "refresh":
                key = row["key"]
            db.execute("UPDATE covers SET source=?, key=?, token=?, due=? WHERE track_id=?",
                       (source, key, uuid.uuid4().hex, retry, track_id))
            if lookup is not None:
                if "_catalog_duration" in lookup:
                    db.execute("UPDATE tracks SET catalog_duration=? WHERE id=?",
                               (lookup["_catalog_duration"], track_id))
                entry = db.execute("""INSERT INTO artwork_log
                    (track_id,at,title,artist,album,result,steps,album_due,cover_due)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (track_id, time.time(), lookup["title"], lookup["artist"], lookup["album"],
                     lookup["_result"], "\n".join(lookup["_steps"]), album_due, retry))
                db.execute("DELETE FROM artwork_log WHERE id<=?", (entry.lastrowid - 1000,))
            affected = [r[0] for r in db.execute("SELECT track_id FROM covers WHERE key=?", (key,))] if images else [track_id]
        if key or row["key"] or retry == -1:
            for affected_id in affected:
                self.socket.emit("artwork_changed", affected_id)
        return True

    def new_track(self, track_id):
        try:
            with self.store.connect() as db:
                db.execute("""UPDATE covers SET source='new',due=0
                              WHERE track_id=? AND source='pending' AND due<=0""", (track_id,))
        except sqlite3.Error:
            LOG.warning("Could not prioritize cover for track %s. Keeping normal priority.", track_id)
        self.wake.set()

    def next_track(self):
        state = self.room.player_state if self.room else None
        playing = ((state or {}).get("track") or {}).get("track_id")
        # COALESCE stops at the first eligible tier. Never bypass retry delays.
        with self.store.connect() as db:
            return db.execute("""
                SELECT t.id,t.filename,t.artist,t.title,t.duration,t.catalog_duration,t.album,t.album_artist,t.album_due,c.source,c.token,c.key,c.due
                FROM covers c JOIN tracks t ON t.id=c.track_id
                WHERE c.track_id=COALESCE(
                    (SELECT track_id FROM available_covers WHERE due=-1 ORDER BY track_id DESC LIMIT 1),
                    (SELECT track_id FROM available_covers WHERE track_id=:playing AND due<=:now),
                    (SELECT q.track_id FROM available_queue q JOIN covers USING(track_id)
                     WHERE due<=:now ORDER BY q.position,q.id LIMIT 1),
                    (SELECT track_id FROM available_covers WHERE source='new' AND due<=:now
                     ORDER BY track_id DESC LIMIT 1),
                    (SELECT candidate.track_id FROM available_covers candidate WHERE candidate.due<=:now
                     ORDER BY (SELECT COUNT(*) FROM play_history h WHERE h.track_id=candidate.track_id
                               AND h.from_dj=0 AND h.added_by IS NOT NULL) DESC,
                              candidate.due,candidate.track_id DESC LIMIT 1),
                    (SELECT t.id FROM available_tracks t JOIN covers c ON c.track_id=t.id
                     WHERE t.album='' AND t.album_due<=:now
                       AND (c.due IS NULL OR c.due>t.album_due)
                     ORDER BY t.album_due,t.id DESC LIMIT 1)
                )""", {"now": time.time(), "playing": playing}).fetchone()

    def history(self, query, before=None):
        with self.store.connect() as db:
            rows = db.execute("""SELECT * FROM artwork_log
                WHERE (? IS NULL OR id<?) AND
                      (?='' OR track_id=? OR instr(lower(title),lower(?)) OR instr(lower(artist),lower(?)))
                ORDER BY id DESC LIMIT 50""", (before, before, query, query, query, query))
            return [dict(row) for row in rows]

    @staticmethod
    def next_delay(db):
        due = db.execute("""
            SELECT MIN(deadline) FROM (
                SELECT MIN(due) AS deadline FROM available_covers
                UNION ALL
                SELECT MIN(album_due) FROM available_tracks WHERE album=''
            )""").fetchone()[0]
        return None if due is None else max(0, due - time.time())

    def progress(self):
        with self.store.connect() as db:
            counts = dict(db.execute("""
                SELECT COUNT(*) total,
                       COUNT(*) FILTER (WHERE due IS NULL) found,
                       COUNT(*) FILTER (WHERE source='missing') missing,
                       COUNT(*) FILTER (WHERE source!='missing' AND due>?) delayed
                FROM available_covers""", (time.time(),)).fetchone())
            counts["next_check"] = self.next_delay(db)
            counts["albums_pending"] = db.execute(
                "SELECT COUNT(*) FROM available_tracks WHERE album='' AND album_due<=?", (time.time(),)
            ).fetchone()[0]
        counts["pending"] = counts["total"] - counts["found"] - counts["missing"] - counts["delayed"]
        return dict(counts, current=self.current, available=self.available, online=self.online)

    def process(self):
        row = self.next_track()
        if not row:
            return False
        row = dict(row)
        row["_steps"] = []
        original_album = row["album"], row["album_artist"]
        try:
            self.current = f"{row['title']} â€” {row['artist']}"
            self.resolve_album(row)
            if (row["due"] or 0) > time.time() and original_album == (row["album"], row["album_artist"]):
                note(row, "Cover retry not due yet")
                source, key, images, retry = row["source"], row["key"], None, row["due"]
            else:
                source, key, images = self.resolve(row)
                retry = None if key else row.get("_album_due", time.time() + 7*86400)
            row["_result"] = f"Cover: {source}" if key else "No cover"
            if not key and not row["album"] and not row.get("_archive_keys"):
                note(row, "No online image request without an album or release ID")
        except Exception as exc:
            failures = row.get("_failures", {})
            detail = ", ".join(failures) if exc in failures.values() else failure(exc)
            row["_result"] = f"Lookup failed ({detail})"
            LOG.warning("Artwork lookup for track %s failed (%s)", row["id"], type(exc).__name__)
            source, key, images, retry = row["source"], row["key"], None, time.time() + 3600
        finally:
            self.current = None
        album = row["album"], row["album_artist"]
        album_due = None
        if not row["album"]:
            album_due = row["album_due"] if (row["album_due"] or 0) > time.time() else (
                time.time() + (3600 if row.get("_album_error") else 7*86400))
        if not original_album[0] and row["album"]:
            row.setdefault("_catalog_duration", None)
        changed = album != original_album or ("_catalog_duration" in row and
                                              row["_catalog_duration"] != row.get("catalog_duration"))
        if self.save(row["id"], source, key, images, row["token"], retry,
                     album=album if album != original_album else None, album_due=album_due, lookup=row) and changed:
            self.socket.emit("library_changed")
        return True

    def run(self):
        try:
            import PIL.Image
        except ImportError:
            self.available = False
            LOG.warning("Install Pillow to enable album artwork")
            return
        while True:
            self.wake.clear()
            try:
                if self.process():
                    time.sleep(.15)
                    continue
                with self.store.connect() as db:
                    delay = self.next_delay(db)
            except Exception:
                LOG.exception("Artwork worker failed")
                delay = 60
            self.wake.wait(None if delay is None else max(1, delay))

    def register(self, app):
        @app.get("/api/tracks/<int:track_id>/artwork")
        def cover(track_id):
            column = "large" if request.args.get("size") == "500" else "small"
            with self.store.connect() as db:
                row = db.execute(f"SELECT i.{column} FROM covers c JOIN cover_images i USING(key) "
                                 "WHERE track_id=?", (track_id,)).fetchone()
            if not row:
                return "", 204, {"Cache-Control": "no-store"}
            return send_file(io.BytesIO(row[0]), mimetype="image/jpeg", etag=hashlib.sha256(row[0]).hexdigest())

        @app.get("/api/tracks/<int:track_id>/artwork/status")
        def cover_status(track_id):
            with self.store.connect() as db:
                row = db.execute("SELECT source,due FROM covers WHERE track_id=?", (track_id,)).fetchone()
            if not row:
                abort(404)
            source = row["source"]
            if row["due"] and row["due"] > time.time() and source != "missing":
                source = "delayed"
            if not self.available and source in ("pending", "refresh", "reset"):
                source = "unavailable"
            return jsonify(source=source, online=self.online and self.available), 200, {"Cache-Control": "no-store"}

        @app.post("/api/tracks/<int:track_id>/artwork")
        def edit_cover(track_id):
            if request.headers.get("X-GoMusic-Artwork") != "1":
                abort(403)
            action = request.args.get("action")
            if action == "upload":
                if not request.content_length or request.content_length > MAX_BYTES:
                    return jsonify(error="Choose an image up to 8 MB."), 413
                try:
                    images = sizes(request.get_data())
                except ImportError:
                    return jsonify(error="Install Pillow on the host to enable artwork."), 503
                except ValueError:
                    return jsonify(error="Choose a valid JPEG, PNG or WebP up to 16 megapixels."), 400
                saved = self.save(track_id, "manual", hashlib.sha256(images[0]).hexdigest(), images)
            elif action in ("refresh", "reset"):
                if action == "refresh":
                    with self.store.connect() as db:
                        row = db.execute("SELECT source,token FROM covers WHERE track_id=?", (track_id,)).fetchone()
                    if row and row["source"] == "manual":
                        return jsonify(error="Reset the custom cover before searching online."), 409
                    if not self.online:
                        return jsonify(error="Online artwork is disabled."), 409
                    if not row:
                        abort(404)
                    if not self.save(track_id, action, token=row["token"], retry=-1):
                        return jsonify(error="The cover changed. Open it again."), 409
                    saved = True
                else:
                    saved = self.save(track_id, action, retry=-1)
                self.wake.set()
            else:
                abort(400)
            if not saved:
                abort(404)
            return "", 204
