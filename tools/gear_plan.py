"""Prints a plan of the gear optimizer for an imported account. It changes nothing.

    python tools/gear_plan.py FOLDER --heroes "A,B,C" [--at-most 6] [--league master]
        [--wish "A: Speed>=250, sets=speed+hit, way=opener"] [--give "D,E"] [--ways]

FOLDER is a user data folder with an imported account and hero data; its database is copied and
only the copy is read. The heroes stand in the order of their importance. A wish takes minimum
and maximum of a stat, `sets=any` or sets joined with +, `way=` with a name that --ways prints,
`leave alone` and `may get worse`. The output is about somebody's account: keep it at home.
"""

import argparse
import re
import sys
import time
from collections.abc import Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gear_check import heroes_and_gear  # noqa: E402

from draftiqe7.coach.builds import Builds  # noqa: E402
from draftiqe7.coach.roles import RoleReader  # noqa: E402
from draftiqe7.gear.heroes import Collection, GearHero  # noqa: E402
from draftiqe7.gear.needs import Needs, needs_of  # noqa: E402
from draftiqe7.gear.plan import make_plan, words  # noqa: E402
from draftiqe7.gear.search import share_out  # noqa: E402
from draftiqe7.gear.sets import SETS  # noqa: E402
from draftiqe7.gear.stats import VALUES, Value  # noqa: E402
from draftiqe7.gear.wishes import Rules, Wish, by_order  # noqa: E402
from draftiqe7.stats.book import StatsBook  # noqa: E402
from draftiqe7.stats.store import StatsStore  # noqa: E402

_LIMIT = re.compile(r"(.+?)\s*(>=|<=)\s*([0-9]+)")


def heroes_named(collection: Collection, names: str) -> list[GearHero]:
    found = []
    for name in filter(None, map(str.strip, names.split(","))):
        heroes = collection.named(name)
        if not heroes:
            raise SystemExit(f"No hero \"{name}\" in this import")
        found += heroes
    return list({hero.key: hero for hero in found}.values())


def parse_wish(text: str, importance: float) -> Wish:
    """The part of a wish behind the name of the hero."""
    lowest: dict[Value, float] = {}
    highest: dict[Value, float] = {}
    chosen: dict = {}
    values = {value.casefold(): value for value in VALUES}
    for part in filter(None, map(str.strip, text.split(","))):
        if limit := _LIMIT.fullmatch(part):
            value = values.get(limit[1].casefold())
            if value is None:
                raise SystemExit(f"\"{limit[1]}\" is no stat. There are: {', '.join(VALUES)}")
            (lowest if limit[2] == ">=" else highest)[value] = float(limit[3])
        elif part.startswith("sets="):
            names = part.removeprefix("sets=").casefold()
            chosen["sets"] = () if names == "any" else tuple(names.split("+"))
            if missing := [name for name in chosen["sets"] if name not in SETS]:
                raise SystemExit(f"No set \"{missing[0]}\". There are: {', '.join(SETS)}")
        elif part.startswith("way="):
            chosen["way"] = part.removeprefix("way=")
        elif part in ("leave alone", "may get worse"):
            chosen["leave_alone" if part == "leave alone" else "may_get_worse"] = True
        else:
            raise SystemExit(f"This wish is not understood: \"{part}\"")
    return Wish(importance, lowest=lowest, highest=highest, **chosen)


def needs_words(hero: GearHero, needs: Needs) -> list[str]:
    said = [hero.name]
    if needs.usual:
        said += [f"  Usually worn: {needs.usual}", f"    {needs.usual_from}"]
    for title, entries in (("Gains from", needs.needs), ("Of no use", needs.no_use)):
        for need in entries:
            said.append(f"  {title} {' and '.join(need.values)}: {need.why}"
                        + (f" (\"{need.quote}\")" if need.quote else ""))
    said += [f"  Not known: {what}" for what in needs.unknown]
    for way in needs.ways:
        shares = sorted(way.shares.items(), key=lambda entry: -entry[1])
        said.append(f"  Way \"{way.name}\": "
                    + ", ".join(f"{aim} {share:.0%}" for aim, share in shares) + f". {way.why}")
    return said


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--heroes", required=True, help="names, the most important first")
    parser.add_argument("--profile")
    parser.add_argument("--league", help="whose usual builds stand beside it, such as master")
    parser.add_argument("--at-most", type=int, help="so many exchanges")
    parser.add_argument("--wish", action="append", default=[], help="\"Name: Speed>=250, ...\"")
    parser.add_argument("--give", default="", help="heroes outside the plan who may lose gear")
    parser.add_argument("--equal", action="store_true", help="all heroes are equally important")
    parser.add_argument("--as-reforged", action="store_true",
                        help="count level 85 gear as if it were reforged")
    parser.add_argument("--ways", action="store_true", help="print needs and ways, no plan")
    chosen = parser.parse_args(arguments)

    catalog, _, collection = heroes_and_gear(chosen.folder, chosen.profile,
                                             as_reforged=chosen.as_reforged)
    heroes = heroes_named(collection, chosen.heroes)
    roles = RoleReader(catalog)
    usual = Builds(StatsBook(StatsStore(chosen.folder)), chosen.league, str)
    needs = {hero.key: needs_of(hero, roles, usual.usual(hero.hero.id)) for hero in heroes}
    if chosen.ways:
        for hero in heroes:
            print("\n".join(needs_words(hero, needs[hero.key])))
        return 0
    importance = dict(zip((hero.key for hero in heroes), [1.0] * len(heroes) if chosen.equal
                          else by_order(len(heroes)), strict=True))
    wishes = {key: Wish(share) for key, share in importance.items()}
    for text in chosen.wish:
        name, _, rest = text.partition(":")
        for hero in heroes_named(collection, name):
            if hero.key not in needs:
                raise SystemExit(f"{hero.name} has a wish but is not among the heroes")
            wish = wishes[hero.key] = parse_wish(rest, importance[hero.key])
            if wish.way and needs[hero.key].way(wish.way) is None:
                ways = ", ".join(way.name for way in needs[hero.key].ways)
                raise SystemExit(f"No way \"{wish.way}\" for {hero.name}. There are: {ways}")
    rules = Rules(give=frozenset(hero.key for hero in heroes_named(collection, chosen.give)),
                  most_exchanges=chosen.at_most)
    start = time.perf_counter()
    shared = share_out(collection, [hero.key for hero in heroes], needs, wishes, rules)
    print("\n".join(words(make_plan(shared, collection))))
    print(f"{len(collection.pieces)} pieces, {len(heroes)} heroes, "
          f"{time.perf_counter() - start:.1f} seconds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
