# GoMusic architecture

One running server coordinates a LAN room. The host computer runs Python. One connected browser owns audio playback and can be on a different device. Other browsers control that player and display shared state. Keep these roles separate when diagnosing silent audio or a handoff.

Start with the [feature index](FEATURES.md) for a change or [message flows](DATA-FLOW.md) for a runtime problem. The [roadmap](../roadmap.md) records product decisions and pending verification.

## Startup and boundaries

1. The source entry point is [launcher.py](../launcher.py). The installed command enters [gomusic/launcher.py](../gomusic/launcher.py). Check [pyproject.toml](../pyproject.toml) for Python 3.10+, dependencies and console scripts. The shared `_ensure_tool` helper checks external tools such as FFmpeg and a JavaScript runtime and asks before invoking a native installer interactively. Missing FFmpeg, FFprobe or Deno 2.3+ disables downloads while local playback remains usable. The optional `youtube` extra adds yt-dlp and ytmusicapi. The installer scripts include it. The help flags `-h` and `--help` skip these checks.
2. In [app.py](../gomusic/app.py), `main` handles the data directory lock and port selection. `create_app` opens the store, scans music, loads the session secret and wires Flask routes, threaded Flask-SocketIO handlers and services. It delegates the playlist page and API to [register_playlists](../gomusic/playlists.py), passing the room store, socket server and host check. It registers Add Music, YouTube search, download jobs and the Admin updater through [register_downloads](../gomusic/download_routes.py). Each room shares one `DownloaderAccess` across searches, download processing, metadata resolution, updates and restarts. Creating the app can write files.
3. Flask renders [templates](../gomusic/web/templates/) with JavaScript in [static](../gomusic/web/static/). Each room serializes ownership broadcasts in `playback_events.py` from snapshot through delivery to Socket.IO, sending demotions before promotion. The player loads `player-state.js` for ownership, playback, progress and prayer timing. Library, queue, Auto DJ and device controls have separate scripts loaded before `app.js`. Keep this order. The host also loads `display.js`, which reads the same state from a modal on the existing page. Check `navigation.js` and the individual tool scripts when a view behaves differently after navigation.
4. Check `lan_only` in app.py and [network.py](../gomusic/core/network.py) for network access. [room.py](../gomusic/room.py) handles guest PIN admission for HTTP and socket connections. Device registration, playback ownership and host admin access are separate checks. Trace `request_is_host` in app.py and `require_host_admin` in [admin_routes.py](../gomusic/admin_routes.py) before changing privileged routes. The session registration returns the shared check for Admin, room, audio, download and restart handlers. The Windows portable launcher supplies the room password hash before app creation.

[Library registration](../gomusic/library_routes.py) owns track routes, media delivery and deferred tag writes for each room. It returns `resolve_track` to the download worker and `flush_pending_tags` to playback. [History registration](../gomusic/history_routes.py) handles the page and filtered rows using the room store and host check.

[Prayer routes](../gomusic/prayer_routes.py) use the same room scheduler as playback. The application factory creates the scheduler and starts its background task outside test mode.

## State and persistence

`data_root` takes an explicit data directory first, then `GOMUSIC_DATA`, then `~/.gomusic`. Preserve the whole room directory across upgrades, including `music/`, `gomusic.db` and the private `.session-key`. Use a fresh, separate directory for development.

Startup adds a nullable catalog_duration column to tracks. Artwork lookups save the warning in the same transaction as the lookup outcome. Changes to title, artist or local duration clear stale comparisons.

Startup and completed downloads scan the music directory. A complete scan updates tracks and the SQLite `track_files` table in one transaction. Paths take precedence. An unchanged file moved to a new path keeps its ID when the device, file ID, size and modification time match exactly one old and one new entry. Uploads and tag saves also record file identity. Existing rooms need a scan before moves can be matched. Copies across volumes, ambiguous matches and filesystems without stable IDs can produce a new ID.

Scans still enumerate the whole tree. If the relative path and the stored file identity match, GoMusic skips audio and tag inspection. It always inspects files without a usable file ID. Changed, readable MP3s refresh duration and update the title and artist for ordinary imports (`metadata_source='filename'`). Manual corrections and resolver matches retain their names. The existing metadata trigger schedules cover rematching when names change.

