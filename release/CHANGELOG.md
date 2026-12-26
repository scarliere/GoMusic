# Changelog

All notable GoMusic changes are recorded here. Versions follow [GoMusic's `X.Y.Z` policy](VERSIONING.md).

## [0.25.0] - 2026-12-27

- Open Admin > Lyric tuning and click Download dependencies. GoMusic detects the server OS and CPU, checks the current environment and installs missing components in a private folder. Allow 4 GB free for fresh setup. Windows x64, Intel and Apple Silicon macOS, and Linux x64/ARM64 have automatic setup paths subject to compatible wheels. Manual instructions remain available.
- Watch setup progress or reopen Admin later. Retry after an interrupted download. The green Ready pill requires working imports, FFmpeg decoding, verified multilingual base files and an offline model load. No automatic song selection or tuning. Tag individual songs and review timing before saving.
- Compatible with 0.24.0. No room migration, mandatory dependency or launcher changes. Restart and refresh Admin, verify the detected platform and check an existing or newly installed provider. Finish setup before updating. Optional tools and weights live outside the app and room backup.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.24.0] - 2026-12-27

- Admin > Lyric tuning adds an optional stable-ts test module. Follow the one-time setup instructions on the host, search for a song with saved timed lyrics, and select Tag for tuning. No automatic alignment or library scan. Only one song runs at a time.
- Open Review timing and choose the test suggestion in Lyrics source. Compare it with the saved version before saving. Unreliable results are possible, especially for repeated lines. Saving replaces the room selection and preserves the original .lrc file. Restarting clears the temporary queue and suggestions.
- Artwork status polling pauses when idle. New songs, edits and scheduled retries wake processing. Album identification can continue even when covers are complete.
- More room for descending letters in fullscreen titles, queue, footer, search and other labels. Reload connected displays after restarting.
- Compatible with 0.23.0. No migration or required runtime changes. The optional provider needs a separate Python environment, FFmpeg and local model weights. Verify Admin, lyric preview and fullscreen after restart. The provider environment is separate from GoMusic backups and updates.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.23.0] - 2026-12-26

- A browser manually assigned playback in Admin can show the same join QR as the host in Fullscreen. Enable Show room join QR code in Admin. The invitation contains the LAN URL only. Guests still need the room PIN when enabled.
- Compatible with 0.22.1. No migration or dependency changes. Restart GoMusic and refresh browsers. Verify the QR appears on the assigned display and disappears when disabled or playback moves elsewhere.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.22.1] - 2026-12-26

- Fixed overlapping playback controls reported on Samsung TVs. Fullscreen now hides the normal player and restores it on exit, handoff or disconnect.
- Compatible with 0.22.0. No data migration or dependency changes. Restart GoMusic and reload the TV browser. Verify that only Now Playing appears in Fullscreen and the regular player returns on exit.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.22.0] - 2026-12-26

- Search Fix Metadata and filter title suggestions, artist checks, missing albums and duration mismatches. Review locally cached artist names before saving.
- The host can dismiss or restore naming suggestions, choose a matching Deezer or iTunes album and undo the most recent metadata edit per song. Album choices persist in the room without changing MP3 album tags.
- Admin now lists version start dates and recorded rollback file availability. Tracking begins on first start of 0.22.0. Earlier updaters do not record backup locations.
- Backward-compatible startup migration adds metadata_reviews and update_history. Keep a stopped backup. Verify the review filters, saved metadata and history after restart.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.21.1] - 2026-12-26

- Prevent a pending lyrics job from sending a lookup when online lyrics are disabled during queue selection.
- Stop progress polling on expired Admin sessions. Keep the installer disabled until the host signs in again.
- Backward compatible. No schema changes.
- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## [0.21.0] - 2026-12-26

- Review suggested song titles from the song list. Use suggestion fills the Fix Metadata draft. Save applies the change.
- Match dash-separated recording versions in artwork and lyric searches while preserving featured artists.
- Replace 30-second prayer polling with room events and scheduled refreshes.
- Show download progress and verification, extraction and restart stages in Admin. The new bar appears on future updates started from 0.21.0.
- Backward compatible with 0.20.0. No database migration. Back up the stopped room before upgrading, then restart and verify Admin, playback and metadata. Roll back by restoring the previous program and matching room backup.
- In Admin > GoMusic updates, choose Stable for signed Windows Portable with adjacent Data or a compatible installed package in a dedicated virtual environment on Windows, macOS or Linux. The application-only ZIP requires compatible dependencies, a trusted key and restart support.
- Manual upgrades remain available. Windows Setup and fallback data layouts lack the portable swap layout. Rerun Setup or extract the full portable ZIP and retain the original room path. Source checkouts, unsigned older builds and environments without compatible dependencies or restart support require a manual install from the versioned source archive. Follow the platform install guide and reuse the existing data directory.

