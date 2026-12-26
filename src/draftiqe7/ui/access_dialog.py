"""Asking for the access key, before the main window or from the settings (milestone M13A).

Whatever is wrong with a key, three things always work here: entering another one, saving a
copy of the profiles, and making a problem report. The profiles are never touched.
"""

import logging
import os
import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.access.checking import MAX_LIST, Access, Status
from draftiqe7.access.keys import MAX_TEXT
from draftiqe7.access.signed import SignedFileError
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.diagnostics import Report
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.ui.controls import Button, Notice, WrapRow
from draftiqe7.ui.icons import icon
from draftiqe7.ui.report_dialog import ReportDialog

log = logging.getLogger("draftiqe7")
TITLE = "Access key"

Action = Callable[[QWidget], object]  # is given the window to appear over


class AccessDialog(QDialog):
    """Accepted once the app may be used with a key entered here."""

    def __init__(self, access: Access, status: Status | None = None,
                 back_up: Action | None = None, report: Action | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.resize(660, 520)
        self._access = access
        self.notice = Notice()

        self.code = QLineEdit(readOnly=True)
        self.code.setAccessibleName("Installation code")
        self.copy = Button("Copy code")
        self.copy.clicked.connect(self._copy)
        code_row = QHBoxLayout()
        code_row.addWidget(self.code, 1)
        code_row.addWidget(self.copy)

        self.entry = QPlainTextEdit(placeholderText="Paste the access key here")
        self.entry.setAccessibleName("Access key")
        self.entry.setTabChangesFocus(True)
        self.entry.setMinimumHeight(84)
        self.entry.textChanged.connect(self._entry_changed)
        self.open_file = Button("Open a file…")
        self.open_file.setToolTip("A key file, or a list of revoked keys from the owner")
        self.open_file.clicked.connect(self._ask_file)

        body = QWidget(objectName="scrollBody")
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(10)
        inside.addWidget(self.notice)
        inside.addWidget(QLabel("CODE OF THIS INSTALLATION", objectName="caption"))
        inside.addLayout(code_row)
        inside.addWidget(QLabel("YOUR KEY", objectName="caption"))
        inside.addWidget(self.entry, 1)
        note = QLabel("The code is random and says nothing about you or this PC. Everything is "
                      "checked on this PC, without the internet. Your profiles are never "
                      "locked, changed or deleted because of a key.", objectName="muted")
        note.setWordWrap(True)
        inside.addWidget(note)
        area = QScrollArea(widgetResizable=True)  # large text on a small screen
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        area.setWidget(body)

        self.back_up = Button("Save my profiles…")
        self.report = Button(icon("report"), "Report a Bug")
        for button, action in ((self.back_up, back_up), (self.report, report)):
            button.setVisible(action is not None)
            if action is not None:
                button.clicked.connect(lambda _, action=action: action(self))
        self.close_button = Button("Close")
        self.close_button.clicked.connect(self.reject)
        self.use = Button("Use this key", objectName="primary")
        self.use.setEnabled(False)
        self.use.clicked.connect(self.try_key)
        for button in (self.open_file, self.back_up, self.report, self.close_button):
            button.setAutoDefault(False)
        buttons = WrapRow([self.open_file, self.back_up, self.report],
                          [self.close_button, self.use], gap=8)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(QLabel(TITLE, objectName="dialogTitle"))
        layout.addWidget(area, 1)
        layout.addWidget(buttons)
        self._show(status or access.check())
        self.entry.setFocus()

    def _show(self, status: Status) -> None:
        text = f"{status.message} {status.warning}".strip()
        calm = status.opens or status.key is None and not self.entry.toPlainText()
        self.notice.say(text, "info" if calm and not status.warning else "warning")
        self.notice.setAccessibleName(text)
        self.code.setText(status.code)
        self.copy.setEnabled(bool(status.code))

    def _entry_changed(self) -> None:
        self.use.setEnabled(bool(self.entry.toPlainText().strip()))

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.code.text())
        self.copy.setText("Copied")

    def try_key(self) -> None:
        status = self._access.enter(self.entry.toPlainText())
        log.info("Access check: %s", status.state)
        self._show(status)
        if status.opens:
            self.accept()

    def _ask_file(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "Open a key or a list of revoked keys", "",
            "Keys and lists (*.txt *.json);;All files (*)")
        if name:
            self.read_file(Path(name))

    def read_file(self, path: Path) -> None:
        """A key is put into the field; a revocation list is installed."""
        try:
            with path.open("rb") as file:
                data = file.read(MAX_LIST + 1)
        except OSError as error:
            self.notice.say(f"The file could not be read: {error.strerror}", "warning")
            return
        if data.lstrip()[:1] == b"{":
            try:
                self._access.install_list(data)
            except SignedFileError as error:
                self.notice.say(f"The list of revoked keys was not changed. {error}.", "warning")
                return
            status = self._access.check()
            self._show(status)
            self.notice.say(f"The list of revoked keys is up to date. {status.message}", "info")
            return
        # What is no text, or too long, cannot be a key and is refused as one.
        self.entry.setPlainText(data[:MAX_TEXT + 1].decode("utf-8-sig", errors="replace"))
        self.try_key()


