"""Which edition this is, in Settings, and how the tester version is turned on or off by hand.

Usually the installer has put the small file in its place. Here it can be chosen when that did
not happen. Whatever is changed holds from the next start, because the file is read once.
"""

import logging
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog, QMessageBox

from draftiqe7 import edition
from draftiqe7.ui.controls import Button
from draftiqe7.ui.settings_page import Line

TITLE = "Edition"
_AGAIN = "Close the app and open it again."

log = logging.getLogger("draftiqe7")


class EditionLine(Line):
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self.choose_button = Button("Choose the small file…")
        self.choose_button.clicked.connect(self._ask)
        self.off_button = Button("Turn off")
        self.off_button.setAccessibleName("Turn the tester version off on this PC")
        self.off_button.clicked.connect(self._ask_off)
        super().__init__("info", controls=(self.choose_button, self.off_button))
        tester = edition.is_tester()
        damaged = not tester and (directory / edition.MARKER).exists()
        self.say(f"Edition: {edition.name()}",
                 "With a guide for testers and questions in the Library." if tester else
                 "The small file for testers is damaged, so it is not used. Choose it again "
                 "from the testers' folder." if damaged else
                 f"For testers: the file {edition.MARKER} from your folder turns the tester "
                 "version on.")
        self.choose_button.setVisible(not tester)
        self.off_button.setVisible(tester)

    def _ask(self) -> None:
        folder = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation)
        name, _ = QFileDialog.getOpenFileName(self, "Choose the small file", folder,
                                              "Text files (*.txt)")
        if name:
            self.take(Path(name))

    def take(self, path: Path) -> None:
        if not edition.is_marker(path):
            QMessageBox.warning(self, TITLE, f"This is not the file {edition.MARKER} from the "
                                "testers' folder. Nothing was changed.")
            return
        self._change(edition.turn_on, "The tester version is ready")

    def _ask_off(self) -> None:
        if QMessageBox.question(
                self, TITLE, "Turn the tester version off on this PC? Your heroes, drafts and "
                "settings stay.") == QMessageBox.StandardButton.Yes:
            self._change(edition.turn_off, "The tester version is off")

    def _change(self, action, said: str) -> None:
        try:
            action(self._directory)
        except OSError:
            log.warning("The edition could not be changed", exc_info=True)
            QMessageBox.warning(self, TITLE, "This could not be stored. Nothing was changed.")
            return
        self.say(said, _AGAIN)
        self.choose_button.hide()
        self.off_button.hide()
