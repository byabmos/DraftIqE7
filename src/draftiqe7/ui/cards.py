"""Reusable hero cards. Each is one light widget that draws itself.

Shadows and glows are drawn as gradients and borders: Qt's own effects redraw a whole
card on the processor each time, which older PCs would feel.
"""

from collections import OrderedDict
from collections.abc import Callable
from math import ceil

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QLinearGradient,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QLabel,
    QLayout,
    QListView,
    QSizePolicy,
    QStyle,
    QStyledItemDelegate,
    QWidget,
)

from draftiqe7.draft.state import Side
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader, cutout, element_colour, fade, greyed
from draftiqe7.ui.controls import colour, rounded
from draftiqe7.ui.motion import NORMAL, QUICK, SLOW, Blend, Layers, mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import COLOURS, LEAST_POINTS, RADIUS, pick, title_font

SIDE_COLOUR = {Side.MINE: "accent", Side.THEIRS: "secondary"}


def sized(font: QFont, change: float, bold: bool = False) -> QFont:
    result = QFont(font)
    result.setPointSizeF(max(LEAST_POINTS, font.pointSizeF() + change))
    result.setBold(bold)
    return result


def lines_of(text: str, metrics: QFontMetricsF, width: float, most: int) -> list[str]:
    """Whole words on up to `most` lines; what does not fit ends in an ellipsis."""
    lines, words = [], text.split()
    while words:
        if len(lines) == most - 1:
            return [*lines, metrics.elidedText(" ".join(words), Qt.TextElideMode.ElideRight, width)]
        line = words.pop(0)
        while words and metrics.horizontalAdvance(f"{line} {words[0]}") <= width:
            line += f" {words.pop(0)}"
        lines.append(metrics.elidedText(line, Qt.TextElideMode.ElideRight, width))
    return lines


def write(painter: QPainter, box: QRectF, text: str, font: QFont, ink: QColor, most: int = 1,
          align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft) -> float:
    """Write from the top of the box and return where the text ends."""
    metrics = QFontMetricsF(font)
    painter.setFont(font)
    painter.setPen(ink)
    y = box.top()
    for line in lines_of(text, metrics, box.width(), most):
        painter.drawText(QRectF(box.left(), y, box.width(), metrics.height()),
                         align | Qt.AlignmentFlag.AlignVCenter, line)
        y += metrics.height()
    return y


def name_room(font: QFont) -> float:
    """The width a long hero's name needs beside a picture, two lines at most. It grows
    with the text, so that cards give way to large text as they do to narrow windows."""
    return QFontMetricsF(sized(font, 0.5, True)).horizontalAdvance("Archdemon's")


