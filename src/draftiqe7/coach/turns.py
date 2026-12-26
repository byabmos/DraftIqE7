"""The order of the first turns, as far as anybody can know it.

My Speeds are known, theirs are not: only how others usually build the same hero, as a range and
never as one number. So there are three answers: you first, they first, or open. Counted in are
the head start some skills give, the limit one hero can set for all others (coach/field.py), and
that everybody starts with 0 to 5% Combat Readiness by chance.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from draftiqe7.coach.battle import certainly_faster, either
from draftiqe7.coach.board import FULL
from draftiqe7.coach.builds import Builds, Faster
from draftiqe7.coach.chain import Known, ahead, opening
from draftiqe7.coach.field import Field
from draftiqe7.coach.roles import opening_move
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, What, When, Who
from draftiqe7.skills.reader import facts, reading

PROBABLY = 0.75  # from here on it is said that one side moves first; below 1 - this the other


class First(StrEnum):
    YOU = "you first"
    THEY = "they first"
    OPEN = "open"
    UNKNOWN = "not known"  # not enough is known to say even that it is open


@dataclass(frozen=True)
class Turns:
    first: First
    mine: tuple[str, ...] = ()  # my fastest; several if they are too close to tell
    rival: str = ""  # of theirs, whoever most probably moves before mine
    faster: tuple[Faster, ...] = ()  # the figures about theirs, the fastest first
    limited: str = ""  # who keeps all others slower
    odds: float | None = None  # how probably mine moves first; None if it is not known

    @property
    def may_open(self) -> str:
        """The one of theirs whose opening I have to reckon with, or nobody."""
        return "" if self.first is First.YOU else self.rival


def _way(speed: float, start: float) -> float:
    """What is left to go before the first turn, in turns of somebody with Speed 1."""
    return max(1.0, FULL - start) / speed


def order(field: Field, speeds: Mapping[str, int | None], builds: Builds | None) -> Turns:
    """Who probably takes the first turn. `speeds`: those of mine, as far as they are entered."""
    limit = field.limit
    theirs = [hero.id for hero in field.theirs]
    start = ahead(field.mine) | ahead(field.theirs)
    if limit is not None:
        return _limited(field, limit.by, limit.percent, start)
    known = {hero.id: float(speeds[hero.id]) for hero in field.mine if speeds.get(hero.id)}
    if not known or len(known) < len(field.mine):
        return Turns(First.UNKNOWN)
    ways = {hero: _way(speed, start.get(hero, 0)) for hero, speed in known.items()}
    best = min(ways.values())
    mine = tuple(sorted((hero for hero, way in ways.items()
                         if not certainly_faster(1 / best, 1 / way)), key=ways.get))
    found, silent = [], []
    for enemy in theirs:
        # Whoever starts ahead needs less Speed to be there first.
        needed = max(1.0, FULL - start.get(enemy, 0)) / best
        faster = builds.faster(round(needed), enemy) if builds else None
        (found if faster else silent).append(faster or enemy)
    found.sort(key=lambda one: (-one.least, -one.most, one.enemy))
    if not found:
        # Nothing is known of their Speed; who starts far ahead is named all the same.
        lead = max(theirs, key=lambda hero: start.get(hero, 0), default="")
        return Turns(First.UNKNOWN, mine, lead if start.get(lead) else "")
    least = most = 1.0
    for one in found:
        least, most = least * (1 - one.most), most * (1 - one.least)
    if silent:
        least = 0.0
    first = (First.THEY if most <= 1 - PROBABLY else First.YOU if least >= PROBABLY
             else First.OPEN)
    return Turns(first, mine, max(found, key=lambda one: (one.least + one.most, one.enemy)).enemy,
                 tuple(found), odds=(least + most) / 2)


def _limited(field: Field, by: str, percent: float, start: Mapping[str, float]) -> Turns:
    """Everybody else is held to a part of one hero's Speed, whatever the Speed is. Only who
    starts far enough ahead still comes before it."""
    held = {hero: _way(percent / 100, start.get(hero, 0)) for hero in field.own if hero != by}
    sooner = [hero for hero, way in held.items() if way < _way(1.0, start.get(by, 0))]
    first = min(sooner, key=held.get, default=by)
    mine = (first,) if field.own[first] else ()
    return Turns(First.YOU if mine else First.THEY, mine, "" if mine else first, limited=by)


# What an opening does, in a few words

_STOP = {"Stun": "stuns", "Sleep": "puts to sleep", "Silence": "silences", "Fear": "frightens",
         "Provoke": "provokes", "Immobilize": "immobilizes", "Freeze": "freezes",
         "Detain": "takes out", "Seal": "seals", "Redirected Provoke": "provokes"}


def _does(fact: Fact) -> tuple[int, str]:
    """How much one effect matters to whoever suffers it, and its word."""
    if fact.what is What.DEBUFF:
        return (9, _STOP[fact.thing]) if fact.thing in _STOP else (0, "")
    if fact.what is What.STRIP:
        return 7, "strips"
    if fact.what is What.COOLDOWN_UP:
        return 6, "delays the skills of"
    if fact.what is What.PUSH_BACK:
        return 5, "pushes back"
    if fact.what is What.ATTACK:
        return 2, "hits"
    return 0, ""


def effect_of(hero: Hero, slot: int, whose: str = "your") -> str:
    """What a skill does to the other team: "strips and silences one of yours"."""
    words: dict[str, int] = {}
    reach = Who.ENEMY
    for fact in facts(hero):
        if fact.slot != slot or fact.when is not When.USE or not fact.who.hostile or fact.skill:
            continue
        weight, word = _does(fact)
        if not weight:
            continue
        words[word] = max(weight, words.get(word, 0))
        if fact.who in (Who.ENEMIES, Who.FRONT_ENEMY):
            reach = fact.who
    for unread in reading(hero).unread:
        if unread.slot == slot and unread.quote.startswith("Attacks all enemies"):
            words["hits"], reach = 2, Who.ENEMIES
            if "unable to be buffed" in unread.quote:
                words["blocks the buffs of"] = 6
    chosen = sorted(words, key=lambda word: -words[word])[:2]
    if not chosen:
        return ""
    if len(chosen) > 1 and "hits" in chosen:
        chosen.remove("hits")  # it goes without saying beside something worse
    said = " and ".join(sorted(chosen, key=lambda word: word != "strips"))
    all_of, one_of = ("your whole team", "one of yours") if whose == "your" else (
        "all of them", "one of them")
    front = "your front hero" if whose == "your" else "the hero in front"
    return f"{said} " + (all_of if reach is Who.ENEMIES else front if (
        reach is Who.FRONT_ENEMY) else one_of)


@dataclass(frozen=True)
class Opens:
    """How a hero begins: the skill that matters, and what it does."""

    hero: str
    slot: int = 0
    does: str = ""
    why: str = ""
    then: str = ""  # its next skill, where a first one only gives it an Extra Turn


def opens(hero: Hero, soul: int | None = 0, whose: str = "your") -> Opens:
    """The skill of a hero's opening that the other team feels first."""
    steps = opening(hero, soul).steps
    move = opening_move(hero)
    slots = [step.slot for step in steps] or ([move[0]] if move else [])
    for step in slots:
        if does := effect_of(hero, step, whose):
            why = next((one.why for one in steps if one.slot == step), "") or next(
                (fact.quote for fact in facts(hero) if fact.slot == step), "")
            sure = not steps or steps[0].known is not Known.REPORTED
            return Opens(hero.id, step, does, f"Skill {step}: {why}" + (
                "" if sure else " One source says that it begins so."))
    return Opens(hero.id)


