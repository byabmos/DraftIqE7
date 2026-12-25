"""Storing imported accounts, and undoing an import. Every query is scoped to one profile."""

import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime

from draftiqe7.account.changes import (
    Changes,
    SpeedChange,
    changed_gear,
    file_speeds,
    unread,
)
from draftiqe7.account.model import (
    Account,
    AccountHero,
    Choices,
    GearPiece,
    SavedBuild,
    Slot,
    Stat,
    Substat,
)
from draftiqe7.account.preview import Preview, after
from draftiqe7.account.readiness import Proposal, best
from draftiqe7.db import gear_state
from draftiqe7.roster import Readiness, RosterEntry

KEPT = 2  # the import in use, and the one before it, which an undo brings back


@dataclass(frozen=True)
class ImportResult:
    added: tuple[str, ...]  # hero IDs
    changed: tuple[str, ...]


@dataclass(frozen=True)
class StoredImport:
    """The latest import of a profile."""

    id: int
    imported: str  # local date and time
    account: Account
    hero_ids: Mapping[int, str] = field(default_factory=dict)  # by place, if recognised

    def worn_by(self, hero_id: str) -> tuple[tuple[GearPiece, ...], ...]:
        """The gear of a hero, once for each copy of the hero in the file."""
        return tuple(self.account.worn(place) for place, found in self.hero_ids.items()
                     if found == hero_id)


@dataclass(frozen=True)
class ImportSummary:
    """The latest import in numbers, which is much quicker to read than all of it."""

    imported: str
    format: str
    heroes: int
    recognised: int
    gear: int
    worn: int
    saved_builds: int


@dataclass(frozen=True)
class UndoPlan:
    imported: str
    heroes: tuple[str, ...]  # whose roster entry the import had changed
    changed_since: tuple[str, ...]  # of these, the ones the player has edited afterwards


def _entry(hero_id: str, readiness: str | None, unavailable: int | None,
           speed: int | None) -> RosterEntry | None:
    if readiness is None:
        return None
    return RosterEntry(hero_id, Readiness(readiness), bool(unavailable), speed)


class ImportRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    @contextmanager
    def _writing(self) -> Iterator[None]:
        """All of it or nothing. The lock comes first, so what is read here stays true."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def _roster(self, profile_id: int) -> dict[str, RosterEntry]:
        rows = self._db.execute(
            "SELECT hero_id, readiness, unavailable, speed FROM profile_heroes "
            "WHERE profile_id = ?", (profile_id,))
        return {row[0]: _entry(*row) for row in rows}

    def _write_entry(self, profile_id: int, hero_id: str, entry: RosterEntry | None) -> None:
        if entry is None:
            self._db.execute("DELETE FROM profile_heroes WHERE profile_id = ? AND hero_id = ?",
                             (profile_id, hero_id))
            return
        self._db.execute(
            "INSERT INTO profile_heroes (profile_id, hero_id, readiness, unavailable, speed) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (profile_id, hero_id) DO UPDATE SET "
            "readiness = excluded.readiness, unavailable = excluded.unavailable, "
            "speed = excluded.speed",
            (profile_id, hero_id, entry.readiness.value, int(entry.unavailable), entry.speed))

    # Importing

    def apply(self, profile_id: int, preview: Preview, choices: Choices) -> ImportResult:
        """Store the account and change the roster exactly as far as the choices allow.

        The roster is read again here, so a choice made after the preview counts too.
        """
        added, changed = [], []
        with self._writing():
            # Read before an old import goes: it may be the only note of what the app set.
            state = gear_state.read(self._db, profile_id)
            previous = gear_state.raw(self._db, profile_id)
            set_by_app = gear_state.set_by_app(self._db, profile_id)
            by_hand = set(state.get("hand", ()))
            last = self.latest(profile_id)  # what the new file is compared with
            speeds_before = self.speeds(profile_id)
            imported = f"{datetime.now():%Y-%m-%d %H:%M}"
            readiness = []
            self._db.execute(
                "DELETE FROM imports WHERE profile_id = ? AND id NOT IN (SELECT id FROM imports "
                "WHERE profile_id = ? ORDER BY id DESC LIMIT ?)",
                (profile_id, profile_id, KEPT - 1))
            import_id = self._db.execute(
                "INSERT INTO imports (profile_id, format, imported) VALUES (?, ?, ?)",
                (profile_id, preview.account.format, imported),
            ).lastrowid
            self._store(import_id, preview.account, preview.hero_ids())
            roster = self._roster(profile_id)
            for line in preview.lines:
                old = roster.get(line.hero_id)
                new = after(old, line.hero_id, line.speed, choices, line.proposal.readiness,
                            speeds_before.get(line.hero_id))
                if new is None or new == old:
                    continue
                self._write_entry(profile_id, line.hero_id, new)
                before = (None, None, None) if old is None else (
                    old.readiness.value, int(old.unavailable), old.speed)
                self._db.execute(
                    "INSERT INTO import_changes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (import_id, line.hero_id, *before, new.readiness.value,
                     int(new.unavailable), new.speed))
                (added if old is None else changed).append(line.hero_id)
                if old is not None and old.readiness is not new.readiness:
                    readiness.append((line.hero_id, old.readiness.value, new.readiness.value))
                if old is None or old.readiness is not new.readiness:
                    if line.hero_id in choices.chosen:  # picked for this hero by the player
                        by_hand.add(line.hero_id)
                        set_by_app.pop(line.hero_id, None)
                    else:
                        by_hand.discard(line.hero_id)
                        set_by_app[line.hero_id] = new.readiness.value
            # Its gear has been used: nothing is left to offer, and an older repair is over.
            found = self._compare(last, preview, self._roster(profile_id), tuple(added),
                                  tuple(readiness))
            gear_state.write(self._db, profile_id, {
                "summary": found.to_dict() | {"at": imported},
                "app": set_by_app, "hand": sorted(by_hand), "asked": True,
                "previous": gear_state.without_previous(previous),
                "written_hand": sorted(by_hand),
            })
        return ImportResult(tuple(added), tuple(changed))

    def _compare(self, last: StoredImport | None, preview: Preview,
                 roster: Mapping[str, RosterEntry], added: tuple[str, ...],
                 readiness: tuple[tuple[str, str, str], ...]) -> Changes:
        """This file beside the one before it, for the summary kept with the import."""
        account, hero_ids = preview.account, preview.hero_ids()
        could_not = unread(account, preview.unmatched, preview.ambiguous)
        if last is None:
            return Changes(None, added, readiness=readiness, unread=could_not)
        now, before = set(hero_ids.values()), set(last.hero_ids.values())
        gear = changed_gear(last.account, last.hero_ids, account, hero_ids) - set(added)
        old, new = file_speeds(last.account, last.hero_ids), file_speeds(account, hero_ids)
        speeds = []
        for hero_id in new:
            if hero_id in old and hero_id not in added and old[hero_id] != new[hero_id]:
                entry = roster.get(hero_id)
                kept = entry.speed if entry and entry.speed != new[hero_id] else None
                speeds.append(SpeedChange(hero_id, old[hero_id], new[hero_id], kept))
        order = list(hero_ids.values())
        return Changes(last.imported, added, tuple(sorted(gear, key=order.index)),
                       tuple(speeds), readiness, tuple(sorted(before - now)), could_not)

    def changes(self, profile_id: int) -> Changes | None:
        """The summary of the import in use. None if it was made before summaries were."""
        latest = self._latest(profile_id)
        stored = gear_state.read(self._db, profile_id).get("summary")
        if latest is None or not stored or stored.get("at") != latest[1]:
            return None
        try:
            return Changes.from_dict(stored)
        except (KeyError, TypeError, ValueError):
            return None

    def _store(self, import_id: int, account: Account, hero_ids: Mapping[int, str]) -> None:
        self._db.executemany(
            "INSERT INTO imported_heroes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(import_id, hero.place, hero.name, hero_ids.get(hero.place), hero.stars, hero.speed,
              hero.artifact, hero.artifact_level, hero.imprint, hero.equipment_value)
             for hero in account.heroes])
        self._db.executemany(
            "INSERT INTO imported_gear VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(import_id, piece.place, piece.slot.value, piece.gear_set, piece.rarity, piece.level,
              piece.enhance, piece.main_stat, piece.main_value, piece.locked, piece.worn_by)
             for piece in account.gear])
        self._db.executemany(
            "INSERT INTO imported_substats VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(import_id, piece.place, place, substat.stat, substat.value, substat.rolls,
              substat.modified)
             for piece in account.gear for place, substat in enumerate(piece.substats, 1)])
        self._db.executemany(
            "INSERT INTO imported_saved_builds VALUES (?, ?, ?, ?, ?, ?)",
            [(import_id, hero.place, place, build.name, build.planned_changes,
              " ".join(map(str, build.gear)))
             for hero in account.heroes for place, build in enumerate(hero.saved_builds, 1)])

    # Reading

    def latest(self, profile_id: int) -> StoredImport | None:
        """The import in use. What the reader remarked about the file is not kept."""
        row = self._latest(profile_id)
        if row is None:
            return None
        import_id, imported, file_format = row
        builds: dict[int, list[SavedBuild]] = {}
        for hero, name, planned, gear in self._db.execute(
                "SELECT hero, name, planned_changes, gear FROM imported_saved_builds "
                "WHERE import_id = ? ORDER BY hero, place", (import_id,)):
            builds.setdefault(hero, []).append(
                SavedBuild(name, tuple(map(int, gear.split())), bool(planned)))
        heroes, hero_ids = [], {}
        for place, name, hero_id, *facts in self._db.execute(
                "SELECT place, name, hero_id, stars, speed, artifact, artifact_level, imprint, "
                "equipment_value FROM imported_heroes WHERE import_id = ? ORDER BY place",
                (import_id,)):
            heroes.append(AccountHero(place, name, *facts, tuple(builds.get(place, ()))))
            if hero_id is not None:
                hero_ids[place] = hero_id
        substats: dict[int, list[Substat]] = {}
        for gear, stat, value, rolls, modified in self._db.execute(
                "SELECT gear, stat, value, rolls, modified FROM imported_substats "
                "WHERE import_id = ? ORDER BY gear, place", (import_id,)):
            substats.setdefault(gear, []).append(
                Substat(stat and Stat(stat), value, rolls, bool(modified)))
        pieces = tuple(
            GearPiece(place, Slot(slot), gear_set, rarity, level, enhance, main and Stat(main),
                      value, tuple(substats.get(place, ())),
                      None if locked is None else bool(locked), wearer)
            for place, slot, gear_set, rarity, level, enhance, main, value, locked, wearer
            in self._db.execute(
                "SELECT place, slot, gear_set, rarity, level, enhance, main_stat, main_value, "
                "locked, worn_by FROM imported_gear WHERE import_id = ? ORDER BY place",
                (import_id,)))
        return StoredImport(import_id, imported, Account(file_format, tuple(heroes), pieces),
                            hero_ids)

    def hero_gear(self, profile_id: int, hero_id: str
                  ) -> tuple[tuple[AccountHero, tuple[GearPiece, ...]], ...]:
        """One hero of the import in use with what it wears, once for each copy in the file.

        Much quicker than reading the whole account: it is asked whenever a hero is opened.
        """
        latest = self._latest(profile_id)
        if latest is None:
            return ()
        found = []
        for place, name, *facts in self._db.execute(
                "SELECT place, name, stars, speed, artifact, artifact_level, imprint, "
                "equipment_value FROM imported_heroes WHERE import_id = ? AND hero_id = ? "
                "ORDER BY place", (latest[0], hero_id)).fetchall():
            substats: dict[int, list[Substat]] = {}
            for gear, stat, value, rolls, modified in self._db.execute(
                    "SELECT s.gear, s.stat, s.value, s.rolls, s.modified "
                    "FROM imported_substats s JOIN imported_gear g "
                    "ON g.import_id = s.import_id AND g.place = s.gear "
                    "WHERE g.import_id = ? AND g.worn_by = ? ORDER BY s.gear, s.place",
                    (latest[0], place)):
                substats.setdefault(gear, []).append(
                    Substat(stat and Stat(stat), value, rolls, bool(modified)))
            pieces = tuple(
                GearPiece(piece, Slot(slot), gear_set, rarity, level, enhance,
                          main and Stat(main), value, tuple(substats.get(piece, ())),
                          None if locked is None else bool(locked), place)
                for piece, slot, gear_set, rarity, level, enhance, main, value, locked
                in self._db.execute(
                    "SELECT place, slot, gear_set, rarity, level, enhance, main_stat, "
                    "main_value, locked FROM imported_gear WHERE import_id = ? AND worn_by = ? "
                    "ORDER BY place", (latest[0], place)))
            found.append((AccountHero(place, name, *facts), pieces))
        return tuple(found)

    def proposals(self, profile_id: int) -> dict[str, Proposal]:
        """What the gear of the import in use says, for each hero recognised in it.

        Only what readiness depends on is read: the roster asks after every change.
        """
        latest = self._latest(profile_id)
        if latest is None:
            return {}
        worn: dict[int, list[GearPiece]] = {}
        for place, slot, enhance, wearer in self._db.execute(
                "SELECT place, slot, enhance, worn_by FROM imported_gear "
                "WHERE import_id = ? AND worn_by IS NOT NULL", (latest[0],)):
            worn.setdefault(wearer, []).append(
                GearPiece(place, Slot(slot), None, None, None, enhance, None, None))
        places: dict[str, list[int]] = {}
        for place, hero_id in self._db.execute(
                "SELECT place, hero_id FROM imported_heroes WHERE import_id = ? "
                "AND hero_id IS NOT NULL", (latest[0],)):
            places.setdefault(hero_id, []).append(place)
        return {hero_id: best(worn.get(place, ()) for place in found)
                for hero_id, found in places.items()}

    def by_hand(self, profile_id: int, roster: Mapping[str, RosterEntry]) -> set[str]:
        """Owned heroes whose readiness the player set: no gear changes it by itself."""
        return gear_state.by_hand(self._db, profile_id, {
            hero_id: entry.readiness.value for hero_id, entry in roster.items()})

    def speeds(self, profile_id: int) -> dict[str, int]:
        """The speed the import in use gives a hero, unless two copies disagree."""
        latest = self._latest(profile_id)
        if latest is None:
            return {}
        found: dict[str, set[int | None]] = {}
        for hero_id, speed in self._db.execute(
                "SELECT hero_id, speed FROM imported_heroes WHERE import_id = ? "
                "AND hero_id IS NOT NULL", (latest[0],)):
            found.setdefault(hero_id, set()).add(speed)
        return {hero_id: next(iter(values)) for hero_id, values in found.items()
                if len(values) == 1 and None not in values}

    def _latest(self, profile_id: int) -> tuple[int, str, str] | None:
        return self._db.execute(
            "SELECT id, imported, format FROM imports WHERE profile_id = ? "
            "ORDER BY id DESC LIMIT 1", (profile_id,)).fetchone()

    def summary(self, profile_id: int) -> ImportSummary | None:
        latest = self._latest(profile_id)
        if latest is None:
            return None
        import_id, imported, file_format = latest
        counts = self._db.execute(
            "SELECT (SELECT COUNT(*) FROM imported_heroes WHERE import_id = :id), "
            "(SELECT COUNT(hero_id) FROM imported_heroes WHERE import_id = :id), "
            "(SELECT COUNT(*) FROM imported_gear WHERE import_id = :id), "
            "(SELECT COUNT(worn_by) FROM imported_gear WHERE import_id = :id), "
            "(SELECT COUNT(*) FROM imported_saved_builds WHERE import_id = :id)",
            {"id": import_id}).fetchone()
        return ImportSummary(imported, file_format, *counts)

    # Undoing

    def _changes(self, import_id: int) -> list[tuple[str, RosterEntry | None, RosterEntry]]:
        rows = self._db.execute(
            "SELECT * FROM import_changes WHERE import_id = ? ORDER BY hero_id", (import_id,))
        return [(row[1], _entry(row[1], *row[2:5]), _entry(row[1], *row[5:8])) for row in rows]

    def undo_plan(self, profile_id: int) -> UndoPlan | None:
        """What undoing the last import would touch, or None if there is no import."""
        latest = self._latest(profile_id)
        if latest is None:
            return None
        roster, changes = self._roster(profile_id), self._changes(latest[0])
        return UndoPlan(latest[1], tuple(hero_id for hero_id, _, _ in changes),
                        tuple(hero_id for hero_id, _, new in changes
                              if roster.get(hero_id) != new))

    def undo(self, profile_id: int, *, keep_later_changes: bool = True) -> tuple[str, ...]:
        """Take the last import back. The gear of the import before it is in use again.

        Heroes the player edited after the import stay as they are, unless that is given up
        too. Returns the IDs of the heroes that were put back.
        """
        with self._writing():
            latest = self._latest(profile_id)
            if latest is None:
                return ()
            roster, restored = self._roster(profile_id), []
            for hero_id, old, new in self._changes(latest[0]):
                if keep_later_changes and roster.get(hero_id) != new:
                    continue
                self._write_entry(profile_id, hero_id, old)
                restored.append(hero_id)
            gear_state.go_back(self._db, profile_id, restored)
            self._db.execute("DELETE FROM imports WHERE id = ? AND profile_id = ?",
                             (latest[0], profile_id))
        return tuple(restored)
