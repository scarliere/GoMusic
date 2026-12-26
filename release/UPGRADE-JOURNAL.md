# GoMusic continuous upgrade journal

This is the narrative record of how GoMusic evolves. The changelog answers *what shipped*; this journal records *why it changed, how compatibility was protected, and what operators should observe after upgrading*.

## 0.25.0 - 2026-12-27

An interpreter and a model file alone did not prove the timing worker could run. Admin now checks the local provider before enabling tags. Download dependencies starts a separate installer only on request. The 0.24.0 manual environment is checked alongside the new managed runtime. Existing playback, LRCLIB and lyric edits remain independent. Restart after updating and check the readiness pill. To roll back stop GoMusic and restore 0.24.0 and the matching room backup. The private managed runtime remains on disk. Version 0.24.0 requires its original manual setup for tuning.

## 0.24.0 - 2026-12-27

Synthetic timing trials showed that recognizers can misplace whole verses. GoMusic therefore runs stable-ts only for individually tagged songs and keeps suggestions separate until review. Existing automatic LRCLIB behavior is independent. The optional environment lives outside the installation. Hosts without it retain their current workflow and both supported signed update paths. Saving uses the existing lyric edit format, so no migration is needed. Finish reviews before updating. After restart check an idle artwork panel, a title containing g and q, and the tuning panel. To roll back stop the host and restore 0.23.0 and its matching backup. Unused model files may remain outside the room.

## 0.23.0 - 2026-12-26

A TV assigned playback can now invite listeners while the host runs elsewhere. The server checks the current assignment on the playback connection before sending the QR. The host HTTP route stays restricted and automatic succession grants no QR access. The existing Admin toggle controls both displays. After restart, reload the TV browser and check the invitation before and after handoff. No room migration is needed. For rollback stop GoMusic and restore 0.22.1 with its room backup.

## 0.22.1 - 2026-12-26

Some TV browsers showed the regular controls through Fullscreen. The player now explicitly hides surrounding controls while the dialog is open. Playback ownership and storage are unchanged. Restart and refresh connected browsers, then check entry and exit. The 0.22.0 upgrade and rollback procedures still apply.

## 0.22.0 - 2026-12-26

Fix Metadata brings naming suggestions, artist checks, missing albums and duration warnings into one searchable view. The host can undo the last metadata change on each song, dismiss a naming recommendation or restore it. Album selection keeps an explicit edition in the room even after rescans and preserves custom covers. No MP3 album tags are changed.

Startup adds metadata_reviews and update_history without replacing existing tracks. Prior edits and updates cannot be reconstructed. Older updaters do not register backup locations. Starting with updates initiated from 0.22.0, Admin can check for the previous program and backup database. Verify both before manual recovery.

- Signed Stable updates support Windows Portable with adjacent Data and compatible installed virtual environments on Windows, macOS and Linux. Keep enough free space for a complete room backup.
- For manual upgrades stop GoMusic and back up the application and room. Windows Setup and fallback storage lack the portable layout. Rerun Setup or extract Portable and retain the existing data path. Source checkouts, installations without a trusted key, and unsupported runtimes require manual installation from the versioned Source archive using the platform guide. Restart and verify Admin, the library and playback. To roll back, stop GoMusic and restore the previous program and matching room backup.

## 0.21.0 - 2026-12-26

Catalogs may put an artist version in parentheses where the library uses a dash. The shared matcher now recognizes both. Use the Title suggestion pill to review a proposed spelling and Save only if appropriate. Existing tags stay unchanged until then. The prayer timetable follows room events and refreshes at schedule boundaries.

The 0.20.0 updater still shows its existing download message during this upgrade. Subsequent updates from 0.21.0 show measured download progress and restart status. No schema migration is required. Keep space for a full backup. Windows Portable with adjacent Data and supported installed virtual environments on Windows, macOS and Linux can use Admin > GoMusic updates > Stable. The signed app1 archive replaces only the installed package and requires the existing runtime and dependencies.

For manual upgrades stop the host and back up the application and the entire room, including hidden files. Run Windows Setup again or extract the portable ZIP into a fresh folder and copy the stopped Data directory if using adjacent storage. Keep fallback data in its original location. For source installations extract the full versioned source archive, follow the existing platform install guide and retain the room path. Restart the service, confirm 0.21.0, inspect a suggested title and verify playback. For rollback stop GoMusic and restore both the old program and its matching room backup before restarting.

## 0.20.0 - 2026-12-26

