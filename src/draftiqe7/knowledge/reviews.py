"""The decisions the owner makes in the app, kept in the user data folder.

They never go into the database or into the knowledge file. Every decision is bound to the
exact content it was made about, so it survives an update that leaves the entry alone and
no longer counts once the entry has changed.
"""

import json
import os
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from draftiqe7.knowledge.entries import (
    MAX_TEXT,
    Basis,
    KnowledgeError,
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
    texts: tuple[Basis, ...] = ()  # the skill texts that were on the screen

    def to_dict(self) -> dict:
        return {
            "entry": self.entry, "digest": self.digest, "verdict": self.verdict.value,
            "day": self.day.isoformat(), "seen_in_game": self.seen_in_game, "note": self.note,
            "texts": [{"hero": b.hero, "skill": b.skill, "fingerprint": b.fingerprint}
                      for b in self.texts],
        }

    @classmethod
    def from_dict(cls, raw: object) -> "Decision":
        item = _fields(raw, "A decision", (
            "entry", "digest", "verdict", "day", "seen_in_game", "note", "texts"))
        if not isinstance(item["digest"], str) or not _SHA256.fullmatch(item["digest"]):
            raise KnowledgeError("A decision does not say what was judged")
        if type(item["seen_in_game"]) is not bool:
            raise KnowledgeError("A decision is damaged")
        return cls(
            _text(item["entry"], "The entry of a decision", 200), item["digest"],
            _choice(Verdict, item["verdict"], "A decision"),
            _day(item["day"], "The day of a decision"), item["seen_in_game"],
            _note(item["note"]), tuple(map(_basis, _items(item["texts"], "The texts read"))))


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


class Reviews:
    """Every decision in the order it was made. Without a folder they last until closing."""

    def __init__(self, directory: Path | None = None) -> None:
        self._path = directory / REVIEWS_FILE if directory else None
        self.decisions: list[Decision] = []
        self.notes: dict[str, str] = {}
        self.problem: str | None = None  # why the newest file could not be used
        if self._path is None:
            return
        for path in (self._path, self._previous()):
            try:
                if path.exists():
                    self.decisions, self.notes = parse_reviews(
                        read_json(path, "The review file"))
                    return
            except KnowledgeError as error:
                self.problem = self.problem or f"{error}. It is kept beside a new one"

    def _previous(self) -> Path:
        return self._path.with_name("reviews.previous.json")

    def _save(self, decisions: list[Decision], notes: dict[str, str]) -> None:
        """Take over a new state only once it is stored."""
        if self._path is not None:
            try:
                if self._path.exists():
                    os.replace(self._path, self._spare() if self.problem else self._previous())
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
        self._save([*self.decisions, decision], self.notes)

    def set_note(self, entry_id: str, note: str) -> None:
        # Pasted text may hold characters that the file format refuses.
        note = "".join(char if char == "\n" or char.isprintable() else " "
                       for char in note).strip()[:MAX_TEXT]
        notes = {key: text for key, text in self.notes.items() if key != entry_id}
        if note:
            notes[entry_id] = _note(note)
        if notes != self.notes:
            self._save(self.decisions, notes)

    def undo(self) -> Decision | None:
        """Take back the newest decision, for a key pressed by mistake."""
        if not self.decisions:
            return None
        last = self.decisions[-1]
        self._save(self.decisions[:-1], self.notes)
        return last

    def export(self, path: Path) -> int:
        """Write all decisions and notes to a file of the owner's choice."""
        try:
            write_json(path, _content(self.decisions, self.notes))
        except (OSError, ValueError) as error:
            raise KnowledgeError(f"The decisions could not be exported: {error}") from error
        return len({d.entry for d in self.decisions if d.verdict is not Verdict.LATER})


def _content(decisions: list[Decision], notes: dict[str, str]) -> dict:
    return {"schema_version": SCHEMA_VERSION, "decisions": [d.to_dict() for d in decisions],
            "notes": notes}
