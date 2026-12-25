"""How much of the skill texts does the app understand? Counted on the installed hero data.

    python tools/skill_coverage.py DATA_FOLDER [--unread] [--hero NAME]

DATA_FOLDER is a user data folder with hero data. The texts are somebody else's work: what this
prints is for reading at home and never goes into the repository.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from draftiqe7.models.hero import HeroCatalog, load_hero_database  # noqa: E402
from draftiqe7.skills.coverage import coverage  # noqa: E402
from draftiqe7.skills.knows import knows  # noqa: E402
from draftiqe7.skills.reader import read  # noqa: E402


def report(catalog: HeroCatalog, unread: bool = False) -> str:
    found = coverage(catalog.heroes)
    lines = [
        f"{found.heroes} heroes, {found.whole_heroes} of them read whole",
        f"{found.texts} skill texts: {found.whole_texts} read whole, "
        f"{found.texts - found.whole_texts - found.unread_texts} in part, "
        f"{found.unread_texts} not at all; {found.missing} skills without a text",
        f"{found.sentences} sentences, {found.read} read ({100 * found.share:.1f}%)",
        f"{found.sentences - found.read} unread sentences in {len(found.unread)} groups"]
    if unread:
        for likeness, entries in found.unread:
            lines.append(f"\n{len(entries)} like \"{likeness} ...\"")
            lines += [f"  {name}, skill {slot}: {quote}" for name, slot, quote in entries]
    return "\n".join(lines)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--unread", action="store_true", help="list every unread sentence")
    parser.add_argument("--hero", help="what is read from the skills of one hero")
    given = parser.parse_args(arguments)
    catalog, _ = load_hero_database(given.folder)
    if not catalog.heroes:
        print("There is no hero data in that folder.")
        return 1
    if given.hero:
        hero = next((h for h in catalog.heroes if h.name.casefold() == given.hero.casefold()),
                    None)
        if hero is None:
            print("No hero has that name.")
            return 1
        for line in knows(read(hero)):
            print(f"Skill {line.slot}: {line.text}\n    {line.quote}")
        return 0
    print(report(catalog, given.unread))
    return 0


if __name__ == "__main__":
    sys.exit(main())
