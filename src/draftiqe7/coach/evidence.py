"""Where reasons come from: the reviewed library and the counted matches, kept apart.

The weights are chosen settings, listed in docs/coach.md. They are small whole numbers so
that the player can follow how a place came about.
"""

import math
import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from functools import cached_property

from draftiqe7.coach.model import Basis, Reason
from draftiqe7.draft.rules import Trust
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

WEIGHT = {Confidence.HIGH: 6, Confidence.MEDIUM: 4, Confidence.LOW: 1}
MIN_BATTLES = 100  # fewer matches support nothing
# Hundreds of pairs are looked at together, so a gap has to be half as large again as the
# usual 95% range before it counts: then about 3 in 1,000 arise by chance alone.
CLEARER = 1.5
# What a clear result counts, by the part of its gap (in points of win rate) that lies
# beyond the 95% range. Smaller ones are shown and count nothing, however many matches.
STEPS = ((6.0, 6), (3.0, 4), (1.0, 2))
STRONG = 0.53  # won so often, a hero is called strong against another one
MANY_BATTLES = 500  # with fewer a result counts at most the middle step
# A hero's own results: one point for so much win rate beyond chance, and how many at most.
OWN_STEP, MOST_OWN = 1.5, 4
MOST_OBSERVED = 8  # points all observations can add, and take away
FIELD = 20  # how many of the most picked heroes count as those one is likely to meet
WIDEST = 60  # letters of a headline
TOO_OFTEN = "loses too often"  # what is said of a hero of my style who mostly loses
UNDER_HALF = "wins under half"  # and of one who loses just a little more than it wins
OFTEN = 0.10  # share of matches from which a habit is worth telling
# Sentences of an entry which say that the effect does not spare one's own side.
_OWN_SIDE = re.compile(
    r"\b(?:own (?:team|allies|side)|both (?:teams|sides)|your (?:team|allies)|"
    r"allies (?:too|as well)|every other hero|neither (?:team|side))\b", re.IGNORECASE)
_SPARES = re.compile(r"\b(?:without|only (?:for|the) (?:the )?enem|spares?)\b", re.IGNORECASE)


def listed(names: Iterable[str]) -> str:
    names = list(names)
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1]))) if names else ""


def fitted(*texts: str) -> str:
    """The first of these headlines that is short enough, or else the last."""
    return next((text for text in texts if len(text) <= WIDEST), texts[-1])


# Shorter words for the praise of a card, where a warning needs the room. {} is the first hero it
# names: whom it is good against, or beside whom, is what the player wants to know.
_SHORTER = (
    (re.compile(r"^Skill (\d) gets past the sharing of "), ("Skill {n} gets past their sharing",)),
    (re.compile(r"^Strong against "), ("Strong against {}", "Answers {}")),
    (re.compile(r"^Stands up to "), ("Answers {}",)),
    (re.compile(r"^Holds against "), ("Holds against {}", "Holds {}")),
    (re.compile(r"^(?:Works well with|Stronger beside|Holds its own beside) (?:your )?"),
     ("Good with {}",)),
    (re.compile(r"^Makes (?:your )?"), ("Helps {}",)),
    (re.compile(r"^Stops "), ("Stops {}",)))


def warned(praise: str, *warnings: str, names: Iterable[str] = (), job: str = "") -> str:
    """A headline that says what is good and whom to fear. If both do not fit, the praise gets
    shorter, never the warning, and still names a hero or a job. `warnings`: the same one, the
    longest first. `names`: the heroes the praise may speak of. `job`: what the hero does."""
    praises = [praise]
    for begins, shorter in _SHORTER:
        if found := begins.match(praise):
            rest = praise[found.end():]
            name = max((one for one in names if rest.startswith(one)), key=len, default="")
            praises += [said.format(name, n=found[1] if found.groups() else "")
                        for said in shorter if name or "{}" not in said]
    praises += [f"Your {job}"] if job else []
    return fitted(*(f"{good}, but {bad}" for good in praises for bad in warnings),
                  warnings[-1][:1].upper() + warnings[-1][1:])


