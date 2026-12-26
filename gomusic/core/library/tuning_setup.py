"""Optional local stable-ts environment. No network work until Admin requests it."""
import hashlib
import io
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import wave
from zipfile import ZipFile

import requests
from filelock import FileLock, Timeout


# SHA-256 of uv 0.9.26 and imageio-ffmpeg 0.6.0 wheels from PyPI.
WHEELS = {
    "Windows-x86_64": ("0315fc321f5644b12118f9928086513363ed9b29d74d99f1539fda1b6b5478ab",
                       "02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a"),
    "Darwin-x86_64": ("b815e3b26eeed00e00f831343daba7a9d99c1506883c189453bb4d215f54faac",
                      "9d2baaf867088508d4a3458e61eeb30e945c4ad8016025545f66c4b5aaef0a61"),
    "Darwin-arm64": ("1b012e6c4dfe767f818cbb6f47d02c207c9b0c82fee69a5de6d26ffb26a3ef3c",
                     "b1ae3173414b5fc5f538a726c4e48ea97edc0d2cdc11f103afee655c463fa742"),
    "Linux-x86_64": ("b7e89798bd3df7dcc4b2b4ac4e2fc11d6b3ff4fe7d764aa3012d664c635e2922",
                     "c7e46fcec401dd990405049d2e2f475e2b397779df2519b544b8aab515195282"),
    "Linux-arm64": ("60a66f1783ec4efc87b7e1f9bd66e8fd2de3e3b30d122b31cb1487f63a3ea8b7",
                    "1d47bebd83d2c5fc770720d211855f208af8a596c82d17730aa51e815cdee6dc"),
}
MODEL = {
    "config.json": "56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a",
    "model.bin": "d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9",
    "tokenizer.json": "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab",
    "vocabulary.txt": "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913",
}
MODEL_URL = "https://huggingface.co/Systran/faster-whisper-base/resolve/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/"
SCRIPT = Path(__file__).with_name("stable_provider.py")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def host():
    machine = platform.machine().lower()
    return platform.system() + "-" + {"amd64": "x86_64", "aarch64": "arm64"}.get(machine, machine)


def tuning_home():
    return Path(os.environ.get("GOMUSIC_TUNING_HOME", Path.home() / ".gomusic-tuning")).expanduser().resolve()


def interpreter(root):
    return root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def binary(name):
    return name + (".exe" if os.name == "nt" else "")


def digest(path):
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
    return sha.hexdigest()


def download(url, target, checksum):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / "download"
        with requests.get(url, stream=True, timeout=(15, 90)) as response, temp.open("wb") as out:
            response.raise_for_status()
            for chunk in response.iter_content(256 * 1024):
                out.write(chunk)
        if digest(temp) != checksum:
            raise ValueError("Checksum failed. Check your network and retry.")
        temp.replace(target)


def tool(home, name):
    ffmpeg = name == "ffmpeg"
    package = "imageio-ffmpeg/0.6.0" if ffmpeg else "uv/0.9.26"
    checksum = WHEELS[host()][int(ffmpeg)]
    tools = home / "tools"
    tools.mkdir(exist_ok=True)
    output = tools / binary(name)
    wheel = tools / (checksum + ".whl")
    if not wheel.is_file() or digest(wheel) != checksum:
        response = requests.get("https://pypi.org/pypi/" + package + "/json", timeout=30)
        response.raise_for_status()
        url = next(item["url"] for item in response.json()["urls"] if item["digests"]["sha256"] == checksum)
        if not url.startswith("https://files.pythonhosted.org/"):
            raise ValueError("Unexpected package source.")
        download(url, wheel, checksum)
    with ZipFile(wheel) as archive, tempfile.TemporaryDirectory(dir=tools) as folder:
        member = next(n for n in archive.namelist() if
                      (n.startswith("imageio_ffmpeg/binaries/ffmpeg-") if ffmpeg else n.endswith("/scripts/" + binary(name))))
        temp = Path(folder) / binary(name)
        temp.write_bytes(archive.read(member))
        temp.chmod(0o755)
        temp.replace(output)
    return output


def packages(home, progress):
    progress(12, "Preparing the Python installer")
    uv = tool(home, "uv")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("UV_", "PIP_", "PYTHON", "VIRTUAL_ENV"))}
    env.update(UV_PYTHON_INSTALL_DIR=str(home / "python"), UV_CACHE_DIR=str(home / "cache"),
               UV_NO_PROGRESS="1", UV_NO_CONFIG="1")

    def run(*args):
        subprocess.run([uv, *args], env=env, cwd=home, check=True, timeout=1800,
                       creationflags=FLAGS, stdin=subprocess.DEVNULL, capture_output=True)

    root = home / "runtime"
    progress(20, "Preparing isolated Python")
    if not probe(interpreter(root), "-"):
        if root.exists():
            # Keep a broken or interrupted environment available for recovery.
            backup = Path(tempfile.mkdtemp(dir=home, prefix="incomplete-"))
            root.rename(backup / "runtime")
        run("venv", "--python", "3.12", str(root))
    progress(35, "Installing CPU libraries and stable-ts")
    intel_mac = host() == "Darwin-x86_64"
    version = "2.2.2" if intel_mac else "2.8.0"
    options = ["numpy<2", "onnxruntime==1.19.2"] if intel_mac else []
    if host() == "Linux-x86_64":
        options.extend(["--torch-backend", "cpu"])
    args = ["pip", "install", "--python", str(interpreter(root)), "torch==" + version,
            "torchaudio==" + version, "stable-ts-whisperless==2.19.1", "faster-whisper==1.2.1",
            "ctranslate2==4.6.0", "setuptools==80.9.0", *options]
    run(*args)
    if probe(interpreter(root), "-") < 2:
        # Installed metadata can survive a damaged library. Reuse the wheel cache.
        progress(50, "Repairing damaged CPU libraries")
        run(*args, "--reinstall")

