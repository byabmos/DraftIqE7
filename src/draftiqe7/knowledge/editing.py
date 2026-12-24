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
    MAX_TEXT,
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
    item["history"].append({"day": latest, "change": what.value, "note": note[:MAX_TEXT]})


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
    _log(item, day, What.CORRECTED, "\n".join([note, *before]))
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


def with_proposals(raw: dict, proposals: dict) -> tuple[dict, list[str]]:
    """The file with new and changed proposals from research, and the IDs that were taken.

    Research may only propose. An entry the owner has already decided about can be proposed
    anew only with a line in its history that says what was corrected.
    """
    parse_entries(raw)
    for entry in parse_entries(proposals):
        if entry.status is not Status.PROPOSED:
            raise KnowledgeError(f"{entry.id}: research cannot decide about an entry")
    result = copy.deepcopy(raw)
    places = {item["id"]: place for place, item in enumerate(result["entries"])}
    taken = []
    for item in copy.deepcopy(proposals["entries"]):
        place = places.get(item["id"])
        if place is None:
            result["entries"].append(item)
        elif len(item["history"]) > len(result["entries"][place]["history"]) or (
                result["entries"][place]["status"] == Status.PROPOSED
                and item != result["entries"][place]):
            result["entries"][place] = item
        else:
            continue  # already there, perhaps reviewed in the meantime
        taken.append(item["id"])
    check_follows(raw, result)
    return result, taken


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
        gone = item["status"] == Status.WITHDRAWN
        if gone and not (decision.withdrawn and decision.verdict is Verdict.APPROVED
                         and decision.day.isoformat() >= item["history"][-1]["day"]):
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
            if gone:
                _log(item, decision.day, What.CORRECTED, "Approved again by the owner.")
            now = {text.key: text.fingerprint for text in decision.texts}
            changed = False
            for basis in item["rests_on"]:
                key = (basis["effect"],) if "effect" in basis else (basis["hero"], basis["skill"])
                text = now.get(key, basis["fingerprint"])
                changed |= text != basis["fingerprint"]
                basis["fingerprint"] = text
            if changed:
                item["checked_on"] = max(item["checked_on"], decision.day.isoformat())
                _log(item, decision.day, What.CORRECTED,
                     "Checked again by the owner after a text of the game had changed.")
    parse_entries(result)
    return result, left


def check_follows(before: dict, after: dict, decisions: Iterable[Decision] = ()) -> None:
    """Refuse a new file that loses an entry or its history, or that reviews itself.

    A new review is accepted only if merging the owner's decisions gives exactly that entry.
    """
    new = {entry.id: entry for entry in parse_entries(after)}
    earlier = {entry.id: entry for entry in parse_entries(before)}
    by_owner = {entry.id: entry for entry in parse_entries(merged(before, decisions)[0])}
    problems = [
        f"{entry.id}: only the owner's decision can make it reviewed" for entry in new.values()
        if entry.status is Status.REVIEWED and entry != by_owner.get(entry.id)
        and not (entry.id in earlier and earlier[entry.id].status is Status.REVIEWED
                 and earlier[entry.id].reviewed_on == entry.reviewed_on)]
    for old in earlier.values():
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
    """Entries that repeat a text of the game word for word. Those texts are not ours to pass on."""
    known: dict[tuple[str, ...], str] = {}
    texts = [(f"skill {skill.slot} of {hero.name}", skill.description)
             for hero in catalog.heroes for skill in hero.skills or ()]
    texts += [(f"the effect {effect.name}", effect.description)
              for effect in catalog.effects or ()]
    for name, text in texts:
        for run in _runs(text or "", words):
            known.setdefault(run, name)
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
