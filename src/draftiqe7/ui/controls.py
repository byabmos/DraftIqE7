"""The app's own versions of everyday controls, with soft transitions between states."""

from collections.abc import Callable
from math import ceil

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFontMetricsF,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPixmapCache,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabBar,
    QWidget,
)

from draftiqe7.ui import icons
from draftiqe7.ui.motion import NORMAL, Blend, mix
from draftiqe7.ui.theme import COLOURS, CORNER, RADIUS, title_font


_NAMED: dict[str, QColor] = {}  # each colour is read from its text once


def colour(name: str, alpha: int = 255) -> QColor:
    """A colour of the theme. A copy, so that the caller may change it."""
    known = _NAMED.get(name)
    if known is None:
        known = _NAMED[name] = QColor(COLOURS[name])
    result = QColor(known)
    if alpha != 255:
        result.setAlpha(alpha)
    return result


def rounded(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path


def hexagon(box: QRectF) -> QPainterPath:
    """A place in a team, from the logo. Nothing else in the app is a hexagon, except the
    steps of the startup guide. It stands on a corner; its height is 1.155 of its width."""
    path = QPainterPath(QPointF(box.center().x(), box.top()))
    quarter = box.height() / 4
    for x, y in ((box.right(), box.top() + quarter), (box.right(), box.bottom() - quarter),
                 (box.center().x(), box.bottom()), (box.left(), box.bottom() - quarter),
                 (box.left(), box.top() + quarter)):
        path.lineTo(x, y)
    path.closeSubpath()
    return path


def paint_focus(painter: QPainter, box: QRectF, radius: float = CORNER, gold: bool = False
                ) -> None:
    """The violet ring of whatever has the keyboard; dark and light on gold, where violet
    would be lost."""
    ring = box.adjusted(1.5, 1.5, -1.5, -1.5)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(colour("secondary"), 3))
    painter.drawPath(rounded(ring, radius))
    if gold:
        painter.setPen(QPen(colour("window"), 1.6))
        painter.drawPath(rounded(ring.adjusted(2.4, 2.4, -2.4, -2.4), max(2.0, radius - 3)))


def kept(key: str, width: int, height: int, ratio: float,
         draw: Callable[[QPainter], None]) -> QPixmap:
    """A picture drawn once and then taken from Qt's own store, which has a limit."""
    picture = QPixmap()
    key = f"draftiqe7:{key}:{width}x{height}@{ratio}"
    if not QPixmapCache.find(key, picture):
        picture = QPixmap(ceil(width * ratio), ceil(height * ratio))
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        draw(painter)
        painter.end()
        QPixmapCache.insert(key, picture)
    return picture


def paint_halo(painter: QPainter, box: QRectF, radius: float, ink: QColor, strength: float,
               width: int = 9) -> None:
    """A soft edge around a box: a shadow in black, or light in gold and purple.

    A few thin outlines cost far less than Qt's blur effects. They are drawn once around a
    small box: its corners are copied, and its straight sides stretched, to fit any box.
    """
    if strength <= 0:
        return
    margin, round_ = width + 1, ceil(radius)
    corner = margin + round_ + 1  # from the outer edge to where the sides run straight
    least = 2 * round_ + 3
    if box.width() < least or box.height() < least:
        _outlines(painter, box, radius, ink, strength, width)
        return
    ratio = painter.device().devicePixelRatioF()
    side = least + 2 * margin
    picture = kept(f"halo:{radius}:{ink.rgba()}:{strength:.3f}:{width}", side, side, ratio,
                   lambda paint: _outlines(
                       paint, QRectF(margin, margin, least, least), radius, ink, strength, width))
    full = box.adjusted(-margin, -margin, margin, margin)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

    def part(to_x, to_y, wide, high, x, y, from_wide, from_high) -> None:
        painter.drawPixmap(QRectF(to_x, to_y, wide, high), picture,
                           QRectF(x * ratio, y * ratio, from_wide * ratio, from_high * ratio))

    left, top, right, bottom = full.left(), full.top(), full.right(), full.bottom()
    across, down = full.width() - 2 * corner, full.height() - 2 * corner
    for to_x, x in ((left, 0), (right - corner, side - corner)):
        for to_y, y in ((top, 0), (bottom - corner, side - corner)):
            part(to_x, to_y, corner, corner, x, y, corner, corner)
    for to_y, y in ((top, 0), (bottom - corner, side - corner)):
        part(left + corner, to_y, across, corner, corner, y, 1, corner)
    for to_x, x in ((left, 0), (right - corner, side - corner)):
        part(to_x, top + corner, corner, down, x, corner, corner, 1)
    painter.restore()


