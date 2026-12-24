"""The decisions the owner makes in the app, kept in the user data folder.

They never go into the database or into the knowledge file. Every decision is bound to the
exact content it was made about, so it survives an update that leaves the entry alone and
no longer counts once the entry has changed.
"""

import json
import os
import time
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from draftiqe7.knowledge.entries import (
    MAX_TEXT,
    Basis,
    KnowledgeError,
    UnreadableError,
    _basis,
    _choice,
    _day,
    _fields,
    _items,
    _SHA256,
    _text,
    read_json,
)

REVIEWS_FILE = Path("knowledge") / "reviews.json"  # inside the user data folder
SCHEMA_VERSION = 1
_MOST = 100_000
_TRIES, _PAUSE = 4, 0.1  # a virus scanner or a backup lets go of a file after a moment


class Verdict(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"
    LATER = "later"  # decides nothing; the entry only moves to the end of the queue


@dataclass(frozen=True)
class Decision:
    entry: str  # entry ID
    digest: str  # of the content that was judged
    verdict: Verdict
    day: date
    seen_in_game: bool = False  # the owner saw it work, which makes the entry verified
    note: str = ""
    texts: tuple[Basis, ...] = ()  # the skill and effect texts that were on the screen
    withdrawn: bool = False  # the file called the entry withdrawn, and the owner knew it

    def to_dict(self) -> dict:
        return {
            "entry": self.entry, "digest": self.digest, "verdict": self.verdict.value,
            "day": self.day.isoformat(), "seen_in_game": self.seen_in_game, "note": self.note,
            "texts": [text.to_dict() for text in self.texts], "withdrawn": self.withdrawn,
        }

    @classmethod
    def from_dict(cls, raw: object) -> "Decision":
        item = _fields(raw, "A decision", (
            "entry", "digest", "verdict", "day", "seen_in_game", "note", "texts"), ("withdrawn",))
        if not isinstance(item["digest"], str) or not _SHA256.fullmatch(item["digest"]):
            raise KnowledgeError("A decision does not say what was judged")
        if not all(type(value) is bool
                   for value in (item["seen_in_game"], item.get("withdrawn", False))):
            raise KnowledgeError("A decision is damaged")
        return cls(
            _text(item["entry"], "The entry of a decision", 200), item["digest"],
            _choice(Verdict, item["verdict"], "A decision"),
            _day(item["day"], "The day of a decision"), item["seen_in_game"],
            _note(item["note"]), tuple(map(_basis, _items(item["texts"], "The texts read"))),
            item.get("withdrawn", False))


def _note(value: object) -> str:
    return "" if value == "" else _text(value, "A note")


def parse_reviews(raw: object) -> tuple[list[Decision], dict[str, str]]:
    data = _fields(raw, "The review file", ("schema_version", "decisions", "notes"))
    if type(data["schema_version"]) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise KnowledgeError("The review file has an unsupported format")
    if not isinstance(data["notes"], dict):
        raise KnowledgeError("The notes of the review file are damaged")
    return ([Decision.from_dict(item)
             for item in _items(data["decisions"], "'decisions'", _MOST)],
            {entry: _note(note) for entry, note in data["notes"].items()})


def write_json(path: Path, content: object) -> None:
    """Replace a file completely or not at all, even if the power fails."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(content, file, ensure_ascii=False, indent=1)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def _read(path: Path) -> tuple[list[Decision], dict[str, str]] | None:
    """What a review file holds, or None if there is none. A file in use is tried again."""
    for left in reversed(range(_TRIES)):
        try:
            return parse_reviews(read_json(path, "The review file"))
        except UnreadableError as error:
            if isinstance(error.__cause__, FileNotFoundError):
                return None
            if not left:
                raise
            time.sleep(_PAUSE)
    return None


class Reviews:
    """Every decision in the order it was made. Without a folder they last until closing.

    A file that cannot be opened is not a damaged one: it may hold the newest decisions, so
    nothing is saved until it has been read. A damaged file is moved aside, never replaced.
    """

    def __init__(self, directory: Path | None = None) -> None:
        self._path = directory / REVIEWS_FILE if directory else None
        self.decisions: list[Decision] = []
        self.notes: dict[str, str] = {}
        self.problem: str | None = None  # why the newest file could not be used
        self.unreadable = False  # and whether it may still be sound
        self._damaged: list[Path] = []
        if self._path is not None:
            self._load()

    def _load(self) -> None:
        self.decisions, self.notes, self.problem = [], {}, None
        self.unreadable, self._damaged = False, []
        for path in (self._path, self._previous()):
            try:
                found = _read(path)
            except UnreadableError:
                self.unreadable = True
                self.problem = (
                    "The file with your newest decisions could not be opened, perhaps because "
                    "another program is using it. Until it can be, older decisions are shown and "
                    "nothing is saved, because the newest ones could be lost")
                continue
            except KnowledgeError as error:
                self._damaged.append(path)
                self.problem = self.problem or (
                    f"{error}. It is kept beside a new one. Decisions made since the copy before "
                    "it may be missing")
                continue
            if found is not None:
                self.decisions, self.notes = found
                return

    def _ensure_readable(self) -> None:
        """Before any change: read what could not be read at the start, or refuse."""
        if self.unreadable:
            self._load()
            if self.unreadable:
                raise KnowledgeError(self.problem)

    def _previous(self) -> Path:
        return self._path.with_name("reviews.previous.json")

    def _save(self, decisions: list[Decision], notes: dict[str, str]) -> None:
        """Take over a new state only once it is stored."""
        if self._path is not None:
            try:
                while self._damaged:
                    os.replace(self._damaged[0], self._spare())
                    self._damaged.pop(0)
                if self._path.exists():
                    os.replace(self._path, self._previous())
                write_json(self._path, _content(decisions, notes))
            except (OSError, ValueError) as error:
                raise KnowledgeError(f"Your decision could not be saved: {error}") from error
        self.decisions, self.notes, self.problem = decisions, notes, None

    def _spare(self) -> Path:
        """A free name for a file that could not be read. It may still be worth repairing."""
        number = 1
        while (path := self._path.with_name(f"reviews.damaged-{number}.json")).exists():
            number += 1
        return path

    def record(self, decision: Decision) -> None:
        self._ensure_readable()
        self._save([*self.decisions, decision], self.notes)

    def set_note(self, entry_id: str, note: str) -> None:
        # Pasted text may hold characters that the file format refuses.
        self._ensure_readable()
        note = "".join(char if char == "\n" or char.isprintable() else " "
                       for char in note).strip()[:MAX_TEXT]
        notes = {key: text for key, text in self.notes.items() if key != entry_id}
        if note:
            notes[entry_id] = _note(note)
        if notes != self.notes:
            self._save(self.decisions, notes)

    def undo(self) -> Decision | None:
        """Take back the newest decision, for a key pressed by mistake."""
        self._ensure_readable()
        if not self.decisions:
            return None
        last = self.decisions[-1]
        self._save(self.decisions[:-1], self.notes)
        return last

    def export(self, path: Path) -> int:
        """Write all decisions and notes to a file of the owner's choice."""
        self._ensure_readable()
        try:
            write_json(path, _content(self.decisions, self.notes))
        except (OSError, ValueError) as error:
            raise KnowledgeError(f"The decisions could not be exported: {error}") from error
        return len({d.entry for d in self.decisions if d.verdict is not Verdict.LATER})


def _content(decisions: list[Decision], notes: dict[str, str]) -> dict:
    return {"schema_version": SCHEMA_VERSION, "decisions": [d.to_dict() for d in decisions],
            "notes": notes}
