"""Room-local LRCLIB backfill and host searches."""

import json
import logging
import queue
import re
import secrets
import threading
import time
from email.utils import parsedate_to_datetime

import requests

from gomusic import __version__
from gomusic.core.library.artwork import EDITION, normalized, search_terms, song_mismatch
from gomusic.core.library.files import file_key
from gomusic.core.library.lyrics import parse_lrc


WEEK = 7 * 86400


def rank(track, record):
    if not isinstance(record, dict) or record.get("instrumental"):
        return None, "instrumental or invalid record"
    title, artist, album = (record.get(k) or "" for k in ("trackName", "artistName", "albumName"))
    if not all(isinstance(v, str) for v in (title, artist, album)) or not title or not artist:
        return None, "invalid metadata"
    reason = song_mismatch(track, title, artist)
    if reason:
        return None, reason
    duration = record.get("duration")
    if type(duration) not in (int, float) or not 0 < duration <= 7200:
        return None, "invalid duration"
    delta = abs(duration - track["duration"])
    text = record.get("syncedLyrics")
    if not isinstance(text, str) or len(text.encode()) > 256 * 1024:
        return None, "missing timed lyrics"
    lines = parse_lrc(text, ordered=True)
    cues = [stamp for stamp, words in lines if words]
    if (len(cues) < 2 or lines[0][0] < 0 or lines[-1][0] > (track["duration"] + 2) * 1000
            or cues[-1] - cues[0] < track["duration"] * 200):
        return None, "invalid order or coverage"
    quality = 5 if cues[-1] >= track["duration"] * 600 else 2
    known = normalized(EDITION.sub("", track.get("album") or ""))
    same = bool(known and known == normalized(EDITION.sub("", album)))
    timing = 20 if delta <= 2 else 15 if delta <= 5 else 8 if delta <= 8 else 0
    score = 35 + 30 + timing + 10 * same + quality
    if delta > 8 or (delta > 5 and (not same or quality < 5)):
        score = min(score, 79)
    return dict(score=score, delta=round(delta, 3), text=text,
                label=" / ".join((title[:120], artist[:120], album[:120], str(duration)))), ""


class ProviderDelay(ValueError):
    pass


