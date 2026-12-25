"""Where the defenders of a team stood when the player last placed them by hand.

A convenience beside the stored battles, which belong to the four heroes in any order. It is one
setting of the profile, so the format of the database stays as it is.
"""

import json
from collections.abc import Sequence

from draftiqe7.db.arena import TEAM, key_of, read_team
from draftiqe7.db.repositories import AppSettings

KEY = "arena_places:"  # and the number of the profile
MOST = 200  # defences; the oldest are forgotten


def _read(settings: AppSettings, profile_id: int) -> dict[str, list[str]]:
    try:
        stored = json.loads(settings.get(f"{KEY}{profile_id}") or "{}")
    except (ValueError, RecursionError):
        return {}
    return stored if isinstance(stored, dict) else {}


def recall(settings: AppSettings, profile_id: int, defence: Sequence[str]
           ) -> tuple[str, ...] | None:
    """Front, Top, Bottom, Back of these four, if they were placed before."""
    if len(set(defence)) != TEAM:
        return None
    team = read_team(json.dumps(_read(settings, profile_id).get(key_of(defence))))
    return team if team is not None and set(team) == set(defence) else None


def remember(settings: AppSettings, profile_id: int, places: Sequence[str]) -> None:
    stored, key = _read(settings, profile_id), key_of(places)
    stored.pop(key, None)
    stored[key] = list(places)  # the newest last
    settings.set(f"{KEY}{profile_id}", json.dumps(
        dict(list(stored.items())[-MOST:]), ensure_ascii=False))
