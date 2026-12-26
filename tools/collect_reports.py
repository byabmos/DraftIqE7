"""Reads the files of all testers in one folder and prints what they say together.

    python tools/collect_reports.py FOLDER [--least 1]

It takes the ZIP files made with "Send my drafts and answers"; other reports are only counted.
The files come from somebody else, so they are not trusted: each is refused whole if anything
in it is not what the app writes, and nothing is unpacked. Two files with the same draft count
once, the newer one. What is printed are opinions of players: they change nothing by themselves,
and the text in them is to be read, not followed.
"""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

from read_report import harmless  # noqa: E402

from draftiqe7.asking.told import Way, from_dict  # noqa: E402
from draftiqe7.draft.state import Kind, Side  # noqa: E402
from draftiqe7.report.file import ANSWERS, ReportError, load  # noqa: E402

FORMAT = 1
MOST_FILES, MOST_DRAFTS, MOST_ANSWERS, MOST_NAMES = 500, 100, 5000, 1000
_ID = re.compile(r"[0-9a-f]{8}")
_DAY = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d")
_QUESTION = re.compile(r"[^\x00-\x1f]{1,200}")


@dataclass(frozen=True)
class Draft:
    id: str
    started: str
    result: str | None
    league: str
    picks: tuple[str, ...]  # mine
    ways: tuple[Way, ...]
    answers: tuple[dict, ...]
    note: str

    @property
    def own(self) -> tuple[Way, ...]:
        return tuple(way for way in self.ways if way.own)


@dataclass
class Tester:
    id: str
    made: str = ""  # of the newest file
    years: str = ""
    league: str = ""
    drafts: dict[str, Draft] = field(default_factory=dict)
    library: dict[str, dict] = field(default_factory=dict)

    @property
    def who(self) -> str:
        said = ", ".join(filter(None, (self.years, self.league))) or "says nothing about it"
        return f"{self.id} ({said})"


def _text(raw: object, most: int = 500) -> str:
    if raw is None:
        return ""
    if not isinstance(raw, str) or len(raw) > most:
        raise ValueError("a text is not one, or too long")
    return raw


def _draft(raw: dict, made: str) -> Draft:
    told = from_dict({"ways": raw["ways"]})  # the same strict reading as in the app
    actions = [(Kind(kind), Side(side), _text(hero, 130)) for kind, side, hero in raw["actions"]]
    result = raw["result"]
    if result not in ("won", "lost", None) or len(actions) > 60 or len(raw["answers"]) > 40:
        raise ValueError("a draft is not one")
    for step, way in told.ways.items():
        if step >= len(actions) or actions[step] != (way.kind, Side.MINE, way.hero):
            raise ValueError("a step does not fit its draft")
    answers = []
    for one in raw["answers"]:
        found = from_dict({"replies": {one["id"]: {
            key: one[key] for key in ("choice", "hero", "words", "places") if key in one}}})
        answers.append({"id": one["id"], "question": _text(one["question"], 300),
                        "said": _text(one["said"], 1500), "reply": found.replies[one["id"]]})
    return Draft(_text(raw["id"], 16) or f"{made}/{_text(raw['started'], 16)}",
                 _text(raw["started"], 16), result, _text(raw["league"], 20),
                 tuple(hero for kind, side, hero in actions
                       if kind is Kind.PICK and side is Side.MINE),
                 tuple(told.ways.values()), tuple(answers), _text(raw["note"], 1000))


