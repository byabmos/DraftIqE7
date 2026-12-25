"""What the Arena page is made of: the four defenders, the own team at its places, the list of
heroes to tap, and the short lines of advice. They draw, and tell what was tapped.
"""

from collections.abc import Iterable, Mapping

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetricsF, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidgetItem,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import ANY, HeroIndex
from draftiqe7.coach.model import Point, Spot
from draftiqe7.draft.state import Kind, Side
from draftiqe7.draft.unlisted import unlisted_id
from draftiqe7.models.hero import Hero, HeroCatalog
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.cards import sized, write
from draftiqe7.ui.controls import Button, FadeLabel, colour, rounded
from draftiqe7.ui.fight_view import (
    CENTRE,
    SPOT_WORDS,
    Advised,
    Formation,
    PlanLine,
    hexagon,
)
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.live_parts import Face, fitted
from draftiqe7.ui.motion import Blend
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import LEAST_POINTS, RADIUS, title_font
from draftiqe7.ui.welcome import HeroTiles

SPOTS = (Spot.FRONT, Spot.TOP, Spot.BOTTOM, Spot.BACK)  # the order in which a team is kept
FACES_AT_ONCE = 12  # pictures read in one go, so that a long list never holds up a key


class Place(Face):
    """One of four heroes in a row: a defender in purple, one of the player's in gold."""

    def __init__(self, side: Side, number: int, pictures: HeroPictures) -> None:
        super().__init__(side, Kind.PICK, number, pictures)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(60)

    def show_hero(self, hero: Hero | None, name: str, due: bool, empty: bool = False) -> None:
        """`empty`: whether an empty place can be tapped too."""
        self.show_place(hero, name, banned=False, protected=False, due=due)
        what = "Defender" if self.side is Side.THEIRS else "Attacker"
        said = f"{what} {self.number + 1}: {name or 'still empty'}"
        self.setAccessibleName(said)
        self.setToolTip(f"{said}. Tap to correct it." if name else said)
        if empty:
            self.setEnabled(True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        # Where a full-height face leaves no room for the name, a smaller one does.
        self.talks = self.width() - self.height() < 100


class _Seat(QAbstractButton):
    """The place of a hero in the formation, to be tapped. The formation draws the hero."""

    WAYS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1),
            Qt.Key.Key_Down: (0, 1)}

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._hover = Blend(self)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
        elif event.key() in self.WAYS:
            self.parentWidget().step(self, *self.WAYS[event.key()])
        elif not self.parentWidget().key(event):
            super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        shown = self._hover.value if self.isEnabled() else 0.0
        if not shown and not self.hasFocus():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(3, 3, -3, -3)
        if shown:
            painter.fillPath(hexagon(box), colour(self.parentWidget().INK, round(40 * shown)))
        if self.hasFocus():
            painter.setPen(QPen(colour("secondary"), 3))
            painter.drawPath(hexagon(box))


