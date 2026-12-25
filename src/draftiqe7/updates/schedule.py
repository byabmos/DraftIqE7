"""When a channel is due. No clock and no timer of its own, so every rule can be tested."""

from dataclasses import dataclass
from datetime import datetime, timedelta

EVERY = timedelta(hours=6)  # while the app is open
AFTER_FAILURE = (timedelta(minutes=15), timedelta(hours=1))  # then every six hours again


@dataclass(frozen=True)
class Past:
    """What a channel has behind it."""

    tried: datetime | None = None  # the last check, whatever came of it
    failures: int = 0  # in a row, up to now


def due_at(past: Past, *, daily: bool, launch: bool = False,
           again: bool = False) -> datetime | None:
    """When to check next by itself. None means now.

    launch is True until the first check after the app was opened: then a failure of last
    time waits only the shortest time. again is True while a daily source is seen to move
    during the day: then it is also asked EVERY few hours, which is four times a day at most.
    """
    if past.tried is None:
        return None
    if past.failures:
        wait = AFTER_FAILURE[0] if launch else (
            *AFTER_FAILURE, EVERY)[min(past.failures, len(AFTER_FAILURE) + 1) - 1]
        return past.tried + wait
    if not daily:
        return None if launch else past.tried + EVERY
    midnight = (past.tried + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    due = midnight if launch else max(past.tried + EVERY, midnight)
    return min(due, past.tried + EVERY) if again else due


def is_due(past: Past, now: datetime, *, daily: bool, launch: bool = False,
           again: bool = False) -> bool:
    if past.tried is not None and past.tried > now + timedelta(minutes=5):
        return True  # the clock was set back; waiting for the old time could take years
    at = due_at(past, daily=daily, launch=launch, again=again)
    return at is None or now >= at
