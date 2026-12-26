"""Library and media routes with room-local metadata handling."""

import json
import threading
import uuid
from pathlib import Path

import requests
from itsdangerous import BadData, URLSafeTimedSerializer
from flask import abort, jsonify, render_template, request, send_from_directory

from gomusic.core.library.artist_cache import catalog_video_match, normalize, resolve_artist, resolve_title_from_cache
from gomusic.core.library.albums import album_tags
from gomusic.core.library.artwork import catalog_candidates, suggested_title, PROVIDERS
from gomusic.core.library.files import file_key, inspect_mp3, safe_filename
from gomusic.core.library.resolver import resolve as resolve_metadata, write_tags


def register_library(app, socketio, store, music_dir, playback_room, artwork, access, request_is_host):
    """Return the metadata callbacks used by downloads and playback."""
    choices = URLSafeTimedSerializer(app.secret_key, salt="metadata-review")
    pending_tag_writes: dict[str, tuple[str, str]] = {}
    pending_tag_lock = threading.Lock()

    def save_tags(filename, title, artist):
        path = music_dir / filename
        write_tags(path, title, artist)
        store.update_file_key(filename, file_key(path))

    def flush_pending_tags(current_filename: str | None = None) -> None:
        with pending_tag_lock:
            ready = {
                filename: values for filename, values in pending_tag_writes.items()
                if filename != current_filename
            }
            for filename in ready:
                del pending_tag_writes[filename]
        for filename, (title, artist) in ready.items():
            save_tags(filename, title, artist)

    def save_metadata(track: dict, title: str, artist: str, source: str, confidence: float, manual: bool = False, album=None, album_artist="") -> bool:
        cached_artist = resolve_artist(store, artist, manual=manual)
        catalog_match = None if manual else catalog_video_match(
            store, cached_artist.id, Path(track["filename"]).stem
        )
        final_title = catalog_match.title if catalog_match else title
        final_source = catalog_match.source if catalog_match else source
        final_confidence = catalog_match.confidence if catalog_match else confidence
        final_artist = artist if manual else cached_artist.name
        if not store.update_metadata(track["id"], final_title, final_artist, final_source, final_confidence,
                                     cached_artist.id, expected=track, album=album, album_artist=album_artist):
            return False
        sync_tags(track, final_title, final_artist)
        return True

    def sync_tags(track, final_title, final_artist):
        current_state = playback_room.player_state or {}
        current_track = current_state.get("track") or {}
        if current_track.get("filename") == track["filename"]:
            with pending_tag_lock:
                pending_tag_writes[track["filename"]] = (final_title, final_artist)
        else:
            save_tags(track["filename"], final_title, final_artist)

    def resolve_track(track: dict) -> bool:
        path = music_dir / track["filename"]
        resolution = (
            resolve_title_from_cache(store, path.stem)
            or resolve_title_from_cache(store, track["title"])
            or resolve_metadata(path, track.get("source_id"), track["title"])
        )
        if not resolution:
            return False
        return save_metadata(track, resolution.title, resolution.artist, resolution.source, resolution.confidence,
                             album=resolution.album or None, album_artist=resolution.album_artist)

    def identity(track):
        return [track[k] for k in ("id", "title", "artist", "album", "album_artist", "duration", "filename")]

    def with_suggestions(rows, reviews=None, aliases=None):
        editor = reviews is not None
        if not editor:
            reviews = store.metadata_reviews(dismissals_only=True)
        for row in rows:
            saved = reviews.get(row["id"], {})
            dismissed = saved.get("dismissed") == json.dumps([row["title"], row["artist"]])
            if not dismissed and (title := suggested_title(row["title"])):
                row["suggested_title"] = title
            if editor:
                row["dismissed"] = dismissed
                canonical = aliases.get(normalize(row["artist"]))
                if not dismissed and canonical and canonical != row["artist"] and row["artist"] != "Unknown artist":
                    row["suggested_artist"] = canonical
                row["manual_album"] = saved.get("manual_album")
                row["revision"] = choices.dumps(identity(row))
                if saved.get("previous"):
                    snapshot = json.loads(saved["previous"])
                    count = 4 if snapshot["changed_album"] else 2
                    if snapshot["after"][:count] == identity(row)[1:1+count]:
                        row["previous"] = snapshot["before"][:count]
                row["issues"] = [name for name, flag in (
                    ("title", row.get("suggested_title")),
                    ("artist", row.get("suggested_artist") or row["artist"] == "Unknown artist" or row["metadata_confidence"] < .75),
                    ("album", not row["album"]), ("duration", row["catalog_duration"]),
                ) if flag]
        return rows

    @app.get("/library/edit")
    def edit_library():
        unresolved = store.needs_review()
        unresolved_ids = {track["id"] for track in unresolved}
        resolved = [track for track in store.tracks() if track["id"] not in unresolved_ids]
        reviews = store.metadata_reviews()
        aliases = store.artist_suggestions()
        return render_template("edit_library.html", unresolved=with_suggestions(unresolved, reviews, aliases),
                               resolved=with_suggestions(resolved, reviews, aliases), online=artwork.online,
                               show_admin=request_is_host())

    @app.post("/api/tracks/<int:track_id>/review")
    @access.uses_downloader
    def review_track(track_id):
        if not request_is_host() or request.headers.get("X-GoMusic-Metadata") != "1":
            abort(403)
        track = store.track(track_id)
        if not track:
            abort(404)
        body = request.get_json()
        if not isinstance(body, dict) or not isinstance(body.get("revision"), str):
            abort(400)
        action = body.get("action")
        try:
            if choices.loads(body["revision"]) != identity(track):
                return jsonify(error="Metadata changed. Refresh the page."), 409
            if action == "choose":
                if not isinstance(body.get("token"), str) or len(body["token"]) > 16384:
                    abort(400)
                selected = choices.loads(body["token"], max_age=1800)
                if len(selected) != 3 or selected[0] != identity(track):
                    return jsonify(error="Search for albums again."), 409
        except BadData:
            return jsonify(error="Review expired. Refresh and try again."), 409
        if action == "albums":
            if not artwork.online:
                return jsonify(error="Online artwork is disabled."), 409
            results, failed = {}, []
            for provider in ("deezer", "itunes"):
                try:
                    matches = catalog_candidates(dict(track, album="", album_artist=""), provider, review=True)
                except (requests.RequestException, ValueError, TypeError):
                    failed.append(PROVIDERS[provider])
                    continue
                for name, credit, *_ in matches:
                    if len(name) <= 300 and len(credit) <= 300:
                        results.setdefault((name.casefold(), credit.casefold()), dict(
                            name=name, artist=credit, provider=PROVIDERS[provider],
                            token=choices.dumps([identity(track), name, credit])))
            return jsonify(albums=list(results.values()), failed=failed)
        if action in ("dismiss", "restore"):
            ok = store.dismiss_suggestions(track_id, track["title"], track["artist"], action == "dismiss")
        elif action == "choose":
            ok = store.update_metadata(track_id, track["title"], track["artist"], track["metadata_source"],
                                       track["metadata_confidence"], track["artist_cache_id"], expected=track,
                                       album=selected[1], album_artist=selected[2], choose_album=True)
        elif action == "undo":
            previous = store.previous_metadata(track_id)
            if not previous:
                return jsonify(error="No edit to undo."), 409
            snapshot = json.loads(previous)
            before = snapshot["before"]
            if before[:4 if snapshot["changed_album"] else 2] != body.get("before"):
                return jsonify(error="The previous edit changed. Refresh the page."), 409
            ok = store.update_metadata(track_id, *before[:2], *before[4:7], expected=track, undo=previous)
            if ok and before[:2] != [track["title"], track["artist"]]:
                sync_tags(track, *before[:2])
        else:
            abort(400)
        if not ok:
            return jsonify(error="Metadata changed. Refresh and try again."), 409
        artwork.wake.set()
        socketio.emit("library_changed")
        return "", 204

    @app.get("/api/tracks")
    def tracks():
        args = (request.args.get("q", ""), request.args.get("sort", "alpha"),
                request.args.get("direction", "asc"))
        if request.args.get("ids") == "1":
            focus = request.args.get("focus", 0, type=int)
            if not 0 <= focus < 2**63:
                abort(400)
            return jsonify([row["id"] for row in store.tracks(*args, ids_only=True, focus=focus)])
        if "limit" not in request.args:
            return jsonify(with_suggestions(store.tracks(*args)))
        limit = request.args.get("limit", 0, type=int)
        offset = request.args.get("offset", 0, type=int)
        focus = request.args.get("focus", 0, type=int)
        if not (1 <= limit <= 200 and 0 <= offset < 2**63 and 0 <= focus < 2**63):
            abort(400)
        rows = store.tracks(*args, limit=limit + 1, offset=offset, focus=focus)
        return jsonify(tracks=with_suggestions(rows[:limit]), more=len(rows) > limit)

    @app.post("/api/tracks")
    def upload_track():
        upload = request.files.get("file")
        if upload is None or Path(upload.filename or "").suffix.lower() != ".mp3":
            abort(400, "Only .mp3 files are accepted")
        filename = safe_filename(upload.filename or "track.mp3")
        target = music_dir / filename
        if target.exists():
            target = music_dir / f"{target.stem}-{uuid.uuid4().hex[:6]}.mp3"
        upload.save(target)
        try:
            title, artist, duration = inspect_mp3(target)
            album, album_artist = album_tags(target)
        except Exception:
            title, artist, duration = target.stem, "Unknown artist", 0
            album, album_artist = "", ""
        track_id = store.add_track(title, artist, target.name, duration, file_key=file_key(target),
                                   album=album, album_artist=album_artist)
        artwork.new_track(track_id)
        socketio.emit("library_changed")
        queue = store.queue()
        if any(item["track_id"] == track_id for item in queue):
            socketio.emit("queue_changed", queue)
        return jsonify({"id": track_id}), 201

    @app.patch("/api/tracks/<int:track_id>")
    def edit_track(track_id: int):
        track = store.track(track_id)
        if track is None:
            abort(404)
        body = request.get_json(force=True)
        title = str(body.get("title", "")).strip()
        artist = str(body.get("artist", "")).strip()
        if not title or not artist or len(title) > 300 or len(artist) > 300:
            return jsonify({"error": "Title and artist are required"}), 400
        if not save_metadata(track, title, artist, "manual", 1.0, manual=True):
            return jsonify(error="Song changed. Refresh before editing."), 409
        artwork.wake.set()
        socketio.emit("library_changed")
        return jsonify(store.track(track_id))

    @app.delete("/api/tracks/<int:track_id>")
    def delete_track(track_id: int):
        track = store.track(track_id)
        if track is None:
            return jsonify({"error": "Song not found"}), 404
        deleted, error = remove_song(track)
        if error:
            return deleted, error
        artwork.wake.set()
        socketio.emit("library_changed")
        if deleted["removed_queue_items"]:
            socketio.emit("queue_changed", store.queue())
        if deleted["affected_playlist_ids"]:
            socketio.emit("playlists_changed", {"track_id": track_id, "deleted": True})
        return jsonify({
            "deleted": track_id,
            "removed_queue_items": deleted["removed_queue_items"],
            "affected_playlist_ids": deleted["affected_playlist_ids"],
        })

    def remove_song(track):
        current_track = (playback_room.player_state or {}).get("track") or {}
        if current_track.get("filename") == track["filename"]:
            return jsonify({"error": "The currently playing song cannot be deleted"}), 409
        target = (music_dir / track["filename"]).resolve()
        if (music_dir / track["filename"]).is_symlink() or target.parent != music_dir or target.suffix.lower() != ".mp3":
            return jsonify({"error": "The song file path is invalid"}), 500
        try:
            if target.exists():
                target.unlink()
        except OSError:
            return jsonify({"error": "The MP3 file could not be deleted from this computer"}), 500
        deleted = store.delete_track(track["id"])
        if deleted is None:
            return jsonify({"error": "Song not found"}), 404
        with pending_tag_lock:
            pending_tag_writes.pop(track["filename"], None)
        return deleted, None

    identification_lock = threading.Lock()
    identification = {}

    @access.uses_downloader
    def identify_selected(rows):
        try:
            for track in rows:
                try:
                    path = music_dir / track["filename"]
                    if (track["metadata_source"] != "manual" and not path.is_symlink()
                            and path.resolve().parent == music_dir and path.suffix.lower() == ".mp3"
                            and store.track(track["id"]) == track and resolve_track(track)):
                        identification["resolved"] += 1
                except Exception:
                    app.logger.exception("Identification failed for track %s", track["id"])
                finally:
                    identification["done"] += 1
        finally:
            identification_lock.release()
            artwork.wake.set()
            socketio.emit("library_changed")

    @app.get("/api/tracks/selection/status")
    def identification_status():
        if not request_is_host():
            abort(403)
        return jsonify(identification), 200, {"Cache-Control": "no-store"}

    @app.post("/api/tracks/selection")
    def change_selection():
        if not request_is_host() or request.headers.get("X-GoMusic-Selection") != "1":
            abort(403)
        body = request.get_json()
        ids = body.get("track_ids") if isinstance(body, dict) else None
        if (not isinstance(ids, list) or not ids
                or any(type(key) is not int or not 0 < key < 2**63 for key in ids)
                or len(ids) != len(set(ids))):
            return jsonify(error="Select distinct songs."), 400
        wanted = set(ids)
        indexed = {t["id"]: t for t in store.tracks() if t["id"] in wanted}
        if len(indexed) != len(ids):
            return jsonify(error="A song is unavailable. Refresh your selection."), 409
        rows = [indexed[key] for key in ids]
        preview = [{k: t[k] for k in ("id", "filename", "title", "artist", "metadata_source")} for t in rows]
        action = body.get("action")
        if action == "preview":
            return jsonify(preview)
        if body.get("preview") != preview:
            return jsonify(error="Songs changed. Review your selection again."), 409
        if action == "identify":
            if not identification_lock.acquire(False):
                return jsonify(error="Identification already running."), 409
            identification.update(total=len(rows), done=0, resolved=0)
            try:
                socketio.start_background_task(identify_selected, rows)
            except Exception:
                identification_lock.release()
                raise
            return jsonify(identification), 202
        fields = body.get("fields")
        if action == "edit":
            if (not isinstance(fields, dict) or not fields or fields.keys() - {"title", "artist"}
                    or any(not isinstance(v, str) or not 0 < len(v.strip()) <= 300 for v in fields.values())):
                return jsonify(error="Enter a title or artist of up to 300 characters."), 400
        elif action != "remove" or body.get("confirm") != "DELETE":
            return jsonify(error="Invalid action or missing confirmation."), 400
        failed = []
        queue_changed = playlists_changed = False
        for track in rows:
            key = track["id"]
            try:
                path = music_dir / track["filename"]
                if path.is_symlink() or path.resolve().parent != music_dir or path.suffix.lower() != ".mp3":
                    failed.append(key)
                    continue
                if action == "remove":
                    if store.track(key) != track:
                        failed.append(key)
                        continue
                    deleted, error = remove_song(track)
                    if error:
                        failed.append(key)
                        continue
                    queue_changed |= bool(deleted["removed_queue_items"])
                    playlists_changed |= bool(deleted["affected_playlist_ids"])
                elif not save_metadata(track, fields.get("title", track["title"]).strip(),
                                       fields.get("artist", track["artist"]).strip(), "manual", 1, manual=True):
                    failed.append(key)
            except Exception:
                app.logger.exception("Selection change failed for track %s", key)
                failed.append(key)
        artwork.wake.set()
        socketio.emit("library_changed")
        if queue_changed or action == "edit":
            socketio.emit("queue_changed", store.queue())
        if playlists_changed or action == "edit":
            socketio.emit("playlists_changed", {})
        return jsonify(failed=failed)

    @app.post("/api/tracks/resolve")
    @access.uses_downloader
    def resolve_library():
        resolved = 0
        tracks_to_resolve = store.tracks() if request.args.get("force") == "1" else store.needs_review()
        for track in tracks_to_resolve:
            if resolve_track(track):
                resolved += 1
        artwork.wake.set()
        socketio.emit("library_changed")
        return jsonify({"resolved": resolved, "remaining": len(store.needs_review())})

    @app.get("/media/<path:filename>")
    def media(filename: str):
        if Path(filename).suffix.lower() != ".mp3":
            abort(404)
        return send_from_directory(music_dir, filename, conditional=True)

    return resolve_track, flush_pending_tags