Use `--full-rescan` on startup if an external editor preserves file size and timestamps. This forces inspection for that startup only and keeps the same metadata protections. Subsequent downloads use incremental inspection.

Missing files keep their database records and references. An empty readable directory hides all absent tracks until they return. A traversal or file access error leaves the previous index intact. Explicit deletion through the app still removes references.

New databases mark local password setup pending unless a portable `.admin` file exists. New credentials are hashed in the room settings. Rooms without a stored password or portable credential require localhost setup, including upgrades from the former shared password. Back up the complete stopped directory before moving. The launcher checks known locations and never switches rooms automatically.

The library stores selection order in a browser Set. Batch queue insertion takes a single SQLite write transaction and rolls back on an unavailable song. Playlist edits use the existing revision check. Host metadata changes check the previous track inside the update transaction. A room permits one in-memory selection identification task at a time. It shares downloader activity accounting and metadata resolution with existing workflows. File changes can partially succeed. The client retains failed IDs for review.

Library health reads the tracks and track_files index in a single SQLite snapshot. Missing tracks are excluded from metadata and duration counts. The `duplicate_reviews` table stores one decision per ordered pair of track IDs. Removing either track cascades to its review. A changed title, artist, filename, duration or source ID makes an earlier decision inapplicable. Reviews have no effect on song availability or the download matcher.

Room SQLite table `lyric_edits` stores the track's timing adjustment in milliseconds, review status, optional replacement lines, content signature and revision. The original sidecar stays intact. Changed active cues invalidate the previous timing and review. Host searches share the background worker and keep unsaved results in memory.

The [lyrics worker](../gomusic/core/downloads/lyrics.py) runs independently of the audio download worker, artwork processing and playback queue. The room database seeds one `lyric_jobs` row per track on upgrade. Inserts and metadata changes schedule work, including imports, uploads and album discovery. A saved edit stops automatic work. Rows retain the latest outcome, attempt count, retry deadline and optional review suggestion. Deleting the track removes its job. Manual searches take priority, followed by current playback, queued songs and other due tracks. Admin stores the optional LRCLIB contact in room settings. Network requests are sequential with timeouts and spacing. No SQLite transaction spans a lyric request. Interrupted jobs resume on startup. HTTP 429 uses Retry-After and 503 pauses the room for an hour, including across restarts. Network errors retry after 30 minutes and misses or suggestions after seven days.

Album metadata is stored on tracks as album, album artist and an indexed normalized album key. Uploads and changed-file scans read ID3 album tags; the existing metadata resolver also retains album fields from its responses. An upgrade schedules one complete tag scan while preserving file identities and move matching. Nonempty imported album tags take precedence; absent tags retain previously resolved album metadata. Artwork lookups persist newly matched album metadata in SQLite without rewriting audio files.

The artwork worker sleeps until the earliest available cover or album deadline, or indefinitely if none remains. Uploads, completed downloads, metadata edits and cover retries wake it immediately. It resolves missing album metadata before resolving artwork. Artwork.resolve_album reuses a unique local title/artist match (checking duration when available), then searches songs through Deezer, iTunes and MusicBrainz. Song responses provide album names and cover candidates together, so a second API call is unnecessary when that response already has a usable cover. Album metadata is saved even when an image request fails. Tracks with embedded, cached or manual covers also receive missing album metadata; their covers are retained. A separate tracks.album_due deadline schedules metadata-only backfill and persists weekly misses or hourly errors across restarts.

After album resolution, the artwork worker uses the current or embedded picture, then covers or embedded pictures from tracks with the same album and album artist (falling back to track artist). Unicode, case and whitespace differences are normalized; edition names remain distinct. A unique local title/artist/duration match can supply missing album metadata. Manual covers remain per-track. Shared positive results, weekly misses and hourly transient-error deadlines survive restarts through the existing covers tables. Explicit online refresh bypasses local reuse. For known albums without reusable art, searches use the album and album artist: Deezer search/album, iTunes entity=album and MusicBrainz release-group, followed by Cover Art Archive. The provider that identified a missing album is tried first using its existing cover response. Provider failures allow later providers to run. Requests have timeouts and catalog spacing, and catalog image URLs are restricted to HTTPS provider CDNs without redirects. No SQLite transaction spans a network request.

