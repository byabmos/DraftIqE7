"""Putting a backup back: all of it or nothing, after a safety copy of what was there.

The database is changed inside one transaction of the connection the app is using, so no
file is swapped under it. The reviews are a file of their own, so a small journal notes
what was being done: if the program or the PC stops in the middle, the next start either
finishes the restore or undoes it, depending on whether the database had taken it.
"""

import json
import logging
import os
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path

from draftiqe7.backup.checking import (
    PROFILE_SETTINGS,
    RESTORE_MARK,
    Rows,
    insert,
    profile_of_setting,
    tables_of,
)
from draftiqe7.backup.contents import present_reviews
from draftiqe7.backup.files import SUFFIX, Backup, create_backup
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.knowledge.entries import KnowledgeError, read_json
from draftiqe7.knowledge.reviews import REVIEWS_FILE, parse_reviews, write_json

log = logging.getLogger("draftiqe7")

SAFETY_FOLDER = "safety_copies"
KEPT_COPIES = 10
JOURNAL = "restore.journal.json"


class Mode(Enum):
    REPLACE = "replace"  # everything here becomes as the backup has it
    ADD = "add"  # its profiles come in beside the ones here


@dataclass(frozen=True)
class Restored:
    safety_copy: Path  # of what was there before; it can be restored like any backup
    names: tuple[str, ...]  # of the profiles that came in, as they are called here


def safety_folder(directory: Path) -> Path:
    return directory / SAFETY_FOLDER


def _safety_copy(connection: sqlite3.Connection, directory: Path, now: datetime,
                 before: str = "restore") -> Path:
    folder = safety_folder(directory)
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise BackupFileError(
            f"No safety copy could be made, so nothing was changed. ({error})") from error
    stem, number = f"before-{before}-{now:%Y%m%d-%H%M%S}", 1
    while (path := folder / f"{stem}{'' if number == 1 else f'-{number}'}{SUFFIX}").exists():
        number += 1
    try:
        create_backup(connection, directory, path, now=now)
    except BackupFileError as error:
        raise BackupFileError(
            "No safety copy of your present data could be made, so nothing was changed. "
            f"{error}") from error
    return path


def _drop_old_copies(directory: Path, keep: Path, before: str = "restore") -> None:
    copies = sorted(safety_folder(directory).glob(f"before-{before}-*{SUFFIX}"),
                    key=lambda path: (path.stat().st_mtime_ns, path.name), reverse=True)
    for path in copies[KEPT_COPIES:]:
        if path != keep:
            try:
                path.unlink()
            except OSError:
                log.warning("An old safety copy could not be removed")


def copy_before_update(connection: sqlite3.Connection, directory: Path,
                       *, now: datetime | None = None) -> Path:
    """A checked safety copy before the app itself is replaced. BackupFileError if none."""
    path = _safety_copy(connection, directory, now or datetime.now(), "update")
    _drop_old_copies(directory, path, "update")
    return path


def copy_before_repair(connection: sqlite3.Connection, directory: Path,
                       *, now: datetime | None = None) -> Path:
    """A checked safety copy before many heroes are changed at once. BackupFileError if none."""
    path = _safety_copy(connection, directory, now or datetime.now(), "gear")
    _drop_old_copies(directory, path, "gear")
    return path


# ---------------------------------------------------------------- what comes in


def free_name(name: str, taken: set[str]) -> str:
    """The name, or with "(restored)" after it if a profile here already has it."""
    number, chosen = 1, name
    while chosen.casefold() in taken:
        chosen = f"{name} (restored{'' if number == 1 else f' {number}'})"
        number += 1
    return chosen


