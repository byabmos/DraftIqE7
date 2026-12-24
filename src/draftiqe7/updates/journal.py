"""The update log: what was checked, what came of it, and that the player's data is untouched."""

from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

from draftiqe7.updates.files import FOLDER, JsonFile

KEPT = 300  # entries
NAMES = 60  # heroes named per entry; the number is always complete

INSTALLED, UNCHANGED, FAILED, STOPPED = "installed", "unchanged", "failed", "stopped"
WENT_BACK, TESTED, NOTED = "went back", "tested", "noted"
BY_APP, BY_HAND = "app", "hand"


@dataclass(frozen=True)
class Entry:
    when: str  # local time with its offset from UTC
    channel: str
    result: str
    by: str
    version: str = ""
    text: str = ""  # one plain sentence
    details: tuple[str, ...] = ()
    before: str = ""  # fingerprint of profiles, readiness, playstyles and settings
    after: str = ""


def shortened(names: tuple[str, ...]) -> tuple[str, ...]:
    if len(names) <= NAMES:
        return names
    return (*names[:NAMES], f"and {len(names) - NAMES} more")


def _entry(raw: object) -> Entry | None:
    if not isinstance(raw, dict):
        return None
    known = {field.name for field in fields(Entry)}
    details = raw.get("details", [])
    texts = {name: value for name, value in raw.items() if name in known and name != "details"}
    if not all(isinstance(value, str) for value in texts.values()) or not isinstance(
            details, list) or not all(isinstance(line, str) for line in details):
        return None
    try:
        datetime.fromisoformat(texts["when"])
        return Entry(**texts, details=tuple(details))
    except (KeyError, TypeError, ValueError):
        return None


class Journal:
    def __init__(self, directory: Path) -> None:
        self._file = JsonFile(directory / FOLDER / "log.json", "The update log")
        raw = self._file.load().get("entries", [])
        read = [_entry(item) for item in raw] if isinstance(raw, list) else [None]
        if None in read:
            self._file.set_aside()
        self.entries: list[Entry] = [entry for entry in read if entry]  # the newest last

    @property
    def problem(self) -> str | None:
        return self._file.problem

    def add(self, entry: Entry) -> None:
        self.entries = [*self.entries, entry][-KEPT:]
        self._file.save({"entries": [asdict(item) for item in self.entries]})