The SQLite schema and migrations live in [Store](../gomusic/core/storage/store.py). The public Store combines query groups from `core/storage/library.py`, `queue.py`, `history.py`, `playlists.py` and `settings.py`. Device registration lives with settings. Library deletion still updates queue and playlist references inside one transaction. Auto DJ uses a covering history index. Its first creation on a large existing room may require additional time and disk space. Check both table creation and existing database upgrades when changing a column. Use `with store.connect() as db:` for each transaction. SQLite commits on success or rolls back on failure, then the store closes the connection. Fetch results inside the block so callers never depend on an open cursor.

| Tables | What they hold |
| --- | --- |
| `tracks`, `devices`, `queue` | Library records, registered clients and ordered requests. Each queue row references a track and device. Multiple requests can have distinct queue IDs for the same track. |
| `playlists`, `playlist_tracks` | Shared lists with a creator device and ordered track membership. Deleting a list cascades to its membership rows. |
| `play_history`, `last_played` | Historical plays and recent track order. Track deletion nulls the history reference and removes the recent-play reference. |
| `download_history` | Download records used for history and job recovery. |
| `artist_cache`, `artist_aliases`, `artist_songs`, `artist_catalog_state` | Artist identity, alternate names and catalog lookup state. |
| `covers`, `cover_images` | Per-track artwork source and processing state with a key to shared image records. |
| `prayer_times`, `settings` | Schedule and room settings, including `playback.state`, `playback.auto_dj` and `playback.prefer_host`. |

[Playback events](../gomusic/playback_events.py) handle player joins, leases, commands, Auto DJ and disconnects. Admin transfers and device renames use the same ownership broadcaster, which notifies the previous owner before the new one. [Queue routes](../gomusic/queue_routes.py) handle HTTP requests and Socket.IO reordering.

[PlaybackRoom](../gomusic/core/playback/ownership.py) keeps connected socket IDs, ownership and lease timing in memory. A saved player snapshot supports recovery. A reconnecting socket must join again. The browser owns the live audio element and reports position, volume and pause state.

## Host differences

[Host audio](../gomusic/host_audio.py) handles setup and output selection. Check capabilities before showing controls. Keep the system default or manual OS selection usable when native integration is unavailable.

| Host | Integration to inspect | Native check on an isolated test host |
| --- | --- | --- |
| Windows | [pycaw](../gomusic/platforms/windows/audio.py) | Compare listed endpoints with Windows Sound and check the selected default. |
| macOS | [Bluetooth](../gomusic/platforms/macos/bluetooth.py), blueutil and SwitchAudioSource | Check missing-tool guidance and manual reconnect with test hardware. |
| Linux | [pactl](../gomusic/platforms/linux/audio.py) | Check sink listing and default selection with and without a reachable audio server. |

The [Windows task](../scripts/windows/service.ps1) and [Linux systemd user service](../scripts/linux/service.sh) run the installed player with an explicit existing room. They default to loopback port 5556. The browser remains responsible for audio. The Mac continues to use its LaunchAgent.

See [setup and tests](../README.md) and [Mac setup](macos.md). Follow [development isolation](../AGENTS.md) on Windows with a fresh environment, loopback, port 5556 and disposable data. Never point a test at a production room.

## Windows Setup

The installer bundles the same verified Runtime as the portable ZIP. Start shortcuts pass `--installed`, which selects `%LOCALAPPDATA%\GoMusic\Data` and browser-based Admin setup. The installer and uninstaller own program files only. Portable launches keep their existing Data and LOCAL behavior.

## Metadata review

The room adds `metadata_reviews` on startup. One row per track holds the last reversible metadata edit, a dismissed title/artist pair and a flag that keeps a manual album choice through tag rescans. Deleting a track cascades to this row. Only title and artist edits use the existing MP3 tag writer, including its deferred writes for playing songs. Explicit album selection changes the room database and refreshes automatic covers. Custom covers take precedence.

