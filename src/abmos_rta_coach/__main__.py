"""Application entry point."""

import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports so that PyInstaller can use this file as its entry script.
from abmos_rta_coach import __version__
from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.diagnostics import FORCE_CRASH, CrashCapture, Report, force_crash
from abmos_rta_coach.logging_setup import setup_logging
from abmos_rta_coach.models.hero import load_sample_catalog
from abmos_rta_coach.paths import data_dir
from abmos_rta_coach.ui.main_window import MainWindow
from abmos_rta_coach.ui.report_dialog import ReportDialog


TITLE = "Abmos RTA Coach"
log = logging.getLogger("abmos_rta_coach")


def _cannot_start(error: Exception, directory: Path | None = None) -> int:
    log.critical("Could not start", exc_info=error)
    message = f"The app could not start. Your saved data has not been deleted.\n\n{error}"
    buttons = QMessageBox.StandardButton.Close
    if directory is not None:
        message += "\n\nChoose Save to make a problem report."
        buttons |= QMessageBox.StandardButton.Save
    if QMessageBox.critical(None, TITLE, message, buttons) == QMessageBox.StandardButton.Save:
        try:
            ReportDialog(Report(directory, None)).exec()
        except Exception:
            log.error("The report could not be made", exc_info=True)
    return 1


def _tell_user(window: MainWindow) -> None:
    """Say once that something failed, and offer a report."""
    answer = QMessageBox.warning(
        window,
        TITLE,
        "Something went wrong. Changes already saved are kept.\n\nMake a problem report?",
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    if answer == QMessageBox.StandardButton.Yes:
        window.open_report()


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
    capture = None
    finished_normally = False
    try:
        try:
            setup_logging(directory / "logs")
            capture = CrashCapture(directory)
            capture.start()
            log.info("Starting version %s", __version__)
            catalog = load_sample_catalog()
            connection = open_database(directory / "user.db")
            window = MainWindow(connection, catalog, directory, capture.previous_session_crashed)
        except Exception as error:  # a windowed app would otherwise vanish silently
            return _cannot_start(error, directory)

        told = []

        def on_error() -> None:
            # Only the screen's own thread may open a box, and one is enough.
            if not told and threading.current_thread() is threading.main_thread():
                told.append(True)
                QTimer.singleShot(0, lambda: _tell_user(window))

        window.show()
        result = 0
        if run_event_loop:
            capture.on_error = on_error
            mode = os.environ.get(FORCE_CRASH)
            if mode:
                QTimer.singleShot(500, lambda: force_crash(mode))
            result = app.exec()
        finished_normally = True
        return result
    finally:
        if capture is not None:
            capture.close(clean=finished_normally)
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    sys.exit(main())
