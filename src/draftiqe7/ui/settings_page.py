"""The one settings screen: a few short lines, and one "Advanced" for what is seldom needed.

Everything has its place here once. A line says how something stands and has its button beside
it; `add_line`. What needs a panel is a section under Advanced; `add_section`. `show_section`
brings either into view, opened, so that other pages can lead to it by its name.
"""

from datetime import datetime

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.ui import icons
from draftiqe7.ui.cards import sized, write
from draftiqe7.ui.controls import Button, colour, paint_focus
from draftiqe7.ui.library_parts import row_of, wrapped
from draftiqe7.ui.motion import Blend, mix
from draftiqe7.ui.theme import LARGE_TEXT, TYPE, as_title, is_large, page_margin

WIDEST = 1180  # on wide windows the lines stay together in the middle
ADVANCED = "Advanced"
_BESIDE = 660  # from this width on the buttons stand beside the words


class _Emblem(QWidget):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.name = name
        self.setFixedSize(34, 34)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        icons.draw(painter, self.name, QRectF(4, 4, 26, 26), colour("opponent"), 1.6)


class Line(QFrame):
    """How something stands, in a few words, and what can be done about it beside them."""

    def __init__(self, emblem: str, title: str = "", words: str = "",
                 controls: tuple[QWidget, ...] = ()) -> None:
        super().__init__(objectName="line")
        self.emblem = _Emblem(emblem)
        self.title, self.words = wrapped(title, "lineTitle"), wrapped(words, "muted")
        self.words.setVisible(bool(words))
        said = QVBoxLayout()
        said.setSpacing(2)
        said.addWidget(self.title)
        said.addWidget(self.words)
        self._controls = row_of(*controls)
        self._top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._top.setSpacing(12)
        self._top.addWidget(self.emblem, 0, Qt.AlignmentFlag.AlignTop)
        self._top.addLayout(said, 1)
        self._row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._row.setSpacing(12)
        self._row.addLayout(self._top, 1)
        self._row.addWidget(self._controls, 0, Qt.AlignmentFlag.AlignVCenter)
        self._whole = QVBoxLayout(self)
        self._whole.setContentsMargins(4, 14, 4, 14)
        self._whole.setSpacing(12)
        self._whole.addLayout(self._row)
        self.detail: QWidget | None = None

    def say(self, title: str, words: str) -> None:
        self.title.setText(title)
        self.words.setText(words)
        self.words.setVisible(bool(words))

    def add_detail(self, widget: QWidget) -> None:
        """What opens below the line, when it is asked for."""
        self.detail = widget
        widget.hide()
        self._whole.addWidget(widget)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        needed = self._controls.sizeHint().width()
        beside = self.width() >= _BESIDE and needed < self.width() * 0.62
        self._controls.setMinimumWidth(needed if beside else 0)
        self._row.setDirection(QBoxLayout.Direction.LeftToRight if beside
                               else QBoxLayout.Direction.TopToBottom)


class ProfileLine(Line):
    """Whose heroes these are. The profiles are chosen above the pages."""

    def __init__(self) -> None:
        self.new, self.rename, self.delete = (
            Button("New profile"), Button("Rename"), Button("Delete"))
        for button, name in ((self.rename, "Rename this profile"),
                             (self.delete, "Delete this profile")):
            button.setAccessibleName(name)
            button.setToolTip(name)
        super().__init__("person", controls=(self.new, self.rename, self.delete))
        self.name = self.title  # private: painted over in a report's picture

    def show_name(self, name: str, many: int) -> None:
        self.say(f"Profile: {name}", "Another person on this PC gets their own heroes, drafts "
                 "and results." if many < 2 else "Choose another one at the top right.")
        self.delete.setEnabled(many > 1)


class StatusLine(Line):
    """Whether heroes, statistics and pictures are current, in one line."""

    def __init__(self, updates) -> None:
        self.look, self.more = Button("Look now"), Button("More")
        self.look.setAccessibleName("Look for updates now")
        self.more.setAccessibleName("More about updates")
        super().__init__("import", controls=(self.look, self.more))
        self._updates = updates
        updates.changed.connect(self.refresh)
        updates.progress.connect(self._show_progress)
        self.refresh()

    def _show_progress(self, text: str, done: int, total: int) -> None:
        self.words.setText(f"{text}: {done} of {total}" if total else text)

    def refresh(self) -> None:
        updates = self._updates
        self.look.setEnabled(updates.running is None)
        self.say(*self._state())

    def _state(self) -> tuple[str, str]:
        updates = self._updates
        channels = [channel for channel in updates.channels if channel.automatic]
        if updates.running is not None:
            return "Looking for updates", "You can go on while the app does that."
        failing = [one.name for one in channels if updates.of(one).problem]
        if failing:
            return "Not everything is up to date", f"Not updated: {', '.join(failing)}."
        if updates.heroes is not None and updates.heroes.needs_consent():
            return "Heroes and pictures are not here yet", "Look now collects them, once."
        done = [updates.of(channel).succeeded for channel in channels]
        if not done or not all(done):
            return "Not looked for updates yet", self._habit()
        oldest = min(map(datetime.fromisoformat, done))
        now = updates._now()
        when = oldest.astimezone(now.tzinfo)
        said = f"Last looked: {when:%Y-%m-%d %H:%M}. {self._habit()}"
        if (now - oldest).days >= 3:
            return "The game data may be out of date", said
        if any(updates.of(channel).gone_back for channel in channels):
            return "An earlier version is in use, as you asked", said
        return "Everything is up to date", said

    def _habit(self) -> str:
        return ("The app looks by itself." if self._updates.automatic
                else "Looking by itself is switched off.")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.refresh()


