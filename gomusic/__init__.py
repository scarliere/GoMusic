"""GoMusic collaborative LAN player."""

__version__ = "0.16.0-beta.1"

# Preserve the original module paths for existing integrations and editable installs.
import sys

from .core import network
from .core.downloads import convert, manager as downloads
from .core.library import artist_cache, artwork, duplicates, files as library, resolver
from .core.playback import ownership, prayer
from .core.storage import store
from .platforms.macos import bluetooth

for _name in ("network", "convert", "downloads", "artist_cache", "artwork", "duplicates",
              "library", "resolver", "ownership", "prayer", "store", "bluetooth"):
    sys.modules[f"{__name__}.{_name}"] = globals()[_name]
