"""For whoever maintains the knowledge file, not for the player:

    python -m draftiqe7.knowledge check FILE [--heroes heroes.json]
    python -m draftiqe7.knowledge follows NEW OLD [DECISIONS]
    python -m draftiqe7.knowledge add FILE PROPOSALS     (writes FILE)
    python -m draftiqe7.knowledge merge FILE DECISIONS   (writes FILE)
"""

import argparse
import sys
from pathlib import Path

from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.knowledge.editing import (
    check_follows,
    copied_texts,
    merged,
    with_proposals,
)
from draftiqe7.knowledge.entries import KnowledgeError, Status, parse_entries, read_json
from draftiqe7.knowledge.reviews import parse_reviews, write_json
from draftiqe7.models.hero import CatalogError, load_catalog


def check(raw: object, heroes: Path | None) -> int:
    entries = parse_entries(raw)
    print(f"{len(entries)} entries are well formed: " + ", ".join(
        f"{sum(entry.status is status for entry in entries)} {status}" for status in Status))
    if heroes is None:
        return 0
    catalog = load_catalog(heroes)
    found = copied_texts(raw, catalog)
    for item in KnowledgeBook(entries, catalog).items:
        found += [f"{item.id}: unknown hero {hero}" for hero in item.unknown]
        found += [f"{item.id}: {reason}" for reason in item.to_check]
    print("\n".join(found) or "Every hero is known and every skill text is the one checked.")
    return 1 if found else 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="draftiqe7.knowledge")
    commands = parser.add_subparsers(dest="command", required=True)
    checking = commands.add_parser("check")
    checking.add_argument("file", type=Path)
    checking.add_argument("--heroes", type=Path)
    following = commands.add_parser("follows")
    following.add_argument("file", type=Path)
    following.add_argument("before", type=Path)
    following.add_argument("decisions", type=Path, nargs="?")
    adding = commands.add_parser("add")
    adding.add_argument("file", type=Path)
    adding.add_argument("proposals", type=Path)
    merging = commands.add_parser("merge")
    merging.add_argument("file", type=Path)
    merging.add_argument("decisions", type=Path)
    chosen = parser.parse_args(arguments)
    try:
        raw = read_json(chosen.file, "The knowledge file")
        if chosen.command == "check":
            return check(raw, chosen.heroes)
        if chosen.command == "follows":
            made = parse_reviews(read_json(chosen.decisions, "The file of decisions"))[0] if (
                chosen.decisions) else []
            check_follows(read_json(chosen.before, "The file before"), raw, made)
            print("The new file keeps every entry, its history and the owner's reviews.")
            return 0
        if chosen.command == "add":
            result, taken = with_proposals(raw, read_json(chosen.proposals, "The proposals"))
            write_json(chosen.file, result)
            print(f"{len(taken)} proposals were taken over.")
            return 0
        decisions, _ = parse_reviews(read_json(chosen.decisions, "The file of decisions"))
        result, left = merged(raw, decisions)
        write_json(chosen.file, result)
        print("\n".join(left) or "Every decision was taken over.")
        return 0
    except KnowledgeError as error:
        print("\n".join(error.problems), file=sys.stderr)
    except (CatalogError, OSError) as error:
        print(error, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