A similar duration can hide a different recording. Artwork and lyrics now check version labels and featured credits together. Automatic lyrics also check cue order and coverage. Ambiguous choices stay in the editor for review.

If you have configured LRCLIB, startup now schedules missing lyrics across the existing library. Clear the contact in Admin before upgrading to prevent online lookups. The provider may receive song titles, artists, albums, durations and the configured contact. New sidecar files are stored beside tracks. Saved choices and local files take priority.

Stop the service and back up both the application and room, including music and hidden files. Windows portable users can install Stable in Admin or copy the stopped Data directory beside Runtime in a fresh extraction. Setup users can rerun Setup. On macOS and Linux update the application using the existing install method and keep the same room path. Restart the host. Startup creates lyric_jobs and its scheduling triggers automatically. Check Admin counts, play a track with a saved offset and verify the review links. To roll back, stop the host, restore both the previous application and the matching room backup, then restart.

## 0.19.0 - 2026-12-26

Portable Windows hosts on 0.18.0 with Data beside Runtime can use Admin > GoMusic updates. Check Stable, choose Install and confirm the restart. Keep the drive connected with space for a full backup. For manual upgrades stop the host or service and back up the entire room including hidden files. Extract portable builds into a fresh folder and copy the stopped Data folder beside Runtime. Setup users can rerun Setup. On macOS and Linux use the current install method, restart the service and retain the data path.

Startup adds a nullable catalog_duration column automatically and queues unresolved albums and missing artwork. Timing warnings do not modify audio or lyric offsets. Verify Admin access, the Home library, saved lyrics and playback. Test Fullscreen on a manually assigned browser and check that handoff closes it. For rollback stop the new host and restore the previous application with its matching room backup.

## 0.18.0 - 2026-12-26

Earlier portable builds cannot authenticate an update. Stop GoMusic and back up the entire room including hidden files. Extract 0.18.0 into a fresh folder and copy the stopped Data folder beside Runtime. Never merge libraries. Setup users can rerun Setup. On macOS and Linux stop the service and upgrade using the existing installation method. Restart on the original data path. No database migration is needed.

For later signed releases use Admin > GoMusic updates on the Windows portable host. Keep the drive writable and connected with room for the ZIP, runtime, helper and full backup. Confirm playback interruption. The helper retains the previous files, checks the restarted version and attempts rollback on failure. Verify Admin login, library, queue and playback. For manual recovery stop the host and restore the old application with the matching stopped room backup.

## 0.17.0 - 2026-12-25

This backward-compatible update adds room-level prayer controls and persistent artwork diagnostics. Stop the host or login service on Windows, macOS or Linux and preserve the old application and a complete stopped room backup, including hidden files. Update using the same installation method and restart using the same data location.

Startup creates the artwork history table. On first online launch per version, the existing worker queues unresolved albums and missing covers without clearing successful or manual artwork. Expect additional catalog requests while the backlog drains. Subsequent restarts retain retry deadlines. Offline hosts defer the upgrade pass until online lookups are enabled.

Verify Admin login, library and queue order, Albums queued and the artwork log. Confirm the default-on prayer switch respects the previous pause preference. Check that lyrics persist through unmarked gaps. To roll back, stop the updated host and run the previous application with the untouched backup.

## 0.16.0 - 2026-12-25

The first stable packaged Windows release separates installed files from room data. Windows Setup creates per-user Start menu entries and leaves the room intact on uninstall. It does not install a service. The corrected portable ZIP still keeps Data next to Runtime. Both launchers start the browser outside the program directory so the browser can stay open after shutdown.

Stop all previous hosts and preserve a full backup, including hidden files. To switch to Setup copy the old Data folder to `%LOCALAPPDATA%\GoMusic\Data` before first launch. For portable LOCAL users the source is `%LOCALAPPDATA%\GoMusicPortable\Data`. To stay portable, copy Data beside the fresh Runtime. Never merge two rooms. On Windows, macOS and Linux source installations, stop the service, reinstall using the platform installer and restart with a room copy.

Existing databases migrate automatically. The first album scan may take longer. Verify Admin access, library, playlists, queue, covers and playback. If necessary stop the new server, restore the previous installation and restart with the untouched original room. The packages are unsigned and the automatic installation gate remains closed.

## 0.16.0-beta.2 - 2026-12-25 (Windows prerelease)

