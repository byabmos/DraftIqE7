"""The startup guide: your heroes, check them, style and league, a practice draft, done.

It takes the whole window, is offered at the first start and for a new profile, can be left
at any time and comes back from Settings. Everything is stored as it is chosen. For the way
through the optimizer's file the Import page does the work, under a strip that leads back;
the practice draft is the real Draft page. The tester version has a tour over the whole
window instead (ui/tour.py), which borrows some pages from here; there the guide itself opens
for a new profile only, and also says that this is a test version, how to report and what to
watch for.
"""

import logging
import sqlite3

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import edition
from draftiqe7.account.groups import in_use
from draftiqe7.account.reading import READERS
from draftiqe7.branding import ICON, PRODUCT
from draftiqe7.catalog import HeroIndex
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.rules import current_rules
from draftiqe7.models.hero import Hero
from draftiqe7.models.rta_stats import LEAGUES
from draftiqe7.roster import Readiness, eligible_hero_ids
from draftiqe7.stats.rank import RankChoice, load_rank, save_rank
from draftiqe7.ui.controls import Button, FadeLabel
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.playstyle_page import StyleCards
from draftiqe7.ui.roster_page import READINESS_LABELS
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import COLOURS, GAP, LARGE_TEXT, is_large
from draftiqe7.updates.heroes import FIRST_SIZE

log = logging.getLogger("draftiqe7")

SETTING = "first_steps"  # "open" or "left"; absent on an installation that never saw it
OPEN, LEFT = "open", "left"
STEP = "first_start_step"  # where it was left, so that it goes on there
MENTIONED = "startup_guide_mentioned"  # the one line for who used the app before it came

HEROES, CHECK, STYLE, PRACTICE, DONE = "heroes", "check", "style", "practice", "done"
STEPS = {HEROES: "Your heroes", CHECK: "Check them", STYLE: "Style and league",
         PRACTICE: "Practice draft", DONE: "Done"}
_FORMER = {"league": STYLE}  # what 0.11 stored for its third step
_NEXT = {HEROES: "Next: check who is ready", CHECK: "Next: style and league",
         STYLE: "Next: a practice draft", PRACTICE: "Skip the practice",
         DONE: "Done: start a draft"}
# The tester version's own words: what it is, how to say something, what to look out for.
TESTER_PARTS = (
    ("This is a test version", (
        "The suggestions are not good enough yet. Don't trust one? Go your own way, and tell us "
        "why. That is what helps most.",
        "It is for our household. Please do not pass it on, nor its data.")),
    ("A report, a question or a wish", (
        "Press the warning sign at the top right, Report or ask. A few words are enough.",
        "You read everything first, then save it as one file. The app sends nothing.",
        "Send this file to whoever gave you DRAFTIQ.",
        "The Library, under Meta, has a few questions for you: you know the game.")),
    ("What to watch for", (
        "Was the app fast enough to tap while the game clock ran?",
        "Was a suggestion strange? Was the list ever empty?",
        "Was any word hard to understand?",
        "Is a hero marked Ready that has no gear, or the other way round?",
        "Did a number or a skill text look old or wrong?")),
)
_WIDEST = 1000  # of the column in the middle
_SIDE_BY_SIDE = 900  # from this width on the two ways stand beside each other
_TILE, _FACE = QSize(122, 132), 68  # room for a name on two lines


def is_fresh(profiles: ProfileRepository, drafts: DraftRepository) -> bool:
    """Nobody has entered a hero or a draft yet."""
    return not any(profiles.roster(profile.id) or drafts.history(profile.id)
                   or drafts.running(profile.id) for profile in profiles.list())


def is_open(settings: AppSettings, profiles: ProfileRepository,
            drafts: DraftRepository) -> bool:
    """Whether to show it at a start: on a fresh installation, and while it was not left."""
    stated = settings.get(SETTING)
    if stated is None:
        return is_fresh(profiles, drafts)
    # "open" without a step is what 0.10 wrote for its strip: no reason to cover the app.
    return stated == OPEN and (settings.get(STEP) is not None or is_fresh(profiles, drafts))


