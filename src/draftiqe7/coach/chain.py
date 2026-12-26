"""How a hero begins, and who of a team gets a turn from whom.

Openings: what the skill texts decide, and what sources report (knowledge/openings.py), kept
apart. Sequences: the first turns of one team, played through on a `Board`.

What is not in the texts is not denied: they lack artifacts and sets, and some lack the last
awakening. So nothing here says that a hero has no Extra Turn. See docs/chains.md.
"""

import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum

from draftiqe7.calc.formulas import START
from draftiqe7.coach.board import (
    FULL,
    OWN,
    Board,
    Does,
    Event,
    Read,
    Step,
    attacks,
    buff_name,
    chosen,
    is_buff,
    read_of,
    starts_with,
    wanted_buff,
)
from draftiqe7.knowledge.openings import Cost, Opening, Openings, shipped
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import reading

ACTIONS = 5  # how many turns of the start are told


class Known(StrEnum):
    TEXT = "the skill texts decide it"
    ONLY = "no other skill is known to be ready"
    REVIEWED = "several sources say so"
    REPORTED = "one source says so"


@dataclass(frozen=True)
class First:
    """One of the first actions of a hero."""

    slot: int
    known: Known
    why: str
    soulburn: bool = False
    extra: bool = False  # it acts again right away


@dataclass(frozen=True)
class Begins:
    steps: tuple[First, ...]
    open: str = ""  # what nothing known decides, in words
    sources: tuple[str, ...] = ()  # the addresses, if the order was read somewhere


@dataclass(frozen=True)
class Turn:
    hero: str
    slot: int  # 0: open which skill
    by: Step | None = None  # what brought it its turn; None for the first
    extra: bool = False  # it acts again after this


@dataclass(frozen=True)
class Sequence:
    turns: tuple[Turn, ...]
    known: bool  # whether the Speeds decide who begins

    @property
    def helped(self) -> tuple[Turn, ...]:
        """Those another hero of the team brought their turn."""
        return tuple(turn for turn in self.turns if turn.by)


# How a hero begins

def _waits_first(read: Read, slot: int) -> str:
    """The sentence that starts the skill on cooldown, or nothing."""
    noted = next((fact.quote for fact in read.active.get(slot, ())
                  if fact.what is What.NOTE and "starts with its cooldown" in fact.thing), "")
    # Also where the rest of the sentence is not understood.
    return noted or next((unread.quote for unread in reading(read.hero).unread
                          if unread.slot == slot and _ON_COOLDOWN.search(unread.quote)), "")


_ON_COOLDOWN = re.compile(r"\bbegins the first battle with (?:a )?full skill cooldown",
                          re.IGNORECASE)


_COST = re.compile(r"\(-(\d+) souls?\)", re.IGNORECASE)
_FREE = re.compile(r"\binstead of soul\b", re.IGNORECASE)


def _burns(read: Read, soul: int) -> Iterator[tuple[int, str]]:
    """Soulburns that give an Extra Turn and can be paid for at the very start."""
    free = next((fact for found in read.waits.get(When.USES_SKILL, ()) for fact in found
                 if fact.what is What.EXTRA_TURN and "soulburn" in fact.if_
                 and _FREE.search(fact.quote)), None)
    for skill in reversed(read.hero.skills or ()):
        text = skill.soulburn or ""
        cost = _COST.search(text)
        if not cost or skill.slot > 1 and not skill.cooldown:
            continue
        if free:
            yield skill.slot, free.quote
        elif int(cost[1]) <= soul and "extra turn" in text.casefold():
            yield skill.slot, f"Soulburn: {text}"


def opening(hero: Hero, soul: int | None = 0, known: Openings | None = None) -> Begins:
    """In which order a hero uses its skills at the start, as far as it is known.

    `soul`: how much there is to begin with, 0 as long as no Warfare Rule gives any; None where
    nobody uses a Soulburn, as in the Arena. What several sources say comes first. Of the texts
    only what decides something counts: a skill that gives an Extra Turn costs none, so it comes
    before the others, and so does one that brings the state another one asks for. What a single
    source says fills only what is open then.
    """
    known = known or shipped()
    said = known.of(hero.id)
    if said and soul is None and any(burn for _, burn in said.order):
        said = None
    if said and said.reviewed:
        return _as_read(said)
    found = _worked_out(hero, soul, known)
    if said and not found.steps:
        return _as_read(said)
    cases = [f"{one.when}, {'sources say' if one.reviewed else 'one source says'}, it begins with "
             f"skill {one.order[0][0]}" for one in known.cases(hero.id)]
    return replace(found, open="; ".join(filter(None, (found.open, *cases))))


