"""Puts the first start, backup, own pictures, signed files and About into the main window.

Kept apart from the main window, which only makes one `Care` and places its strip.
"""

import logging
import sqlite3
from datetime import date

from PySide6.QtCore import QObject

from draftiqe7 import edition
from draftiqe7.db.drafts import DraftRepository
from draftiqe7.stats.rank import Settings
from draftiqe7.ui.about_section import AboutSection
from draftiqe7.ui.backup_section import TITLE as BACKUP_TITLE
from draftiqe7.ui.backup_section import BackupSection
from draftiqe7.ui.controls import Button
from draftiqe7.ui.edition_line import TITLE as EDITION_TITLE
from draftiqe7.ui.edition_line import EditionLine
from draftiqe7.ui.match import Mode
from draftiqe7.ui.files_section import (
    PICTURES_TITLE,
    SIGNED_TITLE,
    PicturesSection,
    SignedSection,
)
from draftiqe7.ui.saving import save_quietly
from draftiqe7.ui.settings_page import Line
from draftiqe7.ui.welcome import (
    CHECK,
    DONE,
    HEROES,
    LEFT,
    MENTIONED,
    OPEN,
    SETTING,
    STEP,
    FirstStart,
    ReturnStrip,
    is_fresh,
    is_open,
    step_of,
)

log = logging.getLogger("draftiqe7")

LAST_PROFILE = "last_profile_id"  # as the main window names it
LAST_BACKUP = "last_backup"  # the day of the last backup saved here
TESTER_GREETED = "tester_guide_shown"  # the guide has opened by itself in the tester version


class _GuideLine(Line):
    def __init__(self, show) -> None:
        self.button = Button("Show me around")
        self.button.setAccessibleName("Show me around: open the startup guide")
        self.button.clicked.connect(show)
        super().__init__("question", "Startup guide",
                         "Your heroes, how you like to win, your league and a practice draft. "
                         f"Edition: {edition.name()}.", (self.button,))


class _BackupLine(Line):
    """When the last backup was saved. Everything else about backups opens below."""

    def __init__(self, section: BackupSection, settings: Settings) -> None:
        self._section, self._settings = section, settings
        self.save_button, self.more_button = Button("Save a backup"), Button("Restore")
        self.save_button.clicked.connect(self._save)
        self.more_button.setCheckable(True)
        self.more_button.setToolTip("Restore a backup, and the safety copies")
        super().__init__("finish", controls=(self.save_button, self.more_button))
        self.add_detail(section)
        self.more_button.toggled.connect(section.setVisible)
        section.stored.connect(self._stored)
        self.refresh()

    def _save(self) -> None:
        self.more_button.setChecked(True)  # what was saved, and where, is said there
        self._section.save_backup()

    def _stored(self) -> None:
        save_quietly(lambda: self._settings.set(LAST_BACKUP, date.today().isoformat()))
        self.refresh()

    def refresh(self) -> None:
        try:
            last = self._settings.get(LAST_BACKUP)
        except sqlite3.Error:
            last = None
        self.say(f"Your last backup: {last}" if last else "No backup saved here yet",
                 "Keep your heroes and drafts safe, for example on a USB stick.")


