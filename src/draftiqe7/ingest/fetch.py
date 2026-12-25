"""Downloading source files politely, with a cache for offline runs."""

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

MAX_BYTES = 30 * 1024 * 1024
TRIES = 4
_WAIT = 5  # seconds, doubled each time unless the server says how long
_PIECE = 64 * 1024  # read at a time, so that a running download can be stopped
_CONTENT = "https://raw.githubusercontent.com"

# Where each approved source may be read, by its ID in models.hero.APPROVED_SOURCES. Any
# other address is refused, also when an approved server points to it.
ADDRESSES: dict[str, tuple[str, ...]] = {
    "smilegate": ("https://static-pubcomm.onstove.com/",),
    "fribbels": (f"{_CONTENT}/fribbels/Fribbels-Epic-7-Optimizer/",),
    "e7meta": (f"{_CONTENT}/Joordy18/e7meta/",),
    "epicsevenbuilds": (f"{_CONTENT}/Takasss/EpicSevenBuilds/",),
    "excoff": (f"{_CONTENT}/EXCOFFee/EXCOFF-E7-Builder-and-Guides/",),
    "sidekick": (f"{_CONTENT}/tsukiyakii4uu/e7-e7-sidekick-resources/",),
    "ceciliabot": (f"{_CONTENT}/CeciliaBot/CeciliaBot.github.io/",),
    "meowtoko": (f"{_CONTENT}/Motokochi/Meowtoko-E7-Tool/",),
    "steamnews": ("https://api.steampowered.com/ISteamNews/GetNewsForApp/",),
    "e7baron": ("https://e7baron.com/news/",),
    "gachagg": ("https://www.gacha.gg/epic-seven/characters/", "https://www.gacha.gg/sitemap.xml"),
}


class FetchError(RuntimeError):
    pass


class Missing(FetchError):
    """There is no such file, or, when offline, none was fetched before."""


class NotApproved(FetchError):
    """The address belongs to no source the owner has approved."""


class Stopped(Exception):
    """The player or the closing app ended the work. Not a failure of a source."""


@dataclass(frozen=True)
class Answer:
    """What a server said. No content means: the same as the copy with that tag."""

    content: bytes | None
    tag: str | None = None  # the server's own mark for this version of the file
    sent: datetime | None = None  # by the server's clock


