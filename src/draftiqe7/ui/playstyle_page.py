"""Multi-select playstyle profile with beginner-friendly explanations.

The cards stand one to a row in small and upright windows, two in ordinary ones and three in
wide ones, where they stay together in the middle.
"""

from PySide6.QtCore import QEvent, QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.roster import Playstyle
from draftiqe7.ui.controls import Card, FadeLabel
from draftiqe7.ui.library_parts import Form, form_of
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import GAP, LARGE_TEXT, OWN_DENSITY, PAGE, is_large, pick

PLAYSTYLE_LABELS = {
    Playstyle.STANDARD: "Standard",
    Playstyle.TANK_TURN_TWO: "Tank / turn two",
    Playstyle.AGGRESSIVE_TEMPO: "Aggressive / tempo",
    Playstyle.CONTROL: "Control",
    Playstyle.COUNTERATTACK_BRUISER: "Counterattack / bruiser",
    Playstyle.FLEXIBLE: "Flexible",
}

# General drafting ideas, not verified game data and not hero recommendations.
PLAYSTYLE_DESCRIPTIONS = {
    Playstyle.STANDARD: (
        "A balanced team with a bit of everything: damage, durability and support. "
        "Draft to cover your team's gaps. Typical fits: reliable heroes that work in "
        "many line-ups."
    ),
    Playstyle.TANK_TURN_TWO: (
        "Expect the opponent to move first, survive it, then strike back. Draft "
        "protection early. Typical fits: tough heroes, healers, shields and cleanses."
    ),
    Playstyle.AGGRESSIVE_TEMPO: (
        "Move first and win quickly, before the opponent gets going. Draft speed and "
        "damage that work together. Typical fits: fast heroes, turn boosters and "
        "heavy hitters."
    ),
    Playstyle.CONTROL: (
        "Stop the opponent from using their plan. Draft answers to their key heroes. "
        "Typical fits: heroes that disable, weaken or remove buffs."
    ),
    Playstyle.COUNTERATTACK_BRUISER: (
        "Win longer fights by staying alive and hitting back. Draft a sturdy front "
        "line. Typical fits: heroes with both durability and damage, especially ones "
        "that respond when attacked."
    ),
    Playstyle.FLEXIBLE: (
        "No fixed plan: adapt to what the opponent picks. Keep your options open early "
        "and answer later. Typical fits: versatile heroes that suit several team styles."
    ),
}


COLUMNS = {Form.SMALL: 1, Form.PORTRAIT: 1, Form.STANDARD: 2, Form.WIDE: 3, Form.VERY_WIDE: 3}
# The widest the page gets before it is centred.
WIDEST = {Form.WIDE: 1650, Form.VERY_WIDE: 1800, Form.PORTRAIT: 1100}

EMBLEMS = {
    Playstyle.STANDARD: "balance", Playstyle.TANK_TURN_TWO: "shield",
    Playstyle.AGGRESSIVE_TEMPO: "bolt", Playstyle.CONTROL: "lock",
    Playstyle.COUNTERATTACK_BRUISER: "swords", Playstyle.FLEXIBLE: "paths",
}


