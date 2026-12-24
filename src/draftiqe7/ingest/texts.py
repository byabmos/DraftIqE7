"""Brings skill texts up to date and recognises the effects they mention.

One collection says which hero a text belongs to but is partly out of date. A
newer one has current texts without hero names. This joins them by content, only
where the match is beyond reasonable doubt, for every hero in the same way.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher

HOLE = "VAR"  # stands for a number the newer collection leaves out
LIKELY, SURE = 0.6, 0.75  # share of words in common
MARGIN = 0.08  # how much better than the runner-up a match must be
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*%?")
_SMALL = frozenset(
    "the a an of to and or is are be by for with when at in on it its as from that this which "
    "has have each up will also only all if than then after before their them they".split())


def words(text: str) -> list[str]:
    text = re.sub(r"['’]s\b", "", re.sub(r"\{\{.*?\}\}%?", f" {HOLE} ", text))
    found = re.findall(rf"{HOLE}|\d+(?:[.,]\d+)*%?|[^\W\d_]+", text)
    return [word if word == HOLE else word.lower() for word in found]


def stem(word: str) -> str:
    for ending in ("ing", "ed", "es", "s", "e"):
        if len(word) - len(ending) >= 4 and word.endswith(ending):
            return word[: -len(ending)]
    return word


def likeness(a: set[str], b: set[str]) -> float:
    both = len(a & b)
    every = len(a) + len(b) - both
    return both / every if every else 0.0


def says_the_same(a: list[str], b: list[str]) -> bool:
    """Whether only small words or endings differ. A hole matches any one number."""
    left, right = (Counter(stem(w) for w in text if w not in _SMALL and w != HOLE)
                   for text in (a, b))
    extra = left - right
    if right - left:
        return False
    numbers = [word for word in extra.elements() if _NUMBER.fullmatch(word)]
    return len(numbers) == extra.total() and len(numbers) <= b.count(HOLE)


def fill_holes(new: str, old: str) -> str | None:
    """The new text with the numbers at the same places in the old one, or None."""
    hole = re.compile(r"\{\{.*?\}\}%?")
    count = len(hole.findall(new))
    if not count:
        return new
    a, b = words(old), words(new)
    numbers = []
    for tag, i1, i2, j1, j2 in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        holes = [j for j in range(j1, j2) if b[j] == HOLE]
        if tag == "replace" and holes:
            there = [word for word in a[i1:i2] if _NUMBER.fullmatch(word)]
            if len(there) != len(holes) + sum(
                    bool(_NUMBER.fullmatch(b[j])) for j in range(j1, j2)):
                return None
            if len(there) != len(holes):
                return None  # which number is which would be a guess
            numbers += there
        elif holes:
            return None
    if len(numbers) != count:
        return None
    parts = iter(numbers)
    return hole.sub(lambda _: next(parts), new)


@dataclass
class TextReport:
    confirmed: int = 0  # both collections agree
    updated: list[str] = field(default_factory=list)
    unsettled: list[str] = field(default_factory=list)  # they differ, but not surely the same
    single: list[str] = field(default_factory=list)  # nothing to compare with


def refresh(
    skills: dict[tuple[str, int], str], newer: list[str], witnesses: dict[tuple[str, int], list]
) -> tuple[dict[tuple[str, int], str], TextReport]:
    """Newer texts for skills that need one.

    Skills are keyed by hero name and slot. Witnesses are further texts known to
    belong to a skill, possibly of another date.
    """
    report = TextReport()
    fresh = [(set(words(text)), words(text), text) for text in newer]
    old = {where: words(text) for where, text in skills.items()}
    waiting, claimed = [], set()
    for where, mine in old.items():
        used = set(mine)
        # The quick comparison first: it rules out nearly all of over a million pairs.
        exact = [n for n, (his, theirs, _) in enumerate(fresh)
                 if len(used) >= SURE * len(his) and len(his) >= SURE * len(used)
                 and likeness(used, his) >= SURE and says_the_same(mine, theirs)]
        if exact:
            report.confirmed += 1
            claimed.update(exact)
        else:
            waiting.append(where)

    free = [n for n in range(len(fresh)) if n not in claimed]
    best: dict[tuple[str, int], tuple[float, float, int]] = {}
    suitor: dict[int, tuple[float, tuple[str, int]]] = {}
    for where in waiting:
        mine = set(old[where])
        ranked = sorted(((likeness(mine, fresh[n][0]), n) for n in free), reverse=True)[:2]
        if not ranked or ranked[0][0] < LIKELY:
            continue
        score, n = ranked[0]
        best[where] = (score, ranked[1][0] if len(ranked) > 1 else 0.0, n)
        if score > suitor.get(n, (0.0, where))[0]:
            suitor[n] = (score, where)

    known = [(where, set(words(text))) for where, texts in witnesses.items() for text in texts]
    changes = {}
    for where in waiting:
        label = f"{where[0]}, skill {where[1]}"
        if where not in best:
            report.single.append(label)
            continue
        score, second, n = best[where]
        # Versions of one hero can share a skill, so an equal text may claim it too.
        mutual = suitor[n][1] == where or old[suitor[n][1]] == old[where]
        own = max((likeness(text, fresh[n][0]) for owner, text in known if owner == where),
                  default=None)
        rival = max((likeness(text, fresh[n][0]) for owner, text in known
                     if old.get(owner) != old[where]), default=0.0)
        backed = own is not None and own >= LIKELY
        if own is not None and rival > own + 0.02:
            mutual = False  # a third source gives this text to another hero
        filled = fill_holes(fresh[n][2], skills[where])
        if mutual and score - second >= MARGIN and (score >= SURE or backed) and filled:
            changes[where] = filled
            report.updated.append(label)
        else:
            report.unsettled.append(label)
    return changes, report


# Phrases the game uses for an effect that differ from the effect's name.
_PHRASES = (
    (r"dispel\w* (?:\w+ ){0,2}debuffs?", "Cleanse"),
    (r"dispel\w* (?:\w+ ){0,2}buffs?", "Dispel"),
    (r"recover\w* (?:[\w']+ ){0,6}health|recovers? health|absorb\w* (?:\w+ ){0,7}health",
     "Healing"),
    (r"unable to (?:be granted|receive) buffs?|cannot (?:be granted|receive) buffs?",
     "Cannot Buff"),
    (r"immortality", "Immortal"), (r"invincibility", "Invincible"),
    (r"inflict\w* target\b", "Target"), (r"enraged?|grants? rage", "Rage"),
)
# Too general on their own: they are also stats or ordinary words.
_NOT_ALONE = frozenset({
    "attack", "defense", "speed", "health", "effectiveness", "effect resistance", "evasion",
    "critical hit chance", "critical hit damage", "hit chance", "target", "dispel", "block",
    "fury", "transfer", "limit", "challenge", "offering", "solution",
})


class EffectFinder:
    def __init__(self, names: list[str]) -> None:
        self._names = {}
        for name in names:
            plain = re.sub(r"\((?:undispellable|unique effect)\)", "", name.lower()).strip()
            if plain not in _NOT_ALONE:
                self._names.setdefault(self._stems(plain), name)
        known = {name.lower(): name for name in names}
        self._phrases = [(re.compile(pattern), known[name.lower()])
                         for pattern, name in _PHRASES if name.lower() in known]

    @staticmethod
    def _stems(text: str) -> str:
        return " ".join(stem(w) for w in words(text) if w != "the")

    def find(self, text: str) -> list[str]:
        """Names of the effects a text mentions."""
        inside = f" {self._stems(text)} "
        hits = [phrase for phrase in self._names if f" {phrase} " in inside]
        # "Increase Attack (Greater)" is not also "Increase Attack".
        longest = [phrase for phrase in hits if not any(
            phrase != other and f" {phrase} " in f" {other} " for other in hits)]
        found = {self._names[phrase] for phrase in longest}
        found |= {name for pattern, name in self._phrases if pattern.search(text.lower())}
        return sorted(found)
