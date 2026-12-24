"""Collecting new statistics. No screen, no user database; safe to run in the background.

How it fits an update channel (M6): run check() in the worker with the channel's fetcher,
which must have been made with download=ingest.rta.download, then install() what it
returns, then have the UI thread call StatsBook.reload().
"""

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from draftiqe7.ingest import rta
from draftiqe7.ingest.fetch import Fetcher, FetchError, Missing
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError
from draftiqe7.models.rta_stats import LEAGUES, TOP, StatsSnapshot
from draftiqe7.stats.store import StatsStore

MOST_LOST = 0.5  # a season's list that shrinks by more than this is a fault, not news

log = logging.getLogger(LOGGER_NAME)


@dataclass(frozen=True)
class Outcome:
    snapshots: tuple[StatsSnapshot, ...] = ()  # new ones, checked but not yet stored
    unchanged: tuple[str, ...] = ()  # groups whose newest figures are already here
    problems: dict[str, str] = field(default_factory=dict)  # group and the plain reason

    @property
    def ok(self) -> bool:
        """Everything that was asked for is here or was already here."""
        return not self.problems

    @property
    def version(self) -> str | None:
        """The newest day covered by what is new."""
        return max((s.until.isoformat() for s in self.snapshots), default=None)

    @property
    def text(self) -> str:
        said = []
        if self.snapshots:
            said.append(f"New statistics for {_names(s.group for s in self.snapshots)}")
        if self.unchanged:
            said.append(f"No newer figures for {_names(self.unchanged)}")
        # One reason often holds for several leagues, such as no connection.
        reasons: dict[str, list[str]] = {}
        for group, reason in self.problems.items():
            reasons.setdefault(reason, []).append(group)
        said += [f"Not updated: {_names(groups)} ({reason})" for reason, groups in reasons.items()]
        return ". ".join(said) + "." if said else "Nothing was asked for."


def group_name(group: str) -> str:
    return "Top players" if group == TOP else group.capitalize()


def _names(groups: Iterable[str]) -> str:
    return ", ".join(map(group_name, groups))


def _plain(error: FetchError) -> str:
    """For the player. The address and the server's answer go to the log only."""
    log.warning("Statistics could not be fetched: %s", error)
    return ("the source refused or no longer has these figures" if isinstance(error, Missing)
            else "the source could not be reached or read")


class StatsUpdate:
    def __init__(self, store: StatsStore, hero_ids: frozenset[str],
                 groups: Iterable[str] = (TOP, *LEAGUES),
                 pause: Callable[[float], None] = time.sleep) -> None:
        """pause may raise to cancel; it runs between the requests to Smilegate."""
        self._store = store
        self._hero_ids = hero_ids
        self._groups = tuple(groups)
        self._pause = pause

    def check(self, fetch: Fetcher, today: date) -> Outcome:
        """Ask the sources. Writes nothing. One source failing does not stop the other."""
        if not self._hero_ids:
            return Outcome(problems=dict.fromkeys(self._groups, "hero data is needed first"))
        new, unchanged, problems = [], [], {}

        def take(group: str, read: Callable[[], StatsSnapshot]) -> bool:
            """Whether the server answered."""
            try:
                snapshot = read()
                if self._is_new(snapshot, today):
                    new.append(snapshot)
                else:
                    unchanged.append(group)
            except CatalogError as error:
                problems[group] = str(error)
            except FetchError as error:
                problems[group] = _plain(error)
                return False
            return True

        if TOP in self._groups:
            take(TOP, lambda: rta.e7meta_stats(fetch, self._hero_ids))
        leagues = [group for group in self._groups if group != TOP]
        if leagues:
            try:
                season = rta.official_season(fetch)
            except (FetchError, CatalogError) as error:
                reason = _plain(error) if isinstance(error, FetchError) else str(error)
                problems |= dict.fromkeys(leagues, reason)
                leagues = []
        while leagues:
            self._pause(rta.PAUSE)
            league = leagues.pop(0)
            if not take(league, lambda: rta.league_stats(fetch, season, league, self._hero_ids)):
                # A server that refuses or fails is not asked again for the others.
                problems |= dict.fromkeys(leagues, problems[league])
                break
        return Outcome(tuple(new), tuple(unchanged), problems)

    def _is_new(self, snapshot: StatsSnapshot, today: date) -> bool:
        if snapshot.until > today + timedelta(days=1):  # one day for time zones
            raise CatalogError("The figures are dated in the future")
        last = self._store.newest(snapshot.group, snapshot.season_code)
        if last is None:
            return True
        if snapshot.until <= last.until:
            return False
        if len(snapshot.heroes) < len(last.heroes) * MOST_LOST:
            raise CatalogError(f"only {len(snapshot.heroes)} heroes instead of "
                               f"{len(last.heroes)}; the earlier figures are kept")
        if last.counted and snapshot.battles < last.battles:
            raise CatalogError("fewer matches than before; the earlier figures are kept")
        return True

    def install(self, outcome: Outcome) -> None:
        """Store what check() found. Raises CatalogError; earlier figures stay."""
        self._store.save(outcome.snapshots)
