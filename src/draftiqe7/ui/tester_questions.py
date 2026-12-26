"""The Library in the tester version: many short questions in groups, one at a time.

The answers stay on this PC until the player saves them as a file, together with the drafts.
"""

from collections.abc import Callable, Iterable

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QVBoxLayout, QWidget

from draftiqe7.asking.told import Reply
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.stats import StatsBook
from draftiqe7.tester.questions import Answers, Group, Question, questions
from draftiqe7.ui.asking import Faces, QuestionCard
from draftiqe7.ui.controls import Button, Empty, FadeLabel
from draftiqe7.ui.library_parts import counted, row_of, wrapped
from draftiqe7.ui.pictures import HeroPictures

EVERYTHING = "All groups"


class QuestionsView(QWidget):
    file_wanted = Signal()  # everything as one file, to hand on
    ask_wanted = Signal()  # the player has a question or a tip of their own

    def __init__(self, answers: Answers, pictures: HeroPictures,
                 stats: Callable[[], StatsBook | None] = lambda: None) -> None:
        super().__init__()
        self.setAccessibleName("Questions for you")
        self._answers, self._stats = answers, stats
        self._all: list[Question] = []
        self._heroes: dict[str, Hero] = {}
        self._gone_by: list[str] = []  # in this visit, for the way back

        self.progress = FadeLabel(14)
        self.progress.setMinimumHeight(28)
        self.guide = wrapped("You know the game, and the app lacks what you know. Your answers "
                             "are opinions and change nothing by themselves. Skip what you like.",
                             "muted")
        self.groups = QComboBox()
        self.groups.setAccessibleName("What the questions are about")
        self.groups.currentIndexChanged.connect(lambda _: self._show())
        self.card = QuestionCard(Faces(pictures, self._heroes.get, self._name, lambda: {
            hero.name: hero.id for hero in self._heroes.values()}), "", large=True)
        self.card.answered.connect(self._answered)
        self.words = self.card.words
        self.back_button = Button("Back")
        self.back_button.setToolTip("Back to the question before")
        self.back_button.clicked.connect(self._back)
        self.empty = Empty("done")
        self.again_button = Button()
        self.again_button.clicked.connect(self._ask_again)
        self.save_button = Button("Send my drafts and answers", objectName="primary")
        self.save_button.clicked.connect(self.file_wanted)
        self.ask_button = Button("Ask or tell something yourself")
        self.ask_button.clicked.connect(self.ask_wanted)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.progress)
        layout.addWidget(self.guide)
        layout.addWidget(row_of(self.groups))
        layout.addWidget(self.card, 1)
        layout.addWidget(self.empty, 1)
        layout.addWidget(row_of(self.back_button, self.again_button, self.save_button,
                                self.ask_button))

    def _name(self, hero: str) -> str:
        return self._heroes[hero].name if hero in self._heroes else hero

    # What is asked

    def set_data(self, catalog: HeroCatalog, book: KnowledgeBook, mine: Iterable[str],
                 nicknamed: Iterable[str]) -> None:
        """New heroes, entries, statistics or an own roster. A question being answered stays."""
        self._heroes.clear()
        self._heroes.update({hero.id: hero for hero in catalog.heroes})
        self._all = questions(catalog, book, mine, nicknamed, self._stats())
        self._show()

    @property
    def unsaved(self) -> bool:
        """Something was typed for the question on the screen."""
        return self.card.ask is not None and bool(self.words.text().strip())

    @property
    def group(self) -> Group | None:
        chosen = self.groups.currentData()  # Qt gives a plain text back
        return Group(chosen) if chosen else None

    def open_questions(self, group: Group | None = None) -> list[Question]:
        return [one for one in self._all if one.id not in self._answers.given
                and group in (None, one.group)]

    def _show(self) -> None:
        """Fills the groups with their counts, and the card with what is open."""
        left, chosen = self.open_questions(), self.group
        self.groups.blockSignals(True)
        self.groups.clear()
        self.groups.addItem(f"{EVERYTHING} ({len(left)})", None)
        for group in Group:
            many = sum(one.group is group for one in left)
            if many or group is chosen:
                self.groups.addItem(f"{group.value} ({many})", group)
        self.groups.setCurrentIndex(max(0, self.groups.findData(chosen)))
        self.groups.blockSignals(False)
        self.card.show_asks([one.ask for one in left if chosen in (None, one.group)])
        given = self._answers.given
        self.progress.setText(f"{counted(len(left), 'question')} left · "
                              f"{sum(not one.skipped for one in given.values())} answered")
        done = not self.card.asks
        self.card.setVisible(not done)
        self.empty.setVisible(done)
        self.empty.say(*(("No more questions here", "Choose another group above.") if left else
                         ("No more questions", "Thank you! New ones come with new heroes.")))
        self.save_button.setVisible(bool(self._answers.unsaved))
        self.again_button.setText(f"Ask the skipped ones again ({self._answers.skipped})")
        self.again_button.setVisible(done and bool(self._answers.skipped))
        self.back_button.setVisible(bool(self._gone_by))

    # Answering

    def _answered(self, key: str, reply: Reply) -> None:
        ask = next((one.ask for one in self._all if one.id == key), None)
        if ask is None:
            return
        if reply.skipped:
            self._answers.skip(ask)
        else:
            self._answers.give(ask, self._name(reply.hero) if reply.hero else reply.choice,
                               reply.words)
        if key not in self._gone_by:
            self._gone_by.append(key)
        self._show()

    def _back(self) -> None:
        """The one before is asked anew, unless it is in a file already."""
        while self._gone_by:
            key = self._gone_by.pop()
            answer = self._answers.given.get(key)
            if answer is None or answer.saved or not any(one.id == key for one in self._all):
                continue
            self._answers.take_back(key)
            self.groups.setCurrentIndex(0)
            self._show()
            self.card.show_asks([next(one.ask for one in self._all if one.id == key),
                                 *(ask for ask in self.card.asks if ask.id != key)], first=True)
            self.words.setText(answer.words)
            return
        self._show()

    def _ask_again(self) -> None:
        self._answers.ask_skipped_again()
        self._gone_by = []
        self._show()

    # In a file

    @property
    def answers(self) -> Answers:
        return self._answers

    def saved(self, keys: Iterable[str]) -> None:
        self._answers.mark_saved(keys)
        self._show()
