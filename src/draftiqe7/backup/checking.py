"""Reading a database that may be damaged or made to do harm.

The file is only looked at through a private copy. Its own schema must be exactly ours,
so it cannot bring views or triggers that run when it is read. Its rows are then put into
a database that our own migrations built, so every rule of the schema is checked again,
and an older format is upgraded there. Nothing of the file itself is ever run or kept.
"""

import base64
import binascii
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from draftiqe7.account.model import Stat
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.db.arena import is_day, read_team
from draftiqe7.db.database import (
    MIGRATIONS,
    SCHEMA_VERSION,
    BackupError,
    _statements,
    open_database,
)
from draftiqe7.roster import Readiness

# In the order in which rows can be inserted. A test fails if the schema gains a table.
TABLES = ("profiles", "profile_heroes", "profile_playstyles", "drafts", "imports",
          "imported_heroes", "imported_gear", "imported_substats", "imported_saved_builds",
          "import_changes", "arena_battles", "arena_weeks", "arena_guide", "arena_defenses",
          "app_settings")

# Settings that belong to one profile end in its number.
PROFILE_SETTINGS = ("rank:", "stats_filters:", "library_filters_", "roster_filters_",
                    "advice_statistics:", "nicknames:", "gear:", "mock_battle:",
                    "arena_places:")
# Written while a restore is under way; never part of a backup.
RESTORE_MARK = "restore_commit"

Rows = dict[str, list[dict]]

_MAX_TEXT = 2_000_000  # characters of one value: far above any note or draft
_MAX_NAME = 40_000  # what a name field of Qt takes, so no own profile is refused
_MAX_NUMBER = 10**15
_MAX_ROWS = 2_000_000  # of all tables together
_SQL = re.compile(r"('(?:[^']|'')*')|--[^\n]*|/\*.*?\*/", re.DOTALL)
_PROFILE_KEY = re.compile(
    "(" + "|".join(map(re.escape, PROFILE_SETTINGS)) + r")([0-9]{1,15})")
_DAMAGED = "The database in the file is damaged"


def _plain_sql(sql: str | None) -> str:
    """The statement without comments and with one space between words."""
    if sql is None:
        return ""
    return " ".join(_SQL.sub(lambda match: match[1] or " ", sql).split())


def _schema(connection: sqlite3.Connection) -> set[tuple[str, str, str, str]]:
    return {(kind, name, table, _plain_sql(sql)) for kind, name, table, sql in
            connection.execute("SELECT type, name, tbl_name, sql FROM sqlite_master")}


def _empty(path: Path | str, version: int) -> sqlite3.Connection:
    """A new database of exactly this format."""
    connection = sqlite3.connect(path)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        for migration in MIGRATIONS[:version]:
            for statement in _statements(migration.read_text(encoding="utf-8")):
                connection.execute(statement)
        connection.execute(f"PRAGMA user_version = {version}")
        connection.commit()
    except BaseException:
        connection.close()
        raise
    return connection


def columns(connection: sqlite3.Connection, table: str) -> list[tuple[str, str]]:
    """Name and declared type of each column. The table name is always one of ours."""
    return [(row[1], row[2]) for row in connection.execute(f"PRAGMA table_info({table})")]


def tables_of(connection: sqlite3.Connection) -> tuple[str, ...]:
    present = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    return tuple(table for table in TABLES if table in present)


def _value(table: str, column: str, declared: str, value: object) -> object:
    """SQLite stores text in number columns without complaint, so each value is checked."""
    if value is None:
        return None
    if declared == "INTEGER":
        if type(value) is not int or abs(value) > _MAX_NUMBER:
            raise BackupFileError(f"{_DAMAGED}: '{column}' of {table} is not a usable number")
    elif not isinstance(value, str) or len(value) > _MAX_TEXT:
        raise BackupFileError(f"{_DAMAGED}: '{column}' of {table} is not a usable text")
    return value


def rows_of(connection: sqlite3.Connection) -> Rows:
    """Every row of every table we know, each value checked against its column."""
    found: Rows = {table: [] for table in TABLES}
    count = 0
    for table in tables_of(connection):
        wanted = columns(connection, table)
        names = ", ".join(name for name, _ in wanted)
        for row in connection.execute(f"SELECT {names} FROM {table} ORDER BY rowid"):
            count += 1
            if count > _MAX_ROWS:
                raise BackupFileError("The database in the file holds too much")
            found[table].append({name: _value(table, name, declared, value)
                                 for (name, declared), value in zip(wanted, row)})
    return found


def insert(connection: sqlite3.Connection, rows: Rows) -> None:
    """Put rows in, within the transaction of the caller. Column names come from our schema."""
    for table in tables_of(connection):
        names = [name for name, _ in columns(connection, table)]
        given = rows.get(table) or []
        if not given:
            continue
        used = [name for name in names if name in given[0]]
        connection.executemany(
            f"INSERT INTO {table} ({', '.join(used)}) VALUES ({', '.join('?' * len(used))})",
            [[row[name] for name in used] for row in given])


def profile_of_setting(key: str) -> tuple[str, int] | None:
    """The kind and the profile of a setting that belongs to one profile."""
    match = _PROFILE_KEY.fullmatch(key)
    return (match[1], int(match[2])) if match else None


