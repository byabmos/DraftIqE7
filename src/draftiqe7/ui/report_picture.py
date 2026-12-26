"""A picture for a report: read carefully, made smaller, and with nothing but its dots.

A photo holds more than what is seen: the place it was taken, the name of the phone, a
comment. So the picture in the file is painted anew, under a name of ours.
"""

from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QPainter, QPixmap

from draftiqe7.report.file import Part

MOST_READ = 40 * 1024 * 1024  # of a chosen file
MOST_DOTS = 60_000_000
LONGEST = 2200  # dots, enough to read every word of a screen
_SMALLER = 1500
MOST_KEPT = 4 * 1024 * 1024
ENDINGS = "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)"


class PictureError(ValueError):
    """The picture cannot be used. The message is for the player."""


def read_picture(path: Path) -> QImage:
    try:
        if not path.is_file() or path.stat().st_size > MOST_READ:
            raise PictureError("This picture is too large.")
    except OSError:
        raise PictureError("This picture could not be opened.") from None
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)  # as the phone was held
    size = reader.size()
    if size.isValid():
        if size.width() * size.height() > MOST_DOTS:
            raise PictureError("This picture is too large.")
        if max(size.width(), size.height()) > LONGEST:
            reader.setScaledSize(size.scaled(QSize(LONGEST, LONGEST),
                                             Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise PictureError("This is not a picture the app can read.")
    return image


def _painted(image: QImage, longest: int) -> QImage:
    if max(image.width(), image.height()) > longest:
        image = image.scaled(longest, longest, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    fresh = QImage(image.size(), QImage.Format.Format_RGB32)  # knows nothing of the old one
    fresh.fill(Qt.GlobalColor.white)
    plain = QImage(image)
    plain.setDevicePixelRatio(1)
    painter = QPainter(fresh)
    painter.drawImage(0, 0, plain)
    painter.end()
    return fresh


def _stored(image: QImage, kind: str, quality: int = -1) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, kind, quality)
    return bytes(buffer.data())


def attachment(picture: QImage | QPixmap) -> Part:
    """Ready for the file. Sharp where that is small enough, else as a photo."""
    image = picture.toImage() if isinstance(picture, QPixmap) else picture
    image = _painted(image, LONGEST)
    content = _stored(image, "PNG")
    if 0 < len(content) <= MOST_KEPT:
        return Part("picture.png", content)
    for longest, quality in ((LONGEST, 85), (_SMALLER, 75)):
        content = _stored(_painted(image, longest), "JPEG", quality)
        if 0 < len(content) <= MOST_KEPT:
            return Part("picture.jpg", content)
    raise PictureError("This picture is too large.")
