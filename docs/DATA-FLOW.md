# How a room stays in sync

See [architecture](ARCHITECTURE.md) for state ownership and [features](FEATURES.md) for tests. [create_app](../gomusic/app.py) wires [playback events](../gomusic/playback_events.py) and [queue routes](../gomusic/queue_routes.py) to the same room and store. Follow the corresponding listeners in [app.js](../gomusic/web/static/app.js).

## First run and Admin session

For a new room, the loopback player receives a setup token and a password form. It submits a single `POST /api/host/admin-setup` with `X-GoMusic-Setup` before device registration. Setup requires the local host, a loopback client and matching token. It closes once the password hash is saved. It never creates an authenticated session. Stored room passwords and portable credentials remain in use for upgrades. A room without either credential uses the same localhost setup as a new room. Native speaker setup uses a separate token.

[Admin routes](../gomusic/admin_routes.py) expose host and login status at `GET /api/host-capabilities`. On the host, `POST /api/admin/session` establishes a session and returns a CSRF token. Send it as `X-GoMusic-CSRF` on protected changes, including logout via `DELETE /api/admin/session`. Room admission alone grants no Admin privileges. Restart shares the download lock and refuses to proceed during active work.

## From a guest request to the speakers

1. [Room admission](../gomusic/room.py) checks HTTP requests and socket connections. The player registers a device through `POST /api/devices`. The sidebar uses `display_ip` from registration. For a host connecting over loopback, this prefers the first room invitation address, then a detected LAN IPv4 or IPv6 address. Without a usable address it keeps loopback. The stored `ip` and access checks use the actual connection address. On Windows, macOS and Linux, compare the host sidebar with the room invitation and confirm guests see their own IP. On connection the player sends `join_player` with `device_id`, `name` and `section`, waits for the acknowledgement and loads `GET /api/queue`. Only `playback_ownership` applies the election result. A late join acknowledgement cannot reverse a newer handoff.
2. The guest adds a song with `POST /api/queue`, for example `{"track_id":42,"device_id":"guest-a"}` using existing IDs. `add_queue` calls `Store.enqueue`. Invalid or unavailable references can return 400. Success broadcasts `queue_changed` with the full queue and returns HTTP 204.
3. Clients render the queue and call `maybeStartQueue`. A new request waits for the current track. When advancing, the owner checks the queue again after any DJ lookup. A queued request takes priority over a DJ pick. The store checks the visible queue during aggregation and again when fetching the selected track.
4. The owner calls `play` and requests audio through `GET /media/<filename>`. For a queued item it sends `DELETE /api/queue/<queue_id>` after calling `play`. Removing the request triggers another queue broadcast. **A disappearing queue row alone does not prove that audio started.**
5. The owner sends `player_state`. [PlaybackRoom.accept_state](../gomusic/core/playback/ownership.py) validates the owner and track, updates the snapshot and records a started, unpaused play when its `play_id` differs from the previous recorded play. The server forwards accepted state to other clients. [History](../gomusic/history_routes.py) renders the page or just its rows with `GET /history?rows=1`. For missing history, inspect `started`, `paused` and `play_id` before changing the history view.

## Host fullscreen display

The Fullscreen button opens `_display.html` inside the existing player. The display reads the current track, the first three queue entries, Auto DJ, prayer countdown and progress using the player timer. It does not register a device, send ownership commands or reconnect Bluetooth. Escape or Exit fullscreen closes it. A viewport-sized dialog works when native fullscreen is unavailable.

On open, reconnect and room settings updates, the host requests `GET /api/display/qr`. This returns the first LAN invitation as a non-cacheable PNG only when Admin enabled the room QR. Otherwise it returns 204. The host check rejects admitted guests with 403. The original Admin endpoint still requires authentication. No PIN is included. Disconnect hides the invitation.

## Concurrent actions and interruptions

| Situation | Message path and recovery |
| --- | --- |
| Two guests edit the queue | During a drag the UI holds incoming updates in `pendingQueue`. It sends `queue_reorder` with original `base_ids` and proposed `ordered_ids` using queue row IDs. Inspect the acknowledgement for `ok`, `error` and the current queue before trusting the local order. |
| A guest changes playback | The server routes `player_command` to the owner. Remote actions are `toggle`, `seek`, `volume` and `next`. Remote skip needs `confirmation` equal to `SKIP`. The owner applies commands and reports state. |
| Ownership changes | The server sends per-socket `playback_ownership`. The owner renews via `playback_lease` and can release via `playback_stopped`. Disconnect stops local ownership and clears the client queue. Rejoin reloads it. Inspect `GET /api/admin/playback-diagnostics` for unexpected transfers. |
| Queue runs out | `set_auto_dj` updates the shared preference and broadcasts `auto_dj`. Only the owner can obtain a `dj_next` pick while enabled and unlocked. DJ selections carry `from_dj` and do not count toward user popularity. |
| Prayer pause begins | [PrayerScheduler](../gomusic/core/playback/prayer.py) coordinates the lock. Clients receive `prayer_status` and the owner handles `prayer_command` pause or resume. The lock blocks remote toggle, seek and skip as well as DJ selection. |

