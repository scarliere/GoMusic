# Local lyric timing pilot, 2026-12-27

This Windows CPU test compares [stable-ts](https://github.com/jianfch/stable-ts) and [lyric-align](https://github.com/ijuinryukichi/lyric-align). It measures synthetic English line starts only. The three clips use the same 12 original lines, including a repeated two-line refrain. They are related cases, not independent songs.

| One-minute input | stable-ts within 250 ms | lyric-align within 250 ms | stable-ts seconds | lyric-align seconds |
| --- | ---: | ---: | ---: | ---: |
| Spoken control | 12/12 | 9/12 | 0.957 | 1.230 |
| Pitch-shaped voice | 5/12 | 0/12 | 1.165 | 1.097 |
| Same voice plus backing | 6/12 | 1/12 | 0.650 | 1.159 |

## Method

- Intel i7-14700K, Python 3.14.6, CPU INT8, four inference threads. Both used Systran faster-whisper-base.en and faster-whisper 1.2.1. Separate processes. Median processing times over three runs exclude model initialization and decoding. Line scores use the first run. Peak process working sets were 496 MiB and 327 MiB respectively. Imports and model startup took about 1.54 and 0.44 seconds.
- Microsoft Zira at rate -2 generated each line. Praat resynthesis applied a stepped pitch contour and 1.24x duration for the second clip. The third added synthesized rhythmic tones about 3 dB below the vocal RMS across the clip. Trimmed lines to 1% peak amplitude before placement. Ground truth starts at 1.5 seconds with 4.5-second spacing and an extra three seconds after line six.
- Both received identical mono 16 kHz PCM arrays and exact text in line order. Direct PCM avoided a PyAV 19.1.0 metadata_errors incompatibility. stable-ts-whisperless 2.19.1 used align with original_split. lyric-align 0.4.2 used word-timed transcription with VAD, 500 ms minimum silence and automatic pairing, without gap interpolation. Missing starts count as misses.
- Median absolute start errors for stable-ts were 40, 1160 and 410 ms. For lyric-align the spoken median was 120 ms. It omitted nine pitch-shaped and six mixed lines and placed some repeated text nearly 30 seconds late. Optional gap interpolation did not improve the hit counts.

## Decision

Test stable-ts first for reviewable timing suggestions. Preserve existing LRC files. Test authorized human vocals with manually verified timestamps, varied languages, live versions and chorus repeats before enabling automatic changes. No Mac, Linux, GPU or playback contention measurements were made.
