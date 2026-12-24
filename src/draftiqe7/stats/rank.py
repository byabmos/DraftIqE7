"""The player's rank. Four values that must never be mixed up."""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Protocol

from draftiqe7.models.rta_stats import LEAGUES


@dataclass(frozen=True)
class RankChoice:
    """None always means "not known" or "not chosen"."""

    found: str | None = None  # read from the player's own account (M12A); nothing sets it yet
    chosen: str | None = None  # entered by hand
    target: str | None = None  # the league the player wants to reach
    comparison: str | None = None  # whose statistics to use; None follows the current league

    def __post_init__(self) -> None:
        for league in asdict(self).values():
            if league is not None and league not in LEAGUES:
                raise ValueError(f"Unknown league: {league}")

    @property
    def current(self) -> str | None:
        """What the player says about themselves counts more than what was found."""
        return self.chosen or self.found

    @property
    def bracket(self) -> str | None:
        """The league whose statistics fit. None: the player has to choose first."""
        return self.comparison or self.current

    def to_dict(self) -> dict[str, str]:
        return {name: league for name, league in asdict(self).items() if league}

    @classmethod
    def from_dict(cls, stored: object) -> "RankChoice":
        """What was stored; anything unreadable counts as not chosen."""
        stored = stored if isinstance(stored, Mapping) else {}
        return cls(**{name: stored[name] for name in cls.__dataclass_fields__
                      if stored.get(name) in LEAGUES})


class Settings(Protocol):
    """Where choices are kept. AppSettings of the app fits."""

    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str) -> None: ...


def _key(profile_id: int) -> str:
    return f"rank:{profile_id}"


def load_rank(settings: Settings, profile_id: int) -> RankChoice:
    try:
        return RankChoice.from_dict(json.loads(settings.get(_key(profile_id)) or "{}"))
    except ValueError:  # damaged: the player chooses again
        return RankChoice()


def save_rank(settings: Settings, profile_id: int, rank: RankChoice) -> None:
    settings.set(_key(profile_id), json.dumps(rank.to_dict()))
