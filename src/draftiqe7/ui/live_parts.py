"""The parts of Live mode: two slim team rows, large hero cards, and the band with the step.

They only draw and tell what was tapped. What a tap means is decided by the draft screen.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from math import ceil

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.cards import SIDE_COLOUR, paint_figure, shade, sized, write
from draftiqe7.ui.controls import Button, colour, rounded
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.theme import LEAST_POINTS, RADIUS, title_font

STEP_MS = 160  # from one step to the next; under 200, so that it never holds anybody up
GAP = 8
THIRD = "Put this one third"  # the hero for the place that cannot be banned
INK = {Side.MINE: "accent_hover", Side.THEIRS: "opponent"}


def wrapped(text: str, metrics: QFontMetricsF, width: float) -> list[str] | None:
    """The whole text on lines of this width, or None if a word is wider than that."""
    lines: list[str] = []
    for word in text.split():
        if metrics.horizontalAdvance(word) > width:
            return None
        if lines and metrics.horizontalAdvance(f"{lines[-1]} {word}") <= width:
            lines[-1] += f" {word}"
        else:
            lines.append(word)
    return lines


def fitted(text: str, font: Callable[[float], QFont], most: float, least: float, width: float,
           height: float, lines: int) -> tuple[QFont, float]:
    """The largest font in which the whole text fits, and the height it then takes.

    A reason that ends in dots is no reason, so the letters give way before the words do.
    """
    points = most
    while True:
        chosen = font(max(points, LEAST_POINTS))
        metrics = QFontMetricsF(chosen)
        found = wrapped(text, metrics, width)
        if found is not None and len(found) <= lines and len(found) * metrics.height() <= height:
            return chosen, len(found) * metrics.height()
        if points <= least:  # even so too long: cut, as the last resort
            rows = max(1, min(lines, int(height // metrics.height())))
            return chosen, rows * metrics.height()
        points -= 1


def _whole(text: str, font: QFont, width: float, height: float) -> bool:
    metrics = QFontMetricsF(font)
    lines = wrapped(text, metrics, width)
    return lines is not None and len(lines) * metrics.height() <= height


def _put(painter: QPainter, box: QRectF, text: str, font: QFont, ink, align) -> float:
    rows = max(1, round(box.height() / QFontMetricsF(font).height()))
    return write(painter, box, text, font, ink, rows, align)


# The two teams


class Face(QAbstractButton):
    """One place in a team row. Only a filled one can be tapped, to correct it."""

    def __init__(self, side: Side, kind: Kind, number: int, pictures: HeroPictures) -> None:
        super().__init__()
        self.side, self.kind, self.number = side, kind, number
        self._pictures = pictures
        self._hero: Hero | None = None
        self.name = self.why = ""
        self.talks = False  # room for the reason below the name, or beside a pre-ban
        self.banned = self.protected = self.due = False
        self._hover = Blend(self)
        self._come = Blend(self, ms=STEP_MS, value=1)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def show_place(self, hero: Hero | None, name: str, *, banned: bool, protected: bool,
                   due: bool, why: str = "") -> None:
        """`why`: the one reason why this hero was taken or banned, if anything says so."""
        now = hero, name, banned, protected, due, why
        if now == (self._hero, self.name, self.banned, self.protected, self.due, self.why):
            return
        if name and name != self.name:
            self._come.restart()
        self._hero, self.name, self.banned, self.protected, self.due, self.why = now
        whose = "Your" if self.side is Side.MINE else "Opponent's"
        what = f"{whose} {'pick' if self.kind is Kind.PICK else 'pre-ban'} {self.number + 1}"
        marks = [word for on, word in ((protected, "cannot be banned"), (banned, "banned"))
                 if on]
        said = ", ".join([f"{what}: {name or 'still empty'}", *marks])
        if why:
            said += f". {why.rstrip('.')}"
        self.setAccessibleName(said)
        self.setToolTip(f"{said}. Tap to correct it." if name else said)
        self.setEnabled(bool(name))
        self.setCursor(Qt.CursorShape.PointingHandCursor if name else Qt.CursorShape.ArrowCursor)
        self.update()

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
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        own, shape = colour(SIDE_COLOUR[self.side]), rounded(box, RADIUS - 3)
        painter.fillPath(shape, mix(colour("window"), own, 0.24 if self.due else 0.0)
                         if not self.name else colour("raised"))
        if self.talks and self.name:
            self._paint_talk(painter, box)
            self._paint_edge(painter, shape, own)
            return
        side = min(box.width(), box.height()) - 4
        face = QRectF(box.left() + 2, box.center().y() - side / 2, side, side)
        beside = box.width() - side - 10
        named = beside >= 62 and self._name_fits(beside, box.height())
        if not named:
            face.moveCenter(box.center())
        if self.name:
            painter.setOpacity((0.35 if self.banned else 1) * (0.3 + 0.7 * self._come.value))
            pictured = self._hero is not None
            if pictured:
                self._pictures.icon(self._hero).paint(painter, face.toRect())
                pictured = self._hero.id not in self._pictures.missing
            painter.setOpacity(1)
            ink = colour("muted" if self.banned else "text")
            if self._hero is None:  # not in the hero data: the name is all there is
                self._write_name(painter, box.adjusted(6, 2, -6, -2), ink)
            elif named:
                self._write_name(painter, QRectF(face.right() + 5, box.top(), beside,
                                                 box.height()), ink)
            elif not pictured:  # without a picture the name has to say who it is
                self._write_name(painter, face.adjusted(2, 2, -2, -2), ink)
        elif self.kind is Kind.PICK:
            font = title_font(max(LEAST_POINTS, min(20.0, side * 0.3)))
            write(painter, QRectF(box.left(), box.center().y() - QFontMetricsF(font).height() / 2,
                                  box.width(), 40), str(self.number + 1), font,
                  mix(colour("border_strong"), own, float(self.due)),
                  align=Qt.AlignmentFlag.AlignHCenter)
        else:
            icons.draw(painter, "ban", QRectF(box.center().x() - 8, box.center().y() - 8, 16, 16),
                       mix(colour("border_strong"), own, float(self.due)))
        self._paint_marks(painter, face, box)
        self._paint_edge(painter, shape, own)

    def _paint_talk(self, painter: QPainter, box: QRectF) -> None:
        """The face, who it is, and in a few words why."""
        pick, base = self.kind is Kind.PICK, self.font()
        side = min(62.0, box.height() * 0.52) if pick else box.height() - 6
        ink = colour("muted" if self.banned else "text")
        words = QRectF(box.left() + 7, 0, box.width() - 14, 0)
        reason, high = base, 0.0
        if self.why and pick:
            reason, high = fitted(
                self.why, lambda p: sized(base, p - base.pointSizeF()), base.pointSizeF() + 1.5,
                LEAST_POINTS, words.width(), box.height() - side - 12, 3)
        top = box.top() + (box.height() - side - high - (5 if high else 0)) / 2
        face = QRectF(box.left() + 4, top, side, side)
        # Both move together, so that a hero without a reason leaves no hole below the name.
        painter.setOpacity(0.3 + 0.7 * self._come.value)
        if self._hero is not None:
            painter.setOpacity((0.35 if self.banned else 1) * painter.opacity())
            self._pictures.icon(self._hero).paint(painter, face.toRect())
            painter.setOpacity(0.3 + 0.7 * self._come.value)
        else:
            face.setWidth(0)
        beside = QRectF(face.right() + 6, box.top() + 3, box.right() - face.right() - 10,
                        box.height() - 6)
        if pick:
            beside.setTop(face.top())
            beside.setHeight(side)
            self._write_name(painter, beside, ink)
            if self.why:
                words.setTop(face.bottom() + 5)
                words.setHeight(high)
                _put(painter, words, self.why, reason, colour("muted"), Qt.AlignmentFlag.AlignLeft)
        elif not self.why:
            self._write_name(painter, beside, ink)
        else:  # of a banned hero the reason tells more than the name, which goes above it
            bold = sized(base, -1, True)
            line = QFontMetricsF(bold).height()
            if (QFontMetricsF(bold).horizontalAdvance(self.name) > beside.width()
                    or not _whole(self.why, sized(base, -1), beside.width(),
                                  beside.height() - line)) and self._hero is not None:
                line = 0.0  # the picture says who it is
            font, high = fitted(
                self.why, lambda p: sized(base, p - base.pointSizeF()), base.pointSizeF() + 0.5,
                LEAST_POINTS, beside.width(), beside.height() - line, 4)
            beside.setTop(box.center().y() - (line + high) / 2)
            if line:
                write(painter, beside, self.name, bold, ink)
                beside.setTop(beside.top() + line)
            beside.setHeight(high)
            _put(painter, beside, self.why, font, colour("muted"), Qt.AlignmentFlag.AlignLeft)
        painter.setOpacity(1)
        self._paint_marks(painter, face, box)

    def _paint_marks(self, painter: QPainter, face: QRectF, box: QRectF) -> None:
        """The line through a banned hero, and the shield of the one who cannot be banned."""
        side = face.height()
        if self.name and (self.banned or self.kind is Kind.PRE_BAN) and face.width():
            pen = QPen(colour("danger", 220), 2.6 if self.kind is Kind.PICK else 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            cut = face.adjusted(side * 0.16, side * 0.16, -side * 0.16, -side * 0.16)
            painter.drawLine(cut.bottomLeft(), cut.topRight())
        if self.protected and self.kind is Kind.PICK:
            size = max(13.0, min(20.0, side * 0.28))
            right = face.right() if self._hero is not None else box.right()
            spot = QRectF(right - size - 2, (face if self.talks and self.name else box).top() + 2,
                          size, size)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(colour("window", 210))
            painter.drawEllipse(spot.adjusted(-1, -1, 1, 1))
            icons.draw(painter, "shield", spot.adjusted(1, 1, -1, -1), colour("accent"), 2.4)

    def _paint_edge(self, painter: QPainter, shape, own) -> None:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        edge = mix(colour("border"), colour("secondary"),
                   max(self._hover.value, float(self.hasFocus())))
        painter.setPen(QPen(own if self.due else edge, 2 if self.due or self.hasFocus() else 1))
        painter.drawPath(shape)

    def _name_fits(self, width: float, height: float) -> bool:
        """The whole name or none: the picture alone says more than half a word."""
        metrics = QFontMetricsF(sized(self.font(), LEAST_POINTS - self.font().pointSizeF(), True))
        lines = wrapped(self.name, metrics, width)
        return lines is not None and len(lines) <= 3 and len(lines) * metrics.height() <= height

    def _write_name(self, painter: QPainter, box: QRectF, ink) -> None:
        base = self.font()
        font, high = fitted(self.name, lambda points: sized(base, points - base.pointSizeF(), True),
                            base.pointSizeF() + 0.5, LEAST_POINTS, box.width(), box.height(), 3)
        box.setTop(box.center().y() - high / 2)
        box.setHeight(high)
        _put(painter, box, self.name, font, ink, Qt.AlignmentFlag.AlignLeft)


class Guess(QAbstractButton):
    """One quiet line beside THEM: how their team seems to want to win. A tap says why."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._hover = Blend(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.hide()

    def say(self, text: str) -> None:
        self.setText(text)
        self.setAccessibleName(f"{text}. Why?" if text else "")
        self.setToolTip(f"{text}. Tap to see why." if text else "")
        self.setVisible(bool(text))
        self.update()

    def width_for(self) -> int:
        metrics = QFontMetricsF(self.font())
        return round(metrics.horizontalAdvance(self.text()) + metrics.height() + 14)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box, line = QRectF(self.rect()), QFontMetricsF(self.font()).height()
        ink = mix(colour("opponent"), colour("text"), self._hover.value)
        words = box.adjusted(4, (box.height() - line) / 2, -line - 6, 0)
        write(painter, words, self.text(), self.font(), ink)
        end = min(words.right(), words.left() + QFontMetricsF(self.font()).horizontalAdvance(
            self.text()))
        icons.draw(painter, "question", QRectF(end + 5, box.center().y() - line / 2 + 1,
                                               line - 2, line - 2), ink)
        if self.hasFocus():
            painter.setPen(QPen(colour("secondary"), 1.6))
            painter.drawPath(rounded(box.adjusted(1, 1, -1, -1), 6))