def _add(connection: sqlite3.Connection, rows: Rows) -> tuple[str, ...]:
    """Insert the profiles of a backup under new numbers. Settings of this PC stay."""
    taken = {row[0] for row in connection.execute("SELECT name_key FROM profiles")}
    profiles, imports, names = {}, {}, []
    for row in sorted(rows["profiles"], key=lambda row: row["id"]):
        name = free_name(row["name"], taken)
        taken.add(name.casefold())
        fields = {key: value for key, value in row.items() if key != "id"}
        fields |= {"name": name, "name_key": name.casefold()}
        profiles[row["id"]] = connection.execute(
            f"INSERT INTO profiles ({', '.join(fields)}) VALUES "
            f"({', '.join('?' * len(fields))})", list(fields.values())).lastrowid
        names.append(name)
    for row in sorted(rows["imports"], key=lambda row: row["id"]):
        imports[row["id"]] = connection.execute(
            "INSERT INTO imports (profile_id, format, imported) VALUES (?, ?, ?)",
            (profiles[row["profile_id"]], row["format"], row["imported"])).lastrowid

    coming: Rows = {}
    for table, given in rows.items():
        if table in ("profiles", "imports", "app_settings"):
            continue
        coming[table] = []
        for row in given:
            row = dict(row)
            if "profile_id" in row:
                row["profile_id"] = profiles[row["profile_id"]]
            if "import_id" in row:
                row["import_id"] = imports[row["import_id"]]
            if table == "drafts":
                del row["id"]  # a new number, in the same order
            coming[table].append(row)
    insert(connection, coming)

    for number in profiles.values():  # nothing left over from before may apply to them
        for kind in PROFILE_SETTINGS:
            connection.execute("DELETE FROM app_settings WHERE key = ?", (f"{kind}{number}",))
    for row in rows["app_settings"]:
        owner = profile_of_setting(row["key"])
        if owner:
            connection.execute("INSERT INTO app_settings (key, value) VALUES (?, ?)",
                               (f"{owner[0]}{profiles[owner[1]]}", row["value"]))
    return tuple(names)


def _replace(connection: sqlite3.Connection, rows: Rows) -> tuple[str, ...]:
    for table in reversed(tables_of(connection)):
        connection.execute(f"DELETE FROM {table}")
    insert(connection, rows)
    return tuple(row["name"] for row in rows["profiles"])


# ---------------------------------------------------------------- the reviews file


def _files(directory: Path) -> tuple[Path, Path, Path, Path]:
    """The reviews, the new ones waiting, the old ones set aside and the older copy."""
    current = directory / REVIEWS_FILE
    return (current, current.with_name("reviews.restoring.json"),
            current.with_name("reviews.before-restore.json"),
            current.with_name("reviews.previous.json"))


def _sound(path: Path) -> bool:
    try:
        parse_reviews(read_json(path, "The review file"))
    except KnowledgeError:
        return False
    return True


def _finish(directory: Path) -> None:
    """After the database has taken the restore: the old reviews become the older copy."""
    _, _, before, previous = _files(directory)
    if not before.exists():
        return
    if _sound(before):
        os.replace(before, previous)
    else:  # it may be worth repairing, so it is never thrown away
        number = 1
        while (spare := before.with_name(f"reviews.damaged-{number}.json")).exists():
            number += 1
        os.replace(before, spare)


def _undo(directory: Path, had_reviews: bool) -> None:
    """The database did not take the restore: the reviews are as they were."""
    current, waiting, before, _ = _files(directory)
    if before.exists():
        os.replace(before, current)
    elif not had_reviews and not waiting.exists():
        current.unlink(missing_ok=True)  # it came from the backup
    waiting.unlink(missing_ok=True)


