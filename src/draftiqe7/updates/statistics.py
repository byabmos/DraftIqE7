"""The RTA statistics as an update channel. They are not part of the 14-day trial."""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from draftiqe7.ingest import rta
from draftiqe7.models.hero import CatalogError
from draftiqe7.stats import LEAGUES, TOP, Scope, StatsStore, group_name
from draftiqe7.stats.book import StatsBook
from draftiqe7.updates.channel import FAULT, UNREACHABLE, Changes, Found, Release, Task, UpdateError

SAME_LOOKS = 3  # in a row with the same time from Smilegate: then once a day is enough
WITHIN_A_DAY = timedelta(hours=20)  # two times this close show a source that moves in the day
TRY_AGAIN = timedelta(days=7)  # after this long at once a day, the day is watched once more


class StatsChannel:
    id, name = "statistics", "RTA statistics"
    automatic = daily = True

    def __init__(self, directory: Path, hero_ids: Callable[[], frozenset[str]], book: StatsBook,
                 today: Callable[[], date] = date.today,
                 now: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        """book is the one the screens use; hero_ids gives those of the hero data in use."""
        self._store, self._cache = StatsStore(directory), directory / "statistics" / "cache"
        self._hero_ids, self._book, self._today = hero_ids, book, today
        self._now = now

    @property
    def again(self) -> bool:
        """Whether Smilegate is asked again during the day: only while its time moves."""
        looks = self._store.looks()
        same = looks.get("same")
        return bool(looks.get("stamp")) and type(same) is int and same < SAME_LOOKS

    def release(self) -> Release | None:
        origins = [o for group in (TOP, *LEAGUES) if (o := self._book.origin(Scope(group)))]
        if not origins:
            return None
        newest = max(origins, key=lambda origin: origin.until)
        return Release(newest.until.isoformat(), newest.until,
                       ", ".join(dict.fromkeys(origin.source_name for origin in origins)),
                       _content(origins))

    def needs_consent(self) -> bool:
        return False  # about 2 MB, and only once hero data is there

    def find(self, task: Task, held: str | None) -> Found:
        task.say("Reading the statistics")
        update = rta.StatsUpdate(self._store, self._hero_ids(), pause=task.sleep)
        fetcher = task.fetcher(self._cache, download=rta.download)
        try:
            outcome = update.check(fetcher, self._today(),
                                   self._probe() if task.extra else None)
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
        self._note(outcome)
        return Found(bool(outcome.snapshots), outcome.version or "", outcome.version or "",
                     Changes(changed=tuple(group_name(s.group) for s in outcome.snapshots)),
                     {group_name(g): why for g, why in outcome.problems.items()},
                     # That nothing is newer is the normal case and needs no notice.
                     note=outcome.text if outcome.problems and not outcome.snapshots else "")

    def _probe(self) -> str | None:
        """The league whose figures here are the latest, the highest of equals: it shows best
        whether they moved."""
        newest = [(snapshot.stamp, place, group) for place, group in enumerate(LEAGUES)
                  if (origin := self._book.origin(Scope(group)))
                  and (snapshot := self._store.newest(group, origin.season_code))
                  and snapshot.stamp]
        return max(newest)[2] if newest else None

    def _note(self, outcome: rta.Outcome) -> None:
        """When each group was asked, and whether Smilegate's time has moved."""
        now = self._now()
        looks = self._store.looks()
        groups = looks.get("groups")
        groups = dict(groups) if isinstance(groups, dict) else {}
        answered = [*(s.group for s in outcome.snapshots), *outcome.unchanged]
        groups |= dict.fromkeys(answered, now.isoformat(timespec="seconds"))
        looks["groups"] = groups
        if outcome.stamp is not None:
            try:
                last = datetime.fromisoformat(looks["stamp"])
                same = int(looks["same"])
                calm = datetime.fromisoformat(looks["calm"]) if same >= SAME_LOOKS else None
                waited = calm is not None and now - calm >= TRY_AGAIN
            except (KeyError, TypeError, ValueError):
                last, same, calm, waited = None, 0, None, False
            moved = any(s.group != TOP for s in outcome.snapshots)
            if waited or last is None:
                same = 0
            elif not moved:
                same = min(same + 1, SAME_LOOKS)
                if same == SAME_LOOKS and calm is None:
                    looks["calm"] = now.isoformat(timespec="seconds")
            elif calm is None or timedelta(0) < outcome.stamp - last < WITHIN_A_DAY:
                same = 0
            looks["same"] = same
            looks["stamp"] = max(outcome.stamp, last or outcome.stamp).isoformat()
        self._store.note_looks(looks)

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


def _content(origins) -> str:
    """The two sources apart, each with its own day: counted matches end on a day, the
    published figures have the time Smilegate gave them."""
    said = []
    counted = [o for o in origins if o.battles is not None]
    published = [o for o in origins if o.battles is None]
    for group_of, words in ((counted, "matches until"), (published, "published")):
        if not group_of:
            continue
        newest = max(group_of, key=lambda o: (o.until, o.stamp or datetime.min))
        when = newest.stamp.strftime("%Y-%m-%d %H:%M") if newest.stamp else f"{newest.until}"
        names = ", ".join(group_name(o.group) for o in group_of)
        said.append(f"{names}: {words} {when}")
    return "; ".join(said)