## [0.20.0] - 2026-12-26

- Match artwork and lyrics to the correct recording when featured credits precede a version label.
- Rank synchronized lyrics by recording, duration, album and cue coverage. Review uncertain results in Admin, preview suggestions in the editor and retry missing lyrics.
- When LRCLIB is enabled, background lookup now covers existing tracks as well as new ones. Title, artist, album and duration may be sent to LRCLIB. Clear the contact before upgrading to opt out. Existing local files, edits and offsets are preserved.
- This backward-compatible update adds a persistent lyric queue automatically. Back up the stopped room, restart and verify Admin, saved lyrics and playback. To roll back, restore the previous application and matching room backup together.

## [0.19.0] - 2026-12-26

- Show resolved albums on Home and flag duration mismatches while keeping local playback timing. Normal matching allows eight seconds. Verified album and artwork fallbacks retain the warning.
- Recognize featured and collaborating artists and more alternate album editions. Name failing providers in new artwork log summaries.
- Let the browser assigned playback by Admin open Fullscreen until handoff or disconnect. Room QR access stays on the host.
- Backward-compatible update with an automatic nullable catalog duration column. Restart and verify the library, artwork and playback. Restore the previous program and stopped room backup together for rollback.

## [0.18.0] - 2026-12-26

- Enable host-approved GitHub updates for writable Windows portable copies. Verify the full ZIP against the pinned Ed25519 key before shutting down.
- Preserve Data, back up the stopped room and revert program files and room changes if startup fails. No schema migration.
- Install this first trusted build manually. Restart and check the version and library. Keep the previous application and stopped room together for recovery. Setup and LOCAL storage still require manual upgrades.

## [0.17.0] - 2026-12-25

- Retry unresolved albums and missing covers on the first online launch of an updated version. Keep successful and custom covers. Resume the queue after restart and respect provider cooldowns.
- Match featured credits across title and artist fields, recognize Album Version labels and prefer standard editions. Review the last 1,000 lookup results in the host Admin artwork log.
- Turn prayer schedule lookups, notifications and automatic pauses on or off in Admin room settings. The room switch defaults to on and preserves individual preferences.
- Keep current lyrics visible until the next timestamp. Intro dots and explicitly timed blank lines remain.
- Stop the host and back up the entire room. Startup adds the artwork log automatically. Verify the queue, covers and playback after restart. For rollback restore the previous application with its untouched room. See the upgrade journal.

## [0.16.0] - 2026-12-25

- Install on Windows 10/11 x64 with per-user Setup or extract the portable ZIP. Both bundle the runtime and media tools. Setup adds local and LAN Start menu shortcuts. Uninstalling preserves `%LOCALAPPDATA%\GoMusic\Data`.
- Fixed a Windows folder lock caused by browsers inheriting the portable Runtime directory. Exit any browser launched from an older copy once.
- Includes the beta series' album matching, shared covers, synchronized lyric previews, listening charts, library review and release notifications. Both packages are unsigned. Installation remains manual.
- Stop the host and back up the room before upgrading. Copy the complete stopped room before first launch. Schema updates are automatic. Verify login, playlists, queue and playback. Restore the old program with its original room to roll back. See the upgrade journal.

## [0.16.0-beta.2] - 2026-12-25 (Windows prerelease)

- Show current and upcoming lyrics, including dots during breaks. Resolve album metadata and reuse artwork.
- Check GitHub releases at startup, daily and on demand in host Admin. Stable is the default. Beta is optional. No trusted key is bundled, so installation stays manual.
- Stop the service and back up the whole room first. Existing databases gain album fields automatically. Restart with a copy, verify playlists and covers, and retain beta.1 with its original data for rollback. See the upgrade journal.

## [0.16.0-beta.1] - 2026-12-24

Windows 10/11 x64 portable prerelease. Includes Python 3.13.17, FFmpeg and FFprobe 9.1, Deno 2.9.9, Chromaprint 1.6.2 and the pinned Python packages. Extract before running. Requires a browser. Unsigned.

- Select across searches, queue in order, add to playlists and review duplicate pairs.
- Check library health, edit metadata in batches and re-identify songs in the background.
- Use fullscreen playback, timed lyrics with optional LRCLIB lookup, listening statistics and improved handoffs.
- Create a local Admin password for rooms without saved credentials. The shared password has been removed.

