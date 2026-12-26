"""The knowledge library: who counters whom, who works together, and why.

Three views share the page: looking up a hero, what has changed, and the owner's review.
Entries nobody has reviewed appear in the review alone, so that a proposal is never taken
for a proven counter.
"""

import logging
import sqlite3
from collections.abc import Callable, Iterable
from enum import StrEnum

from PySide6.QtCore import QAbstractListModel, QEvent, QModelIndex, QSize, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import ANY, HeroIndex
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.draft.rules import Trust
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.book import Item, KnowledgeBook
from draftiqe7.knowledge.entries import Kind, Status
from draftiqe7.knowledge.filters import Filters, Ready, split
from draftiqe7.knowledge.nicknames import common
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.roster import RosterEntry, is_eligible
from draftiqe7.stats import StatsBook
from draftiqe7.tester.questions import Answers
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.cards import HeroGrid, HeroTile, Spotlight
from draftiqe7.ui.controls import Button, Empty, NavBar, NoticeArea
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import (
    MOST,
    EntryCard,
    Form,
    HeroChip,
    browser,
    centred,
    counted,
    form_of,
    headline,
    history,
    open_link,
    paragraph,
    quiet,
    row_of,
    wrapped,
)
from draftiqe7.ui.library_review import ReviewView
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.tester_questions import QuestionsView
from draftiqe7.ui.roster_page import NOT_OWNED, READINESS_LABELS
from draftiqe7.ui.saving import save_quietly
from draftiqe7.ui.theme import GAP, LARGE_TEXT, PAGE, is_large

log = logging.getLogger("draftiqe7")

FILTERS = "library_filters_{}"  # the setting that holds the filters of one profile
MOST_LINES = 300  # of the history on the screen at once
# On very large screens. A plain setFont does not reach what the app's stylesheet has touched.
READY = {Ready.ANY: "Any readiness", Ready.DRAFT: "Can be drafted now",
         **{Ready(level.value): label for level, label in READINESS_LABELS.items()}}
LEAST = {None: "Any trust", Trust.VERIFIED: "Verified only", Trust.OFFICIAL: "Official or better",
         Trust.COMMUNITY: "Community or better"}


class Section(StrEnum):
    COUNTERS = "Countered by"
    SYNERGIES = "Good with"
    TEAMS = "Teams that work"
    STRONG = "Strong against"
    HISTORY = "History"


# Where each stands when all are side by side: row, column, and how many rows and columns.
_PLACES = {Section.COUNTERS: (0, 0, 2, 1), Section.SYNERGIES: (0, 1, 1, 1),
           Section.TEAMS: (1, 1, 1, 1), Section.STRONG: (0, 2, 1, 1),
           Section.HISTORY: (1, 2, 1, 1)}


class _Column(QWidget):
    """One kind of entry about the hero, as cards that scroll."""

    looked_up = Signal(str)

    def __init__(self, section: Section) -> None:
        super().__init__()
        self.heading = QLabel(section.value.upper(), objectName="caption")
        self.empty = Empty("search")
        self.empty.setMinimumHeight(170)
        self.hidden = wrapped("", "muted")
        self.cards: list[EntryCard] = []
        body = QWidget(objectName="scrollBody")
        self._stack = QVBoxLayout(body)
        self._stack.setContentsMargins(0, 0, 4, 0)
        self._stack.setSpacing(10)
        self._stack.addWidget(self.empty, 1)
        self._stack.addWidget(self.hidden)
        self._stack.addStretch()
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(body)
        self.area.setMinimumSize(80, 80)
        self.area.setAccessibleName(section.value)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.heading)
        layout.addWidget(self.area, 1)

    def show_cards(self, cards: list[EntryCard], nothing: tuple[str, str], hidden: int) -> None:
        for card in self.cards:
            self._stack.removeWidget(card)
            card.hide()
            card.deleteLater()
        self.cards = cards
        previous = self.area
        for place, card in enumerate(cards):
            self._stack.insertWidget(place, card)
            for control in (*card.chips, card.button, card.again):
                QWidget.setTabOrder(previous, control)
                previous = control
            for chip in card.chips:
                chip.clicked.connect(lambda _=False, hero=chip.hero_id: self.looked_up.emit(hero))
        self.empty.say(*nothing)
        self.empty.setVisible(not cards)
        self.hidden.setText(
            f"{counted(hidden, 'more entry', 'more entries')} hidden by your filters.")
        self.hidden.setVisible(bool(cards and hidden))
        self.area.verticalScrollBar().setValue(0)


