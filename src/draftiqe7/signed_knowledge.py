"""A file of counters and synergies that the owner has signed, opened on this PC.

The signed file is kept as it came and its signature is checked again every time it is
used. It never replaces a newer one, and the app's own entries are used where they are
newer. The owner's decisions in reviews.json stay apart, as with any knowledge file.

Draft rules are not opened this way: see docs/user_guide.md, "Signed files".
"""

import json
import logging
import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from draftiqe7.access.public_keys import PublicKeysError, load_public_keys
from draftiqe7.access.signed import MAX_BYTES, SignedFileError, read_signed
from draftiqe7.knowledge.entries import (
    ENTRIES_FILE,
    KnowledgeError,
    load_entries,
)

log = logging.getLogger("draftiqe7")

CHANNEL = "knowledge"
FOLDER = "knowledge"  # inside the user data folder
SIGNED, ENTRIES, NUMBER = "signed_knowledge.json", "signed_entries.json", "signed_number.json"
NOT_SET_UP = ("Signing is not set up in this version of the app: it has no public key of the "
              "owner. So no signed file can be checked, and none is opened.")


@dataclass(frozen=True)
class InUse:
    """The signed entries the app uses."""

    path: Path  # of the checked entries, for the knowledge book
    number: int
    made: date
    entries: int


def signing_keys(keys=None) -> tuple:
    """The owner's public keys, or SignedFileError with what to tell the player."""
    if keys is None:
        try:
            keys = load_public_keys()
        except PublicKeysError as error:
            raise SignedFileError(str(error)) from error
    if not keys:
        raise SignedFileError(NOT_SET_UP)
    return keys


def _write(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".part")
    with temporary.open("wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def _read(path: Path) -> bytes:
    with path.open("rb") as file:
        return file.read(MAX_BYTES + 1)


def _highest(folder: Path) -> int:
    try:
        number = json.loads((folder / NUMBER).read_text(encoding="ascii"))["number"]
        return number if type(number) is int else 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return 0


def _checked(folder: Path, content: bytes, number: int, made: date) -> InUse:
    """The signed content as a knowledge file that has passed the format checks."""
    path = folder / ENTRIES
    temporary = folder / (ENTRIES + ".checking")
    try:
        temporary.write_bytes(content)
        entries = load_entries(temporary)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return InUse(path, number, made, len(entries))


def install(directory: Path, source: Path, *, keys=None) -> InUse:
    """Check a signed file of the player's choice and use it from now on.

    Raises SignedFileError or KnowledgeError, and then nothing has changed.
    """
    keys = signing_keys(keys)
    folder = directory / FOLDER
    try:
        data = _read(source)
        current = None
        try:
            current = read_signed(_read(folder / SIGNED), CHANNEL, keys=keys).number
        except (OSError, SignedFileError):
            pass
        # With the kept file gone or unreadable, the same one may be opened again.
        newer_than = current if current is not None else _highest(folder) - 1
        file = read_signed(data, CHANNEL, newer_than=newer_than, keys=keys)
        folder.mkdir(parents=True, exist_ok=True)
        found = _checked(folder, file.content, file.number, file.made)
        _write(folder / SIGNED, data)
        _write(folder / NUMBER, json.dumps({"number": file.number}).encode("ascii"))
    except OSError as error:
        raise SignedFileError(f"The file could not be opened: {error}") from error
    return found


def in_use(directory: Path, *, keys=None,
           builtin: Path = ENTRIES_FILE) -> tuple[InUse | None, str | None]:
    """The signed entries to use instead of the app's own, and what to tell if a kept file
    is not used. Both None where no signed file was ever opened."""
    folder = directory / FOLDER
    if not (folder / SIGNED).exists():
        return None, None
    try:
        keys = signing_keys(keys)
        file = read_signed(_read(folder / SIGNED), CHANNEL, keys=keys)
        found = _checked(folder, file.content, file.number, file.made)
        newest = max((change.day for entry in load_entries(builtin) for change in entry.history),
                     default=date.min)
    except (OSError, SignedFileError, KnowledgeError) as error:
        log.warning("The signed knowledge file is not used: %s", error)
        return None, f"Your signed knowledge file is not used: {error}"
    if newest > found.made:
        return None, ("The entries that came with the app are newer than your signed file, "
                      "so they are used.")
    return found, None
