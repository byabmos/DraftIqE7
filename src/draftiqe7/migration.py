"""Bringing data saved under the previous name into the new data folder.

The old folder is only read from. It is left in place as a way back.
"""

import logging
import os
import shutil
import sqlite3
from pathlib import Path

from PySide6.QtCore import QLockFile

from draftiqe7.branding import TECHNICAL

log = logging.getLogger(TECHNICAL)


class OldAppRunningError(RuntimeError):
    """The previous version still has the old data open."""


def migrate_legacy_data(legacy: Path, target: Path) -> bool:
    """Copy the old database, its backups and logs once. True if data was copied.

    Nothing already in the new folder is overwritten. The database is copied last
    and appears in one step, so an interrupted copy is simply done again.
    """
    source = legacy / "user.db"
    if (target / "user.db").exists() or not source.exists():
        return False

    lock = QLockFile(str(legacy / "app.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        if lock.error() == QLockFile.LockError.LockFailedError:
            raise OldAppRunningError("Close the old Abmos RTA Coach app, then start this one again.")
        raise OSError(f"Cannot read the old data in {legacy}")
    try:
        _copy_extras(legacy, target)
        part = target / "user.db.part"
        part.unlink(missing_ok=True)
        old = sqlite3.connect(source)
        try:
            new = sqlite3.connect(part)
            try:
                old.backup(new)  # includes changes still in SQLite's journal
            finally:
                new.close()
            os.replace(part, target / "user.db")
        finally:
            old.close()
            part.unlink(missing_ok=True)
    finally:
        lock.unlock()
    return True


def _copy_extras(legacy: Path, target: Path) -> None:
    """Backups and logs are useful but not essential: a failure does not stop startup."""
    files = [*legacy.glob("user.db.v*.bak"), *legacy.glob("logs/*.log*")]
    for path in files:
        destination = target / path.relative_to(legacy)
        try:
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, destination)
        except OSError:
            log.warning("An old backup or log could not be copied", exc_info=True)