Verified the extracted Windows runtime with synthetic audio, local login, fingerprinting and streaming. Physical USB moves, speaker output and live downloads remain unverified.

Stop the old server and copy its complete Data folder to a fresh extraction. SQLite upgrades on launch. Verify login, library, queue and playback. Roll back by stopping the beta and starting the previous untouched copy. See the [upgrade journal](UPGRADE-JOURNAL.md).

## [0.15.2] — 2026-12-16

Host Admin now shows recent ownership changes, Socket.IO disconnect reasons when available, playback permission grants, long renewal gaps and the host's last reported section. The server keeps the last 50 events in memory. Opening the panel starts a three-second refresh cycle. Closing or hiding it stops polling.

Playback election, timeouts, Bluetooth controls and stored data remain unchanged. No migration is required. Restart the service during a playback break and refresh browsers. Verify the owner and renewal status in Admin, then check the event list after a controlled handoff. Restore 0.15.1 and restart to roll back.

## [0.15.1] — 2026-12-15

- Prioritize artwork for manual requests, the current song, the live queue, new additions and popular requests before the remaining library. Finish each lookup before selecting again.
- Show progress, cover counts, misses, pending work, delayed retries and the current lookup in host Admin. Polling pauses when hidden.

Existing covers, manual overrides, playback and retry schedules remain compatible. Startup creates two SQLite indexes automatically. Restart during a playback break and refresh the Admin tab. Check the counts and reorder queued songs with pending covers. Restore 0.15.0 and restart to roll back. The older worker accepts pending jobs marked as new.

## [0.15.0] — 2026-12-15

- Display local covers in the library, queue, Now Playing, playback bar, playlists and history. Fixed-size placeholders show artist initials or a note when no image is available.
- Match embedded pictures and official releases in the background using MusicBrainz and Cover Art Archive. Reuse cached covers and keep video thumbnails out of the library.
- Preview, upload, refresh or reset artwork from Fix Metadata. Custom covers survive metadata changes.

SQLite adds artwork tables, indexes and triggers automatically. Existing track APIs and MP3s are unchanged. Restart during a playback break and refresh clients. Verify cover matches and continuous playback on the host and phone. To roll back, restore 0.14.0 and restart. See the upgrade journal for database details.

## [0.14.0] — 2026-12-15

- Keep the player and opened sections mounted during navigation. Restore scroll positions, protect unfinished edits and show loading placeholders and retry controls.
- Page the library in batches of 80, debounce searches and ignore superseded results. Cache successful YouTube searches for five minutes and check the current library on every search.
- Add accessible queue and download feedback, horizontal mobile navigation, larger touch targets and a compact playback bar.

Existing clients can still request the full library. SQLite creates two sorting indexes on startup. No manual migration is required. Restart GoMusic and refresh browsers. Verify navigation and playback on the Mac and a phone. Restore 0.13.1 and restart to roll back.

## [0.13.1] — 2026-12-15

Listening History opens inside the player with placeholder rows. Filters and paging keep the current list visible while loading the next results. Superseded responses are ignored. Direct links still render a full page.

Restart GoMusic and refresh the player. Verify by switching quickly between Today, This week and All time. No data changes or migration are needed. Restore 0.13.0 and restart to roll back.

## [0.13.0] — 2026-12-15

Added a warning for possible duplicate YouTube downloads and a read-only admin library scan. Exact YouTube IDs remain blocked and now match case and underscores literally. Queue order and playback behaviour are unchanged.

Restart GoMusic and refresh Add music and Admin. Try another upload of a known song and cancel the warning. No database migration is required. Restore 0.12.0 and restart to roll back.

## [0.12.0] — 2026-12-15

Combined the planned 0.11 listening history and playlist work with Smart Auto DJ. History records song starts, requester names and Auto DJ selections with Brunei time filters and one-click requeue. Shared playlists now show the creator alongside count and duration. Auto DJ makes weighted selections across the library without interrupting songs or overriding the user queue.

Restart GoMusic and refresh all players. SQLite adds play_history and indexes automatically, keeping existing data. Verify one user request, one Auto DJ play and a requeue. Earlier plays have no detailed history. Restore 0.10.2 and restart to roll back. The older version ignores the extra table.

## [0.10.2] — 2026-12-15

The current Auto DJ song now finishes before queued requests play, including after a playback handoff. A pending DJ selection still yields to a request. Restart GoMusic and refresh all players. Verify by adding two requests during a DJ song. No migration is needed. Restore 0.10.1 and restart to roll back.

## [0.10.1] — 2026-12-15

