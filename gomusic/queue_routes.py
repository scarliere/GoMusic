"""Collaborative queue HTTP routes and Socket.IO reordering."""

import random
import sqlite3

from flask import jsonify, request


def register_queue(app, socketio, store, playback_room):
    @app.get("/api/queue")
    def get_queue():
        return jsonify(store.queue())

    @app.post("/api/queue")
    def add_queue():
        body = request.get_json(force=True)
        try:
            if isinstance(body, dict) and "track_ids" in body:
                ids = body["track_ids"]
                if (not isinstance(ids, list) or not ids or "track_id" in body
                        or any(type(key) is not int or not 0 < key < 2**63 for key in ids)
                        or len(set(ids)) != len(ids)):
                    return jsonify(error="Select distinct songs to queue."), 400
                store.enqueue_many(ids, str(body["device_id"]))
            else:
                store.enqueue(int(body["track_id"]), str(body["device_id"]))
        except (KeyError, TypeError, ValueError, OverflowError, sqlite3.IntegrityError):
            return jsonify(error="Song or device unavailable. Open the player and try again."), 400
        socketio.emit("queue_changed", store.queue())
        return "", 204

    @app.post("/api/queue/random")
    def add_random_queue():
        body = request.get_json(force=True)
        try:
            count = int(body.get("count", 3))
        except (TypeError, ValueError):
            return jsonify({"error": "Song count must be a number"}), 400
        if count < 1 or count > 50:
            return jsonify({"error": "Choose between 1 and 50 songs"}), 400
        if store.queue() or (playback_room.player_state and playback_room.player_state.get("track")):
            return jsonify({"error": "Random songs can only be added when the player and queue are empty"}), 409
        available = store.tracks()
        selected = random.sample(available, min(count, len(available)))
        for track in selected:
            store.enqueue(track["id"], str(body["device_id"]))
        updated_queue = store.queue()
        socketio.emit("queue_changed", updated_queue)
        return jsonify({"added": len(selected), "queue": updated_queue})

    @app.delete("/api/queue/<int:queue_id>")
    def remove_queue(queue_id: int):
        store.remove_queue_item(queue_id)
        socketio.emit("queue_changed", store.queue())
        return "", 204

    @socketio.on("queue_reorder")
    def queue_reorder(payload):
        if not playback_room.is_member(request.sid):
            return {"ok": False, "error": "Join the player before reordering the queue",
                    "queue": store.queue()}
        try:
            body = payload if isinstance(payload, dict) else {}
            base_ids = [int(value) for value in body.get("base_ids", [])]
            ordered_ids = [int(value) for value in body.get("ordered_ids", [])]
            success = store.reorder_queue(base_ids, ordered_ids)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Invalid queue order", "queue": store.queue()}
        current = store.queue()
        if not success:
            return {"ok": False, "conflict": True,
                    "error": "The queue changed while you were dragging", "queue": current}
        socketio.emit("queue_changed", current)
        return {"ok": True, "queue": current}
