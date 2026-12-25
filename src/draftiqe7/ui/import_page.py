"""Importing the player's account from another program's file: choose, check, store, undo.

The page asks one question, "Take these heroes?", with everything ticked and readiness
taken from the gear. All else is under "Change details". Nothing is stored before the answer,
and what the player set by hand stays unless the player ticks it.
"""

import logging
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.account.changes import Changes
from draftiqe7.account.groups import InUse, in_use
from draftiqe7.account.model import Account, Choices, ImportRefused, Kind, Speeds
from draftiqe7.account.preview import Preview, after, gear_words, make_preview
from draftiqe7.account.reading import READERS, Reader, how_tested, read_account
from draftiqe7.db.builds import (
    ImportRepository,
    ImportResult,
    ImportSummary,
    StoredImport,
    UndoPlan,
)
from draftiqe7.db.repair import Repair
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import Readiness, RosterEntry
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui.controls import Button, FadeLabel, Notice, WrapRow
from draftiqe7.ui.gear_view import GearView
from draftiqe7.ui.heroes_state import remember_file
from draftiqe7.ui.icons import icon
from draftiqe7.ui.import_changes import ChangesView
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.roster_page import READINESS_LABELS
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import GAP, PAGE

log = logging.getLogger("draftiqe7")

HEADERS = ["Hero", "Now", "After", "Gear", "Speed"]
HERO, NOW, AFTER, GEAR, SPEED = range(len(HEADERS))
SPEED_LABELS = {
    Speeds.FILL_GAPS: "Fill in my gaps",
    Speeds.REPLACE: "Replace mine too",
    Speeds.LEAVE: "Take no speeds",
}
SPEEDS_FOR_ALL = "This counts for every hero in the file that you own, ticked or not."
NOT_PROVED = "The file does not prove that you own a hero. Untick any you do not have."
SPEED_WARNING = (
    "The optimizer works these speeds out itself, by default as if level 85 gear were already "
    "reforged. They can differ from what the game shows.")
NOTE_TITLES = {
    Kind.CONFLICT: "Does not fit together", Kind.LEFT_OUT: "Left out",
    Kind.UNKNOWN: "Not known to this app", Kind.MISSING: "Missing in the file",
}
OLD_DAYS = 14  # from this age on the player is asked whether the file is still right
NAMES_SHOWN = 8
FEW_NAMES = 5  # in the one question; all names are under the details
FROM_GEAR = "As their gear says"
SHORT = {Readiness.READY: "Ready", Readiness.BUILT: "Built",
         Readiness.IN_PROGRESS: "In progress", Readiness.PLANNED: "Planned"}
READING, TEXT = 760, 1900  # widest useful width of text, and of the preview
WIDE = 1500
NARROW = 861  # in windows narrower than this the columns stand one above the other


@dataclass(frozen=True)
class _Found:
    """What reading a file in the background brought."""

    reader: Reader
    account: Account
    saved: datetime | None
    path: Path


def _names(names: Iterable[str], most: int = NAMES_SHOWN) -> str:
    listed = list(names)
    more = len(listed) - most
    return ", ".join(listed[:most]) + (f" and {more} more" if more > 0 else "")


