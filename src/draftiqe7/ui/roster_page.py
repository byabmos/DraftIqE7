"""The heroes as a list, for changing many at once: ownership, readiness, temporary
unavailability and speed for one profile. The pictures are in heroes_page.py.

The list can be narrowed by name, element, class, readiness, rarity, ownership and speed,
and put in order of speed (by its box, or by a tap on the heading). All but the typed name is
remembered for each profile. The list and the hero details are laid out for the shape of the
window.

A hero's speed here is the one stored for this profile. A hero who wears no gear has none of
their own: they are kept apart, after all others, and outside any range of speeds.

Where an import knows a hero's gear, the details say what it suggests. A hero without gear
shows the base speed of the hero data, marked as such; nothing of that is stored.

A roster can be entered by keyboard alone: type a name, press Enter, choose the readiness
with its first letter, and type the next name.
"""

import logging
import sqlite3
import time
from collections import deque
from datetime import date

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QBoxLayout,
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

from draftiqe7.account.groups import InUse, in_use
from draftiqe7 import nicknames
from draftiqe7.catalog import ANY, HeroIndex, fold, without_gear_words
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.portraits import PortraitStore
from draftiqe7.roster import Readiness, eligible_hero_ids, is_eligible
from draftiqe7.stats.book import StatsBook
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui.controls import Button, Empty
from draftiqe7.ui import heroes_state
from draftiqe7.ui.filter_parts import (
    FASTEST,
    ORDERS,
    SLOWEST,
    TOP_SPEED,
    SteadyComboBox,
    SteadySpinBox,
    choice_box,
    choose,
    filter_box,
    order_box,
    speed_box,
    stored_speed,
)
from draftiqe7.ui.hero_details import SET_ASIDE
from draftiqe7.ui.heroes_state import GONE
from draftiqe7.ui.hero_panel import WIDTH as PANEL_WIDTH
from draftiqe7.ui.hero_panel import HeroPanel
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import Form, form_of, row_of
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import COLOURS, GAP, LARGE_TEXT, PAGE, is_large, pick, retidy

READINESS_LABELS = {
    Readiness.READY: "Ready",
    Readiness.BUILT: "Built (improvable)",
    Readiness.IN_PROGRESS: "In progress",
    Readiness.PLANNED: "Planned",
}
NOT_OWNED = "Not owned"
HEADERS = ["Hero", "Element", "Class", "Readiness", "Speed", "Suggested?"]
NAME, ELEMENT, HERO_CLASS, READINESS, SPEED, ELIGIBLE = range(len(HEADERS))
NO_GEAR = "no gear"
PORTRAIT_SIZE = 40  # comfortable; smaller when compact, larger on very large screens
FILTERS = heroes_state.KEY  # the setting that holds the filters of one profile
RECOMMENDABLE, UNAVAILABLE_NOW, NOT_OWNED_ONLY = "recommendable", "unavailable", "not_owned"
READINESS_FILTERS = {
    RECOMMENDABLE: "Can be suggested",
    **{level.value: label for level, label in READINESS_LABELS.items()},
    UNAVAILABLE_NOW: "Unavailable",
    NOT_OWNED_ONLY: NOT_OWNED,
}
UNKNOWN_RARITY = "unknown"
# The widest the list gets before the page is centred, and the details beside it.
LIST_WIDEST = {Form.WIDE: 1400, Form.VERY_WIDE: 1500}
PANEL_WIDTHS = {Form.STANDARD: PANEL_WIDTH, Form.WIDE: 480, Form.VERY_WIDE: 900}
NARROWEST_PANEL = 340  # in a standard window with large text, before columns give way
# What gives way, least important first, where the list is too narrow for all columns: only
# columns that are read, never one with a control, which would then be out of reach.
FOLDING = ((ELEMENT, HERO_CLASS), (ELIGIBLE,))
NARROW_WINDOW, NARROWEST_NAMES = 861, 170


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


def not_geared(shown, hero_id: str) -> bool:
    """Seen without gear by the import. Without its word, the player's: Planned."""
    entry, proposal = shown[1].get(hero_id), shown[2].get(hero_id)
    if proposal is not None:
        return entry is not None and not proposal.geared
    return entry is not None and entry.readiness is Readiness.PLANNED


def credit_words(catalog: HeroCatalog) -> str:
    if not catalog.heroes:
        return "No hero data is installed."
    if not catalog.data_ready:
        return (f"Invented sample data {catalog.data_version}, not Epic Seven data. "
                f"{catalog.attribution()}")
    # The sources, and to whom all this belongs, are in Settings, Advanced, About.
    return f"Hero data of {catalog.updated:%Y-%m-%d} ({_age(catalog.updated, date.today())})."


def _padded(control: QWidget) -> QWidget:
    """Give a control inside a table cell some breathing room."""
    holder = QWidget()
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(0, 6, 0, 6)  # the stylesheet already pads the sides
    layout.addWidget(control)
    retidy(holder)
    return holder


