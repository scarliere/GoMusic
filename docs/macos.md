# GoMusic for Mac mini M1

Mac commands are in `scripts/macos/`. Keep the entire project together. Existing login services can continue using the root `run.command`. After an upgrade, confirm the player opens and the same library appears. Check the service logs after the next login.

## Artwork upgrade

After saving edits, restart GoMusic during a playback break and refresh the open browsers. The launcher installs Pillow if missing. If installation fails, playback remains available with fallback artwork. Run `install.command` with internet access to install the dependencies. Background matching can take hours for a large library. To disable online cover searches, set `GOMUSIC_ONLINE_ARTWORK=0` in the service environment before startup. See [artwork controls and data sent](../technical.md#album-artwork).

## Install

1. Extract the ZIP file into a permanent folder, such as `~/Applications/GoMusic`.
2. Open `scripts/macos/`. Control-click `install.command`, choose **Open**, and confirm the first launch.
3. If Apple Command Line Tools are missing, finish Apple's installation and run `install.command` again.
4. Run `run.command` for a normal foreground launch.
5. Optionally run `install-service.command` to keep GoMusic running headlessly after login.

The installer checks before installing anything. It uses Homebrew for Python, FFmpeg, and Deno, then installs GoMusic and its Python packages into the bundle's `.venv` directory.

`launcher.py` remains the main application entry point. It checks for FFmpeg, FFprobe and Deno 2.3+ at startup. The interactive launcher asks before installation and local MP3s work if a download tool is missing. On first use open localhost to set a new room password. Existing rooms keep their credentials. See the [local-only setup and login checks](../technical.md#start-the-server-at-login).

## Data and logs

- Music and database: `~/Library/Application Support/GoMusic`
- Service logs: `~/Library/Logs/GoMusic`
- Player: `http://localhost:5555`

GoMusic listens on the Mac's LAN interfaces. macOS may ask whether Python should accept incoming network connections; choose **Allow** for other LAN devices to connect.

## Service management

- Install/start at login: `install-service.command`
- Remove the login service: `uninstall-service.command`

Removing the service does not delete music, metadata, or cached artist catalogs.

## Terminal fallback

If macOS does not preserve executable permissions after extraction:

```bash
cd ~/Applications/GoMusic/scripts/macos
chmod +x *.command
./install.command
```
