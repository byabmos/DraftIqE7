"""Where the player's four heroes stand in the fight: one in front, two between, one at the back.

Some skills name a place, and then it is certain. Everything else is a habit of players, and a
weak one: sturdy in front, fragile at the back. In World Arena the player taps the target, so
standing in front protects nobody by itself. Nothing tells the upper place from the lower one, so
nothing is said about them. How far players keep the habit is in docs/coach.md.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import permutations

from draftiqe7.coach.model import Point, Spot
from draftiqe7.coach.passives import sentences
from draftiqe7.coach.roles import Role, RoleReader
from draftiqe7.models.hero import Hero

SPOTS = (Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK)
CERTAIN, WANTED, LIKED = 10.0, 1.0, 0.4  # against habits, which differ by about 1 at most
FRAGILE = 0.5  # below this place among all heroes a hero counts as fragile

_ONLY_THERE = re.compile(
    r"\bwhen the caster is in the (front|back) row, (?:grants|gains|activates)")
_NOT_THERE = re.compile(
    r"\bwhen the caster is in the (front|back) row, the effect is not activated")
_EITHER = re.compile(r"\bwhen in the front row, grants ([\w ]+?), and when in the back row, "
                     r"grants ([\w ]+)")
_ALLY_THERE = re.compile(r"\b(foremost ally|ally in the back row)\b")
_AIMED_IN_FRONT = re.compile(r"\bforemost enemy\b")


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
    for skill, quote, text in sentences(hero):
        why = f"{hero.name}, skill {skill.slot}: {quote}"
        if match := _NOT_THERE.search(text):
            there = Spot.FRONT if match[1] == "front" else Spot.BACK
            where = "in front" if there is Spot.FRONT else "at the back"
            yield _Says(hero.id, there, -CERTAIN, f"fails {where} (skill {skill.slot})", why,
                        True)
        elif match := _ONLY_THERE.search(text):
            there = Spot.FRONT if match[1] == "front" else Spot.BACK
            where = "in front" if there is Spot.FRONT else "at the back"
            yield _Says(hero.id, there, CERTAIN, f"works only {where} (skill {skill.slot})", why,
                        True)
        elif match := _EITHER.search(text):
            yield _Says(hero.id, Spot.FRONT, WANTED, f"gets its {match[1]} here", why, True)
            yield _Says(hero.id, Spot.BACK, WANTED, f"gets its {match[2]} here", why, True)
        elif match := _ALLY_THERE.search(text):
            there = Spot.FRONT if match[1] == "foremost ally" else Spot.BACK
            plain, does = _help(text)
            does = f"{hero.name} {does}" if does else (
                f"{hero.name} depends on who stands here (skill {skill.slot})")
            helps.setdefault(there, []).append(
                (plain, _Says(hero.id, there, -LIKED, does, why, False)))
    for found in helps.values():  # of several sentences the one that says most
        yield max(found, key=lambda entry: entry[0])[1]


def _help(text: str) -> tuple[int, str]:
    """What a skill does for the ally at a place, as far as its words are plain."""
    if re.search(r"\bin their place\b", text):
        return 3, "takes part of its damage"
    if re.search(r"\bgrant\w* (?:immortality|a barrier)\b|\bimmortality\b|"
                 r"\bdecreases damage suffered\b", text):
        return 2, "protects it"
    if re.search(r"\bincreas\w* combat readiness of [^.]*\b(?:foremost ally|back row)", text):
        return 1, "gives it Combat Readiness"
    return 0, ""


def aims_in_front(hero: Hero) -> tuple[int, str] | None:
    """The skill that hits whoever of the other team stands in front, and its sentence."""
    return next(((skill.slot, quote) for skill, quote, text in sentences(hero)
                 if _AIMED_IN_FRONT.search(text)), None)


def sturdiness(reader: RoleReader, hero: Hero) -> float | None:
    """From 0 to 1, its place among all heroes by base Health and Defense. None: unknown."""
    ranks = [reader.rank(hero, stat) for stat in ("Health", "Defense")]
    return None if None in ranks else sum(ranks) / 2


def place(mine: tuple[Hero, ...], theirs: tuple[Hero, ...], reader: RoleReader
          ) -> tuple[tuple[Spot, Point], ...]:
    """The best places for four heroes, each with its reason, or an empty one."""
    if len(mine) != len(SPOTS):
        return ()
    said = [says for hero in mine for says in _read(hero)]
    front_is_hit = any(map(aims_in_front, theirs))
    sturdy = {hero.id: found if (found := sturdiness(reader, hero)) is not None else FRAGILE
              for hero in mine}
    habit = {hero.id: sturdy[hero.id] - (reader.rank(hero, "Attack") or 0.0) / 2 for hero in mine}
    opens = {hero.id for hero in mine if any(f.role is Role.OPENER for f in reader.of(hero.id))}

    def worth(order: tuple[Hero, ...]) -> float:
        at = dict(zip(SPOTS, order, strict=True))
        return (habit[at[Spot.FRONT].id] - habit[at[Spot.BACK].id]
                # Whoever is hit first should not be the one who has to act first.
                - LIKED * (front_is_hit and at[Spot.FRONT].id in opens)
                + sum(says.worth for says in said if at[says.spot].id == says.hero))

    best = max(permutations(mine), key=worth)
    return tuple((spot, _reason(spot, hero, said, sturdy))
                 for spot, hero in zip(SPOTS, best, strict=True))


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
