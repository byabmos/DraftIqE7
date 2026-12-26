"""The patch notes, over the whole window: once at the first start of a newer version, and
from Settings whenever wanted. What they say stands in changes.py; when they open by
themselves is decided in care.py.
"""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.branding import ICON, PRODUCT
from draftiqe7.changes import BETTER, FIXED, NEW, Patch
from draftiqe7.ui import icons
from draftiqe7.ui.controls import colour, hexagon
from draftiqe7.ui.library_parts import wrapped
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.settings_page import Fold
from draftiqe7.ui.theme import COLOURS, LARGE_TEXT, as_title, is_large, page_margin
from draftiqe7.ui.tour import Key

# Each kind has a sign and a colour of its own; the word beside them says the same.
LOOK = {NEW: ("add", "accent_hover"), FIXED: ("done", "element_aether"),
        BETTER: ("bolt", "opponent")}
_LINES = "QLabel#patchLine { font-size: 13pt; }"  # they are what one comes to read
_LARGE_LINES = LARGE_TEXT + "QLabel#patchLine { font-size: 16pt; }"
_WIDEST = 1240
_BESIDE = 900  # from this width of the column on the groups stand beside each other


class _Sign(QWidget):
    """The sign of a group in a hexagon, as the places of a team."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self._emblem, self._ink = LOOK[kind]
        self.setFixedSize(38, 42)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = hexagon(QRectF(1.5, 1, 35, 40))
        painter.fillPath(shape, colour(self._ink, 36))
        painter.setPen(QPen(colour(self._ink), 1.8))
        painter.drawPath(shape)
        icons.draw(painter, self._emblem, QRectF(9, 11, 20, 20), colour(self._ink), 2.2)


class Group(QFrame):
    """New, Fixed or Better, with its lines."""

    def __init__(self, kind: str, lines: tuple[str, ...]) -> None:
        super().__init__(objectName="panel")
        self.setAccessibleName(f"{kind}: {' '.join(lines)}")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.name = QLabel(kind, objectName="sectionTitle")
        self.name.setStyleSheet(f"color: {COLOURS[LOOK[kind][1]]};")
        head = QHBoxLayout()
        head.setSpacing(12)
        head.addWidget(_Sign(kind))
        head.addWidget(self.name)
        head.addStretch(1)
        self._ink = colour(LOOK[kind][1])
        self.lines = [wrapped(line, "patchLine") for line in lines]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 18)
        layout.setSpacing(12)
        layout.addLayout(head)
        for line in self.lines:
            line.setContentsMargins(18, 0, 0, 0)  # the mark stands there
            layout.addWidget(line)
        layout.addStretch(1)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for line in self.lines:
            middle = line.y() + line.fontMetrics().height() / 2
            painter.fillPath(hexagon(QRectF(line.x() + 1, middle - 4.6, 8, 9.2)), self._ink)


class _Groups(QWidget):
    """The groups of one version, beside each other where there is room."""

    def __init__(self, patch: Patch) -> None:
        super().__init__()
        self.groups = [Group(kind, lines) for kind, lines in patch.groups]
        self._row = QBoxLayout(QBoxLayout.Direction.TopToBottom, self)
        self._row.setContentsMargins(0, 0, 0, 0)
        self._row.setSpacing(14)
        for group in self.groups:
            self._row.addWidget(group, 1)

    def fit(self, wide: int) -> None:
        beside = wide >= _BESIDE and len(self.groups) > 1
        self._row.setDirection(QBoxLayout.Direction.LeftToRight if beside
                               else QBoxLayout.Direction.TopToBottom)


class _Body(QWidget):
    """Scrolled. Its height follows from its width and the words, not from the least width."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, 0)


