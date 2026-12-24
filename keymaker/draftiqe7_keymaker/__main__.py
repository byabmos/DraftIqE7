"""Starts the key maker's window."""

import sys

from PySide6.QtCore import QLockFile
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from draftiqe7.branding import ICON
from draftiqe7.ui.theme import apply_theme
from draftiqe7_keymaker.maker import KeyMaker, default_folder
from draftiqe7_keymaker.vault import KeyMakerError
from draftiqe7_keymaker.window import TITLE, KeyMakerWindow


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON)))
    apply_theme(app)
    folder = default_folder()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(folder / "app.lock"))  # two copies would overwrite each other
        lock.setStaleLockTime(0)
        if not lock.tryLock(0):
            QMessageBox.information(None, TITLE, "The key maker is already open.")
            return 1
        window = KeyMakerWindow(KeyMaker(folder))
    except (KeyMakerError, OSError) as error:
        QMessageBox.critical(None, TITLE, f"The key maker cannot start.\n\n{error}\n\n"
                                          "To use a backup, copy both of its files into this "
                                          f"folder:\n{folder}")
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
