"""Socket.IO playback controls, ownership notifications and Auto DJ."""

from threading import Lock

from flask import request


def register_playback_events(socketio, store, playback_room, bluetooth_manager, *,
                             request_is_host, forget_guest, flush_pending_tags):
    """Return the ownership broadcaster for Admin and device name changes."""
    broadcast_lock = Lock()

    def broadcast_ownership() -> None:
        # Keep each snapshot and its demotions ahead of the next handoff.
        with broadcast_lock:
            statuses = playback_room.statuses()
            for sid, status in sorted(statuses, key=lambda item: item[1]["is_master"]):
                socketio.emit("playback_ownership", status, to=sid)

    @socketio.on("set_auto_dj")
    def set_auto_dj(enabled):
        if not playback_room.set_auto_dj(request.sid, enabled):
            return False
        socketio.emit("auto_dj", enabled)
        return True

    @socketio.on("dj_next")
    def dj_next():
        if not playback_room.auto_dj or playback_room.prayer_locked or not playback_room.is_master(request.sid):
            return None
        return store.dj_pick()

    @socketio.on("playback_section")
    def playback_section(path):
        playback_room.section(request.sid, path)

    @socketio.on("playback_lease")
    def playback_lease():
        return playback_room.renew(request.sid)

    @socketio.on("playback_stopped")
    def playback_stopped():
        playback_room.release(request.sid)

    @socketio.on("join_player")
    def join_player(identity):
        playback_room.join(request.sid, str(identity.get("device_id", "")), str(identity.get("name", "Guest")),
                           request_is_host())
        playback_room.section(request.sid, identity.get("section"))
        broadcast_ownership()
        socketio.emit("bluetooth_status", bluetooth_manager.status(), to=request.sid)
        return next((status for sid, status in playback_room.statuses() if sid == request.sid), None)

    @socketio.on("assume_control")
    def assume_control():
        if not playback_room.assume_control(request.sid):
            return {"ok": False, "error": "Only a browser running on the GoMusic host can assume control"}
        broadcast_ownership()
        socketio.emit("bluetooth_status", bluetooth_manager.refresh_status())
        return {"ok": True}

    @socketio.on("reconnect_bluetooth")
    def reconnect_bluetooth():
        accepted, message = bluetooth_manager.request(request.sid)
        if accepted:
            socketio.start_background_task(bluetooth_manager.reconnect)
        return {"ok": accepted, "message": message, "status": bluetooth_manager.status()}

    @socketio.on("disconnect")
    def player_disconnected(reason=None):
        forget_guest(request.sid)
        if playback_room.leave(request.sid, reason):
            broadcast_ownership()
            socketio.emit("bluetooth_status", bluetooth_manager.refresh_status())

    @socketio.on("player_state")
    def player_state(state):
        if playback_room.accept_state(request.sid, state):
            current_track = state.get("track") or {}
            flush_pending_tags(current_track.get("filename"))
            socketio.emit("player_state", playback_room.player_state, include_self=False)

    @socketio.on("player_command")
    def player_command(command):
        master_sid = playback_room.command_target(request.sid)
        command_type = command.get("type") if isinstance(command, dict) else None
        allowed = command_type in {"toggle", "seek", "volume", "next"}
        if playback_room.prayer_locked and command_type in {"toggle", "seek", "next"}:
            allowed = False
        confirmed_skip = command_type != "next" or command.get("confirmation") == "SKIP"
        if master_sid and allowed and confirmed_skip and not playback_room.is_master(request.sid):
            socketio.emit("player_command", command, to=master_sid)

    return broadcast_ownership
