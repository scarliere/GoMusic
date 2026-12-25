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

from gomusic.core.library.albums import album_key

import requests
from flask import abort, jsonify, request, send_file
from mutagen.id3 import ID3, ID3NoHeaderError

from gomusic.core.library.artist_cache import musicbrainz_get

MAX_BYTES = 8 * 1024 * 1024
LOG = logging.getLogger(__name__)
CATALOG_LOCK = threading.Lock()
LAST_QUERY = {}


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def catalog_candidates(track, provider, *, by_album=False):
    title = track["album"] if by_album else track["title"]
    artist = (track.get("album_artist") or track["artist"]) if by_album else track["artist"]
    if (not normalized(title) or normalized(artist) in ("", "unknown", "unknown artist")
            or (not by_album and normalized(artist) == "various artists")):
        return []
    with CATALOG_LOCK:
        interval = 3.1 if provider == "itunes" else 0.2
        time.sleep(max(0, LAST_QUERY.get(provider, 0) + interval - time.monotonic()))
        LAST_QUERY[provider] = time.monotonic()
    if provider == "deezer":
        response = requests.get("https://api.deezer.com/search/album" if by_album else "https://api.deezer.com/search", params={
            "q": f"{artist} {title}",
            "limit": 25}, timeout=10)
    else:
        response = requests.get("https://itunes.apple.com/search", params={
            "term": f"{artist} {title}", "entity": "album" if by_album else "song", "media": "music", "limit": 25}, timeout=10)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("error"):
        raise ValueError("Invalid catalog response")
    matches = []
    for item in payload.get("data" if provider == "deezer" else "results", []):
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
            if normalized(name) != normalized(title) or normalized(credit) != normalized(artist):
                continue
            if not by_album:
                if not math.isfinite(duration) or duration <= 0:
                    continue
                if track["duration"] and abs(duration - track["duration"]) > 8:
                    continue
            if not album.strip() or (track.get("album") and
                    album_key(album, artist) != album_key(track["album"], artist)):
                continue
            if track.get("album_artist") and album_artist and (
                    album_key(album, album_artist) != album_key(album, track["album_artist"])):
                continue
            matches.append((album.strip(), album_artist.strip(), key, url))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    # A song appearing on several releases is not enough evidence to choose its album.
    if len({album_key(album, credit or artist) for album, credit, _, _ in matches}) > 1:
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
    with requests.get(url, stream=True, timeout=10, allow_redirects=False) as response:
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
    title = track["album"] if by_album else track["title"]
    artist = (track.get("album_artist") or track["artist"]) if by_album else track["artist"]
    if (not normalized(title) or normalized(artist) in ("", "unknown", "unknown artist")
            or (not by_album and normalized(artist) == "various artists")):
        return []

    def quote(value):
        return value.replace("\\", "\\\\").replace('"', '\\"')

    if by_album:
        response = musicbrainz_get("https://musicbrainz.org/ws/2/release-group", params={
            "query": f'releasegroup:"{quote(title)}" AND artist:"{quote(artist)}"',
            "fmt": "json", "limit": 15}, timeout=10)
        response.raise_for_status()
        groups = []
        for group in response.json().get("release-groups", []):
            credit = "".join((part.get("name") or part["artist"]["name"]) + part.get("joinphrase", "")
                             for part in group.get("artist-credit", []))
            if (album_key(group.get("title", ""), credit) != album_key(title, artist)
                    or group.get("primary-type") not in ("Album", "Single", "EP")
                    or group.get("secondary-types")):
                continue
            groups.append((group.get("first-release-date") or "9999", str(uuid.UUID(group["id"]))))
        return list(dict.fromkeys(key for _, key in sorted(groups)))[:3]

    response = musicbrainz_get(
        "https://musicbrainz.org/ws/2/recording",
        params={"query": f'recording:"{quote(title)}" AND artist:"{quote(artist)}"', "fmt": "json", "limit": 15},
        timeout=10,
    )
    response.raise_for_status()
    matches = []
    for rec in response.json().get("recordings", []):
        credit = "".join((part.get("name") or part["artist"]["name"]) + part.get("joinphrase", "")
                         for part in rec.get("artist-credit", []))
        if normalized(rec["title"]) != normalized(title) or normalized(credit) != normalized(artist):
            continue
        comment = normalized(rec.get("disambiguation", ""))
        if any(word in comment.split() and word not in normalized(title).split()
               for word in ("live", "cover", "remix", "karaoke", "instrumental", "acoustic", "demo", "edit")):
            continue
        if track["duration"] and (not rec.get("length") or abs(rec["length"]/1000-track["duration"]) > 8):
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
                track.setdefault("_archive_albums", {})[key] = album
            matches.append((kind != "Album", release.get("date") or "9999", key))
    # Limit archive requests while leaving room for singles without an album cover.
    ordered = sorted(matches)
    albums = list(dict.fromkeys(key for single, _, key in ordered if not single))
    singles = list(dict.fromkeys(key for single, _, key in ordered if single))
    return albums[:3] + singles[:2]


