"""Which heroes to offer for a step while a draft is being entered.

This is a list to choose from, not advice: it only puts first what fits the typed
name, the rules and, for the player's own picks, the roster.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from draftiqe7.catalog import HeroIndex
from draftiqe7.draft.state import Action, Draft, Kind, Problem, Severity, Side
from draftiqe7.draft.unlisted import name_without_data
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
    remark: str = ""  # why it comes later in the list, or is left out of it
    fit: int = 0  # how well the typed name fits: 0 is best
    note: str = ""  # something worth knowing that holds nothing against the hero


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


def _problems(draft: Draft, target: Target, hero_id: str) -> list[Problem]:
    """What the rules say about this hero here. A correction is checked when it is made."""
    banning_no_pick = (target.kind is Kind.FINAL_BAN
                       and hero_id not in draft.picks(target.side.other))
    if target.place is not None and not banning_no_pick:
        return []
    return draft.check(Action(target.kind, target.side, hero_id))


def _without_data(draft: Draft, target: Target, index: HeroIndex) -> list[Hero]:
    """Picks that are not in the hero data. They can be banned like any other."""
    if target.kind is not Kind.FINAL_BAN:
        return []
    return [Hero(hero_id, name_without_data(hero_id), None, None, "")
            for hero_id in draft.picks(target.side.other) if hero_id not in index.ids]


def left_out(draft: Draft, target: Target | None, index: HeroIndex, text: str,
             nicknames: Mapping[str, str] | None = None) -> list[Choice]:
    """Heroes whose name fits but who cannot go here at all, each with the reason."""
    if target is None:
        return []
    turn = draft.turn()
    banning = target.kind is Kind.FINAL_BAN and (turn is None or turn.kind is Kind.FINAL_BAN)
    found = []
    for fit, hero in index.best_first(text, _without_data(draft, target, index), nicknames):
        reasons = [p.message for p in _problems(draft, target, hero.id)
                   if p.severity is Severity.BLOCKED]
        if reasons and banning and hero.id in draft.pre_banned():
            reasons.insert(0, "That hero was pre-banned.")
        if reasons:
            found.append(Choice(hero, " ".join(reasons), fit))
    return found


def common_reason(refused: list[Choice]) -> str:
    """Why a place takes no hero at all now, for example because it is not its turn."""
    reasons = Counter(choice.remark for choice in refused)
    return reasons.most_common(1)[0][0] if reasons else ""


def means_refused(found: list[Choice], refused: list[Choice]) -> bool:
    """Whether the typed name fits a hero who cannot go here better than any who can.

    Marking the next best would enter someone else, for example Angel of Light Angelica
    for a player who typed Angelica.
    """
    return bool(found and refused) and min(c.fit for c in refused) < min(c.fit for c in found)


def choices(
    draft: Draft,
    target: Target | None,
    index: HeroIndex,
    text: str,
    roster: Mapping[str, RosterEntry],
    include_built: bool = False,
    nicknames: Mapping[str, str] | None = None,
) -> list[Choice]:
    """Heroes for this place, best fit first. Those that make no sense are left out."""
    if target is None:
        return []
    found = []
    for fit, hero in index.best_first(text, _without_data(draft, target, index), nicknames):
        remark = ""
        problems = _problems(draft, target, hero.id)
        if any(problem.severity is Severity.BLOCKED for problem in problems):
            continue
        # The wrong side's turn concerns every hero alike, so it is said elsewhere.
        broken = [p for p in problems if p.severity is Severity.WARNING and p.about_hero]
        if broken:
            protected = broken[0].rule == "protected_picks"
            remark = "Protected" if protected else broken[0].brief or "Against the rules"
        if not remark and target.kind is Kind.PICK and target.side is Side.MINE:
            remark = _roster_remark(roster.get(hero.id), include_built)
        found.append((bool(remark), fit, Choice(hero, remark, fit)))
    if text.strip():  # a typed name counts more than the roster
        return [choice for _, _, choice in sorted(found, key=lambda e: (e[1], e[0]))]
    return [choice for _, _, choice in sorted(found, key=lambda e: e[0])]
