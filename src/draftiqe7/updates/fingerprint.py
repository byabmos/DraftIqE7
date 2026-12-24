"""Proof that an update left the player's own data alone.

Reads the whole user database through the screen's own connection, on its thread. It only
reads, and only checksums leave this module.
"""

import hashlib
import sqlite3

AREAS = {
    "profiles": "profiles", "profile_heroes": "readiness", "profile_playstyles": "playstyles",
    "app_settings": "settings", "drafts": "drafts",
}


def fingerprint(connection: sqlite3.Connection) -> dict[str, str]:
    """A checksum for each kind of data. Tables added later are covered too."""
    tables = [name for (name,) in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    found = {}
    for table in tables:
        # The name comes from the database itself and is quoted, not typed by anyone.
        quoted = table.replace('"', '""')
        rows = connection.execute(f'SELECT * FROM "{quoted}"')
        checksum = hashlib.sha256()
        for row in sorted(map(repr, rows)):
            checksum.update(row.encode("utf-8") + b"\n")
        found[AREAS.get(table, table)] = checksum.hexdigest()
    return found


def short(areas: dict[str, str]) -> str:
    """One value for all of it, for the log."""
    return hashlib.sha256(repr(sorted(areas.items())).encode()).hexdigest()[:16]


def differences(before: dict[str, str], after: dict[str, str]) -> list[str]:
    return sorted(area for area in before.keys() | after.keys()
                  if before.get(area) != after.get(area))
