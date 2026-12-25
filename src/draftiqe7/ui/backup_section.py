"""Settings: save a backup of everything the player has entered, and put one back.

A file is only looked at when it is chosen. Nothing changes until the player has seen what
it holds and what is here, and has pressed Restore.
"""

import logging
import sqlite3
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, Signal
from PySide6.QtGui import QFontMetricsF
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.backup import (
    SUFFIX,
    Backup,
    BackupFileError,
    Contents,
    Mode,
    create_backup,
    present_contents,
    read_backup,
    restore,
    safety_folder,
)
from draftiqe7.ui.controls import Button, Notice
from draftiqe7.ui.icons import icon
from draftiqe7.ui.theme import GAP

log = logging.getLogger("draftiqe7")

TITLE = "Backup and restore"
_HOLDS = ("A backup is one file with every profile, roster, speed, playstyle, draft with its "
          "result and note, feedback, setting, imported gear and your reviews of counters and "
          "synergies.")
_LEAVES = ("It never holds your access key, hero data, pictures, statistics or logs. Keep it "
           "somewhere else than this PC, for example on a USB stick.")
_WHAT = {
    Mode.ADD: "Nothing here is changed or removed. A profile whose name is taken gets "
              "\"(restored)\" after it. Settings of this PC stay. Reviews are taken only if "
              "there are none here.",
    Mode.REPLACE: "The profiles, rosters, drafts, settings and imported gear on this PC are "
                  "replaced by those of the file. Reviews are replaced if the file holds some. "
                  "A safety copy of what is here is made first.",
}


def _text(text: str = "", name: str = "") -> QLabel:
    label = QLabel(text, objectName=name)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.PlainText)  # names in it come from files
    label.setMinimumWidth(1)  # long words never widen the window
    return label


def _listed(contents: Contents) -> str:
    return "\n".join(f"• {line}" for line in contents.lines)


def _panel(title: str) -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame(objectName="panel")
    column = QVBoxLayout(panel)
    column.setContentsMargins(14, 10, 14, 12)
    column.setSpacing(8)
    heading = QLabel(title, objectName="dialogTitle")
    heading.setWordWrap(True)
    column.addWidget(heading)
    return panel, column


def _row(*widgets: QWidget) -> QHBoxLayout:
    row = QHBoxLayout()
    for widget in widgets:
        row.addWidget(widget)
    row.addStretch()
    return row


@contextmanager
def _working():
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


