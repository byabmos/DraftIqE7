"""Statistics of real RTA matches: the format and its checks (used from M12 on).

A separate layer from hero facts. A snapshot covers one season, one group of
players and one period; snapshots are never added together, because their matches
and player levels differ.
"""

from dataclasses import dataclass
from datetime import date

from draftiqe7.models.hero import CatalogError

MIN_PLAYED = 100  # below this a win rate is not worth showing


@dataclass(frozen=True)
class HeroRecord:
    picked: int  # drafts in which the hero was picked by either side
    played: int  # of those, not banned afterwards
    won: int
    banned: int  # picked and then banned
    prebanned: int
    first: int  # taken as the very first pick

    def win_rate(self) -> tuple[float, float] | None:
        """The rate and half of its 95% interval, or None if there is too little."""
        if self.played < MIN_PLAYED:
            return None
        rate = self.won / self.played
        return rate, 1.96 * (rate * (1 - rate) / self.played) ** 0.5


@dataclass(frozen=True)
class StatsSnapshot:
    source: str
    season: str
    players: str  # whose matches these are, in words
    since: date
    until: date
    battles: int
    heroes: dict[str, HeroRecord]  # by hero ID


def check(snapshot: StatsSnapshot, hero_ids: frozenset[str]) -> StatsSnapshot:
    """Refuse a snapshot whose numbers cannot be true."""
    if not snapshot.source or not snapshot.season or not snapshot.players:
        raise CatalogError("Statistics must name their source, season and players")
    if snapshot.since > snapshot.until or snapshot.battles <= 0:
        raise CatalogError("Statistics have an impossible period or size")
    unknown = snapshot.heroes.keys() - hero_ids
    if unknown:
        raise CatalogError(f"Statistics name unknown heroes: {', '.join(sorted(unknown)[:5])}")
    for hero, r in snapshot.heroes.items():
        numbers = (r.picked, r.played, r.won, r.banned, r.prebanned, r.first)
        if any(type(number) is not int or number < 0 for number in numbers):
            raise CatalogError(f"Statistics of {hero} are not whole numbers")
        if r.won > r.played or r.played + r.banned != r.picked or r.first > r.picked:
            raise CatalogError(f"Statistics of {hero} contradict each other")
        # Both sides may field the same hero, so twice per battle is the most possible.
        if r.picked > 2 * snapshot.battles or r.prebanned > 2 * snapshot.battles:
            raise CatalogError(f"Statistics of {hero} exceed the number of battles")
    return snapshot