def ffmpeg_paths(home):
    system = shutil.which("ffmpeg")
    paths = [home / "tools" / binary("ffmpeg"), Path(sys.executable).parent / binary("ffmpeg")]
    if system:
        paths.append(Path(system))
    return paths


def decodes(path):
    if not path.is_file():
        return False
    try:
        sample = io.BytesIO()
        with wave.open(sample, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(bytes(320))
        result = subprocess.run([path, "-v", "error", "-f", "wav", "-i", "pipe:0",
                                 "-f", "s16le", "pipe:1"], input=sample.getvalue(),
                                capture_output=True, timeout=10, creationflags=FLAGS)
        return result.returncode == 0 and len(result.stdout) == 320
    except (OSError, subprocess.TimeoutExpired):
        return False


def fingerprint(home):
    paths = [SCRIPT, *ffmpeg_paths(home), *(home / "model" / name for name in MODEL)]
    for root in (home, home / "runtime"):
        paths.append(interpreter(root))
        for site in [root / "Lib/site-packages", *(root / "lib").glob("python*/site-packages")]:
            paths.append(site)
            paths.extend(site / name / "__init__.py" for name in
                         ("stable_whisper", "torch", "torchaudio", "faster_whisper", "ctranslate2"))
    stamps = []
    for path in paths:
        try:
            stat = path.stat()
            stamps.append((path, stat.st_size, stat.st_mtime_ns))
        except OSError:
            pass
    return stamps


def probe(python, model):
    if not python.is_file():
        return 0
    try:
        result = subprocess.run([python, "-I", SCRIPT, "--check", model], timeout=120,
                                capture_output=True, creationflags=FLAGS)
        # The child reports each successful step before attempting the next.
        lines = result.stdout.splitlines()
        if result.returncode == 0 and b"model" in lines:
            return 3
        return 2 if b"packages" in lines else int(b"python" in lines)
    except (OSError, subprocess.TimeoutExpired):
        return 0


class TuningSetup:
    def __init__(self):
        self.lock = threading.Lock()
        self.home = tuning_home()
        self.checked = None
        self.runtime = None
        self.state = dict(platform=host().replace("Darwin", "macOS"), busy=False, ready=False,
                          progress=0, message="", error=False, components={})

    def status(self, install=False):
        with self.lock:
            if self.state["busy"]:
                return self.state.copy()
            if (install and not self.state["ready"]) or self.checked != fingerprint(self.home):
                self.state.update(busy=True, ready=False, progress=0, message="Checking this host", error=False)
                threading.Thread(target=self.run, args=(install,), daemon=True, name="tuning-setup").start()
            return self.state.copy()

    def progress(self, percent, message):
        with self.lock:
            self.state.update(progress=percent, message=message)

    def inspect(self):
        home = self.home
        ffmpeg = next((p for p in ffmpeg_paths(home) if decodes(p)), None)
        missing = [name for name, checksum in MODEL.items()
                   if not (home / "model" / name).is_file() or digest(home / "model" / name) != checksum]
        level = 0
        for root in (home / "runtime", home):
            python = interpreter(root)
            level = max(level, probe(python, home / "model" if not missing else "-"))
            if level == 3 or (missing and level == 2):
                break
        components = {"Python": level >= 1, "CPU libraries": level >= 2, "FFmpeg": bool(ffmpeg),
                      "Whisper model": not missing and level == 3}
        with self.lock:
            self.state["components"] = components
            self.runtime = (python, ffmpeg) if all(components.values()) else None
        return components, missing

    def run(self, install):
        error = False
        lock = None
        message = "Download missing dependencies to enable tagging."
        try:
            parts, missing = self.inspect()
            if install and not self.runtime:
                home = self.home
                if host() not in WHEELS:
                    raise ValueError("No automatic build for this host. Use manual setup below.")
                home.mkdir(parents=True, exist_ok=True)
                lock = FileLock(str(home / "setup.lock"))
                lock.acquire(timeout=0)
                repair = not parts["CPU libraries"] or (not missing and not parts["Whisper model"])
                needed = (3500 if repair else 0) + (200 if missing else 0)
                if shutil.disk_usage(home).free < (needed + 100) * 1024**2:
                    raise ValueError("Insufficient disk space. Free up space in the tuning folder and retry.")
                if repair:
                    packages(home, self.progress)
                if not parts["FFmpeg"]:
                    self.progress(60, "Installing local FFmpeg")
                    tool(home, "ffmpeg")
                for i, name in enumerate(missing):
                    self.progress(65 + 25 * i // len(missing), "Downloading " + name)
                    download(MODEL_URL + name + "?download=true", home / "model" / name, MODEL[name])
                self.progress(92, "Verifying imports, audio decoding and offline model load")
                self.inspect()
                if not self.runtime:
                    raise ValueError("Verification failed. Check missing components and manual setup.")
            if self.runtime:
                message = "Ready to tag songs."
        except Timeout:
            error, message = True, "Another GoMusic process is installing dependencies. Retry when it finishes."
        except PermissionError:
            error, message = True, "The GoMusic account needs write access to the tuning folder."
        except (requests.RequestException, subprocess.SubprocessError):
            error, message = True, self.state["message"] + " failed. Check connectivity and disk space, then retry."
        except ValueError as exc:
            error, message = True, str(exc)
        except Exception:
            error, message = True, "Setup failed. Check host permissions and manual setup."
        finally:
            if lock is not None:
                lock.release()
            with self.lock:
                self.checked = fingerprint(self.home)
                ready = bool(self.runtime) and not error
                self.state.update(busy=False, ready=ready, progress=100 if ready else 0, error=error, message=message)
