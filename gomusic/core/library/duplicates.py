"""Conservative metadata comparisons for the download prompt and admin review."""

import re
from collections import defaultdict
from difflib import SequenceMatcher

from gomusic.core.library.artist_cache import normalize
from gomusic.core.library.resolver import clean_video_title, title_heuristic


def _signature(track):
    title = track["title"]
    artist = track.get("artist") or ""
    parsed = title_heuristic(title)
    if not artist or artist.casefold() == "unknown artist":
        artist = parsed.artist if parsed else track.get("channel", "")
    if parsed and normalize(parsed.artist) == normalize(artist):
        title = parsed.title
    artist = re.sub(r"(?:\s*-\s*topic|\s*vevo|\s+official)$", "", artist, flags=re.I)
    artist = normalize(artist).replace(" ", "")
    if artist in {"youtube", "unknownartist"}:
        artist = ""
    versions = frozenset(re.findall(r"\b(?:live|remix|acoustic|cover|instrumental|karaoke|slowed|sped up|demo)\b",
                                    track["title"].casefold()))
    title = normalize(clean_video_title(title))
    title = re.sub(r"\s+(?:official )?(?:music video|lyric video|official audio|official video)$", "", title)
    return title, artist, versions


def _similar(a, b):
    if min(len(a), len(b)) < 6:
        return False
    matcher = SequenceMatcher(None, a, b)
    return matcher.real_quick_ratio() >= 0.875 and matcher.ratio() >= 0.875


def _reason(a, b, left, right):
    if a.get("source_id") and a["source_id"] == b.get("source_id"):
        return "Same YouTube video"
    title, artist, versions = left
    other_title, other_artist, other_versions = right
    if not title or not artist or versions != other_versions:
        return None
    seconds = a.get("duration") or 0
    other_seconds = b.get("duration") or 0
    if seconds and other_seconds and abs(seconds - other_seconds) > max(12, 0.08 * min(seconds, other_seconds)):
        return None
    if title == other_title and artist == other_artist:
        return "Matching title and artist"
    if (title == other_title and _similar(artist, other_artist)) or (
            artist == other_artist and _similar(title, other_title)):
        return "Similar title or artist"
    return None


def matches(tracks, candidate=None):
    """Compare only entries sharing a video ID, normalized title or artist."""
    index = defaultdict(list)
    if candidate is not None:
        other_sig = _signature(candidate)
        for track in tracks:
            reason = _reason(track, candidate, _signature(track), other_sig)
            if reason:
                yield track, candidate, reason
        return
    for track in tracks:
        sig = _signature(track)
        keys = [("video", track.get("source_id")), ("title", sig[0]), ("artist", sig[1])]
        seen = set()
        for key in keys:
            if not key[1]:
                continue
            for previous, other_sig in index.get(key, ()):
                if previous["id"] in seen:
                    continue
                seen.add(previous["id"])
                reason = _reason(track, previous, sig, other_sig)
                if reason:
                    yield track, previous, reason
            index[key].append((track, sig))
