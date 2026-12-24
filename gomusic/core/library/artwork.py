"""Background cover matching. Never write to audio files or fetch from a client URL."""

import hashlib
import io
import logging
import sqlite3
import os
import re
import threading
import time
import unicodedata
import uuid

import requests
from flask import abort, jsonify, request, send_file
from mutagen.id3 import ID3, ID3NoHeaderError

from gomusic.core.library.artist_cache import musicbrainz_get

MAX_BYTES = 8 * 1024 * 1024
LOG = logging.getLogger(__name__)


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", value).casefold()))


def candidates(track):
    title, artist = track["title"], track["artist"]
    if not normalized(title) or normalized(artist) in ("", "unknown", "unknown artist", "various artists"):
        return []

    def quote(value):
        return value.replace("\\", "\\\\").replace('"', '\\"')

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
            matches.append((kind != "Album", release.get("date") or "9999", str(uuid.UUID(group["id"]))))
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

    def resolve(self, track):
        path = (self.music / track["filename"]).resolve()
        if self.music in path.parents and path.is_file() and track["source"] != "refresh":
            try:
                images = embedded(path)
            except Exception:
                LOG.warning("Unreadable picture tag on track %s", track["id"])
                images = None
            if images:
                return "embedded", hashlib.sha256(images[0]).hexdigest(), images
        if self.online:
            for key in candidates(track):
                with self.store.connect() as db:
                    if track["source"] != "refresh" and db.execute(
                            "SELECT 1 FROM cover_images WHERE key=?", (key,)).fetchone():
                        return "archive", key, None
                data = download(key)
                if data:
                    return "archive", key, sizes(data)
        return "missing", None, None

    def save(self, track_id, source, key=None, images=None, token=None, retry=None):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT token,key FROM covers WHERE track_id=?", (track_id,)).fetchone()
            if not row or (token and row["token"] != token):
                return False
            if images:
                db.execute("""INSERT INTO cover_images VALUES (?,?,?) ON CONFLICT(key)
                              DO UPDATE SET large=excluded.large,small=excluded.small""", (key, *images))
            if source == "refresh":
                key = row["key"]
            db.execute("UPDATE covers SET source=?, key=?, token=?, due=? WHERE track_id=?",
                       (source, key, uuid.uuid4().hex, retry, track_id))
        if key or row["key"]:
            self.socket.emit("artwork_changed", track_id)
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
                SELECT t.id,t.filename,t.artist,t.title,t.duration,c.source,c.token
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
                              candidate.due,candidate.track_id DESC LIMIT 1)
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
        try:
            self.current = f"{row['title']} — {row['artist']}"
            source, key, images = self.resolve(row)
            retry = None if key else time.time() + 7*86400
        except Exception as exc:
            LOG.warning("Artwork lookup for track %s failed (%s)", row["id"], type(exc).__name__)
            with self.store.connect() as db:
                db.execute("UPDATE covers SET due=? WHERE track_id=? AND token=?",
                           (time.time()+3600, row["id"], row["token"]))
            self.current = None
            if isinstance(exc, requests.RequestException):
                time.sleep(15)
            return True
        finally:
            self.current = None
        self.save(row["id"], source, key, images, row["token"], retry)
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
