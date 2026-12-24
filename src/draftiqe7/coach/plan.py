"""The whole team: the best five that can still be made with a hero, and what they lack.

Every hero is judged by itself first (picks.py). Here each one is put into the best team that
the ready, free heroes still allow: with the picks made, with as many more as there are places,
each counting what it was judged to be worth. A need that stays open costs that team something,
so the search fills it wherever that costs less. A hero whose best team lacks more than another
hero's best team loses the difference.
"""

import math
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import combinations_with_replacement

from draftiqe7.coach.evidence import listed
from draftiqe7.coach.model import Basis, Reason, Suggestion
from draftiqe7.coach.shape import NEEDS, Need, Roles
from draftiqe7.coach.table import Table
from draftiqe7.draft.state import Side
from draftiqe7.roster import Playstyle

OPEN = 5  # what a need costs that nobody in the whole team meets: the "small cost" of filling it
ALONE = 1  # only one hero meets it, and the opponent can ban that one
SCARCE = 2  # only one free hero could still meet it, and may be gone by the next turn
BALANCED = 2  # what "Standard" adds to an open need, and to one that rests on one hero

Meets = tuple[bool, ...]  # which of the NEEDS a hero meets


@dataclass(frozen=True)
class Lack:
    """What the best team with a hero still lacks."""

    cost: int
    open: tuple[Need, ...] = ()
    alone: tuple[Need, ...] = ()
    scarce: tuple[Need, ...] = ()


class Planner:
    def __init__(self, table: Table, roles: Roles, worth: Mapping[str, int]) -> None:
        """`worth`: every hero who can still be picked, with what it was judged to add."""
        self._roles = roles
        mine, safe = table.picks[Side.MINE], table.draft.protected(Side.MINE)
        self._later = max(0, table.places[Side.MINE] - 1)  # places after this pick
        protected = table.draft.rules["protected_picks"].value or []
        self._this_is_safe = len(mine) + 1 in protected
        turn = table.draft.turn()
        together = turn is not None and turn.side is Side.MINE and turn.left > 1
        self._may_go = table.places[Side.THEIRS] > 0 and not together
        extra = BALANCED if Playstyle.STANDARD in table.situation.playstyles else 0
        self._open, self._alone = OPEN + extra, ALONE + extra // 2
        # How many of my picks meet each need. A protected one counts twice: no ban takes it.
        self._have = [sum(2 if hero in safe else 1 for hero in mine if self.meets(hero)[n])
                      for n in range(len(NEEDS))]
        self._classes: dict[Meets, list[str]] = {}
        for hero in sorted(worth, key=lambda h: (-worth[h], h)):
            self._classes.setdefault(self.meets(hero), []).append(hero)
        self._worth = worth
        self._free = [sum(len(heroes) for meets, heroes in self._classes.items() if meets[n])
                      for n in range(len(NEEDS))]
        most = min(self._later, max(0, len(worth) - 1))
        self._mixes = [  # how many of each kind come later, and who then meets each need
            (Counter(kinds), tuple(sum(kind[n] for kind in kinds) for n in range(len(NEEDS))))
            for kinds in combinations_with_replacement(self._classes, most)]
        self._teams: dict[tuple[Meets, int | None], Lack] = {}
        self._lacks: dict[tuple[tuple[int, ...], tuple[int, ...], Meets], Lack] = {}
        lacks = [self.lack(hero) for hero in worth]
        self._least = min((lack.cost for lack in lacks), default=0)
        self._pressing = {need for lack in lacks if lack.cost > self._least
                          for need in (*lack.open, *lack.scarce)}

    def meets(self, hero: str) -> Meets:
        roles = self._roles.set(hero)
        return tuple(bool(roles & set(need.roles)) for need in NEEDS)

    def lack(self, hero: str) -> Lack:
        meets = self.meets(hero)
        best = self._classes.get(meets, [])[:self._later]
        key = meets, best.index(hero) if hero in best else None
        if key not in self._teams:
            self._teams[key] = self._team(*key)
        return self._teams[key]

    def _team(self, meets: Meets, place: int | None) -> Lack:
        """The best team with a hero who meets these needs. Heroes who meet the same ones
        differ only in worth, so it is enough to know how many of each kind it takes."""
        sums = {}
        for kind, heroes in self._classes.items():
            values = [self._worth[hero] for hero in heroes[:self._later + 1]]
            if kind == meets and place is not None:
                del values[place]  # the hero itself is not there a second time
            sums[kind] = [sum(values[:n]) for n in range(min(len(values), self._later) + 1)]
        have = tuple(h + m * (1 + self._this_is_safe)
                     for h, m in zip(self._have, meets, strict=True))
        best, found = -math.inf, Lack(0)
        for counts, later in self._mixes:
            if any(count >= len(sums[kind]) for kind, count in counts.items()):
                continue  # there are not so many of that kind
            key = tuple(min(2, h + n) for h, n in zip(have, later, strict=True)), have, meets
            if key not in self._lacks:
                self._lacks[key] = self._lack(*key)
            lack = self._lacks[key]
            value = sum(sums[kind][count] for kind, count in counts.items()) - lack.cost
            if value > best or value == best and lack.cost < found.cost:
                best, found = value, lack
        return found

    def _lack(self, whole: tuple[int, ...], sure: tuple[int, ...], meets: Meets) -> Lack:
        """What a whole team lacks. `sure`: the same without the picks still to come."""
        missing, alone, scarce = [], [], []
        for n, need in enumerate(NEEDS):
            if not whole[n]:
                missing.append(need)
            elif not sure[n] and self._may_go and self._free[n] - meets[n] == 1:
                scarce.append(need)
            elif whole[n] == 1:
                alone.append(need)
        return Lack(self._open * len(missing) + self._alone * len(alone) + SCARCE * len(scarce),
                    tuple(missing), tuple(alone), tuple(scarce))

    def fills_in_time(self, hero: str) -> bool:
        """Whether it meets a need that other picks would leave open."""
        return any(meets and need in self._pressing
                   for meets, need in zip(self.meets(hero), NEEDS, strict=True))

    def judged(self, suggestion: Suggestion) -> Suggestion:
        """The same with what the pick costs the whole team."""
        lack = self.lack(suggestion.hero)
        cost = lack.cost - self._least
        if cost <= 0:
            return suggestion
        needs = lack.open or lack.scarce or lack.alone
        names = listed(need.name for need in needs)
        text = (f"With it your best five would lack {names}." if lack.open else
                f"Only one more of your ready heroes brings {names}, and may be gone by your next "
                "turn." if lack.scarce else
                f"Only one hero in your team would bring {names}, and can be banned.")
        reason = Reason(Basis.FACT, text, -cost, brief=f"Leaves {names} open")
        return replace(suggestion, risks=tuple(sorted(
            (*suggestion.risks, reason), key=lambda r: r.points)))

