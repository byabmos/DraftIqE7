"""Statistics of real RTA matches: what a snapshot holds, and the checks it must pass.

A separate layer from hero facts. A snapshot covers one season, one group of
players and one period; snapshots are never added together, because their matches
and player levels differ. See docs/statistics.md.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import NamedTuple

from draftiqe7.models.hero import CatalogError

LEAGUES = ("bronze", "silver", "gold", "master", "challenger", "champion", "warlord",
           "emperor", "legend")  # lowest first
TOP = "top"  # the best players of every server; never a stand-in for a league
GROUPS = (TOP, *LEAGUES)

_HERO = re.compile(r"[a-z0-9]{1,30}:[a-z0-9_.-]{1,100}")
_CODE = re.compile(r"[a-z0-9_]{1,60}")
MAX_HEROES = 5000  # a sanity limit, as for hero data
MAX_COUNT = 10**9  # no season has as many matches; larger numbers cannot be calculated with
_MAX_TEXT = 200


class HeroRecord(NamedTuple):
    """Counted matches of one hero."""

    picked: int  # drafts in which either side picked the hero
    played: int  # of those, not banned afterwards
    won: int
    banned: int  # picked and then banned
    prebanned: int  # drafts in which either side pre-banned the hero
    first: int  # taken as the very first pick


class HeroRates(NamedTuple):
    """Shares from 0 to 1 as published, without any number of matches."""

    pick: float
    win: float
    ban: float


class Meeting(NamedTuple):
    """A hero together with, or against, another one."""

    games: int
    win: float  # share won by the hero this is listed under
    gap: float  # win minus what both heroes' own win rates let expect


class Worn(NamedTuple):
    """What a hero wore. Only the most common choices are published."""

    known: int  # teams for which it is known
    choices: tuple[tuple[tuple[str, ...], int], ...]  # codes and teams, most common first


class Named(NamedTuple):
    """Heroes a source names beside this one without giving any figure."""

    good_with: tuple[str, ...]
    weak_against: tuple[str, ...]


@dataclass(frozen=True)
class StatsSnapshot:
    source: str
    season: str  # its name
    players: str  # whose matches these are, in words
    since: date
    until: date  # the last day covered
    battles: int | None  # None: the source does not say
    heroes: Mapping[str, HeroRecord] | Mapping[str, HeroRates]  # by hero ID
    group: str = TOP
    season_code: str = "season"  # stable, unlike the name
    partners: Mapping[str, Mapping[str, Meeting]] = field(default_factory=dict)
    enemies: Mapping[str, Mapping[str, Meeting]] = field(default_factory=dict)
    sets: Mapping[str, Worn] = field(default_factory=dict)
    artifacts: Mapping[str, Worn] = field(default_factory=dict)
    names: Mapping[str, str] = field(default_factory=dict)  # of sets and artifacts, by code
    named: Mapping[str, Named] = field(default_factory=dict)
    # When the source says it made these figures, exactly as written: it names no time zone,
    # so none is assumed. None: the source gives no time of day.
    stamp: datetime | None = None

    @property
    def counted(self) -> bool:
        return self.battles is not None


def _whole(*numbers: object) -> bool:
    return all(type(number) is int and 0 <= number <= MAX_COUNT for number in numbers)


def _share(*numbers: object) -> bool:
    # Also refuses "not a number", for which every comparison is false.
    return all(type(number) in (int, float) and 0 <= number <= 1 for number in numbers)


def _text(*texts: object) -> bool:
    return all(isinstance(text, str) and 0 < len(text) <= _MAX_TEXT and text.isprintable()
               for text in texts)


def _heroes(ids) -> bool:
    return all(isinstance(hero, str) and _HERO.fullmatch(hero) for hero in ids)


def _check_record(hero: str, r: HeroRecord, battles: int) -> None:
    if not _whole(*r):
        raise CatalogError(f"Statistics of {hero} are not whole numbers")
    if r.won > r.played or r.played + r.banned != r.picked or r.first > r.picked:
        raise CatalogError(f"Statistics of {hero} contradict each other")
    # A hero can be on one side only, and a hero pre-banned by both sides counts once.
    if max(r.picked, r.prebanned) > battles:
        raise CatalogError(f"Statistics of {hero} exceed the number of battles")


def _check_meetings(kind: str, table: Mapping[str, Mapping[str, Meeting]], battles: int) -> None:
    if not _heroes(table):
        raise CatalogError(f"Statistics of {kind} have a wrong hero ID")
    for hero, row in table.items():
        if not _heroes(row) or hero in row:
            raise CatalogError(f"Statistics of {kind} of {hero} name a wrong hero")
        for m in row.values():
            if not _whole(m.games) or not 0 < m.games <= battles or not _share(m.win) \
                    or type(m.gap) not in (int, float) or not -1 <= m.gap <= 1:
                raise CatalogError(f"Statistics of {kind} of {hero} are impossible")


def _check_worn(kind: str, table: Mapping[str, Worn], battles: int) -> None:
    if not _heroes(table):
        raise CatalogError(f"Statistics of {kind} have a wrong hero ID")
    for hero, worn in table.items():
        counts = [number for _, number in worn.choices]
        if not _whole(worn.known, *counts) or worn.known > battles \
                or sum(counts) > worn.known:
            raise CatalogError(f"Statistics of {kind} of {hero} are impossible")
        if not all(codes and all(isinstance(c, str) and _CODE.fullmatch(c) for c in codes)
                   for codes, _ in worn.choices):
            raise CatalogError(f"Statistics of {kind} of {hero} name something wrong")


def check(snapshot: StatsSnapshot) -> StatsSnapshot:
    """Refuse a snapshot whose numbers cannot be true.

    Heroes missing from the hero data are allowed: a new hero may appear in matches
    before the hero data has caught up.
    """
    s = snapshot
    if not _text(s.source, s.season, s.players):
        raise CatalogError("Statistics must name their source, season and players")
    if s.group not in GROUPS or not _CODE.fullmatch(s.season_code):
        raise CatalogError("Statistics name an unknown league or season")
    if s.stamp is not None and (not isinstance(s.stamp, datetime) or s.stamp.tzinfo is not None
                                or s.stamp.date() != s.until):
        raise CatalogError("Statistics have an impossible time")
    if s.since > s.until or s.battles is not None and (not _whole(s.battles) or not s.battles):
        raise CatalogError("Statistics have an impossible period or size")
    if not s.heroes or len(s.heroes) > MAX_HEROES or not _heroes(s.heroes):
        raise CatalogError("Statistics have no heroes, too many, or a wrong hero ID")
    if s.battles is None:
        if s.partners or s.enemies or s.sets or s.artifacts:
            raise CatalogError("Statistics without a number of matches cannot have counts")
        for hero, rates in s.heroes.items():
            if not isinstance(rates, HeroRates) or not _share(*rates):
                raise CatalogError(f"Statistics of {hero} are not shares")
    else:
        for hero, record in s.heroes.items():
            if not isinstance(record, HeroRecord):
                raise CatalogError(f"Statistics of {hero} are not counts")
            _check_record(hero, record, s.battles)
        _check_meetings("partners", s.partners, s.battles)
        _check_meetings("enemies", s.enemies, s.battles)
        _check_worn("sets", s.sets, s.battles)
        _check_worn("artifacts", s.artifacts, s.battles)
    if not all(_CODE.fullmatch(code) and _text(name) for code, name in s.names.items()):
        raise CatalogError("Statistics have a wrong name of a set or artifact")
    if not _heroes(s.named) or not all(_heroes(side) for n in s.named.values() for side in n):
        raise CatalogError("Statistics name a wrong hero")
    return s
