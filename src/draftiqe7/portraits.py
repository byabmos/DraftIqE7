"""Cached hero portraits, matched by hero ID and checked before use.

Nothing is downloaded or bundled here. Images arrive in the portrait folder
through the hero data channel (milestone M6), and only from a permitted source.
"""

import hashlib
from pathlib import Path

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage

from draftiqe7.models.hero import Hero

# Inside the user data folder, beside the installed hero data.
FOLDER = Path("hero_data") / "portraits"
MAX_BYTES = 5 * 1024 * 1024
# Named explicitly, so a file can never be opened as some other format such as SVG.
_FORMATS = {".png": "PNG", ".jpg": "JPG", ".webp": "WEBP"}


class PortraitStore:
    def __init__(self, folder: Path | None) -> None:
        self._folder = folder

    def load(self, hero: Hero) -> QImage | None:
        """The hero's own portrait, or None if it is absent, altered or unreadable."""
        if self._folder is None or hero.portrait is None:
            return None
        try:
            with (self._folder / hero.portrait.file).open("rb") as file:
                content = file.read(MAX_BYTES + 1)
        except OSError:
            return None
        if len(content) > MAX_BYTES or hashlib.sha256(content).hexdigest() != hero.portrait.sha256:
            return None
        image = QImage.fromData(QByteArray(content), _FORMATS[Path(hero.portrait.file).suffix])
        return None if image.isNull() else image
