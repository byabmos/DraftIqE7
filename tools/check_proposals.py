"""Checks the proposed counters, synergies and compositions before anyone reviews them.

    python tools/check_proposals.py docs/knowledge/proposals.json --heroes <heroes.json>

The hero data is private and never in the repository, so its place is given on the command
line. Without it only the form is checked, and the tool says so. It cannot judge whether a
claim is true: that is the owner's review.
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

MAX_FIELD = 300  # characters; longer texts are hard to review and tempt to copy
SHARED_WORDS = 8  # so many words in a row with a skill or effect text count as copied
SKILL_SOURCE = "Current skill text of "
PUBLISHER = ("onstove.com", "smilegate.com")

FIELDS = {"id", "kind", "heroes", "against", "claim", "why", "limits", "roles", "confidence",
          "trust", "status", "reviewed_on", "season", "checked_on", "sources", "rests_on",
          "history"}
SOURCE_FIELDS = {"name", "url", "seen", "published", "says"}
ROLES = {"opener", "damage dealer", "bruiser", "tank", "support", "debuffer", "crowd control"}
BASES = ({"hero", "skill", "fingerprint"}, {"effect", "fingerprint"})
ONLY_RESULTS = "e7meta"  # its name begins a source of match results
FEWEST = {"counter": 1, "synergy": 2, "composition": 3}
POPULARITY = re.compile(
    r"\b(popular\w*|meta|(?:pick|win|ban|usage|pre-?ban)[ -]?rates?|tier[ -]?lists?|"
    r"(?:often|commonly|frequently|most|widely) (?:picked|used|played|banned))\b", re.IGNORECASE)


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _runs(text: str) -> set[tuple[str, ...]]:
    """Every run of SHARED_WORDS words, whatever the capitals and punctuation."""
    words = re.findall(r"\w+", text.lower())
    return {tuple(words[i:i + SHARED_WORDS]) for i in range(len(words) - SHARED_WORDS + 1)}


class Heroes:
    """What the checks need from the hero data: names, skill and effect texts, word runs."""

    def __init__(self, raw: dict) -> None:
        self.names = {hero["id"]: hero["name"] for hero in raw["heroes"]}
        self.texts = {(hero["id"], skill["slot"]): skill["description"]
                      for hero in raw["heroes"] for skill in hero.get("skills") or ()
                      if skill.get("description")}
        self.effects = {effect["name"]: effect["description"]
                        for effect in raw.get("effects") or () if effect.get("description")}
        self.runs: set[tuple[str, ...]] = set()
        for text in (*self.texts.values(), *self.effects.values()):
            self.runs |= _runs(text)


def _is_day(value: object) -> bool:
    try:
        return isinstance(value, str) and date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _texts(entry: dict) -> Iterator[tuple[str, object]]:
    """Every text we wrote ourselves, with the name of its field."""
    yield "claim", entry["claim"]
    yield "why", entry["why"]
    yield from (("a limit", limit) for limit in entry["limits"])
    for source in entry["sources"]:
        yield "a source name", source["name"]
        yield "what a source says", source["says"]
    yield from (("a note of the history", change["note"]) for change in entry["history"])


def _from_publisher(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return any(host == name or host.endswith("." + name) for name in PUBLISHER)


def _skills(entry: dict) -> list[dict]:
    """What it rests on, without the definitions of effects."""
    return [basis for basis in entry["rests_on"] if "effect" not in basis]


def _evidence(entry: dict) -> Iterator[str]:
    sources, rests_on = entry["sources"], _skills(entry)
    outside = [s for s in sources if not s["name"].startswith(SKILL_SOURCE)]
    if not rests_on:
        yield "names no skill it rests on, so the mechanism is missing"
    if len(sources) - len(outside) < len({basis["hero"] for basis in rests_on}):
        yield "does not cite the skill text of every hero it rests on"
    if not entry["limits"]:
        yield "names no limit"
    written = [s for s in outside if not s["name"].startswith(ONLY_RESULTS)]
    if entry["trust"] == "community" and not written:
        yield "is called community without a guide, note or analysis"
    if not written and entry["confidence"] != "low":
        yield "rests on match results or skill texts alone, so its confidence must be low"
    if entry["trust"] == "official" and not any(_from_publisher(s["url"]) for s in outside):
        yield "is called official without a page of the publisher"
    if entry["trust"] == "uncertain" and entry["confidence"] == "high":
        yield "is uncertain and highly confident at once"
    sentences = [part for part in re.split(r"[.!?;]+(?:\s|$)", entry["why"]) if part.strip()]
    if all(POPULARITY.search(part) for part in sentences):
        yield "gives popularity or results as the only reason"
    if entry["status"] != "proposed" or entry["reviewed_on"] is not None:
        yield "is not a mere proposal; only the owner's review changes that"


def _form(entry: dict) -> Iterator[str]:
    kind, heroes, against = entry["kind"], entry["heroes"], entry["against"]
    if kind not in FEWEST:
        yield "has an unknown kind"
    else:
        if not re.fullmatch(rf"{kind}-[a-z0-9][a-z0-9-]*", entry["id"]):
            yield f"needs an id like {kind}-some-name"
        if not FEWEST[kind] <= len(heroes) <= 5:
            yield f"needs {FEWEST[kind]} to 5 heroes"
        if bool(against) != (kind == "counter"):
            yield "must name opponents if it is a counter, and only then"
    if len({*heroes, *against}) != len(heroes) + len(against):
        yield "names a hero twice"
    if entry["confidence"] not in ("high", "medium", "low"):
        yield "has an unknown confidence"
    if entry["trust"] not in ("official", "community", "uncertain"):
        yield "has an unknown trust label"
    for basis in entry["rests_on"]:
        if set(basis) not in BASES:
            yield "rests on something that is neither a skill nor an effect"
    for roles in entry["roles"].values():
        if not isinstance(roles, list) or not roles or len(set(roles)) != len(roles) \
                or not set(roles) <= ROLES:
            yield "gives a role that is not one of the seven agreed"
    if not {b["hero"] for b in _skills(entry)} | set(entry["roles"]) <= {*heroes, *against}:
        yield "rests on, or gives a role to, a hero it does not name"
    if not _is_day(entry["checked_on"]):
        yield "has no valid day it was checked on"
    if not isinstance(entry["season"], str) or not entry["season"].strip():
        yield "names no season"
    for source in entry["sources"]:
        if set(source) != SOURCE_FIELDS:
            yield "has a source with missing or unknown fields"
        elif urlsplit(source["url"]).scheme != "https" or not urlsplit(source["url"]).hostname:
            yield "has a source without an https address"
        elif not _is_day(source["seen"]) or not (
                source["published"] is None or _is_day(source["published"])):
            yield "has a source without valid dates"
    changes = entry["history"]
    if not changes or changes[0]["change"] != "added" or not all(
            _is_day(change["day"]) for change in changes):
        yield "has a history that does not begin with being added on a day"


def _lengths(entry: dict) -> Iterator[str]:
    for what, text in _texts(entry):
        if not isinstance(text, str) or not text.strip():
            yield f"has an empty text: {what}"
        elif len(text) > MAX_FIELD:
            yield f"has a text over {MAX_FIELD} characters: {what}"


def _against_data(entry: dict, heroes: Heroes) -> Iterator[str]:
    for hero in (*entry["heroes"], *entry["against"]):
        if hero not in heroes.names:
            yield f"names an unknown hero: {hero}"
    named = {source["name"] for source in entry["sources"]}
    for basis in entry["rests_on"]:
        if "effect" in basis:
            text = heroes.effects.get(basis["effect"])
            if text is None:
                yield f"rests on an unknown effect: {basis['effect']}"
            elif fingerprint(text) != basis["fingerprint"]:
                yield f"has a wrong fingerprint: effect {basis['effect']}"
            continue
        text = heroes.texts.get((basis["hero"], basis["skill"]))
        if text is None:
            yield f"rests on an unknown skill: {basis['hero']} skill {basis['skill']}"
        elif fingerprint(text) != basis["fingerprint"]:
            yield f"has a wrong fingerprint: {basis['hero']} skill {basis['skill']}"
        name = heroes.names.get(basis["hero"])
        if name and SKILL_SOURCE + name not in named:
            yield f"does not cite the skill text of {name}"
    for what, text in _texts(entry):
        if isinstance(text, str) and _runs(text) & heroes.runs:
            yield f"repeats {SHARED_WORDS} or more words of a game text: {what}"


def problems(raw: object, heroes: Heroes | None = None) -> list[str]:
    """Everything that is wrong, each with the entry it belongs to."""
    if not isinstance(raw, dict) or set(raw) != {"schema_version", "entries"} \
            or raw["schema_version"] != 1 or not isinstance(raw["entries"], list):
        return ["The file must hold schema_version 1 and a list of entries"]
    found, seen, matters = [], set(), set()
    for place, entry in enumerate(raw["entries"], 1):
        if not isinstance(entry, dict) or set(entry) != FIELDS:
            found.append(f"Entry {place}: has missing or unknown fields")
            continue
        checks: list[Iterable[str]] = [_form(entry), _evidence(entry), _lengths(entry)]
        if heroes is not None:
            checks.append(_against_data(entry, heroes))
        try:
            found += [f"{entry['id']}: {text}" for check in checks for text in check]
            matter = (entry["kind"], frozenset(entry["heroes"]), frozenset(entry["against"]))
        except (AttributeError, KeyError, TypeError, ValueError) as error:
            found.append(f"Entry {place}: is malformed ({type(error).__name__}: {error})")
            continue
        if entry["id"] in seen:
            found.append(f"{entry['id']}: appears twice")
        if matter in matters:
            found.append(f"{entry['id']}: another entry makes the same claim")
        seen.add(entry["id"])
        matters.add(matter)
    return found


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Checks proposed counters and synergies.")
    parser.add_argument("proposals", type=Path)
    parser.add_argument("--heroes", type=Path, help="the hero data collected on this PC")
    chosen = parser.parse_args(arguments)
    raw = json.loads(chosen.proposals.read_text(encoding="utf-8"))
    heroes = None
    if chosen.heroes:
        heroes = Heroes(json.loads(chosen.heroes.read_text(encoding="utf-8")))
    found = problems(raw, heroes)
    for problem in found:
        print(problem)
    if heroes is None:
        print("Hero names, fingerprints and copied words were NOT checked: give --heroes")
    if not found:
        print(f"{len(raw['entries'])} entries are well formed")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
