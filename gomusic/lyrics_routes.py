"""Host review of local lyrics and optional LRCLIB matches."""

import hashlib
import json

from flask import abort, jsonify, request

from gomusic.core.library.lyrics import lyrics


def signature(lines):
    return hashlib.sha256(json.dumps(lines).encode()).hexdigest()


def register_lyrics(app, socketio, store, music_dir, is_host, worker):
    def track_for(track_id):
        track = store.track(track_id)
        if not track:
            abort(404)
        return track

    def check_editor():
        if not is_host() or (request.method != "GET" and request.headers.get("X-GoMusic-Lyrics") != "1"):
            abort(403)

    def read(track):
        row = store.lyric_edit(track["id"])
        local = lyrics(music_dir, track["filename"])
        replacement = json.loads(row["replacement"]) if row and row["replacement"] else None
        lines = replacement["lines"] if replacement else local
        digest = signature(lines)
        saved = row and row["signature"] == digest
        return dict(lines=lines, local=local, duration=track["duration"], source=replacement["label"] if replacement else None,
                    status=row["status"] if saved else ("Downloaded" if lines else "Missing"),
                    offset=row["offset_ms"] if saved else 0, signature=digest,
                    revision=row["revision"] if row else 0, online=bool(worker.contact))

    @app.get("/api/tracks/<int:track_id>/lyrics")
    def track_lyrics(track_id):
        data = read(track_for(track_id))
        return jsonify([[stamp + data["offset"], text] for stamp, text in data["lines"]])

    @app.route("/api/tracks/<int:track_id>/lyrics/edit", methods=["GET", "PUT"])
    def edit_lyrics(track_id):
        check_editor()
        track = track_for(track_id)
        data = read(track)
        if request.method == "GET":
            data["automatic"] = worker.review(track_id)
            return jsonify(data), 200, {"Cache-Control": "no-store"}
        body = request.get_json()
        if not isinstance(body, dict):
            abort(400)
        offset, status = body.get("offset"), body.get("status")
        if (type(offset) is not int or abs(offset) > 60000 or offset % 100
                or status not in ("Downloaded", "Verified", "Needs correction", "Missing")):
            return jsonify(error="Invalid timing or review status."), 400
        if body.get("revision") != data["revision"] or body.get("signature") != data["signature"]:
            return jsonify(error="Lyrics changed. Reopen the editor to review them."), 409
        choice = body.get("choice", "saved")
        replacement = None
        if choice == "saved":
            lines = data["lines"]
            if data["source"]:
                replacement = {"label": data["source"], "lines": lines}
        elif choice == "local":
            lines = data["local"]
        elif type(choice) is int and isinstance(body.get("search"), str):
            result = worker.results(track_id, body["search"])
            if not result or not 0 <= choice < len(result.get("choices", [])):
                return jsonify(error="Match expired. Search again."), 409
            replacement = result["choices"][choice]
            lines = replacement["lines"]
        else:
            abort(400)
        if (lines and status == "Missing") or (not lines and (status != "Missing" or offset)):
            return jsonify(error="Choose timed lyrics before adjusting or verifying."), 400
        if not store.save_lyric_edit(track_id, offset, status, json.dumps(replacement) if replacement else None,
                                     signature(lines), data["revision"]):
            return jsonify(error="Lyrics changed. Reopen the editor to review them."), 409
        socketio.emit("lyrics_ready", track_id)
        return jsonify(read(track))

    @app.route("/api/tracks/<int:track_id>/lyrics/search", methods=["GET", "POST"])
    def search_lyrics(track_id):
        check_editor()
        track_for(track_id)
        if request.method == "GET":
            result = worker.results(track_id, request.args.get("key"))
            if not result:
                return jsonify(error="Search expired. Try again."), 404
            return jsonify(result), 200, {"Cache-Control": "no-store"}
        body = request.get_json()
        query = body.get("query") if isinstance(body, dict) else None
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 300:
            return jsonify(error="Enter a song or artist."), 400
        try:
            return jsonify(key=worker.search(track_id, query.strip())), 202
        except ValueError as error:
            return jsonify(error=str(error)), 409
