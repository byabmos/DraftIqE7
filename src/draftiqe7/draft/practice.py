"""An invented opponent for a practice draft. No screen; everything can be tested with a seed.

It is an exercise and not a strong player. It takes heroes as often as the figures say
they are taken, so that no two practice drafts are alike, and it never does a step the
rules forbid. Without figures it draws from the hero list and says that it knows none.
"""

import random
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from draftiqe7.draft.choices import next_target
from draftiqe7.draft.state import Action, Draft, Kind, Side
from draftiqe7.roster import Readiness, RosterEntry, eligible_hero_ids
from draftiqe7.stats.book import TOP, Measure, Scope, StatsBook, group_name


@dataclass(frozen=True)
class Figures:
    """How often heroes are picked, pre-banned and banned, and whose matches say so."""

    pick: Mapping[str, float] = field(default_factory=dict)
    preban: Mapping[str, float] = field(default_factory=dict)
    ban: Mapping[str, float] = field(default_factory=dict)
    whose: str = ""  # empty: no figures at all

    @property
    def words(self) -> str:
        """What the opponent rests on, in one line."""
        if not self.whose:
            return "No match figures on this PC: the practice opponent draws from the hero list."
        return f"The practice opponent takes what {self.whose} take often."


def figures_of(book: StatsBook | None, league: str | None) -> Figures:
    """The chosen league's figures; what it does not publish comes from the top players."""
    if book is None:
        return Figures()
    found: dict[Measure, dict[str, float]] = {}
    used: dict[str, None] = {}  # groups in the order they were first needed
    for measure in (Measure.PICK, Measure.PREBAN, Measure.BAN):
        for group in dict.fromkeys((league or TOP, TOP)):
            ranking = book.ranking(measure, Scope(group))
            if ranking:
                found[measure] = {share.hero: share.figure.value for share in ranking}
                used[group] = None
                break
    if not used:
        return Figures()
    whose = []
    for group in used:
        who = "top players" if group == TOP else f"{group_name(group)} players"
        fresh = book.freshness(Scope(group))
        whose.append(who if fresh.usable else f"{who} (older figures)")
    pick = found.get(Measure.PICK, {})
    return Figures(pick, found.get(Measure.PREBAN) or pick, found.get(Measure.BAN) or pick,
                   " and ".join(whose))


class Opponent:
    """The other side of a practice draft."""

    def __init__(self, heroes: Iterable[str], figures: Figures = Figures(),
                 seed: int = 0) -> None:
        self.heroes = tuple(sorted(heroes))
        self.figures = figures
        self.seed = seed

    def choose(self, draft: Draft, kind: Kind, side: Side = Side.THEIRS) -> str | None:
        """A hero for this step who breaks no rule, or None if there is none.

        The same draft gives the same hero, so a step taken back and repeated does not
        send the other side somewhere else.
        """
        pool = draft.picks(side.other) if kind is Kind.FINAL_BAN else self.heroes
        legal = draft.legal(kind, side, pool)  # a protected pick is not among them
        if not legal:
            return None
        table = {Kind.PRE_BAN: self.figures.preban, Kind.PICK: self.figures.pick,
                 Kind.FINAL_BAN: self.figures.ban}[kind]
        weights = [max(0.0, table.get(hero, 0.0)) for hero in legal]
        chance = random.Random(f"{self.seed}:{len(draft.actions)}")
        return chance.choices(legal, weights if any(weights) else None)[0]

    def step(self, draft: Draft) -> Action | None:
        """What the other side does now; None while it is the player's step, or at the end."""
        target = next_target(draft)
        if target is None or target.side is not Side.THEIRS:
            return None
        hero = self.choose(draft, target.kind)
        return None if hero is None else Action(target.kind, Side.THEIRS, hero)


def can_take_back(draft: Draft) -> bool:
    return any(action.side is Side.MINE for action in draft.actions)


def take_back(draft: Draft) -> Draft:
    """The player's last step, together with what the other side did after it."""
    if not can_take_back(draft):
        return draft
    while draft.actions[-1].side is not Side.MINE:
        draft = draft.undo()
    return draft.undo()


def missing_ready(roster: Mapping[str, RosterEntry], known: Iterable[str], team: int,
                  include_built: bool = False) -> int:
    """How many more heroes the player needs to fill a team with those that may be
    suggested; 0 if there are enough."""
    return max(0, team - len(eligible_hero_ids(roster, known, include_built=include_built)))


def all_owned(roster: Mapping[str, RosterEntry]) -> dict[str, RosterEntry]:
    """For practice only: every owned hero counts as Ready, except those set aside."""
    return {hero: RosterEntry(hero, Readiness.READY, speed=entry.speed)
            for hero, entry in roster.items() if not entry.unavailable}