class AccessPanel(QWidget):
    """For the settings: what the key says, and a way to enter another one."""

    def __init__(self, access: Access, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._access = access
        self.text = QLabel(wordWrap=True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.button = Button("Access key…")
        self.button.clicked.connect(self._open)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.text)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignLeft)
        self.refresh()

    def refresh(self) -> None:
        status = self._access.check()
        self.text.setText(f"{status.message}\n\n{status.warning}".strip())
        self.button.setVisible(bool(status.code))  # nothing to enter while not set up

    def _open(self) -> None:
        AccessDialog(self._access, parent=self).exec()
        self.refresh()


# ---------------------------------------------------------------- before the main window

def copy_profiles(connection: sqlite3.Connection, target: Path) -> None:
    """A complete copy of the user's database. A failure leaves no half-written file."""
    original = connection.execute("PRAGMA database_list").fetchone()[2]
    if original and target.exists() and os.path.samefile(original, target):
        raise OSError("This is the file the app itself uses")
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    try:
        copy = sqlite3.connect(partial)
        try:
            connection.backup(copy)
        finally:
            copy.close()
        os.replace(partial, target)
    finally:
        partial.unlink(missing_ok=True)


def _ask_copy(connection: sqlite3.Connection, parent: QWidget) -> None:
    folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    suggested = Path(folder) / f"draftiqe7-profiles-{date.today():%Y%m%d}.db"
    chosen, _ = QFileDialog.getSaveFileName(
        parent, "Save my profiles", str(suggested), "Profiles (*.db)")
    if not chosen:
        return
    try:
        copy_profiles(connection, Path(chosen))
    except (OSError, sqlite3.Error) as error:
        log.error("The profiles could not be copied: %s", type(error).__name__)
        QMessageBox.warning(
            parent, TITLE, f"The copy was not saved. Try another folder.\n\n{error}")
        return
    QMessageBox.information(
        parent, TITLE, "A copy of all profiles, rosters and drafts was saved. The originals "
                       "stay in the app.")


def allow_access(directory: Path, connection: sqlite3.Connection,
                 catalog: HeroCatalog | None = None, previous_session_crashed: bool = False,
                 access: Access | None = None) -> bool:
    """Whether the main window may open. Asks for a key only if there is no valid one."""
    access = access or Access(directory)
    status = access.check()
    log.info("Access check: %s", status.state)
    if status.opens:
        return True

    def report(parent: QWidget) -> None:
        try:
            names = [profile.name for profile in ProfileRepository(connection).list()]
            ReportDialog(Report(directory, catalog, names, previous_session_crashed),
                         parent=parent).exec()
        except Exception as error:  # never show unfiltered details instead
            log.error("The report could not be made", exc_info=True)
            QMessageBox.warning(
                parent, TITLE, f"The report could not be made ({type(error).__name__}).")

    dialog = AccessDialog(access, status, lambda parent: _ask_copy(connection, parent), report)
    # Asked again, since the key can also have become valid while the dialog was open.
    return dialog.exec() == QDialog.DialogCode.Accepted or access.check().opens
