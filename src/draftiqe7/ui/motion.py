"""All movement in the app. Short, never in the way, and off when the player or Windows asks.

The player chooses in Settings: follow Windows (the start), always move, or never move.

An animation only changes how something is drawn. The app's state changes at once, so
typing, clicking and undo never wait for a movement to end.
"""

import os
import sys
import time
from collections.abc import Callable
from enum import StrEnum

from PySide6.QtCore import QEasingCurve, QPoint, QRect, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from draftiqe7.ui.theme import COLOURS

QUICK, NORMAL, SLOW = 120, 200, 420  # milliseconds; nothing takes longer than SLOW
REDUCED = "DRAFTIQE7_REDUCED_MOTION"  # set to 1 to switch all movement off
_checked: tuple[float, bool] = (-10.0, True)


class Mode(StrEnum):
    SYSTEM = "system"  # follows Windows, so reduced motion there means reduced here
    ON = "on"
    OFF = "off"


_mode = Mode.SYSTEM


def mode() -> Mode:
    return _mode


def set_mode(chosen: Mode) -> None:
    """The player's choice. It counts from the next movement; no restart is needed."""
    global _mode
    _mode = Mode(chosen)


def _system_allows() -> bool:
    """Windows: Settings, Accessibility, Visual effects, Animation effects."""
    if sys.platform != "win32":
        return True
    import ctypes

    allowed = ctypes.c_int(1)
    get_client_area_animation = 0x1042
    ctypes.windll.user32.SystemParametersInfoW(
        get_client_area_animation, 0, ctypes.byref(allowed), 0)
    return bool(allowed.value)


def enabled() -> bool:
    """Whether to move at all.

    The variable REDUCED switches movement off whatever is chosen. Else the player's choice
    counts; with "system" Windows is asked again now and then, so a change there needs no
    restart either.
    """
    global _checked
    if os.environ.get(REDUCED) == "1" or _mode is Mode.OFF:
        return False
    if _mode is Mode.ON:
        return True
    now = time.monotonic()
    if now - _checked[0] > 3:
        try:
            _checked = (now, _system_allows())
        except (OSError, AttributeError):
            _checked = (now, True)
    return _checked[1]


def apply_system_effects(app: QApplication) -> None:
    """Dropdown lists and tooltips: Qt has these effects, they only need switching on."""
    for effect in (Qt.UIEffect.UI_AnimateCombo, Qt.UIEffect.UI_FadeTooltip,
                   Qt.UIEffect.UI_FadeMenu):
        app.setEffectEnabled(effect, enabled())


def mix(first: QColor, second: QColor, share: float) -> QColor:
    """Between two colours: 0 gives the first, 1 the second."""
    if share <= 0:  # at rest, which is nearly always: nothing to work out
        return QColor(first)
    if share >= 1:
        return QColor(second)
    a, b = first.getRgb(), second.getRgb()
    return QColor(*(round(x + (y - x) * share) for x, y in zip(a, b, strict=True)))


class Blend(QVariantAnimation):
    """A number that glides to its target and has its owner redrawn on the way."""

    def __init__(self, owner: QWidget, changed: Callable[[], object] | None = None,
                 ms: int = QUICK, value: float = 0.0,
                 curve: QEasingCurve.Type = QEasingCurve.Type.OutCubic) -> None:
        super().__init__(owner)
        self._owner, self._changed = owner, changed or owner.update
        self.value = self.target = float(value)
        self.setDuration(ms)
        self.setEasingCurve(curve)
        self.valueChanged.connect(self._take)

    def to(self, target: float) -> None:
        target = float(target)
        if target == self.target:
            return
        self.target = target
        self.stop()
        if enabled() and self._owner.isVisible():
            self.setStartValue(self.value)
            self.setEndValue(target)
            self.start()
        else:
            self._take(target)

    def restart(self) -> None:
        """From 0 to 1 again, or straight to 1 when nothing should move."""
        self.stop()
        self.value = self.target = 0.0
        self.to(1)

    def _take(self, value: float) -> None:
        self.value = float(value)
        self._changed()


class Layers:
    """A drawn picture that dissolves into the next one."""

    def __init__(self, owner: QWidget, ms: int = NORMAL) -> None:
        self._now: QPixmap | None = None
        self._old: QPixmap | None = None
        self.blend = Blend(owner, ms=ms, value=1)

    def show(self, picture: QPixmap, moving: bool = True) -> None:
        self._old = self._now if moving else None
        self._now = picture
        if self._old is not None:
            self.blend.restart()

    def clear(self) -> None:
        self._now = self._old = None

    @property
    def empty(self) -> bool:
        return self._now is None

    def paint(self, painter: QPainter) -> None:
        if self._now is None:
            return
        share = self.blend.value
        if self._old is not None and share < 1:
            painter.drawPixmap(0, 0, self._old)
            painter.setOpacity(share)
        else:
            self._old = None
        painter.drawPixmap(0, 0, self._now)
        painter.setOpacity(1)


class _Curtain(QWidget):
    """A picture of the new content that brightens and settles, then disappears.

    It only covers what is already there and working: it takes no clicks and no keys.
    """

    def __init__(self, window: QWidget, area: QRect, slide: int) -> None:
        super().__init__(window)
        self._picture = window.grab(area)
        self._slide = slide
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        # It covers all of its area, so what is beneath need not be painted for each frame.
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(area)
        self.show()
        self.raise_()
        self.blend = Blend(self, ms=NORMAL)
        self.blend.finished.connect(self._end)
        self.blend.restart()

    def _end(self) -> None:
        self.hide()
        self.deleteLater()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(COLOURS["backdrop"]))
        painter.setOpacity(0.55 + 0.45 * self.blend.value)
        painter.drawPixmap(0, round(self._slide * (1 - self.blend.value)), self._picture)


def reveal(content: QWidget, slide: int = 8) -> _Curtain | None:
    """Let content that has just been shown rise into place."""
    if not enabled() or not content.isVisible() or content.size().isEmpty():
        return None
    window = content.window()
    for running in window.findChildren(_Curtain):  # the newest wins
        running._end()
    return _Curtain(window, QRect(content.mapTo(window, QPoint(0, 0)), content.size()), slide)
