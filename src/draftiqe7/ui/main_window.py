"""Main window: profile selection, the screens, and new hero data while it is open.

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

from draftiqe7.access.checking import Access, State
from draftiqe7.app_update.service import AppUpdate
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
from draftiqe7.stats import StatsBook, StatsStore
from draftiqe7.ui.access_dialog import AccessDialog
from draftiqe7.ui.app_update import AppUpdatePanel, AppUpdateStrip
from draftiqe7.ui.arena_page import ArenaPage
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.care import Care
from draftiqe7.ui.controls import Button, NavBar, Notice, Toast
from draftiqe7.ui.display_section import DisplaySection, apply_display, load_display
from draftiqe7.ui.draft_page import DraftPage
from draftiqe7.ui.icons import icon
from draftiqe7.ui.gear_repair import RepairStrip
from draftiqe7.ui.import_page import ImportPage
from draftiqe7.ui.library_page import LibraryPage
from draftiqe7.ui.mock_page import MockPage
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.nickname_dialog import NicknameSection
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.profile_stats import ProfileStatsPage
from draftiqe7.ui.renewal import restore, state_of
from draftiqe7.ui.report_dialog import ReportDialog
from draftiqe7.ui.roster_page import RosterPage
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.settings_page import SettingsPage
from draftiqe7.ui.theme import apply_theme, retidy
from draftiqe7.ui.updates_section import UpdatesSection
from draftiqe7.updates.channel import Channel, Included, Release
from draftiqe7.updates.fingerprint import fingerprint
from draftiqe7.updates.heroes import FIRST_SIZE, HeroChannel
from draftiqe7.updates.service import Updates
from draftiqe7.updates.statistics import StatsChannel
from draftiqe7.updates.warfare import WarfareChannel

NARROWEST = 640  # half of a 1920 screen at 150% scaling
ROOMY = 1340  # from this width on the eight tabs and the buttons beside them have all their room
LAST_PROFILE = "last_profile_id"
GEOMETRY = "window_geometry"
FIRST_PROFILE_NAME = "My profile"


@dataclass
class _Page:
    name: str
    build: Callable[[], QWidget]
    renew: Callable[[QWidget], object] | None
    widget: QWidget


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
        self._shown_profile: int | None = None

        apply_theme(QApplication.instance())
        apply_display(QApplication.instance(), load_display(self.settings))

        self.profiles = QComboBox()
        self.profiles.setMinimumWidth(150)
        self.profiles.setAccessibleName("Profile")
        self.profiles.currentIndexChanged.connect(self._show_selected)
        new = Button(objectName="tool")
        new.clicked.connect(self._ask_new)
        rename = Button(objectName="tool")
        rename.clicked.connect(self._ask_rename)
        self.delete_button = Button(objectName="tool")
        self.delete_button.clicked.connect(self._ask_delete)

        for button, name, tip in ((new, "add", "New profile"),
                                  (rename, "rename", "Rename this profile"),
                                  (self.delete_button, "delete", "Delete this profile")):
            button.setIcon(icon(name))
            button.setToolTip(tip)
            button.setAccessibleName(tip)

        # A click here leaves the keys where they were, for example in a name being typed.
        for control in (self.profiles, new, rename, self.delete_button):
            control.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        brand = QWidget()
        marks = QHBoxLayout(brand)
        marks.setContentsMargins(12, 0, 18, 4)
        marks.setSpacing(8)
        mark = QLabel()
        mark.setPixmap(QIcon(str(ICON)).pixmap(34, 34))
        mark.setAccessibleName(f"{PRODUCT} logo")
        marks.addWidget(mark)
        marks.addWidget(QLabel(PRODUCT, objectName="appTitle"))

        self.report_button = Button(icon("report"), "")
        self.report_button.clicked.connect(self.open_report)
        self._labelled = {self.report_button: "Report a Bug"}
        self._access = Access(directory) if directory is not None else None
        if self._access and self._access.check().state != State.NOT_SET_UP:
            self.access_button = Button(icon("lock"), "")
            self.access_button.clicked.connect(
                lambda: AccessDialog(self._access, parent=self).exec())
            self._labelled[self.access_button] = "Access key"
        for button, text in self._labelled.items():
            button.setToolTip(text)
            button.setAccessibleName(text)
            button.setMinimumWidth(38)
            button.setVisible(directory is not None)
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        tools = QWidget()
        bar = QHBoxLayout(tools)
        bar.setContentsMargins(0, 0, 12, 4)
        bar.setSpacing(6)
        bar.addWidget(self.profiles)
        for button in (new, rename, self.delete_button):
            bar.addWidget(button)
        bar.addSpacing(8)
        for button in self._labelled:
            bar.addWidget(button)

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
            "The app did not close normally last time. You can use Report a Bug to "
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
        self.care: Care | None = None  # first steps, backup and the like
        self.app_update: AppUpdate | None = None  # new versions of the app itself
        self._add_pages()

        central = QWidget(objectName="root")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(6, 10, 6, 12)
        layout.setSpacing(10)
        layout.addWidget(self.data_notice)
        layout.addWidget(self.offer)
        layout.addWidget(self.crash_notice)
        if self.app_update is not None:
            layout.addWidget(AppUpdateStrip(self.app_update))
        if self.care is not None:
            layout.addWidget(self.care.guide)
        self.repair_strip: RepairStrip | None = None  # offered once after an update
        if directory is not None:
            self.repair_strip = RepairStrip(connection, directory, lambda: self.catalog)
            self.repair_strip.changed.connect(self._show_selected)
            layout.addWidget(self.repair_strip)
        layout.addWidget(tabs)
        self._layout = layout
        self.stack = QStackedWidget()  # the pages; the first start takes their place
        self.stack.addWidget(central)
        if self.care is not None:
            self.stack.addWidget(self.care.start)
        self.setCentralWidget(self.stack)
        self._say_data(data_problem)
        tabs.currentChanged.connect(lambda _: reveal(tabs.currentWidget()))
        # Screens rearrange themselves for a new shape; a compact density is applied after.
        self._tidy = QTimer(self, singleShot=True, interval=0)
        self._tidy.timeout.connect(lambda: retidy(self))
        tabs.currentChanged.connect(lambda _: self._tidy.start())
        if self.updates is not None:
            self.updates.said.connect(self.toast.say)
            self.updates.changed.connect(self._show_attention)
            self._show_attention()

        if not self._repo.list():
            self._repo.create(FIRST_PROFILE_NAME)
        last = self.settings.get(LAST_PROFILE)
        self._reload_profiles(int(last) if last and last.isdigit() else None)
        # Someone without heroes starts by entering them.
        tabs.setCurrentWidget(self.draft_page if self._repo.roster(self.current_profile_id())
                              else self.roster_page)
        self._fit_least_width()
        geometry = self.settings.get(GEOMETRY)
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))

    # Screens

    def _add_pages(self) -> None:
        """One line for each screen, in the order of the tabs. Settings stay last."""
        self.add_page("Roster", self._roster_page)  # first: it makes the faces all share
        self.add_page("Draft", self._draft_page, place=0)
        self.add_page("Mock Battle", self._mock_page, place=1)
        self.add_page("Arena", self._arena_page, place=2)
        self.add_page("Library", self._library_page)
        if self.stats_book is not None:
            self.add_page("Statistics", self._stats_page)
        self.add_page("Import", self._import_page)
        if self.updates is not None:
            self.settings_page = self.add_page("Settings", SettingsPage, renew=lambda page: None)
            display = DisplaySection(self.settings, self._repo,
                                     busy=lambda: bool(self.draft_page.draft.actions))
            display.restored.connect(self._filters_cleared)
            self.settings_page.add_section("Display", display)
            self.updates_section = UpdatesSection(self.updates)
            self.settings_page.add_section("Updates", self.updates_section)
            self.settings_page.add_section(
                "Nicknames", NicknameSection(lambda: self.draft_page.edit_nicknames()))
            self.care = Care(self)
            self.app_update = AppUpdate(
                self._directory, self._connection, self.settings, parent=self,
                in_draft=lambda: bool(self.draft_page.draft.actions),
                prepare=lambda: self.care.prepare())
            self.app_update.leave.connect(self.close)
            self.app_panel = AppUpdatePanel(self.app_update)
            self.updates_section.add(self.app_panel)

    def add_page(self, name: str, build: Callable[[], QWidget],
                 renew: Callable[[QWidget], object] | None = None,
                 place: int = -1) -> QWidget:
        """Add a screen behind a new tab.

        build makes it from `self.catalog`, `self.pictures`, `self.art` and so on, read at that
        moment: after an update of the hero data it is called again, and the new screen takes
        the place of the old one. A screen that can take new data itself, or needs none, is
        given with renew instead, which is called with the screen.

        A screen that shows something of the profile has `load(profile_id)`, which only
        reads, and `show_profile(profile_id, loaded)`. One that is built again may have
        `state()` and `restore(state)` for what the player has typed.
        """
        widget = build()
        self._pages.append(_Page(name, build, renew, widget))
        self.tabs.insertTab(place, widget, name)
        return widget

    def _filters_cleared(self) -> None:
        """The screens that remember filters read them anew."""
        for page in (self.roster_page, self.library_page, getattr(self, "stats_page", None)):
            if page is not None and self._shown_profile is not None:
                page.show_profile(self._shown_profile, page.load(self._shown_profile))

    def _roster_page(self) -> RosterPage:
        page = RosterPage(self._repo, self.catalog, self.portraits, settings=self.settings,
                          imports=ImportRepository(self._connection), stats=self.stats_book)
        self.pictures = page.pictures
        page.changed.connect(lambda: self.draft_page.roster_changed())
        page.changed.connect(lambda: self.library_page.roster_changed())
        self.roster_page = page
        return page

    def _draft_page(self) -> DraftPage:
        page = DraftPage(
            self._repo, DraftRepository(self._connection), self.catalog, self.pictures, self.art,
            book=self.book, stats=self.stats_book, settings=self.settings)
        page.kept.connect(self.toast.say)
        page.go.connect(self._go)
        page.league_chosen.connect(self._show_league)
        self.draft_page = page
        if self.updates is not None:  # then the channels are there
            page.warfare_rules = self.warfare_channel.current
        return page

    def _mock_page(self) -> MockPage:
        page = MockPage(DraftRepository(self._connection), self.settings, self.catalog,
                        self.pictures, lambda: self.draft_page)
        page.draft_wanted.connect(lambda: self.tabs.setCurrentWidget(self.draft_page))
        page.wanted.connect(lambda: self.tabs.setCurrentWidget(self.mock_page))
        self.draft_page.kept.connect(page.round_ended)
        self.tabs.currentChanged.connect(lambda _: self._end_practice_for_mock())
        self.mock_page = page
        return page

    def _end_practice_for_mock(self) -> None:
        """A Mock Battle drafts on the Draft page, so it must find the real draft there."""
        if self.tabs.currentWidget() is self.mock_page and self.draft_page.practice.on:
            self.draft_page.practice.stop(follow=False)
            self.mock_page.refresh()

    def _arena_page(self) -> ArenaPage:
        page = ArenaPage(self._repo, ArenaRepository(self._connection), self.settings,
                         self.catalog, self.pictures, self.art, lambda: self.draft_page._coach)
        page.roster_wanted.connect(lambda: self.tabs.setCurrentWidget(self.roster_page))
        self.arena_page = page
        return page

    def _stats_page(self) -> ProfileStatsPage:
        page = ProfileStatsPage(self.settings, self.stats_book, self.catalog, self.pictures,
                                self.art)
        page.update_wanted.connect(self.show_updates)
        page.rank_changed.connect(lambda _: self.draft_page.advice_changed())
        self.stats_page = page
        return page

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

    def _library_page(self) -> LibraryPage:
        page = LibraryPage(self._repo, self.catalog, self.pictures, self.art, self.book,
                           self._book_problem, self.settings.get, self.settings.set)
        page.kept.connect(self.toast.say)
        page.book_changed.connect(self._take_book)
        self.library_page = page
        return page

    def _take_book(self, book) -> None:
        """The owner has decided about an entry."""
        self.book = book
        self.draft_page.use_book(book)

    def _import_page(self) -> ImportPage:
        page = ImportPage(self._repo, ImportRepository(self._connection), self.catalog,
                          stats=self.stats_book, settings=self.settings,
                          repair=Repair(self._connection))
        page.kept.connect(self.toast.say)
        page.changed.connect(self._show_selected)
        self.import_page = page
        return page

    def _go(self, where: Go) -> None:
        """From a remark in the advice to the place where something can be done about it."""
        if where is Go.DATA:
            if self.updates is not None:
                self.show_updates()
            return
        self.tabs.setCurrentWidget({Go.REVIEW: self.library_page, Go.ROSTER: self.roster_page,
                                    Go.STATISTICS: self.stats_page}[where])
        if where is Go.REVIEW:
            self.library_page.open_review()

    # Updates

    def _channels(self, directory: Path) -> list[Channel]:
        """The five kinds of game data. Signed files take the place of their `Included` once
        they can be updated."""
        rules = current_rules()
        self.hero_channel = HeroChannel(directory, self.catalog)
        self.stats_channel = StatsChannel(
            directory, lambda: frozenset(hero.id for hero in self.catalog.heroes),
            self.stats_book)
        self.warfare_channel = WarfareChannel(directory)  # follows the hero data's notices
        return [
            self.hero_channel,
            self.stats_channel,
            self.warfare_channel,
            Included("rules", "Draft rules", Release(
                rules.version, None, "Reviewed by the owner", f"{len(rules.rules)} rules"),
                "Comes with the app. Changes need the owner's review"),
            Included("knowledge", "Counters and synergies", self._book_release(),
                     "Comes with the app. An entry counts once you have approved it"),
        ]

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
        if self.app_update is not None:
            self.app_update.start()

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
        old, place = page.widget, self.tabs.indexOf(page.widget)
        state = state_of(old)
        page.widget = page.build()
        if hasattr(page.widget, "show_profile") and self._shown_profile is not None:
            page.widget.show_profile(self._shown_profile, page.widget.load(self._shown_profile))
        shown = self.tabs.currentWidget() is old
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
        failing = [channel.name for channel in self.updates.channels
                   if self.updates.of(channel).problem]
        self.tabs.setTabIcon(place, icon("report", "accent") if failing else QIcon())
        self.tabs.setTabToolTip(
            place, f"Not updated: {', '.join(failing)}. See Settings." if failing else "")
        self._show_offer()
        self._fit_header()

    def show_updates(self) -> None:
        self.tabs.setCurrentWidget(self.settings_page)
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
        for private in (self.profiles, self.draft_page.note, *self.library_page.private(),
                        *folder):
            if private.isVisibleTo(self):
                corner = private.mapTo(self, QPoint(0, 0))
                painter.fillRect(QRect(corner, private.size()), QColor("#808080"))
        painter.end()
        return picture

    def report_dialog(self) -> ReportDialog:
        picture = self.screenshot()
        try:
            names = [profile.name for profile in self._repo.list()]
        except sqlite3.Error:
            names = [self.profiles.itemText(i) for i in range(self.profiles.count())]
        report = Report(
            self._directory, self.catalog, names, self._previous_session_crashed,
            draft=self.draft_page.report_text(),
        )
        return ReportDialog(report, picture, self)

    def open_report(self) -> None:
        try:
            self.report_dialog().exec()
        except Exception as error:  # never show unfiltered details instead
            logging.getLogger(LOGGER_NAME).error("The report could not be made", exc_info=True)
            QMessageBox.warning(
                self, self.windowTitle(), f"The report could not be made ({type(error).__name__})."
            )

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
        self.delete_button.setEnabled(self.profiles.count() > 1)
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
        for button, text in self._labelled.items():  # words where there is room for them
            button.setText(text if self.width() >= ROOMY else "")
        self._fit_header()
        if hasattr(self, "_tidy"):
            self._tidy.start()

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
        if self.app_update is not None:
            self.app_update.close()
        self.import_page.finish()
        self.art.finish()
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        save_quietly(lambda: self.settings.set(GEOMETRY, geometry))
        super().closeEvent(event)
