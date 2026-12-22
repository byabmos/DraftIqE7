"""Multi-select playstyle profile."""

from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from abmos_rta_coach.db.repositories import ProfileRepository
from abmos_rta_coach.roster import Playstyle

PLAYSTYLE_LABELS = {
    Playstyle.STANDARD: "Standard",
    Playstyle.TANK_TURN_TWO: "Tank / turn two",
    Playstyle.AGGRESSIVE_TEMPO: "Aggressive / tempo",
    Playstyle.CONTROL: "Control",
    Playstyle.COUNTERATTACK_BRUISER: "Counterattack / bruiser",
    Playstyle.FLEXIBLE: "Flexible",
}


class PlaystylePage(QWidget):
    def __init__(self, repo: ProfileRepository, parent=None):
        super().__init__(parent)
        self._repo = repo
        self._profile_id: int | None = None

        layout = QVBoxLayout(self)
        note = QLabel(
            "Choose any number. Once recommendations exist, these will change their "
            "priorities. They never hide heroes."
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        self.boxes: dict[Playstyle, QCheckBox] = {}
        for style, label in PLAYSTYLE_LABELS.items():
            box = QCheckBox(label)
            box.toggled.connect(self._save)
            layout.addWidget(box)
            self.boxes[style] = box
        layout.addStretch()

    def show_profile(self, profile_id: int) -> None:
        self._profile_id = profile_id
        chosen = self._repo.playstyles(profile_id)
        for style, box in self.boxes.items():
            box.blockSignals(True)
            box.setChecked(style in chosen)
            box.blockSignals(False)

    def _save(self):
        chosen = [style for style, box in self.boxes.items() if box.isChecked()]
        self._repo.set_playstyles(self._profile_id, chosen)
