"""One report, question or wish as a single file, and how such a file is read again.

`ReportFile` is the whole of it: a few texts and at most one picture, each already cleaned.
The player reads this very object and it is saved unchanged; nothing is added later. That is
what makes "this is all that is in it" true.

A file that comes back is untrusted: `load` takes only what `save` can have written, or a
report of an app from before this format, and refuses everything else whole.
"""

import re
import stat
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from io import BytesIO
from pathlib import Path

from draftiqe7 import __version__, edition
from draftiqe7.branding import PRODUCT
from draftiqe7.models.hero import write_safely

REPORT, ABOUT, DRAFT, HEROES, LOG = (
    "report.txt", "about.txt", "draft.txt", "heroes.txt", "log.txt")
ANSWERS = "answers.json"  # what tools/collect_reports.py reads; report.txt says the same
TEXTS = (REPORT, ABOUT, DRAFT, HEROES, LOG, ANSWERS)
PICTURES = {"picture.png": b"\x89PNG\r\n\x1a\n", "picture.jpg": b"\xff\xd8\xff"}
# What reports up to 0.12.1 held; the names in common mean the same.
_FORMER = {"crash.txt": b"", "screenshot.png": PICTURES["picture.png"]}

MOST_WRITTEN = 20_000  # characters of the player's own text
MOST_IN_A_TEXT = 1024 * 1024
MOST_IN_A_PICTURE = 8 * 1024 * 1024
MOST_BYTES = 12 * 1024 * 1024  # unpacked, and so also of the file

# What privacy.py cannot know: the number that stands for a player's account in the game.
_LABELLED = re.compile(
    r"\b((?:player|account|user|member|friend|stove|profile)[ _-]*(?:number|no\.?|nr\.?|id|code)"
    r"|uid)(\s*(?:is|was)?\s*[:=#]?\s*#?)(?=[\w-]*\d)[\w-]{3,40}(?:[ -]\d{2,})*", re.IGNORECASE)
_LONG_NUMBER = re.compile(r"(?<!\d)\d{7,}(?!\d)")
_NUMBER = "<number>"


class Category(StrEnum):
    BUG = "report"
    QUESTION = "question"
    WISH = "wish"
    DRAFTS = "drafts"


HEADS = {Category.BUG: "Something is wrong", Category.QUESTION: "Question",
         Category.WISH: "Wish", Category.DRAFTS: "Drafts and answers"}


class ReportError(ValueError):
    """It is not a report, or a damaged one. The message holds nothing from the file."""


@dataclass(frozen=True)
class Part:
    name: str  # one of ours, never a name from the player's PC
    content: bytes

    @property
    def text(self) -> str | None:
        """None for a picture."""
        return self.content.decode("utf-8") if self.name.endswith((".txt", ".json")) else None


@dataclass(frozen=True)
class ReportFile:
    parts: tuple[Part, ...]

    def without(self, name: str) -> "ReportFile":
        """The rest stays exactly as it was read."""
        return ReportFile(tuple(part for part in self.parts if part.name != name))

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(part.name for part in self.parts)


def clean(text: str, private: Callable[[str], str]) -> str:
    """Without private details. `private` is the filter of the problem report, which knows
    the names of this PC, its user and the profiles; player numbers are added to it here."""
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")  # half letters
    text = _LABELLED.sub(rf"\1\2{_NUMBER}", private(text))
    return _LONG_NUMBER.sub(_NUMBER, text)


def _cut(text: str) -> bytes:
    """The newest part of something very long, never half a letter."""
    content = text.encode("utf-8")
    if len(content) <= MOST_IN_A_TEXT:
        return content
    kept = content[-MOST_IN_A_TEXT + 100:].decode("utf-8", "ignore")
    return ("[older lines left out]\n" + kept).encode("utf-8")


def compose(category: Category, written: str, *, private: Callable[[str], str],
            about: str = "", draft: str = "", heroes: str = "", log: str = "",
            picture: Part | None = None, now: datetime | None = None, answers: str = "",
            most: int = MOST_WRITTEN) -> ReportFile:
    """Put it together from the parts the player has left in. `answers`: a cleaned text already,
    which another cleaning could make unreadable."""
    head = (f"{PRODUCT} {__version__}, {edition.name()}\n{HEADS[category]}, "
            f"{now or datetime.now():%Y-%m-%d %H:%M}\n\n")
    said = written.strip()[:most] or "(nothing written)"
    texts = ((REPORT, head + said), (ABOUT, about), (DRAFT, draft), (HEROES, heroes), (LOG, log))
    parts = [Part(name, _cut(clean(text, private))) for name, text in texts if text.strip()]
    if answers:
        parts.append(Part(ANSWERS, answers.encode("utf-8")))
    return ReportFile((*parts, *([picture] if picture is not None else [])))


def file_name(category: Category, now: datetime | None = None) -> str:
    """What it is and when, for example "DRAFTIQ report 2026-12-26 0915.zip"."""
    return f"DRAFTIQ {category.value} {now or datetime.now():%Y-%m-%d %H%M}.zip"


def save(report: ReportFile, path: Path) -> None:
    """OSError if it cannot be written; what was there before stays then."""
    packed = BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for part in report.parts:
            archive.writestr(part.name, part.content)
    write_safely(path, packed.getvalue())


def _member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> Part:
    name, picture = info.filename, {**PICTURES, **_FORMER}.get(info.filename, b"")
    kind = stat.S_IFMT(info.external_attr >> 16)
    if (info.flag_bits & 1 or kind not in (0, stat.S_IFREG)
            or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
        raise ReportError(f"{name} is encrypted, a link or packed in an unusual way")
    most = MOST_IN_A_PICTURE if picture else MOST_IN_A_TEXT
    with archive.open(info) as file:  # the stated size is not trusted
        content = file.read(most + 1)
    if len(content) > most:
        raise ReportError(f"{name} is too large")
    if picture:
        if not content.startswith(picture):
            raise ReportError(f"{name} is not a picture")
    else:
        content.decode("utf-8")
    return Part(name, content)


def load(path: Path) -> ReportFile:
    """Nothing is unpacked to the disk. ReportError if anything about it is odd."""
    allowed = {*TEXTS, *PICTURES, *_FORMER}
    try:
        if not path.is_file() or path.stat().st_size > MOST_BYTES:
            raise ReportError("This is not a file, or it is too large to be a report")
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if not set(names) <= allowed:
                raise ReportError("It holds other files than a report has")
            if REPORT not in names or len(set(names)) != len(names):
                raise ReportError("The text of the report is missing, or something is twice")
            found, left = [], MOST_BYTES
            for info in infos:
                found.append(_member(archive, info))
                left -= len(found[-1].content)
                if left < 0:
                    raise ReportError("It is too large to be a report")
    except ReportError:
        raise
    except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError, RuntimeError,
            EOFError) as error:
        raise ReportError("It is damaged, or not a report") from error
    except Exception as error:  # zlib has an error of its own, and a new one may come
        raise ReportError("It could not be read") from error
    if not found[names.index(REPORT)].text.startswith(PRODUCT):
        raise ReportError("Its text is not one the app has written")
    return ReportFile(tuple(found))
