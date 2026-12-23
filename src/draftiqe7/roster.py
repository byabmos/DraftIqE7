"""Ownership, readiness and the single eligibility rule for recommendations."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum


class Readiness(StrEnum):
    READY = "ready"
    BUILT = "built"
    IN_PROGRESS = "in_progress"
    PLANNED = "planned"


class Playstyle(StrEnum):
    STANDARD = "standard"
    TANK_TURN_TWO = "tank_turn_two"
    AGGRESSIVE_TEMPO = "aggressive_tempo"
    CONTROL = "control"
    COUNTERATTACK_BRUISER = "counterattack_bruiser"
    FLEXIBLE = "flexible"


@dataclass(frozen=True)
class RosterEntry:
    """An owned hero. A hero with no entry is not owned.

    "Unavailable" is a separate switch so that switching it off restores the
    earlier readiness.
    """

    hero_id: str
    readiness: Readiness
    unavailable: bool = False
    speed: int | None = None


def is_eligible(entry: RosterEntry, *, include_built: bool = False) -> bool:
    if entry.unavailable:
        return False
    if entry.readiness is Readiness.READY:
        return True
    return include_built and entry.readiness is Readiness.BUILT


def eligible_hero_ids(
    roster: Mapping[str, RosterEntry],
    catalog_ids: Iterable[str],
    *,
    include_built: bool = False,
    excluded_ids: Iterable[str] = (),
) -> frozenset[str]:
    """Owned, ready, known heroes, minus any excluded (for example banned or picked)."""
    known = frozenset(catalog_ids)
    excluded = frozenset(excluded_ids)
    return frozenset(
        hero_id
        for hero_id, entry in roster.items()
        if hero_id in known
        and hero_id not in excluded
        and is_eligible(entry, include_built=include_built)
    )