class HeroCard(QAbstractButton):
    """One place in a team: empty, waiting for a hero, or filled with one.

    Checked means that the next hero goes here.
    """

    def __init__(self, side: Side, pictures: HeroPictures, art: ArtLoader,
                 number: int | None = None) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._side, self._pictures, self._art = side, pictures, art
        self._number = number  # None for the small card of a ban
        self._hero: Hero | None = None
        self.name = self.what = self.remark = self.why = ""
        self._tip = self._said = ""  # without the reason
        self.banned = self.protected = False
        self._drawn: tuple | None = None  # what the pictures below were made for
        self._picture: QPixmap | None = None
        self._grey: QPixmap | None = None
        self._leaving: QPixmap | None = None  # the artwork of the hero taken away
        self._hover, self._chosen = Blend(self), Blend(self, ms=NORMAL)
        self._enter = Blend(self, ms=NORMAL + 40, value=1)  # a hero comes or goes
        self._sharp = Blend(self, ms=NORMAL, value=1)  # the face gives way to the artwork
        self._ban = Blend(self, ms=SLOW)  # the colour drains and the line is drawn
        self.toggled.connect(self._chosen.to)
        art.ready.connect(self._art_ready)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding if number else QSizePolicy.Policy.Fixed)
        if number:
            self.setMaximumHeight(140)
        self.fit_density()

    def fit_density(self) -> None:
        if self._number:
            self.setMinimumHeight(pick(50, 44))
        else:
            self.setFixedHeight(pick(40, 34))

    def sizeHint(self) -> QSize:
        return QSize(120, pick(66, 54) if self._number else pick(40, 34))

    def minimumSizeHint(self) -> QSize:
        return QSize(80, pick(50, 44) if self._number else pick(40, 34))

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def show_step(self, what: str, hero: Hero | None, name: str, *, banned: bool = False,
                  protected: bool = False) -> None:
        changed = name != self.name
        if changed:
            self._leaving = self._picture if self._hero and not name else None
            self.why = ""  # until the advice for this hero is there
        self.what, self.name, self._hero = what, name, hero
        self.banned, self.protected = banned, protected
        self.remark = ", ".join(filter(None, (
            "Ban Protection" if protected else "", "Banned" if banned else "")))
        tip = (f"{what}: {name}. Click to change it." if name
               else f"{what}: click to enter it now.")
        if protected:
            tip += (" It has Ban Protection, yet a ban was entered for it." if banned
                    else " It has Ban Protection, so it cannot be banned.")
        self._tip = tip
        self._said = ", ".join(filter(None, (what, name or "empty", self.remark)))
        self._say()
        self._ban.to(banned)
        if changed:
            waiting = self._number and hero is not None and self._art.get(hero) is None
            self._sharp.stop()
            self._sharp.value = self._sharp.target = 0.0 if waiting else 1.0
            self._enter.restart()
        self.update()

    def show_reason(self, why: str) -> None:
        """Why this hero was taken or banned, in a few words. Where the card has no room for
        it, the tooltip and the screen reader have it."""
        if why != self.why:
            self.why = why
            self._say()
            self.update()

    def _say(self) -> None:
        why = self.why.rstrip(".")
        self.setToolTip(f"{why}. {self._tip}" if why else self._tip)
        self.setAccessibleName(f"{self._said}. {why}" if why else self._said)

    def _art_ready(self, hero_id: str) -> None:
        if self._hero is not None and self._hero.id == hero_id and self._number:
            self._sharp.to(1)
            self.update()

    def _cut(self, frame: QSize) -> QPixmap | None:
        """The artwork for this card, made again only when something changed."""
        artwork = self._art.get(self._hero)
        if artwork is None:
            return None
        key = (self._hero.id, frame, self.devicePixelRatioF())
        if key != self._drawn:
            self._picture = fade(cutout(artwork, frame, 0.36, self.devicePixelRatioF()),
                                 towards_right=self._side is Side.MINE)
            self._grey, self._drawn = None, key
        if self._ban.value and self._grey is None:
            self._grey = greyed(self._picture)
        return self._picture

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        hover, chosen = self._hover.value, self._chosen.value
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS - 2)
        ground = QLinearGradient(box.topLeft(), box.bottomLeft())
        top = mix(colour("raised"), colour("hover"), hover)
        ground.setColorAt(0, mix(top, QColor("#3a3019"), chosen))
        ground.setColorAt(1, mix(colour("surface" if self._hero else "window"),
                                 QColor("#1a1712"), chosen))
        painter.fillPath(shape, ground)
        painter.save()
        painter.setClipPath(shape)
        if self._number:
            self._paint_pick(painter, box)
        else:
            self._paint_ban(painter, box)
        painter.restore()

        own = colour(SIDE_COLOUR[self._side])
        edge = mix(colour("border"), colour("secondary"), max(hover, float(self.hasFocus())))
        if self.name:  # a new hero lights the edge in its side's colour for a moment
            edge = mix(own, edge, self._enter.value)
        edge = mix(edge, colour("accent"), chosen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for step in range(1, 5):  # light falling inwards from the edge of the chosen place
            glow = colour("accent", round(chosen * 46 / step))
            if chosen:
                painter.setPen(QPen(glow, 2))
                painter.drawPath(rounded(box.adjusted(step * 1.6, step * 1.6, -step * 1.6,
                                                      -step * 1.6), RADIUS - 2 - step))
        painter.setPen(QPen(edge, 1 + max(chosen, 0.5 * hover)))
        painter.drawPath(shape)
        if self.hasFocus() and self.isChecked():  # both states stay visible
            painter.setPen(QPen(colour("secondary"), 1.2))
            painter.drawPath(rounded(box.adjusted(3, 3, -3, -3), RADIUS - 4))

    def _paint_ban(self, painter: QPainter, box: QRectF) -> None:
        side = pick(30, 26)
        edge, gap = 5, 7
        longest = max(self.name.split(), key=len, default="")
        word = QFontMetricsF(sized(self.font(), -0.5, True)).horizontalAdvance(longest)
        if word > box.width() - side - 17:  # a long word would be cut: a smaller face
            side, edge, gap = pick(24, 22), 3, 4
        face = QRectF(box.left() + edge, box.center().y() - side / 2, side, side)
        words = QRectF(face.right() + gap, box.top(), box.right() - face.right() - gap - edge,
                       box.height())
        if self.name:
            painter.setOpacity(self._enter.value)
            grown = 5 * (1 - self._enter.value)
            if self._hero:
                self._pictures.icon(self._hero).paint(
                    painter, face.adjusted(grown, grown, -grown, -grown).toRect())
            painter.setOpacity(1)
        else:
            icons.draw(painter, "ban", face.adjusted(5, 5, -5, -5), colour("border_strong"))
        font = sized(self.font(), -0.5, bool(self.name))
        if QFontMetricsF(font).horizontalAdvance(longest) > words.width():
            font = sized(self.font(), -1.5, True)  # a little smaller, not cut
        metrics = QFontMetricsF(font)
        text = self.name or "Not entered"
        count = len(lines_of(text, metrics, words.width(), 2))
        words.setTop(box.center().y() - count * metrics.height() / 2)
        write(painter, words, text, font, colour("text" if self.name else "muted"), 2)

    def _paint_pick(self, painter: QPainter, box: QRectF) -> None:
        mine = self._side is Side.MINE
        frame = QSize(round(min(box.width() * 0.52, box.height() * 1.7)), round(box.height()))
        if box.width() - frame.width() - 6 < name_room(self.font()):
            self._paint_narrow(painter, box)
            return
        left = box.left() if mine else box.right() - frame.width()
        enter, ban = self._enter.value, self._ban.value
        corner = QPointF(left + (1 - enter) * (-14 if mine else 14), box.top())
        if self._hero:
            glow = QRadialGradient(QPointF(left + frame.width() / 2, box.center().y()),
                                   frame.width() * 0.6)
            tint = element_colour(self._hero.element)
            tint.setAlphaF((0.27 + 0.08 * self._hover.value) * (1 - ban) * enter)
            glow.setColorAt(0, tint)
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            painter.fillRect(QRectF(left, box.top(), frame.width(), box.height()), glow)
            art = self._cut(frame)
            sharp = self._sharp.value if art is not None else 0.0
            if sharp < 1:  # until the artwork is loaded, or if there is none
                size = min(box.height() - 12, 56)
                middle = left + frame.width() / 2
                painter.setOpacity(enter * (1 - sharp) * (1 - 0.6 * ban))
                self._pictures.icon(self._hero).paint(
                    painter, QRectF(middle - size / 2, box.center().y() - size / 2, size, size)
                    .toRect())
            if art is not None:
                painter.setOpacity(enter * sharp * (1 - ban))
                painter.drawPixmap(corner, art)
                if ban and self._grey is not None:
                    painter.setOpacity(enter * sharp * ban * 0.5)
                    painter.drawPixmap(corner, self._grey)
            painter.setOpacity(1)
        else:
            if self._leaving is not None and enter < 1:
                painter.setOpacity(1 - enter)
                painter.drawPixmap(QPointF(left, box.top()), self._leaving)
                painter.setOpacity(1)
            write(painter, QRectF(left, box.center().y() - QFontMetricsF(title_font(24)).height() / 2,
                                  frame.width(), 40),
                  str(self._number), title_font(24),
                  mix(colour("border_strong"), colour("accent"), 0.75 * self._chosen.value),
                  align=Qt.AlignmentFlag.AlignHCenter)
        if ban and self._hero:  # a line drawn through the artwork
            start = QPointF(left + frame.width() * 0.2, box.bottom() - box.height() * 0.2)
            way = QPointF(frame.width() * 0.6, -box.height() * 0.6)
            pen = QPen(colour("danger", 210), 2.4)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(start, start + way * ban)

        words = QRectF(left + frame.width() - 6 if mine else box.left() + 10, box.top(),
                       box.width() - frame.width() - 6, box.height())
        self._paint_words(painter, words)

    def _paint_narrow(self, painter: QPainter, box: QRectF) -> None:
        """No room for artwork beside the name: the small face, and words in the rest."""
        side = max(22.0, min(34.0, box.height() - 14))
        mine = self._side is Side.MINE
        face = QRectF(box.left() + 4 if mine else box.right() - 4 - side,
                      box.center().y() - side / 2, side, side)
        if self._hero:
            painter.setOpacity(self._enter.value * (1 - 0.6 * self._ban.value))
            self._pictures.icon(self._hero).paint(painter, face.toRect())
            painter.setOpacity(1)
        else:
            write(painter, QRectF(face.left(), face.center().y() - QFontMetricsF(
                title_font(16)).height() / 2, side, side), str(self._number), title_font(16),
                mix(colour("border_strong"), colour("accent"), 0.75 * self._chosen.value),
                align=Qt.AlignmentFlag.AlignHCenter)
        if self._ban.value and self._hero:
            pen = QPen(colour("danger", 210), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawLine(face.bottomLeft(), face.bottomLeft() + QPointF(side, -side)
                             * self._ban.value)
        left = face.right() + 6 if mine else box.left() + 8
        right = box.right() - 4 if mine else face.left() - 6
        self._paint_words(painter, QRectF(left, box.top(), right - left, box.height()))

    def _paint_words(self, painter: QPainter, words: QRectF) -> None:
        name_font, small = sized(self.font(), 0.5, True), sized(self.font(), -1)
        longest = max(self.name.split(), key=len, default="")
        if QFontMetricsF(name_font).horizontalAdvance(longest) > words.width():
            name_font = sized(self.font(), -0.5, True)  # a little smaller, not cut
        name_height, line = QFontMetricsF(name_font).height(), QFontMetricsF(small).height()
        text = self.name or f"Pick {self._number}"
        rows = len(lines_of(text, QFontMetricsF(name_font), words.width(), 2))
        facts = " · ".join(filter(None, (
            self._hero.element, self._hero.hero_class))) if self._hero else ""
        room = words.height() - rows * name_height - 6
        # Low cards show what matters most: the name, then the marks, then the facts.
        marks = [mark for on, mark in (
            (self.protected, ("shield", "Ban Protection", "accent")),
            (self.banned, ("ban", "Banned", "danger"))) if on]
        widths = [line + 9 + QFontMetricsF(small).horizontalAdvance(word) for _, word, _ in marks]
        side_by_side = sum(widths) - 8 <= words.width()
        rows_of_marks = max(0, min(len(marks), int(room // line), 1 if side_by_side else 2))
        if 11 + QFontMetricsF(small).horizontalAdvance(facts) > words.width():
            facts = ""  # half a word says nothing; the name and the marks count more
        # The reason tells more than the facts, but is written in full or not at all.
        why = lines_of(self.why, QFontMetricsF(small), words.width(), 9) if self.why else []
        if any("…" in part for part in why) or len(why) * line > room - line * rows_of_marks:
            why = []
        facts = facts if room >= line * (rows_of_marks + 1 + len(why)) else ""
        height = rows * name_height + line * (bool(facts) + rows_of_marks + len(why))
        words.setTop(words.center().y() - height / 2)
        ink = colour("muted" if self.banned or not self.name else "text")
        words.setTop(write(painter, words, text, name_font, ink, 2))
        if facts:
            dot = QPointF(words.left() + 3.5, words.top() + line / 2)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(element_colour(self._hero.element))
            painter.drawEllipse(dot, 3.2, 3.2)
            words.setTop(write(painter, words.adjusted(11, 0, 0, 0), facts, small, colour("muted")))
        if why:
            words.setTop(write(painter, words, self.why, small, colour("text"), len(why)))
        if rows_of_marks < 1:
            if self.protected and not self.name:  # an empty narrow place: beside its word
                after = words.left() + QFontMetricsF(name_font).horizontalAdvance(text) + 8
                if after + line <= words.right():
                    icons.draw(painter, "shield", QRectF(
                        after, self.height() / 2 - line / 2, line, line), colour("accent"), 2.2)
            if self.protected and self.name:  # no line left: the shield alone, on the artwork
                x = 7 if self._side is Side.MINE else self.width() - 7 - line
                icons.draw(painter, "shield", QRectF(x, self.height() - 7 - line, line, line),
                           colour("accent"), 2.2)
            return
        for place, ((emblem, word, tone), width) in enumerate(zip(marks, widths, strict=True)):
            last, ink = place == len(marks) - 1, colour(tone)
            icons.draw(painter, emblem,
                       QRectF(words.left() - 1, words.top() + 1, line - 2, line - 2), ink, 2.2)
            said = last or side_by_side or rows_of_marks > 1
            if said and line + 1 + QFontMetricsF(small).horizontalAdvance(word) <= words.width():
                write(painter, words.adjusted(line + 1, 0, 0, 0), word, small, ink)
            else:
                width = line + 3  # only its icon fits beside the last mark
            if rows_of_marks > 1:
                words.setTop(words.top() + line)
            else:
                words.setLeft(words.left() + width)


class StageLine(QWidget):
    """The stages of a draft by name, around the marks of the picks. The one that is due is
    gold, bold and underlined; where the names do not all fit, only that one is shown."""

    NAMES = ("Pre-bans", "Picks", "Bans", "Result")

    def __init__(self, track: QWidget) -> None:
        super().__init__()
        self.setFixedHeight(track.height())
        self._track, self.now = track, -1
        self.words = [QLabel(name, objectName="stage") for name in self.NAMES]
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(10)
        line.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        line.addStretch()
        for word in self.words[:2]:
            line.addWidget(word)
        line.addWidget(track, 4)
        for word in self.words[2:]:
            line.addWidget(word)
        line.addStretch()
        track.setMaximumWidth(340)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._track.minimumWidth(), self.height())

    def show_stage(self, now: int) -> None:
        self.now = now
        for place, word in enumerate(self.words):
            due = place == now
            font = sized(self.font(), -1, due)
            font.setUnderline(due)
            word.setFont(font)
            word.setStyleSheet(f"color: {COLOURS['accent' if due else 'muted']};")
        self.setAccessibleName(f"Stage of the draft: {self.NAMES[now]}")
        self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        needed = sum(word.sizeHint().width() + 10 for word in self.words)
        every = needed + self._track.minimumWidth() <= self.width()
        for place, word in enumerate(self.words):
            word.setVisible(every or place == self.now)


class TurnTrack(QWidget):
    """The order of picks as small marks: gold for the player, purple for the opponent.

    The larger mark glides to the pick that is due, and the marks behind it fill up.
    """

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(14)
        self.setMinimumWidth(120)
        self._sides: list[Side] = []
        self._done: list[bool] = []
        self._place = Blend(self, ms=SLOW - 100, value=-1)  # -1 before the picks begin

    def show_order(self, sides: list[Side], done: list[bool], now: int | None) -> None:
        self._sides, self._done = sides, done
        self._place.to(now if now is not None else len(sides) if all(done) and sides else -1)
        self.setToolTip(f"{sum(done)} of {len(sides)} picks entered. "
                        "Gold: your picks. Purple: the opponent's.")
        self.update()

    def paintEvent(self, _event) -> None:
        count = len(self._sides)
        if not count:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = min(26.0, (self.width() - 4 * count) / count)
        first, middle = (self.width() - count * (width + 4) + 4) / 2, self.height() / 2
        place = self._place.value
        inks = [colour(SIDE_COLOUR[side]) for side in self._sides]
        painter.setPen(Qt.PenStyle.NoPen)
        for number, ink in enumerate(inks):
            ink = QColor(ink)
            filled = min(1.0, max(0.0, place - number)) if self._done[number] else 0.0
            ink.setAlpha(round(60 + 195 * filled))
            painter.setBrush(ink)
            painter.drawRoundedRect(QRectF(first + number * (width + 4), middle - 2, width, 4), 2, 2)
        shown = min(1.0, max(0.0, place + 1), max(0.0, count - place))
        if not shown:
            return
        near = min(count - 1, max(0, int(place)))
        ink = mix(inks[near], inks[min(count - 1, near + 1)], min(1.0, max(0.0, place - near)))
        x = first + min(count - 1.0, max(0.0, place)) * (width + 4)
        painter.setOpacity(shown)
        soft = QColor(ink)
        for spread, alpha in ((4, 34), (2, 60)):
            soft.setAlpha(alpha)
            painter.setBrush(soft)
            painter.drawRoundedRect(QRectF(x - spread, middle - 3.5 - spread / 2,
                                           width + 2 * spread, 7 + spread), 5, 5)
        painter.setPen(QPen(colour("text"), 1.2))
        painter.setBrush(ink)
        painter.drawRoundedRect(QRectF(x, middle - 3.5, width, 7), 3.5, 3.5)


class _Follow:
    """How strongly each tile is lit while the mouse or the choice moves on."""

    def __init__(self, view: QListView, ms: int) -> None:
        self._view = view
        self.row = self._old = -1
        self._blend = Blend(view, self._redraw, ms=ms, value=1)

    def move(self, row: int) -> None:
        if row != self.row:
            self._old, self.row = self.row, row
            self._blend.restart()

    def forget(self) -> None:
        self._blend.stop()
        self.row = self._old = -1

    def light(self, row: int) -> float:
        if row == self.row:
            return self._blend.value
        return 1 - self._blend.value if row == self._old else 0.0

    def _redraw(self) -> None:
        model = self._view.model()
        for row in (self.row, self._old):  # only these two tiles, never the whole list
            if row >= 0:
                self._view.viewport().update(self._view.visualRect(model.index(row, 0)))


class HeroGrid(QListView):
    """Heroes to choose from. Few of them, as at the final ban, get large artwork."""

    LARGE_UP_TO = 5

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__(objectName="heroGrid")
        self.large = False
        self.enlarged = 1.0  # larger faces and names, as in Live mode
        self.hover, self.marked = _Follow(self, QUICK), _Follow(self, QUICK + 40)
        self.setItemDelegate(HeroTile(pictures, art, self))
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.setMouseTracking(True)
        self.entered.connect(lambda index: self.hover.move(index.row()))
        self.viewportEntered.connect(lambda: self.hover.move(-1))
        self._anchor = 0  # the first hero of the top row, as the player scrolled there
        self._placing = False
        self.verticalScrollBar().valueChanged.connect(self._scrolled)
        self._fit_height()
        art.ready.connect(self._art_ready)

    def _fit_height(self) -> None:
        self.setMinimumHeight(self.itemDelegate().cell(self.font()).height() + 8)

    def fit_density(self) -> None:
        self._fit_height()
        self.fit()

    def setModel(self, model) -> None:
        super().setModel(model)
        model.modelReset.connect(self._start_again)
        self.selectionModel().currentChanged.connect(
            lambda index, _: self.marked.move(index.row()))

    def _start_again(self) -> None:
        self._anchor = 0
        self.hover.forget()
        self.marked.forget()

    def _art_ready(self) -> None:
        if self.large and self.isVisible():
            self.viewport().update()

    def set_large(self, large: bool) -> None:
        if large != self.large:
            self.large = large
            self.fit()

    def set_enlarged(self, enlarged: float) -> None:
        if enlarged != self.enlarged:
            self.enlarged = enlarged
            self._fit_height()
            self.fit()
            self.viewport().update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.hover.move(-1)

    def mouseDoubleClickEvent(self, event) -> None:
        """The first click has chosen. The second must not choose whoever is there now."""
        event.accept()

    def resizeEvent(self, event) -> None:
        self.fit()
        self._placing = True  # Qt moves the scroll bar as it lays out; that is no choice
        super().resizeEvent(event)
        self._placing = False

    def _columns(self, size: QSize) -> int:
        return max(1, (self.viewport().width()) // max(1, size.width()))

    def _scrolled(self) -> None:
        if not self._placing and self.gridSize().height() > 0:
            row = round(self.verticalScrollBar().value() / self.gridSize().height())
            self._anchor = row * self._columns(self.gridSize())

    def _keep_place(self, size: QSize) -> None:
        """New tile sizes. The heroes at the top stay at the top, and the chosen one stays
        in view."""
        model = self.model()
        chosen = self.currentIndex()
        seen = chosen.isValid() and self.viewport().rect().intersects(self.visualRect(chosen))
        anchor, self._placing = self._anchor, True
        self.setGridSize(size)
        if model is not None and (anchor or seen):
            self.doItemsLayout()
            if 0 < anchor < model.rowCount():
                self.scrollTo(model.index(anchor, 0), QListView.ScrollHint.PositionAtTop)
            if seen:
                self.scrollTo(chosen)
        self._placing = False

    def fit(self) -> None:
        """Tiles share the full width, so that no gap is left at the side."""
        # Qt keeps room for the scroll bar when it decides how many tiles fit in a row.
        width = self.width() - self.verticalScrollBar().sizeHint().width() - 6
        if self.large:
            each = max(60, width // self.LARGE_UP_TO)
            size = QSize(each, max(120, min(self.height() - 6, round(each * 3.2))))
        else:
            cell = self.itemDelegate().cell(self.font())
            size = QSize(width // max(1, width // cell.width()), cell.height())
        if size != self.gridSize():
            self._keep_place(size)


class Kept:
    """Finished pictures, so that what has not changed is not drawn again.

    Holds at most `most` bytes of pixels; the least lately used give way.
    """

    def __init__(self, most: int) -> None:
        self.most, self.held = most, 0
        self.drawn = 0  # how many pictures were made, for tests
        self._pictures: OrderedDict[tuple, QPixmap] = OrderedDict()

    def get(self, key: tuple, width: float, height: float, ratio: float,
            draw: Callable[[QPainter], None], *, opaque: bool = False) -> QPixmap:
        picture = self._pictures.get(key)
        if picture is not None:
            self._pictures.move_to_end(key)
            return picture
        picture = QPixmap(ceil(width * ratio), ceil(height * ratio))
        picture.setDevicePixelRatio(ratio)
        # Words are smoothed as on the screen only onto a picture without transparency.
        picture.fill(Qt.GlobalColor.black if opaque else Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        draw(painter)
        painter.end()
        self.drawn += 1
        self._pictures[key] = picture
        self.held += picture.width() * picture.height() * 4
        while self.held > self.most and len(self._pictures) > 1:
            _, old = self._pictures.popitem(last=False)
            self.held -= old.width() * old.height() * 4
        return picture


class _Type:
    """The two fonts of a tile, made once for each font of the grid."""

    def __init__(self, base: QFont) -> None:
        self.name, self.small = sized(base, -0.5, True), sized(base, -1)
        self.names, self.smalls = QFontMetricsF(self.name), QFontMetricsF(self.small)
        self.line, self.under = self.names.height(), self.smalls.height()
        self._wide: dict[tuple[bool, str], float] = {}

    def width(self, text: str, small: bool = False) -> float:
        key = small, text
        if key not in self._wide:
            metrics = self.smalls if small else self.names
            self._wide[key] = metrics.horizontalAdvance(text)
        return self._wide[key]


class HeroTile(QStyledItemDelegate):
    """A hero in the grid. The model gives the hero and a remark through HERO and REMARK.

    A tile at rest is put together from two kept pictures, its ground and what is on it.
    Only the tiles under the mouse or chosen are drawn anew.
    """

    HERO, REMARK = Qt.ItemDataRole.UserRole, Qt.ItemDataRole.UserRole + 1
    NOTE = Qt.ItemDataRole.UserRole + 2  # said below the name, without dimming the hero
    MOST_KEPT = 14_000_000  # bytes of pictures for one grid; there are two grids
    ABOVE = 2  # the part of a tile's top edge that the kept picture leaves alone

    def __init__(self, pictures: HeroPictures, art: ArtLoader, grid: HeroGrid) -> None:
        super().__init__(grid)
        self._pictures, self._art, self._grid = pictures, art, grid
        self._cache: dict = {}
        self.kept = Kept(self.MOST_KEPT)
        self._types: dict[str, _Type] = {}

    @property
    def face(self) -> int:
        """The pictures are 112 pixels, so this stays sharp up to 150% scaling."""
        return round(pick(72, 60) * self._grid.enlarged)

    def _base(self, font: QFont) -> QFont:
        """The letters grow with the faces, though less."""
        more = (self._grid.enlarged - 1) * 6
        return sized(font, more, font.bold()) if more else font

    def cell(self, font: QFont) -> QSize:
        font = self._base(font)
        small = QFontMetricsF(sized(font, -1)).height()
        # wider with large text, so that a long name of one word is not cut off
        longest = QFontMetricsF(sized(font, -0.5, True)).horizontalAdvance("ae-NINGNING")
        return QSize(max(round(pick(112, 96) * self._grid.enlarged), round(longest) + 20), round(
            self.face + 2 * QFontMetricsF(sized(font, -0.5)).height() + small + pick(24, 18)))

    def _type(self, base: QFont) -> _Type:
        base = self._base(base)
        key = base.key()
        if key not in self._types:
            self._types[key] = _Type(base)
        return self._types[key]

    def _words(self, width: float, hero: Hero, remark: str, note: str,
               type_: _Type) -> tuple[tuple[str, ...], str]:
        """The lines of the name and the line below it, as they fit in this width."""
        if type_.width(hero.name) <= width:
            lines = (hero.name,)
        else:
            lines = tuple(lines_of(hero.name, type_.names, width, 2))
        below = remark or note
        if below and type_.width(below, small=True) > width:
            below = lines_of(below, type_.smalls, width, 1)[0]
        return lines, below

    def paint(self, painter: QPainter, option, index) -> None:
        hero, remark = index.data(self.HERO), index.data(self.REMARK)
        chosen, over = self._grid.marked.light(index.row()), self._grid.hover.light(index.row())
        if not (chosen or over or self._grid.large):
            self._paint_rest(painter, option, index, hero, remark)
            return
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(option.rect).adjusted(4, 4, -4, -4)
        dim = 1 - 0.55 * (1 - max(chosen, 0.5 * over)) if remark else 1.0
        shape = self._paint_ground(painter, box, over, chosen)
        if self._grid.large:
            self._paint_large(painter, box, shape, hero, remark, dim, option.font)
        else:
            type_ = self._type(option.font)
            lines, below = self._words(box.width() - 8, hero, remark, index.data(self.NOTE), type_)
            self._paint_small(painter, box.center().x(), box.top(), box.width() - 8, hero, remark,
                              lines, below, dim, 2 * max(over, chosen), type_)
        self._paint_edge(painter, box, shape, over, chosen)
        painter.restore()

    def _paint_rest(self, painter: QPainter, option, index, hero: Hero, remark: str) -> None:
        rect, ratio = option.rect, self._grid.devicePixelRatioF()
        wide, high = rect.width(), rect.height()
        ground = self.kept.get(("ground", wide, high, ratio), wide, high, ratio,
                               lambda paint: self._paint_bare(paint, wide, high))
        painter.drawPixmap(rect.topLeft(), ground)

        type_ = self._type(option.font)
        room = wide - 16
        lines, below = self._words(room, hero, remark, index.data(self.NOTE), type_)
        face = self.face
        across = ceil(max(face, *(type_.width(line) for line in lines),
                          type_.width(below, small=True) if below else 0)) + 6
        across += (wide - across) % 2  # so that it stands exactly in the middle of the tile
        tall = ceil(pick(6, 3) + face + 3 + len(lines) * type_.line
                    + (type_.under if below else 0)) + 1 - self.ABOVE
        key = ("on", self._pictures.icon(hero).cacheKey(), hero.element, lines, below,
               bool(remark), face, ratio, type_.name.key(), across, high)

        def draw(paint: QPainter) -> None:
            # The same stretch of the ground as behind it, then the hero and the words.
            box = QRectF(-8, -self.ABOVE, across + 16, high - 8)
            # past the edges too: at 125% scaling the picture ends within a pixel
            paint.fillRect(QRectF(0, 0, across + 2, tall + 2), self._ground(box, 0, 0))
            self._paint_small(paint, across / 2, box.top(), across, hero, remark, lines,
                              below, 0.45 if remark else 1.0, 0.0, type_)

        on = self.kept.get(key, across, tall, ratio, draw, opaque=True)
        painter.drawPixmap(QPointF(rect.left() + (wide - across) // 2,
                                   rect.top() + 4 + self.ABOVE), on)

    def _paint_bare(self, painter: QPainter, wide: int, high: int) -> None:
        box = QRectF(0, 0, wide, high).adjusted(4, 4, -4, -4)
        self._paint_edge(painter, box, self._paint_ground(painter, box, 0, 0), 0, 0)

    def _paint_ground(self, painter: QPainter, box: QRectF, over: float, chosen: float):
        shape = rounded(box, RADIUS - 2)
        painter.fillPath(shape, self._ground(box, over, chosen))
        return shape

    def _ground(self, box: QRectF, over: float, chosen: float) -> QLinearGradient:
        ground = QLinearGradient(box.topLeft(), box.bottomLeft())
        ground.setColorAt(0, mix(mix(colour("raised"), colour("hover"), over),
                                 QColor("#3f3419"), chosen))
        ground.setColorAt(1, mix(colour("surface"), QColor("#1a1712"), chosen))
        return ground

    def _paint_edge(self, painter: QPainter, box: QRectF, shape, over: float,
                    chosen: float) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if chosen:
            for step in (1, 2, 3):
                painter.setPen(QPen(colour("accent", round(chosen * 60 / step)), 2))
                painter.drawPath(rounded(box.adjusted(step, step, -step, -step), RADIUS - 3))
        painter.setPen(QPen(mix(mix(colour("border"), colour("secondary"), over),
                                colour("accent"), chosen), 1 + chosen))
        painter.drawPath(shape)

    def _paint_small(self, painter: QPainter, middle: float, top: float, room: float, hero: Hero,
                     remark: str, lines: tuple[str, ...], below: str, dim: float, lift: float,
                     type_: _Type) -> None:
        side = self.face
        face = QRectF(middle - side / 2, top + pick(6, 3), side, side)
        painter.save()
        painter.translate(0, -lift)
        painter.setOpacity(dim)
        self._pictures.icon(hero).paint(painter, face.toRect())
        painter.setOpacity(1)
        if hero.element:
            painter.setPen(QPen(colour("surface"), 2))
            painter.setBrush(element_colour(hero.element))
            painter.drawEllipse(QPointF(face.right() - 8, face.bottom() - 8), 6, 6)
        painter.restore()
        y = face.bottom() + 3
        align = Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        painter.setFont(type_.name)
        painter.setPen(colour("muted" if remark else "text"))
        for line in lines:
            painter.drawText(QRectF(middle - room / 2, y, room, type_.line), align, line)
            y += type_.line
        if below:
            painter.setFont(type_.small)
            painter.setPen(colour("muted" if remark else "opponent"))
            painter.drawText(QRectF(middle - room / 2, y, room, type_.under), align, below)

    def _paint_large(self, painter: QPainter, box: QRectF, shape, hero: Hero, remark: str,
                     dim: float, base: QFont) -> None:
        painter.save()
        painter.setClipPath(shape)
        painter.setOpacity(dim)
        if len(self._cache) > 24:
            self._cache.clear()
        paint_figure(painter, box, hero, self._art, self._pictures, 0.55,
                     self._grid.devicePixelRatioF(), self._cache)
        painter.setOpacity(1)
        name, small = sized(base, 0, True), sized(base, -1)
        rows = len(lines_of(hero.name, QFontMetricsF(name), box.width() - 10, 2))
        high = rows * QFontMetricsF(name).height() + QFontMetricsF(small).height()
        words = QRectF(box.left() + 5, box.bottom() - high - 6, box.width() - 10, high)
        shade(painter, box, words.top() - 30)
        words.setTop(write(painter, words, hero.name, name, colour("text"), 2,
                           Qt.AlignmentFlag.AlignHCenter))
        write(painter, words, remark or f"{hero.element or ''}", small,
              colour("danger" if remark else "muted"), 1, Qt.AlignmentFlag.AlignHCenter)
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        return self._grid.gridSize()


def shade(painter: QPainter, box: QRectF, top: float) -> None:
    """Darkens the lower part of a picture, so that words on it stay readable."""
    dark = QLinearGradient(QPointF(0, top), QPointF(0, box.bottom()))
    dark.setColorAt(0, QColor(8, 8, 11, 0))
    dark.setColorAt(0.5, QColor(8, 8, 11, 195))
    dark.setColorAt(1, QColor(8, 8, 11, 240))
    painter.fillRect(QRectF(box.left(), top, box.width(), box.bottom() - top), dark)


def paint_figure(painter: QPainter, box: QRectF, hero: Hero, art: ArtLoader,
                 pictures: HeroPictures, share: float, ratio: float,
                 cache: dict | None = None) -> None:
    """Artwork on a dark stage lit in the hero's element, or the face until it is loaded."""
    stage = QLinearGradient(box.topLeft(), box.bottomLeft())
    tint = element_colour(hero.element)
    stage.setColorAt(0, colour("raised"))
    stage.setColorAt(0.65, QColor((tint.red() + 60) // 4, (tint.green() + 56) // 4,
                                  (tint.blue() + 72) // 4))
    stage.setColorAt(1, colour("window"))
    painter.fillRect(box, stage)
    size = QSize(round(box.width()), round(box.height()))
    key = (hero.id, size, ratio, share)
    picture = cache.get(key) if cache is not None else None
    if picture is None:
        artwork = art.get(hero)
        if artwork is not None:
            picture = cutout(artwork, size, share, ratio)
            if cache is not None:
                cache[key] = picture
    if picture is not None:
        painter.drawPixmap(box.topLeft(), picture)
        return
    side = min(box.width(), box.height(), 112) * 0.7
    pictures.icon(hero).paint(painter, QRect(
        round(box.center().x() - side / 2), round(box.center().y() - side / 2),
        round(side), round(side)))


class Lineup(QWidget):
    """The heroes that fight, once the draft is finished: both teams face to face."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__()
        self._pictures, self._art = pictures, art
        self._teams: dict[Side, list[tuple[Hero | None, str]]] = {}
        self._cache: dict = {}
        self._come = Blend(self, ms=SLOW, value=1)  # the heroes step in one after another
        art.ready.connect(self.update)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_teams(self, mine: list[tuple[Hero | None, str]],
                   theirs: list[tuple[Hero | None, str]]) -> None:
        teams = {Side.MINE: mine, Side.THEIRS: theirs}
        if teams != self._teams:
            self._teams = teams
            self._cache.clear()
            self._come.restart()
        self.setAccessibleName(
            "Your heroes: " + ", ".join(name for _, name in mine)
            + ". The opponent's heroes: " + ", ".join(name for _, name in theirs))
        self.update()

    def resizeEvent(self, event) -> None:
        self._cache.clear()
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        middle, gap = 30, 10
        height = (self.height() - middle) / 2
        across = 4 if (self.width() - gap * 3) / 4 >= name_room(self.font()) else 2
        for row, side in enumerate((Side.MINE, Side.THEIRS)):
            team = self._teams.get(side) or []
            rows = max(1, ceil(len(team) / across))
            high = (height - gap * (rows - 1)) / rows
            width = min((self.width() - gap * (across - 1)) / across, max(
                high * (1.15 if across == 4 else 2.4), name_room(self.font()) + 12))
            for number, (hero, name) in enumerate(team):
                share = min(1.0, max(0.0, self._come.value * 1.6 - 0.15 * number))
                painter.setOpacity(share)
                rise = 14 * (1 - share) * (1 if row else -1)
                below, place = divmod(number, across)
                here = min(across, len(team) - below * across)
                x = (self.width() - here * (width + gap) + gap) / 2 + place * (width + gap)
                top = row * (height + middle) + below * (high + gap)
                self._paint_hero(
                    painter, QRectF(x, top + rise, width, high).adjusted(1, 1, -1, -1),
                    hero, name, side)
        painter.setOpacity(1)
        y = height + middle / 2
        font = title_font(13)
        painter.setPen(QPen(colour("border_strong"), 1))
        painter.drawLine(QPointF(20, y), QPointF(self.width() / 2 - 26, y))
        painter.drawLine(QPointF(self.width() / 2 + 26, y), QPointF(self.width() - 20, y))
        text = QFontMetricsF(font).height()
        write(painter, QRectF(self.width() / 2 - 24, y - text / 2, 48, text), "VS", font,
              colour("accent"), align=Qt.AlignmentFlag.AlignHCenter)

    def _paint_hero(self, painter: QPainter, box: QRectF, hero: Hero | None, name: str,
                    side: Side) -> None:
        shape = rounded(box, RADIUS - 2)
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(box, colour("raised"))
        if hero is not None:
            paint_figure(painter, box, hero, self._art, self._pictures, 0.5,
                         self.devicePixelRatioF(), self._cache)
        font = sized(self.font(), 0, True)
        metrics = QFontMetricsF(font)
        count = len(lines_of(name, metrics, box.width() - 12, 2))
        words = QRectF(box.left() + 6, box.bottom() - count * metrics.height() - 5,
                       box.width() - 12, count * metrics.height())
        shade(painter, box, words.top() - 26)
        write(painter, words, name, font, colour("text"), 2, Qt.AlignmentFlag.AlignHCenter)
        painter.restore()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(colour(SIDE_COLOUR[side], 170), 1.2))
        painter.drawPath(shape)


class Spotlight(QWidget):
    """One hero in full, beside the grid when the window has room for it."""

    WIDTH = 270

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__()
        self._pictures, self._art = pictures, art
        self._hero: Hero | None = None
        self._remark = ""
        self._layers = Layers(self, ms=NORMAL + 60)
        self.setMaximumWidth(self.WIDTH)
        art.ready.connect(self._art_ready)

    def sizeHint(self) -> QSize:
        return QSize(self.WIDTH, 200)

    def minimumSizeHint(self) -> QSize:
        """Nothing: it is an extra, and must not keep the window from becoming narrow."""
        return QSize(0, 0)

    def show_hero(self, hero: Hero | None, remark: str = "") -> None:
        if (hero, remark) != (self._hero, self._remark) or self._layers.empty:
            self._hero, self._remark = hero, remark
            self.setAccessibleName(f"Artwork of {hero.name}" if hero else "No hero chosen")
            self._renew()

    def _art_ready(self, hero_id: str) -> None:
        if self._hero is not None and self._hero.id == hero_id:
            self._renew()

    def _renew(self, moving: bool = True) -> None:
        if self.isVisible():
            self._layers.show(self._picture(), moving)
            self.update()
        else:
            self._layers.clear()  # drawn when it is needed

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._renew(moving=False)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._renew(moving=False)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self._layers.paint(painter)

    def _picture(self) -> QPixmap:
        """The whole panel drawn once, so that dissolving costs next to nothing."""
        ratio = self.devicePixelRatioF()
        picture = QPixmap(self.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS)
        painter.setClipPath(shape)
        painter.fillRect(box, colour("window"))
        if self._hero is None:
            icons.draw(painter, "search", QRectF(box.center().x() - 16, box.center().y() - 52,
                                                 32, 32), colour("border_strong"), 1.4)
            write(painter, QRectF(box.left() + 24, box.center().y() - 6, box.width() - 48, 40),
                  "Type a name to see the hero here", self.font(), colour("muted"), 2,
                  Qt.AlignmentFlag.AlignHCenter)
        else:
            self._paint_hero(painter, box, self._hero, ratio)
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(colour("border_strong"), 1))
        painter.drawPath(shape)
        painter.end()
        return picture

    def _paint_hero(self, painter: QPainter, box: QRectF, hero: Hero, ratio: float) -> None:
        paint_figure(painter, box, hero, self._art, self._pictures, 0.72, ratio)
        name, small = title_font(16), sized(self.font(), 0)
        metrics, line = QFontMetricsF(name), QFontMetricsF(small).height()
        rows = len(lines_of(hero.name, metrics, box.width() - 32, 2))
        height = rows * metrics.height() + line * (2 + bool(self._remark))
        top = box.bottom() - height - 14
        shade(painter, box, top - 60)
        words = QRectF(box.left() + 16, top, box.width() - 32, height)
        words.setTop(write(painter, words, hero.name, name, colour("accent_hover"), 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(element_colour(hero.element))
        painter.drawEllipse(QPointF(words.left() + 4, words.top() + line / 2), 4, 4)
        words.setTop(write(
            painter, words.adjusted(14, 0, 0, 0),
            f"{hero.element or 'Unknown element'} · {hero.hero_class or 'Unknown class'}",
            small, colour("text")))
        words.setLeft(box.left() + 16)
        words.setTop(write(painter, words, "★" * hero.rarity if hero.rarity
                           else "Unknown rarity", small, colour("accent")))
        if self._remark:
            write(painter, words, self._remark, small, colour("muted"))


class TeamFaces(QStyledItemDelegate):
    """A team in a table row as faces. The cell's text still names the heroes."""

    TEAM = Qt.ItemDataRole.UserRole + 10  # a list of (hero, banned)

    enlarge = 1.0  # more on very large screens

    @property
    def face(self) -> int:
        return round(pick(38, 30) * self.enlarge)

    @property
    def step(self) -> int:
        return self.face + 4

    def __init__(self, pictures: HeroPictures, parent=None) -> None:
        super().__init__(parent)
        self._pictures = pictures

    def paint(self, painter: QPainter, option, index) -> None:
        team = index.data(self.TEAM)
        if not team:
            super().paint(painter, option, index)
            return
        painter.save()
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, colour("notice"))
        side = self.face
        x, y = option.rect.left() + 8, option.rect.center().y() - side / 2
        for hero, banned in team:
            face = QRectF(x, y, side, side)
            painter.setOpacity(0.3 if banned else 1)
            if hero is not None:
                self._pictures.icon(hero).paint(painter, face.toRect())
            painter.setOpacity(1)
            if banned or hero is None:
                icons.draw(painter, "ban", face.adjusted(6, 6, -6, -6),
                           colour("danger" if banned else "border_strong"), 2)
            x += self.step
        painter.setPen(QPen(colour("border"), 1))  # the line the other cells have
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        return QSize(16 + 5 * self.step, self.face + pick(14, 8))
