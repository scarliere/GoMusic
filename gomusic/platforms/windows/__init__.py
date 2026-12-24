"""Windows package managers and executable discovery."""

import os
from pathlib import Path

ELEVATED = set()


def installers(tool: str) -> list[list[str]]:
    package = "Gyan.FFmpeg" if tool == "ffmpeg" else "DenoLand.Deno"
    return [
        ["winget", "install", "--id", package, "--exact", "--accept-package-agreements",
         "--accept-source-agreements", "--disable-interactivity"],
        ["choco", "install", tool, "-y"],
        ["scoop", "install", tool],
    ]


def add_winget_ffmpeg_to_path() -> None:
    """Find Winget's versioned FFmpeg directory when shell PATH is stale."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return
    package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    matches = list(package_root.glob("Gyan.FFmpeg_*/*/bin/ffmpeg.exe"))
    if matches:
        binary_dir = str(matches[-1].parent)
        paths = os.environ.get("PATH", "").split(os.pathsep)
        if binary_dir not in paths:
            os.environ["PATH"] = os.pathsep.join([binary_dir, *paths])


def add_winget_deno_to_path() -> None:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return
    package_root = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
    matches = list(package_root.glob("DenoLand.Deno_*/deno.exe"))
    if matches:
        binary_dir = str(matches[-1].parent)
        paths = os.environ.get("PATH", "").split(os.pathsep)
        if binary_dir not in paths:
            os.environ["PATH"] = os.pathsep.join([binary_dir, *paths])


def refresh_path() -> None:
    """Make package-manager PATH changes visible in the current process."""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment") as key:
            machine_path = winreg.QueryValueEx(key, "Path")[0]
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as key:
            user_path = winreg.QueryValueEx(key, "Path")[0]
        os.environ["PATH"] = f"{machine_path};{user_path}"
    except (OSError, ImportError):
        pass
    add_winget_ffmpeg_to_path()
