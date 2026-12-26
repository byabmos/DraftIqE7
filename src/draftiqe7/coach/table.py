"""The draft as the coach sees it: who is where, and who can still go where.

Whether a hero may be suggested is decided here and nowhere else, before anything is
counted: the roster's one rule, and then the rules engine.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from draftiqe7.coach.builds import Builds
from draftiqe7.coach.model import Basis, Reason, Situation, StyleGuess
from draftiqe7.coach.warfare import DERIVED, WarfareEffects
from draftiqe7.draft.rules import FIRST
from draftiqe7.draft.state import Action, Draft, Kind, Severity, Side
from draftiqe7.roster import eligible_hero_ids


@dataclass
class Table:
    situation: Situation
    known: frozenset[str]  # heroes in the installed data
    their_style: StyleGuess | None = None  # how the opponent seems to want to win
    warfare: WarfareEffects | None = None  # what the Warfare Rule of the match changes
    builds: Builds | None = None  # how others build their heroes; None: nothing is known
    _free: dict[tuple[Side, str], bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        draft = self.draft
        self.picks = {side: draft.picks(side) for side in Side}
        self.places = {side: draft.rules.team_size - len(self.picks[side]) for side in Side}
        if any(action.kind is Kind.FINAL_BAN for action in draft.actions):
            self.places = dict.fromkeys(Side, 0)
        # Owned, ready and in the data. Every hero suggested for a pick comes from here.
        self.pool = eligible_hero_ids(
            self.situation.roster, self.known, include_built=self.situation.include_built)

    @property
    def draft(self) -> Draft:
        return self.situation.draft

    def under_the_rule(self, hero: str) -> Reason | None:
        """What the Warfare Rule of this match makes of a hero, for either side: whom it helps is
        worth more as a pick and as a ban, and a loss of an opponent's hero is good news."""
        found = self.warfare.of(hero) if self.warfare else ()
        if not found or not (points := self.warfare.points(hero)):
            return None
        return Reason(
            Basis.WARFARE, f"{self.warfare.rule.name}: " + ". ".join(c.text for c in found) + ".",
            points, why=" ".join(c.why for c in found), watch=(DERIVED,),
            brief=found[0].text, plain="Stronger under this Warfare Rule" if points > 0 else "")

    def candidates(self) -> list[str]:
        """Who may be suggested for a pick, now or, on the opponent's turn, for the next one."""
        return [hero for hero in sorted(self.pool) if self.free(Side.MINE, hero)]

    def my_turn(self) -> bool:
        """Whether the order of picks allows the player one now."""
        return self.places[Side.MINE] > 0 and not any(
            problem.rule == "pick_order"
            for problem in self.draft.check(Action(Kind.PICK, Side.MINE, "any")))

    def open_places(self) -> tuple[Side, ...]:
        """Who picks from here on, one entry for each pick that is still to come."""
        draft, done = self.draft, {side: len(self.picks[side]) for side in Side}
        places = []
        for who in draft.rules.order:
            side = draft.first if who == FIRST else draft.first.other
            if done[side]:
                done[side] -= 1
            else:
                places.append(side)
        return tuple(places) if any(self.places.values()) else ()

    def free(self, side: Side, hero: str) -> bool:
        """Whether this side could still pick the hero, now or at a later turn."""
        key = side, hero
        if key not in self._free:
            self._free[key] = self.places[side] > 0 and not any(
                problem.about_hero and problem.severity is not Severity.NOTE
                for problem in self.draft.check(Action(Kind.PICK, side, hero)))
        return self._free[key]

    def can_complete(self, side: Side, heroes: Iterable[str], places: int) -> bool:
        """Whether the side can still get all of these with so many picks."""
        heroes = list(heroes)
        return len(heroes) <= places and all(
            self.free(side, hero) and (side is Side.THEIRS or hero in self.pool)
            for hero in heroes)
