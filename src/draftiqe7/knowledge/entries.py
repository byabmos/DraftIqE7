"""The format of the knowledge file and its checks.

An entry without a source, a reason or a limit is not knowledge, so it is refused. How
often a hero is picked says nothing about what it counters, so popularity alone is refused
as a reason too. An entry is marked reviewed only by the owner's own review.
"""

import hashlib
import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from functools import cached_property
from pathlib import Path

from draftiqe7.draft.rules import Trust
from draftiqe7.models.hero import Effect, Skill

ENTRIES_FILE = Path(__file__).resolve().parent / "entries.json"
SCHEMA_VERSION = 1
MAX_BYTES = 10 * 1024 * 1024
MAX_ENTRIES = 5000
MAX_LINE, MAX_TEXT = 300, 2000
MAX_CHANGES = 1000  # of one entry; its history is never shortened

_HERO = re.compile(r"[a-z0-9]{1,30}:[a-z0-9_.-]{1,100}")
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
# A plain web address: no user name, no port, nothing that could break out of a link.
_ADDRESS = re.compile(r"https://((?:[a-z0-9-]+\.)+[a-z0-9-]{2,})(?:[/?#][^\s\"'<>\\]*)?",
                      re.IGNORECASE)
# Where the publisher speaks for itself. Only such a source makes an entry official.
_PUBLISHER = ("onstove.com", "smilegate.com")
_POPULARITY = re.compile(
    r"\b(popular\w*|meta|(?:pick|win|ban|usage|play|pre-?ban)[ -]?rates?|tier[ -]?lists?|"
    r"(?:often|commonly|frequently|most|widely|usually)[ -](?:picked|used|played|banned|seen)|"
    r"(?:picked|used|played|banned|seen) (?:very )?(?:often|frequently|everywhere))\b",
    re.IGNORECASE)
# How battles went, which is no more a reason. Percentages in the wording of a skill are.
_NUMBER = r"\d+(?:[.,]\d+)?\s?(?:%|percent\b|(?:out )?of \d+)"
_RESULT = (r"\b(?:win|wins|won|winning|victor(?:y|ies)|success|"
           r"of (?:\w+ ){0,3}(?:battles|matches|games|fights|drafts|duels))\b")
_STATISTIC = re.compile(
    rf"{_NUMBER}.*{_RESULT}|{_RESULT}.*{_NUMBER}|{_NUMBER}\s+(?:against|versus|vs)\b|"
    r"\b(?:win|success)[ -]?rates?\b|\bwr\b|"
    r"\b(?:wins?|won|beats?) (?:\w+ )?(?:most|more|nearly all|almost all|the majority|often)\b|"
    r"\b(?:usually|mostly|often) (?:wins?|won|beats?)\b",
    re.IGNORECASE)


class KnowledgeError(ValueError):
    """The knowledge cannot be used. `problems` holds every reason that was found."""

    def __init__(self, *problems: str) -> None:
        self.problems = problems
        shown = "; ".join(problems[:5])
        more = len(problems) - 5
        super().__init__(f"{shown}; and {more} more" if more > 0 else shown)


class Kind(StrEnum):
    COUNTER = "counter"
    SYNERGY = "synergy"
    COMPOSITION = "composition"


