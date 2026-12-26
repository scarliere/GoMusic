"""Standalone updater for signed GoMusic releases."""
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
from contextlib import closing
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

from filelock import FileLock
import requests

PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEA++CMkH528Ml5GCGWEnYanCBtc7rT+oZlKd3lmyMb5fU=
-----END PUBLIC KEY-----"""


def verify(archive, checksum, signature):
    from Cryptodome.PublicKey import ECC
    from Cryptodome.Signature import eddsa

    hasher = hashlib.sha256()
    with archive.open("rb") as data:
        for block in iter(lambda: data.read(1024 * 1024), b""):
            hasher.update(block)
    digest = hasher.hexdigest()
    expected = f"{digest}  {archive.name}\n".encode()
    if checksum != expected:
        raise ValueError("Checksum mismatch")
    eddsa.new(ECC.import_key(PUBLIC_KEY), "rfc8032").verify(expected, signature)


PORTABLE_FILES = ("Runtime", "Start GoMusic.cmd", "Start GoMusic LAN.cmd", "LICENSE.txt", "READ ME FIRST.txt")


def archive_name(version, portable):
    suffix = "Windows-x64-Portable" if portable else "app1"
    return f"GoMusic-{version}-{suffix}.zip"


def stage_update(releases, version, package, root, *, portable=False, progress=None):
    if not PUBLIC_KEY or root.is_relative_to(package) or package.is_relative_to(root):
        raise ValueError("Unsupported installation")
    with tempfile.TemporaryDirectory(dir=package.parent) as tmp:
        archive = Path(tmp) / archive_name(version, portable)
        for suffix, limit in ((".sha256", 256), (".sig", 64), ("", (512 if portable else 32) << 20)):
            name = archive.name + suffix
            with requests.get(f"{releases}/download/v{version}/{name}", stream=True, timeout=(5, 20)) as r:
                r.raise_for_status()
                if progress and not suffix:
                    size = r.headers.get("Content-Length", "")
                    total = int(size) if size.isascii() and size.isdecimal() and len(size) <= 10 else 0
                    if r.headers.get("Content-Encoding") or total > limit:
                        total = 0
                    progress("Downloading update", 0, total)
                with (archive.parent / name).open("xb") as output:
                    for chunk in r.iter_content(65536):
                        if output.tell() + len(chunk) > limit:
                            raise ValueError("Oversized update")
                        output.write(chunk)
                        if progress and not suffix:
                            progress("Downloading update", output.tell(), total)
        if progress:
            progress("Verifying update")
        verify(archive, archive.with_suffix(".zip.sha256").read_bytes(),
               archive.with_suffix(".zip.sig").read_bytes())
        with ZipFile(archive) as z:
            if sum(i.file_size for i in z.infolist()) > (1536 if portable else 128) << 20:
                raise ValueError("Oversized package")
            prefix = "GoMusic/Runtime/" if portable else "gomusic/"
            extras = {"GoMusic/" + name for name in PORTABLE_FILES[1:]} if portable else set()
            for name in z.namelist():
                if ((not name.startswith(prefix) and name not in extras) or "\\" in name or ":" in name
                        or any(part in ("", ".", "..") or part.endswith((" ", ".")) for part in name.split("/"))):
                    raise ValueError("Unexpected package path")
            if portable:
                required = extras | {prefix + "python.exe", prefix + "portable.py"}
                if not required.issubset(z.namelist()):
                    raise ValueError("Incomplete portable release")
            app = prefix + "Lib/site-packages/gomusic/" if portable else prefix
            if f'__version__ = "{version}"' not in z.read(app + "__init__.py").decode().splitlines():
                raise ValueError("Wrong application version")
            if progress:
                progress("Extracting update")
            z.extractall(tmp)
            if progress:
                progress("Preparing restart")
        staged = archive.parent / "staged"
        staged.mkdir()
        (archive.parent / ("GoMusic" if portable else "gomusic")).rename(staged / "candidate")
        if portable:
            # Windows locks the running interpreter. Start the swap from a separate copy.
            shutil.copytree(package, staged / "helper",
                            ignore=shutil.ignore_patterns("ffmpeg.exe", "ffprobe.exe", "deno.exe", "fpcalc.exe"))
        shutil.copyfile(__file__, staged / "worker.py")
        work = Path(tempfile.mkdtemp(prefix=".gomusic-update-", dir=package.parent))
        return staged.rename(work / "stage") / "worker.py"


def launch(command, port, version):
    child = subprocess.Popen(command)
    try:
        with requests.Session() as client:
            client.trust_env = False
            deadline = time.monotonic() + 180
            while child.poll() is None and time.monotonic() < deadline:
                try:
                    response = client.get(f"http://127.0.0.1:{port}/api/version", timeout=1,
                                          allow_redirects=False)
                    if response.ok and response.json().get("version") == version:
                        return child
                except (requests.RequestException, ValueError):
                    pass
                time.sleep(.5)
        raise RuntimeError("Updated server failed its startup check")
    except Exception:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=30)
        raise


def install(work, package, root, command, port, version, *, portable=False):
    old = work / "previous"
    candidate = work / "candidate"
    targets = [(package, candidate, old)]
    if portable:
        old.mkdir()
        targets = [(package.parent / name, candidate / name, old / name) for name in PORTABLE_FILES]
    moves = []
    started = False
    try:
        with FileLock(root / ".server.lock", timeout=30):
            backup = Path(tempfile.mkdtemp(prefix=".gomusic-backup-", dir=root.parent)) / "room"
            print(f"Backing up room to {backup}", flush=True)
            shutil.copytree(root, backup, symlinks=True, ignore=shutil.ignore_patterns(".server.lock"))
            for current, new, saved in targets:
                if current.exists():
                    current.rename(saved)
                    moves.append((saved, current))
                new.rename(current)
                moves.append((current, new))
        started = True
        database = root / "gomusic.db"
        if database.is_file():
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("""INSERT INTO update_history(version,started,backup,previous)
                              VALUES(?,?,?,?)""", (version, int(time.time()), backup.parent.name, work.parent.name))
        return launch(command, port, version)
    except Exception as error:
        print(f"Update failed: {error}", flush=True)
        with FileLock(root / ".server.lock", timeout=30):
            for source, dest in reversed(moves):
                source.rename(dest)
            if started:
                failed = backup.parent / "failed-room"
                failed.mkdir()
                for entry in root.iterdir():
                    if entry.name != ".server.lock":
                        entry.rename(failed / entry.name)
                for entry in backup.iterdir():
                    entry.rename(root / entry.name)
        print("Restarting previous version.", flush=True)
        return subprocess.Popen(command)


if __name__ == "__main__":
    _, package, root, port, version, *args = sys.argv
    runtime = Path(package)
    portable = args[:1] == ["--portable"]
    command = ([runtime / "python.exe", "-B", "-X", "utf8", runtime / "portable.py",
                "--host", args[1], "--port", port] if portable else [sys.executable, *args])
    process = install(Path(__file__).parent, runtime, Path(root), command, port, version, portable=portable)
    if not portable:
        sys.exit(process.wait())
