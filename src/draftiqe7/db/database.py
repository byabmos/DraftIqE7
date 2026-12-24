"""Opening and upgrading the user database."""

import sqlite3
from pathlib import Path

_FOLDER = Path(__file__).resolve().parent
# Entry N upgrades a database from version N to N + 1. Never edit a released one.
MIGRATIONS = (_FOLDER / "schema.sql", _FOLDER / "schema_v2.sql", _FOLDER / "schema_v3.sql",
              _FOLDER / "schema_v4.sql")
SCHEMA_VERSION = len(MIGRATIONS)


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
    """Keep the data as it was before an upgrade, beside the database."""
    if str(path) == ":memory:":
        return
    source = sqlite3.connect(path)
    target = sqlite3.connect(f"{path}.v{version}.bak")
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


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
