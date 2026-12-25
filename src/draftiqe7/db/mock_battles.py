"""Mock Battles of a profile: the options last used, those saved by name, and the open one.

The rounds themselves are ordinary drafts. Each carries its round (draft/mock_battle.py), so
the score and the heroes that are gone are read from the drafts and nothing is kept twice.
The options are one setting of the profile; the format of the database stays as it is.
"""

import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from uuid import uuid4

from draftiqe7.db.drafts import WON, StoredDraft
from draftiqe7.db.repositories import AppSettings
from draftiqe7.draft.mock_battle import MAX_NAME, Played, Room, Round
from draftiqe7.draft.rules import RuleSet
from draftiqe7.draft.state import Draft, Kind, Side

log = logging.getLogger("draftiqe7")

KEY = "mock_battle:"  # and the number of the profile
MOST_SAVED = 20


@dataclass(frozen=True)
class Options:
    last: Room = field(default_factory=Room)
    saved: Mapping[str, Room] = field(default_factory=dict)  # by the name the player gave
    open: tuple[str, Room] | None = None  # the Mock Battle that goes on, with its options now
    begun: int = 0  # the number of a round that was begun. Its draft is stored from its first
    # step on, so without this a restart before that step would show an ordinary draft.

    def to_text(self) -> str:
        return json.dumps({
            "last": self.last.to_dict(),
            "saved": {name: room.to_dict() for name, room in self.saved.items()},
            "open": {"match": self.open[0], "room": self.open[1].to_dict()} if self.open else None,
            "begun": self.begun})

    @classmethod
    def read(cls, text: str | None) -> "Options":
        """What was stored. Any part that is damaged is left out."""
        try:
            raw = json.loads(text or "{}")
        except (ValueError, RecursionError):
            raw = {}
        if not isinstance(raw, dict):
            return cls()
        saved = raw.get("saved")
        saved = {name[:MAX_NAME]: room for name, given in saved.items()
                 if (room := Room.read(given))} if isinstance(saved, dict) else {}
        going = raw.get("open")
        going = Round.read({**going, "before": []}) if isinstance(going, dict) else None
        return cls(Room.read(raw.get("last")) or Room(),
                   dict(list(saved.items())[:MOST_SAVED]),
                   (going.match, going.room) if going else None,
                   raw["begun"] if type(raw.get("begun")) is int else 0)


def load_options(settings: AppSettings, profile_id: int) -> Options:
    return Options.read(settings.get(f"{KEY}{profile_id}"))


def save_options(settings: AppSettings, profile_id: int, options: Options) -> None:
    settings.set(f"{KEY}{profile_id}", options.to_text())


def new_match() -> str:
    """A name for a Mock Battle that no other one has, also not in a restored backup."""
    return uuid4().hex


@dataclass(frozen=True)
class Standing:
    """How a Mock Battle stands, with the round that comes next."""

    next: Round
    last: StoredDraft | None = None  # the draft of the round played last, while it is stored

    @property
    def undecided(self) -> bool:
        """The player has not said who won the last round."""
        return bool(self.next.before) and self.next.before[-1].won is None


def played(draft: Draft, result: str | None) -> Played:
    return Played(None if result is None else result == WON,
                  draft.chosen(Kind.PRE_BAN, Side.MINE) + draft.chosen(Kind.PRE_BAN, Side.THEIRS),
                  draft.picks(Side.MINE) + draft.picks(Side.THEIRS))


def standing(match: str, room: Room, ended: Iterable[StoredDraft],
             known: dict[str, RuleSet]) -> Standing:
    """The round after the last one that is stored.

    A round played again takes the place of the first try. A round whose draft was deleted is
    still known from the rounds after it.
    """
    found: dict[int, tuple[StoredDraft, Draft]] = {}
    for stored in sorted(ended, key=lambda one: one.id):
        if match not in stored.record:  # spares reading every other draft
            continue
        try:
            draft = Draft.read(stored.record, known)
        except ValueError:
            log.warning("A round of a Mock Battle could not be read")
            continue
        if draft.mock is not None and draft.mock.match == match:
            found[draft.mock.number] = stored, draft
    if not found:
        return Standing(Round(match, room))
    newest = max(found)
    stored, draft = found[newest]
    before = [played(found[n][1], found[n][0].result) if n in found else draft.mock.before[n - 1]
              for n in range(1, newest + 1)]
    return Standing(Round(match, room, tuple(before)), stored)
