"""Changing the knowledge file without losing what it said before.

These functions change nothing on disk: the result is reviewed and released like any other
change. An entry is never removed, only withdrawn, and a corrected one asks the owner again.
"""

import copy
import re
from collections.abc import Iterable
from datetime import date

from draftiqe7.draft.rules import Trust
from draftiqe7.knowledge.entries import (
    KnowledgeError,
    Status,
    What,
    parse_entries,
)
from draftiqe7.knowledge.reviews import Decision, Verdict
from draftiqe7.models.hero import HeroCatalog

_KEPT = ("id", "status", "reviewed_on", "history")  # not for a correction to change


def _find(raw: dict, entry_id: str) -> dict:
    for item in raw["entries"]:
        if item["id"] == entry_id:
            return item
    raise KnowledgeError(f"There is no entry {entry_id}")


def _log(item: dict, day: date, what: What, note: str) -> None:
    # A review can be dated a day earlier than the entry, in another time zone.
    latest = max(day.isoformat(), item["history"][-1]["day"])
    item["history"].append({"day": latest, "change": what.value, "note": note})


def corrected(raw: dict, entry_id: str, changes: dict, day: date, note: str) -> dict:
    """The file with a corrected entry. Its history says what the claim and reason were."""
    parse_entries(raw)
    if not changes or changes.keys() & set(_KEPT):
        raise KnowledgeError("A correction names the fields that change, but not the review")
    result = copy.deepcopy(raw)
    item = _find(result, entry_id)
    before = [f"{label} before: {item[field]}" for field, label in (
        ("claim", "Claim"), ("why", "Reason")) if changes.get(field, item[field]) != item[field]]
    item.update(copy.deepcopy(changes), status=Status.PROPOSED.value, reviewed_on=None)
    if item["trust"] == Trust.VERIFIED:
        raise KnowledgeError("A corrected entry is no longer verified; name its new trust level")
    _log(item, day, What.CORRECTED, "\n".join([note, *before])[:2000])
    parse_entries(result)
    return result


def withdrawn(raw: dict, entry_id: str, day: date, note: str) -> dict:
    """The file with an entry that is no longer used, and why."""
    parse_entries(raw)
    result = copy.deepcopy(raw)
    item = _find(result, entry_id)
    item["status"] = Status.WITHDRAWN.value
    _log(item, day, What.WITHDRAWN, note)
    parse_entries(result)
    return result


def merged(raw: dict, decisions: Iterable[Decision]) -> tuple[dict, list[str]]:
    """The file with the owner's exported decisions, and which of them did not fit.

    Only the owner's latest decision about an entry counts, and only if the entry still
    reads exactly as it did then.
    """
    digests = {entry.id: entry.digest for entry in parse_entries(raw)}
    result, left = copy.deepcopy(raw), []
    latest = {d.entry: d for d in decisions if d.verdict is not Verdict.LATER}
    for entry_id, decision in latest.items():
        if entry_id not in digests:
            left.append(f"{entry_id}: there is no such entry")
            continue
        if digests[entry_id] != decision.digest:
            left.append(f"{entry_id}: it has changed since the decision")
            continue
        item = _find(result, entry_id)
        if item["status"] == Status.WITHDRAWN:
            left.append(f"{entry_id}: it is already withdrawn")
        elif (item["reviewed_on"] or "") > decision.day.isoformat():
            left.append(f"{entry_id}: the owner has reviewed it again since")
        elif decision.verdict is Verdict.REJECTED:
            item["status"] = Status.WITHDRAWN.value
            _log(item, decision.day, What.WITHDRAWN,
                 f"Refused in the owner's review. {decision.note}".strip())
        else:
            item.update(status=Status.REVIEWED.value, reviewed_on=decision.day.isoformat())
            if decision.seen_in_game:
                item["trust"] = Trust.VERIFIED.value
            now = {(text.hero, text.skill): text.fingerprint for text in decision.texts}
            changed = False
            for basis in item["rests_on"]:
                text = now.get((basis["hero"], basis["skill"]), basis["fingerprint"])
                changed |= text != basis["fingerprint"]
                basis["fingerprint"] = text
            if changed:
                item["checked_on"] = max(item["checked_on"], decision.day.isoformat())
                _log(item, decision.day, What.CORRECTED,
                     "Checked again by the owner after a skill text had changed.")
    parse_entries(result)
    return result, left


def check_follows(before: dict, after: dict) -> None:
    """Refuse a new file that loses an entry or its history, or that reviews itself."""
    new = {entry.id: entry for entry in parse_entries(after)}
    problems = []
    for old in parse_entries(before):
        entry = new.get(old.id)
        if entry is None:
            problems.append(f"{old.id}: it was removed; withdraw it instead")
        elif entry.history[:len(old.history)] != old.history:
            problems.append(f"{old.id}: its earlier history was changed")
        elif entry.digest != old.digest:
            if len(entry.history) == len(old.history) and entry.reviewed_on == old.reviewed_on:
                problems.append(f"{old.id}: it was changed without a line in its history")
            elif entry.status is Status.REVIEWED and entry.reviewed_on == old.reviewed_on:
                problems.append(f"{old.id}: it was changed after the owner's review")
    if problems:
        raise KnowledgeError(*problems)


def copied_texts(raw: dict, catalog: HeroCatalog, words: int = 9) -> list[str]:
    """Entries that repeat a skill text word for word. Those texts are not ours to pass on."""
    known: dict[tuple[str, ...], str] = {}
    for hero in catalog.heroes:
        for skill in hero.skills or ():
            for run in _runs(skill.description or "", words):
                known.setdefault(run, f"skill {skill.slot} of {hero.name}")
    found = []
    for entry in parse_entries(raw):
        own = [entry.claim, entry.why, *entry.limits, *(s.says for s in entry.sources),
               *(change.note for change in entry.history)]
        same = next((known[run] for text in own for run in _runs(text, words) if run in known),
                    None)
        if same:
            found.append(f"{entry.id}: {words} words in a row are copied from {same}")
    return found


def _runs(text: str, length: int) -> Iterable[tuple[str, ...]]:
    words = re.findall(r"\w+", text.casefold())
    return zip(*(words[start:] for start in range(length)), strict=False)
