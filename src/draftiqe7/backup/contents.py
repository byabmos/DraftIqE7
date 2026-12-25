"""What a backup, or this PC, holds, in the numbers the player is shown."""

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from draftiqe7.backup.checking import Rows
from draftiqe7.backup.problems import BackupFileError
from draftiqe7.knowledge.reviews import Reviews


@dataclass(frozen=True)
class ProfileSummary:
    name: str
    heroes: int  # owned
    ready: int
    playstyles: int
    drafts: int  # ended, and the one in progress
    results: int
    notes: int
    gear: int  # imported pieces
    arena: int = 0  # own battles in the Arena


@dataclass(frozen=True)
class Contents:
    profiles: tuple[ProfileSummary, ...]
    decisions: int = 0  # the owner's reviews of counters and synergies
    review_notes: int = 0

    @property
    def lines(self) -> tuple[str, ...]:
        """One line for each profile, then the reviews."""
        found = [
            f"{p.name}: {many(p.heroes, 'hero', 'heroes')} ({p.ready} ready), "
            f"{many(p.playstyles, 'playstyle')}, {many(p.drafts, 'draft')} "
            f"({many(p.results, 'result')}, {many(p.notes, 'note')})"
            + (f", {many(p.gear, 'imported gear piece')}" if p.gear else "")
            + (f", {many(p.arena, 'Arena result')}" if p.arena else "")
            for p in self.profiles]
        found.append(f"Reviews of counters and synergies: {many(self.decisions, 'decision')}, "
                     f"{many(self.review_notes, 'note')}")
        return tuple(found)


def many(number: int, one: str, more: str | None = None) -> str:
    return f"{number} {one if number == 1 else more or one + 's'}"


def summarise(rows: Rows, decisions: int, review_notes: int) -> Contents:
    def of(table: str, profile: int) -> list[dict]:
        return [row for row in rows[table] if row["profile_id"] == profile]

    profiles = []
    for profile in sorted(rows["profiles"], key=lambda row: row["name_key"]):
        number = profile["id"]
        heroes, drafts = of("profile_heroes", number), of("drafts", number)
        imports = {row["id"] for row in of("imports", number)}
        latest = max(imports, default=None)
        profiles.append(ProfileSummary(
            profile["name"], len(heroes),
            sum(row["readiness"] == "ready" for row in heroes),
            len(of("profile_playstyles", number)), len(drafts),
            sum(row["result"] is not None for row in drafts),
            sum(bool(row["note"]) for row in drafts),
            sum(row["import_id"] == latest for row in rows["imported_gear"]),
            len(of("arena_battles", number))))
    return Contents(tuple(profiles), decisions, review_notes)


def present_reviews(directory: Path) -> Reviews:
    """The reviews as the app uses them. A file that is only in use for a moment is not lost."""
    reviews = Reviews(directory)
    if reviews.unreadable:
        raise BackupFileError(
            "The file with your reviews of counters and synergies could not be opened, perhaps "
            "because another program is using it. Try again in a moment.")
    return reviews


# The same numbers as `summarise`, counted by the database: this is shown with the settings.
_PRESENT = """
SELECT p.name,
  (SELECT COUNT(*) FROM profile_heroes h WHERE h.profile_id = p.id),
  (SELECT COUNT(*) FROM profile_heroes h WHERE h.profile_id = p.id AND h.readiness = 'ready'),
  (SELECT COUNT(*) FROM profile_playstyles s WHERE s.profile_id = p.id),
  (SELECT COUNT(*) FROM drafts d WHERE d.profile_id = p.id),
  (SELECT COUNT(d.result) FROM drafts d WHERE d.profile_id = p.id),
  (SELECT COUNT(*) FROM drafts d WHERE d.profile_id = p.id AND d.note <> ''),
  (SELECT COUNT(*) FROM imported_gear g
     WHERE g.import_id = (SELECT MAX(i.id) FROM imports i WHERE i.profile_id = p.id)),
  (SELECT COUNT(*) FROM arena_battles a WHERE a.profile_id = p.id)
FROM profiles p ORDER BY p.name_key
"""


def present_contents(connection: sqlite3.Connection, directory: Path) -> Contents:
    """What this PC holds now."""
    try:
        profiles = tuple(ProfileSummary(*row) for row in connection.execute(_PRESENT))
    except (sqlite3.Error, UnicodeError) as error:
        raise BackupFileError(f"Your data could not be read: {error}") from error
    reviews = present_reviews(directory)
    return Contents(profiles, len(reviews.decisions), len(reviews.notes))