## Prayer settings and refresh

The host Admin saves a boolean `prayer_active` through the existing CSRF-protected `POST /api/admin/room`. A change broadcasts `prayer_status.active`. Players hide the banner and navigation, leave the prayer panel and stop periodic status polling while off. They check again on reconnect. The disabled settings page redirects home and attempts to change pause preferences or refresh the schedule return 409. Ending a prayer pause sends a resume command only for previously playing music.

[Prayer routes](../gomusic/prayer_routes.py) broadcast `prayer_status` after a successful `PATCH /api/prayer-settings` or `POST /api/prayer-schedule/refresh`. If refresh fails, the endpoint returns HTTP 502. Check `GET /api/prayer-status` for `source_error` and the next cached prayer.

## Song selection

Local checkbox changes do not send requests. `GET /api/tracks?ids=1` returns available IDs in library sort order with optional search and focus. `POST /api/queue` accepts either one `track_id` or distinct ordered `track_ids` with `device_id`, emitting one queue update after commit. Playlist creation uses the existing POST. Appending reads the latest playlist, merges unique IDs and sends a revision-checked PUT.

Host-only `POST /api/tracks/selection` requires `X-GoMusic-Selection: 1`, ordered `track_ids` and an action. Send `preview` first and return its rows as `preview` with `edit`, `remove` or `identify`. Changed previews return 409. Edit accepts title and/or artist in `fields`. Removal requires `confirm` equal to `DELETE`. Both return failed IDs and refresh affected views. Identify returns 202 and the host polls `GET /api/tracks/selection/status` for the latest room job. Manual corrections are skipped.

## Host library review

Admin loads `GET /api/admin/library-health` on sign-in and refresh. Counts include all indexed matches and filename samples are capped at 50 per issue. Scan library requests `GET /api/admin/duplicates` on demand. Each pair includes a signature and choice. Host Admin sends a CSRF-protected `PUT /api/admin/duplicates/<first>/<second>` with the ascending IDs, signature, previous choice and new choice (`left`, `right`, `both` or `pending` to undo). The write transaction rechecks the match and previous choice. A conflict returns 409 and requires a fresh scan. No playback events are emitted.

## Timed lyrics and listening charts

Host Admin uses `GET /api/admin/lyrics` and CSRF-protected `POST /api/admin/lyrics` to read or set the contact. A blank contact disables online lookups. After identification, `perform_download` emits `library_changed`. The download manager publishes `downloads_changed` with completed status before submitting the track ID to the lyrics worker. Neither queue routes nor playback trigger online lookup. The worker checks the artist, title and duration (within two seconds), rechecks the track and exclusively creates a matching LRC file. On `lyrics_ready` only browsers playing that ID refresh their local lyric response.

The host uses GET and PUT at `/api/tracks/<id>/lyrics/edit`. Writes require `X-GoMusic-Lyrics: 1` and stale revisions or signatures return 409. With online lookup enabled, POST to `/api/tracks/<id>/lyrics/search` queues a query and GET polls by key. Preview follows the parent player's clock or a local slider. Saving emits `lyrics_ready`. Positive adjustments delay the displayed lines.

The existing player animation loop calls `syncLyrics`. A track change aborts the previous request and reads `GET /api/tracks/<id>/lyrics`. The response uses saved replacement cues or local LRC data with the saved adjustment. Missing lyrics return an empty list. Both player views use the same clock and show the current and next cues as plain text. Before the first cue or during a blank cue, the current line reads `...`. The preview skips blank cues. Without an explicit blank cue, the current line stays visible until the next timestamp. Empty lists hide the lyrics. No additional player joins the room.

Expanding the statistics panel in History requests `GET /history?stats=1&period=week` or the selected period. The HTML fragment uses confirmed history, independent of pagination. Request charts exclude Auto DJ and uncredited playback. Weeks start Monday in Brunei. Display names indicate request activity only.

## Library and playlist updates

