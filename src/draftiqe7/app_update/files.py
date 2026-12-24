"""Reading in the update folder, copying the installer, and starting the copy.

Everything here but `Ready.start` may take long, since the folder can be on a slow or
absent network, so it runs beside the screen. `stop` ends it at the next block.
"""

from __future__ import annotations

import errno
import hashlib
import logging
import os
import stat
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import BinaryIO

from draftiqe7.app_update.notice import (
    MAX_NOTICE,
    NOTICE,
    Notice,
    UpdateProblem,
    numbers,
    read_notice,
)

FOLDER = "app_update"  # inside the user data folder
BLOCK = 1024 * 1024
# The installer shows how far it is, asks nothing and opens the app again. The last one is
# our own: see OpenAgain in installer/draftiqe7.iss.
ARGUMENTS = ("/SILENT", "/NORESTART", "/OPENAGAIN=1")

log = logging.getLogger("draftiqe7")


class Stopped(Exception):
    """The player, or the end of the program, has stopped it."""


@dataclass(frozen=True)
class Found:
    """What a look into the folder has brought."""

    number: int  # of the notice, to remember
    notice: Notice | None  # a newer version whose installer is complete
    words: str  # for the settings, if there is none
    warning: bool = False


def explained(error: OSError) -> str:
    """Without the path, which the system's own text would name."""
    if error.errno == errno.ENOSPC:
        return "There is not enough free space on this PC"
    return f"A file could not be read or written ({error.strerror or 'disk error'})"


def _open(path: Path) -> BinaryIO:
    """A plain file, never a link, a folder or a device. OSError if it is not there."""
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise UpdateProblem(f"{path.name} in the folder is a link or not a file, so it is not "
                            "used")
    no_link = getattr(os, "O_NOFOLLOW", 0)
    return open(path, "rb", opener=lambda name, flags: os.open(name, flags | no_link))


def _check(file: BinaryIO, notice: Notice, stop: Event | None = None,
           each: Callable[[bytes, int], None] = lambda block, done: None) -> bool:
    """Whether the file is the one the notice means. Never reads more than its size and one."""
    checksum, done = hashlib.sha256(), 0
    while block := file.read(min(BLOCK, notice.size + 1 - done)):
        if stop is not None and stop.is_set():
            raise Stopped
        done += len(block)
        if done > notice.size:
            return False
        checksum.update(block)
        each(block, done)
    return done == notice.size and checksum.hexdigest() == notice.sha256


def look(folder: Path, keys: tuple, version: str, seen: int, stop: Event) -> Found:
    """What the folder offers to this version. Only reads."""
    try:
        with _open(folder / NOTICE) as file:
            data = file.read(MAX_NOTICE + 1)
    except FileNotFoundError:
        if folder.is_dir():
            return Found(seen, None, "There is no notice of a new version in the folder.")
        return Found(seen, None, "The folder cannot be reached just now.", True)
    except OSError as error:
        return Found(seen, None, f"The folder cannot be read just now. {explained(error)}.", True)
    except UpdateProblem as problem:
        return Found(seen, None, f"{problem}.", True)
    if len(data) > MAX_NOTICE:
        return Found(seen, None, "The notice in the folder is too large, so it is not used.",
                     True)
    try:
        number, notice = read_notice(data, keys, seen)
    except UpdateProblem as problem:
        return Found(seen, None, f"{problem}.", True)
    if numbers(notice.version) <= numbers(version):
        return Found(number, None, f"The folder has version {notice.version}. This PC has "
                                   f"{version}, so there is nothing to update.")
    try:
        with _open(folder / notice.file) as file:
            # The size first: a file that is still arriving need not be read.
            complete = os.fstat(file.fileno()).st_size == notice.size and _check(
                file, notice, stop)
    except OSError:
        complete = False
    except UpdateProblem as problem:
        return Found(number, None, f"{problem}.", True)
    if not complete:
        return Found(number, None, f"Version {notice.version} is announced, but its installer "
                     "is missing, not complete yet or not the one the owner signed. It is not "
                     "used. If the folder is still being synchronised, look again later.", True)
    return Found(number, notice, "")