class Care(QObject):
    """One per main window, made after its screens. Needs a data folder."""

    def __init__(self, window) -> None:
        super().__init__(window)
        self._window = window
        directory, settings = window._directory, window.settings
        self._settings: Settings = settings
        self._drafts = DraftRepository(window._connection)

        self.guide = ReturnStrip()  # above the pages while the file is chosen
        self.guide.hide()
        self.guide.next_wanted.connect(self._strip_next)
        self.guide.left.connect(self._strip_left)
        self.start = FirstStart(window)  # the whole window
        self.start.left.connect(self.leave_first_steps)
        self.start.finished.connect(self._finished)
        self.start.import_wanted.connect(self._choose_file)
        self.start.practice_wanted.connect(self._practise)
        window.updates.changed.connect(self._updates_changed)
        window.updates.progress.connect(self.start.show_progress)

        self.first = _GuideLine(self._open_again)
        self.backup = BackupSection(window._connection, directory, self.prepare)
        self.backup.restored.connect(self._reload)
        self.pictures = PicturesSection(directory, lambda: window.catalog)
        self.pictures.changed.connect(self._new_pictures)
        self.signed = SignedSection(directory)
        self.signed.changed.connect(self._new_knowledge)
        self.about = AboutSection(lambda: window.catalog, lambda: window.book)
        self.backup_line = _BackupLine(self.backup, settings)
        window.settings_page.add_line(BACKUP_TITLE, self.backup_line)
        window.settings_page.add_line("Startup guide", self.first)
        self.edition_line = EditionLine(directory)

    def add_sections(self) -> None:
        """What stands under Advanced."""
        for title, section, words in (
                (PICTURES_TITLE, self.pictures, "Shown instead of the collected ones."),
                (SIGNED_TITLE, self.signed, "Counters and synergies the owner has signed."),
                (EDITION_TITLE, self.edition_line, "The normal one, or the one for testers."),
                ("About", self.about, "Version, what is new, privacy, sources and draft rules.")):
            self._window.settings_page.add_section(title, section, words)

    # The first start

    @property
    def starting(self) -> bool:
        return self.start.isVisibleTo(self._window)

    def offer_first_steps(self) -> None:
        """At a start: on a fresh installation, and while it was not left."""
        window = self._window
        try:
            # A tester who used the app before is told once, too, that this is a test version.
            greet = edition.is_tester() and window.settings.get(TESTER_GREETED) is None
            if greet:
                window.settings.set(TESTER_GREETED, "1")
            if greet or is_open(window.settings, window._repo, self._drafts):
                self.start_first(step_of(window.settings.get(STEP)))
            elif (window.settings.get(MENTIONED) is None
                  and not is_fresh(window._repo, self._drafts)):
                window.settings.set(MENTIONED, "1")  # once, and never in the way
                self.guide.as_note()
                self.guide.show()
        except sqlite3.Error:
            log.warning("Could not tell whether to show the startup guide", exc_info=True)

    def _open_again(self) -> None:
        """Where it was left; from the beginning once it has been gone through."""
        try:
            step = step_of(self._settings.get(STEP))
        except sqlite3.Error:
            step = HEROES
        self.start_first(HEROES if step == DONE else step)

    def start_first(self, step: str = HEROES) -> None:
        save_quietly(lambda: self._settings.set(SETTING, OPEN))
        save_quietly(lambda: self._settings.set(MENTIONED, "1"))
        self.guide.hide()
        self.start.start(step)
        self._window.stack.setCurrentWidget(self.start)
        self.start.show_step(self.start.step)  # once more, now that it can take the focus

    def _leave(self) -> None:
        """Back to the pages, which read what was chosen."""
        window = self._window
        self.guide.hide()
        window.stack.setCurrentIndex(0)
        window._show_selected()

    def leave_first_steps(self) -> None:
        save_quietly(lambda: self._settings.set(SETTING, LEFT))
        self._leave()

    def _finished(self) -> None:
        self.leave_first_steps()
        self._window.play(Mode.WORLD_ARENA)

    def _practise(self) -> None:
        """On the real Draft page; leaving practice leads to the last step."""
        self._leave()
        self._window.play(Mode.PRACTICE, after=lambda: self.start_first(DONE))

    def _strip_next(self) -> None:
        self.start_first(HEROES if self.guide.note else CHECK)

    def _strip_left(self) -> None:
        if self.guide.note:
            self.guide.hide()
        else:
            self.leave_first_steps()

    def _choose_file(self) -> None:
        window = self._window
        self._leave()
        window.show_page(window.import_page)
        self.guide.as_return()
        self.guide.show()
        window.import_page.choose_button.click()

    def _updates_changed(self) -> None:
        if self.starting:
            self.start.refresh()

    def catalog_changed(self) -> None:
        if self.starting:
            self.start.catalog_changed()

    # Backup and restore

    def prepare(self) -> str | None:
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
        self.guide.hide()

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