Beta.1 cannot discover updates. Extract the full new portable ZIP separately, copy the stopped Data directory including hidden files and launch the new copy locally. LOCAL users should copy their PC room as described in technical.md. Source hosts should stop their service, preserve the environment and room, rerun the platform installer and restart. The album migration is automatic and the first tag scan can take longer. Verify room login, queue, playlists, covers and lyric timing. Roll back with the previous program and untouched room together.

The update checker defaults to stable releases. Installation stays disabled until a later manually installed build pins a signing key.

## 0.16.0-beta.1 - 2026-12-24

The first public portable beta bundles the Windows runtime and media tools so a host can start a room without an installer. This is a separate foreground server. Stop any previous server or login service before switching. Do not run both against one room. No service is installed or restarted automatically.

Keep the previous folder and a stopped backup. Extract to a new writable location, copy the complete stopped Data directory and start locally. Stored room credentials and portable .admin files carry over. Set a new password if prompted. The database migrates automatically for library availability, lyric edits and duplicate reviews. Confirm that the expected library, playlists and queue appear, test a local MP3 and check room access before enabling LAN mode. For rollback, stop the beta and use the previous software and its original data. Later beta edits will remain in the beta folder.

## 0.15.0 — Album artwork

Video previews often show unrelated pictures. A background worker now checks embedded art and searches MusicBrainz by artist and title. It checks duration when known, filters recording variants and prefers official albums over singles. The Cover Art Archive supplies release group images. No automated match is guaranteed. Fix Metadata lets users choose a different cover without changing MP3s.

