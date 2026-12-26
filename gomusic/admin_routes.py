"""Host-only Admin sessions, room controls and guarded server restart."""

import ipaddress
import os
import secrets
import shutil
import sys
import threading
import time
from urllib.parse import urlsplit

from flask import abort, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from gomusic.core.network import client_ip
from gomusic.download_routes import downloader_version


def register_admin_session(app, request_is_host, password_hash, store):
    """Return the same room-local access check for all privileged routes."""
    login_attempts: dict[str, list[float]] = {}
    login_lock = threading.Lock()

    password_hash = store.setting("admin.password", password_hash)
    setup_token = secrets.token_urlsafe(32)

    def admin_setup():
        if (not password_hash and request_is_host() and ipaddress.ip_address(request.remote_addr).is_loopback
                and urlsplit(request.host_url).hostname in {"localhost", "127.0.0.1", "::1"}):
            return setup_token
        return ""

    @app.post("/api/host/admin-setup")
    def create_password():
        nonlocal password_hash
        with login_lock:
            token = admin_setup()
            if not token or not secrets.compare_digest(
                request.headers.get("X-GoMusic-Setup", "").encode(), token.encode()
            ):
                abort(403)
            data = request.get_json()
            password = data.get("password") if isinstance(data, dict) else None
            if not isinstance(password, str) or not 8 <= len(password.strip()) <= 128 or len(password) > 128:
                return jsonify(error="Use 8 to 128 characters."), 400
            digest = generate_password_hash(password)
            store.save_setting("admin.password", digest)
            password_hash = digest
        return "", 204

    def require_host_admin(csrf: bool = False) -> None:
        if not request_is_host():
            abort(403, "Admin is available only on the GoMusic server")
        if not session.get("admin_authenticated"):
            abort(401, "Admin login required")
        if csrf and not secrets.compare_digest(str(request.headers.get("X-GoMusic-CSRF", "")),
                                               str(session.get("admin_csrf", ""))):
            abort(403, "Invalid admin security token")

    @app.get("/admin")
    def admin_page():
        if not request_is_host():
            abort(403, "Admin is available only on the GoMusic server")
        return render_template("admin.html", show_admin=True)

    @app.get("/api/host-capabilities")
    def host_capabilities():
        return jsonify({"is_host": request_is_host(),
                        "admin_authenticated": bool(request_is_host() and session.get("admin_authenticated"))})

    @app.get("/api/admin/session")
    def admin_session_status():
        if not request_is_host():
            abort(403)
        return jsonify({"authenticated": bool(session.get("admin_authenticated")),
                        "csrf": session.get("admin_csrf") if session.get("admin_authenticated") else None})

    @app.post("/api/admin/session")
    def admin_login():
        if not request_is_host():
            abort(403)
        now, ip = time.monotonic(), client_ip(request.remote_addr)
        with login_lock:
            attempts = [stamp for stamp in login_attempts.get(ip, []) if now - stamp < 900]
            login_attempts[ip] = attempts
            if len(attempts) >= 5:
                return jsonify({"error": "Too many failed attempts. Try again later."}), 429
        password = str((request.get_json(silent=True) or {}).get("password", ""))
        if not password_hash or not check_password_hash(password_hash, password):
            with login_lock:
                login_attempts[ip].append(now)
            return jsonify({"error": "Incorrect password"}), 401
        with login_lock:
            login_attempts.pop(ip, None)
        session.clear()
        session.permanent = True
        session["admin_authenticated"] = True
        session["admin_csrf"] = secrets.token_urlsafe(32)
        return jsonify({"authenticated": True, "csrf": session["admin_csrf"]})

    @app.delete("/api/admin/session")
    def admin_logout():
        require_host_admin(csrf=True)
        session.clear()
        return "", 204

    return require_host_admin, admin_setup


