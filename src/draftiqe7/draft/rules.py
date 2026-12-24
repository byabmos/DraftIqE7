"""Versioned draft rules, each with its evidence.

A rule is enforced only once it is verified, which needs the owner's check in the
game. The publisher's own text makes a rule official, not verified. Until it is
verified, breaking it gives a warning, so a real draft can always be entered.

A released rule set is never edited, because saved drafts name the one they used.
Corrections are added to the file as a new version.
"""

import copy
import json
from dataclasses import dataclass, replace
from datetime import date
from enum import StrEnum
from pathlib import Path

RULES_FILE = Path(__file__).resolve().parent / "draft_rules.json"
SCHEMA_VERSION = 1
FIRST, SECOND = "first", "second"
CHECKED_BY = ("recording", "statement")  # of a match in the game, or the owner's own words


class RulesError(ValueError):
    """The rules file is damaged, incomplete or from a newer app."""


class Trust(StrEnum):
    """Most certain first."""

    VERIFIED = "verified"  # the owner checked it in the game
    OFFICIAL = "official"  # stated by the publisher, not yet checked in the game
    COMMUNITY = "community"  # several outside sources agree
    UNCERTAIN = "uncertain"  # sources disagree, or there is only one
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Evidence:
    name: str
    url: str
    seen: date
    official: bool = False  # the publisher's own words, even if read in a copy
    published: date | None = None  # None if the source gives no date


@dataclass(frozen=True)
class Check:
    """How the owner confirmed a rule in the game. Kept apart from the sources."""

    by: str  # one of CHECKED_BY
    day: date
    shows: str


@dataclass(frozen=True)
class Rule:
    name: str
    value: object  # None means unknown
    trust: Trust
    sources: tuple[Evidence, ...]
    confirmed: date | None = None  # when the owner checked it in the game
    checks: tuple[Check, ...] = ()  # and how

    @property
    def enforced(self) -> bool:
        return self.trust is Trust.VERIFIED