class PatchNotes(QWidget):
    """A page of its own in the window's stack. Built when it is opened."""

    closed = Signal()
    tour_wanted = Signal()  # the tester version shows the places themselves

    def __init__(self) -> None:
        super().__init__(objectName="root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setAccessibleName("Patch notes")
        self.folds: dict[str, Fold] = {}  # the versions below the newest
        self.shown: tuple[Patch, ...] = ()
        self._groups: list[_Groups] = []
        self.go_button = Key("Let's go", objectName="primary")
        self.go_button.clicked.connect(self.closed)
        self.tour_button = Key("Show me")
        self.tour_button.clicked.connect(self.tour_wanted)
        for button in (self.go_button, self.tour_button):
            button.setMinimumSize(150, 52)
        self.area = QScrollArea(widgetResizable=True)
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        foot = QHBoxLayout()
        foot.setSpacing(12)
        foot.addStretch(1)
        foot.addWidget(self.go_button)
        foot.addWidget(self.tour_button)
        foot.addStretch(1)
        whole = QVBoxLayout(self)
        whole.setContentsMargins(0, 0, 0, 18)
        whole.setSpacing(14)
        whole.addWidget(self.area, 1)
        whole.addLayout(foot)

    def show_patches(self, patches: tuple[Patch, ...], opened: int, tour: bool = False) -> None:
        """The newest first. `opened`: how many are open; the others are folded."""
        self.shown, self.folds, self._groups = patches, {}, []
        self.tour_button.setVisible(tour)
        newest = patches[0]
        body = _Body(objectName="scrollBody")
        self._column = QWidget()
        self._column.setMaximumWidth(_WIDEST)
        column = QVBoxLayout(self._column)
        column.setSpacing(14)
        mark = QLabel()
        mark.setPixmap(QIcon(str(ICON)).pixmap(76, 76))
        mark.setAccessibleName(f"{PRODUCT} logo")
        self.title = wrapped(f"Update {newest.version}")
        self.about = wrapped(newest.about, "sectionTitle")
        self.about.setVisible(bool(newest.about))
        self.day = wrapped(newest.when, "muted")
        head = QVBoxLayout()
        head.setSpacing(4)
        head.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        for label in (self.title, self.about, self.day):
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            head.addWidget(label)
        if len(patches) == 1:
            column.addStretch(1)  # alone it stands a little above the middle
        column.addLayout(head)
        column.addSpacing(6)
        column.addWidget(self._made(newest))
        if len(patches) > 1:
            column.addSpacing(10)
        for place, patch in enumerate(patches[1:], 1):
            fold = Fold(f"Update {patch.version}",
                        ". ".join(filter(None, (patch.about.rstrip("."), patch.when))))
            groups = self._made(patch)
            fold.setChecked(place < opened)
            groups.setVisible(place < opened)
            fold.toggled.connect(groups.setVisible)
            self.folds[patch.version] = fold
            column.addWidget(fold)
            column.addWidget(groups)
        column.addStretch(2)
        outer = QHBoxLayout(body)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addStretch(1)
        outer.addWidget(self._column, 1000)
        outer.addStretch(1)
        self.area.setWidget(body)  # which throws the former one away
        self.setAccessibleDescription(". ".join(
            [f"Update {newest.version}", newest.about, *(group.accessibleName()
                                                         for group in self._groups[0].groups)]))
        self._fit()

    def _made(self, patch: Patch) -> _Groups:
        groups = _Groups(patch)
        self._groups.append(groups)
        return groups

    def open(self) -> None:
        """Called once it is in view."""
        self.area.verticalScrollBar().setValue(0)
        self.go_button.setFocus(Qt.FocusReason.OtherFocusReason)
        self.go_button.setAccessibleDescription(self.accessibleDescription())
        reveal(self.area, 26)

    def _fit(self) -> None:
        if not self._groups:
            return
        large = is_large(self.width(), self.height())
        wanted = _LARGE_LINES if large else _LINES
        if self.styleSheet() != wanted:
            self.setStyleSheet(wanted)
        side = page_margin(self.width())
        self._column.layout().setContentsMargins(side, 26 if self.height() > 700 else 12, side, 8)
        as_title(self.title, 46 if large else 34 if self.width() >= 700 else 28)
        for groups in self._groups:
            groups.fit(min(self.width(), _WIDEST) - 2 * side)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def minimumSizeHint(self) -> QSize:
        return QSize(420, 360)

    def paintEvent(self, event) -> None:
        """A quiet light from above, in the gold of the logo."""
        super().paintEvent(event)
        painter = QPainter(self)
        light = QLinearGradient(0, 0, 0, 240)
        light.setColorAt(0, colour("accent", 34))
        light.setColorAt(1, colour("accent", 0))
        painter.fillRect(0, 0, self.width(), 240, light)

    def keyPressEvent(self, event) -> None:
        bar, page = self.area.verticalScrollBar(), self.area.viewport().height()
        moves = {Qt.Key.Key_Down: 60, Qt.Key.Key_Up: -60, Qt.Key.Key_PageDown: page - 60,
                 Qt.Key.Key_PageUp: 60 - page, Qt.Key.Key_Home: -bar.maximum(),
                 Qt.Key.Key_End: bar.maximum()}
        if event.key() == Qt.Key.Key_Escape:
            self.closed.emit()
        elif event.key() in moves:
            bar.setValue(bar.value() + moves[event.key()])
        else:
            super().keyPressEvent(event)
