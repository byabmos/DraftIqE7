"""Opening and upgrading the user database."""

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1
SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"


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
    schema = SCHEMA_FILE.read_text(encoding="utf-8")
    try:
        # One transaction: a failed upgrade leaves the database as it was.
        connection.executescript(
            f"BEGIN;\n{schema}\nPRAGMA user_version = {SCHEMA_VERSION};\nCOMMIT;"
        )
    except sqlite3.Error:
        connection.rollback()
        raise
