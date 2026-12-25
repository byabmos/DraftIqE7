"""The final stats of a hero: base stats, six pieces, sets, and what else the import tells.

The order of the sum is that of the players' calculator the import comes from. Its stated values
are the proof: tools/gear_check.py compares both. A share always counts on the hero's own base
value, never on what flat numbers have added.
"""

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum

from draftiqe7.account.model import AccountHero, GearPiece, Stat, Substat
from draftiqe7.gear.sets import SetBonus, complete, unknown
from draftiqe7.models.hero import ExclusiveEquipment, Hero

ALMOST = 1e-6  # so that 249.99999999 is 250, as the sum is meant


class Value(StrEnum):
    """The stats the hero window of the game shows, in the order used for sums."""

    ATTACK = "Attack"
    HEALTH = "Health"
    DEFENSE = "Defense"
    SPEED = "Speed"
    CRITICAL_CHANCE = "Critical Hit Chance"
    CRITICAL_DAMAGE = "Critical Hit Damage"
    EFFECTIVENESS = "Effectiveness"
    RESISTANCE = "Effect Resistance"


VALUES = tuple(Value)
PERCENT = frozenset(VALUES[4:])  # these are points of percent, the others plain numbers
# What a line on a piece adds to: the stat, and whether as a share of the hero's base value.
LINES: Mapping[Stat, tuple[Value, bool]] = {
    Stat.ATTACK: (Value.ATTACK, False), Stat.ATTACK_PERCENT: (Value.ATTACK, True),
    Stat.HEALTH: (Value.HEALTH, False), Stat.HEALTH_PERCENT: (Value.HEALTH, True),
    Stat.DEFENSE: (Value.DEFENSE, False), Stat.DEFENSE_PERCENT: (Value.DEFENSE, True),
    Stat.SPEED: (Value.SPEED, False),
    Stat.CRITICAL_CHANCE: (Value.CRITICAL_CHANCE, False),
    Stat.CRITICAL_DAMAGE: (Value.CRITICAL_DAMAGE, False),
    Stat.EFFECTIVENESS: (Value.EFFECTIVENESS, False),
    Stat.EFFECT_RESISTANCE: (Value.RESISTANCE, False),
}


@dataclass(frozen=True)
class Bonus:
    """What counts whatever gear is worn: imprint, Exclusive Equipment, artifact."""

    value: Value
    amount: float
    share: bool
    source: str


@dataclass(frozen=True)
class Base:
    """A hero without gear."""

    values: Mapping[Value, float]
    bonuses: tuple[Bonus, ...] = ()
    not_counted: tuple[str, ...] = ()  # what the import has but cannot be calculated

    def start(self) -> tuple[float, ...]:
        """The stats without any gear, in the order of VALUES."""
        found = dict(self.values)
        for bonus in self.bonuses:
            found[bonus.value] += (bonus.amount / 100 * self.values[bonus.value] if bonus.share
                                   else bonus.amount)
        return tuple(found[value] for value in VALUES)


@dataclass(frozen=True)
class Final:
    """The stats with gear, before rounding, and what could not be counted."""

    values: Mapping[Value, float]
    damage: float = 0.0  # share more damage from sets
    sets: tuple[tuple[SetBonus, int], ...] = ()
    not_counted: tuple[str, ...] = field(default=())

    def __getitem__(self, value: Value) -> int:
        """As the game shows it: whole, rounded down."""
        return whole(self.values[value])


def whole(number: float) -> int:
    return math.floor(number + ALMOST)


def base_of(hero: Hero) -> dict[Value, float] | None:
    """The base stats of the hero data (six stars, fully awakened), or None if one is missing."""
    known = {name.removeprefix("Sample ").removesuffix(" %"): value
             for name, value in hero.stats or ()}
    if any(value.value not in known for value in VALUES[:4]):
        return None
    usual = {Value.CRITICAL_CHANCE: 15.0, Value.CRITICAL_DAMAGE: 150.0}
    return {value: float(known.get(value.value, usual.get(value, 0.0))) for value in VALUES}


