"""Entering a live draft by hand: both teams, bans, corrections, advice and the result."""

import json
import logging
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from enum import Enum

from PySide6.QtCore import (
    QAbstractListModel,
    QElapsedTimer,
    QEvent,
    QModelIndex,
    QPoint,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QFontMetricsF, QKeySequence, QPainter, QRegion, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import nicknames
from draftiqe7.asking.after import Ask, chosen, every
from draftiqe7.asking.told import KEY as TOLD
from draftiqe7.asking.told import MOST_LINES, MOST_SUGGESTED, Reply, Told, Way, told_in, with_told
from draftiqe7.catalog import ANY, MIDDLE, HeroIndex, fold
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.feedback import Feedback, from_text, to_text
from draftiqe7.coach.model import Advice, Go, Situation
from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.choices import (
    Choice,
    Target,
    choices,
    common_reason,
    left_out,
    means_refused,
    next_target,
)
from draftiqe7.draft.outcome import KEY, answers_in, fitting, usable
from draftiqe7.draft.rules import FIRST, RulesError, load_rules
from draftiqe7.draft.state import Action, Draft, DraftError, IllegalAction, Kind, Severity, Side
from draftiqe7.draft.unlisted import name_without_data, unlisted_id
from draftiqe7.draft.warfare import NOTHING_READ, RuleList, Shown
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.models.rta_stats import TOP
from draftiqe7.report.shown import TOKEN, Shown, new_token, token_in
from draftiqe7.roster import Playstyle
from draftiqe7.stats.book import Age, Measure, Scope, StatsBook, group_name
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.ui.advice_panel import AdvicePanel, Form
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.asking import AskDialog, Faces
from draftiqe7.ui.cards import (
    HeroCard,
    HeroGrid,
    HeroTile,
    Lineup,
    name_room,
    Spotlight,
    StageLine,
    TurnTrack,
)
from draftiqe7.ui.controls import Button, Empty, FadeLabel, NoticeArea, colour, paint_halo
from draftiqe7.ui.draft_history import DraftHistory
from draftiqe7.ui.fight_view import lines_of_plan
from draftiqe7.ui.icons import icon
from draftiqe7.ui.live_view import LiveView
from draftiqe7.ui.motion import SLOW, Blend
from draftiqe7.ui.nickname_dialog import NicknameDialog
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.practice_parts import PracticeMode
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import GAP, PAGE, RADIUS
from draftiqe7.ui.thinking import Thinking

log = logging.getLogger("draftiqe7")

TEAM = {Side.MINE: "My team", Side.THEIRS: "Opponent"}
WHOSE = {Side.MINE: "Your", Side.THEIRS: "Opponent's"}
STEP = {Kind.PRE_BAN: "pre-ban", Kind.PICK: "pick", Kind.FINAL_BAN: "ban"}
DONE = {Kind.PRE_BAN: "pre-banned", Kind.PICK: "picked", Kind.FINAL_BAN: "banned"}
TEAM_WIDTH = (224, 380)  # least and most
WIDER_TEAM = 480  # the most where the advice has a column of its own
SPOTLIGHT_FROM = 820  # width of the middle at which one hero is shown in full
TOGETHER = 3700  # on very wide windows the draft stays together in the middle
# In windows narrower than this things move to second lines. The window's width decides and
# not the page's: a page not in view may still have the size it was made with.
NARROW_BELOW = 861
NARROW_TEAM = (150, 200)  # least and most width of a team there
STACKED_FROM = 800  # height of a narrow page from which every suggestion has a line of its own
LEAST_WIDTH = 600  # the least the page asks for, with text of the usual size
# The most height it asks for: enough for every arrangement with text of the usual size, and
# a page not in view, still arranged for another shape, never keeps the window high.
LEAST_HEIGHT = 460
LARGE = QSize(2900, 1500)  # from here on text and cards take a step up
_POINTS = "ordinaryPoints"
STATISTICS_OF = "advice_statistics:{}"  # per profile: whose statistics, if the player chose
LEAGUE_ONLY = "league"  # chosen by hand; without a choice the app takes what counts matches
FOLDED = "advice_folded"
LONGEST_LINE = 300  # of the plan, as it is kept for the questions
KEEP_AFTER = 1500  # milliseconds without anything new, then what was suggested is written
MET_FIRST = 20  # how many of the heroes met most lead the opponent's list
ARROWS = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right)
MOUSE = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick,
         QEvent.Type.MouseButtonRelease)


def _is_typing(event) -> bool:
    """A key that writes something. Space alone presses the button that has the focus."""
    held = Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
    return (event.text().isprintable() and bool(event.text().strip())
            and not event.modifiers() & held)


def _names_in(record: str) -> dict[str, str]:
    """The hero names a stored draft carries with it, for heroes the data may lose."""
    try:
        return {hero: name for hero, name in json.loads(record)["names"].items()
                if isinstance(name, str) and name}
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return {}


