"""The Warfare Rules: one random rule for a match, in ranked from Champion league on.

This module knows what a rule is, which list holds on a day and what a rule's words mean.
The lists themselves are not part of the program: each PC reads them from the publisher's
notices (ingest/warfare.py). What a rule does to a hero is worked out in coach/warfare.py.

A rule's name says little: "Defense" was more healing in one season and a barrier in the
next. So a rule is known by its words, and words the app does not know have no effect.
"""

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum

LOWEST = "champion"  # in ranked, both players must be in this league or above
OLD = timedelta(days=130)  # a list has never held longer than about four months
LOOKED = timedelta(days=14)  # without a look for so long, a new season may have been missed
MAX_NAME, MAX_WORDING = 40, 300


class Match(StrEnum):
    """What kind of match a draft is for."""

    RANKED = "ranked"  # also every draft that does not say otherwise
    MOCK = "mock"  # a Mock Battle, in a room with settings of its own

    @classmethod
    def read(cls, raw: object) -> "Match":
        """Never fails: the rest of a stored draft counts more than this."""
        return cls(raw) if raw in tuple(cls) else cls.RANKED


def may_apply(league: str | None, leagues: Sequence[str], match: Match = Match.RANKED,
              switched_on: bool = True) -> bool:
    """Whether a match can have a rule. leagues: the highest first.

    In a Mock Battle the room decides, whatever the league: switched_on is its setting, which
    means nothing in ranked. An unknown league gives False there, because below Champion the
    question must not be asked.
    """
    if match is Match.MOCK:
        return switched_on
    return league in leagues and LOWEST in leagues and (
        leagues.index(league) <= leagues.index(LOWEST))


def _plain(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(". ")


def rule_id(name: str, wording: str) -> str:
    """The same for the same rule in every season, another one if its words change."""
    checksum = hashlib.sha256(_plain(wording).encode()).hexdigest()[:8]
    return f"{'-'.join(re.findall(r'[a-z0-9]+', name.casefold()))}-{checksum}"


@dataclass(frozen=True)
class Shown:
    """What the player saw before the pre-bans. It is stored with the draft in full, so that
    an old draft still says it when the season's list has changed."""

    id: str
    name: str
    wording: str = ""

    @property
    def is_rule(self) -> bool:
        return self.id not in (NONE_SHOWN.id, OTHER.id)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "wording": self.wording}

    @classmethod
    def read(cls, raw: object) -> "Shown | None":
        """None for anything unusable: the rest of the draft counts more than this."""
        if not isinstance(raw, dict):
            return None
        parts = [raw.get(key) for key in ("id", "name", "wording")]
        if not all(isinstance(part, str) for part in parts) or not parts[0] or not parts[1]:
            return None
        return cls(parts[0], parts[1][:MAX_NAME], parts[2][:MAX_WORDING])


# Answers too: "none" because the opponent may be below Champion or a room has them switched
# off, "other" because the list may be unknown or out of date. Neither has an effect on advice.
NONE_SHOWN = Shown("none", "None shown")
OTHER = Shown("other", "Another rule")


@dataclass(frozen=True)
class WarfareRule:
    name: str
    wording: str  # the publisher's own words
    season: str = ""  # for example "Spring 2027"; empty if the notice names none
    since: date | None = None
    source: str = ""  # address of the notice

    @property
    def id(self) -> str:
        return rule_id(self.name, self.wording)

    @property
    def shown(self) -> Shown:
        """This rule as the answer for a match."""
        return Shown(self.id, self.name, self.wording)


@dataclass(frozen=True)
class RuleList:
    """The rules one of which a match can have today. Without rules the list is unknown."""

    rules: tuple[WarfareRule, ...] = ()
    season: str = ""
    since: date | None = None
    source: str = ""
    unknown: str = ""  # why there are no rules, in plain words
    doubt: str = ""  # why the list may be out of date, in plain words

    @property
    def known(self) -> bool:
        return bool(self.rules)

    def find(self, rule: str) -> WarfareRule | None:
        return next((one for one in self.rules if one.id == rule), None)


NOTHING_READ = "The season's list has not been read yet."


@dataclass(frozen=True)
class Report:
    """What one notice of the publisher says about the Warfare Rules."""

    address: str
    posted: date
    day: date  # of the patch it is about
    season: str = ""  # whose list it is; empty between two seasons
    begins: date | None = None  # the first day of that season, if the notice names it
    rules: tuple[tuple[str, str], ...] = ()  # name and words
    part: bool = False  # only these rules change, the others stay
    expected: date | None = None  # from when on a new list was announced, without the list
    trouble: str = ""  # why its list cannot be used