class TeamView(Formation):
    """Four heroes where they stand, each with one reason. A tap asks for another hero."""

    tapped = Signal(int)  # Front, Top, Bottom or Back, counted from 0
    INK, WORDS = "accent", "accent_hover"  # of the side whose team it is

    def __init__(self, pictures: HeroPictures, art: ArtLoader, parent: QWidget) -> None:
        super().__init__(pictures, art, parent)
        self.seats = [_Seat(self) for _ in SPOTS]
        for number, seat in enumerate(self.seats):
            seat.clicked.connect(lambda _=False, n=number: self.tapped.emit(n))

    def show_team(self, team: Iterable[tuple[Hero | None, str, str]], tap: str) -> None:
        """For each place the hero, the name (or nothing) and the reason. `tap`: what a tap on
        a hero does; without it nothing can be tapped."""
        team = tuple(team)
        self.show_places((spot, Point("", why), hero, name)
                         for spot, (hero, name, why) in zip(SPOTS, team, strict=True))
        for seat, spot, (_, name, why) in zip(self.seats, SPOTS, team, strict=True):
            said = f"{SPOT_WORDS[spot]}: {name or 'still empty'}" + (f". {why}" if why else "")
            action = tap if name else "Tap to choose a hero"
            seat.setAccessibleName(said)
            seat.setToolTip(f"{said}. {action}." if tap else said)
            seat.setEnabled(bool(tap))
        self._place_seats()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_seats()

    def step(self, seat: _Seat, across: int, down: int) -> None:
        """With the arrow keys to the nearest place that way."""
        here = seat.geometry().center()
        others = {}
        for other in self.seats:
            way = other.geometry().center() - here
            along = way.x() * across + way.y() * down
            if other is not seat and other.isEnabled() and along > 8:
                others[other] = along + 2 * abs(way.x() * down + way.y() * across)
        if others:
            min(others, key=others.__getitem__).setFocus(Qt.FocusReason.TabFocusReason)

    def key(self, _event) -> bool:
        """Any other key on a place. True: it was used."""
        return False

    def _place_seats(self) -> None:
        boxes = self.boxes()
        for seat, spot in zip(self.seats, SPOTS, strict=True):
            seat.setGeometry(boxes[spot].toAlignedRect())

    def _lines(self) -> int:
        """Of the reason. The narrower the window, the more it needs."""
        wide = self.width()
        return super()._lines() and (4 if wide < 500 else 3 if wide < 700 else 2)

    def _words_high(self) -> float:
        """With another line for the names if one is too long for the width it will have."""
        small = QFontMetricsF(title_font(9))
        width = (self.width() - self._enemy_wide()) / 3 * 0.93
        long = any(small.horizontalAdvance(name) > width for *_, name in self._places)
        return super()._words_high() + long * QFontMetricsF(
            title_font(self._name_points())).height()

    def _paint_words(self, painter: QPainter, box: QRectF, spot: Spot, point: Point,
                     name: str) -> None:
        """As for the fight in World Arena, but the reason is why the hero is in the team."""
        base, end = self.font(), box.bottom() + self._words_high()
        if not name:
            painter.setPen(QPen(colour("muted"), 2.4, c=Qt.PenCapStyle.RoundCap))
            middle, arm = box.center(), min(14.0, box.width() / 6)
            painter.drawLine(middle - QPointF(arm, 0), middle + QPointF(arm, 0))
            painter.drawLine(middle - QPointF(0, arm), middle + QPointF(0, arm))
        tag = sized(base, max(-1.0, self._more() - 1), True)
        metrics = QFontMetricsF(tag)
        pill = QRectF(0, 0, metrics.horizontalAdvance(SPOT_WORDS[spot]) + 18,
                      metrics.height() + 4)
        pill.moveCenter(QPointF(box.center().x(), box.bottom()))
        painter.setPen(QPen(colour(self.INK), 1))
        painter.setBrush(colour("window"))
        painter.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        write(painter, pill.adjusted(4, 2, -4, 0), SPOT_WORDS[spot], tag, colour(self.WORDS),
              align=CENTRE)
        if not name:
            return
        boxes = self.boxes()
        step = abs(boxes[Spot.TOP].center().x() - boxes[Spot.BACK].center().x())
        middle = box.center().x()  # the outer two have the edge on one side
        most = min(2 * (step - box.width() / 2) - 12, 2 * min(middle, self.width() - middle) - 4)
        below = QRectF(max(0.0, box.center().x() - most / 2), pill.bottom() + 1, most, 0)
        # On one line if it can be, since a name on two takes the room of the reason.
        font, _ = fitted(name, title_font, self._name_points(), 9, most, 99, 1)
        rows = 1
        if QFontMetricsF(font).horizontalAdvance(name) > most:
            font, _ = fitted(name, title_font, self._name_points(), LEAST_POINTS, most,
                             (end - below.top()) * (0.5 if point.text else 1), 2)
            rows = 2
        below.setTop(write(painter, below, name, font, colour("text"), rows, CENTRE))
        if point.text:
            font, high = fitted(point.text, lambda p: sized(base, p - base.pointSizeF()),
                                base.pointSizeF() + self._more(), LEAST_POINTS, most,
                                end - below.top(), 4)
            write(painter, below, point.text, font, colour("muted"),
                  max(1, round(high / QFontMetricsF(font).height())), CENTRE)