class TeamRow(QWidget):
    """One side in a slim row: its two pre-bans, small, and its five picks.

    Where there is room, YOU or THEM stands above the heroes, and every hero has its reason.
    Which of these forms it has depends on the window alone, so that no step moves anything.
    """

    wanted = Signal(object, object, int)  # Kind, Side, number: correct this one
    asked = Signal()  # why their team is thought to want to win like this

    TALKS_FROM = 140  # width of a hero's place from which a reason can be read there

    def __init__(self, side: Side, pictures: HeroPictures) -> None:
        super().__init__()
        self._side, self._pictures = side, pictures
        self.picks: list[Face] = []
        self.pre_bans: list[Face] = []
        self.headed = False  # the title above the heroes instead of before them
        self.talks = False
        self._points = 15.0  # of the title
        self.guess = Guess(self)
        self.guess.clicked.connect(self.asked)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Your team" if side is Side.MINE else "The opponent's team")

    def minimumSizeHint(self) -> QSize:
        return QSize(280, self.height())

    def set_form(self, row: int, headed: bool, talks: bool, points: float) -> None:
        """`row`: the height of the heroes. With `talks` the reasons stand below them, if
        the places are wide enough. `points`: the size of the title."""
        self.headed, self.talks, self._points = headed, talks, points
        self.guess.setFont(sized(self.font(), 0 if points < 13 else 1))
        self.setFixedHeight(row + self._head())
        self._place()
        self.update()

    def _fit_count(self, faces: list[Face], kind: Kind, count: int) -> None:
        while len(faces) < count:
            face = Face(self._side, kind, len(faces), self._pictures)
            face.setParent(self)
            face.clicked.connect(lambda _=False, f=face: self.wanted.emit(f.kind, f.side, f.number))
            face.show()
            faces.append(face)
        while len(faces) > count:
            face = faces.pop()
            face.hide()
            face.deleteLater()

    def show_team(self, draft: Draft, hero: Callable[[str], Hero | None],
                  name: Callable[[str], str], due: tuple[Kind, int] | None,
                  why: Mapping[str, str] | None = None) -> None:
        """`due`: the kind and number of the place the next hero goes to, if it is here.
        `why`: for each hero, as far as it is known, why it was taken or banned."""
        side, why = self._side, why or {}
        allowed = draft.rules.pre_bans(draft.league).value or 0
        entered = draft.chosen(Kind.PRE_BAN, side)
        self._fit_count(self.pre_bans, Kind.PRE_BAN, max(allowed, len(entered)))
        self._fit_count(self.picks, Kind.PICK, draft.rules.team_size)
        banned = draft.chosen(Kind.FINAL_BAN, side.other)
        protected = draft.rules["protected_picks"].value or []
        for faces, heroes in ((self.pre_bans, entered), (self.picks, draft.picks(side))):
            for face in faces:
                who = heroes[face.number] if face.number < len(heroes) else None
                pick = face.kind is Kind.PICK
                face.show_place(
                    hero(who) if who else None, name(who) if who else "",
                    banned=pick and who in banned,
                    protected=pick and face.number + 1 in protected,
                    due=due == (face.kind, face.number), why=why.get(who, ""))
        self._place()

    def show_guess(self, text: str) -> None:
        self.guess.say(text if self.headed else "")
        self._place()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place()

    def _word(self) -> str:
        return "YOU" if self._side is Side.MINE else "THEM"

    def _head(self) -> int:
        """Room for the title and for the line beside it, also with large text."""
        fonts = self._title_font(), self.guess.font()
        return round(max(QFontMetricsF(font).height() for font in fonts)) + 1 if self.headed else 0

    def _place(self) -> None:
        head = self._head()
        high, gap = self.height() - head, 5 if self.width() < 700 else 7
        x = 9 if self.headed else self._title_width()
        self.guess.setGeometry(self._title_width() + 6, 0, max(0, min(
            self.guess.width_for(), self.width() - self._title_width() - 8)), max(1, head))
        # With reasons the pre-bans stand one above the other, as wide as a pick.
        above = self.talks and len(self.pre_bans) == 2
        each = (self.width() - x - gap * len(self.picks)) // (len(self.picks) + 1)
        talks = above and each >= self.TALKS_FROM
        for face in (*self.pre_bans, *self.picks):
            face.talks = talks
        if talks:
            half = (high - 4) // 2
            for face in self.pre_bans:
                face.setGeometry(x, head + face.number * (high - half), each, half)
            x += each + gap
        else:
            small = round(min(high, 50 if self.width() < 900 else 62))
            for face in self.pre_bans:
                face.setGeometry(x, head + (high - small) // 2, small, small)
                x += small + 4
            x += 8 if self.pre_bans else 0
            each = (self.width() - x - gap * (len(self.picks) - 1)) // max(1, len(self.picks))
        for face in self.picks:
            face.setGeometry(x, head, each, high)
            x += each + gap

    def _title_font(self) -> QFont:
        return title_font(self._points)

    def _title_width(self) -> int:
        """The same for both, so that the two rows stand exactly below each other."""
        metrics = QFontMetricsF(self._title_font())
        return round(max(metrics.horizontalAdvance(word) for word in ("YOU", "THEM"))) + 14

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        ink = colour(SIDE_COLOUR[self._side])
        painter.fillRect(QRectF(0, 4, 3, self.height() - 8), ink)
        painter.setPen(ink)
        painter.setFont(self._title_font())
        painter.drawText(QRectF(8, 0, self._title_width(), self._head() or self.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._word())


# Heroes to choose from


@dataclass(frozen=True)
class Option:
    """One hero the player can tap."""

    hero_id: str
    hero: Hero | None
    name: str
    words: str = ""  # the one reason, in plain words
    tag: str = ""  # what this one is: "Best pick for Control", or its number
    marks: tuple[str, ...] = ()  # THIRD and the like
    number: int = 0  # as a suggestion, for the keys; 0 if it is none
    shorter: tuple[str, ...] = ()  # the tag in fewer words, where it has less room

    def tag_in(self, base: QFont, most: float, width: float) -> tuple[str, QFont, float]:
        """The tag in as many words as there is room for on two lines, its font and height."""
        def font(points: float) -> QFont:
            return sized(base, points - base.pointSizeF(), True)

        for tag in (self.tag, *self.shorter):  # a little smaller first, then on two lines
            for lines, least in ((1, most - 1.5), (2, min(most, base.pointSizeF()))):
                chosen, high = fitted(tag, font, most, least, width, 999, lines)
                if _whole(tag, chosen, width, high):
                    return tag, chosen, high
        return tag, chosen, high


class LiveCard(QAbstractButton):
    """A large picture, the name and one reason. A tap enters the hero."""

    asked = Signal()

    def __init__(self, pictures: HeroPictures, art: ArtLoader, parent: QWidget) -> None:
        super().__init__(parent)
        self._pictures, self._art = pictures, art
        self.option: Option | None = None
        self.large = False
        self._cache: dict = {}
        self._hover, self._down = Blend(self), Blend(self, ms=70)
        self._come = Blend(self, ms=STEP_MS, value=1)
        self.pressed.connect(lambda: self._down.to(1))
        self.released.connect(lambda: self._down.to(0))
        art.ready.connect(self._art_ready)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.why = Button(icon("question"), "", self, objectName="tool")
        self.why.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.why.setFixedSize(38, 38)
        self.why.setIconSize(QSize(24, 24))
        self.why.clicked.connect(self.asked)

    def show_option(self, option: Option | None) -> None:
        if option == self.option:
            return
        if option is not None and (self.option is None or option.hero_id != self.option.hero_id):
            self._cache.clear()
            self._come.restart()
        self.option = option
        self.setVisible(option is not None)
        if option is not None:
            said = [f"{option.tag}: {option.name}" if option.tag else option.name,
                    option.words, *option.marks]
            self.setAccessibleName(". ".join(part.rstrip(".") for part in said if part))
            key = f" (Alt+{option.number})" if option.number else ""
            self.setToolTip(f"Tap to enter {option.name}{key}")
            self.why.setVisible(bool(option.number))
            self.why.setAccessibleName(f"Why {option.name}?")
            self.why.setToolTip(f"Why {option.name}?"
                                + (f" (Ctrl+{option.number})" if option.number else ""))
        self.update()

    def _art_ready(self, hero_id: str) -> None:
        if self.option is not None and self.option.hero_id == hero_id:
            self.update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._cache.clear()
        self.why.move(self.width() - self.why.width() - 5, 5)

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
        elif event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Left, Qt.Key.Key_Down, Qt.Key.Key_Right):
            self.parentWidget().step(
                -1 if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Left) else 1)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        if self.option is None:
            return
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        hover = self._hover.value
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS)
        ground = QLinearGradient(box.topLeft(), box.bottomLeft())
        top = mix(colour("raised"), colour("hover"), hover)
        ground.setColorAt(0, mix(top, colour("accent"), 0.16 if self.large else 0.0))
        ground.setColorAt(1, colour("surface"))
        painter.fillPath(shape, ground)
        painter.save()
        painter.setClipPath(shape)
        painter.setOpacity(0.25 + 0.75 * self._come.value)
        painter.translate(0, self._down.value)
        if box.width() > 1.25 * box.height():
            self._paint_beside(painter, box)
        else:
            self._paint_below(painter, box)
        painter.restore()
        edge = colour("accent") if self.large else mix(
            colour("border_strong"), colour("accent"), hover)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(edge, (2 if self.large else 1) + 0.8 * hover))
        painter.drawPath(shape)
        if self.hasFocus():
            painter.setPen(QPen(colour("secondary"), 3))
            painter.drawPath(rounded(box.adjusted(3, 3, -3, -3), RADIUS - 3))

    def _figure(self, painter: QPainter, box: QRectF, share: float) -> None:
        hero = self.option.hero
        if hero is not None:
            paint_figure(painter, box, hero, self._art, self._pictures, share,
                         self.devicePixelRatioF(), self._cache)
        else:
            painter.fillRect(box, colour("raised"))

    def _paint_beside(self, painter: QPainter, box: QRectF) -> None:
        """The picture on the left, the words beside it."""
        wide = min(box.height() * 0.95, box.width() * 0.38)
        self._figure(painter, QRectF(box.left(), box.top(), wide, box.height()), 0.5)
        free = 44 if self.option.number else 6
        words = QRectF(box.left() + wide + 12, box.top() + 6, box.width() - wide - 20,
                       box.height() - 12)
        self._paint_words(painter, words, free, Qt.AlignmentFlag.AlignLeft)
        if self.option.tag and not self.large:
            self._pill(painter, QPointF(box.left() + 5, box.top() + 5), self.option.tag, wide)

    def _paint_below(self, painter: QPainter, box: QRectF) -> None:
        """The picture fills the card, the words stand on its darkened lower part."""
        words = min(box.height() * 0.56, 190 if self.large else 150)
        self._figure(painter, box.adjusted(0, 0, 0, -words * 0.55), 0.5)
        shade(painter, box, box.bottom() - words - 24)
        area = QRectF(box.left() + 8, box.bottom() - words, box.width() - 16, words - 6)
        self._paint_words(painter, area, 0, Qt.AlignmentFlag.AlignHCenter)
        if self.option.tag and not self.large:
            self._pill(painter, QPointF(box.left() + 7, box.top() + 7), self.option.tag,
                       box.width() - 60)

    def _paint_words(self, painter: QPainter, box: QRectF, free: float,
                     align: Qt.AlignmentFlag) -> None:
        """Tag, name, reason and marks. `free` is kept clear at the right for the "?"."""
        option, base = self.option, self.font()
        left = align is Qt.AlignmentFlag.AlignLeft
        scale = min(1.0 if self.large else 1.5, box.height() / (230 if self.large else 125))
        pieces = []  # text, font, colour, height, width
        if option.tag and self.large:
            wide = box.width() - free
            tag, font, high = option.tag_in(base, base.pointSizeF() + 3 * scale, wide)
            pieces.append((tag, font, "accent", high, wide))
        marks = " · ".join(option.marks)
        mark_font, mark_high = fitted(
            marks, lambda p: sized(base, p - base.pointSizeF(), True),
            min(base.pointSizeF() + 2, (14 if self.large else 11) * max(0.75, scale)),
            LEAST_POINTS, box.width(),
            box.height() * 0.3, 2) if marks else (base, 0)
        room = box.height() - sum(piece[3] for piece in pieces) - mark_high
        name_width = box.width() - (free if left and not pieces else 0)
        name_font, name_high = fitted(
            option.name, title_font, (28 if self.large else 15) * max(0.6, scale), 9,
            name_width, room * (0.5 if option.words else 1.0), 2)
        pieces.append((option.name, name_font, "text", name_high, name_width))
        if option.words:
            font, high = fitted(
                option.words, lambda p: sized(base, p - base.pointSizeF()),
                max((17 if self.large else 12) * scale, base.pointSizeF()), LEAST_POINTS,
                box.width(),
                room - name_high - 2, 4)
            pieces.append((option.words, font, "accent_hover" if self.large else "text", high,
                           box.width()))
        if marks:
            pieces.append((marks, mark_font, "accent_hover" if THIRD in option.marks else "muted",
                           mark_high, box.width()))
        spare = box.height() - sum(piece[3] for piece in pieces)
        between = max(0.0, min(12.0 if self.large else 3.0, spare / max(1, len(pieces))))
        total = sum(piece[3] for piece in pieces) + between * (len(pieces) - 1)
        y = box.top() + max(0.0, (box.height() - total) / 2)
        for text, font, ink, high, width in pieces:
            _put(painter, QRectF(box.left(), y, width, high), text, font, colour(ink), align)
            y += high + between

    def _pill(self, painter: QPainter, corner: QPointF, text: str, most: float) -> None:
        font = sized(self.font(), 0, True)
        metrics = QFontMetricsF(font)
        box = QRectF(corner, QSize(ceil(min(most, metrics.horizontalAdvance(text) + 18)),
                                   round(metrics.height() + 6)).toSizeF())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour("window", 235))
        painter.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        write(painter, box.adjusted(8, 3, -8, -3), text, font,
              colour("accent_hover"), align=Qt.AlignmentFlag.AlignHCenter)


