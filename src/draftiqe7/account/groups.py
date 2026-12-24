"""Which heroes are used in RTA now, by the statistics on this PC.

It says how often a hero is picked and nothing about how good it is.
"""

from dataclasses import dataclass

from draftiqe7.stats.book import TOP, Scope, StatsBook, group_name

SHARE = 0.9  # the fewest heroes that together make up nine of ten picks


@dataclass(frozen=True)
class InUse:
    heroes: frozenset[str]
    source: str  # whose matches and up to when, in words for the player


def in_use(book: StatsBook | None, league: str | None) -> InUse | None:
    """For the chosen league. Without its figures, the top players', and it says so."""
    if book is None:
        return None
    group = league or TOP
    heroes = book.heroes_covering(SHARE, Scope(group))
    lacking = ""
    if not heroes and group != TOP:
        lacking = f"No figures for {group_name(group)}. "
        group, heroes = TOP, book.heroes_covering(SHARE, Scope(TOP))
    if not heroes:
        return None
    origin, freshness = book.origin(Scope(group)), book.freshness(Scope(group))
    whose = "top players'" if group == TOP else f"{group_name(group)}"
    words = f"{lacking}Picked often in {whose} matches up to {origin.until:%d %b %Y}."
    if not freshness.usable:
        words += f" {freshness.text}."
    return InUse(frozenset(heroes), words)
