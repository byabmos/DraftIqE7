"""Charts for any screen with figures, drawn with nothing but QPainter.

Every chart sits in a ChartPanel: title, chart, one line with the exact value of what the
mouse or the arrow keys point at, and one line that always says whose matches, how many
and until when. One colour for the marks: they are figures of others, so purple, not the
player's gold. A gap in the data is a gap in the picture.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from math import ceil, floor

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QFontMetricsF,
    QIcon,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from draftiqe7.ui.cards import sized, write
from draftiqe7.ui.controls import colour, rounded
from draftiqe7.ui.theme import pick, title_font

MARK, MARK_NOW = "secondary", "opponent"  # the same purple, lighter where one points
NARROW = 861  # windows narrower than this
FACE = 30


def percent(share: float) -> str:
    """One decimal; what is tiny but not zero never reads as zero."""
    return "below 0.1%" if 0 < share < 0.0005 else f"{share:.1%}"


def day_text(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def period_text(since: date, until: date) -> str:
    if since.year != until.year:
        return f"{day_text(since)} to {day_text(until)}"
    return f"{since.day} {since:%b} to {day_text(until)}"


def span_text(since: date, until: date, stamp: datetime | None, counted: bool) -> str:
    """The period of figures. Counted matches end on a day; published ones carry the time
    their source gave, shown as written."""
    if counted:
        return f"matches from {period_text(since, until).replace(' to ', ' until ')}"
    return period_text(since, until) + (f", published {stamp:%H:%M}" if stamp else "")


def looked_text(looked: datetime) -> str:
    """By this PC's clock, so it is kept apart from the times a source states."""
    return f"looked at {looked.day} {looked:%b}, {looked:%H:%M}"


ZONE_NOTE = ("Smilegate states this time without a time zone. It is shown as published, "
             "not converted.")


@dataclass(frozen=True)
class Row:
    """One line of a ranking."""

    key: str
    label: str
    value: float | None  # from 0 to 1; None draws no bar, since there is no figure
    exact: str  # the value in words, always written out
    note: str  # its sample, or that none is known
    detail: str  # everything, for the line below the chart and for screen readers
    interval: tuple[float, float] | None = None
    icon: Callable[[], QIcon] | None = None  # called when the row is first painted


@dataclass(frozen=True)
class Point:
    """One day on a line. Without a value the line has a gap here."""

    day: date
    value: float | None
    exact: str
    detail: str
    interval: tuple[float, float] | None = None
    gap_after: bool = False


class _Chart(QWidget):
    """What all charts share: something is pointed at by mouse or keyboard, and is told."""

    told = Signal(str)  # the exact value under the mouse or the keyboard; "" for none
    look = Signal(QRect)  # what a scrolling parent should bring into view

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self.current = -1  # by keyboard, or the last one clicked
        self.hover = -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._announce()

    def count(self) -> int:
        raise NotImplementedError

    def detail(self, index: int) -> str:
        raise NotImplementedError

    def at(self, place: QPointF) -> int:
        """The item under a place, or -1."""
        raise NotImplementedError

    def place_of(self, index: int) -> QRect:
        return self.rect()

    @property
    def shown(self) -> int:
        """The mouse counts while it is over the chart, else the keyboard."""
        if self.hover >= 0:
            return self.hover
        return self.current if self.hasFocus() else -1

    def reading(self) -> str:
        return self.detail(self.shown) if 0 <= self.shown < self.count() else ""

    def _announce(self) -> None:
        self.told.emit(self.reading())
        index = self.current
        said = (self.detail(index) if 0 <= index < self.count()
                else f"{self.count()} entries. Use the arrow keys.")
        self.setAccessibleName(f"{self.title}. {said}")

    def reset(self) -> None:
        self.current = self.hover = -1
        self._announce()
        self.updateGeometry()
        self.update()

    def point_at(self, index: int) -> None:
        if self.count():
            self.current, self.hover = max(0, min(index, self.count() - 1)), -1
            self.look.emit(self.place_of(self.current))
            self._announce()
            self.update()

    def mouseMoveEvent(self, event) -> None:
        index = self.at(event.position())
        if index != self.hover:
            self.hover = index
            self._announce()
            self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        if self.hover >= 0:
            self.hover = -1
            self._announce()
            self.update()

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        if event.reason() != Qt.FocusReason.MouseFocusReason and self.current < 0:
            self.point_at(self._first())
        self._announce()
        self.update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._announce()
        self.update()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:
            self.updateGeometry()

    def _first(self) -> int:
        return 0

    def _steps(self) -> dict[int, int]:
        """Keys and how far they move."""
        raise NotImplementedError

    def keyPressEvent(self, event: QKeyEvent) -> None:
        steps = self._steps()
        if event.key() in steps and self.count():
            self.point_at(self._first() if self.current < 0 else self.current + steps[event.key()])
        else:
            super().keyPressEvent(event)


