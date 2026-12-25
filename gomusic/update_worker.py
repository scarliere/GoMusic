"""Standalone updater for compatible application-only releases."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

from filelock import FileLock
import requests

# Pin a reviewed Ed25519 public PEM before distributing an installer-enabled build.
PUBLIC_KEY = b""


def verify(archive, checksum, signature):
    from Cryptodome.PublicKey import ECC
    from Cryptodome.Signature import eddsa

    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    expected = f"{digest}  {archive.name}\n".encode()
    if checksum != expected:
        raise ValueError("Checksum mismatch")
    eddsa.new(ECC.import_key(PUBLIC_KEY), "rfc8032").verify(expected, signature)


def stage_update(releases, version, package, root):
    if not PUBLIC_KEY or root.is_relative_to(package) or package.is_relative_to(root):
        raise ValueError("Unsupported installation")
    with tempfile.TemporaryDirectory(dir=package.parent) as tmp:
        archive = Path(tmp) / f"GoMusic-{version}-app1.zip"
        for suffix, limit in (("", 32 << 20), (".sha256", 256), (".sig", 64)):
            name = archive.name + suffix
            with requests.get(f"{releases}/download/v{version}/{name}", stream=True, timeout=(5, 20)) as r:
                r.raise_for_status()
                with (archive.parent / name).open("xb") as output:
                    for chunk in r.iter_content(65536):
                        if output.tell() + len(chunk) > limit:
                            raise ValueError("Oversized update")
                        output.write(chunk)
        verify(archive, archive.with_suffix(".zip.sha256").read_bytes(),
               archive.with_suffix(".zip.sig").read_bytes())
        with ZipFile(archive) as z:
            if sum(i.file_size for i in z.infolist()) > 128 << 20:
                raise ValueError("Oversized package")
            for name in z.namelist():
                if not name.startswith("gomusic/") or ".." in name.split("/") or "\\" in name or ":" in name:
                    raise ValueError("Unexpected package path")
            if f'__version__ = "{version}"' not in z.read("gomusic/__init__.py").decode().splitlines():
                raise ValueError("Wrong application version")
            z.extractall(tmp)
        work = Path(tempfile.mkdtemp(prefix=".gomusic-update-", dir=package.parent))
        (archive.parent / "gomusic").rename(work / "candidate")
        return Path(shutil.copyfile(__file__, work / "worker.py"))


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


def install(work, package, root, command, port, version):
    old = work / "previous"
    backup = None
    try:
        with FileLock(root / ".server.lock", timeout=5):
            backup = Path(tempfile.mkdtemp(prefix=".gomusic-backup-", dir=root.parent)) / "room"
            print(f"Backing up room to {backup}", flush=True)
            shutil.copytree(root, backup, symlinks=True, ignore=shutil.ignore_patterns(".server.lock"))
            package.rename(old)
            (work / "candidate").rename(package)
        return launch(command, port, version)
    except Exception:
        if old.exists():
            with FileLock(root / ".server.lock", timeout=5):
                if package.exists():
                    package.rename(work / "failed")
                    # Keep the attempted room for recovery, including any new data.
                    failed = backup.parent / "failed-room"
                    failed.mkdir()
                    for entry in root.iterdir():
                        if entry.name != ".server.lock":
                            entry.rename(failed / entry.name)
                    for entry in backup.iterdir():
                        entry.rename(root / entry.name)
                old.rename(package)
        print("Update failed. Restarting previous version.", flush=True)
        return subprocess.Popen(command)


if __name__ == "__main__":
    _, package, root, port, version, *args = sys.argv
    process = install(Path(__file__).parent, Path(package), Path(root), [sys.executable, *args], port, version)
    sys.exit(process.wait())
