"""Match results the learning code may use, and the rules for using them."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Mode(StrEnum):
    """Battle formats differ, so results are never mixed between them."""

    RTA = "rta"
    GUILD_WAR = "guild_war"


class Origin(StrEnum):
    LICENSED = "licensed"  # from a source approved in docs/data_sources.md
    PERSONAL = "personal"  # recorded by the user; needs the user's consent
    SIMULATED = "simulated"  # invented for tests; never learned from


USER = "user"  # the source of every personal match, and of nothing else


class RecordError(ValueError):
    pass


@dataclass(frozen=True)
class Match:
    """Two teams that fought, meaning the heroes left after any ban."""

    id: str
    played: date
    mode: Mode
    origin: Origin
    source: str  # a source ID, or USER for personal matches
    first: frozenset[str]  # hero IDs; in RTA the side with first pick
    second: frozenset[str]
    first_won: bool
    season: str | None = None
    rank: str | None = None

    def __post_init__(self) -> None:
        if not self.id or not self.source:
            raise RecordError("A match needs an ID and a source")
        if (self.origin is Origin.PERSONAL) != (self.source == USER):
            raise RecordError("Personal matches, and only those, come from the user")
        # Bounds only catch nonsense; the exact team size belongs to the draft rules.
        for team in (self.first, self.second):
            if not 1 <= len(team) <= 5 or not all(isinstance(hero, str) and hero for hero in team):
                raise RecordError("A team must have 1 to 5 heroes")
        if type(self.first_won) is not bool:
            raise RecordError("A result must be a win or a loss")


def permitted_sources(approved: frozenset[str], use_personal: bool) -> frozenset[str]:
    """The sources that may be learned from right now."""
    return (approved - {USER}) | ({USER} if use_personal else set())


def usable(
    matches: Iterable[Match],
    mode: Mode,
    today: date,
    *,
    approved_sources: frozenset[str] = frozenset(),
    use_personal: bool = False,
) -> list[Match]:
    """Matches of one format that may be learned from, oldest first, without repeats.

    By default nothing qualifies: licensed matches need an approved source and
    personal matches need consent.
    """
    permitted = permitted_sources(approved_sources, use_personal)
    chosen: dict[tuple[str, str], Match] = {}
    for match in matches:
        if (
            match.origin is not Origin.SIMULATED
            and match.source in permitted
            and match.mode is mode
            and match.played <= today
        ):
            chosen.setdefault((match.source, match.id), match)
    return sorted(chosen.values(), key=lambda match: (match.played, match.source, match.id))
