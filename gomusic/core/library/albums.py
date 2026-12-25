"""Local album identity and tags; edition names remain part of the identity."""

import json
import unicodedata

from mutagen.easyid3 import EasyID3
from mutagen.id3 import ID3NoHeaderError


def album_key(album, artist):
    values = [" ".join(unicodedata.normalize("NFKC", value).casefold().split())
              for value in (artist, album)]
    if not all(values) or values[0] in ("unknown", "unknown artist"):
        return ""
    return json.dumps(values, ensure_ascii=False)


def album_tags(path):
    try:
        tags = EasyID3(path)
    except ID3NoHeaderError:
        return "", ""
    return (tags.get("album", [""])[0].strip(), tags.get("albumartist", [""])[0].strip())