def approved(url: str) -> bool:
    return ".." not in url and any(
        url.startswith(prefix) for known in ADDRESSES.values() for prefix in known)


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not approved(newurl):
            raise NotApproved(f"Sent on to an address that is not approved: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _sent(headers) -> datetime | None:
    """The server's time, unless the answer comes from a copy kept on the way."""
    try:
        if int(headers.get("Age") or 0):
            return None
        return parsedate_to_datetime(headers["Date"])
    except (TypeError, ValueError):
        return None


def ask(url: str, tag: str | None = None, *, timeout: float = 60,
        stop: Callable[[], None] = lambda: None) -> Answer:
    """Read a file of an approved source, unless it is still the one with this tag.

    stop is called between pieces and may raise, which ends the download.
    """
    if not approved(url):
        raise NotApproved(f"Not an approved source: {url}")
    headers = {"User-Agent": "hero-data-importer/1"}
    if tag:
        headers["If-None-Match"] = tag
    opener = urllib.request.build_opener(_Redirects)  # certificates are checked
    try:
        with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as answer:
            pieces, size = [], 0
            while piece := answer.read(_PIECE):
                stop()
                pieces.append(piece)
                size += len(piece)
                if size > MAX_BYTES:
                    raise FetchError(f"Too large: {url}")
            stated = answer.headers.get("Content-Length") or ""
            if stated.isdigit() and int(stated) != size:
                raise FetchError(f"Only part of the file arrived: {url}")
            return Answer(b"".join(pieces), answer.headers.get("ETag"), _sent(answer.headers))
    except urllib.error.HTTPError as error:
        if error.code == 304 and tag:
            error.close()
            return Answer(None, tag, _sent(error.headers))
        raise


def _download(url: str) -> bytes:
    return ask(url).content


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _replace(path: Path, content: bytes) -> None:
    temporary = path.with_name(path.name + ".part")
    temporary.write_bytes(content)
    temporary.replace(path)


@dataclass(frozen=True)
class _Mark:
    """What is known about an address: the newest version seen there, and earlier ones."""

    tag: str
    digests: tuple[str, ...]  # checksums, the newest first


class Fetcher:
    def __init__(
        self,
        cache: Path,
        *,
        offline: bool = False,
        download: Callable[[str], bytes] = _download,
        ask: Callable[[str, str | None], Answer] | None = None,
        sleep: Callable[[float], None] = time.sleep,
        stop: Callable[[], None] = lambda: None,
        tries: int = TRIES,
        hold: bool = False,
        now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
    ) -> None:
        """ask, unlike download, is told which copy is here, so that an unchanged file need
        not be sent again. stop may raise to end the work.

        With hold, downloads replace the copies in the cache only when `accept` says that
        they were usable. `earlier` still has the last ones that were.
        """
        self._cache = cache
        self._offline = offline
        self._ask = ask or (lambda url, tag: Answer(download(url)))
        self._sleep = sleep
        self._stop = stop
        self._tries = tries
        self._hold = hold
        self._now = now
        self._held: dict[str, tuple[Path, str]] = {}  # address: file and tag, not accepted yet
        self.ahead: timedelta | None = None  # how far the server's clock is ahead of ours

    @property
    def folder(self) -> Path:
        """Where the downloads are, and what was read from them."""
        return self._cache

    def earlier(self) -> "Fetcher":
        """The files accepted last time, without the network."""
        return Fetcher(self._cache, offline=True, stop=self._stop)

    def _path(self, url: str) -> Path:
        return self._cache / hashlib.sha256(url.encode()).hexdigest()

    def get(self, url: str, *, reuse: bool = False) -> bytes:
        """The file, freshly downloaded unless offline or, with reuse, already here."""
        self._stop()
        if not url.startswith("https://"):
            raise FetchError(f"Only HTTPS is used: {url}")
        if held := self._held.get(url):
            return held[0].read_bytes()
        path = self._path(url)
        if (self._offline or reuse) and path.exists():
            return path.read_bytes()
        if self._offline:
            raise Missing(f"Not in the cache: {url}")
        mark = self._mark(url)
        here = path.read_bytes() if mark and path.exists() else None
        whole = here is not None and _digest(here) == mark.digests[0]
        answer = self._with_retries(url, mark.tag if whole else None)
        if answer.content is None:
            path.touch()  # it was asked for just now, which `age` tells by this
            return here
        self._cache.mkdir(parents=True, exist_ok=True)
        held = path.with_name(path.name + ".new")
        _replace(held, answer.content)
        self._held[url] = held, answer.tag or ""
        if not self._hold:
            self._accept(url)
        return answer.content

    def age(self, url: str) -> timedelta | None:
        """How long ago the copy here was fetched or confirmed. None without a copy."""
        try:
            stamp = self._path(url).stat().st_mtime
        except OSError:
            return None
        return self._now() - datetime.fromtimestamp(stamp).astimezone()

    def pause(self, url: str, seconds: float) -> None:
        """Wait before asking a server again. Nothing to wait for if the copy is here."""
        if not self._offline and not self._path(url).exists():
            self._sleep(seconds)
            self._stop()

    def drop(self, url: str) -> None:
        """This answer was not what was asked for: keep neither it nor an earlier copy."""
        if held := self._held.pop(url, None):
            held[0].unlink(missing_ok=True)
        self._path(url).unlink(missing_ok=True)

    def keep(self, name: str, content: bytes) -> None:
        """A file of our own beside the downloads, such as what was read from them."""
        self._cache.mkdir(parents=True, exist_ok=True)
        _replace(self._cache / name, content)

    def kept(self, name: str) -> bytes | None:
        try:
            return (self._cache / name).read_bytes()
        except OSError:
            return None

    def changed(self, url: str, content: bytes) -> bytes | None:
        """The file, now also in the cache, if the source has a newer one than this copy.

        Otherwise None.

        A copy that did not come from there, such as a player's own picture, is left alone.
        """
        digest, mark = _digest(content), self._mark(url)
        ours = mark is not None and digest in mark.digests
        # Many servers use this checksum as the tag, which also tells where a copy is from.
        tag = f'"{hashlib.md5(content, usedforsecurity=False).hexdigest()}"'
        if ours and digest == mark.digests[0] and mark.tag:
            tag = mark.tag
        answer = self._with_retries(url, tag)
        if answer.content is None or _digest(answer.content) == digest:
            self._write_mark(url, answer.tag or tag, digest)
            return None
        if not ours:
            return None
        self._write_mark(url, answer.tag or "", _digest(answer.content))
        _replace(self._path(url), answer.content)
        return answer.content

    def copy(self, url: str) -> Path:
        """Where the file is that `get` or `changed` returned."""
        return self._held[url][0] if url in self._held else self._path(url)

    def accept(self) -> None:
        """What was downloaded since the last call was usable: keep it."""
        for url in list(self._held):
            self._accept(url)

    def _accept(self, url: str) -> None:
        held, tag = self._held.pop(url)
        self._write_mark(url, tag, _digest(held.read_bytes()))
        held.replace(self._path(url))

    def discard(self) -> None:
        """What was downloaded since the last accept was not usable."""
        while self._held:
            _, (held, _) = self._held.popitem()
            held.unlink(missing_ok=True)

    def forget(self, url: str) -> None:
        """Drop a file that is stored elsewhere by now. What it was stays known."""
        self._path(url).unlink(missing_ok=True)

    def json(self, url: str):
        try:
            return json.loads(self.get(url).decode("utf-8-sig"))
        except ValueError as error:
            raise FetchError(f"Not readable JSON: {url}") from error

    def _mark(self, url: str) -> _Mark | None:
        try:
            raw = json.loads(self._path(url).with_suffix(".mark").read_text(encoding="utf-8"))
            tag, digests = raw["tag"], tuple(raw["sha256"])
        except (OSError, ValueError, TypeError, KeyError):
            return None  # only means that a file is sent once more
        good = isinstance(tag, str) and digests and all(isinstance(d, str) for d in digests)
        return _Mark(tag, digests) if good else None

    def _write_mark(self, url: str, tag: str, digest: str) -> None:
        old = self._mark(url)
        earlier = [d for d in old.digests if d != digest] if old else []
        if old == _Mark(tag, (digest, *earlier)):
            return
        self._cache.mkdir(parents=True, exist_ok=True)
        _replace(self._path(url).with_suffix(".mark"),
                 json.dumps({"tag": tag, "sha256": [digest, *earlier[:4]]}).encode())

    def _with_retries(self, url: str, tag: str | None) -> Answer:
        wait = _WAIT
        for attempt in range(1, self._tries + 1):
            self._stop()
            try:
                answer = self._ask(url, tag)
                if answer.sent is not None:
                    self.ahead = answer.sent - self._now()
                return answer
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
            except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
                failure = error
            if attempt < self._tries:
                self._sleep(wait)
                wait *= 2
        raise FetchError(f"Gave up after {self._tries} tries: {url}") from failure
