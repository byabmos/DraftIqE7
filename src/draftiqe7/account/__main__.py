"""Command line: look at an account file without importing anything.

    python -m draftiqe7.account check FILE

It prints numbers and technical terms only: no names, no paths, no single stats. So the
output can be shown to someone else, for example to report a file that was not understood.
"""

import argparse
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path

from draftiqe7.account.model import Account, ImportRefused, Slot
from draftiqe7.account.preview import make_preview
from draftiqe7.account.reading import Reader, how_tested, read_account
from draftiqe7.models.hero import HeroCatalog, load_hero_database
from draftiqe7.paths import data_dir


def _counted(values: Iterable[object]) -> str:
    counts = Counter("unknown" if value is None else str(value) for value in values)
    return ", ".join(f"{name} {count}" for name, count in counts.most_common()) or "none"


def summary(reader: Reader, account: Account, catalog: HeroCatalog) -> list[str]:
    """The file in numbers. Whatever is added here must stay free of private details."""
    heroes, gear = account.heroes, account.gear
    worn = Counter(piece.worn_by for piece in gear if piece.worn_by is not None)
    lines = [
        f"Format: {reader.name} save file",
        how_tested(reader),
        "",
        f"Heroes: {len(heroes)}",
        f"  with six pieces worn: {sum(count == 6 for count in worn.values())}",
        f"  with one to five pieces worn: {sum(count < 6 for count in worn.values())}",
        f"  with a speed: {sum(hero.speed is not None for hero in heroes)}",
        f"  with an artifact: {sum(hero.artifact is not None for hero in heroes)}",
        f"  with an imprint value: {sum(hero.imprint is not None for hero in heroes)}",
        "  with an exclusive equipment value: "
        f"{sum(hero.equipment_value is not None for hero in heroes)}",
        f"Saved builds: {sum(len(hero.saved_builds) for hero in heroes)}",
        f"Pieces of gear: {len(gear)}",
        f"  worn: {sum(worn.values())}, not worn: {len(gear) - sum(worn.values())}",
        f"  locked: {sum(piece.locked is True for piece in gear)}",
    ]
    slots = Counter(piece.slot for piece in gear)
    lines.append("  slots: " + ", ".join(f"{slot} {slots[slot]}" for slot in Slot))
    for title, values in (
            ("sets", (piece.gear_set for piece in gear)),
            ("rarities", (piece.rarity for piece in gear)),
            ("levels", (piece.level for piece in gear)),
            ("enhancements", (piece.enhance for piece in gear)),
            ("main stats", (piece.main_stat for piece in gear)),
            ("numbers of substats", (len(piece.substats) for piece in gear))):
        lines.append(f"  {title}: {_counted(values)}")
    lines.append("")
    if catalog.heroes:
        preview = make_preview(account, catalog, {})
        lines += [
            f"Compared with the installed hero data {catalog.data_version}:",
            f"  heroes recognised: {len(preview.hero_ids())} of {len(heroes)}",
            f"  names no hero has: {len(preview.unmatched)}",
            f"  names more than one hero has: {len(preview.ambiguous)}",
            f"  names no artifact has: {len(preview.unknown_artifacts)}"
            if preview.artifacts_checked else "  artifacts: the hero data lists none",
        ]
    else:
        lines.append("No hero data is installed, so names were not compared.")
    lines += ["", "Remarks about the file:"]
    for remark in account.remarks:
        words = f" ({', '.join(remark.words)})" if remark.words else ""
        lines.append(f"  [{remark.kind.replace('_', ' ')}] {remark.text}: {remark.count}{words}")
    if not account.remarks:
        lines.append("  none; everything in it was understood")
    lines += ["", "This format never says: " + "; ".join(reader.never_in_file) + "."]
    return lines


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m draftiqe7.account", description="Look at an account file.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser(
        "check", help="print what the file holds, in numbers only; nothing is imported")
    check.add_argument("file", type=Path, metavar="FILE")
    options = parser.parse_args(arguments)
    for stream in (sys.stdout, sys.stderr):  # older Windows consoles lack some letters
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        reader, account = read_account(options.file)
    except ImportRefused as refusal:
        print(f"Refused: {refusal}", file=sys.stderr)
        return 1
    catalog, _ = load_hero_database(data_dir())
    print("\n".join(summary(reader, account, catalog)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
