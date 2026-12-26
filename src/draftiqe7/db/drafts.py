"""Storing the player's own drafts. Every query is scoped to one profile."""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

WON, LOST = "won", "lost"


@dataclass(frozen=True)
class StoredDraft:
    id: int
    started: str  # local date and time, for example 2026-12-23 20:15
    record: str  # the draft as JSON; see Draft.to_dict
    result: str | None  # WON, LOST or not recorded
    note: str
    feedback: str = ""  # about suggestions, as JSON; see coach/feedback.py


_COLUMNS = "id, started, record, result, note, feedback"


class DraftRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    def running(self, profile_id: int) -> StoredDraft | None:
        row = self._db.execute(
            f"SELECT {_COLUMNS} FROM drafts WHERE profile_id = ? AND ended = 0", (profile_id,)
        ).fetchone()
        return StoredDraft(*row) if row else None

    def keep(self, profile_id: int, record: str, result: str | None = None,
             note: str = "", feedback: str | None = None) -> None:
        """Store the draft in progress as it is now. Without feedback, what is there stays."""
        with self._db:
            changed = self._db.execute(
                "UPDATE drafts SET record = ?, result = ?, note = ?, "
                "feedback = COALESCE(?, feedback) WHERE profile_id = ? AND ended = 0",
                (record, result, note, feedback, profile_id))
            if changed.rowcount == 0:
                self._db.execute(
                    "INSERT INTO drafts (profile_id, started, record, result, note, feedback) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (profile_id, f"{datetime.now():%Y-%m-%d %H:%M}", record, result, note,
                     feedback or ""))

    def end(self, profile_id: int) -> None:
        """Move the draft in progress to the history."""
        with self._db:
            self._db.execute(
                "UPDATE drafts SET ended = 1 WHERE profile_id = ? AND ended = 0", (profile_id,))

    def reopen(self, profile_id: int, draft_id: int) -> bool:
        """Take an ended draft back to correct it. Not while another one is in progress."""
        with self._db:
            changed = self._db.execute(
                "UPDATE drafts SET ended = 0 WHERE profile_id = ? AND id = ? AND ended = 1 "
                "AND NOT EXISTS (SELECT 1 FROM drafts WHERE profile_id = ? AND ended = 0)",
                (profile_id, draft_id, profile_id))
        return changed.rowcount == 1

    def discard(self, profile_id: int) -> None:
        with self._db:
            self._db.execute(
                "DELETE FROM drafts WHERE profile_id = ? AND ended = 0", (profile_id,))

    def history(self, profile_id: int) -> list[StoredDraft]:
        """Ended drafts, newest first."""
        rows = self._db.execute(
            f"SELECT {_COLUMNS} FROM drafts WHERE profile_id = ? AND ended = 1 "
            "ORDER BY id DESC", (profile_id,))
        return [StoredDraft(*row) for row in rows]

    def rewrite(self, profile_id: int, draft_id: int, record: str) -> None:
        """What was said about an ended draft is part of its record. Its steps stay."""
        with self._db:
            self._db.execute("UPDATE drafts SET record = ? WHERE profile_id = ? AND id = ? "
                             "AND ended = 1", (record, profile_id, draft_id))

    def records(self) -> list[str]:
        """Of all profiles: to see which files beside the database still have a draft."""
        return [record for record, in self._db.execute("SELECT record FROM drafts")]

    def describe(self, profile_id: int, draft_id: int, result: str | None, note: str) -> None:
        with self._db:
            self._db.execute(
                "UPDATE drafts SET result = ?, note = ? WHERE profile_id = ? AND id = ?",
                (result, note, profile_id, draft_id))

    def delete(self, profile_id: int, draft_id: int) -> None:
        with self._db:
            self._db.execute(
                "DELETE FROM drafts WHERE profile_id = ? AND id = ? AND ended = 1",
                (profile_id, draft_id))

    def delete_history(self, profile_id: int) -> None:
        with self._db:
            self._db.execute(
                "DELETE FROM drafts WHERE profile_id = ? AND ended = 1", (profile_id,))

    def may_learn(self, profile_id: int) -> bool:
        """Whether the app may ever learn from these drafts. Off until switched on."""
        row = self._db.execute(
            "SELECT learn_from_drafts FROM profiles WHERE id = ?", (profile_id,)).fetchone()
        return bool(row and row[0])

    def set_may_learn(self, profile_id: int, allowed: bool) -> None:
        with self._db:
            self._db.execute("UPDATE profiles SET learn_from_drafts = ? WHERE id = ?",
                             (int(allowed), profile_id))
