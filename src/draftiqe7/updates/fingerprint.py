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
# Where the app itself keeps how far a guide or the news were shown. The tour goes on in the very
# moment the first heroes arrive, and that looked like an update touching the player's settings
# (first start of a tester on Windows, 2026-12-26). Only these; every choice of the player counts.
OWN_NOTES = frozenset((
    "tour", "tour_step", "tour_without_heroes", "news_seen", "tester_guide_shown", "first_steps",
    "startup_guide_mentioned", "news_app", "news_app_seen"))


def fingerprint(connection: sqlite3.Connection) -> dict[str, str]:
    """A checksum for each kind of data. Tables added later are covered too."""
    tables = [name for (name,) in connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    found = {}
    for table in tables:
        # The name comes from the database itself and is quoted, not typed by anyone.
        quoted = table.replace('"', '""')
        rows = connection.execute(f'SELECT * FROM "{quoted}"')
        if table == "app_settings":
            rows = (row for row in rows if row[0] not in OWN_NOTES)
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
