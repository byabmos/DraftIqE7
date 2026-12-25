"""Common nicknames of heroes: names players use that are not simply the initials.

The app brings them in nicknames.json, each with where it was read and on which day:

    {"format": 1, "nicknames": [
      {"nickname": "...", "heroes": ["e7:..."],
       "sources": [{"name": "...", "url": "https://...", "seen": "2026-12-25"}]}]}

A nickname that players use for two heroes names both, and the search offers both. What a
player has typed in as their own nickname always comes first (draftiqe7/nicknames.py). A file
with a mistake is refused whole: a search that finds the wrong hero is worse than none.
"""

import json
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from pathlib import Path

from draftiqe7.catalog import fold
from draftiqe7.knowledge.entries import _ADDRESS, _DAY, _HERO, KnowledgeError
from draftiqe7.nicknames import LONGEST, tidy

FILE = Path(__file__).resolve().parent / "nicknames.json"
FORMAT = 1
MAX_BYTES = 1024 * 1024
MOST = 3000  # nicknames in the file
MOST_HEROES = 6  # for one nickname; more would not help anybody to find one
MOST_SOURCES = 5
LONGEST_NAME = 120  # of a source


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    seen: date


@dataclass(frozen=True)
class Nickname:
    nickname: str
    heroes: tuple[str, ...]  # hero IDs
    sources: tuple[Source, ...]


def _fields(value: object, wanted: set[str], what: str) -> dict:
    if not isinstance(value, dict) or set(value) != wanted:
        raise KnowledgeError(f"{what}: needs exactly {', '.join(sorted(wanted))}")
    return value


def _source(value: object, what: str) -> Source:
    found = _fields(value, {"name", "url", "seen"}, f"{what}, source")
    name, url, seen = found["name"], found["url"], found["seen"]
    if not isinstance(name, str) or not 0 < len(name.strip()) <= LONGEST_NAME:
        raise KnowledgeError(f"{what}: a source needs a name")
    if not isinstance(url, str) or not _ADDRESS.fullmatch(url):
        raise KnowledgeError(f"{what}: a source needs an https address")
    try:
        if not isinstance(seen, str) or not _DAY.fullmatch(seen):
            raise ValueError
        day = date.fromisoformat(seen)
    except ValueError:
        raise KnowledgeError(f"{what}: a source needs the day it was read") from None
    return Source(name.strip(), url, day)


def _nickname(value: object, number: int) -> Nickname:
    what = f"Nickname {number}"
    found = _fields(value, {"nickname", "heroes", "sources"}, what)
    name, heroes, sources = found["nickname"], found["heroes"], found["sources"]
    if (not isinstance(name, str) or len(name) > LONGEST or tidy(name) != name
            or len(re.sub(r"\W", "", fold(name))) < 2):
        raise KnowledgeError(f"{what}: needs a name of 2 to {LONGEST} letters")
    if (not isinstance(heroes, list) or not 0 < len(heroes) <= MOST_HEROES
            or not all(isinstance(hero, str) and _HERO.fullmatch(hero) for hero in heroes)
            or len(set(heroes)) != len(heroes)):
        raise KnowledgeError(f"{what}: needs 1 to {MOST_HEROES} different hero IDs")
    if not isinstance(sources, list) or not 0 < len(sources) <= MOST_SOURCES:
        raise KnowledgeError(f"{what}: needs 1 to {MOST_SOURCES} sources")
    return Nickname(name, tuple(heroes), tuple(_source(source, what) for source in sources))


def parse(content: bytes) -> tuple[Nickname, ...]:
    """The nicknames in a file, all checked. Raises KnowledgeError."""
    if len(content) > MAX_BYTES:
        raise KnowledgeError("The file is too large")
    try:
        whole = json.loads(content.decode("utf-8"))
    except (ValueError, RecursionError):
        raise KnowledgeError("The file is not readable JSON") from None
    found = _fields(whole, {"format", "nicknames"}, "The file")
    if type(found["format"]) is not int or found["format"] != FORMAT:
        raise KnowledgeError("The file has another format")
    if not isinstance(found["nicknames"], list) or len(found["nicknames"]) > MOST:
        raise KnowledgeError(f"The file needs a list of at most {MOST} nicknames")
    names = tuple(_nickname(value, number) for number, value in enumerate(found["nicknames"], 1))
    seen: set[str] = set()
    for name in names:
        if fold(name.nickname) in seen:
            raise KnowledgeError(f"“{name.nickname}” is there twice; name both heroes in one")
        seen.add(fold(name.nickname))
    return names


def load(path: Path = FILE) -> tuple[Nickname, ...]:
    try:
        with path.open("rb") as file:
            return parse(file.read(MAX_BYTES + 1))
    except OSError as error:
        raise KnowledgeError(f"The file cannot be read ({type(error).__name__})") from error


@cache
def common() -> Mapping[str, tuple[str, ...]]:
    """The app's own list for the search: folded nickname to hero IDs. Read once."""
    try:
        return {fold(name.nickname): name.heroes for name in load()}
    except KnowledgeError as error:  # the search works without it
        logging.getLogger("draftiqe7").warning("The common nicknames are not used: %s", error)
        return {}
