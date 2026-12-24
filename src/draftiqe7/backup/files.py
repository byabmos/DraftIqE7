"""The backup file: one ZIP with the database, the reviews and a short description.

It is written under a temporary name, read back with every check a restore makes, and only
then moved into place, so a file with a backup's name is always a complete one. Reading
never unpacks by name: the two known members are copied to names of our own.
"""

import hashlib
import json
import logging
import os
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from draftiqe7 import __version__
from draftiqe7.backup.checking import RESTORE_MARK, Rows, read_database
from draftiqe7.backup.contents import Contents, present_reviews, summarise
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.knowledge.entries import MAX_BYTES as MAX_REVIEWS
from draftiqe7.knowledge.entries import KnowledgeError, read_json
from draftiqe7.knowledge.reviews import parse_reviews

log = logging.getLogger("draftiqe7")

FORMAT = 1
PRODUCT_ID = "DRAFTIQE7"
SUFFIX = ".draftiqe7-backup"
DESCRIPTION, DATABASE, REVIEWS = "backup.json", "user.db", "knowledge/reviews.json"
MAX_FILE = 200 * 1024 * 1024  # of the backup file itself
MAX_DATABASE = 200 * 1024 * 1024
_MAX_DESCRIPTION = 64 * 1024
_LIMITS = {DESCRIPTION: _MAX_DESCRIPTION, DATABASE: MAX_DATABASE, REVIEWS: MAX_REVIEWS}
_SQLITE = b"SQLite format 3\x00"
_DAMAGED = "The file is damaged or not a DRAFTIQᴱ⁷ backup"


@dataclass(frozen=True)
class Backup:
    """A backup that passed every check, ready to be restored."""

    name: str  # of the file it was read from
    made: str | None  # local date and time; None for a plain database copy
    app_version: str | None
    database_format: int  # as it was made; the rows below are in the current format
    rows: Rows
    reviews: bytes | None  # the reviews file as it is, checked
    contents: Contents
    remarks: tuple[str, ...] = ()


def _snapshot(connection: sqlite3.Connection, target: Path) -> None:
    """A consistent copy of the database, without what was deleted from it."""
    with closing(sqlite3.connect(target)) as copy:
        connection.backup(copy)
        with copy:
            copy.execute("DELETE FROM app_settings WHERE key = ?", (RESTORE_MARK,))
        copy.execute("VACUUM")


def _sync(path: Path) -> None:
    with path.open("r+b") as file:
        os.fsync(file.fileno())


def inside(path: Path, folder: Path) -> bool:
    """Whether a path lies in a folder, also through links and other spellings."""
    path, folder = path.resolve(), folder.resolve()
    for part in (path, *path.parents):
        try:
            if os.path.samefile(part, folder):
                return True
        except OSError:
            continue  # this part does not exist yet
    return False


def create_backup(connection: sqlite3.Connection, directory: Path, target: Path,
                  *, now: datetime | None = None) -> Contents:
    """Write everything the player has entered to `target`. Returns what is in the file.

    A file that was at `target` is replaced only by a complete, checked backup.
    """
    target, now = Path(target), now or datetime.now()
    if inside(target, directory) and not inside(target, directory / "safety_copies"):
        raise BackupFileError(
            "This folder holds the app's own data. Choose another one, for example Documents "
            "or a USB stick.")
    if connection.in_transaction:
        raise BackupFileError("Your data is being changed just now. Try again in a moment.")
    reviews = present_reviews(directory)
    temporary = None
    try:
        with tempfile.TemporaryDirectory(prefix="draftiqe7-") as folder:
            work = Path(folder)
            _snapshot(connection, work / "user.db")
            members = {DATABASE: (work / "user.db").read_bytes()}
            if reviews.decisions or reviews.notes:
                reviews.export(work / "reviews.json")
                members[REVIEWS] = (work / "reviews.json").read_bytes()
        description = {
            "format": FORMAT, "product": PRODUCT_ID, "app_version": __version__,
            "made": f"{now:%Y-%m-%d %H:%M}",
            "files": {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                      for name, data in members.items()},
        }
        handle, name = tempfile.mkstemp(".part", "backup-", target.parent)
        os.close(handle)
        temporary = Path(name)
        with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(DESCRIPTION, json.dumps(description, indent=1))
            for member, data in members.items():
                archive.writestr(member, data)
        _sync(temporary)
        written = read_backup(temporary)  # every check of a restore, before it gets its name
        os.replace(temporary, target)
        temporary = None
    except (OSError, sqlite3.Error, KnowledgeError, zipfile.LargeZipFile) as error:
        log.warning("A backup could not be written", exc_info=True)
        raise BackupFileError(f"The backup could not be written: {error}") from error
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                log.warning("An unfinished backup could not be removed")
    return written.contents


