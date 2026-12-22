"""Entry point. The window arrives in milestone M2; M1 checks the foundations."""

import logging
import sys

# Absolute imports so that PyInstaller can use this file as its entry script.
from abmos_rta_coach import __version__
from abmos_rta_coach.db.database import open_database
from abmos_rta_coach.logging_setup import setup_logging
from abmos_rta_coach.models.hero import load_sample_catalog
from abmos_rta_coach.paths import data_dir


def main() -> int:
    directory = data_dir()
    directory.mkdir(parents=True, exist_ok=True)
    setup_logging(directory / "logs")
    log = logging.getLogger("abmos_rta_coach")
    log.info("Starting version %s", __version__)

    connection = open_database(directory / "user.db")
    connection.close()
    catalog = load_sample_catalog()

    print(f"Abmos RTA Coach {__version__}")
    print(f"Local data folder: {directory}")
    if not catalog.data_ready:
        print(f"Hero data is not ready: {len(catalog.heroes)} labelled sample heroes only.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
