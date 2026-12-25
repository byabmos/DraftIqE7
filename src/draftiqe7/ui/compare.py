"""Two heroes beside each other, in the figures of one group: nothing is worked out from them."""

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QVBoxLayout

from draftiqe7.stats import HeroStats, Measure, PairStats, Scope, StatsBook
from draftiqe7.ui.charts import percent
from draftiqe7.ui.library_parts import wrapped
from draftiqe7.ui.theme import title_font

LINES = ((Measure.PICK, "Picked"), (Measure.WIN, "Won"), (Measure.BAN, "Banned after a pick"),
         (Measure.PREBAN, "Pre-banned"), (Measure.FIRST, "First pick"))


class Compare(QFrame):
    """The hero of the page and one the player chooses. The choice stays from hero to hero."""

    changed = Signal()  # it needs more room now, or less

    def __init__(self, box: QComboBox, name: Callable[[str], str]) -> None:
        super().__init__(objectName="panel")
        self.box, self._name = box, name
        self._asked: tuple[StatsBook, str, Scope] | None = None
        self.title = wrapped("Beside another hero")
        self.title.setFont(title_font(12))
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(14)
        self._grid.setVerticalSpacing(4)
        for column, stretch in enumerate((5, 3, 3)):
            self._grid.setColumnStretch(column, stretch)
        self.lines: list[tuple[str, str, str]] = []  # as they stand there
        self.together = wrapped()
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 12, 14, 12)
        column.setSpacing(8)
        for part in (self.title, box):
            column.addWidget(part)
        column.addLayout(self._grid)
        column.addWidget(self.together)
        box.currentIndexChanged.connect(lambda _: (self._fill(), self.changed.emit()))

    def minimumSizeHint(self) -> QSize:
        return QSize(200, super().minimumSizeHint().height())

    def show_hero(self, book: StatsBook, hero: str, scope: Scope, others: Sequence[str]) -> None:
        self._asked = book, hero, scope
        chosen = self.box.currentData()
        self.box.blockSignals(True)
        self.box.clear()
        self.box.addItem("Choose a hero", None)
        for other in sorted(others, key=self._name):
            if other != hero:
                self.box.addItem(self._name(other), other)
        self.box.setCurrentIndex(max(0, self.box.findData(chosen)))
        self.box.blockSignals(False)
        self._fill()

    def _fill(self) -> None:
        while self._grid.count():
            old = self._grid.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.lines = []
        other = self.box.currentData()
        if other is not None and self._asked is not None:
            book, hero, scope = self._asked
            self._compare(book.hero(hero, scope), book.hero(other, scope))
            self._say_pair(book.matchup(hero, other, scope), book.pair(hero, other, scope))
        self.together.setVisible(bool(self.lines) and bool(self.together.text()))

    def _compare(self, one: HeroStats | None, two: HeroStats | None) -> None:
        if one is None or two is None:
            return
        self._line("", self._name(one.hero), self._name(two.hero), kind="caption")
        for measure, words in LINES:
            a, b = getattr(one, measure), getattr(two, measure)
            if a is not None or b is not None:
                self._line(words, *(percent(figure.value) if figure else "too few matches"
                                    for figure in (a, b)))

    def _line(self, *words: str, kind: str = "") -> None:
        row = len(self.lines)
        self.lines.append(words)
        for column, text in enumerate(words):
            label = wrapped(text, kind if kind else "" if column else "muted")
            label.setAlignment(Qt.AlignmentFlag.AlignRight if column
                               else Qt.AlignmentFlag.AlignLeft)
            if column:
                label.setAccessibleName(f"{words[0]}, {self.lines[0][column]}: {text}")
            self._grid.addWidget(label, row, column)
            label.show()  # at once, so that the panel knows its new height

    def _say_pair(self, against: PairStats | None, together: PairStats | None) -> None:
        said = []
        if against is not None:
            said.append(f"Against {self._name(against.other)}, {self._name(against.hero)} won "
                        f"{percent(against.win.value)} of {against.win.sample:,} matches.")
        if together is not None:
            said.append(f"Together they won {percent(together.win.value)} of "
                        f"{together.win.sample:,} matches.")
        self.together.setText(" ".join(said))

