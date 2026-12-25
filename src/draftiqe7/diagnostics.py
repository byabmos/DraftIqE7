"""Crash capture and the local problem report (milestone M4).

Nothing here uses the network. A report is a ZIP the user saves; every text in it
has been through the privacy filter, and the review screen shows those same texts.
"""

import faulthandler
import logging
import os
import platform
import sys
import threading
import zipfile
from collections.abc import Callable, Iterable, Mapping
from datetime import datetime
from pathlib import Path

from PySide6 import __version__ as pyside_version
from PySide6.QtCore import QtMsgType, qInstallMessageHandler, qVersion

from draftiqe7 import __version__, edition
from draftiqe7.branding import PRODUCT
from draftiqe7.db.database import SCHEMA_VERSION
from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import SCHEMA_VERSION as HERO_FORMAT
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.privacy import local_identifiers, redact

log = logging.getLogger(LOGGER_NAME)

CRASH_LOG = "crash.log"
RUNNING_MARKER = "session.running"  # present only while the app is running
CRASH_LOG_LIMIT = 200_000
REPORT_LOG_LIMIT = 300_000
FORCE_CRASH = "DRAFTIQE7_FORCE_CRASH"  # for testing: "error" or "native"


def force_crash(mode: str) -> None:
    """Fail on purpose, so that crash reporting can be checked on a real build."""
    if mode == "native":
        faulthandler._sigsegv()  # a hard crash, as a fault inside Qt would be
    elif mode == "error":
        raise RuntimeError("Forced test error")


class CrashCapture:
    """Records failures from the moment it starts until `close`."""

    def __init__(self, directory: Path, on_error: Callable[[], None] | None = None) -> None:
        self.on_error = on_error
        self.previous_session_crashed = False
        self._marker = directory / RUNNING_MARKER
        self._crash_log = directory / "logs" / CRASH_LOG
        self._file = None

    def start(self) -> None:
        self.previous_session_crashed = self._marker.exists()
        try:
            self._crash_log.parent.mkdir(parents=True, exist_ok=True)
            self._marker.write_text("running", encoding="ascii")
            self._trim()
            # Kept open: a hard crash is written here when Python can do nothing else.
            self._file = open(self._crash_log, "a", encoding="utf-8")
            self._file.write(f"--- session {datetime.now():%Y-%m-%d %H:%M:%S} {__version__}\n")
            self._file.flush()
            self._had_faulthandler = faulthandler.is_enabled()
            faulthandler.enable(self._file, all_threads=True)
        except OSError:
            log.warning("Crash capture is limited: its files cannot be written", exc_info=True)

        self._excepthook = sys.excepthook
        self._thread_hook = threading.excepthook
        sys.excepthook = self._uncaught
        threading.excepthook = self._uncaught_in_thread
        qInstallMessageHandler(self._qt_message)

    def _trim(self) -> None:
        if self._crash_log.exists() and self._crash_log.stat().st_size > CRASH_LOG_LIMIT:
            kept = self._crash_log.read_bytes()[-CRASH_LOG_LIMIT // 2:]
            self._crash_log.write_bytes(kept.partition(b"\n")[2])

    def _uncaught(self, exc_type, exc, traceback) -> None:
        self._excepthook(exc_type, exc, traceback)  # writes it to app.log
        if self.on_error and not issubclass(exc_type, KeyboardInterrupt):
            try:
                self.on_error()
            except Exception:
                log.error("Could not tell the user about an error", exc_info=True)

    def _uncaught_in_thread(self, args) -> None:
        log.critical(
            "Uncaught exception in a background task",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    def _qt_message(self, kind, context, message) -> None:
        if kind == QtMsgType.QtFatalMsg:
            log.critical("Qt: %s", message)
        elif kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            log.warning("Qt: %s", message)

    def close(self, clean: bool) -> None:
        """`clean` is False when the app failed, so the next start can say so."""
        sys.excepthook = self._excepthook
        threading.excepthook = self._thread_hook
        qInstallMessageHandler(None)
        if self._file is not None:
            faulthandler.disable()
            if self._had_faulthandler and sys.__stderr__ is not None:
                faulthandler.enable(sys.__stderr__)
            self._file.close()
            self._file = None
        if clean:
            try:
                self._marker.unlink(missing_ok=True)
            except OSError:
                log.warning("Could not record a normal exit", exc_info=True)


def _read(*paths: Path) -> str:
    parts = []
    for path in paths:
        try:
            parts.append(path.read_text(encoding="utf-8", errors="replace"))
        except FileNotFoundError:
            pass
        except OSError as error:
            parts.append(f"[{path.name} could not be read: {type(error).__name__}]\n")
    return "".join(parts)


def _latest(text: str) -> str:
    """The newest part, cut at a line. Call only on text that is already filtered."""
    if not text:
        return "Nothing recorded.\n"
    if len(text) <= REPORT_LOG_LIMIT:
        return text
    return "[older lines left out]\n" + text[-REPORT_LOG_LIMIT:].partition("\n")[2]


class Report:
    """One problem report. The logs are read and filtered once, when it is made."""

    def __init__(
        self,
        directory: Path,
        catalog: HeroCatalog | None,
        profile_names: Iterable[str] = (),
        previous_session_crashed: bool = False,
        env: Mapping[str, str] | None = None,
        draft: str = "",
    ) -> None:
        users, computers = local_identifiers(env)
        self._names = {
            "user_names": users,
            "computer_names": computers,
            "profile_names": list(profile_names),
        }
        heroes = (
            f"{catalog.dataset_kind} {catalog.data_version}, format {HERO_FORMAT}, "
            f"{len(catalog.heroes)} heroes"
            if catalog
            else "not loaded"
        )
        self._system = "\n".join(
            [
                f"{PRODUCT} problem report",
                f"Created: {datetime.now():%Y-%m-%d %H:%M}",
                f"App version: {__version__} ({'packaged' if getattr(sys, 'frozen', False) else 'source'})",
                f"Edition: {edition.name()}",
                f"System: {platform.platform()}",
                f"Python: {platform.python_version()}, PySide6: {pyside_version}, Qt: {qVersion()}",
                f"Database format: {SCHEMA_VERSION}",
                f"Hero data: {heroes}",
                f"Previous session ended unexpectedly: {'yes' if previous_session_crashed else 'no'}",
            ]
        )
        logs = directory / "logs"
        self._log = _latest(self._filter(_read(logs / "app.log.1", logs / "app.log")))
        self._crash = _latest(self._filter(_read(logs / CRASH_LOG)))
        self._draft = self._filter(draft)

    def _filter(self, text: str) -> str:
        return redact(text, **self._names)

    def files(self, steps: str) -> dict[str, str]:
        """Exactly what the ZIP will hold, by file name."""
        report = f"{self._system}\n\nSteps to reproduce:\n{steps.strip() or '(not described)'}\n"
        files = {
            "report.txt": self._filter(report),
            "log.txt": self._log,
            "crash.txt": self._crash,
        }
        return files | {"draft.txt": self._draft} if self._draft else files

    def export(self, path: Path, steps: str, screenshot: bytes | None = None) -> None:
        """Write the ZIP. A failure leaves no half-written file behind."""
        partial = path.with_name(path.name + ".part")
        try:
            with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, text in self.files(steps).items():
                    archive.writestr(name, text)
                if screenshot is not None:
                    archive.writestr("screenshot.png", screenshot)
            os.replace(partial, path)
        finally:
            partial.unlink(missing_ok=True)
