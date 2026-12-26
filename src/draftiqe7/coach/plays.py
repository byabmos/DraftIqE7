"""Playing a draft on to its end, some hundred times, as quickly as possible.

Everybody who may still come has a place in two rows, one for my side and one for the opponent's,
with what he would add at this moment. Whoever is taken changes both rows. The chances of a play
depend only on its number and the hero, so every candidate meets the same ones, and the same draft
always the same answer; every second play is the mirror of the one before it, which takes most of
the luck out of an average.
"""

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache

from draftiqe7.coach.evidence import Observations
from draftiqe7.coach.pace import Pace
from draftiqe7.coach.strength import LACKING, Strength
from draftiqe7.draft.state import Side

MINE, THEIRS = Side.MINE, Side.THEIRS
# How much better a pick has to be to be taken e times as often, in points of win rate. Measured on
# 890 picks and 192 bans of 96 real matches: people pick what they know far more than what is best
# just now, and ban what hurts only a little more than what is always banned.
WILFUL = 15.0
MINE_WILFUL = 1.5  # my own later picks follow the advice more closely
BANS = 12.0  # the same for whom they ban
RARE = 0.05  # added to how often a hero is banned, so that nobody is ever safe
SURE = 0.98  # nobody is taken for certain
GONE = -1e9  # what somebody adds who is taken already
STEEP = 25.0  # what so many points together make of the chance to win; see `chance_to_win`


def chance_to_win(points: float) -> float:
    """Points of win rate above even. Small ones are what they say. Large ones cannot simply add
    up: twice forty points more are not eighty, but nearly certain either way."""
    return 100 * (1 / (1 + math.exp(-points / STEEP)) - 0.5)


@cache
def dealt(number: int, hero: str) -> float:
    """How willingly somebody takes this hero in one of the plays, beyond how good it is."""
    share = random.Random(f"{number // 2}:{hero}").random()
    share = min(max(1 - share if number % 2 else share, 1e-9), 1 - 1e-9)
    return -math.log(-math.log(share))


@dataclass
class Tally:
    """What came of the plays of one candidate."""

    worth: list[float] = field(default_factory=list)  # play by play, so that two can be compared
    met: dict[str, int] = field(default_factory=dict)  # how often each enemy came
    lost: dict[str, int] = field(default_factory=dict)  # whom they would ban

    @property
    def mean(self) -> float:
        return sum(self.worth) / len(self.worth)


@dataclass
class _State:
    mine: list[str]
    theirs: list[str]
    gains: list[float]
    against: list[float]
    points: float

    def copy(self) -> "_State":  # `take` makes new rows, so these can be shared
        return _State(self.mine[:], self.theirs[:], self.gains, self.against, self.points)


