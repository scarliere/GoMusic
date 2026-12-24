"""Shared playlist page, API and queue notifications."""

import sqlite3

from flask import jsonify, render_template, request


def register_playlists(app, socketio, store, request_is_host):
    @app.get("/playlists")
    def playlist_page():
        return render_template("playlists.html", show_admin=request_is_host())

    @app.get("/api/playlists")
    def get_playlists():
        return jsonify(store.playlists())

    @app.get("/api/playlists/<int:playlist_id>")
    def get_playlist(playlist_id: int):
        playlist = store.playlist(playlist_id)
        if playlist is None:
            return jsonify({"error": "Playlist not found"}), 404
        return jsonify(playlist)

    def playlist_values(body: dict) -> tuple[str, list[int]]:
        raw_ids = body.get("track_ids")
        if not isinstance(raw_ids, list):
            raise ValueError("track_ids must be a list")
        if any(isinstance(track_id, bool) for track_id in raw_ids):
            raise ValueError("Every playlist track ID must be a number")
        try:
            track_ids = [int(track_id) for track_id in raw_ids]
        except (TypeError, ValueError) as error:
            raise ValueError("Every playlist track ID must be a number") from error
        return str(body.get("name", "")), track_ids

    @app.post("/api/playlists")
    def create_playlist():
        body = request.get_json(force=True)
        try:
            name, track_ids = playlist_values(body)
            playlist = store.create_playlist(name, track_ids, str(body.get("device_id", "")))
        except sqlite3.IntegrityError:
            return jsonify({"error": "A playlist with that name already exists"}), 409
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        socketio.emit("playlists_changed", {"id": playlist["id"]})
        return jsonify(playlist), 201

    @app.put("/api/playlists/<int:playlist_id>")
    def update_playlist(playlist_id: int):
        body = request.get_json(force=True)
        try:
            name, track_ids = playlist_values(body)
            revision = int(body.get("revision"))
            playlist = store.update_playlist(playlist_id, name, track_ids, revision)
        except sqlite3.IntegrityError:
            return jsonify({"error": "A playlist with that name already exists"}), 409
        except RuntimeError as error:
            return jsonify({"error": str(error), "playlist": store.playlist(playlist_id)}), 409
        except (TypeError, ValueError) as error:
            return jsonify({"error": str(error)}), 400
        if playlist is None:
            return jsonify({"error": "Playlist not found"}), 404
        socketio.emit("playlists_changed", {"id": playlist_id})
        return jsonify(playlist)

    @app.delete("/api/playlists/<int:playlist_id>")
    def delete_playlist(playlist_id: int):
        body = request.get_json(force=True)
        try:
            revision = int(body.get("revision"))
        except (TypeError, ValueError):
            return jsonify({"error": "A valid playlist revision is required"}), 400
        deleted = store.delete_playlist(playlist_id, revision)
        if deleted is None:
            return jsonify({"error": "Playlist not found"}), 404
        if not deleted:
            return jsonify({"error": "Playlist changed since you opened it", "playlist": store.playlist(playlist_id)}), 409
        socketio.emit("playlists_changed", {"id": playlist_id, "deleted": True})
        return "", 204

    @app.post("/api/playlists/<int:playlist_id>/queue")
    def queue_playlist(playlist_id: int):
        body = request.get_json(force=True)
        randomized = body.get("randomized", False)
        if not isinstance(randomized, bool):
            return jsonify({"error": "randomized must be true or false"}), 400
        try:
            added = store.enqueue_playlist(
                playlist_id, str(body.get("device_id", "")), randomized
            )
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        if added is None:
            return jsonify({"error": "Playlist not found"}), 404
        updated_queue = store.queue()
        socketio.emit("queue_changed", updated_queue)
        return jsonify({"added": added, "queue": updated_queue})
