"""A match is a mode, not a page. While one is on, the four pages are gone.

The Draft, Mock Battle and Arena pages stand here as they are, under one line with "Leave".
Leaving keeps what was entered; Home then leads back to it. Nothing about a match is stored
here: what is open is read from the pages each time.
"""

from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from draftiqe7.draft.state import Draft
from draftiqe7.ui.controls import Button
from draftiqe7.ui.icons import icon


class Mode(StrEnum):
    WORLD_ARENA = "world_arena"
    ARENA = "arena"
    MOCK_BATTLE = "mock_battle"
    PRACTICE = "practice"


NAMES = {Mode.WORLD_ARENA: "World Arena (RTA)", Mode.ARENA: "Arena",
         Mode.MOCK_BATTLE: "Mock Battle", Mode.PRACTICE: "Practice"}
START = {Mode.WORLD_ARENA: "Start draft", Mode.ARENA: "Start attack",
         Mode.MOCK_BATTLE: "Start Mock Battle", Mode.PRACTICE: "Start practice"}
LINES = {Mode.WORLD_ARENA: "Pre-bans, five picks each, one ban each.",
         Mode.ARENA: "Your four against a Defense Team.",
         Mode.MOCK_BATTLE: "In a room, by its Battle Rules.",
         Mode.PRACTICE: "Against an invented opponent. Nothing is saved."}


class MatchView(QWidget):
    """The three pages of a match. `draft`, `mock` and `arena` give the pages of now, which
    are made anew when new hero data comes."""

    left = Signal()  # back to the pages

    def __init__(self, draft: Callable[[], QWidget], mock: Callable[[], QWidget],
                 arena: Callable[[], QWidget]) -> None:
        super().__init__()
        self._draft, self._mock, self._arena = draft, mock, arena
        self.mode: Mode | None = None  # None: the four pages are in view
        self._after: Callable[[], None] | None = None  # where practice leads instead of Home
        self.leave_button = Button(icon("back"), "Leave", objectName="tool")
        self.leave_button.setToolTip("Back to Home. What you entered is kept (Alt+Left)")
        self.leave_button.setAccessibleName("Leave")
        self.leave_button.clicked.connect(self.leave)
        self.title = QLabel(objectName="matchTitle")
        self.score_button = Button("Score and options", objectName="tool")
        self.score_button.setToolTip("How this Mock Battle stands, and what is set in the room")
        self.score_button.clicked.connect(lambda: self.show_page(self._mock()))
        for button in (self.leave_button, self.score_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click leaves the keys alone
        self.bar = QHBoxLayout()
        self.bar.setContentsMargins(12, 0, 12, 0)
        self.bar.setSpacing(10)
        for part in (self.leave_button, self.title):
            self.bar.addWidget(part)
        self.bar.addStretch(1)
        self.bar.addWidget(self.score_button)
        self.pages = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(self.bar)
        layout.addWidget(self.pages, 1)
        back = QShortcut(QKeySequence("Alt+Left"), self)
        back.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        back.activated.connect(self.leave)

    def put(self, _name: str, widget: QWidget) -> None:
        self.pages.addWidget(widget)

    def replace(self, old: QWidget, new: QWidget) -> None:
        shown = self.pages.currentWidget() is old
        self.pages.insertWidget(self.pages.indexOf(old), new)
        self.pages.removeWidget(old)
        if shown:
            self.pages.setCurrentWidget(new)

    # What is open

    def open_in(self, mode: Mode) -> str | None:
        """The words that lead back to what is open in this mode, if anything is."""
        page, mock = self._draft(), self._mock()
        own, result = page.own_draft
        going = bool(own.actions) and not (own.finished and result)
        if mode is Mode.WORLD_ARENA:
            return "Back to your draft" if going and own.mock is None else None
        if mode is Mode.PRACTICE:
            return "Back to your practice" if page.practice.on and page.practice.started else None
        if mode is Mode.ARENA:
            fight = self._arena().fight
            return "Back to your attack" if fight.defence and fight.kept is None else None
        if own.mock is not None and (going or not own.actions):
            return (f"Back to Round {own.mock.number}" if own.mock.room.best_of > 1
                    else "Back to your Mock Battle")
        standing = mock.standing
        return "Back to your Mock Battle" if standing and not standing.next.over else None

    def words(self, mode: Mode) -> str:
        return self.open_in(mode) or START[mode]

    # In and out

    def enter(self, mode: Mode, after: Callable[[], None] | None = None) -> bool:
        """Begin in this mode, or go on where it was left. False: the player said No to
        ending another draft. `after`: where practice leads when it ends, instead of Home."""
        page, mock, arena = self._draft(), self._mock(), self._arena()
        if mode is not Mode.PRACTICE and page.practice.on:
            page.practice.stop(follow=False)  # the real draft is needed now
        if mode in (Mode.WORLD_ARENA, Mode.MOCK_BATTLE) and not self._make_room(mode):
            return False
        self.mode, self._after = mode, after
        if mode is Mode.ARENA:
            if arena.fight.kept is not None:
                arena.next_defence()
            self.show_page(arena)
        elif mode is Mode.MOCK_BATTLE:
            mock.refresh()
            going = mock.running is not None and mock.pages.currentWidget() is not mock.draft_mode
            self.show_page(page if going else mock)
        else:
            if mode is Mode.PRACTICE:
                page.practice.start(after=self._practised)
            self.show_page(page)
        return True

    def _make_room(self, mode: Mode) -> bool:
        """There is one draft at a time. One of another kind is ended first, and one that is
        finished with its result makes room by itself. Nothing is lost: it is in My drafts."""
        page, mock = self._draft(), self._mock()
        draft: Draft = page.draft
        other = (draft.mock is None) is (mode is Mode.MOCK_BATTLE)
        if draft.actions and (other or draft.finished and page._result()):
            page.end_draft()
            return not page.draft.actions
        if other and draft.mock is not None:  # a round without a step yet
            (mock._not_now if mock.running else page._begin_anew)()
        return True

    def show_page(self, widget: QWidget) -> None:
        """One of the three pages, in the mode that belongs to it."""
        page = self._draft()
        if widget is self._mock():
            if page.practice.on:  # a round is drafted on the draft page
                page.practice.stop(follow=False)
                widget.refresh()
            self.mode = Mode.MOCK_BATTLE
        elif widget is self._arena():
            self.mode = Mode.ARENA
        elif self.mode in (None, Mode.ARENA) or page.practice.on:
            self.mode = (Mode.PRACTICE if page.practice.on else Mode.MOCK_BATTLE
                         if page.draft.mock is not None else Mode.WORLD_ARENA)
        self.title.setText(NAMES[self.mode])
        self.score_button.setVisible(self.mode is Mode.MOCK_BATTLE and widget is page)
        self.pages.setCurrentWidget(widget)

    def _practised(self) -> None:
        """Practice has ended, by Stop or Done."""
        after, self._after, self.mode = self._after, None, None
        (after or self.left.emit)()

    def leave(self) -> None:
        """Back to the pages. What is open stays; what is finished goes to My drafts."""
        page, mode = self._draft(), self.mode
        if page.practice.on and (self._after or not page.practice.started
                                 or page.draft.finished):
            page.practice.stop()  # which leads on
            return
        self.mode = None
        if (mode in (Mode.WORLD_ARENA, Mode.MOCK_BATTLE) and not page.practice.on
                and page.draft.finished and page._result()):
            page.end_draft()
        self.left.emit()