def _as_read(said: Opening) -> Begins:
    how = Known.REVIEWED if said.reviewed else Known.REPORTED
    return Begins(tuple(First(slot, how, said.why, burn) for slot, burn in said.order),
                  sources=tuple(source.url for source in said.sources))


def _worked_out(hero: Hero, soul: int | None, known: Openings) -> Begins:
    read = read_of(hero)
    ready, waits, costs = [], [], []
    for skill in hero.skills or ():
        if not chosen(read, skill):
            continue
        if _waits_first(read, skill.slot):
            waits.append(skill.slot)
        elif skill.cooldown:
            ready.append(skill.slot)
        elif (cost := known.cost(hero.id, skill.slot)) and cost.reviewed and (
                cost.amount <= starts_with(read, cost.resource)):
            ready.append(skill.slot)
        else:
            costs.append(_priced(skill.slot, cost))
    again = {slot: fact for slot in ready if (fact := _again(read, slot))}
    steps: list[First] = []
    burns = list(_burns(read, soul)) if soul is not None else []
    if len(burns) == 1 or burns and burns[0][0] in ready:
        slot, why = burns[0]
        steps.append(First(slot, Known.TEXT, why, soulburn=True, extra=True))
        ready = [one for one in ready if one != slot]
        again.pop(slot, None)
    if len(again) == 1:
        (slot, fact), = again.items()
        steps.append(First(slot, Known.TEXT, fact.quote, extra=True))
        ready.remove(slot)
    elif not again and len(ready) > 1 and (pair := _prepares(read, ready)):
        slot, fact = pair
        steps.append(First(slot, Known.TEXT, fact.quote))
        ready.remove(slot)
    if len(ready) == 1:
        steps.append(First(ready[0], Known.ONLY, _said(read, ready[0])))
        ready = []
    return Begins(tuple(steps), _left_open(ready, waits, costs, bool(steps)))


def _priced(slot: int, cost: Cost | None) -> str:
    if cost is None:
        return f"what skill {slot} costs is not known"
    price = f"costs {cost.amount} {cost.resource}" if cost.resource else (
        "has a cooldown and costs nothing")
    return f"skill {slot} {price}" + ("" if cost.reviewed else ", one source says")


def _left_open(ready: list[int], waits: list[int], costs: list[str], begun: bool) -> str:
    said = []
    if len(ready) > 1:
        said.append(f"which of its skills {' and '.join(map(str, ready))} comes first")
    if waits:
        said.append(f"when skill {waits[0]} is ready: it starts on cooldown, unless its gear "
                    "changes that")
    said += costs
    if not said and not begun:
        said.append("with what it begins")
    return "; ".join(said)


def _said(read: Read, slot: int) -> str:
    return next((fact.quote for fact in read.active.get(slot, ())), "")


def _again(read: Read, slot: int) -> Fact | None:
    """The fact that gives the hero another turn after this skill, right at the start."""
    alone = Board((read.hero,), ())
    return next((fact for fact in read.active[slot] if fact.what is What.EXTRA_TURN
                 and fact.who is Who.SELF and fact.chance is None
                 and alone.holds(fact, read, Event(When.USE, read.id, slot)) == ()), None)


def _prepares(read: Read, ready: list[int]) -> tuple[int, Fact] | None:
    """A skill that attacks nobody and gives the hero what another one asks for."""
    for slot in ready:
        if attacks(read, slot) is not False:
            continue
        for fact in read.active[slot]:
            if is_buff(fact) and fact.who in (Who.SELF, Who.ALLIES) and any(
                    wanted_buff(part) == buff_name(fact) for other in ready if other != slot
                    for asked in read.active[other] for part in asked.if_.split(", ")):
                return slot, fact
    return None


# Who gets a turn from whom

def after(actor: str, slot: int, team: tuple[Hero, ...], enemies: tuple[Hero, ...] = ()
          ) -> tuple[Step, ...]:
    """What it sets off in everybody when `actor`, one of `team`, uses this skill at the start,
    the next answers included."""
    board = Board(team, enemies)
    board.use(actor, slot)
    return tuple(board.steps)


