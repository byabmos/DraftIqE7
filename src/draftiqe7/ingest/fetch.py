"""Downloading source files politely, with a cache for offline runs."""

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

MAX_BYTES = 30 * 1024 * 1024
TRIES = 4
_WAIT = 5  # seconds, doubled each time unless the server says how long


class FetchError(RuntimeError):
    pass


class Missing(FetchError):
    """There is no such file, or, when offline, none was fetched before."""


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "hero-data-importer/1"})
    with urllib.request.urlopen(request, timeout=60) as answer:  # certificates are checked
        content = answer.read(MAX_BYTES + 1)
    if len(content) > MAX_BYTES:
        raise FetchError(f"Too large: {url}")
    return content


class Fetcher:
    def __init__(
        self,
        cache: Path,
        *,
        offline: bool = False,
        download: Callable[[str], bytes] = _download,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._cache = cache
        self._offline = offline
        self._download = download
        self._sleep = sleep

    def get(self, url: str, *, reuse: bool = False) -> bytes:
        """The file, freshly downloaded unless offline or, with reuse, already here."""
        if not url.startswith("https://"):
            raise FetchError(f"Only HTTPS is used: {url}")
        path = self._cache / hashlib.sha256(url.encode()).hexdigest()
        if (self._offline or reuse) and path.exists():
            return path.read_bytes()
        if self._offline:
            raise Missing(f"Not in the cache: {url}")
        content = self._with_retries(url)
        self._cache.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".part")
        temporary.write_bytes(content)
        temporary.replace(path)
        return content

    def json(self, url: str):
        try:
            return json.loads(self.get(url).decode("utf-8-sig"))
        except ValueError as error:
            raise FetchError(f"Not readable JSON: {url}") from error

    def _with_retries(self, url: str) -> bytes:
        wait = _WAIT
        for attempt in range(1, TRIES + 1):
            try:
                return self._download(url)
            except urllib.error.HTTPError as error:
                code, asked = error.code, error.headers.get("Retry-After") or ""
                error.close()
                if code in (403, 404):  # this image server answers 403 for "no such file"
                    raise Missing(f"{code}: {url}") from error
                if code != 429 and code < 500:
                    raise FetchError(f"{code}: {url}") from error
                failure: Exception = error
                if asked.isdigit():
                    wait = min(int(asked), 120)
            except (urllib.error.URLError, OSError) as error:
                failure = error
            if attempt < TRIES:
                self._sleep(wait)
                wait *= 2
        raise FetchError(f"Gave up after {TRIES} tries: {url}") from failure
