"""The Library in the tester version: one short question at a time, always to be skipped.

The answers stay on this PC. The tester reads them and saves them as a file to hand on.
"""

from collections.abc import Iterable

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.tester.questions import LONGEST, Answers, How, Question, questions
from draftiqe7.ui.controls import Button, Empty, FadeLabel
from draftiqe7.ui.library_parts import counted, row_of, wrapped
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.welcome import scrolled

_FACE = 96


class _Face(QWidget):
    """A hero the question is about, with the name below."""

    def __init__(self, name: str, picture) -> None:
        super().__init__()
        face = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter)
        face.setPixmap(picture)
        said = QLabel(name, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(face)
        layout.addWidget(said)
        self.setMinimumWidth(_FACE + 24)


class QuestionsView(QWidget):
    save_wanted = Signal(str, object)  # the text to look at, and the keys of its answers
    ask_wanted = Signal()  # the tester has a question or a tip of their own

    def __init__(self, answers: Answers, pictures: HeroPictures) -> None:
        super().__init__()
        self.setAccessibleName("Questions for you")
        self._answers, self._pictures = answers, pictures
        self._all: list[Question] = []
        self._heroes: dict = {}
        self._gone_by: list[str] = []  # in this visit, for the way back
        self.question: Question | None = None
        self.choice = ""

        self.progress = FadeLabel(14)
        self.progress.setMinimumHeight(28)
        self.guide = wrapped("You have played for long: what do you know? Your answers are "
                             "opinions and change nothing in the app by themselves. Skip what "
                             "you are not sure of.", "muted")
        self.faces = QVBoxLayout()
        self._holder: QWidget | None = None
        self.text = wrapped(name="sectionTitle")
        self._choices = QVBoxLayout()
        self._row: QWidget | None = None
        self.buttons: dict[str, Button] = {}
        self.words = QPlainTextEdit()
        self.words.setTabChangesFocus(True)
        self.words.setMinimumHeight(64)
        self.words.setMaximumHeight(110)
        self.words.textChanged.connect(self._allow)
        self.next_button = Button("Next question")
        self.next_button.clicked.connect(self._next)
        self.skip_button = Button("Skip")
        self.skip_button.clicked.connect(self._skip)
        self.back_button = Button("Back")
        self.back_button.setToolTip("Back to the question before")
        self.back_button.clicked.connect(self._back)
        self.panel = QFrame(objectName="panel")
        inside = QVBoxLayout(self.panel)
        inside.setContentsMargins(20, 18, 20, 18)
        inside.setSpacing(14)
        inside.addLayout(self.faces)
        inside.addWidget(self.text)
        inside.addLayout(self._choices)
        inside.addWidget(self.words)
        inside.addWidget(row_of(self.next_button, self.skip_button, self.back_button))
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.addWidget(self.panel)
        column.addStretch(1)
        self.area = scrolled(body)

        self.empty = Empty("done")
        self.again_button = Button()
        self.again_button.clicked.connect(self._ask_again)
        self.save_button = Button("", objectName="primary")
        self.save_button.clicked.connect(self._save)
        self.ask_button = Button("Ask or tell something yourself")
        self.ask_button.clicked.connect(self.ask_wanted)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.progress)
        layout.addWidget(self.guide)
        layout.addWidget(self.area, 1)
        layout.addWidget(self.empty, 1)
        layout.addWidget(row_of(self.again_button, self.save_button, self.ask_button))

    # What is asked

    def set_data(self, catalog: HeroCatalog, book: KnowledgeBook, mine: Iterable[str],
                 nicknamed: Iterable[str]) -> None:
        """New heroes, entries or an own roster. A question being answered stays."""
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._all = questions(catalog, book, mine, nicknamed)
        if self.question not in self._all or not self.unsaved:
            self._show_next()
        else:
            self._count()

    @property
    def unsaved(self) -> bool:
        """Something was chosen or typed for the question on the screen."""
        return self.question is not None and bool(
            self.choice or self.words.toPlainText().strip())

    def _show_next(self) -> None:
        self._show(next((one for one in self._all if one.id not in self._answers.given), None))

    def _show(self, question: Question | None) -> None:
        before, self.question, self.choice = self.question, question, ""
        self._count()
        if question is None:
            self.empty.say("No more questions", "Thank you! New ones may come with an update.")
            return
        if question is before and self.buttons and not self.words.toPlainText():
            return
        self._holder = self._swap(self.faces, self._holder, row_of(*(
            _Face(self._heroes[hero].name, self._pictures.icon(self._heroes[hero]).pixmap(
                QSize(_FACE, _FACE))) for hero in question.heroes if hero in self._heroes)))
        self._holder.setVisible(bool(question.heroes))
        self.text.setText(question.text)
        self.buttons = {}
        if question.how is How.CHOICE:
            group = QButtonGroup(self)
            for choice in question.choices:
                button = Button(choice)
                button.setCheckable(True)
                button.setMinimumHeight(44)
                button.clicked.connect(lambda _=False, c=choice: self.choose(c))
                group.addButton(button)
                self.buttons[choice] = button
        self._row = self._swap(self._choices, self._row, row_of(*self.buttons.values(), gap=10))
        self._row.setVisible(bool(self.buttons))
        self.words.setPlainText("")
        self.words.setPlaceholderText(question.hint)
        self.words.setAccessibleName(question.hint or "Your answer")
        self.words.setVisible(bool(question.hint))
        # Where there is nothing to say beside it, a tap is the whole answer.
        self.next_button.setVisible(bool(question.hint))
        self._allow()
        reveal(self.panel, slide=4)

    @staticmethod
    def _swap(layout: QVBoxLayout, old: QWidget | None, new: QWidget) -> QWidget:
        if old is not None:
            layout.removeWidget(old)
            old.hide()
            old.deleteLater()
        layout.addWidget(new)
        return new

    def _count(self) -> None:
        given = self._answers.given
        left = sum(one.id not in given for one in self._all)
        answered = sum(not one.skipped for one in given.values())
        self.progress.setText(f"{counted(left, 'question')} left · {answered} answered")
        for widget in (self.area, self.guide):
            widget.setVisible(self.question is not None)
        self.empty.setVisible(self.question is None)
        many = len(self._answers.unsaved)
        self.save_button.setVisible(bool(many))
        self.save_button.setText(f"Save my answers ({many})")
        self.again_button.setText(f"Ask the skipped ones again ({self._answers.skipped})")
        self.again_button.setVisible(self.question is None and bool(self._answers.skipped))
        self.back_button.setVisible(bool(self._gone_by))

    # Answering

    def choose(self, choice: str) -> None:
        self.choice = choice
        for name, button in self.buttons.items():
            button.setChecked(name == choice)
            button.setText(f"✓ {name}" if name == choice else name)
        self._allow()
        if not self.question.hint:
            self._next()

    def _allow(self) -> None:
        if self.question is not None:
            self.next_button.setEnabled(bool(
                self.choice if self.question.how is How.CHOICE
                else self.words.toPlainText().strip()))

    def _went_by(self) -> None:
        self._gone_by.append(self.question.id)
        self.words.setPlainText("")
        self._show_next()
        first = next(iter(self.buttons.values()), self.words)
        (first if self.question is not None else self.ask_button).setFocus()

    def _next(self) -> None:
        self._answers.give(self.question, self.choice, self.words.toPlainText()[:LONGEST])
        self._went_by()

    def _skip(self) -> None:
        self._answers.skip(self.question)
        self._went_by()

    def _back(self) -> None:
        """The one before is asked anew, unless it is in a file already."""
        while self._gone_by:
            key = self._gone_by.pop()
            answer = self._answers.given.get(key)
            question = next((one for one in self._all if one.id == key), None)
            if question is None or answer is None or answer.saved:
                continue
            self._answers.take_back(key)
            self._show(question)
            if answer.choice in self.buttons and question.hint:
                self.choose(answer.choice)
            self.words.setPlainText(answer.words)
            return
        self._count()

    def _ask_again(self) -> None:
        self._answers.ask_skipped_again()
        self._gone_by = []
        self._show_next()

    # Saving

    def _save(self) -> None:
        self.save_wanted.emit(self._answers.text(), list(self._answers.unsaved))

    def saved(self, keys: Iterable[str]) -> None:
        """They are in a file now."""
        self._answers.mark_saved(keys)
        self._count()
