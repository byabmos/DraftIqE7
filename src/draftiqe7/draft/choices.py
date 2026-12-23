"""Which heroes to offer for a step while a draft is being entered.

This is a list to choose from, not advice: it only puts first what fits the typed
name, the rules and, for the player's own picks, the roster.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from draftiqe7.catalog import HeroIndex
from draftiqe7.draft.state import Action, Draft, Kind, Severity, Side
from draftiqe7.models.hero import Hero
from draftiqe7.roster import RosterEntry, is_eligible


@dataclass(frozen=True)
class Target:
    """The place the next hero goes to."""

    kind: Kind
    side: Side
    place: int | None = None  # a step already entered that is being corrected


@dataclass(frozen=True)
class Choice:
    hero: Hero
    remark: str = ""  # why it comes later in the list, if it does


def next_target(draft: Draft) -> Target | None:
    """Where the next hero belongs by the rules, or None when the draft is finished."""
    turn = draft.turn()
    if turn is None:
        return None
    if turn.side is not None:
        return Target(turn.kind, turn.side)
    # Both sides act at once here. The player's own choice is known first.
    if turn.kind is Kind.PRE_BAN:
        allowed = draft.rules.pre_bans(draft.league).value or 0
    else:
        allowed = draft.rules["final_bans"].value or 0
    mine = len(draft.chosen(turn.kind, Side.MINE))
    return Target(turn.kind, Side.MINE if mine < allowed else Side.THEIRS)


def _roster_remark(entry: RosterEntry | None, include_built: bool) -> str:
    if entry is None:
        return "Not owned"
    if entry.unavailable:
        return "Unavailable"
    return "" if is_eligible(entry, include_built=include_built) else "Not ready"


def choices(
    draft: Draft,
    target: Target | None,
    index: HeroIndex,
    text: str,
    roster: Mapping[str, RosterEntry],
    include_built: bool = False,
) -> list[Choice]:
    """Heroes for this place, best fit first. Those that make no sense are left out."""
    if target is None:
        return []
    found = []
    for fit, hero in index.best_first(text):
        remark = ""
        if target.kind is Kind.FINAL_BAN and hero.id not in draft.picks(target.side.other):
            continue
        if target.place is None:
            problems = draft.check(Action(target.kind, target.side, hero.id))
            if any(problem.severity is Severity.BLOCKED for problem in problems):
                continue
            # The wrong side's turn concerns every hero alike, so it is said elsewhere.
            broken = [p for p in problems
                      if p.severity is Severity.WARNING and p.about_hero]
            if broken:
                protected = broken[0].rule == "protected_picks"
                remark = "Protected" if protected else "Against the rules"
        if not remark and target.kind is Kind.PICK and target.side is Side.MINE:
            remark = _roster_remark(roster.get(hero.id), include_built)
        found.append((bool(remark), fit, Choice(hero, remark)))
    if text.strip():  # a typed name counts more than the roster
        return [choice for _, _, choice in sorted(found, key=lambda e: (e[1], e[0]))]
    return [choice for _, _, choice in sorted(found, key=lambda e: e[0])]
