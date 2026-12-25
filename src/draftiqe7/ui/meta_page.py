"""Meta: what do others play, and who beats a hero? One search, three lists, a page for each hero.

Everything rests on ui/meta_facts.py, asked in the background, so the page is there at once and
the words come a moment later. Statistics and Library, the two older pages, hold what is seldom
needed; both are one tap away from here.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QStackedWidget,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import nicknames
from draftiqe7.catalog import HeroIndex, fold
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.knowledge.book import KnowledgeBook
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.roster import Readiness, RosterEntry, is_eligible
from draftiqe7.stats import TOP, Origin, RankChoice, StatsBook, group_name
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.charts import ZONE_NOTE, looked_text, period_text, span_text
from draftiqe7.ui.controls import Button, NoticeArea
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import counted, row_of, wrapped
from draftiqe7.ui.meta_facts import (
    Answer,
    HeroFacts,
    Layer,
    Listed,
    MetaFacts,
    Overview,
    Question,
    figures,
    remark,
)
from draftiqe7.ui.meta_parts import Block, Fact, HeroLine, PickCard, Section, ShareRow, Stage
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import LARGE_TEXT, as_title, is_large, page_margin
from draftiqe7.ui.welcome import scrolled

log = logging.getLogger("draftiqe7")

WIDEST, VERY_WIDE = 1680, 2400  # of the page, and in a window that has room for more
NARROW = 700
HITS = 9  # heroes a typed name may mean, on the screen at once
SHORT = {Readiness.READY: "Ready", Readiness.BUILT: "Usable", Readiness.IN_PROGRESS: "Gearing",
         Readiness.PLANNED: "No gear"}


class Reading(QObject):
    """Asks one question after the other in the background. The newest answer counts."""

    done = Signal(object, object)  # what was asked, and the answer or None if it failed

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # one at a time: what is asked keeps what it has read
        self._open: set[object] = set()

    @property
    def busy(self) -> bool:
        return bool(self._open)

    def ask(self, key: object, question: Callable[[], object]) -> None:
        if key not in self._open:
            self._open.add(key)
            self._pool.start(lambda: self._work(key, question))

    def _work(self, key: object, question: Callable[[], object]) -> None:
        try:
            answer = question()
        except Exception:  # the page says that it could not be read; the app goes on
            log.exception("The page Meta could not be worked out")
            answer = None
        try:
            self.done.emit(key, answer)
        except RuntimeError:
            pass  # the page has gone in the meantime

    def settle(self, key: object) -> None:
        self._open.discard(key)

    def finish(self) -> None:
        self._pool.clear()
        self._pool.waitForDone()


@dataclass(frozen=True)
class Known:
    """What the page reads of a profile."""

    roster: dict[str, RosterEntry]
    include_built: bool
    rank: RankChoice
    nicknames: dict[str, str]  # folded, with hero IDs


def origin_text(origin: Origin, looked: object = None) -> str:
    """Whose matches, how many and until when, in one line."""
    players = ("top players" if origin.group == TOP else group_name(origin.group))
    if origin.battles is not None:
        said = f"{players}, {origin.battles:,} matches from " + period_text(
            origin.since, origin.until).replace(" to ", " until ")
    else:
        said = f"{players}, {span_text(origin.since, origin.until, origin.stamp, False)}"
    return ", ".join(filter(None, (said, origin.source_name, looked and looked_text(looked))))


class MetaPage(QWidget):
    statistics_wanted = Signal(object)  # the hero to show there, or None
    library_wanted = Signal(object)  # the hero, or None for what has changed
    review_wanted = Signal(str)  # the entries of this hero that wait for the owner
    update_wanted = Signal()

    def __init__(self, profiles: ProfileRepository, settings: AppSettings,
                 stats: StatsBook | None, catalog: HeroCatalog, pictures: HeroPictures,
                 art: ArtLoader, book: KnowledgeBook,
                 league_menu: Callable[[], QMenu | None] = lambda: None) -> None:
        super().__init__()
        self._profiles, self._settings, self._stats = profiles, settings, stats
        self._pictures, self._art, self._league_menu = pictures, art, league_menu
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)
        self._book = book
        self._facts = MetaFacts(stats, catalog, book)
        self._reading = Reading(self)
        self._reading.done.connect(self._came)
        self._version = 0  # grows with new figures or entries; older answers are not shown
        self._again = False  # new figures arrived while the old ones were being read
        self._profile_id: int | None = None
        self._known = Known({}, False, RankChoice(), {})
        self.hero_id: str | None = None
        self._trail: list[str] = []  # the heroes before, for the way back
        self.overview: Overview | None = None
        self.facts: HeroFacts | None = None
        self.hits: list[HeroLine] = []
        self._chosen = 0  # which of them Enter opens
        self._form: tuple = ()
        self.setAccessibleName("Overview")
        self._build_top()
        self.first, self.found, self.page = (
            self._build_first(), self._build_found(), self._build_hero())
        self.views = QStackedWidget()
        for view in (self.first, self.found, self.page):
            self.views.addWidget(view)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._head = QWidget()
        holder = QHBoxLayout(self._head)
        holder.addStretch(1)
        holder.addWidget(self._top, 1000)
        holder.addStretch(1)
        layout.addWidget(self._head)
        layout.addWidget(self.views, 1)
        self.setFocusProxy(self.search)
        # Qt gives the keys to something of its own choice after a page is shown.
        self._take_keys = QTimer(self, singleShot=True, interval=0)
        self._take_keys.timeout.connect(lambda: self.isVisible() and self.search.setFocus())
        for key in (Qt.Key.Key_Escape, "Alt+Left"):
            self._shortcut(key, self.go_back)
        self._shortcut("Ctrl+F", self._to_search)

    def _shortcut(self, key, action: Callable[[], object]) -> None:
        shortcut = QShortcut(QKeySequence(key), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        shortcut.activated.connect(action)

    # Building

    def _build_top(self) -> None:
        self.title = wrapped("What do others play?")
        self.league_button = Button(objectName="link")
        self.league_button.setToolTip("The league you play in. Tap to change it")
        self.league_button.clicked.connect(self._choose_league)
        self.back = Button(icon("back"), "Back", toolTip="Back (Esc)")
        self.back.clicked.connect(self.go_back)
        self.search = QLineEdit(placeholderText="Who beats this hero?", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Who beats this hero? Type a name")
        self.search.setMinimumWidth(140)
        self.search.textChanged.connect(self._type)
        self.search.installEventFilter(self)
        self._top = QWidget()
        whole = QVBoxLayout(self._top)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.setSpacing(8)
        self._title_row = QWidget()
        row = QHBoxLayout(self._title_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        row.addWidget(self.title, 1)
        whole.addWidget(self._title_row)
        self._ask_row = QHBoxLayout()
        self._ask_row.setSpacing(12)
        self._ask_row.addWidget(self.back)
        self._ask_row.addWidget(self.search, 1)
        self._ask_row.addWidget(self.league_button)
        whole.addLayout(self._ask_row)

    def _scroll(self, *parts: QWidget) -> tuple[QWidget, QVBoxLayout]:
        """A view: its parts below each other, in the middle of a very wide window."""
        column = QWidget()
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        for part in parts:
            lay.addWidget(part)
        lay.addStretch(1)
        body = QWidget()
        outer = QHBoxLayout(body)
        outer.addStretch(1)
        outer.addWidget(column, 1000)
        outer.addStretch(1)
        area = scrolled(body)
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        area.setMinimumHeight(120)
        area.outer, area.column = outer, column
        return area, lay

    def _build_first(self) -> QWidget:
        self.notice = NoticeArea()
        self.notice.hide()
        self.nothing = wrapped()
        self.nothing.hide()
        self.update_button = Button("Look for updates")
        self.update_button.clicked.connect(self.update_wanted)
        self.update_button.hide()
        self.cards: list[PickCard] = []
        self.picked_title = wrapped("Picked most", "sectionTitle")
        self.cards_box = QWidget()
        self._cards = QGridLayout(self.cards_box)
        self._cards.setContentsMargins(0, 0, 0, 0)
        self._cards.setSpacing(12)
        self.picked = QWidget()
        column = QVBoxLayout(self.picked)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(self.picked_title)
        column.addWidget(self.cards_box)
        self.banned, self.rising = _List(), _List()
        self.lists = QWidget()
        self._lists = QBoxLayout(QBoxLayout.Direction.LeftToRight, self.lists)
        self._lists.setContentsMargins(0, 0, 0, 0)
        self._lists.setSpacing(40)
        for part in (self.banned, self.rising):
            self._lists.addWidget(part, 1)
            part.chosen.connect(self.open_hero)
        self.origin = wrapped(name="muted")
        self.all_button = Button("More about this", objectName="link")
        self.all_button.setToolTip("Every hero, by season, first pick and order")
        self.all_button.clicked.connect(lambda: self.statistics_wanted.emit(None))
        self.changed_button = Button("What changed in our entries", objectName="link")
        self.changed_button.clicked.connect(lambda: self.library_wanted.emit(None))
        area, _ = self._scroll(
            self.notice, self.nothing, row_of(self.update_button), self.picked, self.lists,
            self.origin, row_of(self.all_button, self.changed_button, gap=22))
        return area

    def _build_found(self) -> QWidget:
        self._hits_box = QWidget()
        self._hits = QGridLayout(self._hits_box)
        self._hits.setContentsMargins(0, 0, 0, 0)
        self._hits.setSpacing(6)
        self.nobody = wrapped(name="muted")
        area, _ = self._scroll(self._hits_box, self.nobody)
        return area

    def _build_hero(self) -> QWidget:
        self.stage = Stage(self._pictures, self._art)
        self.name = wrapped()
        self.kind = wrapped(name="muted")
        self._facts_box = row_of(gap=24)  # goes on in the next row where it has to
        self.remark = wrapped(name="muted")
        self.waiting = Button("Check entries")
        self.waiting.clicked.connect(lambda: self.review_wanted.emit(self.hero_id))
        self.more_button = Button("More about this", objectName="link")
        self.more_button.setToolTip("Season, usual sets, how it went over time, two heroes "
                                    "beside each other")
        self.more_button.clicked.connect(lambda: self.statistics_wanted.emit(self.hero_id))
        self.entries_button = Button("Our entries and their sources", objectName="link")
        self.entries_button.clicked.connect(lambda: self.library_wanted.emit(self.hero_id))
        links = row_of(self.more_button, self.entries_button, self.waiting, gap=18)
        for part in (self.stage.air, self.name, self.kind, self._facts_box, self.remark, links):
            self.stage.column.addWidget(part)
        self.stage.column.addStretch(1)
        self.stage.column.insertStretch(0, 1)
        self.hero_notice = NoticeArea()
        self.hero_notice.hide()
        self.sections = {question: Section("") for question in Question}
        self.hero_origin = wrapped(name="muted")
        answers = QWidget()
        self._answers = answers
        column = QVBoxLayout(answers)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(20)
        for part in (self.hero_notice, *self.sections.values(), self.hero_origin):
            column.addWidget(part)
        column.addStretch(1)
        both = QWidget()
        self._both = QBoxLayout(QBoxLayout.Direction.TopToBottom, both)
        self._both.setContentsMargins(0, 0, 0, 0)
        self._both.setSpacing(16)
        self._both.addWidget(self.stage)
        self._both.addWidget(answers, 1)
        area, _ = self._scroll(both)
        return area

    # Profile and data

    def load(self, profile_id: int) -> Known:
        profile = self._profiles.get(profile_id)
        return Known(self._profiles.roster(profile_id), profile.include_built,
                     load_rank(self._settings, profile_id),
                     {fold(name): hero for name, hero
                      in nicknames.load(self._settings, profile_id).items()})

    def show_profile(self, profile_id: int, loaded: Known | None = None) -> None:
        if profile_id != self._profile_id:
            self.overview = self.facts = None
        self._profile_id = profile_id
        self._know(loaded or self.load(profile_id))

    def _know(self, known: Known) -> None:
        changed, self._known = known != self._known, known
        self._say_league()
        if self.isVisible():
            self._ask()
            if changed:
                self._show_hero()

    def reread(self) -> None:
        """The roster and the league may have changed on another page."""
        if self._profile_id is None:
            return
        try:
            self._know(self.load(self._profile_id))
        except (sqlite3.Error, ValueError):
            log.warning("Meta could not read the profile", exc_info=True)

    def use_book(self, book: KnowledgeBook) -> None:
        """The owner has decided about an entry."""
        self._book = book
        self._facts.use_book(book)
        self._renew()

    def refresh(self) -> None:
        """New figures. The window has had them read again already."""
        self._again = self._reading.busy
        self._renew()

    def _renew(self) -> None:
        self._version += 1
        self.overview = self.facts = None
        if self.isVisible():
            self._ask()

    @property
    def group(self) -> str:
        """Whose figures: those of the player's league, or of the top players without one."""
        return self._known.rank.bracket or TOP

    @property
    def busy(self) -> bool:
        return self._reading.busy

    def finish(self) -> None:
        self._reading.finish()

    def _ask(self) -> None:
        """Whatever of the view is not here yet. Nothing is asked while the page is hidden."""
        group, hero = self.group, self.hero_id
        if self.overview is None or self.overview.group != group:
            self._reading.ask((self._version, group, None),
                              lambda: self._facts.overview(group))
        if hero is not None and (self.facts is None or (
                self.facts.hero, self.facts.group) != (hero, group)):
            self._reading.ask((self._version, group, hero), lambda: self._facts.of(hero, group))

    def _came(self, key: tuple, answer: object) -> None:
        self._reading.settle(key)
        version, group, hero = key
        if self._again and not self._reading.busy:
            # What was read then may be the state before the update.
            self._again = False
            if self._stats is not None:
                self._stats.reload()
            self._renew()
            return
        if version != self._version or group != self.group:
            return
        if hero is None:
            self.overview = answer or Overview(group, None)
            self._show_first()
        elif hero == self.hero_id and answer is not None:
            self.facts = answer
            self._show_hero()

    # League

    def _say_league(self) -> None:
        rank = self._known.rank
        self.league_button.setText(
            "Which league?" if rank.bracket is None else group_name(rank.bracket))
        self.league_button.setAccessibleName(
            "League: " + (group_name(rank.bracket) if rank.bracket else "not chosen"))

    def _choose_league(self) -> None:
        menu = self._league_menu()
        if menu is not None:
            self._open_menu(menu)
            menu.deleteLater()
            self.reread()

    def _open_menu(self, menu: QMenu) -> None:
        menu.exec(self.league_button.mapToGlobal(self.league_button.rect().bottomLeft()))

    # The first view

    def _show_first(self) -> None:
        seen = self.overview
        whose = "by top players" if seen.group == TOP else f"in {group_name(seen.group)}"
        there = seen.origin is not None
        for part in (self.picked, self.lists, self.origin):
            part.setVisible(there)
        self.nothing.setText("" if there else (
            f"There are no figures for {'top players' if seen.group == TOP else whose[3:]} on "
            "this PC yet. They come with the next update. You can ask who beats a hero now."))
        self.nothing.setVisible(not there)
        self.update_button.setVisible(not there)
        if seen.warning:
            self.notice.say(seen.warning, "warning")
        else:
            self.notice.hide()
        self._drop(self.cards)
        self.cards = []
        if there:
            self.picked_title.setText(f"Picked most {whose}")
            self.banned.show_rows(
                "Pre-banned most" if seen.before_the_pick else "Banned most, after the pick",
                [self._row(place, entry, "pre-banned in" if seen.before_the_pick else
                           "banned after the pick") for place, entry in enumerate(seen.banned, 1)])
            self.rising.show_rows("On the rise", [
                self._row(place, entry, "picked more often:")
                for place, entry in enumerate(seen.rising, 1)])
            self.cards = [self._card(entry) for entry in seen.picked[:10]]
            self.origin.setText(
                f"{'Picks and pre-bans' if seen.before_the_pick else 'Picks and bans'}: "
                f"{origin_text(seen.origin, seen.looked)}. Often picked does not mean strong.")
            self.origin.setToolTip(ZONE_NOTE if seen.origin.stamp else "")
        self._form = ()
        self._arrange()

    def _drop(self, widgets: list) -> None:
        for widget in widgets:
            widget.hide()
            widget.deleteLater()

    def _card(self, entry: Listed) -> PickCard:
        card = PickCard(entry, self._heroes.get(entry.hero), self._facts.name(entry.hero),
                        "picked", self._pictures, self._art)
        card.setParent(self.cards_box)  # else showing it would open a window of its own
        card.clicked.connect(lambda: self.open_hero(entry.hero))
        return card

    def _row(self, place: int, entry: Listed, what: str) -> ShareRow:
        return ShareRow(place, entry, self._heroes.get(entry.hero), self._facts.name(entry.hero),
                        what, self._pictures)

    # Typing a name

    def _type(self) -> None:
        typed = self.search.text().strip()
        found = [hero for _, hero in self._index.best_first(
            typed, nicknames=self._known.nicknames)][:HITS] if typed else []
        for hit in self.hits:
            self._hits.removeWidget(hit)
        self._drop(self.hits)
        self.hits = [self._line(hero.id, " · ".join(filter(None, (
            hero.element, hero.hero_class)))) for hero in found]
        for hit in self.hits:
            hit.clicked.connect(lambda _=False, one=hit.hero_id: self.open_hero(one))
        self._chosen = 0
        self._mark(0)
        self.nobody.setText(f"No hero is called “{typed}”." if self._heroes else
                            "No heroes yet. Settings, Updates collects them.")
        self.nobody.setVisible(bool(typed) and not found)
        self._show_view()
        self._place_hits()

    def _mark(self, place: int) -> None:
        self._chosen = max(0, min(place, len(self.hits) - 1))
        for n, hit in enumerate(self.hits):
            hit.mark(n == self._chosen)
        if self.hits:
            self.search.setAccessibleDescription(
                f"Enter opens {self.hits[self._chosen].name}")

    def _place_hits(self) -> None:
        width = self._room()
        columns = Section.columns(width, self.font())
        for n in range(3):
            self._hits.setColumnStretch(n, int(n < columns))
        for n, hit in enumerate(self.hits):
            self._hits.addWidget(hit, n // columns, n % columns)
            hit.show()

    def eventFilter(self, watched, event) -> bool:
        """From the search field the arrow keys choose among the heroes and Enter opens one."""
        if watched is self.search and event.type() == QEvent.Type.KeyPress and self.hits:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.open_hero(self.hits[self._chosen].hero_id)
                return True
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                step = Section.columns(self._room(), self.font())
                self._mark(self._chosen + (step if event.key() == Qt.Key.Key_Down else -step))
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event) -> None:
        """Whoever just types asks the next question, wherever the keyboard was."""
        if event.text().isalnum() and not event.modifiers() & (
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
            self.search.setFocus()
            self.search.insert(event.text())
        else:
            super().keyPressEvent(event)

    # One hero

    def open_hero(self, hero_id: str) -> None:
        if hero_id not in self._heroes:
            return
        if self.hero_id is not None and hero_id != self.hero_id:
            self._trail.append(self.hero_id)
        self._go_to(hero_id)

    def _go_to(self, hero_id: str | None) -> None:
        self.hero_id = hero_id
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self._drop(self.hits)
        self.hits = []
        self.page.verticalScrollBar().setValue(0)
        self._show_hero()
        self._show_view()
        if self.isVisible():
            self._ask()
            self.search.setFocus()  # the next question can be typed at once
            reveal(self.views.currentWidget())

    def go_back(self) -> None:
        """From a typed name to what was there, to the hero before, to the first view."""
        if self.search.text():
            self.search.clear()
        elif self._trail:
            self._go_to(self._trail.pop())
        elif self.hero_id is not None:
            self._go_to(None)
        self.search.setFocus()

    def _to_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def _show_view(self) -> None:
        view = (self.found if self.search.text().strip() else
                self.first if self.hero_id is None else self.page)
        self.views.setCurrentWidget(view)
        self._title_row.setVisible(self.hero_id is None)
        self.back.setVisible(self.hero_id is not None)
        self._arrange()

    def _state(self, hero_id: str) -> tuple[str, bool]:
        """What the player's roster says, and whether the hero can be drafted now."""
        entry = self._known.roster.get(hero_id)
        if entry is None:
            return "", False
        usable = is_eligible(entry, include_built=self._known.include_built)
        return "Set aside" if entry.unavailable else SHORT[entry.readiness], usable

    def _line(self, hero_id: str, says: str) -> HeroLine:
        state, usable = self._state(hero_id)
        return HeroLine(hero_id, self._heroes.get(hero_id), self._facts.name(hero_id), state,
                        usable, says, self._pictures)

    def _show_hero(self) -> None:
        hero = self._heroes.get(self.hero_id)
        if hero is None:
            return
        self.stage.show_hero(hero)
        self.name.setText(hero.name)
        state, usable = self._state(hero.id)
        self.kind.setText(" · ".join(filter(None, (
            hero.element, hero.hero_class, f"yours: {state}" if state else ""))))
        waiting = len(self._book.waiting(hero.id))
        self.waiting.setText(f"Check {counted(waiting, 'entry', 'entries')}")
        self.waiting.setVisible(bool(waiting))
        facts = self.facts if self.facts and self.facts.hero == hero.id else None
        self._show_figures(facts)
        for question, section in self.sections.items():
            section.title.setText(question.value.format(hero=hero.name))
            section.show_blocks(self._blocks(facts, question, hero) if facts else [], (
                "" if facts is None else self._nothing(question)))
        self._form = ()
        self._arrange()

    @staticmethod
    def _nothing(question: Question) -> str:
        return {Question.BEATS: "We know nothing against it.",
                Question.STRONG: "We know nobody it is especially good against.",
                Question.WITH: "We know no special partner."}[question]

    def _show_figures(self, facts: HeroFacts | None) -> None:
        row = self._facts_box.layout()
        while row.count():
            self._drop([row.takeAt(0).widget()])
        said = figures(facts) if facts else []
        for value, what in said:
            row.addWidget(Fact(value, what))
        self._facts_box.setVisible(bool(said))
        whose = "" if facts is None else (
            "by top players" if facts.group == TOP else f"in {group_name(facts.group)}")
        note = remark(facts, whose) if facts else ""
        self.remark.setText(note)
        self.remark.setVisible(bool(note))
        if facts is None:
            self.hero_origin.setText("")
            self.hero_notice.hide()
            return
        parts = []
        if facts.origin is not None and facts.stats is not None:
            parts.append(f"Picks, bans and wins: {origin_text(facts.origin)}.")
        if facts.counted is not None and any(
                Layer.COUNTED in found for found in facts.answers.values()):
            parts.append(f"Matches against and with others: {origin_text(facts.counted)}."
                         if facts.counted != facts.origin or not parts else "")
        self.hero_origin.setText(" ".join(filter(None, parts)))
        self.hero_origin.setVisible(bool(self.hero_origin.text()))
        if facts.warning:
            self.hero_notice.say(facts.warning, "warning")
        else:
            self.hero_notice.hide()

    def _blocks(self, facts: HeroFacts, question: Question, hero: Hero) -> list[Block]:
        """The player's own first, in each of the three lists by itself."""
        blocks = []
        first = 3 if Section.columns(self._answer_room(), self.font()) == 1 else 4
        for layer, answers in facts.answers[question].items():
            mine = [answer for answer in answers if self._mine(answer)]
            ordered = [*mine, *(answer for answer in answers if answer not in mine)]
            block = Block(layer, ordered, self._line, first)
            block.say(question.value.format(hero=hero.name), len(mine))
            block.chosen.connect(self.open_hero)
            blocks.append(block)
        return blocks

    def _mine(self, answer: Answer) -> bool:
        return all(self._state(hero)[1] for hero in answer.heroes)

    # New hero data: the window builds the page again

    def state(self) -> dict:
        return {"search": self.search.text(), "hero": self.hero_id, "trail": self._trail}

    def restore(self, state: dict) -> None:
        self._trail = [hero for hero in state["trail"] if hero in self._heroes]
        if state["hero"] in self._heroes:
            self._go_to(state["hero"])
        self.search.setText(state["search"])

    # Shape

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 360)

    def _room(self) -> int:
        """The width a view has for its parts."""
        return min(self.width() - 2 * page_margin(self.width()) - 12, self._widest)

    @property
    def _widest(self) -> int:
        return VERY_WIDE if self.width() >= VERY_WIDE + 100 else WIDEST

    @property
    def _beside(self) -> bool:
        """Whether the hero has a column of its own, with the answers beside it."""
        return self.width() >= 1500 and self.width() > self.height() * 1.05

    def _answer_room(self) -> int:
        return self._room() - (self._stage_width() + 40 if self._beside else 0)

    def _stage_width(self) -> int:
        return round(min(460, self._room() * 0.26))

    def _arrange(self) -> None:
        """Each window its own: a row of cards or two, lists beside or below each other, the
        hero above the answers or beside them."""
        wide, high = self.width(), self.height()
        now = wide, high, self.font().pointSizeF(), self.views.currentIndex()
        if now == self._form:
            return
        self._form = now
        large = is_large(wide, high)
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        margin, room = page_margin(wide), self._room()
        upright, low = high > wide * 1.05, high < 640
        self._head.layout().setContentsMargins(margin, 6 if low else 14, margin, 8)
        for view in (self.first, self.found, self.page):
            view.outer.setContentsMargins(margin, 6, margin, 14)
            view.column.setMaximumWidth(self._widest)
        self._top.setMaximumWidth(self._widest)
        as_title(self.title, 22 if low or wide < NARROW else 36 if high >= 900 else 28)
        as_title(self.name, 24 if low or wide < NARROW else 36 if high >= 900 else 30)
        view = self.views.currentWidget()
        if view is self.first:
            self._arrange_first(room, high, upright, large)
        elif view is self.found:
            self._place_hits()
        else:
            self._arrange_hero(room, high, upright, low)

    def _arrange_first(self, room: int, high: int, upright: bool, large: bool) -> None:
        least = max(176 if large else 138, self.fontMetrics().averageCharWidth() * 14)
        columns = max(2, min(10, (room + 12) // (least + 12)))
        rows = 2 if upright and columns < 8 else 1
        columns = min(columns, 5) if upright else columns
        many = min(len(self.cards), columns * rows)
        width = (room - 12 * (columns - 1)) / columns
        tall = round(max(150, min(width * 1.42, high * (0.2 if upright else 0.34))))
        for n in range(10):
            self._cards.setColumnStretch(n, int(n < columns))
        for n, card in enumerate(self.cards):
            self._cards.removeWidget(card)
            if n < many:
                card.setFixedHeight(tall)
                self._cards.addWidget(card, n // columns, n % columns)
            card.setVisible(n < many)
        beside = room >= 760
        self._lists.setDirection(QBoxLayout.Direction.LeftToRight if beside
                                 else QBoxLayout.Direction.TopToBottom)
        # As many rows as there is room for, so that a tall window is not half empty.
        row = self.banned.rows[0].sizeHint().height() + 2 if self.banned.rows else 58
        left = high - self._head.sizeHint().height() - rows * (tall + 12) - 7 * self.fontMetrics(
            ).height() - 90
        shown = max(4, min(12, left // row // (1 if beside else 2)))
        for part in (self.banned, self.rising):
            part.show_first(shown)

    def _arrange_hero(self, room: int, high: int, upright: bool, low: bool) -> None:
        beside = self._beside
        self.stage.tall = beside
        self._both.setDirection(QBoxLayout.Direction.LeftToRight if beside
                                else QBoxLayout.Direction.TopToBottom)
        self._both.setSpacing(40 if beside else 12)
        self.stage.air.setVisible(beside)
        self.stage.column.setStretch(0, 0 if beside else 1)
        if beside:
            width = self._stage_width()
            self.stage.setFixedWidth(width)
            self.stage.air.setFixedHeight(round(min(width * 1.1, high * 0.44)))
            self.stage.setMinimumHeight(0)
        else:
            self.stage.setMinimumWidth(0)
            self.stage.setMaximumWidth(16_777_215)
            self.stage.setMinimumHeight(
                round(high * 0.2) if upright else 0 if low else round(high * 0.24))
        self.stage.fit()
        for section in self.sections.values():
            section.fit(self._answer_room())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def fit_density(self) -> None:
        self._form = ()
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.reread()
        self._arrange()
        # Whoever goes through the pages with the arrow keys goes on there.
        if not isinstance(QApplication.focusWidget(), QTabBar):
            self._take_keys.start()


class _List(QFrame):
    """A heading and the first rows of a list; gone while there is nothing in it."""

    chosen = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.title = wrapped(name="sectionTitle")
        self.rows: list[ShareRow] = []
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(2)
        self._column.addWidget(self.title)
        self._column.addStretch(1)

    def show_rows(self, title: str, rows: list[ShareRow]) -> None:
        for row in self.rows:
            self._column.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = rows
        self.title.setText(title)
        for place, row in enumerate(rows, 1):
            self._column.insertWidget(place, row)
            row.clicked.connect(lambda _=False, hero=row.hero_id: self.chosen.emit(hero))
        self.setVisible(bool(rows))

    def show_first(self, number: int) -> None:
        for place, row in enumerate(self.rows):
            row.setVisible(place < number)
