"""Reading and writing player profiles. Every query is scoped to one profile."""

import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from draftiqe7.db import gear_state
from draftiqe7.roster import Playstyle, Readiness, RosterEntry


class ProfileError(ValueError):
    pass


class ProfileNotFoundError(ProfileError):
    pass


class DuplicateProfileError(ProfileError):
    pass


@dataclass(frozen=True)
class Profile:
    id: int
    name: str
    include_built: bool


def _clean_name(name: str) -> str:
    cleaned = name.strip()
    if not cleaned:
        raise ProfileError("Profile name cannot be empty")
    return cleaned


class ProfileRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    # Profiles

    def create(self, name: str) -> Profile:
        name = _clean_name(name)
        try:
            with self._db:
                cursor = self._db.execute(
                    "INSERT INTO profiles (name, name_key) VALUES (?, ?)",
                    (name, name.casefold()),
                )
        except sqlite3.IntegrityError as error:
            raise DuplicateProfileError(f"A profile named '{name}' already exists") from error
        return Profile(cursor.lastrowid, name, False)

    def get(self, profile_id: int) -> Profile:
        row = self._db.execute(
            "SELECT id, name, include_built FROM profiles WHERE id = ?", (profile_id,)
        ).fetchone()
        if row is None:
            raise ProfileNotFoundError(f"No profile with ID {profile_id}")
        return Profile(row[0], row[1], bool(row[2]))

    def list(self) -> list[Profile]:
        rows = self._db.execute(
            "SELECT id, name, include_built FROM profiles ORDER BY name_key"
        )
        return [Profile(row[0], row[1], bool(row[2])) for row in rows]

    def rename(self, profile_id: int, name: str) -> None:
        name = _clean_name(name)
        self.get(profile_id)
        try:
            with self._db:
                self._db.execute(
                    "UPDATE profiles SET name = ?, name_key = ? WHERE id = ?",
                    (name, name.casefold(), profile_id),
                )
        except sqlite3.IntegrityError as error:
            raise DuplicateProfileError(f"A profile named '{name}' already exists") from error

    def delete(self, profile_id: int) -> None:
        self.get(profile_id)
        with self._db:
            self._db.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))

    def set_include_built(self, profile_id: int, include: bool) -> None:
        self.get(profile_id)
        with self._db:
            self._db.execute(
                "UPDATE profiles SET include_built = ? WHERE id = ?", (int(include), profile_id)
            )

    # Roster

    def set_readiness(self, profile_id: int, hero_id: str, readiness: Readiness) -> None:
        """Mark a hero as owned with this readiness, keeping its other choices.

        This is the player's own hand: no import and no gear changes it afterwards.
        """
        self.get(profile_id)
        with self._db:
            gear_state.mark_by_hand(self._db, profile_id, hero_id)
            self._db.execute(
                "INSERT INTO profile_heroes (profile_id, hero_id, readiness) VALUES (?, ?, ?) "
                "ON CONFLICT (profile_id, hero_id) DO UPDATE SET readiness = excluded.readiness",
                (profile_id, hero_id, Readiness(readiness).value),
            )

    def set_unavailable(self, profile_id: int, hero_id: str, unavailable: bool) -> None:
        self._update_hero(profile_id, hero_id, "unavailable", int(unavailable))

    def set_speed(self, profile_id: int, hero_id: str, speed: int | None) -> None:
        if speed is not None and speed <= 0:
            raise ProfileError("Speed must be a positive number")
        self._update_hero(profile_id, hero_id, "speed", speed)

    def _update_hero(self, profile_id: int, hero_id: str, column: str, value: object) -> None:
        # column is only ever a constant from this class, never user input.
        with self._db:
            cursor = self._db.execute(
                f"UPDATE profile_heroes SET {column} = ? WHERE profile_id = ? AND hero_id = ?",
                (value, profile_id, hero_id),
            )
        if cursor.rowcount == 0:
            raise ProfileError("That profile does not own this hero")

    def remove_hero(self, profile_id: int, hero_id: str) -> None:
        with self._db:
            gear_state.mark_by_hand(self._db, profile_id, hero_id)
            self._db.execute(
                "DELETE FROM profile_heroes WHERE profile_id = ? AND hero_id = ?",
                (profile_id, hero_id),
            )

    def roster(self, profile_id: int) -> dict[str, RosterEntry]:
        self.get(profile_id)
        rows = self._db.execute(
            "SELECT hero_id, readiness, unavailable, speed FROM profile_heroes "
            "WHERE profile_id = ?",
            (profile_id,),
        )
        return {
            row[0]: RosterEntry(row[0], Readiness(row[1]), bool(row[2]), row[3]) for row in rows
        }

    # Playstyles

    def set_playstyles(self, profile_id: int, playstyles: Iterable[Playstyle]) -> None:
        chosen = {Playstyle(style) for style in playstyles}
        self.get(profile_id)
        with self._db:
            self._db.execute("DELETE FROM profile_playstyles WHERE profile_id = ?", (profile_id,))
            self._db.executemany(
                "INSERT INTO profile_playstyles (profile_id, playstyle) VALUES (?, ?)",
                [(profile_id, style.value) for style in chosen],
            )

    def playstyles(self, profile_id: int) -> frozenset[Playstyle]:
        self.get(profile_id)
        rows = self._db.execute(
            "SELECT playstyle FROM profile_playstyles WHERE profile_id = ?", (profile_id,)
        )
        return frozenset(Playstyle(row[0]) for row in rows)


class AppSettings:
    """Settings that belong to the installation, not to one profile."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def get(self, key: str) -> str | None:
        row = self._db.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return None if row is None else row[0]

    def set(self, key: str, value: str) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
