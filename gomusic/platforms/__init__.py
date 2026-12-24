"""Select host tools without running installers during import."""

import os
import platform
import shutil
import subprocess
import re
from pathlib import Path
from collections.abc import Callable

from . import linux, macos, windows


Command = list[str]


def ffmpeg_available(which: Callable[[str], str | None] = shutil.which) -> bool:
    """FFmpeg installs are usable only when both runtime tools are present."""
    if platform.system() == "Windows" and which is shutil.which:
        windows.add_winget_ffmpeg_to_path()
    return which("ffmpeg") is not None and which("ffprobe") is not None


def _elevated(command: Command) -> Command:
    if platform.system() == "Windows" or not hasattr(os, "geteuid") or os.geteuid() == 0:
        return command
    sudo = shutil.which("sudo")
    return [sudo, *command] if sudo else command


def _installer(tool, system, which):
    host = {"Windows": windows, "Darwin": macos, "Linux": linux}.get(system or platform.system())
    if host:
        for command in host.installers(tool):
            if which(command[0]):
                return _elevated(command) if command[0] in host.ELEVATED else command
    return None


def installer_command(
    system: str | None = None, which: Callable[[str], str | None] = shutil.which
) -> Command | None:
    """Return the first supported native FFmpeg installation command."""
    return _installer("ffmpeg", system, which)


def deno_path():
    if platform.system() == "Windows":
        windows.add_winget_deno_to_path()
    local = Path.home() / ".deno" / "bin" / ("deno.exe" if os.name == "nt" else "deno")
    return shutil.which("deno") or shutil.which(str(local))


def tool_version(path):
    if not path:
        return None
    try:
        flag = "--version" if Path(path).stem.lower() == "deno" else "-version"
        result = subprocess.run([path, flag], capture_output=True, text=True, timeout=5, check=True,
                                errors="replace")
        return result.stdout.partition("\n")[0].strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def javascript_runtime_available():
    version = tool_version(deno_path()) or ""
    match = re.match(r"deno (\d+)\.(\d+)\.", version)
    return bool(match and tuple(map(int, match.groups())) >= (2, 3))


def deno_installer_command(
    system: str | None = None, which: Callable[[str], str | None] = shutil.which
) -> Command | None:
    return _installer("deno", system, which)


def refresh_path():
    if platform.system() == "Windows":
        windows.refresh_path()
