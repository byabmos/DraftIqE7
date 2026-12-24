"""Small files in which the updates remember things, beside the user's data."""

import json
import logging
from pathlib import Path

from draftiqe7.logging_setup import LOGGER_NAME
from draftiqe7.models.hero import write_safely

FOLDER = "updates"
MAX_BYTES = 512 * 1024

log = logging.getLogger(LOGGER_NAME)


class JsonFile:
    """One JSON object, written whole or not at all.

    A damaged file is set aside instead of being overwritten, and `problem` says so.
    """

    def __init__(self, path: Path, what: str) -> None:
        self._path, self._what = path, what
        self.problem: str | None = None

    def load(self) -> dict:
        """The content, or an empty object if there is none yet or it is unusable."""
        try:
            with self._path.open("rb") as file:
                content = file.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return {}
        except OSError:
            log.warning("%s could not be read", self._path.name, exc_info=True)
            self.problem = f"{self._what} could not be read."
            return {}
        try:
            if len(content) > MAX_BYTES:
                raise ValueError("too large")
            data = json.loads(content.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not an object")
            return data
        except (ValueError, RecursionError):
            self.set_aside()
            return {}

    def set_aside(self) -> None:
        """Keep an unusable file for a look later, and start with a new one."""
        aside = self._path.with_name(f"{self._path.stem}.damaged{self._path.suffix}")
        log.warning("%s is damaged and was set aside as %s", self._path.name, aside.name)
        self.problem = (f"{self._what} was damaged. The file was set aside as {aside.name}, "
                        "and a new one begun.")
        try:
            self._path.replace(aside)
        except OSError:
            log.warning("It could not be renamed", exc_info=True)

    def save(self, data: dict) -> bool:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            write_safely(self._path, json.dumps(
                data, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError as error:
            log.error("%s could not be saved", self._path.name, exc_info=True)
            self.problem = f"{self._what} could not be saved ({error.strerror or 'disk error'})."
            return False
        return True
