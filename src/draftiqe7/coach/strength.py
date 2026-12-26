"""What the counted matches say about heroes, pairs and whole teams, in points of win rate.

Each figure is drawn towards nothing where few matches stand behind it. Where hardly any do, it is
drawn towards what the skills say of the two instead (coach/interplay.py). So counted matches come
before skills, and skills before habit. docs/thinking.md says how that was checked.
"""

import math
import random
from collections.abc import Iterable, Sequence

from draftiqe7.coach.evidence import Observations
from draftiqe7.coach.shape import NEEDS, Roles

# Matches that weigh as much as knowing nothing. Measured, not chosen: among often picked heroes
# the gaps against an enemy spread by 3.6 points of win rate, those beside a partner by 2.5, and one
# match by 50, so that many matches bring as much as the spread itself says (2026-12-22).
USUAL, USUAL_PAIR = 200, 400
UNKNOWN = -4.0  # a hero nobody counts, whom hardly anybody brings: as weak as a weak one
SILENT = 500  # with fewer matches the skills are asked
SKILL_POINT = 1.0  # win rate that one point of what two skills do to each other stands for
OPEN = {"damage": 4.0}  # what a finished team loses without it; the other needs:
OPEN_ELSE = 1.0
LACKING = tuple(sum(OPEN.get(need.name, OPEN_ELSE) for n, need in enumerate(NEEDS)
                     if not met >> n & 1) for met in range(1 << len(NEEDS)))


class Strength:
    """What the counted matches say about heroes and pairs, in points of win rate."""

    def __init__(self, seen: Observations, roles: Roles) -> None:
        self._seen, self._roles = seen, roles
        self._own: dict[str, float] = {}
        self._gap: dict[tuple[str, str], float] = {}
        self._pair: dict[tuple[str, str], float] = {}
        self._flags: dict[str, int] = {}
        self._chances: dict[tuple[int, str], float] = {}

    @staticmethod
    def _drawn(value: float, sample: int, towards: float = 0.0, usual: int = USUAL) -> float:
        return (value * sample + towards * usual) / (sample + usual)

    def _wins(self, hero: str) -> float | None:
        found, average = self._seen.hero(hero), self._seen.average
        counted = found and found.win and found.win.sample and average is not None
        return 100 * (found.win.value - average) if counted else None

    def own(self, hero: str) -> float:
        """What it brings to any team, beyond the average hero.

        A hero who is only brought where it fits wins by the fitting as well, and that is added
        for each pair. Counted here too, it would count twice, so it is taken off. For heroes
        brought into every kind of draft it is about nothing."""
        if hero not in self._own:
            wins = self._wins(hero)
            self._own[hero] = UNKNOWN if wins is None else self._drawn(
                wins, self._seen.hero(hero).win.sample, UNKNOWN) - self._fitting(hero)
        return self._own[hero]

    def _fitting(self, hero: str) -> float:
        """How much better than anywhere it did in the drafts it was brought into: what it gained
        against five enemies and beside four partners, less what those are worth themselves."""
        found = 0.0
        for pairs, sign in ((self._seen.matchups(hero), -1), (self._seen.with_others(hero), 1)):
            # In every match there are five enemies and four partners. Where a pair is not
            # published nothing is known, and nothing is taken off for it.
            found += sum((100 * pair.gap + sign * wins) * pair.win.sample for pair in pairs
                         if (wins := self._wins(pair.other)) is not None)
        found /= self._seen.hero(hero).win.sample + USUAL
        return max(0.0, found)  # nobody is brought where it does not fit: less is an accident

    def gap(self, hero: str, enemy: str) -> float:
        """What `hero` wins against this enemy beyond what both usually win."""
        key = hero, enemy
        if key not in self._gap:
            found, sign = self._seen.any_matchup(hero, enemy), 100
            if found is None:  # some are published from one side only
                found, sign = self._seen.any_matchup(enemy, hero), -100
            sample = found.win.sample if found else 0
            says = self._skills(hero, enemy) if sample < SILENT else 0.0
            self._gap[key] = self._drawn(sign * found.gap if found else 0.0, sample, says)
            self._gap[enemy, hero] = -self._gap[key]
        return self._gap[key]

    def pair(self, one: str, other: str) -> float:
        """The same for two of one team."""
        key = (one, other) if one < other else (other, one)
        if key not in self._pair:
            found = self._seen.any_pair(one, other) or self._seen.any_pair(other, one)
            sample = found.win.sample if found else 0
            says = self._beside(one, other) if sample < SILENT else 0.0
            self._pair[key] = self._drawn(100 * found.gap if found else 0.0, sample, says,
                                          USUAL_PAIR)
        return self._pair[key]

    def chance(self, number: int, hero: str) -> float:
        """How willingly somebody takes this hero in one of the plays, beyond how good it is: the
        same number for the same play and hero, today and tomorrow."""
        key = number, hero
        if key not in self._chances:
            dealt = random.Random(f"{number}:{hero}").random()
            self._chances[key] = -math.log(-math.log(min(max(dealt, 1e-9), 1 - 1e-9)))
        return self._chances[key]

    def _skills(self, hero: str, enemy: str) -> float:
        both, state = self._roles.interplay, self._roles.field((hero,), (enemy,))
        points = sum(link.points * sign for link, sign in (
            (both.reacts(hero, enemy, state), 1), (both.reacts(enemy, hero, state), -1)) if link)
        points += sum(link.points * (1 if loser == enemy else -1)
                      for link, loser, _ in both.lost(state, hero))
        return SKILL_POINT * max(-3, min(3, points))

    def _beside(self, one: str, other: str) -> float:
        both, state = self._roles.interplay, self._roles.field((one, other))
        points = sum(link.points for link in both.beside(one, other))
        points -= sum(link.points for link, _, _ in both.lost(state, one))
        return SKILL_POINT * max(-3, min(3, points))

    def meets(self, hero: str) -> int:
        """Which of the needs of a team it meets, one bit for each."""
        if hero not in self._flags:
            roles = self._roles.set(hero)
            self._flags[hero] = sum(bool(roles & set(need.roles)) << n
                                    for n, need in enumerate(NEEDS))
        return self._flags[hero]

    def lacks(self, team: Iterable[str]) -> float:
        """What a finished team loses for the jobs nobody in it does."""
        met = 0
        for hero in team:
            met |= self.meets(hero)
        return LACKING[met]

    def value(self, mine: Sequence[str], theirs: Sequence[str]) -> float:
        """How much better my team is than theirs, by the counted matches and its jobs."""
        found = sum(map(self.own, mine)) - sum(map(self.own, theirs))
        found += sum(self.gap(hero, enemy) for hero in mine for enemy in theirs)
        for team, sign in ((mine, 1), (theirs, -1)):
            found += sign * sum(self.pair(one, other) for n, one in enumerate(team)
                                for other in team[n + 1:])
            found -= sign * self.lacks(team)
        return found
