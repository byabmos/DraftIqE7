"""Command line: collect, join, check and install the hero database."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from draftiqe7.data_pack import make_pack, remove_unused_pictures
from draftiqe7.ingest import images
from draftiqe7.ingest.adapters import ADAPTERS, Names, guide_names, smilegate
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.ingest.merge import Report, merge
from draftiqe7.models.hero import (
    CatalogError,
    HeroCatalog,
    install_hero_data,
    load_hero_database,
    parse_catalog,
)
from draftiqe7.paths import data_dir
from draftiqe7.portraits import FOLDER

MAX_LOSS = 0.02  # refuse a release that loses more heroes than this


def collect(fetch: Fetcher, today: date, say=print) -> tuple[dict, Report]:
    """Ask every source. The official list is needed; any other may be unavailable."""
    say("Reading the official hero list")
    official = smilegate(fetch)
    heroes = Names({code: hero["name"] for code, hero in official.heroes.items()})
    artifacts = Names({code: item["name"] for code, item in official.artifacts.items()})
    others = []
    for adapter in ADAPTERS:
        try:
            others.append(adapter(fetch, heroes, artifacts))
            say(f"Read {others[-1].source['name']}: {len(others[-1].heroes)} heroes")
        except (FetchError, KeyError, ValueError, TypeError, AttributeError, IndexError) as error:
            # One source being down or changing its format must not stop the rest.
            say(f"SKIPPED {adapter.__name__}: {type(error).__name__}: {error}")
    return merge(official, others, today, lambda code: guide_names(fetch, code))


def refuse_losses(new: HeroCatalog, old: HeroCatalog) -> None:
    """A sudden drop means a broken source, not heroes leaving the game."""
    if old.heroes and len(new.heroes) < len(old.heroes) * (1 - MAX_LOSS):
        raise CatalogError(
            f"Only {len(new.heroes)} heroes instead of {len(old.heroes)}; nothing was changed")
    before, after = old.coverage(), new.coverage()
    for label, (known, _) in before.items():
        if after[label][0] < known * (1 - MAX_LOSS):
            raise CatalogError(f"Known {label} fell from {known} to {after[label][0]}; "
                               "nothing was changed. Use --allow-less to accept this.")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m draftiqe7.ingest", description=__doc__)
    parser.add_argument("--output", type=Path, help="user data folder (default: the app's own)")
    parser.add_argument("--offline", action="store_true", help="use only files fetched before")
    parser.add_argument("--no-pictures", action="store_true", help="leave pictures out")
    parser.add_argument("--refresh-pictures", action="store_true", help="download them again")
    parser.add_argument("--pictures-from", type=Path, metavar="FOLDER",
                        help="also use your own pictures, which take priority")
    parser.add_argument("--allow-less", action="store_true", help="accept data with less in it")
    parser.add_argument("--pack", type=Path, metavar="ZIP", help="also write a data pack")
    options = parser.parse_args(arguments)
    for stream in (sys.stdout, sys.stderr):  # older Windows consoles lack some letters
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    directory = options.output or data_dir()
    fetch = Fetcher(directory / "import_cache", offline=options.offline)
    try:
        dataset, report = collect(fetch, date.today())
        pictures = images.ImageReport()
        chosen: dict = {}
        if not options.no_pictures:
            print(f"Fetching pictures of {len(dataset['heroes'])} heroes; "
                  "the first time takes a few minutes")
            chosen = images.download(fetch, dataset["heroes"], refresh=options.refresh_pictures)
        if options.pictures_from:
            if not options.pictures_from.is_dir():
                raise CatalogError(f"No such folder: {options.pictures_from}")
            chosen |= images.from_folder(options.pictures_from, dataset["heroes"], pictures)
        images.store(chosen, dataset["heroes"], directory / FOLDER, pictures)
        catalog = parse_catalog(dataset)
        current, _ = load_hero_database(directory)
        if not options.allow_less:
            refuse_losses(catalog, current)
        content = json.dumps(dataset, ensure_ascii=False, indent=1).encode("utf-8")
        install_hero_data(directory, content)
        remove_unused_pictures(directory)
    except (FetchError, CatalogError, OSError) as error:
        print(f"FAILED: {error}\nThe hero data in use was not changed.", file=sys.stderr)
        return 1

    summary = {"coverage": catalog.coverage(), "artifacts": len(catalog.artifacts or ()),
               "exclusive_equipment": len(catalog.exclusive_equipment or ()),
               "effects": len(catalog.effects or ()), "data": asdict(report),
               "pictures": asdict(pictures)}
    path = directory / "hero_data" / "import_report.json"
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nInstalled {len(catalog.heroes)} playable heroes")
    for label, (known, total) in catalog.coverage().items():
        print(f"  {label}: {known} of {total}")
    print(f"  artifacts: {summary['artifacts']}, exclusive equipment: "
          f"{summary['exclusive_equipment']}, effects: {summary['effects']}")
    texts = report.skill_texts
    print(f"  skill texts: {texts.confirmed} confirmed by a second source, "
          f"{len(texts.updated)} brought up to date, {len(texts.unsettled)} unsettled, "
          f"{len(texts.single)} with one source only")
    print(f"  disagreements between sources: {len(report.disagreements)}")
    print(f"Full report: {path}")
    if options.pack:
        count = make_pack(directory, options.pack)
        print(f"Data pack with {count} pictures: {options.pack}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
