"""The RTA statistics as an update channel. They are not part of the 14-day trial."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from draftiqe7.ingest import rta
from draftiqe7.models.hero import CatalogError
from draftiqe7.stats import LEAGUES, TOP, Scope, StatsStore, group_name
from draftiqe7.stats.book import StatsBook
from draftiqe7.updates.channel import FAULT, UNREACHABLE, Changes, Found, Release, Task, UpdateError


class StatsChannel:
    id, name = "statistics", "RTA statistics"
    automatic = daily = True

    def __init__(self, directory: Path, hero_ids: Callable[[], frozenset[str]], book: StatsBook,
                 today: Callable[[], date] = date.today) -> None:
        """book is the one the screens use; hero_ids gives those of the hero data in use."""
        self._store, self._cache = StatsStore(directory), directory / "statistics" / "cache"
        self._hero_ids, self._book, self._today = hero_ids, book, today

    def release(self) -> Release | None:
        origins = [o for group in (TOP, *LEAGUES) if (o := self._book.origin(Scope(group)))]
        if not origins:
            return None
        newest = max(origins, key=lambda origin: origin.until)
        return Release(newest.until.isoformat(), newest.until,
                       ", ".join(dict.fromkeys(origin.source_name for origin in origins)),
                       ", ".join(group_name(origin.group) for origin in origins))

    def needs_consent(self) -> bool:
        return False  # about 2 MB, and only once hero data is there

    def find(self, task: Task, held: str | None) -> Found:
        task.say("Reading the statistics")
        update = rta.StatsUpdate(self._store, self._hero_ids(), pause=task.sleep)
        fetcher = task.fetcher(self._cache, download=rta.download)
        try:
            outcome = update.check(fetcher, self._today())
        finally:
            fetcher.discard()  # the checked snapshots are what is kept
        task.check()
        if outcome.problems and not outcome.snapshots and not outcome.unchanged:
            raise UpdateError(outcome.text, UNREACHABLE)  # nobody answered with anything usable
        try:
            # Files only. The screens keep their figures until activate() reads them anew.
            update.install(outcome)
        except CatalogError as error:
            raise UpdateError(str(error), FAULT) from error
        return Found(bool(outcome.snapshots), outcome.version or "", outcome.version or "",
                     Changes(changed=tuple(group_name(s.group) for s in outcome.snapshots)),
                     {group_name(g): why for g, why in outcome.problems.items()},
                     # That nothing is newer is the normal case and needs no notice.
                     note=outcome.text if outcome.problems and not outcome.snapshots else "")

    def activate(self) -> None:
        self._book.reload()

    def drop(self) -> None:
        """Nothing waits: the files are a history, and the next start uses the newest."""

    def earlier(self) -> str | None:
        return None  # a damaged or missing file already gives way to the one before it

    def find_earlier(self, task: Task) -> Found:
        raise UpdateError("Statistics have no earlier version to go back to")

    def tidy(self, task: Task) -> None:
        """The store tidies itself while saving."""
