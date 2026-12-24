"""Safe macOS Bluetooth speaker discovery, routing, and shared status."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import threading
import time
from collections.abc import Callable


class BluetoothManager:
    def __init__(self, store, room, socketio, *, system: str | None = None,
                 which: Callable[[str], str | None] = shutil.which,
                 run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
                 clock: Callable[[], float] = time.monotonic):
        self.store, self.room, self.socketio = store, room, socketio
        self.system, self.which, self.run, self.clock = system or platform.system(), which, run, clock
        self.blueutil = which("blueutil")
        self.switch_audio = which("SwitchAudioSource")
        self.lock = threading.Lock()
        self.running = False
        self.last_request = -1000.0
        self._stop = threading.Event()
        self._status = {"supported": self.system == "Darwin", "available": False,
                        "configured": False, "connected": False, "output_selected": False,
                        "ready": False, "running": False, "message": "Bluetooth status is loading"}

    def _command(self, command: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
        return self.run(command, capture_output=True, text=True, timeout=timeout, check=False)

    def paired_devices(self) -> list[dict]:
        if self.system != "Darwin" or not self.blueutil:
            return []
        result = self._command([self.blueutil, "--paired", "--format", "json"])
        if result.returncode:
            raise RuntimeError((result.stderr or "Unable to list paired Bluetooth devices").strip())
        try:
            payload = json.loads(result.stdout or "[]")
        except json.JSONDecodeError as error:
            raise RuntimeError("blueutil returned an unreadable device list") from error
        devices = payload if isinstance(payload, list) else payload.get("devices", [])
        clean = []
        for item in devices:
            address = str(item.get("address") or item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            if address and name:
                clean.append({"address": address, "name": name,
                              "connected": bool(item.get("connected", False))})
        return sorted(clean, key=lambda item: item["name"].casefold())

    def outputs(self) -> list[str]:
        if self.system != "Darwin" or not self.switch_audio:
            return []
        result = self._command([self.switch_audio, "-a", "-t", "output"])
        if result.returncode:
            raise RuntimeError((result.stderr or "Unable to list audio outputs").strip())
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def current_output(self) -> str:
        if not self.switch_audio:
            return ""
        result = self._command([self.switch_audio, "-c", "-t", "output"])
        return result.stdout.strip() if result.returncode == 0 else ""

    def system_outputs(self, select=None):
        if not self.switch_audio:
            raise RuntimeError("SwitchAudioSource unavailable")
        names = self.outputs()
        if select is not None:
            if select not in names:
                raise ValueError("Output is no longer connected.")
            result = self._command([self.switch_audio, "-s", select, "-t", "output"])
            if result.returncode:
                raise RuntimeError("Could not change Mac output")
        devices = [{"id": name, "name": name, "available": True} for name in names]
        return devices, self.current_output()

    def target(self) -> dict | None:
        address = self.store.setting("bluetooth.address")
        name = self.store.setting("bluetooth.name")
        if not address or not name:
            return None
        return {"address": address, "name": name,
                "output_name": self.store.setting("bluetooth.output_name", name) or name}

    def configure(self, address: str, output_name: str | None = None) -> dict:
        match = next((item for item in self.paired_devices()
                      if item["address"].casefold() == address.strip().casefold()), None)
        if not match:
            raise ValueError("Select a device that is currently paired with this Mac")
        chosen_output = (output_name or match["name"]).strip()
        if output_name and chosen_output not in self.outputs():
            raise ValueError("Select an audio output reported by this Mac")
        self.store.save_setting("bluetooth.address", match["address"])
        self.store.save_setting("bluetooth.name", match["name"])
        self.store.save_setting("bluetooth.output_name", chosen_output)
        return self.refresh_status()

    def auto_configure_default(self) -> None:
        if self.target() or self.system != "Darwin" or not self.blueutil:
            return
        desired = os.environ.get("GOMUSIC_BLUETOOTH_SPEAKER_NAME")
        if not desired:
            return
        try:
            match = next((item for item in self.paired_devices()
                          if item["name"].casefold() == desired.casefold()), None)
            if match:
                self.configure(match["address"], os.environ.get("GOMUSIC_AUDIO_OUTPUT_NAME"))
        except (RuntimeError, ValueError, subprocess.SubprocessError, OSError):
            pass

    def _is_connected(self, address: str) -> bool:
        if not self.blueutil:
            return False
        result = self._command([self.blueutil, "--is-connected", address], timeout=5)
        return result.returncode == 0 and result.stdout.strip() == "1"

    def refresh_status(self, message: str | None = None) -> dict:
        target = self.target()
        supported = self.system == "Darwin"
        available = supported and bool(self.blueutil and self.switch_audio)
        connected = bool(available and target and self._is_connected(target["address"]))
        output_selected = bool(available and target and self.current_output() == target["output_name"])
        ready = connected and output_selected
        if message is None:
            if not supported: message = "Bluetooth output control is available on macOS only"
            elif not available: message = "Install blueutil and switchaudio-osx to control Bluetooth output"
            elif not target: message = "Choose a paired speaker in Admin"
            elif ready: message = f"{target['name']} is connected and selected"
            elif connected: message = f"{target['name']} is connected but not selected as output"
            else: message = f"{target['name']} is disconnected"
        self._status = {"supported": supported, "available": available, "configured": bool(target),
                        "target_name": target["name"] if target else None, "connected": connected,
                        "output_selected": output_selected, "ready": ready, "running": self.running,
                        "host_master": self.room.master_is_verified_host(), "message": message}
        result = dict(self._status)
        result["cooldown_seconds"] = max(0, int(15 - (self.clock() - self.last_request)))
        return result

    def status(self) -> dict:
        result = dict(self._status)
        result["host_master"] = self.room.master_is_verified_host()
        result["cooldown_seconds"] = max(0, int(15 - (self.clock() - self.last_request)))
        return result

    def broadcast(self, message: str | None = None) -> dict:
        status = self.refresh_status(message)
        self.socketio.emit("bluetooth_status", status)
        return status

    def request(self, sid: str) -> tuple[bool, str]:
        with self.lock:
            if not self.room.is_member(sid):
                return False, "Join the player before requesting speaker reconnection"
            if not self.room.master_is_verified_host():
                return False, "The Mac host must be the main player"
            if self.running:
                return False, "A speaker connection attempt is already running"
            remaining = 15 - (self.clock() - self.last_request)
            if remaining > 0:
                return False, f"Please wait {int(remaining) + 1} seconds before retrying"
            if not self.target():
                return False, "Choose a paired speaker in Admin first"
            self.running = True
            self.last_request = self.clock()
        return True, "Reconnection started"

    def request_from_admin(self) -> tuple[bool, str]:
        """Start a host-authenticated Admin connection test."""
        with self.lock:
            if self.running:
                return False, "A speaker connection attempt is already running"
            self.running = True
            self.last_request = self.clock()
        return True, "Connection test started"

    def reconnect(self) -> None:
        target = self.target()
        try:
            self.broadcast(f"Reconnecting {target['name']}…" if target else "Reconnecting speaker…")
            if not target or not self.blueutil or not self.switch_audio:
                raise RuntimeError("Bluetooth output tools or target are unavailable")
            if not self._is_connected(target["address"]):
                connected = False
                for _ in range(3):
                    self._command([self.blueutil, "--connect", target["address"]], timeout=8)
                    for _ in range(5):
                        if self._is_connected(target["address"]):
                            connected = True
                            break
                        time.sleep(0.5)
                    if connected:
                        break
                if not connected:
                    raise RuntimeError(f"Could not connect to {target['name']}. Put the speaker in Bluetooth mode and retry")
            result = self._command([self.switch_audio, "-s", target["output_name"], "-t", "output"])
            if result.returncode:
                raise RuntimeError((result.stderr or "Speaker connected, but macOS output selection failed").strip())
            message = f"Audio restored to {target['name']}"
        except (RuntimeError, OSError, subprocess.SubprocessError) as error:
            message = str(error)
        finally:
            with self.lock:
                self.running = False
            self.broadcast(message)

    def monitor(self) -> None:
        self.auto_configure_default()
        while not self._stop.wait(10):
            try:
                previous = self.status()
                current = self.refresh_status()
                if current != previous:
                    self.socketio.emit("bluetooth_status", current)
            except Exception:
                pass

    def stop(self) -> None:
        self._stop.set()
