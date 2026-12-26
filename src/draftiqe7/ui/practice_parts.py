"""The practice draft in Live: its banner, its first question, its end, and the mode itself.

A practice draft is never saved, never counted and never asked how it ended. While it
runs the real draft is put aside whole and comes back afterwards; on the disk it is never
touched, so closing the app in the middle loses nothing.
"""

import logging
import random
from collections.abc import Callable
from dataclasses import replace

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QBoxLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.asking.told import Told
from draftiqe7.draft import practice
from draftiqe7.draft.choices import next_target
from draftiqe7.draft.state import Draft, Side
from draftiqe7.draft.warfare import NONE_SHOWN
from draftiqe7.roster import RosterEntry
from draftiqe7.ui import motion
from draftiqe7.ui.controls import Button
from draftiqe7.ui.library_parts import wrapped
from draftiqe7.ui.theme import COLOURS, title_font

log = logging.getLogger("draftiqe7")

PAUSE = 800  # milliseconds before the other side's step, when movement is on
# What belongs to the draft on the page and is put aside whole.
_ASIDE = ("draft", "_chosen", "_corrections", "_uncorrected", "_before", "_feedback", "went",
          "_first_known", "token", "told")


class PracticeMode(QObject):
    """One per draft page. `on` while the page shows a practice draft."""

    def __init__(self, page) -> None:
        super().__init__(page)
        self._page = page
        self.on = False
        self.started = False  # who picks first has been answered
        self.all_heroes = False  # too few Ready heroes: all owned ones are suggested
        self.lent: dict[str, RosterEntry] = {}  # by the tour, to who has too few of their own
        self.figures = practice.Figures()
        self.opponent = practice.Opponent(())
        self._after: Callable[[], None] | None = None
        self._kept: dict = {}
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._act)

    # In and out

    def start(self, after: Callable[[], None] | None = None) -> None:
        """Put the real draft aside and ask who picks first. `after` is called on leaving."""
        page = self._page
        if self.on:
            self._after = after or self._after
            return
        if page.draft.actions:
            page._keep()  # also what was just typed into the note
        self._kept = {name: getattr(page, name) for name in _ASIDE}
        self._kept["result"], self._kept["note"] = page._result(), page.note.text()
        self.on, self._after = True, after
        page.show_live(True)
        self.again()

    def again(self) -> None:
        """An empty practice draft, at its first question."""
        page = self._page
        self._timer.stop()
        self.started = self.all_heroes = False
        self.figures = practice.figures_of(page._stats, page._rank.bracket)
        self.opponent = practice.Opponent(
            page._heroes, self.figures, random.randrange(1 << 30))
        self._empty(Side.MINE)
        page.refresh()
        page.live.take_keys()

    def begin(self, first: Side | None) -> None:
        """Who picks first; None: by chance."""
        page = self._page
        if not self.on or self.started or not page._heroes:
            return
        self.all_heroes = bool(self.missing())
        self.started = True
        self._empty(first or random.choice(tuple(Side)))
        page.refresh()
        page.search.setFocus()

    def stop(self, follow: bool = True) -> None:
        """The real draft comes back as it was. `follow`: go on to where practice was
        started from; not where the player has already gone somewhere else."""
        if not self.on:
            return
        page, kept, after = self._page, self._kept, self._after
        self.drop()
        for name in _ASIDE:
            setattr(page, name, kept[name])
        page._show_result(kept["result"], kept["note"])
        league = page._league()  # it may have been chosen anew meanwhile
        if page._before is None and page.draft.league != league:
            page.draft = replace(page.draft, league=league)
            if page.draft.actions:
                page._keep()
        page.search.clear()
        page.refresh()
        page.search.setFocus()
        if follow and after is not None:
            after()

    def drop(self) -> None:
        """End it without bringing anything back: the page reads its draft anew."""
        self._timer.stop()
        self.on = self.started = self.all_heroes = False
        self._after, self._kept, self.lent = None, {}, {}

    def _empty(self, first: Side) -> None:
        page = self._page
        page._chosen = None
        page._forget_corrections()
        page._before, page._feedback, page.went, page.told = None, (), (), Told()
        page.token = None  # nothing of practice is kept
        page._first_known = True  # never asked in the middle
        page._show_result(None, "")
        page._reset_filters()
        page.draft = Draft(page._rules, first, page._league(), warfare=NONE_SHOWN)
        page.search.clear()

    # What the page asks

    @property
    def waiting(self) -> bool:
        """It is the other side's step."""
        if not (self.on and self.started):
            return False
        target = next_target(self._page.draft)
        return target is not None and target.side is Side.THEIRS

    @property
    def can_undo(self) -> bool:
        return self.started and practice.can_take_back(self._page.draft)

    def missing(self) -> int:
        page = self._page
        if self.lent:
            return 0
        return practice.missing_ready(page._roster, page._heroes, page.draft.rules.team_size,
                                      page._include_built)

    def roster(self) -> dict[str, RosterEntry]:
        """What suggestions are made from."""
        roster = self._page._roster
        if self.on and self.lent:
            return {**self.lent, **practice.all_owned(roster)}
        return practice.all_owned(roster) if self.on and self.all_heroes else roster

    def undo(self) -> None:
        self._timer.stop()
        page = self._page
        if practice.can_take_back(page.draft):
            page._change(practice.take_back(page.draft))

    def follow(self) -> None:
        """After every step: the other side answers by itself, one step at a time."""
        self._timer.stop()
        if self.waiting:
            self._timer.start(PAUSE if motion.enabled() else 0)

    def _act(self) -> None:
        if not self.waiting:
            return
        step = self.opponent.step(self._page.draft)
        if step is None:  # a hero list too small for a whole draft
            log.warning("The practice opponent has no hero left to take")
            self._page.message.say("The practice opponent has no hero left to take. "
                                   "Stop the practice.", "warning")
            return
        self._page._attempt(lambda: self._page.draft.add(step))


