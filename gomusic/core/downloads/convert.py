"""Convert a PiKaraoke MP4 dump into an MP3 music library."""

import argparse
import subprocess
from pathlib import Path


def convert_dump(source: Path, destination: Path) -> tuple[int, int]:
    destination.mkdir(parents=True, exist_ok=True)
    converted = skipped = 0
    for video in source.rglob("*.mp4"):
        target = destination / f"{video.stem}.mp3"
        if target.exists():
            skipped += 1
            continue
        subprocess.run(
            ["ffmpeg", "-nostdin", "-i", str(video), "-vn", "-codec:a", "libmp3lame", "-q:a", "2", str(target)],
            check=True,
        )
        converted += 1
    return converted, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    converted, skipped = convert_dump(args.source, args.destination)
    print(f"Converted {converted}; skipped {skipped} existing files")
