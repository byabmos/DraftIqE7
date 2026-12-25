"""How heroes are usually built, as an update channel. It is not part of the 14-day trial.

The publisher answers for one hero at a time, so each day's check asks about a few only.
"""

from collections.abc import Callable, Mapping
from datetime import date
from pathlib import Path

from draftiqe7.ingest import rta
from draftiqe7.ingest.builds import A_DAY, Read, in_turn, read_builds
from draftiqe7.ingest.fetch import FetchError
from draftiqe7.models.hero import CatalogError, HeroCatalog
from draftiqe7.stats import TOP, Measure, Scope, StatsStore, group_name
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.builds import BuildStore, HeroBuild
from draftiqe7.updates.channel import FAULT, UNREACHABLE, Changes, Found, Release, Task, UpdateError


def base_speeds(catalog: HeroCatalog) -> dict[str, float]:
    return {hero.id: dict(hero.stats or ()).get("Speed") or 0.0 for hero in catalog.heroes}


class BuildsChannel:
    id, name = "builds", "Usual builds"
    automatic = daily = True

    def __init__(self, directory: Path, base_speeds: Callable[[], Mapping[str, float]],
                 book: StatsBook, league: Callable[[], str | None],
                 today: Callable[[], date] = date.today) -> None:
        """base_speeds: of every hero of the data in use. league: the player's, or None. Both
        are also asked in the background, so they must not read the database."""
        self._store = BuildStore(StatsStore(directory).folder)
        self._cache = directory / "statistics" / "cache"
        self._speeds, self._book, self._league, self._today = base_speeds, book, league, today

    def release(self) -> Release | None:
        league = self._league()
        known = [build for build in self._book.builds.all(league).values()
                 if build.day] if league else []
        if not known:
            return None
        newest = max(build.day for build in known)
        return Release(newest.isoformat(), newest, "Smilegate",
                       f"{group_name(league)}: {len(known)} heroes")

    def needs_consent(self) -> bool:
        """Nothing to ask for without a league and heroes. They come from the player."""
        return self._league() is None or not self._speeds()

    def find(self, task: Task, held: str | None) -> Found:
        league, speeds, today = self._league(), self._speeds(), self._today()
        if not speeds:
            return Found(False, note="Hero data is needed first")
        if league is None:
            return Found(False, note="Choose your league first, then its usual builds are "
                                     "collected")
        known = self._store.read(league)
        left = A_DAY - self._store.asked_on(today)
        wanted = in_turn(self._popular(league), speeds, known, today)[:max(0, left)]
        if not wanted:
            return Found(False, note="" if left > 0 else f"{A_DAY} heroes were asked about today. "
                                                         "The next ones follow tomorrow")
        done = 0

        def pause(seconds: float) -> None:
            nonlocal done
            task.say(f"Reading how {group_name(league)} builds its heroes", done, len(wanted))
            task.sleep(seconds)
            done += 1

        fetcher = task.fetcher(self._cache, download=rta.download)
        try:
            read = read_builds(fetcher, league, wanted, known, today, speeds, pause,
                               keep=lambda read: self._keep(league, known, read))
        except (FetchError, CatalogError) as error:
            raise UpdateError("The publisher's list of seasons could not be read",
                              UNREACHABLE) from error
        finally:
            fetcher.discard()  # the checked builds are what is kept
        self._keep(league, known, read)
        if read.stopped and not read.new:
            raise UpdateError(f"No builds were read: {read.stopped}", UNREACHABLE)
        many = len(read.broken)
        return Found(
            bool(read.new), today.isoformat(), today.isoformat(),
            Changes(changed=(f"{group_name(league)}: {len(read.new)} heroes",)),
            {"Usual builds": read.stopped} if read.stopped else {},
            note=f"{many} answer{'s were' if many > 1 else ' was'} not usable; what was known "
                 "stays" if many and not read.stopped else "")

    def _popular(self, league: str) -> list[str]:
        """The league's own order, or that of the top players until its figures are here."""
        for group in (league, TOP):
            if found := self._book.ranking(Measure.PICK, Scope(group)):
                return [entry.hero for entry in found]
        return []

    def _keep(self, league: str, known: Mapping[str, HeroBuild], read: Read) -> None:
        """Files only. The screens keep their figures until activate() reads them anew."""
        if not read.builds:
            return
        try:
            self._store.save(league, {**known, **read.builds})
        except CatalogError as error:
            raise UpdateError(str(error), FAULT) from error

    def activate(self) -> None:
        self._book.builds.reload()

    def drop(self) -> None:
        """Nothing waits: the next start reads what was stored."""

    def earlier(self) -> str | None:
        return None  # a damaged file already gives way to the one before it

    def find_earlier(self, task: Task) -> Found:
        raise UpdateError("The usual builds have no earlier version to go back to")

    def tidy(self, task: Task) -> None:
        """Nothing to tidy: one file for each league, and the one before it."""
