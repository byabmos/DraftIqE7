"""Application entry point."""

import gc
import logging
import os
import ssl
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QIcon, QImageReader
from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports so that PyInstaller can use this file as its entry script.
from draftiqe7 import __version__, edition
from draftiqe7.access.checking import Access
from draftiqe7.app_update.files import Ready
from draftiqe7.app_update.notice import UpdateProblem
from draftiqe7.backup import finish_interrupted_restore
from draftiqe7.branding import ICON, PRODUCT, SLUG, TECHNICAL
from draftiqe7.db.database import open_database
from draftiqe7.diagnostics import FORCE_CRASH, CrashCapture, Report, force_crash
from draftiqe7.logging_setup import setup_logging
from draftiqe7.models.hero import load_hero_database
from draftiqe7.migration import migrate_legacy_data
from draftiqe7.paths import data_dir, legacy_data_dir
from draftiqe7.ui.access_dialog import AccessDialog, allow_access
from draftiqe7.ui.controls import watch_screens
from draftiqe7.ui.main_window import MainWindow
from draftiqe7.ui.report_dialog import ReportDialog
from draftiqe7.ui.theme import apply_theme


TITLE = PRODUCT
log = logging.getLogger(TECHNICAL)

SELF_CHECK = "--self-check"  # followed, if wanted, by a file for the outcome
PICTURE_FORMATS = {"png", "jpeg", "webp", "ico"}  # hero pictures and our own icon


def _announce_running() -> int | None:
    """Lets the installer and uninstaller see that the app is open. Windows frees it at exit."""
    if sys.platform == "win32":
        import ctypes
        return ctypes.windll.kernel32.CreateMutexW(None, False, "DraftIqE7.Running")
    return None


def _start_installer(installer: Ready, mark: int | None, run_event_loop: bool) -> int:
    """The very last thing: the data is closed, and the app no longer counts as running.

    If the installer cannot be started, nothing has changed and the app opens again.
    """
    if mark:
        import ctypes
        ctypes.windll.kernel32.CloseHandle(mark)
    try:
        installer.start()
        return 0
    except UpdateProblem as problem:
        QMessageBox.warning(
            None, TITLE, f"The update was not installed. {problem}.\n\nVersion {__version__} goes "
            "on working and opens again now. Your data is as it was.")
        return main(run_event_loop)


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


class _Clock:
    """How long each step of the start took, for the log: a slow start shows where it was."""

    def __init__(self) -> None:
        self._last, self._steps = time.perf_counter(), []

    def now(self, step: str) -> None:
        before, self._last = self._last, time.perf_counter()
        self._steps.append(f"{step} {self._last - before:.1f} s")

    def __str__(self) -> str:
        return ", ".join(self._steps)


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
    mark = _announce_running()
    installer: list[Ready] = []
    try:
        try:
            legacy = legacy_data_dir()
            copied = legacy is not None and migrate_legacy_data(legacy, directory)
        except Exception as error:  # never carry on with an empty roster instead
            return _cannot_start(error)
        result = _run(app, directory, run_event_loop, copied, installer)
    finally:
        lock.unlock()
    return _start_installer(installer[0], mark, run_event_loop) if installer else result


