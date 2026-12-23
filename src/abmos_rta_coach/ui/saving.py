"""Telling the player when a change could not be stored."""

import logging
import sqlite3
from collections.abc import Callable

from PySide6.QtWidgets import QMessageBox, QWidget

from abmos_rta_coach.db.repositories import ProfileError

log = logging.getLogger("abmos_rta_coach")


def save(parent: QWidget, action: Callable[[], object]) -> bool:
    """Run a change. On failure, warn and return False."""
    try:
        action()
    except (sqlite3.Error, ProfileError) as error:
        log.error("A change could not be saved", exc_info=True)
        QMessageBox.warning(
            parent,
            "Abmos RTA Coach",
            "Your change was not saved. Close other programs that may be using the "
            f"app's data, then try again.\n\n{error}",
        )
        return False
    return True


def save_quietly(action: Callable[[], object]) -> None:
    """For conveniences such as window size, where a warning would only annoy."""
    try:
        action()
    except sqlite3.Error:
        log.warning("A preference could not be saved", exc_info=True)
