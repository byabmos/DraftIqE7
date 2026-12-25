"""What the Heroes pages remember for each profile, in one setting they share.

The pictures and the list keep element, class, speed and order together, so that going from
one to the other never shows other heroes by surprise. Beside them stand the groups that are
folded and the import file last taken: the player chose it, so the app may look whether it
was saved again since. It looks at that one file only, and never for another.
"""

import json
import logging
import sqlite3
from pathlib import Path

from draftiqe7.stats.rank import Settings
from draftiqe7.ui.saving import save_quietly

KEY = "roster_filters_{}"  # then the number of the profile
FILE, FOLDED = "file", "folded"
LONGEST_PATH = 1000
GONE = object()  # nothing chosen; None is a choice of its own: "unknown element"


def read(settings: Settings | None, profile_id: int | None) -> dict:
    """Whatever cannot be read counts as nothing chosen."""
    if settings is None or profile_id is None:
        return {}
    try:
        stored = json.loads(settings.get(KEY.format(profile_id)) or "{}")
    except (sqlite3.Error, ValueError, RecursionError):
        return {}
    return stored if isinstance(stored, dict) else {}


def change(settings: Settings | None, profile_id: int | None, **values: object) -> None:
    """Store these and leave the others. GONE takes a value away."""
    if settings is None or profile_id is None:
        return
    kept = read(settings, profile_id) | values
    kept = {name: value for name, value in kept.items() if value is not GONE}
    save_quietly(lambda: settings.set(KEY.format(profile_id), json.dumps(kept)))


def remember_file(settings: Settings | None, profile_id: int | None, path: Path,
                  saved: float | None) -> None:
    """The file just taken, and when it had been saved."""
    known = saved is not None and len(str(path)) <= LONGEST_PATH
    change(settings, profile_id, **{FILE: [str(path), saved] if known else GONE})


def file_of(stored: dict) -> tuple[Path, float] | None:
    kept = stored.get(FILE)
    if (isinstance(kept, list) and len(kept) == 2 and isinstance(kept[0], str)
            and 0 < len(kept[0]) <= LONGEST_PATH and type(kept[1]) in (int, float)):
        return Path(kept[0]), float(kept[1])
    return None


def newer(kept: tuple[Path, float] | None) -> Path | None:
    """The file, if it was saved again since it was taken. A disk may be slow to answer, so
    this is asked in the background."""
    if kept is None:
        return None
    path, taken = kept
    try:
        return path if path.is_file() and path.stat().st_mtime > taken + 1 else None
    except (OSError, ValueError):  # another PC, an unplugged disk: nothing to offer
        logging.getLogger("draftiqe7").info("The import file of last time cannot be looked at")
        return None