User requests now interrupt Auto DJ immediately. The player remembers which tracks came from Auto DJ across handoffs and restarts. Older saved tracks finish normally because their source is unknown. No database migration is needed. Restart GoMusic and refresh all players. Verify with two requests during Auto DJ. Restore 0.10.0 and restart to roll back.

## [0.10.0] — 2026-12-15

Added a shared Auto DJ switch under Up next. It defaults to off and only selects local tracks when the queue is empty. Playback position, volume, pause state and prayer interruptions survive restarts. Added timed playback handoffs, a browser resume button, optional host preference, device transfers, server health and a confirmed admin restart. Bluetooth reconnection remains manual. Admin credentials are unchanged.

Restart GoMusic and refresh all player tabs. Existing libraries and queues remain compatible. SQLite creates last_played and adds settings automatically. Verify queue priority and a two-browser handoff. To roll back, restore 0.9.0, restart and refresh all clients. The earlier version ignores the new data.

## [0.9.0] — 2026-12-15

Added retry, queued cancellation, error details and shared recent download history. Temporary network errors receive up to two more attempts. Host administrators can update yt-dlp from Admin. Players now apply the prayer lock before taking over playback.

Restart GoMusic and reload the player. SQLite adds a download_history table automatically. Verify by retrying a failed job and checking Recent downloads after restart. Existing APIs and libraries remain compatible. To roll back, restore 0.8.3 and restart. The older version ignores the new table.

## [0.8.3] — 2026-12-15

Raised the yt-dlp minimum to 2026.12.6 with matching YouTube components. Restart the Mac service to apply the dependency update and check the installed version under Downloads. Verify with a YouTube download. No API or data migration is required. To roll back, restore the previous app and virtual environment and restart.

## [0.8.2] — 2026-09-03

Added confirmed song deletion to Edit Metadata. Deletion removes the downloaded MP3 from the Mac mini and atomically clears the database track, queued copies, and playlist references; playlists left empty are removed and remaining playlist positions are normalized. The currently playing song is protected from deletion, and library, queue, and playlist changes are broadcast to connected users.

## [0.8.1] — 2026-08-24

Added an Edit button beside the current user's name. The existing name dialog now supports cancellable edits, persists the updated identity in the browser and device database, and refreshes connected playback-room names for every client without requiring a reconnect or interrupting playback.

## [0.8.0] — 2026-08-19

Added shared playlists with searchable song selection, persistent drag-to-reorder editing, revision-safe collaborative updates, rename and delete controls, and atomic queueing in saved or freshly randomized order. Playlist songs append after Up Next without interrupting playback and are attributed to the user who queued them.

Unified every page around one reusable sidebar component and shared iframe-navigation script. Home, Add music, Playlists, Fix metadata, Prayer times, and host-only Admin now retain identical labels and ordering across the player and all tool pages.

## [0.7.1] — 2026-08-19

Fixed YouTube audio downloads failing with HTTP 403 during media transfer. Downloads now prefer IPv4 and automatically retry token-enforcement failures with isolated `android_vr` and `web_embedded` clients, avoiding cross-client media URL mismatches while preserving the existing queue and progress display.

## [0.7.0] — 2026-08-14

Added collaborative drag-to-reorder controls to Up Next. Desktop rows reveal a three-line handle on hover or focus, while touch devices use a scroll-safe long press. Queue positions persist in SQLite and migrate automatically. Reorders are accepted only from joined players, validated atomically against the order seen at drag start, and broadcast to every client; concurrent additions, removals, playback advancement, or other reorders resolve to the server's authoritative queue without interrupting the active track. SortableJS 1.15.7 is bundled locally for LAN-only use.

## [0.6.1] — 2026-08-14

Changed prayer-banner times to familiar 12-hour AM/PM display while retaining validated 24-hour values internally for scheduling and comparisons.

## [0.6.0] — 2026-08-14

Added a host-IP-verified Admin section protected by a fixed scrypt-hashed password, signed eight-hour sessions, CSRF protection, and login throttling. The Mac host can select any previously paired Bluetooth speaker as GoMusic's output. While the verified Mac browser is playback master, all joined users receive a smart reconnect control that appears only when the configured speaker is disconnected or not selected as the current macOS output. Bluetooth operations are serialized, rate-limited, performed without interrupting playback, and use server-validated devices through blueutil and SwitchAudioSource.

## [0.5.0] — 2026-08-14

Added validated whole-year MoRA timetable caching. A missing current date triggers one annual retrieval through the official MoRA sources; complete cached dates are always used without a network request. The importer requires every calendar day and all five prayers in chronological order, removes leaked cross-month duplicates, normalizes unambiguous formatting errors, applies two adjacent-date-verified corrections in MoRA's 2026 data, and preserves the last-known-good cache if refresh fails.