class BackupSection(QWidget):
    stored = Signal()  # a backup was saved and checked
    restored = Signal(object)  # a backup.Restored: everything shown has to be read again

    def __init__(self, connection: sqlite3.Connection, directory: Path,
                 prepare: Callable[[], str | None] = lambda: None, parent=None) -> None:
        """`prepare` stores what is still only on the screen. It returns why a backup or a
        restore cannot happen just now, or None."""
        super().__init__(parent)
        self._db, self._directory, self._prepare = connection, directory, prepare
        self._backup: Backup | None = None
        self._wide: bool | None = None

        self.saving, column = _panel("Save a backup")
        self.here = _text(name="muted")
        self.save_button = Button(
            icon("finish"), "Save a backup…")
        self.save_button.clicked.connect(self.save_backup)
        self.saved = Notice()
        self.saved.hide()
        for part in (_text(_HOLDS), _text(_LEAVES, "muted"), self.here):
            column.addWidget(part)
        column.addLayout(_row(self.save_button))
        column.addWidget(self.saved)
        column.addStretch()

        self.restoring, column = _panel("Restore")
        self.choose_button = Button("Choose a backup file…")
        self.choose_button.clicked.connect(self.ask_file)
        self.safety_button = Button("Safety copies…")
        self.safety_button.setToolTip("What was here before each restore and each update of the app")
        self.safety_button.clicked.connect(self.ask_safety_copy)
        self.said = Notice()
        self.said.hide()
        column.addWidget(_text("You see what a file holds before anything changes."))
        column.addLayout(_row(self.choose_button, self.safety_button))
        column.addWidget(self.said)

        self.preview = QWidget()
        inside = QVBoxLayout(self.preview)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(8)
        self.file_title = _text(name="heroName")
        self.file_holds = _text()
        self.present_title = _text("On this PC now", "muted")
        self.present = _text(name="muted")
        self.modes = {Mode.ADD: QRadioButton("Add its profiles beside mine"),
                      Mode.REPLACE: QRadioButton("Replace everything here")}
        group = QButtonGroup(self)
        for mode, button in self.modes.items():
            group.addButton(button)
            button.toggled.connect(self._explain)
        self.explained = _text()
        self.restore_button = Button("Restore", objectName="primary")
        self.restore_button.clicked.connect(self.restore_chosen)
        self.cancel_button = Button(icon("close"), "Cancel")
        self.cancel_button.clicked.connect(self.cancel)
        for part in (self.file_title, self.file_holds, self.present_title, self.present,
                     *self.modes.values(), self.explained):
            inside.addWidget(part)
        inside.addLayout(_row(self.restore_button, self.cancel_button))
        self.preview.hide()
        column.addWidget(self.preview)
        column.addStretch()

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(GAP)
        self._arrange()

    # Shape

    def _arrange(self) -> None:
        """Side by side where both have room for their words."""
        wide = self.width() >= 130 * QFontMetricsF(self.font()).horizontalAdvance("0")
        if wide == self._wide:
            return
        self._wide = wide
        for panel in (self.saving, self.restoring):
            self._grid.removeWidget(panel)
        self._grid.addWidget(self.saving, 0, 0)
        self._grid.addWidget(self.restoring, *((0, 1) if wide else (1, 0)))
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(1, 1 if wide else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()

    # What is here

    def refresh(self) -> None:
        try:
            self.here.setText("It will hold now:\n" + _listed(
                present_contents(self._db, self._directory)))
        except BackupFileError as error:
            self.here.setText(str(error))

    def _ready(self, notice: Notice) -> bool:
        why = self._prepare()
        if why:
            notice.say(why, "warning")
        return not why

    # Saving

    def save_backup(self) -> None:
        if not self._ready(self.saved):
            return
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation)
        suggested = Path(folder) / f"draftiqe7-backup-{date.today():%Y%m%d}{SUFFIX}"
        chosen, _ = QFileDialog.getSaveFileName(
            self, "Save a backup", str(suggested), f"Backups (*{SUFFIX})")
        if not chosen:
            return
        target = Path(chosen)
        if not target.suffix:
            target = target.with_name(target.name + SUFFIX)
        try:
            with _working():
                contents = create_backup(self._db, self._directory, target)
        except BackupFileError as error:
            self.saved.say(f"No backup was saved. {error}", "warning")
            return
        self.saved.say(f"Saved and checked: {target}\nIt holds:\n{_listed(contents)}", "info")
        self.refresh()
        self.stored.emit()

    # Restoring

    def ask_file(self) -> None:
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation)
        self._ask_in(folder)

    def ask_safety_copy(self) -> None:
        folder = safety_folder(self._directory)
        if not folder.is_dir():
            self.said.say("There is no safety copy yet. One is made before each restore, and "
                          "before the app updates itself.", "info")
            return
        self._ask_in(str(folder))

    def _ask_in(self, folder: str) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Choose a backup", folder,
            f"Backups (*{SUFFIX} *.db *.bak);;All files (*)")
        if chosen:
            self.look_at(Path(chosen))

    def look_at(self, path: Path) -> None:
        """Check a file and show what it holds. Changes nothing."""
        self.cancel()
        try:
            with _working():
                backup = read_backup(path)
                present = present_contents(self._db, self._directory)
        except BackupFileError as error:
            self.said.say(f"This file cannot be restored. {error}", "warning")
            return
        self._backup = backup
        self.file_title.setText(backup.name)
        made = (f"Made on {backup.made} with version {backup.app_version}." if backup.made
                else "A copy of the database, without reviews.")
        self.file_holds.setText("\n".join([made, _listed(backup.contents), *backup.remarks]))
        self.present.setText(_listed(present))
        # On a new PC, where nothing has been entered, adding would leave an empty profile.
        untouched = not any(p.heroes or p.drafts or p.playstyles for p in present.profiles)
        self.modes[Mode.REPLACE if untouched else Mode.ADD].setChecked(True)
        self._explain()
        self.preview.show()
        self.restore_button.setFocus()

    def _mode(self) -> Mode:
        return Mode.REPLACE if self.modes[Mode.REPLACE].isChecked() else Mode.ADD

    def _explain(self) -> None:
        self.explained.setText(_WHAT[self._mode()])

    def cancel(self) -> None:
        had_focus = self.preview.isAncestorOf(QApplication.focusWidget())
        self._backup = None
        self.preview.hide()
        self.said.hide()
        if had_focus:
            self.choose_button.setFocus()

    def _sure(self) -> bool:
        return QMessageBox.question(
            self, "Replace everything here",
            "Replace the profiles, rosters and drafts on this PC with those of the file?\n\n"
            "A safety copy of what is here is made first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def restore_chosen(self) -> None:
        backup, mode = self._backup, self._mode()
        if backup is None or (mode is Mode.REPLACE and not self._sure()):
            return
        if not self._ready(self.said):
            return
        try:
            with _working():
                result = restore(self._db, self._directory, backup, mode)
        except BackupFileError as error:
            self.said.say(str(error), "warning")
            return
        self.cancel()
        self.restored.emit(result)
        came = ", ".join(result.names)
        self.said.say(
            f"Restored: {came}.\nWhat was here before is kept in {result.safety_copy}", "info")
        self.refresh()
