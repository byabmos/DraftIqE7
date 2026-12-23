"""Ownership, readiness, temporary unavailability and speed for one profile."""

import logging
import sqlite3
from datetime import date

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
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

from draftiqe7.catalog import ANY, HeroIndex
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness, eligible_hero_ids, is_eligible
from draftiqe7.ui.controls import Empty
from draftiqe7.ui.hero_panel import HeroPanel
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import COLOURS, GAP, PAGE

READINESS_LABELS = {
    Readiness.READY: "Ready",
    Readiness.BUILT: "Built (improvable)",
    Readiness.IN_PROGRESS: "In progress",
    Readiness.PLANNED: "Planned",
}
NOT_OWNED = "Not owned"
HEADERS = ["Hero", "Element", "Class", "Readiness", "Unavailable", "Speed", "Recommend?"]
NAME, ELEMENT, HERO_CLASS, READINESS, UNAVAILABLE, SPEED, ELIGIBLE = range(len(HEADERS))
PORTRAIT_SIZE = 40


class _SteadyComboBox(QComboBox):
    """Ignores the mouse wheel so scrolling the list cannot change a choice."""

    def wheelEvent(self, event):
        event.ignore()


class _SteadySpinBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


class _RowControls(dict):
    """Creates a hero's controls the first time any of them is needed.

    Controls are by far the slowest part of this screen, so only rows that have
    been on screen, or are asked for by hero ID, get them.
    """

    def __init__(self, build):
        super().__init__()
        self._build = build

    def __missing__(self, hero_id):
        self._build(hero_id)
        return self[hero_id]


def _age(updated: date, today: date) -> str:
    days = (today - updated).days
    if days < 0:
        return "dated in the future"
    return {0: "today", 1: "1 day ago"}.get(days, f"{days} days ago")


def _credit(catalog: HeroCatalog) -> str:
    if not catalog.heroes:
        return "No hero data is installed."
    if not catalog.data_ready:
        return (f"Invented sample data {catalog.data_version}, not Epic Seven data. "
                f"{catalog.attribution()}")
    return (f"Hero data of {catalog.updated:%Y-%m-%d} ({_age(catalog.updated, date.today())}). "
            f"Epic Seven content belongs to Smilegate. "
            f"Sources: {', '.join(source.name for source in catalog.sources)}.")


