"""Main window: profile selection and the setup screens."""

import logging
import sqlite3
from pathlib import Path

from PySide6.QtCore import QByteArray, QPoint, QRect, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.branding import ICON, PRODUCT
from draftiqe7.data_pack import install_pack
from draftiqe7.db.repositories import AppSettings, ProfileError, ProfileRepository
from draftiqe7.diagnostics import Report
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import CatalogError, HeroCatalog
from draftiqe7.portraits import FOLDER as PORTRAIT_FOLDER
from draftiqe7.portraits import PortraitStore
from draftiqe7.ui.playstyle_page import PlaystylePage
from draftiqe7.ui.report_dialog import ReportDialog
from draftiqe7.ui.roster_page import RosterPage
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import apply_theme

LAST_PROFILE = "last_profile_id"
GEOMETRY = "window_geometry"
FIRST_PROFILE_NAME = "My profile"


class MainWindow(QMainWindow):
    def __init__(
        self,
        connection: sqlite3.Connection,
        catalog: HeroCatalog,
        directory: Path | None = None,
        previous_session_crashed: bool = False,
        data_problem: str | None = None,
    ):
        super().__init__()
        self._catalog = catalog
        self._directory = directory
        self._previous_session_crashed = previous_session_crashed
        self.setWindowTitle(PRODUCT)
        self.setWindowIcon(QIcon(str(ICON)))
        self.resize(1080, 700)
        self._repo = ProfileRepository(connection)
        self._settings = AppSettings(connection)
        self._shown_profile: int | None = None

        apply_theme(QApplication.instance())

        self.profiles = QComboBox()
        self.profiles.setMinimumWidth(220)
        self.profiles.currentIndexChanged.connect(self._show_selected)
        new = QPushButton("New profile", objectName="primary")
        new.clicked.connect(self._ask_new)
        rename = QPushButton("Rename")
        rename.clicked.connect(self._ask_rename)
        self.delete_button = QPushButton("Delete")
        self.delete_button.clicked.connect(self._ask_delete)

        header = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(QIcon(str(ICON)).pixmap(36, 36))
        mark.setAccessibleName(f"{PRODUCT} logo")
        header.addWidget(mark)
        header.addWidget(QLabel(PRODUCT, objectName="appTitle"))
        header.addStretch()
        self.import_button = QPushButton("Import hero data")
        self.import_button.clicked.connect(self._ask_import)
        self.import_button.setVisible(directory is not None)
        header.addWidget(self.import_button)
        self.report_button = QPushButton("Report a Bug")
        self.report_button.clicked.connect(self.open_report)
        self.report_button.setVisible(directory is not None)
        header.addWidget(self.report_button)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(QLabel("Profile", objectName="muted"))
        bar.addWidget(self.profiles)
        for button in (new, rename, self.delete_button):
            bar.addWidget(button)
        bar.addStretch()

        notices = []
        if not catalog.heroes:
            notices.append(
                "No hero data is installed yet. Use Import hero data to add a data pack. "
                "Your saved choices are kept."
            )
        elif not catalog.data_ready:
            notices.append(
                "Hero data is not ready. These are invented sample heroes for testing, "
                "not Epic Seven data."
            )
        if data_problem:
            notices.append(
                "The newest hero data was refused"
                + (f", so {catalog.data_version} is in use" if catalog.heroes else "")
                + f". Reason: {data_problem}."
            )
        self.data_notice = QLabel(objectName="notice")
        self.data_notice.setTextFormat(Qt.TextFormat.PlainText)
        self.data_notice.setText(" ".join(notices))
        self.data_notice.setWordWrap(True)
        self.data_notice.setVisible(bool(notices))

        self.crash_notice = QLabel(
            "The app did not close normally last time. You can use Report a Bug to "
            "save the details.",
            objectName="notice",
        )
        self.crash_notice.setWordWrap(True)
        self.crash_notice.setVisible(previous_session_crashed)

        portraits = PortraitStore(directory / PORTRAIT_FOLDER if directory else None)
        self.roster_page = RosterPage(self._repo, catalog, portraits)
        self.playstyle_page = PlaystylePage(self._repo)
        tabs = QTabWidget()
        tabs.addTab(self.roster_page, "Roster")
        tabs.addTab(self.playstyle_page, "Playstyle")

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addLayout(header)
        layout.addLayout(bar)
        layout.addWidget(self.data_notice)
        layout.addWidget(self.crash_notice)
        layout.addWidget(tabs)
        self.setCentralWidget(central)

        if not self._repo.list():
            self._repo.create(FIRST_PROFILE_NAME)
        last = self._settings.get(LAST_PROFILE)
        self._reload_profiles(int(last) if last and last.isdigit() else None)
        geometry = self._settings.get(GEOMETRY)
        if geometry:
            self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))

    def screenshot(self) -> QPixmap:
        """A picture of this window only, with the profile name painted over."""
        picture = self.grab()
        painter = QPainter(picture)
        corner = self.profiles.mapTo(self, QPoint(0, 0))
        painter.fillRect(QRect(corner, self.profiles.size()), QColor("#808080"))
        painter.end()
        return picture

    def report_dialog(self) -> ReportDialog:
        picture = self.screenshot()
        try:
            names = [profile.name for profile in self._repo.list()]
        except sqlite3.Error:
            names = [self.profiles.itemText(i) for i in range(self.profiles.count())]
        report = Report(
            self._directory, self._catalog, names, self._previous_session_crashed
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

    def _ask_import(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Import hero data", "", "Hero data pack (*.zip)")
        if name:
            self.import_pack(Path(name))

    def import_pack(self, path: Path) -> None:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            catalog = install_pack(self._directory, path)
        except CatalogError as error:
            QApplication.restoreOverrideCursor()
            QMessageBox.warning(
                self, self.windowTitle(),
                f"The hero data in use was not changed.\n\n{error}")
            return
        QApplication.restoreOverrideCursor()
        logging.getLogger(LOGGER_NAME).info("Imported hero data %s", catalog.data_version)
        QMessageBox.information(
            self, self.windowTitle(),
            f"{len(catalog.heroes)} heroes are installed. Close and reopen the app to see "
            "them. Your profiles and choices were not changed.")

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

    def _show_selected(self) -> None:
        profile_id = self.current_profile_id()
        try:
            # Read both screens before changing either, so they never disagree.
            roster = self.roster_page.load(profile_id)
            playstyles = self.playstyle_page.load(profile_id)
        except sqlite3.Error as error:
            if self._shown_profile is None:
                raise  # still starting up: the startup message handles it
            self.profiles.blockSignals(True)
            self.profiles.setCurrentIndex(self.profiles.findData(self._shown_profile))
            self.profiles.blockSignals(False)
            QMessageBox.warning(self, self.windowTitle(), f"Could not open that profile.\n\n{error}")
            return
        self.roster_page.show_profile(profile_id, roster)
        self.playstyle_page.show_profile(profile_id, playstyles)
        self._shown_profile = profile_id
        save_quietly(lambda: self._settings.set(LAST_PROFILE, str(profile_id)))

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
        self._ask_name("New profile", "", self.create_profile)

    def _ask_rename(self):
        self._ask_name("Rename profile", self.profiles.currentText(), self.rename_profile)

    def _ask_delete(self):
        answer = QMessageBox.question(
            self,
            "Delete profile",
            f"Delete '{self.profiles.currentText()}' with its roster and playstyles? "
            "This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            save(self, self.delete_profile)

    def closeEvent(self, event):
        geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        save_quietly(lambda: self._settings.set(GEOMETRY, geometry))
        super().closeEvent(event)
