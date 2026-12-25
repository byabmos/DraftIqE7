"""How much of the skill texts the reader understands, counted and listed, never rounded up."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from draftiqe7.models.hero import Hero
from draftiqe7.skills.model import Reading
from draftiqe7.skills.reader import read


@dataclass(frozen=True)
class Coverage:
    heroes: int
    whole_heroes: int  # every sentence of every skill is read
    texts: int
    whole_texts: int
    unread_texts: int  # not one sentence is read
    missing: int  # skills whose text the data does not have
    sentences: int
    read: int
    unread: tuple[tuple[str, tuple[tuple[str, int, str], ...]], ...]
    # The unread ones by likeness: what they share, and each with its hero and skill.

    @property
    def share(self) -> float:
        return self.read / self.sentences if self.sentences else 0.0


def _likeness(sentence: str) -> str:
    """The beginning of a sentence without its numbers, for putting like beside like."""
    words = re.sub(r"\d+", "N", re.sub(r"[^\w\s%]", "", sentence.casefold())).split()
    return " ".join(words[:3])


def coverage(heroes: Iterable[Hero], reading: dict[str, Reading] | None = None) -> Coverage:
    heroes = tuple(heroes)
    found = {hero.id: (reading or {}).get(hero.id) or read(hero) for hero in heroes}
    texts = whole = nothing = missing = 0
    groups: dict[str, list[tuple[str, int, str]]] = {}
    for hero in heroes:
        one = found[hero.id]
        missing += len(one.missing)
        for skill in hero.skills or ():
            if not skill.description:
                continue
            texts += 1
            left = [unread for unread in one.unread if unread.slot == skill.slot]
            whole += not left
            nothing += bool(left) and not any(fact.slot == skill.slot for fact in one.facts)
            for unread in left:
                groups.setdefault(_likeness(unread.quote), []).append(
                    (hero.name, unread.slot, unread.quote))
    sentences = sum(one.sentences for one in found.values())
    return Coverage(
        len(heroes), sum(bool(hero.skills) and found[hero.id].whole for hero in heroes), texts,
        whole, nothing, missing, sentences,
        sentences - sum(len(one.unread) for one in found.values()),
        tuple(sorted(((likeness, tuple(entries)) for likeness, entries in groups.items()),
                     key=lambda group: (-len(group[1]), group[0]))))