def step_of(stored: str | None) -> str:
    """The step a stored name stands for."""
    stored = _FORMER.get(stored, stored)
    return stored if stored in STEPS else HEROES


class _StepBar(QWidget):
    """The steps as hexagons, with a tick on those gone by."""

    def __init__(self) -> None:
        super().__init__()
        self.at = 0
        self.setFixedHeight(92)

    def show_step(self, at: int) -> None:
        self.at = at
        name = list(STEPS.values())[at]
        self.setAccessibleName(f"Step {at + 1} of {len(STEPS)}: {name}")
        self.update()

    def minimumSizeHint(self) -> QSize:
        return QSize(300, 92)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        wide = min(self.width() / len(STEPS), 170)
        left = (self.width() - wide * len(STEPS)) / 2
        for number, name in enumerate(STEPS.values()):
            x = left + wide * (number + 0.5)
            reached = number <= self.at
            gold = QColor(COLOURS["accent" if reached else "border_strong"])
            if number:
                painter.setPen(QPen(gold, 2))
                painter.drawLine(QPointF(x - wide + 22, 22), QPointF(x - 22, 22))
            hexagon = QPolygonF([QPointF(x + dx, 22 + dy) for dx, dy in (
                (0, -21), (19, -10.5), (19, 10.5), (0, 21), (-19, 10.5), (-19, -10.5))])
            painter.setPen(QPen(gold, 2))
            painter.setBrush(gold if number == self.at else QColor(COLOURS["surface"]))
            painter.drawPolygon(hexagon)
            painter.setPen(QColor(COLOURS["on_accent" if number == self.at else
                                          "accent" if reached else "muted"]))
            painter.drawText(QRectF(x - 20, 2, 40, 40), Qt.AlignmentFlag.AlignCenter,
                             "✓" if number < self.at else str(number + 1))
            painter.setPen(QColor(COLOURS["text" if number == self.at else "muted"]))
            painter.drawText(QRectF(x - wide / 2 + 2, 48, wide - 4, 44),
                             Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
                             | Qt.TextFlag.TextWordWrap, name)


class HeroTiles(QListWidget):
    """Faces to tap. Space and Enter do the same as a tap."""

    tapped = Signal(object)  # the item

    def __init__(self) -> None:
        super().__init__(objectName="heroGrid")
        self.setViewMode(QListWidget.ViewMode.IconMode)
        self.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.setMovement(QListWidget.Movement.Static)
        self.setUniformItemSizes(True)
        self.setWordWrap(True)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.setIconSize(QSize(_FACE, _FACE))
        self.fit()
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName("Heroes. Enter or Space marks a hero as yours.")
        self.itemClicked.connect(lambda item: self.tapped.emit(item))
        # The one the keys stand on is ringed; the mark on the face says which are yours.
        self.setStyleSheet(
            "QListView::item { border: 2px solid transparent; border-radius: 8px; }"
            "QListView::item:selected { background: transparent; "
            f"border-color: {COLOURS['secondary']}; color: {COLOURS['text']}; }}")

    def fit(self) -> None:
        """Room for the longest names, on three lines, whatever the size of the text."""
        metrics = QFontMetricsF(self.font())
        size = QSize(max(_TILE.width(), round(metrics.horizontalAdvance("Montmorancy")) + 14),
                     max(_TILE.height(), round(_FACE + 14 + 3 * metrics.lineSpacing())))
        if size != self.gridSize():
            self.setGridSize(size)
            for row in range(self.count()):
                self.item(row).setSizeHint(size)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.fit()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.currentItem() is not None:
                self.tapped.emit(self.currentItem())
            return
        super().keyPressEvent(event)