class DefenceView(TeamView):
    """The Defense Team as the attacker sees it: its Front is towards you, on the left.

    A hero in hand, from the list or taken up from its place, is put down by a tap on a place.
    """

    typed = Signal(str)  # a letter, for the search
    left = Signal()  # Escape: put the hero back
    INK, WORDS = "secondary", "opponent"

    def __init__(self, pictures: HeroPictures, art: ArtLoader, parent: QWidget) -> None:
        super().__init__(pictures, art, parent)
        self._hand, self._lifted, self._due = "", -1, -1

    def show_defence(self, team: Iterable[tuple[Hero | None, str]], *, hand: str, lifted: int,
                     due: int, usable: bool) -> None:
        """`hand`: the name of the hero in hand, or nothing. `lifted`: the place it was taken up
        from, or -1. `due`: where a hero goes who is only typed, or -1."""
        team = tuple(team)
        self._hand, self._lifted, self._due = hand, lifted, due
        self.show_team(((hero, name, "") for hero, name in team), "tap" if usable else "")
        self.setAccessibleName("Defense Team: " + ", ".join(
            f"{SPOT_WORDS[spot]} {name or 'empty'}"
            for spot, (_, name) in zip(SPOTS, team, strict=True)))
        for number, (seat, spot) in enumerate(zip(self.seats, SPOTS, strict=True)):
            name = team[number][1]
            said = f"{SPOT_WORDS[spot]}: {name or 'empty'}"
            if number == lifted:
                said, does = f"{said}, in your hand", "Put it back"
            elif hand and name:
                does = f"Change places with {hand}" if lifted >= 0 else f"Put {hand} here instead"
            elif hand:
                does = f"Put {hand} here"
            else:
                does = "Take it up to move or correct it" if name else "Choose who stands here"
            seat.setAccessibleName(f"{said}. {does}" if usable else said)
            seat.setToolTip(seat.accessibleName())

    def key(self, event) -> bool:
        if event.key() == Qt.Key.Key_Escape and self._hand:
            self.left.emit()
        elif event.text().strip() and event.text().isprintable():
            self.typed.emit(event.text())
        else:
            return False
        return True

    def boxes(self) -> dict[Spot, QRectF]:
        """The same places seen from the other side."""
        return {spot: QRectF(self.width() - box.right(), box.top(), box.width(), box.height())
                for spot, box in super().boxes().items()}

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        boxes, ink = self.boxes(), colour(self.INK)
        painter.setPen(QPen(colour(self.INK, 90), 1.4))
        painter.setBrush(colour(self.INK, 12))
        painter.drawPolygon([boxes[spot].center() for spot in (
            Spot.BACK, Spot.TOP, Spot.FRONT, Spot.BOTTOM)])
        for number, (spot, point, hero, name) in enumerate(self._places):
            box, lifted = boxes[spot], number == self._lifted
            painter.fillPath(hexagon(box), colour("raised"))
            if self._hand and not lifted:  # every place it can go to is lit
                painter.fillPath(hexagon(box), colour(self.INK, 80))
            if hero is not None:
                painter.setOpacity(0.35 if lifted else 1)
                painter.drawPixmap(box.topLeft(), self._figure(hero, box.size().toSize()))
                painter.setOpacity(1)
            wanted = self._hand or number == self._due
            pen = QPen(ink if name or wanted else colour("border_strong"),
                       3.4 if wanted else 2.4)
            if lifted:
                pen.setStyle(Qt.PenStyle.DashLine)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(pen)
            painter.drawPath(hexagon(box))
            self._paint_words(painter, box, spot, point, name)
        self._paint_you(painter, boxes[Spot.FRONT])

    def _paint_you(self, painter: QPainter, front: QRectF) -> None:
        """On which side the player's own team stands."""
        font, ink = sized(self.font(), 1, True), colour("accent_hover")
        metrics = QFontMetricsF(font)
        wide = metrics.horizontalAdvance("You")
        left = max(16.0, front.left() - wide - 14)
        box = QRectF(left, front.center().y() - metrics.height() / 2, wide + 2, metrics.height())
        write(painter, box, "You", font, ink)
        x, y = box.left() - 7, box.center().y()
        painter.setPen(QPen(ink, 2.2, c=Qt.PenCapStyle.RoundCap, j=Qt.PenJoinStyle.RoundJoin))
        painter.drawPolyline([QPointF(x, y - 5), QPointF(x - 5, y), QPointF(x, y + 5)])


