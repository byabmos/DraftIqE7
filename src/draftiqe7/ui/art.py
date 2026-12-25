"""Hero artwork for cards: cropped around the head, loaded without holding up typing.

The files are never changed. Pictures keep their proportions: a card shows a part of
the artwork, it never stretches it.
"""

from collections import OrderedDict

from PySide6.QtCore import QObject, QRect, QRectF, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPixmap,
)

from draftiqe7.models.hero import Hero
from draftiqe7.portraits import PortraitStore
from draftiqe7.ui.theme import COLOURS

KEPT = 16  # artworks held in memory, about 60 MB: enough for both teams
STORED_WIDTH = 800  # larger pictures, such as a player's own, are reduced to this

# Where the head begins, as shares of the picture's width and height, for heroes whose
# wings, weapons or effects rise above it and mislead the search below. Found by looking
# at all 394 heroes on 2026-12-23. A hero that is not here is only cropped less well.
HEADS = {
    "e7:c1088": (0.50, 0.22), "e7:c1097": (0.50, 0.22), "e7:c1177": (0.49, 0.24),
    "e7:c1180": (0.47, 0.25), "e7:c1189": (0.49, 0.24), "e7:c2012": (0.50, 0.22),
    "e7:c2066": (0.49, 0.21), "e7:c2089": (0.50, 0.23), "e7:c2124": (0.49, 0.25),
    "e7:c2132": (0.49, 0.20), "e7:c2188": (0.49, 0.24), "e7:c3025": (0.50, 0.25),
    "e7:c4001": (0.52, 0.16), "e7:c4003": (0.49, 0.22), "e7:c4025": (0.49, 0.22),
    "e7:c5089": (0.54, 0.22), "e7:c5111": (0.47, 0.23),
}


