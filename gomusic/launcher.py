"""Dependency-aware launcher for GoMusic."""

import subprocess
import sys
import shutil
from collections.abc import Callable

from gomusic.platforms import (
    deno_installer_command,
    deno_path,
    tool_version,
    ffmpeg_available,
    installer_command,
    javascript_runtime_available,
    refresh_path,
)


def _ensure_tool(name, available, installer, run, instructions, *, prompt=False):
    if available():
        return
    command = installer()
    if command is None:
        raise RuntimeError(instructions)
    if prompt and not (sys.stdin and sys.stdin.isatty() and
                       input(f"Install {name} with {command[0]} for downloads? [y/N] ").strip().lower() in {"y", "yes"}):
        raise RuntimeError(instructions)
    print(f"Missing dependency: {name}. Installing with {command[0]}...")
    run(command, check=True)
    refresh_path()
    if not available():
        raise RuntimeError(f"{name} is still unavailable on PATH. Open a new terminal and retry.")
    print(f"{name} ready.")


def ensure_ffmpeg(run: Callable[..., subprocess.CompletedProcess] = subprocess.run, *, prompt=False) -> None:
    _ensure_tool("FFmpeg and FFprobe", ffmpeg_available, installer_command, run,
                 "FFmpeg and FFprobe are required, but no supported package manager was found. "
                 "Install FFmpeg from https://ffmpeg.org/download.html and run GoMusic again.", prompt=prompt)


def ensure_javascript_runtime(run: Callable[..., subprocess.CompletedProcess] = subprocess.run, *, prompt=False) -> None:
    _ensure_tool("Deno", javascript_runtime_available, deno_installer_command, run,
                 "Deno 2.3+ is required for reliable YouTube downloads. Install it from "
                 "https://docs.deno.com/runtime/getting_started/installation/ and run GoMusic again.", prompt=prompt)


def main() -> None:
    """Validate native dependencies, then start GoMusic."""
    if "-h" not in sys.argv[1:] and "--help" not in sys.argv[1:]:
        for ensure in (ensure_ffmpeg, ensure_javascript_runtime):
            try:
                ensure(prompt=True)
            except (EOFError, OSError, RuntimeError, subprocess.SubprocessError) as error:
                print(f"Downloads unavailable. {error} Local MP3 playback is available.", file=sys.stderr)
        for name, path in (("ffmpeg", shutil.which("ffmpeg")), ("ffprobe", shutil.which("ffprobe")),
                           ("deno", deno_path())):
            print(f"{name}: {tool_version(path) or 'unavailable'}")
    from gomusic.app import main as run_app

    run_app()