class RosterPage(QWidget):
    changed = Signal()  # ownership, readiness or anything else of a hero
    pictures_wanted = Signal()  # back to the pictures

    def __init__(
        self,
        repo: ProfileRepository,
        catalog: HeroCatalog,
        portraits: PortraitStore | None = None,
        parent=None,
        *,
        settings: AppSettings | None = None,
        imports: ImportRepository | None = None,
        stats: StatsBook | None = None,
    ):
        super().__init__(parent)
        self._settings, self._imports, self._stats = settings, imports, stats
        self._in_use: InUse | None = None
        self._nicknames: dict[str, str] = {}  # the player's own, folded, with hero IDs
        self._outdated = False  # changed among the pictures: read again before it is seen
        self._edited: set[str] = set()  # changed since the filters were: they stay in view
        self.form = Form.STANDARD
        self._portraits = portraits or PortraitStore(None)
        self.pictures = HeroPictures(self._portraits)
        self._index = HeroIndex(catalog)
        self.missing_portraits: list[str] = []  # hero IDs
        self._repo = repo
        self._catalog = catalog
        self._profile_id: int | None = None

        self.search = QLineEdit(placeholderText="Name, element or class")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(140)
        self.search.textChanged.connect(self._searched)
        self.search.returnPressed.connect(self._to_readiness)
        self._quick: QComboBox | None = None  # reached from the search; goes back there
        self._stepping = False  # arrow keys on that box: not yet a choice
        self.owned_only = QCheckBox("Owned only")
        self.owned_only.toggled.connect(self._filters_changed)
        self.include_built = QCheckBox("Also suggest Built heroes")
        self.include_built.toggled.connect(self._set_include_built)
        heroes = catalog.heroes
        self.element_filter = filter_box(
            "element", catalog.elements, any(h.element is None for h in heroes))
        self.class_filter = filter_box(
            "class", catalog.classes, any(h.hero_class is None for h in heroes))
        self.readiness_filter = choice_box(
            "readiness", [(text, value) for value, text in READINESS_FILTERS.items()])
        stars = sorted({h.rarity for h in heroes if h.rarity}, reverse=True)
        self.rarity_filter = choice_box("rarity", [(f"{n}\u2605", n) for n in stars] + (
            [("Unknown rarity", UNKNOWN_RARITY)] if any(not h.rarity for h in heroes) else []))
        self.use_filter = choice_box(
            "RTA use", [("Used in RTA now", True), ("Not used much", False)])
        for box in (self.element_filter, self.class_filter, self.readiness_filter,
                    self.rarity_filter, self.use_filter):
            box.currentIndexChanged.connect(self._filters_changed)
        self.order_box = order_box()
        self.order_box.currentIndexChanged.connect(self._filters_changed)
        self.speed_from, self.speed_to = (
            speed_box(f"Speed {name}") for name in ("from", "to"))
        for box in (self.speed_from, self.speed_to):
            box.valueChanged.connect(self._filters_changed)
        self.no_gear = QCheckBox("No gear")
        self.no_gear.setToolTip("Only the heroes who wear no gear, by the last import")
        self.no_gear.toggled.connect(self._filters_changed)
        speed_range = QWidget()
        inside = QHBoxLayout(speed_range)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(6)
        for part in (QLabel("Speed"), self.speed_from, QLabel("to"), self.speed_to):
            inside.addWidget(part)
        self.clear_button = Button(icon("close"), "Clear filters")
        self.clear_button.clicked.connect(self.clear_filters)
        self.clear_button.hide()
        self.summary = QLabel(objectName="muted")
        self.credit = QLabel(credit_words(catalog), objectName="muted")
        self.credit.setWordWrap(True)
        self.credit.setTextFormat(Qt.TextFormat.PlainText)  # text from data files
        self.credit.setToolTip("\n".join([
            *(source.attribution for source in catalog.sources),
            "Known: " + ", ".join(f"{label} {known} of {total}"
                                  for label, (known, total) in catalog.coverage().items())]))

        self.table = QTableWidget(len(catalog.heroes), len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        # No alternating colours: with rows both moved and hidden, Qt then takes a row's place
        # for its number and leaves the first ones in view undrawn. A line parts the rows instead.
        self.table.setAlternatingRowColors(False)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # The widths are set here: automatic sizing does not allow for controls inside cells,
        # and it would measure all rows again at every step of resizing the window.
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setStretchLastSection(True)  # names are never squeezed
        self.table.horizontalHeader().sectionClicked.connect(self._heading_tapped)
        self._asked: dict[int, int] = {}  # the width each column of words asks for
        self._measured_in_view = False

        self._rows = {hero.id: row for row, hero in enumerate(catalog.heroes)}
        self._shown = None
        self._counts = self._narrowed = ""
        self.readiness: dict[str, QComboBox] = _RowControls(self._build_controls)
        self.speed: dict[str, QSpinBox] = _RowControls(self._build_controls)
        self.table.verticalScrollBar().valueChanged.connect(self._build_visible)
        # Rows just out of view get their controls while nothing else is going on.
        self._ahead = QTimer(self, singleShot=True, interval=0)
        self._ahead.timeout.connect(self._build_ahead)
        self.panel = HeroPanel(catalog)
        self.panel.hide()
        self.panel.closed.connect(self.close_details)
        self.panel.set_footer(self._footer())
        # A click or Enter opens the panel. While it is open it follows the arrow keys.
        self.table.currentCellChanged.connect(self._follow_row)
        self.table.cellClicked.connect(self._show_row)
        self.table.cellActivated.connect(self._show_row)
        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.close_details)
        self.table.viewport().installEventFilter(self)
        # The faces are read from the disk once the list is opened: first those in view, the
        # others a few at a time. For all heroes together it takes seconds on a slow PC.
        self._faceless = deque(range(len(catalog.heroes)))
        self._faces = QTimer(self, singleShot=True, interval=0)
        self._faces.timeout.connect(self._load_some_faces)
        for row, hero in enumerate(catalog.heroes):
            self._build_row(row, hero)

        self.search.setMinimumWidth(220)
        self.pictures_button = Button(icon("back"), "Pictures")
        self.pictures_button.setToolTip("Show your heroes as pictures")
        self.pictures_button.clicked.connect(self.pictures_wanted)
        filters = row_of(self.pictures_button, self.search, self.element_filter, self.class_filter,
                         self.readiness_filter, self.rarity_filter,
                         *([self.use_filter] if stats else []), self.order_box, speed_range,
                         self.no_gear, self.owned_only, self.clear_button, self.include_built)
        self.content = QWidget()
        layout = QVBoxLayout(self.content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(filters)
        self._body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._body.setSpacing(GAP)
        self.empty = Empty("search")
        self.empty.say("No hero fits these filters",
                       "Change the name or the filters above, or clear them.")
        self.empty.hide()
        self.list = QWidget()
        listed = QVBoxLayout(self.list)
        listed.setContentsMargins(0, 0, 0, 0)
        listed.addWidget(self.table, 1)
        listed.addWidget(self.empty, 1)
        self._body.addWidget(self.list, 1)
        self._body.addWidget(self.panel)
        layout.addLayout(self._body, 1)
        layout.addWidget(self.summary)
        layout.addWidget(self.credit)
        self.summary.setWordWrap(True)
        outer = QHBoxLayout(self)  # keeps the page together in the middle of a wide window
        outer.setContentsMargins(*PAGE)
        outer.addStretch(1)
        outer.addWidget(self.content, 1000)
        outer.addStretch(1)
        self._fit_table()
        self._arrange()

    def _footer(self) -> QWidget:
        """Under the details: what the gear says, and setting the hero aside."""
        self.gear_words = QLabel(objectName="muted")
        self.gear_words.setWordWrap(True)
        self.gear_words.setTextFormat(Qt.TextFormat.PlainText)
        self.use_gear = Button()
        self.use_gear.clicked.connect(self._follow_gear)
        self.set_aside = QCheckBox(SET_ASIDE)
        self.set_aside.toggled.connect(self._set_aside)
        footer = QWidget()
        layout = QVBoxLayout(footer)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.gear_words)
        layout.addWidget(self.use_gear, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.set_aside)
        return footer

    def _show_footer(self) -> None:
        hero_id = self.panel.hero_id
        if hero_id is None or self._shown is None:
            return
        entry, proposal = self._shown[1].get(hero_id), self._shown[2].get(hero_id)
        differs = bool(entry and proposal and entry.readiness is not proposal.readiness)
        self.gear_words.setVisible(proposal is not None)
        if proposal is not None:
            words = f"Gear: {proposal.reason}." if proposal.geared else "No gear."
            if differs:
                words += f" It suggests {READINESS_LABELS[proposal.readiness]}."
            self.gear_words.setText(words)
        self.use_gear.setVisible(differs)
        if differs:
            self.use_gear.setText(f"Set {READINESS_LABELS[proposal.readiness]}")
        self._set_silently(self.set_aside, lambda w: w.setChecked(
            bool(entry and entry.unavailable)))
        self.set_aside.setEnabled(entry is not None)

    def _follow_gear(self) -> None:
        hero_id = self.panel.hero_id
        self._edited.add(hero_id)
        level = self._shown[2][hero_id].readiness
        self._store(lambda: self._repo.set_readiness(self._profile_id, hero_id, level))
        self.panel.close_button.setFocus()

    def _set_aside(self, value: bool) -> None:
        hero_id = self.panel.hero_id
        self._edited.add(hero_id)
        self._store(lambda: self._repo.set_unavailable(self._profile_id, hero_id, value))

    def _build_row(self, row, hero):
        texts = {NAME: hero.name, ELEMENT: hero.element or "Unknown",
                 HERO_CLASS: hero.hero_class or "Unknown", ELIGIBLE: ""}
        for column, text in texts.items():
            self.table.setItem(row, column, QTableWidgetItem(text))

        self.table.item(row, NAME).setToolTip(hero.name)

    def _load_face(self, row: int) -> None:
        item, hero = self.table.item(row, NAME), self._catalog.heroes[row]
        if not item.icon().isNull():
            return
        item.setIcon(self.pictures.icon(hero))
        if hero.id in self.pictures.missing:
            self.missing_portraits.append(hero.id)
            item.setToolTip(f"{hero.name} (no portrait)")

    def _load_some_faces(self) -> None:
        until = time.perf_counter() + 0.008
        while self._faceless and self.isVisible():
            self._load_face(self._faceless.popleft())
            if time.perf_counter() > until:
                self._faces.start()  # the rest in the next quiet moment
                return
        if not self._faceless:
            self._faces_are_in()

    def load_faces(self) -> None:
        """All that are still missing, at once."""
        while self._faceless:
            self._load_face(self._faceless.popleft())
        self._faces_are_in()

    def _faces_are_in(self) -> None:
        if self.missing_portraits:
            logging.getLogger("draftiqe7").info(
                "%d of %d heroes have no portrait", len(self.missing_portraits),
                len(self._catalog.heroes))
        if self._shown is not None:
            self._count()

    def _count(self) -> None:
        self.summary.setText(f"{self._narrowed}{self._counts}Without portrait: "
                             f"{len(self.missing_portraits)}")

    def _build_controls(self, hero_id: str) -> None:
        row = self._rows[hero_id]
        hero = self._catalog.heroes[row]
        if self.isVisible():
            self._load_face(row)
        combo = SteadyComboBox()
        combo.addItem(NOT_OWNED, None)
        for level, label in READINESS_LABELS.items():
            combo.addItem(label, level.value)
        combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        combo.setAccessibleName(f"Readiness of {hero.name}")
        combo.currentIndexChanged.connect(lambda _, h=hero.id: self._set_readiness(h))
        combo.activated.connect(lambda _, c=combo: self._chosen_in(c))

        spin = SteadySpinBox()
        spin.setRange(0, 999)
        spin.setSpecialValueText("-")  # 0 means not recorded
        spin.setKeyboardTracking(False)
        spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        spin.setAccessibleName(f"Speed of {hero.name}")
        spin.valueChanged.connect(lambda value, h=hero.id: self._set_speed(h, value))

        # Recorded first, so that nothing below can start building this row again.
        self.readiness[hero.id] = combo
        self.speed[hero.id] = spin
        self.table.setCellWidget(row, READINESS, _padded(combo))
        self.table.setCellWidget(row, SPEED, _padded(spin))
        if self._shown is not None:
            self._show_entry(hero_id)

    def _build_visible(self) -> None:
        """Give controls to the rows on screen now; those around them follow when idle."""
        if self._build_rows(0, 0):
            self._order_tabs()
        self._ahead.start()

    def _rows_near(self, above: int, below: int):
        """The rows in view and within so many screenfuls above and below it, in order."""
        table, places = self.table, self.table.verticalHeader()
        height = table.viewport().height()
        top = table.rowAt(0)
        start = places.visualIndex(top) if top >= 0 else 0  # where it stands in the list
        while start and table.rowViewportPosition(
                places.logicalIndex(start - 1)) >= -above * height:
            start -= 1
        for row in self._in_order(start):
            if not table.isRowHidden(row):
                if table.rowViewportPosition(row) > (1 + below) * height:
                    return
                yield row, self._catalog.heroes[row].id

    def _build_rows(self, above: int, below: int, until: float | None = None) -> bool:
        """Make missing controls there, up to the time given. True if any were made."""
        made = False
        for _row, hero_id in self._rows_near(above, below):
            if not dict.__contains__(self.readiness, hero_id):
                self._build_controls(hero_id)
                made = True
                if until is not None and time.perf_counter() > until:
                    self._ahead.start()  # the rest in the next quiet moment
                    break
        return made

    def _build_ahead(self) -> None:
        if self._build_rows(1, 1, time.perf_counter() + 0.008) and not self._ahead.isActive():
            self._order_tabs()  # once, when nothing near is left to make

    def _order_tabs(self) -> None:
        """Rows may be created out of order, so state the Tab order of those near in full."""
        previous = None
        for _row, hero_id in self._rows_near(1, 1):
            if not dict.__contains__(self.readiness, hero_id):
                previous = None
                continue
            for control in (self.readiness, self.speed):
                if previous is not None:
                    QWidget.setTabOrder(previous, control[hero_id])
                previous = control[hero_id]

    # Shape and sizes

    def _fit_table(self) -> None:
        """Rows, faces and columns in the size that the density, text and screen ask for."""
        large = bool(self.styleSheet())
        face = 56 if large else pick(PORTRAIT_SIZE, 32)
        self.table.setIconSize(QSize(face, face))
        font = self.table.fontMetrics()
        combo, spin = SteadyComboBox(self.table), SteadySpinBox(self.table)
        combo.addItems(READINESS_LABELS.values())
        combo.ensurePolished()
        spin.setRange(0, 999)
        spin.setSpecialValueText(f"999 {NO_GEAR}")  # the longest the box has to show
        spin.ensurePolished()
        pad = pick(6, 4)
        height = max(face + pick(10, 8), combo.sizeHint().height() + 2 * pad,
                     spin.sizeHint().height() + 2 * pad, font.height() + 2 * pad)
        self.table.verticalHeader().setDefaultSectionSize(max(height, 70 if large else 0))
        header = self.table.horizontalHeader()
        for column, control, least in (
                (READINESS, combo, pick(155, 145)), (SPEED, spin, pick(85, 78))):
            # room for the heading, and for the control beside the sides of its cell
            words = header.fontMetrics().horizontalAdvance(HEADERS[column]) + 28
            control_width = control.sizeHint().width() + 24
            self.table.setColumnWidth(column, max(least, words, control_width))
        combo.deleteLater()
        spin.deleteLater()
        self._lay_columns()

    def _lay_columns(self) -> None:
        """Measure the columns of words: when rows, filters, text or density change."""
        header = self.table.horizontalHeader()
        header.ensurePolished()
        for column in (NAME, ELEMENT, HERO_CLASS, ELIGIBLE):
            self._asked[column] = max(header.sectionSizeHint(column),
                                      self.table.sizeHintForColumn(column))
            self.table.setColumnWidth(column, self._asked[column])

    def outdated(self) -> None:
        """Something was changed elsewhere. It is read when this page is looked at."""
        if self.isVisible():
            self.show_profile(self._profile_id)
        else:
            self._outdated = True

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._faceless:
            self._faces.start()
        if self._outdated and self._profile_id is not None:
            try:
                self.show_profile(self._profile_id)
            except sqlite3.Error:
                logging.getLogger("draftiqe7").warning("Could not reread", exc_info=True)
        if not self._measured_in_view:  # once more now that style and fonts are in place
            self._measured_in_view = True
            self._lay_columns()
            self._arrange()

    def fit_density(self) -> None:
        self._fit_table()
        self._arrange()

    def minimumSizeHint(self) -> QSize:
        """What the smallest arrangement needs; that of now must not keep the window wide."""
        return super().minimumSizeHint().boundedTo(QSize(600, 470))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
            self.panel.fit_density()
            self._fit_table()
        self.form = form_of(self.width(), self.height())
        self._arrange()

    def _arrange(self) -> None:
        """Every shape has a layout made for it.

        Standard and wide: list and details side by side. Very wide: the details in two
        columns, all kept together in the middle. Portrait: details below the list. Small:
        details in place of the list, with a way back.
        """
        form, shown = self.form, not self.panel.isHidden()
        scale = 1.25 if self.styleSheet() else 1
        below = form is Form.PORTRAIT
        if form is Form.SMALL and shown and self.list.isAncestorOf(QApplication.focusWidget()):
            self.panel.close_button.setFocus()  # the list is about to be covered
        self._body.setDirection(QBoxLayout.Direction.TopToBottom if below
                                else QBoxLayout.Direction.LeftToRight)
        self.list.setVisible(not (form is Form.SMALL and shown))
        self.panel.set_columns(form is Form.VERY_WIDE)
        width = PANEL_WIDTHS.get(form)
        if width is not None:
            width = round((pick(width, width - 20) if form is Form.STANDARD else width) * scale)
        if form is Form.STANDARD and shown:  # it gives the list what that needs, if it can
            spare = self._room() - GAP - self._needed(
                set(range(len(HEADERS))) - {ELEMENT, HERO_CLASS})
            width = max(NARROWEST_PANEL, min(width, spare))
        self.panel.set_width(width)
        self._body.setStretch(0, 9 if below else 1)
        self._body.setStretch(1, 11 if below and shown else 1 if form is Form.SMALL else 0)
        widest = LIST_WIDEST.get(form)
        if widest is not None:
            widest = round(widest * scale) + (width + GAP if shown else 0)
        self.content.setMaximumWidth(widest or 16_777_215)
        beside = shown and form not in (Form.SMALL, Form.PORTRAIT)
        content = min(self._room(), self.content.maximumWidth())
        self._fold_columns(content - (width + GAP if beside else 0),
                           shown and form is Form.STANDARD)

    def _room(self) -> int:
        return self.width() - PAGE[0] - PAGE[2]

    def _needed(self, columns: set[int]) -> int:
        """The width these columns ask for, with the list's frame and scroll bar."""
        total = self.table.verticalScrollBar().sizeHint().width() + 4
        for column in columns:
            if column in (READINESS, SPEED):
                total += self.table.columnWidth(column)
            else:
                total += self._asked.get(column, 0)
        return total

    def _fold_columns(self, width: int, beside_details: bool) -> None:
        shown = set(range(len(HEADERS)))
        if beside_details:  # the panel says them, and the list needs the room
            shown -= {ELEMENT, HERO_CLASS}
        # In a narrow window long names take a second line before columns give way.
        names = self._asked.get(NAME, 0)
        narrow = self.window().width() < NARROW_WINDOW
        if narrow and self._needed(shown) > width:
            shown -= {ELEMENT, HERO_CLASS}
            names = max(NARROWEST_NAMES, names - (self._needed(shown) - width))
        self.table.setColumnWidth(NAME, min(names, self._asked.get(NAME, 0)))
        self.table.setWordWrap(names < self._asked.get(NAME, 0))
        for group in FOLDING:
            if self._needed(shown) - self._asked.get(NAME, 0) + names <= width:
                break
            shown -= set(group)
        for column in range(len(HEADERS)):
            self.table.setColumnHidden(column, column not in shown)
        if narrow and ELIGIBLE not in shown:  # else Speed is stretched
            used = self._needed(shown) - self._asked.get(NAME, 0)
            self.table.setColumnWidth(NAME, max(names, width - used))

    def eventFilter(self, watched, event):
        if watched is self._quick:
            if event.type() == QEvent.Type.KeyPress and self._quick_key(event):
                return True
            if event.type() == QEvent.Type.FocusOut and not watched.view().isVisible() and (
                    event.reason() not in (Qt.FocusReason.PopupFocusReason,
                                           Qt.FocusReason.ActiveWindowFocusReason)):
                self._leave_quick()  # gone elsewhere by Tab or mouse: an ordinary box again
        elif watched is self.table.viewport() and event.type() == QEvent.Type.Resize:
            self._build_visible()
        return super().eventFilter(watched, event)

    # Entering a roster by keyboard

    def _to_readiness(self) -> None:
        """Enter in the search box: on to the readiness of the first hero in view."""
        hero = next((self._catalog.heroes[row] for row in self._in_order()
                     if not self.table.isRowHidden(row)), None)
        if hero is None:
            return
        if self.list.isHidden():  # the details cover the list in a small window
            self._open_panel(False)
        row = self._rows[hero.id]
        self.table.scrollToItem(self.table.item(row, NAME))
        self.table.setCurrentCell(row, NAME)
        self._leave_quick()
        self._quick, self._stepping = self.readiness[hero.id], False
        self._quick.installEventFilter(self)
        self._quick.setFocus(Qt.FocusReason.TabFocusReason)

    def _quick_key(self, event) -> bool:
        """A first letter or Enter is a choice; arrows only step through the lines."""
        combo = self._quick
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._back_to_search()
            return True
        letter = event.text().casefold()
        if len(letter) == 1 and letter.isalpha():
            place = next((n for n in range(combo.count())
                          if combo.itemText(n).casefold().startswith(letter)), None)
            if place is not None:
                combo.setCurrentIndex(place)
                self._back_to_search()
            return True
        self._stepping = event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Home,
                                         Qt.Key.Key_End, Qt.Key.Key_PageUp,
                                         Qt.Key.Key_PageDown)
        return False

    def _chosen_in(self, combo: QComboBox) -> None:
        """A line was picked in the opened list, by mouse or keyboard."""
        if combo is self._quick and not self._stepping:
            self._back_to_search()
        self._stepping = False

    def _leave_quick(self) -> None:
        if self._quick is not None:
            self._quick.removeEventFilter(self)
            self._quick = None

    def _back_to_search(self) -> None:
        self._leave_quick()
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()  # the next name replaces this one

    def show_hero(self, hero_id: str) -> None:
        """Show a hero in the panel beside the list."""
        hero = self._catalog.heroes[self._rows[hero_id]]
        if self.panel.hero_id != hero_id:
            self.panel.show_hero(hero, self._portraits.load(hero))
        self._show_footer()
        self._open_panel(True)

    def close_details(self) -> None:
        self._open_panel(False)
        self.table.setFocus()
        if self.table.currentRow() >= 0:  # in a small window the list comes back into view
            self.table.scrollToItem(self.table.item(self.table.currentRow(), NAME))

    def _open_panel(self, shown: bool) -> None:
        opening = shown and self.panel.isHidden()
        self.panel.setVisible(shown)
        self._arrange()
        if opening and self.form is Form.SMALL and self.isVisible():
            self.panel.close_button.setFocus()  # the list is out of view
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
        gear = self._imports.proposals(profile_id) if self._imports else {}
        return self._repo.get(profile_id), self._repo.roster(profile_id), gear

    def show_profile(self, profile_id: int, loaded=None) -> None:
        self._shown = loaded or self.load(profile_id)
        self._profile_id = profile_id
        self._outdated = False
        league = None
        if self._settings is not None:
            try:
                self._nicknames = {fold(name): hero for name, hero
                                   in nicknames.load(self._settings, profile_id).items()}
                league = load_rank(self._settings, profile_id).bracket
            except sqlite3.Error:
                pass  # the top players' figures then, and the box says whose
        self._in_use = in_use(self._stats, league)
        self.use_filter.setVisible(self._in_use is not None)  # without figures: no box
        if self._in_use:
            self.use_filter.setToolTip(f"{self._in_use.source} Popular does not mean good.")
        self._edited.clear()
        self._load_filters()
        self._apply_order()
        self.refresh()

    # Filters

    def _load_filters(self) -> None:
        """What was chosen for this profile. Anything unreadable filters nothing."""
        if self._settings is None:
            return
        stored = heroes_state.read(self._settings, self._profile_id)
        for box, key in self._filter_boxes():
            choose(box, stored.get(key, ANY))
        self._set_silently(self.owned_only, lambda w: w.setChecked(stored.get("owned") is True))
        self._set_silently(self.no_gear, lambda w: w.setChecked(stored.get("no_gear") is True))
        for box, key in ((self.speed_from, "from"), (self.speed_to, "to")):
            value = stored_speed(stored.get(key))
            self._set_silently(box, lambda w: w.setValue(value))

    def _filter_boxes(self) -> tuple[tuple[QComboBox, str], ...]:
        return ((self.element_filter, "element"), (self.class_filter, "class"),
                (self.readiness_filter, "readiness"), (self.rarity_filter, "rarity"),
                (self.use_filter, "use"), (self.order_box, "order"))

    def _filters_changed(self) -> None:
        if self._settings is not None and self._profile_id is not None:
            chosen = {key: box.currentData() if box.currentIndex() > 0 else GONE
                      for box, key in self._filter_boxes()}
            heroes_state.change(
                self._settings, self._profile_id, **chosen,
                owned=self.owned_only.isChecked() or GONE,
                no_gear=self.no_gear.isChecked() or GONE,
                **{key: box.value() or GONE for box, key in
                   ((self.speed_from, "from"), (self.speed_to, "to"))})
        self._edited.clear()
        self._apply_order()
        self._apply_filter()

    def _searched(self) -> None:
        self._edited.clear()
        self._apply_filter()

    def _filtered(self) -> bool:
        return (self.owned_only.isChecked() or bool(self.search.text().strip())
                or self.no_gear.isChecked() or bool(self.speed_from.value())
                or bool(self.speed_to.value())
                or any(box.currentIndex() > 0 for box, key in self._filter_boxes()
                       if key != "order"))

    def clear_filters(self) -> None:
        """One step back to the whole list, the typed name included."""
        for box, key in self._filter_boxes():
            if key != "order":  # the order hides nothing, so it stays
                choose(box, ANY)
        self._set_silently(self.owned_only, lambda w: w.setChecked(False))
        self._set_silently(self.no_gear, lambda w: w.setChecked(False))
        for box in (self.speed_from, self.speed_to):
            self._set_silently(box, lambda w: w.setValue(0))
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._filters_changed()
        self.search.setFocus()

    def refresh(self) -> None:
        """Make every control match what was last read, without writing anything."""
        profile, roster, _ = self._shown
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
        self._counts = (
            f"Owned: {len(roster.keys() & self._catalog.ids())}   "
            f"Can be suggested: {len(eligible)}   ")
        self._show_footer()
        self._apply_filter()

    def _show_entry(self, hero_id: str) -> None:
        entry = self._shown[1].get(hero_id)
        combo, spin = self.readiness[hero_id], self.speed[hero_id]
        index = combo.findData(entry.readiness.value) if entry else 0
        self._set_silently(combo, lambda w: w.setCurrentIndex(index))
        proposal = self._shown[2].get(hero_id)
        base = None
        if entry and entry.speed is None and proposal and not proposal.geared:
            stats = self._catalog.heroes[self._rows[hero_id]].stats
            base = dict(stats or ()).get("Speed")
        said = "-" if base is None else f"{base:.0f} {NO_GEAR}"
        self._set_silently(spin, lambda w: (
            w.setSpecialValueText(said), w.setValue((entry.speed or 0) if entry else 0)))
        spin.setAccessibleDescription(
            "" if base is None else "The base speed of the hero data; it wears no gear")
        combo.setToolTip("" if proposal is None else proposal.reason)
        spin.setEnabled(entry is not None)

    @staticmethod
    def _set_silently(widget, change):
        widget.blockSignals(True)
        change(widget)
        widget.blockSignals(False)

    def _apply_filter(self) -> None:
        typed, bare = without_gear_words(self.search.text())
        matches = {hero.id for hero in self._index.find(
            typed, self._nicknames, element=self.element_filter.currentData(),
            hero_class=self.class_filter.currentData())}
        if bare and self._shown is not None:
            matches = {hero_id for hero_id in matches if not_geared(self._shown, hero_id)}
        rarity = self.rarity_filter.currentData()
        if self.rarity_filter.currentIndex() > 0:
            matches &= {hero.id for hero in self._catalog.heroes
                        if (hero.rarity or UNKNOWN_RARITY) == rarity}
        wanted_use = self.use_filter.currentData()
        if self.use_filter.currentIndex() > 0 and self._in_use is not None:
            matches = {hero_id for hero_id in matches
                       if (hero_id in self._in_use.heroes) is bool(wanted_use)}
        if self._shown is not None:
            mine = {hero_id for hero_id in matches
                    if self._roster_fits(hero_id) and self._speed_fits(hero_id)}
            matches = mine | (matches & self._edited)  # a row never vanishes under the hand
        for row, hero in enumerate(self._catalog.heroes):
            self.table.setRowHidden(row, hero.id not in matches)
        nothing = not matches and bool(self._catalog.heroes)
        self.table.setVisible(not nothing)
        self.empty.setVisible(nothing)
        filtered = self._filtered()
        self.clear_button.setVisible(filtered)
        shown = f"Filtered: showing {len(matches)} of {len(self._catalog.heroes)}.   "
        self._narrowed = shown if filtered else ""
        self._count()
        self._lay_columns()
        self._arrange()  # other rows in view can ask for other widths: fold again
        self._build_visible()

    # Speed

    def _wears_nothing(self, hero_id: str) -> bool:
        """An import saw this hero without any gear."""
        proposal = self._shown[2].get(hero_id)
        return proposal is not None and not proposal.geared

    def _speed_fits(self, hero_id: str) -> bool:
        if self.no_gear.isChecked() and not self._wears_nothing(hero_id):
            return False
        least, most = self.speed_from.value(), self.speed_to.value()
        if not least and not most:
            return True
        entry = self._shown[1].get(hero_id)
        speed = entry.speed if entry else None
        return speed is not None and least <= speed <= (most or TOP_SPEED)

    def _heading_tapped(self, column: int) -> None:
        """Fastest first, then slowest first, then as before."""
        if column != SPEED:
            return
        order = self.order_box.currentData()
        following = {ANY: FASTEST, FASTEST: SLOWEST}.get(order, ANY)
        self.order_box.setCurrentIndex(max(self.order_box.findData(following), 0))

    def _speed_rank(self, row: int, order: str) -> tuple[int, int, int]:
        """With a speed first, then those without gear, then those of whom nothing is known."""
        hero_id = self._catalog.heroes[row].id
        entry = self._shown[1].get(hero_id)
        if entry and entry.speed is not None:
            return (0, -entry.speed if order == FASTEST else entry.speed, row)
        return (1 if self._wears_nothing(hero_id) else 2, 0, row)

    def _apply_order(self) -> None:
        """Only when the order is chosen or the profile is shown: a row never jumps away
        while its speed is being typed. The rows move in view; their numbers stay."""
        order = self.order_box.currentData()
        header = self.table.horizontalHeader()
        header.setSortIndicatorShown(order in ORDERS)
        if order in ORDERS:
            # Qt's look draws the arrow downwards for "ascending".
            header.setSortIndicator(SPEED, Qt.SortOrder.AscendingOrder if order == FASTEST
                                    else Qt.SortOrder.DescendingOrder)
        if self._shown is None:
            return
        rows = range(self.table.rowCount())
        wanted = (sorted(rows, key=lambda row: self._speed_rank(row, order))
                  if order in ORDERS else list(rows))
        places = self.table.verticalHeader()
        if list(self._in_order()) == wanted:
            return
        for place, row in enumerate(wanted):
            places.moveSection(places.visualIndex(row), place)
        self.table.scrollToTop()

    def _in_order(self, start: int = 0):
        """The rows from a place on, as they stand in the list."""
        places = self.table.verticalHeader()
        return (places.logicalIndex(place) for place in range(start, self.table.rowCount()))

    def _roster_fits(self, hero_id: str) -> bool:
        """The filters that ask what the player has said about a hero."""
        profile, roster, _ = self._shown
        entry = roster.get(hero_id)
        if self.owned_only.isChecked() and entry is None:
            return False
        if self.readiness_filter.currentIndex() <= 0:
            return True
        wanted = self.readiness_filter.currentData()
        if entry is None:
            return wanted == NOT_OWNED_ONLY
        if wanted == RECOMMENDABLE:
            return is_eligible(entry, include_built=profile.include_built)
        if wanted == UNAVAILABLE_NOW:
            return entry.unavailable
        return entry.readiness.value == wanted

    def _set_readiness(self, hero_id):
        self._edited.add(hero_id)
        value = self.readiness[hero_id].currentData()
        if value is None:
            self._store(lambda: self._repo.remove_hero(self._profile_id, hero_id))
        else:
            self._store(
                lambda: self._repo.set_readiness(self._profile_id, hero_id, Readiness(value))
            )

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
