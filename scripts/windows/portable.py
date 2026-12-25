"""Windows USB entry point. The embedded interpreter lives in Runtime/."""
from getpass import getpass
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time

from werkzeug.security import generate_password_hash


def admin_hash(data):
    path = data / ".admin"
    if path.is_file():
        return path.read_text(encoding="ascii").strip()
    print("First use: create an Admin password for this USB copy (8+ characters).")
    while True:
        password = getpass("New password (hidden): ")
        if len(password) >= 8 and password == getpass("Repeat password: "):
            break
        print("Passwords must match and have at least 8 characters.")
    digest = generate_password_hash(password)
    with path.open("x", encoding="ascii") as output:
        output.write(digest)
    return digest


def open_player(port):
    for _ in range(100):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                break
        except OSError:
            time.sleep(0.1)
    else:
        return
    url = f"http://localhost:{port}/"
    try:
        os.startfile(url, cwd=os.getcwd())
    except OSError:
        print(f"Open {url} in your browser.")


def check_storage(data):
    data.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=data) as probe:
        probe.write(b"1")
        probe.flush()


def select_storage(data):
    try:
        check_storage(data)
        return data
    except OSError as error:
        if getattr(error, "winerror", None) != 19 and not isinstance(error, PermissionError):
            raise
        print(f"Windows blocked writing to {data}. {error}")
    print("To keep your library portable, use a writable drive or copy the whole GoMusic folder.")
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        raise SystemExit("No local storage available.")
    profile = Path(local) / "GoMusicPortable" / "Data"
    print(f"Optional separate PC library: {profile}")
    print("Music, Admin password and settings stay on this PC. USB data will not be copied or synced.")
    if input("Type LOCAL to use this PC library, or press Enter to quit: ").strip().upper() != "LOCAL":
        raise SystemExit("Stopped.")
    check_storage(profile)
    return profile


def main():
    runtime = Path(sys.executable).resolve().parent
    # Browsers and helpers can outlive the server and lock an inherited working directory.
    os.chdir(os.environ["SystemRoot"])
    installed = "--installed" in sys.argv
    if installed:
        sys.argv.remove("--installed")
        data = Path(os.environ["LOCALAPPDATA"]) / "GoMusic" / "Data"
        check_storage(data)
    else:
        data = select_storage(runtime.parent / "Data")
    os.environ["PATH"] = str(runtime) + os.pathsep + os.environ.get("PATH", "")
    os.environ["DENO_DIR"] = str(data / "Cache" / "deno")
    os.environ["XDG_CACHE_HOME"] = str(data / "Cache")
    os.environ["PIP_CONFIG_FILE"] = os.devnull
    os.environ["PIP_NO_CACHE_DIR"] = "1"
    os.environ["GOMUSIC_DATA"] = str(data)
    from gomusic import app
    if not installed:
        app.ADMIN_PASSWORD_HASH = admin_hash(data)
    print("Keep this window open. Press Ctrl+C to stop GoMusic.")
    app.main(on_start=lambda port: threading.Thread(target=open_player, args=(port,), daemon=True).start())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
