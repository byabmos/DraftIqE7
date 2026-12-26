"""Main window: four pages, a match in their place, profiles, and new hero data while open.

Home, Heroes, Meta and Settings stand behind the tabs. Heroes and Meta hold some pages
each (ui/halves.py). A match is a mode: the tabs go and one page of ui/match.py takes
the whole window. `show_page` finds a page wherever it stands.

To add a screen, write one line where the others are added in `_add_pages`; `add_page`
says what a screen may offer.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7 import edition
from draftiqe7.access.checking import Access, State
from draftiqe7.app_update.service import AppUpdate
from draftiqe7.asking import switch
from draftiqe7.branding import ICON, PRODUCT
from draftiqe7.coach.model import Go
from draftiqe7.db.arena import ArenaRepository
from draftiqe7.db.builds import ImportRepository
from draftiqe7.db.repair import Repair
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileError, ProfileRepository
from draftiqe7.diagnostics import Report
from draftiqe7.draft.rules import current_rules
from draftiqe7.knowledge.book import open_book
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7 import signed_knowledge
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.own_pictures import OwnPictureStore
from draftiqe7.portraits import FOLDER as PORTRAIT_FOLDER
from draftiqe7.portraits import PortraitStore
from draftiqe7.report.file import Category
from draftiqe7.report.shown import Shown
from draftiqe7.roster import Readiness
from draftiqe7.stats import TOP, Measure, Scope, StatsBook, StatsStore
from draftiqe7.tester.questions import Answers
from draftiqe7.ui.access_dialog import AccessDialog
from draftiqe7.ui.app_update import AppUpdatePanel, AppUpdateStrip
from draftiqe7.ui.arena_page import ArenaPage
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.asking_line import TITLE as ASKING_TITLE
from draftiqe7.ui.asking_line import AskingLine
from draftiqe7.ui.care import Care
from draftiqe7.ui.controls import Button, NavBar, Notice, Toast
from draftiqe7.ui.display_section import DisplaySection, apply_display, load_display
from draftiqe7.ui.draft_page import DraftPage
from draftiqe7.ui.everything import look
from draftiqe7.ui.icons import icon
from draftiqe7.ui.gear_repair import RepairStrip
from draftiqe7.ui.halves import Halves
from draftiqe7.ui.heroes_page import HeroesPage
from draftiqe7.ui.home_page import LEFT_FILE, HomePage
from draftiqe7.ui.import_page import ImportPage
from draftiqe7.ui.library_page import LibraryPage
from draftiqe7.ui.library_parts import row_of
from draftiqe7.ui.match import MatchView, Mode
from draftiqe7.ui.meta_page import MetaPage
from draftiqe7.ui.mock_page import MockPage
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.news_page import NewsPage, latest
from draftiqe7.ui.nickname_dialog import NicknameSection
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.profile_stats import ProfileStatsPage
from draftiqe7.ui.renewal import restore, state_of
from draftiqe7.ui.report_dialog import ReportDialog
from draftiqe7.ui.report_dialog import title as report_words
from draftiqe7.ui.report_drafts import for_report
from draftiqe7.ui.roster_page import RosterPage
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.settings_page import ProfileLine, SettingsPage, StatusLine
from draftiqe7.ui.theme import apply_theme, retidy
from draftiqe7.ui.updates_section import UpdatesSection
from draftiqe7.updates.builds import BuildsChannel, base_speeds
from draftiqe7.updates.channel import Channel, Included, Release
from draftiqe7.updates.fingerprint import fingerprint
from draftiqe7.updates.heroes import FIRST_SIZE, HeroChannel
from draftiqe7.updates.service import Updates
from draftiqe7.updates.skilltexts import SkillTexts
from draftiqe7.updates.statistics import StatsChannel
from draftiqe7.updates.warfare import WarfareChannel

NARROWEST = 640  # half of a 1920 screen at 150% scaling
ROOMY = 1000  # from this width on the tabs and the buttons beside them have all their room
LAST_PROFILE = "last_profile_id"
GEOMETRY = "window_geometry"
FIRST_PROFILE_NAME = "My profile"


@dataclass
class _Page:
    name: str
    build: Callable[[], QWidget]
    renew: Callable[[QWidget], object] | None
    widget: QWidget
    holder: Halves | MatchView | None  # None: it stands behind a tab of its own


class MainWindow(QMainWindow):
    def __init__(
        self,
        connection: sqlite3.Connection,
        catalog: HeroCatalog,
        directory: Path | None = None,
        previous_session_crashed: bool = False,
        data_problem: str | None = None,
        make_updates: Callable[..., Updates] = Updates,
    ):
        super().__init__()
        # What the screens are made from. The first three are new after an update.
        self.catalog = catalog
        self.pictures: HeroPictures | None = None  # small faces, shared by all screens
        self.art: ArtLoader | None = None
        self._directory = directory
        self._previous_session_crashed = previous_session_crashed
        self.setWindowTitle(PRODUCT)
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1260, 760)
        self._repo = ProfileRepository(connection)
        self.settings = AppSettings(connection)
        self._connection = connection
        self.shown = Shown(directory)  # what the app had suggested in the last drafts
        self._shown_profile: int | None = None

        apply_theme(QApplication.instance())
        apply_display(QApplication.instance(), load_display(self.settings))

        # Above only while there is more than one; new ones are made in Settings.
        self.profiles = QComboBox()
        self.profiles.setMinimumWidth(150)
        self.profiles.setAccessibleName("Profile")
        self.profiles.currentIndexChanged.connect(self._show_selected)
        self.profile_line = ProfileLine()
        self.profile_line.new.clicked.connect(self._ask_new)
        self.profile_line.rename.clicked.connect(self._ask_rename)
        self.delete_button = self.profile_line.delete
        self.delete_button.clicked.connect(self._ask_delete)

        brand = QWidget()
        marks = QHBoxLayout(brand)
        marks.setContentsMargins(12, 0, 18, 4)
        marks.setSpacing(8)
        mark = QLabel()
        mark.setPixmap(QIcon(str(ICON)).pixmap(34, 34))
        mark.setAccessibleName(f"{PRODUCT} logo")
        marks.addWidget(mark)
        marks.addWidget(QLabel(PRODUCT, objectName="appTitle"))

        self.start_button = Button("", objectName="primary")
        self.start_button.clicked.connect(self._start_match)
        self.report_button = Button(icon("report"), "", objectName="tool")
        self.report_button.clicked.connect(lambda: self.open_report())
        self.testing = directory is not None and edition.is_tester()  # testers are asked, too
        report_title = report_words()
        self.report_button.setToolTip(report_title)
        self.report_button.setAccessibleName(report_title)
        self.report_button.setVisible(directory is not None)
        self._access = Access(directory) if directory is not None else None
        # A click here leaves the keys where they were, for example in a name being typed.
        for control in (self.start_button, self.profiles, self.report_button):
            control.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        tools = QWidget()
        bar = QHBoxLayout(tools)
        bar.setContentsMargins(0, 0, 12, 4)
        bar.setSpacing(8)
        for control in (self.start_button, self.profiles, self.report_button):
            bar.addWidget(control)

        self.data_notice = Notice()
        self.collect_button = Button(
            icon("import", "on_accent"), f"Collect hero data ({FIRST_SIZE})", objectName="primary")
        self.collect_button.clicked.connect(self._collect)
        self.pack_button = Button("Import a data pack…")
        self.pack_button.clicked.connect(self._ask_pack)
        self.offer = QWidget()  # what to do when there is no hero data yet
        choices = QHBoxLayout(self.offer)
        choices.setContentsMargins(0, 0, 0, 0)
        for button in (self.collect_button, self.pack_button):
            choices.addWidget(button)
        choices.addStretch()

        self.crash_notice = Notice(
            f"The app did not close normally last time. You can use {report_title} to "
            "save the details.", "warning")
        self.crash_notice.setVisible(previous_session_crashed)

        self.portraits = (OwnPictureStore(directory, directory / PORTRAIT_FOLDER) if directory
                          else PortraitStore(None))
        self.art = ArtLoader(self.portraits, self)
        self.tabs = tabs = QTabWidget(objectName="pages")
        tabs.setTabBar(NavBar())
        tabs.setCornerWidget(brand, Qt.Corner.TopLeftCorner)
        tabs.setCornerWidget(tools, Qt.Corner.TopRightCorner)
        self._pages: list[_Page] = []
        self.stats_book = StatsBook(StatsStore(directory)) if directory else None
        self._open_book()
        self.updates: Updates | None = None
        if directory is not None:
            self.updates = make_updates(
                directory, self._channels(directory), self.settings, busy=self._busy,
                fingerprint=lambda: fingerprint(connection), use=self._use, parent=self)
        self._brand, self._tools = brand, tools
        self._tools_above = False  # in a narrow window they have a line of their own
        self._word = brand.findChild(QLabel, "appTitle")
        self.toast = Toast(self)
        self.heroes, self.meta = Halves("Heroes", switch=False), Halves("Meta")
        self.match = MatchView(lambda: self.draft_page, lambda: self.mock_page,
                               lambda: self.arena_page)
        self.match.left.connect(self._leave_match)
        report = Button(icon("report"), "", objectName="tool")  # with the match in its picture
        report.setToolTip(report_title)
        report.setAccessibleName(report_title)
        report.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        report.setVisible(directory is not None)
        report.clicked.connect(lambda: self.open_report())
        self.match.bar.addWidget(report)
        self.settings_page: SettingsPage | None = None
        self.home: HomePage | None = None
        self.care: Care | None = None  # first steps, backup and the like
        self._ahead = QTimer(self, interval=40)
        self._ahead.timeout.connect(self._get_ready)
        self.app_update: AppUpdate | None = None  # new versions of the app itself
        self.news_page: NewsPage | None = None
        self._add_pages()

        central = QWidget(objectName="root")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(0)
        self.strips = QWidget()  # what the window itself has to say, never during a match
        said = QVBoxLayout(self.strips)
        said.setContentsMargins(0, 0, 0, 0)
        said.setSpacing(10)
        self._said = [self.data_notice, self.offer, self.crash_notice]
        if self.app_update is not None:
            self._said.append(AppUpdateStrip(self.app_update))
        if self.care is not None:
            self._said.append(self.care.guide)
        self.repair_strip: RepairStrip | None = None  # offered once after an update
        if directory is not None:
            self.repair_strip = RepairStrip(connection, directory, lambda: self.catalog)
            self.repair_strip.changed.connect(self._show_selected)
            self._said.append(self.repair_strip)
        for strip in self._said:
            said.addWidget(strip)
        layout.addWidget(self.strips)
        self.body = QStackedWidget()  # the four pages, or a match
        self.body.addWidget(tabs)
        self.body.addWidget(self.match)
        layout.addWidget(self.body, 1)
        self._layout = layout
        self.stack = QStackedWidget()  # all of it; the startup guide takes its place
        self.stack.addWidget(central)
        if self.care is not None:
            self.stack.addWidget(self.care.start)
            self.stack.addWidget(self.care.notes)
        self.setCentralWidget(self.stack)
        self._say_data(data_problem)
        tabs.currentChanged.connect(lambda _: self._moved())
        # Screens rearrange themselves for a new shape; a compact density is applied after.
        self._tidy = QTimer(self, singleShot=True, interval=0)
        self._tidy.timeout.connect(lambda: retidy(self))
        for half in (self.heroes, self.meta):
            half.changed.connect(self._moved)
        if self.updates is not None:
            self.updates.said.connect(self.toast.say)
            self.updates.changed.connect(self._show_attention)
            self._show_attention()

        if not self._repo.list():
            self._repo.create(FIRST_PROFILE_NAME)
        last = self.settings.get(LAST_PROFILE)
        self._reload_profiles(int(last) if last and last.isdigit() else None)
        tabs.setCurrentWidget(self.home)
        self._fit_least_width()
        geometry = self.settings.get(GEOMETRY)
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))

    # Screens

    def _add_pages(self) -> None:
        """One line for each screen. The Roster is first: it makes the faces all share."""
        self.tabs.addTab(self.heroes, "Heroes")
        self.tabs.addTab(self.meta, "Meta")
        self.add_page("Roster", self._roster_page, holder=self.heroes)
        self.heroes.show_page(self.add_page("Heroes", self._heroes_page, holder=self.heroes))
        self.add_page("Import", self._import_page, holder=self.heroes)
        self.add_page("Draft", self._draft_page, holder=self.match)
        self.add_page("Mock Battle", self._mock_page, holder=self.match)
        self.add_page("Arena", self._arena_page, holder=self.match)
        self.add_page("Overview", self._meta_page, holder=self.meta)
        if self.stats_book is not None:
            self.add_page("Statistics", self._stats_page, holder=self.meta)
        self.add_page("Library", self._library_page, holder=self.meta)
        if not self.testing:  # testers are asked something there
            self.meta.set_apart("Library")  # it opens from a hero, or for the review
        self.add_page("Home", self._home_page, place=0)
        if self.updates is not None:
            self.settings_page = self.add_page("Settings", SettingsPage, renew=lambda page: None)
            self._add_settings()
        if self._directory is not None:  # without a data folder no notices are kept
            self.add_page("News", self._news_page, holder=self.meta)
            self.tabs.currentChanged.connect(lambda _: self._say_news())
            self._say_news()
        if self.updates is not None and self._directory is not None:
            self.updates.changed.connect(lambda: self._say_news(read=True))
    def _add_settings(self) -> None:
        """The lines, and below them everything that is seldom needed. Nothing is only here
        by accident: docs/design/redesign.md, section 1, says where each part of it went."""
        settings = self.settings_page
        settings.add_line("Profile", self.profile_line)

        self.updates_section = UpdatesSection(self.updates)
        self.status_line = StatusLine(self.updates)
        self.status_line.look.clicked.connect(self.updates_section.ask_check)
        self.status_line.more.clicked.connect(self.show_updates)
        settings.add_line("Game data", self.status_line)
        self.care = Care(self)  # the lines for the backup and the startup guide, and more

        display = DisplaySection(self.settings, self._repo,
                                 busy=lambda: bool(self.draft_page.draft.actions))
        display.restored.connect(self._filters_cleared)
        settings.add_line("Movement", display.movement)
        report = settings.add_button_line(
            "report", "Something wrong, or an idea?",
            "You read the report before you pass it on.", report_words())
        report.clicked.connect(lambda: self.open_report())
        self.asking_line = AskingLine(self.settings, self._ask_changed)
        settings.add_line(ASKING_TITLE, self.asking_line)
        if self.testing:
            settings.add_button_line(
                "question", "Questions for you", "Short ones about heroes. Skip any you like.",
                "Answer some").clicked.connect(lambda: self._go(Go.REVIEW))

        settings.add_section(
            "Updates", self.updates_section,
            "Sources, older data, a data pack, new versions, the update log and the trial.")
        settings.add_section("Display", display, "Room between things, and the defaults.")
        settings.add_section(
            "Nicknames", NicknameSection(lambda: self.draft_page.edit_nicknames()),
            "Your own names for heroes.")
        if not self.testing:
            settings.add_section("Check entries", self._review_section(),
                                 "Counters and synergies that wait for your word.")
        self.care.add_sections()
        if self._access and self._access.check().state != State.NOT_SET_UP:
            self.access_button = Button(icon("lock"), "Access key")
            self.access_button.clicked.connect(
                lambda: AccessDialog(self._access, parent=self).exec())
            settings.add_section("Access key", self.access_button, "What opens this app.")
        self.app_update = AppUpdate(
            self._directory, self._connection, self.settings, parent=self,
            in_draft=lambda: bool(self.draft_page.draft.actions),
            prepare=lambda: self.care.prepare())
        self.app_update.leave.connect(self.close)
        self.app_panel = AppUpdatePanel(self.app_update)
        self.updates_section.add(self.app_panel)

    def _review_section(self) -> QWidget:
        """The way to the review in the library; it is work for the owner, not for a match."""
        button = Button("Open the review")
        button.clicked.connect(lambda: self._go(Go.REVIEW))
        return row_of(button)

    def add_page(self, name: str, build: Callable[[], QWidget],
                 renew: Callable[[QWidget], object] | None = None, place: int = -1,
                 holder: Halves | MatchView | None = None) -> QWidget:
        """Add a screen: behind a new tab, or into the page or the mode that holds it.

        build makes it from `self.catalog`, `self.pictures`, `self.art` and so on, read at that
        moment: after an update of the hero data it is called again, and the new screen takes
        the place of the old one. A screen that can take new data itself, or needs none, is
        given with renew instead, which is called with the screen.

        A screen that shows something of the profile has `load(profile_id)`, which only
        reads, and `show_profile(profile_id, loaded)`. One that is built again may have
        `state()` and `restore(state)` for what the player has typed.
        """
        widget = build()
        self._pages.append(_Page(name, build, renew, widget, holder))
        if holder is None:
            self.tabs.insertTab(place, widget, name)
        else:
            holder.put(name, widget)
        return widget

    # Going from one to another

    def show_page(self, widget: QWidget) -> None:
        """Bring any screen into view, wherever it stands."""
        holder = next((page.holder for page in self._pages if page.widget is widget), None)
        if holder is self.match:
            changed = self.shown_page() is not widget
            self.match.show_page(widget)
            self.strips.hide()
            self.body.setCurrentWidget(self.match)
            if changed:
                self._moved()
            return
        self.match.mode = None
        self.strips.show()
        self.body.setCurrentWidget(self.tabs)
        if holder is not None:
            holder.show_page(widget)
        self.tabs.setCurrentWidget(holder or widget)

    def shown_page(self) -> QWidget:
        """The screen in view: not the tab that holds it, but itself."""
        shown = self.body.currentWidget()
        if shown is self.tabs:
            shown = self.tabs.currentWidget()
        return shown.pages.currentWidget() if isinstance(shown, Halves | MatchView) else shown

    def every_page(self) -> list[tuple[str, QWidget]]:
        """All screens with their names, for whoever has to look at each."""
        return [(page.name, page.widget) for page in self._pages]

    def _moved(self) -> None:
        shown = self.shown_page()
        used = QApplication.focusWidget()
        if used is not None and used.objectName() == "switch" and not used.isDown():
            shown.setFocus()  # Qt gave the keys to the switch only because it comes first
        if self.care is None or not self.care.touring:  # the tour lies above it
            reveal(shown)
        self._tidy.start()
        self._fit_header()
        if self.care is not None:
            self.care.moved()

    def play(self, mode: Mode, after: Callable[[], None] | None = None) -> None:
        """A match in this mode, or back to the one that is open."""
        if self.match.enter(mode, after):
            self.show_page(self.match.pages.currentWidget())
        elif self.home is not None:
            self.home.refresh()

    def _leave_match(self) -> None:
        self.show_page(self.home)
        self.home.refresh()
        if self.care is not None:
            self.care.moved()

    def _start_match(self) -> None:
        """The gold button above the other pages: the same as the one on Home."""
        if self.home.mode is None:
            self.show_page(self.home)
        self.home.start()

    @property
    def speaking(self) -> bool:
        """The window itself has something to say; then Home does not remind of more."""
        return any(not strip.isHidden() for strip in self._said)

    def _home_page(self) -> HomePage:
        page = HomePage(self)
        page.play.connect(self.play)
        page.heroes_wanted.connect(lambda: self.show_page(self.heroes_page))
        page.updates_wanted.connect(self.show_updates)
        page.guide_wanted.connect(lambda: self.care.continue_guide())
        page.history_wanted.connect(self._open_history)
        self.home = page
        return page

    def _open_history(self, chosen: int | None) -> None:
        self.draft_page.practice.stop(follow=False)
        if self.draft_page.open_history(chosen):
            self.show_page(self.draft_page)  # an earlier draft is being corrected
        else:
            self.home.refresh()

    def _filters_cleared(self) -> None:
        """The screens that remember filters read them anew."""
        for page in (self.roster_page, self.heroes_page, self.library_page,
                     getattr(self, "stats_page", None)):
            if page is not None and self._shown_profile is not None:
                page.show_profile(self._shown_profile, page.load(self._shown_profile))

    def _roster_page(self) -> RosterPage:
        page = RosterPage(self._repo, self.catalog, self.portraits, settings=self.settings,
                          imports=ImportRepository(self._connection), stats=self.stats_book)
        self.pictures = page.pictures
        page.changed.connect(lambda: self.draft_page.roster_changed())
        page.changed.connect(lambda: self.library_page.roster_changed())
        page.changed.connect(lambda: self.heroes_page.outdated())
        page.pictures_wanted.connect(lambda: self._other_heroes(self.heroes_page, page))
        self.roster_page = page
        return page

    def _heroes_page(self) -> HeroesPage:
        page = HeroesPage(self._repo, self.catalog, self.portraits, self.pictures, self.art,
                          settings=self.settings, imports=ImportRepository(self._connection),
                          stats=self.stats_book)
        page.changed.connect(lambda: self.draft_page.roster_changed())
        page.changed.connect(lambda: self.library_page.roster_changed())
        page.changed.connect(lambda: self.roster_page.outdated())
        page.names_changed.connect(lambda: self.draft_page._read_preferences())
        page.kept.connect(self.toast.say)
        page.gold_changed.connect(lambda: self._fit_header())
        page.list_wanted.connect(lambda: self._other_heroes(self.roster_page, page))
        page.import_wanted.connect(self._to_import)
        page.meta_wanted.connect(self._to_library)
        self.heroes_page = page
        return page

    def _other_heroes(self, page: HeroesPage | RosterPage, before: QWidget) -> None:
        """Pictures and list show the same heroes: what was typed goes along."""
        page.show_profile(self._shown_profile)
        page.search.setText(before.search.text())
        self.show_page(page)
        page.search.setFocus()

    def _to_import(self, file: Path | None) -> None:
        """The file saved anew is read at once; else the player chooses one there."""
        self.show_page(self.import_page)
        if file is not None and not self.import_page.checking:
            self.import_page.open(file)

    def _to_library(self, hero_id: str) -> None:
        self.show_page(self.library_page)
        self.library_page.open_hero(hero_id)

    def _draft_page(self) -> DraftPage:
        page = DraftPage(
            self._repo, DraftRepository(self._connection), self.catalog, self.pictures, self.art,
            book=self.book, stats=self.stats_book, settings=self.settings, shown=self.shown)
        if self._directory is not None:
            page.report = lambda number: self.open_report(draft=number)
        page.asks = lambda: self._asking(switch.asks_today)
        page.asks_later = lambda: self._asking(switch.is_on)
        page.stop_asking = lambda: save_quietly(lambda: switch.enough(self.settings))
        page.live.hear = lambda: self._asking(
            lambda settings: switch.is_on(settings) and not settings.get(switch.SAID))
        page.live.heard = lambda: save_quietly(lambda: self.settings.set(switch.SAID, "1"))
        page.kept.connect(self.toast.say)
        page.go.connect(self._go)
        page.league_chosen.connect(self._show_league)
        self.draft_page = page
        if self.updates is not None:  # then the channels are there
            page.warfare_rules = self.warfare_channel.current
        return page

    def _ask_changed(self) -> None:
        self.draft_page.live.refresh()
        self.home.refresh()

    def _asking(self, question: Callable[[AppSettings], bool]) -> bool:
        """Whether to ask the player for reasons. What cannot be read asks nothing."""
        try:
            return question(self.settings)
        except sqlite3.Error:
            return False

    def _mock_page(self) -> MockPage:
        page = MockPage(DraftRepository(self._connection), self.settings, self.catalog,
                        self.pictures, lambda: self.draft_page)
        page.draft_wanted.connect(lambda: self.show_page(self.draft_page))
        page.wanted.connect(self._round_ended)
        self.draft_page.kept.connect(page.round_ended)
        self.mock_page = page
        return page

    def _round_ended(self) -> None:
        """On to the next round, unless the player has left the match meanwhile."""
        if self.match.mode is Mode.MOCK_BATTLE:
            self.show_page(self.mock_page)

    def _arena_page(self) -> ArenaPage:
        page = ArenaPage(self._repo, ArenaRepository(self._connection), self.settings,
                         self.catalog, self.pictures, self.art, lambda: self.draft_page._coach)
        page.roster_wanted.connect(lambda: self.show_page(self.heroes_page))
        self.arena_page = page
        return page

    def _stats_page(self) -> ProfileStatsPage:
        page = ProfileStatsPage(self.settings, self.stats_book, self.catalog, self.pictures,
                                self.art)
        page.update_wanted.connect(self.show_updates)
        page.hero_wanted.connect(self._open_hero)
        page.rank_changed.connect(lambda _: self.draft_page.advice_changed())
        self.stats_page = page
        return page

    def _meta_page(self) -> MetaPage:
        page = MetaPage(self._repo, self.settings, self.stats_book, self.catalog, self.pictures,
                        self.art, self.book, lambda: self.home.league_menu())
        page.statistics_wanted.connect(self._open_statistics)
        page.library_wanted.connect(self._open_library)
        page.review_wanted.connect(self._open_review)
        page.update_wanted.connect(self.show_updates)
        self.meta_page = page
        return page

    def _open_statistics(self, hero: str | None) -> None:
        if self.stats_book is not None:
            self.show_page(self.stats_page)
            self.stats_page.show_hero(hero)

    def _open_library(self, hero: str | None) -> None:
        self.show_page(self.library_page)
        self.library_page.open_view("heroes" if hero else "changes")
        if hero:
            self.library_page.open_hero(hero)

    def _open_review(self, hero: str) -> None:
        self.show_page(self.library_page)
        self.library_page.open_review(hero)

    def _open_hero(self, hero: str) -> None:
        """From the figures back to who beats the hero."""
        self.show_page(self.meta_page)
        self.meta_page.open_hero(hero)

    def _show_league(self) -> None:
        """Chosen on the draft screen: Statistics shows the same."""
        if self.stats_book is not None and self._shown_profile is not None:
            self.stats_page.show_profile(
                self._shown_profile, self.stats_page.load(self._shown_profile))

    def _open_book(self) -> None:
        """The counters and synergies, checked against the hero data in use. A file the
        owner has signed takes the place of the app's own while it is the newer one."""
        signed, problem = (signed_knowledge.in_use(self._directory) if self._directory
                           else (None, None))
        newer = {"path": signed.path} if signed else {}
        self.book, self._book_problem = open_book(self.catalog, self._directory, **newer)
        if problem:
            self._book_problem = " ".join(filter(None, (self._book_problem, problem)))

    def _news_page(self) -> NewsPage:
        page = NewsPage(self._directory, self._repo, self.catalog, self.pictures, self.settings,
                        self.app_update)
        self.news_page = page
        return page

    def _say_news(self, read: bool = False) -> None:
        """One line on Home while something new concerns the player's drafts."""
        if read:
            self.news_page.refresh()
        self.home.set_news(latest(self.settings), lambda: self.show_page(self.news_page))

    def _library_page(self) -> LibraryPage:
        page = LibraryPage(self._repo, self.catalog, self.pictures, self.art, self.book,
                           self._book_problem, self.settings.get, self.settings.set,
                           answers=Answers(self._directory) if self.testing else None,
                           stats=lambda: self.stats_book)
        if page.questions is not None:
            page.questions.file_wanted.connect(self.save_everything)
            page.questions.ask_wanted.connect(
                lambda: self.open_report(category=Category.QUESTION))
        page.kept.connect(self.toast.say)
        page.book_changed.connect(self._take_book)
        page.views.currentChanged.connect(lambda _: self._fit_header())
        self.library_page = page
        return page

    def _take_book(self, book) -> None:
        """The owner has decided about an entry."""
        self.book = book
        self.draft_page.use_book(book)
        self.meta_page.use_book(book)

    def _import_page(self) -> ImportPage:
        page = ImportPage(self._repo, ImportRepository(self._connection), self.catalog,
                          stats=self.stats_book, settings=self.settings,
                          repair=Repair(self._connection))
        page.kept.connect(self.toast.say)
        page.changed.connect(self._show_selected)
        page.left.connect(lambda: self.show_page(self.heroes_page))
        self.import_page = page
        return page

    def _go(self, where: Go) -> None:
        """From a remark in the advice to the place where something can be done about it."""
        if where is Go.DATA:
            if self.updates is not None:
                self.show_updates()
            return
        self.show_page({Go.REVIEW: self.library_page, Go.ROSTER: self.heroes_page,
                        Go.STATISTICS: self.stats_page}[where])
        if where is Go.REVIEW:
            self.library_page.open_review()

    # Updates

    def _channels(self, directory: Path) -> list[Channel]:
        """The seven kinds of game data. Signed files take the place of their `Included` once
        they can be updated."""
        rules = current_rules()
        self.hero_channel = HeroChannel(directory, self.catalog)
        self.stats_channel = StatsChannel(
            directory, lambda: frozenset(hero.id for hero in self.catalog.heroes),
            self.stats_book)
        self.builds_channel = BuildsChannel(
            directory, lambda: base_speeds(self.catalog), self.stats_book,
            lambda: self.draft_page.own_league)
        self.skill_texts = SkillTexts(
            directory, lambda: self.catalog, self._whose_skills_first,
            lambda: self.updates is not None and self.updates.reads_texts, parent=self)
        self.warfare_channel = WarfareChannel(directory)  # follows the hero data's notices
        return [
            self.hero_channel,
            self.skill_texts,
            self.stats_channel,
            self.builds_channel,
            self.warfare_channel,
            Included("rules", "Draft rules", Release(
                rules.version, None, "Reviewed by the owner", f"{len(rules.rules)} rules"),
                "Comes with the app. Changes need the owner's review"),
            Included("knowledge", "Counters and synergies", self._book_release(),
                     "Comes with the app. An entry counts once you have approved it"),
        ]

    def _whose_skills_first(self) -> tuple[list[str], list[str]]:
        """The heroes with gear of the profile in use, and all by how often they are picked."""
        try:
            roster = self._repo.roster(self.current_profile_id())
        except (sqlite3.Error, TypeError):
            roster = {}
        mine = [hero for hero, entry in roster.items()
                if entry.readiness in (Readiness.READY, Readiness.BUILT)]
        for group in filter(None, (self.draft_page.own_league, TOP)):
            if found := self.stats_book.ranking(Measure.PICK, Scope(group)):
                order = {entry.hero: place for place, entry in enumerate(found)}
                mine.sort(key=lambda hero: order.get(hero, len(order)))
                return mine, list(order)
        return mine, []

    def _book_release(self) -> Release | None:
        entries = self.book.entries
        if not entries:
            return None
        newest = max(entry.checked_on for entry in entries)
        return Release(newest.isoformat(), newest, "Our own texts, each with its sources",
                       f"{len(entries)} entries")

    def start_updates(self) -> None:
        """Begin checking by itself. Not done by the constructor, so that no test and no
        failed start ever uses the network."""
        if self.updates is not None:
            self.updates.start()
            self.skill_texts.ready.connect(self.updates.take_texts)
            self.skill_texts.changed.connect(self.updates.changed)
            self.skill_texts.start()
        if self.app_update is not None:
            self.app_update.start()
        self._ahead.start()
        self.draft_page.tidy_shown()

    def _get_ready(self) -> None:
        """Read the skills for the first advice, a little at a time. Whoever is quicker waits
        only for what is still missing."""
        if not self.draft_page.read_ahead(0.008):
            self._ahead.stop()

    def _busy(self) -> bool:
        """New data must not come into a draft, nor under an open question or list."""
        return bool(self.draft_page.draft.actions or self.draft_page.practice.on
                    or self.import_page.checking
                    or self.library_page.reviewing or QApplication.activeModalWidget()
                    or QApplication.activePopupWidget())

    def _use(self, channel: Channel) -> None:
        if channel is self.hero_channel:
            self.use_catalog(channel.catalog)
        elif channel is self.stats_channel:
            self.stats_page.refresh()
            self.meta_page.refresh()
            self.library_page.renew_questions()  # with the heroes that are picked now
            self.draft_page.use_statistics(self.stats_book)
        elif channel is self.builds_channel:
            self.draft_page.use_statistics(self.stats_book)
        elif channel is self.warfare_channel:
            self.draft_page.refresh()

    def use_catalog(self, catalog: HeroCatalog) -> None:
        """Show new hero data everywhere, without a restart and without writing anything."""
        self.catalog = catalog
        old_art, self.art = self.art, ArtLoader(self.portraits, self)
        self._open_book()
        chosen, focus = self.tabs.currentIndex(), QApplication.focusWidget()
        focus_on_tabs = focus is self.tabs.tabBar()
        self.tabs.blockSignals(True)
        self.tabs.setUpdatesEnabled(False)
        try:
            for page in self._pages:
                if page.renew is not None:
                    page.renew(page.widget)
                else:
                    self._rebuild(page)
            self.tabs.setCurrentIndex(chosen)
        finally:
            self.tabs.setUpdatesEnabled(True)
            self.tabs.blockSignals(False)
        if focus_on_tabs:
            self.tabs.tabBar().setFocus()
        old_art.finish()
        old_art.deleteLater()
        self._say_data(None)
        retidy(self)  # the screens made anew, in a compact density
        if self.care is not None:
            self.care.catalog_changed()
        self._fit_least_width()

    def _rebuild(self, page: _Page) -> None:
        old, state = page.widget, state_of(page.widget)
        page.widget = page.build()
        if hasattr(page.widget, "show_profile") and self._shown_profile is not None:
            page.widget.show_profile(self._shown_profile, page.widget.load(self._shown_profile))
        if page.holder is not None:
            page.holder.replace(old, page.widget)
        else:
            place, shown = self.tabs.indexOf(old), self.tabs.currentWidget() is old
            self.tabs.removeTab(place)
            self.tabs.insertTab(place, page.widget, page.name)
            if shown:
                self.tabs.setCurrentIndex(place)
        restore(page.widget, state)
        old.deleteLater()

    def _say_data(self, problem: str | None) -> None:
        catalog, notices = self.catalog, []
        if not catalog.heroes:
            notices.append(
                f"No hero data is installed yet. The app can collect it now: {FIRST_SIZE}, once. "
                "On another PC of your household it can also come from a data pack. "
                "Your saved choices are kept.")
        elif not catalog.data_ready:
            notices.append(
                "Hero data is not ready. These are invented sample heroes for testing, "
                "not Epic Seven data.")
        if problem:
            notices.append(
                "The newest hero data was refused"
                + (f", so {catalog.data_version} is in use" if catalog.heroes else "")
                + f". Reason: {problem}.")
        if notices:
            self.data_notice.say(" ".join(notices), "warning" if problem else "info")
        self.data_notice.setVisible(bool(notices))
        self._show_offer()

    def _show_offer(self) -> None:
        self.offer.setVisible(not self.catalog.heroes and self.updates is not None
                              and self.updates.running is None)

    def _show_attention(self) -> None:
        """A mark on the settings while an update has a problem, wherever the player is."""
        place = self.tabs.indexOf(self.settings_page)
        if self.home is not None and self._shown_profile is not None:
            self.home._remind()
        failing = [channel.name for channel in self.updates.channels
                   if self.updates.of(channel).problem]
        self.tabs.setTabIcon(place, icon("report", "accent") if failing else QIcon())
        self.tabs.setTabToolTip(
            place, f"Not updated: {', '.join(failing)}. See Settings." if failing else "")
        self._show_offer()
        self._fit_header()

    def show_updates(self) -> None:
        self.show_page(self.settings_page)
        self.settings_page.show_section("Updates")

    def _collect(self) -> None:
        self.show_updates()  # it shows how far the work is, and how to stop it
        self.updates_section.collect()

    def _ask_pack(self) -> None:
        self.show_updates()
        self.updates_section.ask_pack()

    # Problem reports

    def screenshot(self) -> QPixmap:
        """A picture of this window only, with the player's own words painted over."""
        picture = self.grab()
        painter = QPainter(picture)
        folder = [self.app_panel.named] if self.app_update is not None else []
        for private in (self.profiles, self.profile_line.name, self.draft_page.note,
                        self.draft_page.live.card.words,
                        *self.library_page.private(), *self.heroes_page.private(), *folder):
            if private.isVisibleTo(self):
                corner = private.mapTo(self, QPoint(0, 0))
                painter.fillRect(QRect(corner, private.size()), QColor("#808080"))
        painter.end()
        return picture

    def _about_the_app(self) -> Report:
        try:
            names = [profile.name for profile in self._repo.list()]
        except sqlite3.Error:
            names = [self.profiles.itemText(i) for i in range(self.profiles.count())]
        return Report(self._directory, self.catalog, names, self._previous_session_crashed)

    def report_dialog(self, category: Category = Category.BUG,
                      draft: int | None = None) -> ReportDialog:
        """`draft`: the number of an earlier one it is about."""
        picture = self.screenshot()
        return ReportDialog(
            self._about_the_app(), picture, *for_report(self, draft), category, draft,
            more=self._asking(switch.is_on) and draft is None and bool(look(self)),
            parent=QApplication.activeModalWidget() or self)

    def save_everything(self) -> None:
        """One file with every draft since the last one, and all answers."""
        found = look(self)
        if not found:
            self.toast.say("There is nothing new to hand on")
            return
        report = self._about_the_app()
        dialog = ReportDialog(report, bundle=found.writer(report), parent=self)
        dialog.exec()
        if dialog.saved is not None:
            save(self, found.put_away)
            save_quietly(lambda: self.settings.set(LEFT_FILE, ""))  # it may remind again
            self.home.refresh()

    def open_report(self, category: Category = Category.BUG, draft: int | None = None) -> bool:
        """Whether a file was saved."""
        try:
            dialog = self.report_dialog(category, draft)
            dialog.exec()
            if dialog.everything:
                self.save_everything()
            return dialog.saved is not None
        except Exception as error:  # never show unfiltered details instead
            logging.getLogger(LOGGER_NAME).error("The report could not be made", exc_info=True)
            QMessageBox.warning(
                self, self.windowTitle(), f"The report could not be made ({type(error).__name__})."
            )
            return False

    # Profiles

    def current_profile_id(self) -> int:
        return self.profiles.currentData()

    def _reload_profiles(self, select: int | None) -> None:
        self.profiles.blockSignals(True)
        self.profiles.clear()
        for profile in self._repo.list():
            self.profiles.addItem(profile.name, profile.id)
        self.profiles.setCurrentIndex(max(self.profiles.findData(select), 0))
        self.profiles.blockSignals(False)
        self.profiles.setVisible(self.profiles.count() > 1)
        self._show_selected()

    def _go_back_to_shown(self) -> None:
        self.profiles.blockSignals(True)
        self.profiles.setCurrentIndex(self.profiles.findData(self._shown_profile))
        self.profiles.blockSignals(False)

    def _show_selected(self) -> None:
        profile_id = self.current_profile_id()
        if (self.profiles.findData(self._shown_profile) >= 0
                and profile_id != self._shown_profile and not self.draft_page.ready_to_leave()):
            self._go_back_to_shown()
            return
        try:
            # Read all screens before changing any, so they never disagree.
            loaded = [(page.widget, page.widget.load(profile_id)) for page in self._pages
                      if hasattr(page.widget, "show_profile")]
        except sqlite3.Error as error:
            if self._shown_profile is None:
                raise  # still starting up: the startup message handles it
            self._go_back_to_shown()
            QMessageBox.warning(self, self.windowTitle(), f"Could not open that profile.\n\n{error}")
            return
        for screen, content in loaded:
            screen.show_profile(profile_id, content)
        self._shown_profile = profile_id
        if self.news_page is not None:
            self._say_news()  # which heroes are the player's own has changed
        self.profile_line.show_name(self.profiles.currentText(), self.profiles.count())
        self._fit_header()
        if self.repair_strip is not None:
            self.repair_strip.show_profile(profile_id)
        save_quietly(lambda: self.settings.set(LAST_PROFILE, str(profile_id)))

    def create_profile(self, name: str) -> None:
        self._reload_profiles(self._repo.create(name).id)

    def rename_profile(self, name: str) -> None:
        profile_id = self.current_profile_id()
        self._repo.rename(profile_id, name)
        self._reload_profiles(profile_id)

    def delete_profile(self) -> None:
        if self.profiles.count() > 1:
            self._repo.delete(self.current_profile_id())
            self._reload_profiles(None)
            self.draft_page.tidy_shown()

    def _ask_name(self, title: str, current: str, action) -> None:
        name, accepted = QInputDialog.getText(self, title, "Profile name:", text=current)
        if accepted:
            try:
                action(name)
            except ProfileError as error:  # for example an empty or duplicate name
                QMessageBox.warning(self, title, str(error))
            except sqlite3.Error:
                save(self, lambda: action(name))  # try once more, and report a failure

    def _ask_new(self):
        before = self._shown_profile
        self._ask_name("New profile", "", self.create_profile)
        if self.care is not None and self._shown_profile != before:
            self.care.start_first()

    def _ask_rename(self):
        self._ask_name("Rename profile", self.profiles.currentText(), self.rename_profile)

    def _ask_delete(self):
        answer = QMessageBox.question(
            self,
            "Delete profile",
            f"Delete '{self.profiles.currentText()}' with its roster, playstyles, drafts and "
            "Arena results? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            save(self, self.delete_profile)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_header()
        if hasattr(self, "_tidy"):
            self._tidy.start()
            if self.care is not None:
                self.care.tour.fit()

    def focusNextPrevChild(self, forward: bool) -> bool:
        """During the tour Tab stays with what is lit."""
        if self.care is not None and self.care.touring:
            return self.care.tour.move_focus(forward)
        return super().focusNextPrevChild(forward)

    def _fit_least_width(self) -> None:
        """As narrow as NARROWEST, unless large text makes a screen need more."""
        widest = max(page.widget.minimumSizeHint().width() for page in self._pages)
        sides = self._layout.contentsMargins()
        self.setMinimumWidth(max(NARROWEST, widest + sides.left() + sides.right()))

    def _place_tools(self) -> None:
        """Beside the tabs where all fit; else on a line of their own above them."""
        bar = self.tabs.tabBar()
        above = self.width() < self._tools.sizeHint().width() + bar.least_width() + 76
        if above == self._tools_above:
            return
        self._tools_above = above
        if above:
            self.tabs.setCornerWidget(None, Qt.Corner.TopRightCorner)  # no room kept for it
            self._layout.insertWidget(self._layout.indexOf(self.tabs), self._tools, 0,
                                      Qt.AlignmentFlag.AlignRight)
        else:
            self.tabs.setCornerWidget(self._tools, Qt.Corner.TopRightCorner)
        self._tools.show()

    def _fit_header(self) -> None:
        """The product's name gives way first when the tabs need the room."""
        shown = self.shown_page()
        # Home has the button in large, and where a page has a gold one of its own this one
        # steps back: one gold button on every page.
        self.start_button.setVisible(shown is not self.home)
        if self.home is not None and self._shown_profile is not None:
            first = self.home._first()
            self.start_button.setText(self.match.words(first) if first else "Start draft")
        quiet = shown is self.import_page or getattr(shown, "gold", False) or (
            shown is self.library_page and self.library_page.views.currentIndex() >= 2)
        if quiet is (self.start_button.objectName() == "primary"):
            self.start_button.setObjectName("" if quiet else "primary")
            self.start_button.update()
        self.tabs.tabBar().set_tight(self.width() < ROOMY)
        self._place_tools()
        self.tabs.tabBar().set_tight(self.width() < ROOMY)  # for the room there is now
        self._word.show()
        beside = 0 if self._tools_above else self._tools.sizeHint().width()
        needed = self._brand.sizeHint().width() + beside + self.tabs.tabBar().sizeHint().width()
        self._word.setVisible(needed <= self.width() - 12)

    def closeEvent(self, event):
        if self.updates is not None:
            self.updates.close()
            self.skill_texts.close()
        if self.app_update is not None:
            self.app_update.close()
        self.import_page.finish()
        self.meta_page.finish()
        self.heroes_page.finish()
        self.draft_page.thinking.finish()
        self.shown.close()
        self.art.finish()
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        save_quietly(lambda: self.settings.set(GEOMETRY, geometry))
        super().closeEvent(event)