class _HeroHead(QFrame):
    """The hero that was looked up: artwork where there is room, and what is known."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__(objectName="panel")
        self._pictures = pictures
        self.art = Spotlight(pictures, art)
        self.art.setMaximumWidth(MOST)
        self.face = QLabel()
        self.name = wrapped("", "heroName")
        self.facts = wrapped("", "muted")
        self.known = wrapped()
        self.back = Button(icon("undo"), "Back", toolTip="Back (Esc)")
        self.back.setAccessibleName("Back")
        self.review = Button("Review now")
        self._layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self._layout.setContentsMargins(12, 12, 12, 12)
        self._layout.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(4)
        for widget in (self.name, self.facts, self.known):
            words.addWidget(widget)
        words.addWidget(row_of(self.review, self.back))
        words.addStretch()
        self._layout.addWidget(self.art)
        self._layout.addWidget(self.face, 0, Qt.AlignmentFlag.AlignTop)
        self._layout.addLayout(words, 1)

    def show_hero(self, hero: Hero, known: str) -> None:
        self.art.show_hero(hero)
        self.face.setPixmap(self._pictures.icon(hero).pixmap(QSize(80, 80)))
        self.face.setAccessibleName(f"Portrait of {hero.name}")
        self.name.setText(hero.name)
        self.facts.setText(" · ".join((
            hero.element or "Unknown element", hero.hero_class or "Unknown class",
            "★" * hero.rarity if hero.rarity else "Unknown rarity")))
        self.known.setText(known)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.art.setMaximumHeight(max(200, round(self.width() * 2.1)))  # as tall as a figure

    def arrange(self, form: Form) -> None:
        tall = form in (Form.SMALL, Form.WIDE, Form.VERY_WIDE)  # a column of its own
        self._layout.setDirection(QBoxLayout.Direction.TopToBottom if tall
                                  else QBoxLayout.Direction.LeftToRight)
        self._layout.setStretch(0, 1 if tall else 0)
        self._layout.setStretch(2, 0 if tall else 1)
        self.art.setVisible(tall)
        for widget in (self.face, self.name, self.facts):  # the artwork has them written on it
            widget.setVisible(not tall)
        policy = QSizePolicy.Policy
        self.setSizePolicy(policy.Preferred, policy.Preferred if tall else policy.Maximum)


class _HeroModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[tuple[Hero, str]] = []

    def show(self, items: list[tuple[Hero, str]]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        hero, remark = self.items[index.row()]
        if role == HeroTile.HERO:
            return hero
        if role == HeroTile.REMARK:
            return remark
        if role == Qt.ItemDataRole.DisplayRole:
            return hero.name
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return ". ".join(filter(None, (hero.name, remark)))
        return None


class LibraryPage(QWidget):
    kept = Signal(str)  # something worth a short confirmation
    book_changed = Signal(object)  # the KnowledgeBook after the owner's decision

    def __init__(
        self,
        profiles: ProfileRepository,
        catalog: HeroCatalog,
        pictures: HeroPictures,
        art: ArtLoader,
        book: KnowledgeBook,
        problem: str | None = None,
        recall: Callable[[str], str | None] = lambda name: None,
        remember: Callable[[str, str], object] = lambda name, value: None,
        parent=None,
        answers: Answers | None = None,
        stats: Callable[[], StatsBook | None] = lambda: None,
    ) -> None:
        """recall and remember read and write one setting, as AppSettings.get and set do.
        With `answers`, in the tester version, questions stand in the place of the review."""
        super().__init__(parent)
        self._profiles, self._pictures, self._art = profiles, pictures, art
        self._recall, self._remember = recall, remember
        self._profile_id: int | None = None
        self._roster: dict[str, RosterEntry] = {}
        self._include_built = False
        self.filters = Filters()
        self.hero_id: str | None = None
        self.opened = False  # whether a hero covers the list, where there is room for one only
        self._trail: list[str] = []  # heroes looked up before, for the way back
        self.form = Form.STANDARD
        self._stale = set(Section)  # sections not filled yet for this hero

        # Views
        self.view_buttons = {name: Button(text, checkable=True) for name, text in (
            ("heroes", "Heroes"), ("changes", "What changed"), ("review", "Check entries"),
            *([("questions", "Questions for you")] if answers is not None else []))}
        group = QButtonGroup(self)
        for name, button in self.view_buttons.items():
            group.addButton(button)
            button.clicked.connect(lambda _=False, n=name: self.open_view(n))
        self.notice = NoticeArea()
        self.views = QStackedWidget()
        self.review = ReviewView(self._chip)
        self.review.changed.connect(self._take_book)
        self.review.said.connect(self.kept)
        self.changes = browser("What changed in the library")
        self.changes.anchorClicked.connect(self._follow_link)
        self._views = {"heroes": self._build_heroes(), "changes": self.changes,
                       "review": self.review}
        self.questions: QuestionsView | None = None
        if answers is not None:
            self.questions = self._views["questions"] = QuestionsView(
                answers, pictures, stats)
        for name, view in self._views.items():
            self.views.addWidget(view if name == "heroes" else centred(view))
        self.credit = wrapped("", "muted")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        layout.addWidget(row_of(*self.view_buttons.values()))
        layout.addWidget(self.notice)
        layout.addWidget(self.views, 1)
        layout.addWidget(self.credit)
        self.set_data(catalog, book, problem)
        self.open_view("heroes")
        self._arrange()

        for key, action in ((Qt.Key.Key_Escape, self.go_back), ("Alt+Left", self.go_back),
                            ("Ctrl+F", self._to_search)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    def _build_heroes(self) -> QWidget:
        # Finding a hero
        self.search = QLineEdit(placeholderText="Look up a hero", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Hero name")
        self.search.setMinimumWidth(100)
        self.search.textChanged.connect(self._type)
        self.search.installEventFilter(self)
        self._boxes: dict[str, QComboBox] = {}
        self._values: dict[str, list] = {}  # what the lines of each box stand for
        for name, label in (("element", "element"), ("hero_class", "class"),
                            ("ready", "readiness of your heroes"), ("trust", "trust")):
            box = QComboBox()
            box.setAccessibleName(f"Filter by {label}")
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            box.setMinimumContentsLength(6)
            box.currentIndexChanged.connect(self._read_filters)
            self._boxes[name], self._values[name] = box, []
        self.owned = QCheckBox("Heroes I own")
        self.owned.setToolTip("Only entries whose other heroes are in your roster")
        self.owned.toggled.connect(self._read_filters)
        self.clear_button = Button(icon("close"), "Clear filters")
        self.clear_button.clicked.connect(self.clear_filters)
        self.model = _HeroModel()
        self.grid = HeroGrid(self._pictures, self._art)
        self.grid.setAccessibleName("Heroes in the library")
        self.grid.setModel(self.model)
        self.grid.setMinimumWidth(140)
        self.grid.clicked.connect(self._open_index)
        self.grid.activated.connect(self._open_index)
        # Waits for a pause, so that heroes only passed over are not drawn.
        self._pause = QTimer(self, singleShot=True, interval=150)
        self._pause.timeout.connect(self._follow_grid)
        self.grid.selectionModel().currentChanged.connect(lambda *_: self._pause.start())
        self.no_hero = Empty("search")
        self.finder = QWidget()
        column = QVBoxLayout(self.finder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.search)
        column.addWidget(row_of(self._boxes["element"], self._boxes["hero_class"]))
        column.addWidget(self.grid, 1)
        column.addWidget(self.no_hero, 1)
        return self._build_entries()

    def _build_entries(self) -> QWidget:
        # What is known about the hero
        self.head = _HeroHead(self._pictures, self._art)
        self.head.back.clicked.connect(self.go_back)
        self.head.review.clicked.connect(lambda: self.open_review(self.hero_id))
        self.tabs = NavBar()
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setAccessibleName("Kinds of entries")
        for section in Section:
            self.tabs.addTab(section.value)
        self.tabs.currentChanged.connect(lambda _: self._fit_sections(moving=True))
        self.sections: dict[Section, QWidget] = {}
        self._sections = QGridLayout()
        self._sections.setSpacing(GAP)
        for section in Section:
            if section is Section.HISTORY:
                self.history = browser("History of this hero")
                self.history.anchorClicked.connect(self._follow_link)
                self.history_heading = QLabel("HISTORY", objectName="caption")
                widget = QWidget()
                column = QVBoxLayout(widget)
                column.setContentsMargins(0, 0, 0, 0)
                column.setSpacing(6)
                column.addWidget(self.history_heading)
                column.addWidget(self.history, 1)
            else:
                widget = _Column(section)
                widget.looked_up.connect(self.look_up)
            self.sections[section] = widget
            self._sections.addWidget(widget, *_PLACES[section])
        self.entries = QWidget()
        column = QVBoxLayout(self.entries)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.tabs)
        column.addWidget(row_of(self.owned, self._boxes["ready"], self._boxes["trust"],
                              self.clear_button))
        column.addLayout(self._sections, 1)
        self.nobody = Empty("search")

        view = QWidget()
        self._body = QGridLayout(view)
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(GAP)
        for place, part in enumerate((self.finder, self.head, self.entries, self.nobody)):
            self._body.addWidget(part, 0, place)
        return view

    # Data

    def set_data(self, catalog: HeroCatalog, book: KnowledgeBook,
                 problem: str | None = None) -> None:
        """Use this hero data and these entries, at the start and after an update."""
        self._catalog = catalog
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)
        self.book = book
        for name, label, values, unknown in (
            ("element", "Any element", catalog.elements, "Unknown element"),
            ("hero_class", "Any class", catalog.classes, "Unknown class"),
            ("ready", None, READY, None), ("trust", None, LEAST, None)):
            if label:
                lines = [(label, ANY), *((value, value) for value in values)]
                if any(getattr(hero, name) is None for hero in catalog.heroes):
                    lines.append((unknown, None))
            else:
                lines = [(text, value) for value, text in values.items()]
            box = self._boxes[name]
            box.blockSignals(True)
            box.clear()
            box.addItems([text for text, _ in lines])
            box.blockSignals(False)
            self._values[name] = [value for _, value in lines]
        if problem:
            self.notice.say(problem, "warning")
        else:
            self.notice.hide()
        self._trail = [hero for hero in self._trail if hero in self._heroes]
        if self.hero_id not in self._heroes:
            self.hero_id, self.opened = None, False
        self._load_filters()
        self.review.start(book)
        self.renew_questions()
        self._show_book()

    def renew_questions(self) -> None:
        if self.questions is not None:
            named = frozenset(hero for heroes in common().values() for hero in heroes)
            self.questions.set_data(self._catalog, self.book, self._roster, named)

    def _take_book(self, book: KnowledgeBook) -> None:
        """After a decision or a note in the review."""
        self.book = book
        self._show_book()
        self.book_changed.emit(book)

    def _show_book(self) -> None:
        waiting = len(self.book.to_review())
        self.view_buttons["review"].setText(
            f"Check entries ({waiting})" if waiting else "Check entries")
        used = sum(item.usable for item in self.book.items)
        flagged = sum(item.usable and item.check_again for item in self.book.items)
        self.credit.setText(
            f"{counted(used, 'checked entry', 'checked entries')}"
            + (f", {flagged} to check again" if flagged else "")
            + ". Texts of our own, each with links to its sources.")
        self._show_changes()
        self._show_heroes()
        self._show_hero()

    def _show_changes(self) -> None:
        lines = self.book.changes()
        text = history(lines[:MOST_LINES], self.book)
        if len(lines) > MOST_LINES:
            text += paragraph(quiet(f"{len(lines) - MOST_LINES} older changes are not shown."))
        self.changes.setHtml(text or paragraph(
            "Nothing has been added, corrected or withdrawn yet."
            + ("" if self.questions is not None else
               " New proposals wait in Settings, Advanced, Check entries.")))

    # Profile and roster

    def load(self, profile_id: int):
        """Read everything this screen shows for a profile."""
        return self._profiles.get(profile_id), self._profiles.roster(profile_id)

    def show_profile(self, profile_id: int, loaded=None) -> None:
        profile, self._roster = loaded or self.load(profile_id)
        self._profile_id, self._include_built = profile_id, profile.include_built
        self._load_filters()
        self.review.set_roster(self._roster)
        self.renew_questions()
        self._show_heroes()
        self._show_hero()

    def roster_changed(self) -> None:
        if self._profile_id is None:
            return
        try:
            profile, self._roster = self.load(self._profile_id)
            self._include_built = profile.include_built
        except sqlite3.Error:
            log.warning("Could not reread the roster", exc_info=True)
        self.review.set_roster(self._roster)
        self.renew_questions()
        self._show_hero()

    def _state(self, hero_id: str) -> tuple[str, bool]:
        """What the player's roster says about a hero, and whether it can be drafted now."""
        entry = self._roster.get(hero_id)
        if entry is None:
            return NOT_OWNED, False
        usable = is_eligible(entry, include_built=self._include_built)
        return ("Unavailable" if entry.unavailable else READINESS_LABELS[entry.readiness]), usable

    def _chip(self, hero_id: str, side: Side, roles: Iterable[str] = ()) -> HeroChip:
        hero = self._heroes.get(hero_id)
        state, usable = self._state(hero_id)
        if hero is None:
            state, usable = "Not in the installed hero data", False
        elif side is Side.THEIRS:  # the player's roster says nothing about the opponent's
            state, usable = "", False
        return HeroChip(hero_id, self.book.name(hero_id), hero,
                        " · ".join(filter(None, (", ".join(roles), state))), usable, side,
                        self._pictures)

    # Filters

    def _load_filters(self) -> None:
        text = None
        if self._profile_id is not None:
            try:
                text = self._recall(FILTERS.format(self._profile_id))
            except sqlite3.Error:
                log.warning("The filters could not be read", exc_info=True)
        self._set_filters(Filters.from_text(text, self._catalog))

    def _set_filters(self, filters: Filters) -> None:
        self.filters = filters
        for name, box in self._boxes.items():
            box.blockSignals(True)
            box.setCurrentIndex(max(0, next(
                (place for place, value in enumerate(self._values[name])
                 if value is getattr(filters, name) or value == getattr(filters, name)), 0)))
            box.blockSignals(False)
        self.owned.blockSignals(True)
        self.owned.setChecked(filters.owned)
        self.owned.blockSignals(False)
        self.clear_button.setVisible(filters.active)

    def _read_filters(self) -> None:
        self._change_filters(Filters(owned=self.owned.isChecked(), **{
            name: self._values[name][box.currentIndex()] for name, box in self._boxes.items()}))

    def clear_filters(self) -> None:
        self._change_filters(Filters())

    def _change_filters(self, filters: Filters) -> None:
        if self._profile_id is not None:
            save_quietly(lambda: self._remember(
                FILTERS.format(self._profile_id), filters.to_text()))
        self._set_filters(filters)
        self._show_heroes()
        self._show_hero()

    # Finding a hero

    def _type(self) -> None:
        """The best match is shown at once, so that typing a name is enough."""
        self._show_heroes()
        if self.search.text().strip() and self.model.items:
            self.grid.setCurrentIndex(self.model.index(0))
            self.grid.scrollToTop()

    def _show_heroes(self) -> None:
        typed = self.search.text().strip()
        wanted = {hero.id for hero in self._index.search(
            element=self.filters.element, hero_class=self.filters.hero_class)}
        known = self.book.known_heroes()
        proposed = {hero for item in self.book.items if item.status is Status.PROPOSED
                    for hero in item.entry.named}
        found = [(hero, "" if hero.id in known else
                  "Not checked yet" if hero.id in proposed else "No entry yet")
                 for _, hero in self._index.best_first(typed) if hero.id in wanted]
        if not typed:
            found.sort(key=lambda entry: bool(entry[1]))
        self.model.show(found)
        self.grid.setVisible(bool(found))
        self.no_hero.setVisible(not found)
        if not self._heroes:
            self.no_hero.say("No heroes yet", "Use Import a data pack or Collect hero data to add them.")
        else:
            self.no_hero.say(f"No hero fits “{typed}”" if typed else "No hero fits the filters",
                             "Check the spelling and the filters above.")
        self._mark()

    def _mark(self) -> None:
        """Mark the hero that is shown in the list, if the list has it."""
        for row, (hero, _) in enumerate(self.model.items):
            if hero.id == self.hero_id:
                self.grid.setCurrentIndex(self.model.index(row))
                self.grid.scrollTo(self.model.index(row))
                return
        self.grid.setCurrentIndex(QModelIndex())

    def _follow_grid(self) -> None:
        index = self.grid.currentIndex()
        if index.isValid() and not self.form.in_steps:
            self._choose(self.model.items[index.row()][0].id)

    def _open_index(self, index: QModelIndex) -> None:
        if index.isValid():
            self.open_hero(self.model.items[index.row()][0].id)

    def _choose(self, hero_id: str) -> None:
        if hero_id != self.hero_id:
            self.hero_id = hero_id
            self._trail.clear()
            self._show_hero()

    def open_hero(self, hero_id: str) -> None:
        """Show what is known about a hero, in place of the list where there is one step."""
        self._pause.stop()
        self._choose(hero_id)
        self._mark()
        if self.form.in_steps and not self.opened:
            self.opened = True
            self._arrange()
            self._focus_entries()
            reveal(self._views["heroes"])

    def look_up(self, hero_id: str) -> None:
        """Go on to a hero named in an entry. Back leads to the one before."""
        if hero_id == self.hero_id:
            return
        if self.hero_id is not None:
            self._trail.append(self.hero_id)
        self._pause.stop()
        self.hero_id, self.opened = hero_id, True
        self._mark()
        self._show_hero()
        self._arrange()
        self._focus_entries()

    def go_back(self) -> None:
        """One step: to the heroes, to the hero before, to the list, to an empty search."""
        if self.views.currentIndex() != 0:
            self.open_view("heroes")
        elif self._trail:
            self.hero_id = self._trail.pop()
            self._mark()
            self._show_hero()
            self._focus_entries()
        elif self.form.in_steps and self.opened:
            self.opened = False
            self._arrange()
            self.grid.setFocus()
            reveal(self._views["heroes"])
        else:
            self.search.clear()
            self.search.setFocus()
        self._fit_back()

    def _focus_entries(self) -> None:
        first = self.sections[Section.COUNTERS].area
        (first if self.tabs.isHidden() else self.tabs).setFocus()

    def _to_search(self) -> None:
        self.open_view("heroes")
        if self.form.in_steps and self.opened:
            self.opened = False
            self._arrange()
        self.search.setFocus()
        self.search.selectAll()

    # Showing a hero

    def _fit_back(self) -> None:
        self.head.back.setVisible(bool(self._trail) or self.form.in_steps)

    def _show_hero(self) -> None:
        hero = self._heroes.get(self.hero_id)
        self._stale = set(Section)
        self._show_parts()
        if hero is None:
            self.nobody.say("Choose a hero", "Type a name, or click a hero in the list. "
                            "Those with checked entries come first.")
            return
        waiting = len(self.book.waiting(hero.id))
        found = {section: self._found(section) for section in Section
                 if section is not Section.HISTORY}
        state, usable = self._state(hero.id)
        lines = [f"Your roster: {state}{' (can be drafted now)' if usable else ''}"]
        if waiting:
            lines.append(f"{counted(waiting, 'entry', 'entries')} not checked yet")
        if hero.changes:
            lines.append(f"Last known balance change: {hero.changes[-1]}")
        self.head.show_hero(hero, "\n".join(lines))
        self.head.review.setVisible(bool(waiting) and self.questions is None)
        for place, section in enumerate(Section):
            many = len(found.get(section, ()))
            self.tabs.setTabText(place, f"{section.value} ({many})" if many else section.value)
        self._fit_back()
        self._fit_sections()

    def _found(self, section: Section) -> list[Item]:
        ask = {Section.COUNTERS: self.book.counters_to, Section.SYNERGIES: self.book.good_with,
               Section.TEAMS: lambda hero: self.book.compositions([hero]),
               Section.STRONG: self.book.strong_against}
        return ask[section](self.hero_id)

    def _fit_sections(self, moving: bool = False) -> None:
        """Show the chosen section, or all, and fill what is in view."""
        together = self._together()
        chosen = list(Section)[max(0, self.tabs.currentIndex())]
        self.tabs.setVisible(not together)
        for section, widget in self.sections.items():
            widget.setVisible(together or section is chosen)
            heading = self.history_heading if section is Section.HISTORY else widget.heading
            heading.setVisible(together)
            if (together or section is chosen) and section in self._stale and self.hero_id:
                self._stale.discard(section)
                self._fill(section)
        if moving:
            reveal(self.sections[chosen], slide=4)

    def _fill(self, section: Section) -> None:
        hero_id = self.hero_id
        if section is Section.HISTORY:
            lines = [line for line in self.book.changes()
                     if hero_id in line.item.entry.named]
            days = self._heroes[hero_id].changes
            self.history.setHtml(
                (history(lines[:MOST_LINES], self.book)
                 or paragraph("No entry about this hero has been added, corrected or withdrawn."))
                + headline("Known balance changes of the hero")
                + paragraph("Unknown" if days is None else
                             ", ".join(str(day) for day in reversed(days)) or "None listed"))
            return
        items = self._found(section)
        shown, hidden = split(
            items, self.filters, hero_id, self._roster, self._include_built)
        self.sections[section].show_cards(
            [self._card(item, section) for item in shown],
            self._nothing(section, hidden), hidden)

    def _nothing(self, section: Section, hidden: int) -> tuple[str, str]:
        if hidden:
            return (f"{counted(hidden, 'entry', 'entries')} hidden by your filters",
                    "Change the filters above, or clear them.")
        name = self.book.name(self.hero_id)
        waiting = len(self.book.waiting(self.hero_id))
        what = {Section.COUNTERS: "Nobody checked yet who beats it", Section.SYNERGIES: "No partner checked yet",
                Section.TEAMS: "No team checked yet",
                Section.STRONG: "Nothing checked yet"}[section]
        return what, (
            f"{counted(waiting, 'entry waits', 'entries wait')} for your word about {name}."
            if waiting else f"What counted matches and skills say of {name} is in the Overview.")

    def _card(self, item: Item, section: Section) -> EntryCard:
        entry, roles, hero_id = item.entry, dict(item.entry.roles), self.hero_id

        def chips(heroes: Iterable[str], side: Side) -> list[HeroChip]:
            return [self._chip(hero, side, roles.get(hero, ())) for hero in heroes]
        partners = item.partners(hero_id)
        also = ""
        if section is Section.STRONG:
            groups = [("", chips(entry.against, Side.THEIRS))]
            if partners:
                groups.append(("TOGETHER WITH", chips(partners, Side.MINE)))
        else:
            together = section is Section.COUNTERS and len(partners) > 1
            groups = [("TOGETHER" if together else "", chips(partners, Side.MINE))]
            others = [self.book.name(hero) for hero in entry.against if hero != hero_id]
            also = f"Also against {', '.join(others)}." if others else ""
        return EntryCard(item, self.book, groups, self.review_again, also)

    # Views

    def open_view(self, name: str) -> None:
        if name == "review" and self.questions is not None:
            name = "questions"  # the review is the owner's
        self.view_buttons[name].setChecked(True)
        # Work for the owner: it opens from Settings, or from a hero, and only then stands here.
        self.view_buttons["review"].setVisible(name == "review")
        place = list(self._views).index(name)
        if self.views.currentIndex() != place:
            self.review.keep_note()
            self.views.setCurrentIndex(place)
            reveal(self.views)
            if name == "review":
                self.review.start(self.book)
                self.review.evidence.setFocus()

    def open_review(self, hero_id: str | None = None) -> None:
        """The review, beginning with what is proposed about this hero."""
        self.open_view("review")
        self.review.start(self.book, hero_id)

    def review_again(self, entry_id: str) -> None:
        """One entry in the review, also if the owner has decided about it before."""
        if self.book.get(entry_id) is not None:
            self.open_view("review")
            self.review.look_again(self.book, entry_id)

    def open_entry(self, entry_id: str) -> None:
        """Show an entry where it belongs: with its hero, or in the review while it waits."""
        item = self.book.get(entry_id)
        if item is None:
            return
        if item.status is Status.PROPOSED:
            self.review_again(entry_id)
            return
        hero_id = next((hero for hero in (*item.entry.against, *item.entry.heroes)
                        if hero in self._heroes), None)
        if hero_id is None:
            return
        section = Section.HISTORY if not item.usable else {
            Kind.COUNTER: Section.COUNTERS if hero_id in item.entry.against else Section.STRONG,
            Kind.SYNERGY: Section.SYNERGIES, Kind.COMPOSITION: Section.TEAMS}[item.entry.kind]
        self.open_view("heroes")
        self.open_hero(hero_id)
        self.tabs.setCurrentIndex(list(Section).index(section))

    def _follow_link(self, address: QUrl) -> None:
        if address.scheme() == "entry":
            self.open_entry(address.path())
        elif address.scheme() == "review":
            self.review_again(address.path())
        else:
            open_link(address)

    @property
    def reviewing(self) -> bool:
        """The review is on the screen, perhaps with a note being written."""
        asked = self.questions
        return self.review.isVisible() or (
            asked is not None and asked.isVisible() and asked.unsaved)

    # New hero data: the window builds the page again
    def state(self) -> dict:
        view = next(name for name, button in self.view_buttons.items() if button.isChecked())
        return {"search": self.search.text(), "hero": self.hero_id, "opened": self.opened,
                "view": view}

    def restore(self, state: dict) -> None:
        self.search.setText(state["search"])
        if state["hero"] is not None and state["opened"]:
            self.open_hero(state["hero"])
        self.open_view(state["view"])

    def private(self) -> list[QWidget]:
        """Everything that may show the owner's own words, to be hidden in a problem report."""
        found = [self.review.note, *([self.questions.words] if self.questions else [])]
        if self.review.item is not None and self.review.item.note:
            found.append(self.review.evidence)
        if any(decision.note for decision in self.book.reviews.decisions):
            found += [self.changes, self.history]
        for section, widget in self.sections.items():
            if section is not Section.HISTORY:
                found += [card.evidence for card in widget.cards
                          if card.evidence is not None and card.item.note]
        return found

    # Layout

    def minimumSizeHint(self) -> QSize:
        """What the smallest arrangement needs. That of now may need more, and must not keep
        the window, which all pages share, from becoming small again."""
        return super().minimumSizeHint().boundedTo(QSize(600, 470))

    def _together(self) -> bool:
        return self.form is Form.VERY_WIDE or (
            self.form is Form.PORTRAIT and self.width() >= 1400)

    def _show_parts(self) -> None:
        steps, hero = self.form.in_steps, self.hero_id is not None
        self.finder.setVisible(not (steps and self.opened and hero))
        shown = hero and (not steps or self.opened)
        self.head.setVisible(shown)
        self.entries.setVisible(shown)
        self._body.removeWidget(self.nobody)  # even hidden it would disturb the columns
        if not steps and not hero:
            self._body.addWidget(self.nobody, 0, 1, 2, 2)
        self.nobody.setVisible(not steps and not hero)

    def _arrange(self) -> None:
        """Every shape has a layout made for it. Nothing is only stretched or squeezed."""
        form, body = self.form, self._body
        for part in (self.finder, self.head, self.entries, self.nobody):
            body.removeWidget(part)
        # place, and the least and most width of the list and of the hero
        if form.in_steps:
            body.addWidget(self.finder, 0, 0, 2, 2)
            if form is Form.PORTRAIT:
                body.addWidget(self.head, 0, 0, 1, 2)
                body.addWidget(self.entries, 1, 0, 1, 2)
            else:
                body.addWidget(self.head, 0, 0, 2, 1)
                body.addWidget(self.entries, 0, 1, 2, 1)
            shares, finder, head = (28, 72, 0), (0, MOST), (
                (0, MOST) if form is Form.PORTRAIT else (190, 260))
        elif form is Form.STANDARD:
            body.addWidget(self.finder, 0, 0, 2, 1)
            body.addWidget(self.head, 0, 1)
            body.addWidget(self.entries, 1, 1)
            shares, finder, head = (30, 70, 0), (260, 420), (0, MOST)
        else:
            for place, part in enumerate((self.finder, self.head, self.entries)):
                body.addWidget(part, 0, place, 2, 1)
            shares = (30, 20, 50) if form is Form.WIDE else (24, 14, 62)
            finder, head = (300, 1100), (260, 520)
        for column, share in enumerate(shares):
            body.setColumnStretch(column, share)
        body.setRowStretch(0, 0)
        body.setRowStretch(1, 1)
        for part, (least, most) in ((self.finder, finder), (self.head, head)):
            part.setMinimumWidth(least)
            part.setMaximumWidth(most)
        self.head.arrange(form)
        self.review.arrange(form)
        self._show_parts()
        self._fit_back()
        self._fit_sections()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        form = form_of(self.width(), self.height())
        before = self._together()
        if form is not self.form or before == self.tabs.isVisibleTo(self):
            self.form = form
            self._arrange()
        # On a very large screen text and tiles take a step up in size too.
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
            self.grid.fit()

    def eventFilter(self, watched, event) -> bool:
        """From the search field, the arrow keys move in the list and Enter opens the hero."""
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._open_index(self.grid.currentIndex())
                return True
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.grid.event(event)
                return True
        return super().eventFilter(watched, event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.views.currentIndex() == 0 and not self.opened:
            self.search.setFocus()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.review.keep_note()