class Ranking(_Chart):
    """Heroes, sets or artifacts as short bars, each with its value and sample written out.

    With `middle`, a value is a dot on a line around it, which suits win rates; the thin
    line through the dot is the 95% interval. `centre` moves the middle to the average of
    those the figures are about, which is not always a half. With `whole`, the line stands for
    all matches, so that 25% fill a quarter; else the largest value fills it.
    """

    chosen = Signal(str)  # key of the row clicked, or entered with Enter

    def __init__(self, title: str, middle: float | None = None, numbered: bool = False,
                 clickable: bool = True, whole: bool = False) -> None:
        self.rows: tuple[Row, ...] = ()
        self._whole = whole
        self._middle, self._numbered, self._clickable = middle, numbered, clickable
        self._marked: str | None = None
        super().__init__(title)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def centre(self, middle: float) -> None:
        """Before set_rows."""
        self._middle = middle

    def set_rows(self, rows: Sequence[Row]) -> None:
        self.rows = tuple(rows)
        known = [row for row in rows if row.value is not None]
        values = [end for row in known for end in (row.value, *(row.interval or ()))]
        if self._whole and self._middle is None:
            self._low, self._high = 0.0, 1.0
        elif self._middle is None:
            self._low, self._high = 0.0, max((row.value for row in known), default=1) or 1
        else:  # as wide on both sides, so that the middle stays in the middle
            reach = max([abs(value - self._middle) for value in values], default=0.1)
            reach = max(0.05, min(0.5, reach * 1.08))
            self._low, self._high = self._middle - reach, self._middle + reach
        self.reset()

    def mark(self, key: str | None) -> None:
        """The row whose details are shown elsewhere."""
        if key != self._marked:
            self._marked = key
            self.update()

    def count(self) -> int:
        return len(self.rows)

    def detail(self, index: int) -> str:
        return self.rows[index].detail

    def row_height(self) -> int:
        big, small = QFontMetricsF(self.font()), QFontMetricsF(sized(self.font(), -1))
        return max(FACE + pick(12, 6), ceil(big.height() + small.height() + pick(12, 6)))

    def sizeHint(self) -> QSize:
        return QSize(320, max(1, len(self.rows)) * self.row_height())

    def minimumSizeHint(self) -> QSize:
        return QSize(150, self.sizeHint().height())

    def at(self, place: QPointF) -> int:
        index = int(place.y() // self.row_height())
        return index if 0 <= index < len(self.rows) else -1

    def place_of(self, index: int) -> QRect:
        high = self.row_height()
        return QRect(0, index * high, self.width(), high)

    def _steps(self) -> dict[int, int]:
        many, key = len(self.rows), Qt.Key
        page = max(1, (self.visibleRegion().boundingRect().height() // self.row_height()) - 1)
        return {key.Key_Up: -1, key.Key_Down: 1, key.Key_Home: -many, key.Key_End: many,
                key.Key_PageUp: -page, key.Key_PageDown: page}

    def keyPressEvent(self, event: QKeyEvent) -> None:
        enter = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
        if event.key() in enter and self._clickable and self.current >= 0:
            self.chosen.emit(self.rows[self.current].key)
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event) -> None:
        index = self.at(event.position())
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self.current = index
            self._announce()
            self.update()
            if self._clickable:
                self.chosen.emit(self.rows[index].key)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        high = self.row_height()
        # As wide as the widest, so that the values of all rows share one scale. Measured
        # once for all rows of a painting, not again for each.
        tiny = QFontMetricsF(sized(self.font(), -1))
        self._widest_note = max((tiny.horizontalAdvance(row.note) for row in self.rows),
                                default=0.0)
        first = max(0, event.rect().top() // high)
        for index in range(first, min(len(self.rows), event.rect().bottom() // high + 1)):
            self._paint_row(painter, index, QRectF(0, index * high, self.width(), high))

    def _paint_row(self, painter: QPainter, index: int, box: QRectF) -> None:
        row = self.rows[index]
        inner = box.adjusted(1, 1, -1, -1)
        if index == self.shown or row.key == self._marked:
            painter.fillPath(rounded(inner, 7), colour("hover" if index == self.shown
                                                      else "notice"))
        if row.key == self._marked:
            painter.fillRect(QRectF(inner.left(), inner.top() + 6, 3, inner.height() - 12),
                             colour("accent"))
        if self.hasFocus() and index == self.current:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(colour("secondary"), 1.4))
            painter.drawPath(rounded(inner, 7))

        small = sized(self.font(), -1)
        metrics, tiny = QFontMetricsF(self.font()), QFontMetricsF(small)
        x, right = box.left() + 8, box.right() - 8
        if self._numbered:
            wide = tiny.horizontalAdvance("000")
            painter.setFont(small)
            painter.setPen(colour("muted"))
            painter.drawText(QRectF(x, box.top(), wide, box.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                             str(index + 1))
            x += wide + 6
        if row.icon is not None:
            row.icon().paint(painter, round(x), round(box.center().y() - FACE / 2), FACE, FACE)
            x += FACE + 8
        top = box.center().y() - (metrics.height() + tiny.height()) / 2
        exact = metrics.horizontalAdvance(row.exact) + 2
        write(painter, QRectF(right - exact, top, exact, metrics.height()), row.exact,
              self.font(), colour("text"), 1, Qt.AlignmentFlag.AlignRight)
        write(painter, QRectF(x, top, max(10.0, right - exact - 8 - x), metrics.height()),
              row.label, self.font(), colour("text"))
        lower = top + metrics.height()
        note = self._widest_note
        note = min(note + 2, (right - x) * 0.55) if note else 0
        if row.note:
            write(painter, QRectF(right - note, lower, note, tiny.height()), row.note, small,
                  colour("muted"), 1, Qt.AlignmentFlag.AlignRight)
        long = right - x - (note + 10 if note else 0)
        track = QRectF(x, lower + tiny.height() / 2 - 2.5, long, 5)
        if row.value is not None:
            self._paint_value(painter, track, row, index == self.shown)

    def _paint_value(self, painter: QPainter, track: QRectF, row: Row, now: bool) -> None:
        def x(value: float) -> float:
            share = (value - self._low) / (self._high - self._low)
            return track.left() + track.width() * max(0.0, min(1.0, share))

        ink = colour(MARK_NOW if now else MARK)
        painter.setPen(Qt.PenStyle.NoPen)
        if self._middle is None:
            painter.setBrush(colour("border"))
            painter.drawPath(rounded(track, 2.5))
            painter.setBrush(ink)
            painter.drawPath(rounded(QRectF(track.left(), track.top(),
                                            max(3.0, x(row.value) - track.left()), 5), 2.5))
            return
        middle = track.center().y()
        painter.setPen(QPen(colour("border"), 1))
        painter.drawLine(QPointF(track.left(), middle), QPointF(track.right(), middle))
        painter.setPen(QPen(colour("muted"), 1))
        even = x(self._middle)
        painter.drawLine(QPointF(even, middle - 5), QPointF(even, middle + 5))
        if row.interval:
            painter.setPen(QPen(ink, 2))
            low, high = map(x, row.interval)
            painter.drawLine(QPointF(low, middle), QPointF(high, middle))
        painter.setPen(QPen(colour("surface"), 1.5))
        painter.setBrush(ink)
        painter.drawEllipse(QPointF(x(row.value), middle), 4.5, 4.5)


class TimeLine(_Chart):
    """One figure over time. Points are where something was measured; gaps stay open."""

    HEIGHT = 190

    def __init__(self, title: str) -> None:
        self.points: tuple[Point, ...] = ()
        super().__init__(title)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_points(self, points: Sequence[Point]) -> None:
        self.points = tuple(points)
        values = [end for p in points if p.value is not None
                  for end in (p.value, *(p.interval or ()))]
        self._ticks = ticks(min(values), max(values)) if values else [0.0, 1.0]
        self.reset()

    def count(self) -> int:
        return len(self.points)

    def detail(self, index: int) -> str:
        return self.points[index].detail

    def sizeHint(self) -> QSize:
        return QSize(320, max(self.HEIGHT, round(QFontMetricsF(self.font()).height() * 9)))

    def minimumSizeHint(self) -> QSize:
        return QSize(150, self.sizeHint().height())

    def _first(self) -> int:
        return len(self.points) - 1  # the newest says most

    def _steps(self) -> dict[int, int]:
        many, key = len(self.points), Qt.Key
        return {key.Key_Left: -1, key.Key_Right: 1, key.Key_Home: -many, key.Key_End: many}

    def _area(self) -> QRectF:
        small = QFontMetricsF(sized(self.font(), -1))
        left = max(small.horizontalAdvance(self._tick(t)) for t in self._ticks) + 12
        return QRectF(left, 12, max(20.0, self.width() - left - 14),
                      self.height() - 12 - small.height() - 10)

    def _tick(self, value: float) -> str:
        step = self._ticks[1] - self._ticks[0]
        return f"{value:.1%}" if step < 0.0099 else f"{value:.0%}"

    def _x(self, index: int, area: QRectF) -> float:
        first, last = self.points[0].day, self.points[-1].day
        days = (last - first).days
        share = (self.points[index].day - first).days / days if days else 0.5
        return area.left() + 6 + share * (area.width() - 12)

    def _y(self, value: float, area: QRectF) -> float:
        low, high = self._ticks[0], self._ticks[-1]
        return area.bottom() - (value - low) / (high - low) * area.height()

    def at(self, place: QPointF) -> int:
        """The nearest day, so that nobody has to hit a dot."""
        if not self.points or not self.rect().contains(place.toPoint()):
            return -1
        area = self._area()
        return min(range(len(self.points)), key=lambda i: abs(self._x(i, area) - place.x()))

    def mousePressEvent(self, event) -> None:
        self.current = self.at(event.position())
        self._announce()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.points:
            return
        area, small = self._area(), sized(self.font(), -1)
        painter.setFont(small)
        high = QFontMetricsF(small).height()
        for tick in self._ticks:
            y = self._y(tick, area)
            painter.setPen(QPen(colour("border"), 1))
            painter.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            painter.setPen(colour("muted"))
            painter.drawText(QRectF(0, y - high / 2, area.left() - 7, high),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             self._tick(tick))
        self._paint_days(painter, area, high)
        for run in self._runs():
            self._paint_run(painter, area, run)
        index = self.shown
        if 0 <= index < len(self.points):
            x = self._x(index, area)
            painter.setPen(QPen(colour("muted"), 1))
            painter.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            if self.points[index].value is not None:
                self._dot(painter, area, index, 6, MARK_NOW)
        if self.hasFocus():
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(colour("secondary"), 1.4))
            painter.drawPath(rounded(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7))

    def _paint_days(self, painter: QPainter, area: QRectF, high: float) -> None:
        painter.setPen(colour("muted"))
        first, last = self.points[0].day, self.points[-1].day
        texts = [f"{first.day} {first:%b}"] + ([f"{last.day} {last:%b}"] if last != first else [])
        sides = ([Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight] if len(texts) == 2
                 else [Qt.AlignmentFlag.AlignHCenter])
        for text, side in zip(texts, sides, strict=True):
            painter.drawText(QRectF(area.left(), area.bottom() + 6, area.width(), high), side, text)

    def _runs(self) -> list[list[int]]:
        """Points that may be joined by a line."""
        runs: list[list[int]] = [[]]
        for index, point in enumerate(self.points):
            if point.value is not None:
                runs[-1].append(index)
            if point.value is None or point.gap_after:
                runs.append([])
        return [run for run in runs if run]

    def _paint_run(self, painter: QPainter, area: QRectF, run: list[int]) -> None:
        spots = [QPointF(self._x(i, area), self._y(self.points[i].value, area)) for i in run]
        if len(run) > 1 and all(self.points[i].interval for i in run):
            ends = [(i, 1) for i in run] + [(i, 0) for i in reversed(run)]
            band = QPainterPath()
            band.addPolygon(QPolygonF([
                QPointF(self._x(i, area), self._y(self.points[i].interval[end], area))
                for i, end in ends]))
            painter.fillPath(band, colour(MARK, 45))
        painter.setPen(QPen(colour(MARK), 2))
        painter.drawPolyline(spots)
        for i in run:
            self._dot(painter, area, i, 4, MARK)

    def _dot(self, painter: QPainter, area: QRectF, index: int, radius: float, ink: str) -> None:
        painter.setPen(QPen(colour("surface"), 1.5))
        painter.setBrush(colour(ink))
        painter.drawEllipse(
            QPointF(self._x(index, area), self._y(self.points[index].value, area)), radius, radius)


def ticks(low: float, high: float) -> list[float]:
    """Three to six round values that enclose the data, never outside 0 to 1."""
    spread = max(high - low, 0.004)
    step = next(s for s in (0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5)
                if spread / s <= 4 or s == 0.5)
    first, last = floor(low / step + 1e-9), ceil(high / step - 1e-9)
    if last - first < 2:
        first, last = (first - 1, last) if first > 0 else (first, last + 1)
    if last - first < 2:
        last = first + 2
    if last * step > 1 + 1e-9:
        first, last = first - (last - round(1 / step)), round(1 / step)
    return [round(n * step, 6) for n in range(max(0, first), last + 1)]


class KeyFigures(QWidget):
    """A few figures at a glance. As many beside each other as there is room for."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = title
        self.items: tuple[tuple[str, str, str], ...] = ()
        self.one_row = False
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_items(self, items: Sequence[tuple[str, str, str]]) -> None:
        """Name, value and what it rests on."""
        self.items = tuple(items)
        self.setAccessibleName(f"{self.title}. " + ". ".join(
            f"{name}: {value}, {note}" for name, value, note in items))
        self.setToolTip("\n".join(f"{name}: {value} ({note})" for name, value, note in items))
        self._fit()
        self.update()

    def keep_to_one_row(self, one_row: bool) -> None:
        """In a low window the last figures are left out; the tooltip still has them."""
        if one_row != self.one_row:
            self.one_row = one_row
            self._fit()
            self.update()

    def _fonts(self):
        return sized(self.font(), -1), title_font(self.font().pointSizeF() + 5)

    def _cell(self) -> tuple[int, int, float]:
        """Columns, rows and height of a row."""
        small, big = map(QFontMetricsF, self._fonts())
        least = max(120.0, small.horizontalAdvance("Banned after a pick") + 24)
        if self.window().width() < NARROW:  # there, fewer beside each other than cut words
            least = max(least, *(24 + max(big.horizontalAdvance(value),
                                          small.horizontalAdvance(note))
                                 for _, value, note in self.items or (("", "", ""),)))
        many = max(1, len(self.items))
        columns = max(1, min(many, int((self.width() + 8) // (least + 8))))
        rows = 1 if self.one_row else ceil(many / columns)
        columns = min(columns, ceil(many / rows))  # no row with a single leftover
        return columns, rows, big.height() + 2 * small.height() + 18

    def _fit(self) -> None:
        _, rows, high = self._cell()
        wanted = round(rows * (high + 8) - 8)
        if wanted != self.minimumHeight():
            self.setFixedHeight(wanted)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.minimumHeight())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:
            self._fit()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        small, big = self._fonts()
        columns, rows, high = self._cell()
        wide = (self.width() - 8 * (columns - 1)) / columns
        for index, (name, value, note) in enumerate(self.items[:columns * rows]):
            box = QRectF(index % columns * (wide + 8), index // columns * (high + 8), wide, high)
            shape = rounded(box.adjusted(0.5, 0.5, -0.5, -0.5), 8)
            painter.fillPath(shape, colour("raised"))
            painter.setPen(QPen(colour("border"), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(shape)
            words = box.adjusted(12, 8, -10, -6)
            words.setTop(write(painter, words, name, small, colour("muted")))
            unknown = value in ("Unknown", "Not published", "Not collected", "Too few")
            fits = QFontMetricsF(big).horizontalAdvance(value) <= words.width()
            words.setTop(write(painter, words, value, big if fits else sized(self.font(), 1, True),
                               colour("muted" if unknown else "text")))
            write(painter, words, note, small, colour("muted"))


class ChartPanel(QFrame):
    """The frame of a chart: what it shows, the exact value, and what it rests on."""

    HINT = "Point at the chart, or use the arrow keys, for exact values."

    def __init__(self, chart: _Chart, scrolls: bool = False, lines: int = 2) -> None:
        super().__init__(objectName="panel")
        self.chart = chart
        self.title = QLabel(chart.title)
        self.title.setFont(title_font(12))
        self.title.setWordWrap(True)
        self.hint = QLabel(objectName="muted")
        self.hint.setWordWrap(True)
        self.hint.hide()
        self.empty = QLabel(objectName="muted")
        self.empty.setWordWrap(True)
        self.empty.hide()
        self.exact = QLabel(self.HINT)
        self.scope = QLabel(objectName="muted")
        for label in (self.exact, self.scope, self.hint, self.empty):
            label.setTextFormat(Qt.TextFormat.PlainText)
        for label in (self.exact, self.scope):
            label.setWordWrap(True)
        # Lines are kept free, so that nothing jumps while one points along the chart.
        self._lines = lines
        self.exact.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addWidget(self.hint)
        layout.addWidget(self.empty)
        self.scroll: QScrollArea | None = None
        if scrolls:
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the chart takes the keys
            self.scroll.setMinimumHeight(chart.row_height() * 2)
            holder = QWidget(objectName="scrollBody")
            inside = QVBoxLayout(holder)
            inside.setContentsMargins(0, 0, 6, 0)
            inside.addWidget(chart)
            inside.addStretch()
            self.scroll.setWidget(holder)
            self.scroll.viewport().setAutoFillBackground(False)
            layout.addWidget(self.scroll, 1)
            chart.look.connect(self._show_place)
        else:
            layout.addWidget(chart)
        layout.addWidget(self.exact)
        layout.addWidget(self.scope)
        chart.told.connect(self._tell)
        self._tell("")

    def _tell(self, text: str) -> None:
        self.exact.setText(text or self.HINT)
        self.exact.setForegroundRole(
            QPalette.ColorRole.WindowText if text else QPalette.ColorRole.PlaceholderText)

    def _show_place(self, place: QRect) -> None:
        self.scroll.ensureVisible(place.center().x(), place.top(), 0, 4)
        self.scroll.ensureVisible(place.center().x(), place.bottom(), 0, 4)

    def say(self, scope: str, hint: str = "", empty: str = "") -> None:
        """What the figures rest on; and, where there are none, why."""
        self.exact.setMinimumHeight(self._lines * self.exact.fontMetrics().lineSpacing() + 2)
        self.scope.setText(scope)
        self.scope.setVisible(bool(scope))
        self.hint.setText(hint)
        self.hint.setVisible(bool(hint))
        self.empty.setText(empty)
        self.empty.setVisible(bool(empty))
        for part in (self.scroll or self.chart, self.exact):
            part.setVisible(not empty)
