# Feature index

Use this table to find the first files to inspect. See [architecture](ARCHITECTURE.md) for storage and host boundaries and [data flow](DATA-FLOW.md) for event order.

Paths below start at [gomusic](../gomusic/). Handler names refer to [app.py](../gomusic/app.py) unless another module is named. UI scripts live in [web/static](../gomusic/web/static/). Checks start at [tests](../tests/). Each row lists related checks, which may cover only part of the feature.

| User action | UI and server entry points | Related checks |
| --- | --- | --- |
| Install or set up a new room | `launcher.py`, `platforms/`, `app.py`, `admin_routes.py`, `index.html` and `app.js`. See [login services](../technical.md#start-the-server-at-login). | `test_onboarding.py`, `test_layout.py`, `test_host_audio.py` |
| Backfill missing lyrics and review uncertain matches in Admin | Admin settings in `admin_routes.py` and `admin.js`, `core/downloads/manager.py` and `core/downloads/lyrics.py` | `test_lyrics_worker.py`, `browser/admin_artwork.js`, `browser/lyrics.js` |
| Review lyric timing and alternative matches on the host | `lyrics_routes.py`, `_lyric_editor.html`, `lyric_editor.js` and `lyric_editor.css` | `test_lyric_editor.py`, `browser/lyric_review.js` |
| Follow current and upcoming lyrics in Now Playing and fullscreen | `core/library/lyrics.py`, `lyrics_routes.py`, `lyrics.js` and `player-state.js` | `test_library_routes.py`, `browser/lyrics.js` |
| View listening statistics | `history.js`, `history_routes.py`, `core/storage/history.py` and `_statistics.html` | `test_history.py` |
| Sign in to Admin or restart the server | `admin.js` and [admin_routes.py](../gomusic/admin_routes.py) handle sessions, diagnostics, player controls, Bluetooth and restart. Room settings and downloader updates use the same access check. | `test_onboarding.py` covers local setup for new and legacy rooms. See also `test_admin.py`, `test_playback.py`, `test_recovery.py` |
| Join a room or rotate its PIN | `room.js`, `room.py` → `register_room`, `register_device`. Check both guest admission and socket reconnect. | `test_rooms.py` |
| Force a library scan | `gomusic --full-rescan` passes through `launcher.py` to `main` and `create_app` in `app.py`. See `core/library/files.py` and `Store.reconcile_library`. | `test_rooms.py`, `test_library_scan.py` |
| Select across searches and queue, save, edit or remove songs | `_selection.html`, `selection.css`, `selection.js`, `library.js`, `library_routes.py`, `queue_routes.py`, `playlists.py` | `test_library_routes.py`, `browser/selection.js` |
| Browse, search or upload MP3s | `library.js`, `app.js`, `add.js` → `tracks`, `upload_track` in [library_routes.py](../gomusic/library_routes.py). See `core/library/files.py` for scanning and MP3 inspection. | `test_library_routes.py`, `test_polish.py`, `browser/search_refresh.js` |
| Search YouTube and manage downloads | `add.js` → [download_routes.py](../gomusic/download_routes.py) for search, job endpoints and the updater. See `app.py` for `perform_download` and `core/downloads/manager.py` for retry, cancel and recovery. | `test_recovery.py`, `test_polish.py` |
| Inspect library health and save or undo duplicate reviews | Host Admin in `admin.html`, `admin.js`, `admin_routes.py` and `core/storage/library.py` | `test_duplicates.py` |
| Review duplicates or fix metadata | `edit_library.js`, `add.js`, `admin.js` → `edit_track` and `resolve_library` in `library_routes.py`, `admin_duplicates` in `admin_routes.py`. Inspect `core/library/duplicates.py`, `resolver.py` and `artist_cache.py`. Block exact YouTube IDs and confirm likely matches. | `test_duplicates.py`, `browser/duplicate_prompt.js` |
| Collect album metadata and reuse album covers | Uploads/scans in core/library/files.py and library_routes.py, core/library/albums.py identity, resolver.py metadata and core/library/artwork.py resolve_album, local reuse, and album-name artwork searches through Deezer/iTunes/MusicBrainz. Home song rows show the resolved album between artist and duration when available (library.js, browser/selection.js). Album details also appear in Fix Metadata. | test_albums.py, test_library_routes.py, test_library_scan.py |
| View covers or monitor backfill | `artwork.js`, `admin.js` → `core/library/artwork.py` and `admin_artwork` in `admin_routes.py`. Check track status separately from the image response. | `test_artwork.py`, `browser/artwork.js`, `browser/admin_artwork.js` |
| Add, remove, shuffle in random songs or reorder requests | `queue.js`, `app.js` and [queue_routes.py](../gomusic/queue_routes.py) → `add_queue`, `remove_queue`, `add_random_queue`, `queue_reorder`. Follow writes into `core/storage/queue.py`. | `test_playback.py`, especially `test_recovery_and_queue_priority`. `test_storage.py` checks conflicting reorders across two simulated clients. `test_player_events.py` checks queue broadcasts. |
| Transfer playback or investigate silence | `player-state.js`, `devices.js`, `app.js`, `admin.js` → `join_player` in [playback_events.py](../gomusic/playback_events.py), `playback_diagnostics` in `admin_routes.py`, `core/playback/ownership.py`. Compare lease renewal, permission and disconnect timing. | `test_playback.py` covers application restart with a DJ track and pending requests, both playing and paused. `test_player_events.py` checks remote controls, state delivery and overlapping transfers. On Windows, macOS and Linux run `node tests/browser/ownership.js` to simulate delayed join replies, stale permission grants and lease expiry. |
| Open Fullscreen on the host or manually assigned playback browser | `_display.html`, `display.css`, `display.js`, `player-state.js` and the host QR route in `room.py` | `test_rooms.py`, `test_layout.py`, `browser/display.js` |
| Enable Auto DJ | `auto-dj.js`, `player-state.js` → `set_auto_dj`, `dj_next` in `playback_events.py` → `Store.dj_pick`. The room shares one persistent switch, initially off. See [selection rules](../roadmap.md#product-decisions-to-preserve). | `test_history.py`, `browser/auto_dj.js` |
| Filter history or requeue a song | `history.js` → `history_page` in [history_routes.py](../gomusic/history_routes.py). Trace play recording through `PlaybackRoom.accept_state` and `Store.record_play`. | `test_history.py`, `browser/history_navigation.js` |
| Save favourites or queue a shared playlist | `playlists.js` and [playlists.py](../gomusic/playlists.py) → `get_playlists`, `update_playlist`, `queue_playlist`. Check membership order and queue order separately. | `test_history.py` →  `test_playlist_summary_and_shuffle`, `test_storage.py` for playlist routes, broadcasts, stale edits and deletes |
| Configure prayer visibility and schedule lookup | Host Admin room form in `room.js` and `room.py`, scheduler in `core/playback/prayer.py`, sidebar and player | `test_rooms.py`, `test_prayer_routes.py`, `browser/prayer_lock.js` |
| Configure prayer pauses | `prayer_settings.js`, `app.js` → `update_prayer_settings` in [prayer_routes.py](../gomusic/prayer_routes.py), `core/playback/prayer.py`, `PlaybackRoom.start_prayer_lock`. | `test_prayer_routes.py` covers validation, broadcasts and offline refresh. `test_playback.py` checks that a handoff during prayer preserves manual pause. See also `browser/prayer_lock.js`. |
| Select speakers or reconnect Bluetooth | `host_audio.js`, `output.js` → `host_audio.py`, `reconnect_bluetooth`. Keep Bluetooth reconnection manual. | `test_host_audio.py`, `test_rooms.py`, `browser/output.js` |

## Verify a change

The [CI matrix](../.github/workflows/platforms.yml) installs the base package with development tools and runs Python and Node checks on Windows, macOS and Linux. For each native host, use a fresh disposable room, complete setup through localhost, verify login after restart, play a local MP3 with an LRC file, pause and seek, and inspect History counts. Test downloads separately with the optional packages and an authorized source. Stop, update and restart the login service, check logs and verify that removing it keeps the room. CI simulations do not exercise a physical speaker or a login session.

On Windows, macOS and Linux run `node tests/browser/lyrics.js`. In both player views check dots during intros and timestamped pauses, sustained lines across unmarked gaps, upcoming line, backward seeks and final line with a timed test track.

On each host platform use a disposable room on loopback port 5556 and run `python -m pytest tests/test_lyric_editor.py`. In Fix metadata > Lyrics compare a known test recording with its cues, save a correction and reopen after restart. Check Reset and alternative restoration, unchanged playback and guest denial.

On Windows, macOS and Linux run `python -m pytest tests/test_lyrics_worker.py` with simulated downloads and provider responses. For a live test use an authorized test track and a public LRCLIB contact. Confirm Added to library, immediate queueing, playback during lookup and lyric refresh without restarting the song. Repeat offline and with an existing manual file. Use a disposable room on each OS. Enable automatic lyrics, import a test track, restart during backfill, then check Admin search, Retry missing and the review link. Run `node tests/browser/admin_artwork.js` for the simulated review list.

On Windows, macOS and Linux, use a disposable host room and muted test media. Open Fullscreen from the main player with a second browser owning playback. Assign playback to the second browser in Admin. Check that Fullscreen appears there without a QR, then closes when the host takes back playback. Check the queue, art, prayer countdown and remote progress. Toggle prayer times in Admin and save. Confirm the banner and menu disappear on both clients, restart with the switch off and confirm the saved pause settings return after re-enabling. Close and reopen it, verify the owner and speaker did not change and confirm there is only one audio element. With a test LAN invitation, toggle the room QR in Admin and confirm the display follows it. The default is off. Check the viewport fallback and long titles on a physical monitor.

For setup, check `gomusic --help` without invoking installers. Run `python -m pytest tests/test_layout.py` for simulated Windows, macOS and Linux package selection and shared dependency handling. Verify actual installers only on designated native test hosts.

See the [performance baseline](PERFORMANCE.md) for repeatable startup, search, Auto DJ and playback benchmarks.

On Windows, macOS and Linux, run `python -m pytest tests/test_library_scan.py` in the development environment. Use `gomusic --host 127.0.0.1 --port 5556 --data-dir .dev-scan` with a disposable directory. Edit the ID3 title and artist outside GoMusic, then restart and confirm the imported track updates. Repeat with a manual correction and confirm it survives. Append `--full-rescan` to check edits with unchanged size and timestamps.

In a disposable room, queue an MP3 and save it in a playlist. Stop the server, rename the file and restart. Check the same track ID and queue item. Repeat with the file removed, then restored to its last path. Confirm only available tracks can play and saving the playlist retains its unavailable member.

The platform matrix also runs [room restart](../tests/room_restart.py). On Windows, macOS or Linux install the current package in a fresh environment with `python -m pip install ".[dev]"`, leave loopback port 5556 free and run `python -I tests/room_restart.py`. Each phase runs the installed app in a separate process with background jobs disabled and LAN address discovery stubbed to loopback. The artwork fixture resolves temporary directory aliases like the application. It checks migration of an older synthetic schema, queue changes across restart, restored original queue, HTTP media bytes and SQLite integrity. It uses temporary folders and exercises neither the OS service nor audible playback.

On Windows, macOS and Linux run `python -m pytest tests/test_duplicates.py`. Start a disposable room on loopback port 5556. Import two copies of a test song with matching tags and different filenames. Move another test file outside the room while stopped and restart. Check Admin library health, scan duplicates, prefer B, reload and scan again. Undo the choice under Reviewed and choose Keep both. Confirm the songs remain available and logout clears the lists.

On Windows, macOS and Linux run `python -m pytest tests/test_library_routes.py` and `node tests/browser/selection.js`. For manual checks use generated MP3s in a disposable room on loopback port 5556. Select across two searches, add to a new and existing playlist, then queue and verify order. Verify guest controls omit Edit / More. As host, preview an artist edit, check preserved titles and try re-identification with simulated lookups. Cancel removal, then confirm only with disposable files and verify the current track remains.

Run `tests/test_storage.py` on Windows, macOS and Linux to check commit, rollback, immediate file release and shared edits. With a disposable room on each platform, back up the stopped room, upgrade it, reopen it and check the queue and library. Restore the backup to a separate test directory and verify the original data.

From the Windows checkout with the fresh development environment and `.[dev]` installed, run a focused check first. For example, a playback handoff can affect both ownership and listening history.

```powershell
.\build\venv\Scripts\python.exe -m pytest tests/test_playback.py tests/test_history.py
node tests/browser/auto_dj.js
```

Use the [full test commands](../technical.md#test) for broader changes. Node scripts simulate browser behavior. Real audio output, browser permissions, Bluetooth, mobile gestures and handoffs across devices require separate live checks. Record which checks ran in the [roadmap](../roadmap.md).

## Windows installer

`scripts/windows/setup.iss` installs the bundled runtime per user. `tests/test_portable.py` checks installed storage isolation and removal of the launcher-only flag. Verify local and LAN Start shortcuts, browser setup, preservation of a stopped room through reinstall and uninstall, and portable folder rename after shutdown.

## Portable shutdown

Run `python -m pytest tests/test_portable.py` for storage and browser working-directory checks. On Windows, launch a disposable portable copy from a path with spaces, leave its browser open, stop GoMusic and rename the folder. Repeat with the LAN launcher on an isolated network. Source installs on macOS and Linux use separate launchers.

## Application release checks

`updates.py`, `update_worker.py`, `admin.html` and `admin.js` implement Admin > GoMusic updates. Run `node tests/browser/updates.js` and `python -m pytest tests/test_updates.py` on Windows, macOS and Linux. These tests simulate GitHub responses, use an ephemeral signing key and exercise rollback with a disposable room. On Windows also check a signed portable ZIP in a writable disposable folder, including a locked launcher, failed startup, unchanged Data, both local and LAN launchers and exclusion of Setup and LOCAL mode. On each native host check stable and beta selection, offline playback, a dismissed reminder, disabled installation and browser reconnection after a manual upgrade on loopback port 5556.

## Album and artwork diagnostics

On Windows, macOS and Linux, restart a disposable older room with a missing cover, a custom cover and an unresolved album. Confirm **Albums queued** decreases, the custom cover stays intact and another restart respects retry times. `tests/test_albums.py` covers the version marker, matching and cooldowns.

Host Admin > Artwork processing > Album and artwork log shows ordered lookup steps and names failing providers in new error summaries. Song matching recognizes featured credits before a recording version suffix. Test original and rerecorded results with nearly identical durations in test_albums.py. Deezer track details can confirm co-leads missing from search results. Test single selection, the eight-second normal match limit, verified artwork fallbacks and duration warnings in test_albums.py. The library shows a Duration mismatch pill with the catalog time. Run node tests/browser/selection.js to check rendering. A comma-separated guest can match an explicit featured credit when both primary and guest names agree. When both are present, song lookup prefers the same artist’s standard album over recognized alternate editions. Test shared MusicBrainz release groups in both result orders and keep distinct recordings separate. The worker in `core/library/artwork.py` records them. `admin_routes.py`, `admin.html` and `admin.js` provide the searchable view. On Windows, macOS and Linux run `python -m pytest tests/test_albums.py tests/test_artwork.py` and `node tests/browser/admin_artwork.js`. In a disposable room, retry a missing cover, expand its row, filter by artist and verify history after restart.
