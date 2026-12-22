"""Opening and upgrading the user database."""

import sqlite3
from pathlib import Path

_FOLDER = Path(__file__).resolve().parent
# Entry N upgrades a database from version N to N + 1. Never edit a released one.
MIGRATIONS = (_FOLDER / "schema.sql", _FOLDER / "schema_v2.sql")
SCHEMA_VERSION = len(MIGRATIONS)


class DatabaseTooNewError(RuntimeError):
    """The database was written by a newer version of the app."""


def open_database(path: Path | str) -> sqlite3.Connection:
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        _migrate(connection)
    except BaseException:
        connection.close()
        raise
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise DatabaseTooNewError(
            f"Database version {version} is newer than this app supports ({SCHEMA_VERSION})"
        )
    if version == SCHEMA_VERSION:
        return
    script = "\n".join(path.read_text(encoding="utf-8") for path in MIGRATIONS[version:])
    try:
        # One transaction: a failed upgrade leaves the database as it was.
        connection.executescript(
            f"BEGIN;\n{script}\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
        )
    except sqlite3.Error:
        connection.rollback()
        raise