def finish_interrupted_restore(connection: sqlite3.Connection, directory: Path) -> str | None:
    """At the start of the app: end a restore that was cut off. Returns what to tell."""
    journal = directory / JOURNAL
    if not journal.exists():
        return None
    try:
        noted = json.loads(journal.read_text(encoding="utf-8"))
        number, had = str(noted["id"]), bool(noted["had_reviews"])
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        log.warning("The note about a restore could not be read", exc_info=True)
        return ("A restore may have been cut off, and the note about it cannot be read. Look "
                "at your profiles. The safety copies are under Settings, Backup.")
    mark = connection.execute(
        "SELECT value FROM app_settings WHERE key = ?", (RESTORE_MARK,)).fetchone()
    taken = mark is not None and mark[0] == number
    try:
        if taken:
            _finish(directory)
        else:
            _undo(directory, had)
        _files(directory)[1].unlink(missing_ok=True)
        journal.unlink()
        with connection:
            connection.execute("DELETE FROM app_settings WHERE key = ?", (RESTORE_MARK,))
    except (OSError, sqlite3.Error):
        log.error("A cut off restore could not be ended", exc_info=True)
        return ("A restore was cut off and could not be ended yet. Close other programs that "
                "may use the app's data, then start the app again.")
    return ("A restore was cut off last time. It has been completed."
            if taken else
            "A restore was cut off last time. It has been undone: your data is as before.")


# ---------------------------------------------------------------- the restore


def restore(connection: sqlite3.Connection, directory: Path, backup: Backup, mode: Mode,
            *, now: datetime | None = None) -> Restored:
    """Put a checked backup back. On any failure nothing has changed.

    Replacing makes the database as the backup has it; reviews are replaced only if the
    backup holds some, so that none are lost to a backup without. Adding keeps everything
    here and takes the backup's reviews only if this PC has none.
    """
    now = now or datetime.now()
    mode = Mode(mode)
    if connection.in_transaction:
        raise BackupFileError("Your data is being changed just now. Try again in a moment.")
    if (directory / JOURNAL).exists():
        finish_interrupted_restore(connection, directory)
        if (directory / JOURNAL).exists():
            raise BackupFileError(
                "An earlier restore could not be ended yet. Start the app again first.")
    if mode is Mode.REPLACE and not backup.rows["profiles"]:
        raise BackupFileError("The backup holds no profile, so there is nothing to put back")
    here = present_reviews(directory)
    reviews = backup.reviews
    if mode is Mode.ADD and (here.decisions or here.notes):
        reviews = None
    safety = _safety_copy(connection, directory, now)

    current, waiting, before, _ = _files(directory)
    journal, number, had = directory / JOURNAL, secrets.token_hex(8), current.exists()
    try:
        if reviews is not None:
            current.parent.mkdir(parents=True, exist_ok=True)
            before.unlink(missing_ok=True)
            with waiting.open("wb") as file:
                file.write(reviews)
                file.flush()
                os.fsync(file.fileno())
            write_json(journal, {"id": number, "had_reviews": had})
        connection.execute("BEGIN IMMEDIATE")
        names = (_replace if mode is Mode.REPLACE else _add)(connection, backup.rows)
        if reviews is not None:
            connection.execute("INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                               (RESTORE_MARK, number))
            if had:
                os.replace(current, before)
            os.replace(waiting, current)
        connection.commit()
    except BaseException as error:
        connection.rollback()
        try:
            if journal.exists():
                _undo(directory, had)
                journal.unlink()
            waiting.unlink(missing_ok=True)
        except OSError:  # the journal stays, and the next start undoes it
            log.error("The reviews could not be put back yet", exc_info=True)
        if isinstance(error, (OSError, sqlite3.Error, KnowledgeError, KeyError)):
            log.error("A restore failed", exc_info=True)
            raise BackupFileError(
                f"The backup was not restored. Your data is as before. ({error})") from error
        raise

    if reviews is not None:
        try:
            _finish(directory)
            journal.unlink()
            with connection:
                connection.execute("DELETE FROM app_settings WHERE key = ?", (RESTORE_MARK,))
        except (OSError, sqlite3.Error):  # all is restored; the next start tidies up
            log.warning("A restore could not be tidied up", exc_info=True)
    _drop_old_copies(directory, safety)
    return Restored(safety, names)
