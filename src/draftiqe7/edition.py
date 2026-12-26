"""Which edition this is: the normal one, or the tester version.

One program and one version number for both. Asked here and nowhere else, so that the
tester parts have one switch. The switch is a small file that comes with the testers' zip
and holds nothing but one known line. It lies in the data folder, not beside the program:
an update or a repair puts the program's folder in order again, while the data folder is
left alone. Without it, or with a damaged one, this is the normal edition.
"""

from enum import StrEnum
from pathlib import Path

from draftiqe7.models.hero import write_safely

MARKER = "tester_version.txt"
MARK = "DRAFTIQ tester version"  # its first line; what follows is for people
_MOST = 4096


class Edition(StrEnum):
    NORMAL = "normal"
    TESTER = "tester"


NAMES = {Edition.NORMAL: "Normal", Edition.TESTER: "Tester version"}

_current = Edition.NORMAL


def is_marker(path: Path) -> bool:
    """Whether this is the small file, whole and as it was given out."""
    try:
        if not path.is_file() or path.stat().st_size > _MOST:
            return False
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeError):
        return False
    return bool(lines) and lines[0].strip() == MARK


def start(directory: Path) -> Edition:
    """Said once, before the window is made."""
    set_edition(Edition.TESTER if is_marker(directory / MARKER) else Edition.NORMAL)
    return _current


def turn_on(directory: Path) -> None:
    """From the next start on. OSError if it cannot be stored."""
    write_safely(directory / MARKER, f"{MARK}\n".encode("ascii"))


def turn_off(directory: Path) -> None:
    (directory / MARKER).unlink(missing_ok=True)


def current() -> Edition:
    return _current


def set_edition(edition: Edition) -> None:
    """Tests say it themselves; the app does with `start`."""
    global _current
    _current = Edition(edition)


def is_tester() -> bool:
    return _current is Edition.TESTER


def name() -> str:
    """For Settings and for reports."""
    return NAMES[_current]