def register_admin_controls(app, socketio, store, require_host_admin, *, started, artwork,
                            playback_room, bluetooth_manager, broadcast_ownership):
    @app.get("/api/admin/duplicates")
    def admin_duplicates():
        require_host_admin()
        return jsonify(store.duplicate_pairs()), 200, {"Cache-Control": "no-store"}

    @app.get("/api/admin/library-health")
    def library_health():
        require_host_admin()
        return jsonify(store.library_health()), 200, {"Cache-Control": "no-store"}

    @app.put("/api/admin/duplicates/<int:first>/<int:second>")
    def review_duplicate(first, second):
        require_host_admin(csrf=True)
        body = request.get_json()
        choices = ("left", "right", "both", "pending")
        if (not 0 < first < second < 2**63 or not isinstance(body, dict)
                or body.get("choice") not in choices or body.get("previous") not in choices
                or not isinstance(body.get("signature"), str)):
            return jsonify(error="Invalid duplicate review."), 400
        if not store.review_duplicate(first, second, body["signature"], body["previous"], body["choice"]):
            return jsonify(error="Songs or review changed. Scan again before saving."), 409
        return "", 204

    @app.route("/api/admin/lyrics", methods=["GET", "POST"])
    def admin_lyrics():
        require_host_admin(csrf=request.method == "POST")
        worker = app.extensions["lyrics_worker"]
        if "jobs" in request.args:
            if request.method == "POST":
                worker.retry_missing()
            return jsonify(worker.progress(request.args.get("q", ""), "review" in request.args)), 200, {"Cache-Control": "no-store"}
        if request.method == "POST":
            data = request.get_json()
            contact = data.get("contact") if isinstance(data, dict) else None
            try:
                worker.configure(contact)
            except ValueError:
                return jsonify(error="Use a public contact email or HTTPS project URL, or leave blank to disable."), 400
        return jsonify(contact=worker.contact), 200, {"Cache-Control": "no-store"}

    @app.get("/api/admin/artwork")
    def admin_artwork():
        require_host_admin()
        stats = artwork.progress()
        if "log" in request.args:
            before = request.args.get("before", type=int)
            if before is not None and not 0 < before < 2**63:
                abort(400)
            stats["log"] = artwork.history(request.args["log"].strip()[:200], before)
        return jsonify(stats), 200, {"Cache-Control": "no-store"}

    @app.get("/api/admin/playback-diagnostics")
    def playback_diagnostics():
        require_host_admin()
        return jsonify(playback_room.diagnostics()), 200, {"Cache-Control": "no-store"}

    @app.get("/api/admin/player")
    def admin_player():
        require_host_admin()
        return jsonify(devices=playback_room.devices(), prefer_host=playback_room.prefer_host,
                       uptime=int(time.monotonic() - started), free_bytes=shutil.disk_usage(store.path.parent).free,
                       tracks=len(store.tracks()), prayer_locked=playback_room.prayer_locked,
                       downloader=downloader_version())

    @app.post("/api/admin/player")
    def manage_player():
        require_host_admin(csrf=True)
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            abort(400)
        if isinstance(body.get("prefer_host"), bool):
            playback_room.set_preference(body["prefer_host"])
        elif isinstance(body.get("sid"), str):
            if not playback_room.promote(body["sid"]):
                return jsonify(error="This player has disconnected."), 409
        else:
            abort(400)
        broadcast_ownership()
        socketio.emit("bluetooth_status", bluetooth_manager.refresh_status())
        return admin_player()

    @app.get("/api/admin/bluetooth")
    def admin_bluetooth():
        require_host_admin()
        try:
            devices = bluetooth_manager.paired_devices()
            outputs = bluetooth_manager.outputs()
            error = None
        except Exception as caught:
            devices, outputs, error = [], [], str(caught)
        return jsonify({"devices": devices, "outputs": outputs, "target": bluetooth_manager.target(),
                        "status": bluetooth_manager.refresh_status(), "error": error})

    @app.post("/api/admin/bluetooth/target")
    def admin_bluetooth_target():
        require_host_admin(csrf=True)
        body = request.get_json(force=True)
        try:
            status = bluetooth_manager.configure(str(body.get("address", "")), body.get("output_name"))
        except (ValueError, RuntimeError) as error:
            return jsonify({"error": str(error)}), 400
        socketio.emit("bluetooth_status", status)
        accepted, message = bluetooth_manager.request_from_admin()
        if accepted:
            socketio.start_background_task(bluetooth_manager.reconnect)
        return jsonify({"status": bluetooth_manager.status(), "started": accepted, "message": message})


def register_restart(app, socketio, require_host_admin, restarting, access, download_manager):
    @app.post("/api/admin/restart")
    def restart_server():
        require_host_admin(csrf=True)
        if not app.config.get("ALLOW_RESTART"):
            return jsonify(error="Restart is available only from the GoMusic launcher."), 409
        if not access.lock.acquire(blocking=False):
            return jsonify(error="Wait for the downloader update to finish."), 409
        try:
            if restarting.is_set() or access.users or download_manager.pending.unfinished_tasks:
                return jsonify(error="Server busy. Try again after downloads and searches finish."), 409
            restarting.set()
        finally:
            access.lock.release()

        def restart():
            time.sleep(1)
            try:
                os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])
            except OSError:
                restarting.clear()
                app.logger.exception("Restart failed")

        socketio.start_background_task(restart)
        return "", 202