def _usable_setting(key: str, value: str) -> bool:
    """Whether the app can read this without failing. A bad value must not stop a start."""
    if key == "window_geometry":
        try:
            return bool(base64.b64decode(value.encode("ascii"), validate=True))
        except (UnicodeError, binascii.Error):
            return False
    if key == "last_profile_id":
        return re.fullmatch(r"[0-9]{1,15}", value) is not None
    owner = profile_of_setting(key)
    if owner and owner[0] != "advice_statistics:":  # the others hold a JSON object
        try:
            return isinstance(json.loads(value), dict)
        except (ValueError, RecursionError):
            return False
    return True


def _check_imports(rows: Rows) -> None:
    """Imported accounts are read back into fixed lists of words, which the schema lacks."""
    stats = {stat.value for stat in Stat} | {None}
    readiness = {state.value for state in Readiness} | {None}
    if not (all(row["main_stat"] in stats for row in rows["imported_gear"])
            and all(row["stat"] in stats for row in rows["imported_substats"])
            and all(re.fullmatch(r"[0-9 ]*", row["gear"])
                    for row in rows["imported_saved_builds"])
            and all(row["before_readiness"] in readiness
                    and row["after_readiness"] in readiness - {None}
                    for row in rows["import_changes"])):
        raise BackupFileError(f"{_DAMAGED}: an imported account is not readable")


def _check_arena(rows: Rows) -> None:
    """Teams are lists inside one value, which the schema cannot check."""
    if not (all(read_team(row["defense"]) and read_team(row["team"])
                for row in rows["arena_battles"] + rows["arena_guide"])
            and all(read_team(row["team"], empty=True) for row in rows["arena_defenses"])
            and all(is_day(row["week"]) for row in rows["arena_weeks"])
            and all(is_day(row["entered"]) for row in rows["arena_guide"])):
        raise BackupFileError(f"{_DAMAGED}: an entry about the Arena is not readable")


def clean(rows: Rows) -> tuple[Rows, tuple[str, ...]]:
    """What the app's own code expects beyond the schema. Returns remarks for the player."""
    profiles = []
    for row in rows["profiles"]:
        name = row["name"].strip()
        if not name or len(name) > _MAX_NAME:
            raise BackupFileError(f"{_DAMAGED}: a profile has no usable name")
        if not 0 < row["id"] <= _MAX_NUMBER // 2:  # numbers of new profiles follow
            raise BackupFileError(f"{_DAMAGED}: a profile has an impossible number")
        profiles.append(row | {"name": name, "name_key": name.casefold()})
    if len({row["name_key"] for row in profiles}) != len(profiles):
        raise BackupFileError(f"{_DAMAGED}: two profiles have the same name")
    ids = {row["id"] for row in profiles}
    for row in (*rows["drafts"], *rows["imports"], *rows["arena_battles"], *rows["arena_guide"]):
        if not 0 < row["id"] <= _MAX_NUMBER // 2:
            raise BackupFileError(f"{_DAMAGED}: a draft, import or Arena entry has an "
                                  "impossible number")
    _check_imports(rows)
    _check_arena(rows)

    settings, unreadable = [], 0
    for row in rows["app_settings"]:
        key, value = row["key"], row["value"]
        if key is None or value is None or len(key) > 200:
            raise BackupFileError(f"{_DAMAGED}: a setting has no usable name or value")
        owner = profile_of_setting(key)
        if key == RESTORE_MARK or (owner and owner[1] not in ids):
            continue  # a leftover of a restore or of a deleted profile
        if not _usable_setting(key, value):
            unreadable += 1
            continue
        settings.append(row)
    remarks = (f"{unreadable} damaged setting(s) are left out.",) if unreadable else ()
    return rows | {"profiles": profiles, "app_settings": settings}, remarks


def read_database(path: Path, work: Path) -> tuple[Rows, int, tuple[str, ...]]:
    """The checked rows of a database file, in the current format, and the format it had.

    `path` is a private copy. `work` is an empty folder for the upgrade.
    """
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as source:
            source.execute("PRAGMA trusted_schema = OFF")
            source.execute("PRAGMA cell_size_check = ON")
            version = source.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise BackupFileError(
                    "The file was made by a newer version of the app. Update the app first.")
            if version < 1:
                raise BackupFileError("This is not a DRAFTIQᴱ⁷ database")
            with closing(_empty(":memory:", version)) as expected:
                if _schema(source) != _schema(expected):
                    raise BackupFileError("This is not a DRAFTIQᴱ⁷ database, or it was changed")
            if (source.execute("PRAGMA quick_check").fetchall() != [("ok",)]
                    or source.execute("PRAGMA foreign_key_check").fetchone() is not None):
                raise BackupFileError(_DAMAGED)
            old_rows = rows_of(source)

        current = version == SCHEMA_VERSION
        copy = ":memory:" if current else work / "upgraded.db"
        with closing(_empty(copy, version)) as target:
            with target:
                insert(target, old_rows)  # every rule of the schema is checked again here
        if current:
            rows = old_rows
        else:
            with closing(open_database(copy)) as upgraded:  # the upgrade happens on this copy
                rows = rows_of(upgraded)
    except sqlite3.IntegrityError as error:
        raise BackupFileError(f"{_DAMAGED}: it breaks a rule of the data ({error})") from error
    except (sqlite3.Error, BackupError, UnicodeError, OverflowError) as error:
        raise BackupFileError(f"{_DAMAGED}: {error}") from error
    rows, remarks = clean(rows)
    return rows, version, remarks