class Board(QWidget):
    """Up to five heroes to tap: the first one large, or all of the same size."""

    chosen = Signal(object)  # an Option
    asked = Signal(int)  # the number of a suggestion

    MOST = 5

    def __init__(self, pictures: HeroPictures, art: ArtLoader) -> None:
        super().__init__()
        self.cards = [LiveCard(pictures, art, self) for _ in range(self.MOST)]
        for card in self.cards:
            card.clicked.connect(lambda _=False, c=card: self._take(c))
            card.asked.connect(lambda c=card: c.option and self.asked.emit(c.option.number))
            card.hide()
        self.options: tuple[Option, ...] = ()
        self.leads = False  # whether the first one is large
        self.word = ""  # above the others
        self._word_at = QRect()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _take(self, card: LiveCard) -> None:
        if card.option is not None:
            self.chosen.emit(card.option)

    def show_options(self, options: Iterable[Option], leads: bool, word: str = "") -> None:
        self.options = tuple(options)[:self.MOST]
        self.leads, self.word = leads and bool(self.options), word
        for place, card in enumerate(self.cards):
            card.large = self.leads and place == 0
            card.show_option(self.options[place] if place < len(self.options) else None)
        self.arrange()

    def step(self, way: int) -> None:
        """From one card to the next with the arrow keys."""
        shown = [card for card in self.cards if card.option is not None]
        here = next((n for n, card in enumerate(shown) if card.hasFocus()), None)
        if shown:
            place = 0 if here is None else (here + way) % len(shown)
            shown[place].setFocus(Qt.FocusReason.TabFocusReason)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.arrange()

    def height_for(self, width: int, room: int) -> int:
        """How high it would like to be. More than that makes nothing clearer."""
        count = len(self.options)
        if not count:
            return 0
        if width >= 1300:
            wanted = 440 if count > 4 else 600
        elif not self.leads:
            wanted = 1100
        elif count == 1:
            wanted = 400
        else:
            wanted = 880 if width >= 900 else 640
        return max(0, min(wanted, room))

    def _word_high(self) -> int:
        return round(QFontMetricsF(sized(self.font(), 1, True)).height()) + 8

    def arrange(self) -> None:
        wide, high, count = self.width(), self.height(), len(self.options)
        self._word_at = QRect()
        if not count:
            return
        area = QRect(0, 0, wide, high)
        rest = self.cards[:count]
        across = high < 0.62 * wide  # everything side by side
        if self.leads:
            lead, rest = rest[0], rest[1:]
            if not rest:
                lead.setGeometry(area)
                return
            word = self._word_high() if self.word else 0
            if across:
                own = round(wide * (0.36 if count > 3 else 0.5))
                lead.setGeometry(0, 0, own, high)
                area = QRect(own + GAP, 0, wide - own - GAP, high)
            else:
                own = round((high - word) * (0.5 if high > 500 else 0.44)) - GAP
                lead.setGeometry(0, 0, wide, own)
                area = QRect(0, own + 4, wide, high - own - 4)
            self._word_at = QRect(area.left() + 2, area.top(), area.width(), word)
            area.setTop(area.top() + word)
        # pictures in one row; two by two where they would become narrow strips
        columns = len(rest)
        if not self.leads and count == 4 and area.height() > 0.7 * area.width():
            columns = 2
        least = 170 if area.height() > 170 else 210
        while columns > 1 and (area.width() - GAP * (columns - 1)) / columns < least:
            columns = (columns + 1) // 2
        rows = (len(rest) + columns - 1) // columns
        for place, card in enumerate(rest):
            row, column = divmod(place, columns)
            left = area.left() + column * (area.width() + GAP) // columns
            right = area.left() + (column + 1) * (area.width() + GAP) // columns - GAP
            top = area.top() + row * (area.height() + GAP) // rows
            bottom = area.top() + (row + 1) * (area.height() + GAP) // rows - GAP
            card.setGeometry(left, top, right - left, bottom - top)

        self.update()

    def paintEvent(self, _event) -> None:
        if self._word_at.height() > 0 and self.word:
            write(QPainter(self), QRectF(self._word_at), self.word, sized(self.font(), 1, True),
                  colour("muted"))


class Band(QWidget):
    """The ground behind the step: gold for the player, purple for the opponent."""

    def __init__(self) -> None:
        super().__init__()
        self._side: Side | None = None
        self._share = Blend(self, ms=STEP_MS, value=0.5)

    def show_side(self, side: Side | None) -> None:
        self._side = side
        self._share.to({Side.MINE: 0.0, Side.THEIRS: 1.0}.get(side, 0.5))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        tone = mix(colour("accent"), colour("secondary"), self._share.value)
        if self._side is None:
            tone = colour("border_strong")
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = rounded(box, RADIUS)
        ground = QLinearGradient(box.topLeft(), box.topRight())
        ground.setColorAt(0, mix(colour("surface"), tone, 0.34))
        ground.setColorAt(1, mix(colour("surface"), tone, 0.08))
        painter.fillPath(shape, ground)
        painter.save()
        painter.setClipPath(shape)
        painter.fillRect(QRectF(box.left(), box.top(), 6, box.height()), tone)
        painter.restore()
        painter.setPen(QPen(mix(colour("border"), tone, 0.7), 1))
        painter.drawPath(shape)