def weight(item: Item) -> int:
    """An entry on uncertain ground, or whose texts changed since the review, counts least."""
    if item.check_again or item.trust is Trust.UNCERTAIN:
        return WEIGHT[Confidence.LOW]
    return WEIGHT[item.confidence]


def beyond_chance(pair: PairStats) -> float:
    """The part of the gap that is left at the cautious end of the 95% range, in points."""
    low, high = pair.win.interval
    left = max(0.0, abs(pair.gap) - (high - low) / 2) * 100
    return left if pair.gap > 0 else -left


def steps(effect: float) -> int:
    points = next((points for least, points in STEPS if abs(effect) >= least), 0)
    return points if effect > 0 else -points


def hits_own_side(item: Item) -> bool:
    """Whether the entry itself says that the effect holds for both teams."""
    text = " ".join((item.entry.why, *item.entry.limits))
    return any(_OWN_SIDE.search(part) and not _SPARES.search(part)
               for part in re.split(r"(?<=[.;,])\s", text))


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


def reviewed(item: Item, text: str, points: int, heroes: Iterable[str],
             subject: str = "", brief: str = "", plain: str = "") -> Reason:
    entry = item.entry
    return Reason(
        Basis.REVIEWED, text, points, tuple(heroes), entry.why, entry.limits, item.confidence,
        day=item.reviewed_on, source=f"{item.trust.value.capitalize()}, {entry.season}",
        check_again=item.check_again, subject=subject, brief=brief, plain=plain,
        cites=" ".join(f"{source.name} {source.url}" for source in entry.sources).casefold())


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
        self._feared: dict[str, tuple[PairStats, ...]] = {}
        self._records: dict[str, Reason | None] = {}
        self._met: dict[tuple[str, str], PairStats | None] = {}
        self._field: dict[str, tuple[tuple[PairStats, float], ...]] = {}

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

    def matchup(self, hero: str, enemy: str, clear: bool = True) -> PairStats | None:
        """Only if chance does not explain it, unless all well counted ones are asked for."""
        key = hero, enemy
        if key not in self._met:  # every hero is held against every enemy, at every step
            found = self._stats.matchup(hero, enemy, self.scope) if self.pairings else None
            self._met[key] = found if found and found.win.sample >= MIN_BATTLES else None
        found = self._met[key]
        return found if not clear or self.clear(found) else None

    def any_matchup(self, hero: str, enemy: str) -> PairStats | None:
        """Also with a handful of matches, for whoever weighs them by their number."""
        return self._stats.matchup(hero, enemy, self.scope) if self.pairings else None

    def any_pair(self, hero: str, other: str) -> PairStats | None:
        return self._stats.pair(hero, other, self.scope) if self.pairings else None

    def field(self, hero: str) -> tuple[tuple[PairStats, float], ...]:
        """How it did against the heroes one is likely to meet, and what of it is clear."""
        if hero not in self._field:
            pairs = [pair for enemy in self.popular(FIELD) if enemy != hero
                     and (pair := self.matchup(hero, enemy, clear=False))]
            self._field[hero] = tuple(
                (pair, self.effect(pair) if self.clear(pair) else 0.0) for pair in pairs)
        return self._field[hero]

    def pair(self, hero: str, other: str, clear: bool = True) -> PairStats | None:
        """The same for two of one team."""
        found = self._stats.pair(hero, other, self.scope) if self.pairings else None
        if not clear:
            return found if found and found.win.sample >= MIN_BATTLES else None
        return found if self.clear(found) else None

    def went(self, pair: PairStats | None) -> float | None:
        """How the matches of two clearly went, above or below 0; None if they say nothing."""
        return self.weighty(pair) if self.clear(pair) else None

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

    def with_others(self, hero: str) -> tuple[PairStats, ...]:
        """The same for all partners, however it went beside them."""
        return self._stats.partners(hero, self.scope) if self.pairings else ()

    def matchups(self, hero: str) -> tuple[PairStats, ...]:
        """All published ones, clear or not."""
        return self._stats.matchups(hero, self.scope) if self.pairings else ()

    @cached_property
    def average(self) -> float | None:
        """What the average hero of the group wins. It is not 50% in every league."""
        found = self._stats.average(self.scope) if self._stats else None
        return found.value if found else None

    def effect(self, pair: PairStats) -> float:
        """What a clear result says about a pick, in points beyond chance.

        Better than expected but still lost more often than not is no reason to pick a hero,
        and worse than expected but still mostly won is none to avoid one.
        """
        size = beyond_chance(pair)
        lost = self.average is not None and pair.win.value < self.average
        return 0.0 if (size > 0) == lost else size

    def weighty(self, pair: PairStats) -> float:
        """The same for the sum of a suggestion. A pair that falls short of what both win falls
        short, also if it still wins: the hero's own results count beside it (`record`)."""
        size = beyond_chance(pair)
        lost = self.average is not None and pair.win.value < self.average
        return 0.0 if size > 0 and lost else size

    def points(self, pair: PairStats) -> int:
        """What it counts: worse than expected but still mostly won only half, and what rests on
        a few hundred matches never the highest step."""
        size = steps(self.weighty(pair))
        if size < 0 and not self.effect(pair):
            return -(-size // 2)
        most = STEPS[1][1] if pair.win.sample < MANY_BATTLES else STEPS[0][1]
        return max(-most, min(most, size))

    def strong(self, hero: str, enemy: str) -> bool | None:
        """Whether it wins clearly more often than not against this enemy. None: not counted."""
        found = self.matchup(hero, enemy, clear=False)
        return found.win.value >= STRONG if found else None

    def beaten(self, hero: str, enemy: str) -> bool:
        """Whether this hero clearly loses to that one: the limit for whoever is called weak to
        somebody, and for whoever is not the first suggestion against him."""
        pair = self.matchup(hero, enemy)
        return pair is not None and pair.gap < 0 and pair.win.value <= 1 - STRONG

    def loses(self, hero: str, enemy: str) -> PairStats | None:
        """The counted matchup, if even the good end of its range is below the average."""
        found = self.matchup(hero, enemy, clear=False)
        return found if (found and self.average is not None
                         and found.win.interval[1] < self.average) else None

    def opened(self, hero: str) -> float:
        """In what part of the matches where nobody pre-bans it this hero is picked, by either
        side: how surely it comes if it stays open."""
        found = self.hero(hero)
        if found is None or not found.pick.sample:
            return 0.0
        return min(1.0, found.pick.value / max(0.05, 1 - (
            found.preban.value if found.preban else 0.0)))

    def also_banned(self, hero: str) -> float:
        """How probably the other side pre-bans this hero too, if both sides ban alike: a hero
        pre-banned in 86 of 100 matches is so by each side in about 63."""
        found = self.hero(hero)
        share = found.preban.value if found and found.preban else 0.0
        return 1 - math.sqrt(1 - min(1.0, share))

    def beaten_by(self, hero: str) -> tuple[PairStats, ...]:
        """Of the heroes one is likely to meet, those it clearly loses to."""
        return tuple(pair for pair, _ in self.field(hero)
                     if pair.gap < 0 and self.clear(pair) and pair.win.value <= 1 - STRONG)

    def feared(self, hero: str) -> tuple[PairStats, ...]:
        """Of the heroes one is likely to meet, those it loses to by the largest step."""
        if hero not in self._feared:
            self._feared[hero] = tuple(
                pair for pair, effect in self.field(hero) if effect <= -STEPS[0][0])
        return self._feared[hero]

    def reason(self, pair: PairStats, text: str) -> Reason:
        """A clear result with what it counts."""
        effect = self.weighty(pair)
        more = "more" if pair.gap > 0 else "less"
        return Reason(
            Basis.OBSERVED,
            f"{text} won {pair.win.value:.0%} of {pair.win.sample:,} matches, "
            f"{abs(pair.gap) * 100:.1f} points {more} than both heroes' own results let expect.",
            self.points(pair), (pair.other,), sample=pair.win.sample, day=pair.win.date,
            source=self.players, effect=effect,
            brief=f"{text.removesuffix(' it').removesuffix(' the team')}: {pair.win.value:.0%} won "
            f"({pair.gap * 100:+.1f})")

    def record(self, hero: str) -> Reason | None:
        """Its results in the group beside the group's own average, which is not 50% in
        every league.

        A result between two heroes is counted beside what both win anyway, so what the hero
        itself wins has to count too: else a weak hero who loses less than usual comes before a
        strong one. They also say who plays the hero, so there is a limit, and they count only
        if the matches behind them were counted.
        """
        if hero not in self._records:
            self._records[hero] = self._record(hero)
        return self._records[hero]

    def _record(self, hero: str) -> Reason | None:
        found = self.hero(hero)
        average = self.average if found and found.win else None
        if average is None:
            return None
        of = (f"of {found.win.sample:,} matches" if found.evidence
              else "of its matches (number of battles unknown)")
        effect = 0.0
        if found.evidence:
            low, high = found.win.interval
            gap = found.win.value - average
            left = max(0.0, abs(gap) - (high - low) / 2) * 100
            effect = left if gap > 0 else -left
        return Reason(
            Basis.OBSERVED, f"Overall it won {found.win.value:.0%} {of} among "
            f"{self.players.lower()}. The average hero there wins {average:.0%}.",
            max(-MOST_OWN, min(MOST_OWN, round(effect / OWN_STEP))), effect=effect, overall=True,
            brief=f"Overall {found.win.value:.0%} won", plain="Wins often in general",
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


def capped(found: Iterable[Reason]) -> list[Reason]:
    """Observations for or against a hero, the largest effect first, up to the limit.

    They overlap: a strong partner is in many pairs. Adding all up would count it twice.
    """
    left, result = MOST_OBSERVED, []
    for reason in sorted(found, key=lambda reason: -abs(reason.effect)):
        points = min(abs(reason.points), left)
        left -= points
        result.append(replace(reason, points=points if reason.points > 0 else -points))
    return result


def tempered(item: Item, seen: "Observations", enemy: str) -> tuple[int, str]:
    """What a counter counts against one enemy, and what the counted matches add to it.

    A mechanism can work and still not win the match. If one hero alone does it and clearly
    loses to that enemy all the same, the entry counts as little as an uncertain one.
    """
    if len(item.entry.heroes) > 1 or not (lost := seen.loses(item.entry.heroes[0], enemy)):
        return weight(item), ""
    return WEIGHT[Confidence.LOW], (
        f" Yet it won only {lost.win.value:.0%} of {lost.win.sample:,} counted matches against "
        f"{seen.name(enemy)}.")


def split(found: Iterable[Reason]) -> tuple[list[Reason], list[Reason]]:
    """What speaks for the hero and what speaks against it, each within the limit."""
    found = list(found)
    return (capped(r for r in found if r.effect > 0), capped(r for r in found if r.effect < 0))


def once(reasons: list[Reason], seen: "Observations") -> list[Reason]:
    """The same matches are not counted twice.

    Where an entry rests on the statistics in use and they say the same about the same heroes,
    the larger of the two counts in full and the other half.
    """
    result = list(reasons)
    for place, entry in enumerate(result):
        if not entry.points or not seen.usable or seen.origin.source not in entry.cites:
            continue
        also = [n for n, r in enumerate(result) if r.effect and r.points * entry.points > 0
                and r.heroes and set(r.heroes) <= set(entry.heroes)]
        if abs(sum(result[n].points for n in also)) >= abs(entry.points):
            result[place] = replace(entry, points=_half(entry.points))
        else:
            for n in also:
                result[n] = replace(result[n], points=_half(result[n].points))
    return result


def _half(points: int) -> int:
    return points // 2 if points > 0 else -(-points // 2)