def _marked(face: QIcon) -> QIcon:
    """The face of a hero who is yours: a gold frame and a tick, seen without the colour."""
    picture = face.pixmap(_FACE, _FACE)
    ratio = picture.devicePixelRatio()
    wide, high = picture.width() / ratio, picture.height() / ratio
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(COLOURS["accent"]), 4))
    painter.drawRoundedRect(QRectF(2, 2, wide - 4, high - 4), 6, 6)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(COLOURS["accent"]))
    corner = QPointF(wide - 13, high - 13)
    painter.drawEllipse(corner, 12, 12)
    painter.setPen(QPen(QColor(COLOURS["on_accent"]), 3))
    painter.drawPolyline(QPolygonF([corner + QPointF(x, y)
                                    for x, y in ((-6, 0), (-2, 5), (6, -5))]))
    painter.end()
    made = QIcon(picture)
    made.addPixmap(picture, QIcon.Mode.Selected)  # Qt would tint a selected picture
    return made


def wrapped_move() -> QLabel:
    return QLabel("This hero is:", objectName="muted")


def scrolled(body: QWidget) -> QScrollArea:
    body.setObjectName("scrollBody")
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(body)
    return area


class FirstStart(QWidget):
    """The whole window while it is shown. `window` is the main window, for what it holds."""

    left = Signal()  # skipped
    finished = Signal()
    import_wanted = Signal()
    practice_wanted = Signal()

    def __init__(self, window, parent: QWidget | None = None) -> None:
        super().__init__(parent, objectName="root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAccessibleName("Startup guide")
        self._window = window
        self._profile_id: int | None = None
        self._added: set[str] = set()  # tapped in this visit: only these can be untapped
        self._heroes: dict[str, Hero] = {}  # those shown as faces
        self.step = HEROES
        self.lent = False  # a page of it is shown by the tour, which has the words

        self._head = QWidget()
        head = QHBoxLayout(self._head)
        head.setContentsMargins(0, 0, 0, 0)
        mark = QLabel()
        mark.setPixmap(QIcon(str(ICON)).pixmap(34, 34))
        mark.setAccessibleName(f"{PRODUCT} logo")
        head.addWidget(mark)
        head.addWidget(QLabel(PRODUCT, objectName="appTitle"))
        self.edition_mark = QLabel("TEST VERSION", objectName="caption")
        head.addWidget(self.edition_mark)
        head.addStretch()
        self.skip_button = Button("Skip for now", objectName="tool")
        self.skip_button.clicked.connect(self.left)
        head.addWidget(self.skip_button)

        self.bar = _StepBar()
        self.title = FadeLabel(22)
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.sentence = wrapped(name="muted")
        self.sentence.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.pages = QStackedWidget()
        self._ways = self._ways_page()
        self._tap = self._tap_page()
        self._check = self._check_page()
        self.styles = StyleCards(window._repo)
        self._style = self._style_page()
        self._practice = self._practice_page()
        self._done = self._done_page()
        for page in (self._ways, self._tap, self._check, self._style, self._practice,
                     self._done):
            self.pages.addWidget(page)

        self.back_button = Button(icon("undo"), "Back")
        self.back_button.clicked.connect(self._back)
        self.next_button = Button()
        self.next_button.clicked.connect(self._next)
        self._foot = QWidget()
        foot = QHBoxLayout(self._foot)
        foot.setContentsMargins(0, 0, 0, 0)
        foot.addWidget(self.back_button)
        foot.addStretch()
        foot.addWidget(self.next_button)

        column = QWidget()
        column.setMaximumWidth(_WIDEST)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(self._head)
        layout.addWidget(self.bar)
        layout.addWidget(self.title)
        layout.addWidget(self.sentence)
        layout.addWidget(self.pages, 1)
        layout.addWidget(self._foot)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 10, 16, 14)
        outer.addStretch(1)
        outer.addWidget(column, 1000)
        outer.addStretch(1)

    # The pages

    def _under_title(self, content: QWidget) -> QScrollArea:
        """Close under the question, and scrolled where the window is not high enough."""
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 24, 0, 0)
        layout.addWidget(content)
        layout.addStretch(1)
        return scrolled(body)

    def _card(self, title: str, words: str, extra: str, button: Button) -> QFrame:
        card = QFrame(objectName="panel")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        head = wrapped(title, "heroName")
        layout.addWidget(head)
        layout.addWidget(wrapped(words))
        layout.addWidget(wrapped(extra, "muted"))
        layout.addStretch()
        button.setMinimumHeight(48)
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignLeft)
        return card

    def _ways_page(self) -> QScrollArea:
        self.data_panel = QFrame(objectName="panel")
        inside = QVBoxLayout(self.data_panel)
        inside.setContentsMargins(18, 14, 18, 14)
        inside.setSpacing(8)
        self.data_words = wrapped()
        inside.addWidget(self.data_words)
        self.collect_button = Button(icon("import", "on_accent"),
                                     f"Collect hero data ({FIRST_SIZE})", objectName="primary")
        self.collect_button.clicked.connect(self._collect)
        self.pack_button = Button("Import a data pack…")
        self.pack_button.clicked.connect(lambda: self._window.updates_section.ask_pack())
        inside.addWidget(row_of(self.collect_button, self.pack_button))

        self.have = wrapped(name="muted")
        self.have.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.file_button = Button(icon("import", "on_accent"), "Choose the file",
                                  objectName="primary")
        self.file_button.clicked.connect(self.import_wanted)
        self.tap_button = Button("Show me the heroes")
        self.tap_button.clicked.connect(self.show_tiles)
        usual = READERS[0].usual_place
        self.file_card = self._card(
            "I use the Fribbels Optimizer",
            "Pick its save file. Your heroes, gear and speeds come over in one go.",
            f"Usually at {usual}. Nothing in the game is touched.", self.file_button)
        self.tap_card = self._card(
            "I tap my heroes myself",
            "You start with the heroes used in RTA right now.",
            "Tap each one you have geared.", self.tap_button)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(self.data_panel)
        self._two = QHBoxLayout()
        self._two.setSpacing(GAP)
        self._two.addWidget(self.file_card, 1)
        self._two.addWidget(self.tap_card, 1)
        layout.addLayout(self._two)
        layout.addWidget(self.have)
        return self._under_title(content)

    def _tap_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.search = QLineEdit(placeholderText="Search heroes by name")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.tiles = HeroTiles()
        self.tiles.tapped.connect(self._tapped)
        self.count = wrapped(name="muted")
        layout.addWidget(self.search)
        layout.addWidget(self.tiles, 1)
        layout.addWidget(self.count)
        return page

    def _league_page(self) -> QScrollArea:
        self.leagues: dict[str | None, Button] = {}
        for league in (*LEAGUES, None):
            button = Button("I don't know" if league is None else league.capitalize())
            button.setCheckable(True)
            button.setMinimumHeight(44)
            button.clicked.connect(lambda _=False, chosen=league: self._choose_league(chosen))
            self.leagues[league] = button
        return row_of(*self.leagues.values(), gap=10)

    def _style_page(self) -> QScrollArea:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(self.styles)
        self.league_part = QWidget()
        league = QVBoxLayout(self.league_part)
        league.setContentsMargins(0, 0, 0, 0)
        league.setSpacing(GAP)
        league.addWidget(wrapped("Which league are you in?", "heroName"))
        league.addWidget(self._league_page())
        layout.addWidget(self.league_part)
        return self._under_title(content)

    def _check_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.groups: dict[Readiness, Button] = {}
        exclusive = QButtonGroup(self)
        for readiness in Readiness:
            button = Button()
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, r=readiness: self._show_group(r))
            exclusive.addButton(button)
            self.groups[readiness] = button
        self.group = Readiness.READY
        self.checked = HeroTiles()
        self.checked.setAccessibleName("Heroes of this group. Choose one, then say what it is.")
        self.checked.currentItemChanged.connect(lambda *_: self._allow_moves())
        self.check_said = wrapped()
        self.moves: dict[Readiness, Button] = {}
        for readiness in Readiness:
            button = Button(READINESS_LABELS[readiness])
            button.setAccessibleName(f"Set this hero to {READINESS_LABELS[readiness]}")
            button.clicked.connect(lambda _=False, r=readiness: self._move(r))
            self.moves[readiness] = button
        layout.addWidget(row_of(*self.groups.values()))
        layout.addWidget(self.checked, 1)
        layout.addWidget(self.check_said)
        layout.addWidget(row_of(wrapped_move(), *self.moves.values()))
        return page

    def _practice_page(self) -> QScrollArea:
        panel = QFrame(objectName="panel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        for text in ("Each side pre-bans heroes, which nobody can use then. You pick in turns, "
                     "five heroes each. Then each side bans one of the other side's heroes. "
                     "The third pick has Ban Protection.",
                     "In practice the app plays the opponent. It is an exercise, not a strong "
                     "player. Nothing is saved or counted."):
            layout.addWidget(wrapped(text))
        self.practice_said = wrapped(name="muted")
        layout.addWidget(self.practice_said)
        self.practice_button = Button("Start the practice draft", objectName="primary")
        self.practice_button.setMinimumHeight(48)
        self.practice_button.clicked.connect(self.practice_wanted)
        layout.addWidget(self.practice_button, 0, Qt.AlignmentFlag.AlignLeft)
        return self._under_title(panel)

    def _done_page(self) -> QScrollArea:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(GAP)
        layout.addWidget(wrapped("To practise again: Practice, on Home. This guide is "
                                 "in Settings, Startup guide."))
        self.tester_parts: list[QFrame] = []
        for title, lines in TESTER_PARTS:
            card = QFrame(objectName="panel")
            inside = QVBoxLayout(card)
            inside.setContentsMargins(18, 12, 18, 14)
            inside.setSpacing(6)
            inside.addWidget(wrapped(title, "heroName"))
            for line in lines:
                inside.addWidget(wrapped(line))
            layout.addWidget(card)
            self.tester_parts.append(card)
        return self._under_title(content)

    # Going through it

    def lend(self, lent: bool) -> None:
        """To the tour: a page alone, without the guide's own words and buttons, and without
        remembering it as the place where the guide was left."""
        self.lent = lent
        for part in (self._head, self.bar, self.title, self.sentence, self._foot):
            part.setVisible(not lent)

    def start(self, step: str = HEROES) -> None:
        self.lend(False)
        self._added = set()
        self.search.clear()
        self.show_step(step_of(step))

    def show_step(self, step: str) -> None:
        self.step = step
        self._profile_id = self._window.current_profile_id()
        if not self.lent:
            save(self, lambda: self._window.settings.set(STEP, step))
        self.edition_mark.setVisible(edition.is_tester())
        self.bar.show_step(list(STEPS).index(step))
        self.back_button.setVisible(step != HEROES)
        self.next_button.setText(_NEXT[step])
        self._make_gold(self.next_button, step not in (HEROES, PRACTICE))
        if step == HEROES:
            self._say("Which heroes do you have?",
                      "Everything else is worked out from them." if not edition.is_tester() else
                      "This is a test version: if something is odd, tell us with the warning "
                      "sign at the top right. Now first your heroes.")
            self.pages.setCurrentWidget(self._ways)
            self.refresh()
            self._focus(self.file_button)
        elif step == CHECK:
            self._say("Who is ready?", "Only Ready heroes are suggested.")
            self.pages.setCurrentWidget(self._check)
            self._show_group(Readiness.READY)
            self._focus(self.groups[Readiness.READY])
        elif step == STYLE:
            self._say("How do you like to win?",
                      "Tap one or more. It changes the order of the suggestions and never hides "
                      "a hero.")
            save(self, lambda: self.styles.show_profile(self._profile_id))
            self._show_league()
            self.pages.setCurrentWidget(self._style)
            self._focus(next(iter(self.styles.boxes.values())))
        elif step == PRACTICE:
            self._say("Now try a draft", "From the pre-bans to the last ban.")
            self.pages.setCurrentWidget(self._practice)
            self.refresh()
            self._focus(self.practice_button if self.practice_button.isEnabled()
                        else self.next_button)
        else:
            self._say("That is all. Have fun.",
                      "You tap what happens in the game; the app suggests, you decide.")
            for card in self.tester_parts:
                card.setVisible(edition.is_tester())
            self.pages.setCurrentWidget(self._done)
            self._focus(self.next_button)

    def _say(self, title: str, sentence: str) -> None:
        self.title.setText(title)
        self.sentence.setText(sentence)

    def _focus(self, widget: QWidget) -> None:
        widget.setFocus(Qt.FocusReason.TabFocusReason)

    def _make_gold(self, button: Button, gold: bool) -> None:
        button.setObjectName("primary" if gold else "")
        button.style().unpolish(button)
        button.style().polish(button)

    def _next(self) -> None:
        order = list(STEPS)
        if self.step == DONE:
            self.finished.emit()
        else:
            self.show_step(order[order.index(self.step) + 1])

    def _back(self) -> None:
        order = list(STEPS)
        place = order.index(self.step)
        if self.pages.currentWidget() is self._tap:
            self.show_step(HEROES)
        else:
            self.show_step(order[max(place - 1, 0)])

    # Checking who is ready

    def _roster(self) -> dict:
        try:
            return self._window._repo.roster(self._profile_id)
        except sqlite3.Error:
            log.warning("The roster could not be read", exc_info=True)
            return {}

    def _show_group(self, readiness: Readiness, keep: int = 0) -> None:
        self.group = readiness
        window, roster = self._window, self._roster()
        known = {hero.id: hero for hero in window.catalog.heroes}
        self._heroes.update(known)
        for level, button in self.groups.items():
            many = sum(entry.readiness is level and hero in known
                       for hero, entry in roster.items())
            mark = "✓ " if level is readiness else ""
            button.setText(f"{mark}{READINESS_LABELS[level]}: {many}")
            button.setChecked(level is readiness)
            button.setAccessibleName(f"{READINESS_LABELS[level]}, {many} heroes")
        self.checked.clear()
        for hero in window.catalog.heroes:
            entry = roster.get(hero.id)
            if entry is None or entry.readiness is not readiness:
                continue
            name = f"{hero.name} (unavailable)" if entry.unavailable else hero.name
            item = QListWidgetItem(window.pictures.icon(hero), name)
            item.setData(Qt.ItemDataRole.UserRole, hero.id)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setToolTip(name)
            item.setSizeHint(self.checked.gridSize())
            self.checked.addItem(item)
        if self.checked.count():
            self.checked.setCurrentRow(min(keep, self.checked.count() - 1))
        self._allow_moves()
        built = False
        try:
            built = window._repo.get(self._profile_id).include_built
        except sqlite3.Error:
            log.warning("The profile could not be read", exc_info=True)
        team = current_rules().team_size
        ready = len(eligible_hero_ids(roster, known, include_built=built))
        if not known:
            said = "No hero data yet. Go on; you can check them later under Heroes."
        elif not roster:
            said = "No heroes yet. Go back and add them."
        else:
            said = ("A hero in the wrong group? Choose it, then the right word. If you "
                    "imported, the gear decided this; you know your heroes better.")
            if ready < team:
                said = (f"{team - ready} more Ready {'hero' if team - ready == 1 else 'heroes'} "
                        f"needed for a team of five. {said}")
        self.check_said.setText(said)

    def _allow_moves(self) -> None:
        chosen = self.checked.currentItem() is not None
        for readiness, button in self.moves.items():
            button.setEnabled(chosen and readiness is not self.group)

    def _move(self, readiness: Readiness) -> None:
        item = self.checked.currentItem()
        if item is None:
            return
        place, hero = self.checked.currentRow(), item.data(Qt.ItemDataRole.UserRole)
        if save(self, lambda: self._window._repo.set_readiness(
                self._profile_id, hero, readiness)):
            self._show_group(self.group, place)
            self._focus(self.checked if self.checked.count() else self.groups[self.group])

    # Heroes

    def _collect(self) -> None:
        self._window.updates_section.collect()
        self.refresh()

    def show_progress(self, text: str, done: int, total: int) -> None:
        """How far the collection of hero data has come."""
        if not self.data_panel.isHidden():
            count = f": {done} of {total}" if total else ""
            self.data_words.setText(f"{text}{count}. You can go on while it does that.")

    def refresh(self) -> None:
        """What depends on the hero data and on a running collection."""
        catalog, updates = self._window.catalog, self._window.updates
        have = bool(catalog.heroes)
        running = updates is not None and updates.running is not None
        self.data_panel.setVisible(not have)
        if not have:
            problem = updates.of(self._window.hero_channel).problem if updates else None
            self.data_words.setText(
                "Getting heroes and pictures in the background. This takes a while. "
                "You can go on while it does that."
                if running else
                f"That did not work: {problem}" if problem else
                f"First the app needs the heroes: {FIRST_SIZE}, once, with the internet. "
                "Another PC of your household can also give them as a data pack.")
        self.practice_button.setEnabled(have)
        self.practice_said.setText("" if have else "It needs the hero data, which is not there "
                                   "yet. You can practise later.")
        self.collect_button.setEnabled(not running)
        self.pack_button.setEnabled(not running)
        for button in (self.file_button, self.tap_button):
            button.setEnabled(have)
        owned = 0
        try:
            owned = len(self._window._repo.roster(self._window.current_profile_id()))
        except sqlite3.Error:
            log.warning("The roster could not be read", exc_info=True)
        self.have.setText(f"This profile has {owned} {'hero' if owned == 1 else 'heroes'} "
                          "already. Press Next to keep them.")
        self.have.setVisible(bool(owned))
        self._make_gold(self.file_button, not owned)  # one gold button: then it is Next
        if owned and self.step == HEROES:
            self._make_gold(self.next_button, True)

    def catalog_changed(self) -> None:
        if self.pages.currentWidget() is self._tap:
            self.show_step(HEROES)  # the faces are new
        elif self.step == CHECK:
            self._show_group(self.group)
        else:
            self.refresh()

    def show_tiles(self) -> None:
        window = self._window
        catalog = window.catalog
        self._profile_id = window.current_profile_id()
        league = None
        try:
            league = load_rank(window.settings, self._profile_id).bracket
            roster = window._repo.roster(self._profile_id)
        except sqlite3.Error:
            log.warning("The roster could not be read", exc_info=True)
            return
        used = in_use(window.stats_book, league)
        first = used.heroes if used else frozenset()
        heroes = sorted(catalog.heroes, key=lambda hero: hero.id not in first)  # stable
        self.tiles.clear()
        self._heroes = {hero.id: hero for hero in heroes}
        for hero in heroes:
            item = QListWidgetItem(window.pictures.icon(hero), hero.name)
            item.setData(Qt.ItemDataRole.UserRole, hero.id)
            item.setData(Qt.ItemDataRole.UserRole + 1, hero.name)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setToolTip(hero.name)
            item.setSizeHint(self.tiles.gridSize())
            self.tiles.addItem(item)
            self._mark(item, hero.id in roster)
        self.tiles.setCurrentRow(0)
        self._say("Tap the heroes you have geared",
                  "Those used in RTA right now come first." if used else
                  "No statistics on this PC yet, so they stand in their usual order.")
        self.next_button.setText(_NEXT[HEROES])
        self._make_gold(self.next_button, True)
        self.back_button.show()
        self.pages.setCurrentWidget(self._tap)
        self._count()
        self._filter()
        self._focus(self.search)

    def _mark(self, item: QListWidgetItem, mine: bool) -> None:
        name = item.data(Qt.ItemDataRole.UserRole + 1)
        item.setText(f"✓ {name}" if mine else name)
        item.setData(Qt.ItemDataRole.AccessibleTextRole,
                     f"{name}, {'yours' if mine else 'not marked'}")
        hero = self._heroes[item.data(Qt.ItemDataRole.UserRole)]
        face = self._window.pictures.icon(hero)
        item.setIcon(_marked(face) if mine else face)

    def _tapped(self, item: QListWidgetItem) -> None:
        repo, profile = self._window._repo, self._profile_id
        hero_id = item.data(Qt.ItemDataRole.UserRole)
        mine = item.text().startswith("✓")
        if mine and hero_id not in self._added:
            self.count.setText(f"{item.data(Qt.ItemDataRole.UserRole + 1)} was yours already. "
                               "Change that under Heroes.")
            return
        if mine:
            if not save(self, lambda: repo.remove_hero(profile, hero_id)):
                return
            self._added.discard(hero_id)
        else:
            if not save(self, lambda: repo.set_readiness(profile, hero_id, Readiness.READY)):
                return
            self._added.add(hero_id)
        self._mark(item, not mine)
        self._count()

    def _count(self) -> None:
        window = self._window
        try:
            roster = window._repo.roster(self._profile_id)
            built = window._repo.get(self._profile_id).include_built
        except sqlite3.Error:
            return
        ready = len(eligible_hero_ids(roster, window.catalog.ids(), include_built=built))
        team = current_rules().team_size
        self.count.setText(f"{ready} can be suggested." if ready >= team else
                           f"{ready} chosen. A team needs {team}.")

    def _filter(self) -> None:
        wanted = {hero.id for hero in HeroIndex(self._window.catalog).search(self.search.text())}
        for row in range(self.tiles.count()):
            item = self.tiles.item(row)
            item.setHidden(item.data(Qt.ItemDataRole.UserRole) not in wanted)

    # League

    def _rank(self) -> RankChoice:
        try:
            return load_rank(self._window.settings, self._profile_id)
        except sqlite3.Error:
            return RankChoice()

    def _show_league(self) -> None:
        current = self._rank().current
        for league, button in self.leagues.items():
            button.setChecked(league == current)
            name = "I don't know" if league is None else league.capitalize()
            button.setText(f"✓ {name}" if league == current else name)

    def _choose_league(self, league: str | None) -> None:
        old = self._rank()
        chosen = RankChoice(old.found, league, old.target, old.comparison)
        save(self, lambda: save_rank(self._window.settings, self._profile_id, chosen))
        self._show_league()

    # Shape

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        # Upright, the two ways stand one above the other and take the room there is.
        wide = self.width() >= _SIDE_BY_SIDE and self.width() > self.height()
        for card in (self.file_card, self.tap_card):
            card.setMinimumHeight(260 if self.height() > max(self.width(), 1400) else 0)
        self._two.setDirection(QHBoxLayout.Direction.LeftToRight if wide
                               else QHBoxLayout.Direction.TopToBottom)

    def minimumSizeHint(self) -> QSize:
        return super().minimumSizeHint().boundedTo(QSize(600, 470))


class ReturnStrip(QFrame):
    """Above the pages while the file is chosen: what to do, and the way on. The same
    strip says once, to who used the app before there was a startup guide, that it exists."""

    next_wanted = Signal()
    left = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, objectName="panel")
        self.setAccessibleName("Startup guide")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.text = wrapped()
        self.next_button = Button()
        self.next_button.clicked.connect(self.next_wanted)
        self.leave_button = Button("Skip for now", objectName="tool")
        self.leave_button.clicked.connect(self.left)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 8)
        layout.setSpacing(4)
        layout.addWidget(self.text)
        layout.addWidget(row_of(self.next_button, self.leave_button))
        self.as_return()

    def _show(self, note: bool, text: str, go: str, leave: str) -> None:
        self.note = note
        self.text.setText(text)
        self.next_button.setText(go)
        self.leave_button.setText(leave)

    def as_return(self) -> None:
        self._show(False, "Startup guide, your heroes: choose your file and press Yes, take "
                   "them. Then go on.", "Next: check who is ready", "Skip for now")

    def as_note(self) -> None:
        self._show(True, "There is a startup guide now. Settings, Startup guide opens it.",
                   "Show me around", "Close")
