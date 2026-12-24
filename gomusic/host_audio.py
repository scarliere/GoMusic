"""Native host audio selection during local setup and authenticated administration."""
import ipaddress
import json
import platform
import secrets
import threading

from flask import abort, jsonify, request

from gomusic.platforms.linux import audio as linux
from gomusic.platforms.windows import audio as windows


def register_audio(app, store, bluetooth, is_host, require_admin):
    system = platform.system()
    outputs = {"Windows": windows.outputs, "Linux": linux.outputs,
               "Darwin": bluetooth.system_outputs}.get(system)
    lock = threading.Lock()
    token = secrets.token_urlsafe() if store.setting("audio.setup") == "pending" else ""

    def setup_token():
        if token and is_host() and ipaddress.ip_address(request.remote_addr).is_loopback:
            return token
        return ""

    def finish_setup():
        nonlocal token
        if not token or not is_host():
            return
        with lock:
            if token:
                store.save_setting("audio.setup", "complete")
                token = ""

    @app.route("/api/host/audio", methods=["GET", "POST"])
    def host_audio():
        if not is_host():
            abort(403)
        write = request.method == "POST"
        with lock:
            setup = setup_token()
            if not setup or not secrets.compare_digest(
                    request.headers.get("X-GoMusic-Setup", "").encode(), setup.encode()):
                require_admin(csrf=write)
            choice = None
            if write:
                data = request.get_json()
                choice = data.get("id") if isinstance(data, dict) else None
                if not isinstance(choice, str) or not choice or len(choice) > 1024:
                    abort(400)
            if not outputs:
                return jsonify(error="Choose your output in system sound settings."), 503
            try:
                devices, current = outputs(choice)
            except ValueError as error:
                if write:
                    return jsonify(error="Output unavailable. Refresh and try again."), 409
                app.logger.warning("Invalid audio device response: %s", error)
                return jsonify(error="Could not list outputs. Use system sound settings."), 503
            except Exception:
                # Native audio services can be absent or unavailable in a login service.
                app.logger.warning("Native audio controls unavailable", exc_info=True)
                return jsonify(error="Use system sound settings or the browser audio controls."), 503
            if write:
                if current != choice:
                    return jsonify(error="Could not verify the new output. Check system sound settings."), 409
                selected = next(d for d in devices if d["id"] == choice)
                store.save_setting("audio.output", json.dumps(selected))
            return jsonify(devices=devices, current=current,
                           saved=json.loads(store.setting("audio.output", "null")))

    return setup_token, finish_setup