class Confidence(StrEnum):
    """How sure the claim itself is, whatever the kind of source. Surest first."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Role(StrEnum):
    """What a hero does in an entry. A fixed list, because suggestions reckon with it."""

    OPENER = "opener"
    DAMAGE = "damage dealer"
    BRUISER = "bruiser"
    TANK = "tank"
    SUPPORT = "support"
    DEBUFFER = "debuffer"
    CONTROL = "crowd control"


class Status(StrEnum):
    PROPOSED = "proposed"  # waits for the owner
    REVIEWED = "reviewed"  # approved by the owner
    WITHDRAWN = "withdrawn"  # kept, so that its history stays, but never used


class What(StrEnum):
    ADDED = "added"
    CORRECTED = "corrected"
    WITHDRAWN = "withdrawn"


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    seen: date
    says: str  # in our own words
    published: date | None = None  # None if the source gives no date


@dataclass(frozen=True)
class Basis:
    """A skill or an effect the claim depends on, and which text of it was read.

    Skill texts only name effects such as buffs. What these do can change on its own.
    """

    hero: str | None  # these two for a skill
    skill: int | None
    fingerprint: str
    effect: str | None = None  # or its name, for an effect

    @property
    def key(self) -> tuple:
        """What was read, whatever it said."""
        return (self.effect,) if self.effect else (self.hero, self.skill)

    def to_dict(self) -> dict:
        about = {"effect": self.effect} if self.effect else {
            "hero": self.hero, "skill": self.skill}
        return about | {"fingerprint": self.fingerprint}


@dataclass(frozen=True)
class Change:
    day: date
    what: What
    note: str


@dataclass(frozen=True)
class Entry:
    id: str
    kind: Kind
    heroes: tuple[str, ...]  # who does it, all of them together
    against: tuple[str, ...]  # the claim holds against each of these; only for counters
    claim: str
    why: str
    limits: tuple[str, ...]
    roles: tuple[tuple[str, tuple[Role, ...]], ...]  # hero ID and its roles
    confidence: Confidence
    trust: Trust
    status: Status
    reviewed_on: date | None
    season: str
    checked_on: date
    sources: tuple[Source, ...]
    rests_on: tuple[Basis, ...]
    history: tuple[Change, ...]  # oldest first; never shortened

    @property
    def named(self) -> tuple[str, ...]:
        return self.heroes + self.against

    @cached_property
    def digest(self) -> str:
        """Identifies what the owner judges: everything but the review and the history.

        A changed entry has another digest, so an earlier decision no longer counts.
        """
        content = {
            "kind": self.kind, "heroes": self.heroes, "against": self.against,
            "claim": self.claim, "why": self.why, "limits": self.limits,
            "roles": sorted(self.roles), "confidence": self.confidence, "trust": self.trust,
            "season": self.season, "checked_on": self.checked_on.isoformat(),
            "sources": [[s.name, s.url, s.seen.isoformat(), s.says,
                         s.published and s.published.isoformat()] for s in self.sources],
            "rests_on": [[*b.key, b.fingerprint] for b in self.rests_on],
        }
        return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


def fingerprint(what: Skill | Effect | None) -> str | None:
    """Changes whenever the text does. None while the text is unknown."""
    if what is None or what.description is None:
        return None
    return hashlib.sha256(what.description.encode("utf-8")).hexdigest()


def _fields(value: object, what: str, required: Iterable[str],
            optional: Iterable[str] = ()) -> dict:
    if not isinstance(value, dict):
        raise KnowledgeError(f"{what} must be an object")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if missing:
        raise KnowledgeError(f"{what} is missing: {', '.join(sorted(missing))}")
    if unknown:
        raise KnowledgeError(f"{what} has unknown fields: {', '.join(sorted(map(str, unknown)))}")
    return value


def _text(value: object, what: str, limit: int = MAX_TEXT) -> str:
    if not isinstance(value, str) or not value.strip():
        raise KnowledgeError(f"{what} is missing")
    if len(value) > limit:
        raise KnowledgeError(f"{what} is longer than {limit} characters")
    if any(unicodedata.category(char) in ("Cc", "Cs") and (char != "\n" or limit <= MAX_LINE)
           for char in value):
        raise KnowledgeError(f"{what} contains characters that are not text")
    return value


def _line(value: object, what: str) -> str:
    return _text(value, what, MAX_LINE)


def _day(value: object, what: str) -> date:
    try:
        if not _DAY.fullmatch(value):  # type: ignore[arg-type]
            raise ValueError("not in the documented form")
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as error:
        raise KnowledgeError(f"{what} must be a date such as 2026-01-31") from error


def _items(value: object, what: str, most: int = 30) -> list:
    if not isinstance(value, list) or len(value) > most:
        raise KnowledgeError(f"{what} must be a list of at most {most}")
    return value


def _choice(kind: type[StrEnum], value: object, what: str) -> StrEnum:
    try:
        return kind(value)
    except ValueError as error:
        raise KnowledgeError(
            f"{what} must be one of: {', '.join(kind)}, not {value!r:.40}") from error


def _heroes(value: object, what: str) -> tuple[str, ...]:
    heroes = _items(value, what, 10)
    if not all(isinstance(hero, str) and _HERO.fullmatch(hero) for hero in heroes):
        raise KnowledgeError(f"{what} must be hero IDs such as e7:c1234")
    if len(set(heroes)) != len(heroes):
        raise KnowledgeError(f"{what} names a hero twice")
    return tuple(heroes)


def _source(raw: object) -> Source:
    item = _fields(raw, "a source", ("name", "url", "seen", "says"), ("published",))
    url = _line(item["url"], "a source address")
    if not _ADDRESS.fullmatch(url):
        raise KnowledgeError("a source address must be a plain https:// link")
    published = item.get("published")
    return Source(
        _line(item["name"], "a source name"), url, _day(item["seen"], "'seen' of a source"),
        _text(item["says"], "what a source says"),
        None if published is None else _day(published, "'published' of a source"))


def _by_publisher(source: Source) -> bool:
    host = _ADDRESS.fullmatch(source.url)[1].lower()
    return any(host == name or host.endswith(f".{name}") for name in _PUBLISHER)


def _sha256(value: object) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise KnowledgeError("a fingerprint is not a SHA-256")
    return value


def _roles(value: object) -> tuple[Role, ...]:
    roles = {_choice(Role, item, "a role") for item in _items(value, "the roles of a hero")}
    if not roles or len(roles) != len(value):  # type: ignore[arg-type]
        raise KnowledgeError("the roles of a hero must be a list of different roles")
    return tuple(role for role in Role if role in roles)  # in whatever order they were written


def _basis(raw: object) -> Basis:
    if isinstance(raw, dict) and "effect" in raw:
        item = _fields(raw, "an effect it rests on", ("effect", "fingerprint"))
        return Basis(None, None, _sha256(item["fingerprint"]),
                     _line(item["effect"], "the name of an effect"))
    item = _fields(raw, "a skill it rests on", ("hero", "skill", "fingerprint"))
    if type(item["skill"]) is not int or not 1 <= item["skill"] <= 9:
        raise KnowledgeError("a skill it rests on must be a number from 1 to 9")
    return Basis(_heroes([item["hero"]], "a skill it rests on")[0], item["skill"],
                 _sha256(item["fingerprint"]))


def _change(raw: object) -> Change:
    item = _fields(raw, "a change", ("day", "change", "note"))
    return Change(_day(item["day"], "the day of a change"),
                  _choice(What, item["change"], "a change"),
                  _text(item["note"], "the note of a change"))


def only_popularity(why: str) -> bool:
    """Whether every sentence of a reason only counts how often something is picked or wins."""
    sentences = [part for part in re.split(r"[.!?;\n]+(?:\s|$)", why) if part.strip()]
    return bool(sentences) and all(
        _POPULARITY.search(part) or _STATISTIC.search(part) for part in sentences)


_REQUIRED = ("id", "kind", "heroes", "claim", "why", "limits", "confidence", "trust", "status",
             "reviewed_on", "season", "checked_on", "sources", "rests_on", "history")


def parse_entry(raw: object) -> Entry:
    """One entry, or KnowledgeError with everything that is wrong with it."""
    item = _fields(raw, "it", _REQUIRED, ("against", "roles"))
    problems: list[str] = []

    def read(reader: Callable, *args):
        try:
            return reader(*args)
        except KnowledgeError as error:
            problems.extend(error.problems)
            return None

    def several(name: str, reader: Callable, what: str, most: int = 30) -> tuple:
        found = read(_items, item[name], f"'{name}'", most)
        if found == []:
            problems.append(what)
        return tuple(read(reader, part) for part in found or ())

    kind = read(_choice, Kind, item["kind"], "the kind")
    if kind and (not isinstance(item["id"], str)
                 or not re.fullmatch(rf"{kind}-[a-z0-9][a-z0-9-]{{0,99}}", item["id"])):
        problems.append(f"the id must look like {kind}-some-name")
    heroes = read(_heroes, item["heroes"], "'heroes'")
    against = read(_heroes, item.get("against", []), "'against'")
    if kind and heroes is not None and against is not None:
        least = {Kind.COUNTER: 1, Kind.SYNERGY: 2, Kind.COMPOSITION: 3}[kind]
        if not least <= len(heroes) <= 5:
            problems.append(f"a {kind} needs {least} to 5 heroes")
        if bool(against) != (kind is Kind.COUNTER):
            problems.append("a counter says against whom" if kind is Kind.COUNTER
                            else "only a counter is against someone")
    claim = read(_line, item["claim"], "the claim")
    why = read(_text, item["why"], "the reason (why)")
    if why and only_popularity(why):
        problems.append("popularity or a win rate is its only reason; say in a sentence "
                        "of its own what works and through which skill or effect")
    limits = several("limits", lambda text: _text(text, "a limit"),
                     "it names no limit, such as what it needs or when it fails")
    sources = several("sources", _source, "it names no source")
    rests_on = several("rests_on", _basis, "it names no skill it rests on, so a balance change "
                       "could not be noticed")
    history = several("history", _change, "it has no history", MAX_CHANGES)
    roles = item.get("roles", {})
    if not isinstance(roles, dict) or not roles.keys() <= {*(heroes or ()), *(against or ())}:
        problems.append("roles must belong to heroes of the entry")
        roles = {}
    roles = tuple((hero, read(_roles, several_roles)) for hero, several_roles in roles.items())
    confidence = read(_choice, Confidence, item["confidence"], "the confidence")
    trust = read(_choice, Trust, item["trust"], "the trust level")
    status = read(_choice, Status, item["status"], "the status")
    season = read(_line, item["season"], "the season")
    checked_on = read(_day, item["checked_on"], "'checked_on'")
    reviewed_on = None
    if item["reviewed_on"] is not None:
        reviewed_on = read(_day, item["reviewed_on"], "'reviewed_on'")
    if problems:
        raise KnowledgeError(*problems)

    if {basis.hero for basis in rests_on if not basis.effect} - {*heroes, *against}:
        problems.append("it rests on a hero it does not name")
    if len({basis.key for basis in rests_on}) != len(rests_on):
        problems.append("it rests on the same skill or effect twice")
    if status is Status.REVIEWED and reviewed_on is None:
        problems.append("it is called reviewed without the day of the owner's review")
    if status is Status.PROPOSED and reviewed_on is not None:
        problems.append("it has the day of a review but is only proposed")
    if trust is Trust.UNKNOWN:
        problems.append("its trust level cannot be unknown")
    if trust is Trust.VERIFIED and reviewed_on is None:
        problems.append("only the owner's review can make it verified")
    if trust is Trust.OFFICIAL and not any(map(_by_publisher, sources)):
        problems.append("it is called official without a source of the publisher")
    if trust is Trust.COMMUNITY and len({source.url for source in sources}) < 2:
        problems.append("one source alone is uncertain, not community")
    if history[0].what is not What.ADDED or any(c.what is What.ADDED for c in history[1:]):
        problems.append("its history must begin with being added, once")
    if [change.day for change in history] != sorted(change.day for change in history):
        problems.append("its history is not in order of time")
    if (status is Status.WITHDRAWN) != (history[-1].what is What.WITHDRAWN):
        problems.append("being withdrawn and the last line of its history do not agree")
    if problems:
        raise KnowledgeError(*problems)
    return Entry(item["id"], kind, heroes, against, claim, why, limits, roles, confidence, trust,
                 status, reviewed_on, season, checked_on, sources, rests_on, history)


def parse_entries(raw: object) -> tuple[Entry, ...]:
    """All entries, or KnowledgeError with every problem. One bad entry refuses the file."""
    if isinstance(raw, dict) and type(raw.get("schema_version")) is int and (
            raw["schema_version"] > SCHEMA_VERSION):
        raise KnowledgeError("This knowledge needs a newer version of the app")
    data = _fields(raw, "The knowledge file", ("schema_version", "entries"))
    if type(data["schema_version"]) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise KnowledgeError("Unsupported knowledge format")
    entries, problems, seen = [], [], set()
    for place, item in enumerate(_items(data["entries"], "'entries'", MAX_ENTRIES), 1):
        name = item.get("id") if isinstance(item, dict) else None
        name = name if isinstance(name, str) and name else f"Entry {place}"
        if name in seen:
            problems.append(f"{name}: it appears twice")
        seen.add(name)
        try:
            entries.append(parse_entry(item))
        except KnowledgeError as error:
            problems += [f"{name}: {problem}" for problem in error.problems]
    if problems:
        raise KnowledgeError(*problems)
    return tuple(entries)


class UnreadableError(KnowledgeError):
    """The file is there but could not be opened. It may be sound, and readable in a moment."""


def _no_repeated_keys(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise KnowledgeError("A field appears twice in the same object")
    return result


def read_json(path: Path, what: str) -> object:
    """The content of an untrusted JSON file, of limited size."""
    try:
        with path.open("rb") as file:
            content = file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise KnowledgeError(f"{what} is too large")
        return json.loads(content.decode("utf-8"), object_pairs_hook=_no_repeated_keys)
    except KnowledgeError:
        raise
    except OSError as error:
        raise UnreadableError(f"{what} could not be opened") from error
    except (ValueError, RecursionError) as error:
        raise KnowledgeError(f"{what} could not be read") from error


def load_entries(path: Path = ENTRIES_FILE) -> tuple[Entry, ...]:
    return parse_entries(read_json(path, "The knowledge file"))