def download(key):
    url = f"https://coverartarchive.org/release-group/{key}/front-500"
    with requests.get(url, stream=True, timeout=10, headers={"User-Agent": "GoMusic/0.15 (LAN music player)"}) as response:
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

    def resolve_album(self, track):
        """Resolve metadata independently of image availability, retaining the same response for artwork."""
        if not track.get("album") and normalized(track["artist"]) not in ("", "unknown", "unknown artist"):
            with self.store.connect() as db:
                known = db.execute("""
                    SELECT album,album_artist,album_key FROM tracks
                    WHERE title=? COLLATE NOCASE AND artist=? COLLATE NOCASE AND album_key!=''
                      AND (?<=0 OR duration<=0 OR abs(duration-?)<=8)
                    GROUP BY album_key""", (track["title"], track["artist"],
                                            track["duration"], track["duration"])).fetchall()
            if len(known) == 1:
                track["album"], track["album_artist"] = known[0]["album"], known[0]["album_artist"]
        if track.get("album") or not self.online:
            return
        if (track.get("album_due") or 0) > time.time() and track["source"] not in ("refresh", "reset"):
            return
        track["_catalog_matches"] = {}
        for provider in ("deezer", "itunes"):
            try:
                matches = catalog_candidates(track, provider)
                track["_catalog_matches"][provider] = matches
                if matches:
                    track["album"], track["album_artist"] = matches[0][:2]
                    track["_album_provider"] = provider
                    return
            except (requests.RequestException, ValueError, TypeError) as exc:
                track["_album_error"] = exc
        try:
            track["_archive_keys"] = candidates(track)
            names = track.get("_archive_albums", {})
            for key in track["_archive_keys"]:
                if names.get(key):
                    track["album"] = names[key]
                    track["_album_provider"] = "archive"
                    track["_archive_keys"] = [k for k in track["_archive_keys"]
                                              if names.get(k) == track["album"]]
                    return
        except (requests.RequestException, ValueError, TypeError) as exc:
            track["_album_error"] = exc

    def resolve(self, track):
        if track.get("key") and track["source"] not in ("refresh", "reset"):
            return track["source"], track["key"], None
        path = (self.music / track["filename"]).resolve()
        if self.music in path.parents and path.is_file() and track["source"] != "refresh":
            try:
                images = embedded(path)
            except Exception:
                LOG.warning("Unreadable picture tag on track %s", track["id"])
                images = None
            if images:
                return "embedded", hashlib.sha256(images[0]).hexdigest(), images
        if track["source"] != "refresh":
            local = self.album_cover(track)
            if local:
                return local
        if self.online:
            errors = []
            providers = dict.fromkeys((track.get("_album_provider"), "deezer", "itunes", "archive"))
            for provider in providers:
                if not provider:
                    continue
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
                            return provider, key, None
                        data = download(key) if provider == "archive" else catalog_image(url, provider)
                        if data:
                            return provider, key, sizes(data)
                except (requests.RequestException, ValueError, TypeError) as exc:
                    errors.append(exc)
            if not track.get("album") and track.get("_album_error"):
                errors.append(track["_album_error"])
            if errors:
                raise errors[0]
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

    def save(self, track_id, source, key=None, images=None, token=None, retry=None, album=None, album_due=None):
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
            affected = [r[0] for r in db.execute("SELECT track_id FROM covers WHERE key=?", (key,))] if images else [track_id]
        if key or row["key"]:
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
                SELECT t.id,t.filename,t.artist,t.title,t.duration,t.album,t.album_artist,t.album_due,c.source,c.token,c.key,c.due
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

    def progress(self):
        with self.store.connect() as db:
            counts = dict(db.execute("""
                SELECT COUNT(*) total,
                       COUNT(*) FILTER (WHERE due IS NULL) found,
                       COUNT(*) FILTER (WHERE source='missing') missing,
                       COUNT(*) FILTER (WHERE source!='missing' AND due>?) delayed
                FROM available_covers""", (time.time(),)).fetchone())
        counts["pending"] = counts["total"] - counts["found"] - counts["missing"] - counts["delayed"]
        return dict(counts, current=self.current, available=self.available, online=self.online)

    def process(self):
        row = self.next_track()
        if not row:
            return False
        row = dict(row)
        original_album = row["album"], row["album_artist"]
        try:
            self.current = f"{row['title']} — {row['artist']}"
            self.resolve_album(row)
            if (row["due"] or 0) > time.time() and original_album == (row["album"], row["album_artist"]):
                source, key, images, retry = row["source"], row["key"], None, row["due"]
            else:
                source, key, images = self.resolve(row)
                retry = None if key else row.get("_album_due", time.time() + 7*86400)
        except Exception as exc:
            LOG.warning("Artwork lookup for track %s failed (%s)", row["id"], type(exc).__name__)
            source, key, images, retry = row["source"], row["key"], None, time.time() + 3600
        finally:
            self.current = None
        album = row["album"], row["album_artist"]
        album_due = None
        if not row["album"]:
            album_due = row["album_due"] if (row["album_due"] or 0) > time.time() else (
                time.time() + (3600 if row.get("_album_error") else 7*86400))
        if self.save(row["id"], source, key, images, row["token"], retry,
                     album=album if album != original_album else None, album_due=album_due) and album != original_album:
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
            except Exception:
                LOG.exception("Artwork worker failed")
            self.wake.wait(60)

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
