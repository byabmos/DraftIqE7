"""Small hero pictures, prepared once and shared by every screen."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap

from draftiqe7.models.hero import Hero
from draftiqe7.portraits import PortraitStore
from draftiqe7.ui.theme import COLOURS

SIZE = 112  # at least twice the largest size shown, so it stays sharp on scaled screens


def empty_frame() -> QPixmap:
    """Marks a missing portrait. Deliberately not artwork."""
    frame = QPixmap(SIZE, SIZE)
    frame.fill(Qt.GlobalColor.transparent)
    painter = QPainter(frame)
    painter.setPen(QPen(QColor(COLOURS["muted"]), 3, Qt.PenStyle.DashLine))
    painter.drawRect(1, 1, SIZE - 3, SIZE - 3)
    painter.end()
    return frame


class HeroPictures:
    def __init__(self, store: PortraitStore) -> None:
        self._store = store
        self._icons: dict[str, QIcon] = {}
        self.missing: set[str] = set()  # hero IDs asked for that have no picture

    def icon(self, hero: Hero) -> QIcon:
        if hero.id not in self._icons:
            image = self._store.load_icon(hero)
            if image is None:
                self.missing.add(hero.id)
                picture = empty_frame()
            else:
                picture = QPixmap.fromImage(image.scaled(
                    SIZE, SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation))
            icon = QIcon(picture)
            icon.addPixmap(picture, QIcon.Mode.Selected)  # Qt would tint a selected picture
            self._icons[hero.id] = icon
        return self._icons[hero.id]
