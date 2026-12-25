"""Does the gear optimizer calculate what the optimizer of the players calculates?

    python tools/gear_check.py FOLDER [--profile NAME] [--file autosave.json] [--heroes]

FOLDER is a user data folder with an imported account and hero data. It is only read: the
database is copied to a temporary folder first. The import holds a Speed for each hero, which is
compared. With --file, the save that was imported, every stat it states is compared, and the
Attack and Health of the artifacts are taken from it. Prints counts and differences only; hero
names only with --heroes.
"""

import argparse
import json
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from draftiqe7.account.reading import read_account  # noqa: E402
from draftiqe7.db.builds import ImportRepository, StoredImport  # noqa: E402
from draftiqe7.db.database import open_database  # noqa: E402
from draftiqe7.db.repositories import ProfileRepository  # noqa: E402
from draftiqe7.gear.heroes import Collection, GearHero, collect  # noqa: E402
from draftiqe7.gear.stats import Bonus, Value  # noqa: E402
from draftiqe7.models.hero import HeroCatalog, load_hero_database  # noqa: E402

PIECES, GOAL = 6, 0.95
STATED = {"atk": Value.ATTACK, "hp": Value.HEALTH, "def": Value.DEFENSE, "spd": Value.SPEED,
          "cr": Value.CRITICAL_CHANCE, "cd": Value.CRITICAL_DAMAGE, "eff": Value.EFFECTIVENESS,
          "res": Value.RESISTANCE}
ARTIFACT = {"artifactAttack": Value.ATTACK, "artifactHealth": Value.HEALTH,
            "artifactDefense": Value.DEFENSE}


@contextmanager
def stored_import(folder: Path, profile: str | None = None) -> Iterator[StoredImport]:
    """The import in use, read from a copy of the database."""
    source = folder / "user.db"
    if not source.is_file():
        raise SystemExit(f"No user.db in {folder}")
    with tempfile.TemporaryDirectory(prefix="gear-") as place:
        for part in ("user.db", "user.db-wal"):
            if (folder / part).is_file():
                shutil.copyfile(folder / part, Path(place) / part)
        with closing(open_database(Path(place) / "user.db")) as connection:
            imports = ImportRepository(connection)
            found = [stored for entry in ProfileRepository(connection).list()
                     if profile in (None, entry.name) and (stored := imports.latest(entry.id))]
    if not found:
        raise SystemExit("There is no imported account in this folder")
    yield max(found, key=lambda stored: stored.id)


def heroes_and_gear(folder: Path, profile: str | None, *, as_reforged: bool
                    ) -> tuple[HeroCatalog, StoredImport, Collection]:
    catalog, _ = load_hero_database(folder)
    if not catalog.heroes:
        raise SystemExit("There is no hero data in this folder")
    with stored_import(folder, profile) as stored:
        return catalog, stored, collect(stored, catalog, as_reforged=as_reforged)


def _stated(save: Path) -> Mapping[int, dict]:
    """What the save states for each hero, by the place the reader gives it."""
    _, account = read_account(save)
    raw = json.loads(save.read_text(encoding="utf-8"))["heroes"]
    if len(raw) != len(account.heroes):
        raise SystemExit("Some heroes of the save could not be read, so it cannot be compared")
    return {hero.place: entry for hero, entry in zip(account.heroes, raw, strict=True)}


def _with_artifact(hero: GearHero, stated: dict) -> GearHero:
    extra = tuple(Bonus(value, float(stated.get(name) or 0), False, "artifact")
                  for name, value in ARTIFACT.items())
    return replace(hero, base=replace(hero.base, bonuses=(*hero.base.bonuses, *extra)))


def compare(collection: Collection, stated: Mapping[int, dict] | None = None
            ) -> tuple[int, dict[Value, list[tuple[str, int, int]]]]:
    """How many heroes were compared, and for each stat what differs: name, here, there."""
    differs: dict[Value, list[tuple[str, int, int]]] = {}
    compared = 0
    for hero in collection.heroes:
        if len(hero.worn) != PIECES or not hero.stated_speed:
            continue  # the other program states nothing without six pieces
        compared += 1
        there = {Value.SPEED: hero.stated_speed}
        if stated is not None:
            hero = _with_artifact(hero, stated[hero.key])
            there = {value: int(stated[hero.key][name]) for name, value in STATED.items()}
        here = hero.stats()
        for value, number in there.items():
            wrong = differs.setdefault(value, [])
            if here[value] != number:
                wrong.append((hero.name, here[value], number))
    return compared, differs


def report(collection: Collection, stated: Mapping[int, dict] | None = None,
           names: bool = False) -> str:
    compared, differs = compare(collection, stated)
    lines = [f"{compared} heroes with six pieces compared, "
             f"{len(collection.heroes) - compared} without, {len(collection.left_out)} not known"]
    for value, wrong in differs.items():
        share = 1 - len(wrong) / compared if compared else 0
        lines.append(f"{value}: {compared - len(wrong)} equal ({100 * share:.1f}%)")
        lines += [f"  {name + ': ' if names else ''}{here} here, {there} there ({here - there:+})"
                  for name, here, there in wrong]
    missing = Counter(note for hero in collection.heroes if hero.worn
                      for note in hero.stats().not_counted)
    lines += [f"Not counted for {count} heroes: {note}" for note, count in missing.most_common()]
    return "\n".join(lines)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--profile")
    parser.add_argument("--file", type=Path, help="the save that was imported")
    parser.add_argument("--heroes", action="store_true", help="name the heroes that differ")
    chosen = parser.parse_args(arguments)
    # The other program counts level 85 gear as reforged, so the comparison must too.
    _, _, collection = heroes_and_gear(chosen.folder, chosen.profile, as_reforged=True)
    stated = _stated(chosen.file) if chosen.file else None
    print(report(collection, stated, chosen.heroes))
    compared, differs = compare(collection)
    return 0 if compared and len(differs[Value.SPEED]) <= (1 - GOAL) * compared else 1


if __name__ == "__main__":
    raise SystemExit(main())