def _some(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _entry_words(entry: RosterEntry | None) -> str:
    if entry is None:
        return "New"
    parts = [SHORT[entry.readiness]]
    if entry.speed is not None:
        parts.append(f"speed {entry.speed}")
    if entry.unavailable:
        parts.append("unavailable")
    return ", ".join(parts)


def _text(words: str = "", kind: str = "") -> QLabel:
    """A label that wraps and never treats text from a file as markup."""
    label = QLabel(words, objectName=kind)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    # Long words must not decide how narrow the window can become.
    label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def _panel(title: str) -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame(objectName="panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(14, 12, 14, 12)
    layout.setSpacing(8)
    layout.addWidget(QLabel(title.upper(), objectName="caption"))
    return panel, layout


def _scrolled(body: QWidget) -> QScrollArea:
    body.setObjectName("scrollBody")
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(body)
    return area


def _empty(layout) -> None:
    while layout.count():
        entry = layout.takeAt(0)
        if entry.widget() is not None:
            entry.widget().hide()
            entry.widget().deleteLater()


class _Ticks(QTableWidget):
    """A list of heroes whose tick changes with the space bar, whatever column is current."""

    def keyPressEvent(self, event) -> None:
        item = self.item(self.currentRow(), HERO)
        if event.key() == Qt.Key.Key_Space and item is not None:
            ticked = item.checkState() == Qt.CheckState.Checked
            item.setCheckState(Qt.CheckState.Unchecked if ticked else Qt.CheckState.Checked)
            return
        super().keyPressEvent(event)


class ImportPage(QWidget):
    changed = Signal()  # an import or its undoing changed the roster
    kept = Signal(str)  # a short confirmation
    left = Signal()  # done here: back to the heroes
    _read = Signal(int, object)  # which request, and a _Found or an ImportRefused

    def __init__(self, profiles: ProfileRepository, imports: ImportRepository,
                 catalog: HeroCatalog, parent=None, *, stats: StatsBook | None = None,
                 settings: AppSettings | None = None,
                 repair: Repair | None = None) -> None:
        super().__init__(parent)
        self._profiles, self._imports, self._catalog = profiles, imports, catalog
        self._stats, self._settings, self._repair = stats, settings, repair
        self._by_hand: set[str] = set()
        self._chosen: dict[str, Readiness] = {}  # picked for one hero
        self._in_use: InUse | None = None
        self._profile_id: int | None = None
        self._found: _Found | None = None
        self._preview: Preview | None = None
        self._request = 0
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._read.connect(self._finished_reading)

        self.views = QStackedWidget()
        self._start, self._check, self._result = (
            self._start_view(), self._check_view(), self._result_view())
        self.gear = GearView()
        self.gear.closed.connect(lambda: self._show(self._start, self.choose_button))
        for view in (self._start, self._check, self._result, self.gear):
            self.views.addWidget(view)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.addWidget(self.views)

    # Building the three views

    def _start_view(self) -> QWidget:
        title = FadeLabel(22)
        title.setText("Update from Fribbels")
        self.back_button = Button(icon("back"), "Your heroes")
        self.back_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.back_button.clicked.connect(self.left)
        reader = READERS[0]
        about = _text(f"Choose the save file of your optimizer ({reader.name}). Nothing is "
                      "stored before you say yes.")
        place = _text(f"Usually at: {reader.usual_place}", "muted")
        place.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                      | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        self.problem = Notice(kind="error")
        self.problem.hide()
        self.choose_button = Button(icon("import", "on_accent"), "Choose file…",
                                    objectName="primary")
        self.choose_button.clicked.connect(self._ask_file)
        self.reading = QLabel("", objectName="muted")
        row = QHBoxLayout()
        row.addWidget(self.choose_button)
        row.addWidget(self.reading, 1)

        self.tested = Notice(how_tested(reader), "info" if reader.tested_versions else "warning")
        never = _text("Nothing leaves this PC, and the file is only read. It never says: "
                      + "; ".join(reader.never_in_file) + ".", "muted")
        self.about_file = QWidget()
        inside = QVBoxLayout(self.about_file)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self.tested)
        inside.addWidget(never)
        self.about_file.hide()
        self.about_button = Button("About this file")
        self.about_button.setCheckable(True)
        self.about_button.toggled.connect(self.about_file.setVisible)
        more = QHBoxLayout()
        more.addWidget(self.about_button)
        more.addStretch()

        self.last_panel, inside = _panel("Last import of this profile")
        self.last = _text()
        inside.addWidget(self.last)
        self.changes_button = Button("What changed")
        self.changes_button.setCheckable(True)
        self.changes_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.last_changes = ChangesView()
        self.last_changes.hide()
        self.changes_button.toggled.connect(self.last_changes.setVisible)
        inside.addWidget(self.changes_button)
        inside.addWidget(self.last_changes)
        self.undo_button = Button(icon("undo"), "Undo this import…")
        self.undo_button.clicked.connect(self.ask_undo)
        self.gear_button = Button(icon("search"), "Show the gear")
        self.gear_button.setToolTip("Look at the gear of one imported hero")
        self.gear_button.clicked.connect(self.show_gear)
        self.repair_undo_button = Button(icon("undo"), "Undo the gear repair")
        self.repair_undo_button.clicked.connect(self.undo_repair)
        inside.addWidget(WrapRow([self.gear_button, self.undo_button],
                                 [self.repair_undo_button]))
        return self._centred([self.back_button, title, about, self.problem, row, place,
                              self.last_panel, more, self.about_file])

    def _result_view(self) -> QWidget:
        title = FadeLabel(22)
        title.setText("The import is stored")
        panel, inside = _panel("What happened")
        self.outcome = _text()
        inside.addWidget(self.outcome)
        changed, within = _panel("What changed")
        self.outcome_changes = ChangesView()
        within.addWidget(self.outcome_changes)
        self.done_button = Button("Done", objectName="primary")
        self.done_button.clicked.connect(self._done)
        self.undo_result_button = Button(icon("undo"), "Undo this import…")
        self.undo_result_button.clicked.connect(self.ask_undo)
        row = QHBoxLayout()
        row.addWidget(self.done_button)
        row.addWidget(self.undo_result_button)
        row.addStretch()
        return self._centred([title, panel, changed, row])

    def _centred(self, parts: list[QWidget | QHBoxLayout]) -> QScrollArea:
        """A column that is easy to read in a window of any width."""
        body, column = QWidget(), QWidget()
        column.setMaximumWidth(READING)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(GAP)
        for part in parts:
            layout.addWidget(part) if isinstance(part, QWidget) else layout.addLayout(part)
        layout.addStretch()
        around = QHBoxLayout(body)
        around.setContentsMargins(0, 0, 0, 0)
        around.addStretch(1)
        around.addWidget(column, 100)
        around.addStretch(1)
        return _scrolled(body)

    def _check_view(self) -> QWidget:
        title = FadeLabel(22)
        title.setText("Take these heroes?")
        self.summary = _text()
        self.warning = Notice(kind="warning")
        self.warning.hide()

        # Who is used in RTA now and who is geared. Without statistics there is one group.
        self.groups_panel, inside = _panel("Your heroes")
        self.groups = QVBoxLayout()
        self.groups.setSpacing(4)
        inside.addLayout(self.groups)

        self.import_button = Button(icon("done", "on_accent"), "Yes, take them",
                                    objectName="primary")
        self.import_button.clicked.connect(self.store)
        self.import_button.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.details_button = Button("Change details")
        self.details_button.setCheckable(True)
        self.details_button.toggled.connect(self._show_details)
        self.cancel_button = Button("Cancel")
        self.cancel_button.clicked.connect(self.cancel)
        buttons = WrapRow([self.import_button], [self.details_button, self.cancel_button])

        facts, inside = _panel("In the file")
        self._facts = QGridLayout()
        self._facts.setHorizontalSpacing(10)
        self._facts.setVerticalSpacing(5)
        self._facts.setColumnStretch(0, 1)
        inside.addLayout(self._facts)
        inside.addStretch()
        notes, inside = _panel("Please note")
        self._notes = QVBoxLayout()
        self._notes.setSpacing(6)
        inside.addLayout(self._notes)
        inside.addStretch()
        side = QWidget()
        self._side_order = QBoxLayout(QBoxLayout.Direction.TopToBottom, side)
        self._side_order.setContentsMargins(0, 0, 4, 0)
        self._side_order.setSpacing(GAP)
        self._side_order.addWidget(notes, 1)
        self._side_order.addWidget(facts, 1)
        self.side = _scrolled(side)
        self.side.setAccessibleName("What the file holds")

        self.details = QWidget()
        self._order = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.details)
        self._order.setContentsMargins(0, 0, 0, 0)
        self._order.setSpacing(GAP)
        self._order.addWidget(self._heroes_part())
        self._order.addWidget(self.side)
        self.details.hide()

        self.content = QWidget()
        self.content.setMaximumWidth(READING)
        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(self.summary)
        layout.addWidget(self.warning)
        layout.addWidget(self.groups_panel)
        layout.addWidget(buttons)
        layout.addWidget(self.details, 1)
        self._rest = QWidget()  # takes the height while the details are closed
        layout.addWidget(self._rest, 1)
        view = QWidget()
        around = QHBoxLayout(view)
        around.setContentsMargins(0, 0, 0, 0)
        around.addStretch(1)
        around.addWidget(self.content, 1000)
        around.addStretch(1)
        return view

    def _show_details(self, shown: bool) -> None:
        self.details_button.setText("Hide details" if shown else "Change details")
        self.details.setVisible(shown)
        self._rest.setVisible(not shown)
        self.groups_panel.setVisible(not shown)
        self.content.setMaximumWidth(TEXT if shown else READING)
        self._arrange()

    def _heroes_part(self) -> QWidget:
        self.readiness = QComboBox()
        self.readiness.addItem(FROM_GEAR, None)
        for readiness, label in READINESS_LABELS.items():
            self.readiness.addItem(label, readiness)
        self.speeds = QComboBox()
        for speeds, label in SPEED_LABELS.items():
            self.speeds.addItem(label, speeds)
        self.speeds.setToolTip(f"<p style='width: 320px'>{SPEEDS_FOR_ALL} {SPEED_WARNING}</p>")
        self.speeds.setAccessibleDescription(f"{SPEEDS_FOR_ALL} {SPEED_WARNING}")
        self.one = QComboBox()
        self.one.setAccessibleName("Readiness of the chosen hero")
        self.one.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.one.setMinimumContentsLength(14)
        self.one.currentIndexChanged.connect(self._choose_one)
        self.one_name = _text()
        groups = []
        for box, words, name in (
                (self.readiness, "Ticked heroes are", "Readiness of the ticked heroes"),
                (self.speeds, "Speeds, for all heroes in the file",
                 "Speeds, for all heroes in the file")):
            box.setAccessibleName(name)
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(12)
            box.currentIndexChanged.connect(self._update)
            box.setMaximumWidth(260)
            pair = QWidget()
            inside = QHBoxLayout(pair)
            inside.setContentsMargins(0, 0, 0, 0)
            inside.setSpacing(8)
            inside.addWidget(QLabel(words))
            inside.addWidget(box, 1)
            inside.addStretch()
            groups.append([pair])
        choices = WrapRow(*groups)

        self.table = _Ticks(0, len(HEADERS))
        self.table.setAccessibleName("Heroes in the file. Space changes the tick.")
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setTabKeyNavigation(False)  # Tab leads on to the buttons
        self.table.setMinimumHeight(110)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for column, mode in ((HERO, QHeaderView.ResizeMode.Stretch),
                             (NOW, QHeaderView.ResizeMode.Stretch),
                             (AFTER, QHeaderView.ResizeMode.Stretch),
                             (GEAR, QHeaderView.ResizeMode.Stretch),
                             (SPEED, QHeaderView.ResizeMode.ResizeToContents)):
            header.setSectionResizeMode(column, mode)
        self.table.itemChanged.connect(self._ticked)
        self.table.currentCellChanged.connect(lambda *_: self._show_one())

        self.tick_button = Button()
        self.tick_button.clicked.connect(self._tick_all)
        ticks = QHBoxLayout()
        ticks.setSpacing(10)
        ticks.addWidget(self.tick_button)
        ticks.addWidget(_text(NOT_PROVED, "muted"), 1)
        one = QHBoxLayout()
        one.setSpacing(8)
        one.addWidget(self.one_name, 1)
        one.addWidget(self.one)

        part = QWidget()
        layout = QVBoxLayout(part)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(choices)
        layout.addLayout(ticks)
        layout.addWidget(self.table, 1)
        layout.addLayout(one)
        return part

    # The shape of the window

    def _arrange(self) -> None:
        """The list beside what the file holds; above it in a narrow or upright window."""
        portrait = self.height() > self.width() or self.window().width() < NARROW
        wide = not portrait and self.width() >= WIDE
        across, down = QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.TopToBottom
        self._order.setDirection(down if portrait else across)
        self._side_order.setDirection(across if portrait or wide else down)
        # With large text the columns keep room for whole words; the list scrolls sideways.
        width = self.fontMetrics().horizontalAdvance
        narrow = self.width() < 700
        self.table.setColumnHidden(NOW, narrow)
        self.table.setColumnHidden(SPEED, narrow)
        self.side.setMinimumWidth(min(300, width("Heroes with an artifact: 2026-12-24") + 70))
        self.table.horizontalHeader().setMinimumSectionSize(
            max(64, width("Ready, 000")) if narrow else max(96, width("In progress, speed")))
        self._order.setStretch(0, 9 if portrait else 5)
        self._order.setStretch(1, 4 if portrait else 3 if wide else 2)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def minimumSizeHint(self) -> QSize:
        # All pages share one window, so this one must not ask for more than others need.
        needed = super().minimumSizeHint()
        return QSize(min(600, needed.width()), min(420, needed.height()))

    # Profiles

    def load(self, profile_id: int) -> ImportSummary | None:
        return self._imports.summary(profile_id)

    def show_profile(self, profile_id: int, loaded: ImportSummary | None = None) -> None:
        other = profile_id != self._profile_id
        self._profile_id = profile_id
        if other:  # a file that was being checked belongs to the profile it was opened in
            self._request += 1
            self._forget()
            self.problem.hide()
            self.views.setCurrentWidget(self._start)
        self._show_last(self.load(profile_id) if loaded is None else loaded)

    def _changes(self, view: ChangesView) -> Changes | None:
        found: list[Changes | None] = [None]
        try:
            found.append(self._imports.changes(self._profile_id))
        except sqlite3.Error:
            log.warning("The summary of the import could not be read", exc_info=True)
        view.show_changes(found[-1], {hero.id: hero.name for hero in self._catalog.heroes})
        return found[-1]

    def _show_last(self, summary: ImportSummary | None) -> None:
        self.last_panel.setVisible(summary is not None)
        self.changes_button.setChecked(False)
        self.changes_button.setVisible(self._changes(self.last_changes) is not None)
        repaired = bool(self._repair and self._repair.undoable(self._profile_id))
        self.repair_undo_button.setVisible(repaired)
        if summary is not None:
            reader = next((r.name for r in READERS if r.id == summary.format), "another program")
            self.last.setText(
                f"{summary.imported}: {_some(summary.heroes, 'hero', 'heroes')}, "
                f"{_some(summary.gear, 'piece', 'pieces')} of gear.")
            self.last.setToolTip(
                f"From the {reader}: {summary.recognised} heroes recognised, {summary.worn} "
                f"pieces worn, {_some(summary.saved_builds, 'saved build', 'saved builds')}.")

    def _done(self) -> None:
        self._show(self._start, self.choose_button)
        self.left.emit()

    def _show(self, view: QWidget, focus: QWidget) -> None:
        self.views.setCurrentWidget(view)
        focus.setFocus()
        reveal(view)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._found is not None:  # the roster may have been edited on its own page
            self._make_preview(keep_ticks=True)

    # Choosing and reading

    def _ask_file(self) -> None:
        reader = READERS[0]
        name, _ = QFileDialog.getOpenFileName(
            self, "Choose a save file", "", f"{reader.name} ({reader.file_types})")
        if name:
            self.open(Path(name))

    @property
    def checking(self) -> bool:
        """A file is being looked at and nothing is decided yet."""
        return self.views.currentWidget() is self._check

    def open(self, path: Path) -> None:
        """Read a file in the background, so that the window stays usable."""
        self.problem.hide()
        if not self._catalog.heroes:
            self.problem.say("Install the hero data first. Without it no hero in the file can be "
                             "recognised.", "error")
            return
        self._request += 1
        self.choose_button.setEnabled(False)
        self.reading.setText("Reading the file…")
        request = self._request
        self._pool.start(lambda: self._read_file(request, path))

    def _read_file(self, request: int, path: Path) -> None:
        try:
            reader, account = read_account(path)
            try:
                saved = datetime.fromtimestamp(path.stat().st_mtime)
            except (OSError, ValueError, OverflowError):
                saved = None
            result: object = _Found(reader, account, saved, path)
        except ImportRefused as refusal:
            result = refusal
        try:
            self._read.emit(request, result)
        except RuntimeError:
            pass  # the window has gone in the meantime

    def _finished_reading(self, request: int, result: object) -> None:
        self.choose_button.setEnabled(True)
        self.reading.setText("")
        if request != self._request:
            return  # another profile or file was chosen meanwhile
        if isinstance(result, ImportRefused):
            self.problem.say(f"Nothing was imported. {result}", "error")
            self.choose_button.setFocus()
            return
        self._found = result
        for box in (self.readiness, self.speeds):
            box.blockSignals(True)
        self.readiness.setCurrentIndex(0)
        self.speeds.setCurrentIndex(self.speeds.findData(Choices().speeds))
        for box in (self.readiness, self.speeds):
            box.blockSignals(False)
        self._chosen = {}
        self._in_use = self._used_now()
        self.details_button.setChecked(False)
        if self._make_preview():
            self._show(self._check, self.import_button)

    def _used_now(self) -> InUse | None:
        league: list[str | None] = [None]
        if self._settings is not None:
            save(self, lambda: league.append(
                load_rank(self._settings, self._profile_id).bracket))
        return in_use(self._stats, league[-1])

    def finish(self) -> None:
        """Wait for what is being read, before the window closes."""
        self._request += 1
        self._pool.waitForDone()

    def _forget(self) -> None:
        self._found = self._preview = None
        self._chosen = {}
        self.table.setRowCount(0)

    def cancel(self) -> None:
        self._forget()
        self._show(self._start, self.choose_button)

    # Checking

    def _make_preview(self, keep_ticks: bool = False) -> bool:
        rosters: list[dict[str, RosterEntry]] = []
        by_hand: list[set[str]] = []

        speeds: list[dict[str, int]] = []

        def read() -> None:
            speeds.append(self._imports.speeds(self._profile_id))
            rosters.append(self._profiles.roster(self._profile_id))
            by_hand.append(self._imports.by_hand(self._profile_id, rosters[0]))

        if not save(self, read):
            return False
        ticks, was_new = {}, {}
        if keep_ticks:
            ticks = self._ticks()
            was_new = {line.hero_id: line.is_new for line in self._preview.lines}
        self._preview = make_preview(self._found.account, self._catalog, rosters[0], speeds[0])
        self._by_hand = by_hand[0]
        # All ticked, except what the player set by hand. A tick the player changed is kept
        # while it still means the same.
        self._fill_table({
            line.hero_id: ticks[line.hero_id] if was_new.get(line.hero_id) is line.is_new
            and line.hero_id not in self._by_hand else line.hero_id not in self._by_hand
            for line in self._preview.lines})
        self._fill_facts()
        self._fill_notes()
        return True

    def _fill_table(self, ticks: dict[str, bool]) -> None:
        lines = self._preview.lines
        self.table.blockSignals(True)
        self.table.setRowCount(len(lines))
        for row, line in enumerate(lines):
            worn = [gear_words(self._preview.account.worn(copy.place)) for copy in line.copies]
            for column, text in ((HERO, line.name), (NOW, _entry_words(line.entry)), (AFTER, ""),
                                 (GEAR, line.proposal.reason),
                                 (SPEED, "Unknown" if line.speed is None else str(line.speed))):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                item.setToolTip("; ".join(worn) if column == GEAR else text)
                if column == HERO:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked if ticks[line.hero_id]
                                       else Qt.CheckState.Unchecked)
                self.table.setItem(row, column, item)
        if lines:
            self.table.setCurrentCell(0, HERO)
        self.table.blockSignals(False)
        self._update()

    def _ticks(self) -> dict[str, bool]:
        return {line.hero_id: self.table.item(row, HERO).checkState() == Qt.CheckState.Checked
                for row, line in enumerate(self._preview.lines)}

    def _all_new_ticked(self) -> bool:
        """Also true if nothing is new: then all that is left to do is to untick."""
        ticks = self._ticks()
        return all(ticks[line.hero_id] for line in self._preview.new)

    def _tick_all(self) -> None:
        """Tick every new hero, or none. Heroes already owned are ticked one by one only."""
        wanted = not self._all_new_ticked()
        self.table.blockSignals(True)
        for row, line in enumerate(self._preview.lines):
            if line.is_new or not wanted:
                self.table.item(row, HERO).setCheckState(
                    Qt.CheckState.Checked if wanted else Qt.CheckState.Unchecked)
        self.table.blockSignals(False)
        self._update()

    def _ticked(self, item: QTableWidgetItem) -> None:
        if item.column() == HERO:
            self._update()

    def choices(self) -> Choices:
        ticked = {hero_id for hero_id, on in self._ticks().items() if on}
        new = {line.hero_id for line in self._preview.new}
        level = self.readiness.currentData()
        # Qt turns an enum of words into a plain word on the way.
        return Choices(None if level is None else Readiness(level), frozenset(ticked & new),
                       frozenset(ticked - new), Speeds(self.speeds.currentData()),
                       {k: v for k, v in self._chosen.items() if k in ticked})

    def _line(self):
        row = self.table.currentRow()
        lines = self._preview.lines if self._preview else ()
        return lines[row] if 0 <= row < len(lines) else None

    def _show_one(self) -> None:
        """The readiness of the hero the list stands on."""
        line = self._line()
        self.one.blockSignals(True)
        self.one.clear()
        if line is not None:
            self.one.addItem(f"Gear: {SHORT[line.proposal.readiness]}", None)
            for level, label in READINESS_LABELS.items():
                self.one.addItem(label, level)
            chosen = self._chosen.get(line.hero_id)
            self.one.setCurrentIndex(self.one.findData(chosen) if chosen else 0)
            self.one_name.setText(f"{line.name}: {line.proposal.reason}")
        self.one.blockSignals(False)
        self.one.setEnabled(line is not None)

    def _choose_one(self) -> None:
        line = self._line()
        if line is None:
            return
        level = self.one.currentData()
        if level is None:
            self._chosen.pop(line.hero_id, None)
        else:
            self._chosen[line.hero_id] = Readiness(level)
            self.table.item(self.table.currentRow(), HERO).setCheckState(Qt.CheckState.Checked)
        self._update()

    def _results(self, choices: Choices) -> dict[str, RosterEntry]:
        """The heroes of the file as the roster would hold them."""
        found = {}
        for line in self._preview.lines:
            new = after(line.entry, line.hero_id, line.speed, choices,
                        line.proposal.readiness, line.speed_before)
            if new is not None:
                found[line.hero_id] = new
        return found

    def _update(self) -> None:
        """Show what the present choices would do, hero by hero and in a few words."""
        if self._preview is None:
            return
        choices = self.choices()
        results = self._results(choices)
        self.table.blockSignals(True)
        for row, line in enumerate(self._preview.lines):
            new = results.get(line.hero_id)
            if new == line.entry:
                words = "No change" if new else "Not added"
            else:
                words = _entry_words(new)
            item = self.table.item(row, AFTER)
            item.setText(words)
            tip = words
            if line.hero_id in self._by_hand and new and new.readiness is not (
                    line.proposal.readiness):
                tip = (f"You set {SHORT[new.readiness]}. The gear suggests "
                       f"{SHORT[line.proposal.readiness]}: tick to take that.")
            item.setToolTip(tip)
            hero = self.table.item(row, HERO)
            state = "ticked" if hero.checkState() == Qt.CheckState.Checked else "not ticked"
            hero.setData(Qt.ItemDataRole.AccessibleTextRole,
                         f"{line.name}, {state}. Now: {_entry_words(line.entry)}. "
                         f"After the import: {words}. {line.proposal.reason}.")
        self.table.blockSignals(False)
        done = self._all_new_ticked()
        self.tick_button.setText("Untick all" if done else "Tick all new heroes")
        self.tick_button.setEnabled(not done or any(self._ticks().values()))
        account = self._preview.account
        usable = bool(self._preview.lines) or not account.heroes
        self.summary.setText(self._summary(choices, results) if usable else
                             "None of these heroes is in the hero data, so there is nothing "
                             "to import.")
        self.import_button.setEnabled(usable)
        self._fill_groups(results)
        self._show_one()

    def _summary(self, choices: Choices, results: dict[str, RosterEntry]) -> str:
        lines = self._preview.lines
        new = sum(line.is_new and line.hero_id in results for line in lines)
        owned = len(self._preview.owned)
        first = [_some(len(lines), "hero", "heroes"), f"{new} new"]
        if owned:
            first.append(f"{owned} already yours")
        said = [", ".join(first) + "."]
        taken = [line for line in lines if line.hero_id in choices.add
                 or line.hero_id in choices.replace_readiness]
        if taken:
            counts = [(SHORT[level], sum(results[line.hero_id].readiness is level
                                         for line in taken)) for level in SHORT]
            bare = sum(not line.proposal.geared for line in taken)
            words = ", ".join(f"{count} {label}" for label, count in counts if count)
            if bare and bare == dict(counts)["Planned"]:
                words = words.replace(f"{bare} Planned", f"{bare} Planned (no gear)")
            from_gear = choices.readiness is None and not choices.chosen
            said.append(("From their gear: " if from_gear else "Readiness: ") + words + ".")
        changed = [(line.entry.speed if line.entry else None, results[line.hero_id].speed)
                   for line in lines if line.hero_id in results]
        filled = sum(old is None and new is not None for old, new in changed)
        updated = sum(old is not None and new != old for old, new in changed)
        if filled:
            said.append(f"{_some(filled, 'speed', 'speeds')} filled in.")
        if updated:
            said.append(f"{_some(updated, 'speed', 'speeds')} updated.")
        kept = sum(line.hero_id in self._by_hand
                   and line.hero_id not in choices.replace_readiness for line in lines)
        if kept:
            said.append(f"{kept} you set yourself {'stays' if kept == 1 else 'stay'} "
                        "as they are.")
        return " ".join(said)

    def _fill_groups(self, results: dict[str, RosterEntry]) -> None:
        """Used in RTA now or not, and in each group who is geared and who is not."""
        _empty(self.groups)
        lines = self._preview.lines
        used = self._in_use
        if used is None:
            found = [("All heroes in the file", lines)]
        else:
            found = [("Used in RTA now", [x for x in lines if x.hero_id in used.heroes]),
                     ("Others", [x for x in lines if x.hero_id not in used.heroes])]
        for title, members in found:
            if not members:
                continue
            bare = [line.name for line in members if not line.proposal.geared]
            geared = len(members) - len(bare)
            head = _text(f"{title}: {len(members)}")
            font = head.font()
            font.setBold(True)
            head.setFont(font)
            self.groups.addWidget(head)
            words = f"{geared} geared"
            if bare:
                words += f", {len(bare)} without gear: {_names(bare, FEW_NAMES)}"
            label = _text(words, "muted")
            label.setToolTip(_names(bare, 200))
            self.groups.addWidget(label)
        if used is None:
            self.groups.addWidget(_text("No statistics on this PC yet, so it cannot be said "
                                        "who is used in RTA now.", "muted"))
            return
        missing = [hero.name for hero in self._catalog.heroes if hero.id in used.heroes
                   and hero.id not in {line.hero_id for line in lines}]
        if missing:
            label = _text(f"Used in RTA now, not in your file: {len(missing)}. "
                          f"{_names(missing, FEW_NAMES)}", "muted")
            label.setToolTip(_names(missing, 200))
            self.groups.addWidget(label)
        self.groups.addWidget(_text(f"{used.source} Popular does not mean good.", "muted"))

    def _fill_facts(self) -> None:
        preview, account = self._preview, self._preview.account
        worn = sum(piece.worn_by is not None for piece in account.gear)
        tested = self._found.reader.tested_versions
        facts = [
            ("Saved", self._saved_words()),
            ("Heroes", len(account.heroes)),
            ("New for this profile", len(preview.new)),
            ("Already yours", len(preview.owned)),
            ("Unknown heroes", len(account.heroes) - len(preview.hero_ids())),
            ("Pieces of gear", len(account.gear)),
            ("Worn", worn), ("Not worn", len(account.gear) - worn),
            ("Locked in the optimizer", sum(piece.locked is True for piece in account.gear)),
            ("Heroes with an artifact", sum(bool(hero.artifact) for hero in account.heroes)),
            ("Saved builds", sum(len(hero.saved_builds) for hero in account.heroes)),
        ]
        _empty(self._facts)
        self._facts.addWidget(_text(
            f"Tested with version {', '.join(tested)}; this file does not name its version."
            if tested else "Not tested yet with a real, current file."), 0, 0, 1, 2)
        for row, (name, value) in enumerate(facts, 1):
            number = QLabel(str(value))
            number.setTextFormat(Qt.TextFormat.PlainText)
            self._facts.addWidget(_text(name, "muted"), row, 0)
            self._facts.addWidget(number, row, 1, Qt.AlignmentFlag.AlignRight)

    def _age(self) -> int | None:
        saved = self._found.saved
        return None if saved is None else (datetime.now().date() - saved.date()).days

    def _saved_words(self) -> str:
        return "Unknown" if self._found.saved is None else f"{self._found.saved:%Y-%m-%d}"

    def notes(self) -> list[tuple[str, list[str]]]:
        """Everything the player should know about this file, by kind."""
        preview, account = self._preview, self._preview.account
        found: dict[str, list[str]] = {title: [] for title in NOTE_TITLES.values()}
        differing = [line.name for line in preview.owned if line.speed_differs]
        if differing:
            found[NOTE_TITLES[Kind.CONFLICT]].append(
                f"Speeds other than yours: {len(differing)} ({_names(differing)})")
        for names, kind, text in (
                (preview.ambiguous, Kind.CONFLICT, "Names that more than one hero has"),
                (preview.unmatched, Kind.UNKNOWN, "Names that no hero has"),
                (preview.unknown_artifacts, Kind.UNKNOWN, "Names that no artifact has")):
            if names:
                found[NOTE_TITLES[kind]].append(f"{text}: {len(names)} ({_names(names)})")
        for remark in account.remarks:
            words = _names(remark.words or remark.heroes)
            found[NOTE_TITLES[remark.kind]].append(
                f"{remark.text[0].upper()}{remark.text[1:]}: {remark.count}"
                + (f" ({words})" if words else ""))
        if not preview.artifacts_checked and any(hero.artifact for hero in account.heroes):
            found[NOTE_TITLES[Kind.UNKNOWN]].append(
                "Artifacts could not be compared: the hero data lists none")
        result = [(title, lines) for title, lines in found.items() if lines]
        age = self._age()
        if age is not None and (age >= OLD_DAYS or age < 0):
            words = ("is dated in the future" if age < 0 else f"was saved {age} days ago")
            result.insert(0, ("Is this file still right?", [
                f"It {words}. If your account has changed since, load it in the optimizer again."]))
        result.append(("Ticks", [
            "The file lists the heroes entered in the optimizer, which need not be yours.",
            "A tick on a hero you already own takes the readiness from its gear. Those you "
            "set yourself are not ticked."]))
        result.append(("Speeds", [f"{SPEEDS_FOR_ALL} {SPEED_WARNING}"]))
        return result

    def _warn(self) -> None:
        """Only what could make the answer wrong stands above the question."""
        said = []
        age = self._age()
        if age is not None and (age >= OLD_DAYS or age < 0):
            said.append("This file is dated in the future." if age < 0 else
                        f"This file was saved {age} days ago. Is it still right?")
        unknown = len(self._preview.account.heroes) - len(self._preview.hero_ids())
        if unknown:
            said.append(f"{_some(unknown, 'hero', 'heroes')} in it not recognised: "
                        "see the details.")
        self.warning.setVisible(bool(said))
        if said:
            self.warning.say(" ".join(said), "warning")

    def _fill_notes(self) -> None:
        self._warn()
        _empty(self._notes)
        for title, lines in self.notes():
            heading = QLabel(title)
            font = heading.font()
            font.setBold(True)
            heading.setFont(font)
            heading.setWordWrap(True)
            self._notes.addWidget(heading)
            for line in lines:
                self._notes.addWidget(_text(line, "muted"))

    # Storing and undoing

    def store(self) -> None:
        results: list[ImportResult] = []
        preview, choices = self._preview, self.choices()
        if not save(self, lambda: results.append(
                self._imports.apply(self._profile_id, preview, choices))):
            return
        result, account = results[0], preview.account
        saved = self._found.saved
        remember_file(self._settings, self._profile_id, self._found.path,
                      saved and saved.timestamp())
        log.info("Imported an account: %d heroes, %d pieces of gear",
                 len(account.heroes), len(account.gear))
        roster = self._results(choices)
        added = [roster[hero_id].readiness for hero_id in result.added]
        unknown = len(account.heroes) - len(preview.hero_ids())
        lines = [f"{_some(len(result.added), 'new hero', 'new heroes')} added, "
                 f"{len(result.changed)} of yours changed."]
        if added:
            lines.append(", ".join(f"{added.count(level)} {label}"
                                   for level, label in SHORT.items() if level in added) + ".")
        if unknown:
            lines.append(f"Not recognised: {_some(unknown, 'hero', 'heroes')}.")
        if Readiness.PLANNED in added:
            lines.append("Planned heroes are never suggested. Change that under Heroes "
                         "whenever you like.")
        self.outcome.setText("\n".join(lines))
        self._forget()
        self.problem.hide()
        self._show_last(self.load(self._profile_id))
        self._changes(self.outcome_changes)
        self._show(self._result, self.done_button)
        self.kept.emit("Import stored")
        self.changed.emit()

    def undo_repair(self) -> None:
        back: list[int] = []
        if not save(self, lambda: back.append(self._repair.undo(self._profile_id))):
            return
        self._show_last(self.load(self._profile_id))
        self.kept.emit(f"Repair undone, {_some(back[0], 'hero', 'heroes')} put back")
        self.changed.emit()

    def show_gear(self) -> None:
        found: list[StoredImport | None] = []
        if save(self, lambda: found.append(self._imports.latest(self._profile_id))) and found[0]:
            self.gear.fill(found[0].account)
            self._show(self.gear, self.gear.heroes)

    def ask_undo(self) -> None:
        plans: list[UndoPlan | None] = []
        if not save(self, lambda: plans.append(self._imports.undo_plan(self._profile_id))):
            return
        if plans[0] is not None:
            keep = self._confirm_undo(plans[0])
            if keep is not None:
                self.undo(keep_later_changes=keep)

    def _confirm_undo(self, plan: UndoPlan) -> bool | None:
        """Whether later edits stay, or None if nothing should happen."""
        names = {hero.id: hero.name for hero in self._catalog.heroes}
        box = QMessageBox(QMessageBox.Icon.Question, "Undo the import", "", parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        text = (f"Undo the import of {plan.imported}? Its gear is deleted, and "
                f"{_some(len(plan.heroes), 'hero goes', 'heroes go')} back to what "
                f"{'it was' if len(plan.heroes) == 1 else 'they were'} before.")
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        if plan.changed_since:
            edited = _names(names.get(hero, "a hero no longer in the data")
                            for hero in plan.changed_since)
            text += f"\n\nYou have changed some of these heroes since then: {edited}."
            keep = box.addButton("Undo, keep my later changes", QMessageBox.ButtonRole.AcceptRole)
            box.addButton("Undo everything", QMessageBox.ButtonRole.DestructiveRole)
        else:
            keep = box.addButton("Undo the import", QMessageBox.ButtonRole.AcceptRole)
        for button in box.buttons():  # Qt would cut long words off instead of widening the box
            button.setMinimumWidth(
                button.fontMetrics().horizontalAdvance(button.text()) + 36)
        box.setText(text)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        pressed = box.clickedButton()
        if pressed is None or pressed == cancel:
            return None
        return pressed == keep

    def undo(self, *, keep_later_changes: bool = True) -> None:
        restored: list[tuple[str, ...]] = []
        if not save(self, lambda: restored.append(self._imports.undo(
                self._profile_id, keep_later_changes=keep_later_changes))):
            return
        self._show_last(self.load(self._profile_id))
        self._show(self._start, self.choose_button)
        self.kept.emit(
            f"Import undone, {_some(len(restored[0]), 'hero', 'heroes')} put back")
        self.changed.emit()