class _Small(QWidget):
    """A face with the whole name beside it, however narrow the place is."""

    def __init__(self, pictures: HeroPictures) -> None:
        super().__init__()
        self._pictures = pictures
        self._hero: Hero | None = None
        self.name = ""
        self.setFixedHeight(58)
        self.setMinimumWidth(60)

    def show_hero(self, hero: Hero | None, name: str) -> None:
        self._hero, self.name = hero, name
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box, base = QRectF(self.rect()).adjusted(1, 1, -1, -1), self.font()
        shape = rounded(box, RADIUS - 3)
        painter.fillPath(shape, colour("raised"))
        painter.setPen(QPen(colour("border"), 1))
        painter.drawPath(shape)
        side = 34.0 if box.width() < 170 else 46.0
        face = QRectF(box.left() + 5, box.center().y() - side / 2, side, side)
        if self._hero is not None:
            self._pictures.icon(self._hero).paint(painter, face.toRect())
        words = QRectF(face.right() + 6, 0, box.right() - face.right() - 9, box.height() - 6)
        font, high = fitted(self.name, lambda p: sized(base, p - base.pointSizeF(), True),
                            base.pointSizeF() + 0.5, LEAST_POINTS, words.width(),
                            words.height(), 3)
        words.setTop(box.center().y() - high / 2)
        write(painter, words, self.name, font, colour("text"),
              max(1, round(high / QFontMetricsF(font).height())))


class SoFar(QWidget):
    """The team suggested while the defenders are still being entered: four faces with their
    names. It changes with every defender, so it takes little room, and the reasons come with
    the whole team."""

    def __init__(self, pictures: HeroPictures) -> None:
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(QLabel("YOUR TEAM SO FAR", objectName="caption"))
        row = QHBoxLayout()
        row.setSpacing(6)
        self.places = [_Small(pictures) for _ in SPOTS]
        for place in self.places:
            row.addWidget(place, 1)
        layout.addLayout(row)

    def show_team(self, team: Iterable[tuple[Hero | None, str, str]]) -> None:
        for place, spot, (hero, name, why) in zip(self.places, SPOTS, team, strict=True):
            place.show_hero(hero, name)
            place.setAccessibleName(f"{SPOT_WORDS[spot]}: {name}. {why}")


class Lines(QWidget):
    """Short lines, one below the other, as high as they need to be. A tap says where a line
    comes from."""

    def __init__(self, pictures: HeroPictures) -> None:
        super().__init__()
        self._pictures = pictures
        self.lines: list[PlanLine] = []
        self.why = wrapped(name="muted")
        self.why.setParent(self)
        self.why.hide()
        self._open: Advised | None = None
        policy = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setSizePolicy(policy)

    def show_lines(self, lines: Iterable[tuple[Advised, Hero | None, str, Side | None]]) -> None:
        lines = tuple(lines)
        while len(self.lines) < len(lines):
            line = PlanLine(self._pictures, self)
            line.clicked.connect(lambda _=False, one=line: self._ask(one))
            self.lines.append(line)
        for line, (said, hero, name, side) in zip(self.lines, lines, strict=False):
            line.show_line(said, hero, name, side)
        for number, line in enumerate(self.lines):
            line.setVisible(number < len(lines))
        if self._open not in [said for said, *_ in lines]:
            self._open = None
        self.arrange()

    def said(self) -> list[str]:
        return [f"{line.line.caption}: {line.line.text}" for line in self.lines
                if not line.isHidden()]

    def _ask(self, line: PlanLine) -> None:
        self._open = None if self._open == line.line else line.line
        self.arrange()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.arrange()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:
            self.arrange()

    def _points(self) -> float:
        return max(self.font().pointSizeF() + 1.5, 11.0)

    def height_for(self, width: int) -> int:
        """Of all lines, with no source open."""
        return sum(line.height_for(width, self._points()) + 6
                   for line in self.lines if not line.isHidden())

    def arrange(self) -> None:
        y, points = 0, self._points()
        self.why.hide()
        for line in self.lines:
            if line.isHidden():
                continue
            line.points = points
            high = line.height_for(self.width(), points) + 6
            line.setGeometry(0, y, self.width(), high)
            y += high
            if line.line == self._open:
                self.why.setText(line.line.why)
                high = self.why.heightForWidth(max(1, self.width() - 24)) + 8
                self.why.setGeometry(12, y, self.width() - 24, high)
                self.why.show()
                y += high
        self.setFixedHeight(y)