# Imprint, Exclusive Equipment and artifact

_NAMES = {value.value: value for value in VALUES} | {"Crit Rate": Value.CRITICAL_CHANCE}
_GRADE = re.compile(r"\b(?:D|C|B|A|S|SS|SSS) ([0-9.]+)(%?)")
_SHARED = VALUES[:3]  # only of these can a percentage be a share of the base value


def imprint_bonus(hero: Hero, amount: str | None) -> Bonus | None:
    """The kind of the imprint number of an import. The file gives only the number; the hero data
    says which stat this hero's own imprint raises, and the number must be one of its grades."""
    if amount is None:
        return None
    for text in hero.imprints or ():
        kind, _, rest = text.partition(": ")
        if kind != "Concentration":
            continue
        name = re.split(r" (?:D|C|B|A|S|SS|SSS) [0-9]", rest)[0]
        value = _NAMES.get(name.removeprefix("Sample "))
        for number, percent in _GRADE.findall(rest):
            if value and abs(float(number) - float(amount)) < 0.01:
                return Bonus(value, float(amount), bool(percent) and value in _SHARED, "imprint")
    return None


def equipment_bonus(equipment: ExclusiveEquipment | None, amount: str | None) -> Bonus | None:
    """The same for Exclusive Equipment, whose first option names the stat."""
    if amount is None or equipment is None or not equipment.options:
        return None
    name, _, rest = equipment.options[0].partition(":")
    value = _NAMES.get(name.removesuffix(" %").removeprefix("Sample "))
    numbers = [float(number) for number in re.findall(r"[0-9.]*[0-9]", rest)]
    # The upper end may be missing in the source. It is twice the lower one, never more.
    if value is None or not numbers or float(amount) > max(max(numbers), 2 * min(numbers)):
        return None
    return Bonus(value, float(amount), "%" in rest and value in _SHARED, "Exclusive Equipment")


def artifact_bonuses(attack: float, health: float, level: int) -> tuple[Bonus, ...]:
    """What an artifact adds by its level, from its values at level 0: at level 30 it is 13 times
    as much. The hero data does not have these values yet."""
    times = 1 + 12 * level / 30
    return tuple(Bonus(value, amount * times, False, "artifact")
                 for value, amount in ((Value.ATTACK, attack), (Value.HEALTH, health)) if amount)


def base_with_import(hero: Hero, entry: AccountHero, equipment: ExclusiveEquipment | None = None,
                     artifacts: Mapping[str, tuple[float, float]] | None = None) -> Base | None:
    """A hero of the import without its gear. What cannot be told is listed, not guessed."""
    values = base_of(hero)
    if values is None:
        return None
    bonuses, missing = [], []
    for found, amount, what in (
            (imprint_bonus(hero, entry.imprint), entry.imprint, "its imprint"),
            (equipment_bonus(equipment, entry.equipment_value), entry.equipment_value,
             "its Exclusive Equipment")):
        if found:
            bonuses.append(found)
        elif amount is not None and float(amount):
            missing.append(f"{what}: which stat it raises is not known")
    if entry.artifact is not None:
        own = (artifacts or {}).get(entry.artifact)
        if own is None or entry.artifact_level is None:
            missing.append("Attack and Health of its artifact: not in the hero data")
        else:
            bonuses.extend(artifact_bonuses(*own, entry.artifact_level))
    return Base(values, tuple(bonuses), tuple(missing))


# Gear

def piece_adds(piece: GearPiece, base: Mapping[Value, float]) -> tuple[float, ...]:
    """What one piece adds for a hero with these base stats, in the order of VALUES."""
    found = dict.fromkeys(VALUES, 0.0)
    for stat, amount in ((piece.main_stat, piece.main_value),
                         *((sub.stat, sub.value) for sub in piece.substats)):
        if stat is None or amount is None:
            continue
        value, share = LINES[stat]
        found[value] += amount / 100 * base[value] if share else amount
    return tuple(found.values())


