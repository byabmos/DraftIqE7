"""Setting a roster from gear that is stored already: once, undoable.

For accounts imported with 0.9, where the gear is in the database but no speed reached the
roster and every hero was given the same readiness. What the player set by hand stays,
unless the player asks for it by name.
"""

import sqlite3
from collections.abc import Collection
from dataclasses import dataclass

from draftiqe7.account.readiness import Proposal
from draftiqe7.db import gear_state
from draftiqe7.db.builds import ImportRepository
from draftiqe7.roster import Readiness


@dataclass(frozen=True)
class Plan:
    """What a repair would do."""

    readiness: dict[str, Proposal]  # heroes whose readiness follows their gear
    speeds: dict[str, int]  # empty speeds that are filled
    by_hand: dict[str, Proposal]  # set by the player, the gear says otherwise: they stay

    def __bool__(self) -> bool:
        return bool(self.readiness or self.speeds or self.by_hand)


class Repair:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection
        self._imports = ImportRepository(connection)

    def _roster(self, profile_id: int) -> dict[str, tuple[str, int | None]]:
        return {row[0]: (row[1], row[2]) for row in self._db.execute(
            "SELECT hero_id, readiness, speed FROM profile_heroes WHERE profile_id = ?",
            (profile_id,))}

    def plan(self, profile_id: int) -> Plan:
        roster = self._roster(profile_id)
        app = gear_state.set_by_app(self._db, profile_id)
        readiness, by_hand = {}, {}
        for hero_id, proposal in self._imports.proposals(profile_id).items():
            mine = roster.get(hero_id)
            if mine is None or mine[0] == proposal.readiness.value:
                continue
            (readiness if app.get(hero_id) == mine[0] else by_hand)[hero_id] = proposal
        speeds = {hero_id: speed for hero_id, speed in self._imports.speeds(profile_id).items()
                  if hero_id in roster and roster[hero_id][1] is None}
        return Plan(readiness, speeds, by_hand)

    # The offer

    def offer(self, profile_id: int) -> Plan | None:
        """What to offer, or None: already answered, or there is nothing to repair."""
        if gear_state.read(self._db, profile_id).get("asked"):
            return None
        return self.plan(profile_id) or None

    def decline(self, profile_id: int) -> None:
        with self._db:
            gear_state.write(self._db, profile_id,
                             gear_state.read(self._db, profile_id) | {"asked": True})

    # Doing and undoing

    def apply(self, profile_id: int, also: Collection[str] = ()) -> Plan:
        """Do what the plan says, and for `also` change what was set by hand too.

        The caller makes a safety copy first. All of it happens or nothing.
        """
        self._db.execute("BEGIN IMMEDIATE")
        try:
            plan = self.plan(profile_id)
            wanted = plan.readiness | {hero_id: proposal for hero_id, proposal
                                       in plan.by_hand.items() if hero_id in also}
            state = gear_state.read(self._db, profile_id)
            app = gear_state.set_by_app(self._db, profile_id)
            imports = self._import_ids(profile_id)
            roster, heroes, records = self._roster(profile_id), {}, []
            for hero_id in wanted.keys() | plan.speeds.keys():
                old = roster[hero_id]
                new = (wanted[hero_id].readiness.value if hero_id in wanted else old[0],
                       plan.speeds.get(hero_id, old[1]))
                self._write(profile_id, hero_id, new)
                heroes[hero_id] = [*old, *new]
                if hero_id in wanted:
                    app[hero_id] = new[0]
                # The import's own record follows, so that undoing that import still works
                # and does not take the repair for an edit of the player's.
                for age, import_id in enumerate(imports):
                    record = self._record(import_id, hero_id)
                    if record is None:
                        continue
                    if record == old:
                        self._set_record(import_id, hero_id, new)
                        records.append([age, hero_id, *record])
                    break
            before = {name: state[name] for name in ("app", "hand") if name in state}
            gear_state.write(self._db, profile_id, state | {
                "app": app,
                "hand": sorted(set(state.get("hand", ())) - wanted.keys()),
                "asked": True,
                "repair": {"heroes": heroes, "records": records, "before": before},
            })
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise
        return Plan(wanted, plan.speeds,
                    {k: v for k, v in plan.by_hand.items() if k not in wanted})

    def undoable(self, profile_id: int) -> int:
        """How many heroes the repair changed, while it can still be taken back."""
        return len(gear_state.read(self._db, profile_id).get("repair", {}).get("heroes", ()))

    def undo(self, profile_id: int) -> int:
        """Take the repair back. What the player has edited since stays as edited."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            state = gear_state.read(self._db, profile_id)
            repair = state.pop("repair", None)
            if repair is None:
                self._db.rollback()
                return 0
            roster, back = self._roster(profile_id), 0
            touched = set(state.get("hand", ()))  # by the player, before or since
            for hero_id, (old_level, old_speed, level, speed) in repair["heroes"].items():
                now = roster.get(hero_id)
                if now is None:
                    continue
                restored = (old_level if now[0] == level else now[0],
                            old_speed if now[1] == speed else now[1])
                if restored != now:
                    self._write(profile_id, hero_id, restored)
                    back += 1
            imports = self._import_ids(profile_id)
            for age, hero_id, level, speed in repair["records"]:
                if age < len(imports):
                    self._set_record(imports[age], hero_id, (level, speed))
            before = repair.get("before", {})
            hand = touched | set(before.get("hand", ()))
            gear_state.write(self._db, profile_id, state | {
                "app": before.get("app", {}), "hand": sorted(hand), "asked": True})
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise
        return back

    def _write(self, profile_id: int, hero_id: str, value: tuple[str, int | None]) -> None:
        self._db.execute(
            "UPDATE profile_heroes SET readiness = ?, speed = ? WHERE profile_id = ? "
            "AND hero_id = ?", (Readiness(value[0]).value, value[1], profile_id, hero_id))

    def _import_ids(self, profile_id: int) -> list[int]:
        """Newest first. A restored backup numbers them anew, so their order is noted."""
        return [row[0] for row in self._db.execute(
            "SELECT id FROM imports WHERE profile_id = ? ORDER BY id DESC", (profile_id,))]

    def _record(self, import_id: int, hero_id: str) -> tuple[str, int | None] | None:
        row = self._db.execute(
            "SELECT after_readiness, after_speed FROM import_changes WHERE import_id = ? "
            "AND hero_id = ?", (import_id, hero_id)).fetchone()
        return None if row is None else (row[0], row[1])

    def _set_record(self, import_id: int, hero_id: str,
                    value: tuple[str, int | None]) -> None:
        self._db.execute(
            "UPDATE import_changes SET after_readiness = ?, after_speed = ? "
            "WHERE import_id = ? AND hero_id = ?", (*value, import_id, hero_id))
