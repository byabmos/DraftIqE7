"""Home: "Ready to draft?" One gold button, what the draft rests on, the last drafts.

At most one reminder, and only things that can be done something about. Nothing is stored
here but the mode last played and which reminders were put away.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.coach.evidence import listed
from draftiqe7.coach.shape import STYLE_NAMES
from draftiqe7.asking import switch
from draftiqe7.db.arena import ArenaRepository
from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.db.mock_battles import standing
from draftiqe7.draft.practice import figures_of
from draftiqe7.draft.rules import RulesError, load_rules
from draftiqe7.draft.state import Draft, Side
from draftiqe7.models.hero import Hero
from draftiqe7.models.rta_stats import LEAGUES
from draftiqe7.roster import eligible_hero_ids
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui import icons
from draftiqe7.ui.art import ArtLoader, cutout, fade, soft_edges
from draftiqe7.ui.cards import sized, write
from draftiqe7.ui.controls import Button, colour, hexagon, kept, paint_focus
from draftiqe7.ui.everything import look
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.match import LINES, NAMES, Mode
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import LARGE_TEXT, TYPE, as_title, is_large, page_margin
from draftiqe7.ui.welcome import DONE, LEFT, SETTING, STEP, scrolled

log = logging.getLogger("draftiqe7")

LAST_MODE = "match_mode"  # what was played last; the gold button starts it
LEFT_DRAFT = "home_left_draft"  # the draft whose missing result is not asked for any more
LEFT_GUIDE = "home_left_guide"  # the unfinished guide is not mentioned any more
WIDEST = 1560
NARROW = 700  # the arrangement for half a window
FIGURES, LEAST_FIGURES, ASKED = 5, 3, 8
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()  # whatever Windows speaks
WEEKS_BACK = 8  # how far back an Arena result is looked for


def day_words(started: str, today: date) -> str:
    """"Today", "Yesterday" or the date."""
    try:
        day = datetime.strptime(started[:10], "%Y-%m-%d").date()
    except ValueError:
        return ""
    if day == today:
        return "Today"
    if day == today - timedelta(days=1):
        return "Yesterday"
    return f"{day.day} {MONTHS[day.month - 1]}" + (f" {day.year}" if day.year != today.year else "")


class StartButton(Button):
    """The one thing to do here: in large words, with what it starts below them."""

    def __init__(self, gold: bool = True) -> None:
        super().__init__("", objectName="primary" if gold else "")
        self.below = ""
        self.points = 20.0
        self._by_key = False  # the ring shows only for whoever came here by keyboard
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def say(self, words: str, below: str = "") -> None:
        self.setText(words)
        self.below = below
        self.setAccessibleName(f"{words}. {below}" if below else words)
        self.updateGeometry()
        self.update()

    def focusInEvent(self, event) -> None:
        self._by_key = event.reason() in (Qt.FocusReason.TabFocusReason,
                                          Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def hasFocus(self) -> bool:
        return super().hasFocus() and self._by_key

    def _fonts(self) -> tuple[QFont, QFont]:
        more = self.points - self.font().pointSizeF()
        return sized(self.font(), more, True), sized(self.font(), 0)

    def sizeHint(self) -> QSize:
        big, small = (QFontMetricsF(font) for font in self._fonts())
        wide = max(big.horizontalAdvance(self.text()), small.horizontalAdvance(self.below))
        high = big.height() + (small.height() if self.below else 0)
        return QSize(round(wide) + 72, max(64, round(high) + 26))

    def minimumSizeHint(self) -> QSize:
        return QSize(120, self.sizeHint().height())

    def _paint_label(self, painter: QPainter, box: QRectF, ink: QColor, _usable: bool) -> None:
        big, small = self._fonts()
        high = QFontMetricsF(big).height()
        below = QFontMetricsF(small).height() if self.below else 0
        top = box.center().y() - (high + below) / 2
        painter.setPen(ink)
        for font, words, y, tall in ((big, self.text(), top, high),
                                     (small, self.below, top + high, below)):
            if words:
                painter.setFont(font)
                painter.drawText(QRectF(box.left() + 8, y, box.width() - 16, tall),
                                 Qt.AlignmentFlag.AlignCenter, QFontMetricsF(font).elidedText(
                                     words, Qt.TextElideMode.ElideRight, box.width() - 16))

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.isAutoRepeat():
            self.click()
        else:
            super().keyPressEvent(event)


class Figures(QWidget):
    """Five heroes standing together, still. Nothing at all where there are no pictures."""

    def __init__(self, art: ArtLoader) -> None:
        super().__init__()
        self._art = art
        self._heroes: list[Hero] = []
        self._picture: QPixmap | None = None
        self._made_of: tuple = ()
        self._draw = QTimer(self, singleShot=True, interval=120)
        self._draw.timeout.connect(self._make)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        art.ready.connect(self._came)

    def show_heroes(self, heroes: list[Hero]) -> None:
        if heroes != self._heroes:
            self._heroes = heroes
            self._draw.start()

    def sizeHint(self) -> QSize:
        return QSize(200, self.minimumHeight())  # a layout that wraps words asks for this

    @property
    def standing(self) -> bool:
        """Whether there is anything to see."""
        return self._picture is not None

    def _came(self, hero_id: str) -> None:
        if any(hero.id == hero_id for hero in self._heroes):
            self._draw.start()  # the others are on their way: drawn once, not five times

    changed = Signal()  # there are figures now, or none any more

    def _make(self) -> None:
        there = [hero for hero in self._heroes if self._art.get(hero) is not None][:FIGURES]
        size, ratio = self.size(), self.devicePixelRatioF()
        now = tuple(hero.id for hero in there), size.width(), size.height(), ratio
        if now == self._made_of:
            return
        before = self.standing
        self._made_of = now
        enough = len(there) >= LEAST_FIGURES
        if enough and before and size.width() >= 200 and size.height() >= 90:
            self._picture = self._together(there, size, ratio)
        elif enough:
            self._picture = QPixmap(1, 1)  # there will be some, once there is a place
            self._picture.fill(Qt.GlobalColor.transparent)
            self._made_of = ()
        else:
            self._picture = None
        if self.standing != before:
            self.changed.emit()
            self._draw.start()
        self.update()

    def _together(self, heroes: list[Hero], size: QSize, ratio: float) -> QPixmap:
        """The first in the middle and in front, the others behind to both sides."""
        wide, high = size.width(), size.height()
        picture = QPixmap(size * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        places = {3: (0, 1, 2), 4: (0, 1, 2, 4), 5: (0, 1, 2, 3, 4)}[len(heroes)]
        step = wide / (6 if len(heroes) > 3 else 4.4)
        for place in sorted(places, key=lambda n: -((n + 1) // 2)):  # the outer ones first
            hero = heroes[places.index(place)]
            away = (place + 1) // 2
            side = -1 if place % 2 else 1
            tall = high * (1 - 0.07 * away)
            # Taller artwork than a card: from the head to below the chest.
            box = QSize(round(min(tall * 0.92, step * 2.1)), round(tall))
            artwork = self._art.get(hero)
            if artwork is None:
                continue
            figure = cutout(artwork, box, 0.56, ratio)
            if artwork.figure.width() >= artwork.image.width() - 2:  # a picture with a ground
                figure = fade(fade(figure, True), False)
            figure = soft_edges(figure)
            x = wide / 2 + side * away * step - box.width() / 2
            painter.setOpacity(1 - 0.12 * away)
            painter.drawPixmap(round(x), round(high - tall), figure)
        painter.setOpacity(1)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        ground = QLinearGradient(0, 0, 0, high)
        ground.setColorAt(0, QColor(0, 0, 0, 255))
        ground.setColorAt(0.55, QColor(0, 0, 0, 255))
        ground.setColorAt(1, QColor(0, 0, 0, 0))
        painter.fillRect(QRectF(0, 0, wide, high), ground)
        painter.end()
        return picture

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._draw.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._draw.start()

    def paintEvent(self, _event) -> None:
        if self._picture is None or self._picture.width() < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        wide = self._picture.width() / self._picture.devicePixelRatio()
        high = self._picture.height() / self._picture.devicePixelRatio()
        painter.drawPixmap(QRect(round((self.width() - wide) / 2), round(self.height() - high),
                                 round(wide), round(high)), self._picture)


@dataclass(frozen=True)
class Played:
    """One draft as it stands in the list."""

    stored: StoredDraft
    draft: Draft

    @property
    def mode(self) -> str:
        mock = self.draft.mock
        if mock is None:
            return ""
        return f"Mock Battle, Round {mock.number}" if mock.room.best_of > 1 else "Mock Battle"


RESULTS = {WON: ("Won", "done", "accent_hover"), LOST: ("Lost", "close", "danger_text"),
           None: ("No result", "question", "muted")}


def paint_place(painter: QPainter, box: QRectF, pictures: HeroPictures, hero: Hero | None,
                side: Side, banned: bool) -> None:
    """A hero in a team: a hexagon. One who was banned is grey, with a stripe across."""
    face = pictures.icon(hero) if hero is not None else None
    key = f"place:{face.cacheKey() if face else 0}:{side.value}:{banned:d}"

    def draw(paint: QPainter) -> None:
        whole = QRectF(0, 0, box.width(), box.height())
        shape = hexagon(whole.adjusted(1.5, 1.5, -1.5, -1.5))
        paint.fillPath(shape, mix(colour("surface"), colour(
            "accent" if side is Side.MINE else "secondary"), 0.14))
        paint.save()
        paint.setClipPath(shape)
        paint.setOpacity(0.35 if banned else 1)
        if face is not None:
            tall = round(whole.height())
            face.paint(paint, QRect(round((whole.width() - tall) / 2), 0, tall, tall))
        paint.setOpacity(1)
        if banned:
            paint.setPen(QPen(colour("danger"), max(2.0, whole.width() / 16)))
            paint.drawLine(whole.bottomLeft(), whole.topRight())
        paint.restore()
        paint.setPen(QPen(colour("border_strong") if banned else colour(
            "accent_deep" if side is Side.MINE else "notice_border"), 2))
        paint.drawPath(shape)

    painter.drawPixmap(box.topLeft(), kept(key, round(box.width()), round(box.height()),
                                           painter.device().devicePixelRatioF(), draw))


class DraftRow(QAbstractButton):
    """One earlier draft: how it ended, both teams, when. A tap opens it in My drafts."""

    def __init__(self, played: Played, pictures: HeroPictures, hero, name, today: date) -> None:
        super().__init__()
        self._played, self._pictures, self._hero = played, pictures, hero
        self._when = day_words(played.stored.started, today)
        self._word, self._emblem, self._ink = RESULTS[played.stored.result]
        self._teams = {side: [(one, one not in played.draft.lineup(side))
                              for one in played.draft.picks(side)] for side in Side}
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._hover = Blend(self)
        self._face = 40
        said = [f"{self._word}, {self._when}", played.mode]
        for side, whose in ((Side.MINE, "Your team"), (Side.THEIRS, "Opponent")):
            said.append(f"{whose}: " + (", ".join(
                name(one) + (" (banned)" if out else "") for one, out in self._teams[side])
                or "no picks"))
        said.append(played.stored.note)
        self.setAccessibleName(". ".join(filter(None, said)))
        self.setToolTip("\n".join(filter(None, said)))

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def _fonts(self) -> tuple[QFont, QFont]:
        return sized(self.font(), 1, True), sized(self.font(), 0)

    def _word_wide(self) -> float:
        """The same for every row, so that the teams stand below each other."""
        bold = QFontMetricsF(self._fonts()[0])
        return max(bold.horizontalAdvance(word) for word, _, _ in RESULTS.values()) + 48

    def _when_wide(self) -> float:
        plain = QFontMetricsF(self._fonts()[1])
        return max(plain.horizontalAdvance(word) for word in ("Yesterday", self._when)) + 8

    def fit(self, width: int, least: int, most: int) -> None:
        """Two lines where the faces have no room between the result and the day."""
        beside = (width - self._word_wide() - self._when_wide() - 56) / 10 - 4
        self._two = beside < least
        self._face = round(min(most, (width - 44) / 10 - 4 if self._two else beside))
        line = QFontMetricsF(self._fonts()[0]).height()
        tall = self._face * 1.155 + 18 + (line + 4 if self._two else 0)
        self.setFixedHeight(round(tall))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        if self._hover.value:
            painter.fillRect(self.rect(), colour("hover", round(110 * self._hover.value)))
        painter.setPen(QPen(colour("border"), 1))
        painter.drawLine(0, 0, self.width(), 0)
        bold, plain = self._fonts()
        line = QFontMetricsF(bold).height()
        high = self._face * 1.155
        words_y = 9 if self._two else (self.height() - line) / 2
        teams_y = 9 + line + 4 if self._two else (self.height() - high) / 2
        icons.draw(painter, self._emblem, QRectF(2, words_y + (line - 20) / 2, 20, 20),
                   colour(self._ink), 2)
        write(painter, QRectF(30, words_y, self.width() * 0.5, line), self._word, bold,
              colour(self._ink))
        when = self._when_wide()
        painter.setFont(plain)
        painter.setPen(colour("muted"))
        painter.drawText(QRectF(self.width() - when - 2, words_y, when, line),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._when)
        x = 0.0 if self._two else self._word_wide()
        for side in Side:
            for hero, out in self._teams[side]:
                paint_place(painter, QRectF(round(x), round(teams_y), self._face, round(high)),
                            self._pictures, self._hero(hero), side, out)
                x += self._face + 4
            if side is Side.MINE:
                x += (5 - len(self._teams[side])) * (self._face + 4)
                painter.setFont(plain)
                painter.setPen(colour("muted"))
                painter.drawText(QRectF(x, teams_y, 40, high), Qt.AlignmentFlag.AlignCenter, "vs")
                x += 44
        x += (5 - len(self._teams[Side.THEIRS])) * (self._face + 4) + 16
        beside = self._played.stored.note or self._played.mode
        room = self.width() - when - 20 - x
        if beside and not self._two and room > 90:
            text = QFontMetricsF(plain).elidedText(beside, Qt.TextElideMode.ElideRight, room)
            painter.setFont(plain)
            painter.setPen(colour("text"))
            painter.drawText(QRectF(x, 0, room, self.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        if self.hasFocus():
            paint_focus(painter, QRectF(self.rect()), 6)


class Reminder(QFrame):
    """The one thing that waits for an answer."""

    def __init__(self) -> None:
        super().__init__(objectName="reminder")
        self.what = ""
        self.title, self.words = wrapped(name="reminderTitle"), wrapped(name="muted")
        said = QVBoxLayout()
        said.setSpacing(2)
        said.addWidget(self.title)
        said.addWidget(self.words)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(8)
        self._row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._row.setContentsMargins(18, 12, 12, 12)
        self._row.setSpacing(12)
        self._row.addLayout(said, 1)
        self._row.addLayout(self.buttons)

    def show_this(self, what: str, title: str, words: str,
                  answers: tuple[tuple[str, Callable[[], None]], ...],
                  away: Callable[[], None] | None) -> None:
        """`away`: puts it away for good; without it the matter itself has to be settled."""
        if (what, title, words) != (self.what, self.title.text(), self.words.text()):
            self.what = what
            self.title.setText(title)
            self.words.setText(words)
            self.words.setVisible(bool(words))
            while self.buttons.count():
                item = self.buttons.takeAt(0)
                if item.widget() is not None:
                    item.widget().hide()
                    item.widget().deleteLater()
            self.buttons.addStretch(1)
            for text, act in answers:
                button = Button(text)
                button.setMinimumWidth(88)
                button.clicked.connect(lambda _=False, a=act: a())
                self.buttons.addWidget(button)
            if away is not None:
                close = Button(icon("close", "muted"), "", objectName="tool")
                close.setToolTip("Do not ask again")
                close.setAccessibleName("Do not ask again")
                close.clicked.connect(lambda _=False: away())
                self.buttons.addWidget(close)
        self.show()

    def fit(self, narrow: bool) -> None:
        self._row.setDirection(QBoxLayout.Direction.TopToBottom if narrow
                               else QBoxLayout.Direction.LeftToRight)


@dataclass(frozen=True)
class Seen:
    """What Home reads of a profile."""

    ready: int
    owned: int
    history: tuple[StoredDraft, ...]


LEFT_FILE = "home_left_file"  # the one reminder about the file with everything was seen
ENOUGH_SAID = 3  # drafts with answers


class HomePage(QWidget):
    """`window` is the main window, for what it holds; see ui/main_window.py."""

    play = Signal(object)  # a Mode
    heroes_wanted = Signal()
    history_wanted = Signal(object)  # the number of a draft to show there, or None
    updates_wanted = Signal()
    guide_wanted = Signal()

    def __init__(self, window) -> None:
        super().__init__()
        self._window = window
        self._drafts = DraftRepository(window._connection)
        self._arena = ArenaRepository(window._connection)
        self._pictures: HeroPictures = window.pictures
        self._heroes = {hero.id: hero for hero in window.catalog.heroes}
        self._known = load_rules()
        self._profile_id: int | None = None
        self._seen = Seen(0, 0, ())
        self.today = date.today  # tests give another one
        self.asking = False  # which mode, instead of the one gold button
        self.rows: list[DraftRow] = []
        self._form: tuple = ()
        self.setAccessibleName("Home")

        self.title = QLabel("Ready to draft?")
        self.start_button = StartButton()
        self.start_button.clicked.connect(self._start)
        self.others: dict[Mode, Button] = {}
        for mode in Mode:
            button = Button()
            button.clicked.connect(lambda _=False, m=mode: self._choose(m))
            self.others[mode] = button
        self._others = row_of(*self.others.values())
        self.choices: dict[Mode, StartButton] = {}
        self._choices = QWidget()
        self._choosing = QVBoxLayout(self._choices)
        self._choosing.setContentsMargins(0, 0, 0, 0)
        self._choosing.setSpacing(8)
        for mode in Mode:
            button = StartButton(gold=mode is Mode.WORLD_ARENA)
            button.say(NAMES[mode], LINES[mode])
            button.clicked.connect(lambda _=False, m=mode: self._choose(m))
            self.choices[mode] = button
            self._choosing.addWidget(button)
        self.ready_button = Button(objectName="link")
        self.ready_button.setToolTip("Which heroes are ready. Tap to change it")
        self.ready_button.clicked.connect(self.heroes_wanted)
        self.league_button = Button(objectName="link")
        self.league_button.setToolTip("The league you play in. Tap to change it")
        self.league_button.clicked.connect(lambda: self._open(
            self.league_menu(), self.league_button))
        self.style_button = Button(objectName="link")
        self.style_button.setToolTip("How you like to win. Tap to change it")
        self.style_button.clicked.connect(lambda: self._open(
            window.draft_page.live.style_menu(), self.style_button))
        self._facts = row_of(self.ready_button, self.league_button, self.style_button, gap=22)

        self.figures = Figures(window.art)
        self.figures.changed.connect(self._arrange)
        self._words = QWidget()
        words = QVBoxLayout(self._words)
        words.setContentsMargins(0, 0, 0, 0)
        words.setSpacing(14)
        words.addStretch(1)
        for part in (self.title, self.start_button, self._choices, self._others, self._facts):
            words.addWidget(part)
        words.addStretch(1)
        self._top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._top.setSpacing(16)
        self._top.addWidget(self._words, 1)
        self._top.addWidget(self.figures, 1)

        self.reminder = Reminder()
        self.reminder.hide()
        self._news: tuple[str, Callable[[], object]] | None = None
        self.news = Button(icon("info", "secondary"), "", objectName="link")
        self.news.clicked.connect(lambda: self._news and self._news[1]())
        self.news.hide()
        self.last = QWidget()
        head = QHBoxLayout()
        head.addWidget(QLabel("Your last drafts", objectName="sectionTitle"), 1)
        self.all_button = Button(objectName="link")
        self.all_button.clicked.connect(lambda: self.history_wanted.emit(None))
        head.addWidget(self.all_button)
        last = QVBoxLayout(self.last)
        last.setContentsMargins(0, 0, 0, 0)
        last.setSpacing(0)
        last.addLayout(head)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        last.addLayout(self._rows)
        self.send_button = Button(icon("report"), "", objectName="link")
        self.send_button.setToolTip("Makes one file. You read it first; the app sends nothing")
        self.send_button.clicked.connect(window.save_everything)
        self.send_button.hide()
        self.elsewhere = wrapped(name="muted")  # the results of Arena and Mock Battle

        self._column = QWidget()
        self._column.setMaximumWidth(WIDEST)
        column = QVBoxLayout(self._column)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(16)
        column.addLayout(self._top)
        self._handing_on = row_of(self.send_button)
        for part in (self.reminder, self.news, self.last, self._handing_on, self.elsewhere):
            column.addWidget(part)
        column.addStretch(1)
        body = QWidget()
        self._outer = QHBoxLayout(body)
        self._outer.addStretch(1)
        self._outer.addWidget(self._column, 1000)
        self._outer.addStretch(1)
        self.area = scrolled(body)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 0)
        whole.addWidget(self.area)

    # What the player does

    @property
    def mode(self) -> Mode | None:
        """What was played last, or None before the first time."""
        try:
            return Mode(self._window.settings.get(LAST_MODE))
        except (sqlite3.Error, ValueError, TypeError):
            return None

    def _start(self) -> None:
        mode = self._first()
        if mode is None:
            self.asking = True
            self.refresh()
            self.choices[Mode.WORLD_ARENA].setFocus()
        else:
            self._choose(mode)

    def _first(self) -> Mode | None:
        """What the gold button leads to: what is open comes before what is new."""
        mode, match = self.mode, self._window.match
        if mode is not None and match.open_in(mode):
            return mode
        return next((one for one in Mode if match.open_in(one)), mode)

    def _choose(self, mode: Mode) -> None:
        save_quietly(lambda: self._window.settings.set(LAST_MODE, mode.value))
        self.asking = False
        self.play.emit(mode)

    def start(self) -> None:
        """The gold button of the other pages. The first time it leads here, to the question."""
        self._start()

    def _open(self, menu: QMenu, button: Button) -> None:
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))
        menu.deleteLater()
        self.refresh()

    def league_menu(self) -> QMenu:
        menu = QMenu(self)
        now, box = self._league(), self._window.draft_page.league  # which stores it
        for league in (*LEAGUES, None):
            place = box.findData(league)
            if place < 0:
                continue
            action = menu.addAction("I don't know" if league is None else league.capitalize())
            action.setCheckable(True)
            action.setChecked(league == now)
            action.triggered.connect(lambda _=False, at=place: box.setCurrentIndex(at))
        return menu

    def set_news(self, text: str, open: Callable[[], object]) -> None:
        """One line of news and what a tap on it opens. An empty text takes it away."""
        self._news = (text, open) if text else None
        self.news.setText(text)
        self.news.setAccessibleName(f"News: {text}")
        self.news.setVisible(bool(text))

    # Showing it

    def state(self) -> object:
        """For the page that takes this one's place with new hero data."""
        return self._news

    def restore(self, state: object) -> None:
        if state is not None:
            self.set_news(*state)

    def load(self, profile_id: int) -> Seen:
        repo = self._window._repo
        roster, profile = repo.roster(profile_id), repo.get(profile_id)
        ready = eligible_hero_ids(roster, self._heroes, include_built=profile.include_built)
        return Seen(len(ready), len(roster), tuple(self._drafts.history(profile_id)))

    def show_profile(self, profile_id: int, loaded: Seen | None = None) -> None:
        self._profile_id = profile_id
        self._seen = loaded or self.load(profile_id)
        self._render()

    def refresh(self) -> None:
        if self._profile_id is None:
            return
        try:
            self.show_profile(self._profile_id)
        except (sqlite3.Error, ValueError):
            log.warning("Home could not be read", exc_info=True)

    def _read(self, stored: StoredDraft) -> Played | None:
        try:
            return Played(stored, Draft.read(stored.record, self._known))
        except (ValueError, RulesError):
            return None  # My drafts says so; here it is only left out

    def _render(self) -> None:
        match, page, seen = self._window.match, self._window.draft_page, self._seen
        first = self._first()
        self.start_button.setVisible(not self.asking)
        self._choices.setVisible(self.asking)
        self._others.setVisible(not self.asking and first is not None)
        self.title.setText("What do you play?" if self.asking else "Ready to draft?")
        if first is None:
            self.start_button.say("Start", "World Arena, Arena, Mock Battle or Practice")
        else:
            self.start_button.say(match.words(first), NAMES[first])
        for mode, button in self.others.items():
            open_ = match.open_in(mode)
            button.setText(open_ or NAMES[mode])
            button.setAccessibleName(match.words(mode) if open_ else f"Play {NAMES[mode]}")
            button.setToolTip(LINES[mode])
            button.setVisible(mode is not first)

        self.ready_button.setText(
            f"{seen.ready} {'hero' if seen.ready == 1 else 'heroes'} ready")
        league = self._league()
        self.league_button.setText(league.capitalize() if league else "Which league?")
        styles = [name for style, name in STYLE_NAMES.items() if style in page.playstyles]
        self.style_button.setText(
            " + ".join((styles[0], f"{len(styles) - 1} more")) if len(styles) > 2 else
            ", ".join(styles) or "Which playstyle?")
        self.style_button.setAccessibleName(f"Playstyle: {', '.join(styles) or 'none chosen'}")
        self._offer_file()
        self._remind()
        self._show_last()
        self._show_elsewhere()
        self.figures.show_heroes(self._best_known())
        self._arrange()

    def _league(self) -> str | None:
        try:
            return load_rank(self._window.settings, self._profile_id).current
        except sqlite3.Error:
            return None

    def _best_known(self) -> list[Hero]:
        """Those picked most in the player's league, or else by the top players."""
        try:
            bracket = load_rank(self._window.settings, self._profile_id).bracket
        except sqlite3.Error:
            bracket = None
        often = figures_of(self._window.stats_book, bracket).pick
        names = sorted(often, key=lambda hero: -often[hero])
        return [self._heroes[hero] for hero in names if hero in self._heroes][:ASKED]

    # The one reminder

    def _remind(self) -> None:
        """The first of these that holds. None while the window itself says something."""
        for one in (() if self._window.speaking else (
                self._result_missing, self._nobody_ready, self._not_updated,
                self._guide_unfinished, self._much_was_said)):
            if one():
                return
        self.reminder.hide()
        self.reminder.what = ""

    def _result_missing(self) -> bool:
        page = self._window.draft_page
        own, result = page.own_draft
        if own.finished and result is None:
            self._ask_result(own, "", lambda won: self._answer_open(won), None)
            return True
        if own.actions or not self._seen.history:
            return False
        played = self._read(self._seen.history[0])
        if (played is None or played.stored.result is not None or not played.draft.finished
                or self._put_away(LEFT_DRAFT) == str(played.stored.id)):
            return False
        self._ask_result(
            played.draft, day_words(played.stored.started, self.today()).lower(),
            lambda won: self._answer(played.stored, won),
            lambda: self._put(LEFT_DRAFT, str(played.stored.id)))
        return True

    def _ask_result(self, draft: Draft, when: str, answer, away) -> None:
        named = [self._window.draft_page._name(hero) for hero in draft.lineup(Side.THEIRS)[:2]]
        words = ", ".join(filter(None, (f"Against {listed(named)}" if named else "", when)))
        self.reminder.show_this(
            "result", "How did your last draft end?", words,
            (("Won", lambda: answer(WON)), ("Lost", lambda: answer(LOST))), away)

    def _answer_open(self, result: str) -> None:
        """The draft is still on its page: this ends it there."""
        page = self._window.draft_page
        page.practice.stop(follow=False)
        page._set_result(result)
        if page.questions():  # they stand there, one at a time, and can be skipped
            self.play.emit(Mode.MOCK_BATTLE if page.draft.mock else Mode.WORLD_ARENA)
            return
        page.end_draft()
        self.refresh()

    def _answer(self, stored: StoredDraft, result: str) -> None:
        save(self, lambda: self._drafts.describe(
            self._profile_id, stored.id, result, stored.note))
        self._window.mock_page.refresh()
        self.refresh()

    def _nobody_ready(self) -> bool:
        if self._seen.ready or not self._heroes:
            return False
        self.reminder.show_this(
            "heroes", "Which heroes do you have?" if not self._seen.owned else
            "None of your heroes is ready", "Only Ready heroes are suggested.",
            (("Choose heroes", self.heroes_wanted.emit),), None)
        return True

    def _not_updated(self) -> bool:
        updates = self._window.updates
        failing = [channel.name for channel in updates.channels
                   if updates.of(channel).problem] if updates is not None else []
        if not failing:
            return False
        self.reminder.show_this("update", "Not everything is up to date", f"{listed(failing)}.",
                                (("Show me", self.updates_wanted.emit),), None)
        return True

    def _guide_unfinished(self) -> bool:
        settings = self._window.settings
        try:
            step = settings.get(STEP)
            if (self._window.care is None or settings.get(SETTING) != LEFT or step in (None, DONE)
                    or settings.get(LEFT_GUIDE)):
                return False
        except sqlite3.Error:
            return False
        self.reminder.show_this("guide", "The startup guide is not finished", "",
                                (("Go on", self.guide_wanted.emit),),
                                lambda: self._put(LEFT_GUIDE, "1"))
        return True

    def _offer_file(self) -> None:
        """The way to one file with all drafts and answers, while there is something new."""
        self._handed = look(self._window) if self._window._asking(switch.is_on) else None
        found = self._handed
        self.send_button.setVisible(bool(found))
        self._handing_on.setVisible(bool(found))
        if found:
            many = len(found.played)
            self.send_button.setText("Send my drafts and answers" + (f" ({many})" if many else ""))
            self.send_button.setAccessibleName(self.send_button.text())

    def _much_was_said(self) -> bool:
        """Once, when there are answers about three drafts that nobody else has seen."""
        found = self._handed
        if not found or found.answered < ENOUGH_SAID or self._put_away(LEFT_FILE):
            return False
        self.reminder.show_this(
            "file", f"You have said something about {found.answered} drafts",
            "Make one file of it and hand it on. The app sends nothing.",
            (("Send my drafts and answers", self._window.save_everything),),
            lambda: self._put(LEFT_FILE, "1"))
        return True

    def _put_away(self, key: str) -> str | None:
        try:
            return self._window.settings.get(key)
        except sqlite3.Error:
            return None

    def _put(self, key: str, value: str) -> None:
        save_quietly(lambda: self._window.settings.set(key, value))
        self._remind()

    # The last drafts

    def _most(self) -> int:
        """How many there is room for without scrolling far."""
        high = self.height()
        return 3 if high < 1100 else 4 if high < 1400 else 6

    def _show_last(self) -> None:
        most, found = self._most(), []
        for stored in self._seen.history[:20]:
            played = self._read(stored)
            if played is not None and any(map(played.draft.picks, Side)):
                found.append(played)
            if len(found) == most:
                break
        many = len(self._seen.history)
        self.last.setVisible(bool(many))
        self.all_button.setText(f"All {many}")
        self.all_button.setAccessibleName(f"My drafts: all {many}")
        page = self._window.draft_page
        while self._rows.count():
            old = self._rows.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.rows = [DraftRow(one, self._pictures, self._heroes.get, page._name, self.today())
                     for one in found]
        for row in self.rows:
            row.clicked.connect(lambda _=False, n=row._played.stored.id:
                                self.history_wanted.emit(n))
            self._rows.addWidget(row)
        self._form = ()

    def _show_elsewhere(self) -> None:
        """What was won and lost in the Arena and the last Mock Battle, if there is any."""
        said = []
        try:
            for back in range(WEEKS_BACK):
                day = self.today() - timedelta(days=7 * back)
                won, lost = self._arena.attacks(self._profile_id, day)
                if won or lost:
                    when = ("this week" if not back else "last week" if back == 1 else
                            f"{back} weeks ago")
                    said.append(f"Arena, {when}: {won} won, {lost} lost")
                    break
            for stored in self._seen.history[:20]:
                played = self._read(stored) if '"mock"' in stored.record else None
                if played is not None and played.draft.mock is not None:
                    mock = played.draft.mock
                    now = standing(mock.match, mock.room, self._seen.history, self._known).next
                    said.append("Mock Battle, {}: You {} : {} {}".format(
                        day_words(stored.started, self.today()), *now.score, mock.room.opponent))
                    break
        except sqlite3.Error:
            log.warning("The results of Arena and Mock Battle could not be read", exc_info=True)
        self.elsewhere.setText("\n".join(said))
        self.elsewhere.setVisible(bool(said))

    # Shape

    def _arrange(self) -> None:
        """Upright the heroes stand above the words, in a wide window beside them."""
        wide, high = self.width(), self.height()
        upright, narrow = high > wide * 1.05, wide < NARROW
        margin = page_margin(wide)
        seen = self.figures.standing and high >= 420
        now = wide, high, seen, self.asking, len(self.rows), self.font().pointSizeF()
        if now == self._form:
            return
        self._form = now
        large = is_large(wide, high)
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        self._outer.setContentsMargins(margin, 32 if high >= 900 else 14, margin, 16)
        column = min(wide - 2 * margin - 8, WIDEST)
        tall = high >= 900
        points = TYPE["page"] if tall and not narrow else 34 if not narrow and high >= 760 else 28
        as_title(self.title, points)
        centred = upright or not seen
        self.title.setAlignment(Qt.AlignmentFlag.AlignHCenter if centred
                                else Qt.AlignmentFlag.AlignLeft)
        for row in (self._others, self._facts):
            row.layout().set_centred(centred)
        big = 26 if tall else 20
        self.start_button.points = big
        self.start_button.setFixedHeight(100 if tall else 84 if high >= 700 else 76)
        for button in self.choices.values():
            button.points = 15 if high < 900 else 18
            button.updateGeometry()
        layout = self._words.layout()
        for part in (self.start_button, self._choices):
            part.setMaximumWidth(min(620 if self.asking else 520, column))
            layout.setAlignment(part, Qt.AlignmentFlag.AlignHCenter if centred
                                else Qt.AlignmentFlag(0))
            part.setMinimumWidth(min(480 if centred else 340, column))
        self.figures.setVisible(seen)
        self._top.setDirection(QBoxLayout.Direction.TopToBottom if upright
                               else QBoxLayout.Direction.LeftToRight)
        first = self.figures if upright else self._words
        if self._top.itemAt(0).widget() is not first:
            self._top.removeWidget(first)
            self._top.insertWidget(0, first)
        if upright:
            self.figures.setFixedHeight(round(min(high * 0.33, column * 0.62)))
            self._words.setMinimumHeight(0)
        else:
            stage = round(max(270, min(high * 0.44, 620)))
            self.figures.setFixedHeight(stage)
            self._words.setMinimumHeight(stage if seen else 0)
        self._top.setStretchFactor(self._words, 0 if upright else 45 if seen else 1)
        self._top.setStretchFactor(self.figures, 55 if seen and not upright else 0)
        self.reminder.fit(column < 640)
        for row in self.rows:
            row.fit(column, 38, 42 if high < 700 else 54 if high < 1000 else 62 if high < 1300
                    else 84)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._profile_id is not None and len(self.rows) != min(
                self._most(), len(self._seen.history)):
            self._show_last()
        self._arrange()

    def fit_density(self) -> None:
        self._form = ()
        self._arrange()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()
        # Whoever goes through the pages with the arrow keys goes on there.
        if not isinstance(QApplication.focusWidget(), QTabBar) and not self.asking:
            self.start_button.setFocus()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.asking = False

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 360)