def find_figure(image: QImage) -> tuple[QRect, int]:
    """Where the figure is, and the column of its head.

    Weapons and wings reach far to the sides, so the head is looked for where the
    figure first becomes solid near the middle.
    """
    width, height = image.width(), image.height()
    whole = QRect(0, 0, width, height)
    if not image.hasAlphaChannel() or width < 32 or height < 32:
        return whole, width // 2
    columns = 96
    small = image.scaled(columns, max(1, round(columns * height / width))).convertToFormat(
        QImage.Format.Format_Alpha8)
    step, scale = small.bytesPerLine(), width / columns
    data = bytes(small.constBits())
    rows = [data[y * step:y * step + columns] for y in range(small.height())]
    solid = [[x for x, alpha in enumerate(row) if alpha > 128] for row in rows]
    filled = [y for y, row in enumerate(solid) if row]
    if not filled:
        return whole, width // 2
    bottom = filled[-1]
    middle = range(columns * 28 // 100, columns * 72 // 100)
    top = next((y for y in filled if sum(x in middle for x in solid[y]) >= 5), filled[0])
    depth = max(3, (bottom - top) // 9)
    head = [x for y in range(top, min(top + depth, len(solid))) for x in solid[y] if x in middle]
    centre = sum(head) / len(head) if head else columns / 2
    left = min(row[0] for row in solid if row)
    right = max(row[-1] for row in solid if row)
    box = QRect(int(left * scale), int(top * scale), int((right - left + 1) * scale),
                int((bottom - top + 1) * scale)).intersected(whole)
    return box, int((centre + 0.5) * scale)


class Artwork:
    """One hero's artwork, ready to be drawn into any frame."""

    def __init__(self, image: QImage, hero_id: str = "") -> None:
        if image.width() > STORED_WIDTH:
            image = image.scaledToWidth(
                STORED_WIDTH, Qt.TransformationMode.SmoothTransformation)
        self.image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        self.figure, self.head = find_figure(self.image)
        if hero_id in HEADS:
            x, y = HEADS[hero_id]
            self.head = round(x * self.image.width())
            self.figure.setTop(min(round(y * self.image.height()), self.figure.bottom() - 1))

    def part(self, size: QSize, share: float, ratio: float = 1.0) -> QRect:
        """The part to show in a frame of this shape, with the head near its top.

        share is how much of the figure's height is wanted: 0.4 is head and chest. More
        is shown where a face would be cut off at the sides, or where the picture would
        have to be enlarged and look blurred.
        """
        figure = self.figure.height()
        height = figure * share * 1.06
        width = height * size.width() / max(1, size.height())
        least = max(figure * 0.42, size.width() * ratio)
        margin = height * 0.05
        if width < least:
            height, width = height * least / width, least
            margin = max(margin, (height - figure * 1.06) * 0.25)
        return QRectF(self.head - width / 2, self.figure.top() - margin, width, height).toRect()


class ArtLoader(QObject):
    """Loads artwork in the background, because decoding one takes a noticeable moment."""

    ready = Signal(str)  # hero ID
    _loaded = Signal(str, object)

    def __init__(self, store: PortraitStore, parent=None) -> None:
        super().__init__(parent)
        self._store = store
        self._kept: OrderedDict[str, Artwork | None] = OrderedDict()
        self._asked: set[str] = set()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # older PCs need the other cores for the game
        self._loaded.connect(self._keep)

    def get(self, hero: Hero) -> Artwork | None:
        """The artwork if it is here. If not, `ready` tells when to ask again."""
        if hero.id in self._kept:
            self._kept.move_to_end(hero.id)
            return self._kept[hero.id]
        if hero.id not in self._asked:
            self._asked.add(hero.id)
            self._pool.start(lambda: self._load(hero))
        return None

    def _load(self, hero: Hero) -> None:
        try:
            image = self._store.load(hero)
            artwork = None if image is None else Artwork(image, hero.id)
        except Exception:  # a picture is never worth an error; the face stays
            artwork = None
        try:
            self._loaded.emit(hero.id, artwork)
        except RuntimeError:
            pass  # the window has gone in the meantime

    def _keep(self, hero_id: str, artwork: Artwork | None) -> None:
        self._asked.discard(hero_id)
        self._kept[hero_id] = artwork
        while len(self._kept) > KEPT:
            self._kept.popitem(last=False)
        if artwork is not None:
            self.ready.emit(hero_id)

    def finish(self) -> None:
        """Wait for what is being loaded, before the window closes."""
        self._pool.clear()
        self._pool.waitForDone()


def greyed(picture: QPixmap) -> QPixmap:
    """Without colour, for a hero that is out of the draft. Transparency stays."""
    image = picture.toImage().convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    grey = image.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(
        QImage.Format.Format_ARGB32_Premultiplied)
    painter = QPainter(grey)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    painter.drawImage(0, 0, image)
    painter.end()
    result = QPixmap.fromImage(grey)
    result.setDevicePixelRatio(picture.devicePixelRatio())
    return result


def cutout(artwork: Artwork, size: QSize, share: float, ratio: float) -> QPixmap:
    """The chosen part at exactly the size needed, so that repainting is cheap."""
    picture = QPixmap(size * ratio)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    part = artwork.part(size, share, ratio)
    shown = part.intersected(artwork.image.rect())
    scale = picture.width() / max(1, part.width())
    # Scaled down in one smooth step; a painter alone would leave jagged edges.
    piece = artwork.image.copy(shown).scaled(
        max(1, round(shown.width() * scale)), max(1, round(shown.height() * scale)),
        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    painter.drawImage(round((shown.x() - part.x()) * scale),
                      round((shown.y() - part.y()) * scale), piece)
    painter.end()
    picture.setDevicePixelRatio(ratio)
    return picture


def fade(picture: QPixmap, towards_right: bool) -> QPixmap:
    """Let the picture dissolve towards the text beside it."""
    faded = QPixmap(picture)
    width = faded.width() / faded.devicePixelRatio()
    height = faded.height() / faded.devicePixelRatio()
    gradient = QLinearGradient(0, 0, width, 0)
    solid, clear = QColor(0, 0, 0, 255), QColor(0, 0, 0, 0)
    gradient.setColorAt(0.0 if towards_right else 1.0, solid)
    gradient.setColorAt(0.5, solid)
    gradient.setColorAt(1.0 if towards_right else 0.0, clear)
    painter = QPainter(faded)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    painter.fillRect(QRectF(0, 0, width, height), gradient)
    painter.end()
    return faded


def element_colour(element: str | None) -> QColor:
    """A small hint beside the element's name, which is always written out too."""
    return QColor(COLOURS.get(f"element_{(element or '').lower()}", COLOURS["muted"]))


def soft_edges(picture: QPixmap, side: float = 0.16, top: float = 0.1) -> QPixmap:
    """Let a figure dissolve where the picture ends, so that a wing or a sword is not cut off
    in a straight line. `side` and `top` are shares of the width and the height."""
    soft = QPixmap(picture)
    width = soft.width() / soft.devicePixelRatio()
    height = soft.height() / soft.devicePixelRatio()
    solid, clear = QColor(0, 0, 0, 255), QColor(0, 0, 0, 0)
    across, down = QLinearGradient(0, 0, width, 0), QLinearGradient(0, 0, 0, height)
    for place, colour in ((0, clear), (side, solid), (1 - side, solid), (1, clear)):
        across.setColorAt(place, colour)
    down.setColorAt(0, clear)
    down.setColorAt(top, solid)
    painter = QPainter(soft)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    for gradient in (across, down):
        painter.fillRect(QRectF(0, 0, width, height), gradient)
    painter.end()
    return soft
