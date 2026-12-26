"""Whether the app asks after a draft. On for testers, off at first in the normal edition."""

from datetime import date

from draftiqe7 import edition

SETTING = "ask_after_draft"
PAUSE = "ask_not_on"  # the day somebody said "Enough for today"
SAID = "own_way_said"  # the one word about going one's own way was read


def is_on(settings) -> bool:
    chosen = settings.get(SETTING)
    return edition.is_tester() if chosen is None else chosen == "1"


def turn(settings, on: bool) -> None:
    settings.set(SETTING, "1" if on else "0")


def asks_today(settings, today: date | None = None) -> bool:
    return is_on(settings) and settings.get(PAUSE) != (today or date.today()).isoformat()


def enough(settings, today: date | None = None) -> None:
    settings.set(PAUSE, (today or date.today()).isoformat())