class PlaystylePage(QWidget):
    def __init__(self, repo: ProfileRepository, parent=None):
        super().__init__(parent)
        self._repo = repo
        self._profile_id: int | None = None

        body = QWidget(objectName="scrollBody")
        self._grid = QGridLayout(body)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self.boxes: dict[Playstyle, QCheckBox] = {}
        self.descriptions: dict[Playstyle, QLabel] = {}
        self.cards = [self._card(style, label) for style, label in PLAYSTYLE_LABELS.items()]
        self.columns = 0

        self._scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        scroll.viewport().installEventFilter(self)

        note = QLabel(
            "Choose any number. Hover over a style to learn about it. Your "
            "choices change the order of the suggestions in a draft. They "
            "never hide heroes. The descriptions are general guidance, not verified "
            "game data.",
            objectName="muted",
        )
        note.setWordWrap(True)

        self.content = QWidget()
        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        title = FadeLabel(15)
        title.setText("How do you like to win?")
        layout.addWidget(title)
        layout.addWidget(note)
        layout.addWidget(scroll)
        outer = QHBoxLayout(self)  # keeps the page together in the middle of a wide window
        outer.setContentsMargins(*PAGE)
        outer.addStretch(1)
        outer.addWidget(self.content, 1000)
        outer.addStretch(1)
        self._arrange(Form.STANDARD)

    def _arrange(self, form: Form) -> None:
        self.form = form
        columns = COLUMNS[form]
        large = bool(self.styleSheet())
        widest = WIDEST.get(form)
        self.content.setMaximumWidth(
            round(widest * (1.3 if large else 1)) if widest else 16_777_215)
        for card in self.cards:
            card.layout().setContentsMargins(74, pick(24, 20), 16, pick(12, 6))
            card.layout().setSpacing(pick(8, 4))
        if columns == self.columns:
            self._fit_cards()
            return
        for card in self.cards:
            self._grid.removeWidget(card)
        for place, card in enumerate(self.cards):
            self._grid.addWidget(card, place // columns, place % columns)
        for column in range(3):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        rows = (len(self.cards) + columns - 1) // columns
        for row in range(len(self.cards) + 1):
            self._grid.setRowStretch(row, 1 if row == rows else 0)  # what is left, below
        self.columns = columns
        self._fit_cards()

    def _fit_cards(self) -> None:
        """Where the rows stand in view, the cards share its height, up to a sensible one.

        Where they do not, the list is scrolled and each card is as high as its words need.
        """
        scale = 1.4 if self.styleSheet() else 1
        least, most = pick(98, 80), round(pick(300, 250) * scale)
        rows = (len(self.cards) + max(1, self.columns) - 1) // max(1, self.columns)
        share = (self._scroll.viewport().height() - (rows - 1) * self._grid.spacing()) // rows
        for card in self.cards:
            card.setMinimumHeight(max(round(least * scale), min(most, share)))

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.Resize:
            self._fit_cards()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        self._arrange(form_of(self.width(), self.height()))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange and hasattr(self, "content"):
            self._arrange(self.form)

    def minimumSizeHint(self) -> QSize:
        """What one card to a row needs; more columns must not keep the window wide."""
        return super().minimumSizeHint().boundedTo(QSize(500, 420))

    def _card(self, style: Playstyle, label: str) -> QFrame:
        card = Card(EMBLEMS[style])
        card.setProperty(OWN_DENSITY, True)  # its margins keep clear of the emblem
        # Rich text makes Qt wrap the tooltip instead of showing one long line.
        card.setToolTip(f"<p style='width: 320px'>{PLAYSTYLE_DESCRIPTIONS[style]}</p>")
        box = QCheckBox(label)
        box.setAccessibleDescription(PLAYSTYLE_DESCRIPTIONS[style])
        description = QLabel(PLAYSTYLE_DESCRIPTIONS[style], objectName="description")
        description.setWordWrap(True)
        description.hide()
        box.toggled.connect(description.setVisible)
        box.toggled.connect(self._save)
        box.toggled.connect(lambda chosen: self._mark(style, chosen))

        layout = QVBoxLayout(card)
        layout.setContentsMargins(74, 24, 16, 12)  # the emblem is to the left
        layout.setSpacing(8)
        layout.addWidget(box)
        layout.addWidget(description)
        layout.addStretch()
        self.boxes[style] = box
        self.descriptions[style] = description
        return card

    def load(self, profile_id: int) -> frozenset[Playstyle]:
        return self._repo.playstyles(profile_id)

    def show_profile(self, profile_id: int, loaded: frozenset[Playstyle] | None = None) -> None:
        self._profile_id = profile_id
        self._render(self.load(profile_id) if loaded is None else loaded)

    def _render(self, chosen: frozenset[Playstyle]) -> None:
        self._shown = chosen
        for style, box in self.boxes.items():
            box.blockSignals(True)
            box.setChecked(style in chosen)
            box.blockSignals(False)
            self.descriptions[style].setVisible(style in chosen)
            self._mark(style, style in chosen)

    def _mark(self, style: Playstyle, chosen: bool) -> None:
        self.boxes[style].parentWidget().chosen.to(chosen)

    def _save(self):
        chosen = [style for style, box in self.boxes.items() if box.isChecked()]
        if save(self, lambda: self._repo.set_playstyles(self._profile_id, chosen)):
            self._shown = frozenset(chosen)
        else:
            self._render(self._shown)