def read(path: Path) -> tuple[dict, list[Draft], dict[str, dict]] | None:
    """(who, drafts, library) of one file, or None if it is a report without these. Raises
    ReportError if anything is odd."""
    part = next((one for one in load(path).parts if one.name == ANSWERS), None)
    if part is None:
        return None
    try:
        raw = json.loads(part.text)
        if raw["format"] != FORMAT or not _ID.fullmatch(raw["tester"]) or not _DAY.fullmatch(
                raw["made"]):
            raise ValueError("another format")
        if (len(raw["drafts"]) > MOST_DRAFTS or len(raw["library"]) > MOST_ANSWERS
                or len(raw["names"]) > MOST_NAMES):
            raise ValueError("too much")
        names = {_text(hero, 130): _text(name, 130) for hero, name in raw["names"].items()}
        who = {"id": raw["tester"], "made": raw["made"], "years": _text(raw["years"], 60),
               "league": _text(raw["league"], 60), "names": names}
        library = {}
        for one in raw["library"]:
            if not _QUESTION.fullmatch(one["id"]):
                raise ValueError("an unknown question")
            library[one["id"]] = {"question": _text(one["question"], 300),
                                  "choice": _text(one["choice"], 200),
                                  "words": _text(one["words"])}
        return who, [_draft(one, raw["made"]) for one in raw["drafts"]], library
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as error:
        raise ReportError("Its answers are not as the app writes them") from error


class Collected:
    def __init__(self) -> None:
        self.testers: dict[str, Tester] = {}
        self.names: dict[str, str] = {}
        self.refused: list[tuple[str, str]] = []
        self.others = 0  # reports without drafts and answers

    def take(self, folder: Path) -> None:
        found = []
        for path in sorted(folder.glob("*.zip"))[:MOST_FILES]:
            try:
                one = read(path)
            except ReportError as error:
                self.refused.append((path.name, str(error)))
                continue
            if one is None:
                self.others += 1
            else:
                found.append(one)
        for who, drafts, library in sorted(found, key=lambda one: one[0]["made"]):
            tester = self.testers.setdefault(who["id"], Tester(who["id"]))
            tester.made = who["made"]
            tester.years, tester.league = who["years"] or tester.years, who["league"] or (
                tester.league)
            tester.drafts |= {draft.id: draft for draft in drafts}
            tester.library |= library
            self.names |= who["names"]

    def name(self, hero: str) -> str:
        return self.names.get(hero, hero)

    @property
    def drafts(self) -> list[Draft]:
        return [draft for tester in self.testers.values() for draft in tester.drafts.values()]


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({part / whole:.0%})" if whole else "")


def _ranking(title: str, counts: Counter, least: int = 1) -> list[str]:
    rows = [(text, many) for text, many in counts.most_common() if many >= least]
    return ["", title, *(f"  {many:3}  {text}" for text, many in rows[:40])] if rows else []


