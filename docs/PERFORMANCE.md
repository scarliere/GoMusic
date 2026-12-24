# GoMusic performance baseline

Windows 11 build 26200, Python 3.14.11, SQLite 3.50.4. Measured on 2026-12-21 in the Windows development checkout. The Flask test client used disposable rooms configured for loopback port 5556. No production libraries, network lookups or audio hardware were used.

## Startup in seconds

Each cell gives application initialization time followed by time inside `scan_library` in parentheses. Each size used a new database and two subsequent app creations with the files unchanged. The first run includes schema creation. File generation, interpreter launch, server binding and browser startup are excluded. The OS filesystem cache was not flushed.

| Tracks | First import | Restart 1 | Restart 2 |
| ---: | ---: | ---: | ---: |
| 1,000 | 3.18 (3.08) | 2.59 (2.57) | 2.59 (2.57) |
| 10,000 | 30.45 (30.36) | 25.70 (25.67) | 68.78 (68.70) |
| 50,000 | 322.34 (322.17) | 201.40 (201.33) | 257.34 (257.25) |

The scan accounts for over 96% of every initialization. These tiny, tagged MP3 files have six audio frames each. Real files, disk speeds, filesystem caches and competing work can change the timings considerably. The spread between restarts is a reason to report both runs.

## Library and Auto DJ in milliseconds

| Tracks | First page | Last page | Artist search | No match | Newest first | DJ pick | DJ with queue |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 1.39 | 1.91 | 1.51 | 1.26 | 1.45 | 7.45 | 0.75 |
| 10,000 | 1.00 | 1.40 | 2.38 | 1.85 | 1.01 | 54.13 | 1.10 |
| 50,000 | 0.94 | 3.76 | 2.29 | 6.82 | 0.98 | 290.67 | 4.27 |

Each library cell is the median of 15 requests after one warm-up. The measurements include Flask request handling, SQLite, JSON and test client decoding. They exclude network transfer, browser rendering and search debounce. Pages request 80 rows. Artist search matches one of 100 equally represented artists.

DJ timings are medians of five calls after one warm-up. Each library has four plays per track, one quarter from Auto DJ, one playlist covering one fifth of the tracks and a recent-play order covering the library. Both library and history grow together. A queued request suppressed the DJ pick in each dataset.

SQLite's query plan reads play history through `history_track`, groups playlist memberships with a temporary B-tree, scans tracks and sorts recent-play order with another temporary B-tree. The selection step also calculates candidate weights in Python. Profile those components separately before changing indexes or ranking logic.

## Auto DJ follow-up on Windows, 2026-12-22

The updated runtime benchmark measures SQL execution plus row loading and Python selection separately. Each column shows the median of five calls after warming up. End-to-end calls include fetching the winning track and checking for intervening requests. The component medians are independent.

| Synthetic tracks | SQL before / after (ms) | Selection before / after (ms) | Total before / after (ms) |
| ---: | ---: | ---: | ---: |
| 1,000 | 23.87 / 9.40 | 6.80 / 2.83 | 27.70 / 23.10 |
| 10,000 | 216.51 / 154.52 | 65.45 / 49.54 | 290.55 / 209.09 |
| 50,000 | 1104.47 / 804.73 | 404.90 / 288.96 | 1501.74 / 1211.14 |

These paired development runs were slower than the earlier baseline. At 50,000 tracks the updated pick took about 19% less time than the same-session control, but still took over a second. Do not extrapolate this difference to native services. The query plan now uses `history_dj` as a covering index, reads fewer track fields and still sorts recent play order. Artist names are normalized once per candidate. Ranking weights and exclusions are unchanged. The benchmark still checks queue priority. Existing rooms can retain the older `history_track` index.

## Playback and contention in milliseconds

| Tracks | Idle median / max | Backfill median / max | Covers processed | Handoff median | Handoff with 100 ms lock |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 5.34 / 9.85 | 5.49 / 33.09 | 116 | 3.21 | 129.84 |
| 10,000 | 5.84 / 9.04 | 5.14 / 16.76 | 113 | 2.79 | 116.12 |
| 50,000 | 6.38 / 12.42 | 6.86 / 55.88 | 90 | 3.27 | 113.45 |

Each mode sent 20 position updates at one-second intervals after establishing playback. Each accepted update saved one snapshot. Times cover `PlaybackRoom.accept_state`, including persistence. Reopening the room recovered the final position. Offline backfill used the normal artwork queue and retry writes with no matching files, downloads or image processing. The maxima are observations from a short run.

The separate handoff test requested promotion while a paused snapshot was saving. Each median covers three trials from the request through release and renewal, with or without an artificial 100 ms SQLite writer lock. This measures server coordination only. It cannot establish the cause of spontaneous Mac handoffs.

## Incremental inspection on Windows, 2026-12-22

The same Windows build, Python and SQLite versions and synthetic MP3 generator were used. The scanner now batches database updates. For each size the script imports into a new room, forces two full rescans and then runs two ordinary incremental restarts in that order. Times are startup seconds with scan seconds in parentheses. Filesystem caches were left warm. Some smaller runs overlapped local tests, so treat these as development timings.

| Tracks | First import | Full 1 | Full 2 | Incremental 1 | Incremental 2 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2.00 (1.62) | 2.10 (1.97) | 2.12 (1.97) | 0.38 (0.24) | 0.40 (0.25) |
| 10,000 | 25.46 (25.20) | 33.91 (33.74) | 23.47 (23.26) | 3.19 (2.94) | 3.05 (2.86) |
| 50,000 | 114.63 (114.28) | 102.74 (102.47) | 100.90 (100.62) | 11.82 (11.55) | 11.83 (11.57) |

At 50,000 tracks the two incremental restarts averaged 11.82 seconds, about 88% less time than the two full rescans in this run. The earlier 201 and 257 second restarts also predate batched writes. The comparison within this run better isolates the benefit of skipping MP3 inspection.

Every scan still walks the directory and checks file identity. See [scan behavior and metadata protections](ARCHITECTURE.md) and [regression checks](FEATURES.md). Measure representative libraries and other native hosts before generalizing these figures.

## Repeat the measurements

Use a fresh editable install with `python -m pip install -e ".[dev]"`. Run the scripts sequentially from the project root with assertions enabled. The startup test creates up to 50,000 small files and can take many minutes. Both scripts emit JSON lines with timings and the runtime script includes SQLite query plans.

```powershell
.\build\venv\Scripts\python.exe scripts/benchmark_startup.py
.\build\venv\Scripts\python.exe scripts/benchmark_runtime.py
```

On macOS or Linux use the same commands with the virtual environment's `python` executable. Repeat on native hosts before applying these Windows timings to another system.
