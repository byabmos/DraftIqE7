"""Puts first steps, backup, own pictures, signed files and About into the main window.

Kept apart from the main window, which only makes one `Care` and places its guide.
"""

import logging
import sqlite3

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout

from draftiqe7.db.drafts import DraftRepository
from draftiqe7.stats.rank import Settings
from draftiqe7.ui.about_section import AboutSection
from draftiqe7.ui.backup_section import TITLE as BACKUP_TITLE
from draftiqe7.ui.backup_section import BackupSection
from draftiqe7.ui.controls import Button
from draftiqe7.ui.files_section import (
    PICTURES_TITLE,
    SIGNED_TITLE,
    PicturesSection,
    SignedSection,
)
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.welcome import (
    DATA,
    DRAFT,
    HEROES,
    LEAGUE,
    LEFT,
    OPEN,
    PLAYSTYLE,
    SETTING,
    WelcomeGuide,
    first_steps,
    is_open,
)

log = logging.getLogger("draftiqe7")

LAST_PROFILE = "last_profile_id"  # as the main window names it
_PACE = 700  # milliseconds between looks at whether a step has been done


class _FirstStepsSection(QFrame):
    def __init__(self, show) -> None:
        super().__init__(objectName="panel")
        column = QVBoxLayout(self)
        column.setContentsMargins(14, 10, 14, 12)
        column.setSpacing(8)
        text = QLabel("The way from hero data to your first draft, shown above the screens.")
        text.setWordWrap(True)
        self.button = Button("Show the first steps")
        self.button.clicked.connect(show)
        column.addWidget(text)
        column.addWidget(self.button, 0)


class Care(QObject):
    """One per main window, made after its screens. Needs a data folder."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self._window = window
        directory, settings = window._directory, window.settings
        self._settings: Settings = settings
        self._drafts = DraftRepository(window._connection)
        self._seen: tuple | None = None  # what the guide last showed

        self.guide = WelcomeGuide(self._steps)
        self.guide.hide()
        self.guide.go.connect(self._go)
        self.guide.left.connect(self.leave_first_steps)
        self._look = QTimer(self, interval=_PACE)
        self._look.timeout.connect(self._tick)

        self.first = _FirstStepsSection(self.show_first_steps)
        self.backup = BackupSection(window._connection, directory, self._prepare)
        self.backup.restored.connect(self._reload)
        self.pictures = PicturesSection(directory, lambda: window.catalog)
        self.pictures.changed.connect(self._new_pictures)
        self.signed = SignedSection(directory)
        self.signed.changed.connect(self._new_knowledge)
        self.about = AboutSection(lambda: window.catalog, lambda: window.book)
        for title, section in (("First steps", self.first), (BACKUP_TITLE, self.backup),
                               (PICTURES_TITLE, self.pictures), (SIGNED_TITLE, self.signed),
                               ("About", self.about)):
            window.settings_page.add_section(title, section)

    # First steps

    def _steps(self):
        window = self._window
        return first_steps(window._repo, self._drafts, window.settings,
                           window.catalog, window.current_profile_id())

    def _tick(self) -> None:
        if self._window.isVisible():  # a window that was closed has no database any more
            self._refresh_guide()

    def _refresh_guide(self) -> None:
        """Only when something has been written or the data is new."""
        window = self._window
        notices = not (window.data_notice.isHidden() and window.crash_notice.isHidden())
        self.guide.set_compact(notices)
        seen = (window._connection.total_changes, id(window.catalog),
                window.current_profile_id())
        if seen != self._seen:
            self._seen = seen
            self.guide.refresh()

    def _set_guide(self, shown: bool) -> None:
        if shown:
            self._seen = None
            self._refresh_guide()  # before it takes its place, so it takes no more than needed
            self._look.start()
        else:
            self._look.stop()
        self.guide.setVisible(shown)

    def offer_first_steps(self) -> None:
        """At a start: on a fresh installation, and until the player leaves them."""
        window = self._window
        try:
            shown = is_open(window.settings, window._repo, self._drafts)
        except sqlite3.Error:
            log.warning("Could not tell whether to show the first steps", exc_info=True)
            return
        if shown:
            save_quietly(lambda: window.settings.set(SETTING, OPEN))
        self._set_guide(shown)

    def show_first_steps(self) -> None:
        save(self._window, lambda: self._settings.set(SETTING, OPEN))
        self._set_guide(True)
        self.guide.buttons[DATA].setFocus()

    def leave_first_steps(self) -> None:
        save_quietly(lambda: self._settings.set(SETTING, LEFT))
        self._set_guide(False)

    def _go(self, key: str) -> None:
        window = self._window
        if key == DATA:
            if not window.catalog.heroes:
                window.show_updates()
            else:
                window.tabs.setCurrentWidget(window.roster_page)
            return
        page = {HEROES: lambda: window.roster_page, PLAYSTYLE: lambda: window.playstyle_page,
                LEAGUE: lambda: getattr(window, "stats_page", window.draft_page),
                DRAFT: lambda: window.draft_page}[key]()
        window.tabs.setCurrentWidget(page)

    # Backup and restore

    def _prepare(self) -> str | None:
        """Store what is still only on the screen. Returns why nothing can be done now."""
        window = self._window
        if window.updates.running is not None:
            return "An update is running. Try again when it has finished."
        if window.import_page.checking:
            return "An import file is being read. Try again when it has finished."
        if not window.library_page.review.keep_note():
            return "Your note in the Library could not be saved, so nothing was done."
        draft = window.draft_page
        if draft.draft.actions:
            draft._keep()  # the note that is being written, too
            if draft._unsaved:
                return "The draft on the screen could not be saved, so nothing was done."
        return None

    def _rebuild_library(self) -> None:
        window = self._window
        window._rebuild(next(p for p in window._pages if p.widget is window.library_page))

    def _reload(self, _restored) -> None:
        """Everything on every screen is read again; nothing of before may be written back."""
        window = self._window
        window.import_page.cancel()
        window._shown_profile = None  # the profile shown may not be there any more
        window._open_book()
        self._rebuild_library()
        window.draft_page.use_book(window.book)
        last = window.settings.get(LAST_PROFILE)
        window._reload_profiles(int(last) if last and last.isdigit() else None)
        window.updates.changed.emit()  # the switch for updates may be another
        self.pictures.refresh()
        self._set_guide(window.settings.get(SETTING) == OPEN)

    # Pictures and knowledge

    def _new_pictures(self) -> None:
        window = self._window
        window.portraits.reload()
        window.use_catalog(window.catalog)

    def _new_knowledge(self) -> None:
        window = self._window
        window._open_book()
        self._rebuild_library()
        window._take_book(window.book)
