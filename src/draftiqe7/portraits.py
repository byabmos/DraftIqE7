"""Hero pictures on this PC, matched by hero ID and checked before use.

The app downloads and bundles nothing. The importer or a data pack puts the files
in the folder.
"""

import hashlib
from pathlib import Path

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QImage

from draftiqe7.models.hero import Hero, Portrait

# Inside the user data folder, beside the installed hero data.
FOLDER = Path("hero_data") / "portraits"
MAX_BYTES = 5 * 1024 * 1024
# Named explicitly, so a file can never be opened as some other format such as SVG.
_FORMATS = {".png": "PNG", ".jpg": "JPG", ".webp": "WEBP"}


def read_image(content: bytes, suffix: str) -> QImage | None:
    """The picture, or None if it is too large or not what its name says."""
    if len(content) > MAX_BYTES or suffix not in _FORMATS:
        return None
    image = QImage.fromData(QByteArray(content), _FORMATS[suffix])
    return None if image.isNull() else image


class PortraitStore:
    def __init__(self, folder: Path | None) -> None:
        self._folder = folder

    def load(self, hero: Hero) -> QImage | None:
        """The hero's full portrait, or None if it is absent, altered or unreadable."""
        return self._picture(hero.portrait)

    def load_icon(self, hero: Hero) -> QImage | None:
        """The small picture, or the portrait if there is only that."""
        return self._picture(hero.icon) or self._picture(hero.portrait)

    def _picture(self, entry: Portrait | None) -> QImage | None:
        if self._folder is None or entry is None:
            return None
        try:
            with (self._folder / entry.file).open("rb") as file:
                content = file.read(MAX_BYTES + 1)
        except OSError:
            return None
        if hashlib.sha256(content).hexdigest() != entry.sha256:
            return None
        return read_image(content, Path(entry.file).suffix)