## Application updates

Each non-test host starts one background release checker. The channel is stored as `updates.channel`. Starting in 0.22.0, `update_history` records the first start of each successive version. The updater records the generated backup and previous-program directory names in the room after the swap. Failed startup restores the pre-update database. Older updaters leave no such record. Admin checks for the backup database and previous program on disk when the history opens. File presence is not an integrity check. Checking is independent of playback and yt-dlp updates. The updater checks the pinned signing key. During installation the worker reports the current stage and archive byte counts in memory. Status reads remain available while the install request holds the update lock. Development trees, unsupported layouts and releases without compatible assets require manual upgrades.

For writable Windows portable copies with adjacent Data, a separate copy of Python replaces Runtime, both launchers, LICENSE.txt and READ ME FIRST.txt from a signed full ZIP. Setup and LOCAL fallback rooms are excluded. Dedicated virtual environments use application-only updates. It stages beside the installed package, retains the previous code and copies the entire stopped room to a private sibling backup before starting the candidate. A failed startup triggers restoration. Allow space for another full room and protect backups like the original. Only full portable updates can replace runtime dependencies. Verify service supervision, locked files, disk exhaustion, interrupted upgrades and recovery on each OS before enabling it.

## Album upgrade queue

After scanning the library, the existing artwork worker compares the application version with the room setting `artwork.version` when online lookups are enabled. One transaction stores the new marker, makes missing album names due and resets delayed missing covers without a key to pending. Available tracks enter the existing scheduler. User refreshes, current playback, the queue and new additions retain priority. A restart keeps completed retries and resumes outstanding work. The application installer does not run any album searches.

`catalog_requests.py` spaces request starts within each process. Deezer searches wait at least 0.2 seconds, iTunes searches 3.1 seconds, and MusicBrainz and Cover Art Archive each use 1.05 seconds. Artist and album lookups share the MusicBrainz limit. Image hosts have separate limits. HTTP 429 and 503 use Retry-After or a 60-second fallback. Deezer quota responses also trigger a cooldown. During a cooldown other providers can still run. Provider timers are in memory, while track retry deadlines persist.

## Artwork history

Room startup creates `artwork_log` in SQLite. The worker saves a snapshot of song metadata, album, ordered decisions, outcome and scheduled retry times in the same transaction as each accepted worker result. Stale worker results are discarded. The newest 1,000 runs are retained per room. Track deletion cascades. No historical attempts are reconstructed. HTTP failures store a status or exception type without exception messages or request headers.

## Prayer availability

The scheduler reads `room.config.prayer_active` before restoring playback locks. It defaults to true independently of `prayer.enabled`, which controls automatic pauses. Disabling skips schedule checks and network calls, invalidates ongoing refreshes and clears any active prayer pause. Cached times and district, duration and pause settings remain in the room. Re-enabling checks the cache before requesting missing times.

## Optional local timing

The room owns one in-memory TuningQueue. Only explicit submissions start its serial daemon thread. It exits when the queue drains. At most 32 tags including results are retained, with a 20-minute and 1,000 nonempty line limit per track. Providers in core/library/tuning.py accept a local audio path and ordered words and return millisecond starts. The stable-ts adapter invokes stable_provider.py with a ten-minute timeout in a separate environment at ~/.gomusic-tuning (override GOMUSIC_TUNING_HOME). The setup manager in core/library/tuning_setup.py looks in runtime/ and the original manual environment for Scripts/python.exe on Windows or bin/python elsewhere. It checks local model/ weights, FFmpeg decoding and offline CPU INT8 model loading. File changes invalidate cached checks. Only an Admin request downloads components. A process lock serializes installers. Verified uv wheels provide isolated Python 3.12 and versioned CPU packages. FFmpeg can come from tools/, the app runtime, PATH or a verified imageio-ffmpeg wheel. Model files from a pinned revision are hash-checked before atomic replacement. Cache, managed Python and tools persist outside app updates. Install only under a trusted host account outside room and upgrade directories.
