"""What one imported hero wears, exactly as the file had it. Nothing here can be changed."""

from collections import Counter

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.account.model import Account, AccountHero, GearPiece, Slot, Stat
from draftiqe7.ui.controls import Button, FadeLabel
from draftiqe7.ui.theme import GAP

HEADERS = ["Piece", "Set", "Main stat", "Substats"]
WIDEST = 1100
# The other stats are flat numbers.
PERCENT = {Stat.CRITICAL_CHANCE, Stat.CRITICAL_DAMAGE, Stat.EFFECTIVENESS, Stat.EFFECT_RESISTANCE,
           Stat.ATTACK_PERCENT, Stat.HEALTH_PERCENT, Stat.DEFENSE_PERCENT}


def stat_words(stat: Stat | None, value: int | None) -> str:
    """For example "Attack 8%". What the file does not say is written as unknown."""
    name = "Unknown stat" if stat is None else stat.removesuffix("_percent")
    amount = "unknown" if value is None else f"{value}{'%' if stat in PERCENT else ''}"
    return f"{name.replace('_', ' ').capitalize()} {amount}"


def piece_words(slot: Slot, piece: GearPiece | None) -> tuple[str, str, str, str]:
    """One text for each column."""
    if piece is None:
        return f"{slot.capitalize()}: none", "", "", ""
    level = "level unknown" if piece.level is None else f"level {piece.level}"
    return (f"{slot.capitalize()} +{piece.enhance}\n"
            f"{(piece.rarity or 'rarity unknown').capitalize()}, {level}",
            (piece.gear_set or "unknown").capitalize(),
            stat_words(piece.main_stat, piece.main_value),
            "\n".join(stat_words(substat.stat, substat.value) for substat in piece.substats)
            or "None")


def hero_words(hero: AccountHero) -> str:
    artifact = "none in the file"
    if hero.artifact:
        level = "level unknown" if hero.artifact_level is None else f"level {hero.artifact_level}"
        artifact = f"{hero.artifact}, {level}"
    facts = [f"Artifact: {artifact}"]
    for name, value in (("Imprint value", hero.imprint),
                        ("Exclusive equipment value", hero.equipment_value),
                        ("Stars", hero.stars), ("Speed worked out by the optimizer", hero.speed)):
        facts.append(f"{name}: {'unknown' if value is None else value}")
    return ". ".join(facts) + "."


class GearView(QWidget):
    closed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        title = FadeLabel(15)
        title.setText("Imported gear")
        self.heroes = QComboBox()
        self.heroes.setAccessibleName("Imported hero")
        self.heroes.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.heroes.setMinimumContentsLength(20)
        self.heroes.setMaxVisibleItems(16)
        self.heroes.currentIndexChanged.connect(self._show_hero)
        self.back_button = Button("Back")
        self.back_button.clicked.connect(self.closed)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel("Hero"))
        row.addWidget(self.heroes)
        row.addStretch()
        row.addWidget(self.back_button)
        self.about = QLabel()
        self.about.setTextFormat(Qt.TextFormat.PlainText)
        self.about.setWordWrap(True)

        self.table = QTableWidget(len(Slot), len(HEADERS))
        self.table.setAccessibleName("Gear of this hero")
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setTabKeyNavigation(False)
        self.table.setMinimumHeight(110)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.sectionResized.connect(lambda *_: self._fit_rows())

        column = QWidget()
        column.setMaximumWidth(WIDEST)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(title)
        layout.addLayout(row)
        layout.addWidget(self.about)
        layout.addWidget(self.table, 1)
        around = QHBoxLayout(self)
        around.setContentsMargins(0, 0, 0, 0)
        around.addStretch(1)
        around.addWidget(column, 1000)
        around.addStretch(1)

    def fill(self, account: Account) -> None:
        self._account = account
        listed = sorted(account.heroes, key=lambda hero: (hero.name.casefold(), hero.place))
        self._heroes, seen = listed, Counter()
        self.heroes.blockSignals(True)
        self.heroes.clear()
        for hero in listed:
            seen[hero.name] += 1
            again = f" (copy {seen[hero.name]})" if seen[hero.name] > 1 else ""
            self.heroes.addItem(hero.name + again)
        self.heroes.blockSignals(False)
        self._show_hero()

    def _show_hero(self) -> None:
        index = self.heroes.currentIndex()
        hero = self._heroes[index] if 0 <= index < len(self._heroes) else None
        self.about.setText(hero_words(hero) if hero else "The import holds no heroes.")
        worn = {piece.slot: piece for piece in self._account.worn(hero.place)} if hero else {}
        for row, slot in enumerate(Slot):
            for column, text in enumerate(piece_words(slot, worn.get(slot))):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                item.setToolTip(text)
                self.table.setItem(row, column, item)
        self._fit_rows()

    def _fit_rows(self) -> None:
        self.table.resizeRowsToContents()
        for row in range(self.table.rowCount()):  # some air between the pieces
            self.table.setRowHeight(row, self.table.rowHeight(row) + 10)
