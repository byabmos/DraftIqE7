"""Good builds for one hero out of a pile of gear.

Trying every combination is impossible: 100 pieces for each slot make a million million. Instead
each piece gets a price (what its stats are worth at a build that is already known). With prices,
the best build for every arrangement of sets is found directly. Different prices give different
builds, which are then judged exactly and improved piece by piece. Good, not proven the best.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from itertools import combinations, permutations
from operator import add, mul

from draftiqe7.account.model import Slot
from draftiqe7.gear.score import CODES, SETS_AT, Row, Scorer
from draftiqe7.gear.sets import SETS
from draftiqe7.gear.stats import VALUES, set_adds

SLOTS = tuple(Slot)
Build = tuple[int, ...]  # a place in the rows for each slot; EMPTY is a slot without a piece
Pool = Sequence[Sequence[int]]  # the places that may be used, for each slot
EMPTY = 0
_FOURS = tuple(name for name, bonus in SETS.items() if bonus.pieces == 4)
_TWOS = tuple(name for name, bonus in SETS.items() if bonus.pieces == 2)
_PAIRS = tuple(combinations(range(6), 2))
# Six slots as a pair and the four others, and as three pairs.
_SPLITS = tuple((pair, tuple(slot for slot in range(6) if slot not in pair)) for pair in _PAIRS)
_THREES = tuple(three for three in combinations(_PAIRS, 3)
                if len({slot for pair in three for slot in pair}) == 6)
_TWISTS = (0.4, 2.5)  # prices are also tried with one stat much cheaper or dearer
POLISHED = 6  # how many builds, each with other sets, are improved piece by piece
PAIRED = 1  # and then two pieces at a time
_PULLS = 7
CLOSE = 8  # pieces for each slot that are tried two at a time


class Builder:
    """Finds builds for one hero. `rows[EMPTY]` adds nothing."""

    def __init__(self, scorer: Scorer, rows: Sequence[Row], sets: Sequence[str | None]) -> None:
        self.scorer, self.rows, self.sets = scorer, rows, sets
        base = scorer.base
        self._adds = {name: set_adds([name] * bonus.pieces, base)
                      for name, bonus in SETS.items()}

    # Judging a whole build

    def total(self, build: Iterable[int]) -> Row:
        return self.scorer.add(self.rows[place] for place in build)

    def value(self, build: Iterable[int]) -> float:
        return self.scorer.value(self.total(build))

    def allowed(self, build: Iterable[int]) -> bool:
        return self.scorer.allowed(self.value(build))

    # Prices

    def _priced(self, slope: Sequence[float], pool: Pool, required: Sequence[str]
                ) -> list[tuple[float, Build]]:
        """The best build at these prices for every arrangement of sets worth looking at, with
        its price, dearest first."""
        rows, sets = self.rows, self.sets
        s0, s1, s2, s3, s4, s5, s6, s7 = slope
        best: list[dict[str | None, tuple[float, int]]] = []
        for places in pool:
            found: dict[str | None, tuple[float, int]] = {}
            top = (float("-inf"), EMPTY)
            for place in places:
                a, h, d, s, c, k, e, r, _ = rows[place]
                price = (a * s0 + h * s1 + d * s2 + s * s3 + c * s4 + k * s5 + e * s6 + r * s7)
                name = sets[place]
                if name not in found or price > found[name][0]:
                    found[name] = (price, place)
                if price > top[0]:
                    top = (price, place)
            found[""] = top  # any set
            best.append(found)
        worth = {"": 0.0}
        for name, (adds, damage) in self._adds.items():
            worth[name] = (sum(map(mul, slope, adds))
                           + self.scorer.hits * damage)
        twos = ["", *(name for name in _TWOS if worth[name] > 0 or name in required)]
        fours = [name for name in _FOURS if worth[name] > 0 or name in required]

        def group(slots: tuple[int, ...], names: Sequence[str]) -> tuple[float, str]:
            """The best set for these slots, with its price."""
            found = (float("-inf"), "")
            for name in names:
                price = worth[name]
                for slot in slots:
                    if name not in best[slot]:
                        break
                    price += best[slot][name][0]
                else:
                    if price > found[0]:
                        found = (price, name)
            return found

        four = next((name for name in required if SETS[name].pieces == 4), None)
        two = [name for name in required if SETS[name].pieces == 2]
        plans: list[tuple[float, dict[int, str]]] = []

        def plan(*groups: tuple[tuple[int, ...], Sequence[str]]) -> None:
            price, chosen = 0.0, {}
            for slots, names in groups:
                more, name = group(slots, names)
                if more == float("-inf"):
                    return
                price += more
                chosen.update(dict.fromkeys(slots, name))
            plans.append((price, chosen))

        if four or len(two) <= 1:
            by_set: list[tuple[float, dict[int, str]]] = []
            for name in [four] if four else fours:
                plans.clear()
                for pair, rest in _SPLITS:
                    plan((rest, [name]), (pair, two[:1] or twos))
                by_set += sorted(plans, key=lambda found: -found[0])[:2]
            plans[:] = by_set
        if not four:
            wanted = (two + [""] * 3)[:3]
            for three in _THREES:
                for order in sorted(set(permutations(wanted))):
                    plan(*((pair, [name] if name else twos)
                           for pair, name in zip(three, order, strict=True)))
        plans.sort(key=lambda found: -found[0])
        return [(price, tuple(best[slot][chosen[slot]][1] for slot in range(6)))
                for price, chosen in plans[:24]]

    # Improving

    def better_piece(self, build: Build, slot: int, choices: Iterable[int],
                     above: float = float("-inf")) -> tuple[float, int]:
        """The best piece for one slot while the others stay. -1 if none beats `above`."""
        others = self.scorer.add(self.rows[place] for at, place in enumerate(build)
                                 if at != slot)
        return self.scorer.best_of(others, self.rows, choices, above)

    def polish(self, build: Build, pool: Pool) -> tuple[float, Build]:
        """Exchange one piece at a time while that helps."""
        value, unchanged, slot = self.value(build), 0, 0
        while unchanged < 6:
            found, place = self.better_piece(build, slot, pool[slot], value)
            if place >= 0:
                value, unchanged = found, 0
                build = (*build[:slot], place, *build[slot + 1:])
            unchanged += 1
            slot = (slot + 1) % 6
        return value, build

    def _two_at_a_time(self, build: Build, value: float, pool: Pool) -> tuple[float, Build]:
        """Two pieces together, among the best for each slot: that is how a set of two comes in."""
        slope = self.scorer.slope(self.total(build))
        rows = self.rows
        close = []
        for slot, places in enumerate(pool):
            ranked = sorted(places, key=lambda place: (
                -sum(map(mul, slope, rows[place])), place))
            # The best of each set, since a pair may complete one.
            by_set = {self.sets[place]: place for place in reversed(ranked)}
            close.append(sorted({*ranked[:CLOSE], *by_set.values()}))
        for one, other in _PAIRS:
            kept = [place for slot, place in enumerate(build) if slot not in (one, other)]
            others = self.scorer.add(rows[place] for place in kept)
            for place in close[one]:
                total = tuple(map(add, others, rows[place]))
                found, partner = self.scorer.best_of(total, rows, close[other], value)
                if partner >= 0:
                    changed = list(build)
                    changed[one], changed[other] = place, partner
                    value, build = found, tuple(changed)
        return value, build

    def search(self, pool: Pool, starts: Iterable[Build], thorough: bool = True,
               most: int = 12) -> list[tuple[float, Build]]:
        """Good builds out of the pool, best first. The same input gives the same answer."""
        pool = [places or (EMPTY,) for places in pool]
        starts = [tuple(place if place in places else places[0]
                        for place, places in zip(start, pool, strict=True))
                  for start in starts] or [tuple(places[0] for places in pool)]
        values: dict[Build, float] = {start: self.value(start) for start in starts}

        last = [starts[0]]  # the dearest build at the prices tried last

        def try_prices(slope: Sequence[float]) -> None:
            found = self._priced(slope, pool, self.scorer.required)
            if found:
                last[0] = found[0][1]
            for _, build in found:
                if build not in values:
                    values[build] = self.value(build)

        def leader() -> Build:
            return min(values, key=lambda build: (-values[build], build))

        def best_priced() -> Build:
            """The best build by gains alone, so that the pull has something to mend."""
            return last[0]

        slope = self.scorer.slope(self.total(starts[0]))
        try_prices(slope)
        for _ in range(3 if thorough else 2):  # prices at the best build so far, again and again
            before = leader()
            slope = self.scorer.slope(self.total(before))
            try_prices(slope)
            if leader() == before:
                break
        self._pull_to_wishes(try_prices, best_priced)
        if thorough:
            for place in range(len(VALUES)):
                for twist in _TWISTS if slope[place] else ():
                    try_prices([price * twist if at == place else price
                                for at, price in enumerate(slope)])
        ranked = sorted(values, key=lambda build: (-values[build], build))
        for build in dict.fromkeys((*ranked[:POLISHED // 2], *self._unlike(values)[:POLISHED])
                                   if thorough else ranked[:1]):
            value, better = self.polish(build, pool)
            values[better] = value
        if thorough:
            for build in sorted(values, key=lambda build: (-values[build], build))[:PAIRED]:
                value = values[build]
                while True:  # until neither two pieces nor one make it better
                    found, better = self._two_at_a_time(build, value, pool)
                    if better == build:
                        break
                    value, build = self.polish(better, pool)
                    values[build] = value
        ranked = sorted(values, key=lambda build: (-values[build], build))
        return [(values[build], build) for build in ranked[:most]]

    def _unlike(self, values: Mapping[Build, float]) -> list[Build]:
        """The best build of each combination of sets, best first. Improving two that differ in
        one piece only would give the same build twice."""
        found: dict[tuple[tuple[str, int], ...], Build] = {}
        for build in sorted(values, key=lambda build: (-values[build], build)):
            code = self.total(build)[SETS_AT]
            found.setdefault(tuple((name, times) for name, bonus in SETS.items()
                                   if (times := (code // CODES[name] & 7) // bonus.pieces)), build)
        return list(found.values())

    def _pull_to_wishes(self, try_prices: Callable[[Sequence[float]], None],
                        best: Callable[[], Build]) -> None:
        """While a wish or limit is missed, make the stats that would mend it dearer."""
        dearer = [0.0] * 8
        for power in range(_PULLS):
            total = self.total(best())
            pulls = self.scorer.pull(total)
            if not pulls:
                return
            for pull in pulls:
                dearer = [more + 0.1 * 2 ** power * part
                          for more, part in zip(dearer, pull, strict=True)]
            try_prices(list(map(add, self.scorer.slope(total), dearer)))

    def most_possible(self, place: int, pool: Pool) -> float:
        """An upper end for one stat: no build of the pool can give more. For one stat alone the
        best pieces and sets simply add up."""
        slope = [1.0 if at == place else 0.0 for at in range(8)]
        plans = self._priced(slope, [places or (EMPTY,) for places in pool], ())
        return self.scorer.start[place] + plans[0][0]
