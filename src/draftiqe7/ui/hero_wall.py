"""The heroes as pictures, in groups that can be folded.

Each group is a list of its own that is as tall as its heroes, so that only what is in view
is ever drawn. The figures are read and cut in the background, those in view first; until
one has come, the small face stands there. All groups together go by one set of arrow keys.
"""

import time
from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass
from math import ceil
from threading import Lock

from PySide6.QtCore import (
    QAbstractListModel,
    QEvent,
    QModelIndex,
    QObject,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QListView,
    QScrollArea,
    QSizePolicy,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.models.hero import Hero
from draftiqe7.portraits import PortraitStore
from draftiqe7.ui.art import Artwork, element_colour
from draftiqe7.ui.cards import lines_of, shade, sized, write
from draftiqe7.ui.controls import Button, colour, paint_focus, rounded
from draftiqe7.ui.icons import draw as draw_icon
from draftiqe7.ui.motion import mix
from draftiqe7.ui.pictures import SIZE as FACE_SIZE
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import pick, title_font

ITEM = Qt.ItemDataRole.UserRole
CORNER = 14  # of a card
GAP = 10  # between two cards
SHARE = 0.44  # of the figure's height: head and chest
BEGIN = 25  # ms
MOST_WAITING = 80  # figures asked for and not made yet; what was scrolled past gives way
MOST_BYTES = 48_000_000  # of finished figures: all heroes at 100%, those in view at 200%


@dataclass(frozen=True)
class Item:
    """One hero as it stands in a group."""

    hero: Hero
    below: str  # the line under the name
    said: str  # all of it, for a screen reader


class FigureStore(QObject):
    """Figures cut to the size of a card, made in the background."""

    ready = Signal(str)  # hero ID
    _made = Signal(object, object)  # what was asked for, and the picture or None

    def __init__(self, store: PortraitStore, parent=None) -> None:
        super().__init__(parent)
        self._store = store
        self._size, self._ratio = QSize(1, 1), 1.0
        self._kept: OrderedDict[str, tuple[tuple, QPixmap | None]] = OrderedDict()
        self._bytes = 0
        self._lock = Lock()
        self._waiting: OrderedDict[tuple, Hero] = OrderedDict()
        self._working = False
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # older PCs need the other cores for the game
        self._made.connect(self._keep)
        # Reading a picture holds Python back for some milliseconds, so the view that asks for
        # them is painted first.
        self._begin = QTimer(self, singleShot=True, interval=BEGIN)
        self._begin.timeout.connect(self._start)

    def set_size(self, size: QSize, ratio: float) -> None:
        self._size, self._ratio = QSize(size), ratio

    def get(self, hero: Hero) -> QPixmap | None:
        """The figure, of an earlier size while the new one is made. None: not here."""
        key = hero.id, self._size.width(), self._size.height(), self._ratio
        found = self._kept.get(hero.id)
        if found is not None:
            self._kept.move_to_end(hero.id)
        if found is None or found[0] != key and found[1] is not None:
            self._ask(key, hero)
        return found and found[1]

    def _ask(self, key: tuple, hero: Hero) -> None:
        with self._lock:
            self._waiting[key] = hero
            self._waiting.move_to_end(key)
            while len(self._waiting) > MOST_WAITING:
                self._waiting.popitem(last=False)
            if self._working:
                return
        if not self._begin.isActive():
            self._begin.start()

    def _start(self) -> None:
        with self._lock:
            if self._working or not self._waiting:
                return
            self._working = True
        self._pool.start(self._work)

    def _work(self) -> None:
        while True:
            with self._lock:
                if not self._waiting:
                    self._working = False
                    return
                key, hero = self._waiting.popitem()  # the one asked for last is in view
            try:
                image = self._store.load(hero)
                made = None if image is None else cut(Artwork(image, hero.id), hero, *key[1:])
            except Exception:  # a picture is never worth an error; the face stays
                made = None
            try:
                self._made.emit(key, made)
            except RuntimeError:
                return  # the window has gone in the meantime
            time.sleep(0.002)  # the window goes first

    def _keep(self, key: tuple, image: QImage | None) -> None:
        old = self._kept.pop(key[0], None)
        self._bytes -= _bytes(old)
        picture = None
        if image is not None:
            picture = QPixmap.fromImage(image)
            picture.setDevicePixelRatio(key[3])
        self._kept[key[0]] = key, picture
        self._bytes += _bytes(self._kept[key[0]])
        while self._bytes > MOST_BYTES and len(self._kept) > 1:
            self._bytes -= _bytes(self._kept.popitem(last=False)[1])
        if picture is not None:
            self.ready.emit(key[0])

    def pause(self) -> None:
        """Nothing is in view any more: what is not begun is not made."""
        self._begin.stop()
        with self._lock:
            self._waiting.clear()

    def finish(self) -> None:
        """Before the window closes."""
        self.pause()
        self._pool.waitForDone()


def _bytes(kept: tuple[tuple, QPixmap | None] | None) -> int:
    picture = kept and kept[1]
    return picture.width() * picture.height() * 4 if picture else 0


def paint_stage(painter: QPainter, box: QRectF, element: str | None) -> None:
    """The dark ground of a card, lit a little in the hero's element."""
    stage, tint = QLinearGradient(box.topLeft(), box.bottomLeft()), element_colour(element)
    stage.setColorAt(0, mix(colour("raised"), tint, 0.12))
    stage.setColorAt(0.6, mix(colour("raised"), tint, 0.30))
    stage.setColorAt(1, colour("surface"))
    painter.fillRect(box, stage)


def cut(artwork: Artwork, hero: Hero, width: int, height: int, ratio: float) -> QImage:
    """The upper part of the figure on its stage, dissolving downwards behind the words. Only
    images are used, since this runs beside the interface."""
    image = QImage(ceil(width * ratio), ceil(height * ratio),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing
                           | QPainter.RenderHint.SmoothPixmapTransform)
    painter.scale(ratio, ratio)
    box = QRectF(0, 0, width, height)
    painter.setClipPath(rounded(box, CORNER))
    paint_stage(painter, box, hero.element)
    part = artwork.part(QSize(width, height), SHARE, ratio)
    shown = part.intersected(artwork.image.rect())
    scale = width / max(1, part.width())
    target = QRectF((shown.x() - part.x()) * scale, (shown.y() - part.y()) * scale,
                    shown.width() * scale, shown.height() * scale)
    # Scaled down in one smooth step; a painter alone would leave jagged edges.
    piece = artwork.image.copy(shown).scaled(
        max(1, round(target.width() * ratio)), max(1, round(target.height() * ratio)),
        Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    painter.drawImage(target, piece)
    shade(painter, box, height * 0.52)
    painter.end()
    return image


class _Model(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[Item] = []

    def show(self, items: list[Item]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self.items[index.row()]
        if role == ITEM:
            return item
        if role == Qt.ItemDataRole.DisplayRole:
            return item.hero.name
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return item.said
        return None


class _Type:
    """The letters of a card, made once for each font of the wall."""

    def __init__(self, base: QFont) -> None:
        self.name = title_font(base.pointSizeF() + 0.5)
        self.small = sized(base, 0)
        self.names, self.smalls = QFontMetricsF(self.name), QFontMetricsF(self.small)


class _Card(QStyledItemDelegate):
    def __init__(self, wall: "HeroWall") -> None:
        super().__init__(wall)
        self._wall = wall
        self._types: dict[str, _Type] = {}
        self._lines: dict[tuple, list[str]] = {}

    def type(self) -> _Type:
        base = self._wall.font()
        key = base.key()
        if key not in self._types:
            self._types, self._lines = {key: _Type(base)}, {}
        return self._types[key]

    def paint(self, painter: QPainter, option, index) -> None:
        wall, item = self._wall, index.data(ITEM)
        hero, type_ = item.hero, self.type()
        view = option.widget
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(QRect(option.rect.topLeft(), wall.card))
        shape = rounded(box, CORNER)
        figure = wall.figures.get(hero)
        if figure is not None:
            painter.drawPixmap(box, figure, QRectF(figure.rect()))
        else:
            painter.save()
            painter.setClipPath(shape)
            paint_stage(painter, box, hero.element)
            side = min(box.width() * 0.62, FACE_SIZE)
            wall.pictures.icon(hero).paint(painter, QRect(
                round(box.center().x() - side / 2), round(box.top() + box.height() * 0.1),
                round(side), round(side)))
            shade(painter, box, box.top() + box.height() * 0.52)
            painter.restore()

        room = box.width() - 20
        key = hero.id, round(room)
        if key not in self._lines:
            self._lines[key] = lines_of(hero.name, type_.names, room, 3)
        lines = self._lines[key]
        high = len(lines) * type_.names.height() + (
            type_.smalls.height() if item.below else 0)
        y = box.bottom() - 9 - high
        for line in lines:
            y = write(painter, QRectF(box.left() + 10, y, room, high), line, type_.name,
                      colour("text"))
        if item.below:
            write(painter, QRectF(box.left() + 10, y, room, high), item.below, type_.small,
                  colour("muted"))

        ticked = wall.picking and hero.id in wall.ticked
        chosen = ticked or not wall.picking and hero.id == wall.chosen
        over = view.over == index.row()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(colour("accent" if chosen else "secondary" if over else "border"),
                            2.4 if chosen else 1.2))
        painter.drawPath(rounded(box.adjusted(1, 1, -1, -1), CORNER - 1))
        if wall.picking or chosen:
            self._paint_tick(painter, QRectF(box.right() - 34, box.top() + 8, 26, 26), chosen)
        if view.hasFocus() and view.by_key and view.currentIndex() == index:
            paint_focus(painter, box, CORNER)
        painter.restore()

    @staticmethod
    def _paint_tick(painter: QPainter, disc: QRectF, on: bool) -> None:
        painter.setPen(QPen(colour("accent" if on else "muted"), 1.6))
        painter.setBrush(colour("accent") if on else colour("window", 190))
        painter.drawEllipse(disc)
        if on:
            ink = QPen(colour("on_accent"), 2.4)
            ink.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(ink)
            x, y, side = disc.x(), disc.y(), disc.width()
            painter.drawPolyline([QPointF(x + side * a, y + side * b) for a, b in
                                  ((0.28, 0.53), (0.44, 0.69), (0.73, 0.35))])

    def sizeHint(self, option, index) -> QSize:
        return self._wall.card + QSize(GAP, GAP)


class _Cards(QListView):
    """The heroes of one group. The wall scrolls, not this."""

    def __init__(self, wall: "HeroWall", name: str) -> None:
        super().__init__(objectName="heroGrid")
        self._wall, self.over, self.by_key = wall, -1, False
        self.setAccessibleName(name)
        self.setModel(_Model())
        self.setItemDelegate(wall.delegate)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def items(self) -> list[Item]:
        return self.model().items

    def fit(self, columns: int) -> None:
        cell = self._wall.card + QSize(GAP, GAP)
        if cell != self.gridSize():
            self.setGridSize(cell)
        self.setFixedHeight(ceil(len(self.items) / columns) * cell.height())

    def row_of(self, hero_id: str | None) -> int:
        return next((row for row, item in enumerate(self.items) if item.hero.id == hero_id), -1)

    def redraw(self, row: int) -> None:
        if 0 <= row < len(self.items):
            self.viewport().update(self.visualRect(self.model().index(row, 0)))

    def _hover(self, row: int) -> None:
        if row != self.over:
            old, self.over = self.over, row
            self.redraw(old)
            self.redraw(row)

    def mouseMoveEvent(self, event) -> None:
        index = self.indexAt(event.position().toPoint())
        self._hover(index.row() if index.isValid() else -1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover(-1)

    def mousePressEvent(self, event) -> None:
        self.by_key = False
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        index = self.indexAt(event.position().toPoint())
        if (event.button() == Qt.MouseButton.LeftButton and index.isValid()
                and index == self.currentIndex()):
            self._wall.press(self.items[index.row()].hero.id)

    def mouseDoubleClickEvent(self, event) -> None:
        """The second click of two must not tick or open once more."""
        event.accept()

    def wheelEvent(self, event) -> None:
        event.ignore()  # the wall scrolls

    def focusInEvent(self, event) -> None:
        self.by_key = event.reason() in (Qt.FocusReason.TabFocusReason,
                                         Qt.FocusReason.BacktabFocusReason,
                                         Qt.FocusReason.ShortcutFocusReason,
                                         Qt.FocusReason.OtherFocusReason)
        super().focusInEvent(event)
        if not self.currentIndex().isValid() and self.items:
            self.setCurrentIndex(self.model().index(0, 0))
        if self.by_key:
            self._wall.bring_into_view(self, max(0, self.currentIndex().row()))
        self.viewport().update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.viewport().update()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            row = self.currentIndex().row()
            if 0 <= row < len(self.items) and not event.isAutoRepeat():
                self._wall.press(self.items[row].hero.id)
        elif not self._wall.step(self, key):
            event.ignore()  # Escape, and letters for the page

    def viewportEvent(self, event) -> bool:
        # Qt scrolls a list to its current hero although there is nothing to scroll.
        if event.type() == QEvent.Type.Resize and self.verticalScrollBar().value():
            self.verticalScrollBar().setValue(0)
        return super().viewportEvent(event)


class Head(QWidget):
    """The line above a group: its name and how many. A tap folds it."""

    def __init__(self, name: str) -> None:
        super().__init__()
        self.name, self.count = name, 0
        self.fold = _FoldButton(name)
        self.all = Button("All", objectName="link")
        self.all.setAccessibleName(f"Choose all: {name}")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, GAP, 0)
        self.row.setSpacing(16)
        self.row.addWidget(self.fold)
        self.row.addStretch(1)
        self.row.addWidget(self.all)

    def put(self, widget: QWidget) -> None:
        """Something that belongs to this group, such as its switch."""
        self.row.insertWidget(1, widget)


class _FoldButton(Button):
    def __init__(self, name: str) -> None:
        super().__init__(objectName="tool")
        self._name, self.count = name, 0
        self.setCheckable(True)  # checked: open
        self.setChecked(True)
        self.toggled.connect(lambda _: self.say(self.count))

    def _type(self) -> QFont:
        return sized(self.font(), 3, True)

    def say(self, count: int) -> None:
        self.count = count
        self.setAccessibleName(f"{self._name}: {count}. {'Open' if self.isChecked() else 'Folded'}")
        self.setToolTip("Fold this group" if self.isChecked() else "Open this group")
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        metrics = QFontMetricsF(self._type())
        return QSize(round(metrics.horizontalAdvance(f"{self._name}  {self.count}")) + 46,
                     round(metrics.height()) + 14)

    minimumSizeHint = sizeHint

    def _paint_ground(self, painter, box, kind, usable, hover, down, on, focused) -> None:
        super()._paint_ground(painter, box, kind, usable, hover, down, 0.0, focused)

    def _paint_label(self, painter: QPainter, box: QRectF, _ink: QColor, _usable: bool) -> None:
        draw_icon(painter, "less" if self.isChecked() else "more",
                  QRectF(box.left() + 4, box.center().y() - 11, 22, 22), colour("muted"), 2)
        font = self._type()
        painter.setFont(font)
        painter.setPen(colour("text"))
        words = QRectF(box.left() + 32, box.top(), box.width() - 34, box.height())
        align = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        painter.drawText(words, align, self._name)
        wide = QFontMetricsF(font).horizontalAdvance(f"{self._name}  ")
        painter.setPen(colour("muted"))
        painter.drawText(words.adjusted(wide, 0, 8, 0), align, str(self.count))


@dataclass
class Group:
    key: str
    head: Head
    cards: _Cards
    box: QFrame


class HeroWall(QScrollArea):
    """All groups below each other."""

    opened = Signal(str)  # a hero was tapped
    ticks_changed = Signal()
    folded = Signal()

    def __init__(self, pictures: HeroPictures, store: PortraitStore,
                 groups: Iterable[tuple[str, str]]) -> None:
        super().__init__()
        self.pictures = pictures
        self.figures = FigureStore(store, self)
        self.card = QSize(132, 172)
        self.delegate = _Card(self)
        self.chosen: str | None = None  # whose details are open
        self.picking = False  # several are being chosen
        self.ticked: set[str] = set()
        self._columns, self._large = 1, False
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)  # one width
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.verticalScrollBar().setSingleStep(48)
        body = QWidget(objectName="scrollBody")
        self._column = QVBoxLayout(body)
        self._column.setContentsMargins(0, 0, 0, 8)
        self._column.setSpacing(6)
        self.groups: dict[str, Group] = {}
        for key, name in groups:
            self._add(key, name)
        self._column.addStretch(1)
        self.setWidget(body)
        self._sized = QTimer(self, singleShot=True, interval=160)
        self._sized.timeout.connect(self._new_size)
        self.figures.ready.connect(self._came)

    def _add(self, key: str, name: str) -> None:
        head, cards, box = Head(name), _Cards(self, name), QFrame()
        inside = QVBoxLayout(box)
        inside.setContentsMargins(0, 0, 0, 6)
        inside.setSpacing(4)
        inside.addWidget(head)
        inside.addWidget(cards)
        head.fold.toggled.connect(lambda on, group=key: self._fold(group, on))
        head.all.clicked.connect(lambda _=False, group=key: self.tick_all(group))
        head.all.hide()
        box.hide()
        self._column.addWidget(box)
        self.groups[key] = Group(key, head, cards, box)

    def add_below(self, widget: QWidget) -> None:
        self._column.insertWidget(self._column.count() - 1, widget)

    # What it shows

    def show_groups(self, found: dict[str, list[Item]]) -> None:
        """Only groups that changed are laid out anew."""
        for key, group in self.groups.items():
            items = found.get(key, [])
            cards = group.cards
            if items != cards.items:
                current = cards.currentIndex().row()
                before = cards.items[current].hero.id if 0 <= current < len(cards.items) else None
                cards.over = -1
                cards.model().show(items)
                if items and cards.hasFocus():
                    row = cards.row_of(before)
                    cards.setCurrentIndex(cards.model().index(
                        row if row >= 0 else min(current, len(items) - 1), 0))
                cards.fit(self._columns)
            group.head.fold.say(len(items))
            group.box.setVisible(bool(items))
        known = {item.hero.id for items in found.values() for item in items}
        if not self.ticked <= known:  # what is out of view is not changed unseen
            self.ticked &= known
            self.ticks_changed.emit()

    def shown(self) -> list[str]:
        """The heroes in open groups, in order."""
        return [item.hero.id for group in self.groups.values() if group.head.fold.isChecked()
                for item in group.cards.items]

    def set_folded(self, keys: Iterable[str]) -> None:
        wanted = set(keys)
        for key, group in self.groups.items():
            fold = group.head.fold
            fold.blockSignals(True)
            fold.setChecked(key not in wanted)
            fold.blockSignals(False)
            fold.say(fold.count)
            group.cards.setVisible(key not in wanted)

    def folded_keys(self) -> list[str]:
        return [key for key, group in self.groups.items() if not group.head.fold.isChecked()]

    def _fold(self, key: str, on: bool) -> None:
        self.groups[key].cards.setVisible(on)
        self.folded.emit()

    def _update(self) -> None:
        for group in self.groups.values():
            group.cards.viewport().update()

    def choose(self, hero_id: str | None) -> None:
        old, self.chosen = self.chosen, hero_id
        for group in self.groups.values():
            for one in (old, hero_id):
                group.cards.redraw(group.cards.row_of(one))

    def _came(self, hero_id: str) -> None:
        for group in self.groups.values():
            if group.cards.isVisible():
                group.cards.redraw(group.cards.row_of(hero_id))

    # Choosing

    def press(self, hero_id: str) -> None:
        if not self.picking:
            self.opened.emit(hero_id)
            return
        self.ticked ^= {hero_id}
        for group in self.groups.values():
            group.cards.redraw(group.cards.row_of(hero_id))
        self.ticks_changed.emit()

    def pick_several(self, on: bool) -> None:
        self.picking = on
        self.ticked.clear()
        for group in self.groups.values():
            group.head.all.setVisible(on)
        self._update()
        self.ticks_changed.emit()

    def tick_all(self, key: str) -> None:
        """All of a group, or none if all are ticked already."""
        members = {item.hero.id for item in self.groups[key].cards.items}
        self.ticked = self.ticked - members if members <= self.ticked else self.ticked | members
        self._update()
        self.ticks_changed.emit()

    # Going through them by keyboard

    def _open_groups(self) -> list[_Cards]:
        return [group.cards for group in self.groups.values()
                if group.cards.items and group.head.fold.isChecked()]

    def step(self, cards: _Cards, key: int) -> bool:
        """An arrow key, also from one group into the next. False: not a key of this."""
        row, last, across = cards.currentIndex().row(), len(cards.items) - 1, self._columns
        row = max(0, row)
        if key == Qt.Key.Key_Home:
            return self.focus(cards, 0)
        if key == Qt.Key.Key_End:
            return self.focus(cards, last)
        if key == Qt.Key.Key_PageDown:
            return self.focus(cards, min(last, row + self._page()))
        if key == Qt.Key.Key_PageUp:
            return self.focus(cards, max(row % across, row - self._page()))
        moves = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -across,
                 Qt.Key.Key_Down: across}
        if key not in moves:
            return False
        wanted, groups = row + moves[key], self._open_groups()
        place = groups.index(cards)
        if key == Qt.Key.Key_Down and wanted > last and row // across < last // across:
            wanted = last  # the last row is shorter
        if 0 <= wanted <= last:
            return self.focus(cards, wanted)
        if wanted < 0 and place:
            before = groups[place - 1]
            end = len(before.items) - 1
            if key == Qt.Key.Key_Left:
                return self.focus(before, end)
            return self.focus(before, min(end, end // across * across + row % across))
        if wanted > last and place + 1 < len(groups):
            after = groups[place + 1]
            return self.focus(after, 0 if key == Qt.Key.Key_Right else min(
                row % across, len(after.items) - 1))
        return True

    def _page(self) -> int:
        """How many heroes a page down goes past: whole rows."""
        rows = max(1, self.viewport().height() // (self.card.height() + GAP) - 1)
        return rows * self._columns

    def focus(self, cards: _Cards, row: int) -> bool:
        old = cards.currentIndex().row()
        cards.setCurrentIndex(cards.model().index(row, 0))
        cards.by_key = True
        if not cards.hasFocus():
            cards.setFocus(Qt.FocusReason.OtherFocusReason)
        cards.redraw(old)
        cards.redraw(row)
        self.bring_into_view(cards, row)
        return True

    def focus_hero(self, hero_id: str | None) -> bool:
        """Give the keys to this hero, or to the first one. False if nobody is in view."""
        groups = self._open_groups()
        for cards in groups:
            row = cards.row_of(hero_id)
            if row >= 0:
                return self.focus(cards, row)
        return bool(groups) and self.focus(groups[0], 0)

    def bring_into_view(self, cards: _Cards, row: int) -> None:
        self.widget().layout().activate()
        box = cards.visualRect(cards.model().index(row, 0))
        top = cards.mapTo(self.widget(), box.topLeft()).y()
        middle, half = top + self.card.height() // 2, self.card.height() // 2 + 8
        self.ensureVisible(0, middle, 0, min(half, self.viewport().height() // 2))

    def show_hero(self, hero_id: str) -> None:
        """Keep this hero in view, also after the window has found its new shape."""
        for group in self.groups.values():
            row = group.cards.row_of(hero_id)
            if row >= 0 and group.head.fold.isChecked():
                self.bring_into_view(group.cards, row)

    # Sizes

    def set_large(self, large: bool) -> None:
        if large != self._large:
            self._large = large
            self._fit()

    def _fit(self) -> None:
        """Cards share the whole width, so that no gap is left at the side."""
        room = self.viewport().width()
        if room < 60:
            return
        type_ = self.delegate.type()
        # Wide enough for a long name of one word, also with large text.
        least = type_.names.horizontalAdvance("ae-NINGNING") + 22
        wanted = max(least, 178 if self._large else pick(162, 140) if room >= 1100
                     else pick(146, 128) if room >= 700
                     else pick(130, 116))
        columns = max(2, round(room / (wanted + GAP)))
        while columns > 1 and room / columns - GAP < least:
            columns -= 1
        # Qt keeps a few pixels back when it decides how many fit in a row.
        wide = (room - 4) // columns - GAP
        words = 2 * type_.names.height() + type_.smalls.height()
        card = QSize(wide, round(max(wide * 1.24, wide * 0.72 + words)))
        if card == self.card and columns == self._columns:
            return
        self.card, self._columns = card, columns
        for group in self.groups.values():
            group.cards.fit(columns)
        self._sized.start()

    def _new_size(self) -> None:
        """Once the window has come to rest, the figures are made in the new size."""
        self.figures.set_size(self.card, self.devicePixelRatioF())
        self._update()

    def fit_density(self) -> None:
        self._fit()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit()
        self._new_size()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.figures.pause()

    def minimumSizeHint(self) -> QSize:
        return QSize(280, 160)