def _before_reopening(record: str) -> dict | None:
    """What an ended draft was before it was taken back to correct it."""
    try:
        before = json.loads(record).get("before")
        return before if isinstance(before["record"], dict) else None
    except (ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return None


class Shape(Enum):
    """The window decides, not the player."""

    SMALL = "small"
    STANDARD = "standard"
    WIDE = "wide"
    VERY_WIDE = "very wide"
    PORTRAIT = "portrait"


def shape_of(size: QSize) -> Shape:
    """The advice moves beside the hero list as soon as there is room for both."""
    if size.height() > size.width() * 1.1:
        return Shape.PORTRAIT
    if size.width() >= 3000 and size.width() >= size.height() * 2:
        return Shape.VERY_WIDE
    for shape, least in ((Shape.WIDE, 2150), (Shape.STANDARD, 1180)):
        if size.width() >= least:
            return shape
    return Shape.SMALL


def _fix_heights(team: QWidget) -> None:
    """Titles and captions keep their height; the cards share what is left."""
    for label in team.findChildren(QLabel):
        label.setFixedHeight(label.sizeHint().height())


class _Filter(QComboBox):
    """Narrows the hero list. The wheel scrolls the page, never a filter by accident."""

    def __init__(self, name: str, everything: str, values: tuple[str, ...]) -> None:
        super().__init__()
        self.setAccessibleName(name)
        self.setToolTip(f"{name}. A typed name always searches all heroes.")
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(7)
        self.addItem(everything, ANY)
        for value in values:
            self.addItem(value, value)

    def wheelEvent(self, event) -> None:
        event.ignore()


class _ChoiceModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[Choice] = []
        self.counted_by = ""  # whose matches a note rests on

    def show(self, items: list[Choice]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        choice = self.items[index.row()]
        if role == HeroTile.HERO:
            return choice.hero
        if role == HeroTile.REMARK:
            return choice.remark
        if role == HeroTile.NOTE:
            return choice.note
        if role == Qt.ItemDataRole.DisplayRole:
            return choice.hero.name
        if role == Qt.ItemDataRole.ToolTipRole and choice.note:
            return f"{choice.hero.name}. {choice.note}: {self.counted_by}"
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return ". ".join(filter(None, (choice.hero.name, choice.remark, choice.note)))
        return None


class DraftPage(QWidget):
    kept = Signal(str)  # something worth a short confirmation
    go = Signal(object)  # a coach.model.Go: the player wants the review, Roster or Statistics
    league_chosen = Signal()  # it is the profile's league, which Statistics shows too

    live_first = True  # every new draft begins in Live mode; the player can open Details

    def __init__(
        self,
        profiles: ProfileRepository,
        drafts: DraftRepository,
        catalog: HeroCatalog,
        pictures: HeroPictures,
        art: ArtLoader,
        parent=None,
        *,
        book: KnowledgeBook | None = None,
        stats: StatsBook | None = None,
        settings: AppSettings | None = None,
        shown: Shown | None = None,
    ) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self.shown = shown or Shown(None)  # what was suggested, for a report about a draft
        self.token: str | None = new_token()  # of this draft there; None in practice
        self._whole: tuple[str, str | None, str, str] | None = None  # as stored when it was done
        # Makes a report about an earlier draft, given its number; set by the main window.
        self.report: Callable[[int], None] | None = None
        # What stood there at each own step, and what was answered about this draft.
        self.told = Told()
        self.asks: Callable[[], bool] = lambda: False  # whether to ask; the main window says
        self.asks_later: Callable[[], bool] = lambda: False  # from My drafts, on any day
        self.stop_asking: Callable[[], None] = lambda: None  # "Enough for today"
        self._keep_shown = QTimer(self, singleShot=True, interval=KEEP_AFTER)
        self._keep_shown.timeout.connect(self.shown.keep)
        self._nicknames: dict[str, str] = {}  # the player's own, folded, with hero IDs
        self._coach = Coach(catalog, book, stats)
        self._stats, self._settings = stats, settings
        self.playstyles: frozenset[Playstyle] = frozenset()
        self._rank = RankChoice()
        self._group: str | None = None  # chosen by the player: TOP or LEAGUE_ONLY
        self._counted: str | None = None  # whose figures are used without such a choice
        self._advice: Advice | None = None
        # Asked until 0.11 and still kept with the drafts that have it.
        self._feedback: tuple[Feedback, ...] = ()
        # Advice is worked out after the entered hero is on the screen, so entering never waits.
        self._ask = QTimer(self, singleShot=True, interval=0)
        self._ask.timeout.connect(self._show_advice)
        self.thinking = Thinking(self, self._reads_reasons, self._over_cards)
        self.thinking.ready.connect(self._show_thought)
        self._shape: Shape | None = None
        self._large = False
        self._narrow = False  # a window narrower than 861
        self._profiles = profiles
        self._drafts = drafts
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._former: dict[str, str] = {}  # names from stored drafts, of heroes now gone
        self._index = HeroIndex(catalog)
        self._pictures, self._art = pictures, art
        self._known_rules = load_rules()
        self._rules = list(self._known_rules.values())[-1]  # the newest
        self._profile_id: int | None = None
        self._roster: dict = {}
        self._include_built = False
        self._chosen: Target | None = None  # a place the player clicked
        self.draft = Draft(self._rules, Side.MINE)
        # Corrections as (before, after), so that Undo takes back the correction itself.
        self._corrections: list[tuple[Draft, Draft]] = []
        self._uncorrected: list[tuple[Draft, Draft]] = []  # those taken back, for Redo
        self._unsaved = False
        self._not_listed = False  # the typed name is no hero's whole name
        self._before: dict | None = None  # an ended draft being corrected, as it was
        self.went: tuple[str, ...] = ()  # what the player said about it; see draft/outcome.py
        # The Warfare Rules a match can have today; the main window sets where to ask.
        self.warfare_rules = lambda: RuleList(unknown=NOTHING_READ)
        self._first_known = False  # whether the player has said who picks first
        self._live_on = False
        self.practice = PracticeMode(self)

        # Top bar
        self.first = {side: Button(text, checkable=True)
                      for side, text in ((Side.MINE, "Me"), (Side.THEIRS, "Opponent"))}
        group = QButtonGroup(self)
        for side, button in self.first.items():
            group.addButton(button)
            button.setAccessibleName(f"First pick: {button.text()}")
            button.clicked.connect(lambda _=False, s=side: self.set_first(s))
        self.league = QComboBox()
        self.league.setAccessibleName("League")
        self.league.addItem("League not set", None)
        for league in self._rules.leagues:
            self.league.addItem(league.capitalize(), league)
        self.league.currentIndexChanged.connect(self._set_league)
        self.step = FadeLabel(15)
        self.step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.track = TurnTrack()
        self.stages = StageLine(self.track)
        self.undo_button = Button(
            icon("undo"), "Undo", toolTip="Take back the last step (Ctrl+Z)")
        self.undo_button.clicked.connect(self.undo)
        self.history_button = Button(
            icon("history"), "My drafts", toolTip="Earlier drafts, their results and your notes")
        self.history_button.clicked.connect(lambda _=False: self.open_history())
        self.live_button = Button(
            icon("done", "on_accent"), "Live", objectName="primary",
            toolTip="Back to one step at a time, in large words and pictures")
        self.live_button.clicked.connect(lambda _=False: self.show_live(True))
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(QLabel("FIRST PICK", objectName="caption"))
        for button in self.first.values():
            bar.addWidget(button)
        bar.addWidget(self.league)
        self._turn = QWidget()
        turn = QVBoxLayout(self._turn)
        turn.setContentsMargins(0, 0, 0, 0)
        turn.setSpacing(3)
        turn.addWidget(self.step)
        turn.addWidget(self.stages)
        bar.addWidget(self._turn, 1)
        self._bar = bar
        tools = (self.undo_button, self.history_button, self.live_button)
        for button in tools:
            bar.addWidget(button)
        self._labelled = {}
        for button in tools:
            self._labelled[button] = button.text()
            button.setAccessibleName(button.text())
            button.setMinimumWidth(38)  # narrow windows show only the icon

        # Centre
        self.where = FadeLabel(13)
        self.where.setMinimumHeight(self.where.sizeHint().height() + 8)
        self.remove_button = Button(icon("delete"), "Remove it")
        self.remove_button.clicked.connect(self.remove_step)
        self.cancel_button = Button("Cancel")
        self.cancel_button.clicked.connect(self.follow_rules)
        self.skip_button = Button("Go to the picks")
        self.skip_button.clicked.connect(self.skip_pre_bans)
        self.typed_button = Button("Enter as typed")
        self.typed_button.setToolTip(
            "For a hero who is not in the list, for example a new one (Ctrl+Enter)")
        self.typed_button.clicked.connect(self.enter_unlisted)
        self.leave_button = Button("Leave unchanged")
        self.leave_button.setToolTip("Put this earlier draft back as it was")
        self.leave_button.clicked.connect(self.leave_unchanged)
        self.why_button = Button(icon("question"), "Why not?")
        self.why_button.setAccessibleName("Why not this hero?")
        self.why_button.clicked.connect(lambda _=False: self.explain_marked())
        # As high as the title beside it, so that its appearing does not move the list.
        self.why_button.setFixedHeight(self.where.minimumHeight())
        top = QHBoxLayout()
        top.addWidget(self.where, 1)
        # Beside the title, or under it where the middle is narrow. A layout and not a widget
        # of its own: then the list below stands in its new place at once.
        self._actions = actions = QHBoxLayout()
        for button in (self.why_button, self.typed_button, self.skip_button, self.remove_button,
                       self.cancel_button, self.leave_button):
            actions.addWidget(button)
            button.hide()
        top.addLayout(actions)
        self._top = top
        self.search = QLineEdit(
            placeholderText="Type a hero name, press Enter", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Hero name")
        self.search.textChanged.connect(self._show_choices)
        self.element_filter = _Filter("Element", "All elements", catalog.elements)
        self.class_filter = _Filter("Class", "All classes", catalog.classes)
        self.filter_boxes = self.element_filter, self.class_filter
        for box in self.filter_boxes:
            box.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            box.activated.connect(self._filtered)
        self.show_all_button = Button(icon("close"), "", toolTip="Show all heroes again")
        self.show_all_button.setAccessibleName("Show all heroes again")
        self.show_all_button.clicked.connect(self.clear_filters)
        self.show_all_button.hide()
        self.model = _ChoiceModel()
        self.grid = HeroGrid(pictures, art)
        self.grid.setAccessibleName("Heroes to choose from")
        self.grid.setModel(self.model)
        # A right click, or the menu key, asks about a hero without entering it.
        self.grid.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.grid.customContextMenuRequested.connect(self._ask_at)
        self.unlisted_button = Button(icon("add"), "")
        self.unlisted_button.setToolTip(
            "For a hero the data does not have yet, for example a new one (Ctrl+Enter)")
        self.unlisted_button.clicked.connect(self.enter_unlisted)
        self.unlisted_button.hide()
        self.nickname_button = Button("")
        self.nickname_button.setToolTip("Say which hero you mean, once, and the app knows it")
        self.nickname_button.clicked.connect(
            lambda _=False: self.edit_nicknames(self.search.text()))
        self.nickname_button.hide()
        self.empty = Empty("search")
        self.empty.hide()
        self.refused = QLabel(objectName="muted")  # why a hero with the typed name is not listed
        self.refused.setWordWrap(True)
        self.refused.hide()
        self.spotlight = Spotlight(pictures, art)
        # Waits for a pause in typing, so that heroes only typed past are not loaded.
        self._pause = QTimer(self, singleShot=True, interval=150)
        self._pause.timeout.connect(self._show_spotlight)
        self.grid.selectionModel().currentChanged.connect(lambda *_: self._marked_changed())
        self.lineup = Lineup(pictures, art)
        self.lineup.setMinimumHeight(120)  # low windows also hold the result and the review
        self.grid.clicked.connect(self._enter_clicked)
        self.grid.activated.connect(self._enter_index)
        self._entering = False
        # What a click entered, so that the rest of a double click enters nobody else.
        self._pressed_at = QPoint()
        self._entered_at: QPoint | None = QPoint()  # None: by a button, so anywhere counts
        self._since_entry = QElapsedTimer()
        self._swallow = False
        self.message = NoticeArea()
        self.message.hide()
        self.panel = AdvicePanel(pictures, self._heroes.get, self._name)
        self.panel.wanted.connect(self._take_suggested)
        self.panel.group_chosen.connect(self._choose_group)
        self.panel.go.connect(self._follow)
        self.panel.opened.connect(self._make_room)
        self.panel.folded.connect(self._keep_folded)

        self.result_row = QWidget()
        self._result_lines = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.result_row)
        self._result_lines.setContentsMargins(0, 0, 0, 0)
        answers = QWidget()  # the note goes under them where the middle is narrow
        result = QHBoxLayout(answers)
        result.setContentsMargins(0, 0, 0, 0)
        self._result_lines.addWidget(answers)
        asked = QLabel("How did the battle go?")
        asked.setMinimumWidth(1)  # with large text it gives way before the window grows
        result.addWidget(asked)
        self.results = {value: Button(text, checkable=True)
                        for value, text in ((WON, "Won"), (LOST, "Lost"))}
        for value, button in self.results.items():
            button.clicked.connect(lambda checked, v=value: self._set_result(v if checked else None))
            result.addWidget(button)
        self.note = QLineEdit(placeholderText="Your note, if you like")
        self.note.setMaxLength(500)
        self.note.setAccessibleName("Note about this draft")
        self.note.editingFinished.connect(self._keep)
        self._result_lines.addWidget(self.note, 1)

        self.centre = QFrame(objectName="panel")
        middle = QVBoxLayout(self.centre)
        middle.setContentsMargins(14, 10, 14, 10)
        middle.setSpacing(8)
        middle.addLayout(top)
        looking = QHBoxLayout()
        looking.setSpacing(6)
        looking.addWidget(self.search, 1)
        self._filter_row = QWidget()  # under the search field where the middle is narrow
        narrowing = QHBoxLayout(self._filter_row)
        narrowing.setContentsMargins(0, 0, 0, 0)
        narrowing.setSpacing(6)
        for control in (self.element_filter, self.class_filter, self.show_all_button):
            narrowing.addWidget(control)
        looking.addWidget(self._filter_row)
        self._looking = looking
        middle.addLayout(looking)
        self._list = QWidget()  # gives its place to the words of the advice in small windows
        choosing = QHBoxLayout(self._list)
        choosing.setContentsMargins(0, 0, 0, 0)
        choosing.setSpacing(GAP)
        self.finding = QWidget()  # Live mode shows this very list too
        finding = QVBoxLayout(self.finding)
        finding.setContentsMargins(0, 0, 0, 0)
        finding.setSpacing(8)
        finding.addWidget(self.refused)
        finding.addWidget(self.grid, 1)
        finding.addWidget(self.empty, 1)
        finding.addWidget(self.unlisted_button, 0, Qt.AlignmentFlag.AlignHCenter)
        finding.addWidget(self.nickname_button, 0, Qt.AlignmentFlag.AlignHCenter)
        finding.addStretch(0)  # used only where nothing above it takes the height
        self._choosing = choosing
        choosing.addWidget(self.finding, 1)
        choosing.addWidget(self.spotlight)
        middle.addWidget(self._list, 1)
        middle.addWidget(self.lineup, 1)
        middle.addWidget(self.message)
        middle.addWidget(self.result_row)
        middle.addWidget(self.panel)
        self._middle = middle

        # A click on these leaves the keys with the search field: a space typed in a name
        # would otherwise press the button again. They are still reached with Tab.
        for button in (self.why_button, *self.first.values(), self.undo_button, self.history_button, self.live_button,
                       self.remove_button,
                       self.cancel_button, self.skip_button, self.unlisted_button,
                       self.typed_button, self.leave_button, self.nickname_button,
                       self.show_all_button,
                       *self.results.values()):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        # Teams
        self.slots: dict[tuple[Kind, Side, int], HeroCard] = {}
        self._pre_ban_rows: dict[Side, QBoxLayout] = {}
        self._body = QGridLayout()
        self._body.setSpacing(GAP)
        self._panels = {side: self._team(side) for side in Side}
        # Light behind the team whose turn it is.
        self._light = {side: Blend(self, self._redraw_edges, ms=SLOW) for side in Side}

        self._details = QWidget()  # everything at once; Live mode stands in its place
        layout = QVBoxLayout(self._details)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        self._above = QVBoxLayout()
        self._above.setSpacing(6)
        self._above.addLayout(bar)
        layout.addLayout(self._above)
        layout.addLayout(self._body, 1)
        self.live = LiveView(self)
        self.live.hide()
        either = QVBoxLayout(self)
        either.setContentsMargins(0, 0, 0, 0)
        either.addWidget(self._details)
        either.addWidget(self.live)
        # Only now: an event that came while the page was being made found parts missing.
        for part in (self.league, self.search, self.element_filter, self.class_filter, self.grid,
                     self.grid.viewport(), *self.live.tappable):
            part.installEventFilter(self)

        for keys, action in ((QKeySequence.StandardKey.Undo, self.undo),
                             (QKeySequence.StandardKey.Redo, self.redo)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
        for number in range(5):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{number + 1}"), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda n=number: self._explain(n))
            take = QShortcut(QKeySequence(f"Alt+{number + 1}"), self)
            take.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            take.setAutoRepeat(False)  # a held key would fill the team
            take.activated.connect(lambda n=number: self.take_number(n))
        ask = QShortcut(QKeySequence("Ctrl+0"), self)
        ask.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        ask.activated.connect(self.explain_marked)
        if settings is not None and settings.get(FOLDED) == "1":
            self.panel.fold(True)
        self._arrange()
        self.show_live(self.live_first)

    # Live mode. It borrows the search field, the list, the messages and the note, so that
    # there is one of each and both faces of the page always say the same.

    @property
    def live_on(self) -> bool:
        return self._live_on

    @property
    def own_draft(self) -> tuple[Draft, str | None]:
        """The player's own draft and its result, also while practice stands in its place."""
        kept = self.practice._kept if self.practice.on else {}
        return kept.get("draft", self.draft), kept["result"] if kept else self._result()

    def show_live(self, on: bool) -> None:
        """Show the draft step by step, or everything at once."""
        on = on or self.practice.on  # practice is Live only
        if on != self._live_on:
            self._live_on = on
            self.panel.close_text()
            if on:
                self.live.borrow()  # with the filters, which stay as they are set
            else:
                self.live.give_back()
                self._looking.insertWidget(0, self.search, 1)
                self._place_filters()
                self._choosing.insertWidget(0, self.finding, 1)
                self.finding.show()
                middle = self.centre.layout()
                middle.insertWidget(middle.indexOf(self.result_row), self.message)
                self._result_lines.addWidget(self.note, 1)
                self._order_keys()
            self._details.setVisible(not on)
            self.live.setVisible(on)
            if not on:
                self._arrange()
        self.refresh()
        self.search.setFocus()

    @property
    def waiting(self) -> bool:
        """Whether advice for what is on the screen is still to come."""
        return self._ask.isActive()

    @property
    def rule_open(self) -> bool:
        """This match can have a Warfare Rule, and nobody has said yet which one."""
        return (self.draft.may_have_warfare and self.draft.warfare is None
                and not self.draft.actions and self._before is None)

    @property
    def rule_answered(self) -> bool:
        """It was answered, and no step has followed: then Undo takes back the answer."""
        return self._live_on and self.draft.warfare is not None and not self.draft.actions

    def answer_rule(self, rule: Shown | None) -> None:
        """What the game shows before the pre-bans. None asks again."""
        self._change(replace(self.draft, warfare=rule))
        self._arm(self._pressed_at)
        self.search.setFocus()

    @property
    def first_pick_open(self) -> bool:
        """The picks are due, and nobody has said yet who begins."""
        target = self.target
        return (target is not None and target.kind is Kind.PICK and target.place is None
                and not self._first_known and not any(map(self.draft.picks, Side)))

    @property
    def first_pick_answered(self) -> bool:
        """It was answered, and no pick has followed: then Undo takes back the answer."""
        target = self.target
        return (self._live_on and self._first_known and target is not None
                and target.kind is Kind.PICK and not any(map(self.draft.picks, Side)))

    def answer_first(self, side: Side) -> None:
        skipped = self._chosen is not None  # past pre-bans that were not entered
        self._first_known = True
        self.set_first(side)
        if skipped:
            self.skip_pre_bans()
        self.refresh()
        self._arm(self._pressed_at)
        self.search.setFocus()

    def take_live(self, hero: str, suggested: bool) -> None:
        """A tap on a picture. A second one at the same place belongs to a double click."""
        if suggested:
            self.enter_suggested(hero)
        else:
            self.enter(hero)
            self.search.setFocus()
        self._arm(self._pressed_at)

    # Own ways, and the questions about them

    def _note_way(self, target: Target, hero: str) -> None:
        """What stood there when this step was taken, if anything did. Asks nothing."""
        advice = self._advice
        if (self.practice.on or self._before is not None or target.side is not Side.MINE
                or target.kind is Kind.PRE_BAN or advice is None or self._ask.isActive()
                or advice.ahead or advice.target != target or not advice.suggestions):
            return
        shown = self.live.shown_heroes if self._live_on else [
            one.hero for one in advice.suggestions]
        turn = self.draft.turn()
        left = turn.left if target.kind is Kind.PICK and turn and turn.side is Side.MINE else 1
        self.told = self.told.with_way(Way(
            len(self.draft.actions), target.kind, hero, tuple(shown[:MOST_SUGGESTED]),
            max(1, min(left, 5))))

    @property
    def last_way(self) -> Way | None:
        """An own way in the newest own steps that nobody has given a reason for. It goes when
        the next own step is taken."""
        if not self.asks() or self.practice.on or self._before is not None:
            return None
        told = self.told.of(self.draft)
        mine = [step for step, action in enumerate(self.draft.actions)
                if action.side is Side.MINE]
        way = told.ways.get(mine[-1]) if mine else None
        return way if way and way.own and f"why/{way.step}" not in told.replies else None

    def reply(self, question: str, reply: Reply) -> None:
        """Kept with the draft at once. It changes nothing in the advice."""
        self.told = self.told.of(self.draft).with_reply(question, reply)
        self._keep()

    def questions(self) -> list[Ask]:
        """What to ask about the draft on the screen, now that it is over."""
        if self.practice.on or self._before is not None or not self.asks():
            return []
        return chosen(self.draft, self.told.of(self.draft), self._result(), self._name,
                      int(self.token or "0", 16) % 97)

    def _note_plan(self) -> None:
        """What the plan said, for the questions about it: the first one that was shown."""
        fight = self._advice.fight if self._advice else None
        if (fight is None or self.practice.on or self._before is not None
                or self.told.places or self.told.lines or not self.draft.finished):
            return
        self.told = replace(self.told, places=tuple(
            (spot.value, point.hero) for spot, point in fight.places),
            lines=tuple(f"{line.caption}: {line.text}"[:LONGEST_LINE]
                        for line in lines_of_plan(fight))[:MOST_LINES])
        if self.told.places or self.told.lines:
            self._keep()

    def answer_after(self, answer: str) -> None:
        """How it went, in one tap; a second one takes it back."""
        chosen = {*self.went} ^ {answer}
        self.went = usable(chosen)
        self._keep()
        self.live.refresh()

    def toggle_playstyle(self, style: Playstyle) -> None:
        """Add this one or take it away. The others stay as they are."""
        chosen = self.playstyles ^ {style}
        if save(self, lambda: self._profiles.set_playstyles(self._profile_id, chosen)):
            self.playstyles = frozenset(chosen)
            self.refresh()
        self.search.setFocus()

    def whose_figures(self) -> str:
        """Whose matches the suggestions or the order of the list rest on, in one line."""
        target, group = self.target, self._figures_of()
        if target is None or self._stats is None:
            return ""
        origin = self._stats.origin(Scope(group)) if group else None
        if origin is None:
            return "No statistics on this PC yet. See Meta, Statistics."
        fresh = self._stats.freshness(Scope(group))
        if not fresh.usable:
            return f"The statistics are not used. {fresh.text}."
        who = "the top players" if group == TOP else group_name(group)
        # As published: Smilegate names no time zone for its time.
        until = f"{origin.stamp:%Y-%m-%d %H:%M}" if origin.stamp else f"{origin.until}"
        rests = (f"From {origin.battles:,} counted matches of {who}, until {origin.until}."
                 if origin.battles is not None else
                 f"From the figures of {who}, until {until}.")
        return rests if fresh.age is Age.CURRENT else f"{rests} {fresh.text}."

    def _team(self, side: Side) -> QFrame:
        frame = QFrame(objectName=side.value)
        frame.setMinimumWidth(TEAM_WIDTH[0])
        frame.setMaximumWidth(TEAM_WIDTH[1])
        inside = QWidget(objectName="scrollBody")
        area = QScrollArea(widgetResizable=True)  # for low screens
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inside)
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.addWidget(area)
        column = QVBoxLayout(inside)
        column.setContentsMargins(10, 6, 10, 8)
        column.setSpacing(5)
        column.addWidget(QLabel(TEAM[side], objectName=f"{side.value}Title"))
        column.addWidget(QLabel("PRE-BANS", objectName="caption"))
        self._pre_ban_rows[side] = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._pre_ban_rows[side].setSpacing(6)
        column.addLayout(self._pre_ban_rows[side])
        column.addWidget(QLabel("PICKS", objectName="caption"))
        for number in range(self._rules.team_size):
            column.addWidget(self._add_slot(Kind.PICK, side, number), 1)
        column.addWidget(QLabel("BAN", objectName="caption"))
        column.addWidget(self._add_slot(Kind.FINAL_BAN, side, 0))
        column.addStretch()
        _fix_heights(inside)
        return frame

    def _add_slot(self, kind: Kind, side: Side, number: int) -> HeroCard:
        slot = HeroCard(side, self._pictures, self._art,
                        number + 1 if kind is Kind.PICK else None)
        slot.clicked.connect(lambda _=False: self.choose_slot(kind, side, number))
        self.slots[kind, side, number] = slot
        return slot

    # Shape

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for button, text in self._labelled.items():
            room = 1130 if button is not self.live_button else NARROW_BELOW
            button.setText(text if self.width() >= room else "")
        self._narrow_parts()
        self._arrange()
        self._fit_to_text()
        self._fit_spotlight()
        self.why_button.setText("Why not this hero?" if self.width() >= 1500 else "Why not?")

    def _narrow_parts(self) -> None:
        """In a narrow window the turn has a line of its own, and in the three columns,
        which keep both teams in view even when it is high, parts stand under each other."""
        narrow = self.window().width() < NARROW_BELOW
        if narrow == self._narrow:
            return
        self._narrow = narrow
        middle = self.centre.layout()
        if narrow:
            self._bar.insertStretch(4, 1)  # the buttons stay at the right
            self._above.addWidget(self._turn)
            self._top.removeItem(self._actions)
            self._actions.setParent(None)
            middle.insertLayout(1, self._actions)
            middle.setAlignment(self._actions, Qt.AlignmentFlag.AlignRight)
        else:
            self._bar.takeAt(4)
            self._bar.insertWidget(4, self._turn, 1)
            middle.removeItem(self._actions)
            self._actions.setParent(None)
            self._top.addLayout(self._actions)
        self._place_filters()
        for panel in self._panels.values():
            column = panel.findChild(QScrollArea).widget().layout()
            column.setContentsMargins(*((5, 4, 5, 6) if narrow else (10, 6, 10, 8)))
            panel.setMinimumWidth(NARROW_TEAM[0] if narrow else TEAM_WIDTH[0])

    def _place_filters(self) -> None:
        """Beside the search field, or under it where the middle is narrow."""
        if self._live_on:
            return  # Live mode has them
        if self._narrow:
            middle = self.centre.layout()
            middle.insertWidget(middle.indexOf(self._looking) + 1, self._filter_row)
        else:
            self._looking.addWidget(self._filter_row)

    def _fit_to_text(self) -> None:
        """Under each other where side by side would cut words: narrow windows, and large
        text in a small one."""
        if self._shape is Shape.PORTRAIT:
            team = (self.width() - GAP) // 2
        else:
            team = max(self._panels[Side.MINE].minimumWidth(),
                       min(TEAM_WIDTH[1], round(self.width() * 0.23)))
        words = (team - 28) // 2 - 45  # beside the face, in half of the column
        stacked = self._narrow or words < 0.6 * name_room(self.font())
        for row in self._pre_ban_rows.values():
            row.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                             else QBoxLayout.Direction.LeftToRight)
        # the note about the battle goes under the buttons where it would be a stub
        middle = self.width() - 2 * team - 2 * GAP - 28
        answers = self._result_lines.itemAt(0).widget().sizeHint().width()
        stub = self.note.fontMetrics().horizontalAdvance(self.note.placeholderText()) + 24
        under = self._narrow or (self._shape is Shape.SMALL and middle - answers - 8 < stub)
        self._result_lines.setDirection(QBoxLayout.Direction.TopToBottom if under
                                        else QBoxLayout.Direction.LeftToRight)

    def minimumSizeHint(self) -> QSize:
        """What the arrangement for the narrowest windows needs, whatever is shown now.

        Otherwise a wide arrangement, once on the screen, would keep the window wide.
        """
        left, top, right, bottom = PAGE
        # the top bar with its buttons as icons, and the turn on a line of its own
        bar = [self._bar.itemAt(n).widget() for n in range(self._bar.count())]
        bar = [part for part in bar if part is not None and part is not self._turn]
        narrow = sum(38 if part in self._labelled else part.minimumSizeHint().width()
                     for part in bar) + 8 * len(bar)
        above = self._above.minimumSize()
        middle = self.centre.minimumSizeHint()
        teams = [panel.minimumSizeHint().height() for panel in self._panels.values()]
        height = above.height() + GAP + max(middle.height(), *teams)
        width = max(LEAST_WIDTH, narrow + left + right)
        return QSize(width, min(LEAST_HEIGHT, height + top + bottom))

    def _arrange(self) -> None:
        """Put teams, list and advice where the shape of the window wants them."""
        large = self.width() >= LARGE.width() and self.height() >= LARGE.height()
        shape = Shape.SMALL if self._narrow else shape_of(self.size())
        moved = shape is not self._shape
        resized, self._large = large != self._large, large
        self._size_teams(shape)
        beside = shape in (Shape.WIDE, Shape.VERY_WIDE)
        high = self.height()
        card = (124 if high >= 1000 else 104) if beside else (
            124 if shape is Shape.PORTRAIT else 56 if high < 590 else 110 if high < 720
            else 124 if high < 960 else 136)
        form = {Shape.WIDE: Form.COLUMN, Shape.VERY_WIDE: Form.BROAD,
                Shape.PORTRAIT: Form.ROW}.get(shape, Form.STRIP)
        # Narrow but high: all suggestions as lines below each other, and not two of them.
        stacked = self._narrow and high >= STACKED_FROM
        if stacked:
            card = round(3 * QFontMetricsF(self.font()).height()) + 8
        # First its new size, then its place: else the window would keep room for the old one.
        self.panel.set_form(form, round(card * (1.25 if large else 1)), stacked)
        if moved:
            self._shape = shape
            self._place(shape)
        if resized or moved and large:  # a part that moves gets its ordinary size back
            self._size_text()
        self._make_room(self.panel.is_open)

    def _place(self, shape: Shape) -> None:
        body, mine, theirs = self._body, *self._panels.values()
        for part in (mine, theirs, self.centre, self.panel):
            body.removeWidget(part)
        self._middle.removeWidget(self.panel)
        for n in range(6):
            body.setColumnStretch(n, 0)
            body.setRowStretch(n, 0)
        rows, columns = {0: 1}, {}
        if shape is Shape.PORTRAIT:
            body.addWidget(mine, 0, 0)
            body.addWidget(theirs, 0, 1)
            body.addWidget(self.centre, 1, 0, 1, 2)
            body.addWidget(self.panel, 2, 0, 1, 2)
            rows, columns = {0: 6, 1: 7, 2: 7}, {0: 1, 1: 1}
        elif shape is Shape.VERY_WIDE:
            for column, part in enumerate((mine, self.centre, self.panel, theirs), 1):
                body.addWidget(part, 0, column)
            columns = {0: 1, 1: 14, 2: 40, 3: 40, 4: 14, 5: 1}
        elif shape is Shape.WIDE:
            for column, part in enumerate((mine, self.centre, self.panel, theirs)):
                body.addWidget(part, 0, column)
            columns = {0: 17, 1: 39, 2: 27, 3: 17}
        else:  # the teams grow with the window, but the list keeps most of the room
            for column, part in enumerate((mine, self.centre, theirs)):
                body.addWidget(part, 0, column)
            self._middle.addWidget(self.panel)
            columns = {0: 23, 1: 54, 2: 23}
        for row, share in rows.items():
            body.setRowStretch(row, share)
        for column, share in columns.items():
            body.setColumnStretch(column, share)
        self.panel.show()
        self._order_keys()

    def _order_keys(self) -> None:
        """With Tab from the search field to what is most likely wanted next."""
        chain = [self.search, self.nickname_button, self.why_button, self.panel.take_button,
                 *self.panel.cards, *self.panel.buttons.values(), self.panel.fold_button,
                 self.element_filter, self.class_filter]
        for one, after in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(one, after)

    def _size_teams(self, shape: Shape) -> None:
        most = {Shape.PORTRAIT: 16777215, Shape.WIDE: WIDER_TEAM,
                Shape.VERY_WIDE: WIDER_TEAM}.get(shape, TEAM_WIDTH[1])
        # Taller picks on tall windows, so that no room stays empty.
        tallest = 140 if self.height() < 1200 else 230 if self.height() < 1800 else 310
        for (kind, _, _), slot in self.slots.items():
            if kind is Kind.PICK:
                slot.setMaximumHeight(tallest)
        if self._narrow:
            most = NARROW_TEAM[1]
        for panel in self._panels.values():
            panel.setMaximumWidth(round(most * 1.25) if self._large and most < 9999 else most)
        spare = 0
        if shape is Shape.VERY_WIDE:
            together = round(TOGETHER * (1.2 if self._large else 1))
            spare = max(0, (self.width() - together) // 2)
        self._body.setContentsMargins(spare, 0, spare, 0)

    def _size_text(self) -> None:
        """On very large displays everything grows, instead of only more heroes fitting in."""
        for part in self.findChildren(QWidget):  # with a stylesheet none inherits it
            font = part.font()
            if part.property(_POINTS) is None:
                part.setProperty(_POINTS, font.pointSizeF())
            font.setPointSizeF(part.property(_POINTS) * (1.25 if self._large else 1))
            part.setFont(font)
        for panel in self._panels.values():
            _fix_heights(panel)
        self.why_button.setFixedHeight(self.where.sizeHint().height() + 8)
        self.grid.fit()

    def _make_room(self, opened: bool) -> None:
        """In a strip the words of the advice take the place of the hero list, until typing."""
        self._list.setVisible(not opened and self.target is not None)
        self.lineup.setVisible(not opened and self.target is None)
        self._middle.setStretchFactor(self.panel, 1 if opened else 0)

    def _redraw_edges(self) -> None:
        """Only the strips around the two teams, not the whole page."""
        for panel in self._panels.values():
            box, reach = panel.geometry(), 12
            outer = box.adjusted(-reach, -reach, reach, reach)
            self.update(QRegion(outer).subtracted(QRegion(box)))

    def paintEvent(self, _event) -> None:
        if self._live_on:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for panel in (*self._panels.values(), self.centre):
            paint_halo(painter, QRectF(panel.geometry()).translated(0, 2), RADIUS,
                       colour("black"), 0.4)
        for side, ink in ((Side.MINE, "accent"), (Side.THEIRS, "secondary")):
            paint_halo(painter, QRectF(self._panels[side].geometry()), RADIUS, colour(ink),
                       0.42 * self._light[side].value, 11)

    def _fit_spotlight(self) -> None:
        if self._shape in (Shape.WIDE, Shape.VERY_WIDE):
            middle = self._body.cellRect(0, 1 if self._shape is Shape.WIDE else 2).width()
        elif self._shape is Shape.PORTRAIT:
            middle = self.width()
        else:
            team = max(TEAM_WIDTH[0], min(TEAM_WIDTH[1], round(self.width() * 0.23)))
            middle = self.width() - 2 * team - 2 * GAP
        self.spotlight.setVisible(self.target is not None and middle >= SPOTLIGHT_FROM)

    # Profile and roster

    def load(self, profile_id: int):
        """Read everything this screen shows for a profile."""
        return (self._profiles.get(profile_id), self._profiles.roster(profile_id),
                self._drafts.running(profile_id))

    def show_profile(self, profile_id: int, loaded=None) -> None:
        profile, roster, running = loaded or self.load(profile_id)
        self.practice.drop()
        self._profile_id = profile_id
        self._roster, self._include_built = roster, profile.include_built
        self._chosen = None
        self._forget_corrections()
        self._unsaved = False
        self._before = _before_reopening(running.record) if running is not None else None
        self._feedback = from_text(running.feedback) if running else ()
        self.went = answers_in(running.record) if running else ()
        self.told = told_in(running.record) if running else Told()
        self._read_preferences()
        self._reset_filters()
        self._former = self._former_names(running)
        self.token = token_in(running.record) if running else None
        self.token = self.token or new_token()
        self.draft = self._open(running)
        self._first_known = False
        self._show_result(running.result if running else None, running.note if running else "")
        self._whole = None
        if running is not None and self.draft.finished and self._before is None:
            self._whole = (running.record, running.result, running.note, running.feedback or "")
        if self.draft.league is None and self._before is None:
            self.draft = replace(self.draft, league=self._league())
        self.search.clear()
        self.refresh()

    def _former_names(self, running: StoredDraft | None) -> dict[str, str]:
        found: dict[str, str] = {}
        try:
            stored = self._drafts.history(self._profile_id)
        except sqlite3.Error:
            log.warning("Could not read the earlier drafts", exc_info=True)
            stored = []
        for draft in (*reversed(stored), *([running] if running else [])):
            found |= _names_in(draft.record)  # the newest has the last word
        return found

    def _record(self, draft: Draft) -> dict:
        """What is stored of a draft: its steps, and the names of its heroes."""
        for hero in (action.hero for action in draft.actions):
            if hero in self._heroes:
                self._former[hero] = self._heroes[hero].name
        names = {a.hero: self._former[a.hero] for a in draft.actions if a.hero in self._former}
        return (draft.to_dict() | ({"names": names} if names else {})
                | ({TOKEN: self.token} if self.token else {})
                | ({KEY: list(self.went)} if self.went else {})
                | ({TOLD: told.to_dict()} if (told := self.told.of(draft)) else {}))

    def _open(self, running: StoredDraft | None) -> Draft:
        if running is not None:
            try:
                return Draft.read(running.record, self._known_rules)
            except (ValueError, RulesError):
                # Kept in the history rather than overwritten by the next draft.
                log.warning("The draft in progress could not be opened", exc_info=True)
                save_quietly(lambda: self._drafts.end(self._profile_id))
        return self._new_draft()

    def _new_draft(self) -> Draft:
        return Draft(self._rules, Side.MINE, self._league())

    @property
    def own_league(self) -> str | None:
        """Read by the updates in the background too: it asks no database."""
        return self._league()

    def _league(self) -> str | None:
        """The profile's league: the same choice as on the Statistics screen."""
        return self._rank.current if self._rank.current in self._rules.leagues else None

    def roster_changed(self) -> None:
        try:
            profile = self._profiles.get(self._profile_id)
            self._roster = self._profiles.roster(self._profile_id)
            self._include_built = profile.include_built
        except sqlite3.Error:
            log.warning("Could not reread the roster", exc_info=True)
        self._show_choices()
        self._ask.start()

    def _read_preferences(self) -> None:
        """Playstyle and league, which are chosen on other pages."""
        if self._profile_id is None:
            return
        if self._settings is not None:
            try:
                self._nicknames = {fold(name): hero for name, hero
                                   in nicknames.load(self._settings, self._profile_id).items()}
            except sqlite3.Error:
                log.warning("Could not read the nicknames", exc_info=True)
        try:
            self.playstyles = self._profiles.playstyles(self._profile_id)
            if self._settings is not None:
                self._rank = load_rank(self._settings, self._profile_id)
                chosen = self._settings.get(STATISTICS_OF.format(self._profile_id))
                self._group = chosen if chosen in (TOP, LEAGUE_ONLY) else None
        except (sqlite3.Error, ValueError):
            log.warning("Could not read what the advice depends on", exc_info=True)
        self._fill_groups()

    # Nicknames

    def nickname_dialog(self, typed: str = "") -> NicknameDialog:
        def keep(names: dict[str, str]) -> bool:
            return save(self, lambda: nicknames.save(self._settings, self._profile_id, names))

        return NicknameDialog(self._catalog, nicknames.load(self._settings, self._profile_id),
                              keep, typed, self)

    def edit_nicknames(self, typed: str = "") -> None:
        if self._settings is None or self._profile_id is None:
            return
        self.nickname_dialog(typed).exec()
        self._read_preferences()
        self._show_choices()
        self.search.setFocus()

    # Advice

    @property
    def advice(self) -> Advice | None:
        """What the coach says about the draft as it is now."""
        if self._ask.isActive() or self._advice is None:
            self._ask.stop()
            self._show_advice()
        return self._advice

    def advice_changed(self) -> None:
        """Playstyle, league or anything else the advice depends on was changed elsewhere."""
        before = self._league()
        self._read_preferences()
        if self._league() != before and self._before is None:  # not into an earlier draft
            self.draft = replace(self.draft, league=self._league())
            if self.draft.actions:
                self._keep()
            self.refresh()
        self._ask.start()
        self.live.refresh()

    def read_ahead(self, seconds: float) -> bool:
        """For a quiet moment after the start. False when there is nothing left to read."""
        return self._coach.read_ahead(seconds)

    def use_book(self, book: KnowledgeBook) -> None:
        """After a decision in the review."""
        self._coach.use_book(book)
        self._ask.start()

    def use_statistics(self, stats: StatsBook | None) -> None:
        """New figures; the same book after reload() is fine."""
        self._stats = stats
        self._coach.use_statistics(stats)
        self.advice_changed()

    def _situation(self) -> Situation:
        return Situation(self.draft, self.practice.roster(), self._include_built, self.playstyles,
                         self.group, self._chosen)

    def _show_advice(self) -> None:
        situation = self._situation()
        self._advice = self._coach.advise(situation)
        if self._before is None:  # what is said while correcting was not said in the match
            self.shown.first(self.token, situation, self._advice, self._name)
            self._keep_shown.start()
        self.thinking.about(self._coach, situation, self._advice)
        self._put_advice()

    def _show_thought(self, advice: Advice) -> None:
        """The same list, thought through to the end of the draft."""
        if not self._ask.isActive():
            self._advice = advice
            if self._before is None:
                self.shown.thought(advice)
                self._keep_shown.start()
            self._put_advice()

    def _reads_reasons(self) -> bool:
        return self.live.reading is not None if self._live_on else self.panel.is_open

    def _over_cards(self) -> bool:
        return (self.live.board if self._live_on else self.panel).underMouse()

    def _put_advice(self) -> None:
        self._note_plan()
        self._show_reasons()
        if self._live_on:
            self.live.show_advice(self._advice)
            return
        target = self.target
        self.panel.why_entered = "" if target is None or target.place is None else (
            self._advice.entered.get(self.draft.actions[target.place].hero, ""))
        self.panel.show_advice(self._advice)
        self._make_room(self.panel.is_open)

    def enter_suggested(self, hero: str) -> None:
        """Only what is suggested for the draft as it is at this moment."""
        advice = self.advice
        if self.thinking.too_soon(next((n for n, s in enumerate(advice.suggestions)
                                        if s.hero == hero), -1), hero):
            return  # the list has just changed under the finger
        if not advice.ahead and hero in [s.hero for s in advice.suggestions]:
            self.panel.close_text()
            self.enter(hero)
        self.search.setFocus()

    def _take_suggested(self, hero: str) -> None:
        """By the button, which gives its place to the list: a second click would land there."""
        self.enter_suggested(hero)
        self._arm(None)

    def _follow(self, where: Go) -> None:
        """A link in the advice. Only one of them is dealt with on this page."""
        if where is Go.TOP_PLAYERS:
            self._choose_group(TOP)
            self._fill_groups()
        else:
            self.go.emit(where)

    def take_number(self, number: int) -> None:
        """Enter the suggestion with this number. One that is not on the screen is shown first."""
        advice = self.advice
        if self._live_on:
            self.live.take_number(number)
            return
        if advice.ahead or number >= len(advice.suggestions):
            return
        if self.panel.shows(number):
            self.enter_suggested(advice.suggestions[number].hero)
        else:
            self.panel.choose(number)

    def _explain(self, number: int) -> None:
        if self.advice and self._live_on:
            self.live.explain_number(number + 1)
        elif self.advice:
            self.panel.choose(number)

    @property
    def group(self) -> str | None:
        """Whose statistics the advice uses: the league's, or those of the top players where
        the league publishes no counted matches, unless the player chose otherwise."""
        if self._group is None:
            return self._counted
        return TOP if self._group == TOP else self._rank.bracket

    def _counts_matches(self, group: str | None) -> bool:
        if self._stats is None or group is None:
            return False
        scope = Scope(group)
        origin = self._stats.origin(scope)
        return (origin is not None and origin.battles is not None
                and self._stats.freshness(scope).usable)

    def _figures_of(self) -> str | None:
        """Whose habits order the opponent's heroes: the player's league knows them better
        than the top players do, also where it counts no matches."""
        league = self._rank.bracket
        target = self.target
        if (self._group is None and league is not None and self._stats is not None
                and target is not None and target.side is Side.THEIRS
                and self._stats.freshness(Scope(league)).usable
                and self._stats.ranking(Measure.PICK, Scope(league))):
            return league
        return self.group

    def _fill_groups(self) -> None:
        league = self._rank.bracket
        stays = self._counts_matches(league) or league and not self._counts_matches(TOP)
        self._counted = league if stays else TOP if self._stats is not None else None
        entries = [(f"My league: {group_name(league)}" if league else "My league (not chosen)",
                    None)]
        if self._stats is not None and TOP in self._stats.groups():
            entries.append((group_name(TOP), TOP))
        self.panel.fill_groups(entries, TOP if self.group == TOP else None)

    def _choose_group(self, group: str | None) -> None:
        self._group = group or LEAGUE_ONLY
        if self._settings is not None and self._profile_id is not None:
            key = STATISTICS_OF.format(self._profile_id)
            save_quietly(lambda: self._settings.set(key, self._group))
        self._ask.start()

    def _keep_folded(self, folded: bool) -> None:
        if self._settings is not None:
            save_quietly(lambda: self._settings.set(FOLDED, "1" if folded else "0"))

    # "Why not this hero?"

    def _marked(self) -> str | None:
        """The hero marked in the list, if it is one the player could be asking about."""
        target, index = self.target, self.grid.currentIndex()
        if (target is None or target.place is not None or target.side is not Side.MINE
                or not index.isValid()):
            return None
        hero = self.model.items[index.row()].hero.id
        return hero if hero in self._heroes else None

    def _marked_changed(self) -> None:
        self.why_button.setVisible(self._marked() is not None)
        self._pause.start()

    def explain_marked(self) -> None:
        hero = self._marked()
        if hero is None:
            return
        if self._live_on:
            self.live.explain(*self._coach.about(self._situation(), hero))
            self.search.setFocus()
            return
        suggested = hero in [suggestion.hero for suggestion in self.advice.suggestions]
        self.panel.ask_about(
            hero, None if suggested else self._coach.about(self._situation(), hero))
        self.search.setFocus()

    def _ask_at(self, point: QPoint) -> None:
        index = self.grid.indexAt(point)
        if not index.isValid():
            index = self.grid.currentIndex()  # the menu key
        if index.isValid():
            self.grid.setCurrentIndex(index)
            self.explain_marked()

    # Filters. A forgotten one must never hide a hero in a live draft: a typed name searches
    # everybody, a new draft starts without any, and one that is set can always be seen.

    def _filters(self) -> tuple[object, object]:
        return self.element_filter.currentData(), self.class_filter.currentData()

    @property
    def filtered(self) -> bool:
        return self._filters() != (ANY, ANY)

    def _filtered(self) -> None:
        self.search.clear()
        self._show_choices()
        if self._live_on:
            self.live.narrowed()

    def _reset_filters(self) -> None:
        for box in (self.element_filter, self.class_filter):
            box.setCurrentIndex(0)

    def clear_filters(self) -> None:
        self._reset_filters()
        self._show_choices()
        if self._live_on:
            self.live.narrowed()
        self.search.setFocus()

    # Steps

    @property
    def target(self) -> Target | None:
        return self._chosen or next_target(self.draft)

    def _change(self, draft: Draft) -> None:
        if self._before is not None and not draft.actions:
            # Nothing of the earlier draft is left on the screen, so it is left alone. What
            # comes next is a new draft and must not take its place.
            self.leave_unchanged()
            return
        if self._whole and self._before is None and not self.practice.on and not any(
                action.kind is Kind.PICK for action in draft.actions):
            if not self._end_whole():
                return  # nothing is lost: it is still on the screen
        self.draft = draft
        self._chosen = None
        self.search.clear()
        self._keep()
        self.refresh()

    def _only_taken_back(self) -> bool:
        """The draft was finished, and since then steps were taken back and none was entered."""
        if self._whole is None or self._before is not None or self.draft.finished:
            return False
        was, now = json.loads(self._whole[0])["actions"], self.draft.to_dict()["actions"]
        return [list(step) for step in now] == [list(step) for step in was[:len(now)]]

    def _end_whole(self) -> bool:
        """A finished draft that was taken back to before its picks is a match that was played,
        and not a mistake: it stays in My drafts, and what is on the screen is a new one. Until
        0.12.2 it was deleted with the last step (a draft the owner tried on 2026-12-26)."""
        def store() -> None:
            self._drafts.keep(self._profile_id, *self._whole)
            self._drafts.end(self._profile_id)

        if not save(self, store):
            return False
        self._whole, self._feedback, self.went, self.told = None, (), (), Told()
        self.token = new_token()
        self._forget_corrections()
        self._show_result(None, "")
        self.kept.emit("The finished draft stays in My drafts")
        return True

    def _attempt(self, change) -> bool:
        """Make a change, or say why it is not possible and leave everything as it is."""
        try:
            draft = change()
        except (IllegalAction, DraftError) as error:
            self.message.say(str(error), "error")
            return False
        self._uncorrected = []  # something else was done, so there is nothing to redo
        self._change(draft)
        return True

    def enter(self, hero_id: str) -> bool:
        target = self.target
        if target is None or self.practice.waiting:  # the other side takes its own
            return False
        if target.place is not None:
            return self._correct(lambda: self.draft.correct(target.place, hero_id))
        before = self.told
        self._note_way(target, hero_id)
        if self._attempt(lambda: self.draft.add(Action(target.kind, target.side, hero_id))):
            return True
        self.told = before
        return False

    def enter_unlisted(self) -> None:
        """A hero the data does not have, by the name typed."""
        used = [action.hero for action in self.draft.actions]
        hero_id = unlisted_id(self.search.text(), used)
        if hero_id is not None and self._not_listed:
            self.enter(hero_id)
            self.search.setFocus()

    def _correct(self, change) -> bool:
        before = self.draft
        if not self._attempt(change):
            return False
        if not self._same(before, self.draft):  # the same hero again changes nothing
            self._corrections.append((before, self.draft))
        return True

    def _forget_corrections(self) -> None:
        self._corrections, self._uncorrected = [], []

    def _back_to_search(self) -> None:
        """Typing goes on there, unless a button is being used with the keyboard."""
        used = QApplication.focusWidget()
        if not (isinstance(used, Button) and self.isAncestorOf(used)):
            self.search.setFocus()

    def _enter_index(self, index: QModelIndex) -> None:
        # One click can arrive as both "clicked" and "activated".
        if index.isValid() and not self._entering:
            self._entering = True
            try:
                self.enter(self.model.items[index.row()].hero.id)
            finally:
                self._entering = False
            self.search.setFocus()

    def _enter_clicked(self, index: QModelIndex) -> None:
        before = len(self.draft.actions), self.draft.actions
        self._enter_index(index)
        if (len(self.draft.actions), self.draft.actions) != before:
            self._arm(self._pressed_at)

    def _arm(self, where: QPoint | None) -> None:
        self._entered_at = where
        self._since_entry.start()

    def _second_click(self, event) -> bool:
        """The rest of a double click. Its first click has entered a hero, and another one
        lies under the mouse by now."""
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
            self._pressed_at = event.globalPosition().toPoint()
            reach = 2 * QApplication.startDragDistance()
            self._swallow = (
                self._since_entry.isValid()
                and not self._since_entry.hasExpired(QApplication.doubleClickInterval())
                and (self._entered_at is None
                     or (self._pressed_at - self._entered_at).manhattanLength() <= reach))
        return self._swallow

    @staticmethod
    def _same(one: Draft, other: Draft) -> bool:
        return one.actions == other.actions and one.first is other.first

    def undo(self) -> None:
        """The last thing done: a correction, or else the newest step."""
        if self.practice.on:
            self.practice.undo()
            self._back_to_search()
            return
        if self.rule_answered:
            self.answer_rule(None)
            return
        if self.first_pick_answered:
            self._first_known = False
            self.follow_rules()
            return
        if self._corrections and self._same(self._corrections[-1][1], self.draft):
            self._uncorrected.append(self._corrections.pop())
            self._change(replace(self._uncorrected[-1][0], league=self.draft.league))
        else:
            self._change(self.draft.undo())
        self._back_to_search()

    def redo(self) -> None:
        if self.practice.on:
            return
        if self._can_correct_again():
            self._corrections.append(self._uncorrected.pop())
            self._change(replace(self._corrections[-1][1], league=self.draft.league))
        else:
            self._change(self.draft.redo())
        self._back_to_search()

    def _can_correct_again(self) -> bool:
        return bool(self._uncorrected) and self._same(self._uncorrected[-1][0], self.draft)

    def remove_step(self) -> None:
        if self._chosen is None or self._chosen.place is None:
            return
        place = self._chosen.place
        sides = {a.hero: a.side for a in self.draft.actions if a.kind is Kind.PICK}
        had_bans = any(a.kind is Kind.FINAL_BAN for a in self.draft.actions)
        if self._correct(lambda: self.draft.remove(place)):
            said = []
            if any(sides[a.hero] is not a.side
                   for a in self.draft.actions if a.kind is Kind.PICK):
                said.append("The later picks moved up by one. Check the teams.")
            if had_bans and not any(a.kind is Kind.FINAL_BAN for a in self.draft.actions):
                said.append("Enter the bans again.")
            if said:
                self.kept.emit(" ".join(said))
        self._back_to_search()

    def set_first(self, side: Side) -> None:
        self._first_known = True
        if side is not self.draft.first:
            moves = any(action.kind is not Kind.PRE_BAN for action in self.draft.actions)
            for made in (self._corrections, self._uncorrected):
                made[:] = [(old.swap_first(), new.swap_first()) for old, new in made]
            self._change(self.draft.swap_first())
            if moves:
                self.kept.emit("The teams have changed places: the picks were entered in turn.")
        self._back_to_search()

    def _set_league(self) -> None:
        league = self.league.currentData()
        if not self._attempt(lambda: replace(self.draft, league=league)):
            return
        # An earlier draft being corrected keeps the league it was played in.
        if self._settings is None or self._profile_id is None or self._before is not None:
            return
        rank = replace(self._rank, chosen=league)
        if save(self, lambda: save_rank(self._settings, self._profile_id, rank)):
            self.advice_changed()
            self.league_chosen.emit()

    def choose_slot(self, kind: Kind, side: Side, number: int) -> None:
        """Enter the next hero here instead, or correct the one that is here."""
        if self.practice.on:
            return  # in practice only Undo changes what was entered
        places = [n for n, a in enumerate(self.draft.actions) if a.kind is kind and a.side is side]
        self._chosen = Target(kind, side, places[number] if number < len(places) else None)
        self.search.clear()
        self.refresh()
        self.search.setFocus()

    def skip_pre_bans(self) -> None:
        side = self.draft.first
        self.choose_slot(Kind.PICK, side, len(self.draft.picks(side)))

    def follow_rules(self) -> None:
        self._chosen = None
        self.search.clear()
        self.refresh()
        self.search.setFocus()

    # Keeping it

    def _result(self) -> str | None:
        return next((value for value, button in self.results.items() if button.isChecked()), None)

    def _show_result(self, result: str | None, note: str) -> None:
        for value, button in self.results.items():
            button.setChecked(value == result)
        self.note.setText(note)

    def _set_result(self, result: str | None) -> None:
        if self.practice.on:
            return
        self._show_result(result, self.note.text())
        self.went = fitting(self.went, result)  # after a win nothing went wrong, and so on
        self._keep()
        self.live.refresh()

    def _keep(self) -> None:
        """Every step is stored, so a crash or a restart loses nothing."""
        if self._profile_id is None or self.practice.on:
            return
        if self.draft.actions:
            # What it was before stays with it until it is ended again, also after a restart.
            before = {"before": self._before} if self._before is not None else {}
            record = json.dumps(self._record(self.draft) | before)
            kept = record, self._result(), self.note.text().strip(), to_text(self._feedback)
            saved = save_quietly(lambda: self._drafts.keep(self._profile_id, *kept))
            if self.draft.finished:
                self._whole = kept
        else:
            self._show_result(None, "")
            self.went = ()
            saved = save_quietly(lambda: self._drafts.discard(self._profile_id))
        if saved is self._unsaved:  # it failed just now, or works again
            self._unsaved = not saved
            self._show_problems()

    def end_draft(self) -> None:
        if self.practice.on:
            self.practice.stop()
            return
        if self._only_taken_back():
            if self._end_whole():
                self._begin_anew()
            return
        if not self.draft.finished and self.draft.actions:
            answer = QMessageBox.question(
                self, "End draft",
                "This draft is not finished. End it and start a new one?\n\n"
                "It stays in My drafts, where you can open it again.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if self.draft.actions:
            record, result, note, feedback = (
                json.dumps(self._record(self.draft)), self._result(), self.note.text().strip(),
                to_text(self._feedback))

            def store() -> None:
                self._drafts.keep(self._profile_id, record, result, note, feedback)
                self._drafts.end(self._profile_id)

            if not save(self, store):
                return  # nothing is lost: it is still on the screen
            self.kept.emit("Draft kept in My drafts")
        self._show_result(None, "")
        self._begin_anew()

    def _begin_anew(self) -> None:
        self._forget_corrections()
        self._before, self._feedback, self.went, self.told = None, (), (), Told()
        self._whole = None
        self.token = new_token()
        self._first_known = False
        self._reset_filters()
        self._change(self._new_draft())
        self.show_live(self.live_first)
        self.search.setFocus()

    def leave_unchanged(self) -> None:
        """Put an ended draft that was opened again back exactly as it was."""
        before = self._before
        if before is None:
            return

        def store() -> None:
            self._drafts.keep(self._profile_id, json.dumps(before["record"]),
                              before.get("result"), before.get("note") or "",
                              before.get("feedback") or "")
            self._drafts.end(self._profile_id)

        if save(self, store):
            self.kept.emit("The earlier draft is back in My drafts, as it was")
            self._show_result(None, "")
            self._begin_anew()

    def ready_to_leave(self) -> bool:
        """Before this draft is replaced on the screen: whether nothing would be lost."""
        if self._unsaved:
            self._keep()
        return not self._unsaved or QMessageBox.question(
            self, "Draft not saved",
            "The draft on the screen could not be saved. Go on and lose it?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def open_history(self, chosen: int | None = None) -> bool:
        """True if an earlier draft was taken back to correct it. `chosen`: its number."""
        dialog = self.history_dialog()
        if chosen is not None:
            dialog.choose(chosen)
        dialog.exec()
        if dialog.reopened:
            self.show_reopened()
        return dialog.reopened

    def history_dialog(self) -> DraftHistory:
        return DraftHistory(self._drafts, self._profile_id, self._known_rules, self._name, self,
                            self._heroes.get, self._pictures,
                            free=lambda: not self.draft.actions, report=self.report,
                            deleted=self.tidy_shown,
                            ask=self.ask_about if self.asks_later() else None)

    def ask_about(self, stored: StoredDraft, parent: QWidget) -> None:
        """All questions about an ended draft that have no answer yet."""
        try:
            draft = Draft.read(stored.record, self._known_rules)
        except ValueError:
            return
        told = [told_in(stored.record).of(draft)]

        def keep(question: str, reply: Reply) -> None:
            told[0] = told[0].with_reply(question, reply)
            save(parent, lambda: self._drafts.rewrite(
                self._profile_id, stored.id, with_told(stored.record, told[0])))

        asks = [ask for key, ask in every(draft, told[0], stored.result, self._name).items()
                if key not in told[0].replies or told[0].replies[key].skipped]
        if not asks:
            QMessageBox.information(parent, "Questions", "You have answered everything about "
                                    "this draft. Thank you!")
            return
        faces = Faces(self._pictures, self._heroes.get, self._name,
                      lambda: {hero.name: hero.id for hero in self._heroes.values()})
        dialog = AskDialog(faces, f"The draft of {stored.started}. Your answers stay on this PC "
                           "until you hand them on.", asks, keep, parent)
        dialog.exec()
        dialog.deleteLater()

    def tidy_shown(self) -> None:
        """What was suggested in a draft goes with it."""
        try:
            tokens = set(filter(None, map(token_in, self._drafts.records())))
        except sqlite3.Error:
            log.warning("Could not tell which drafts are still there", exc_info=True)
            return
        self.shown.sweep(tokens | ({self.token} if self.token else set()))

    def show_reopened(self) -> None:
        """An ended draft that was taken back from the history to correct it."""
        self.show_profile(self._profile_id)
        self.show_live(False)  # to correct any step, all of them are needed
        if self.draft.actions:
            self._before = {"record": self._record(self.draft), "result": self._result(),
                            "note": self.note.text(), "feedback": to_text(self._feedback)}
            self._keep()
            self.refresh()
        self.search.setFocus()

    # Showing it

    def _name(self, hero_id: str) -> str:
        hero = self._heroes.get(hero_id)
        if hero is not None:
            return hero.name
        return self._former.get(hero_id) or name_without_data(hero_id)

    def refresh(self) -> None:
        draft, target = self.draft, self.target
        turn = draft.turn()
        for side, button in self.first.items():
            button.setChecked(side is draft.first)
        self.league.blockSignals(True)
        self.league.setCurrentIndex(max(self.league.findData(draft.league), 0))
        self.league.blockSignals(False)
        self.undo_button.setEnabled(bool(draft.actions) or bool(
            self._corrections and self._same(self._corrections[-1][1], draft)))
        self.step.setText(self._step_text())
        now = turn.side if turn else None
        for side, light in self._light.items():
            light.to(side is now)
        self.step.set_ink({Side.MINE: "accent_hover", Side.THEIRS: "opponent"}.get(now, "text"))

        self._fit_pre_bans()
        for (kind, side, number), slot in self.slots.items():
            self._show_slot(slot, kind, side, number, target)

        correcting = self._chosen is not None and self._chosen.place is not None
        self.remove_button.setVisible(correcting)
        self.cancel_button.setVisible(self._chosen is not None)
        self.leave_button.setVisible(self._before is not None and self._chosen is None)
        self.skip_button.setVisible(
            self._chosen is None and turn is not None and turn.kind is Kind.PRE_BAN)
        self.where.setText(self._where_text(target))
        self.where.setToolTip(self.where.text())
        self.search.setVisible(target is not None)
        self._filter_row.setVisible(target is not None)  # else it would keep a gap
        for box in (self.element_filter, self.class_filter):  # of five heroes nobody needs one
            box.setVisible(target is not None and target.kind is not Kind.FINAL_BAN)
        self._fit_spotlight()
        if target is None:
            self.grid.hide()  # never beside the line-ups, which would push the window taller
        self._make_room(self.panel.is_open)
        if target is None:
            self.lineup.show_teams(*(
                [(self._heroes.get(hero), self._name(hero)) for hero in draft.lineup(side)]
                for side in Side))
        self._show_track()
        self.stages.show_stage(
            3 if turn is None else (Kind.PRE_BAN, Kind.PICK, Kind.FINAL_BAN).index(turn.kind))
        self.result_row.setVisible(draft.finished)
        if self._shape is not None:
            self._fit_to_text()
        self._ask.start()
        self.thinking.stop()
        self._show_choices()
        self.live.refresh()
        self.practice.follow()

    def _step_text(self) -> str:
        turn = self.draft.turn()
        if turn is None:
            return "Draft finished"
        if turn.side is None:
            return {Kind.PRE_BAN: "Pre-bans", Kind.FINAL_BAN: "Bans"}[turn.kind]
        many = f"{turn.left} {STEP[turn.kind]}s" if turn.left > 1 else f"1 {STEP[turn.kind]}"
        return f"{WHOSE[turn.side]} turn: {many}"

    def _where_text(self, target: Target | None) -> str:
        if target is None:
            return "Final line-ups"
        what = f"{WHOSE[target.side]} {STEP[target.kind]}"
        if target.place is not None:
            return f"Change {what.lower()}: {self._name(self.draft.actions[target.place].hero)}"
        if target.kind is Kind.PICK:
            what += f" {len(self.draft.picks(target.side)) + 1}"
        return what

    def _fit_pre_bans(self) -> None:
        """As many places as the rules give, or more if more were entered."""
        allowed = self.draft.rules.pre_bans(self.draft.league).value or 0
        for side, row in self._pre_ban_rows.items():
            wanted = max(allowed, len(self.draft.chosen(Kind.PRE_BAN, side)), 1)
            present = [key for key in self.slots if key[0] is Kind.PRE_BAN and key[1] is side]
            for number in range(len(present), wanted):
                row.addWidget(self._add_slot(Kind.PRE_BAN, side, number))
            for key in present[wanted:]:
                slot = self.slots.pop(key)
                row.removeWidget(slot)
                slot.hide()
                slot.deleteLater()

    def _show_track(self) -> None:
        """One mark per pick, in the order of the rules."""
        left = {side: len(self.draft.picks(side)) for side in Side}
        sides, done = [], []
        for who in self.draft.rules.order:
            side = self.draft.first if who == FIRST else self.draft.first.other
            sides.append(side)
            done.append(left[side] > 0)
            left[side] -= 1
        turn = self.draft.turn()
        now = done.index(False) if turn and turn.kind is Kind.PICK and False in done else None
        self.track.show_order(sides, done, now)

    def _show_reasons(self) -> None:
        """Why each hero was taken or banned, as far as the last advice says."""
        entered = self._advice.entered if self._advice else {}
        for (kind, side, number), slot in self.slots.items():
            heroes = self.draft.chosen(kind, side)
            slot.show_reason(entered.get(heroes[number], "") if number < len(heroes) else "")

    def _show_slot(self, slot: HeroCard, kind: Kind, side: Side, number: int,
                   target: Target | None) -> None:
        heroes = self.draft.chosen(kind, side)
        hero_id = heroes[number] if number < len(heroes) else None
        what = f"{WHOSE[side]} {STEP[kind]}"
        if kind is not Kind.FINAL_BAN:
            what += f" {number + 1}"
        pick = kind is Kind.PICK
        slot.show_step(
            what, self._heroes.get(hero_id), "" if hero_id is None else self._name(hero_id),
            banned=pick and hero_id in self.draft.chosen(Kind.FINAL_BAN, side.other),
            protected=pick and number + 1 in (self.draft.rules["protected_picks"].value or []))
        here = False
        if target is not None and target.kind is kind and target.side is side:
            if target.place is None:
                here = number == len(heroes)
            else:
                here = hero_id == self.draft.actions[target.place].hero
        slot.setChecked(here)

    def _show_problems(self) -> None:
        """Steps that break a rule stay marked until they are corrected. All are listed.

        A step entered late is no violation, so it is not in the list.
        """
        newest_first = sorted(
            ((place, problem) for place, problem in self.draft.problems()
             if problem.severity is not Severity.NOTE), key=lambda entry: -entry[0])
        found = [f"{self._name(self.draft.actions[place].hero)}: {problem.message}"
                 for place, problem in newest_first]
        if len(found) > 1:
            found.insert(0, f"{len(found)} violations, newest first:")
        if self._unsaved:
            found.insert(0, "This draft cannot be saved at the moment. It is complete on the "
                            "screen, and the app tries again at every step. Keep the app open.")
        if found:
            self.message.say("\n".join(found), "error" if self._unsaved else "warning")
        else:
            self.message.hide()

    def _show_choices(self) -> None:
        found = choices(self.draft, self.target, self._index, self.search.text(),
                        self.practice.roster(),
                        self._include_built, self._nicknames)
        typed = self.search.text().strip()
        element, hero_class = self._filters()
        filtered = ((element, hero_class) != (ANY, ANY) and self.target is not None
                    and self.target.kind is not Kind.FINAL_BAN)
        self.show_all_button.setVisible(filtered)
        if filtered and not typed:
            found = [choice for choice in found if element in (ANY, choice.hero.element)
                     and hero_class in (ANY, choice.hero.hero_class)]
        if not typed:
            found = self._met_first(self._ready_ones(found))
        self.model.show(found)
        if typed:
            self.panel.close_text()  # the list is needed now
        choosing, some = self.target is not None, bool(self.model.items)
        self.grid.set_large(
            choosing and self.target.kind is Kind.FINAL_BAN and self.target.place is None)
        refused = (left_out(self.draft, self.target, self._index, typed, self._nicknames)
                   if typed or not some else [])
        self.refused.setText(self._why(refused, 2) if some else "")
        self.refused.setVisible(bool(self.refused.text()))
        if refused and not typed:
            self.empty.say("No hero can be entered here now", common_reason(refused))
        elif refused:
            who = refused[0].hero.name if len(refused) == 1 else "These heroes"
            self.empty.say(
                f"{who} cannot be {DONE[self.target.kind]}",
                refused[0].remark if len(refused) == 1 else self._why(refused, 3))
        elif typed:
            self.empty.say(f"No hero fits “{typed}”", "Check the spelling, or press Esc to clear it.")
        elif filtered:
            self.empty.say("No hero fits these filters", "Type a name, or show all heroes again.")
        elif not self._heroes:
            self.empty.say("No hero data yet",
                           "Leave, then press Collect hero data or Import a data pack.")
        else:
            self.empty.say("No heroes to choose from", "Every hero has been entered.")
        self.grid.setVisible(choosing and some)
        self.empty.setVisible(choosing and not some)
        listed = [choice.fit for choice in (*self.model.items, *refused)]
        self._not_listed = (choosing and len(typed) > 1 and 0 not in listed
                            and self.target.kind is not Kind.FINAL_BAN
                            and bool(unlisted_id(typed)))
        self.typed_button.setVisible(self._not_listed and bool(listed))
        unknown = self._not_listed and not listed
        if unknown:
            shown = typed if len(typed) <= 24 else f"{typed[:23]}…"
            self.unlisted_button.setText(f"Enter “{shown}” without hero data")
        self.unlisted_button.setVisible(unknown)
        named = unknown and self._settings is not None
        if named:
            self.nickname_button.setText(f"“{shown}” is a nickname…")
        self.nickname_button.setVisible(named)
        self._show_problems()
        # Nothing is preselected before a name is typed, so that pressing Enter once
        # too often cannot enter a hero, nor when the name means a hero who is refused, nor
        # when one or two letters are only found in the middle of a name.
        if (typed and self.model.items and not means_refused(self.model.items, refused)
                and (len("".join(typed.split())) > 2 or self.model.items[0].fit < MIDDLE)):
            self.grid.setCurrentIndex(self.model.index(0))
        self.grid.scrollToTop()
        self._marked_changed()
        if self._live_on:
            self.live.list_changed()

    @property
    def only_ready(self) -> bool:
        """Live mode lists the player's ready heroes alone. A typed name finds all of them."""
        target = self.target
        return (self._live_on and target is not None and target.kind is Kind.PICK
                and target.side is Side.MINE)

    def _ready_ones(self, found: list[Choice]) -> list[Choice]:
        return [c for c in found if not c.remark] or found if self.only_ready else found

    def _met_first(self, found: list[Choice]) -> list[Choice]:
        """For the opponent's picks and pre-bans, the heroes met most often lead the list.

        It says how often they are met, never how strong they are. The figures are those of
        the group the advice uses; without usable ones the order stays as it is.
        """
        target, group = self.target, self._figures_of()
        if (self._stats is None or group is None or target is None or target.place is not None
                or target.kind is Kind.FINAL_BAN or target.side is not Side.THEIRS
                and not (self._live_on and target.kind is Kind.PRE_BAN)):
            return found
        scope = Scope(group)
        if not self._stats.freshness(scope).usable:
            return found
        ranking, note = None, "Often pre-banned"
        if target.kind is Kind.PRE_BAN:
            ranking = self._stats.ranking(Measure.PREBAN, scope)
        if not ranking:  # most leagues publish no pre-bans; how often one is picked remains
            ranking, note = self._stats.ranking(Measure.PICK, scope), "Often picked"
        places = {share.hero: place for place, share in enumerate((ranking or ())[:MET_FIRST])}
        self.model.counted_by = (
            f"{group_name(group)}, until {self._stats.origin(scope).until}")
        often = sorted((c for c in found if c.hero.id in places), key=lambda c: places[c.hero.id])
        return ([replace(c, note=note) for c in often]
                + [c for c in found if c.hero.id not in places])

    @staticmethod
    def _why(refused: list[Choice], most: int) -> str:
        lines = [f"{choice.hero.name}: {choice.remark}" for choice in refused[:most]]
        if len(refused) > most:
            lines.append(f"And {len(refused) - most} more. Type more of the name.")
        return "\n".join(lines)

    def _show_spotlight(self) -> None:
        """The marked hero, or else the one entered last."""
        if self._live_on:
            return
        index = self.grid.currentIndex()
        if index.isValid():
            choice = self.model.items[index.row()]
            self.spotlight.show_hero(choice.hero, choice.remark)
            target = self.target
            if (target is not None and target.place is None and target.side is Side.MINE
                    and choice.hero.id in self._heroes):
                self.panel.show_about(self._coach.about(self._situation(), choice.hero.id))
        else:
            self.panel.show_about(None)
            last = self.draft.actions[-1].hero if self.draft.actions else None
            self.spotlight.show_hero(self._heroes.get(last))

    def eventFilter(self, watched, event):
        """Everything can be done from the search field without the mouse."""
        if event.type() in MOUSE and (
                watched is self.grid.viewport() or watched in self.live.tappable):
            return self._second_click(event)
        if (watched in (self.grid, self.league, self.element_filter, self.class_filter)
                and event.type() == QEvent.Type.KeyPress and self._type_on(event)):
            return True
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.matches(QKeySequence.StandardKey.Undo):
                self.undo()
            elif event.matches(QKeySequence.StandardKey.Redo):
                self.redo()
            elif (event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter)
                  and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                self.enter_unlisted()
            elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._live_on and self.live.reading is not None:
                    self.live.take_explained()
                elif not self.panel.is_open:
                    self._enter_index(self.grid.currentIndex())
                elif hero := self.panel.explained():  # never one of the hidden list
                    self.enter_suggested(hero)
            elif event.key() in ARROWS and not event.modifiers() & (
                    Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier):
                if self._live_on and self.live.steer():
                    pass
                elif self.panel.is_open:
                    self.panel.step(1 if event.key() in (
                        Qt.Key.Key_Down, Qt.Key.Key_Right) else -1)
                else:
                    self.grid.event(event)
            elif event.key() == Qt.Key.Key_Escape:
                if self._live_on and self.live.reading is not None:
                    self.live.close_reasons()
                elif self.panel.is_open:
                    self.panel.close_text()
                elif self.search.text():
                    self.search.clear()
                else:
                    self.follow_rules()
            else:
                return super().eventFilter(watched, event)
            return True
        return super().eventFilter(watched, event)

    def _type_on(self, event) -> bool:
        """A name typed while a button, the list or the league has the focus."""
        if not _is_typing(event) or not self.search.isVisible():
            return False
        self.search.setFocus()
        QApplication.sendEvent(self.search, event)
        return True

    def keyPressEvent(self, event):
        if not self._type_on(event):  # letters that the control with the focus did not want
            super().keyPressEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.draft.actions:  # closing may save, for example a note, but never delete
            self._keep()

    def showEvent(self, event):
        super().showEvent(event)
        self.advice_changed()  # the player may have been on the other pages
        self.search.setFocus()
        if self._live_on:
            self.live.take_keys()
