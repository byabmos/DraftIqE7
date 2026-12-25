"""The arithmetic of a battle, as the players' calculators have it.

The publisher does not publish these rules. Each constant below is what open calculators use, and
none has been held against the game by us yet. So whoever shows a result says "about", and
nothing here may be turned into a chance to win: gear, artifacts and choices of an opponent are
not known. Sources and doubts: docs/battle_math.md.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from math import inf

DAMAGE = 1.871  # one source has 1960 / 1050, which is 1.8667: 0.2% less
DEFENSE_DIVISOR = 300.0
ELEMENT = 1.1  # with the stronger element
MOST_CRITICAL_DAMAGE = 3.5
MOST_DEBUFF_CHANCE = 0.85  # what no Effectiveness gets past
START = 0.05  # everybody begins with 0 to 5% Combat Readiness by chance


class Hit(Enum):
    """How a hit lands, with what it multiplies the damage by. A critical one uses the stat."""

    CRITICAL = None
    CRUSHING = 1.3
    NORMAL = 1.0
    MISS = 0.75


@dataclass(frozen=True)
class Stats:
    attack: float
    defense: float
    health: float
    speed: float
    critical_chance: float = 0.15  # as shares: 1.0 is 100%
    critical_damage: float = 1.5
    effectiveness: float = 0.0
    resistance: float = 0.0


@dataclass(frozen=True)
class SkillNumbers:
    """What one skill multiplies, as the hero data of the calculators has it."""

    rate: float  # of Attack
    power: float = 1.0
    health: float = 0.0  # share of the caster's maximum Health
    defense: float = 0.0
    speed: float = 0.0  # increases the whole by this much for each point of Speed
    penetration: float = 0.0  # share of the target's Defense that is passed by
    enhanced: float = 0.0  # what the skill's own enhancements add: 0.3 is +30%


def left_after_defense(defense: float, penetrations: Iterable[float] = ()) -> float:
    """The share of damage that Defense lets through. Several penetrations do not add up: each
    passes a share of what the others left."""
    felt = max(0.0, defense)
    for part in penetrations:
        felt *= 1 - min(1.0, max(0.0, part))
    return 1 / (felt / DEFENSE_DIVISOR + 1)


def damage(caster: Stats, skill: SkillNumbers, target_defense: float, *,
           hit: Hit = Hit.NORMAL, stronger_element: bool = False,
           penetrations: Iterable[float] = (), more: float = 0.0, less: float = 0.0) -> float:
    """About how much one hit takes away. `more`: added shares such as +20% damage; `less`: the
    share the target is spared."""
    base = (caster.attack * skill.rate + caster.health * skill.health
            + caster.defense * skill.defense) * DAMAGE * skill.power
    base *= 1 + skill.speed * caster.speed
    landed = (min(MOST_CRITICAL_DAMAGE, caster.critical_damage) if hit is Hit.CRITICAL
              else hit.value)
    return (base * (1 + skill.enhanced) * (1 + more) * landed
            * (ELEMENT if stronger_element else 1.0)
            * left_after_defense(target_defense, (skill.penetration, *penetrations))
            * (1 - min(1.0, max(0.0, less))))


def expected_damage(caster: Stats, skill: SkillNumbers, target_defense: float, **kinds) -> float:
    """On average over critical and other hits. Misses by the weaker element are not in it."""
    chance = min(1.0, max(0.0, caster.critical_chance))
    return (chance * damage(caster, skill, target_defense, hit=Hit.CRITICAL, **kinds)
            + (1 - chance) * damage(caster, skill, target_defense, **kinds))


def effective_health(health: float, defense: float) -> float:
    """How much damage before Defense it takes to bring somebody down."""
    return health / left_after_defense(defense)


def debuff_chance(skill_chance: float, effectiveness: float, resistance: float) -> float:
    """First the skill's own chance, then whether the target resists."""
    passes = min(MOST_DEBUFF_CHANCE, max(0.0, 1 + effectiveness - resistance))
    return min(1.0, max(0.0, skill_chance)) * passes


def acts_first(speed: float, others: Mapping[str, float]) -> tuple[bool, bool]:
    """Whether somebody with this Speed can be first among the others, and whether it is sure.
    Without pushes; the start is by chance for everybody."""
    if speed <= 0:
        return False, False
    ways = [(1 - START) / other if other > 0 else inf for other in others.values()]
    slow = [1 / other if other > 0 else inf for other in others.values()]
    # Its own way is between (1 - START) / speed and 1 / speed.
    can = all((1 - START) / speed < way for way in slow)
    sure = all(1 / speed < way for way in ways)
    return can, sure


def speed_to_be_sure(other: float) -> float:
    """The Speed from which one is certain to move before somebody with this Speed."""
    return other / (1 - START)
