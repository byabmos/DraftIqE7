"""The tour: the real pages, darkened but for the one part that is being explained.

It lies over the whole window. What it says, and over which parts, stands in one file:
ui/tour_steps.py. The lit part is found by asking the page for it, again and again while a
step is shown, so it stays right in every window size and after a layout change. A part that
is not there leaves its step out. Where a step asks for something to be done, the lit part
can be used and the rest cannot; everywhere else a tap on the lit part means Next.

The words stand beside the lit part. Where there is no free room beside it, the page moves
aside for them, if the window is large enough for that.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAccessible,
    QAccessibleEvent,
    QKeySequence,
    QPainter,
    QPen,
    QRegion,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.ui.controls import Button, colour
from draftiqe7.ui.library_parts import wrapped
from draftiqe7.ui.theme import is_large

log = logging.getLogger("draftiqe7")

LOOK = 120  # milliseconds between two looks at where the lit part is
PATIENCE = 8  # looks at a part that is not there before its step is left out
AROUND, APART = 8, 14  # light around a part; from there to the words
DARK = 180  # of 255
_WIDEST, _BESIDE = 560, 336  # of the words: floating, and in a column of their own
_LEAST_PAGE = QSize(1000, 640)  # what a page keeps when it moves aside
_LARGER = """QLabel { font-size: 18pt; } QLabel#tourTitle { font-size: 26pt; font-weight: 700; }
QLabel#tourCount { font-size: 14pt; } QPushButton { font-size: 16pt; }"""  # is_large says when
_WORDS = """QLabel { font-size: 14pt; } QLabel#tourTitle { font-size: 20pt; font-weight: 700; }
QLabel#tourCount { font-size: 12pt; } QPushButton { font-size: 13pt; }"""


@dataclass(frozen=True)
class Step:
    """One thing to see or to do. The functions are given a `Ground` (ui/tour_steps.py)."""

    key: str  # kept as the place where the tour goes on
    title: str
    text: str | Callable  # at most two short sentences
    parts: tuple[str, ...] = ()  # what is lit, by the names in PARTS; none: the words alone
    go: Callable | None = None  # brings the place into view
    when: Callable | None = None  # False: this step does not exist now
    ready: Callable | None = None  # False: not yet, for example while the opponent chooses
    waiting: str | Callable = ""  # what is said meanwhile
    done: Callable | None = None  # something is to be done here, and whether it has been
    do_it: Callable | None = None  # does it for the player
    do_words: str | Callable = "Do it for me"
    may_do: Callable | None = None  # False: that button is not offered now
    onward: bool = False  # goes on by itself once it is done
    begin: str = ""  # the step where it goes on after the app was closed in the middle
    back: Callable | None = None  # what has to be undone when coming here with Back


class _Key(Button):
    """A button of the tour. Enter presses it; the arrow keys belong to the tour."""

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if not event.isAutoRepeat():
                self.click()
        elif event.key() == Qt.Key.Key_Space:
            super().keyPressEvent(event)
        else:
            event.ignore()


class _Progress(QWidget):
    """How far it is, as a thin line. The words above it say the same."""

    def __init__(self) -> None:
        super().__init__()
        self.share = 0.0
        self.setFixedHeight(4)

    def show_share(self, share: float) -> None:
        self.share = share
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), colour("border_strong"))
        painter.fillRect(0, 0, round(self.width() * self.share), self.height(),
                         colour("accent"))