def _member(archive: zipfile.ZipFile, name: str) -> bytes:
    limit = _LIMITS[name]
    with archive.open(name) as file:  # the stated size is not trusted
        data = file.read(limit + 1)
    if len(data) > limit:
        raise BackupFileError(f"{_DAMAGED}: {name} is too large")
    return data


def _description(data: bytes) -> dict:
    try:
        stated = json.loads(data.decode("utf-8"))
        if stated["product"] != PRODUCT_ID or type(stated["format"]) is not int:
            raise ValueError("Not ours")
        if stated["format"] > FORMAT:
            raise BackupFileError(
                "The file was made by a newer version of the app. Update the app first.")
        if (stated["format"] != FORMAT or not isinstance(stated["files"], dict)
                or not isinstance(stated["made"], str)
                or not isinstance(stated["app_version"], str)):
            raise ValueError("Unknown format")
        return stated
    except BackupFileError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise BackupFileError(_DAMAGED) from error


def _members(path: Path) -> tuple[dict, dict[str, bytes]]:
    """The description and the files of a backup, each matching its checksum."""
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if (len(set(names)) != len(names) or DESCRIPTION not in names or DATABASE not in names
                or not set(names) <= set(_LIMITS)):
            raise BackupFileError(_DAMAGED)
        stated = _description(_member(archive, DESCRIPTION))
        found = {name: _member(archive, name) for name in names if name != DESCRIPTION}
    if set(stated["files"]) != set(found):
        raise BackupFileError(f"{_DAMAGED}: a part is missing")
    for name, data in found.items():
        expected = stated["files"][name]
        if expected != {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}:
            raise BackupFileError(f"{_DAMAGED}: {name} is not as it was written")
    return stated, found


def read_backup(path: Path) -> Backup:
    """Check a backup, or a plain copy of the database, completely. Changes nothing."""
    path = Path(path)
    try:
        if not path.is_file():
            raise BackupFileError("There is no such file")
        if path.stat().st_size > MAX_FILE:
            raise BackupFileError("The file is too large to be a backup")
        with path.open("rb") as file:
            plain = file.read(len(_SQLITE)) == _SQLITE
        with tempfile.TemporaryDirectory(prefix="draftiqe7-") as folder:
            work = Path(folder)
            if plain:  # "Save my profiles", or a copy made before an upgrade
                stated, found = None, {DATABASE: path.read_bytes()}
            else:
                stated, found = _members(path)
            (work / "given.db").write_bytes(found[DATABASE])
            rows, database_format, remarks = read_database(work / "given.db", work)
            reviews = found.get(REVIEWS)
            decisions, notes = [], {}
            if reviews is not None:
                (work / "reviews.json").write_bytes(reviews)
                decisions, notes = parse_reviews(
                    read_json(work / "reviews.json", "The review file"))
    except BackupFileError:
        raise
    except KnowledgeError as error:
        raise BackupFileError(f"{_DAMAGED}: {error}") from error
    except OSError as error:
        raise BackupFileError(f"The file could not be read: {error}") from error
    except Exception as error:  # a damaged ZIP fails in many ways; none may pass
        log.warning("A backup file was refused", exc_info=True)
        raise BackupFileError(_DAMAGED) from error
    return Backup(
        path.name, stated and stated["made"][:40], stated and stated["app_version"][:40],
        database_format, rows, reviews, summarise(rows, len(decisions), len(notes)), remarks)
