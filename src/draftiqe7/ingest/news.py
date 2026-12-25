"""The publisher's notices as the News page tells them: our own reading, never a copy.

The app fetches these notices for the balance changes already; the page reads the same kept
file and asks nobody. From a post only its title, day and address are shown, and what this
module makes of it: which heroes changed, which are new, a new season, the Warfare Rules.
The text of a notice is read on this PC and never shown.

It is text from outside: its size is limited, control characters are removed, and only an
https address of the publisher's known pages can be opened.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime
from urllib.parse import urlsplit

from draftiqe7.ingest import warfare
from draftiqe7.ingest.adapters import key
from draftiqe7.ingest.notices import (
    NoticeError,
    changed_things,
    patch_day,
    steam_posts,
    steam_tokens,
)

MAX_ANSWER = 10 * 1024 * 1024  # a hundred posts are well under 1 MB
MAX_POSTS = 200
MAX_CONTENT = 300_000  # characters of one post; the longest so far has 70,000
MAX_TITLE = 200
MAX_ADDRESS = 300
MAX_NAME = 60
HOSTS = frozenset(("store.steampowered.com", "steamstore-a.akamaihd.net", "steamcommunity.com"))

_NEW_HERO = re.compile(
    r"(?:\d+\. ?)?New (?:\d★ )?(?:Moonlight )?Hero(?P<many>es)?(?P<with> (?:&|and) Artifacts?)?"
    r", (?P<names>.+)")
_SEASON = re.compile(
    r"(?:\d+\. ?)?(?P<mode>World Arena|Arena|Guild War) ?「?(?P<season>(?:[A-Z][a-z]+ )?\d{4}"
    r"(?:-\d)?)」? Season (?:Begins|Beginning|Starts?)!?")


@dataclass(frozen=True)
class Post:
    posted: int  # seconds since 1970, as Steam gives it
    day: date  # of the patch if the title names one, else of the post
    title: str
    address: str  # empty if it is not one that may be opened
    content: str


@dataclass(frozen=True)
class Matters:
    """What in one post concerns a player. Empty everywhere: only its title says it."""

    changed: tuple[str, ...] = ()  # hero IDs of heroes whose skills or values changed
    other_changes: bool = False  # balance tables about artifacts or effects
    new_heroes: tuple[str, ...] = ()  # names, as the publisher's heading writes them
    seasons: tuple[str, ...] = ()  # such as "World Arena Spring 2027"
    rules: tuple[str, ...] = ()  # names of the Warfare Rules
    rules_from: date | None = None  # when new Warfare Rules are announced for
    unread: bool = False  # something of this kind is there that the app cannot read

    @property
    def anything(self) -> bool:
        return self != Matters()


def plain(text: str, most: int) -> str:
    """One line without control characters, shortened if it is longer than `most`."""
    words = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return words if len(words) <= most else words[:most - 1].rstrip() + "…"


def safe_address(address: object) -> str:
    """The address if the app may open it: https, a known page of the publisher's news,
    no user name, no other port, nothing but printable ASCII. Else empty."""
    if not isinstance(address, str) or not 0 < len(address) <= MAX_ADDRESS:
        return ""
    if not all("!" <= c <= "~" for c in address) or "\\" in address:
        return ""
    try:
        parts = urlsplit(address)
        fine = parts.scheme == "https" and parts.netloc in HOSTS
    except ValueError:
        return ""
    return address if fine else ""


def read_posts(content: bytes) -> list[Post]:
    """The publisher's posts in Steam's answer, newest first. Raises NoticeError if it is
    no such answer. One damaged post is left out."""
    if len(content) > MAX_ANSWER:
        raise NoticeError("Steam's news is implausibly large")
    try:
        found = steam_posts(content)
    except (AttributeError, RecursionError) as error:
        raise NoticeError("Steam's news has another form") from error
    posts = []
    for raw in found:
        try:
            posted, title = raw["date"], plain(raw["title"], MAX_TITLE)
            if type(posted) is not int or not title:
                continue
            day = datetime.fromtimestamp(posted, UTC).date()
            text = raw.get("contents")
            try:
                day = patch_day(title, day)
            except NoticeError:
                pass
            posts.append(Post(posted, day, title, safe_address(raw.get("url")),
                              text if isinstance(text, str) else ""))
        except (KeyError, TypeError, ValueError, OverflowError, OSError, AttributeError):
            continue
    return sorted(posts, key=lambda post: post.posted, reverse=True)[:MAX_POSTS]


def _headings(content: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The new heroes and new seasons that the post's own headings announce."""
    heroes, seasons = [], []
    for kind, value in steam_tokens(content):
        if kind != "p":
            continue
        for line in str(value).split("\n"):
            line = line.strip()
            if len(line) > 120:
                continue
            if found := _NEW_HERO.fullmatch(line):
                names = found["names"]
                if found["with"]:  # "Hero & Artifact": only the hero
                    names = names.split(" & ")[0]
                names = re.split(r" & | and ", names) if found["many"] else [names]
                heroes += [name for part in names if (name := plain(part, MAX_NAME))]
            elif found := _SEASON.fullmatch(line):
                seasons.append(f"{found['mode']} {found['season']}")
    return tuple(dict.fromkeys(heroes))[:6], tuple(dict.fromkeys(seasons))[:6]


def matters(post: Post, heroes: Mapping[str, str]) -> Matters:
    """What the app reads in a post. heroes: the hero ID by `key(name)`."""
    content = post.content
    if len(content) > MAX_CONTENT:
        return Matters(unread=True)
    unread = False
    changed: list[str] = []
    other = False
    try:
        for heading in changed_things(content):
            if hero := heroes.get(key(heading)):
                changed.append(hero)
            else:
                other = True
    except NoticeError:
        unread = True
    new, seasons = _headings(content)
    try:
        said = warfare.read(content, post.title,
                            datetime.fromtimestamp(post.posted, UTC).date())
    except (NoticeError, ValueError, OverflowError):
        said, unread = None, True
    rules, rules_from = (), None
    if said:
        rules = tuple(plain(name, MAX_NAME) for name, _ in said.rules)
        rules_from = said.expected
        unread = unread or bool(said.trouble)
    return Matters(tuple(dict.fromkeys(changed)), other, new, seasons, rules, rules_from, unread)
