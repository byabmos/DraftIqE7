"""Win-rate evidence for heroes, pairs and matchups.

How it works, in order:
1. Recent matches count more: a match's weight halves every HALF_LIFE days.
2. Every rate is pulled towards what is already expected (shrinkage), so a few
   matches barely move it.
3. A pair or matchup is compared with what its two heroes achieve separately.
   Only the difference counts as synergy or counter.
4. A difference is "supported" only with enough matches and after allowing for
   how many combinations were examined, because some look good by chance.

The results are associations in past matches. They do not prove a cause.
"""

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from itertools import combinations, product
from statistics import NormalDist

from draftiqe7.learning.records import Match, Mode

# Chosen settings, not facts about the game. Changing any of them, or the method,
# needs a new METHOD_VERSION.
METHOD_VERSION = 1
HALF_LIFE = 60  # days
PRIOR = 40.0  # imaginary matches at the expected rate
MIN_MATCHES = 30.0  # weighted; below this nothing is claimed
ERROR_RATE = 0.05  # chance of any false claim among everything examined
STALE_DAYS = 90


@dataclass(frozen=True)
class Evidence:
    """What the matches say about one hero, pair or matchup."""

    matches: int
    weight: float  # matches after ageing
    expected: float
    rate: float  # after shrinkage
    margin: float  # half the width of the interval around the rate
    latest: date

    @property
    def lift(self) -> float:
        return self.rate - self.expected

    @property
    def supported(self) -> bool:
        return self.weight >= MIN_MATCHES and abs(self.lift) > self.margin

    def confidence(self, today: date) -> str:
        if self.weight < MIN_MATCHES:
            return "not enough matches"
        if not self.supported:
            return "no clear effect"
        if (today - self.latest).days > STALE_DAYS:
            return "outdated"
        return "high" if self.weight >= 10 * MIN_MATCHES else "medium"


def pair_key(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a < b else (b, a)


@dataclass(frozen=True)
class Model:
    """Built evidence. Pairs are stored once, under pair_key."""

    mode: Mode
    built: date
    matches: int
    first_rate: float  # how often the first side wins
    heroes: dict[str, Evidence]
    pairs: dict[tuple[str, str], Evidence]  # sorted pair, on the same team
    matchups: dict[tuple[str, str], Evidence]  # sorted pair, on opposite teams

    def synergy(self, a: str, b: str) -> float:
        found = self.pairs.get(pair_key(a, b))
        return found.lift if found and found.supported else 0.0

    def counter(self, hero: str, enemy: str) -> float:
        """Positive when the hero does better than expected against the enemy."""
        found = self.matchups.get(pair_key(hero, enemy))
        if not found or not found.supported:
            return 0.0
        return found.lift if hero < enemy else -found.lift

    def strength(self, hero: str) -> float:
        found = self.heroes.get(hero)
        return found.lift if found and found.supported else 0.0

    def predict(self, first: Iterable[str], second: Iterable[str]) -> float:
        """Estimated chance that the first side wins, from supported evidence only."""
        first, second = sorted(first), sorted(second)
        total = _logit(self.first_rate)
        for sign, team in ((1, first), (-1, second)):
            total += sign * sum(_step(self.strength(hero)) for hero in team)
            total += sign * sum(_step(self.synergy(a, b)) for a, b in combinations(team, 2))
        total += sum(_step(self.counter(a, b)) for a, b in product(first, second))
        return _probability(total)


def _logit(rate: float) -> float:
    return math.log(rate / (1 - rate))


def _probability(logit: float) -> float:
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, logit))))


def _step(lift: float) -> float:
    """A change in win rate around even chances, on the scale where they add up."""
    return 4 * lift


class _Tally:
    __slots__ = ("latest", "matches", "squares", "weight", "wins")

    def __init__(self) -> None:
        self.matches, self.weight, self.wins, self.squares = 0, 0.0, 0.0, 0.0
        self.latest = date.min

    def add(self, won: float, weight: float, played: date) -> None:
        self.matches += 1
        self.weight += weight
        self.squares += weight * weight
        self.wins += won * weight
        self.latest = max(self.latest, played)

    def evidence(self, expected: float, z: float) -> Evidence:
        # Uneven weights carry less information than the same number of equal ones.
        # Matches from long ago can weigh so little that the squares round to zero.
        effective = self.weight ** 2 / self.squares if self.squares else 0.0
        total = self.weight + PRIOR
        rate = (self.wins + PRIOR * expected) / total
        spread = math.sqrt(max(rate * (1 - rate), 0.01) / (effective + PRIOR))
        return Evidence(self.matches, min(self.weight, effective), expected, rate, z * spread,
                        self.latest)


def _threshold(tests: int) -> float:
    """Stricter the more combinations are examined (Bonferroni correction)."""
    return NormalDist().inv_cdf(1 - ERROR_RATE / (2 * max(tests, 1)))


def build(matches: list[Match], mode: Mode, today: date) -> Model:
    """Turn matches, already filtered by records.usable, into evidence."""
    if any(match.mode is not mode for match in matches):
        raise ValueError("Results of different battle formats must not be mixed")
    if any(match.played > today for match in matches):
        raise ValueError("A match cannot be dated in the future")
    overall = _Tally()
    heroes: defaultdict[str, _Tally] = defaultdict(_Tally)
    pairs: defaultdict[tuple[str, str], _Tally] = defaultdict(_Tally)
    matchups: defaultdict[tuple[str, str], _Tally] = defaultdict(_Tally)
    for match in matches:
        weight = 0.5 ** ((today - match.played).days / HALF_LIFE)
        overall.add(match.first_won, weight, match.played)
        for team, won in ((match.first, match.first_won), (match.second, not match.first_won)):
            for hero in team:
                heroes[hero].add(won, weight, match.played)
            for pair in combinations(sorted(team), 2):
                pairs[pair].add(won, weight, match.played)
        for a, b in product(match.first, match.second):
            if a == b:  # both teams may field the same hero; that says nothing
                continue
            a_won = match.first_won
            if a > b:
                a, b, a_won = b, a, not a_won
            matchups[a, b].add(a_won, weight, match.played)

    # Combinations too rare to be claimed are not counted as examined.
    tests = sum(t.weight >= MIN_MATCHES
                for t in (*heroes.values(), *pairs.values(), *matchups.values()))
    z = _threshold(tests)
    hero_evidence = {hero: tally.evidence(0.5, z) for hero, tally in sorted(heroes.items())}

    def alone(hero: str) -> float:
        return _logit(hero_evidence[hero].rate)

    return Model(
        mode=mode,
        built=today,
        matches=len(matches),
        first_rate=overall.evidence(0.5, z).rate if matches else 0.5,
        heroes=hero_evidence,
        pairs={(a, b): tally.evidence(_probability(alone(a) + alone(b)), z)
               for (a, b), tally in sorted(pairs.items())},
        matchups={(a, b): tally.evidence(_probability(alone(a) - alone(b)), z)
                  for (a, b), tally in sorted(matchups.items())},
    )


def error(model: Model | None, matches: list[Match]) -> float:
    """Mean squared error of the predictions (Brier score). Guessing 50% gives 0.25."""
    if not matches:
        raise ValueError("No matches to check against")
    return sum(
        ((model.predict(match.first, match.second) if model else 0.5) - match.first_won) ** 2
        for match in matches
    ) / len(matches)
