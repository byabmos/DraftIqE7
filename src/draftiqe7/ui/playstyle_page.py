"""The six playstyles: their names, what each means, and the cards that choose them.

The app has no page of its own for them any more: they are explained in the first start, and
chosen there and on the draft screen. The module keeps its name because the screens take the
labels from it.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.roster import Playstyle
from draftiqe7.ui.controls import Card
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import GAP, OWN_DENSITY

PLAYSTYLE_LABELS = {
    Playstyle.STANDARD: "Standard",
    Playstyle.TANK_TURN_TWO: "Tank / turn two",
    Playstyle.AGGRESSIVE_TEMPO: "Aggressive / tempo",
    Playstyle.CONTROL: "Control",
    Playstyle.COUNTERATTACK_BRUISER: "Counterattack / bruiser",
    Playstyle.FLEXIBLE: "Flexible",
}

# One sentence each, as approved for the first start (docs/design/redesign.md).
PLAYSTYLE_SHORT = {
    Playstyle.STANDARD: "A bit of everything",
    Playstyle.TANK_TURN_TWO: "Survive the first hit, then win",
    Playstyle.AGGRESSIVE_TEMPO: "Move first and hit first",
    Playstyle.CONTROL: "Stop them from acting",
    Playstyle.COUNTERATTACK_BRUISER: "Counterattack and outlast",
    Playstyle.FLEXIBLE: "Let the draft decide",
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

EMBLEMS = {
    Playstyle.STANDARD: "balance", Playstyle.TANK_TURN_TWO: "shield",
    Playstyle.AGGRESSIVE_TEMPO: "bolt", Playstyle.CONTROL: "lock",
    Playstyle.COUNTERATTACK_BRUISER: "swords", Playstyle.FLEXIBLE: "paths",
}
_CARD_WIDTH = 330  # below this a card's sentence would break into too many lines


class _StyleCard(Card):
    """The whole card is the tick box."""

    def __init__(self, style: Playstyle) -> None:
        super().__init__(EMBLEMS[style])
        self.setProperty(OWN_DENSITY, True)  # its margins keep clear of the emblem
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"<p style='width: 320px'>{PLAYSTYLE_DESCRIPTIONS[style]}</p>")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.box = QCheckBox(PLAYSTYLE_LABELS[style])
        self.box.setAccessibleDescription(PLAYSTYLE_DESCRIPTIONS[style])
        self.words = QLabel(PLAYSTYLE_SHORT[style], objectName="muted")
        self.words.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(74, 16, 14, 14)  # the emblem is to the left
        layout.setSpacing(4)
        layout.addStretch()
        layout.addWidget(self.box)
        layout.addWidget(self.words)
        layout.addStretch()
        self.setMinimumHeight(88)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
                event.position().toPoint()):
            self.box.setFocus()
            self.box.toggle()


class StyleCards(QWidget):
    """Choose any number of styles; each choice is stored for the profile at once."""

    chosen = Signal()

    def __init__(self, repo: ProfileRepository, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._repo = repo
        self._profile_id: int | None = None
        self._shown: frozenset[Playstyle] = frozenset()
        self.cards = {style: _StyleCard(style) for style in PLAYSTYLE_LABELS}
        self.boxes = {style: card.box for style, card in self.cards.items()}
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self.columns = 0
        for box in self.boxes.values():
            box.toggled.connect(self._save)
        self._arrange(2)

    def _arrange(self, columns: int) -> None:
        if columns == self.columns:
            return
        for card in self.cards.values():
            self._grid.removeWidget(card)
        for place, card in enumerate(self.cards.values()):
            self._grid.addWidget(card, place // columns, place % columns)
        for column in range(3):
            self._grid.setColumnStretch(column, 1 if column < columns else 0)
        self.columns = columns

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange(max(1, min(3 if self.width() >= 1000 else 2,
                                 self.width() // _CARD_WIDTH)))

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(min(hint.width(), _CARD_WIDTH))
        return hint

    def show_profile(self, profile_id: int) -> None:
        self._profile_id = profile_id
        self._render(self._repo.playstyles(profile_id))

    def _render(self, chosen: frozenset[Playstyle]) -> None:
        self._shown = chosen
        for style, box in self.boxes.items():
            box.blockSignals(True)
            box.setChecked(style in chosen)
            box.blockSignals(False)
            self.cards[style].chosen.to(style in chosen)

    def _save(self) -> None:
        picked = [style for style, box in self.boxes.items() if box.isChecked()]
        if save(self, lambda: self._repo.set_playstyles(self._profile_id, picked)):
            self._render(frozenset(picked))
            self.chosen.emit()
        else:
            self._render(self._shown)
