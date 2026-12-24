"""Whether the player found a suggestion helpful. Kept with the draft; nothing learns from it."""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from draftiqe7.draft.state import Kind

MOST = 200  # far more than the suggestions of one draft


@dataclass(frozen=True)
class Feedback:
    step: int  # how many steps had been entered when it was shown
    kind: Kind
    hero: str
    helpful: bool


def to_text(given: Iterable[Feedback]) -> str:
    entries = [[f.step, f.kind.value, f.hero, f.helpful] for f in given]
    return json.dumps(entries, separators=(",", ":")) if entries else ""


def from_text(text: str) -> tuple[Feedback, ...]:
    """What was stored. Feedback that cannot be read is left out; the draft still opens."""
    try:
        raw = json.loads(text or "[]")
    except (ValueError, RecursionError):
        return ()
    found = []
    for entry in raw[:MOST] if isinstance(raw, list) else ():
        try:
            step, kind, hero, helpful = entry
            if type(step) is int and isinstance(hero, str) and type(helpful) is bool:
                found.append(Feedback(step, Kind(kind), hero, helpful))
        except (ValueError, TypeError):
            continue
    return tuple(found)


def with_answer(given: tuple[Feedback, ...], new: Feedback) -> tuple[Feedback, ...]:
    """One answer per suggestion: a second click on the same one takes it back."""
    same = (new.step, new.kind, new.hero)
    others = tuple(f for f in given if (f.step, f.kind, f.hero) != same)
    return others if new in given else (*others, new)
