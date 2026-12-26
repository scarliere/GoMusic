"""Read timestamped UTF-8 LRC files next to local tracks."""

import re
from pathlib import Path


STAMP = re.compile(r"\[(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?\]")


def lyrics(music_dir: Path, filename: str) -> list[tuple[int, str]]:
    try:
        path = (music_dir / filename).with_suffix(".lrc").resolve()
        if not path.is_relative_to(music_dir) or path.suffix.lower() != ".lrc" or not path.is_file():
            return []
        with path.open("rb") as stream:
            raw = stream.read(256 * 1024 + 1)
        if len(raw) > 256 * 1024:
            return []
        text = raw.decode("utf-8-sig")
    except (OSError, RuntimeError, UnicodeError, ValueError):
        return []
    return parse_lrc(text)


def parse_lrc(text: str, *, ordered=False) -> list[tuple[int, str]]:
    offset = re.search(r"\[offset:\s*([+-]?\d{1,8})\]", text, re.I)
    advance = int(offset[1]) if offset else 0
    lines = []
    for line in text.splitlines():
        times = []
        pos = 0
        while match := STAMP.match(line, pos):
            milliseconds = int((match[3] or "").ljust(3, "0"))
            times.append((int(match[1])*60 + int(match[2]))*1000 + milliseconds - advance)
            pos = match.end()
        words = line[pos:].strip()
        if len(words) > 500 or len(lines) + len(times) > 4000:
            return []
        lines.extend((time, words) for time in times)
    if ordered and any(a[0] > b[0] for a, b in zip(lines, lines[1:])):
        return []
    return sorted(lines, key=lambda item: item[0])
