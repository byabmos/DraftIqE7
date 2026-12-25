"""The plan for the fight, once both final bans are made: where to stand, and how to play it.

It only shows a FightPlan. An empty part is left out, and what is a habit says so.
"""

from collections.abc import Callable
from dataclasses import dataclass
from math import sqrt

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QScrollArea, QSizePolicy, QWidget

from draftiqe7.coach.model import FightPlan, Point, Spot
from draftiqe7.draft.state import Side
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.cards import SIDE_COLOUR, paint_figure, sized, write
from draftiqe7.ui.controls import colour, rounded
from draftiqe7.ui.live_parts import fitted
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import LEAST_POINTS, title_font

PLACES, LINES = "Team Formation", "How to play it"  # the first is the name in the game
SPOT_WORDS = {Spot.FRONT: "Front", Spot.TOP: "Top", Spot.BOTTOM: "Bottom", Spot.BACK: "Back"}
TALL = 2 / sqrt(3)  # a hexagon standing on its point: its height to its width
CENTRE = Qt.AlignmentFlag.AlignHCenter
LEAST_TEXT = 10.0  # points; below this the plan scrolls instead


@dataclass(frozen=True)
class Advised:
    """One line of "How to play it"."""

    caption: str
    emblem: str
    tone: str  # of the caption; its words say the same
    text: str
    hero: str = ""  # nobody, where it is about the whole team
    why: str = ""


def lines_of_plan(plan: FightPlan) -> tuple[Advised, ...]:
    """What to do, the most urgent first."""
    def line(caption: str, emblem: str, tone: str, point: Point) -> Advised:
        return Advised(caption, emblem, tone, point.text, point.hero, point.why)

    found = []
    if plan.danger:
        found.append(line("Danger", "report", "danger", plan.danger))
    if plan.first:
        found.append(line("Go for first", "target", "accent_hover", plan.first))
    found += [line("Leave alone at first", "history", "opponent", point) for point in plan.leave]
    if plan.start:
        found.append(Advised("Your start", "bolt", "accent_hover", plan.start,
                             why=plan.start_why))
    found += [line("Careful", "ban", "danger", point) for point in plan.careful]
    return tuple(found)


def says_something(plan: FightPlan | None) -> bool:
    return plan is not None and bool(plan.places or lines_of_plan(plan))


def hexagon(box: QRectF) -> QPainterPath:
    """Standing on its point, as in the logo: a place in a team."""
    path, quarter = QPainterPath(), box.height() / 4
    for n, point in enumerate((
            QPointF(box.center().x(), box.top()), QPointF(box.right(), box.top() + quarter),
            QPointF(box.right(), box.bottom() - quarter), QPointF(box.center().x(), box.bottom()),
            QPointF(box.left(), box.bottom() - quarter), QPointF(box.left(), box.top() + quarter))):
        path.lineTo(point) if n else path.moveTo(point)
    path.closeSubpath()
    return path


