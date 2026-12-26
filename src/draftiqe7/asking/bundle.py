"""Everything a player has said, as one file: drafts with what was suggested, own ways,
answers, notes and results, and the answers from the Library.

It is one dictionary, cleaned text by text, and the readable text is made from that very
dictionary, so the two say the same. tools/collect_reports.py reads the dictionary again.
"""

import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from draftiqe7 import __version__, edition
from draftiqe7.asking.after import every, in_words
from draftiqe7.asking.told import Told
from draftiqe7.draft.outcome import ANSWERS, usable
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.draft.warfare import Match
from draftiqe7.tester.questions import ABOUT_YOU, LEAGUE, YEARS, Answer

FORMAT = 1
MOST_DRAFTS = 30  # in one file, the newest
MOST_STORIES = 10  # with every list and reason; the others only with their steps
_RESULTS = {"won": "Won", "lost": "Lost", None: "No result"}
_STEPS = {Kind.PRE_BAN: "Pre-bans", Kind.PICK: "Picks", Kind.FINAL_BAN: "Ban"}

Name = Callable[[str], str]


@dataclass(frozen=True)
class Played:
    """One draft of the player, as it is stored."""

    number: int | None  # in the database; None: the one still on the screen
    started: str
    draft: Draft
    told: Told
    result: str | None = None
    note: str = ""
    went: tuple[str, ...] = ()
    token: str | None = None  # the same draft in two files is known by it


def _cleaned(value, private: Callable[[str], str]):
    """Every text in it without private details."""
    if isinstance(value, str):
        return private(value)
    if isinstance(value, dict):
        return {key: _cleaned(one, private) for key, one in value.items()}
    if isinstance(value, list):
        return [_cleaned(one, private) for one in value]
    return value


def _draft(one: Played, name: Name) -> dict:
    draft, told = one.draft, one.told.of(one.draft)
    asks = every(draft, told, one.result, name)
    answers = []
    for key, reply in told.replies.items():
        if key in asks and not reply.skipped:
            answers.append({"id": key, "question": asks[key].text,
                            "said": in_words(asks[key], reply, name)} | reply.to_dict())
    return {
        "id": one.token or "", "started": one.started, "result": one.result,
        "mode": draft.match.value, "league": draft.league, "first": draft.first.value,
        "actions": [[a.kind.value, a.side.value, a.hero] for a in draft.actions],
        "ways": told.to_dict().get("ways", []), "answers": answers, "note": one.note,
        "went": [ANSWERS[key] for key in usable(one.went)]}


def everything(played: Iterable[Played], library: Mapping[str, Answer], given: Mapping[
        str, Answer], tester: str, made: str, name: Name, private: Callable[[str], str]) -> dict:
    """`library`: the answers that are not in a file yet; `given`: all of them, for who
    answers. `tester`: a number drawn by chance on this PC, which says nothing about anybody."""
    drafts = [_draft(one, name) for one in played]
    heroes = {hero for draft in drafts for *_, hero in draft["actions"]}
    heroes |= {hero for draft in drafts for way in draft["ways"] for hero in way[3]}
    heroes |= {answer["hero"] for draft in drafts for answer in draft["answers"]
               if "hero" in answer}
    who = {key: given[key].choice for key in (YEARS, LEAGUE)
           if key in given and not given[key].skipped}
    return {
        "format": FORMAT, "tester": tester, "made": made, "version": __version__,
        "edition": edition.name()} | _cleaned({
            "years": who.get(YEARS, ""), "league": who.get(LEAGUE, ""),
            "names": {hero: name(hero) for hero in sorted(heroes)}, "drafts": drafts,
            "library": [{"id": key, "question": answer.question, "choice": answer.choice,
                         "words": answer.words} for key, answer in library.items()
                        if key not in {one.id for one in ABOUT_YOU}]}, private)


def packed(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def in_text(data: dict) -> str:
    """The same to be read by people."""
    names = data["names"]

    def named(heroes: Iterable[str]) -> str:
        return ", ".join(names.get(hero, hero) for hero in heroes) or "nobody"

    many, more = len(data["drafts"]), len(data["library"])
    lines = [f"{many} draft{'s' * (many != 1)} and {more} answer{'s' * (more != 1)} from the "
             "Library."]
    if data["years"] or data["league"]:
        lines.append(f"Has played for: {data['years'] or 'not said'}. "
                     f"Reaches in World Arena: {data['league'] or 'not said'}.")
    for draft in data["drafts"]:
        league = (draft["league"] or "league not set").capitalize()
        mode = "Mock Battle" if draft["mode"] == Match.MOCK.value else "World Arena"
        lines += ["", f"{draft['started']}, {mode}, {league}: {_RESULTS[draft['result']]}"]
        for side, title in ((Side.MINE, "Mine"), (Side.THEIRS, "Theirs")):
            said = []
            for kind, word in _STEPS.items():
                heroes = [hero for k, s, hero in draft["actions"] if (k, s) == (kind, side)]
                if heroes:
                    said.append(f"{word}: {named(heroes)}")
            lines.append(f"  {title}. {'. '.join(said) or 'Nothing entered'}")
        for step, _kind, hero, suggested, turn in draft["ways"]:
            how = "as suggested" if hero in suggested[:turn] else (
                f"number {suggested.index(hero) + 1} of the list" if hero in suggested
                else "my own way")
            lines.append(f"  Step {step + 1}: {named([hero])}, {how}. Suggested: "
                         f"{named(suggested)}")
        for answer in draft["answers"]:
            lines.append(f"  {answer['question']} {answer['said']}")
        if draft["went"]:
            lines.append(f"  How it went: {', '.join(draft['went'])}")
        if draft["note"]:
            lines.append(f"  Note: {draft['note']}")
    if data["library"]:
        lines += ["", "From the Library"]
    for answer in data["library"]:
        said = ". ".join(filter(None, (answer["choice"], answer["words"])))
        lines.append(f"  {answer['question']} {said}")
    return "\n".join(lines) + "\n"
