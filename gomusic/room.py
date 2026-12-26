"""Room identity, host invitations and optional guest access."""
import base64
import io
import ipaddress
import json
import re
import secrets
import threading
import time

import qrcode
from flask import abort, jsonify, redirect, render_template, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash

from gomusic.core.network import is_lan_address


def invitations(host, port, addresses):
    candidates = addresses if host in ("0.0.0.0", "::") else {host}
    urls = []
    for address in sorted(candidates):
        if not is_lan_address(address):
            continue
        ip = ipaddress.ip_address(address)
        if ip.is_loopback or ip.is_unspecified or ip.is_link_local or ip.is_multicast:
            continue
        if (host == "0.0.0.0" and ip.version != 4) or (host == "::" and ip.version != 6):
            continue
        hostname = f"[{ip}]" if ip.version == 6 else str(ip)
        urls.append(f"http://{hostname}:{port}/")
    return urls


def register_room(app, socketio, store, is_host, require_admin, urls, playback_room):
    room = json.loads(store.setting("room.config", '{"name":"GoMusic"}'))
    prayer = app.extensions["prayer_scheduler"]
    app.jinja_env.globals["prayer_active"] = lambda: prayer.active
    guests = set()
    attempts = {}
    lock = threading.Lock()
    app.jinja_env.globals["room_name"] = room["name"]

    def admitted():
        current = room
        return is_host() or not current.get("hash") or session.get("room_key") == current["key"]

    @app.before_request
    def require_pin():
        if request.endpoint in {"static", "join_room"} or admitted():
            return
        if request.path.startswith(("/api/", "/media/")) or request.method != "GET":
            return jsonify(error="Join the room with its PIN first."), 401
        return redirect("/join")

    @socketio.on("connect")
    def connect():
        if not app.testing and not is_lan_address(request.remote_addr):
            return False
        with lock:
            if not admitted():
                return False
            if not is_host():
                guests.add(request.sid)

    def forget_guest(sid):
        with lock:
            guests.discard(sid)

    @app.route("/join", methods=["GET", "POST"])
    def join_room():
        if admitted():
            return redirect("/")
        if request.method == "GET":
            return render_template("join.html")
        if request.content_length is None or request.content_length > 1024:
            abort(413)
        pin = request.form.get("pin", "")
        ip = request.remote_addr
        now = time.monotonic()
        with lock:
            for addr in list(attempts):
                if now - attempts[addr][-1] >= 300:
                    del attempts[addr]
            recent = [t for t in attempts.get(ip, []) if now - t < 300]
            if len(recent) >= 5:
                return render_template("join.html", error="Try again in five minutes."), 429
            attempts[ip] = recent + [now]
            current = room
            if not current.get("hash"):
                return redirect("/")
        if not re.fullmatch("[0-9]{4,12}", pin) or not check_password_hash(current["hash"], pin):
            return render_template("join.html", error="Incorrect room PIN."), 401
        with lock:
            attempts.pop(ip, None)
        session["room_key"] = current["key"]
        return redirect("/", 303)

    @app.route("/api/admin/room", methods=["GET", "POST"])
    def room_settings():
        nonlocal room
        require_admin(csrf=request.method == "POST")
        if request.method == "POST":
            data = request.get_json()
            if not isinstance(data, dict):
                abort(400)
            if "qr_enabled" in data and not isinstance(data["qr_enabled"], bool):
                return jsonify(error="Invalid QR setting."), 400
            if "prayer_active" in data and not isinstance(data["prayer_active"], bool):
                return jsonify(error="Invalid prayer setting."), 400
            name = data.get("name")
            pin = data.get("pin")
            if "pin" in data and pin is None:
                abort(400)
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 48 or not name.strip().isprintable():
                return jsonify(error="Choose a room name of 1–48 characters."), 400
            if pin is not None and (not isinstance(pin, str) or (pin and not re.fullmatch("[0-9]{4,12}", pin))):
                return jsonify(error="Enter 4–12 digits."), 400
            with lock:
                updated = dict(room, name=name.strip())
                if pin is not None:
                    updated = {"name": name.strip()}
                    if pin:
                        updated.update(hash=generate_password_hash(pin), key=secrets.token_urlsafe())
                updated["qr_enabled"] = data.get("qr_enabled", room.get("qr_enabled", False))
                updated["prayer_active"] = data.get("prayer_active", prayer.active)
                store.save_setting("room.config", json.dumps(updated))
                prayer.set_active(updated["prayer_active"])
                room = updated
                app.jinja_env.globals["room_name"] = room["name"]
                revoke = list(guests) if pin else []
                if pin is not None:
                    attempts.clear()
            for sid in revoke:
                socketio.emit("room_locked", to=sid)
                socketio.server.disconnect(sid)
            socketio.emit("room_name", room["name"])
        return jsonify(name=room["name"], protected=bool(room.get("hash")),
                       qr_enabled=room.get("qr_enabled", False), prayer_active=prayer.active, urls=urls)

    @socketio.on("display_qr")
    def assigned_display_qr():
        if not room.get("qr_enabled") or not urls:
            return False
        status = dict(playback_room.statuses()).get(request.sid)
        if not status or not status["assigned_playback"]:
            return False
        return "data:image/png;base64," + base64.b64encode(qr_png(0).getvalue()).decode("ascii")

    @app.get("/api/display/qr")
    def display_qr():
        if not is_host():
            abort(403)
        if not room.get("qr_enabled") or not urls:
            return "", 204, {"Cache-Control": "no-store"}
        return qr_image(0)

    @app.get("/api/admin/room/qr/<int:index>")
    def room_qr(index):
        require_admin()
        return qr_image(index)

    def qr_png(index):
        image = io.BytesIO()
        qrcode.make(urls[index]).save(image, format="PNG")
        image.seek(0)
        return image

    def qr_image(index):
        if not room.get("qr_enabled") or index >= len(urls):
            abort(404)
        response = send_file(qr_png(index), mimetype="image/png")
        response.cache_control.no_store = True
        return response

    return forget_guest
