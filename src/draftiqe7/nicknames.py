"""The player's own names for heroes, for example "arby". Kept for each profile in the settings."""

import json
from collections.abc import Mapping

from draftiqe7.stats.rank import Settings

PREFIX = "nicknames:"  # then the number of the profile
MOST = 200
LONGEST = 30


def tidy(nickname: str) -> str:
    """As it is kept and shown: no spaces around it, single ones inside, not too long."""
    return " ".join(nickname.split())[:LONGEST].strip()


def load(settings: Settings, profile_id: int) -> dict[str, str]:
    """Nickname to hero ID. Whatever cannot be read is left out: it is only a convenience."""
    try:
        stored = json.loads(settings.get(f"{PREFIX}{profile_id}") or "{}")
    except (ValueError, RecursionError):
        return {}
    if not isinstance(stored, dict):
        return {}
    found = {tidy(name): hero for name, hero in stored.items() if isinstance(hero, str)}
    found.pop("", None)
    return dict(list(found.items())[:MOST])


def save(settings: Settings, profile_id: int, names: Mapping[str, str]) -> None:
    settings.set(f"{PREFIX}{profile_id}", json.dumps(dict(names), ensure_ascii=False))