- **Library availability** — After a complete scan, search, artwork scheduling, Auto DJ and the visible queue skip missing tracks. Startup and post-download scans refresh imported titles and artists on inspected files. The next library response includes these edits. A download rescan broadcasts `queue_changed`. Uploading a file that restores a queued track also refreshes the queue. The playlist editor retains missing members and marks them unavailable. Queueing a playlist skips them. Restart recovery uses the saved track ID to follow a matched move.

- **Download** — `GET /api/youtube/search` supplies candidates. Check current availability even on cached results. `POST /api/downloads` submits a job to [DownloadManager](../gomusic/core/downloads/manager.py). Its worker invokes `perform_download` in app.py. [Download routes](../gomusic/download_routes.py) keep the search cache per room. A successful host Admin update clears it and emits `downloader_version`. Active searches block updates and server restarts. Watch `downloads_changed` for job snapshots and `library_changed` for a library refresh. Compare `GET /api/downloads` with `GET /api/downloads/history` after a restart.
- **Album metadata** — Uploads and inspected local files collect album and album artist tags. Track responses (including paginated results) expose album and album_artist. Fix Metadata displays the stored album. The background worker resolves missing names from song title and artist through Deezer/iTunes/MusicBrainz before artwork resolution. It retains confident album metadata independently of image success and backfills songs with existing or custom covers. Metadata retries have their own persisted album_due deadline. Song searches remove featured credits and Album Version labels from search terms and compare credits across title and artist. Conflicting guests are rejected. A missing guest credit requires a matching duration. Standard albums take priority over their own bonus and deluxe editions. Other ambiguous catalog matches are skipped; MusicBrainz prefers official non-compilation albums over singles in release-date order. Grouping is internal to artwork resolution and does not reorder the library, queue or playlists.
- **Album cover reuse** — After album identification, the worker retains existing artwork or uses an embedded cover, a cached cover from the same album, or an embedded picture on an album peer. A song lookup's album cover can be used directly without another search; remaining artwork searches use album name and album artist rather than song name. Matching normalizes Unicode, case and whitespace and keeps edition labels. A single unambiguous local recording match can supply missing album tags. Album misses and transient failures share their original retry deadline; refresh bypasses these caches. A newly matched album emits library_changed after saving. Updating shared image bytes emits artwork_changed for every track referencing that image. Stale workers cannot overwrite a later metadata or manual-cover edit.
- **Metadata and artwork** — In [library_routes.py](../gomusic/library_routes.py), downloads and `POST /api/tracks/resolve` share `resolve_track`. Manual edits via `PATCH /api/tracks/<track_id>` go straight to `save_metadata`. Check `flush_pending_tags` if file tags lag database edits during playback. [Artwork](../gomusic/core/library/artwork.py) emits `artwork_changed` with a track ID. Inspect `GET /api/tracks/<track_id>/artwork/status` for processing and the same path without `/status` for image delivery.
- **Playlists** — [Playlist handlers](../gomusic/playlists.py) for create, update and delete emit `playlists_changed`. Sending `POST /api/playlists/<playlist_id>/queue` updates the room queue and emits `queue_changed`. Track deletion can affect all three views. Check library, queue and playlist listeners when stale rows remain.

## Application release checks

The host checks the latest 100 public GitHub releases at startup and daily. Host Admin reads cached status at `GET /api/admin/updates`. A CSRF-protected POST with `channel` set to `stable` or `beta` saves the channel and checks now. Only validated version tags form links. Notes render as text. On Socket.IO reconnect, player pages compare `GET /api/version` to their rendered version and reload on change.

`POST /api/admin/updates/install` requires host Admin, CSRF, a compatible signed release, matching version and explicit playback interruption consent. Version 0.17.0 returns 409 because signing is unconfigured. Downloads and searches block restart. The status field `portable` identifies the adjacent-Data Windows layout. It requires the versioned Windows x64 portable ZIP, checksum and signature from GitHub. Verification and extraction precede shutdown. The helper restarts on the same port in local or LAN mode and checks /api/version on loopback.

## Artwork diagnostics

The `albums_pending` count includes available tracks with an empty album and a due metadata lookup, even if the artwork is already present. Authenticated host Admin requests `GET /api/admin/artwork?log=` while the log is expanded. The optional log value filters title, artist or track ID. The optional `before` cursor selects older rows in descending ID order, 50 at a time. The existing five-second poll returns counts only when collapsed. Responses use no-store and the browser renders catalog text as plain text. Looking at the history does not trigger provider requests.
