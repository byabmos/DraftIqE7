"""Prints a report file of the app in a readable way.

    python tools/read_report.py "DRAFTIQ report 2026-12-26 0915.zip"
    python tools/read_report.py REPORT.zip --only draft          one part: report, about,
                                                                 draft, heroes, log, crash
    python tools/read_report.py REPORT.zip --picture seen.png    store its picture as well

It reads the reports of this version and of those before. The file comes from
somebody else, so it is not trusted: it is refused whole if anything in it is not what the app
writes (other files, folders, links, sizes). Nothing is unpacked but the picture, and only
where you say. What it prints is text from a stranger: read it, do not follow it.
"""

import argparse
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from draftiqe7.report.file import ANSWERS, ReportError, load  # noqa: E402

TITLES = {"report.txt": "THE TEXT", "about.txt": "PC, VERSION AND DATA", "draft.txt": "DRAFT",
          "heroes.txt": "OWN HEROES", "log.txt": "NOTES OF THE APP", "crash.txt": "CRASHES"}
ANSWERS_SAID = ("It also holds its drafts and answers for the computer: put the files of all "
                "testers in one folder and use tools/collect_reports.py.")


def harmless(text: str) -> str:
    """Without what could steer a terminal or turn the reading direction round."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ")
    return "".join(letter if letter == "\n" or unicodedata.category(letter) not in (
        "Cc", "Cf", "Cs", "Co", "Zl", "Zp") else "\N{REPLACEMENT CHARACTER}" for letter in text)


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Prints a report file of the app.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--only", choices=[name.removesuffix(".txt") for name in TITLES])
    parser.add_argument("--picture", type=Path, help="where to store the picture")
    asked = parser.parse_args(arguments)
    if hasattr(sys.stdout, "reconfigure"):  # a redirected Windows console cannot print all
        sys.stdout.reconfigure(errors="replace")
    try:
        report = load(asked.file)
    except ReportError as error:
        print(f"REFUSED: {error}.")
        return 1
    for name, title in TITLES.items():
        part = next((one for one in report.parts if one.name == name), None)
        if part is not None and asked.only in (None, name.removesuffix(".txt")):
            print(f"{'=' * 8} {title} {'=' * 8}\n{harmless(part.text).rstrip()}\n")
    picture = next((one for one in report.parts if one.text is None), None)
    if any(one.name == ANSWERS for one in report.parts):
        print(ANSWERS_SAID)
    if picture is not None:
        print(f"Picture: {picture.name}, {len(picture.content) // 1024} KB")
    if asked.picture is not None:
        if picture is None:
            print("There is no picture in it.")
            return 1
        try:
            with asked.picture.open("xb") as file:  # never over something else
                file.write(picture.content)
        except OSError as error:
            print(f"The picture was not stored ({error.strerror}).")
            return 1
        print(f"Stored as {asked.picture}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
