"""What the page "Meta" is made of: hero cards with a true share, rows of answers, a stage."""

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader, cutout, fade
from draftiqe7.ui.cards import lines_of, paint_figure, shade, sized, write
from draftiqe7.ui.controls import Button, colour, paint_focus, rounded
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.meta_facts import Answer, Layer, Listed
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.pictures import HeroPictures, empty_frame
from draftiqe7.ui.theme import CORNER

FACE = 44
STEP = 12  # how many more rows come with a tap on "more"


def paint_share(painter: QPainter, box: QRectF, share: float) -> None:
    """As much of the line as the share is: 25% fill a quarter, whatever the others have."""
    radius = box.height() / 2
    painter.fillPath(rounded(box, radius), colour("border"))
    if share > 0:
        full = QRectF(box.left(), box.top(), max(box.height(), box.width() * min(1.0, share)),
                      box.height())
        painter.fillPath(rounded(full, radius), colour("secondary"))


def paint_face(painter: QPainter, box: QRect, pictures: HeroPictures, hero: Hero | None) -> None:
    painter.save()
    painter.setClipPath(rounded(QRectF(box), 9))
    if hero is None:
        painter.drawPixmap(box, empty_frame())
    else:
        pictures.icon(hero).paint(painter, box)
    painter.restore()