class PracticeBar(QWidget):
    """PRACTICE, at the top the whole time. It stands in the draft's own top bar, so that a
    practice draft has as much room as a real one."""

    stopped = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.title = QLabel("PRACTICE")
        self.title.setStyleSheet(f"color: {COLOURS['accent']};")
        self.title.setFont(title_font(17))
        self.words = QLabel(objectName="muted")
        self.words.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.stop_button = Button("Stop", toolTip="Stop practising; back to your own draft")
        self.stop_button.setAccessibleName("Stop practice")
        self.stop_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.stop_button.clicked.connect(self.stopped)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(self.title)
        row.addWidget(self.words, 1)
        row.addWidget(self.stop_button)
        self._said: tuple[str, str] = ("", "")

    def say(self, all_heroes: bool, lent: bool = False) -> None:
        """What holds for this practice, in as many words as there is room for."""
        self._said = (("With lent heroes. Nothing is saved.", "With lent heroes") if lent else
                      ("All your heroes are suggested, also those not Ready.",
                       "With all your heroes") if all_heroes else
                      ("The opponent is invented. Nothing is saved.", "Nothing is saved"))
        self.setAccessibleName(f"Practice draft. {self._said[0]}")
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        room = self.words.width()
        metrics = self.words.fontMetrics()
        self.words.setText(next(
            (text for text in self._said if metrics.horizontalAdvance(text) <= room), ""))
        self.words.setToolTip(self._said[0])


class PracticeStart(QWidget):
    """The only question of a practice draft."""

    chosen = Signal(object)  # a Side, or None: by chance
    roster_wanted = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.short = wrapped()
        self.short.setStyleSheet(f"color: {COLOURS['accent_hover']}; font-weight: 600;")
        self.roster_button = Button("Open Heroes")
        self.roster_button.clicked.connect(self.roster_wanted)
        self.buttons = {side: Button(words, toolTip=tip) for side, words, tip in (
            (Side.MINE, "I pick first", "Or press M"),
            (Side.THEIRS, "Opponent picks first", "Or press O"),
            (None, "By chance", "Or press C"))}
        self._row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._row.setSpacing(12)
        for side, button in self.buttons.items():
            button.setAccessibleName(button.text())
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            button.clicked.connect(lambda _=False, s=side: self.chosen.emit(s))
            self._row.addWidget(button, 1)
        self.about = wrapped("The app plays the opponent. It is an exercise, not a strong "
                             "player. Nothing is saved or counted.", "muted")
        self.figures = wrapped(name="muted")
        self.roster_button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addWidget(self.short)
        column.addWidget(self.roster_button, 0, Qt.AlignmentFlag.AlignLeft)
        column.addLayout(self._row)
        column.addWidget(self.about)
        column.addWidget(self.figures)
        column.addStretch()

    def show_state(self, missing: int, figures: str, have_data: bool) -> None:
        if not have_data:
            said = ("No hero data yet, so no draft can be practised. See Settings.")
        elif missing:
            many = f"{missing} more Ready {'hero is' if missing == 1 else 'heroes are'} needed"
            said = (f"{many} for a full team. You can go on with all heroes you own: the "
                    "suggestions then include heroes that are not Ready.")
        else:
            said = ""
        self.short.setText(said)
        self.short.setVisible(bool(said))
        self.roster_button.setVisible(bool(missing) and have_data)
        self.figures.setText(figures)
        for button in self.buttons.values():
            button.setEnabled(have_data)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._shape()

    def _shape(self) -> None:
        narrow = self.width() < 760
        self._row.setDirection(QBoxLayout.Direction.TopToBottom if narrow
                               else QBoxLayout.Direction.LeftToRight)
        tall = 56 if narrow else max(76, min(220, self.window().height() // 6))
        for button in self.buttons.values():
            button.setFixedHeight(tall)
            button.setFont(title_font(16 if narrow else 20))