## [0.4.6] — 2026-08-14

Hardened MoRA retrieval with bounded retries, three official-source paths, case-correct filtered list URLs, direct embedded-JSON parsing, complete-day validation, and last-known-good cache preservation.

## [0.4.5] — 2026-08-14

Fixed incomplete MoRA responses incorrectly skipping to tomorrow's Suboh. Current-month fallback retrieval now requires all five prayers for today before replacing the cache.

## [0.4.4] — 2026-08-14

Fixed slave volume sliders so they update immediately whenever the master or another client changes the shared playback volume.

## [0.4.3] — 2026-08-14

Moved the prayer indicator directly below playback ownership and made it sticky, keeping prayer status visible above large libraries while scrolling.

## [0.4.2] — 2026-08-14

Fixed stale next-prayer banners, rejected shifted Imsak/Suboh fields, and added explicit Today/Tomorrow labels with a 30-second live status refresh.

## [0.4.1] — 2026-08-13

Added an official MoRA public-list fallback when the SharePoint JSON endpoint refuses connections, preventing fresh installations from remaining without cached prayer times.

## [0.4.0] — 2026-08-13

Added server-verified host takeover. A browser running on the GoMusic host can explicitly assume audio ownership; remote clients cannot unlock the button or spoof eligibility through browser-provided identity data.

## [0.3.0] — 2026-08-12

Backward-compatible feature release adding official MoRA prayer-time caching, district adjustments, an enforced configurable silence window, master-handoff-safe pause/resume, live prayer status, and same-tab settings.

## [0.2.0] — 2026-08-12

Backward-compatible feature release. Existing MP3 files, SQLite data, device identities, artist catalogs, and Mac LaunchAgent installations remain compatible. Database additions are created automatically.

### Playback and collaboration

- Added ordered browser ownership: the first player client is master and owns audio output; ownership transfers to the next connected player after disconnect.
- Kept slave clients silent while allowing collaborative play, pause, seek, volume, queue, and confirmed skip controls.
- Required slaves to type `SKIP` before skipping; the server rejects unconfirmed commands.
- Added real-time slave playback heartbeats and smooth progress animation using authoritative timestamps and stored track duration.
- Cleared Now Playing, footer state, timers, progress, and source after the final track ends.
- Isolated playback from unrelated web actions and deferred ID3 writes while an MP3 is active.
- Added same-tab, seamless Add Music and Metadata tools without unloading the player, socket, or audio element.

### Library and queue

- Added shared queueing, automatic playback advancement, autoplay, and distinct random idle-room queue filling with a configurable default of three songs.
- Added library search and persistent sorting by alphabetical or date-added order, ascending or descending.
- Added complete manual metadata editing with unresolved tracks featured separately from resolved tracks.
- Preserved original YouTube source URLs and disabled duplicate search results as `Already downloaded`.

### Downloads

- Added a single-worker yt-dlp queue supporting multiple pending jobs with one concurrent download.
- Added live progress, speed, ETA, queued position, processing, completion, failure, and targeted cleanup states.
- Added YouTube lyric-first search and search persistence across reloads.
- Added Deno/EJS support for current YouTube extraction and platform-aware FFmpeg/Deno checks through `launcher.py`.

### Metadata intelligence

- Added confidence-ranked resolution from embedded tags, yt-dlp Content ID, YouTube Music, title heuristics, and optional AcoustID.
- Added canonical artist/alias caching and MusicBrainz recording-catalog caching.
- Added indexed, longest-title catalog matching to distinguish song names from filler and uploader text.
- Added parsing knowledge for bilingual artists, lyric/video decorations, language blocks, and color-coded lyric suffixes.
- Added regression knowledge for Apink and Girls’ Generation examples, including `Into the New World (다시 만난 세계)`.

### Deployment and operations

- Added LAN-only request enforcement and persistent browser identities with observed IP, user agent, and best-effort MAC capture.
- Added resumable PiKaraoke MP4-to-MP3 conversion.
- Added Apple Silicon installation, update, and per-user headless LaunchAgent scripts.
- Added SQLite indexes for source lookup, metadata review, queue order, and artist-song catalog matching.

### Verification

- Expanded the automated suite to 41 passing tests as of this release.

## [0.1.0] — 2026-08-10

Initial GoMusic pilot: a cleaned PiKaraoke-derived Flask application focused on LAN-hosted MP3 playback, a shared library, device registration, and collaborative queueing.