class HeroPicker(QWidget):
    """One question whose answer is a hero: type a name, or filter, or just tap."""

    chosen = Signal(str)  # a hero ID, also of one who is not in the data
    held = Signal(str)  # tapped, where a tap only takes it in hand
    left = Signal()

    def __init__(self, catalog: HeroCatalog, pictures: HeroPictures) -> None:
        super().__init__()
        self._pictures, self._index = pictures, HeroIndex(catalog)
        self._heroes = sorted(catalog.heroes, key=lambda hero: hero.name)
        self._place: dict[str, int] = {}
        self._taken: frozenset[str] = frozenset()
        self._met: tuple[str, ...] = ()
        self._new = self._resetting = False
        self.nicknames: Mapping[str, str] = {}

        self.title = FadeLabel(15)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.search = QLineEdit(placeholderText="Type a name, then Enter", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Hero name. Enter takes the first one that fits.")
        self.search.textChanged.connect(self.fill)
        self.search.returnPressed.connect(self._enter_first)
        self.element = self._box("element", catalog.elements)
        self.hero_class = self._box("class", catalog.classes)
        self.back_button = Button(icon("undo"), "Back")
        self.back_button.clicked.connect(self.left)
        self.new_button = Button()
        self.new_button.clicked.connect(self._enter_new)
        self.tiles = HeroTiles()
        self.tiles.setAccessibleName("Heroes to choose from. Enter or Space chooses one.")
        self.tiles.setMinimumHeight(136)
        self.tiles.tapped.connect(self._tapped)
        self._hands, self._hand = False, ""
        # Only pictures in view are read: there are hundreds of heroes.
        self._faces = QTimer(self, singleShot=True, interval=0)
        self._faces.timeout.connect(self._show_faces)
        self.tiles.verticalScrollBar().valueChanged.connect(lambda _: self._faces.start())
        self.tiles.verticalScrollBar().rangeChanged.connect(lambda *_: self._faces.start())
        self._bare: list[tuple[QListWidgetItem, Hero]] = []  # without their picture yet

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.title)
        layout.addWidget(self.search)
        layout.addWidget(row_of(self.element, self.hero_class, self.back_button))
        layout.addWidget(self.new_button)
        layout.addWidget(self.tiles, 1)

    def _box(self, label: str, values: tuple[str, ...]) -> QComboBox:
        box = QComboBox()
        box.setAccessibleName(f"Show only one {label}")
        box.addItem(f"Any {label}", ANY)
        for value in values:
            box.addItem(value, value)
        box.currentIndexChanged.connect(self.fill)
        return box

    def ask(self, title: str, *, first: Iterable[str] = (), taken: Iterable[str] = (),
            met: Iterable[str] = (), new: bool = False, back: bool = False,
            hands: bool = False) -> None:
        """`first`: the heroes to begin the list with. `taken`: those who cannot be the answer.
        `met`: names already entered for heroes without data, so that they are found again.
        `new`: whether such a name may be entered. `back`: whether the question can be left.
        `hands`: whether a tap takes the hero in hand instead of giving the answer."""
        self._hands, self._hand = hands, ""
        self.title.setText(title)
        self.title.setVisible(bool(title))
        self._place = {hero: n for n, hero in enumerate(first)}
        self._taken, self._met, self._new = frozenset(taken), tuple(met), new
        self.back_button.setVisible(back)
        self._resetting = True
        self.search.clear()  # an old filter would hide the next hero without a word
        self.element.setCurrentIndex(0)
        self.hero_class.setCurrentIndex(0)
        self._resetting = False
        self.fill()

    def found(self) -> list[Hero]:
        typed = self.search.text().strip()
        if typed:
            fits = [hero for _, hero in self._index.best_first(typed, (), self.nicknames)]
        else:
            last = len(self._place)
            fits = sorted(self._heroes, key=lambda hero: self._place.get(hero.id, last))
        element, hero_class = self.element.currentData(), self.hero_class.currentData()
        return [hero for hero in fits if hero.id not in self._taken
                and (element is ANY or hero.element == element)
                and (hero_class is ANY or hero.hero_class == hero_class)]

    def fill(self) -> None:
        if self._resetting:
            return
        typed, found = self.search.text().strip(), self.found()
        self._bare = []
        self.tiles.clear()
        for hero in found:
            item = QListWidgetItem(hero.name)
            item.setData(Qt.ItemDataRole.UserRole, hero.id)
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setToolTip(" ".join(filter(None, (
                f"{hero.name}.", hero.element, hero.hero_class))))
            item.setSizeHint(self.tiles.gridSize())
            self.tiles.addItem(item)
            self._bare.append((item, hero))
            self._mark(item, hero.id == self._hand)
        self._faces.start()
        self.tiles.setCurrentRow(0 if typed else -1)
        unknown = bool(typed) and not found and self._new
        self.new_button.setVisible(unknown)
        self.new_button.setText(f"Enter “{typed}” by name")

    def _show_faces(self) -> None:
        if not self.isVisible():
            return
        view = self.tiles.viewport().rect()
        now = [entry for entry in self._bare
               if self.tiles.visualItemRect(entry[0]).intersects(view)][:FACES_AT_ONCE]
        for entry in now:
            entry[0].setIcon(self._face(entry[1]))
            self._bare.remove(entry)
        if len(now) == FACES_AT_ONCE:
            self._faces.start()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._faces.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._faces.start()

    def _face(self, hero: Hero) -> QIcon:
        face = self._pictures.icon(hero)
        return _in_hand(face, self.tiles.iconSize()) if hero.id == self._hand else face

    def _mark(self, item: QListWidgetItem, held: bool) -> None:
        name = next((hero.name for hero in self._heroes
                     if held and hero.id == item.data(Qt.ItemDataRole.UserRole)), "")
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{name}, in your hand" if held else None)

    def hold(self, hero: str) -> None:
        """Mark who is in hand. "": nobody."""
        before, self._hand = self._hand, hero
        by = {one.id: one for one in self._heroes}
        for row in range(self.tiles.count()):
            item = self.tiles.item(row)
            if (one := item.data(Qt.ItemDataRole.UserRole)) in (before, hero):
                self._mark(item, one == hero)
                item.setIcon(self._face(by[one]))

    def _tapped(self, item: QListWidgetItem) -> None:
        hero = item.data(Qt.ItemDataRole.UserRole)
        (self.held if self._hands else self.chosen).emit(hero)

    def _enter_first(self) -> None:
        if self.search.text().strip() and self.tiles.count():
            self._take(self.tiles.item(0).data(Qt.ItemDataRole.UserRole))

    def _enter_new(self) -> None:
        if (hero := unlisted_id(self.search.text(), self._met)) and hero not in self._taken:
            self._take(hero)

    def _take(self, hero: str) -> None:
        self.chosen.emit(hero)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and not self.back_button.isHidden():
            self.left.emit()
        elif event.key() == Qt.Key.Key_Down and self.search.hasFocus() and self.tiles.count():
            self.tiles.setFocus(Qt.FocusReason.TabFocusReason)
            self.tiles.setCurrentRow(max(0, self.tiles.currentRow()))
        else:
            super().keyPressEvent(event)

    def minimumSizeHint(self) -> QSize:
        return QSize(280, super().minimumSizeHint().height())


