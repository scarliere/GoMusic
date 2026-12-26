"""GoMusic Flask application."""

import argparse
import os
import secrets
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

from filelock import FileLock, Timeout
from flask import Flask, abort, jsonify, render_template, request
from flask_socketio import SocketIO

from gomusic.platforms import deno_path, javascript_runtime_available, ffmpeg_available
from gomusic import __version__
from gomusic.updates import register_updates
from gomusic.admin_routes import register_admin_controls, register_admin_session, register_restart
from gomusic.core.library.artwork import Artwork
from gomusic.core.library.files import scan_library
from gomusic.platforms.macos.bluetooth import BluetoothManager
from gomusic.core.downloads.manager import DownloadManager
from gomusic.core.downloads.lyrics import LyricsWorker
from gomusic.download_routes import DownloaderAccess, downloader_version, register_downloads, youtube_source_id
from gomusic.history_routes import register_history
from gomusic.host_audio import register_audio
from gomusic.library_routes import register_library
from gomusic.lyrics_routes import register_lyrics
from gomusic.playback_events import register_playback_events
from gomusic.playlists import register_playlists
from gomusic.prayer_routes import register_prayer_routes
from gomusic.queue_routes import register_queue
from gomusic.room import invitations, register_room
from gomusic.core.network import available_port, client_ip, host_addresses, is_host_address, is_lan_address, normalized_ip, resolve_mac
from gomusic.core.playback.ownership import PlaybackRoom
from gomusic.core.playback.prayer import PrayerScheduler
from gomusic.core.storage.store import Store


ADMIN_PASSWORD_HASH = None  # Only the portable launcher supplies a fallback.


def youtube_download_commands(base_command: list[str]) -> list[list[str]]:
    """Return isolated YouTube client attempts for transient GVS 403 responses."""
    ipv4_command = [*base_command[:-1], "--force-ipv4", base_command[-1]]
    return [
        ipv4_command,
        [*ipv4_command[:-1], "--extractor-args", "youtube:player_client=android_vr", ipv4_command[-1]],
        [*ipv4_command[:-1], "--extractor-args", "youtube:player_client=web_embedded", ipv4_command[-1]],
    ]


def data_root(data_dir):
    return (data_dir or Path(os.environ.get("GOMUSIC_DATA", Path.home() / ".gomusic"))).expanduser().resolve()


