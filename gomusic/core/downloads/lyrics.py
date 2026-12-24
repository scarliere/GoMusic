"""Optional LRCLIB lookups after music downloads finish."""

import json
import secrets
import threading
import logging
import queue
import re
import time

import requests

from gomusic import __version__
from gomusic.core.library.files import file_key
from gomusic.core.library.lyrics import parse_lrc


class LyricsWorker:
    def __init__(self, store, music_dir, socketio):
        self.store = store
        self.music_dir = music_dir
        self.socketio = socketio
        self.contact = store.setting("lyrics.contact", "")
        self.pending = queue.SimpleQueue()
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
        self.store.save_setting("lyrics.contact", contact)
        with self.search_lock:
            self.contact = contact
            self.searches.clear()

    def search(self, track_id, query):
        with self.search_lock:
            if not self.contact:
                raise ValueError("Enable LRCLIB in Admin first.")
            if len(self.searches) >= 8:
                del self.searches[next(iter(self.searches))]
            key = secrets.token_urlsafe(16)
            self.searches[key] = {"track_id": track_id, "pending": True}
            self.pending.put((track_id, self.contact, key, query))
            return key

    def results(self, track_id, key):
        with self.search_lock:
            item = self.searches.get(key)
            if item and item["track_id"] == track_id:
                return item.copy()

    def submit(self, track_id):
        contact = self.contact
        if contact:
            self.pending.put((track_id, contact))

    def run(self):
        while True:
            self.process_next()

    def process_next(self):
        track_id, contact, *search = self.pending.get()
        try:
            delay = self.next_request - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            if contact != self.contact:
                return
            if not search:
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
            logging.warning("Lyrics unavailable for track %s (%s)", track_id, type(error).__name__)

    def _download(self, track_id, contact):
        track = self.store.track(track_id)
        if not track or track["artist"] == "Unknown artist" or not 1 <= track["duration"] <= 3600:
            return
        song = self.music_dir / track["filename"]
        path = song.with_suffix(".lrc")
        if (not song.resolve().is_relative_to(self.music_dir) or not song.is_file()
                or song.is_symlink() or path.exists() or path.is_symlink()):
            return
        original = file_key(song)
        text = self._lookup(track, contact)
        if not text or self.contact != contact or self.store.track(track_id) != track:
            return
        if not song.resolve().is_relative_to(self.music_dir) or file_key(song) != original:
            return
        # A manual file may have appeared during the lookup.
        with path.open("x", encoding="utf-8", newline="\n") as output:
            output.write(text)
        self.socketio.emit("lyrics_ready", track_id)

    def _lookup(self, track, contact):
        params = {"artist_name": track["artist"], "track_name": track["title"],
                  "duration": round(track["duration"])}
        record = self._request("get", params, contact)
        if not isinstance(record, dict) or record.get("instrumental"):
            return
        for field, key in (("trackName", "title"), ("artistName", "artist")):
            value = record.get(field)
            if not isinstance(value, str) or value.strip().casefold() != track[key].strip().casefold():
                return
        duration = record.get("duration")
        if not isinstance(duration, (int, float)) or not abs(duration - track["duration"]) <= 2:
            return
        text = record.get("syncedLyrics")
        if self._lines(text):
            return text

    @staticmethod
    def _lines(text):
        if isinstance(text, str) and len(text.encode("utf-8")) <= 256 * 1024:
            return parse_lrc(text)

    def _request(self, endpoint, params, contact):
        headers = {"User-Agent": f"GoMusic/{__version__} ({contact})"}
        try:
            with requests.get("https://lrclib.net/api/" + endpoint, params=params, headers=headers,
                              timeout=(4, 12), stream=True, allow_redirects=False) as response:
                if response.status_code == 429:
                    retry = response.headers.get("Retry-After", "")
                    self.next_request = time.monotonic() + (int(retry) if retry.isdecimal() else 60)
                    return
                if response.status_code != 200:
                    return
                raw = bytearray()
                for chunk in response.iter_content(16384):
                    raw.extend(chunk)
                    if len(raw) > 1024 * 1024:
                        return
        finally:
            self.next_request = max(self.next_request, time.monotonic() + 1)
        return json.loads(raw)
