"""PulseAudio and PipeWire hosts with the PulseAudio compatibility service."""
import json
import subprocess


def _pactl(*args):
    return subprocess.run(["pactl", *args], capture_output=True, text=True,
                          check=True, timeout=5).stdout.strip()


def outputs(select=None):
    sinks = json.loads(_pactl("--format=json", "list", "sinks"))
    devices = [{"id": sink["name"], "name": sink.get("description") or sink["name"],
                "available": True} for sink in sinks]
    if select is not None:
        if not any(d["id"] == select for d in devices):
            raise ValueError("Output is no longer connected.")
        _pactl("set-default-sink", select)
    return devices, _pactl("get-default-sink") if devices else None
