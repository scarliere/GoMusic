"""Add Music, YouTube search, download queue and updater routes."""

import json
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from functools import wraps
from importlib.metadata import PackageNotFoundError, version
from urllib.parse import parse_qs, urlparse

from flask import jsonify, render_template, request

from gomusic.core.library.duplicates import matches
from gomusic.platforms import deno_path


def youtube_source_id(url: str) -> str:
    parsed = urlparse(url)
    if parsed.hostname == "youtu.be":
        return parsed.path.strip("/").split("/")[0]
    query_id = parse_qs(parsed.query).get("v", [""])[0]
    if query_id:
        return query_id
    parts = parsed.path.strip("/").split("/")
    return parts[1] if len(parts) > 1 and parts[0] in {"shorts", "embed"} else ""


def downloader_version():
    try:
        return version("yt-dlp")
    except PackageNotFoundError:
        return "not installed"


class DownloaderAccess:
    """Allow concurrent yt-dlp users while excluding updates and restarts."""

    def __init__(self):
        self.lock = threading.Lock()
        self.users = 0

    def uses_downloader(self, func):
        @wraps(func)
        def run(*args, **kwargs):
            with self.lock:
                self.users += 1
            try:
                return func(*args, **kwargs)
            finally:
                with self.lock:
                    self.users -= 1
        return run


def register_downloads(app, socketio, store, download_manager, access, request_is_host, require_host_admin):
    @app.get("/add")
    def add_music():
        return render_template("add.html", show_admin=request_is_host(), yt_dlp_version=downloader_version())

    @app.post("/api/downloads")
    def download_track():
        body = request.get_json(force=True)
        url = str(body.get("url", ""))
        parsed_url = urlparse(url)
        hostname = (parsed_url.hostname or "").lower()
        if parsed_url.scheme != "https" or not (
            hostname == "youtu.be" or hostname == "youtube.com" or hostname.endswith(".youtube.com")
        ):
            return jsonify({"error": "A valid YouTube URL is required"}), 400
        source_id = youtube_source_id(url)
        existing = store.track_for_source_id(source_id) if source_id else None
        if existing:
            return jsonify({"error": "Already downloaded", "track_id": existing["id"]}), 409
        title = str(body.get("title") or "YouTube song")[:300]
        if body.get("allow_duplicate") is not True and body.get("title"):
            duration = body.get("duration")
            candidate = {"title": title, "channel": str(body.get("channel") or "")[:150],
                         "duration": duration if isinstance(duration, (int, float)) and 0 < duration < 86400 else 0}
            match = next(matches(store.tracks(), candidate), None)
            if match:
                track, _, reason = match
                return jsonify(error="Possible duplicate", duplicate={
                    "title": track["title"], "artist": track["artist"], "duration": track["duration"],
                    "reason": reason,
                }), 409
        return jsonify(download_manager.enqueue(url, title)), 202

    @app.get("/api/downloads")
    def download_status():
        return jsonify(download_manager.snapshot())

    @app.get("/api/downloads/history")
    def download_history():
        return jsonify(download_manager.history())

    @app.post("/api/downloads/<job_id>/retry")
    def retry_download(job_id):
        job = download_manager.retry(job_id)
        if not job:
            return jsonify(error="Only failed downloads can be retried."), 409
        return jsonify(job), 202

    @app.post("/api/downloads/<job_id>/cancel")
    def cancel_download(job_id):
        if not download_manager.cancel(job_id):
            return jsonify(error="Only queued downloads can be cancelled."), 409
        return "", 204

    @app.delete("/api/downloads/<job_id>")
    def dismiss_download(job_id: str):
        if not download_manager.dismiss(job_id):
            return jsonify({"error": "Only completed or failed downloads can be dismissed"}), 409
        return "", 204

    # Cache only YouTube metadata. The library may change between identical searches.
    searches = OrderedDict()
    search_lock = threading.Lock()

    @app.get("/api/youtube/search")
    @access.uses_downloader
    def youtube_search():
        query = request.args.get("q", "").strip()
        if len(query) < 2 or len(query) > 150:
            return jsonify({"error": "Search must contain between 2 and 150 characters"}), 400
        key = " ".join(query.casefold().split())
        with search_lock:
            cached = searches.get(key)
            if cached and time.monotonic() < cached[0]:
                searches.move_to_end(key)
                videos = cached[1]
            else:
                videos = None
        if videos is not None:
            return search_response(videos)
        try:
            videos = search_youtube(query)
        except (OSError, subprocess.SubprocessError):
            return jsonify(error="YouTube search failed. Please try again."), 502
        if videos:
            with search_lock:
                searches[key] = (time.monotonic() + 300, videos)
                searches.move_to_end(key)
                if len(searches) > 64:
                    searches.popitem(last=False)
        return search_response(videos)

    def search_youtube(query):
        deno = deno_path()
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "yt_dlp",
                "--flat-playlist",
                "--dump-json",
                "--no-warnings",
                "--js-runtimes",
                f"deno:{deno}" if deno else "deno",
                "--remote-components",
                "ejs:npm",
                f"ytsearch12:{query} lyrics",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode:
            raise subprocess.CalledProcessError(result.returncode, "yt-dlp")
        videos = []
        for line in result.stdout.splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                continue
            video_id = item.get("id")
            if not video_id:
                continue
            title = str(item.get("title") or "Untitled")
            lower_title = title.lower()
            videos.append(
                {
                    "id": video_id,
                    "title": title,
                    "channel": item.get("channel") or item.get("uploader") or "YouTube",
                    "duration": item.get("duration") or 0,
                    "url": f"https://www.youtube.com/watch?v={video_id}",
                    "thumbnail": f"https://i.ytimg.com/vi/{video_id}/mqdefault.jpg",
                    "lyrics": "lyric" in lower_title,
                }
            )
        videos.sort(key=lambda video: not video["lyrics"])
        return videos

    def search_response(results):
        videos = [video.copy() for video in results]
        downloaded = store.tracks_for_source_ids([video["id"] for video in videos])
        for video in videos:
            track = downloaded.get(video["id"])
            video["downloaded"] = track is not None
            video["downloaded_track_id"] = track["id"] if track else None
        return jsonify(videos)

    @app.post("/api/admin/yt-dlp/update")
    def update_downloader():
        require_host_admin(csrf=True)
        if not access.lock.acquire(blocking=False):
            return jsonify(error="An update is already running. Try again shortly."), 409
        try:
            if access.users or any(
                job["status"] in {"queued", "downloading", "processing"} for job in download_manager.snapshot()
            ):
                return jsonify(error="Wait for downloads, searches and metadata lookups to finish."), 409
            subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade",
                            "--disable-pip-version-check", "--retries", "1", "yt-dlp[default]"],
                           check=True, timeout=180, capture_output=True)
            installed = subprocess.run([sys.executable, "-m", "yt_dlp", "--version"],
                                       check=True, timeout=30, capture_output=True, text=True).stdout.strip()
            with search_lock:
                searches.clear()
            socketio.emit("downloader_version", installed)
            return jsonify(version=installed)
        except (OSError, subprocess.SubprocessError):
            app.logger.exception("yt-dlp update failed")
            return jsonify(error="Update failed. Check the host internet connection and pip installation."), 502
        finally:
            access.lock.release()