def _run(app: QApplication, directory: Path, run_event_loop: bool, copied: bool,
         installer: list[Ready]) -> int:
    """`installer` receives a new version that is to be started once everything is closed."""
    connection = None
    capture = None
    finished_normally = False
    try:
        try:
            setup_logging(directory / "logs")
            capture = CrashCapture(directory)
            capture.start()
            edition.start(directory)  # the small file is read here, once
            log.info("Starting version %s, edition: %s", __version__, edition.name())
            if copied:
                log.info("Copied saved data from the previous app name")
            took = _Clock()
            gc.disable()  # nothing to clean up while the window is built, and looking takes time
            catalog, data_problem = load_hero_database(directory)
            took.now("heroes")
            connection = open_database(directory / "user.db")
            took.now("saved data")
            interrupted = finish_interrupted_restore(connection, directory)  # before any reading
            if not allow_access(directory, connection, catalog, capture.previous_session_crashed):
                finished_normally = True
                return 0
            window = MainWindow(
                connection, catalog, directory, capture.previous_session_crashed, data_problem
            )
            took.now("window")
        except Exception as error:  # a windowed app would otherwise vanish silently
            return _cannot_start(error, directory)

        told = []

        def on_error() -> None:
            # Only the screen's own thread may open a box, and one is enough.
            if not told and threading.current_thread() is threading.main_thread():
                told.append(True)
                QTimer.singleShot(0, lambda: _tell_user(window))

        watch_screens(window)  # so that it fits the screen it is on, now and later
        window.show()
        took.now("shown")
        gc.enable()
        gc.freeze()  # what is there now stays, so it need not be looked through again
        log.info("Opening took: %s", took)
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
            if window.app_update is not None and window.app_update.ready:
                installer.append(window.app_update.ready)
                window.deleteLater()  # should the app have to open again in this process
        finished_normally = True
        return result
    finally:
        gc.enable()
        if capture is not None:
            capture.close(clean=finished_normally)
        if connection is not None:
            connection.close()


def self_check(report: Path | None = None) -> int:
    """Build every screen once with no data, and return 0 if nothing failed.

    For a freshly built program, to notice a part of Qt or a data file that was left out.
    No window is shown (grab draws without one), the player's folder is not touched and
    nothing uses the network. A windowed program has no console, hence the report file.
    """
    failures: list[str] = []
    opened: list[str] = []
    old_hook = sys.excepthook
    # Errors in Qt's drawing and event code never reach the caller, only this hook.
    sys.excepthook = lambda kind, error, trace: failures.append(
        "".join(traceback.format_exception(kind, error, trace)))
    try:
        app = QApplication.instance() or QApplication(sys.argv[:1])
        apply_theme(app)
        readable = {bytes(name).decode() for name in QImageReader.supportedImageFormats()}
        if missing := PICTURE_FORMATS - readable:
            failures.append(f"Qt cannot read these pictures: {', '.join(sorted(missing))}")
        if QIcon(str(ICON)).pixmap(34, 34).isNull():
            failures.append("The app's own icon cannot be read")
        ssl.create_default_context()  # downloads need it
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            _open_every_screen(app, Path(folder), opened, failures)
    except Exception:
        failures.append(traceback.format_exc())
    finally:
        sys.excepthook = old_hook
    text = "\n".join([f"{PRODUCT} {__version__} self-check", f"Screens: {', '.join(opened)}",
                      *failures, "FAILED" if failures else "PASSED"]) + "\n"
    if report is not None:
        report.write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        sys.stdout.buffer.write(text.encode("utf-8"))
    return 1 if failures else 0


def _open_every_screen(app: QApplication, directory: Path, opened: list[str],
                       failures: list[str]) -> None:
    catalog, problem = load_hero_database(directory)
    connection = open_database(directory / "user.db")
    window = None
    try:
        window = MainWindow(connection, catalog, directory, data_problem=problem)
        window.resize(1260, 760)
        for name, page in window.every_page():
            window.show_page(page)
            app.processEvents()
            if window.grab().isNull():
                failures.append(f"The {name} screen could not be drawn")
            opened.append(name)
        for name, dialog in (("Report a Bug", window.report_dialog()),
                             ("Access key", AccessDialog(Access(directory)))):
            if dialog.grab().isNull():
                failures.append(f"{name} could not be drawn")
            opened.append(name)
            dialog.deleteLater()
    finally:
        if window is not None:
            window.close()
            window.deleteLater()
        connection.close()


if __name__ == "__main__":
    if SELF_CHECK in sys.argv:
        after = sys.argv[sys.argv.index(SELF_CHECK) + 1:]
        sys.exit(self_check(Path(after[0]) if after else None))
    sys.exit(main())
