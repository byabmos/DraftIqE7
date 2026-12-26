"""What Speed changes about the counted matches, for this player and this opponent.

Counted matches know only average builds. A hero whose plan is to act before the others is worth
less than they say if mine is slower than usual, or if somebody here takes that plan away, and more
if it is faster. Only for heroes most players build fast; without a Speed of my own, or without
figures of others, nothing changes. Every part has a limit, since nobody knows this opponent's gear.
"""

from collections.abc import Mapping
from functools import cache

from draftiqe7.coach.builds import Builds
from draftiqe7.coach.field import Lasts, Rule, rules_of
from draftiqe7.coach.roles import Role
from draftiqe7.coach.shape import Roles
from draftiqe7.coach.strength import Strength

FAST = 225  # the middle Speed of others from which a hero is one who wants to act first
QUICK = 2 / 3  # without such figures: its place among all heroes by base Speed
OWN = 2.0  # points of win rate at most for being faster or slower than others build the same hero
RACE = 1.0  # and against each fast enemy, for how probably mine acts before it
HELD = 3.0  # what a hero who wants to act first loses while somebody holds everybody back


class Pace:
    """The strength of heroes and pairs as `Strength` has it, with my own Speeds in it. `gap` is
    always seen from my side."""

    def __init__(self, strength: Strength, roles: Roles, builds: Builds | None,
                 speeds: Mapping[str, int | None]) -> None:
        self._strength, self._roles = strength, roles
        self._builds, self._speeds = builds, speeds
        self.hurries = cache(self._hurries)
        self.holds = cache(self._holds)
        self.own = cache(self._own)
        self.gap = cache(self._gap)
        self.pair = cache(self._pair)

    def _hurries(self, hero: str) -> bool:
        """Whether a hero's plan is to act before the others."""
        speeds = self._builds.usual(hero).speeds if self._builds else None
        if speeds is not None:
            middle = speeds.at(0.5)
            return middle is None or middle >= FAST
        known, roles = self._roles.hero(hero), self._roles.set(hero)
        return known is not None and (Role.OPENER in roles or Role.DAMAGE in roles) and bool(
            self._roles.reader.at_least(known, "Speed", QUICK))

    def _holds(self, hero: str) -> bool:
        """Whether it keeps everybody else slower as long as it lives."""
        known = self._roles.hero(hero)
        return known is not None and any(
            rule.rule is Rule.SPEED and rule.lasts is Lasts.STANDS for rule in rules_of(known))

    def _own(self, hero: str) -> float:
        """For one of mine."""
        speed, found = self._speeds.get(hero), self._strength.own(hero)
        if not speed or self._builds is None or not self.hurries(hero):
            return found
        faster = self._builds.faster(speed, hero)
        return found if faster is None else found + OWN * (1 - faster.least - faster.most)

    def _gap(self, hero: str, enemy: str) -> float:
        """What mine wins against this enemy, beyond what both usually win."""
        found, mine, theirs = (
            self._strength.gap(hero, enemy), self.hurries(hero), self.hurries(enemy))
        found += HELD * (theirs and self.holds(hero)) - HELD * (mine and self.holds(enemy))
        speed = self._speeds.get(hero)
        if mine and theirs and speed and self._builds is not None:
            if faster := self._builds.faster(speed, enemy):
                found += RACE * (1 - faster.least - faster.most)
        return found

    def _pair(self, one: str, other: str) -> float:
        """Two of one team, whichever: who holds all others back holds its own back as well."""
        return self._strength.pair(one, other) - HELD * (
            self.holds(one) and self.hurries(other) or self.holds(other) and self.hurries(one))
