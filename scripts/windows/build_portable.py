"""Build the portable Windows x64 release with Python 3.11+ from the project root."""
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from urllib.request import urlretrieve
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
CACHE = Path("build/windows")
VERSION = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
OUTPUT = Path(f"dist/GoMusic-{VERSION}-Windows-x64-Portable.zip")


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def fetch(name, url, checksum):
    path = CACHE / name
    if not path.exists():
        urlretrieve(url, path)
    if digest(path) != checksum:
        raise ValueError(f"Checksum mismatch for {path}. Check the download before retrying.")
    return path


def build(root):
    runtime = root / "Runtime"
    packages = runtime / "Lib/site-packages"
    packages.mkdir(parents=True)
    python = fetch("python.zip", "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
                   "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38")
    with ZipFile(python) as archive:
        archive.extractall(runtime)
    (runtime / "python313._pth").write_text("python313.zip\n.\nLib/site-packages\n", encoding="ascii")

    ffmpeg = fetch("ffmpeg.zip", "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip",
                   "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd")
    with ZipFile(ffmpeg) as archive:
        for source, target in (("bin/ffmpeg.exe", "ffmpeg.exe"), ("bin/ffprobe.exe", "ffprobe.exe"),
                               ("LICENSE", "ffmpeg-LICENSE.txt"), ("README.txt", "ffmpeg-README.txt")):
            with archive.open("ffmpeg-9.1-essentials_build/" + source) as src, (runtime / target).open("wb") as out:
                shutil.copyfileobj(src, out)

    fpcalc = fetch("fpcalc.zip",
                   "https://github.com/acoustid/chromaprint/releases/download/v1.6.2/chromaprint-fpcalc-1.6.2-windows-x86_64.zip",
                   "b74369726676670af3ab0eadff45f960cf969fdf4a87a971ba37eaf8d530e874")
    with ZipFile(fpcalc) as archive, (runtime / "fpcalc.exe").open("wb") as out:
        with archive.open("chromaprint-fpcalc-1.6.2-windows-x86_64/fpcalc.exe") as src:
            shutil.copyfileobj(src, out)
    license_file = fetch("chromaprint-license.txt",
                         "https://raw.githubusercontent.com/acoustid/chromaprint/v1.6.2/LICENSE.md",
                         "562cfe59627e0c4e8e3b066f3ff2e9736f83811ffe4c6c2c7796595aa7595ebd")
    shutil.copyfile(license_file, runtime / "chromaprint-LICENSE.txt")

    deno = fetch("deno.tgz", "https://registry.npmjs.org/@deno/win32-x64/-/win32-x64-2.9.9.tgz",
                 "d1a9d1a73fb56c89e2bcd41b7de547a097452bc8a03f25969d1d76c74222010e")
    with tarfile.open(deno) as archive, (runtime / "deno.exe").open("wb") as out:
        shutil.copyfileobj(archive.extractfile("package/deno.exe"), out)
    license_file = fetch("deno-license.txt", "https://raw.githubusercontent.com/denoland/deno/v2.9.9/LICENSE.md",
                         "f62497fffecc0852960c8d3e6934b9db86d16396e9b604072e923892cae3a588")
    shutil.copyfile(license_file, runtime / "deno-LICENSE.txt")

    lock = HERE / "portable-requirements.txt"
    wheels = CACHE / "wheels"
    hashes = {line.split("sha256:")[1] for line in lock.read_text().splitlines()}
    def verified_wheels():
        return {digest(p): p for p in wheels.glob("*.whl")}
    files = verified_wheels()
    if hashes - files.keys():
        subprocess.run([sys.executable, "-m", "pip", "download", "--require-hashes", "--no-deps",
                        "--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.13",
                        "--implementation", "cp", "--abi", "cp313", "-d", wheels, "-r", lock], check=True)
        files = verified_wheels()
    for expected in sorted(hashes):
        with ZipFile(files[expected]) as archive:
            if any(".data/" in item and ".data/data/" not in item for item in archive.namelist()):
                raise ValueError(f"Wheel requires installation mapping: {files[expected]}")
            archive.extractall(packages, [item for item in archive.namelist() if ".data/data/" not in item])
    shutil.copyfile(lock, runtime / "dependencies.txt")

    # Only tracked application files belong on the USB. Never ship the host's Admin hash.
    for path in subprocess.check_output(["git", "ls-files", "gomusic"], text=True).splitlines():
        dest = packages / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if path == "gomusic/app.py":
            code, count = re.subn(r"^ADMIN_PASSWORD_HASH = .*", "ADMIN_PASSWORD_HASH = None",
                                  Path(path).read_text(encoding="utf-8"), flags=re.M)
            if count != 1 or "scrypt:" in code:
                raise ValueError("Check portable Admin credential isolation")
            dest.write_text(code, encoding="utf-8")
        else:
            shutil.copyfile(path, dest)
    shutil.copyfile(HERE / "portable.py", runtime / "portable.py")
    guide = (HERE / "portable-readme.txt").read_text(encoding="utf8")
    (root / "READ ME FIRST.txt").write_text(guide.replace("{VERSION}", VERSION), encoding="utf8")
    shutil.copyfile("LICENSE", root / "LICENSE.txt")
    for suffix, host in (("", "127.0.0.1"), (" LAN", "0.0.0.0")):
        command = f'''@echo off
setlocal DisableDelayedExpansion
title GoMusic {VERSION} Portable{suffix}
echo Starting GoMusic from USB. Please wait...
"%~dp0Runtime\\python.exe" -B -X utf8 "%~dp0Runtime\\portable.py" --host {host} --port 5555 --next-port
if errorlevel 1 pause
'''
        (root / f"Start GoMusic{suffix}.cmd").write_text(command, encoding="ascii", newline="\r\n")


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as staging:
        folder = Path(staging) / "GoMusic"
        build(folder)
        with ZipFile(OUTPUT, "w", ZIP_DEFLATED, compresslevel=5) as archive:
            for path in sorted(folder.rglob("*")):
                if path.is_file():
                    archive.write(path, path.relative_to(staging))
    with ZipFile(OUTPUT) as archive:
        assert archive.testzip() is None
    outputs = [OUTPUT]
    if len(sys.argv) == 3 and sys.argv[1] == "--installer":
        setup = OUTPUT.with_name(f"GoMusic-{VERSION}-Windows-x64-Setup.exe")
        with tempfile.TemporaryDirectory(dir=CACHE) as staging:
            with ZipFile(OUTPUT) as archive:
                archive.extractall(staging)
            subprocess.run([sys.argv[2], "/Q", f"/DVersion={VERSION}",
                            f"/DSource={Path(staging).resolve() / 'GoMusic'}",
                            f"/O{setup.parent.resolve()}", f"/F{setup.stem}", HERE / "setup.iss"], check=True)
        outputs.append(setup)
    for path in outputs:
        checksum = f"{digest(path)}  {path.name}\n"
        path.with_suffix(path.suffix + ".sha256").write_text(checksum, encoding="ascii", newline="\n")
        print(checksum)
