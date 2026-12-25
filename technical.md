# GoMusic technical guide

[Back to GoMusic](README.md) · [Architecture](docs/ARCHITECTURE.md) · [Features and tests](docs/FEATURES.md) · [Data flow](docs/DATA-FLOW.md) · [Performance](docs/PERFORMANCE.md)

## Contents

- [Installation](#install-and-run), [portable Windows](#portable-windows) and [login services](#start-the-server-at-login)
- [First launch](#start-a-room-and-confirm-audio), [multiple rooms](#office-rooms-on-develop) and [speakers](#speaker-defaults-on-develop)
- [Storage and upgrades](#keep-the-same-library), [PiKaraoke imports](#convert-an-existing-pikaraoke-dump) and [downloads](#managing-downloads)
- [Song selection](#selecting-songs), [duplicate review](#duplicate-songs) and [history and playlists](#listening-history-and-playlists)
- [Lyrics and statistics](#lyrics-and-listening-statistics), [album artwork](#album-artwork) and [Auto DJ](#auto-dj-and-playback)
- [Playback diagnostics](#playback-diagnostics), [network access](#device-identity-and-lan-boundary) and [testing](#test)
- [Repository preparation](#repository-preparation), [roadmap](roadmap.md), [upgrade journal](release/UPGRADE-JOURNAL.md) and [versioning](release/VERSIONING.md)

## Repository layout

- `gomusic/core/` holds playback, library, download, storage and network logic.
- `gomusic/platforms/` selects dependency tools for Linux, macOS and Windows. Mac Bluetooth support lives in `macos/` there.
- `gomusic/app.py` connects the shared server to the templates and static assets in `gomusic/web/`.
- `launcher.py` starts a source checkout. The installed `gomusic` command uses `gomusic/launcher.py`.
- `scripts/` groups installers and launchers by operating system. The root `run.command` preserves existing Mac login services.
- `tests/` contains Python tests and `tests/browser/` contains Node.js browser simulations.
- `docs/` contains host guides. `release/` holds the versioning policy, changelog and upgrade journal. Generated packages belong in the Git-ignored `dist/` directory.

## Install and run

Windows, macOS and Linux are required host platforms. This development checkout includes terminal scripts for Windows and Linux alongside the guided Mac installer. Start with a source checkout or extracted release in a permanent folder. Run commands in the folder containing `pyproject.toml`.

### Windows Setup

The per-user installer puts the runtime in `%LOCALAPPDATA%\Programs\GoMusic` and creates Start menu shortcuts for GoMusic (loopback) and GoMusic LAN. No service is registered. Stop the previous host and back up its room. Before the first launch, copy the complete stopped portable Data folder to `%LOCALAPPDATA%\GoMusic\Data` if migrating. Never merge an existing room. Start locally, finish browser setup if prompted, verify playlists and audio, then set a PIN before starting LAN mode. Uninstall via Windows Settings > Apps. Room data stays in the profile.

For both packages run `python scripts/windows/build_portable.py --installer "path\to\ISCC.exe"` with Inno Setup 6.7.3 after testing. Use the checksums in dist. Test install, restart, upgrade and uninstall in an isolated profile.

### Portable Windows

Extract the entire Windows x64 ZIP to a short, writable path such as `E:\GoMusic`. Double-click **Start GoMusic.cmd** for local use and create a separate Admin password on first launch. The browser opens automatically. Keep the console open. The portable copy stores its database, settings, password hash and MP3s under `Data` next to `Runtime`, even after a drive letter change. A browser can retain its own identity and audio preferences on the PC.

For LAN use, configure a room PIN locally, stop the server with Ctrl+C and launch **Start GoMusic LAN.cmd**. Use only trusted networks. Before ejecting, stop the server, wait for it to exit and use Safely Remove. To upgrade or roll back, keep the old folder intact and copy its stopped `Data` folder into a fresh extraction. Check speaker selection and play a local MP3 on each new PC.

If Windows blocks writes at startup (WinError 19), press Enter and copy the stopped folder including `Data` to a writable drive. Typing `LOCAL` instead uses a separate persistent library under `%LOCALAPPDATA%\GoMusicPortable\Data` shared by portable copies for that Windows user. It never syncs back to USB.

The portable build targets Windows 10/11 x64 with a browser and permission to run USB software. It includes Python, FFmpeg, FFprobe, Deno, Chromaprint fpcalc and the Python dependencies. AcoustID requires a user-provided `ACOUSTID_API_KEY`. Local MP3 playback works without a key. No installation is needed for local music. See [portable instructions](scripts/windows/portable-readme.txt). To rebuild from a clean checkout with Python 3.11+, Git, pip and internet access, run `python scripts/windows/build_portable.py` after the tests. The builder verifies its pinned downloads and writes the archive and SHA-256 to `dist/`.

### macOS

Follow the [Mac installation guide](docs/macos.md). Open `scripts/macos/` and run `install.command` and then `run.command`. The installer uses Homebrew and targets Apple Silicon. For automatic server startup after login, use `install-service.command` instead of running a second foreground server. The service still needs an open player browser for sound.

### Windows and Linux

Use Python 3.10 or later with pip and virtual environment support. The platform installers include YouTube packages. For a local MP3 installation use the manual commands below. The interactive launcher reports tool versions and asks before installing missing download tools. Decline to continue with local music. Windows supports WinGet, Chocolatey or Scoop. Linux supports several FFmpeg package managers. Without Homebrew, install Deno 2.3 or newer separately on PATH or in `~/.deno/bin`. If downloads fail, check `ffmpeg -version`, `ffprobe -version` and `deno --version`, then restart. Login services skip installation prompts.

From a development checkout, run the following commands from the project root. The scripts use the installed command and its data directory. Repeat the install script after updating the source. To check a setup privately, use `--host 127.0.0.1 --port 5556 --data-dir .dev-data` and follow the playback checks below on port 5556.

**Windows PowerShell**

```powershell
.\scripts\windows\install.ps1
.\scripts\windows\run.ps1 --host 0.0.0.0 --port 5555
```

**Linux terminal**

```bash
./scripts/linux/install.sh
./scripts/linux/run.sh --host 0.0.0.0 --port 5555
```

### Manual installation for Windows and Linux

Use these equivalent commands for older checkouts or if local policy prevents running scripts.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\gomusic.exe --host 0.0.0.0 --port 5555
```

**Linux terminal**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/gomusic --host 0.0.0.0 --port 5555
```

Keep the terminal open while hosting. Use Ctrl+C to stop. Repeat the last command to start again. After updating the source, repeat the installation command in the same virtual environment. A base `pip install .` omits YouTube packages. Run `python -m pip install ".[youtube]"` in the same environment to enable downloads. Native FFmpeg, FFprobe and Deno 2.3+ are also needed for downloads.

### Start the server at login

First run the room interactively, finish setup and stop the server. Use the **same data directory**. The following examples register a private loopback listener on port 5556. To invite guests on a trusted LAN, pass `-Bind 0.0.0.0 -Port 5555` on Windows or append `0.0.0.0 5555` after the room directory on Linux during installation.

| Action | Windows PowerShell | Linux with systemd user services |
| --- | --- | --- |
| Register at login | `.\scripts\windows\service.ps1 install -DataDir .dev-data` | `sh scripts/linux/service.sh install .dev-data` |
| Start now | `.\scripts\windows\service.ps1 start` | `sh scripts/linux/service.sh start` |
| Show logs | `.\scripts\windows\service.ps1 logs` | `sh scripts/linux/service.sh logs` |
| Stop | `.\scripts\windows\service.ps1 stop` | `sh scripts/linux/service.sh stop` |
| Reinstall from updated source and restart | `.\scripts\windows\service.ps1 update` | `sh scripts/linux/service.sh update` |
| Remove login service | `.\scripts\windows\service.ps1 uninstall` | `sh scripts/linux/service.sh uninstall` |

The server does not start a browser or reconnect speakers. Open the player and check ownership after login. Windows uses a per-user scheduled task and `%LOCALAPPDATA%\GoMusic\server.log`. Linux uses the user journal and requires simple directory names using letters, digits, spaces, hyphens, dots or underscores. Keep the checkout and virtual environment in place. Use the manual launcher when scheduled tasks or systemd user sessions are unavailable. Removing the login service preserves data, logs and the installation. See [macOS login service instructions](docs/macos.md) for LaunchAgents.

### Start a room and confirm audio

1. Open `http://localhost:5555` on the host first. If setup appears, confirm the displayed data directory and guest links and set an Admin password of 8 to 128 characters. A speaker picker is available before you join. Apply your choice or keep the current output, then enter a display name and join. The first player normally controls audio. Keep that browser open.
2. In **Add Music**, upload an MP3 you can play. Queue it from Home and confirm that the intended speakers play it. If prompted, press **Resume audio on this device**. This checks playback independently of a YouTube search.
3. In **Admin > Room settings**, **Show prayer times and check the schedule** defaults to on. Clear it and choose **Save room** to hide Prayer times and the banner for everyone, stop MoRA lookups and end any prayer pause. Only previously playing music resumes. A request already sent can finish, but its results are discarded. Re-enable the switch to reuse the saved schedule and preferences. Under **Prayer times**, automatic pauses can be disabled separately while keeping notifications. Fresh rooms use Brunei-Muara and 20 minutes. History uses Brunei time. Auto DJ starts off.
4. Open **Admin** on the host and sign in with your room password. Passwords saved in the room database or portable `.admin` file carry over. Older rooms that used the shared application password must create a new password at `http://localhost:5555` on the host. The portable build keeps its separate password setup. **Prefer this host for playback when it joins** applies to the recognized host.
5. On the development branch, configure the room and speakers as described below. Have a guest join and queue a second song. Verify the original player keeps playing.

### Office rooms on develop

After upgrading the checkout, rerun your platform installer to install the new QR and file-lock dependencies. The first visit after upgrading may require signing into Admin again. The room initially accepts LAN guests without a PIN. To prepare a private room, start on loopback with the intended data directory, configure access, stop the server and restart on the LAN with that same directory.

- **Different computers** can use the same port. Finance might use `http://192.168.1.20:5555/` and IT `http://192.168.1.30:5555/`. Each server has its own library, queue and settings.
- **One computer** needs one port and one data directory per server. Pass `--port 5556 --data-dir "/path/to/another-room"` to the second launcher, using an appropriate local path on Windows, macOS or Linux. GoMusic refuses a data directory locked by another running launcher. If a port is taken, an interactive launch offers a free port. Use `--next-port` for automatic fallback or specify an explicit port for a stable address. Check firewall rules before sharing an alternate port.
- In **Admin → Room settings**, save a name and optionally set a 4–12 digit guest PIN. The host skips this PIN. Guest access covers pages, MP3s, APIs and Socket.IO. Setting or replacing a PIN disconnects current guests. Five failed attempts from an address trigger a five-minute wait. Use a trusted LAN because HTTP is unencrypted. A room PIN is separate from the Admin password.
- In **Invite guests**, choose the address on the guests’ network. QR codes are off by default. To display one, enable **Admin → Room settings → Show room join QR code** and select **Save room**. The code contains only the room URL. Disabling it stops new QR requests but leaves the URL usable by devices with network access. Share the PIN separately. Loopback-only launches have no LAN invitation. Restart after a network address change and share the updated link.

### Speaker defaults on develop

Open `http://localhost:5555/` on the playback computer, adjusting the port if needed. In a new room, **Computer speakers** appears with the name prompt on loopback until the host joins. Existing rooms and later changes use **Admin → Audio output**. Guests cannot change the host output.

Pair and connect Bluetooth speakers in system settings first. Choose **Refresh**, pick an available output, select **Apply & remember**, then **Test current output**. This changes the computer’s system output, which can affect other apps and rooms. GoMusic returns this browser to the system default and saves the device in the room. After restarting, compare the current and saved devices. If they differ, apply the saved choice manually. Opening the picker does not switch or reconnect a speaker.

| Host | Native setup and checks |
| --- | --- |
| Windows | Rerun `scripts/windows/install.ps1` to install the Windows-only Pycaw dependency. Check the selected output in Sound settings. Unplugged outputs reported by Windows are disabled. |
| macOS | Install `switchaudio-osx` for `SwitchAudioSource`. Check Sound → Output. Existing Bluetooth targets are preserved. |
| Linux | Use `pactl` with JSON support in a PulseAudio or compatible PipeWire session. Check the desktop Sound panel after switching. |

If native controls are unavailable, use system settings or **Admin → Audio output → Browser output**. For a browser-only choice, refresh the list, choose a speaker, use **Test audio** and **Save default**. Reload the player and verify the output. Choose **System default** to follow the OS again.

The choice applies to this browser profile and address, including the port. It affects sound while this browser owns playback. It cannot change a remote guest's speakers. Two rooms following the same system default can play through the same speaker.

Available devices depend on browser support and permissions. If shown, **Choose speaker** opens the browser picker. Some browsers only reveal other outputs after microphone permission. The optional, explicitly requested permission check immediately stops microphone tracks without recording or sending audio. You can instead use system sound settings. Plain HTTP on a LAN IP may lack browser output controls.

Mac hosts with `blueutil` and `SwitchAudioSource` can additionally select a previously paired device in **Mac Bluetooth controls**. This action tests the connection and changes the Mac system output. Existing targets are kept. New rooms have no preset speaker unless configured through `GOMUSIC_BLUETOOTH_SPEAKER_NAME`. Reconnection stays manual.

## Keep the same library

### Portable Windows folder locks

Both Windows launchers use absolute paths and the portable process changes to the Windows system directory before opening the browser. Data stays beside Runtime unless LOCAL was selected. For an older running browser that inherited Runtime, exit it once. Stop the server before renaming. Close independent terminals or editors using that folder separately. The original beta.1 and beta.2 ZIPs predate this fix.

### Upgrade a running installation

1. Finish downloads and playback. Stop the host, including any login service. Back up the entire room including hidden files. Preserve the old program and its environment.
2. Portable Windows: extract the verified ZIP into a fresh writable directory. Copy the stopped room into the new GoMusic directory as `Data`, alongside `Runtime`. If beta.1 used LOCAL, copy from `%LOCALAPPDATA%\GoMusicPortable\Data`. Do not overwrite the old files or start an empty room first.
3. Source installs: use a fresh checkout of the selected tag. Run `scripts/windows/install.ps1`, `sh scripts/linux/install.sh` or `scripts/macos/install.command`. For an existing Windows or Linux service using the same checkout, update the source first and use the service update command above. For macOS stop the login service before updating its checkout and restart it after installing.
4. Start locally with a room copy. Verify Admin login, playlists, queue, albums and playback before opening LAN access. If startup or migration fails, stop the new host and restore the previous application and its untouched room together.

Admin > GoMusic updates checks public GitHub release metadata at startup and every 24 hours, with a manual check and per-room Beta opt-in. GitHub sees the host network address. No room data is sent. Offline playback remains available. Reminders are browser-local. 0.17.0 has no signing key and requires manual upgrades. Version 0.18.0, the first build containing the trusted key, also requires manual installation. For subsequent signed Windows portable releases, select Install in Admin on the host. Keep the writable drive connected and allow space for the download, extracted runtime, helper and a full Data backup. The updater keeps the previous files under .gomusic-update-* and a room copy under .gomusic-backup-* beside Data. Protect these like the library. Verify the version and music before removing backups. Setup, LOCAL fallback and unsigned releases still require manual upgrades.


| Launch method | Default data directory |
| --- | --- |
| Windows Setup | `%LOCALAPPDATA%\GoMusic\Data` |
| Installed `gomusic` command | `.gomusic` in the account's home directory |
| Source `python launcher.py` | `.pilot-data` beside the script |
| macOS `run.command` or login service | `~/Library/Application Support/GoMusic` |

The directory contains `music/` and `gomusic.db`. A different account or launch method can open an empty library. Back up the entire directory with GoMusic stopped before switching. Use `--data-dir` with the existing directory on each command-line launch, or set `GOMUSIC_DATA` for the installed command or source launcher. The macOS wrapper sets its own environment value. Avoid running two servers against one directory.

The launcher reports other known room locations before creating a new database. It never merges libraries automatically. For a migration or restore, stop the server and copy the entire room, including hidden files and any lyrics, to a fresh directory. Retain the original and a stopped backup. Launch against the copy with `--data-dir`, check the playlist and queue order, sign in to Admin and play a test track. If anything is missing, stop the copy and restart the previous installation with its untouched original room.

## Selecting songs

In Library choose **Select**, then tap songs in the order you want. Search or change sorting without losing the selection. **Select filtered results** adds every match, including songs beyond the current page. **Select all** adds the entire available library. Clear selection keeps the mode open. Cancel exits. Selections stay in this browser tab until you reload, cancel or complete an action.

**+ Queue** appends the selection in order. **+ Playlist** creates a playlist or appends new songs to an existing one, skipping duplicates. Playlists hold up to 500 unique songs.

On the host, **Edit / More** previews the selected songs. A blank field keeps the original value. Entering a title applies that same title to every selected song. The player defers tag writes for the current track. Re-identification runs in the background and skips manual corrections. Only one selection can be re-identified at a time. Restarting the server interrupts the job.

**Remove songs permanently deletes the selected MP3s and their queue and playlist entries.** Check the filenames before typing `DELETE` and confirming. The current song is protected. Bulk file changes are processed individually. If some fail, inspect the songs left selected before retrying.

## Lyrics and listening statistics

Put a UTF-8 file such as `music/Song.lrc` beside `music/Song.mp3` with the same base name. For example:

```text
[00:01.20]First line
[00:06.00]Second line
[00:10.00]
```

On the next track load the player and Fullscreen on the host or manually assigned playback browser show the current line. Seeking in either direction follows the recording. A blank timed line clears the text. Multiple timestamps and a millisecond `[offset:+100]` are supported. The reader limits files to 256 KiB, 4,000 cues and 500 characters per line. Keep both files together when renaming. Admitted listeners can read these lyrics.

**Check timing on the host** while the song plays. Open **Fix metadata > Lyrics** and compare the highlighted line with the vocals near the start, middle and end. If the words appear late, choose Earlier. If they appear too soon, choose Later. Adjust by 0.5 or 0.1 seconds. Reset clears the timing adjustment. The preview slider leaves room playback alone. Choose Follow playback to rejoin the live position.

Choose **Verified** and **Save lyrics settings** when the timing matches. If it drifts, mark **Needs correction** or search for another recording with online lyrics enabled. Preview a match before saving. You can switch back to the original .lrc file. Changes apply to the whole room, so check whether a delay affects only one listening device before saving.

**Optional lyrics for new downloads** are off by default. Open **Admin → Lyrics for new downloads**, enter a public contact email or HTTPS project URL for [LRCLIB client identification](https://lrclib.net/docs#implementation-requirements-client-identification), and save. Clear the field and save to turn off lookups. The host sends this contact in its client header and sends the identified title, artist and rounded duration to LRCLIB.

The song is already available when the lookup starts. A separate worker saves matching timed lyrics beside the MP3 and refreshes the player if that song is playing. Existing LRC files are preserved. Missing metadata, a poor match or a provider failure leaves the song playable without downloaded lyrics. The worker handles newly completed song downloads only. Uploads, library scans, playback and requests in Up Next never start a lookup. Pending lyric jobs do not survive a server restart.

Open **History → Listening statistics** and choose Today, This week or All time. The charts count confirmed plays and identify Auto DJ contributions. The requester and weekly request charts count only played requests, grouped by display name and Monday in Brunei time. Identical display names are combined. Passive listeners are not tracked.

## Playback diagnostics

On the host, open **Admin → Playback devices → Playback diagnostics**. The server keeps the latest 50 events in memory even when this panel is closed. Restarting clears the history. Each browser connection gets a new number. The host label includes its last reported menu when available.

After an unexpected transfer, look for the owner change, the disconnect reason if available and the next permission grant. A delayed renewal alone does not move a browser down the list. The server can report a connection loss without knowing what caused it. Use the timestamps to compare events with the host's network or browser logs.

## Album artwork

On the first online start after a version change, the existing artwork worker queues unresolved albums and previously missing covers. It preserves existing covers, including custom uploads. **Albums queued** counts tracks awaiting album identification, including those with artwork. These tracks may also appear in the pending cover count. A restart continues the queue without resetting completed attempts. Online lookups can be disabled with `GOMUSIC_ONLINE_ARTWORK=0`.

Searches use the main artist and song title, compare featured credits across fields and ignore an Album Version suffix. Featured credits before artist version labels are recognized while keeping the original recording separate. When a standard album is also returned, the resolver prefers it over Deluxe, Super Deluxe, Special, Limited, Expanded, Platinum, Tour, International, Collector's, Anniversary and bonus track editions. It does not strip live, acoustic, remix or remaster labels. For collaborations, GoMusic can verify main artists in Deezer track details and prefer a confirmed one-track single when the same recording appears on multiple releases. Normal matching allows up to eight seconds of difference. If no normal match is available, verified Deezer title tracks or matching Deezer and iTunes results can still supply album and artwork without clearing the warning. A Duration mismatch pill in the library shows the catalog time when an otherwise matching song differs by more than eight seconds and no closer match resolves it. Playback keeps the local duration. The worker continues looking for eligible matches with other providers. Explicitly tagged editions remain separate. Conflicting guests, different recordings and unrelated releases are rejected. The title and artist saved in the library stay unchanged.

Open **Admin > Artwork processing > Album and artwork log** on the host. Search by title, artist or track ID, then expand a row to see the album decision, provider queries, rejection examples, cover source and scheduled retries. A song can match an album without yielding a cover. Providers after a successful match may never be called. Only completed lookups recorded since this update appear. To investigate an older miss, run another artwork search in Fix Metadata. The log keeps up to 1,000 runs per room across restarts. Deleting a track removes its entries.

On the host, open **Admin > Artwork processing** to see progress and the lookup in flight. Checked songs include covers and confirmed misses. Temporary errors appear under Retry later. The panel updates every five seconds while visible.

Between lookups, the worker checks manual requests and metadata corrections, the current song, Up Next in queue order, then new downloads and uploads. It ranks the remaining library by confirmed user-requested plays. Auto DJ plays do not increase priority. Cached covers and scheduled retry delays are respected.

Click a cover under **Fix Metadata** to upload a JPEG, PNG or WebP (8 MB and 16 megapixels maximum), search online or reset to automatic selection. A custom upload stays selected until reset. GoMusic first keeps existing album tags or reuses a unique matching song in the local library. If the album is missing, it searches song title and artist through Deezer, iTunes and MusicBrainz, including for songs that already have embedded or custom covers. The album name is saved even when its cover cannot be downloaded. Artwork resolution then retains existing covers or tries embedded pictures and cached or embedded covers from the same album. Albums are grouped by album artist (or track artist) and album title, ignoring case and extra whitespace while keeping edition labels such as Deluxe. Local recording matches can fill a missing album without a network call. When art is still needed, GoMusic reuses any cover returned by album identification, then searches Deezer, iTunes and MusicBrainz/Cover Art Archive using the album name and album artist. This avoids repeating the song search. Search online bypasses embedded pictures, shared covers and retry caches for that lookup. When a match is uncertain, the player shows initials or a music note. Video thumbnails stay in YouTube search results only.

The host sends song titles and artist names for album identification, or album names and album artists for artwork searches, to [Deezer](https://developers.deezer.com/api), [iTunes](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/) and, if needed, [MusicBrainz](https://musicbrainz.org/doc/MusicBrainz_API) and release group IDs to the [Cover Art Archive](https://coverartarchive.org/). Clients load covers from GoMusic. Set `GOMUSIC_ONLINE_ARTWORK=0` before startup to disable external artwork requests. This also disables the new song-to-album lookups; the separate existing title/artist metadata services are unchanged. Cover rights remain with their respective owners. Confirm permissions for your use and the MusicBrainz service terms before deployment.

Uploads and rescans collect album and album artist from MP3 tags. Existing metadata lookups and confident artwork matches also retain album information in the room database. Fix Metadata shows the collected album. Different artists and editions stay separate; uncertain matches keep the fallback artwork. Custom uploads remain specific to the song. Missing covers share a weekly retry and temporary failures share an hourly retry across album members. Missing album metadata retries independently, weekly for no match or hourly for a temporary error, without replacing a working cover. Admin artwork counts continue to describe covers; album backfill can continue after those counts are complete.

Windows, macOS and Linux use the same resolver and existing Pillow/requests dependencies; no new API key or OS-specific setup is required. Upgrades scan existing tags once, then resume incremental scans. In an isolated room on each host, add tagged files from one album, confirm one cover is reused, restart and check the cached result, then repeat with online artwork disabled. Windows automated checks use temporary media and mocked catalogs; native macOS/Linux and live browser checks remain outstanding.

## Convert an existing PiKaraoke dump

This keeps the source MP4 files and writes high-quality VBR MP3 files. Existing targets are skipped, so it is safe to resume.

```powershell
.venv\Scripts\gomusic-convert "D:\pikaraoke-songs" "D:\GoMusic\music"
```

Restart GoMusic to scan converted tracks, or place/upload MP3 files in the configured `music` directory. The web downloader uses `yt-dlp`, rejects YouTube playlists, and always extracts MP3 audio. Downloads run one at a time in a shared queue; the Add Music page shows live progress, download speed, and estimated time remaining. Downloaded songs can be organized into shared GoMusic playlists and appended to Up Next in saved or randomized order. Only download media you are authorized to copy.

## Managing downloads

In **Add music → Downloads**, cancel queued songs or retry failed ones. Expand **Details** for the original error. **Recent downloads** lists the latest 50 shared results. Interrupted jobs need a manual retry after restart.

On the host, sign in to **Admin → Update yt-dlp** when searches and downloads are idle. The version badge updates after a successful installation.

## Duplicate songs

On the host, **Admin > Library health** shows available songs, missing files, metadata to check and unknown durations. Expand a category to see up to 50 filenames. Refresh reads the index. Restart after restoring files so the startup scan can find them. Unknown duration alone does not establish file corruption.

When you add a YouTube result, GoMusic checks the library before queueing it. An identical YouTube ID is blocked. If another upload appears to be the same song, compare the titles and choose Cancel or OK to download anyway. The check uses metadata and duration, so it can miss duplicates or flag different recordings.

On the host, sign in to **Admin → Possible duplicates → Scan library**. Compare filenames, artists, lengths and YouTube IDs. The scan is read-only. Choose **Prefer A**, **Prefer B** or **Keep both** to record a review. Select **Reviewed** to undo it. Preferences leave playback, download warnings and both files unchanged. Use **Fix metadata** separately if you decide to edit or remove a song.

## Listening history and playlists

Open **History** to see the room's plays, who requested each song and which songs Auto DJ selected. Filter by Today, This week (Monday onwards) or All time. Times use Brunei time. Use **＋ Queue** to request another play. All players on the LAN can see the history. The server retains song and requester names after a song is deleted, but disables requeueing for that song.

**Playlists** shows each collection's creator, song count and duration. Open a saved playlist and choose **Queue shuffled** to add its tracks in random order.

## Auto DJ and playback

Use **Up next → Auto DJ** to turn continuous playback on or off for everyone. It starts off and remembers your choice. The current Auto DJ song finishes before any new requests play. Requests play in queue order, and Auto DJ waits until the last requested song finishes. When the queue is empty, it picks from the full library using request popularity, time since last play, playlist appearances, recent artist requests and infrequent plays. It avoids the last artist when possible and limits repeats in small libraries. Switching it off leaves the current song playing. Prayer pauses take priority.

After a restart, the player restores the last saved track, position and volume. If the browser blocks playback, press **Resume audio on this device**. In **Admin → Playback devices**, the host can refresh the list, transfer playback, prefer the host when it joins, check uptime and storage, or restart the server. Moving playback does not reconnect a Bluetooth speaker.

## Device identity and LAN boundary

Each browser receives a persistent random UUID in local storage and supplies a friendly name. The server records its observed IP address, user agent, and a best-effort MAC address from the host ARP table. Browsers do not expose MAC addresses or stable hardware IDs; MAC lookup can also fail across routed/VLAN networks and modern devices may randomize their MAC. The persistent UUID is therefore the primary identity.

Requests from non-private, non-loopback, and non-link-local addresses receive HTTP 403. Keep port 5555 behind the host firewall/router: application-level address checking is defense in depth, not a replacement for firewall rules.

## Test

For development, install `.[dev]` in the virtual environment and run `python -m pytest` with that environment active. Run the browser simulations from the repository root with Node.js.

```powershell
.venv\Scripts\pytest
Get-ChildItem tests/browser/*.js | ForEach-Object { node $_.FullName; if ($LASTEXITCODE) { throw $_.Name } }
```

```bash
.venv/bin/python -m pytest
for test in tests/browser/*.js; do node "$test" || break; done
```

GoMusic is based on PiKaraoke by Vic Wong. This local Git history begins with the GoMusic 0.15.2 source snapshot. Earlier upstream history is absent from this checkout. GoMusic is distributed under the [GNU GPL v3](LICENSE); the active package and command are `gomusic`.

## Repository preparation

1. Review `git status --short --branch`. Include new application files, templates, scripts, tests and the [platform workflow](.github/workflows/platforms.yml). Keep personal handoffs, development environments, generated graphs, room directories and credentials out of the published tree.
2. Inspect both the source and the history intended for publication. Older GoMusic history contains a shared Admin password hash. Use a fresh private repository with a reviewed source snapshot and no inherited history. Never reuse the shared password. Keep the original repository private and preserve its history separately.
3. Keep the license, upstream attribution and vendored notices. Check Unix launchers are executable after import. For a checkout made from an extracted archive, restore executable bits with `git update-index --chmod=+x run.command scripts/linux/*.sh scripts/macos/*.command` after adding the files.
4. Run the [tests](#test) and `python -I tests/room_restart.py` with the package installed in a disposable environment. Confirm the GitHub Actions matrix passes before tagging. Follow [versioning](release/VERSIONING.md) for a release.
