"""Runs the app's own updates beside the screen: looking, offering, copying, handing over.

It lives on the screen's own thread. Whatever touches the folder runs in a worker thread
that only puts messages into a queue, so a folder that is slow or gone never holds up the
window, and an answer that comes after stopping or closing is not heard.

The installer is not started here. The window closes first, and __main__.py starts it when
the data is closed and the app no longer counts as running.
"""

import logging
import queue
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from draftiqe7 import __version__
from draftiqe7.access.public_keys import PublicKeysError, load_public_keys
from draftiqe7.app_update import files
from draftiqe7.app_update.files import Found, Ready, Stopped
from draftiqe7.app_update.notice import Notice, UpdateProblem, numbers
from draftiqe7.backup import BackupFileError, copy_before_update
from draftiqe7.updates.files import JsonFile

SETTING = "app_update_folder"
NOT_SET_UP = ("This is not set up yet: this version of the app holds no public key of the owner. "
              "So no new version could be checked, and the app looks for none.")
START_AFTER = 5000  # milliseconds: opening the app comes first
WATCH = 1000  # how often to see whether a draft has begun or ended

log = logging.getLogger("draftiqe7")


class AppUpdate(QObject):
    changed = Signal()  # something that a screen shows
    leave = Signal()  # all is prepared: the window has to close

    def __init__(
        self,
        directory: Path,
        connection: sqlite3.Connection,
        settings,  # get(key) and set(key, value), as AppSettings has them
        *,
        in_draft: Callable[[], bool] = lambda: False,
        prepare: Callable[[], str | None] = lambda: None,
        version: str = __version__,
        keys: tuple | None = None,
        parent=None,
    ) -> None:
        """`prepare` stores what is still only on the screen. It returns why the app cannot be
        left just now, or None. `keys` are the app's own unless a test gives others."""
        super().__init__(parent)
        self._directory, self._db, self._settings = directory, connection, settings
        self._in_draft, self._prepare = in_draft, prepare
        self.version, self._own = version, directory / files.FOLDER
        self.unusable: str | None = None  # why this does nothing at all
        try:
            self._keys = load_public_keys() if keys is None else keys
            if not self._keys:
                self.unusable = NOT_SET_UP
        except PublicKeysError as error:
            self._keys, self.unusable = (), f"{error}, so no new version can be checked."

        self.words, self.warning = "", False  # how the last look ended
        self.offer: Notice | None = None  # a newer version, checked in the folder
        self.put_off = False  # Later was chosen: quiet until the next start
        self.copied: int | None = None  # bytes, while the installer is being copied
        self.failure = ""  # why the last attempt to update did not go ahead
        self.ready: Ready | None = None  # for __main__.py, once the window has closed

        self._memory = JsonFile(self._own / "state.json", "The note about new versions")
        self._mail: queue.SimpleQueue = queue.SimpleQueue()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._copy: Ready | None = None  # checked, and only waiting for an open question
        self._wanted = self._closed = False
        self._drafting = False
        self._post = self._timer(100, self._empty)
        self._watch = self._timer(WATCH, self._look_around)

    def _timer(self, interval: int, action: Callable[[], None]) -> QTimer:
        timer = QTimer(self, interval=interval)
        timer.timeout.connect(action)
        return timer

    # ---------------------------------------------------------------- the folder

    @property
    def folder(self) -> Path | None:
        try:
            named = self._settings.get(SETTING)
        except sqlite3.Error:
            return None
        return Path(named) if named else None

    def use_folder(self, folder: Path | None) -> None:
        """Name the folder, or none any more. May raise sqlite3.Error, as every setting."""
        self._settings.set(SETTING, str(folder) if folder else "")
        self._end_work()
        self.offer, self.failure, self.words, self.warning = None, "", "", False
        self.changed.emit()
        self.look()

    # ---------------------------------------------------------------- looking

    @property
    def looking(self) -> bool:
        return self._thread is not None and self.copied is None

    @property
    def waiting(self) -> bool:
        """Whether a look waits for the draft to end."""
        return self._wanted

    def start(self) -> None:
        """Once the window is open. Without this nothing ever happens by itself."""
        files.tidy(self._own)
        QTimer.singleShot(START_AFTER, self, self.look)

    def look(self) -> None:
        """Look into the folder, now or as soon as the draft has ended."""
        if self._closed or self.unusable or self.folder is None or self.copied is not None:
            return
        if self._in_draft():
            self._wanted = True
            self._watch.start()
            self.changed.emit()
            return
        self._wanted, self.put_off = False, False
        self._work(files.look, self.folder, self._keys, self.version, self._seen())
        self.changed.emit()

    def _seen(self) -> int:
        number = self._memory.load().get("number")
        return number if type(number) is int and number > 0 else 0

    def _remember(self, **what) -> None:
        self._memory.save(self._memory.load() | what)

    def _unfinished(self) -> str | None:
        """The version whose installer was started, although this one is still in use."""
        started = self._memory.load().get("started")
        try:
            return started if numbers(started) > numbers(self.version) else None
        except ValueError:
            return None

    def _looked(self, found: Found) -> None:
        if found.number > self._seen():
            self._remember(number=found.number)
        self.offer, self.words, self.warning = found.notice, found.words, found.warning
        self.failure = ""
        if self.offer is not None:
            log.info("Version %s of the app is in the folder", self.offer.version)
            if self.offer.version == self._unfinished():
                self.failure = "The last attempt to install it did not finish"
            self._drafting = self._in_draft()
            self._watch.start()

    # ---------------------------------------------------------------- offering

    @property
    def offered(self) -> bool:
        """Whether to show the offer now: never during a draft."""
        return self.offer is not None and not self.put_off and not self._drafting

    def _look_around(self) -> None:
        drafting = self._in_draft()
        if drafting != self._drafting:
            self._drafting = drafting
            self.changed.emit()
        if self._wanted and not drafting:
            self.look()
        elif self._copy is not None:
            self._hand_over(self._copy)
        elif (self.offer is None or self.put_off) and not self._wanted:
            self._watch.stop()

    def later(self) -> None:
        """Also while copying, which it stops."""
        self._end_work()
        self.put_off, self.failure = True, ""
        self.changed.emit()

    # ---------------------------------------------------------------- updating

    def update_now(self) -> None:
        if self.offer is None or self.copied is not None or self.folder is None:
            return
        self.failure, self.copied = "", 0
        self._work(files.fetch, self.folder, self.offer, self._own, says=True)
        self.changed.emit()

    def _hand_over(self, copy: Ready) -> None:
        """The copy is checked: save everything, then let the window close."""
        if self._in_draft():  # begun while copying; the offer comes back after it
            self._give_up("")
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget():
            self._copy = copy  # nothing is closed under an open question
            self._watch.start()
            return
        self._copy = None
        why = self._prepare()
        if why:
            self._give_up(why)
            return
        try:
            copy_before_update(self._db, self._directory)
        except (BackupFileError, OSError, sqlite3.Error) as error:
            log.warning("No safety copy before the update", exc_info=True)
            self._give_up(str(error))
            return
        self._remember(started=copy.notice.version)
        log.info("Closing for the update to version %s", copy.notice.version)
        self.ready = copy
        self.leave.emit()

    def _give_up(self, why: str) -> None:
        self._copy, self.copied, self.failure = None, None, why.rstrip(".")
        self.changed.emit()

    # ---------------------------------------------------------------- beside the screen

    def _work(self, action: Callable, *given, says: bool = False) -> None:
        """Run it in a thread of its own. A thread that is still stuck is left behind."""
        self._stop.set()
        self._stop = stop = threading.Event()
        self._mail = mail = queue.SimpleQueue()
        extra = (lambda done: mail.put(done),) if says else ()

        def run() -> None:
            try:
                mail.put(action(*given, stop, *extra))
            except (Stopped, UpdateProblem) as end:
                mail.put(end)
            except Exception as error:
                log.error("Looking for a new version failed", exc_info=True)
                mail.put(UpdateProblem(files.explained(error) if isinstance(error, OSError)
                                       else "Something unexpected went wrong"))

        self._thread = threading.Thread(target=run, name="app update", daemon=True)
        self._thread.start()
        self._post.start()

    def _end_work(self) -> None:
        self._stop.set()
        self._mail = queue.SimpleQueue()  # whatever the old thread still says is not read
        self._post.stop()
        self._thread = self._copy = self.copied = None

    def _empty(self) -> None:
        """Read what the thread has said."""
        said = None
        while not self._mail.empty():
            said = self._mail.get()
            if not isinstance(said, int):
                break
        if said is None:
            return
        if isinstance(said, int):
            self.copied = said
            self.changed.emit()
            return
        copying = self.copied is not None
        self._post.stop()
        self._thread = None
        if isinstance(said, Found):
            self._looked(said)
        elif isinstance(said, Ready):
            self._hand_over(said)
        elif copying:
            self._give_up(str(said))
        else:
            self.offer, self.words, self.warning = None, f"{str(said).rstrip('.')}.", True
        self.changed.emit()

    def close(self) -> None:
        """Quick, whatever is going on."""
        self._closed = True
        self._stop.set()
        self._post.stop()
        self._watch.stop()


__all__ = ["NOT_SET_UP", "SETTING", "AppUpdate"]
