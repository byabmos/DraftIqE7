"""What an import would do, shown before anything is stored."""

import unicodedata
from collections import Counter
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass

from draftiqe7.account.model import Account, AccountHero, Choices, GearPiece, Speeds
from draftiqe7.account.readiness import Proposal, best
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import Readiness, RosterEntry


def key(name: str) -> str:
    """Compare names without case, accents or punctuation, exactly as the hero importer does.

    Repeated here because the app itself never loads the importer, which uses the internet.
    A test keeps the two alike.
    """
    folded = unicodedata.normalize("NFKD", name.casefold())
    return "".join(char for char in folded if char.isalnum())


@dataclass(frozen=True)
class HeroLine:
    """One hero of the game, however often the file lists them."""

    hero_id: str
    name: str
    copies: tuple[AccountHero, ...]
    entry: RosterEntry | None  # what the roster holds so far
    proposal: Proposal  # what the gear says
    speed_before: int | None = None  # what the last import's file said

    @property
    def is_new(self) -> bool:
        return self.entry is None

    @property
    def speed(self) -> int | None:
        """The file's speed, unless two copies of the hero disagree."""
        speeds = {copy.speed for copy in self.copies}
        return speeds.pop() if len(speeds) == 1 else None

    @property
    def speed_differs(self) -> bool:
        return bool(self.speed and self.entry and self.entry.speed not in (
            None, self.speed, self.speed_before))


@dataclass(frozen=True)
class Preview:
    account: Account
    lines: tuple[HeroLine, ...]  # in the order of the hero data
    unmatched: tuple[str, ...]  # names no hero has
    ambiguous: tuple[str, ...]  # names more than one hero has
    unknown_artifacts: tuple[str, ...]
    artifacts_checked: bool = False  # the hero data may hold no artifacts to compare with

    @property
    def new(self) -> tuple[HeroLine, ...]:
        return tuple(line for line in self.lines if line.is_new)

    @property
    def owned(self) -> tuple[HeroLine, ...]:
        return tuple(line for line in self.lines if not line.is_new)

    def hero_ids(self) -> dict[int, str]:
        """The hero each recognised place in the file stands for."""
        return {copy.place: line.hero_id for line in self.lines for copy in line.copies}


class _Finder:
    """Finds the entries whose names are the same by the rule of `key`."""

    def __init__(self, entries: Iterable[tuple[str, str]]) -> None:
        self._found: dict[str, list[str]] = {}
        for identity, name in entries:
            if key(name):
                self._found.setdefault(key(name), []).append(identity)

    def find(self, name: str) -> list[str]:
        return self._found.get(key(name), [])


def make_preview(account: Account, catalog: HeroCatalog, roster: Mapping[str, RosterEntry],
                 speeds_before: Mapping[str, int] | None = None) -> Preview:
    finder = _Finder((hero.id, hero.name) for hero in catalog.heroes)
    copies: dict[str, list[AccountHero]] = {}
    unmatched: dict[str, None] = {}
    ambiguous: dict[str, None] = {}
    for hero in account.heroes:
        found = finder.find(hero.name)
        if len(found) == 1:
            copies.setdefault(found[0], []).append(hero)
        else:
            (ambiguous if found else unmatched)[hero.name] = None
    artifacts = _Finder((item.id, item.name) for item in catalog.artifacts or ())
    strange = {hero.artifact: None for hero in account.heroes
               if hero.artifact and not artifacts.find(hero.artifact)}
    worn: dict[int, list[GearPiece]] = {}
    for piece in account.gear:  # once: asking hero by hero goes through all gear each time
        if piece.worn_by is not None:
            worn.setdefault(piece.worn_by, []).append(piece)
    return Preview(
        account,
        tuple(HeroLine(hero.id, hero.name, tuple(copies[hero.id]), roster.get(hero.id),
                       best(worn.get(copy.place, ()) for copy in copies[hero.id]),
                       (speeds_before or {}).get(hero.id))
              for hero in catalog.heroes if hero.id in copies),
        tuple(unmatched), tuple(ambiguous),
        tuple(strange) if catalog.artifacts else (), bool(catalog.artifacts))


def after(entry: RosterEntry | None, hero_id: str, speed: int | None, choices: Choices,
          proposed: Readiness = Readiness.IN_PROGRESS,
          before: int | None = None) -> RosterEntry | None:
    """The one rule for what an import does to a hero. `proposed` is what the gear says.

    A hero the player owns keeps everything the player has not released. "Unavailable" is
    never touched: no file knows of it. A speed that is still exactly what the last file
    said (`before`) came from the file, so filling gaps lets it follow the new one.
    """
    wanted = choices.chosen.get(hero_id) or choices.readiness or proposed
    if entry is None:
        if hero_id not in choices.add:
            return None
        taken = speed if choices.speeds is not Speeds.LEAVE else None
        return RosterEntry(hero_id, wanted, speed=taken)
    readiness = wanted if hero_id in choices.replace_readiness else entry.readiness
    replace = choices.speeds is Speeds.REPLACE or (
        choices.speeds is Speeds.FILL_GAPS and entry.speed in (None, before))
    return RosterEntry(hero_id, readiness, entry.unavailable,
                       speed if replace and speed else entry.speed)


def gear_words(gear: Collection[GearPiece]) -> str:
    """For example "6 of 6: Speed 4, Critical 2"."""
    if not gear:
        return "None"
    sets = Counter((piece.gear_set or "unknown").capitalize() for piece in gear)
    listed = ", ".join(f"{name} {count}" for name, count in sets.most_common())
    return f"{len(gear)} of 6: {listed}"
