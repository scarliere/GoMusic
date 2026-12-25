# GoMusic

GoMusic lets everyone on the same local network add songs to one shared queue. Run it on the computer connected to your speakers. Guests join from a phone or laptop using a browser.

**Windows 10/11 x64** [Download GoMusic v0.16.0-beta.2](https://github.com/scarliere/GoMusic/releases/tag/v0.16.0-beta.2). Extract the entire portable ZIP to a writable folder and open **Start GoMusic.cmd**. Create your Admin password in the console. No Python or media tool installation is needed. The beta is unsigned.

For guest access, set a room PIN, stop the local server with Ctrl+C and open **Start GoMusic LAN.cmd** on a trusted network. See [portable setup and upgrades](technical.md#portable-windows-preview-on-develop).

## Run from source

Download or clone the repository, then open a terminal in the folder containing `pyproject.toml`. Windows and Linux need Python 3.10 or newer with pip and virtual environments.

**Windows** · PowerShell

```powershell
.\scripts\windows\install.ps1
.\scripts\windows\run.ps1
```

**Linux** · Terminal

```sh
sh scripts/linux/install.sh
sh scripts/linux/run.sh
```

**macOS** · On Apple Silicon, open `scripts/macos` and run `install.command`, then `run.command`. See the [Mac guide](docs/macos.md) for Homebrew and login services.

You only need the install step on first use and after updating. For a smaller installation without YouTube support, follow [MP3-only setup](technical.md#manual-installation-for-windows-and-linux).

## Play your first song

1. Open [localhost:5555](http://localhost:5555) on the host. Set an Admin password if prompted, choose your speakers and enter a display name.
2. Open **Add Music**, upload an MP3 and click **+ Queue** in the library. Keep the player tab and server running.
3. Check **Prayer times** before inviting guests. New rooms start with 20-minute pauses enabled for Brunei-Muara.
4. Open **Invite guests** and share the room link. You can enable a QR code or set a guest PIN in **Admin → Room settings**.

Use a trusted local network. GoMusic uses unencrypted HTTP. Keep the server off the public internet.

## Using GoMusic

- [Select songs](technical.md#selecting-songs) to queue them in order or save a playlist.
- [Turn on Auto DJ](technical.md#auto-dj-and-playback) to keep music playing between requests.
- [Manage the library](technical.md#duplicate-songs), review duplicates and correct song details.
- [Set up lyrics](technical.md#lyrics-and-listening-statistics) and [album artwork](technical.md#album-artwork).

## Upgrading

For portable beta.1, stop GoMusic and extract the new ZIP into a **different folder**. Copy the entire stopped `Data` folder beside the new `Runtime`. Never merge two rooms. If you used LOCAL, back up `%LOCALAPPDATA%\GoMusicPortable\Data` and use a copy of that room. Keep the old folder intact for rollback.

Starting with beta.2, **Admin > GoMusic updates** checks GitHub at startup and daily. Choose Beta and stable for previews. This prerelease requires manual installation until a trusted signing key ships.


Stop GoMusic and [back up the entire room folder](technical.md#keep-the-same-library) before updating. Stored room passwords carry over. If your room used the old shared password, create a new one on the host at localhost.

## Project links

[Technical guide](technical.md) · [Troubleshooting playback](technical.md#playback-diagnostics) · [Roadmap](roadmap.md) · [Release history](release/CHANGELOG.md)

GoMusic is derived from PiKaraoke. See the [GNU GPL v3 license](LICENSE).