class Words(QFrame):
    """The sentence and the buttons."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, objectName="panel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.count = QLabel(objectName="tourCount")
        self.mark = QLabel("TEST VERSION", objectName="tourCount")
        self.mark.setStyleSheet(f"color: {colour('accent').name()};")
        self.progress = _Progress()
        self.title, self.text = wrapped(name="tourTitle"), wrapped()
        self.more = wrapped(name="muted")  # how far a collection is
        self.skip_button = _Key("Skip the tour", objectName="tool")
        self.back_button = _Key("Back")
        self.do_button = _Key("")
        self.next_button = _Key("Next", objectName="primary")
        head = QHBoxLayout()
        head.addWidget(self.count)
        head.addWidget(self.mark)
        head.addStretch(1)
        head.addWidget(self.skip_button)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(self.back_button)
        foot.addStretch(1)
        foot.addWidget(self.do_button)
        foot.addWidget(self.next_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 10, 18, 14)
        layout.setSpacing(8)
        layout.addLayout(head)
        layout.addWidget(self.progress)
        for part in (self.title, self.text, self.more):
            layout.addWidget(part)
        layout.addSpacing(2)
        layout.addLayout(foot)
        for button in self.buttons:
            button.setMinimumHeight(42 if button is not self.skip_button else 0)
            button.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.setStyleSheet(_WORDS)

    def set_large(self, large: bool) -> None:
        wanted = _LARGER if large else _WORDS
        if self.styleSheet() != wanted:
            self.setStyleSheet(wanted)

    @property
    def buttons(self) -> tuple[_Key, ...]:
        return self.next_button, self.do_button, self.back_button, self.skip_button

    def high(self, width: int) -> int:
        layout = self.layout()
        layout.activate()
        return layout.totalHeightForWidth(width)


class Tour(QWidget):
    """One per main window. `ground` is what the steps are given; `find` tells the widgets
    of a part by its name."""

    left = Signal()
    finished = Signal()
    moved = Signal(str)  # to the step with this key

    def __init__(self, window: QWidget, ground, find: Callable[[object, str], tuple]) -> None:
        super().__init__(window)
        self._window, self.ground, self._find = window, ground, find
        self.setAccessibleName("Tour")
        self.steps: tuple[Step, ...] = ()
        self.step: Step | None = None
        self.asking = False  # whether to leave
        self.left_out: list[str] = []  # steps whose part was not there; the tests look here
        self.holes: list[QRect] = []
        self._way = 1
        self._missing = 0
        self._looks = 0
        self._state: tuple = ()
        self._keys_for: tuple = ()
        self._aside = Qt.Edge(0)  # on which side the page has moved away for the words
        self.words = Words(self)
        self.words.next_button.clicked.connect(self._next_pressed)
        self.words.back_button.clicked.connect(self._back_pressed)
        self.words.skip_button.clicked.connect(self.ask_to_leave)
        self.words.do_button.clicked.connect(self._do_it)
        self._clock = QTimer(self, interval=LOOK)
        self._clock.timeout.connect(self.look)
        # While the page has the keys. Elsewhere keyPressEvent sees Escape first.
        self._escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), window)
        self._escape.activated.connect(self._escaped)
        self._escape.setEnabled(False)
        self.hide()

    # In and out

    @property
    def running(self) -> bool:
        return self.step is not None

    def begin(self, steps: tuple[Step, ...], key: str = "") -> None:
        """From the step with this key, or from the first."""
        self.steps, self.left_out = tuple(steps), []
        found = next((step for step in steps if step.key == key), None)
        if found is not None and found.begin:
            found = next(step for step in steps if step.key == found.begin)
        self.setGeometry(self._window.rect())
        self.show()
        self.raise_()
        self._clock.start()
        self._enter(found if found is not None and self._exists(found) else
                    self._from(-1 if found is None else self.steps.index(found), 1))

    def fit(self) -> None:
        """The window has another size."""
        if self.step is None:
            return
        self.setGeometry(self._window.rect())
        self._make_room(Qt.Edge(0), 0)
        self.holes = []
        self.look()

    def end(self) -> None:
        """Gone at once; whoever is told by `left` or `finished` brings back a page."""
        self._clock.stop()
        self._escape.setEnabled(False)
        self.step, self.asking = None, False
        self._make_room(Qt.Edge(0), 0)
        self.hide()

    def again(self) -> None:
        """The pages have been made anew: look for the same step's place again."""
        if self.step is not None:
            self._bring(self.step)

    # Going through it

    def _exists(self, step: Step) -> bool:
        return self._asked(step.when, True)

    def _asked(self, question: Callable | None, without: bool) -> bool:
        """An answer of the steps' file. Whatever goes wrong there never stops the app."""
        if question is None:
            return without
        try:
            return bool(question(self.ground))
        except Exception:
            log.warning("The tour could not look at %s", self.step and self.step.key,
                        exc_info=True)
            return without

    def _from(self, place: int, way: int) -> Step | None:
        place += way
        while 0 <= place < len(self.steps):
            if self._exists(self.steps[place]):
                return self.steps[place]
            place += way
        return None

    def next(self) -> None:
        self._go(1)

    def back(self) -> None:
        self._go(-1)

    def go_to(self, key: str) -> None:
        self._way = 1
        self._enter(next(step for step in self.steps if step.key == key))

    def _go(self, way: int) -> None:
        if self.step is None:
            return
        self._way = way
        step = self._from(self.steps.index(self.step), way)
        if step is None and way > 0:
            self.end()
            self.finished.emit()
        elif step is not None:
            self._enter(step, came_back=way < 0)

    def _enter(self, step: Step | None, came_back: bool = False) -> None:
        if step is None:  # nothing of it exists here
            self.end()
            self.finished.emit()
            return
        if self._aside and (self.step is None or (step.begin or step.key) != (
                self.step.begin or self.step.key)):
            self._make_room(Qt.Edge(0), 0)  # steps that belong together keep the words' place
        self.step, self.asking = step, False
        self._missing = self._looks = 0
        self._state, self.holes = (), []
        if came_back:
            self._asked(step.back, True)
        self._bring(step)
        self.moved.emit(step.key)

    def _bring(self, step: Step) -> None:
        if step.go is not None:
            try:
                step.go(self.ground)
            except Exception:
                log.warning("The tour could not go to %s", step.key, exc_info=True)
        self.raise_()  # a page may have put something above everything
        self._window.layout().activate()
        self.look()
        self._give_keys()
        self._announce()

    def _announce(self) -> None:
        """For a screen reader: what the step says, also while the focus stays."""
        said = f"{self.words.count.text()}. {self.words.title.text()}. {self.words.text.text()}"
        self.words.setAccessibleName(said)
        for button in self.words.buttons:
            button.setAccessibleDescription(said)
        QAccessible.updateAccessibility(QAccessibleEvent(self.words, QAccessible.Event.Alert))

    # What the player does

    def _next_pressed(self) -> None:
        if self.asking:  # then it says "Go on"
            self.asking = False
            self._state = ()
            self.look()
            self._announce()
        else:
            self.next()

    def _back_pressed(self) -> None:
        if self.asking:  # then it says "Leave"
            self.end()
            self.left.emit()
        else:
            self.back()

    def ask_to_leave(self) -> None:
        if self.step is None:
            return
        if self.asking:
            self._next_pressed()
            return
        self.asking = True
        self._state = ()
        self.look()
        self.words.next_button.setFocus()
        self._announce()

    def _do_it(self) -> None:
        step = self.step
        if step is None or step.do_it is None:
            return
        try:
            step.do_it(self.ground)
        except Exception:
            log.warning("The tour could not do %s", step.key, exc_info=True)
        self.look()

    def _escaped(self) -> None:
        if not self._asked(getattr(self.ground, "escape", None) and
                           (lambda ground: ground.escape()), False):
            self.ask_to_leave()

    @property
    def _acting(self) -> bool:
        """The lit part can be used now."""
        return bool(self.step and self.step.done and not self.asking and self.holes)

    def mousePressEvent(self, event) -> None:
        """A tap on what is only explained goes on. The dark takes taps and does nothing."""
        if (not self.asking and self.step is not None and self.step.done is None
                and any(hole.contains(event.position().toPoint()) for hole in self.holes)):
            self.next()

    def wheelEvent(self, event) -> None:
        event.accept()  # the dark pages do not scroll away

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.ask_to_leave()
        elif key == Qt.Key.Key_Right:
            if not self.asking and not self.words.next_button.isHidden():
                self.next()
        elif key == Qt.Key.Key_Left:
            if not self.asking and not self.words.back_button.isHidden():
                self.back()
        # Nothing goes on to the pages below.

    def focusNextPrevChild(self, forward: bool) -> bool:
        return self.move_focus(forward)

    def move_focus(self, forward: bool) -> bool:
        """Tab goes through the buttons here and what is lit, and nowhere else."""
        order = [button for button in self.words.buttons if button.isVisible()]
        if self._acting:
            order += [widget for top in self._lit() for widget in (top, *top.findChildren(QWidget))
                      if widget.isVisible() and widget.isEnabled()
                      and widget.focusPolicy() & Qt.FocusPolicy.TabFocus]
        if not order:
            return False
        used = QApplication.focusWidget()
        place = order.index(used) if used in order else -1 if forward else 0
        order[(place + (1 if forward else -1)) % len(order)].setFocus(
            Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason)
        return True

    # Where the light is

    def _parts(self) -> list[tuple[QWidget, ...]]:
        """The widgets of each part that are in view now."""
        found = []
        for name in self.step.parts if self.step else ():
            try:
                widgets = tuple(widget for widget in self._find(self.ground, name)
                                if widget is not None and widget.isVisibleTo(self._window)
                                and not widget.size().isEmpty())
            except Exception:
                log.warning("The tour did not find %s", name, exc_info=True)
                widgets = ()
            if widgets:
                found.append(widgets)
        return found

    def _lit(self) -> list[QWidget]:
        return [widget for part in self._parts() for widget in part]

    def _in_light(self, widget: QWidget | None) -> bool:
        return widget is not None and any(
            top is widget or top.isAncestorOf(widget) for top in self._lit())

    def _seen(self, widget: QWidget) -> QRect:
        """The piece of a widget that its scrolled surroundings let through."""
        rect = QRect(widget.mapTo(self._window, QPoint(0, 0)), widget.size())
        around = widget.parentWidget()
        while around is not None and around is not self._window:
            rect &= QRect(around.mapTo(self._window, QPoint(0, 0)), around.size())
            around = around.parentWidget()
        return rect & self.rect()

    def _holes(self) -> list[QRect]:
        holes = []
        for part in self._parts():
            whole = QRect()
            for widget in part:
                whole = whole.united(self._seen(widget))
            if not whole.isEmpty():
                holes.append(whole.adjusted(-AROUND, -AROUND, AROUND, AROUND) & self.rect())
        return holes

    def _scroll_there(self) -> None:
        for part in self._parts():
            for widget in part[:1]:
                around = widget.parentWidget()
                while around is not None and around is not self._window:
                    if isinstance(around, QScrollArea) and around.widget().isAncestorOf(widget):
                        around.ensureWidgetVisible(widget, 12, 12)
                    around = around.parentWidget()

    def look(self) -> None:
        """Where the part is now, and whether what was asked for is done."""
        step = self.step
        if step is None:
            return
        self._looks += 1
        if self._looks <= 3:
            self._scroll_there()
        ready = self._asked(step.ready, True)
        done = step.done is not None and self._asked(step.done, False)
        if done and step.onward and not self.asking:
            self._way = 1
            self.next()
            return
        holes = [] if self.asking or not ready else self._holes()
        if ready and not self.asking and step.parts and not holes:
            self._missing += 1
            if self._missing > PATIENCE:
                self._leave_out(step)
                return
        elif holes:
            self._missing = 0
        self._say(step, ready, done)
        self._light(holes)
        used, now = QApplication.focusWidget(), (step.key, self._acting, ready, done)
        if now != self._keys_for:
            self._keys_for = now
            self._give_keys()
        elif (used is not None and used.window() is self._window and used is not self._window
                and not self.isAncestorOf(used) and not (self._acting and self._in_light(used))):
            self._give_keys()  # a page has taken them while it came into view

    def _give_keys(self) -> None:
        """To the field that can be typed into, else to the button that leads on."""
        if self._acting and self._in_light(QApplication.focusWidget()):
            return
        fields = [top for part in self._lit() for top in (part, *part.findChildren(QLineEdit))
                  if isinstance(top, QLineEdit) and top.isVisible()] if self._acting else []
        first = next(iter(fields), None) or next(
            (button for button in self.words.buttons if not button.isHidden()), None)
        if first is not None:
            first.setFocus()

    def _leave_out(self, step: Step) -> None:
        log.warning("The tour leaves out %s: its part is not on the page", step.key)
        self.left_out.append(step.key)
        first = self._from(-1, 1)
        if self._way < 0 and step is first:
            self._way = 1
        self._go(self._way)

    # What it says

    def _told(self, words: str | Callable) -> str:
        if not callable(words):
            return words
        try:
            return words(self.ground)
        except Exception:
            log.warning("The tour has no words for %s", self.step and self.step.key,
                        exc_info=True)
            return ""

    def _say(self, step: Step, ready: bool, done: bool) -> None:
        words = self.words
        if self.asking:
            state = ("", "Leave the tour?", "It is in Settings, Startup guide, whenever you want "
                     "it.", "", "Go on", "Leave", "", 0.0, False)
        else:
            exist = [one for one in self.steps if one is step or self._exists(one)
                     or getattr(self.ground, "later", lambda _one: False)(one)]
            at, last = exist.index(step), exist[-1] is step
            text = self._told(step.text if ready or not step.waiting else step.waiting)
            more = getattr(self.ground, "more", lambda _step: "")(step)
            go_on = step.done is None or done
            offered = (step.do_it is not None and ready and not done
                       and self._asked(step.may_do, True))
            state = (f"{at + 1} of {len(exist)}", step.title, text, more,
                     ("Done" if last else "Next") if go_on and ready else "",
                     "Back" if at else "", self._told(step.do_words) if offered else "",
                     (at + 1) / len(exist), True)
        if state == self._state:
            return
        self._state = state
        count, title, text, more, go, back, do_it, share, skip = state
        words.count.setText(count)
        words.title.setText(title)
        words.text.setText(text)
        words.more.setText(more)
        words.more.setVisible(bool(more))
        had = QApplication.focusWidget()
        for button, said in ((words.next_button, go), (words.back_button, back),
                             (words.do_button, do_it)):
            if said:
                button.setText(said)
                button.setAccessibleName(said)
            button.setVisible(bool(said))
        words.skip_button.setVisible(skip and go != "Done")
        words.progress.show_share(share)
        words.progress.setVisible(bool(share))
        if had in words.buttons and had.isHidden():
            next((one for one in words.buttons if not one.isHidden()), self).setFocus()
        self._place(self.holes)

    # Where the words stand

    def _light(self, holes: list[QRect]) -> None:
        if holes != self.holes:
            self.holes = holes
            self._place(holes)
            self.update()
        acting = self._acting
        self._escape.setEnabled(acting)
        if acting:
            region = QRegion(self.rect())
            for hole in holes:
                region -= QRegion(hole)
            region = region.united(QRegion(self.words.geometry()))
            if region != self.mask():
                self.setMask(region)
        elif not self.mask().isEmpty():
            self.clearMask()

    def _place(self, holes: list[QRect]) -> None:
        """Beside the light without covering any of it; else the page moves aside."""
        words, whole = self.words, self.rect()
        large = is_large(whole.width(), whole.height())
        words.set_large(large)
        most = _WIDEST + 200 * large
        around = QRect()
        for hole in holes:
            around = around.united(hole)
        if self._aside == Qt.Edge.RightEdge:
            size = QSize(_BESIDE, words.high(_BESIDE))
            y = around.center().y() - size.height() // 2 if holes else (
                whole.height() - size.height()) // 2
            place = QPoint(whole.right() - _BESIDE - APART + 1, y)
        elif self._aside == Qt.Edge.BottomEdge:
            wide = min(most + 100, whole.width() - 2 * APART)
            size = QSize(wide, words.high(wide))
            if size.height() + 2 * APART > self._page().contentsMargins().bottom():
                self._page().setContentsMargins(0, 0, 0, size.height() + 2 * APART)
            x = (around if holes else whole).center().x() - wide // 2
            place = QPoint(x, whole.bottom() - size.height() - APART + 1)
        else:
            wide = min(most, whole.width() - 2 * APART)
            size = QSize(wide, words.high(wide))
            place, covers = self._free_place(size, holes, around)
            if covers and self._can_step_aside(size.height()):
                return  # it comes back here once the page has moved
        area = whole.adjusted(APART, APART, -APART, -APART)
        place.setX(max(area.left(), min(place.x(), area.right() - size.width() + 1)))
        place.setY(max(area.top(), min(place.y(), area.bottom() - size.height() + 1)))
        words.setGeometry(QRect(place, size))
        words.mark.setVisible(getattr(self.ground, "testing", False) and not self.asking
                              and size.width() > 400)

    def _free_place(self, size: QSize, holes: list[QRect], around: QRect) -> tuple[QPoint, bool]:
        """The nearest place that covers the least of the light."""
        whole = self.rect().adjusted(APART, APART, -APART, -APART)
        if not holes:
            return whole.center() - QPoint(size.width() // 2, size.height() // 2), False
        wide, high, mid = size.width(), size.height(), around.center()
        tried = []
        for hole in (around, *holes):
            tried += [QPoint(hole.center().x() - wide // 2, hole.bottom() + APART),
                      QPoint(hole.center().x() - wide // 2, hole.top() - high - APART),
                      QPoint(hole.right() + APART, hole.center().y() - high // 2),
                      QPoint(hole.left() - wide - APART, hole.center().y() - high // 2)]
        tried += [QPoint(x, y) for x in (whole.left(), whole.right() - wide + 1)
                  for y in (whole.top(), whole.bottom() - high + 1)]

        def judge(corner: QPoint) -> tuple[int, int]:
            box = QRect(corner, size)
            covered = sum(part.width() * part.height() for part in
                          (box & hole for hole in holes) if not part.isEmpty())
            return covered, (box.center() - mid).manhattanLength()

        inside = [QPoint(max(whole.left(), min(p.x(), whole.right() - wide + 1)),
                         max(whole.top(), min(p.y(), whole.bottom() - high + 1))) for p in tried]
        best = min(inside, key=judge)
        return best, judge(best)[0] > 0

    def _can_step_aside(self, high: int) -> bool:
        """Beside the page in a wide window, below it in an upright one."""
        room, least = self.size(), self._page().minimumSizeHint()
        if self._aside:
            return False
        if (room.width() - _BESIDE - 2 * APART >= _LEAST_PAGE.width()
                and room.width() > room.height()):
            self._make_room(Qt.Edge.RightEdge, _BESIDE + 2 * APART)
            return True
        if room.height() - high - 2 * APART >= max(_LEAST_PAGE.height(), least.height()):
            self._make_room(Qt.Edge.BottomEdge, high + 2 * APART)
            return True
        return False

    def _page(self) -> QWidget:
        """What stands beside the words: everything in the window."""
        return self._window.centralWidget()

    def _make_room(self, edge: Qt.Edge, much: int) -> None:
        self._aside = edge
        self._page().setContentsMargins(
            0, 0, much if edge == Qt.Edge.RightEdge else 0,
            much if edge == Qt.Edge.BottomEdge else 0)
        self._window.layout().activate()
        if edge:
            self._looks = 0  # what is lit has to be scrolled into view anew
            self.holes = self._holes()
            self._place(self.holes)
            self.update()

    # Drawing

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        dark = QRegion(self.rect())
        for hole in self.holes:
            dark -= QRegion(hole)
        shade = colour("black", DARK)
        for rect in dark:
            painter.fillRect(rect, shade)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(colour("accent"), 3))
        for hole in self.holes:
            painter.drawRoundedRect(QRectF(hole).adjusted(-1, -1, 1, 1), 5, 5)