class Area(QScrollArea):
    """A page that fills the window and scrolls only if the window is lower than `least`.

    Left alone, Qt gives a page with wrapped text the height it would like, not the one it has.
    """

    def __init__(self, content: QWidget) -> None:
        super().__init__()
        content.setObjectName("scrollBody")
        self._least = 0
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setWidget(content)

    def set_least(self, least: int) -> None:
        self._least = least
        self.widget().setFixedHeight(max(least, self.viewport().height()))

    def resizeEvent(self, event) -> None:
        self.set_least(self._least)
        super().resizeEvent(event)


def _in_hand(face: QIcon, size: QSize) -> QIcon:
    """The face of the hero in hand: a bright frame and an arrow down, not only a colour."""
    picture = face.pixmap(size)
    ratio = picture.devicePixelRatio()
    wide, high = picture.width() / ratio, picture.height() / ratio
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(colour("opponent"), 4))
    painter.drawRoundedRect(QRectF(2, 2, wide - 4, high - 4), 6, 6)
    corner = QPointF(wide - 13, high - 13)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(colour("opponent"))
    painter.drawEllipse(corner, 12, 12)
    painter.setPen(QPen(colour("window"), 3))
    painter.drawLine(corner - QPointF(0, 6), corner + QPointF(0, 5))
    painter.drawPolyline([corner + QPointF(-5, 0), corner + QPointF(0, 6), corner + QPointF(5, 0)])
    painter.end()
    made = QIcon(picture)
    made.addPixmap(picture, QIcon.Mode.Selected)  # Qt would tint a selected picture
    return made


__all__ = ["SPOTS", "Advised", "Area", "DefenceView", "HeroPicker", "Lines", "Place", "SoFar",
           "TeamView"]
