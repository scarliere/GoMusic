"""Ordered browser ownership for client-side playback."""

import json
import math
import threading
import time
import uuid
from collections import OrderedDict, deque


class PlaybackRoom:
    """Elect one audio browser and coordinate handoffs between connected players."""

    def __init__(self, store=None):
        self.members: OrderedDict[str, dict] = OrderedDict()
        self.player_state: dict | None = None
        self.prayer_locked = False
        self.prayer_name: str | None = None
        self.lock = threading.Lock()
        self.store = store
        self.prefer_host = bool(store and store.setting("playback.prefer_host") == "1")
        self.auto_dj = bool(store and store.setting("playback.auto_dj") == "1")
        self.assigned_sid = None
        self.holder = None
        self.expires = 0
        self.updated = None
        self.last_played = None
        self.events = deque(maxlen=50)
        self.connection_number = 0
        self.last_renewed = None
        if store:
            saved = json.loads(store.setting("playback.state", "null"))
            if saved:
                track = saved.get("track")
                if track:
                    current = (store.track(track["track_id"]) if track.get("track_id")
                               else store.playback_track(track["filename"]))
                    if current:
                        track["filename"] = current["filename"]
                    else:
                        saved["track"] = None
                        saved["paused"] = True
                self.player_state = saved

    # Record changes under the same lock as the election so concurrent joins
    # cannot change the reported before/after pair.
    def _label(self, sid):
        member = self.members.get(sid)
        if not member:
            return "No player"
        host = " · host" if member["host_verified"] else ""
        section = " · " + member["section"] if member.get("section") else ""
        return f"{member['name']} (#{member['number']}{host}{section})"

    def _owner(self):
        return self._label(next(iter(self.members), None))

    def _record(self, detail):
        self.events.appendleft({"at": int(time.time() * 1000), "detail": detail})

    def _transition(self, previous, reason):
        current = self._owner()
        if previous != current:
            self.assigned_sid = None
            self._record(f"{previous} → {current} · {reason}")

    def section(self, sid, path):
        sections = {"/": "Home", "/history": "History", "/add": "Add music",
                    "/playlists": "Playlists", "/library/edit": "Fix metadata",
                    "/settings/prayer": "Prayer times", "/admin": "Admin"}
        with self.lock:
            member = self.members.get(sid)
            if member and member["host_verified"] and isinstance(path, str) and path in sections:
                member["section"] = sections[path]

    def diagnostics(self):
        with self.lock:
            now = time.monotonic()
            sid = next(iter(self.members), None)
            age = None
            if sid is not None and sid == self.holder and self.last_renewed is not None:
                age = round(now - self.last_renewed, 1)
            return {"owner": self._owner(), "renewal_age": age,
                    "connected": len(self.members), "prefer_host": self.prefer_host,
                    "host_connected": any(m["host_verified"] for m in self.members.values()),
                    "events": list(self.events)}

    def _save(self):
        if self.store:
            self.store.save_setting("playback.state", json.dumps(self.player_state))

    def _snapshot(self):
        if not self.player_state:
            return None
        state = self.player_state.copy()
        if self.updated is not None and not state["paused"]:
            # A disconnected player stops locally before its seven-second grant expires.
            end = min(time.monotonic(), self.expires) if self.expires else time.monotonic()
            state["time"] += max(0, end - self.updated)
            duration = (state["track"] or {}).get("duration")
            if duration:
                state["time"] = min(state["time"], duration)
        state["at"] = time.time() * 1000
        return state

    def renew(self, sid):
        with self.lock:
            now = time.monotonic()
            if sid != next(iter(self.members), None):
                return False
            if self.holder and self.holder != sid and now < self.expires:
                return False
            if self.holder != sid:
                self._record(f"Playback permission granted to {self._label(sid)}")
            elif self.last_renewed is not None and now - self.last_renewed >= 5:
                self._record(f"{self._label(sid)} renewed after a {now-self.last_renewed:.1f}s gap")
            self.last_renewed = now
            self.holder, self.expires = sid, now + 7
            return True

    def release(self, sid):
        with self.lock:
            if self.holder == sid:
                self.holder = None
                if self.updated is not None:
                    self.player_state = self._snapshot()
                    self.updated = None

    def promote(self, sid):
        with self.lock:
            if sid not in self.members:
                return False
            previous = self._owner()
            self.members.move_to_end(sid, last=False)
            self._transition(previous, "Admin moved playback")
            self.assigned_sid = sid
            return True

    def set_preference(self, enabled):
        with self.lock:
            self.store.save_setting("playback.prefer_host", "1" if enabled else "0")
            previous = self._owner()
            self.prefer_host = enabled
            self._record("Host preference " + ("enabled" if enabled else "disabled"))
            if enabled:
                host = next((sid for sid, m in self.members.items() if m["host_verified"]), None)
                if host:
                    self.members.move_to_end(host, last=False)
                    self._transition(previous, "Host preference enabled")

    def set_auto_dj(self, sid, enabled):
        with self.lock:
            if sid not in self.members or not isinstance(enabled, bool):
                return False
            self.store.save_setting("playback.auto_dj", "1" if enabled else "0")
            self.auto_dj = enabled
            return True

    def join(self, sid: str, device_id: str, name: str, host_verified: bool = False) -> None:
        with self.lock:
            if sid not in self.members:
                promote = host_verified and self.prefer_host and not any(m["host_verified"] for m in self.members.values())
                previous = self._owner()
                self.connection_number += 1
                self.members[sid] = {"device_id": device_id, "name": name[:80] or "Guest",
                                     "number": self.connection_number,
                                     "host_verified": bool(host_verified)}
                if promote:
                    self.members.move_to_end(sid, last=False)
                if next(iter(self.members)) == sid:
                    self._transition(previous, "Preferred host joined" if promote else "First player joined")
                elif host_verified:
                    self._record(f"{self._label(sid)} joined as a remote")

    def rename_device(self, device_id: str, name: str) -> bool:
        """Update every connected browser using a persistent device identity."""
        changed = False
        with self.lock:
            for member in self.members.values():
                if member["device_id"] == device_id and member["name"] != name[:80]:
                    member["name"] = name[:80]
                    changed = True
        return changed

    def leave(self, sid: str, reason=None) -> bool:
        """Remove a browser and return whether it was an active member."""
        with self.lock:
            was_master = next(iter(self.members), None) == sid
            previous = self._label(sid)
            member = self.members.pop(sid, None)
            removed = member is not None
            if was_master and self.player_state:
                self.player_state = self._snapshot()
                self.updated = None
                self._save()
            if was_master and self.prefer_host:
                host = next((key for key, m in self.members.items() if m["host_verified"]), None)
                if host:
                    self.members.move_to_end(host, last=False)
            if removed and (was_master or member["host_verified"]):
                detail = "Disconnected · " + str(reason or "reason unavailable")[:100]
                if was_master:
                    if sid == self.holder and self.last_renewed is not None:
                        detail += f" · last renewal {time.monotonic()-self.last_renewed:.1f}s earlier"
                    self._transition(previous, detail)
                else:
                    self._record(f"{previous} · {detail}")
            return removed

    def master_sid(self) -> str | None:
        with self.lock:
            return next(iter(self.members), None)

    def is_master(self, sid: str) -> bool:
        return self.master_sid() == sid

    def is_member(self, sid: str) -> bool:
        with self.lock:
            return sid in self.members

    def master_is_verified_host(self) -> bool:
        with self.lock:
            master = next(iter(self.members), None)
            return bool(master and self.members[master].get("host_verified"))

    def command_target(self, sid: str) -> str | None:
        """Return the master only when the command came from an active player."""
        with self.lock:
            if sid not in self.members:
                return None
            return next(iter(self.members), None)

    def statuses(self) -> list[tuple[str, dict]]:
        with self.lock:
            master = next(iter(self.members), None)
            master_name = self.members.get(master, {}).get("name") if master else None
            total = len(self.members)
            state = self._snapshot()
            return [
                (sid, {"is_master": sid == master, "position": index + 1, "total": total,
                       "master_name": master_name, "state": state, "auto_dj": self.auto_dj,
                       "prayer_locked": self.prayer_locked, "prayer_name": self.prayer_name,
                       "host_verified": bool(member.get("host_verified")),
                       "assigned_playback": sid == master == self.assigned_sid,
                       "can_assume_control": bool(member.get("host_verified")) and sid != master})
                for index, (sid, member) in enumerate(self.members.items())
            ]

    def devices(self):
        with self.lock:
            return [{"sid": sid, "name": m["name"], "host": m["host_verified"], "master": i == 0}
                    for i, (sid, m) in enumerate(self.members.items())]

    def assume_control(self, sid: str) -> bool:
        """Promote only a connection verified by the server as running on the host."""
        with self.lock:
            member = self.members.get(sid)
            if not member or not member.get("host_verified"):
                return False
            if next(iter(self.members), None) == sid:
                return True
            previous = self._owner()
            self.members.move_to_end(sid, last=False)
            self._transition(previous, "Host assumed control")
            return True

    def accept_state(self, sid: str, state: dict) -> bool:
        with self.lock:
            if not self.members or next(iter(self.members)) != sid:
                return False
            if self.holder and self.holder != sid and time.monotonic() < self.expires:
                return False
            if not isinstance(state, dict):
                return False
            track = state.get("track")
            if track is not None and (not isinstance(track, dict) or not isinstance(track.get("filename"), str)):
                return False
            try:
                position, volume = float(state.get("time", 0)), float(state.get("volume", 1))
                duration = float((track or {}).get("duration") or 0)
            except (TypeError, ValueError, OverflowError):
                return False
            if not all(math.isfinite(n) for n in (position, volume, duration)) or not 0 <= volume <= 1:
                return False
            if track and self.store:
                previous = (self.player_state or {}).get("track")
                if previous and previous["filename"] == track["filename"]:
                    track = previous
                else:
                    track = self.store.playback_track(track["filename"])
                    if not track:
                        return False
            elif track:
                track = dict(track, duration=max(0, duration))
            if track:
                incoming = state["track"]
                play_id = incoming.get("play_id")
                if not isinstance(play_id, str) or not 1 <= len(play_id) <= 64:
                    play_id = track.get("play_id") or uuid.uuid4().hex
                from_dj = incoming.get("from_dj") is True
                name = incoming.get("added_by")
                requester = name[:80] if isinstance(name, str) and not from_dj else None
                track = dict(track, from_dj=from_dj, added_by=requester, play_id=play_id)
            self.player_state = {"track": track, "time": max(0, position), "volume": volume,
                                 "paused": self.prayer_locked or bool(state.get("paused", True)),
                                 "at": time.time() * 1000}
            if (self.store and track and not self.player_state["paused"] and state.get("started", True)
                    and track["play_id"] != self.last_played):
                self.store.record_play(track)
                self.last_played = track["play_id"]
            self.updated = time.monotonic()
            self._save()
            return True

    def start_prayer_lock(self, prayer: str) -> None:
        with self.lock:
            self.prayer_locked = True
            self.prayer_name = prayer
            if self.player_state:
                self.player_state = self._snapshot()
                self.player_state["paused"] = True
                self._save()
                self.player_state["at"] = time.time() * 1000

    def end_prayer_lock(self, resume=False) -> None:
        with self.lock:
            self.prayer_locked = False
            self.prayer_name = None
            if resume and self.player_state and self.player_state.get("track"):
                self.player_state["paused"] = False
                self.updated = None
                self._save()
