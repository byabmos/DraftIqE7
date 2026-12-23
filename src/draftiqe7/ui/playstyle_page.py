"""Multi-select playstyle profile with beginner-friendly explanations."""

from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGridLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.roster import Playstyle
from draftiqe7.ui.controls import Card, FadeLabel
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import GAP, PAGE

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
        cards = QGridLayout(body)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(GAP)
        self.boxes: dict[Playstyle, QCheckBox] = {}
        self.descriptions: dict[Playstyle, QLabel] = {}
        for place, (style, label) in enumerate(PLAYSTYLE_LABELS.items()):
            cards.addWidget(self._card(style, label), place // 2, place % 2)
        cards.setRowStretch(len(PLAYSTYLE_LABELS), 1)
        cards.setColumnStretch(0, 1)
        cards.setColumnStretch(1, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)

        note = QLabel(
            "Choose any number. Hover over a style to learn about it. Once "
            "recommendations exist, your choices will change their priorities. They "
            "never hide heroes. The descriptions are general guidance, not verified "
            "game data.",
            objectName="muted",
        )
        note.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        title = FadeLabel(15)
        title.setText("How do you like to win?")
        layout.addWidget(title)
        layout.addWidget(note)
        layout.addWidget(scroll)

    def _card(self, style: Playstyle, label: str) -> QFrame:
        card = Card(EMBLEMS[style])
        card.setMinimumHeight(98)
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