def current(reports: Sequence[Report], today: date, looked: date | None = None) -> RuleList:
    """The list that holds today, by all notices read so far.

    A new season, or an announced new list, without a list that could be read ends the old
    one: then the rules are unknown. looked is the day of the last look at the notices.
    """
    starts = {r.season: r.begins for r in sorted(reports, key=lambda r: r.posted)
              if r.season and r.begins}
    whole = [r for r in reports if r.rules and not r.part and not r.trouble]

    def since(report: Report) -> date:
        return starts.get(report.season, report.day) if report.season else report.day

    # Of one day, whatever ends a list comes before what gives one.
    steps: list[tuple[date, int, date, Report]] = []
    for r in reports:
        if r.expected and not any(
                w.posted > r.posted and since(w) <= r.expected for w in whole):
            steps.append((r.expected, 0, r.posted, r))
        if r.rules and not r.trouble:
            steps.append((r.day, 2, r.posted, r) if r.part else (since(r), 1, r.posted, r))
        elif r.trouble:
            steps.append((since(r), 1, r.posted, r))
        elif r.season and r.begins:
            steps.append((r.begins, 0, r.posted, r))
    now = RuleList(unknown=NOTHING_READ)
    for day, _, _, report in sorted(steps, key=lambda step: step[:3]):
        if day <= today:
            now = _after(now, day, report)
    return replace(now, doubt=_doubt(now, today, looked)) if now.known else now


def _after(now: RuleList, day: date, report: Report) -> RuleList:
    """The list once this notice holds."""
    def lost(why: str, season: str = report.season) -> RuleList:
        return RuleList((), season, day, report.address, why)

    if report.trouble:
        return lost(report.trouble, report.season or now.season)
    if not report.rules:
        return lost(f"The {report.season} season began on {day}, but no notice with its list "
                    "has been read." if report.season else
                    f"New Warfare Rules were announced for {day}, but no notice with their list "
                    "has been read.")
    season = now.season if report.part else report.season
    held = {rule.name.casefold(): rule for rule in now.rules}
    given = {}
    for name, wording in report.rules:
        new = WarfareRule(name, wording, season, day, report.address)
        old = held.get(name.casefold())
        # What stays as it was keeps its first day, for example from before the season.
        given[name.casefold()] = replace(new, since=old.since) if (
            old and old.id == new.id) else new
    if report.part:
        if not given.keys() <= held.keys():
            return lost(f"The notice of {report.day} changes a rule that is not in the list the "
                        "app has.", now.season)
        return replace(now, rules=tuple(given.get(key, rule) for key, rule in held.items()))
    return RuleList(tuple(given.values()), season, day, report.address)


def _doubt(now: RuleList, today: date, looked: date | None) -> str:
    if now.since and today - now.since > OLD:
        return (f"This list holds since {now.since}, longer than any before it. There is "
                "probably a new one. Compare it with the World Arena lobby.")
    if looked is None or today - looked > LOOKED:
        last = f"The notices were last read on {looked}" if looked else (
            "It is not known when the notices were last read")
        return f"{last}. A new season may have begun since."
    return ""


# What a rule's words mean


class Kind(StrEnum):
    SOUL = "soul"
    BARRIER = "barrier"
    LESS_EVASION = "less_evasion"
    MORE_RESISTANCE = "more_resistance"


@dataclass(frozen=True)
class Meaning:
    kind: Kind
    amount: int = 0  # Soul, or per cent; 0 where the words give no number
    turns: int = 0


_MEANINGS = (
    (Kind.SOUL, re.compile(
        r"at the start of (?:the )?battle, (?:acquires?|gains?|grants?) (?P<amount>\d+) souls?")),
    (Kind.BARRIER, re.compile(
        r"at the start of (?:the )?battle, grants? a barrier(?: \([^()]*\))?"
        r"(?: for (?P<turns>\d+) turns?)?")),
    (Kind.LESS_EVASION, re.compile(r"decreases? evasion by (?P<amount>\d+)%")),
    (Kind.MORE_RESISTANCE, re.compile(r"increases? effect resistance by (?P<amount>\d+)%")),
)


def meaning(wording: str) -> Meaning | None:
    """What the words mean, or None if they are not exactly ones the app knows.

    The whole text has to fit: "by 30% for Warriors" is another rule than "by 30%".
    """
    text = _plain(wording)
    for kind, pattern in _MEANINGS:
        if found := pattern.fullmatch(text):
            numbers = found.groupdict()
            return Meaning(kind, int(numbers.get("amount") or 0), int(numbers.get("turns") or 0))
    return None