class Fold(QAbstractButton):
    """The head of something that opens and closes below it."""

    def __init__(self, title: str, words: str, large: bool = False) -> None:
        super().__init__(checkable=True)
        self.setText(title)
        self._words, self._large = words, large
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(f"{title}. {words}")
        self._hover = Blend(self)

    def _fonts(self):
        return sized(self.font(), 4 if self._large else 1.5, True), self.font()

    def sizeHint(self) -> QSize:
        big, small = (QFontMetricsF(font).height() for font in self._fonts())
        return QSize(300, round(big + small + (30 if self._large else 22)))

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self._hover.to(1)

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self._hover.to(0)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(colour("border"), 1))
        painter.drawLine(0, 0, self.width(), 0)
        if self._hover.value:
            painter.fillRect(self.rect(), colour("hover", round(110 * self._hover.value)))
        big, small = self._fonts()
        high = QFontMetricsF(big).height()
        top = (self.height() - high - QFontMetricsF(small).height()) / 2
        room = self.width() - 60
        ink = mix(colour("text"), colour("accent_hover"), float(self.isChecked()))
        write(painter, QRectF(8, top, room, high), self.text(), big, ink)
        write(painter, QRectF(8, top + high, room, high), self._words, small, colour("muted"))
        icons.draw(painter, "less" if self.isChecked() else "more",
                   QRectF(self.width() - 38, self.height() / 2 - 12, 24, 24), colour("muted"))
        if self.hasFocus():
            paint_focus(painter, QRectF(self.rect()), 8)


class SettingsPage(QWidget):
    """The lines, then Advanced with the sections.

    A section is any widget that can become 560 wide and brings no scroll bar of its own.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._body = QWidget(objectName="scrollBody")
        self.column = QWidget(objectName="scrollBody")
        self.column.setMaximumWidth(WIDEST)
        self._middle = QHBoxLayout(self._body)
        self._middle.addStretch(1)
        self._middle.addWidget(self.column, 1000)
        self._middle.addStretch(1)
        self.title = QLabel("Settings")
        self._lines = QVBoxLayout()
        self._lines.setSpacing(0)
        self.advanced = Fold(ADVANCED, "Updates in detail, nicknames, pictures of your own, "
                             "entries to check, sources", large=True)
        self.advanced.toggled.connect(lambda on: self.folded.setVisible(on))
        self.folded = QWidget(objectName="scrollBody")
        self.folded.hide()
        self._sections = QVBoxLayout(self.folded)
        self._sections.setContentsMargins(0, 4, 0, 8)
        self._sections.setSpacing(0)
        column = QVBoxLayout(self.column)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addWidget(self.title)
        column.addLayout(self._lines)
        column.addWidget(self.advanced)
        column.addWidget(self.folded)
        column.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(self._body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scroll)
        self.sections: dict[str, QWidget] = {}
        self.heads: dict[str, Fold] = {}
        self.lines: dict[str, Line] = {}

    def add_line(self, name: str, line: Line) -> Line:
        """Below the lines that are there already."""
        line.setAccessibleName(name)
        self.lines[name] = line
        self._lines.addWidget(line)
        return line

    def add_button_line(self, emblem: str, title: str, words: str, button: str) -> Button:
        control = Button(button)
        self.add_line(title, Line(emblem, title, words, (control,)))
        return control

    def add_section(self, title: str, content: QWidget, words: str = "") -> None:
        """Under Advanced, closed until it is asked for."""
        head = Fold(title, words)
        content.setAccessibleName(title)
        content.hide()
        holder = QWidget(objectName="scrollBody")
        inside = QVBoxLayout(holder)
        inside.setContentsMargins(8, 4, 8, 18)
        inside.addWidget(content)
        holder.hide()

        def show(on: bool) -> None:
            content.setVisible(on)
            holder.setVisible(on)

        head.toggled.connect(show)
        self._sections.addWidget(head)
        self._sections.addWidget(holder)
        self.sections[title], self.heads[title] = content, head

    def show_section(self, title: str) -> None:
        """Open it and bring it into view."""
        if title in self.heads:
            self.advanced.setChecked(True)
            self.heads[title].setChecked(True)
            place = self.heads[title]
        else:
            place = self.lines[title]
            if place.detail is not None:
                place.detail.show()
        for layout in (self._sections, self.column.layout(), self._middle):
            layout.activate()  # the places below are only right after this
        self._body.adjustSize()
        self.scroll.verticalScrollBar().setValue(place.mapTo(self._body, place.rect().topLeft()).y())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
        margin = page_margin(self.width())
        self._middle.setContentsMargins(margin, 24 if self.height() >= 900 else 8, margin, 16)
        small = self.width() < 700 or self.height() < 760
        as_title(self.title, 26 if small else TYPE["page"] - 6)