# ---------------------------------------------------------------- the copy


@dataclass(frozen=True)
class Ready:
    """A checked copy of the installer in the app's own folder."""

    path: Path
    notice: Notice

    def start(self) -> None:
        """Check the copy once more and start it. UpdateProblem if it was not started.

        On Windows the file is held during both, so that nobody can change or replace it
        between the check and the start.
        """
        try:
            with _held(self.path) as file:
                if not _check(file, self.notice):
                    raise UpdateProblem("The copy of the installer was changed after it had "
                                        "been checked, so it was not started")
                _run([str(self.path), *ARGUMENTS], self.path.parent)
        except OSError as error:
            log.warning("The installer could not be started", exc_info=True)
            raise UpdateProblem(
                f"The installer could not be started ({error.strerror or 'unknown reason'})"
            ) from error


def _held(path: Path) -> BinaryIO:
    """Open for reading. On Windows others may only read it, and not rename or delete it."""
    if sys.platform != "win32":
        return _open(path)
    import ctypes
    import msvcrt
    from ctypes import wintypes

    create = ctypes.WinDLL("kernel32", use_last_error=True).CreateFileW
    create.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                       wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create.restype = wintypes.HANDLE
    reading, share_reading, existing, normal = 0x80000000, 1, 3, 0x80
    handle = create(str(path), reading, share_reading, None, existing, normal, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY), "rb")


def _run(command: list[str], folder: Path) -> None:
    """Start a program that outlives this one and knows nothing of it.

    A packaged app tells its children where its own parts lie. The installer replaces those
    parts, and the app it opens again must not look for them there.
    """
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    own = {name: value for name, value in os.environ.items()
           if not name.startswith(("_PYI_", "_MEI"))}
    subprocess.Popen(command, cwd=folder, env=own, close_fds=True)


def fetch(folder: Path, notice: Notice, own: Path, stop: Event,
          say: Callable[[int], None]) -> Ready:
    """Copy the installer into the app's own folder and check the copy, not the source.

    `say` hears how many bytes are done. On any failure no copy is left.
    """
    temporary = None
    try:
        own.mkdir(parents=True, exist_ok=True)
        with _open(folder / notice.file) as source:
            handle, name = tempfile.mkstemp(".part", "installer-", own)  # never through a link
            temporary = Path(name)
            with os.fdopen(handle, "wb") as target:
                def keep(block: bytes, done: int) -> None:
                    target.write(block)
                    say(done)

                arrived = _check(source, notice, stop, keep)
                target.flush()
                os.fsync(target.fileno())
        if arrived:
            with _open(temporary) as copy:
                arrived = _check(copy, notice, stop)
        if not arrived:
            raise UpdateProblem("The installer in the folder is not complete, or not the one "
                                "the owner signed")
        path = own / notice.file
        os.replace(temporary, path)
        temporary = None
        return Ready(path, notice)
    except FileNotFoundError as error:
        raise UpdateProblem("The installer is not in the folder any more, or the folder "
                            "cannot be reached") from error
    except OSError as error:
        log.warning("The installer could not be copied (%s)", type(error).__name__)
        raise UpdateProblem(explained(error)) from error
    finally:
        if temporary is not None:
            _remove(temporary)


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:  # an installer that is just ending; the next start removes it
        log.info("%s is still in use", path.suffix)


def tidy(own: Path) -> None:
    """Remove the copies that earlier updates have left."""
    try:
        left = [path for path in own.iterdir() if path.suffix in {".part", ".exe"}]
    except OSError:
        return
    for path in left:
        _remove(path)


__all__ = ["ARGUMENTS", "FOLDER", "Found", "Ready", "Stopped", "fetch", "look", "tidy"]
