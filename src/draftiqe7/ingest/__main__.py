"""Command line: collect, join, check and install the hero database."""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from draftiqe7.data_pack import make_pack, remove_unused_pictures
from draftiqe7.ingest import images
from draftiqe7.ingest.collect import collect, refuse_losses
from draftiqe7.ingest.fetch import Fetcher, FetchError
from draftiqe7.models.hero import (
    CatalogError,
    install_hero_data,
    load_hero_database,
    parse_catalog,
)
from draftiqe7.paths import data_dir
from draftiqe7.portraits import FOLDER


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
        current, _ = load_hero_database(directory)
        dataset, report = collect(fetch, date.today())
        pictures = images.ImageReport()
        chosen: dict = {}
        if not options.no_pictures:
            print(f"Fetching pictures of {len(dataset['heroes'])} heroes; "
                  "the first time takes a few minutes")
            chosen = images.download(fetch, dataset["heroes"], refresh=options.refresh_pictures,
                                     here={} if options.refresh_pictures else images.stored(
                                         current, directory / FOLDER))
        if options.pictures_from:
            if not options.pictures_from.is_dir():
                raise CatalogError(f"No such folder: {options.pictures_from}")
            chosen |= images.from_folder(options.pictures_from, dataset["heroes"], pictures)
        images.store(chosen, dataset["heroes"], directory / FOLDER, pictures)
        catalog = parse_catalog(dataset)
        if not options.allow_less:
            refuse_losses(catalog, current)
        content = json.dumps(dataset, ensure_ascii=False, indent=1).encode("utf-8")
        install_hero_data(directory, content)
        remove_unused_pictures(directory)
    except (FetchError, CatalogError, OSError) as error:
        print(f"FAILED: {error}\nThe hero data in use was not changed. If data with less in it "
              "is right, use --allow-less.", file=sys.stderr)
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
    notices = report.patches
    print(f"  balance notices up to {notices.applied_through or 'none'}: "
          f"{len(notices.updated)} texts brought up to date, {len(notices.check)} to check "
          "in the game")
    for line in report.unread_notices:
        print(f"  NOT READ: {line}")
    print(f"Full report: {path}")
    if options.pack:
        count = make_pack(directory, options.pack)
        print(f"Data pack with {count} pictures: {options.pack}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
