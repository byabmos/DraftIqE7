"""Ownership, readiness, temporary unavailability and speed for one profile."""

import logging
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from abmos_rta_coach.db.repositories import ProfileRepository
from abmos_rta_coach.models.hero import HeroCatalog
from abmos_rta_coach.roster import Readiness, eligible_hero_ids, is_eligible
from abmos_rta_coach.ui.saving import save

READINESS_LABELS = {
    Readiness.READY: "Ready",
    Readiness.BUILT: "Built (improvable)",
    Readiness.IN_PROGRESS: "In progress",
    Readiness.PLANNED: "Planned",
}
NOT_OWNED = "Not owned"
HEADERS = ["Hero", "Element", "Class", "Readiness", "Unavailable", "Speed", "Can be recommended"]
NAME, ELEMENT, HERO_CLASS, READINESS, UNAVAILABLE, SPEED, ELIGIBLE = range(len(HEADERS))


class _SteadyComboBox(QComboBox):
    """Ignores the mouse wheel so scrolling the list cannot change a choice."""

    def wheelEvent(self, event):
        event.ignore()


class _SteadySpinBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


def _padded(control: QWidget) -> QWidget:
    """Give a control inside a table cell some breathing room."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 6, 0, 6)  # the stylesheet already pads the sides
    layout.addWidget(control)
    return holder


class RosterPage(QWidget):
    def __init__(self, repo: ProfileRepository, catalog: HeroCatalog, parent=None):
        super().__init__(parent)
        self._repo = repo
        self._catalog = catalog
        self._profile_id: int | None = None

        self.search = QLineEdit(placeholderText="Search heroes by name")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._apply_filter)
        self.owned_only = QCheckBox("Owned only")
        self.owned_only.toggled.connect(self._apply_filter)
        self.include_built = QCheckBox("Also recommend Built heroes")
        self.include_built.toggled.connect(self._set_include_built)
        self.summary = QLabel(objectName="muted")

        self.table = QTableWidget(len(catalog.heroes), len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(46)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(NAME, QHeaderView.ResizeMode.Stretch)

        # Fixed widths: automatic sizing does not allow for controls inside cells.
        for column, width in ((READINESS, 180), (UNAVAILABLE, 105), (SPEED, 90)):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(column, width)

        self.readiness: dict[str, QComboBox] = {}
        self.unavailable: dict[str, QCheckBox] = {}
        self.speed: dict[str, QSpinBox] = {}
        for row, hero in enumerate(catalog.heroes):
            self._build_row(row, hero)

        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.owned_only)
        filters.addWidget(self.include_built)
        filters.setSpacing(16)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 14)
        layout.setSpacing(12)
        layout.addLayout(filters)
        layout.addWidget(self.table)
        layout.addWidget(self.summary)

    def _build_row(self, row, hero):
        texts = {NAME: hero.name, ELEMENT: hero.element or "Unknown",
                 HERO_CLASS: hero.hero_class or "Unknown", ELIGIBLE: ""}
        for column, text in texts.items():
            self.table.setItem(row, column, QTableWidgetItem(text))

        combo = _SteadyComboBox()
        combo.addItem(NOT_OWNED, None)
        for level, label in READINESS_LABELS.items():
            combo.addItem(label, level.value)
        combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        combo.setAccessibleName(f"Readiness of {hero.name}")
        combo.currentIndexChanged.connect(lambda _, h=hero.id: self._set_readiness(h))

        box = QCheckBox()
        box.setAccessibleName(f"{hero.name} temporarily unavailable")
        box.toggled.connect(lambda value, h=hero.id: self._set_unavailable(h, value))

        spin = _SteadySpinBox()
        spin.setRange(0, 999)
        spin.setSpecialValueText("-")  # 0 means not recorded
        spin.setKeyboardTracking(False)
        spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        spin.setAccessibleName(f"Speed of {hero.name}")
        spin.valueChanged.connect(lambda value, h=hero.id: self._set_speed(h, value))

        self.table.setCellWidget(row, READINESS, _padded(combo))
        self.table.setCellWidget(row, UNAVAILABLE, _padded(box))
        self.table.setCellWidget(row, SPEED, _padded(spin))
        self.readiness[hero.id] = combo
        self.unavailable[hero.id] = box
        self.speed[hero.id] = spin

    def load(self, profile_id: int):
        """Read everything this screen shows for a profile."""
        return self._repo.get(profile_id), self._repo.roster(profile_id)

    def show_profile(self, profile_id: int, loaded=None) -> None:
        self._shown = loaded or self.load(profile_id)
        self._profile_id = profile_id
        self.refresh()

    def refresh(self) -> None:
        """Make every control match what was last read, without writing anything."""
        profile, roster = self._shown
        eligible = eligible_hero_ids(roster, self._catalog.ids(), include_built=profile.include_built)

        self._set_silently(self.include_built, lambda w: w.setChecked(profile.include_built))
        for row, hero in enumerate(self._catalog.heroes):
            entry = roster.get(hero.id)
            combo, box, spin = self.readiness[hero.id], self.unavailable[hero.id], self.speed[hero.id]
            index = combo.findData(entry.readiness.value) if entry else 0
            self._set_silently(combo, lambda w: w.setCurrentIndex(index))
            self._set_silently(box, lambda w: w.setChecked(bool(entry and entry.unavailable)))
            self._set_silently(spin, lambda w: w.setValue((entry.speed or 0) if entry else 0))
            box.setEnabled(entry is not None)
            spin.setEnabled(entry is not None)
            if entry is None:
                status = "No: not owned"
            elif is_eligible(entry, include_built=profile.include_built):
                status = "Yes"
            elif entry.unavailable:
                status = "No: unavailable"
            else:
                status = f"No: {READINESS_LABELS[entry.readiness].lower()}"
            self.table.item(row, ELIGIBLE).setText(status)
        self.summary.setText(
            f"Owned: {len(roster.keys() & self._catalog.ids())}   "
            f"Can be recommended: {len(eligible)}"
        )
        self._apply_filter()

    @staticmethod
    def _set_silently(widget, change):
        widget.blockSignals(True)
        change(widget)
        widget.blockSignals(False)

    def _apply_filter(self) -> None:
        wanted = self.search.text().strip().casefold()
        for row, hero in enumerate(self._catalog.heroes):
            hidden = wanted not in hero.name.casefold()
            if self.owned_only.isChecked() and self.readiness[hero.id].currentData() is None:
                hidden = True
            self.table.setRowHidden(row, hidden)

    def _set_readiness(self, hero_id):
        value = self.readiness[hero_id].currentData()
        if value is None:
            self._store(lambda: self._repo.remove_hero(self._profile_id, hero_id))
        else:
            self._store(
                lambda: self._repo.set_readiness(self._profile_id, hero_id, Readiness(value))
            )

    def _set_unavailable(self, hero_id, value):
        self._store(lambda: self._repo.set_unavailable(self._profile_id, hero_id, value))

    def _set_speed(self, hero_id, value):
        self._store(lambda: self._repo.set_speed(self._profile_id, hero_id, value or None))

    def _set_include_built(self, value):
        self._store(lambda: self._repo.set_include_built(self._profile_id, value))

    def _store(self, change):
        save(self, change)
        try:
            self._shown = self.load(self._profile_id)
        except sqlite3.Error:  # keep the last values read
            logging.getLogger("abmos_rta_coach").warning("Could not reread", exc_info=True)
        self.refresh()  # undoes on screen a change that was not stored
