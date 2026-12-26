"""What is kept of a draft beside its steps: what stood there at each own step, and what the
player answered. It lies inside the stored record of the draft, as draft/outcome.py does, so
it goes through a restart, a backup and a deletion with it, and the database stays as it is.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from draftiqe7.draft.state import Draft, Kind, Side

KEY = "told"  # in the stored record
LONGEST = 500  # characters in the player's own words
MOST_SUGGESTED, MOST_REPLIES, MOST_LINES = 8, 40, 12
_HERO = re.compile(r"[a-z0-9_-]{1,30}:[^\x00-\x1f]{1,100}")
_ID = re.compile(r"[a-z]{1,20}(?:/\d{1,2})?")
_SPOT = ("front", "top", "bottom", "back")


@dataclass(frozen=True)
class Way:
    """One own pick or final ban, and the list that stood on the screen then."""

    step: int  # its place among the steps of the draft
    kind: Kind
    hero: str
    suggested: tuple[str, ...]  # in the order they were shown
    turn: int = 1  # how many the player took in this turn from here on; their order is free

    @property
    def own(self) -> bool:
        """Neither the first suggestion nor, with two picks in a turn, the second."""
        return self.hero not in self.suggested[:self.turn]

    @property
    def place(self) -> int | None:
        """Where the hero stood in the list, from 1; None: not in it."""
        return self.suggested.index(self.hero) + 1 if self.hero in self.suggested else None


@dataclass(frozen=True)
class Reply:
    choice: str = ""  # the key of the answer that was tapped
    hero: str = ""
    words: str = ""
    places: tuple[tuple[str, str], ...] = ()  # (spot, hero) as the player wants them
    skipped: bool = False

    def to_dict(self) -> dict:
        return {name: value for name, value in (
            ("choice", self.choice), ("hero", self.hero), ("words", self.words),
            ("places", [list(one) for one in self.places]), ("skipped", self.skipped)) if value}


@dataclass(frozen=True)
class Told:
    ways: Mapping[int, Way] = field(default_factory=dict)
    replies: Mapping[str, Reply] = field(default_factory=dict)  # by the id of the question
    places: tuple[tuple[str, str], ...] = ()  # (spot, hero) as the plan had them
    lines: tuple[str, ...] = ()  # the other lines of the plan, as they were read
    filed: bool = False  # it is in a file already

    def __bool__(self) -> bool:
        return bool(self.ways or self.replies or self.places or self.lines or self.filed)

    def with_way(self, way: Way) -> "Told":
        """A reason that was given for another hero at this step goes."""
        replies = {key: one for key, one in self.replies.items() if key != f"why/{way.step}"}
        return replace(self, ways={**self.ways, way.step: way}, replies=replies, filed=False)

    def with_reply(self, question: str, reply: Reply) -> "Told":
        reply = replace(reply, words=reply.words.strip()[:LONGEST])
        return replace(self, replies={**self.replies, question: reply}, filed=False)

    def of(self, draft: Draft) -> "Told":
        """What still belongs to these steps after some were taken back or corrected."""
        ways = {step: way for step, way in self.ways.items() if step < len(draft.actions)
                and (draft.actions[step].kind, draft.actions[step].hero) == (way.kind, way.hero)
                and draft.actions[step].side is Side.MINE}
        replies = {key: reply for key, reply in self.replies.items()
                   if not key.startswith("why/") or int(key[4:]) in ways}
        if draft.finished:
            return replace(self, ways=ways, replies=replies)
        return replace(self, ways=ways, replies=replies, places=(), lines=())

    @property
    def answered(self) -> int:
        return sum(not reply.skipped for reply in self.replies.values())

    def to_dict(self) -> dict:
        found = {
            "ways": [[way.step, way.kind.value, way.hero, list(way.suggested), way.turn]
                     for way in self.ways.values()],
            "replies": {key: reply.to_dict() for key, reply in self.replies.items()},
            "places": [list(one) for one in self.places], "lines": list(self.lines),
            "filed": self.filed}
        return {name: value for name, value in found.items() if value}


def _hero(value: object) -> str:
    if not isinstance(value, str) or not _HERO.fullmatch(value):
        raise ValueError("not a hero")
    return value


def _text(value: object, most: int = LONGEST) -> str:
    if not isinstance(value, str) or len(value) > most:
        raise ValueError("not a text")
    return value


def _places(value: object) -> tuple[tuple[str, str], ...]:
    places = tuple((_text(spot, 10), _hero(hero)) for spot, hero in value)
    if len(places) > 4 or not {spot for spot, _ in places} <= set(_SPOT):
        raise ValueError("not places")
    return places


def _reply(raw: dict) -> Reply:
    return Reply(_text(raw.get("choice", ""), 30), _hero(raw["hero"]) if raw.get("hero") else "",
                 _text(raw.get("words", "")), _places(raw.get("places", ())),
                 raw.get("skipped") is True)


def _way(raw: list) -> Way:
    step, kind, hero, suggested, turn = raw
    if type(step) is not int or not 0 <= step < 60 or type(turn) is not int or not (
            1 <= turn <= 5) or len(suggested) > MOST_SUGGESTED:
        raise ValueError("not a step")
    return Way(step, Kind(kind), _hero(hero), tuple(map(_hero, suggested)), turn)


def from_dict(raw: object) -> Told:
    """Raises ValueError if anything is not as `to_dict` writes it."""
    try:
        replies = {key: _reply(value) for key, value in raw.get("replies", {}).items()}
        ways = [_way(one) for one in raw.get("ways", ())]
        lines = tuple(_text(line) for line in raw.get("lines", ()))
        if (len(replies) > MOST_REPLIES or not all(map(_ID.fullmatch, replies))
                or len(lines) > MOST_LINES or len(ways) > 20):
            raise ValueError("too much, or an unknown question")
        return Told({way.step: way for way in ways}, replies, _places(raw.get("places", ())),
                    lines, raw.get("filed") is True)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("not what was told about a draft") from error


def told_in(record: str) -> Told:
    """Of a stored draft. What cannot be read counts as nothing told."""
    try:
        raw = json.loads(record).get(KEY)
        return from_dict(raw) if raw else Told()
    except (ValueError, AttributeError, TypeError, RecursionError):
        return Told()


def with_told(record: str, told: Told) -> str:
    """The stored record with this in the place of what was told before."""
    raw = json.loads(record)
    raw.pop(KEY, None)
    return json.dumps(raw | ({KEY: told.to_dict()} if told else {}))
