# GoMusic roadmap

**Stable** 0.25.0 · **Next priority** [Live lyric tuning verification](#next-session) · **Last updated** 2026-12-27

Fullscreen Now Playing, first-run setup, local synchronized lyrics and listening charts are implemented on the development branch. Physical display and native host verification remain open. Version targets are provisional.

Agents must read this file before every task and update it before finishing, following [AGENTS.md](AGENTS.md). Use unchecked boxes for remaining work and checked boxes for completed work. Mark active or blocked work in the relevant item and record the reason.

## Release requirements

Every stable and prerelease build must provide signed in-app updates wherever compatible and retain manual upgrades on Windows, macOS and Linux. Follow [the release checklist](release/VERSIONING.md#release-discipline) for testing and documenting exceptions.

- [x] Published 0.21.0, 0.21.1 and 0.22.0 with signed updates for Windows Portable and installed virtual environments on Windows, macOS and Linux. No dependency or launcher changes. Setup, fallback storage, source checkouts and hosts without trusted signing or restart support retain manual upgrades as described in the changelog.
- [ ] Verify application-only installation and rollback on native macOS and Linux. Check Windows Setup, real browser progress and reconnection on a subsequent update from 0.21.0.

## Priorities

| Order | Focus | Outcome |
| --- | --- | --- |
| Next session | [Live lyric tuning verification](#next-session) | Check dependency installation and tuning on native hosts. |
| 1. Immediate | [Database reliability](#database-reliability) | Close SQLite handles predictably and protect shared edits. |
| 2. High | [Live verification](#outstanding-live-verification) and host support | Confirm playback recovery, artwork and UI behavior on real devices. |
| 3. High | [Backend structure](#backend-structure) | Keep route and storage boundaries stable during native checks. |
| 4. Medium | [Performance](#performance) | Repeat measurements on native hosts and representative libraries. |
| 5. Medium | [Player interface](#player-interface) | Verify shared playback state on real devices. |
| 6. Display checks | Fullscreen Now Playing | Verify TV layout and playback ownership on physical devices. |
| Ongoing | [Documentation and graph maintenance](#documentation-and-graph-maintenance) | Keep code, guides and dependency maps aligned. |

This order guides scheduling. Continue cross-platform checks and documentation with every change. The backend and performance work can proceed while live test hardware is unavailable.

## Next session

- [ ] Verify 0.25.0 Admin setup on native macOS Intel and Apple Silicon, Linux x86_64 and ARM64, and installed Windows Setup. Confirm the service account can write its private folder and that a restart preserves Ready. Check authorized human vocals, playback load and actual timing.

### Download dependencies for lyric tuning (0.25.0)

On a fresh host, open **Admin > Lyric tuning**, click **Download dependencies** once, see a **Ready** pill after verification and start tagging songs without using a terminal.

1. [x] Inspect `gomusic/core/library/tuning.py`, `stable_provider.py`, `gomusic/lyrics_routes.py`, `gomusic/web/templates/admin.html` and `gomusic/web/static/tuning.js`. Replace the current two-file `installed()` check with a provider-specific readiness check shared by Admin and the tagging endpoint. Keep stable-ts as the first provider.
2. [x] Detect the server OS, CPU architecture and runtime under the GoMusic service account, independent of the browser. Cover Windows Portable, Setup and source installs, macOS Intel and Apple Silicon, and Linux. Reuse compatible components, including bundled FFmpeg. Respect `GOMUSIC_TUNING_HOME` and the default `~/.gomusic-tuning`. Keep optional packages separate from the app runtime, room and music.
3. [x] On opening the panel, check locally without downloading. Show the detected platform, component status and missing items. On **Download dependencies**, recheck and install or repair only missing or incompatible components. Include a compatible Python runtime and isolated environment, FFmpeg, stable-ts-whisperless, faster-whisper, required CPU libraries and the complete Systran/faster-whisper-base model. Use the 0.24.0 setup commands as a baseline for versions. Preserve working manual setups.
4. [x] Require authenticated host Admin and CSRF protection for installation. Run one background installer at a time. Use trusted, pinned platform packages and verify downloads before activation. Check disk space and permissions, preserve working files on failure and never silently elevate. Show a progress bar, current step, errors and **Retry**. Reopening Admin must reconnect to the current job. Stop polling when idle.
5. [x] Verify the actual interpreter, imports, FFmpeg decoding and offline model load in the worker environment. Cache successful checks until the installation changes. Show a green **Ready** pill and enable **Tag for tuning** only on success. Reject submissions server-side while unavailable. Offer actionable manual steps for unsupported systems or permission failures. Keep playback and the existing lyrics editor usable throughout.
6. [x] Setup must never enqueue songs. Keep alignment strictly Admin-tagged, one song at a time, with explicit review before saving. Preserve existing LRC files and independent LRCLIB behavior.
7. [x] Test clean, partial, corrupt and already-ready setups, repeat clicks, denied access, interrupted downloads, offline retry, restart and upgrade persistence. Verify a ready host downloads nothing on recheck. Tag one synthetic song and confirm only that song reaches review. Update architecture, feature and data-flow guides. Record simulated results separately from native Windows, macOS and Linux checks.

### Artwork and lyrics follow-up

- [ ] Check automatic lyrics and recording versions on live hosts.

- [x] Fix artwork matching for featured credits before version labels. Remembering Sunday (ATL's Version) resolves to The Forever Sessions, Vol. 1 on Deezer and iTunes. The original recording has almost the same duration and must remain separate. Released in 0.20.0.
- [x] Implement [automatic lyric selection](#automatic-lyric-selection) below. Reuse the recording version and guest checks. Add a Remembering Sunday regression test for lyrics that rejects the original even when timing matches. Preserve saved choices, local LRC files and offsets.
- [x] Verify both changes together and include them in 0.20.0.
- [x] Publish stable 0.20.0 and verify signed downloads.

## Automatic lyric selection

Released in stable 0.20.0. Native and live checks remain open.

- [x] Protect local LRC files, manual replacements, verified lyrics, timing offsets and Needs correction decisions. Recheck edits, file identity and current metadata before writing. Respect the Admin online setting and cancellation.
- [x] Try exact title and artist with resolved album and duration, then without album. Fall back to the editor's broader search. Normalize punctuation, Unicode, featured credits, collaborations and editions. Reject conflicting artists, alternate recordings, instrumentals and invalid or unusable synced lines.
- [x] Rank title, artist, duration, album and timestamp quality with provisional weights 35/30/20/10/5. Start with 90+ auto, 80-89 auto with a review pill, 65-79 suggest in the editor, lower reject. Calibrate using fixtures. Leave ambiguous ties for review. Missing album data alone should not block a strong match.
- [x] Keep two seconds as high confidence. Require strong metadata through five seconds, stronger confirmation and a warning through eight, and manual review beyond eight. Validate timestamp order and coverage. Never change audio or timing to fit a result.
- [x] Persist a deduplicated queue for missing lyrics on upgrade, uploads, imports and downloads. Resume after restart. Retry after metadata correction or album discovery. Prioritize current playback, queued songs and manual requests. Share request spacing and cooldowns. Honor Retry-After on 429, retry 503 after one hour, network errors after 30 minutes and misses after seven days.
- [x] Add Admin counts, retry missing, review uncertain matches and searchable sanitized logs with provider, attempts, rejection reasons, timing difference, confidence and next retry. Keep manual selection available.
- [x] Test with disposable rooms and synthetic fixtures, including stale results, concurrent edits, retries, restarts and review UI. Update affected guides. Track native checks separately. Published on 2026-12-26.

- [ ] On Windows, macOS and Linux, verify upgrade backfill and offline recovery with an authorized test library. Check real LRCLIB match quality, Admin review and playback refresh on a host and phone.

## Database reliability

Windows development checks passed. Native Linux and macOS storage checks and full installer upgrades remain open.

Windows reproduced WinError 32 when a temporary database was renamed after `Store.queue()`. The rename succeeded after garbage collection. SQLite transaction context managers commit or roll back on exit, but connections can remain open. The separate portable Windows WinError 19 still needs its own traceback.

- [x] Make [Store.connect](gomusic/core/storage/store.py) close each connection after commit or rollback, including on exceptions. Check callers in storage, artwork and artist caching. Preserve foreign keys, transaction boundaries, existing data and paths.
- [x] Add a regression test that performs reads and writes, closes the room and immediately renames or removes its temporary database without forcing garbage collection. Test rollback on failure and repeated access.
- [x] Add a separate-process upgrade, restart and restore test to the three-platform workflow. Windows passed locally with a synthetic legacy room. Hosted runs remain pending.
- [ ] Verify backup, restore, restart and upgrade on native macOS and Linux. Test full installer upgrades and service restart on all three platforms. Windows tests covered a synthetic older schema, room reopen and file restore.
- [x] Turn the successful temporary-room checks into permanent tests. Accept a valid playlist edit, reject stale edits and deletions with HTTP 409, and preserve the winning queue order when a second reorder uses stale IDs. Check the Socket.IO conflict response and the queue broadcast to both simulated clients.
- [x] Confirm a stale mouse drag is rejected when another Edge context submits a competing Socket.IO reorder. Both rendered queues matched the winning order.
- [x] Verify competing drags in two real browsers and confirm both display the winning queue. Passed in separate headless Chrome and Edge processes on Windows.

## Outstanding live verification

Use isolated test rooms, test media and test output devices. Record native results per OS separately from simulations. Capture diagnostics before changing playback policy.

### Playback and recovery

- [x] In two muted Windows Edge contexts on one host, verify that closing the secondary browser leaves playback active, a manual transfer pauses the former owner, and a prayer pause spanning a handoff resumes on the new owner. Refresh the owner and reconnect a disconnected socket with two pending requests. Confirm Auto DJ leaves the current track playing when requests arrive.
- [x] Recreate the application with a temporary database and Socket.IO test clients. Verify the DJ track identity, saved position, pause state, queue order and request priority. Simulate a prayer handoff for both playing and manually paused tracks. Only resume a previously playing track.

- [x] Reproduce and fix overlapping ownership broadcasts and delayed join acknowledgements. Simulated transfers leave the newest owner elected. Host preference and lease durations remain unchanged.
- [ ] Capture a spontaneous Mac playback transfer in Admin before changing host priority or adding a reconnection grace period. Compare socket reasons, host menu, renewal timing and permission grants. Verify that only one device plays.

- [ ] Verify Mac restart recovery, real multi-device handoffs, prayer pauses, queue priority and manual Bluetooth control.
- [ ] Refresh the owner browser, disconnect a guest phone, interrupt and restore the host network, and have two browsers request ownership. Check that guest loss leaves audio uninterrupted, the owner recovers and only one browser plays.
- [x] On Windows, restart the server with two requests queued and verify the paused DJ track, saved position and queue order. Confirm requests wait for the DJ track to end (seeked near the end). Prayer handoff passed separately in Edge as recorded above.
- [ ] Confirm the host sidebar shows the expected LAN IP and guests see their own addresses. Windows headless Edge verified the host display only. Check multiple adapters and offline fallback.

### Artwork, navigation and downloads

- [x] Verify live artwork processing counts and queue reordering on the host during backfill. Windows Edge used three synthetic embedded images, local processing and two browser contexts.

- [ ] Verify Mac Pillow installation, external lookup permissions, real album matches and offline fallback. Check cover updates on two browsers, phone layout, cache growth and uninterrupted playback during backfill.

- [ ] On the Mac and a phone, confirm continuous playback, usable touch targets, long titles, scroll restoration and draft retention during slow loads, retries and rapid Back and Forward. Check Admin session expiry and reduced motion. Verify browser memory with all tools open.

- [ ] Check History on desktop and mobile with slow loading, rapid filter changes, pagination and Back navigation. Automated checks passed, but Chrome could not launch in the development sandbox.
- [ ] Verify live YouTube downloads, administrator-triggered yt-dlp updates and duplicate prompts on the Mac.

## Standing requirement — Windows, macOS and Linux hosts

All three operating systems are required targets for self-hosting. A host must be able to install, start, manage, update and recover a room, play through a browser on the chosen device and accept LAN guests. Keep these workflows independent of optional OS integrations. Test changes on affected platforms and record gaps explicitly.

### Automated platform checks

- [x] Configure the [CI matrix](.github/workflows/platforms.yml) for base installation, CLI help, Python and Node checks on Windows, macOS and Linux.
- [ ] Run Python tests and Node browser simulations in CI on Windows, macOS and Linux. Include storage cleanup, ownership recovery, playlist revisions and concurrent queue changes.
- [ ] Add automated Windows, macOS and Linux checks for install, startup, LAN access, local playback, downloads and data retention. Verify real browser audio, handoffs and login services on each OS separately.

### Onboarding changes on develop

- [x] Provide guided Windows and Linux setup beyond the basic install and run scripts now on develop. Show dependency versions, installation prompts and recovery steps. Check the Deno version and support Linux setups without Homebrew. Allow local MP3 playback when YouTube tooling is unavailable.
- [x] Show the selected data directory, local player link and guest LAN link on first run. Detect existing libraries before changing defaults or switching launch methods. Document backup, restore and migration.
- [x] Guide a host through first playback, browser ownership, local Admin credential setup for new rooms and prayer settings. Preserve existing credentials and Brunei defaults on upgrades.
- [x] Replace Mac-specific labels in shared controls. Offer native speaker controls only when supported and explain manual OS output selection elsewhere. Keep Bluetooth reconnection manual.
- [x] Provide Windows and Linux start-at-login, stop, logs, update and uninstall workflows. Distinguish server startup from browser audio startup.

- [ ] Verify first-run setup and recovery on native macOS and Linux, and login service install, start, stop, update, logs and removal on dedicated Windows and Linux test accounts. Windows checks used mocked schedulers. No services were registered.

### Office hosting edge cases

- [x] Add room naming, LAN invitations with QR codes, optional PIN access, port conflict handling and a data-directory lock on develop.
- [x] Offer browser output selection, a test tone and a remembered local preference where supported. Preserve manual Mac controls and remove the hardcoded speaker.
- [x] Offer native system outputs on first local host join for new rooms and in Admin. Keep selection manual and retain browser and OS fallbacks.
- [ ] Verify two department hosts on one LAN using the same port and separate libraries. Check room identification and guest access across departments. For a shared host, check busy ports, separate data directories and competing system audio outputs.
- [ ] Verify real speakers, permission prompts, saved output recovery and manual reconnection on Windows, macOS and Linux.

## Backend structure

The December 2026 graph showed 127 links for [create_app](gomusic/app.py), including 69 contained definitions, and 76 for [Store](gomusic/core/storage/store.py). These counts identify code to review. They do not measure runtime cost.

- [x] Move the playlist page and six API routes to [playlists.py](gomusic/playlists.py). Verify route compatibility, host visibility, playlist revisions and Socket.IO broadcasts.
- [x] Extract Add Music, YouTube search, six download job routes and the Admin updater into [download_routes.py](gomusic/download_routes.py). Preserve shared update and restart coordination and the legacy `gomusic.downloads` import.
- [x] Extract 13 Admin and host capability routes to [admin_routes.py](gomusic/admin_routes.py). Preserve shared host and session checks, CSRF validation, player controls and restart coordination.
- [x] Extract seven library and media routes to [library_routes.py](gomusic/library_routes.py) and listening history to [history_routes.py](gomusic/history_routes.py). Share metadata resolution between downloads and rescans and preserve deferred tag writes.
- [x] Move five prayer routes into [prayer_routes.py](gomusic/prayer_routes.py). Check settings validation, schedule offsets, status events and cached fallback after failed refresh.
- [x] Separate [playback events](gomusic/playback_events.py) and [queue routes and reordering](gomusic/queue_routes.py). Keep initialization and service wiring in `create_app`. Preserve host checks, room admission, CSRF checks, event names, acknowledgements and ownership rules.
- [x] Keep SQLite and the existing Store interface. Separate library, queue, playlist, history and settings queries incrementally where useful. Keep operations such as deleting a track and removing its queue and playlist references atomic.
- [x] Review shared launcher dependency checks for duplication. Keep platform-specific installers and native integrations separate. Check for new import cycles after each extraction.

## Performance

[Windows performance baseline and repeat instructions](docs/PERFORMANCE.md). At 50,000 synthetic tracks Windows incremental restarts took 11.82 and 11.83 seconds. Full rescans took 102.74 and 100.90 seconds.

- [x] Benchmark 1,000, 10,000 and 50,000 synthetic tracks on Windows. Record initial app startup with an empty database, two unchanged restarts, search and paging. OS caches were not flushed.
- [x] Measure SQLite snapshot frequency, latency during offline artwork backfill, recovery position and server handoffs under simulated writer contention.
- [x] Measure Auto DJ with growing histories, inspect SQLite query plans and check queue priority and repeat exclusions.
- [x] Reconcile missing files without deleting references. Follow unique same-filesystem moves after a baseline scan and retain manual corrections. Windows tests cover restoration and incomplete scans.
- [x] Skip unchanged MP3 inspection, support full startup rescans and refresh imported tags. Windows regression tests cover tag edits, manual corrections, moves and deletions.
- [x] Compare first import, two full rescans and two incremental restarts at 1,000, 10,000 and 50,000 tracks on Windows.
- [ ] Repeat scanner timings, tag edits, moves, deletions, manual corrections and full rescan checks on native macOS and Linux.
- [ ] Repeat measurements on native macOS and Linux and with representative cover image processing. Check recovery accuracy and real handoff timing before changing snapshot frequency.
- [x] Profile Auto DJ separately from SQLite aggregation before adding indexes. Recheck weights, exclusions, repeat avoidance and queue priority after any change.

## Player interface

- [x] Separate browser playback and ownership state from rendering in [app.js](gomusic/web/static/app.js). Move queue, library, Auto DJ and device controls into focused scripts as each area changes. Preserve the existing JavaScript stack and leave vendor bundles intact.
- [x] Test navigation, reconnects and repeated view changes for duplicate listeners, timers and audio elements. Share the current track, progress, queue, prayer and Auto DJ state with the fullscreen view while retaining one audio owner.

## Fullscreen Now Playing display

Designed for a host connected to a TV or shared monitor, including the Mac mini. The host and the browser manually assigned playback by Admin can open Fullscreen. Both displays can show the invitation when enabled in Admin. The QR uses the first available LAN invitation.

- [x] Show large cover art, song title, artist and playback progress.
- [x] Show upcoming songs and whether Auto DJ is enabled.
- [x] Show the LAN room QR code only when the host has enabled it in Admin. Keep it off by default.
- [x] Show a prayer countdown during prayer pauses.
- [x] Verify that opening the display does not take playback ownership or reconnect a speaker. Edge checks monitored outgoing commands and ownership with muted audio.
- [ ] Repeat on Windows, macOS and Linux physical displays. Verify actual LAN QR scanning, room access, long titles, native fullscreen exit, real audio continuity and manual Bluetooth control.

## Documentation and graph maintenance

- [ ] Update [Architecture](docs/ARCHITECTURE.md), [Features](docs/FEATURES.md) and [Data flow](docs/DATA-FLOW.md) alongside affected changes. Refresh Graphify after structural changes and compare the resulting links with the source.
- [ ] Review the 91 weakly connected nodes for real documentation gaps. Check the five inferred links around `create_app` and 16 around `Store` against callbacks, imports and tests before relying on them.
- [ ] Investigate the graph's 254 dangling edges, 18 self-loops and 187 undirected edge collapses. Check extraction coverage for `tool_nav.js`, `pyproject.toml` and Windows install/run scripts. Distinguish repeated calls and external references from missing relationships. Keep generated output local.

## Future — Dedicated playback (deferred)

- [ ] Investigate why backend playback produced no audio on the Mac. Evaluate a dedicated browser player independent of the main interface, with ownership recovery and Admin health reporting. Preserve manual Bluetooth control.

## Later milestones

| Target | Planned work | Status |
| --- | --- | --- |
| Good to have | Live synchronized LRC lyrics, host timing review, alternative matches and background LRCLIB lookup | Implemented on develop. Further work and live checks are optional and do not block releases. |
| 0.17.0 | Listening statistics for songs, artists, weekly requests and active requesters. Separate Auto DJ counts. | Implemented on develop using display names. Passive listeners are not recorded. |
| 0.19.0 | Advanced library management. Indexed library health, reversible duplicate reviews, multi-song queue and playlist actions, host bulk editing, identification and confirmed removal. | Implemented on develop. Native Mac/Linux checks pending. |
| 0.22.0 | Metadata review, one-step undo per song, manual album selection, naming dismissals and update history. | Released. Earlier updaters did not record rollback paths. |
| 1.0.0 | Stability and production readiness, including recovery, upgrades, rollback and multi-device regression testing | Planned |

## Product decisions to preserve

- Maintain Windows, macOS and Linux as required host platforms across all releases. See the standing requirement and onboarding gaps above.

- Keep GoMusic LAN-only. Preserve existing libraries, shared playlists, queues, history and settings across upgrades.
- Keep Bluetooth speaker reconnection manual. Leave the admin password unchanged unless the user explicitly requests a change.
- Keep the queue collaborative and manually reorderable. Queue voting was dropped.
- Shared playlists serve as favourites. Avoid a separate Favourites section, extra playlist buttons in the library and a playlist source dropdown for Auto DJ.
- Keep one shared, persistent Auto DJ switch under Up next. Default it to off and use the entire library. A user request waits for the current song to finish, including a DJ song. Play all queued requests before another DJ selection. Prayer pauses take priority.
- Preserve the DJ weights of 30% user-request popularity, 25% least recently played, 20% playlist appearances, 15% recent artist requests and 10% rare plays. Exclude DJ picks from popularity. Avoid recent repeats and consecutive artists when alternatives exist.
- Keep the installed yt-dlp version visible in Downloads even when the queue is empty. Exact YouTube IDs stay blocked. Likely matches require confirmation. Never automatically delete duplicates.

## Delivered baseline

| Version | Completed work |
| --- | --- |
| 0.8.3 | Downloader dependency update and installed version display |
| 0.9.0 | Download retries, cancellation, diagnostics, persistent results, admin updater and prayer-lock fix |
| 0.10.0–0.10.2 | Playback recovery, ownership handoff, admin health and device controls, Auto DJ switch and uninterrupted queue priority |
| 0.12.0 | Combined the planned 0.11 history and playlist work with weighted Smart Auto DJ |
| 0.13.0 | Duplicate download warnings and read-only admin scan |
| 0.13.1 | In-player Listening History, loading placeholders and in-place filtering and pagination |
| 0.14.0 | Persistent sections, loading feedback, paged library, search caching, toasts and mobile controls |
| 0.15.0 | Background artwork matching, shared cache, thumbnail fallbacks and manual cover management |
| 0.15.1 | Playback-aware artwork priority and host Admin progress |
| 0.15.2 | Host Admin playback diagnostics and recent handoff reasons |

## 0.14.0 — UI and performance polish

Implemented and tested locally. Live verification remains open above.

- [x] Make Playlists, Add Music, Fix Metadata and Admin open without a blank screen. Use Listening History as the reference. Keep the page structure visible while data loads.
- [x] Show skeleton placeholders on first load. Keep existing content visible during refreshes, ignore stale responses, offer retry on failure and respect reduced-motion preferences.
- [x] Cache repeated YouTube searches. Refresh download availability against the current library so cached results show newly downloaded songs correctly.
- [x] Improve library search, sorting and rendering with large music collections. Measure responsiveness before and after changes.
- [x] Add unobtrusive, accessible toast notifications for queue additions, download outcomes and removals.
- [x] Improve mobile navigation and touch controls. Adapt long titles and the persistent playback bar for small screens.
- [x] Restore each section's scroll position when users return, including browser Back and Forward.

## 0.15.0 — Album artwork

Implemented and tested locally. Online matching and live device verification remain open.

- [x] Display local artwork in the player, library, queue, history and playlists.
- [x] Check embedded art, then MusicBrainz releases and Cover Art Archive. Exclude YouTube thumbnails from covers.
- [x] Cache shared images, load thumbnails lazily and show initials or a note for missing artwork.
- [x] Support preview, upload, online refresh and reset in Fix Metadata. Preserve custom covers until reset.

## 0.15.1 — Artwork processing

- [x] Prioritize manual requests and corrections, current song, Up Next in order, new downloads and uploads, user-request popularity and the remaining library.
- [x] Show progress and separate pending, covered, missing and delayed counts in host Admin.

## Work log

- **2026-12-27** - Published 0.25.0 as GitHub Latest with Admin dependency setup and verified readiness. Windows passed 279 tests, 15 subtests, 15 Node simulations and isolated room restart checks. Verified manual and managed setups offline, Portable with bundled FFmpeg, both signed 0.24.0 upgrades with simulated downloads and forced rollback, live Stable discovery, ten asset digests and public range checks. Hosted Linux passed, Windows and macOS pending at publication. Clean Windows x64 setup through the authenticated endpoint installed Python, CPU packages, FFmpeg and model weights in isolation. No automatic tags. One synthetic song reached review. Headless Edge with simulated responses verified progress, disabled tagging and Ready. Native macOS, Linux, Windows Setup and human vocals remain open.

- **2026-12-27** - Prioritized one-click lyric tuning dependency setup for the next session. Checked the 0.24.0 readiness logic and documented platform detection, selective downloads, verification, tagging safeguards and acceptance tests. Planning only. Implementation and native verification remain open.

- **2026-12-27** - Published 0.24.0 as GitHub Latest with Admin-tagged local lyric timing, idle artwork scheduling and descender fixes. Windows passed 269 tests, 15 subtests, 15 Node simulations and isolated room restart checks. Both signed updates from 0.23.0 passed simulated download, upgrade and forced rollback. Verified live Stable discovery for both formats and ten public asset digests and range reads. Hosted Linux passed, Windows in progress and macOS queued at publication. Windows CPU stable-ts smoke in development and Portable with synthetic MP3s produced a reviewable spoken result and rejected an incomplete mixed result. Headless Edge tested Admin tagging with simulated responses. Human singing, physical TV, live rooms and native Mac/Linux alignment remain open.

- **2026-12-27** - [Benchmarked stable-ts and lyric-align](docs/LYRICS-BENCHMARK.md) on three related synthetic English clips using Windows CPU and identical base.en weights. Mixed clip within 250 ms scored 6/12 and 1/12 respectively. Neither is ready for automatic replacement. Human singing, native Mac/Linux performance and playback load remain untested. No runtime changes.

- **2026-12-27** - Reviewed GoMusic's LRCLIB workflow and upstream stable-ts, lyric-align and Xingyu documentation for optional local vocal timing. Suggested comparing line alignment against existing LRC on authorized recordings. Research only. No models installed, audio tested or platform compatibility verified.

- **2026-12-27** - Increased line height for fullscreen titles, artists, queue and room labels, headings, player footer, identity, search and download labels. Windows headless Edge reproduced clipping and verified descender clearance in fixtures at four window sizes, including December (Again) and a three-line fullscreen title. Passed 18 targeted tests, 7 subtests and 15 Node simulations. Physical TV, mobile fonts and native macOS/Linux checks remain open. Included in 0.24.0.

- **2026-12-27** - Stopped idle Admin artwork polling and minute-by-minute worker checks. Library changes and scheduled cover or album retries resume work. Windows passed 268 tests, 15 subtests, 15 Node simulations and room restart checks. Headless Edge with simulated events and counts verified idle, add and completion. Live rooms, native macOS and Linux remain unverified. Included in 0.24.0.

- **2026-12-26** - Enabled the Admin-controlled LAN join QR on manually assigned fullscreen players via Socket.IO. Host HTTP access remains restricted. Windows passed 26 targeted tests, 4 subtests and 15 Node simulations covering assignment, toggle, handoff, stale replies and disconnect. Physical TV scanning, multi-device use and native macOS/Linux checks remain open. Published 0.23.0 as GitHub Latest. Passed 267 tests, 15 subtests and room restart checks on Windows. Both signed upgrades from 0.22.1 passed simulated download, restart and forced rollback. Verified live Stable discovery for both formats, ten asset digests and public range reads. Hosted Windows, Linux and macOS passed on the release commit on main. Tag macOS queued at publication.

- **2026-12-26** - Fixed reported Samsung TV fullscreen overlap in development by hiding the normal player behind the viewport-sized dialog. All 15 Node simulations passed, including exit, handoff and disconnect. Windows headless Edge verified viewport coverage and normal UI restoration with native fullscreen disabled in a test fixture. Physical Samsung TV, native fullscreen, macOS and Linux checks remain open. Published 0.22.1 as GitHub Latest. Passed 267 Windows tests, 15 subtests and room restart checks. Both signed upgrades from 0.22.0 passed simulated download, restart and forced rollback. Verified live Stable discovery for both formats, ten asset digests and public range reads. Hosted Linux passed, Windows and macOS pending at publication.

- **2026-12-26** - 0.22.0 review and update history implemented. Headless Edge verified filtering, artist preview, dismiss and restore, mocked album selection and undo. Windows passed 267 tests, 15 subtests, 15 Node simulations, and disposable restart and restore. Published [stable 0.22.0](https://github.com/scarliere/GoMusic/releases/tag/v0.22.0) at f7e1ac8 as Latest. Both signed formats passed simulated upgrades from 0.21.0 and 0.21.1, loopback restart, SQLite integrity, forced rollback and 0.22.0 backup detection on Windows. Verified all ten uploaded hashes, public range downloads and live Stable discovery. Live Deezer and iTunes metadata matched track #33. Hosted Linux passed. Hosted Windows running and macOS queued at publication. Native Mac/Linux upgrades, Windows Setup, live browser reconnection and physical playback remain open.

- **2026-12-26** - Published stable 0.21.1 at 0f11f8e. Fixed disabled lyric job selection and expired Admin progress polling. Windows passed 265 tests, 15 subtests, 15 Node simulations and headless Edge bar rendering. Verified sudden SQLite exit, simulated preferred host reconnection, artwork and lyric fixtures, both signed upgrades, forced rollbacks, ten public asset checks and Stable discovery. Live Mac handoffs, native upgrades and provider quality remain open. Host priority unchanged. Hosted Windows and Linux passed. Hosted macOS queued at last check.

- **2026-12-26** - Reviewed post-0.21.0 priorities against VERSIONING.md. Recommended live update and playback checks before selecting the next release number. Planning only. No runtime tests or release.

- **2026-12-26** - Published [0.21.0 stable](https://github.com/scarliere/GoMusic/releases/tag/v0.21.0) at 7830b92 as GitHub Latest. Windows passed 262 tests, 15 subtests, 15 Node simulations and disposable restart/restore. Tested both signed packages with the 0.20.0 updater, simulated downloads, loopback restarts and forced rollback. Verified all ten GitHub digests, public range downloads and live Stable discovery for both formats. Hosted Windows and Linux passed. Hosted macOS pending at publication. No production deployment.

- **2026-12-26** - Added a Home title suggestion pill and a Fix Metadata preview for dash-separated recording versions and unbracketed featured credits before versions. Suggestions preserve names and require Save. Updated the feature and data flow guides. Windows passed 262 Python tests, 15 subtests, 15 Node simulations and diff checks. Released in 0.21.0. Real browser layouts and native macOS/Linux checks remain open.

- **2026-12-26** - Fixed track #33's dash-separated ATL's Version suffix in shared artwork and lyric matching. Reproduced 19 failing cases before the fix. Windows passed 157 album, artwork and lyric tests with both supplied catalog labels and original-recording guards. Updated feature and data flow guides. Released in 0.21.0. No live lookup, room edits or native Mac/Linux checks.

- **2026-12-26** - Removed the player 30-second prayer status poll. Join and reconnect still read room status. Socket events reschedule visible timetable refreshes at the next prayer or midnight. Admin off cancels the timer. Updated data flow and feature checks. Windows passed 14 Node simulations and 19 focused Python tests with 11 subtests. Released in 0.21.0. Live browser logs and native Mac/Linux remain unchecked.

- **2026-12-26** - Added Admin in-app update progress for both package formats. Download bytes and percentages use the response size when available. Verification, extraction and restart use an indeterminate bar. Updated all three guides. Windows passed 15 focused Python tests, 7 subtests and 14 Node simulations, including unknown size, failed verification and restart recovery. Released in 0.21.0. Check real downloads, browser reconnection and native host behavior on Windows, macOS and Linux before release.

- **2026-12-26** - Added the standing in-app and manual upgrade requirements to the release checklist. Checked the current updater formats and roadmap link. Documentation only. No runtime changes or release. Platform eligibility remains to be verified for each build.

- **2026-12-26** - Removed direct production Mac deployment from the release workflow at the owner's request. Checked the updater and 0.20.0 assets. Only Windows portable has a signed in-app package for this release. No host changes or runtime tests. Native macOS verification remains open.

- **2026-12-26** - Published [stable 0.20.0](https://github.com/scarliere/GoMusic/releases/tag/v0.20.0) at 389c3a4 as GitHub Latest. Windows passed 239 tests, 15 subtests, 14 Node simulations and disposable restart/restore. Verified the portable signature, simulated 0.19.0 migration and forced rollback, five uploaded digests, public range downloads and live Stable discovery from 0.19.0. Hosted Windows and Linux passed. macOS queued at publication. Setup installation and physical playback untested.

- **2026-12-26** - Implemented automatic lyric ranking, persistent backfill, retry policies and Admin review on feature/album-art-providers. Updated the three guides. Windows disposable rooms and mocked providers passed 239 Python tests and 15 subtests including Remembering Sunday, concurrent edits and restart recovery. All 14 Node simulations passed. Admin retains the latest outcome per track. Live provider, browser, native macOS/Linux and multi-device checks remain open. Unreleased.

- **2026-12-26** - Confirmed by source inspection that portable lyric timing edits use the room database and depend on matching lyrics. No live library checked.

- **2026-12-26** - Home song rows show resolved albums between artist and duration. Passed 13 Node simulations on Windows including missing and blank album cases, plus diff checks. Live browser and other platforms unverified.

- **2026-12-26** - Clarified SemVer release selection and beta ordering. Verified the v0.19.0 tag and both version declarations. Documentation only, no new release or runtime tests.

- **2026-12-26** - Linked the tested artwork fix and pending lyric selection work in the next-session checklist. Verified roadmap links and diff. No new runtime changes or publication.

- **2026-12-26** - Fixed artwork matching for featured guests before recording version labels. Live Deezer and iTunes metadata each selected the rerecording and rejected the original. Windows passed 222 Python tests, 15 subtests and 13 Node simulations. No cover download, room change, macOS or Linux run. Automatic lyric selection remains next.

- **2026-12-26** - Saved the next-session lyric selection plan and SemVer guidance. Checked both worktrees and documentation diff. Implementation and runtime verification pending.

- **2026-12-26** - Reviewed automatic and manual lyric selection paths and read-only aggregate selection metadata. Proposed ranked search fallback, safe retries and diagnostics. Historical failure causes unavailable. No matcher changes, live provider calls or runtime tests.

- **2026-12-26** - Prepared 0.19.0 stable with album matching, duration warnings, Home metadata and assigned fullscreen. Passed 213 Python tests, 15 subtests, 13 Node simulations, isolated Windows Setup checks, signed 0.18.0 portable upgrade with simulated download, database migration and forced rollback. Published v0.19.0 as GitHub Latest. Verified all five hashes and live Stable discovery from the 0.18.0 portable runtime. Hosted Windows and Linux passed. macOS queued at publication. Physical playback, Bluetooth and multi-device checks remain open.

- **2026-12-26** - Clarified eight seconds as the normal match threshold. Restored verified album and cover fallbacks after normal lookups with the mismatch pill retained. Windows passed 213 Python tests, 15 subtests and 13 Node simulations. Live room, macOS and Linux untested.

- **2026-12-26** - Restored strict eight-second song matching, superseding title-track and cross-provider exceptions. Retained warning pills and continued provider lookup. Windows passed 212 Python tests, 15 subtests and 13 Node simulations including boundary cases. No live room, macOS or Linux verification.

- **2026-12-26** - Added persistent library duration warning pills, continued artwork lookup and fallback on matching Deezer and iTunes album and length results. Verified persistence, reset, conflicting results and cover resolution with disposable rooms. Windows passed 212 Python tests, 15 subtests and 13 Node simulations. Real browser, installed library, macOS and Linux unverified.

- **2026-12-26** - Added guarded Deezer title-track duration fallback. Live metadata selected Love Drunk album 392227 at 216.12s. Windows passed 208 Python tests, 15 subtests and 13 Node simulations. No audio or cover download, deployment, macOS or Linux test.

- **2026-12-26** - Verified Deezer co-lead credits and same-recording single selection with live Hate This Song metadata. Windows passed 203 Python tests, 15 subtests and 13 Node simulations. No image download, installed room change, macOS or Linux run.

- **2026-12-26** - Checked recent ambiguity logs and Apple Music examples. Expanded edition ranking, retained distinct recording labels and fixed standard title selection within a MusicBrainz release group. Windows passed 200 Python tests, 15 subtests and 13 Node simulations. Catalog responses simulated. Live resolution, macOS and Linux unverified. No deployment.

- **2026-12-26** - Added Special Edition recognition to standard album selection. Passed 71 album and artwork tests on Windows including simulated Deezer and iTunes Homesick results in opposite orders. Live catalog, installed room and other platforms unverified.

- **2026-12-26** - Enabled Fullscreen on the browser manually assigned playback, closing on handoff or disconnect. Host QR access unchanged. Windows passed 176 Python tests, 15 subtests and 13 Node simulations. Physical fullscreen, multi-device handoff, macOS and Linux remain unverified.

- **2026-12-26** - Matched comma-separated credits to explicit matching featured artists and named failed providers in new Admin lookup summaries. Verified the December (Again) case and single and multiple provider failures with fixtures. Windows passed 175 Python tests, 15 subtests and 13 Node scripts. Live providers, browser, macOS and Linux unverified. No deployment.

- **2026-12-26** - Traced a failed artwork lookup using a read-only log and matcher inspection. Comma-separated credits can reject a matching featured artist. MusicBrainz returned 503 and both retries were scheduled one hour later. Matching fix and retry outcome unverified.

- **2026-12-26** - Created an encrypted signing key recovery backup outside the repository. Verified restoration by signing a random challenge and checking it with the release public key. Independent off-device storage of the backup and password remains pending.

- **2026-12-26** - Built stable 0.18.0 with a pinned Ed25519 public key. Passed 173 Python tests, 15 subtests, 13 Node simulations, Windows Setup reinstall/removal and data retention. Verified signed ZIP upgrade and forced startup rollback in isolated Windows rooms with mocked downloads and loopback startup. Published v0.18.0 as GitHub Latest, verified all five uploaded hashes and live stable portable detection with a simulated older version. Hosted Windows and Linux passed. macOS queued at publication. No physical USB interruption, real browser, playback or multi-device checks.

- **2026-12-26** - Windows portable GitHub updates implemented locally. Verified the full ZIP swap on disposable Windows 0.16.0 to 0.17.0 copies with a temporary key, simulated GitHub and loopback health endpoint. Passed 170 Python tests plus 15 subtests and 13 Node scripts, then 11 targeted updater tests including three added layout cases. Locked file and startup rollback simulated. Production key and first manual trusted build pending. No publication, real browser restart, USB interruption, Mac or Linux checks.

- **2026-12-26** - Published stable v0.17.0 as GitHub Latest. Verified both Windows downloads and SHA-256 files against GitHub, hosted Windows/macOS/Linux checks, isolated Setup reinstall/uninstall and room retention, portable v0.16.0 upgrade/restart and both launcher rename checks using a browser stand-in. Unsigned. Physical playback and multi-device checks remain open.

- **2026-12-25** - Prepared local stable 0.17.0 for main with album recovery, Admin diagnostics, the prayer switch and lyric timing changes. Verified matching versions, 166 Python tests, 15 subtests, 13 Node scripts and diff checks on Windows. Packaging, GitHub publication and native Mac/Linux checks remain pending.

- **2026-12-25** - Improved featured credits, Album Version and standard-edition matching. Reused the artwork worker to queue unresolved albums and missing covers once per app version, preserving custom and successful artwork. Added Admin queue count and provider cooldowns. Windows passed 166 Python tests, 15 subtests and 13 Node scripts. Both reported tracks matched live Deezer covers in a disposable room and restart did not repeat them. Throttling simulated. Native Mac/Linux, large libraries and live browser checks remain open. No release or deployment.

- **2026-12-25** - Reviewed artwork scheduling and SQLite initialization. Existing misses retain retry deadlines on upgrade. The new log does not change matching or force retries. Code inspection only, no runtime changes or live checks.

- **2026-12-25** - Removed estimated lyric pauses from Now Playing and fullscreen. Intro and explicit blank cues keep dots. Both lines stay visible through unmarked gaps. All 13 Windows Node scripts passed, including backward seeks. Live browser and native Mac/Linux checks remain open.

- **2026-12-25** - Added the default-on prayer switch to Admin room settings. Off hides the player banner and navigation, blocks lookups, discards late results and releases prayer locks without restarting manually paused music. Preferences persist. Windows passed 159 Python tests, 15 subtests and 13 Node scripts with offline fixtures. Live MoRA, browser, multi-device and native Mac/Linux checks remain open. No deployment.

- **2026-12-25** - Added host-only Admin album and artwork history. Search or page through the latest 1,000 worker results per room with provider decisions, image outcomes and retry deadlines. No retroactive logs or matching changes. Windows passed 155 Python tests, 15 subtests, 13 Node scripts and diff checks. Live browser, native Mac/Linux and deployment remain open.

- **2026-12-25** - Traced two missing covers in portable beta.2 read-only. Exact metadata replays against Deezer and iTunes found rejected title, edition or featured-credit variants. MusicBrainz returned 503 on exact replays and different credits on simplified searches. Both Deezer covers validated in memory with matching credits. Original per-provider requests are not logged. No library or runtime changes. Matching improvements remain open.

- **2026-12-25** - Built stable 0.16.0 per-user Windows Setup and portable ZIP with the folder-lock fix. Windows passed 153 Python tests, 15 subtests and 13 Node checks. Verified both Start shortcuts, isolated installed runtime, reinstall, uninstall and room preservation. Both ZIP launchers allowed rename with a browser stand-in. Verified a disposable beta.2 room migration and restart. Verified GitHub installer and checksum digests for the stable release. Unsigned. Live playback, real browser shutdown and native Mac/Linux checks remain open.

- **2026-12-25** - Confirmed Firefox inherited beta.1 Runtime. Closed Firefox normally and backed up and patched the three Downloads beta.1 launcher files with permission. Windows reported rename access for both directories. Fixed portable build paths and browser working directory. Three portable tests passed. Renamed a disposable copy after both launchers exited with a browser stand-in running. Real browser relaunch and active-download shutdown untested. Existing published ZIPs unchanged. No Mac/Linux launcher changes.

- **2026-12-25** - Investigated beta.1 folder rename issue. Verified portable version, beta.2 ZIP presence and no listeners on 5555/5556. Recommended side-by-side extraction. Exact locks unverified. No apps closed or room files changed.

- **2026-12-25** - Changed v0.16.0-beta.2 to a regular GitHub release. Verified Latest, unchanged asset IDs and digests. No binary changes or runtime tests. The Stable checker still excludes beta tags.

- **2026-12-25** - Prepared the GitHub beta.2 prerelease with the Windows portable ZIP, SHA-256 file and beta.1 migration instructions. Rechecked the archive against the application source after credential stripping and verified its digest. Manual upgrades only. No deployment.

- **2026-12-25** - Built beta.2 Windows portable ZIP locally and verified SHA-256. Added Admin release checks, stable/beta selection, reminders and reconnect refresh. Installer disabled until a trusted key ships. Windows passed 151 Python tests, 15 subtests, 13 Node scripts, packaged test-client smoke checks and beta.1 fixture copy/upgrade/restart with original DB unchanged. Signature and rollback tests simulated. Live GitHub checks, browser playback, signed upgrades, service recovery and native macOS/Linux remain open. No publication or deployment.

- **2026-12-25** - Reviewed release policy and host upgrade guides. Recommended versioned releases, host notifications and stopped room backups with rollback. Advice only. No updater, release, deployment or live upgrade test.

- **2026-12-25** - Included all pending album metadata and artwork work for main and aligned the shared stylesheet version across seven pages and its test. Windows passed 147 Python tests, 15 subtests and 12 Node scripts. Live browser and native Mac/Linux checks remain open. No production deployment.

- **2026-12-25** - Prepared the playback lyrics commit for main. Verified GitHub base e777a19 and isolated album work. Windows Node checks passed. Live playback remains unverified.

- **2026-12-25** - Both playback views show dots through blank cues and estimate unmarked breaks after six seconds of a ten-second or longer interval. Preview skips blanks. All 12 Windows Node scripts passed including simulated gaps and seeking. Sustained vocals may trigger early dots. Live browser and native Mac/Linux checks remain open.

- **2026-12-25** - Now Playing and fullscreen show intro dots and the upcoming lyric beneath the current line. Adjustment UI unchanged. All 12 Node scripts passed on Windows with simulated playback. Live browser, multi-device and native macOS/Linux checks remain open.

- **2026-12-25** — Checked both worktrees for merge guidance. Both branches point to e777a19. Feature edits still need review and commit before merging. No merge, push or tests performed.

- **2026-12-25** — Made album resolution an explicit step before artwork: local song matches, then Deezer/iTunes/MusicBrainz song metadata; known albums use album-name/album-artist artwork searches. Reuse the identifying response and local covers, persist album names even when image retrieval fails, and backfill embedded/cached/manual-cover tracks with independent retry deadlines. Preserve custom covers and reject stale metadata results. Windows passed 147 Python tests and 15 subtests, separate-process migration/restart/restore and diff checks. Live song-plus-artist lookup resolved Hello by Adele to 25; Deezer/iTunes album searches and artwork validation passed. MusicBrainz live release-group lookup returned HTTP 503; mocked fallback and matching tests passed. Updated all affected guides. Native Mac/Linux, live browsers and broader match-quality checks remain open. Work remains in the isolated topic checkout; no production deployment.

- **2026-12-25** — Added album/album-artist metadata on uploads, rescans and existing metadata resolution; conservative album grouping, local cached/embedded cover reuse, shared retry deadlines and Deezer/iTunes fallbacks before MusicBrainz. Fix Metadata shows albums and provider sources. Migration preserves file identities and existing covers. Changes are in C:\Projects\GoMusic on feature/album-art-providers. Windows: full suite passed 130 tests and 15 subtests; after the final cosmetic-tag cache fix, 51 focused album/artwork/scan/storage tests passed. Separate-process legacy migration/restart/restore, pip check, JavaScript syntax, two artwork browser simulations and diff whitespace checks passed. Both live catalog metadata and image-validation smoke checks passed without audio downloads or playback. Updated architecture, feature, data-flow and setup guides. Native Mac/Linux, live browser behavior, performance on representative libraries and broader album match quality remain open. No production deployment or graph rebuild.

Add new entries first. Keep each entry brief and include the date, outcome, verification and next steps.

- **2026-12-24** - Published [GoMusic v0.16.0-beta.1](https://github.com/scarliere/GoMusic/releases/tag/v0.16.0-beta.1) at be04696. Verified both asset digests and unauthenticated ZIP range download. Hosted Linux passed. Windows embedded artwork failed and macOS upgrade timed out on run 51533915792. Resolved temporary paths in the artwork fixture and isolated loopback tests from LAN discovery. Eight artwork tests, embedded cover delivery from the extracted beta and the upgrade smoke passed locally. Hosted retry pending. No production upgrade.

- **2026-12-24** - Built Windows x64 portable 0.16.0-beta.1. Windows passed 97 Python tests, 15 subtests, 12 Node scripts and disposable upgrade/restart/restore. Extracted runtime passed pip check, 40 package versions, FFmpeg, FFprobe, Deno, Chromaprint, synthetic MP3 fingerprinting, local Admin login and HTTP streaming. Physical USB relocation, speakers and live download tests remain open. No production upgrade.

- **2026-12-24** — Prepared isolated history cleanup for local branches and release tag. Verified 11 rewritten commits, removal of the shared hash and personal handoff, source equivalence on develop and bundle integrity. No application retest. Original checkout and remote remain unchanged. Remote replacement requires approval.

- **2026-12-24** — Refreshed the history-free source ZIP and SHA-256 checksum. Checked archive integrity, file contents, local links, excluded paths and common credential patterns. No new runtime tests or publication. Keep the original repository private.

- **2026-12-24** — Simplified README, moved detailed guides to technical.md and updated links. Removed shared Admin hash fallback. Legacy rooms without stored credentials now use localhost setup. Windows extracted source ZIP passed 97 tests, 15 subtests and 12 Node scripts. Checked local links and common credential patterns. Keep old history private. Hosted CI, native Mac/Linux and publication remain pending.

- **2026-12-24** — Implemented multi-song actions across searches and pages. Windows passed 96 Python tests, 15 subtests and 12 Node scripts. Muted Edge at phone width passed playlist creation and append, editing, removal cancellation and ordered playback. Confirmed deletion and background identification covered with disposable files and mocked lookup tests. Graphify refreshed. Verified the missing queue route to enqueue_many link in source. Native Mac/Linux, physical phones and live lookup remain open.

- **2026-12-22** — Added host Admin library health and reversible duplicate preferences with stale review protection. Windows passed 93 tests, 15 subtests, 11 Node scripts, disposable upgrade/restart/restore and muted Edge at phone width for review, reload, undo and logout. Graphify refreshed. Source confirms the Admin call to LibraryQueries.review_duplicate missing from the graph. Index only, no audio corruption test or automatic cleanup. Native Mac/Linux checks remain open.

- **2026-12-22** — Reproduced and fixed concurrent ownership broadcasts and stale join replies. Windows passed 92 Python tests, 15 subtests and 11 Node scripts. Muted Chrome/Edge recovery passed after the harness waited for media duration before seeking. Refreshed Graphify. Spontaneous Mac transfers, physical network loss and multi-device audio remain unverified.

- **2026-12-22** — Added tests/room_restart.py and wired it into platform CI. Windows editable install passed loopback migration, queue persistence, restored audio delivery and SQLite integrity. Storage, playback and recovery passed 19 tests and 4 subtests. Hosted CI, native Mac/Linux, installer upgrades and service restarts remain open.

- **2026-12-22** — Refreshed local Graphify code graph (1,415 nodes, 2,988 edges). Verified create_app calls register_lyrics against source. No import cycles detected. Documentation semantics and labels were not refreshed. No symbols extracted from pyproject.toml or Windows install.ps1 and service.ps1.

- **2026-12-22** — Updated resume.md for session handoff. Checked develop HEAD, priorities and previous test results. No runtime changes or retest. Native reliability checks and library workflow planning remain open.

- **2026-12-22** — Dropped scheduled music playback. Reviewed the remaining milestones and existing duplicate scan. Advanced library management is next for feature planning. Native database and playback checks remain open. Roadmap only, no runtime tests.

- **2026-12-22** — Reclassified live lyrics as good to have. Reviewed priorities and milestones. Database and playback recovery remain first, with scheduled playback the next planned feature. Planning only, no runtime changes or tests. Native checks remain open.

- **2026-12-22** — Implemented host lyric preview, per-song timing, review status and reversible background match selection. Windows passed 91 Python tests, 15 subtests, 10 Node scripts and muted Edge with simulated matches, including phone width. Live LRCLIB, vocal alignment, macOS, Linux and multi-device checks remain open.

- **2026-12-22** — Added an opt-in LRCLIB worker after library publication and download confirmation. Windows passed 88 Python tests, 15 subtests and ten Node scripts. With LRCLIB blocked in a simulation, the song entered Up Next and a second download completed. Existing files are preserved. Jobs are in memory. Live provider and native Mac/Linux checks remain open.

- **2026-12-22** — Checked local LRC naming, LRCGET and LRCLIB documentation. Suggested batch lookup now and optional integrated matching later. No lyrics fetched or application changes made. Coverage and timing for specific recordings remain unverified.

- **2026-12-22** — Added optional YouTube packages, guided setup and local Admin creation, service scripts, CI configuration, local LRC lyrics, listening charts and guides. Windows base and YouTube environments each passed 85 Python tests and 15 subtests. Ten Node scripts passed. Verified installed base MP3 delivery and muted Edge setup, login, paused seeking, fullscreen lyrics and chart rendering. Simulated task registration and systemd unit creation and removal. Hosted CI, native services, Mac/Linux, physical playback and live downloads remain open. No deployment.

- **2026-12-22** — Reviewed remaining development and later milestones. Recommend letting local playback start without YouTube tools, then improving onboarding and automated platform checks. Planning only. No application changes or tests rerun.

- **2026-12-22** — Implemented host Fullscreen, shared player scripts, Store query groups, launcher cleanup and Auto DJ changes. Paired Windows medians at 50k tracks were 1502 ms before and 1211 ms after. Passed 76 Python tests, 15 subtests and nine Node scripts. Muted Edge checked artwork backfill, navigation, repeated opens with stable audio, interval and socket listener counts, simulated LAN QR toggles, fallback, prayer countdown, ownership and recovery. Native Mac/Linux, physical devices and real LAN checks remain open.

- **2026-12-22** — Reviewed remaining development against the Windows baseline. Recommend profiling Auto DJ database and Python selection costs separately, then preparing shared player state. Planning only. No tests rerun or priorities changed.

- **2026-12-22** — Added incremental inspection and imported tag refresh with manual and resolved names preserved. Added `--full-rescan` and fixed help triggering installer checks. Verified installed help, 73 Python tests, 15 subtests, eight Node scripts and 15 Windows startup measurements. Synthetic results are in the performance guide. Same-size edits preserving timestamps need full inspection. Real libraries and native Mac/Linux remain open.

- **2026-12-22** — Fixed stale library and playback entries after external moves and deletions. Windows passed 70 Python tests, 15 subtests, eight Node scripts and a muted Edge playlist save and queue check. Updated the guides. Missing songs remain recoverable. Ambiguous moves can get new IDs. Native Mac/Linux, external tag refresh and repeat benchmarks remain open.

- **2026-12-22** — Windows verification passed with disposable data and muted headless Chrome and Edge. Overlapping drags converged on the winning order. After process termination and restart, Edge restored the paused DJ track at 17 seconds and both requests in order. Playback advanced on track end. Passed 68 Python tests with 15 subtests and eight Node scripts. The initial artwork refresh test failed with online artwork disabled and passed under defaults. Native Mac/Linux, installer upgrades and physical multi-device checks remain open.

- **2026-12-22** — No matching session checkpoint. Checked the handoff, roadmap and uncommitted work on develop. No tests rerun. Native database and playback recovery checks remain open.

- **2026-12-21** — Completed the Windows performance baseline with disposable libraries. Verified nine startup runs, 120 playback snapshots, 18 handoffs, search timings and DJ plans. External moves and deletes left old entries. Added repeatable scripts and results. Native Mac/Linux and real artwork workloads remain open. No application behavior changed.

- **2026-12-21** — Extracted playback and queue handlers. All 56 HTTP rules and 13 Socket.IO registrations matched. Windows passed 68 tests, 15 subtests, eight Node simulations and two muted Edge contexts covering handoffs, prayer resume, reconnect and stale reorder. Verified portable source listing and code graph imports. Native Mac/Linux, packaged execution, real devices and audible output remain open.

- **2026-12-21** — Extracted prayer routes. All 56 Flask rules matched. Windows passed 66 Python tests, 15 subtests and eight Node simulations. Verified portable source listing and refreshed the code graph with no import cycles detected. Schedule data was simulated. Live MoRA, packaged execution, macOS and Linux remain open. Playback and queue events are next.

- **2026-12-21** — Moved library, media and history routes. All 56 Flask rules matched. Windows passed 64 tests, 15 subtests and eight Node simulations. Checked byte ranges, deletion events, deferred tags, simulated metadata lookup, portable source listing and code graph imports. No live downloads, packaged execution or native Mac/Linux checks. Prayer routes are next.

- **2026-12-21** — Moved Admin routes and added isolated session and simulated Bluetooth tests. All 56 Flask rules matched. Windows passed 61 tests, 15 subtests and eight Node simulations. Checked portable file selection and hash removal in memory. Refreshed code graph with no import cycles detected. Live devices, service restart, packaged execution, Linux and macOS remain open. Library and history are next.

- **2026-12-21** — Extracted nine download-related routes. All 56 Flask rules matched. Windows passed 59 Python tests, 15 subtests and eight Node simulations. Verified simulated queue notifications, update blocking, cache invalidation, legacy import and portable source listing. Code graph refreshed without detected import cycles. Live YouTube, package updates, portable execution, macOS and Linux remain unverified.

- **2026-12-21** — Extracted playlist registration. All 56 Flask rules matched before and after. Windows passed 57 Python tests, 15 subtests and eight Node simulations. Verified portable source listing and refreshed the code graph with no import cycles detected. Native Mac, Linux and packaged execution remain untested. Downloads are next.

- **2026-12-21** — Added restart and prayer handoff regression tests. Windows passed 56 Python tests, 15 subtests and eight Node simulations. Two muted Edge contexts passed refresh, socket reconnection, DJ queue retention, prayer transfer and stale drag checks with synthetic media. No playback policy changes. Physical devices, audible output, network loss and native service restarts remain open.

- **2026-12-21** — Moved development guidance to Windows and fixed SQLite connection cleanup after commit and rollback. Reproduced WinError 32 before the fix. Added file release, stale playlist and two-client queue tests. Fresh Windows environment passed pip check, 54 Python tests, 11 subtests, eight Node simulations and synthetic migration, reopen and restore checks. Native Linux, macOS, installer and live browser checks remain open.

- **2026-12-21** — Reordered the roadmap after the architecture review. SQLite cleanup and live verification lead, followed by incremental backend work, benchmarks, player separation and fullscreen. Checked prior tasks, release targets, decisions and log history were retained. Planning only. Implementation and native verification remain open.

- **2026-12-21** — Traced create_app and Store through Graphify and source. Windows temporary room rejected stale playlist edits/deletes and stale queue order. Reproduced WinError 32 during DB cleanup and isolated delayed close after Store.queue until garbage collection. Recommend explicit connection closure with transaction tests. No runtime changes, performance measurements or live handoff checks.

- **2026-12-21** — Rebuilt local Graphify HTML, JSON and report. Verified all 2,507 exported links across 1,151 nodes. Raw extraction flagged 254 dangling edges, 18 self-loops and 187 undirected collapses. Verify inferred links against source. Agent token usage unavailable.

- **2026-12-21** — Verified Windows host sidebar in headless Edge on loopback port 5556 with a temporary room. Display matched ipconfig, registration retained loopback, host capability true and /admin returned 200. No admin login, remote guest, Linux or Mac test.

- **2026-12-21** — Fresh Windows session resolved native node.exe before node.cmd. Direct launch and all 12 Context Mode checks passed, including hooks and MCP. No further PATH changes needed for this session.

- **2026-12-21** — Confirmed machine PATH contains Node twice and Codex shell PATH omits it. Temporary PATH restored native launch. Verified daemon restart command in CLI help. Restart and fresh-session check pending.

- **2026-12-21** — Retested after Node path changes. Live Context Mode resume and all 12 doctor checks passed, including MCP and hook round trip. Direct native node lookup still fails in the Windows tool shell. No configuration changes.

- **2026-12-21** — Context Mode MCP unavailable in this Windows session. Direct node launch reproduced WinError 2 despite the shell launcher. Absolute node.exe path passed MCP initialization. Native PATH fix and reconnect pending. No configuration changed.

- **2026-12-21** — Host sidebar now prefers the room LAN address over loopback. Guest IPs, stored addresses and permissions are unchanged. Documented display_ip in Data flow. Approved Windows development exception, 15 room and host audio tests passed with simulated addresses, JS syntax passed. Live browser, multi-device, Linux and macOS checks remain open.

- **2026-12-21** — Added a user-wide Windows node.cmd launcher outside the repo. Verified Node resolution in GoMusic and the user home directory without PATH edits. Context Mode and Ponytail manual probes exited 0. Automatic hook status remains unconfirmed.

- **2026-12-21** — Retested Windows hooks. Fresh shell still cannot resolve node. With a temporary PATH and project context, manual Context Mode and Ponytail probes exited 0. RTK also exited 0. Automatic hook execution remains unverified. No persistent settings changed.

- **2026-12-21** — Investigated Codex hook failures on Windows. Context Mode and Ponytail invoke node. Node works by absolute path and is on machine PATH but absent from this shell PATH. No hook stderr found. Recheck after restarting Codex. No configuration changes.

- **2026-12-21** — Added [architecture](docs/ARCHITECTURE.md), [features](docs/FEATURES.md) and [data flow](docs/DATA-FLOW.md) guides and linked maintenance instructions from AGENTS.md. Checked source handlers, links and test paths on Windows (WSL unavailable). Documentation only. Runtime and live checks remain outstanding.

- **2026-12-21** — Reviewed README, agent instructions, roadmap and handoff for AI onboarding. Feature descriptions and repository layout exist. A guide tracing features through code and tests remains a gap. Documentation review only.

- **2026-12-16** — Confirmed both Windows launchers in the preview ZIP and original builder already pass Python `-B`. Checked interpreter help for bytecode behavior. No code change. The native WinError 19 traceback is still needed to identify the failed write.

- **2026-12-16** — Investigated reported Windows startup WinError 19. Rebuilt the private USB preview with a Data write check and explicit LOCAL option for a separate PC library. Passed 44 Python tests, 11 subtests, ZIP and checksum checks. Wine simulated write protection and streamed a synthetic MP3 from disposable PC storage. Native failing path and physical USB retry remain unconfirmed. Linux and macOS unchanged.

- **2026-12-16** — Built the private Windows x64 USB preview from develop with separate local and LAN launchers and drive-relative Data. Stable remains 0.15.2. Passed 43 Python tests, 11 subtests, eight Node scripts, ZIP and checksum checks. Under Wine, checked Admin login, Windows dependencies, media tools and synthetic MP3 streaming on loopback 5556. Native Windows USB relocation, browser launch, physical audio, firewall and LAN joins remain open. Mac and Linux installation paths unchanged.

- **2026-12-16** — Stopped the Linux pilot on request. Confirmed Chrome exited, port 5556 had no listener and the pilot database remained in place.

- **2026-12-16** — User confirmed the PIN-protected pilot worked from a second device over Wi-Fi on port 5556. Two independent LAN hosts and physical audio routing remain unverified. Pilot left running.

- **2026-12-16** — Reproduced the Wi-Fi refusal from the loopback-only pilot. With user approval, enabled a guest PIN and relaunched the same pilot for LAN access on 5556. Verified the Wi-Fi URL locally and confirmed a simulated guest redirects to join and gets 401 for the queue. Physical second-device access remains unverified.

- **2026-12-16** — Launched an isolated Linux pilot on 127.0.0.1 port 5556 with a fresh Chrome profile and room. Verified onboarding markup and successful browser audio discovery request. Left running for user onboarding and physical playback checks.

- **2026-12-16** — Linux native discovery reported Built-in Audio Analog Stereo as the sole real output and default. In isolated Chrome and PulseAudio on loopback, switched between two virtual outputs using onboarding and Admin. The test tone peaked at 2799 on Studio and 0 on Desk. Confirmed the saved selection after recreating the app. Physical playback, Bluetooth and other OS checks remain open.

- **2026-12-16** — Added a host-only onboarding and Admin picker for Windows Core Audio, macOS SwitchAudioSource and Linux pactl. Verified the published Pycaw API and Windows-only dependency in the wheel. Linux passed pip check, 42 Python tests, 11 subtests and eight Node simulations. Muted Chrome verified setup, saved selection, Admin changes and guest isolation with simulated devices. All three native adapters were mocked. Real speakers, Bluetooth and native Windows and Mac trials remain open. No deployment.

- **2026-12-16** — Checked Windows launcher and browser output controls. Device selection requires host Admin access and browser support. First-run selection and native Windows verification remain open. Source inspection only.

- **2026-12-16** — Made room QR invitations opt-in per room in host Admin. Disabled rooms reject QR requests and keep their guest PIN settings. Four room tests passed, including persistence. Muted Linux Chrome verified default off, enable, disable, guest join and PIN rotation on loopback. No device scans, native Windows or Mac checks or deployment.

- **2026-12-16** — Implemented room names, optional PINs, invitations, busy port handling, directory locks and browser audio preferences on develop. Linux passed pip check, 37 Python tests, 11 subtests, eight Node simulations and Mac launcher syntax. Muted Chrome on loopback with simulated identities verified Admin, QR display, guest join and revocation, default output saving and a test tone. Real LANs, phone scans, speakers and native Mac and Windows checks remain open. No deployment.

- **2026-12-16** — Reviewed server binding and Mac speaker settings with Graphify and source inspection. Recorded office hosting and speaker selection scenarios for planning. No runtime changes, LAN tests or speaker connections.

- **2026-12-16** — Separated shared core, platform tools, web assets and release documents on develop. Added Windows and Linux install and run scripts. Preserved legacy imports, Mac launch paths, URLs and data defaults. Linux passed 33 Python tests, 11 subtests, seven Node simulations and documentation link checks. Verified the wheel outside the checkout, both CLI help commands and a fresh Linux script install in a path with spaces. Muted Chrome joined, uploaded two generated MP3s, navigated to History and advanced playback. Native Windows and Mac checks, login services and real playback are outstanding. No deployment.

- **2026-12-16** — Checked tracked paths and platform branches. Shared code still includes OS setup and Mac Bluetooth logic. Release metadata and notes span the root, package and docs. Inspection only, no restructuring or runtime tests.

- **2026-12-16** — Traced Home queue requests through Socket.IO, playback ownership and browser MP3 playback using Graphify and source checks. No runtime changes or live device tests. The Mac handoff trigger remains open.

- **2026-12-16** — Configured Graphify to recognize macOS .command scripts as shell files. Confirmed all five launch and setup scripts in the Linux scan. Generated graphs stay local and ignored by Git. No runtime changes or native platform tests.

- **2026-12-16** — Moved Mac commands to scripts/macos, the setup guide to docs/macos.md and Node simulations to tests/browser. Preserved root run.command for existing services and pinned command files to LF. Linux passed 31 Python tests, 11 subtests, seven Node scripts, Bash syntax, documentation links and simulated launches through both Mac paths. Native Mac installation and login, Windows PowerShell and real audio remain unverified. No deployment.

- **2026-12-16** — Verified Git integrity, ignored development data and the v0.15.2 tag on main. Package metadata, installed version, README, roadmap and changelog agree. Corrected the README history claim. Documentation only, no release or test rerun. No remote is configured. Reconcile upstream history before publishing.

- **2026-12-16** — Confirmed the permanent Linux checkout on develop and local v0.15.2 baseline. Fresh editable install passed pip check, 31 Python tests with 11 subtests and seven Node scripts. Muted headless Chrome joined on loopback port 5556, uploaded two synthetic MP3s, kept playing across History navigation and advanced to track two as owner. Anonymous diagnostics returned 401. Stopped the server. Audible playback, authenticated browser diagnostics, LAN handoff and native Windows and Mac checks remain open.
- **2026-12-16** — Staged a 71-file private source snapshot for Linux with a local v0.15.2 baseline, develop branch, ignore rules and resume.md. Verified source hashes and seven Node scripts. The previous workspace could not write the permanent Projects directory. Confirm the checkout location and validate fresh Linux installation and audio next.
- **2026-12-16** — Identified the next step as verifying the original Git history and creating a private, source-only 0.15.2 baseline off the production host. Checked version declarations. No baseline created or deployment performed.
- **2026-12-16** — Reviewed production separation. Mac service setup points to this folder and the launcher sets the production data path. Git history was unavailable through the mount. Recommended an isolated development checkout, test data and port, with versioned deployments. No repository or service changes.
- **2026-12-16** — Made three-platform hosting a standing requirement in AGENTS.md and this roadmap. Updated the README walkthrough and recorded onboarding gaps. Checked Linux tools, simulated package manager selection and verified source-launch data defaults. Clean installs, services, browsers and multi-device audio remain unverified. Documentation only.
- **2026-12-16** — Added 0.15.2 playback diagnostics without changing election or handoff policy. Passed 31 Python tests and seven Node scripts, covering simulated disconnects, long renewal gaps, host access and panel polling. The live Mac trigger remains unverified.
- **2026-12-15** — Handoff occurs intermittently across menus. Reviewed all ownership changes. A guest can inherit playback on host disconnect or explicit promotion. Menu sockets alone do not join playback. The server lacks handoff reason logging, so the triggering event remains unverified. No runtime changes.
- **2026-12-15** — User reports the playback bar stays visible during handoff. Verified remote browsers also display progress and audio requires ownership. Live player membership during the transfer is still unknown. No runtime changes.
- **2026-12-15** — User confirmed immediate audio transfer to another device on leaving Home. Reviewed election and navigation paths. A lease timeout alone does not reorder players. Check footer persistence and main socket disconnects during a live menu click. No runtime changes.
- **2026-12-15** — Deferred dedicated Mac playback. Traced menu navigation, ownership and reconnection. The Home badge hides when navigating. An actual drop in priority during a menu click remains unconfirmed without a live connection trace. No runtime changes.
- **2026-12-15** — Traced queue advancement and ownership. In-app navigation retains the player. Reloading on a standalone tool route unloads it. Code inspection only, live Mac playback remains unverified.
- **2026-12-15** — Implemented 0.15.1 artwork priority and Admin monitoring. Passed 29 Python tests and seven Node scripts, including queue reordering, retry delays, access checks and hidden-panel polling. Checked priority on 10,000 synthetic tracks. Live Mac backfill and browser checks remain open.
- **2026-12-15** — Verified artwork processing order against the worker query and database defaults. Manual requests and metadata corrections precede initial lookups, then eligible retries. No scheduling changes or live queue inspection.
- **2026-12-15** — Implemented 0.15.0 artwork and updated installation and release notes. Passed 27 Python tests and six Node scripts. A synthetic 10,000-track upgrade preserved all track rows and the original first-page payload. Online services were simulated because the sandbox could not resolve MusicBrainz. Live verification remains open.
- **2026-12-15** — Reviewed MusicBrainz and Cover Art Archive API documentation. Proposed matching recordings to release covers and skipping YouTube thumbnails. Artwork rights and real library match quality remain to be checked. No code changes.
- **2026-12-15** — Outlined 0.15.0 artwork sources, cached thumbnails and fixed-size fallbacks after reviewing the player and library. Planning only. Live 0.14.0 checks remain open.
- **2026-12-15** — Implemented 0.14.0 and updated release notes. Passed 21 Python tests and five Node scripts including simulated delayed responses, retry and navigation. Initial 10,000-song alphabetical query plus JSON encoding fell from 171 ms to 2.4 ms for the first 80 songs. Browser launch was unavailable in the sandbox. Mac restart, audio, mobile layout and live downloads remain unverified.
- **2026-12-15** — Added this roadmap, repository-wide agent instructions and a README link. Checked the baseline against the version files and release notes. Documentation only. Next planned work is 0.14.0 UI and performance polish.

## Project references

[Release history](release/CHANGELOG.md) · [Upgrade journal](release/UPGRADE-JOURNAL.md) · [Versioning policy](release/VERSIONING.md) · [Mac setup](docs/macos.md)