def _padded(control: QWidget) -> QWidget:
    """Give a control inside a table cell some breathing room."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 6, 0, 6)  # the stylesheet already pads the sides
    layout.addWidget(control)
    return holder


def _filter_box(label: str, values: tuple[str, ...], unknown: bool) -> QComboBox:
    box = _SteadyComboBox()
    box.setAccessibleName(f"Filter by {label}")
    box.addItem(f"Any {label}", ANY)
    for value in values:
        box.addItem(value, value)
    if unknown:
        box.addItem(f"Unknown {label}", None)
    return box


class RosterPage(QWidget):
    changed = Signal()  # ownership, readiness or anything else of a hero

    def __init__(
        self,
        repo: ProfileRepository,
        catalog: HeroCatalog,
        portraits: PortraitStore | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self._portraits = portraits or PortraitStore(None)
        self.pictures = HeroPictures(self._portraits)
        self._index = HeroIndex(catalog)
        self.missing_portraits: list[str] = []  # hero IDs
        self._repo = repo
        self._catalog = catalog
        self._profile_id: int | None = None

        self.search = QLineEdit(placeholderText="Search heroes by name")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(140)
        self.search.textChanged.connect(self._apply_filter)
        self.owned_only = QCheckBox("Owned only")
        self.owned_only.toggled.connect(self._apply_filter)
        self.include_built = QCheckBox("Also recommend Built heroes")
        self.include_built.toggled.connect(self._set_include_built)
        heroes = catalog.heroes
        self.element_filter = _filter_box(
            "element", catalog.elements, any(h.element is None for h in heroes))
        self.class_filter = _filter_box(
            "class", catalog.classes, any(h.hero_class is None for h in heroes))
        for box in (self.element_filter, self.class_filter):
            box.currentIndexChanged.connect(self._apply_filter)
        self.summary = QLabel(objectName="muted")
        self.credit = QLabel(_credit(catalog), objectName="muted")
        self.credit.setWordWrap(True)
        self.credit.setTextFormat(Qt.TextFormat.PlainText)  # text from data files
        self.credit.setToolTip("\n".join([
            *(source.attribution for source in catalog.sources),
            "Known: " + ", ".join(f"{label} {known} of {total}"
                                  for label, (known, total) in catalog.coverage().items())]))

        self.table = QTableWidget(len(catalog.heroes), len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(50)
        self.table.setIconSize(QSize(PORTRAIT_SIZE, PORTRAIT_SIZE))
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)  # names are never squeezed

        # Fixed widths: automatic sizing does not allow for controls inside cells.
        for column, width in ((READINESS, 155), (UNAVAILABLE, 100), (SPEED, 85)):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.table.setColumnWidth(column, width)

        self._rows = {hero.id: row for row, hero in enumerate(catalog.heroes)}
        self._shown = None
        self.readiness: dict[str, QComboBox] = _RowControls(self._build_controls)
        self.unavailable: dict[str, QCheckBox] = _RowControls(self._build_controls)
        self.speed: dict[str, QSpinBox] = _RowControls(self._build_controls)
        self.table.verticalScrollBar().valueChanged.connect(self._build_visible)
        self.panel = HeroPanel(catalog)
        self.panel.hide()
        self.panel.closed.connect(self.close_details)
        # A click or Enter opens the panel. While it is open it follows the arrow keys.
        self.table.currentCellChanged.connect(self._follow_row)
        self.table.cellClicked.connect(self._show_row)
        self.table.cellActivated.connect(self._show_row)
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.close_details)
        self.table.viewport().installEventFilter(self)
        for row, hero in enumerate(catalog.heroes):
            self._build_row(row, hero)

        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.element_filter)
        filters.addWidget(self.class_filter)
        filters.addWidget(self.owned_only)
        filters.addWidget(self.include_built)
        filters.setSpacing(16)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        layout.addLayout(filters)
        body = QHBoxLayout()
        body.setSpacing(GAP)
        self.empty = Empty("search")
        self.empty.say("No hero fits these filters", "Change the name or the filters above.")
        self.empty.hide()
        body.addWidget(self.table, 1)
        body.addWidget(self.empty, 1)
        body.addWidget(self.panel)
        layout.addLayout(body, 1)
        layout.addWidget(self.summary)
        layout.addWidget(self.credit)
        if self.missing_portraits:
            logging.getLogger("draftiqe7").info(
                "%d of %d heroes have no portrait", len(self.missing_portraits), len(heroes))

    def _build_row(self, row, hero):
        texts = {NAME: hero.name, ELEMENT: hero.element or "Unknown",
                 HERO_CLASS: hero.hero_class or "Unknown", ELIGIBLE: ""}
        for column, text in texts.items():
            self.table.setItem(row, column, QTableWidgetItem(text))

        item = self.table.item(row, NAME)
        item.setIcon(self.pictures.icon(hero))
        missing = hero.id in self.pictures.missing
        if missing:
            self.missing_portraits.append(hero.id)
        item.setToolTip(f"{hero.name} (no portrait)" if missing else hero.name)

    def _build_controls(self, hero_id: str) -> None:
        row = self._rows[hero_id]
        hero = self._catalog.heroes[row]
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

        # Recorded first, so that nothing below can start building this row again.
        self.readiness[hero.id] = combo
        self.unavailable[hero.id] = box
        self.speed[hero.id] = spin
        self.table.setCellWidget(row, READINESS, _padded(combo))
        self.table.setCellWidget(row, UNAVAILABLE, _padded(box))
        self.table.setCellWidget(row, SPEED, _padded(spin))
        if self._shown is not None:
            self._show_entry(hero_id)

    def _build_visible(self) -> None:
        """Give controls to the rows on screen, and a screenful either side."""
        height = self.table.viewport().height()
        previous = None
        for row, hero in enumerate(self._catalog.heroes):
            if self.table.isRowHidden(row):
                continue
            top = self.table.rowViewportPosition(row)
            if top > 2 * height:
                break
            if top < -height:
                continue
            # Rows may be created out of order, so state the Tab order in full.
            for control in (self.readiness, self.unavailable, self.speed):
                if previous is not None:
                    QWidget.setTabOrder(previous, control[hero.id])
                previous = control[hero.id]

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize:
            self._build_visible()
        return super().eventFilter(watched, event)

    def show_hero(self, hero_id: str) -> None:
        """Show a hero in the panel beside the list."""
        hero = self._catalog.heroes[self._rows[hero_id]]
        if self.panel.hero_id != hero_id:
            self.panel.show_hero(hero, self._portraits.load(hero))
        self._open_panel(True)

    def close_details(self) -> None:
        self._open_panel(False)
        self.table.setFocus()

    def _open_panel(self, shown: bool) -> None:
        opening = shown and self.panel.isHidden()
        self.panel.setVisible(shown)
        for column in (ELEMENT, HERO_CLASS):  # the panel says these; the list needs the room
            self.table.setColumnHidden(column, shown)
        if opening:
            self.layout().activate()
            reveal(self.panel)

    def _follow_row(self, row: int, *_) -> None:
        if not self.panel.isHidden():
            self._show_row(row)

    def _show_row(self, row: int, *_) -> None:
        if row >= 0:
            self.show_hero(self._catalog.heroes[row].id)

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
        eligible = eligible_hero_ids(
            roster, self._catalog.ids(), include_built=profile.include_built)

        self._set_silently(self.include_built, lambda w: w.setChecked(profile.include_built))
        for row, hero in enumerate(self._catalog.heroes):
            entry = roster.get(hero.id)
            if hero.id in self.readiness:
                self._show_entry(hero.id)
            if entry is None:
                status = "No: not owned"
            elif is_eligible(entry, include_built=profile.include_built):
                status = "Yes"
            elif entry.unavailable:
                status = "No: unavailable"
            else:
                status = f"No: {READINESS_LABELS[entry.readiness].lower()}"
            item = self.table.item(row, ELIGIBLE)
            item.setText(status)
            item.setForeground(QColor(COLOURS["accent" if status == "Yes" else "muted"]))
        self.summary.setText(
            f"Owned: {len(roster.keys() & self._catalog.ids())}   "
            f"Can be recommended: {len(eligible)}   "
            f"Without portrait: {len(self.missing_portraits)}"
        )
        self._apply_filter()

    def _show_entry(self, hero_id: str) -> None:
        entry = self._shown[1].get(hero_id)
        combo, box, spin = self.readiness[hero_id], self.unavailable[hero_id], self.speed[hero_id]
        index = combo.findData(entry.readiness.value) if entry else 0
        self._set_silently(combo, lambda w: w.setCurrentIndex(index))
        self._set_silently(box, lambda w: w.setChecked(bool(entry and entry.unavailable)))
        self._set_silently(spin, lambda w: w.setValue((entry.speed or 0) if entry else 0))
        box.setEnabled(entry is not None)
        spin.setEnabled(entry is not None)

    @staticmethod
    def _set_silently(widget, change):
        widget.blockSignals(True)
        change(widget)
        widget.blockSignals(False)

    def _apply_filter(self) -> None:
        matches = {
            hero.id
            for hero in self._index.search(
                self.search.text(),
                element=self.element_filter.currentData(),
                hero_class=self.class_filter.currentData(),
            )
        }
        if self.owned_only.isChecked() and self._shown is not None:
            matches &= self._shown[1].keys()
        for row, hero in enumerate(self._catalog.heroes):
            self.table.setRowHidden(row, hero.id not in matches)
        nothing = not matches and bool(self._catalog.heroes)
        self.table.setVisible(not nothing)
        self.empty.setVisible(nothing)
        self._build_visible()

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
            logging.getLogger("draftiqe7").warning("Could not reread", exc_info=True)
        self.refresh()  # undoes on screen a change that was not stored
        self.changed.emit()
