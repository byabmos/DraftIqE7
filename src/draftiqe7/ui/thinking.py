"""The thought-out list: worked out beside the screen, and put in place without a jump.

The coach answers at once with a list. This one thinks its best heroes through to the end of the
draft in the meantime, and hands the better list over when it is ready. It waits while a finger is
on the screen, while the pointer moves over the cards and while the player reads the reasons.
Whatever happens in the draft first makes the answer worthless, so it is dropped.
"""

import logging
from collections.abc import Callable

from PySide6.QtCore import (
    QElapsedTimer,
    QObject,
    QPoint,
    QRunnable,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication

from draftiqe7.coach.ahead import Cancelled
from draftiqe7.coach.engine import Coach
from draftiqe7.coach.model import Advice, Situation
from draftiqe7.logging_setup import LOGGER_NAME

LOOK_AGAIN = 120  # milliseconds between two looks whether the screen is left alone
SETTLED = 350  # for so long after a change a tap on another hero than before counts nothing

log = logging.getLogger(LOGGER_NAME)


class Thinking(QObject):
    ready = Signal(object)  # the Advice to show in place of the present one
    _done = Signal(int, object)  # from the thread

    def __init__(self, parent: QObject, busy: Callable[[], bool],
                 over: Callable[[], bool]) -> None:
        """`busy`: whether the player reads something the change would take away. `over`: whether
        the pointer is on the cards."""
        super().__init__(parent)
        self._busy, self._over = busy, over
        self._number = 0  # of the question; an older answer is dropped
        self._found: Advice | None = None
        self._pointer = QPoint()
        self._changed = QElapsedTimer()
        self._before: dict[str, int] = {}  # which hero stood where until the last change
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._again = QTimer(self, singleShot=True, interval=LOOK_AGAIN)
        self._again.timeout.connect(self._show)
        self._done.connect(self._arrived)
        if app := QApplication.instance():
            app.aboutToQuit.connect(self.finish)

    def stop(self) -> None:
        """The draft goes on, so what is being thought about is over."""
        self._number += 1
        self._found = None
        self._again.stop()

    def about(self, coach: Coach, situation: Situation, advice: Advice) -> None:
        self.stop()
        self._before = {one.hero: n for n, one in enumerate(advice.suggestions)}
        self._changed.invalidate()
        if advice.suggestions and advice.target is not None and advice.target.place is None:
            self._pool.start(_Work(self, self._number, coach, situation, advice))

    def finish(self) -> None:
        """Before the window closes: nothing is waited for longer than one step takes."""
        self.stop()
        self._pool.waitForDone()

    def wait(self) -> None:
        """Until the present answer is worked out, for tests."""
        self._pool.waitForDone()

    def too_soon(self, place: int, hero: str) -> bool:
        """Whether a tap meant the hero who stood there a moment ago."""
        return (self._changed.isValid() and self._changed.elapsed() < SETTLED
                and self._before.get(hero) != place)

    def _arrived(self, number: int, advice: Advice) -> None:
        if number == self._number:
            self._found, self._pointer = advice, QCursor.pos()
            self._show()

    def _show(self) -> None:
        if self._found is None:
            return
        moved, self._pointer = QCursor.pos() != self._pointer, QCursor.pos()
        if self._busy() or QApplication.mouseButtons() != Qt.MouseButton.NoButton or (
                moved and self._over()):
            self._again.start()
            return
        found, self._found = self._found, None
        self._changed.start()
        self.ready.emit(found)


class _Work(QRunnable):
    def __init__(self, thinking: Thinking, number: int, coach: Coach, situation: Situation,
                 advice: Advice) -> None:
        super().__init__()
        self._thinking, self._number = thinking, number
        self._asked = coach, situation, advice

    def run(self) -> None:
        coach, situation, advice = self._asked
        try:
            found = coach.think(situation, advice, lambda: self._thinking._number != self._number)
            if found is not advice:
                self._thinking._done.emit(self._number, found)
        except Cancelled:
            pass
        except RuntimeError:
            pass  # the window is gone
        except Exception:  # the first list stays; a fault here must not cost the player the draft
            log.exception("Thinking ahead failed")
