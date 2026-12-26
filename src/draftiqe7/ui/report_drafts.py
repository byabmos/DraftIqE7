"""The drafts that can be put into a report, and the data the app works with.

Kept apart from the Draft page, whose coach is asked. The database is read here,
on the screen's thread; only what `Case.write` does runs beside it.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace

from draftiqe7.db.drafts import LOST, WON
from draftiqe7.draft.state import Draft, Side
from draftiqe7.report.shown import token_in
from draftiqe7.report.story import own_heroes, story
from draftiqe7.stats import Scope

log = logging.getLogger("draftiqe7")

ON_SCREEN = "The draft on the screen"
MOST_EARLIER = 30
_RESULTS = {WON: "won", LOST: "lost", None: "no result"}


@dataclass(frozen=True)
class Case:
    title: str
    number: int | None  # of a stored draft; None for the one on the screen
    write: Callable[[Callable[[], bool]], str]  # given "is it cancelled?"; runs in a thread


def _case(page, title: str, draft: Draft, token: str | None, remark: str,
          number: int | None = None) -> Case:
    today = replace(page._situation(), target=None)
    shown, coach, name = page.shown.of(token), page._coach, page._name
    return Case(title, number, lambda cancelled: story(
        draft, name, shown(), coach, today, remark, cancelled))


def cases(page, wanted: int | None = None) -> list[Case]:
    """The draft on the screen first, then the earlier ones, the newest first. `wanted`: the
    number of one that has to be among them, however old it is."""
    found = []
    if page.draft.actions:
        remark = ("Practice draft, invented opponent." if page.practice.on else "")
        found.append(_case(page, ON_SCREEN, page.draft, page.token, remark))
    try:
        stored = page._drafts.history(page._profile_id)
    except sqlite3.Error:
        log.warning("The earlier drafts could not be read for a report", exc_info=True)
        stored = []
    for place, one in enumerate(stored):
        if place >= MOST_EARLIER and one.id != wanted:
            continue
        try:
            draft = Draft.read(one.record, page._known_rules)
        except ValueError:
            continue  # damaged, or of rules this version does not have
        picks = draft.picks(Side.MINE)
        result = _RESULTS.get(one.result, "no result")
        title = f"{one.started}, {result}" + (f": {', '.join(map(page._name, picks[:3]))}"
                                              if picks else "")
        found.append(_case(page, title, draft, token_in(one.record),
                           f"Played: {one.started}, {result}.", one.id))
    return found


def for_report(window, wanted: int | None = None) -> tuple[list[Case], str, str]:
    """(drafts, own heroes, age of the data). A report is needed most when something is
    broken, so what cannot be read is said in the report instead of preventing it."""
    page = window.draft_page

    def attempt(read, otherwise):
        try:
            return read()
        except Exception as error:
            log.exception("A part of a report could not be made")
            return otherwise(type(error).__name__)

    return (attempt(lambda: cases(page, wanted), lambda _: []),
            attempt(lambda: own_heroes(page._roster, page._name),
                    lambda name: f"The own heroes could not be read ({name}).\n"),
            attempt(lambda: data_text(window),
                    lambda name: f"The age of the data could not be read ({name})."))


def data_text(window) -> str:
    """How old everything is that the advice rests on."""
    lines = []
    if window.stats_book is not None:
        for group in window.stats_book.groups():
            origin = window.stats_book.origin(Scope(group))
            if origin is not None:
                battles = f", {origin.battles} matches" if origin.battles else ""
                lines.append(f"Statistics, {group}: {origin.season}, {origin.since} to "
                             f"{origin.until}{battles}, {origin.source_name}")
    if window.updates is not None:
        for channel in window.updates.channels:
            state = window.updates.of(channel)
            lines.append(f"Updates, {channel.name}: "
                         + (f"last looked {state.succeeded}" if state.succeeded
                            else "never looked")
                         + (f"; problem: {state.problem}" if state.problem else ""))
    return "\n".join(lines)