def _whole(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def _pick_order(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    if not all(isinstance(turn, list) and len(turn) == 2 and turn[0] in (FIRST, SECOND)
               and _whole(turn[1], 1, 5) for turn in value):
        return False
    counts = {side: sum(n for who, n in value if who == side) for side in (FIRST, SECOND)}
    return value[0][0] == FIRST and counts[FIRST] == counts[SECOND]


def _flag(value: object) -> bool:
    return type(value) is bool


# Every rule the engine needs, and what a sensible value looks like.
_CHECKS = {
    "pre_bans_champion_up": lambda v: _whole(v, 0, 5),
    "pre_bans_below_champion": lambda v: _whole(v, 0, 5),
    "pre_bans_may_match": _flag,
    "pre_banned_unavailable": _flag,
    "pick_order": _pick_order,
    "same_hero_both_sides": _flag,
    "final_bans": lambda v: _whole(v, 0, 4),
    "protected_picks": lambda v: isinstance(v, list) and all(_whole(n, 1, 5) for n in v),
    "season_banned_heroes": lambda v: isinstance(v, list) and all(
        isinstance(hero, str) and hero for hero in v),
}
# The order of picks also says how many there are, so a draft needs it.
_REQUIRED = frozenset({"pick_order"})


@dataclass(frozen=True)
class RuleSet:
    version: str
    leagues: tuple[str, ...]  # highest first
    rules: dict[str, Rule]

    def __getitem__(self, name: str) -> Rule:
        return self.rules[name]

    @property
    def order(self) -> tuple[str, ...]:
        """Who makes each single pick, for example first, second, second, first."""
        return tuple(who for who, count in self["pick_order"].value for _ in range(count))

    @property
    def team_size(self) -> int:
        return len(self.order) // 2

    def pre_bans(self, league: str | None) -> Rule:
        """The rule for this league. Without one, the less certain of the two."""
        high, low = self["pre_bans_champion_up"], self["pre_bans_below_champion"]
        if league is None:
            if high.value == low.value:
                return min(high, low, key=lambda rule: list(Trust)[::-1].index(rule.trust))
            return replace(low, value=None, trust=Trust.UNKNOWN)
        if league not in self.leagues:
            raise RulesError(f"Unknown league: {league}")
        return high if self.leagues.index(league) <= self.leagues.index("champion") else low


def _text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RulesError(f"{what} is missing")
    return value


def _day(value: object, what: str) -> date:
    try:
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as error:
        raise RulesError(f"{what} is not a date") from error


def _rule(name: str, raw: object) -> Rule:
    if not isinstance(raw, dict) or raw.keys() - {"checks"} != {
        "value", "trust", "sources", "confirmed"
    }:
        raise RulesError(f"Rule {name} has the wrong fields")
    try:
        trust = Trust(raw["trust"])
    except ValueError as error:
        raise RulesError(f"Rule {name} has an unknown trust level") from error
    value = raw["value"]
    if value is None:
        if trust is not Trust.UNKNOWN or name in _REQUIRED:
            raise RulesError(f"Rule {name} needs a value")
    elif trust is Trust.UNKNOWN or not _CHECKS[name](value):
        raise RulesError(f"Rule {name} has an impossible value")
    if not isinstance(raw["sources"], list) or not raw["sources"]:
        raise RulesError(f"Rule {name} names no source")
    sources = []
    for item in raw["sources"]:
        if not isinstance(item, dict):
            raise RulesError(f"Rule {name} has a damaged source")
        official, published = item.get("official", False), item.get("published")
        if type(official) is not bool:
            raise RulesError(f"Rule {name} does not say whether a source is official")
        sources.append(Evidence(
            _text(item.get("name"), f"A source name of {name}"),
            _text(item.get("url"), f"A source address of {name}"),
            _day(item.get("seen"), f"A source date of {name}"),
            official,
            None if published is None else _day(published, f"A publishing date of {name}")))
    if trust is Trust.OFFICIAL and not any(source.official for source in sources):
        raise RulesError(f"Rule {name} is called official without an official source")
    confirmed = None
    if raw["confirmed"] is not None:
        confirmed = _day(raw["confirmed"], f"The check of {name}")
    checks = _checks(name, raw.get("checks", []))
    # Being verified and having been checked by the owner are the same thing.
    if not (trust is Trust.VERIFIED) == (confirmed is not None) == bool(checks):
        raise RulesError(f"Rule {name} is verified without the owner's check, or the reverse")
    return Rule(name, value, trust, tuple(sources), confirmed, checks)


def _checks(name: str, raw: object) -> tuple[Check, ...]:
    if not isinstance(raw, list):
        raise RulesError(f"The checks of {name} are damaged")
    found = []
    for item in raw:
        if not isinstance(item, dict) or item.get("by") not in CHECKED_BY:
            raise RulesError(f"A check of {name} does not say how it was made")
        found.append(Check(item["by"], _day(item.get("day"), f"The day of a check of {name}"),
                           _text(item.get("shows"), f"What a check of {name} shows")))
    return tuple(found)


def parse_rules(raw: object) -> dict[str, RuleSet]:
    """All rule sets by version. One error refuses the whole file."""
    if not isinstance(raw, dict) or raw.get("schema_version") != SCHEMA_VERSION:
        raise RulesError("Unsupported draft rules format")
    found: dict[str, RuleSet] = {}
    entries = raw.get("rulesets")
    if not isinstance(entries, list) or not entries:
        raise RulesError("There are no draft rules")
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("rules"), dict):
            raise RulesError("A rule set is damaged")
        version = _text(entry.get("version"), "A rules version")
        if version in found:
            raise RulesError(f"Rules version {version} appears twice")
        if entry["rules"].keys() != _CHECKS.keys():
            different = ", ".join(sorted(entry["rules"].keys() ^ _CHECKS.keys()))
            raise RulesError(f"Rules {version} are missing or unknown: {different}")
        leagues = entry.get("leagues")
        if not isinstance(leagues, list) or len(set(map(str, leagues))) != len(leagues) or (
            "champion" not in leagues
        ):
            raise RulesError(f"Rules {version} have no usable list of leagues")
        found[version] = RuleSet(
            version, tuple(_text(league, "A league") for league in leagues),
            {name: _rule(name, rule) for name, rule in entry["rules"].items()})
    return found


def with_confirmed(raw: dict, checks: dict[str, list[dict]], version: str) -> dict:
    """The rules file with a new version in which the owner has confirmed these rules.

    `checks` says for each rule how: see Check. Every other rule keeps its trust.

    Confirmed rules are enforced for every draft begun afterwards. The versions already
    there stay as they are, and so do the drafts that name them. This writes nothing:
    the result is reviewed and released like any other change to the rules.
    """
    known = parse_rules(raw)
    if version in known:
        raise RulesError(f"Rules version {version} exists already and is never edited")
    result = copy.deepcopy(raw)
    entry = copy.deepcopy(result["rulesets"][-1])
    entry["version"] = version
    if not checks or not checks.keys() <= entry["rules"].keys() or not all(checks.values()):
        raise RulesError("Name the rules that were confirmed, and how")
    for name, made in checks.items():
        entry["rules"][name].update(
            trust=Trust.VERIFIED.value, confirmed=max(check["day"] for check in made),
            checks=copy.deepcopy(made))
    result["rulesets"].append(entry)
    parse_rules(result)  # refuses, for example, confirming a rule whose value is unknown
    return result


def load_rules(path: Path = RULES_FILE) -> dict[str, RuleSet]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise RulesError("The draft rules could not be read") from error
    return parse_rules(raw)


def current_rules(path: Path = RULES_FILE) -> RuleSet:
    """The newest rules: the last in the file."""
    return list(load_rules(path).values())[-1]
