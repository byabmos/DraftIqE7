"""What the player says about a draft after the battle, besides Won or Lost and the note.

It tells a good draft that was badly played from a bad draft. The answers are kept inside the
stored record of the draft, beside its steps. Nothing learns from them.
"""

import json
from collections.abc import Iterable

ANSWERS = {
    "misplayed": "Good draft, I misplayed",
    "bad_draft": "Bad draft",
    "wrong_ban": "Wrong ban",
    "unlucky": "Unlucky",
}
KEY = "went"  # in the stored record


def usable(given: object) -> tuple[str, ...]:
    """The known answers among these, each once and always in the same order."""
    if not isinstance(given, Iterable) or isinstance(given, str | bytes):
        return ()
    chosen = [answer for answer in given if isinstance(answer, str)]
    return tuple(answer for answer in ANSWERS if answer in chosen)


def answers_in(record: str) -> tuple[str, ...]:
    """What was answered. A record that cannot be read has no answers."""
    try:
        return usable(json.loads(record).get(KEY))
    except (ValueError, AttributeError, TypeError, RecursionError):
        return ()


def in_words(given: Iterable[str]) -> str:
    return ", ".join(ANSWERS[answer] for answer in usable(tuple(given)))