def ahead(team: Iterable[Hero]) -> dict[str, float]:
    """The Combat Readiness each of a team starts with by a skill, beyond chance."""
    return {hero: min(FULL, amount) for hero, amount in Board(tuple(team), ()).ahead.items()}


def begins_first(team: Iterable[Hero], speeds: Mapping[str, float]) -> str:
    """Who of one team is certain to act first, by the Speeds and what they start ahead with.
    Empty if a Speed is missing or two are too close."""
    team = tuple(team)
    if not team or any(not speeds.get(hero.id) for hero in team):
        return ""
    start = ahead(team)
    ways = {hero.id: (FULL - start.get(hero.id, 0)) / speeds[hero.id] for hero in team}
    first = min(ways, key=ways.get)
    # Everybody may start up to 5% further by chance.
    luck = {hero: START * FULL / speeds[hero] for hero in ways}
    return first if all(ways[first] < ways[hero] - luck[hero]
                        for hero in ways if hero != first) else ""


def sequence(team: tuple[Hero, ...], enemies: tuple[Hero, ...] = (),
             speeds: Mapping[str, float] | None = None, soul: int | None = 0,
             known: Openings | None = None) -> Sequence | None:
    """The likely start of one team: who begins, and who gets a turn from that.

    It is told from a hero whose first skill brings another one its turn: from whoever is
    certain to begin, if that is such a hero. None if there is none."""
    first = begins_first(team, speeds or {})
    ways = [Sequence(_play(hero.id, team, enemies, soul, known), hero.id == first)
            for hero in team]
    return max((one for one in ways if one.helped),
               key=lambda one: (one.known, len(one.helped), -len(one.turns)), default=None)


def first_helped(found: Sequence | None) -> tuple[str, str] | None:
    """Who brings whom a turn first of all, or nobody."""
    if found is None or not found.helped:
        return None
    turn = found.helped[0]
    return found.turns[found.turns.index(turn) - 1].hero, turn.hero


def _play(first: str, team: tuple[Hero, ...], enemies: tuple[Hero, ...], soul: int | None,
          known: Openings | None) -> tuple[Turn, ...]:
    board = Board(team, enemies)
    left = {hero.id: list(opening(hero, soul, known).steps) for hero in team}
    turns: list[Turn] = []
    waiting: list[tuple[str, Step | None]] = [(first, None)]
    while waiting and len(turns) < ACTIONS:
        hero, by = waiting.pop(0)
        step = left[hero].pop(0) if left[hero] else None
        if step is None:
            turns.append(Turn(hero, 0, by))
            continue  # which skill is open, so what follows is not known either
        board.use(hero, step.slot)
        extra = step.soulburn or any(one.hero == hero and one.does is Does.EXTRA_TURN and one.sure
                                     for one in board.steps)
        turns.append(Turn(hero, step.slot, by, extra))
        if extra and left[hero]:
            waiting.insert(0, (hero, None))
        for one in board.steps:
            if one.hero != hero and board.side[one.hero] == OWN and one.does in (
                    Does.ACTS, Does.EXTRA_TURN) and not one.needs and one.chance is None and all(
                    one.hero != waits for waits, _ in waiting):
                waiting.append((one.hero, one))
    return tuple(turns)


# In words

def begun(found: Begins) -> str:
    """The first skills of a hero in words, where more than habit decides their order."""
    if len(found.steps) < 2 or found.steps[0].known is Known.ONLY:
        return ""
    said = [f"skill {step.slot}" + (" with a Soulburn" if step.soulburn else "") + (
        " and an Extra Turn" if step.extra else "") for step in found.steps]
    by = ", one source says" if found.steps[0].known is Known.REPORTED else ""
    return f"It begins with {', then '.join(said)}{by}."


def told(found: Sequence, name: Callable[[str], str]) -> str:
    """The start of a team in one or two short sentences, or nothing if nobody helps another."""
    said, before = [], None
    for n, turn in enumerate(found.turns):
        then = f"skill {turn.slot}" if turn.slot else ""
        if turn.extra:
            then += " and an Extra Turn"
        if turn.by:
            how = ("can act right after" if turn.by.every else "acts right after"
                   ) if turn.by.does is Does.ACTS else "gets an Extra Turn"
            lead = f"If skill {before.slot} of {name(before.hero)} lands, " if turn.by.lands else (
                f"After skill {before.slot} of {name(before.hero)}, ")
            said.append(f"{lead}{name(turn.hero)} {how}{': ' + then if then else ''}.")
        if turn.slot:
            before = turn
    return " ".join(said)