class LyricsWorker:
    def __init__(self, store, music_dir, socketio, room=None):
        self.room = room
        self.active_generation = self.generation = 0
        self.cooldown = float(store.setting("lyrics.cooldown", "0"))
        self.store = store
        self.music_dir = music_dir
        self.socketio = socketio
        self.contact = store.setting("lyrics.contact", "")
        self.pending = queue.PriorityQueue()
        self.next_request = 0
        self.searches = {}
        self.search_lock = threading.Lock()

    def configure(self, contact):
        if not isinstance(contact, str) or len(contact) > 200 or not contact.isascii():
            raise ValueError("Invalid LRCLIB contact")
        if contact and (not contact.isprintable() or not re.fullmatch(
            r"https://[\w.-]+\.[\w-]+(?:/[^\s()]*)?|[\w.+-]+@[\w.-]+\.[\w-]+", contact
        )):
            raise ValueError("Invalid LRCLIB contact")
        with self.search_lock:
            self.store.save_setting("lyrics.contact", contact)
            self.generation += 1
            self.contact = contact
            self.searches.clear()

    def _remember(self, track_id, **data):
        if len(self.searches) >= 8:
            del self.searches[next(iter(self.searches))]
        key = secrets.token_urlsafe(16)
        self.searches[key] = dict(track_id=track_id, **data)
        return key

    def search(self, track_id, query):
        with self.search_lock:
            if not self.contact:
                raise ValueError("Enable LRCLIB in Admin first.")
            key = self._remember(track_id, pending=True)
            self.pending.put((0, time.monotonic_ns(), track_id, self.contact, key, query))
            return key

    def results(self, track_id, key):
        with self.search_lock:
            item = self.searches.get(key)
            if item and item["track_id"] == track_id:
                return item.copy()

    def submit(self, track_id):
        contact = self.contact
        if contact:
            self.pending.put((1, time.monotonic_ns(), track_id, contact))

    def retry_missing(self):
        with self.store.connect() as db:
            db.execute("""UPDATE lyric_jobs SET due=0 WHERE state IN
                          ('missing','retry','suggested','unavailable')""")

    def progress(self, query, review):
        with self.store.connect() as db:
            counts = dict(db.execute("""SELECT state,count(*) FROM lyric_jobs
                JOIN available_tracks ON id=track_id GROUP BY state"""))
            rows = db.execute("""SELECT track_id,title,artist,state,attempts,reason,score,delta,due,updated
                FROM lyric_jobs JOIN available_tracks ON id=track_id
                WHERE (?=0 OR state IN ('review','suggested'))
                AND (title || ' ' || artist || ' ' || state || ' ' || reason) LIKE ?
                ORDER BY updated DESC,track_id LIMIT 100""", (review, "%" + query[:200] + "%"))
            return dict(provider="LRCLIB", counts=counts, cooldown=self.cooldown,
                        jobs=[dict(row) for row in rows])

    def review(self, track_id):
        with self.store.connect() as db:
            row = db.execute("""SELECT state,score,delta,reason,suggestion FROM lyric_jobs
                                WHERE track_id=? AND state IN ('review','suggested')""", (track_id,)).fetchone()
        if not row:
            return
        data = dict(row)
        raw = data.pop("suggestion")
        if raw and self.contact:
            match = json.loads(raw)
            with self.search_lock:
                if not self.contact:
                    return data
                choice = dict(label=match["label"], lines=parse_lrc(match["text"]))
                key = self._remember(track_id, pending=False, choices=[choice])
                data.update(key=key, choice=choice)
        return data

    def next_job(self):
        current = ((self.room.player_state or {}).get("track") or {}).get("track_id") if self.room else None
        with self.store.connect() as db:
            now = time.time()
            if current and db.execute("""SELECT 1 FROM lyric_jobs JOIN available_tracks ON id=track_id
                                         WHERE track_id=? AND due<=?""", (current, now)).fetchone():
                return current
            row = db.execute("""SELECT track_id FROM available_queue JOIN lyric_jobs USING(track_id)
                                WHERE due<=? ORDER BY position,id LIMIT 1""", (now,)).fetchone()
            if not row:
                row = db.execute("""SELECT track_id FROM lyric_jobs JOIN available_tracks ON id=track_id
                                    WHERE due<=? ORDER BY due,track_id LIMIT 1""", (now,)).fetchone()
            return row[0] if row else None

    def run(self):
        while True:
            try:
                self.process_next()
            except Exception:
                logging.exception("Lyrics queue unavailable")
                time.sleep(5)

    def process_next(self):
        try:
            item = self.pending.get_nowait()
        except queue.Empty:
            track_id = self.next_job() if self.contact and time.time() >= self.cooldown else None
            if track_id is None:
                try:
                    item = self.pending.get(timeout=5)
                except queue.Empty:
                    return
            else:
                item = (1, 0, track_id, self.contact)
        _, wake, track_id, contact, *search = item
        self.active_generation = self.generation
        try:
            if not contact or contact != self.contact:
                return
            if not search:
                if time.time() >= self.cooldown:
                    if wake:
                        track_id = self.next_job()
                    if track_id is not None:
                        self._download(track_id, contact)
            else:
                key, query = search
                if not self.results(track_id, key):
                    return
                records = self._request("search", {"q": query}, contact)
                if not isinstance(records, list):
                    raise ValueError("Search unavailable")
                choices = []
                for record in records[:20]:
                    if not isinstance(record, dict) or record.get("instrumental"):
                        continue
                    lines = self._lines(record.get("syncedLyrics"))
                    if lines:
                        label = " / ".join(str(record.get(k) or "")[:120] for k in
                                           ("trackName", "artistName", "albumName", "duration"))
                        choices.append({"label": label, "lines": lines})
                with self.search_lock:
                    if key in self.searches:
                        self.searches[key].update(pending=False, choices=choices)
        except Exception as error:
            if search:
                with self.search_lock:
                    if search[0] in self.searches:
                        self.searches[search[0]].update(pending=False, error="Search unavailable. Try again later.")
            else:
                raise
            logging.warning("Lyrics unavailable for track %s (%s)", track_id, type(error).__name__)

    def _download(self, track_id, contact):
        track = self.store.track(track_id)
        if not track:
            return
        song = self.music_dir / track["filename"]
        path = song.with_suffix(".lrc")
        with self.store.connect() as db:
            job = db.execute("SELECT due FROM lyric_jobs WHERE track_id=?", (track_id,)).fetchone()
        if not job or job[0] is None or job[0] > time.time():
            return
        match = original = None
        attempted = False
        self.reason = ""
        due = None
        try:
            if self.store.lyric_edit(track_id):
                state = "edited"
            elif path.exists() or path.is_symlink():
                state = "local"
            elif (not song.resolve().is_relative_to(self.music_dir) or not song.is_file()
                  or song.is_symlink() or not (original := file_key(song))):
                state, due = "unavailable", time.time() + 1800
            elif track["artist"] == "Unknown artist" or not 1 <= track["duration"] <= 3600:
                state = "metadata"
            else:
                attempted = True
                match = self._lookup(track, contact)
                if not match:
                    state, due = "missing", time.time() + WEEK
                elif match["score"] < 80:
                    state, due = "suggested", time.time() + WEEK
                else:
                    state = "review" if match["score"] < 90 else "matched"
        except (requests.RequestException, ValueError, OSError, RuntimeError) as error:
            state = "retry"
            due = self.cooldown if self.cooldown > time.time() else time.time() + 1800
            self.reason = str(error) if isinstance(error, ProviderDelay) else "lookup unavailable"

        with self.search_lock, self.store.connect() as db:
            if contact != self.contact or self.active_generation != self.generation:
                return
            db.execute("BEGIN IMMEDIATE")
            current = db.execute("SELECT * FROM available_tracks WHERE id=?", (track_id,)).fetchone()
            if not current or dict(current) != track:
                return
            if db.execute("SELECT 1 FROM lyric_edits WHERE track_id=?", (track_id,)).fetchone():
                state, due, match = "edited", None, None
            elif match:
                if (song.is_symlink() or not song.resolve().is_relative_to(self.music_dir)
                        or not song.is_file() or file_key(song) != original):
                    return
                if path.exists() or path.is_symlink():
                    state, due, match = "local", None, None
                elif state != "suggested":
                    try:
                        with path.open("x", encoding="utf-8", newline="\n") as output:
                            output.write(match["text"])
                    except FileExistsError:
                        state, match = "local", None
                    except OSError:
                        state, due = "retry", time.time() + 1800
                        self.reason = "cannot save lyrics"
            db.execute("""UPDATE lyric_jobs SET state=?,attempts=attempts+?,due=?,reason=?,
                          score=?,delta=?,suggestion=?,updated=? WHERE track_id=?""",
                       (state, attempted, due, self.reason, match and match["score"], match and match["delta"],
                        json.dumps(match) if state == "suggested" else None, time.time(), track_id))
        if state in ("matched", "review"):
            self.socketio.emit("lyrics_ready", track_id)

    def _lookup(self, track, contact):
        params = {"artist_name": track["artist"], "track_name": track["title"],
                  "duration": round(track["duration"])}
        requests_to_try = []
        if track.get("album"):
            requests_to_try.append(("get", dict(params, album_name=track["album"])))
        requests_to_try.extend([("get", params), ("search", {"q": " ".join(search_terms(track, False))})])
        candidates = {}
        self.reason = "no results"
        for endpoint, query in requests_to_try:
            if contact != self.contact or self.active_generation != self.generation:
                return
            records = self._request(endpoint, query, contact)
            if endpoint == "get":
                records = [records] if records else []
            if not isinstance(records, list):
                continue
            for record in records[:20]:
                match, reason = rank(track, record)
                if not match:
                    self.reason = reason
                    continue
                old = candidates.get(match["text"])
                if not old or old["score"] < match["score"]:
                    candidates[match["text"]] = match
            if candidates and max(c["score"] for c in candidates.values()) >= 90:
                break
        if candidates:
            best = sorted(candidates.values(), key=lambda c: -c["score"])
            match = best[0]
            self.reason = "check timing" if match["delta"] > 5 else ""
            if len(best) > 1 and best[1]["score"] == match["score"]:
                self.reason = "ambiguous matches"
                match["score"] = min(match["score"], 79)
            return match

    @staticmethod
    def _lines(text):
        if isinstance(text, str) and len(text.encode("utf-8")) <= 256 * 1024:
            return parse_lrc(text)

    def _request(self, endpoint, params, contact):
        time.sleep(max(0, self.next_request - time.monotonic()))
        if contact != self.contact or self.active_generation != self.generation or time.time() < self.cooldown:
            raise ProviderDelay("provider cooldown")
        headers = {"User-Agent": f"GoMusic/{__version__} ({contact})"}
        try:
            with requests.get("https://lrclib.net/api/" + endpoint, params=params, headers=headers,
                              timeout=(4, 12), stream=True, allow_redirects=False) as response:
                if response.status_code in (429, 503):
                    retry = response.headers.get("Retry-After", "").strip()
                    delay = 3600
                    if response.status_code == 429:
                        try:
                            delay = int(retry) if retry.isdecimal() else parsedate_to_datetime(retry).timestamp() - time.time()
                        except (ValueError, TypeError, OverflowError):
                            delay = 60
                    self.cooldown = time.time() + max(1, delay)
                    self.store.save_setting("lyrics.cooldown", str(self.cooldown))
                    raise ProviderDelay(f"HTTP {response.status_code}")
                if response.status_code == 404:
                    return
                if response.status_code != 200:
                    raise ValueError("Provider unavailable")
                raw = bytearray()
                for chunk in response.iter_content(16384):
                    raw.extend(chunk)
                    if len(raw) > 1024 * 1024:
                        return
        finally:
            self.next_request = max(self.next_request, time.monotonic() + 1)
        return json.loads(raw)
