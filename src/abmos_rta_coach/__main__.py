"""Application entry point."""

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports so that PyInstaller can use this file as its entry script.
from abmos_rta_coach import __version__
from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.logging_setup import setup_logging
from abmos_rta_coach.models.hero import load_sample_catalog
from abmos_rta_coach.paths import data_dir
from abmos_rta_coach.ui.main_window import MainWindow


TITLE = "Abmos RTA Coach"
log = logging.getLogger("abmos_rta_coach")


def _cannot_start(error: Exception) -> int:
    log.critical("Could not start", exc_info=error)
    QMessageBox.critical(
        None, TITLE, f"The app could not start. Your saved data has not been deleted.\n\n{error}"
    )
    return 1


def main(run_event_loop: bool = True) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    try:
        directory = data_dir()
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        return _cannot_start(error)

    # Two copies writing the same data would show each other stale choices.
    lock = QLockFile(str(directory / "app.lock"))
    lock.setStaleLockTime(0)  # only a lock whose program has ended counts as stale
    if not lock.tryLock(0):
        if lock.error() == QLockFile.LockError.LockFailedError:
            QMessageBox.information(None, TITLE, "Abmos RTA Coach is already open.")
            return 1
        return _cannot_start(OSError(f"Cannot write to {directory}"))
    try:
        return _run(app, directory, run_event_loop)
    finally:
        lock.unlock()


def _run(app: QApplication, directory: Path, run_event_loop: bool) -> int:
    connection = None
    try:
        try:
            setup_logging(directory / "logs")
            log.info("Starting version %s", __version__)
            catalog = load_sample_catalog()
            connection = open_database(directory / "user.db")
            window = MainWindow(connection, catalog)
        except Exception as error:  # a windowed app would otherwise vanish silently
            return _cannot_start(error)
        window.show()
        return app.exec() if run_event_loop else 0
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    sys.exit(main())