class _Choice(QAbstractButton):
    """A hero that opens its page. Everything on it is drawn; it glides when pointed at."""

    def __init__(self, hero_id: str) -> None:
        super().__init__()
        self.hero_id = hero_id
        self._hover = Blend(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
        else:
            super().keyPressEvent(event)

    def _painter(self) -> QPainter:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        return painter


class PickCard(_Choice):
    """An upright card: the figure, the name, and the share with its line."""

    def __init__(self, entry: Listed, hero: Hero | None, name: str, what: str,
                 pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__(entry.hero)
        self._entry, self._hero, self._name = entry, hero, name
        self._pictures, self._art, self._cut = pictures, art, {}
        self.setAccessibleName(f"{name}, {what} {entry.exact}")
        self.setToolTip(self.accessibleName())
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        art.ready.connect(self._came)

    def sizeHint(self) -> QSize:
        return QSize(130, 190)

    def _came(self, hero_id: str) -> None:
        if hero_id == self.hero_id:
            self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._cut.clear()

    def paintEvent(self, _event) -> None:
        painter = self._painter()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, CORNER)
        name, small = sized(self.font(), 0.5, True), sized(self.font(), 0)
        room = box.width() - 20
        lines = lines_of(self._name, QFontMetricsF(name), room, 2)
        high = QFontMetricsF(name).height() * len(lines) + QFontMetricsF(small).height() + 16
        top = box.bottom() - high - 6
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(box, colour("window"))
        if self._hero is not None:
            # What was cut out stays with the card: at most 16 figures are kept in memory.
            there = self._cut or self._art.get(self._hero) is not None
            stage = box if there else QRectF(box.topLeft(), QPointF(box.right(), top))
            paint_figure(painter, stage, self._hero, self._art, self._pictures, 0.5,
                         self.devicePixelRatioF(), self._cut)
            if there:
                shade(painter, box, top - 46)
        painter.restore()
        at = QRectF(box.left() + 10, top, room, high)
        at.setTop(write(painter, at, self._name, name, colour("text"), 2))
        at.setTop(write(painter, at, self._entry.exact, small, colour("opponent")) + 4)
        paint_share(painter, QRectF(at.left(), at.top(), room, 5), self._entry.share)
        painter.setPen(QPen(mix(colour("border"), colour("secondary"), self._hover.value), 1))
        painter.drawPath(shape)
        if self.hasFocus():
            paint_focus(painter, QRectF(self.rect()))


class ShareRow(_Choice):
    """One line of a list: place, face, name, the figure in words and its line."""

    def __init__(self, place: int, entry: Listed, hero: Hero | None, name: str, what: str,
                 pictures: HeroPictures) -> None:
        super().__init__(entry.hero)
        self._place, self._entry, self._hero, self._name = place, entry, hero, name
        self._pictures = pictures
        self.setAccessibleName(", ".join(filter(None, (
            f"{place}. {name}", f"{what} {entry.exact}", entry.note))))
        self.setToolTip(self.accessibleName())
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(260, max(FACE, round(QFontMetricsF(self.font()).height()) + 14) + 12)

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.sizeHint().height())

    def paintEvent(self, _event) -> None:
        painter = self._painter()
        if self._hover.value:
            painter.fillPath(rounded(QRectF(self.rect()), CORNER),
                             colour("hover", round(130 * self._hover.value)))
        bold, plain = sized(self.font(), 0, True), sized(self.font(), 0)
        line = QFontMetricsF(bold).height()
        numbers = QFontMetricsF(plain).horizontalAdvance("88")
        painter.setFont(plain)
        painter.setPen(colour("muted"))
        painter.drawText(QRectF(4, 0, numbers, self.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                         str(self._place))
        face = QRect(round(numbers) + 14, (self.height() - FACE) // 2, FACE, FACE)
        paint_face(painter, face, self._pictures, self._hero)
        left = face.right() + 12
        room = self.width() - left - 8
        top = (self.height() - line - 11) / 2
        said = self._entry.exact + (f", {self._entry.note}" if self._entry.note else "")
        if room < QFontMetricsF(plain).averageCharWidth() * 58:
            said = self._entry.exact  # so for every row alike; the name counts more
        wide = QFontMetricsF(plain).horizontalAdvance(said)
        painter.drawText(QRectF(left + room - wide - 1, top, wide + 2, line),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, said)
        write(painter, QRectF(left, top, room - wide - 10, line), self._name, bold, colour("text"))
        paint_share(painter, QRectF(left, top + line + 5, room, 5), self._entry.share)
        if self.hasFocus():
            paint_focus(painter, QRectF(self.rect()))


class HeroLine(_Choice):
    """A hero with one sentence about it. Whom the player can draft has a tick and the word."""

    LINES = 3

    def __init__(self, hero_id: str, hero: Hero | None, name: str, state: str, usable: bool,
                 says: str, pictures: HeroPictures) -> None:
        super().__init__(hero_id)
        self.name, self.state, self.usable, self.says = name, state, usable, says
        self._hero, self._pictures = hero, pictures
        self.marked = False  # the one that Enter opens, while a name is typed
        self._highs: dict[int, int] = {}  # by width: a layout asks for each many times
        self.setAccessibleName(". ".join(filter(None, (name, state, says))))
        self.setAccessibleDescription("Opens this hero")
        self.setToolTip(self.accessibleName())
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._highs.clear()
            self.updateGeometry()  # larger letters need more room

    def mark(self, on: bool) -> None:
        self.marked = on
        self.update()

    def _fonts(self):
        return sized(self.font(), 0.5, True), sized(self.font(), 0)

    def _left(self) -> int:
        return 6 + FACE + 12

    def _said(self, width: int) -> list[str]:
        return lines_of(self.says, QFontMetricsF(self._fonts()[1]),
                        max(40, width - self._left() - 8), self.LINES)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        if width not in self._highs:
            bold, plain = map(QFontMetricsF, self._fonts())
            self._highs[width] = round(max(
                FACE, bold.height() + len(self._said(width)) * plain.height()) + 14)
        return self._highs[width]

    def sizeHint(self) -> QSize:
        return QSize(280, self.heightForWidth(self.width() or 280))

    def minimumSizeHint(self) -> QSize:
        return QSize(150, FACE + 14)

    def paintEvent(self, _event) -> None:
        painter = self._painter()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, CORNER)
        if self._hover.value or self.marked:
            painter.fillPath(shape, colour("hover", round(150 * max(
                self._hover.value, float(self.marked)))))
        if self.marked:
            painter.setPen(QPen(colour("secondary"), 1.6))
            painter.drawPath(shape)
        bold, plain = self._fonts()
        lines = self._said(self.width())
        line, small = QFontMetricsF(bold).height(), QFontMetricsF(plain).height()
        top = (self.height() - line - small * len(lines)) / 2
        face = QRect(6, round(max(7, min(top, (self.height() - FACE) / 2))), FACE, FACE)
        paint_face(painter, face, self._pictures, self._hero)
        left = float(self._left())
        room = self.width() - left - 8
        wide = QFontMetricsF(plain).horizontalAdvance(self.state) + (
            22 if self.usable else 0) if self.state else 0
        if wide > room * 0.5:  # the tick alone; the word stays for who points or listens
            wide = 22 if self.usable else 0
        name = QFontMetricsF(bold).elidedText(
            self.name, Qt.TextElideMode.ElideRight, room - wide - 12)
        write(painter, QRectF(left, top, room - wide, line), name, bold, colour("text"))
        if wide:
            x = left + QFontMetricsF(bold).horizontalAdvance(name) + 12
            if self.usable:
                icons.draw(painter, "done", QRectF(x, top + (line - 16) / 2, 16, 16),
                           colour("accent"), 2)
                x += 21
            if wide > 22:
                write(painter, QRectF(x, top + (line - small) / 2, wide, small), self.state, plain,
                      colour("accent" if self.usable else "muted"))
        y = top + line
        painter.setPen(colour("text"))
        painter.setFont(plain)
        for said in lines:
            painter.drawText(QRectF(left, y, room, small), Qt.AlignmentFlag.AlignVCenter, said)
            y += small
        if self.hasFocus():
            paint_focus(painter, QRectF(self.rect()))


class AnswerRow(QWidget):
    """One answer: whoever gives it, and below it, once asked for, what it stands on."""

    chosen = Signal(str)

    def __init__(self, answer: Answer, lines: list[HeroLine]) -> None:
        super().__init__()
        self.answer, self.lines = answer, lines
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        for line in lines:
            column.addWidget(line)
            line.clicked.connect(lambda _=False, hero=line.hero_id: self.chosen.emit(hero))
        self.more: QLabel | None = None  # made when it is asked for

    def open(self, on: bool) -> None:
        if self.more is None:
            if not on:
                return
            self.more = wrapped(self.answer.more, "muted")
            self.more.setContentsMargins(6 + FACE + 12, 0, 8, 10)
            self.layout().addWidget(self.more)
        self.more.setVisible(on)


class Block(QWidget):
    """What one of the three kinds of knowledge says, under its name."""

    chosen = Signal(str)
    OPEN = {Layer.COUNTED: "Exact figures", Layer.CHECKED: "Conditions",
            Layer.SKILLS: "Words of the skills"}

    def __init__(self, layer: Layer, answers: list[Answer], line, first: int) -> None:
        """`line(hero, says)` makes one row; `answers` come in the order to show."""
        super().__init__()
        self.layer, self._answers, self._line, self._first = layer, answers, line, first
        self.rows: list[AnswerRow] = []
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        self.caption = wrapped(layer.value, "caption")
        column.addWidget(self.caption)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        column.addLayout(self._rows)
        self.open_button = Button(self.OPEN[layer], checkable=True, objectName="link")
        self.open_button.toggled.connect(self._open)
        self.more_button = Button(objectName="link")
        self.more_button.clicked.connect(lambda: self.show_more(STEP))
        self.buttons = row_of(self.open_button, self.more_button, gap=18)
        self.buttons.setContentsMargins(6, 0, 0, 0)
        column.addWidget(self.buttons)
        column.addStretch()
        self.show_more(first)

    def say(self, about: str, mine: int) -> None:
        self.caption.setText(self.layer.value + (f" · {mine} of yours" if mine else ""))
        self.open_button.setAccessibleName(f"{self.OPEN[self.layer]}: {about}")
        self.more_button.setAccessibleName(f"More: {about} {self.layer.value}")

    def show_more(self, number: int) -> None:
        there = len(self.rows)
        for answer in self._answers[there:there + number]:
            row = AnswerRow(answer, [
                self._line(hero, answer.says if hero == answer.heroes[-1] else "")
                for hero in answer.heroes])
            row.chosen.connect(self.chosen)
            row.open(self.open_button.isChecked())
            self._rows.addWidget(row)
            self.rows.append(row)
        left = len(self._answers) - len(self.rows)
        self.more_button.setText(f"{left} more")
        self.more_button.setVisible(left > 0)

    def _open(self, on: bool) -> None:
        for row in self.rows:
            row.open(on)


class Section(QWidget):
    """One question about the hero, answered by up to three blocks side by side."""

    LEAST = 300

    def __init__(self, title: str) -> None:
        super().__init__()
        self.title = wrapped(title, "sectionTitle")
        self.blocks: list[Block] = []
        self.nothing = wrapped("", "muted")
        self.nothing.hide()
        line = QFrame(objectName="line")
        line.setFixedHeight(1)
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        for part in (line, self.title, self.nothing):
            column.addWidget(part)
        self._row = QHBoxLayout()
        self._row.setSpacing(24)
        self._columns = [QVBoxLayout() for _ in range(3)]
        for lay in self._columns:
            lay.setSpacing(16)
            self._row.addLayout(lay)
        self._floors = [QWidget(self) for _ in range(3)]  # keep a column without a block open
        column.addLayout(self._row)
        self._shape = 0, 0

    def show_blocks(self, blocks: list[Block], nothing: str) -> None:
        for block in self.blocks:
            block.hide()
            block.deleteLater()
        self.blocks, self._shape = blocks, (0, 0)
        self.nothing.setText(nothing)
        self.nothing.setVisible(not blocks)

    @classmethod
    def columns(cls, width: int, font) -> int:
        least = max(cls.LEAST, QFontMetricsF(font).averageCharWidth() * 38)
        return max(1, min(3, int((width + 24) // (least + 24))))

    def fit(self, width: int) -> None:
        columns = self.columns(width, self.font())
        if (columns, width) == self._shape:
            return
        self._shape = columns, width
        filled = [0] * columns
        for n, lay in enumerate(self._columns):
            while lay.count():
                lay.takeAt(0)
            # Those without a block keep their share: nothing jumps from hero to hero.
            self._row.setStretch(n, int(n < columns))
        for block in self.blocks:  # each where there is most room
            n = filled.index(min(filled))
            self._columns[n].addWidget(block)
            filled[n] += 2 + sum(len(row.lines) for row in block.rows)
            block.show()
        for n, floor in enumerate(self._floors):
            floor.setVisible(n < columns)
            if n < columns:
                self._columns[n].addWidget(floor, 1)


class Fact(QWidget):
    """A number in large type and what it is in small."""

    def __init__(self, value: str, what: str) -> None:
        super().__init__()
        self.value, self.what = QLabel(value, objectName="sectionTitle"), QLabel(
            what, objectName="muted")
        self.setAccessibleName(f"{value} {what}")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.value)
        column.addWidget(self.what)


class Stage(QWidget):
    """The hero of the page: large at the right, dissolving towards the words at the left, or
    behind and above them where the page gives it a column of its own."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__()
        self._pictures, self._art = pictures, art
        self._hero: Hero | None = None
        self._cut: tuple | None = None
        self.tall = False
        self.air = QWidget()  # where the figure stands while the page gives it a column
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(6)
        art.ready.connect(self._came)

    def show_hero(self, hero: Hero | None) -> None:
        self._hero = hero
        self.update()

    def _came(self, hero_id: str) -> None:
        if self._hero is not None and hero_id == self._hero.id:
            self._cut = None
            self.update()

    def figure_box(self) -> QRectF:
        """Where the figure stands. The words keep the left part, or the lower one."""
        if self.tall:  # above the words
            return QRectF(0, 0, self.width(), max(0, self.air.height()))
        wide = min(self.width() * 0.4, self.height() * 1.4)
        return QRectF(self.width() - wide, 0, wide, self.height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def fit(self) -> None:
        """No word and no button stands on the figure."""
        beside = 0 if self.tall or self._hero is None else round(self.figure_box().width() * 0.72)
        self.column.setContentsMargins(0, 0, beside, 0)

    def paintEvent(self, _event) -> None:
        box = self.figure_box()
        if self._hero is None or box.width() < 80 or box.height() < 80:
            return
        size, ratio = QSize(round(box.width()), round(box.height())), self.devicePixelRatioF()
        key = self._hero.id, size, ratio
        if self._cut is None or self._cut[0] != key:
            artwork = self._art.get(self._hero)
            self._cut = key, None if artwork is None else self._drawn(artwork, size, ratio)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self._cut[1] is not None:
            painter.drawPixmap(box.topLeft(), self._cut[1])
        else:  # until the figure is loaded, or for good where there is none
            side = round(min(112, box.width(), box.height()))
            paint_face(painter, QRect(round(box.right()) - side, round(box.top()), side, side),
                       self._pictures, self._hero)

    def _drawn(self, artwork, size: QSize, ratio: float) -> QPixmap:
        """The figure, dissolving to where the words are and into the ground."""
        figure = fade(cutout(artwork, size, 0.5, ratio), False)
        if self.tall:
            figure = fade(figure, True)
        painter = QPainter(figure)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        ground = QLinearGradient(0, 0, 0, size.height())
        for place, alpha in ((0, 255), (0.7, 255), (1, 0)):
            ground.setColorAt(place, QColor(0, 0, 0, alpha))
        painter.fillRect(QRectF(0, 0, size.width(), size.height()), ground)
        painter.end()
        return figure
