"""What the player says about a draft after the battle, besides Won or Lost and the note.

It tells a good draft that was badly played from a bad draft, and a win by the draft from a
lucky one. The answers are kept inside the stored record of the draft, beside its steps.
Nothing learns from them.
"""

import json
from collections.abc import Iterable

ANSWERS = {
    "good_draft": "Good draft",
    "good_ban": "Good ban",
    "played_well": "Played well",
    "lucky": "Lucky",
    "misplayed": "Good draft, I misplayed",
    "bad_draft": "Bad draft",
    "wrong_ban": "Wrong ban",
    "unlucky": "Unlucky",
}
# By the result as it is stored; see db/drafts.py.
AFTER = {"won": ("good_draft", "good_ban", "played_well", "lucky"),
         "lost": ("misplayed", "bad_draft", "wrong_ban", "unlucky")}
KEY = "went"  # in the stored record


def usable(given: object) -> tuple[str, ...]:
    """The known answers among these, each once and always in the same order."""
    if not isinstance(given, Iterable) or isinstance(given, str | bytes):
        return ()
    chosen = [answer for answer in given if isinstance(answer, str)]
    return tuple(answer for answer in ANSWERS if answer in chosen)


def fitting(given: Iterable[str], result: str | None) -> tuple[str, ...]:
    """Those that can be said about this result, after it was changed."""
    return tuple(answer for answer in usable(tuple(given)) if answer in AFTER.get(result, ()))


def offered(result: str | None, given: Iterable[str]) -> tuple[str, ...]:
    """What to ask after this result. What was answered before stays in view: until 0.10
    a win was asked the same as a loss."""
    asked = AFTER.get(result, ())
    return (*asked, *(answer for answer in usable(tuple(given)) if answer not in asked))


def answers_in(record: str) -> tuple[str, ...]:
    """What was answered. A record that cannot be read has no answers."""
    try:
        return usable(json.loads(record).get(KEY))
    except (ValueError, AttributeError, TypeError, RecursionError):
        return ()


def in_words(given: Iterable[str]) -> str:
    return ", ".join(ANSWERS[answer] for answer in usable(tuple(given)))
