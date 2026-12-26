"""The heroes and gear of an import, ready to calculate with."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from draftiqe7.account.model import GearPiece
from draftiqe7.db.builds import StoredImport
from draftiqe7.gear.stats import Base, Final, base_with_import, final_stats, reforged
from draftiqe7.models.hero import Hero, HeroCatalog


@dataclass(frozen=True)
class GearHero:
    """One hero of an import. `key` is its place there: a hero can be in it more than once."""

    key: int
    name: str
    hero: Hero
    base: Base
    worn: tuple[GearPiece, ...]
    stated_speed: int | None = None  # what the other program worked out

    def stats(self) -> Final:
        return final_stats(self.base, self.worn)


@dataclass(frozen=True)
class Collection:
    heroes: tuple[GearHero, ...]
    pieces: tuple[GearPiece, ...]
    left_out: tuple[str, ...]  # names of heroes without base stats or not recognised

    def named(self, name: str) -> tuple[GearHero, ...]:
        wanted = name.casefold().strip()
        return tuple(hero for hero in self.heroes if hero.name.casefold() == wanted)


def collect(stored: StoredImport, catalog: HeroCatalog, *, as_reforged: bool = False,
            artifacts: Mapping[str, tuple[float, float]] | None = None) -> Collection:
    """Everything of an import that can be calculated with.

    `as_reforged` counts gear of level 85 as if it were reforged already, as the other program
    does. Without it the gear counts as it is now. `artifacts` holds Attack and Health at level 0
    by name, once the hero data has them.
    """
    pieces = tuple(map(reforged, stored.account.gear)) if as_reforged else stored.account.gear
    by_id = {hero.id: hero for hero in catalog.heroes}
    equipment = {item.hero: item for item in catalog.exclusive_equipment or ()}
    worn: dict[int, list[GearPiece]] = {}
    for piece in pieces:
        if piece.worn_by is not None:
            worn.setdefault(piece.worn_by, []).append(piece)
    copies = Counter(entry.name for entry in stored.account.heroes)
    seen: Counter[str] = Counter()
    heroes, left_out = [], []
    for entry in stored.account.heroes:
        hero = by_id.get(stored.hero_ids.get(entry.place, ""))
        base = hero and base_with_import(hero, entry, equipment.get(hero.id), artifacts)
        seen[entry.name] += 1
        if not hero or not base:
            left_out.append(entry.name)
            continue
        name = hero.name + (f" ({seen[entry.name]})" if copies[entry.name] > 1 else "")
        heroes.append(GearHero(entry.place, name, hero, base,
                               tuple(worn.get(entry.place, ())), entry.speed))
    return Collection(tuple(heroes), pieces, tuple(left_out))
