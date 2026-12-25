"""What a kind of game data has to offer so that the app can keep it current.

Heroes are the first channel. Others, such as statistics, need only a class with the
methods of `Channel`; schedule, progress, cancelling, log and screen come with it.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from draftiqe7.ingest import fetch as web
from draftiqe7.ingest.fetch import Answer, Fetcher, Stopped

TIMEOUT = 20  # seconds without a sign of life from a server
TRIES = 2  # the schedule itself tries again later

UNREACHABLE, REFUSED, FAULT = "unreachable", "refused", "fault"


class UpdateError(Exception):
    """An update that did not happen, with the reason in plain words."""

    def __init__(self, reason: str, kind: str = REFUSED) -> None:
        super().__init__(reason)
        self.kind = kind


@dataclass(frozen=True)
class Release:
    """The data in use, as the player sees it described."""

    version: str
    dated: date | None
    source: str
    content: str  # for example "394 heroes, 788 pictures"


@dataclass(frozen=True)
class Changes:
    """What a new release changes. Names are for people to read."""

    new: tuple[str, ...] = ()
    changed: tuple[str, ...] = ()  # with the fields, such as "Name (skills)"
    lost: tuple[str, ...] = ()  # something known before that is missing now
    game: tuple[str, ...] = ()  # surely a change of the game, not only of our sources

    @property
    def text(self) -> str:
        said = [f"{len(items)} {what}" for items, what in (
            (self.new, "new"), (self.changed, "changed"), (self.lost, "with something missing"))
            if items]
        return ", ".join(said) or "nothing that shows"


@dataclass(frozen=True)
class Found:
    """What a check brought: a release laid ready, or the news that nothing changed."""

    ready: bool
    version: str = ""
    digest: str = ""  # of the facts alone, so that the same data is recognised on another day
    changes: Changes = field(default_factory=Changes)
    problems: dict[str, str] = field(default_factory=dict)  # sources that failed, and why
    payload: object = None  # handed to the screens once it is in use
    note: str = ""  # why something that was found is not used
    ahead: timedelta | None = None  # how far the servers' clock is ahead of this PC's
    leaving: str = ""  # digest of the release that is given up when going back


class Task:
    """The work in the background, as the channel sees it. Knows nothing of screens."""

    def __init__(self, say: Callable[[str, int, int], None] = lambda text, done, total: None,
                 asking: Callable[..., Answer] = web.ask,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._say, self._asking, self._now = say, asking, now
        self._stopped = threading.Event()
        # A further look on a day that has had its check, for a source that moves in the day.
        self.extra = False

    def say(self, text: str, done: int = 0, total: int = 0) -> None:
        """Show progress. Without a total the length is unknown."""
        self._say(text, done, total)

    def stop(self) -> None:
        self._stopped.set()

    def check(self) -> None:
        """Call this often. Ends the work if the player or the closing app asked for it."""
        if self._stopped.is_set():
            raise Stopped

    def sleep(self, seconds: float) -> None:
        self._stopped.wait(seconds)
        self.check()

    def fetcher(self, cache: Path, **options) -> Fetcher:
        """For the channel's sources. It stops with the task and tries only briefly."""
        def ask(url: str, tag: str | None) -> Answer:
            return self._asking(url, tag, timeout=TIMEOUT, stop=self.check)

        if "download" not in options:
            options.setdefault("ask", ask)
        return Fetcher(cache, **({"sleep": self.sleep, "stop": self.check, "tries": TRIES,
                                  "hold": True, "now": self._now} | options))


class Channel(Protocol):
    id: str  # also its name in the files; never changed
    name: str
    automatic: bool  # False for what comes with the app and is only shown
    daily: bool  # its sources change at most daily, so they are asked at most daily
    # A channel may have `follows`, the id of another whose files it reads instead of asking
    # a source itself. It is then also checked after every check of that one.

    def release(self) -> Release | None:
        """What is in use. Called by the screen, so it must be instant."""

    def needs_consent(self) -> bool:
        """Whether the first collection waits until the player asks for it."""

    def find(self, task: Task, held: str | None) -> Found:
        """In the background: ask the sources, check the answer and lay it ready.

        held is the digest of a release the player went back from: it is not laid ready.
        Raises UpdateError with the reason. Never changes what is in use.
        """

    def activate(self) -> None:
        """On the screen's own thread: use what was laid ready. Must be instant."""

    def drop(self) -> None:
        """Forget what was laid ready."""

    def earlier(self) -> str | None:
        """The version one can go back to, if there is one."""

    def find_earlier(self, task: Task) -> Found:
        """In the background: lay that version ready. What is in use becomes the earlier one."""

    def tidy(self, task: Task) -> None:
        """In the background, after a release came into use: remove what nobody needs now."""


class Included:
    """Something that comes with the app, or is not there yet: shown, never updated."""

    automatic = False
    daily = False

    def __init__(self, id: str, name: str, release: Release | None, status: str) -> None:
        self.id, self.name, self._release, self.status = id, name, release, status

    def release(self) -> Release | None:
        return self._release
