"""One set of simple line icons, drawn here so that they need no files or licences."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from draftiqe7.ui.theme import COLOURS

_BOX = 24  # every icon is drawn on a 24 by 24 grid
_PIXELS = 96  # large enough for any screen scaling

# Lines as lists of points; circles as (x, y, radius).
_LINES = {
    "undo": [[(9, 5), (4, 10), (9, 15)], [(4, 10), (14, 10), (19, 13), (19, 19)]],
    "redo": [[(15, 5), (20, 10), (15, 15)], [(20, 10), (10, 10), (5, 13), (5, 19)]],
    "search": [[(15, 15), (20, 20)]],
    "add": [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    "rename": [[(5, 19), (6, 15), (16, 5), (19, 8), (9, 18), (5, 19)]],
    "delete": [[(5, 7), (19, 7)], [(9, 7), (9, 4), (15, 4), (15, 7)],
               [(7, 7), (8, 20), (16, 20), (17, 7)], [(12, 11), (12, 16)]],
    "import": [[(12, 4), (12, 15)], [(7, 10), (12, 15), (17, 10)], [(5, 20), (19, 20)]],
    "report": [[(12, 4), (21, 20), (3, 20), (12, 4)], [(12, 10), (12, 14)], [(12, 17), (12, 17.2)]],
    "history": [[(12, 7), (12, 12), (16, 14)]],
    "finish": [[(5, 21), (5, 4), (18, 4), (15, 8.5), (18, 13), (5, 13)]],
    "shield": [[(12, 3), (19, 6), (19, 12), (16, 17), (12, 21), (8, 17), (5, 12), (5, 6), (12, 3)]],
    "ban": [[(6.5, 6.5), (17.5, 17.5)]],
    "done": [[(6.5, 12.5), (10.5, 16.5), (17.5, 8.5)]],
    "info": [[(12, 11), (12, 16.5)], [(12, 7.6), (12, 7.8)]],
    "question": [[(9.4, 9.6), (10, 8), (12, 7), (14, 8), (14.4, 9.8), (12, 12), (12, 13.4)],
                 [(12, 16.6), (12, 16.8)]],
    "balance": [[(12, 4), (12, 20)], [(8, 20), (16, 20)], [(5, 7), (19, 7)],
                [(5, 7), (2.5, 13), (7.5, 13), (5, 7)], [(19, 7), (16.5, 13), (21.5, 13), (19, 7)]],
    "bolt": [[(13.5, 3), (6, 13.5), (11.5, 13.5), (10.5, 21), (18, 10), (12.5, 10), (13.5, 3)]],
    "lock": [[(6, 11), (18, 11), (18, 20), (6, 20), (6, 11)],
             [(8.5, 11), (8.5, 7.5), (10, 5), (12, 4.2), (14, 5), (15.5, 7.5), (15.5, 11)],
             [(12, 14.5), (12, 16.5)]],
    "swords": [[(4, 4), (16, 16)], [(20, 4), (8, 16)], [(13.5, 18.5), (18.5, 13.5)],
               [(10.5, 18.5), (5.5, 13.5)], [(16, 16), (19.5, 19.5)], [(8, 16), (4.5, 19.5)]],
    "paths": [[(4, 7), (8, 7), (15, 17), (20, 17)], [(4, 17), (8, 17), (15, 7), (20, 7)],
              [(17.5, 4.5), (20, 7), (17.5, 9.5)], [(17.5, 14.5), (20, 17), (17.5, 19.5)]],
    "close": [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    "back": [[(4, 12), (20, 12)], [(10, 6), (4, 12), (10, 18)]],
    "more": [[(6, 9.5), (12, 15.5), (18, 9.5)]],
    "less": [[(6, 14.5), (12, 8.5), (18, 14.5)]],
    "play": [[(8, 5), (19, 12), (8, 19), (8, 5)]],
    "person": [[(4.5, 20.5), (5.5, 16.5), (8.5, 14.5), (12, 14), (15.5, 14.5), (18.5, 16.5),
                (19.5, 20.5)]],
    "target": [[(12, 2.5), (12, 7.5)], [(12, 16.5), (12, 21.5)], [(2.5, 12), (7.5, 12)],
               [(16.5, 12), (21.5, 12)]],
}
_CIRCLES = {"search": (10.5, 10.5, 6), "history": (12, 12, 8.5), "ban": (12, 12, 8),
            "target": (12, 12, 7.5), "done": (12, 12, 9), "info": (12, 12, 9),
            "question": (12, 12, 9), "person": (12, 7.5, 4)}


def draw(painter: QPainter, name: str, box: QRectF, colour: QColor, width: float = 1.8) -> None:
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(box.topLeft())
    painter.scale(box.width() / _BOX, box.height() / _BOX)
    pen = QPen(colour, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for points in _LINES[name]:
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)
    if name in _CIRCLES:
        x, y, radius = _CIRCLES[name]
        painter.drawEllipse(QPointF(x, y), radius, radius)
    painter.restore()


def icon(name: str, colour: str = "text") -> QIcon:
    result = QIcon()
    for mode, colour in ((QIcon.Mode.Normal, colour), (QIcon.Mode.Disabled, "disabled")):
        picture = QPixmap(_PIXELS, _PIXELS)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        draw(painter, name, QRectF(0, 0, _PIXELS, _PIXELS), QColor(COLOURS[colour]))
        painter.end()
        result.addPixmap(picture, mode)
    return result
