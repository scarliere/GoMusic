"""Explicit, short-lived lyric timing jobs. Providers return one start per input line."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import threading


def tuning_home():
    return Path(os.environ.get("GOMUSIC_TUNING_HOME", Path.home() / ".gomusic-tuning")).expanduser().resolve()


def interpreter():
    return tuning_home() / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def installed():
    return interpreter().is_file() and (tuning_home() / "model/model.bin").is_file()


def stable_ts(path, words):
    if not installed():
        raise ValueError("Set up stable-ts on the host first.")
    result = subprocess.run(
        [str(interpreter()), "-I", str(Path(__file__).with_name("stable_provider.py")),
         str(tuning_home() / "model"), str(path)],
        input=json.dumps(words), text=True, encoding="utf8", capture_output=True,
        timeout=600, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(result.stdout)


PROVIDERS = {"stable-ts": stable_ts}


def audio_key(path):
    stat = path.stat()
    return path, stat.st_size, stat.st_mtime_ns


class TuningQueue:
    def __init__(self, music_dir):
        self.music_dir = music_dir
        self.jobs = {}
        self.lock = threading.Lock()
        self.running = False

    def audio(self, track):
        path = (self.music_dir / track["filename"]).resolve()
        if not path.is_relative_to(self.music_dir) or path.suffix.lower() != ".mp3" or not path.is_file():
            raise ValueError("Local MP3 unavailable.")
        return audio_key(path)

    def submit(self, track, data, provider):
        words = [text for _, text in data["lines"] if text.strip()]
        if not words:
            raise ValueError("Save timed lyrics for this song first.")
        if len(words) > 1000 or (track["duration"] or 0) > 1200:
            raise ValueError("The test module supports up to 20 minutes and 1,000 lines.")
        audio = self.audio(track)
        with self.lock:
            if track["id"] in self.jobs:
                raise ValueError("Already tagged. Dismiss the previous result to retry.")
            if len(self.jobs) >= 32:
                raise ValueError("Review or dismiss previous tags first (32 maximum).")
            self.jobs[track["id"]] = dict(
                title=track["title"], artist=track["artist"], provider=provider, state="Queued",
                key=secrets.token_hex(12), audio=audio, words=words, duration=track["duration"],
                signature=data["signature"], revision=data["revision"])
            if not self.running:
                self.running = True
                threading.Thread(target=self.run, daemon=True, name="lyric-tuning").start()

    def run(self):
        while True:
            with self.lock:
                job = next((j for j in self.jobs.values() if j["state"] == "Queued"), None)
                if not job:
                    self.running = False
                    return
                job["state"] = "Aligning"
            try:
                stamps = PROVIDERS[job["provider"]](job["audio"][0], job["words"])
                if (not isinstance(stamps, list) or len(stamps) != len(job["words"])
                        or any(type(t) is not int or t < 0 or t >= (job["duration"] or 1200)*1000 for t in stamps)
                        or any(a >= b for a, b in zip(stamps, stamps[1:]))):
                    state = "Incomplete timing. Keep existing lyrics."
                else:
                    state = "Review"
            except subprocess.TimeoutExpired:
                state = "Timed out after ten minutes. Keep existing lyrics."
            except Exception:
                state = "Failed. Check audio, FFmpeg and provider setup."
            with self.lock:
                job["state"] = state
                if state == "Review":
                    job["lines"] = list(zip(stamps, job["words"]))

    def summary(self):
        with self.lock:
            return [dict(id=i, **{k: j[k] for k in ("title", "artist", "provider", "state", "key")})
                    for i, j in self.jobs.items()]

    def dismiss(self, track_id, key):
        with self.lock:
            job = self.jobs.get(track_id)
            if job and job["state"] != "Aligning" and key == job["key"]:
                del self.jobs[track_id]

    def suggestion(self, track, data):
        with self.lock:
            job = self.jobs.get(track["id"])
            if not job or job["state"] != "Review":
                return None
        try:
            valid = (job["revision"] == data["revision"] and job["signature"] == data["signature"]
                     and job["audio"] == self.audio(track))
        except (OSError, ValueError):
            valid = False
        if valid:
            return dict(key=job["key"], label=job["provider"] + " timing", lines=job["lines"])
        with self.lock:
            job["state"] = "Song or lyrics changed. Tag again."
