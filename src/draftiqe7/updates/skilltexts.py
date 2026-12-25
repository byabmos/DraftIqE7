"""Reads the hero pages in the background, one every few seconds, until all are here.

Apart from the other updates, since it takes half an hour the first time: nothing waits for it,
and it stops with the app and goes on where it was. The player's own geared heroes come first,
then the most picked. What was read is joined to the hero data by the hero channel, once the own
heroes are here and once everybody is.
"""

import logging
import queue
import threading
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from draftiqe7.ingest import skillpages
from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.fetch import FetchError, Missing
from draftiqe7.ingest.heropages import PageError, read_page
from draftiqe7.ingest.skillpages import AGAIN, SITEMAP, PageStore, Refused, addresses
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.updates.channel import Release

TICK = skillpages.PAUSE * 1000  # milliseconds between two pages
LATER = timedelta(hours=1)  # after a failure on the way
MOST_BROKEN = 3  # pages in a row in another shape: then the site has changed
SOURCE = "gacha.gg"

log = logging.getLogger(LOGGER_NAME)


def has_form(hero: Hero) -> bool:
    return any(skill.form for skill in hero.skills or ())


class SkillTexts(QObject):
    """Lives on the screen's own thread; only the one download at a time is in another."""

    changed = Signal()  # the numbers a screen shows
    ready = Signal()  # there is something to join

    # What the list of updates shows of it. It is not asked by the schedule.
    id, name = "skilltexts", "Skill texts"
    automatic = daily = False

    def __init__(self, directory: Path, catalog: Callable[[], HeroCatalog],
                 first: Callable[[], tuple[Sequence[str], Sequence[str]]],
                 allowed: Callable[[], bool],
                 download: Callable[[str], str] = skillpages.download,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
                 parent=None) -> None:
        """first: the player's own geared heroes, and all by how often they are picked."""
        super().__init__(parent)
        self._store = PageStore(directory / "import_cache")
        self._catalog, self._first, self._allowed = catalog, first, allowed
        self._download, self._now = download, now
        self._thread: threading.Thread | None = None
        self._mail: queue.SimpleQueue = queue.SimpleQueue()
        self._asked: str | None = None  # the hero whose page is on its way; "": the list
        self._read: dict[str, date] | None = None  # by hero: when its page was read
        self._new: set[str] = set()  # read, and not in the data in use
        self._state: dict = {}
        self._broken = 0
        self._clock = QTimer(self, interval=TICK)
        self._clock.timeout.connect(self.step)

    def start(self) -> None:
        self._clock.start()

    def close(self) -> None:
        """What is still on its way is not waited for: the page is asked for again."""
        self._clock.stop()

    # For the screen

    def release(self) -> Release | None:
        have, all_ = self._count()
        return Release("of the hero pages", None, SOURCE,
                       f"{have} of {all_} heroes, with all enhancements and after the third "
                       "awakening") if have else None

    def needs_consent(self) -> bool:
        return False

    @property
    def status(self) -> str:
        have, all_ = self._count()
        if not all_:
            return "Waits for the hero data"
        said = f"{have} of {all_} heroes as in World Arena"
        if self._new:
            said += f", {len(self._new)} more read"
        if self._resting():
            said += ". The site asked for a pause, so the others follow later"
        return said + "."

    def _count(self) -> tuple[int, int]:
        heroes = self._catalog().heroes
        return sum(map(has_form, heroes)), len(heroes)

    # One step

    def step(self) -> None:
        """Take in the page that came, then ask for the next one."""
        if self._thread is not None:
            try:
                what = self._mail.get_nowait()
            except queue.Empty:
                return  # a slow page: the others wait
            self._thread = None
            self._take(what)
        if not self._allowed():
            return
        if self._read is None:
            self._begin()
        if self._resting():
            return
        url = self._next()
        if url is None:
            if self._new:
                self._join()
            return
        self._mail = mail = queue.SimpleQueue()
        names = {one.id: one.name for one in self._catalog().heroes}
        self._thread = threading.Thread(
            target=self._work, args=(url, mail, names), name="hero pages", daemon=True)
        self._thread.start()

    def _work(self, url: str, mail: queue.SimpleQueue, names: dict[str, str]) -> None:
        try:
            content = self._download(url)
            mail.put(addresses(content, names) if url == SITEMAP else read_page(content))
        except (FetchError, PageError) as error:
            mail.put(error)
        except Exception as error:  # never without an answer, or it would wait for ever
            log.error("A hero page could not be read", exc_info=True)
            mail.put(FetchError(type(error).__name__))

    def _begin(self) -> None:
        self._state = self._store.state()
        heroes = self._catalog().heroes
        if self._state:
            self._read = {hero: day for hero in self._part("read") if (
                day := self._day("read", hero))}
        else:  # lost, or the first time: then what is here says it itself
            self._read = {hero: day for hero, (_, day) in self._store.pages(
                one.id for one in heroes).items()}
        self._new = {one.id for one in heroes if one.id in self._read and not has_form(one)}

    def _due(self, hero: Hero) -> bool:
        """Not read yet, or long ago, or before a notice of the publisher named the hero."""
        today = self._now().date()
        day = self._read.get(hero.id) or self._day("missing", hero.id)
        if day is None or day > today:
            return True
        changed = max(hero.changes or (), default=None)
        return today - day >= AGAIN or changed is not None and day <= changed < today

    def _next(self) -> str | None:
        """The address to ask for now, with whose it is in `_asked`."""
        heroes = {hero.id: hero for hero in self._catalog().heroes}
        due = {hero for hero, one in heroes.items() if self._due(one)}
        mine, popular = self._first()
        if self._new.intersection(mine) and not due.intersection(mine):
            self._join()  # the player's own heroes are the ones that matter most
        if not due:
            return None
        known = self._state.get("addresses")
        known = known if isinstance(known, dict) else {}
        listed = self._day("listed")
        if listed is None or self._now().date() - listed >= AGAIN or (
                due - known.keys() and listed < self._now().date()):
            self._asked = ""
            return SITEMAP
        for hero in dict.fromkeys((*mine, *popular, *sorted(due))):
            if hero in due and isinstance(known.get(hero), str):
                self._asked = hero
                return known[hero]
        return None  # heroes without a page

    def _join(self) -> None:
        self._new.clear()
        self.ready.emit()

    # What came

    def _take(self, what) -> None:
        hero, self._asked = self._asked, None
        today = self._now().date()
        if isinstance(what, Refused):
            log.warning("The hero pages were refused: %s", what)
            self._rest(timedelta(days=1))
        elif isinstance(what, Missing | PageError) or not isinstance(what, FetchError) and (
                hero and not self._fits(hero, what)):
            log.warning("The page of %s could not be used: %s", hero or "all heroes",
                        what if isinstance(what, Exception) else "it is about somebody else")
            self._broken += 1
            if hero:
                self._keep(missing=self._part("missing") | {hero: today.isoformat()})
            if not hero or self._broken >= MOST_BROKEN:
                self._broken = 0
                self._rest(timedelta(days=1))
        elif isinstance(what, FetchError):
            log.info("A hero page could not be fetched: %s", what)
            self._rest(LATER)
        elif hero:
            self._broken = 0
            try:
                self._store.save(hero, what, today)
            except OSError:
                log.warning("A hero page could not be saved", exc_info=True)
                return self._rest(LATER)
            self._read[hero] = today
            self._keep(read={one: day.isoformat() for one, day in self._read.items()})
            self._new.add(hero)
        else:
            if not what:
                log.warning("The site lists no hero pages any more")
                return self._rest(timedelta(days=1))
            self._keep(addresses=what, listed=today.isoformat())
        self.changed.emit()

    def _fits(self, hero: str, page) -> bool:
        name = next((one.name for one in self._catalog().heroes if one.id == hero), "")
        return key(page.name) == key(name)

    # Remembering

    def _part(self, name: str) -> dict:
        found = self._state.get(name)
        return found if isinstance(found, dict) else {}

    def _day(self, name: str, hero: str | None = None) -> date | None:
        try:
            return date.fromisoformat(self._part(name)[hero] if hero else self._state[name])
        except (KeyError, TypeError, ValueError):
            return None

    def _keep(self, **what: Mapping | str) -> None:
        self._state |= what
        try:
            self._store.note(self._state)
        except OSError:
            log.warning("The state of the hero pages could not be saved", exc_info=True)

    def _rest(self, how_long: timedelta) -> None:
        self._keep(rests=(self._now() + how_long).isoformat(timespec="seconds"),
                   refused=how_long > LATER)

    def _resting(self) -> bool:
        try:
            until = datetime.fromisoformat(self._state["rests"])
            left = until - self._now()
            return timedelta(0) < left <= timedelta(days=1)  # else the clock was changed
        except (KeyError, TypeError, ValueError):
            return False


__all__ = ["SkillTexts", "has_form"]
