"""Application entry point."""

import logging
import os
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports so that PyInstaller can use this file as its entry script.
from draftiqe7 import __version__
from draftiqe7.backup import finish_interrupted_restore
from draftiqe7.branding import ICON, PRODUCT, SLUG, TECHNICAL
from draftiqe7.db.database import open_database
from draftiqe7.diagnostics import FORCE_CRASH, CrashCapture, Report, force_crash
from draftiqe7.logging_setup import setup_logging
from draftiqe7.models.hero import load_hero_database
from draftiqe7.migration import migrate_legacy_data
from draftiqe7.paths import data_dir, legacy_data_dir
from draftiqe7.ui.access_dialog import allow_access
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.report_dialog import ReportDialog
from draftiqe7.ui.theme import apply_theme


TITLE = PRODUCT
log = logging.getLogger(TECHNICAL)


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
    app.setApplicationName(SLUG)
    app.setWindowIcon(QIcon(str(ICON)))
    apply_theme(app)  # before any message box, including the ones shown on failure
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
            QMessageBox.information(None, TITLE, f"{PRODUCT} is already open.")
            return 1
        return _cannot_start(OSError(f"Cannot write to {directory}"))
    try:
        try:
            legacy = legacy_data_dir()
            copied = legacy is not None and migrate_legacy_data(legacy, directory)
        except Exception as error:  # never carry on with an empty roster instead
            return _cannot_start(error)
        return _run(app, directory, run_event_loop, copied)
    finally:
        lock.unlock()


def _run(app: QApplication, directory: Path, run_event_loop: bool, copied: bool = False) -> int:
    connection = None
    capture = None
    finished_normally = False
    try:
        try:
            setup_logging(directory / "logs")
            capture = CrashCapture(directory)
            capture.start()
            log.info("Starting version %s", __version__)
            if copied:
                log.info("Copied saved data from the previous app name")
            catalog, data_problem = load_hero_database(directory)
            connection = open_database(directory / "user.db")
            interrupted = finish_interrupted_restore(connection, directory)  # before any reading
            if not allow_access(directory, connection, catalog, capture.previous_session_crashed):
                finished_normally = True
                return 0
            window = MainWindow(
                connection, catalog, directory, capture.previous_session_crashed, data_problem
            )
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
            if window.care is not None:
                window.care.offer_first_steps()
            if interrupted:
                QTimer.singleShot(0, lambda: QMessageBox.information(window, TITLE, interrupted))
            window.start_updates()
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
