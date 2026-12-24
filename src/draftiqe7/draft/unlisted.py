"""Heroes that were drafted but are not in the hero data, for example brand-new ones.

A live draft cannot wait for a data update, so such a hero is entered by name. The
record says so in the id, and nothing is ever claimed about the hero but the name.
"""

from collections.abc import Iterable

PREFIX = "unlisted:"
LONGEST = 60


def unlisted_id(typed: str, used: Iterable[str] = ()) -> str | None:
    """The id for a typed name; the same one again if the draft has that name already."""
    name = " ".join(typed.split()).strip(" .")[:LONGEST].strip()
    if not name:
        return None
    new = PREFIX + name
    return next((hero for hero in used if hero.casefold() == new.casefold()), new)


def name_without_data(hero_id: str) -> str:
    """What to call a hero the data does not have."""
    if hero_id.startswith(PREFIX):
        return hero_id.removeprefix(PREFIX)
    return f"Unknown hero ({hero_id})"