def set_adds(worn: Iterable[str | None], base: Mapping[Value, float]
             ) -> tuple[tuple[float, ...], float]:
    """What the completed sets add, in the order of VALUES, and their share more damage."""
    found, damage = dict.fromkeys(VALUES, 0.0), 0.0
    for bonus, times in complete(worn):
        for value, amount in zip(VALUES, (
                bonus.attack * base[Value.ATTACK], bonus.health * base[Value.HEALTH],
                bonus.defense * base[Value.DEFENSE], bonus.speed * base[Value.SPEED],
                bonus.critical_chance, bonus.critical_damage, bonus.effectiveness,
                bonus.resistance), strict=True):
            found[value] += times * amount
        damage += times * bonus.damage
    return tuple(found.values()), damage


def final_stats(base: Base, pieces: Sequence[GearPiece]) -> Final:
    """The stats of a hero who wears these pieces."""
    worn = [piece.gear_set for piece in pieces]
    from_sets, damage = set_adds(worn, base.values)
    parts = [base.start(), from_sets, *(piece_adds(piece, base.values) for piece in pieces)]
    missing = [*base.not_counted]
    missing.extend(f"the {name} set: its bonus is not known" for name in unknown(worn))
    if any(piece.main_stat is None or piece.main_value is None or
           any(sub.stat is None for sub in piece.substats) for piece in pieces):
        missing.append("a line on a piece of gear that the import could not read")
    return Final(dict(zip(VALUES, map(math.fsum, zip(*parts, strict=True)), strict=True)), damage,
                 complete(worn), tuple(missing))


# Reforging: level 85 gear at +15 becomes level 90. By the number of rolls of a substat.

_PLAIN = (0, 1, 3, 4, 5, 7, 8)
_REFORGED: Mapping[Stat, tuple[int, ...]] = {
    Stat.ATTACK_PERCENT: _PLAIN, Stat.HEALTH_PERCENT: _PLAIN, Stat.DEFENSE_PERCENT: _PLAIN,
    Stat.EFFECTIVENESS: _PLAIN, Stat.EFFECT_RESISTANCE: _PLAIN,
    Stat.CRITICAL_CHANCE: (0, 1, 2, 3, 4, 5, 6), Stat.CRITICAL_DAMAGE: (0, 1, 2, 3, 4, 6, 7),
    Stat.SPEED: (0, 0, 1, 2, 3, 4, 4), Stat.ATTACK: tuple(range(0, 77, 11)),
    Stat.DEFENSE: tuple(range(0, 63, 9)), Stat.HEALTH: tuple(range(0, 392, 56)),
}
_REFORGED_MAIN: Mapping[Stat, int] = {
    Stat.ATTACK: 525, Stat.HEALTH: 2835, Stat.DEFENSE: 310, Stat.CRITICAL_DAMAGE: 70,
    Stat.CRITICAL_CHANCE: 60, Stat.SPEED: 45, Stat.HEALTH_PERCENT: 65,
    Stat.DEFENSE_PERCENT: 65, Stat.ATTACK_PERCENT: 65, Stat.EFFECTIVENESS: 65,
    Stat.EFFECT_RESISTANCE: 65,
}
REFORGE_LEVEL, REFORGED_LEVEL, FULL = 85, 90, 15


def reforged(piece: GearPiece) -> GearPiece:
    """The piece after reforging, or the same piece where that does not apply or the number of
    rolls is not known. Some special pieces of level 85 cannot be reforged; the import does not
    tell them apart."""
    if (piece.level != REFORGE_LEVEL or piece.enhance != FULL or piece.main_stat is None
            or any(sub.stat is None or sub.rolls is None or not 0 <= sub.rolls <= 6
                   for sub in piece.substats)):
        return piece
    subs = tuple(Substat(sub.stat, sub.value + _REFORGED[sub.stat][sub.rolls], sub.rolls,
                         sub.modified) for sub in piece.substats)
    return replace(piece, level=REFORGED_LEVEL, main_value=_REFORGED_MAIN[piece.main_stat],
                   substats=subs)
