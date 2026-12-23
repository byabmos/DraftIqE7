"""Turns outside RTA statistics into the app's own format. Not used by the app yet (M12)."""

from datetime import date

from draftiqe7.ingest.adapters import ALIASES
from draftiqe7.ingest.fetch import Fetcher
from draftiqe7.ingest.merge import hero_id
from draftiqe7.models.rta_stats import HeroRecord, StatsSnapshot, check

E7META_URL = ("https://raw.githubusercontent.com/Joordy18/e7meta/main/public/data/rta/stats.json")


def e7meta_stats(fetch: Fetcher, hero_ids: frozenset[str]) -> StatsSnapshot:
    raw = fetch.json(E7META_URL)
    return check(StatsSnapshot(
        source="e7meta", season=raw["season"],
        players=f"{raw['players']} top-ranked players and their opponents",
        since=date.fromisoformat(raw["since"]), until=date.fromisoformat(raw["until"]),
        battles=raw["battles"],
        heroes={
            hero_id(ALIASES.get(code, code)): HeroRecord(
                h["pick"], h["played"], h["win"], h["ban"], h["preban"], h["first"])
            for code, h in raw["heroes"].items()
            if not code.startswith("m")  # monsters some players field; not heroes
        },
    ), hero_ids)