class Formation(QWidget):
    """The own heroes where they stand in the fight, seen from the side: the enemy is right."""

    def __init__(self, pictures: HeroPictures, art: ArtLoader, parent: QWidget) -> None:
        super().__init__(parent)
        self._pictures, self._art = pictures, art
        self._places: tuple[tuple[Spot, Point, Hero | None, str], ...] = ()
        self._cut: dict[tuple, QPixmap] = {}  # each figure in its hexagon, cut once
        art.ready.connect(lambda _: self.update())

    def show_places(self, places) -> None:
        self._places = tuple(places)
        self._cut.clear()
        self.setAccessibleName(f"{PLACES}: " + ", ".join(
            f"{SPOT_WORDS[spot]} {name}" + (f" ({point.text})" if point.text else "")
            for spot, point, _, name in self._places))
        self.setToolTip("")
        self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._cut.clear()

    @staticmethod
    def height_for(width: int) -> int:
        """What it would like. Larger makes nothing clearer."""
        return round(min(700.0, width * 0.78))

    def _words_high(self) -> float:
        """Below a hexagon: the name, and why if anybody has a reason."""
        return (QFontMetricsF(title_font(self._name_points())).height()
                + self._lines() * QFontMetricsF(sized(self.font(), self._more())).height() + 14)

    def _name_points(self) -> float:
        return 11.0 if self.width() < 460 or self.height() < 330 else (
            13.0 if self.width() < 700 else 17.0)

    def _lines(self) -> int:
        return 2 if any(point.text for _, point, _, _ in self._places) else 0

    def _more(self) -> float:
        return 0.0 if self._name_points() < 13 else 1.0 if self._name_points() < 17 else 4.0

    def boxes(self) -> dict[Spot, QRectF]:
        """The hexagon of each place. Top and Bottom stand one above the other, between Back
        and Front, which are halfway up."""
        words, enemy = self._words_high(), self._enemy_wide()
        third = (self.width() - enemy) / 3
        wide = max(34.0, min(third * 0.86, ((self.height() - 4) / 2 - words) / TALL))
        high = wide * TALL
        step = min(third, max(wide * 1.55, 190.0))  # small ones leave room for their words
        left = max(third / 2, (self.width() - enemy) / 2 - step)
        middle = left + step
        below = (self.height() - 2) / 2
        halfway = max(2.0, (self.height() - high - words) / 2)
        found = {}
        for spot, x, y in ((Spot.BACK, left, halfway), (Spot.TOP, middle, 2.0),
                           (Spot.BOTTOM, middle, below), (Spot.FRONT, middle + step, halfway)):
            found[spot] = QRectF(x - wide / 2, y, wide, high)
        return found

    def _enemy_wide(self) -> float:
        return QFontMetricsF(sized(self.font(), 1, True)).horizontalAdvance("Enemy") + 30

    def _figure(self, hero: Hero, size: QSize) -> QPixmap:
        drawn = self._art.get(hero) is not None
        key = hero.id, size, drawn
        if key not in self._cut:
            ratio = self.devicePixelRatioF()
            picture = QPixmap(size * ratio)
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.GlobalColor.transparent)
            painter = QPainter(picture)
            painter.setRenderHints(QPainter.RenderHint.Antialiasing
                                   | QPainter.RenderHint.SmoothPixmapTransform)
            box = QRectF(0, 0, size.width(), size.height())
            painter.setClipPath(hexagon(box.adjusted(1, 1, -1, -1)))
            paint_figure(painter, box, hero, self._art, self._pictures, 0.5, ratio)
            painter.end()
            self._cut[key] = picture
        return self._cut[key]

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        boxes, gold = self.boxes(), colour("accent")
        ground = QPainterPath()
        for n, spot in enumerate((Spot.BACK, Spot.TOP, Spot.FRONT, Spot.BOTTOM)):
            point = boxes[spot].center()
            ground.lineTo(point) if n else ground.moveTo(point)
        ground.closeSubpath()
        painter.setPen(QPen(colour("accent", 90), 1.4))
        painter.setBrush(colour("accent", 12))
        painter.drawPath(ground)
        for spot, point, hero, name in self._places:
            box = boxes[spot]
            painter.fillPath(hexagon(box), colour("raised"))
            if hero is not None:
                painter.drawPixmap(box.topLeft(), self._figure(hero, box.size().toSize()))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(gold, 2.4 if box.width() < 110 else 3.4))
            painter.drawPath(hexagon(box))
            self._paint_words(painter, box, spot, point, name)
        self._paint_enemy(painter, boxes[Spot.FRONT])

    def _paint_words(self, painter: QPainter, box: QRectF, spot: Spot, point: Point,
                     name: str) -> None:
        base, words = self.font(), self._words_high()
        tag = sized(base, max(-1.0, self._more() - 1), True)
        metrics = QFontMetricsF(tag)
        pill = QRectF(0, 0, metrics.horizontalAdvance(SPOT_WORDS[spot]) + 18,
                      metrics.height() + 4)
        pill.moveCenter(QPointF(box.center().x(), box.bottom()))
        painter.setPen(QPen(colour("accent"), 1))
        painter.setBrush(colour("window"))
        painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        write(painter, pill.adjusted(4, 2, -4, 0), SPOT_WORDS[spot], tag, colour("accent_hover"),
              align=CENTRE)
        # The words may be wider than the hexagon, but not reach into those of the next one.
        boxes = self.boxes()
        step = boxes[Spot.TOP].center().x() - boxes[Spot.BACK].center().x()
        most = min(2 * (step - box.width() / 2) - 12, 2 * boxes[Spot.BACK].center().x() - 4)
        below = QRectF(box.center().x() - most / 2, pill.bottom() + 1, most, 0)
        below.setLeft(max(0.0, below.left()))
        end = box.bottom() + words
        font, high = fitted(name, title_font, self._name_points(), LEAST_POINTS, below.width(),
                            end - below.top(), 2 if not point.text else 1)
        below.setTop(write(painter, below, name, font, colour("text"), 2, CENTRE))
        if point.text:
            said = f"{'Skill' if point.sure else 'Habit'}: {point.text}"
            font, high = fitted(said, lambda p: sized(base, p - base.pointSizeF()),
                                base.pointSizeF() + self._more(), LEAST_POINTS, below.width(),
                                end - below.top(), 3)
            rows = max(1, round(high / QFontMetricsF(font).height()))
            write(painter, below, said, font, colour("text" if point.sure else "muted"), rows,
                  CENTRE)

    def _paint_enemy(self, painter: QPainter, front: QRectF) -> None:
        font, ink = sized(self.font(), 1, True), colour("opponent")
        line = QFontMetricsF(font).height()
        wide = self._enemy_wide()
        left = min(self.width() - wide, front.right() + 8)
        box = QRectF(left, front.center().y() - line / 2, wide - 22, line)
        write(painter, box, "Enemy", font, ink, align=Qt.AlignmentFlag.AlignRight)
        x, y = box.right() + 7, box.center().y()
        painter.setPen(QPen(ink, 2.2, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline([QPointF(x, y - 5), QPointF(x + 5, y), QPointF(x, y + 5)])


class PlanLine(QAbstractButton):
    """Who, what to do, and on a tap where it comes from."""

    def __init__(self, pictures: HeroPictures, parent: QWidget) -> None:
        super().__init__(parent)
        self._pictures = pictures
        self.line: Advised | None = None
        self._hero: Hero | None = None
        self._side: Side | None = None
        self.points = 14.0
        self._hover = Blend(self)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def show_line(self, line: Advised, hero: Hero | None, name: str, side: Side | None) -> None:
        self.line, self._hero, self._side = line, hero, side
        about = f" ({name})" if name and name not in line.text else ""
        self.setAccessibleName(f"{line.caption}{about}: {line.text}")
        self.setToolTip("Tap to see where this comes from")
        self.update()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def _fonts(self, points: float):
        base = self.font()
        return (sized(base, max(9.0, points - 3) - base.pointSizeF(), True),
                sized(base, points - base.pointSizeF()))

    def _face(self, points: float) -> float:
        caption, text = map(QFontMetricsF, self._fonts(points))
        return min(84.0, round(caption.height() + 1.7 * text.height()))

    def height_for(self, width: int, points: float) -> int:
        caption, text = self._fonts(points)
        beside = width - self._face(points) - 26
        rows = _rows(self.line.text, QFontMetricsF(text), beside)
        words = QFontMetricsF(caption).height() + rows * QFontMetricsF(text).height()
        return round(max(self._face(points), words)) + 8

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box, line = QRectF(self.rect()), self.line
        if self._hover.value:
            painter.fillPath(rounded(box.adjusted(0, 1, 0, -1), 8),
                             mix(colour("window"), colour("raised"), self._hover.value))
        painter.fillRect(QRectF(0, 0, box.width(), 1), colour("border"))
        side = self._face(self.points)
        shape = QRectF(4 + side * (1 - 1 / TALL) / 2, box.center().y() - side / 2,
                       side / TALL, side)
        ink = colour(SIDE_COLOUR[self._side]) if self._side else colour("border_strong")
        painter.fillPath(hexagon(shape), colour("raised"))
        if self._hero is not None:
            face = QRectF(0, 0, side, side)
            face.moveCenter(shape.center())
            painter.save()
            painter.setClipPath(hexagon(shape))
            self._pictures.icon(self._hero).paint(painter, face.toRect())
            painter.restore()
        else:
            icons.draw(painter, line.emblem, shape.adjusted(
                side * 0.2, side * 0.27, -side * 0.2, -side * 0.27), colour(line.tone), 2)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ink, 2))
        painter.drawPath(hexagon(shape))
        caption, text = self._fonts(self.points)
        small, metrics = QFontMetricsF(caption).height(), QFontMetricsF(text)
        words = QRectF(4 + side + 14, 0, box.width() - side - 26, 0)
        rows = _rows(line.text, metrics, words.width())
        words.setTop(box.center().y() - (small + rows * metrics.height()) / 2)
        sign = QRectF(words.left(), words.top() + 1, small - 2, small - 2)
        icons.draw(painter, line.emblem, sign, colour(line.tone), 2.2)
        words.setTop(write(painter, words.adjusted(small + 4, 0, 0, 0), line.caption, caption,
                           colour(line.tone)))
        write(painter, words, line.text, text, colour("text"), rows)
        if self.hasFocus():
            painter.setPen(QPen(colour("secondary"), 2))
            painter.drawPath(rounded(box.adjusted(1, 2, -1, -1), 8))


