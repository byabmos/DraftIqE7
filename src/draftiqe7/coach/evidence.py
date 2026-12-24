"""Where reasons come from: the reviewed library and the counted matches, kept apart.

The weights are chosen settings, listed in docs/coach.md. They are small whole numbers so
that the player can follow how a place came about.
"""

from collections.abc import Iterable, Mapping
from dataclasses import replace
from functools import cached_property

from draftiqe7.coach.model import Basis, Reason
from draftiqe7.draft.unlisted import name_without_data
from draftiqe7.knowledge.book import Item, KnowledgeBook
from draftiqe7.knowledge.entries import Confidence
from draftiqe7.stats.book import (
    Figure,
    HeroStats,
    Measure,
    PairStats,
    Scope,
    StatsBook,
    group_name,
)

WEIGHT = {Confidence.HIGH: 3, Confidence.MEDIUM: 2, Confidence.LOW: 1}
MIN_BATTLES = 100  # fewer matches support nothing
# Hundreds of pairs are looked at together, so a gap has to be half as large again as the
# usual 95% range before it counts: then about 3 in 1,000 arise by chance alone.
CLEARER = 1.5
MOST_OBSERVED = 2  # points all observations about a hero can add or take away
OFTEN = 0.10  # share of matches from which a hero is called often met


def listed(names: Iterable[str]) -> str:
    names = list(names)
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1]))) if names else ""


def weight(item: Item) -> int:
    """An entry whose skill texts changed since the review counts least."""
    return 1 if item.check_again else WEIGHT[item.confidence]


class Library:
    """The usable entries, sorted by hero, so that a draft never searches all of them."""

    def __init__(self, book: KnowledgeBook) -> None:
        self.book = book
        self.does: dict[str, list[Item]] = {}  # by each hero who takes part
        self.against: dict[str, list[Item]] = {}  # by each hero it holds against
        self.waiting: dict[str, list[Item]] = {}  # not reviewed; never counted
        self.size = 0
        for item in book.items:
            entry = item.entry
            if item.usable:
                self.size += 1
                for hero in entry.heroes:
                    self.does.setdefault(hero, []).append(item)
                for hero in entry.against:
                    self.against.setdefault(hero, []).append(item)
            elif item.waits:
                for hero in entry.heroes:
                    self.waiting.setdefault(hero, []).append(item)
        for items in (*self.does.values(), *self.against.values()):
            items.sort(key=lambda item: (item.check_again, -weight(item), item.id))

    @cached_property
    def heroes(self) -> frozenset[str]:
        return frozenset((*self.does, *self.against))


def reviewed(item: Item, text: str, points: int, heroes: Iterable[str]) -> Reason:
    entry = item.entry
    return Reason(
        Basis.REVIEWED, text, points, tuple(heroes), entry.why, entry.limits, item.confidence,
        day=item.reviewed_on, source=f"{item.trust.value.capitalize()}, {entry.season}",
        check_again=item.check_again)