class Plays:
    def __init__(self, strength: Strength, pace: Pace, seen: Observations, own: Iterable[str],
                 others: Iterable[str], safe: Sequence[int]) -> None:
        """`own`: whom I may still take; `others`: whom the opponent may; `safe`: the places with
        Ban Protection, counted from 0."""
        self._strength, self._pace, self._seen = strength, pace, seen
        self.own, self.others, self._safe = list(own), list(others), frozenset(safe)
        self._at = {hero: n for n, hero in enumerate(self.own)}
        self._there = {hero: n for n, hero in enumerate(self.others)}
        self._meets = [strength.meets(hero) for hero in self.own]
        self._willing = [WILFUL * self._ready(hero) for hero in self.others]
        self._rows = cache(self._row)
        self._chances = cache(self._deal)
        self._banned = cache(self._ban)

    def _ready(self, hero: str) -> float:
        """How readily the opponent takes a hero nobody has banned: the odds with which it is
        picked in such matches. So one that comes in 95 of 100 of them comes here as well."""
        comes = min(SURE, max(1e-3, self._seen.opened(hero)))
        return math.log(comes / (1 - comes))

    def _ban(self, hero: str) -> float:
        stats = self._seen.hero(hero)
        return stats.ban.value if stats and stats.ban and stats.ban.sample else 0.2

    def _row(self, side: Side, hero: str) -> tuple[list[float], list[float]]:
        """What this hero, taken by one side, changes for everybody in both rows."""
        pace, strength = self._pace, self._strength
        if side is MINE:
            return ([pace.pair(one, hero) for one in self.own],
                    [-pace.gap(hero, one) for one in self.others])
        return [pace.gap(one, hero) for one in self.own], [
            strength.pair(one, hero) for one in self.others]

    def _deal(self, number: int) -> tuple[list[float], list[float]]:
        return ([MINE_WILFUL * dealt(number, hero) for hero in self.own],
                [willing + WILFUL * dealt(number, hero)
                 for willing, hero in zip(self._willing, self.others, strict=True)])

    def value(self, mine: Sequence[str], theirs: Sequence[str]) -> float:
        """How much better one whole team is than the other, as a chance to win above even."""
        return chance_to_win(self.start(mine, theirs).points - self._strength.lacks(mine)
                             + self._strength.lacks(theirs))

    def their_ban(self, mine: Sequence[str], theirs: Sequence[str], safe: Iterable[str]
                  ) -> dict[str, float]:
        """How probably they ban each of mine at the end."""
        whole = self.start(mine, theirs).points
        weights = {hero: (self._banned(hero) + RARE) * math.exp((whole - self.start(
            [one for one in mine if one != hero], theirs).points) / BANS)
            for hero in mine if hero not in safe}
        every = sum(weights.values())
        return {hero: weight / every for hero, weight in weights.items()}

    def after_bans(self, mine: Sequence[str], theirs: Sequence[str],
                   weights: dict[str, float]) -> float:
        """What my team is worth against these, on average over their bans."""
        return sum(share * self.value([one for one in mine if one != hero], theirs)
                   for hero, share in weights.items()) if weights else self.value(mine, theirs)

    # One draft

    def start(self, mine: Iterable[str], theirs: Iterable[str]) -> _State:
        state = _State([], [], [self._pace.own(hero) for hero in self.own],
                       [self._strength.own(hero) for hero in self.others], 0.0)
        for side, heroes in ((MINE, mine), (THEIRS, theirs)):
            for hero in heroes:
                self.take(state, side, hero)
        return state

    def take(self, state: _State, side: Side, hero: str) -> None:
        n, m = self._at.get(hero), self._there.get(hero)
        if side is MINE:
            state.points += state.gains[n] if n is not None and state.gains[n] > GONE / 2 else (
                self._adds(state, side, hero))
            state.mine.append(hero)
        else:
            state.points -= state.against[m] if m is not None and state.against[m] > GONE / 2 else (
                self._adds(state, side, hero))
            state.theirs.append(hero)
        ours, others = self._rows(side, hero)
        state.gains = [a + b for a, b in zip(state.gains, ours, strict=True)]
        state.against = [a + b for a, b in zip(state.against, others, strict=True)]
        if n is not None:
            state.gains[n] = GONE
        if m is not None:
            state.against[m] = GONE

    def _adds(self, state: _State, side: Side, hero: str) -> float:
        """The same for somebody who stands in no row, for example a hero I do not have ready."""
        pace, strength = self._pace, self._strength
        if side is MINE:
            return pace.own(hero) + sum(pace.pair(hero, one) for one in state.mine) + sum(
                pace.gap(hero, enemy) for enemy in state.theirs)
        return strength.own(hero) + sum(strength.pair(hero, one) for one in state.theirs) - sum(
            pace.gap(one, hero) for one in state.mine)

    def on(self, state: _State, sides: Sequence[Side], number: int) -> _State:
        """The rest of one draft: the opponent mostly takes what is often taken and good, I take
        what adds most, at the last place beside what the team still lacks."""
        mine, others = self._chances(number)
        left = sum(side is MINE for side in sides)
        for side in sides:
            if side is MINE:
                left -= 1
                row = state.gains
                if left:
                    row = [a + b for a, b in zip(row, mine, strict=True)]
                else:
                    met = 0
                    for hero in state.mine:
                        met |= self._strength.meets(hero)
                    row = [a - LACKING[met | meets] for a, meets in zip(
                        row, self._meets, strict=True)]
                if row and (best := max(row)) > GONE / 2:
                    self.take(state, MINE, self.own[row.index(best)])
            else:
                row = [a + b for a, b in zip(state.against, others, strict=True)]
                if row and (best := max(row)) > GONE / 2:
                    self.take(state, THEIRS, self.others[row.index(best)])
        return state

    def end(self, state: _State) -> tuple[float, str, str]:
        """The two bans: mine is the best one, theirs what hurts and what is often banned. How
        much better my four are then, whom they most probably ban, and whom I do."""
        mine, theirs, pace, strength = state.mine, state.theirs, self._pace, self._strength
        gaps = {hero: [pace.gap(hero, enemy) for enemy in theirs] for hero in mine}
        loss = {hero: pace.own(hero) + sum(gaps[hero]) + sum(
            pace.pair(hero, one) for one in mine if one != hero) for hero in mine}
        gain = [strength.own(enemy) - sum(gaps[hero][n] for hero in mine) + sum(
            strength.pair(enemy, one) for one in theirs if one != enemy)
            for n, enemy in enumerate(theirs)]
        may_lose = [hero for n, hero in enumerate(mine) if n not in self._safe] or mine
        may_ban = [n for n in range(len(theirs)) if n not in self._safe] or range(len(theirs))
        weights = {hero: (self._banned(hero) + RARE) * math.exp(loss[hero] / BANS)
                   for hero in may_lose}
        every = sum(weights.values())
        lacks = strength.lacks(mine)
        # What stays of my points after their ban: also a job that nobody does any more.
        after = [(weights[hero] / every, state.points - loss[hero] - lacks - (
            strength.lacks(one for one in mine if one != hero) - lacks), hero)
            for hero in may_lose]
        best, ban = GONE, ""
        for n in may_ban:
            worth = sum(share * chance_to_win(points + gain[n] + gaps[hero][n])
                        for share, points, hero in after)
            if worth > best:
                best, ban = worth, theirs[n]
        if not after:
            return 0.0, "", ban
        return (best if ban else chance_to_win(state.points)), max(after)[2], ban
