"""Process-wide request spacing and server-directed cooldowns, per provider."""
from email.utils import parsedate_to_datetime
import threading
import time

import requests


class CatalogCooldown(requests.RequestException):
    """Skip this provider so the worker can still try the others."""


class RequestLimit:
    def __init__(self, interval):
        self.interval = interval
        self.lock = threading.RLock()
        self.next_start = self.blocked_until = 0

    def defer(self, retry_after=None):
        try:
            seconds = int(retry_after)
        except (TypeError, ValueError, OverflowError):
            try:
                seconds = parsedate_to_datetime(retry_after or "").timestamp() - time.time()
            except (ValueError, TypeError, OverflowError, OSError):
                seconds = 60
        with self.lock:
            self.blocked_until = max(self.blocked_until, time.monotonic() + max(self.interval, seconds))

    def get(self, url, **options):
        with self.lock:
            now = time.monotonic()
            if now < self.blocked_until:
                raise CatalogCooldown()
            if now < self.next_start:
                time.sleep(self.next_start - now)
            self.next_start = time.monotonic() + self.interval
            response = requests.get(url, **options)
            if response.status_code in (429, 503):
                self.defer(response.headers.get("Retry-After"))
            return response


deezer = RequestLimit(0.2)
itunes = RequestLimit(3.1)
musicbrainz = RequestLimit(1.05)
cover_archive = RequestLimit(1.05)
deezer_images = RequestLimit(0.2)
itunes_images = RequestLimit(0.2)