def _outlines(painter: QPainter, box: QRectF, radius: float, ink: QColor, strength: float,
              width: int) -> None:
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for step in range(width):
        tone = QColor(ink)
        tone.setAlphaF(min(1.0, strength * (1 - step / width) ** 2))
        painter.setPen(QPen(tone, 1.4))
        painter.drawPath(rounded(box.adjusted(-step, -step, step, step), radius + step))


class Button(QPushButton):
    """A button whose hover, press and chosen states glide into each other.

    The object name "primary" makes it gold, "tool" leaves out the frame until needed, and
    "link" is words with a thin gold line below, for something that can be changed.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover, self._down, self._on = Blend(self), Blend(self, ms=70), Blend(self)
        self.pressed.connect(lambda: self._down.to(1))
        self.released.connect(lambda: self._down.to(0))
        self.toggled.connect(self._on.to)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        usable = self.isEnabled()
        hover = self._hover.value if usable else 0.0
        down = self._down.value
        # signals can be blocked while a page is filled, so the state itself decides
        if not self._on.state() == Blend.State.Running:
            self._on.value = self._on.target = float(self.isChecked())
        on = self._on.value
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        kind = self.objectName()
        ink = colour("text" if usable else "disabled")
        if kind == "primary" and usable:
            ink = colour("on_accent")
        elif usable:
            ink = mix(ink, colour("accent_hover"), on)
        focused = self.hasFocus()

        def ground(paint: QPainter) -> None:
            self._paint_ground(paint, box, kind, usable, hover, down, on, focused)

        if {hover, down, on} <= {0.0, 1.0}:  # at rest: the same for every such button
            painter.drawPixmap(0, 0, kept(
                f"button:{kind}:{usable:d}{hover:.0f}{down:.0f}{on:.0f}{focused:d}",
                self.width(), self.height(), self.devicePixelRatioF(), ground))
        else:
            ground(painter)

        painter.translate(0, down)  # the label gives way a little
        self._paint_label(painter, box, ink, usable)

    def _paint_ground(self, painter: QPainter, box: QRectF, kind: str, usable: bool,
                      hover: float, down: float, on: float, focused: bool) -> None:
        shape = rounded(box, CORNER)
        if kind == "link":
            if usable:
                line = QRectF(box.left(), box.bottom() - 4, box.width(), 1.6)
                painter.fillRect(line, mix(colour("accent_deep"), colour("accent"), hover))
            if focused:
                paint_focus(painter, box, 6)
            return
        if kind == "primary" and usable:
            top = mix(colour("accent_hover"), QColor("#f7dc8a"), hover)
            bottom = mix(colour("accent"), colour("accent_hover"), hover)
            edge = bottom
        else:
            top = mix(colour("raised"), colour("hover"), hover)
            bottom = mix(colour("surface"), colour("raised"), hover)
            edge = mix(colour("border"), colour("secondary"), hover)
            top, bottom = mix(top, QColor("#3a3019"), on), mix(bottom, QColor("#1f1b13"), on)
            edge = mix(edge, colour("accent"), on)
            if not usable:
                top = bottom = colour("backdrop")
        shown = max(hover, on, down) if kind == "tool" else 1.0
        gradient = QLinearGradient(box.topLeft(), box.bottomLeft())
        gradient.setColorAt(0, mix(top, bottom, down))
        gradient.setColorAt(1, mix(bottom, top, down * 0.4))
        painter.setOpacity(shown)
        painter.fillPath(shape, gradient)
        if usable and shown:  # light along the upper edge, which gives the surface depth
            painter.setPen(QPen(QColor(255, 255, 255, round(18 * (1 - down))), 1))
            painter.drawLine(QPointF(box.left() + CORNER, box.top() + 1),
                             QPointF(box.right() - CORNER, box.top() + 1))
        painter.setPen(QPen(edge, 1))
        painter.drawPath(shape)
        painter.setOpacity(1)
        if focused:
            paint_focus(painter, box, CORNER, gold=kind == "primary")

    def _paint_label(self, painter: QPainter, box: QRectF, ink: QColor, usable: bool) -> None:
        metrics = QFontMetricsF(self.font())
        text = self.text().replace("&", "")
        words = metrics.horizontalAdvance(text)
        size = self.iconSize().width() if not self.icon().isNull() else 0
        gap = 6 if size and text else 0
        x = box.center().x() - (size + gap + words) / 2
        if size:
            mode = QIcon.Mode.Normal if usable else QIcon.Mode.Disabled
            self.icon().paint(painter, round(x), round(box.center().y() - size / 2), size, size,
                              Qt.AlignmentFlag.AlignCenter, mode)
        painter.setPen(ink)
        painter.setFont(self.font())
        painter.drawText(QRectF(x + size + gap, box.top(), words + 2, box.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class NavBar(QTabBar):
    """The pages of the app, with one gold line that travels to the chosen one."""

    def __init__(self) -> None:
        super().__init__()
        self.setDrawBase(False)  # Qt's own line above or below the tabs
        self._needed = 0  # the width of all tabs when tight
        self._from = self._to = QRectF()
        self._way = Blend(self, ms=NORMAL, value=1)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.currentChanged.connect(self._travel)

    def set_tight(self, tight: bool) -> None:
        """Less room around the words, so that all pages stay in view in a small window.

        Where even that is not enough, as on an upright monitor at 125% scaling, the words
        get the least room there is.
        """
        self._set_room("tight", tight)
        self._set_room("narrow", tight and self._short_of_room())

    def _short_of_room(self) -> bool:
        tabs = self.parentWidget()
        tools = tabs.cornerWidget(Qt.Corner.TopRightCorner) if tabs is not None else None
        if not self.property("narrow"):
            self._needed = self.sizeHint().width()
        # the window without the profile tools, the logo and the margins beside them
        taken = tools.sizeHint().width() if tools is not None and not tools.isHidden() else 0
        return self._needed > self.window().width() - taken - 76

    def least_width(self) -> int:
        """What all the tabs need with the least room around their words."""
        if not self._needed or self.property("narrow"):
            return max(self.sizeHint().width(), self._needed - 10 * self.count())
        return self._needed - 10 * self.count()  # 5 less on each side of each word

    def _set_room(self, name: str, on: bool) -> None:
        if bool(self.property(name)) != on:
            self.setProperty(name, on)
            self.style().unpolish(self)
            self.style().polish(self)
            self.setElideMode(self.elideMode())  # Qt keeps the old widths of the tabs otherwise
            self.updateGeometry()

    def _travel(self, index: int) -> None:
        self._from = self._line()
        self._to = QRectF(self.tabRect(index))
        self._way.restart()

    def _line(self) -> QRectF:
        share, a, b = self._way.value, self._from, self._to
        return QRectF(a.x() + (b.x() - a.x()) * share, b.y(),
                      a.width() + (b.width() - a.width()) * share, b.height())

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._way.state() != Blend.State.Running:  # also right after a resize
            self._from = self._to = QRectF(self.tabRect(self.currentIndex()))
        line = self._line()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = QLinearGradient(line.topLeft(), line.topRight())
        for place, alpha in ((0, 0), (0.18, 255), (0.82, 255), (1, 0)):
            ink.setColorAt(place, colour("secondary" if self.hasFocus() else "accent", alpha))
        painter.fillRect(QRectF(line.x(), line.bottom() - 2, line.width(), 2.4), ink)


class FadeLabel(QLabel):
    """A title that lets a new text rise into place."""

    def __init__(self, points: float, ink: str = "text", **kwargs) -> None:
        super().__init__(**kwargs)
        self.setFont(title_font(points))
        self._ink = self._next = colour(ink)
        self._move, self._tone = Blend(self, ms=NORMAL, value=1), Blend(self, ms=NORMAL, value=1)

    def setText(self, text: str) -> None:
        if text != self.text():
            super().setText(text)
            self._move.restart()

    def minimumSizeHint(self) -> QSize:
        """A long title is shortened. It never makes the window wider."""
        return QSize(0, super().minimumSizeHint().height())

    def set_ink(self, name: str) -> None:
        if colour(name) != self._next:
            self._ink, self._next = mix(self._ink, self._next, self._tone.value), colour(name)
            self._tone.restart()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        share = self._move.value
        painter.setOpacity(0.15 + 0.85 * share)
        painter.setFont(self.font())
        painter.setPen(mix(self._ink, self._next, self._tone.value))
        text = QFontMetricsF(self.font()).elidedText(
            self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(QRectF(self.rect()).translated(0, 5 * (1 - share)),
                         self.alignment(), text)


class Notice(QLabel):
    """A message inside a page: what it is about shows in its icon and colour."""

    KINDS = {"info": ("info", "secondary"), "warning": ("report", "accent"),
             "error": ("ban", "danger")}

    def __init__(self, text: str = "", kind: str = "info") -> None:
        super().__init__(text)
        self._kind = kind
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setContentsMargins(38, 9, 12, 9)
        self._come = Blend(self, ms=NORMAL, value=1)

    def say(self, text: str, kind: str) -> None:
        new = (text, kind) != (self.text(), self._kind) or self.isHidden()
        self._kind = kind
        self.setText(text)
        self.setVisible(True)
        if new:
            self._come.restart()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._come.value)
        name, tone = self.KINDS[self._kind]
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS - 2)
        painter.fillPath(shape, mix(colour("surface"), colour(tone), 0.13))
        painter.setPen(QPen(mix(colour("border"), colour(tone), 0.6), 1))
        painter.drawPath(shape)
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(QRectF(box.left(), box.top(), 3, box.height()), colour(tone))
        painter.restore()
        middle = min(box.center().y(), box.top() + 27)  # in view when a long one is scrolled
        icons.draw(painter, name, QRectF(12, middle - 9, 18, 18), colour(tone))
        painter.setPen(colour("text"))
        painter.setFont(self.font())
        painter.drawText(QRectF(self.contentsRect()), int(Qt.AlignmentFlag.AlignVCenter)
                         | int(Qt.TextFlag.TextWordWrap), self.text())


class NoticeArea(QScrollArea):
    """A message of any length. It takes the height it needs where there is room.

    Otherwise it is scrolled, so it never pushes the page or the window apart.
    """

    LINES = (3, 9)  # in view when it is tight, and at most

    def __init__(self) -> None:
        super().__init__()
        self._notice = Notice()
        self.setWidget(self._notice)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)

    def text(self) -> str:
        return self._notice.text()

    def say(self, text: str, kind: str) -> None:
        if self.isHidden():
            self._notice.hide()  # so that it comes into view again as a new one
        if text != self.text():
            self.verticalScrollBar().setValue(0)
        self._notice.say(text, kind)
        self.setVisible(True)
        self._fit()

    def _height(self, lines: int) -> int:
        """Of this many lines, or of the whole message if it is shorter."""
        margins = self._notice.contentsMargins()
        return min(self._notice.heightForWidth(self.width()),
                   lines * self._notice.fontMetrics().lineSpacing()
                   + margins.top() + margins.bottom())

    def sizeHint(self) -> QSize:
        return QSize(super().sizeHint().width(), self._height(self.LINES[1]))

    def minimumSizeHint(self) -> QSize:
        return QSize(super().minimumSizeHint().width(), self._height(self.LINES[0]))

    def _fit(self) -> None:
        self.updateGeometry()
        # Reachable by keyboard only when there is something to scroll.
        whole = self._notice.heightForWidth(self.width()) <= self.height()
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus if whole else Qt.FocusPolicy.TabFocus)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()


class Toast(QWidget):
    """A short confirmation over the window. It asks for nothing and takes no clicks."""

    STAYS = 2600

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.text = ""
        self._come = Blend(self, ms=NORMAL)
        self._come.finished.connect(self._gone)
        self._stay = QTimer(self, singleShot=True, interval=self.STAYS)
        self._stay.timeout.connect(self._leave)
        self.hide()

    def sizeHint(self) -> QSize:
        metrics = QFontMetricsF(self.font())
        return QSize(round(metrics.horizontalAdvance(self.text)) + 64, 42)

    def say(self, text: str) -> None:
        self.text = text
        self.setAccessibleName(text)
        self.resize(self.sizeHint())
        area = self.parentWidget().rect()
        self.move((area.width() - self.width()) // 2, area.height() - self.height() - 34)
        self.show()
        self.raise_()
        self._come.to(1)
        self._stay.start()

    def _leave(self) -> None:
        self._come.to(0)
        self._gone()

    def _gone(self) -> None:
        if self._come.value == 0:
            self.hide()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setOpacity(self._come.value)
        painter.translate(0, 6 * (1 - self._come.value))
        box = QRectF(self.rect()).adjusted(4, 1, -4, -7)
        paint_halo(painter, box, 17, QColor("black"), 0.35, 5)
        shape = rounded(box, box.height() / 2)
        painter.fillPath(shape, colour("raised"))
        painter.setPen(QPen(colour("accent", 170), 1))
        painter.drawPath(shape)
        icons.draw(painter, "done", QRectF(box.left() + 12, box.center().y() - 9, 18, 18),
                   colour("accent"))
        painter.setPen(colour("text"))
        painter.drawText(box.adjusted(37, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter, self.text)


def keep_on_screen(window: QWidget) -> None:
    """Make a window fit the screen it is on: at the first start, after a monitor is
    unplugged or turned, and when its saved place no longer exists.

    A window that fills the screen is left to Windows.
    """
    if window.isMaximized() or window.isFullScreen():
        return
    frame = window.frameGeometry()
    screen = QGuiApplication.screenAt(frame.center()) or window.screen()
    if screen is None:
        return
    room = screen.availableGeometry()
    around = frame.size() - window.size()  # the title bar and the border Windows draws
    size = window.size().boundedTo(room.size() - around).expandedTo(window.minimumSize())
    if size != window.size():
        window.resize(size)
    outer = size + around
    x = max(room.left(), min(frame.x(), room.right() + 1 - outer.width()))
    y = max(room.top(), min(frame.y(), room.bottom() + 1 - outer.height()))
    if (x, y) != (frame.x(), frame.y()):
        window.move(x, y)


def watch_screens(window: QWidget) -> None:
    """Keep the window on a screen from now on."""
    app = QGuiApplication.instance()

    def later(*_) -> None:  # once Windows has finished moving things about
        QTimer.singleShot(200, window, lambda: keep_on_screen(window))

    def watch(screen) -> None:
        screen.availableGeometryChanged.connect(later)
        later()

    for screen in app.screens():
        screen.availableGeometryChanged.connect(later)
    app.screenAdded.connect(watch)
    app.screenRemoved.connect(later)
    keep_on_screen(window)


class Card(QFrame):
    """A panel that lights up under the mouse and turns gold when chosen."""

    def __init__(self, emblem: str) -> None:
        super().__init__(objectName="card")
        self._emblem = emblem
        self._hover, self.chosen = Blend(self), Blend(self, ms=NORMAL)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover, chosen = self._hover.value, self.chosen.value
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS)
        ground = QLinearGradient(box.topLeft(), box.bottomRight())
        ground.setColorAt(0, mix(mix(colour("raised"), colour("hover"), hover),
                                 QColor("#332a17"), chosen))
        ground.setColorAt(1, mix(colour("surface"), QColor("#17150f"), chosen))
        painter.fillPath(shape, ground)
        painter.setPen(QPen(mix(mix(colour("border"), colour("secondary"), hover),
                                colour("accent"), chosen), 1 + 0.6 * chosen))
        painter.drawPath(shape)
        disc = QPointF(box.left() + 38, box.top() + 38)
        painter.setPen(QPen(mix(colour("border_strong"), colour("accent"), chosen), 1.2))
        painter.setBrush(mix(colour("window"), QColor("#2a2314"), chosen))
        painter.drawEllipse(disc, 22, 22)
        icons.draw(painter, self._emblem, QRectF(disc.x() - 12, disc.y() - 12, 24, 24),
                   mix(colour("muted"), colour("accent_hover"), chosen), 1.6)


class WrapRow(QWidget):
    """Two groups of controls: side by side where they fit, else one below the other.

    It never asks for the width of both. All pages share one window, so a row that did
    would keep every page from becoming narrow.
    """

    def __init__(self, main: list[QWidget], more: list[QWidget], gap: int = 16) -> None:
        super().__init__()
        self._gap = gap
        self._groups = [QWidget(), QWidget()]
        for group, controls in zip(self._groups, (main, more), strict=True):
            row = QHBoxLayout(group)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(gap)
            for control in controls:
                row.addWidget(control)
        self._groups[1].layout().addStretch()
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(gap)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(0, 1)
        self.wrapped = False
        self._place()

    def _place(self) -> None:
        for group in self._groups:
            self._grid.removeWidget(group)
        self._grid.addWidget(self._groups[0], 0, 0)
        self._grid.addWidget(self._groups[1], *((1, 0) if self.wrapped else (0, 1)))

    def _widths(self) -> list[int]:
        return [group.minimumSizeHint().width() for group in self._groups]

    def minimumSizeHint(self) -> QSize:
        return QSize(max(self._widths()), super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        wrapped = self.width() < sum(self._widths()) + self._gap
        if wrapped != self.wrapped:
            self.wrapped = wrapped
            self._place()
            self.updateGeometry()


class Empty(QWidget):
    """What to say, and what to do, where a list has nothing to show."""

    def __init__(self, emblem: str) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._emblem = emblem
        self.title = self.hint = ""

    def say(self, title: str, hint: str) -> None:
        self.title, self.hint = title, hint
        self.setAccessibleName(f"{title} {hint}")
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle, y = self.width() / 2, max(6.0, self.height() * 0.38 - 50)
        painter.setPen(QPen(colour("border_strong"), 1.2))
        painter.setBrush(colour("window"))
        painter.drawEllipse(QPointF(middle, y + 28), 28, 28)
        icons.draw(painter, self._emblem, QRectF(middle - 14, y + 14, 28, 28), colour("muted"), 1.5)
        font = title_font(13)
        high = QFontMetricsF(font).height()
        painter.setFont(font)
        painter.setPen(colour("text"))
        painter.drawText(QRectF(12, y + 66, self.width() - 24, high),
                         Qt.AlignmentFlag.AlignCenter, QFontMetricsF(font).elidedText(
                             self.title, Qt.TextElideMode.ElideRight, self.width() - 24))
        painter.setFont(self.font())
        painter.setPen(colour("muted"))
        painter.drawText(QRectF(12, y + 70 + high, self.width() - 24, 60),
                         int(Qt.AlignmentFlag.AlignHCenter) | int(Qt.TextFlag.TextWordWrap),
                         self.hint)
