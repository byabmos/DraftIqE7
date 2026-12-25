"""Which edition this is: the normal one, or the tester version.

One program and one version number for both. Asked here and nowhere else, so that the
tester parts have one switch. Nothing turns the tester version on yet but `set_edition`:
the tester zip will do that with its own small file.
"""

from enum import StrEnum


class Edition(StrEnum):
    NORMAL = "normal"
    TESTER = "tester"


NAMES = {Edition.NORMAL: "Normal", Edition.TESTER: "Tester version"}

_current = Edition.NORMAL


def current() -> Edition:
    return _current


def set_edition(edition: Edition) -> None:
    """Said once at the start, by whatever knows it; tests set it too."""
    global _current
    _current = Edition(edition)


def is_tester() -> bool:
    return _current is Edition.TESTER


def name() -> str:
    """For Settings and for reports."""
    return NAMES[_current]
