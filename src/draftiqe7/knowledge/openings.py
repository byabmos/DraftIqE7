"""How heroes begin a fight, and what skills without a cooldown cost, as sources say it.

The skill texts decide only a part of both (coach/chain.py). What was read elsewhere stands in
openings.json, each with where and on which day:

    {"format": 1,
     "openings": [{"hero": "e7:...", "order": ["S2", "S3"], "when": "always", "why": "...",
                   "sources": [{"name": "...", "url": "https://...", "seen": "2026-12-25"}]}],
     "costs": [{"hero": "e7:...", "slot": 3, "resource": "Focus", "amount": 5,
                "sources": [{"name": "...", "url": "https://...", "seen": "2026-12-25"}]}]}

Two sites that agree count as reviewed and come before what the app works out itself. A single one
is only reported: it fills what the texts leave open, and is called so. "S1B" is skill 1 with a
Soulburn. An opening for one case keeps its case in words and replaces nothing. A cost of 0 without
a resource means that the skill has a cooldown our hero data lacks. A file with a mistake is refused
whole.
"""

import json
import logging
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from draftiqe7.knowledge.entries import _HERO, KnowledgeError
from draftiqe7.knowledge.nicknames import Source, _fields, _source
from draftiqe7.skills.words import RESOURCES

FILE = Path(__file__).resolve().parent / "openings.json"
FORMAT = 1
MAX_BYTES = 1024 * 1024
MOST = 2000  # entries of each kind
MOST_STEPS = 5
MOST_SOURCES = 5
LONGEST = 300  # letters of a reason or a case
AGREE = 2  # so many sites have to say the same
ALWAYS = "always"
_STEP = re.compile(r"S([1-3])(B?)")
_SITE = re.compile(r"https://(?:www\.)?([^/:?#]*)")


def _agreed(sources: tuple[Source, ...]) -> bool:
    """Two pages of one site are one voice."""
    return len({_SITE.match(source.url.casefold())[1] for source in sources}) >= AGREE


@dataclass(frozen=True)
class Opening:
    hero: str
    order: tuple[tuple[int, bool], ...]  # the skill, and whether with a Soulburn
    when: str  # "always" or a case in words
    why: str
    sources: tuple[Source, ...]

    @property
    def reviewed(self) -> bool:
        return _agreed(self.sources)


@dataclass(frozen=True)
class Cost:
    """What a skill takes from the hero itself, for those the data gives no cooldown."""

    hero: str
    slot: int
    resource: str  # empty: it costs nothing
    amount: int
    sources: tuple[Source, ...]

    @property
    def reviewed(self) -> bool:
        return _agreed(self.sources)


@dataclass(frozen=True)
class Openings:
    openings: tuple[Opening, ...] = ()
    costs: tuple[Cost, ...] = ()

    def of(self, hero: str) -> Opening | None:
        """The one that always holds, or None."""
        return next((found for found in self.openings
                     if found.hero == hero and found.when == ALWAYS), None)

    def cases(self, hero: str) -> tuple[Opening, ...]:
        """Those that hold only sometimes."""
        return tuple(found for found in self.openings
                     if found.hero == hero and found.when != ALWAYS)

    def cost(self, hero: str, slot: int) -> Cost | None:
        return next((found for found in self.costs
                     if (found.hero, found.slot) == (hero, slot)), None)


def _words(value: object, what: str) -> str:
    if not isinstance(value, str) or not 0 < len(value.strip()) <= LONGEST:
        raise KnowledgeError(f"{what}: needs 1 to {LONGEST} letters")
    return value.strip()


def _hero(value: object, what: str) -> str:
    if not isinstance(value, str) or not _HERO.fullmatch(value):
        raise KnowledgeError(f"{what}: needs a hero ID")
    return value


def _sources(value: object, what: str) -> tuple[Source, ...]:
    if not isinstance(value, list) or not 0 < len(value) <= MOST_SOURCES:
        raise KnowledgeError(f"{what}: needs 1 to {MOST_SOURCES} sources")
    return tuple(_source(one, what) for one in value)


def _opening(value: object, number: int) -> Opening:
    what = f"Opening {number}"
    found = _fields(value, {"hero", "order", "when", "why", "sources"}, what)
    order = found["order"]
    if not isinstance(order, list) or not 0 < len(order) <= MOST_STEPS or not all(
            isinstance(step, str) and _STEP.fullmatch(step) for step in order):
        raise KnowledgeError(f"{what}: the order needs 1 to {MOST_STEPS} skills such as S2 or S1B")
    steps = tuple((int(step[1]), step.endswith("B")) for step in order)
    return Opening(_hero(found["hero"], what), steps, _words(found["when"], f"{what}, when"),
                   _words(found["why"], f"{what}, why"), _sources(found["sources"], what))


def _cost(value: object, number: int) -> Cost:
    what = f"Cost {number}"
    found = _fields(value, {"hero", "slot", "resource", "amount", "sources"}, what)
    slot, amount, resource = found["slot"], found["amount"], found["resource"]
    if type(slot) is not int or slot not in (1, 2, 3):
        raise KnowledgeError(f"{what}: the slot is 1, 2 or 3")
    if resource is not None and resource not in RESOURCES.values():
        raise KnowledgeError(f"{what}: unknown resource")
    if type(amount) is not int or not (0 < amount <= 100 if resource else amount == 0):
        raise KnowledgeError(f"{what}: 1 to 100 of a resource, or 0 without one")
    return Cost(_hero(found["hero"], what), slot, resource or "", amount,
                _sources(found["sources"], what))


def parse_openings(data: object) -> Openings:
    found = _fields(data, {"format", "openings", "costs"}, "openings.json")
    if type(found["format"]) is not int or found["format"] != FORMAT:
        raise KnowledgeError(f"openings.json: format {FORMAT} is wanted")
    for kind in ("openings", "costs"):
        if not isinstance(found[kind], list) or len(found[kind]) > MOST:
            raise KnowledgeError(f"openings.json: {kind} has to be a list of at most {MOST}")
    openings = tuple(_opening(one, n) for n, one in enumerate(found["openings"], 1))
    costs = tuple(_cost(one, n) for n, one in enumerate(found["costs"], 1))
    if len({(one.hero, one.when) for one in openings}) < len(openings):
        raise KnowledgeError("openings.json: two openings of one hero for the same case")
    if len({(one.hero, one.slot) for one in costs}) < len(costs):
        raise KnowledgeError("openings.json: two costs for the same skill")
    return Openings(openings, costs)


def load_openings(path: Path = FILE) -> Openings:
    if path.stat().st_size > MAX_BYTES:
        raise KnowledgeError(f"{path.name} is too large")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as error:
        raise KnowledgeError(f"{path.name} cannot be read: {error}") from None
    return parse_openings(data)


@cache
def shipped() -> Openings:
    """What the app brings along. Without it everything is worked out from the texts."""
    try:
        return load_openings()
    except (OSError, KnowledgeError) as error:
        logging.getLogger(__name__).warning("Openings not read: %s", error)
        return Openings()