Back up the database, save edits and restart the Mac service when idle. Refresh clients. The launcher attempts to install Pillow on existing systems. SQLite creates cover mappings, a shared image cache and maintenance triggers. Images are stored separately from track rows, so backups grow with the number of distinct images. The queue and playback APIs remain compatible. The worker resumes from SQLite after restart. Missing matches retry after a week and temporary failures after an hour. Online lookups send artist and title information outside the LAN. See [artwork settings](../technical.md#album-artwork).

Verify embedded and online matching, a custom upload, a title correction, offline fallback and resets with two browsers during playback. Check queue order and phone layout. Restore 0.14.0 code and restart to roll back. SQLite retains the extra tables and triggers. Older clients ignore the artwork.

## 0.14.0 — UI and performance polish

Replacing each tool on navigation could lose drafts and leave a blank panel. The player now keeps opened tools in memory for the lifetime of the tab. Admin rechecks its session when reopened. Reloading the tab still clears unsaved edits. The library requests compact pages and keeps existing rows during refresh. On a synthetic 10,000-song library the median local retrieval and JSON encoding time for the initial alphabetical view fell from 171 ms for all rows to 2.4 ms for 80 rows. Network and rendering times were outside the measurement.

Restart the Mac service during a playback break and refresh clients after saving edits. Startup adds two SQLite indexes automatically. The unpaged tracks API remains compatible. No music or queue migration is needed. Test slow searches, Back and Forward, playlist drafts, long titles, volume and seeking on desktop and phone while audio plays. Verify that a completed download appears in a repeated search. Restore the 0.13.1 code, restart and refresh to roll back. Older code ignores the indexes.

## 0.13.0 — Duplicate song review

Different uploads often label the same recording as a lyric video or official audio. Before a download starts, GoMusic checks normalized titles, artist names, recording labels and durations against the library. A likely match requires confirmation. The same YouTube ID cannot be overridden. The host admin scan uses the same metadata rules and reports matching video IDs even if tags differ. Neither check edits or removes files.

Restart the service and refresh all open clients. Verify the warning with a second upload and check that the Admin scan leaves the library intact. No schema changes are needed. To roll back, restore 0.12.0 and restart.

## 0.12.0 — Listening history and Smart Auto DJ

A new play gets an identifier that travels with the track during handoffs. SQLite records it once when playback starts. Pauses, reconnections and prayer breaks reuse the identifier. Requesting the same title again creates a new entry. Earlier versions saved only the most recent play order, so the detailed history starts at upgrade. All LAN users can see this history, including requester names. Deleting a track preserves its historical title and artist and removes the requeue action.

The shared Auto DJ switch still controls the entire library. The selection weights are 30% for user requests played, 25% for least recently played, 20% for playlist appearances, 15% for artist requests played over the last seven days and 10% for rarely played songs. Auto DJ contributes to recency and play counts but never to song or artist popularity. The picker avoids the previous artist where possible, excludes up to ten recent tracks or half the library, and relaxes the recency limit for smaller pools. The final choice is random within those weights.

Restart the service and reload all player tabs. Verify that a pause and resume produce one history row and that queued songs play after the current Auto DJ selection. The new table and indexes require no manual migration. Roll back by restoring 0.10.2, restarting the server and refreshing all tabs.

## 0.10.0 — Playback recovery and Auto DJ

The shared queue already survived restarts, but the playing song had left the queue. GoMusic now saves its playback state in settings and restores the last reported position without counting downtime. A new player waits for the previous browser to stop or its seven-second permission to expire. Updated clients renew every two seconds and mute after five seconds without renewal. Browser suspension can delay timers, so test handoffs on the actual devices. Reload all open tabs after upgrading.

Auto DJ is a shared opt-in setting. It starts with unplayed tracks in random order and then picks the least recently played song. The last_played table keeps one entry per song and removes entries when songs are deleted. User requests take priority. Check that a prayer pause survives a restart and disabling Auto DJ lets the current song finish. Bluetooth connections still require a user action.

The database upgrade is additive. Restoring 0.9.0, restarting and reloading all players requires no database conversion.

## 0.9.0 — Download recovery

A failed download used to require another search. GoMusic now saves the job before queueing it and restores interrupted jobs as failed so users choose when to retry. Retry puts the same job at the end of the shared queue and replaces its previous outcome. Recent downloads shows the latest 50 results to the room. Dismissing a failure removes its retry controls but leaves its title and outcome in history.

Restart the service and refresh open players. Check that a queued job can be cancelled and that the host-only Admin screen offers Update yt-dlp. The updater waits for exclusive access by rejecting requests while yt-dlp is busy. A promoted browser also applies the prayer lock before starting its queue.

SQLite creates download_history without changing songs, playlists or settings. Rolling back to 0.8.3 and restarting leaves history unused. A separate yt-dlp upgrade remains installed.

## 0.8.2 — Complete song removal

Edit Metadata now offers an explicit Delete action for each song. A destructive confirmation names the song and explains that the downloaded MP3 will be permanently removed. After the file is successfully deleted from the Mac mini, one database transaction removes the library record, queued copies, and playlist membership, reorders surviving playlist entries, and removes any playlist left empty. Connected clients receive the resulting library, queue, and playlist updates.

GoMusic rejects deletion of the currently playing song, avoiding a shared player state that points to a missing file. This backward-compatible hotfix adds no schema and leaves every other song and setting untouched. Rollback to 0.8.1 needs no migration, although files deliberately deleted with 0.8.2 cannot be restored by rollback.

## 0.8.1 — Editable room identity

Users can now correct or change their displayed name directly beside the listening identity in the sidebar. Saving updates the persistent browser identity, the device database record, and every connected playback-room member using that device ID. Ownership labels and future queue attribution therefore adopt the new name immediately without disconnecting the browser or touching audio playback.

This display and identity hotfix changes no schema, playlist, queue, music file, or playback state. The macOS updater replaces application files and restarts the service as usual; rollback to 0.8.0 requires no data migration.

## 0.8.0 — Shared collections without playback disruption

Downloaded songs can now be organized into shared playlists that every LAN user can create, reorder, rename, queue, and delete. Saved ordering is explicit, randomized queueing creates a fresh shuffle without changing that order, and the complete insertion happens in one database transaction after the existing Up Next list. The active song is never replaced. Revision checks prevent one browser from silently overwriting edits made by another.

The application sidebar is now a single reusable template component rather than slightly different markup on every page. All tools expose the same destinations in the same order, while the shared navigation script preserves the player document and browser history when tools run inside its iframe. Admin remains visible only on the verified host.

This backward-compatible release automatically creates the playlist tables when the existing database opens. Music, metadata, devices, queue entries, prayer schedules, and existing browser identities remain unchanged. Verify the upgrade by creating a playlist, queueing it in order and shuffled, and confirming normal playback continues. Rolling back to 0.7.1 leaves the new playlist tables unused; no data restoration is required.

## 0.7.1 — Resilient YouTube media transfer

YouTube's evolving playback-token enforcement can allow search and metadata extraction while rejecting the selected media URL with HTTP 403. GoMusic now prefers IPv4 and, only after that specific failure, retries with two token-independent YouTube clients in separate extraction attempts. Keeping those clients isolated prevents a format URL produced for one client from being downloaded as another.

This hotfix changes no database schema, music file, queue state, or configuration. The macOS updater replaces application files, refreshes the existing Python environment, and restarts the LaunchAgent when installed. After upgrading, retry the failed song from Add Music. Rollback to 0.7.0 is possible with its prior update archive and does not require data restoration.

## 0.7.0 — A collaboratively ordered queue

Up Next now behaves like the familiar PiKaraoke queue while retaining GoMusic's all-user collaboration model. Mouse users reveal a three-line handle by hovering a song; touch users long-press the row so the interface remains compact and ordinary vertical scrolling is not captured accidentally. The currently playing song remains outside the sortable surface and playback is never reloaded by a reorder.

Ordering is now explicit data rather than an accidental consequence of SQLite row IDs. Existing entries are backfilled automatically, new songs append after the current final position, and every reorder carries both its starting and requested order. A single database transaction rejects the operation when the queue changed in the meantime, allowing clients to return to the authoritative order instead of losing another user's addition, removal, or drag. The pinned SortableJS asset and MIT license are stored locally so the feature needs no internet connection.

## 0.6.1 — Easier prayer-time reading

Prayer notifications now present cached schedule values as 12-hour times with AM or PM. The scheduler continues to store, validate, compare, and trigger against the same 24-hour values, so this is a display-only hotfix with no timetable migration or playback behavior change.

## 0.6.0 — Host administration and recoverable Bluetooth audio

Shared browser playback made the Mac mini the room's audio endpoint, but a phone could take ownership of its Bluetooth speaker without changing GoMusic's playback state. GoMusic now distinguishes Bluetooth connection from macOS output routing and considers the speaker ready only when both are correct. Any joined user can request recovery while the server-verified Mac browser is master; the command remains server-owned, serialized, and independent of the audio element, so the song continues at its existing position.

Speaker selection lives in a new same-tab Admin tool available only from a server address. The fixed administrator password is represented solely by a salted scrypt hash and guarded by signed, short-lived sessions, CSRF checks, and failed-login throttling. Admin can select only devices already paired in macOS, and every submitted address is checked against a fresh paired-device list before it can reach a fixed subprocess argument. Pairing and arbitrary host commands remain outside the web application.

The Mac installer and updater add blueutil and switchaudio-osx through Homebrew. Existing music, metadata, queue state, prayer schedules, browser identities, and playback ownership are unchanged. After upgrading, pair fallback speakers in macOS Settings, open Admin on the Mac mini, and choose the desired output. If macOS requests Bluetooth permission, approve it for the GoMusic user session.

## 0.5.0 — Annual offline-first prayer timetable

GoMusic now imports the complete official MoRA timetable for the year instead of relying on a short rolling response. The SQLite prayer index is the primary source during normal operation: if the current date has all five prayers, startup and daily checks make no MoRA request. Only a missing or incomplete current date triggers a fresh annual download, while December also prepares the following year when MoRA has published it.

Annual data must contain every calendar date, exactly one of each required prayer, and strictly chronological times. MoRA's public filtered views occasionally leak adjacent-month rows and its 2026 list contains several formatting or transcription mistakes. Cross-month rows are discarded; unambiguous punctuation errors are normalized; and the two semantic errors are corrected only by exact date/value rules verified against both neighboring official rows. Any other anomaly rejects the affected month and leaves the previous database cache untouched.

This is a backward-compatible update. Existing prayer settings and cached rows remain valid, and no schema migration or music-library change is required. After upgrading, leave GoMusic online until the prayer banner obtains a valid date; it will then operate from the local annual cache. A manual prayer refresh remains available when an operator intentionally wants to revalidate the official source.

## 0.4.6 — Live-verified MoRA hardening

The integration now accounts for MoRA's case-sensitive SharePoint paths, unavailable OData endpoints, and paginated views. It reads the structured JSON embedded in the official filtered list page, retries transient failures, validates all five daily prayers, and never overwrites a good cache with partial data. The live 14 August 2026 schedule was verified during release testing.

## 0.4.5 — Complete-day prayer validation

GoMusic no longer accepts a partial SharePoint response as a valid daily schedule. All five prayer records must be present for today; otherwise the UI reports an incomplete schedule instead of misleadingly selecting tomorrow's Suboh.

## 0.4.4 — Shared volume feedback

Every client now reflects the authoritative master volume in its slider. Slave devices remain silent, but their controls provide accurate room-wide feedback after host or remote volume changes.

## 0.4.3 — Persistent prayer visibility

Prayer status now sits beside the room's playback context rather than after the library. Its compact sticky presentation remains visible while users browse long libraries, with the existing amber locked state retained.

## 0.4.2 — Accurate next-prayer status

The prayer banner now refreshes independently of playback events, excludes elapsed prayers, and identifies whether the next prayer is today or tomorrow. MoRA records that confuse Imsak with Suboh are rejected and replaced through the official fallback source.

## 0.4.1 — Resilient MoRA retrieval

MoRA's public website can remain reachable while its SharePoint JSON endpoint refuses direct requests. GoMusic now falls back to parsing the official public list view and retains the same strict validation and local cache.

## 0.4.0 — Verified host takeover

The host computer can reclaim audio ownership without waiting for earlier clients to disconnect. Eligibility comes from the Socket.IO source address and server interface addresses, never client-submitted device details. The old master is demoted before host audio activates to avoid overlap.

## 0.3.0 — Prayer-aware playback

GoMusic now caches MoRA's official timetable and silences the room for the five obligatory prayers. The server owns the lock across navigation and master handoff, and resumes only a track it automatically paused. District and duration remain configurable without interrupting the player.

## 0.2.0 — From pilot player to persistent collaborative room

The first pilot proved that a PiKaraoke-derived application could become a LAN music room, but it also exposed a central architectural constraint: browser audio is tied to the lifetime of a page. Ordinary navigation, duplicated player tabs, and indiscriminate state synchronization could interrupt a room even when a user was only searching or correcting metadata.

Version 0.2.0 therefore treats the player document as the room’s persistent audio surface. Add Music and Metadata appear as same-tab tools above that surface instead of replacing it. The oldest connected player becomes the audio master; other clients stay silent but retain collaborative controls. A server-authoritative ownership line, confirmed remote skipping, periodic state heartbeats, and smooth slave clocks make that relationship visible and predictable. Unrelated actions cannot reload the audio source, and metadata writes wait until the active MP3 is released.

The download path also became a managed workflow. Searches favor lyric videos, survive reloads, identify already-downloaded sources, and feed a one-at-a-time background queue with live speed and ETA. Completed status rows clean up independently, so one job can never erase the next. `launcher.py` checks the native FFmpeg and Deno requirements across supported platforms.

Metadata resolution moved from filename cleanup to accumulated local knowledge. Artists are canonicalized through aliases, their MusicBrainz recording catalogs are cached once, and indexed title matching finds known songs inside noisy YouTube titles. The parser retains generalized lessons from real failures—bilingual artist names, channel names masquerading as artists, color-coded lyric annotations, and the `Into the New World` example—through regression tests rather than one-off hard-coding.

The library now supports complete manual review, an unresolved-first section, duplicate-source awareness, random idle-room filling, search, and persistent alphabetical/date sorting. The Mac mini M1 deployment gained dependency installation, headless login service management, and data-preserving incremental updates.

### Compatibility

- Existing SQLite databases migrate automatically by adding missing tables, columns, and indexes.
- Existing MP3s are retained and rescanned; original YouTube URLs are backfilled from stored video IDs where possible.
- Browser device IDs and names remain valid.
- Existing Mac data at `~/Library/Application Support/GoMusic` and LaunchAgent configuration remain valid.
- The HTTP endpoints used by 0.1.0 remain available; new parameters and endpoints are additive.

### Upgrade procedure

1. Back up the configured GoMusic data directory when moving between machines.
2. Apply the 0.2.0 updater or replace application files.
3. Allow the updater to refresh the existing virtual environment.
4. Restart the foreground process or LaunchAgent.
5. Refresh each player browser once to load the versioned JavaScript and CSS assets.

### Verification after upgrade

- Confirm the library count and metadata editor contents.
- Start a track on the first client and confirm a second client stays silent while its progress moves.
- Open Add Music in the same tab and confirm playback continues.
- Confirm sorting, queueing, and already-downloaded markers.
- Inspect `~/Library/Logs/GoMusic` when running the Mac service.

### Rollback

Application code can be restored to 0.1.0 without deleting music. The 0.2.0 database additions are additive and older code ignores them. Back up the SQLite database before rollback if queue or metadata changes made under 0.2.0 must be preserved exactly.

## How future entries continue

Every backward-compatible feature release receives a new `0.Y.0` section describing the user problem, design, compatibility, migration, verification, and rollback. Hotfix-only `Z` releases stay concise in `CHANGELOG.md` unless they change operational guidance. Breaking `X` releases require a dedicated migration chapter before packaging.
