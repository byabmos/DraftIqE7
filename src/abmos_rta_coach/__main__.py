"""Application entry point."""

import logging
import sqlite3
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

# Absolute imports so that PyInstaller can use this file as its entry script.
from abmos_rta_coach import __version__
from abmos_rta_coach.db.database import DatabaseTooNewError, open_database
from abmos_rta_coach.logging_setup import setup_logging
from abmos_rta_coach.models.hero import CatalogError, load_sample_catalog
from abmos_rta_coach.paths import data_dir
from abmos_rta_coach.ui.main_window import MainWindow


def main(run_event_loop: bool = True) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    log = logging.getLogger("abmos_rta_coach")
    try:
        directory = data_dir()
        directory.mkdir(parents=True, exist_ok=True)
        setup_logging(directory / "logs")
        log.info("Starting version %s", __version__)
        catalog = load_sample_catalog()
        connection = open_database(directory / "user.db")
    except (OSError, sqlite3.Error, DatabaseTooNewError, CatalogError) as error:
        log.critical("Could not start", exc_info=True)
        QMessageBox.critical(
            None, "Abmos RTA Coach", f"The app could not start. Your data was not changed.\n\n{error}"
        )
        return 1

    try:
        window = MainWindow(connection, catalog)
        window.show()
        return app.exec() if run_event_loop else 0
    finally:
        connection.close()


if __name__ == "__main__":
    sys.exit(main())
