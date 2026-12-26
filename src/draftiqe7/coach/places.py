"""Where the player's four heroes stand in the fight: one in front, two between, one at the back.

Some skills name a place, and then it is certain. Everything else is a habit of players, and a
weak one: sturdy in front, fragile at the back. In World Arena the player taps the target, so
standing in front protects nobody by itself. How far players keep the habit is in docs/coach.md.

It is another matter when a skill of the opponent takes "the foremost" hero, whom nobody chooses:
then whoever the team can spare best stands there. The places count in the order of SPOTS, so when
the one in front falls, the next is hit (owner, 2026-12-25).
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from itertools import permutations

from draftiqe7.coach.field import Field, Rule, heals_or_cleanses
from draftiqe7.coach.interplay import Interplay
from draftiqe7.coach.model import Point, Spot
from draftiqe7.coach.passives import revives
from draftiqe7.coach.roles import Role, RoleReader, opening_move
from draftiqe7.coach.shape import NEEDS
from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Fact, What, Who
from draftiqe7.skills.reader import facts

SPOTS = (Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK)
CERTAIN, WANTED, LIKED = 10.0, 1.0, 0.4  # against habits, which differ by about 1 at most
# What it is worth to keep somebody the team rests on out of the way of a skill that takes the
# foremost: more than any habit, less than a skill that works only at one place.
SPARED = 3.0
NEXT = 0.4  # the same for the second in line, who is hit only once the first has fallen
CARRIES = 2.0  # what being sturdy is worth to whoever carries all the damage of the team
SETTLES = 0.2  # and where it only decides between equals
# In points beside the points of win rate the four lose without somebody: enough that nobody stands
# there whom the plan cannot do without, while anybody else can.
KEPT_OUT = 8
NAMED = 30  # the same for whoever the plan names for later: that decides before all else
TAKEN_FROM = 0.3  # what is left of a skill that works only in front, where the front is taken away
FRAGILE = 0.5  # below this place among all heroes a hero counts as fragile

_ROW = re.compile(r"\bwhen (?:the caster is )?in the (front|back) row\b")
_THERE = ((Spot.FRONT, Who.FRONT_ALLY, "foremost ally"),
          (Spot.BACK, Who.BACK_ALLY, "ally in the back row"))


@dataclass(frozen=True)
class Needs:
    """What is known of a fight beyond the skills, for whom a team can spare."""

    losses: Mapping[str, float] = field(default_factory=dict)  # what the four lose without it
    starts: str = ""  # the one of them who acts first
    counted: bool = True  # whether the plan can count on that first turn
    later: frozenset[str] = frozenset()  # whom the plan names for later


@dataclass(frozen=True)
class _Says:
    """What one skill says about one place."""

    hero: str  # whose skill it is
    spot: Spot
    worth: float  # for its own hero to stand there; below 0: better not
    text: str  # for whoever it is about
    why: str
    own: bool  # about its own hero, or else about whoever stands there


def _read(hero: Hero) -> Iterable[_Says]:
    helps: dict[Spot, list[tuple[int, _Says]]] = {}
    said = facts(hero)
    # With something for either place the hero may stand in both.
    rows = {match[1]: fact for fact in said if (match := _ROW.search(fact.if_))
            and fact.what is not What.NOTE}
    for fact in said:
        why = f"{hero.name}, skill {fact.slot}: {fact.quote}"
        if match := _ROW.search(fact.if_):
            there = Spot.FRONT if match[1] == "front" else Spot.BACK
            where = "in front" if there is Spot.FRONT else "at the back"
            if fact.what is What.NOTE:
                yield _Says(hero.id, there, -CERTAIN, f"fails {where} (skill {fact.slot})", why,
                            True)
            elif len(rows) > 1:
                yield _Says(hero.id, there, WANTED, f"gets its {fact.thing} here", why, True)
            else:
                yield _Says(hero.id, there, CERTAIN,
                            f"works only {where} (skill {fact.slot})", why, True)
            continue
        for spot, who, name in _THERE:
            if fact.who is not who and (fact.skill or name not in fact.if_):
                continue
            plain, does = _help(fact) if fact.who is who else (0, "")
            does = f"{hero.name} {does}" if does else (
                f"{hero.name} depends on who stands here (skill {fact.slot})")
            helps.setdefault(spot, []).append(
                (plain, _Says(hero.id, spot, -LIKED, does, why, False)))
    for found in helps.values():  # of several facts the one that says most
        yield max(found, key=lambda entry: entry[0])[1]


def _help(fact: Fact) -> tuple[int, str]:
    """What a skill does for the ally at a place, as far as that is plain."""
    if fact.what is What.DAMAGE_SHARE:
        return 3, "takes part of its damage"
    if fact.what in (What.BARRIER, What.LESS_DAMAGE) or fact.thing == "Immortality":
        return 2, "protects it"
    if fact.what is What.PUSH:
        return 1, "gives it Combat Readiness"
    return 0, ""


def aims_in_front(hero: Hero) -> tuple[int, str] | None:
    """The skill that hits whoever of the other team stands in front, and its sentence."""
    return next(((fact.slot, fact.quote) for fact in facts(hero)
                 if fact.who is Who.FRONT_ENEMY), None)


def takes_the_front_away(hero: Hero) -> str:
    """How a skill gets rid of the foremost enemy without killing it, however sturdy it is."""
    return next((fact.thing for fact in facts(hero) if fact.who is Who.FRONT_ENEMY
                 and fact.what is What.DEBUFF), "")


def missed(mine: tuple[Hero, ...], reader: RoleReader, interplay: Interplay | None = None,
           needs: Needs | None = None, field: Field | None = None) -> dict[str, float]:
    """How much the team would miss each of its heroes, from 0 to 1. Three things count together:
    what the counted matches say the four lose without it, the jobs only it does, and what the
    plan for this fight has in mind for it. A judgement of our own, the same as for Ban
    Protection.

    `field`: the state of this fight. A job it does not leave a hero is none, and what a hero's
    own rule keeps the opponent from ends when it is taken away."""
    needs = needs or Needs()
    roles = {hero.id: {found.role for found in reader.of(hero.id)} for hero in mine}
    least = min((needs.losses.get(hero.id, 0.0) for hero in mine), default=0.0)
    found = {}
    for hero in mine:
        others = [other for other in mine if other is not hero]
        points = sum(
            2 for need in NEEDS if roles[hero.id] & set(need.roles)
            and not any(roles[other.id] & set(need.roles) for other in others))
        jobs = [does for does in (revives, opening_move) if (
            field is None or not (field.limit if does is opening_move else field.forbidden(
                hero.id, Rule.REVIVAL)))]
        points += sum(2 for does in jobs if does(hero) and not any(map(does, others)))
        # Keeping allies alive is a job of its own: a barrier heals nobody and frees nobody. Who
        # alone does it, and whoever the plan names for later, has to be there later.
        points += KEPT_OUT * (heals_or_cleanses(hero) and not any(map(heals_or_cleanses, others)))
        points += NAMED * (hero.id in needs.later)
        # Gone before its turn, there is no start at all; one that comes second is half of that.
        points += (3 if needs.counted else 1.5) * (hero.id == needs.starts)
        # Who deals the damage is missed even beside a second one, and the one there to end the
        # fight more than a sturdy one who hits as well.
        points += 2 * (Role.DAMAGE in roles[hero.id]) or Role.BRUISER in roles[hero.id]
        if field is not None:
            points += 2 * any(loss.rule.by == hero.id and loss.points > 1
                              for one in field.theirs for loss in field.losses(one.id))
            points += KEPT_OUT * any(carry.front and carry.by == hero.id
                                     for carry in field.carries(True))
        if interplay:  # whose turn it brings; more where the start of the team rests on that
            points += sum(max((link.points for link in interplay.beside(
                hero.id, other.id, [one.id for one in mine])
                if link.points > 0 and link.owner == other.id), default=0) for other in others)
        found[hero.id] = points + needs.losses.get(hero.id, 0.0) - least
    most = max(found.values(), default=0.0)
    return {hero: points / most if most else 0.0 for hero, points in found.items()}


def sturdiness(reader: RoleReader, hero: Hero) -> float | None:
    """From 0 to 1, its place among all heroes by base Health and Defense. None: unknown."""
    ranks = [reader.rank(hero, stat) for stat in ("Health", "Defense")]
    return None if None in ranks else sum(ranks) / 2


def place(mine: tuple[Hero, ...], theirs: tuple[Hero, ...], reader: RoleReader,
          interplay: Interplay | None = None, needs: Needs | None = None,
          field: Field | None = None) -> tuple[tuple[Spot, Point], ...]:
    """The best places for four heroes, each with its reason, or an empty one. `needs`: what the
    plan has in mind for them. `field`: the state of the fight."""
    if len(mine) != len(SPOTS):
        return ()
    said = [says for hero in mine for says in _read(hero)]
    if interplay:  # whoever is soon on its turn again brings a waiting ally one each time
        said += [_Says(hero.id, Spot.FRONT, WANTED, f"each of its turns brings {other.name} one",
                       f"{other.name}, {why[:1].lower()}{why[1:]}", True)
                 for hero in mine for other in mine
                 if hero is not other and (why := interplay.leads(hero.id, other.id))]
    hits_front = [hero for hero in theirs if aims_in_front(hero)]
    gone = any(map(takes_the_front_away, hits_front))  # then being sturdy is no help
    if gone:  # a skill that works only there is no use to somebody who is taken from there
        said = [replace(says, worth=TAKEN_FROM) if says.spot is Spot.FRONT and (
            says.worth >= CERTAIN) else says for says in said]
    needed = missed(mine, reader, interplay, needs, field) if hits_front else {}
    sturdy = {hero.id: found if (found := sturdiness(reader, hero)) is not None else FRAGILE
              for hero in mine}
    habit = {hero.id: sturdy[hero.id] - (reader.rank(hero, "Attack") or 0.0) / 2 for hero in mine}
    # Two skills can ask for the same place: one takes whoever stands in front, another one makes
    # him carry the damage of the team. Then both count, each by what it does to that hero.
    carried = next((carry for carry in field.carries(True) if carry.front), None) if field else (
        None)

    def bears(hero: Hero) -> float:
        """How well it stands what the front has to bear for the others. Whether a hero can give
        that to itself no text says, so it better stands elsewhere."""
        if carried is None:
            return SETTLES * sturdy[hero.id] if gone else 0.0
        return carried.percent / 100 * CARRIES * (sturdy[hero.id] - (hero.id == carried.by))

    def worth(order: tuple[Hero, ...]) -> float:
        at = dict(zip(SPOTS, order, strict=True))
        return ((0 if gone else habit[at[Spot.FRONT].id]) - habit[at[Spot.BACK].id]
                + bears(at[Spot.FRONT])
                - SPARED * (needed.get(at[Spot.FRONT].id, 0)
                            + NEXT * needed.get(at[Spot.TOP].id, 0))
                + sum(says.worth for says in said if at[says.spot].id == says.hero))

    if carried is not None:  # what it means to stand there is known more exactly than "depends"
        said = [replace(says, text=f"takes {carried.percent:.0f}% of the damage")
                if says.hero == carried.by and says.spot is Spot.FRONT and not says.own else says
                for says in said]
    best = max(permutations(mine), key=worth)
    return tuple(
        (spot, _spared(hero, hits_front[0]) if spot is Spot.FRONT and hits_front
         and needed[hero.id] < max(needed.values())
         and not any(says.own and says.hero == hero.id and says.spot is spot
                     and says.worth >= CERTAIN for says in said)
         else _reason(spot, hero, said, sturdy))
        for spot, hero in zip(SPOTS, best, strict=True))


def _spared(hero: Hero, enemy: Hero) -> Point:
    slot, quote = aims_in_front(enemy)
    return Point(hero.id, f"easiest to spare, {enemy.name} hits the front", True,
                 f"{enemy.name}, skill {slot}: {quote}")


def _reason(spot: Spot, hero: Hero, said: list[_Says], sturdy: dict[str, float]) -> Point:
    own = [says for says in said if says.own and says.hero == hero.id
           and (says.spot is spot) == (says.worth > 0)]
    helped = [says for says in said if not says.own and says.hero != hero.id and says.spot is spot]
    if found := (*own, *helped):
        return Point(hero.id, found[0].text, True, found[0].why)
    why = ("Only a habit of many players. The opponent chooses whom to attack, so standing in "
           "front protects nobody by itself, and no skill here asks for it.")
    if spot is Spot.FRONT and sturdy[hero.id] >= FRAGILE:
        return Point(hero.id, "many put a sturdy hero here", False, why)
    if spot is Spot.BACK and sturdy[hero.id] < FRAGILE:
        return Point(hero.id, "many put a fragile hero here", False, why)
    return Point(hero.id, "")
