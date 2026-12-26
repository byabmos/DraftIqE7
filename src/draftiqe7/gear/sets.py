"""Every set of gear and what it gives, in one table.

Where a number is from stands beside it. What a set does besides stats cannot be counted here,
so it is written in words, and the search never drops such a set without being asked.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum


class Origin(StrEnum):
    """Where a number was read, all on 2026-12-25. Addresses are in docs/gear.md."""

    PUBLISHER = "the publisher's update notice"
    TWO = "a players' calculator and a players' guide, which agree"
    GUIDE = "one players' guide"


@dataclass(frozen=True)
class SetBonus:
    name: str  # as the import calls it
    pieces: int
    origin: Origin
    # Shares of the hero's own base value
    attack: float = 0.0
    health: float = 0.0
    defense: float = 0.0
    speed: float = 0.0
    # Points of percent
    critical_chance: float = 0.0
    critical_damage: float = 0.0
    effectiveness: float = 0.0
    resistance: float = 0.0
    damage: float = 0.0  # share more damage, whatever it attacks
    besides: str = ""  # what it does that is no stat, in words
    counts: bool = True  # whether six pieces give the bonus of a set of two three times

    @property
    def title(self) -> str:
        return f"{self.name.title()} Set"


_ALL = (
    SetBonus("health", 2, Origin.TWO, health=0.20),
    SetBonus("defense", 2, Origin.TWO, defense=0.20),
    SetBonus("attack", 4, Origin.TWO, attack=0.45),
    SetBonus("speed", 4, Origin.TWO, speed=0.25),
    SetBonus("critical", 2, Origin.TWO, critical_chance=12),
    SetBonus("hit", 2, Origin.TWO, effectiveness=20),
    SetBonus("destruction", 4, Origin.TWO, critical_damage=60),
    SetBonus("resist", 2, Origin.TWO, resistance=20),
    SetBonus("torrent", 2, Origin.TWO, health=-0.10, damage=0.10),
    SetBonus("lifesteal", 4, Origin.GUIDE, besides="heals by 20% of the damage it deals"),
    SetBonus("counter", 4, Origin.GUIDE, besides="30% chance to counterattack when attacked"),
    SetBonus("unity", 2, Origin.GUIDE, besides="6% more Dual Attack chance"),
    SetBonus("rage", 4, Origin.TWO, besides="30% more damage to enemies with a debuff"),
    SetBonus("immunity", 2, Origin.GUIDE, besides="Immunity at the start of battle",
             counts=False),
    SetBonus("penetration", 2, Origin.TWO,
             besides="attacks on a single target get past 15% of its Defense", counts=False),
    SetBonus("revenge", 4, Origin.TWO, speed=0.12, besides="more Speed as it loses Health"),
    SetBonus("injury", 4, Origin.GUIDE, besides="lowers the target's max Health"),
    SetBonus("protection", 4, Origin.GUIDE, besides="a barrier for all allies"),
    SetBonus("reversal", 4, Origin.PUBLISHER, speed=0.15,
             besides="50% Combat Readiness when it is revived"),
    SetBonus("riposte", 4, Origin.PUBLISHER, besides="70% chance to counterattack after evading"),
    SetBonus("warfare", 4, Origin.PUBLISHER, health=0.20,
             besides="its skills are ready at the start of battle"),
    SetBonus("pursuit", 2, Origin.PUBLISHER, besides="20% more additional damage",
             counts=False),
    SetBonus("weakening", 4, Origin.PUBLISHER, speed=0.15,
             besides="15% more chance to inflict debuffs"),
    SetBonus("fervor", 2, Origin.PUBLISHER,
             besides="20% more damage of the next attack after an Extra Turn begins",
             counts=False),
)
SETS: Mapping[str, SetBonus] = {bonus.name: bonus for bonus in _ALL}


def complete(sets: Iterable[str | None]) -> tuple[tuple[SetBonus, int], ...]:
    """The bonuses that the sets of the worn pieces reach, and how often each counts."""
    found = []
    for name, worn in sorted(Counter(filter(None, sets)).items()):
        bonus = SETS.get(name)
        if bonus is not None and (times := worn // bonus.pieces):
            found.append((bonus, times if bonus.counts else 1))
    return tuple(found)


def unknown(sets: Iterable[str | None]) -> tuple[str, ...]:
    """Sets this table does not have. Their bonus is not known, and is never guessed."""
    return tuple(sorted({name or "unnamed" for name in sets if name not in SETS}))
