"""Opening and upgrading the user database."""

import filecmp
import logging
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

log = logging.getLogger("draftiqe7")

_FOLDER = Path(__file__).resolve().parent
# Entry N upgrades a database from version N to N + 1. Never edit a released one.
MIGRATIONS = (_FOLDER / "schema.sql", _FOLDER / "schema_v2.sql", _FOLDER / "schema_v3.sql",
              _FOLDER / "schema_v4.sql", _FOLDER / "schema_v5.sql")
SCHEMA_VERSION = len(MIGRATIONS)


class BackupError(RuntimeError):
    """No copy could be made, so the upgrade was not begun."""


class DatabaseTooNewError(RuntimeError):
    """The database was written by a newer version of the app."""


def open_database(path: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        if _version(connection) != SCHEMA_VERSION:
            _migrate(connection, path)
    except BaseException:
        connection.close()
        raise
    return connection


def _version(connection: sqlite3.Connection) -> int:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise DatabaseTooNewError(
            f"Database version {version} is newer than this app supports ({SCHEMA_VERSION})"
        )
    return version


def _statements(script: str):
    buffer = ""
    for piece in script.split(";"):
        buffer += piece + ";"
        if sqlite3.complete_statement(buffer):
            yield buffer
            buffer = ""


def _back_up(path: Path | str, version: int) -> None:
    """Keep the data as it was before an upgrade, beside the database.

    A backup that is already there is never replaced, whatever it is. Without a checked copy
    there is no upgrade: the owner's data comes first (owner, 2026-12-24).
    """
    if str(path) == ":memory:":
        return
    path = Path(path)
    copy = None
    try:
        handle, name = tempfile.mkstemp(".part", f"{path.name}.v{version}.", path.parent)
        os.close(handle)
        copy = Path(name)
        with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(copy)) as target:
            source.backup(target)
            if (target.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                    or target.execute("PRAGMA user_version").fetchone() != (version,)):
                raise sqlite3.DatabaseError("The copy is not like the original")
        number = 1
        while True:
            name = f"{path.name}.v{version}{'' if number == 1 else f'.{number}'}.bak"
            kept = path.with_name(name)
            if not os.path.lexists(kept):
                os.rename(copy, kept)
                return
            if kept.is_file() and filecmp.cmp(copy, kept, shallow=False):
                return  # an upgrade that failed before left this very copy
            number += 1
    except (sqlite3.Error, OSError) as error:
        raise BackupError(
            "Your saved data has to be upgraded for this version, but no safety copy of it "
            "could be made first. Nothing was changed. Make sure that the disk has free space, "
            f"then start the app again. ({error})") from error
    finally:
        if copy is not None:
            try:
                copy.unlink(missing_ok=True)
            except OSError:
                log.warning("An unfinished copy could not be removed")


def _migrate(connection: sqlite3.Connection, path: Path | str) -> None:
    # One write transaction: a failed upgrade changes nothing, and a second
    # process waits here and then finds the work already done.
    connection.execute("BEGIN IMMEDIATE")
    try:
        version = _version(connection)
        if 0 < version < SCHEMA_VERSION:
            _back_up(path, version)
        for migration in MIGRATIONS[version:]:
            for statement in _statements(migration.read_text(encoding="utf-8")):
                connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