def create_app(data_dir: Path | None = None, testing: bool = False, *,
               host: str = "0.0.0.0", port: int = 5555, full_rescan: bool = False) -> tuple[Flask, SocketIO]:
    root = data_root(data_dir)
    music_dir = root / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    database = root / "gomusic.db"
    fresh_room = not database.exists()
    store = Store(database)
    if fresh_room:
        store.save_setting("audio.setup", "pending")
        if not (root / ".admin").exists():
            store.save_setting("admin.password", "")
    scan_library(store, music_dir, full=full_rescan)

    secret_path = root / ".session-key"
    if not secret_path.exists():
        secret_path.write_text(secrets.token_hex(32), encoding="ascii")
        try:
            secret_path.chmod(0o600)
        except OSError:
            pass
    app = Flask(__name__, static_folder="web/static", template_folder="web/templates")
    app.config.update(TESTING=testing, MAX_CONTENT_LENGTH=200 * 1024 * 1024,
                      SECRET_KEY=secret_path.read_text(encoding="ascii").strip(),
                      SESSION_COOKIE_NAME=f"gomusic_{port}", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict",
                      PERMANENT_SESSION_LIFETIME=8 * 60 * 60)
    socketio = SocketIO(app, async_mode="threading")
    playback_room = PlaybackRoom(store)
    started = time.monotonic()
    artwork = Artwork(store, music_dir, socketio, playback_room)
    artwork.register(app)
    restarting = threading.Event()
    verified_host_addresses = host_addresses()

    def request_is_host() -> bool:
        return is_host_address(request.remote_addr, verified_host_addresses)

    access = DownloaderAccess()
    resolve_track, flush_pending_tags = register_library(
        app, socketio, store, music_dir, playback_room, artwork, access, request_is_host
    )

    @access.uses_downloader
    def perform_download(job, update) -> int:
        source_id = youtube_source_id(job.url)
        existing = store.track_for_source_id(source_id) if source_id else None
        if existing:
            return int(existing["id"])
        if downloader_version() == "not installed":
            raise RuntimeError("Install yt-dlp from Admin to enable downloads.")
        deno = deno_path()
        if not deno or not javascript_runtime_available() or not ffmpeg_available():
            raise RuntimeError("Downloads need FFmpeg, FFprobe and Deno 2.3+. Install the tools and retry.")
        template = str(music_dir / "%(title).180B [%(id)s].%(ext)s")
        command = [
            sys.executable, "-m", "yt_dlp", "--no-playlist", "--newline",
            "--progress-template", "download:GOMUSIC:%(progress._percent_str)s|%(progress._speed_str)s|%(progress._eta_str)s",
            "--js-runtimes", f"deno:{deno}", "--remote-components", "ejs:npm",
            "-x", "--audio-format", "mp3", "--audio-quality", "0", "-o", template, job.url,
        ]
        error = "Download failed"
        candidates = youtube_download_commands(command)
        client = 0
        network_retries = 0
        while True:
            candidate = candidates[client]
            process = subprocess.Popen(candidate, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            output: list[str] = []
            assert process.stdout is not None
            for line in process.stdout:
                output.append(line)
                if "GOMUSIC:" not in line:
                    continue
                percent, speed, eta = (line.split("GOMUSIC:", 1)[1].strip().split("|") + ["", ""])[:3]
                try:
                    progress = float(percent.strip().removesuffix("%"))
                except ValueError:
                    progress = 0
                update(progress=progress, speed=speed.strip(), eta=eta.strip())
            if process.wait() == 0:
                break
            error = next((line.split("ERROR:", 1)[1].strip() for line in reversed(output) if "ERROR:" in line), "Download failed")
            if "HTTP Error 403" in error and client + 1 < len(candidates):
                client += 1
                update(progress=0, speed="Retrying with a compatible YouTube client…", eta="")
            elif network_retries < 2 and any(marker in error.lower() for marker in (
                "timed out", "timeout", "connection reset", "temporary failure", "failed to resolve",
                "network is unreachable", "http error 502", "http error 503", "http error 504",
            )):
                network_retries += 1
                delay = 2 ** network_retries
                update(speed=f"Network problem. Retrying in {delay}s ({network_retries}/2)", eta="")
                time.sleep(delay)
            else:
                raise RuntimeError(error)
        update(status="processing", progress=100, speed="", eta="")
        scan_library(store, music_dir)
        socketio.emit("queue_changed", store.queue())
        track = store.track_for_source_id(source_id)
        if track is None:
            raise RuntimeError("MP3 downloaded, but the library track could not be identified")
        store.update_source(track["id"], source_id, job.url)
        track = store.track(track["id"])
        resolve_track(track)
        artwork.new_track(track["id"])
        socketio.emit("library_changed")
        return int(track["id"])

    lyric_worker = LyricsWorker(store, music_dir, socketio, playback_room)
    app.extensions["lyrics_worker"] = lyric_worker
    download_manager = DownloadManager(
        perform_download, lambda jobs: socketio.emit("downloads_changed", jobs),
        store=store, on_complete=lyric_worker.submit,
    )
    prayer_scheduler = PrayerScheduler(store, playback_room, socketio)
    bluetooth_manager = BluetoothManager(store, playback_room, socketio)
    app.extensions["prayer_scheduler"] = prayer_scheduler
    app.extensions["bluetooth_manager"] = bluetooth_manager
    if not testing:
        socketio.start_background_task(lyric_worker.run)
        socketio.start_background_task(artwork.run)
        socketio.start_background_task(prayer_scheduler.run)
        socketio.start_background_task(bluetooth_manager.monitor)

    @app.before_request
    def lan_only():
        if restarting.is_set() and request.method != "GET":
            return jsonify(error="GoMusic is restarting."), 503
        if not testing and not is_lan_address(client_ip(request.remote_addr)):
            abort(403, "GoMusic is available only on the local network")

    urls = invitations(host, port, verified_host_addresses)
    # A loopback-only listener has no invitation URL, but can still show the host's LAN IP.
    display_urls = (urls or invitations("0.0.0.0", port, verified_host_addresses)
                    or invitations("::", port, verified_host_addresses))
    host_display_ip = urlparse(display_urls[0]).hostname if display_urls else None
    portable = root / ".admin"
    password_hash = portable.read_text(encoding="ascii").strip() if portable.is_file() else ADMIN_PASSWORD_HASH
    require_host_admin, admin_setup = register_admin_session(app, request_is_host, password_hash, store)
    forget_guest = register_room(app, socketio, store, request_is_host, require_host_admin, urls, playback_room)
    app.config["GUEST_URLS"] = urls
    setup_token, finish_audio_setup = register_audio(
        app, store, bluetooth_manager, request_is_host, require_host_admin
    )

    broadcast_ownership = register_playback_events(
        socketio, store, playback_room, bluetooth_manager,
        request_is_host=request_is_host, forget_guest=forget_guest, flush_pending_tags=flush_pending_tags,
    )
    register_queue(app, socketio, store, playback_room)
    register_admin_controls(
        app, socketio, store, require_host_admin, started=started, artwork=artwork,
        playback_room=playback_room, bluetooth_manager=bluetooth_manager, broadcast_ownership=broadcast_ownership,
    )
    register_updates(app, store, require_host_admin, root, port, restarting, access, download_manager)
    register_restart(app, socketio, require_host_admin, restarting, access, download_manager)
    register_lyrics(app, socketio, store, music_dir, request_is_host, lyric_worker, require_host_admin)
    register_history(app, store, request_is_host)
    register_playlists(app, socketio, store, request_is_host)
    register_prayer_routes(app, socketio, store, prayer_scheduler, request_is_host)
    register_downloads(app, socketio, store, download_manager, access, request_is_host, require_host_admin)

    @app.get("/")
    def index():
        return render_template("index.html", version=__version__, show_admin=request_is_host(), audio_setup=setup_token(),
                               admin_setup=admin_setup(), room_path=root, guest_urls=urls, local_port=port)

    @app.post("/api/devices")
    def register_device():
        body = request.get_json(force=True)
        device_id = str(body.get("id") or uuid.uuid4())
        device_name = str(body.get("name") or "Guest")
        ip = client_ip(request.remote_addr)
        store.register_device(device_id, device_name, ip, resolve_mac(ip), request.user_agent.string)
        finish_audio_setup()
        if playback_room.rename_device(device_id, device_name):
            broadcast_ownership()
        display_ip = ip
        if host_display_ip and request_is_host() and normalized_ip(ip) in {"127.0.0.1", "::1"}:
            display_ip = host_display_ip
        return jsonify(id=device_id, ip=ip, display_ip=display_ip)

    return app, socketio


def main(*, on_start=None) -> None:
    parser = argparse.ArgumentParser(description="GoMusic collaborative LAN player")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--full-rescan", action="store_true", help="Read every MP3 at startup, including unchanged files")
    parser.add_argument("--next-port", action="store_true", help="Use the next free port if busy")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Choose a port between 1 and 65535.")
    root = data_root(args.data_dir)
    if not (root / "gomusic.db").exists():
        for location in {Path.home() / ".gomusic", Path.cwd() / ".pilot-data",
                         Path.home() / "Library/Application Support/GoMusic"}:
            if location.resolve() != root and (location / "gomusic.db").is_file():
                print(f"Existing room found at {location}. To reuse it, launch with --data-dir \"{location}\".")
    print(f"Opening {'existing' if (root / 'gomusic.db').exists() else 'new'} room at {root}")
    root.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(root / ".server.lock", timeout=0):
            port = available_port(args.host, args.port)
            if port != args.port and not args.next_port:
                message = f"Port {args.port} is busy. Use port {port} instead?"
                if not sys.stdin or not sys.stdin.isatty() or input(message + " [y/N] ").lower() not in ("y", "yes"):
                    parser.error(f"Port {args.port} is busy. Try --port {port} or --next-port.")
            app, socketio = create_app(root, host=args.host, port=port, full_rescan=args.full_rescan)
            app.config["ALLOW_RESTART"] = True
            print(f"GoMusic data directory: {root}", flush=True)
            if args.host in {"0.0.0.0", "127.0.0.1", "localhost"}:
                print(f"Host player: http://localhost:{port}/", flush=True)
            for url in app.config["GUEST_URLS"]:
                print(f"Guest link: {url}", flush=True)
            if on_start:
                on_start(port)
            socketio.run(app, host=args.host, port=port, allow_unsafe_werkzeug=True)
    except Timeout:
        parser.error(f"GoMusic already uses {root}. Choose a separate --data-dir for another room.")
    except OSError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
