"""One file with every draft since the last one, and all answers: gathered on the screen's
thread, written down beside it, and put away as handed on once it is saved."""

import logging
import secrets
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from draftiqe7.asking.bundle import (
    MOST_DRAFTS,
    MOST_STORIES,
    Played,
    everything,
    in_text,
    packed,
)
from draftiqe7.asking.told import told_in, with_told
from draftiqe7.diagnostics import Report
from draftiqe7.draft.outcome import answers_in
from draftiqe7.draft.state import Draft
from draftiqe7.report.file import Category, ReportFile, clean, compose
from draftiqe7.report.shown import token_in
from draftiqe7.report.story import story
from draftiqe7.tester.questions import Answer
from draftiqe7.ui.report_drafts import for_report

TESTER = "tester_id"  # the setting with a number drawn by chance
MOST_TEXT = 400_000  # characters of the readable part

log = logging.getLogger("draftiqe7")


class Everything:
    """What there is to hand on now. Made anew each time, after `window` was asked."""

    def __init__(self, window) -> None:
        self._window = window
        page = window.draft_page
        self.played: list[Played] = []
        draft, result = page.own_draft
        if draft.finished and not page.practice.on and page._before is None and (
                not page.told.filed):
            running = page._drafts.running(page._profile_id)
            self.played.append(Played(
                None, running.started if running else "", draft, page.told, result,
                page.note.text().strip(), page.went, page.token))
        for stored in page._drafts.history(page._profile_id):
            told = told_in(stored.record)
            if told.filed or len(self.played) >= MOST_DRAFTS:
                continue
            try:
                draft = Draft.read(stored.record, page._known_rules)
            except ValueError:
                continue  # damaged, or of rules this version does not have
            if draft.actions:
                self.played.append(Played(
                    stored.id, stored.started, draft, told, stored.result, stored.note,
                    answers_in(stored.record), token_in(stored.record)))
        asked = window.library_page.questions
        self.given: dict[str, Answer] = dict(asked.answers.given) if asked else {}
        self.library = dict(asked.answers.unsaved) if asked else {}

    @property
    def answered(self) -> int:
        """Drafts somebody has said something about."""
        return sum(bool(one.told.answered) for one in self.played)

    def __bool__(self) -> bool:
        return bool(self.played or self.library)

    def _tester(self) -> str:
        settings = self._window.settings
        number = settings.get(TESTER)
        if not number:
            number = secrets.token_hex(4)
            settings.set(TESTER, number)
        return number

    def writer(self, report: Report) -> Callable[[], ReportFile]:
        """Makes the file, in another thread; everything it needs is read here."""
        page, tester = self._window.draft_page, self._tester()
        _, heroes, data = for_report(self._window)
        told = [(one, page.shown.of(one.token)) for one in self.played[:MOST_STORIES]]
        played, library, given, name = self.played, self.library, self.given, page._name

        def write() -> ReportFile:
            found = everything(played, library, given, tester,
                               f"{datetime.now():%Y-%m-%d %H:%M}", name,
                               lambda text: clean(text, report.clean))
            stories = "\n\n".join(
                story(one.draft, name, shown(), None, None, f"=== The draft of {one.started} ===")
                for one, shown in reversed(told))  # a text that is too long keeps its end
            return compose(Category.DRAFTS, in_text(found), private=report.clean,
                           about=f"{report.about}\n{data}", draft=stories, heroes=heroes,
                           answers=packed(found), most=MOST_TEXT)

        return write

    def put_away(self) -> None:
        """It is in a file now. Whatever is said later about a draft brings it back."""
        page = self._window.draft_page
        records = {one.id: one.record for one in page._drafts.history(page._profile_id)}
        for one in self.played:
            told = replace(one.told, filed=True)
            if one.number is None:
                page.told = told
                page._keep()
            elif one.number in records:
                page._drafts.rewrite(page._profile_id, one.number,
                                     with_told(records[one.number], told))
        asked = self._window.library_page.questions
        if asked is not None:
            asked.saved(self.library)


def look(window) -> Everything | None:
    """None if it cannot be read just now."""
    try:
        return Everything(window)
    except (sqlite3.Error, ValueError):
        log.warning("What is there to hand on could not be read", exc_info=True)
        return None