class Observations:
    """Counted matches of one group. Without a usable group it says nothing at all."""

    def __init__(self, stats: StatsBook | None, group: str | None, names: Mapping[str, str]
                 ) -> None:
        self._names = names
        self.group = group
        self.scope = Scope(group) if group else None
        self.origin = stats.origin(self.scope) if stats and self.scope else None
        self.fresh = stats.freshness(self.scope) if stats and self.scope else None
        self._stats = stats if self.origin and self.fresh.usable else None
        self._partners: dict[str, tuple[PairStats, ...]] = {}

    @property
    def usable(self) -> bool:
        return self._stats is not None

    @property
    def pairings(self) -> bool:
        """Whether this source counts matches, without which there are no pairings."""
        return self.usable and self.origin.battles is not None

    @property
    def players(self) -> str:
        return group_name(self.group) if self.group else ""

    def hero(self, hero: str) -> HeroStats | None:
        return self._stats.hero(hero, self.scope) if self._stats else None

    def pre_bans(self) -> tuple[tuple[str, Figure], ...]:
        """The most pre-banned first. Empty where the source does not publish it."""
        found = self._stats.top_prebans(self.scope, 20) if self._stats else None
        return tuple((share.hero, share.figure) for share in found or ())

    def popular(self, most: int) -> tuple[str, ...]:
        found = self._stats.ranking(Measure.PICK, self.scope) if self._stats else None
        return tuple(share.hero for share in (found or ())[:most])

    def popularity(self, hero: str) -> float:
        """Only to decide between equals, never as a reason, and only from counted matches."""
        found = self.hero(hero)
        return found.pick.value if found and found.pick.sample else 0.0

    @staticmethod
    def clear(pair: PairStats | None) -> bool:
        if pair is None or pair.win.sample < MIN_BATTLES:
            return False
        low, high = pair.win.interval
        return abs(pair.gap) > CLEARER * (high - low) / 2

    def matchup(self, hero: str, enemy: str) -> PairStats | None:
        """Only if chance does not explain it."""
        found = self._stats.matchup(hero, enemy, self.scope) if self.pairings else None
        return found if self.clear(found) else None

    def pair(self, hero: str, other: str) -> PairStats | None:
        found = self._stats.pair(hero, other, self.scope) if self.pairings else None
        return found if self.clear(found) else None

    def has_matchup(self, hero: str, enemy: str) -> bool:
        return self.pairings and self._stats.matchup(hero, enemy, self.scope) is not None

    def partners(self, hero: str) -> tuple[PairStats, ...]:
        """Partners with whom the team clearly did better than expected."""
        if not self.pairings:
            return ()
        if hero not in self._partners:
            self._partners[hero] = tuple(
                pair for pair in self._stats.partners(hero, self.scope)
                if pair.gap > 0 and self.clear(pair))
        return self._partners[hero]

    def matchups(self, hero: str) -> tuple[PairStats, ...]:
        """All published ones, clear or not."""
        return self._stats.matchups(hero, self.scope) if self.pairings else ()

    def reason(self, pair: PairStats, text: str, points: int = 0) -> Reason:
        more = "more" if pair.gap > 0 else "less"
        return Reason(
            Basis.OBSERVED,
            f"{text} won {pair.win.value:.0%} of {pair.win.sample:,} matches, "
            f"{abs(pair.gap) * 100:.1f} points {more} than both heroes' own results let expect.",
            points, (pair.other,), sample=pair.win.sample, day=pair.win.date,
            source=self.players)

    def record(self, hero: str) -> Reason | None:
        """Its results in the group beside the group's own average, which is not 50% in
        every league. They say who plays the hero as much as what it can do, so they count
        nothing."""
        found = self.hero(hero)
        average = self._stats.average(self.scope) if found and found.win else None
        if average is None:
            return None
        of = (f"of {found.win.sample:,} matches" if found.evidence
              else "of its matches (number of battles unknown)")
        return Reason(
            Basis.OBSERVED, f"Overall it won {found.win.value:.0%} {of} among "
            f"{self.players.lower()}. The average hero there wins {average.value:.0%}.",
            sample=found.win.sample, day=found.win.date, source=self.players)

    def named(self, hero: str, picks: Iterable[str]) -> Reason | None:
        """Partners a league's page names without any figure. Worth knowing, counts nothing."""
        found = self.hero(hero)
        both = [other for other in found.good_with if other in set(picks)] if found else []
        if not both:
            return None
        return Reason(
            Basis.OBSERVED, f"{self.origin.source_name} names {self.name(both[0])} among its usual "
            "partners, without any figure.", 0, tuple(both), day=self.origin.until,
            source=self.players)

    def name(self, hero: str) -> str:
        return self._names.get(hero) or name_without_data(hero)


def capped(pairs: list[Reason]) -> list[Reason]:
    """Observations for or against a hero, of which only the best supported ones count.

    They overlap: a strong partner is in many pairs. Adding all up would count it twice.
    """
    pairs = sorted(pairs, key=lambda reason: -(reason.sample or 0))
    return pairs[:MOST_OBSERVED] + [replace(r, points=0) for r in pairs[MOST_OBSERVED:]]