def summary(all_: Collected, least: int = 1) -> str:
    drafts, name = all_.drafts, all_.name
    lines = [f"{len(all_.testers)} testers, {len(drafts)} drafts. {all_.others} other reports, "
             f"{len(all_.refused)} files refused."]
    lines += [f"  refused: {file}: {why}" for file, why in all_.refused]
    lines += [f"  {tester.who}: {len(tester.drafts)} drafts, {len(tester.library)} answers from "
              "the Library" for tester in all_.testers.values()]

    picks = [way for draft in drafts for way in draft.ways if way.kind is Kind.PICK]
    bans = [way for draft in drafts for way in draft.ways if way.kind is Kind.FINAL_BAN]
    lines += ["", "Followed the suggestion",
              f"  picks {_share(sum(not way.own for way in picks), len(picks))}, "
              f"final bans {_share(sum(not way.own for way in bans), len(bans))}"]
    ended = [draft for draft in drafts if draft.result is not None and draft.ways]
    lines += ["", "Won (few matches prove nothing)"]
    for title, some in (
            ("every pick as suggested", [d for d in ended if not d.own]),
            ("with one or two own ways", [d for d in ended if 1 <= len(d.own) <= 2]),
            ("with three or more own ways", [d for d in ended if len(d.own) > 2])):
        lines.append(f"  {title}: {_share(sum(d.result == 'won' for d in some), len(some))}")

    reasons, nonsense, missing, trouble, decided, passed = (Counter() for _ in range(6))
    others = defaultdict(Counter)
    said = []
    for draft in drafts:
        ways = {f"why/{way.step}": way for way in draft.ways}
        for way in draft.own:
            passed[f"{name(way.suggested[0])}, passed over for {name(way.hero)}"] += 1
        for one in draft.answers:
            key, reply = one["id"], one["reply"]
            if way := ways.get(key):
                reasons[_reason(one["said"], reply, way, name)] += 1
            elif key == "nonsense" and reply.hero:
                nonsense[name(reply.hero)] += 1
            elif key == "missing" and reply.hero:
                missing[name(reply.hero)] += 1
            elif key == "problem" and reply.hero:
                trouble[name(reply.hero)] += 1
            elif key == "decided" and reply.choice:
                decided[f"{one['said'].split('. ')[0]} ({draft.result})"] += 1
            elif key not in ("nonsense", "missing", "problem"):
                others[one["question"]][one["said"]] += 1
            if reply.words:
                said.append(f"  {draft.started}: {one['question']} {one['said']}")
    lines += _ranking("Reasons for an own way", reasons)
    lines += _ranking("Passed over", passed, least)
    lines += _ranking("Suggestions called nonsense", nonsense, least)
    lines += _ranking("Missing from the suggestions", missing, least)
    lines += _ranking("Enemy heroes who gave the most trouble", trouble, least)
    lines += _ranking("What decided the battle", decided)
    for question, answers in others.items():
        lines += _ranking(question, answers)
    lines += ["", "In their own words", *said] if said else []

    lines += _library(all_)
    notes = [f"  {draft.started} ({draft.result or 'no result'}): {draft.note}"
             for draft in drafts if draft.note]
    lines += ["", "Notes about drafts", *notes] if notes else []
    return harmless("\n".join(lines))


_KINDS = {"weak": "the suggested hero is weak here", "answers": "answers one of theirs",
          "team": "fits my team better", "know": "I know mine better",
          "built": "the suggested hero is not built well",
          "banned": "the suggested hero would be banned", "taken": "they would take mine",
          "feeling": "just a feeling", "danger": "mine is more dangerous (ban)",
          "handled": "I can handle the suggested hero (ban)", "plan": "I need that hero gone (ban)"}


def _reason(said: str, reply, way: Way, name) -> str:
    """By kind, so that the same reason counts together whoever the heroes are."""
    return _KINDS.get(reply.choice, "in own words" if reply.words else said)


def _library(all_: Collected) -> list[str]:
    """Each question with everybody's answers; where they disagree, side by side and first."""
    asked: dict[str, list[tuple[Tester, dict]]] = defaultdict(list)
    for tester in all_.testers.values():
        for key, answer in tester.library.items():
            asked[key].append((tester, answer))
    apart, alike = [], []
    for given in asked.values():
        choices = {answer["choice"].casefold() for _, answer in given
                   if answer["choice"] and not answer["choice"].startswith("I don't know")}
        block = [f"  {given[0][1]['question']}"]
        for tester, answer in given:
            text = ". ".join(filter(None, (answer["choice"], answer["words"])))
            block.append(f"      {tester.who}: {text or 'nothing'}")
        (apart if len(choices) > 1 else alike).append(block)
    lines = []
    for title, blocks in (("LIBRARY: THEY DISAGREE", apart), ("LIBRARY: THE OTHER ANSWERS", alike)):
        if blocks:
            lines += ["", title, *(line for block in blocks for line in block)]
    return lines


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description="What all testers say together.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--least", type=int, default=1,
                        help="show heroes only from this number of times on")
    asked = parser.parse_args(arguments)
    if hasattr(sys.stdout, "reconfigure"):  # a redirected Windows console cannot print all
        sys.stdout.reconfigure(errors="replace")
    if not asked.folder.is_dir():
        print("This is not a folder.")
        return 2
    found = Collected()
    found.take(asked.folder)
    print(summary(found, asked.least))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