def told(turns: Turns, field: Field) -> str:
    """Who moves first, in one short sentence."""
    twice = {hero.name for hero in field.mine} & {hero.name for hero in field.theirs}

    def name(hero: str, whose: str) -> str:
        known = field.heroes[hero].name
        return f"{whose} {known}" if known in twice else known

    mine = either(name(hero, "your") for hero in turns.mine[:2])
    others = mine.replace(" or ", ", ").removeprefix("your ")  # one more "or" follows
    rival = name(turns.rival, "their") if turns.rival else ""
    if turns.limited:
        by, own = field.heroes[turns.limited].name, field.own[turns.limited]
        first = turns.rival or next(iter(turns.mine), "")
        said = f"{by} keeps everybody else slower" + (
            f", so {'yours' if own else 'it'} probably moves first." if first == turns.limited
            else f", but {field.heroes[first].name} starts so far ahead that it probably moves "
            "first.")
    elif turns.first is First.YOU:
        said = f"You probably move first: {mine}."
    elif turns.first is First.THEY:
        said = f"They probably move first: {rival} before your {mine.removeprefix('your ')}."
    elif turns.first is First.OPEN:
        said = f"Open who moves first: your {others} or {rival}."
    else:
        said = "" if not mine else f"Of your four, {mine} moves first" + (
            ": too close to tell." if len(turns.mine) > 1 else ".")
        if rival:
            said = f"{said} {rival} starts ahead of its Speed.".strip()
    return said[:1].upper() + said[1:]
