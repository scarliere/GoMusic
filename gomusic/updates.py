"""Host-approved application releases. Never execute commands from release metadata."""
import os
from pathlib import Path
import re
import sys
import threading
import time

import requests
from flask import jsonify, request

from gomusic import __version__
from gomusic.update_worker import PUBLIC_KEY, stage_update

REPO = "scarliere/GoMusic"
RELEASES = f"https://github.com/{REPO}/releases"


def version_key(value):
    match = re.fullmatch(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-beta\.(\d{1,6}))?", value)
    if match:
        major, minor, patch, beta = match.groups()
        return int(major), int(minor), int(patch), beta is None, int(beta or 0)


def latest(channel):
    response = requests.get(f"https://api.github.com/repos/{REPO}/releases",
                            params={"per_page": 100}, timeout=(4, 10))
    response.raise_for_status()
    releases = response.json()
    if not isinstance(releases, list):
        raise ValueError("Invalid release list")
    best = version_key(__version__)
    result = {}
    for item in releases:
        tag = item.get("tag_name")
        if item.get("draft") or not isinstance(tag, str) or not tag.startswith("v"):
            continue
        key = version_key(tag[1:])
        if not key or key <= best or (channel == "stable" and (item.get("prerelease") or not key[3])):
            continue
        best = key
        archive = f"GoMusic-{tag[1:]}-app1.zip"
        assets = {asset["name"] for asset in item.get("assets", [])}
        result = dict(version=tag[1:], url=f"{RELEASES}/tag/{tag}",
                      notes=str(item.get("body") or "")[:750],
                      compatible={archive, archive+".sha256", archive+".sig"} <= assets)
    return result


def register_updates(app, store, require_admin, root, port, restarting, access, downloads):
    lock = threading.Lock()
    channel = store.setting("updates.channel", "stable")
    state = dict(release={}, error="", checked=0)
    package = Path(__file__).resolve().parent
    installed = package.parent.name == "site-packages" and (
        sys.prefix != sys.base_prefix or (Path(sys.executable).parent / "portable.py").is_file())

    def check():
        try:
            state.update(release=latest(channel), error="", checked=int(time.time()))
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            state.update(error="Could not check GitHub. Try again later.", checked=int(time.time()))
        finally:
            lock.release()

    def daily():
        while True:
            lock.acquire()
            check()
            time.sleep(86400)

    if not app.testing:
        threading.Thread(target=daily, daemon=True).start()

    @app.get("/api/version")
    def running_version():
        return jsonify(version=__version__), {"Cache-Control": "no-store"}

    def supported():
        return bool(PUBLIC_KEY and installed and app.config.get("ALLOW_RESTART")
                    and state["release"].get("compatible") and not state["error"])

    @app.route("/api/admin/updates", methods=["GET", "POST"])
    def updates():
        nonlocal channel
        require_admin(csrf=request.method == "POST")
        if request.method == "POST":
            body = request.get_json()
            if not isinstance(body, dict) or body.get("channel") not in ("stable", "beta"):
                return jsonify(error="Select Stable or Beta."), 400
            if not lock.acquire(False):
                return jsonify(error="A check is already running."), 409
            try:
                if channel != body["channel"]:
                    store.save_setting("updates.channel", body["channel"])
                    channel = body["channel"]
                    state["release"] = {}
            except Exception:
                lock.release()
                raise
            check()
        return jsonify(**state, installed=__version__, channel=channel, checking=lock.locked(),
                       enabled=supported(), signed=bool(PUBLIC_KEY), releases=RELEASES)

    @app.post("/api/admin/updates/install")
    def install():
        require_admin(csrf=True)
        if not supported():
            return jsonify(error="Use the manual upgrade guide for this build."), 409
        body = request.get_json()
        if not lock.acquire(False):
            return jsonify(error="An update is already in progress."), 409
        try:
            if (not supported() or not isinstance(body, dict) or body.get("interrupt") is not True
                    or body.get("version") != state["release"]["version"]):
                return jsonify(error="Confirm the current release and playback interruption."), 409
            version = body["version"]
            try:
                worker = stage_update(RELEASES, version, package, root)
            except Exception:
                app.logger.exception("Could not stage update")
                return jsonify(error="Download or verification failed. Your installation is unchanged."), 502
            with access.lock:
                if restarting.is_set() or access.users or downloads.pending.unfinished_tasks:
                    return jsonify(error="Wait for searches and downloads to finish."), 409
                restarting.set()

            def apply():
                time.sleep(1)
                try:
                    os.execv(sys.executable, [sys.executable, str(worker), str(package), str(root),
                                              str(port), version, *sys.orig_argv[1:]])
                except OSError:
                    restarting.clear()
                    app.logger.exception("Could not start updater")

            threading.Thread(target=apply, daemon=True).start()
            return "", 202
        finally:
            lock.release()