def _rows(text: str, metrics: QFontMetricsF, width: float) -> int:
    rows, taken = 1, 0.0
    space = metrics.horizontalAdvance(" ")
    for word in text.split():
        wide = metrics.horizontalAdvance(word)
        if taken and taken + space + wide > width:
            rows, taken = rows + 1, wide
        else:
            taken += (space if taken else 0) + wide
    return rows


class FightView(QScrollArea):
    """The whole plan on one page. It scrolls only where even small letters find no room."""

    asked = Signal()  # where does this come from?

    def __init__(self, pictures: HeroPictures, art: ArtLoader, hero: Callable[[str], Hero | None],
                 name: Callable[[str], str]) -> None:
        super().__init__()
        self._pictures, self._hero, self._name = pictures, hero, name
        self.plan: FightPlan | None = None
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("The plan for the fight")
        self._body = _Body(self)
        self.setWidget(self._body)
        self.formation = Formation(pictures, art, self._body)
        self.lines: list[PlanLine] = []

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 90)

    def show_plan(self, plan: FightPlan | None, sides: Callable[[str], Side | None]) -> None:
        if plan == self.plan:
            return
        self.plan = plan
        lines = lines_of_plan(plan) if plan else ()
        while len(self.lines) < len(lines):
            line = PlanLine(self._pictures, self._body)
            line.clicked.connect(self.asked)
            self.lines.append(line)
        for line in self.lines[len(lines):]:
            line.hide()
        for line, said in zip(self.lines, lines, strict=False):
            line.show_line(said, self._hero(said.hero), self._name(said.hero) if said.hero else "",
                           sides(said.hero))
            line.show()
        places = plan.places if plan else ()
        self.formation.show_places(
            (spot, point, self._hero(point.hero), self._name(point.hero))
            for spot, point in places)
        self.formation.setVisible(bool(places))
        self.verticalScrollBar().setValue(0)
        self.arrange()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.arrange()

    def arrange(self) -> None:
        """Side by side in a wide window, else one below the other, and as large as fits."""
        shown = [line for line in self.lines if not line.isHidden()]
        wide, high = self.viewport().width(), self.viewport().height()
        placed = self.plan is not None and bool(self.plan.places)
        beside = placed and bool(shown) and wide >= 760 and wide > 1.25 * high
        left = round(wide * 0.48) if beside else wide
        column = wide - left - 24 if beside else wide
        title = self._body.title_high(wide) if placed and shown else 0
        smallest = max(LEAST_TEXT, self.font().pointSizeF())  # large text stays large
        least = self._lines_high(shown, column, smallest) + title
        if not placed:
            formation = 0
        elif beside or not shown:
            formation = min(max(high, 230), 700)
        else:
            formation = max(250, min(Formation.height_for(wide), high - least - 10))
        room = max(0, high - title - (0 if beside or not placed else formation + 10))
        points = 19.0 if wide >= 1000 or beside and wide >= 1500 else 16.0
        points = max(points, smallest)
        while points > smallest and self._lines_high(shown, column, points) > room:
            points -= 0.5
        spare = room - self._lines_high(shown, column, points)
        pad = max(0, min(26, spare // max(1, len(shown))))
        self.formation.setGeometry(
            0, max(0, (high - formation) // 2) if beside else 0, left, max(1, formation))
        x = wide - column
        y = 0 if beside or not placed else formation + 10
        if beside:
            y = max(0, (high - title - self._lines_high(shown, column, points)
                        - pad * len(shown)) // 2)
        self._body.title_at = QRect(x, y, column, title)
        y += title
        for line in shown:
            line.points = points
            tall = line.height_for(column, points) + pad
            line.setGeometry(x, y, column, tall)
            y += tall
        self._body.resize(wide, max(high, y, formation if beside else 0))
        self._body.update()

    @staticmethod
    def _lines_high(lines: list[PlanLine], width: int, points: float) -> int:
        return sum(line.height_for(width, points) for line in lines)


class _Body(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, objectName="scrollBody")
        self.title_at = QRect()

    @staticmethod
    def _font(width: int):
        return title_font(13 if width < 800 else 18)

    def title_high(self, width: int) -> int:
        return round(QFontMetricsF(self._font(width)).height()) + 6

    def paintEvent(self, _event) -> None:
        if self.title_at.height():
            write(QPainter(self), QRectF(self.title_at), LINES.upper(),
                  self._font(self.width()), colour("text"))
