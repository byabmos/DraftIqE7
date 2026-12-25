"""The dark theme: the palette and stylesheet for the whole application, and its density.

Two densities share one look. Comfortable is the app as designed. Compact puts less room
between and inside things; it never makes text smaller. A part with a size of its own asks
`pick(comfortable, compact)`, and again in a method `fit_density` when the choice changes.
Gaps and margins of layouts need no code: they are tightened here, in one place. A part that
is made later calls `retidy` on itself once it is complete.

Nothing here is called by Qt while a stylesheet is being set (no event filter on the
application, no override of the style's polish): PySide crashed now and then with either.
"""

import gc
from collections.abc import Iterator
from enum import StrEnum
from string import Template

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QFormLayout,
    QGridLayout,
    QLayout,
    QProxyStyle,
    QStyle,
    QWidget,
)
from shiboken6 import isValid

# The one look: near-black and charcoal, gold first, purple second. Every screen takes
# its colours, sizes and type from here; see docs/design/visual_system.md.
COLOURS = {
    "window": "#0e0e11", "backdrop": "#121117", "surface": "#17171c", "raised": "#1f1f26", "alternate": "#1b1b21",
    "text": "#f0ece3", "muted": "#a9a3b0", "disabled": "#69646f",
    "border": "#302e38", "border_strong": "#484452", "hover": "#282631",
    "accent": "#d8b24a", "accent_hover": "#ecca6c", "accent_deep": "#8a6a1f",
    "on_accent": "#171307",
    "secondary": "#9d82d6", "opponent": "#bda6ee", "black": "#000000", "secondary_deep": "#3a2d5c",
    "notice": "#211c2e", "notice_border": "#5c4b86", "notice_text": "#ded4f4",
    "danger": "#c4606a", "danger_text": "#e08a93",
    # Hints beside the written element name, never the only sign of it.
    "element_fire": "#d9694a", "element_ice": "#5aa7d6", "element_earth": "#7fae55",
    "element_light": "#e3cf86", "element_dark": "#9a78cf", "element_aether": "#6fc3b8",
}
RADIUS = 16  # of panels and cards
CORNER = 12  # of buttons and fields
# Sizes of letters in points at 100%, for the four pages: docs/design/redesign.md, section 5.
TYPE = {"page": 40, "section": 18, "text": 11, "small": 11, "large_text": 14, "large_small": 12}
GAP = 12  # between panels; 8 inside them
PAGE = (12, 8, 12, 0)  # margins of every page; room for the light around the panels
LEAST_POINTS = 11.0  # no text on a page is smaller than this, in either density
_WINDOWS = 9.0  # the size Windows uses for its own text while nobody has made it larger
# A widget with this property keeps the margins it was given; it minds density itself.
OWN_DENSITY = "ownDensity"
# On large and tall screens everything takes a step up. A plain setFont does not reach what
# the app's stylesheet has touched, so a page puts this on itself.
LARGE_TEXT = """QWidget { font-size: 14pt; } QLabel#caption { font-size: 12pt; }
QLabel#heroName { font-size: 21pt; } QLineEdit#search { font-size: 16pt; }
QLabel#dialogTitle { font-size: 21pt; } QLabel#mineTitle, QLabel#theirsTitle { font-size: 18pt; }
QLabel#lineTitle, QLabel#reminderTitle { font-size: 17pt; }
QLabel#sectionTitle { font-size: 22pt; } FadeLabel { font-size: 20pt; }"""


class Density(StrEnum):
    COMFORTABLE = "comfortable"
    COMPACT = "compact"


_density = Density.COMFORTABLE


def density() -> Density:
    return _density


def pick(comfortable: int, compact: int) -> int:
    """The size that belongs to the density in use."""
    return compact if _density is Density.COMPACT else comfortable


def tighten(value: int) -> int:
    """A gap or margin in the Compact density.

    Hairlines stay, so that lines and rings are not clipped. So does anything wide: it is
    room kept for something drawn there, or centring on a wide screen, not air.
    """
    return value if value <= 4 or value > 24 else max(4, round(value * 0.6))


def page_margin(width: int) -> int:
    """The room at both sides of a page: air where there is some, none to waste else."""
    return 40 if width >= 1000 else 24 if width >= 700 else 16


def is_large(width: int, height: int) -> bool:
    """A very large display, or an upright one, which is read from farther away: there text
    and cards take a step up instead of only more."""
    return (min(width, height) >= 1300 and max(width, height) >= 2300
            or width >= 860 and height >= 1300)


# The room inside standard controls, comfortable and compact. Text sizes are the same in both.
_ROOM = {
    "button": ("8px 16px", "4px 10px"), "tool": ("7px", "4px"),
    "field": ("8px 12px", "4px 8px"), "search": ("9px 12px", "5px 8px"),
    "tab": ("9px 20px", "5px 14px"), "page_tab": ("12px 20px", "8px 16px"),
    "tight_tab": ("12px 9px", "8px 8px"), "narrow_tab": ("12px 4px", "8px 4px"), "hero_tab": ("8px 12px", "5px 10px"),
    "cell": ("0 10px", "0 6px"), "header": ("9px 10px", "5px 8px"),
    "choice": ("28px", "24px"), "hero_text": ("6px", "3px"),
}

# Titles use a serif that every Windows 10 and 11 has; everything else is Segoe UI.
TITLE_FONT = ["Palatino Linotype", "Book Antiqua", "Georgia", "serif"]
_TITLE = ", ".join(f'"{name}"' for name in TITLE_FONT)


def title_font(points: float, bold: bool = True) -> QFont:
    font = QFont(TITLE_FONT)
    font.setPointSizeF(points)
    font.setBold(bold)
    return font


def as_title(label: QWidget, points: float) -> None:
    """Make a label the title of its page. By stylesheet, since a page that has put
    LARGE_TEXT on itself no longer listens to setFont."""
    label.setStyleSheet(f"font-family: {_TITLE}; font-size: {points}pt; font-weight: 700;")


STYLESHEET = Template("""
QMainWindow { background: $window; }
QDialog {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #1c1827, stop: 0.35 $backdrop, stop: 1 $window);
}
QWidget#root {
    background: qradialgradient(cx: 0.5, cy: -0.05, radius: 1.15, fx: 0.5, fy: -0.05,
        stop: 0 #241d34, stop: 0.3 #17141f, stop: 0.6 $backdrop, stop: 1 #0b0b0e);
}
QLabel#appTitle { color: $accent; font-size: 17pt; font-weight: 700; }
QLabel#matchTitle { color: $muted; font-size: 13pt; font-weight: 600; }
QPushButton#switch { padding: 6px 14px; }
QLabel#sectionTitle { font-size: 18pt; font-weight: 600; }
QLabel#reminderTitle { font-size: 13pt; font-weight: 600; }
QFrame#reminder { background: $notice; border: 1px solid $notice_border; border-radius: $radius; }
QLabel#lineTitle { font-size: 14pt; font-weight: 600; }
QFrame#line { background: transparent; border: none; border-top: 1px solid $border; }
QPushButton#link { padding: 6px 2px 9px 2px; text-align: left; }
QLabel#muted, QLabel#description { color: $muted; }
QLabel#caption { color: $muted; font-size: 11pt; font-weight: 600; letter-spacing: 1px; }

/* Buttons in the app draw themselves (controls.py). This also gives them their size, and
   covers the buttons of message boxes. */
QPushButton {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 1 $surface);
    color: $text; border: 1px solid $border; border-radius: $corner; padding: $button;
}
QPushButton:hover { background: $hover; border-color: $secondary; }
QPushButton:pressed { background: $window; }
QPushButton:focus, QPushButton:default { border-color: $secondary; }
QPushButton#primary { font-weight: 600; }
QPushButton#tool { padding: $tool; }

QLineEdit, QPlainTextEdit {
    background: $window; color: $text; border: 1px solid $border;
    border-radius: $corner; padding: $field; selection-background-color: $secondary_deep;
    selection-color: $text;
}
QLineEdit:hover, QPlainTextEdit:hover { border-color: $border_strong; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: $secondary; }
QLineEdit#search { font-size: 13pt; padding: $search; }

QTabWidget::pane { background: $surface; border: 1px solid $border; border-radius: $radius; top: -1px; }
QTabWidget#pages::pane { background: transparent; border: none; }
QTabBar::tab {
    background: transparent; color: $muted; padding: $tab; margin-right: 2px;
    border: none; border-bottom: 2px solid transparent; font-weight: 600;
}
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $accent; }
QTabBar::tab:selected:focus { color: $accent_hover; }
QTabWidget#pages > QTabBar::tab { font-size: 13pt; padding: $page_tab; }
QTabWidget#pages > QTabBar[tight="true"]::tab { padding: $tight_tab; margin-right: 0; }
QTabWidget#pages > QTabBar[narrow="true"]::tab { padding: $narrow_tab; }

QTableWidget {
    background: $surface; alternate-background-color: $alternate; color: $text;
    border: 1px solid $border; border-radius: $radius;
}
QTableWidget::item { padding: $cell; border-bottom: 1px solid #24222a; }
QTableWidget::item:hover { background: #211f28; }
QTableWidget::item:selected { background: $notice; color: $text; }
QHeaderView::section {
    background: $raised; color: $muted; border: none; border-bottom: 1px solid $border_strong;
    padding: $header; font-weight: 600;
}
QTableCornerButton::section { background: $raised; border: none; }

QFrame#panel, QFrame#heroPanel {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 0.35 $surface);
    border: 1px solid $border; border-radius: $radius;
}
QFrame#mine, QFrame#theirs {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 0.35 $surface);
    border: 1px solid $border; border-radius: $radius;
}
QFrame#mine { border-top: 2px solid $accent; }
QFrame#theirs { border-top: 2px solid $secondary; }
QLabel#mineTitle, QLabel#theirsTitle, QLabel#dialogTitle { font-family: $title; font-size: 13pt; font-weight: 700; }
QLabel#mineTitle { color: $accent; }
QLabel#theirsTitle { color: $secondary; }
QLabel#dialogTitle { font-size: 16pt; color: $accent; }

QLabel#heroName { color: $accent; font-family: $title; font-size: 16pt; font-weight: 700; }
QPushButton#closePanel { padding: 0; }
QTabWidget#heroTabs QTabBar::tab { padding: $hero_tab; }
QTextBrowser#heroText { background: $surface; border: none; border-radius: $radius; padding: $hero_text; }

QListView#heroGrid { background: transparent; border: none; padding: 0; }
QFrame#card QCheckBox { font-size: 11pt; font-weight: 600; }
QScrollArea, QWidget#scrollBody { background: transparent; border: none; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle { background: $border_strong; border-radius: 3px; }
QScrollBar::handle:vertical { min-height: 32px; }
QScrollBar::handle:horizontal { min-width: 32px; }
QScrollBar::handle:hover { background: $secondary; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: $raised; color: $text; border: 1px solid $border_strong; padding: 7px; }

QComboBox QAbstractItemView {
    background: $raised; color: $text; border: 1px solid $border_strong; outline: none;
    padding: 4px; selection-background-color: $secondary_deep; selection-color: $text;
}
QComboBox QAbstractItemView::item { min-height: $choice; padding: 0 8px; border-radius: 5px; }
QComboBox QAbstractItemView::item:hover { background: $hover; }
QComboBox QAbstractItemView::item:selected { background: $secondary_deep; color: $accent_hover; }
QMessageBox QLabel { font-size: 11pt; }
QMessageBox QPushButton { min-width: 72px; }
""")


# Looked up once: Qt asks the style for sizes thousands of times, and each look costs.
_COMBO = QStyle.ContentsType.CT_ComboBox
_COMBO_BOX = QStyle.ComplexControl.CC_ComboBox
_SPIN_BOX = QStyle.ComplexControl.CC_SpinBox
_CHECKBOX = QStyle.PrimitiveElement.PE_IndicatorCheckBox
_ENABLED, _FOCUS = QStyle.StateFlag.State_Enabled, QStyle.StateFlag.State_HasFocus
_OVER, _CHECKED = QStyle.StateFlag.State_MouseOver, QStyle.StateFlag.State_On


class _ThemeStyle(QProxyStyle):
    """Fusion, with the controls and message icons that fit the dark theme."""

    _MESSAGES = {
        QStyle.StandardPixmap.SP_MessageBoxQuestion: ("question", "secondary"),
        QStyle.StandardPixmap.SP_MessageBoxInformation: ("info", "accent"),
        QStyle.StandardPixmap.SP_MessageBoxWarning: ("report", "accent"),
        QStyle.StandardPixmap.SP_MessageBoxCritical: ("report", "danger"),
    }

    def __init__(self, colours: dict[str, str]):
        super().__init__("Fusion")
        self._colours = colours
        self._pictures: dict[tuple, QPixmap] = {}

    def sizeFromContents(self, kind, option, size, widget=None):
        result = super().sizeFromContents(kind, option, size, widget)
        if kind == _COMBO:
            result.setHeight(max(result.height(), pick(30, 26)))  # as high as the buttons
        return result

    def standardIcon(self, kind, option=None, widget=None):
        if kind not in self._MESSAGES:
            return super().standardIcon(kind, option, widget)
        from draftiqe7.ui.icons import icon  # it needs the colours of this module

        name, colour = self._MESSAGES[kind]
        return icon(name, colour)

    def drawComplexControl(self, control, option, painter, widget=None):
        spin = control == _SPIN_BOX
        if control != _COMBO_BOX and not spin:
            super().drawComplexControl(control, option, painter, widget)
            return
        state = option.state
        enabled = bool(state & _ENABLED)
        focused = bool(state & _FOCUS)
        over = enabled and bool(state & _OVER)
        self._blit(painter, option.rect, ("field", spin, enabled, focused, over),
                   lambda paint, rect: self._field(paint, rect, spin, enabled, focused, over))

    def drawPrimitive(self, element, option, painter, widget=None):
        if element != _CHECKBOX:
            super().drawPrimitive(element, option, painter, widget)
            return
        state = option.state
        enabled = bool(state & _ENABLED)
        checked = bool(state & _CHECKED)
        focused = bool(state & _FOCUS)
        self._blit(painter, option.rect, ("check", enabled, checked, focused),
                   lambda paint, rect: self._check(paint, rect, enabled, checked, focused))

    def _blit(self, painter, rect, key, draw) -> None:
        """A control of one size and state looks the same in every row: drawn once."""
        ratio = painter.device().devicePixelRatioF()
        key = (*key, rect.width(), rect.height(), ratio)
        picture = self._pictures.get(key)
        if picture is None:
            if len(self._pictures) >= 200:  # a few kilobytes each
                self._pictures.clear()
            picture = QPixmap(round(rect.width() * ratio), round(rect.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.GlobalColor.transparent)
            paint = QPainter(picture)
            paint.setRenderHint(QPainter.RenderHint.Antialiasing)
            draw(paint, QRect(0, 0, rect.width(), rect.height()))
            paint.end()
            self._pictures[key] = picture
        painter.drawPixmap(rect.topLeft(), picture)

    def _field(self, painter, rect, spin, enabled, focused, over) -> None:
        """The box of a drop-down list or a number, with its arrows."""
        c = self._colours
        box = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
        border = c["secondary"] if focused or over else c["border"]
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(c["hover"] if over else c["raised"] if enabled else c["window"]))
        painter.drawRoundedRect(box, 9, 9)
        pen = QPen(QColor(c["muted"] if enabled else c["disabled"]), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        x, y = box.right() - 13, box.center().y()
        if spin:  # the buttons stay where Fusion puts them, one above the other
            for middle, tip in ((y - 6, -1), (y + 6, 1)):
                painter.drawPolyline([QPointF(x + 1, middle - tip * 1.5),
                                      QPointF(x + 4, middle + tip * 1.5),
                                      QPointF(x + 7, middle - tip * 1.5)])
        else:
            painter.drawPolyline(
                [QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])

    def _check(self, painter, rect, enabled, checked, focused) -> None:
        c = self._colours
        border = c["accent"] if checked or focused else c["muted"]
        fill = c["accent"] if checked else c["surface"]
        if not enabled:
            border, fill = c["border"], c["disabled"] if checked else c["window"]
        box = QRectF(rect).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(border), 1.4))
        painter.setBrush(QColor(fill))
        painter.drawRoundedRect(box, 3, 3)
        if checked:
            pen = QPen(QColor(c["on_accent"]), 2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            painter.setPen(pen)
            x, y, w, h = box.x(), box.y(), box.width(), box.height()
            painter.drawPolyline(
                [
                    QPointF(x + 0.22 * w, y + 0.52 * h),
                    QPointF(x + 0.43 * w, y + 0.72 * h),
                    QPointF(x + 0.78 * w, y + 0.30 * h),
                ]
            )


def stylesheet() -> str:
    """The style of standard controls, in the density in use."""
    at = 1 if _density is Density.COMPACT else 0
    room = {name: sizes[at] for name, sizes in _ROOM.items()}
    return STYLESHEET.substitute(
        COLOURS, title=_TITLE, radius=f"{RADIUS}px", corner=f"{CORNER}px", **room)


# Where the values as designed are kept while a layout is tightened.
_FULL, _SET = "fullRoom", "tightRoom"


def _values(layout: QLayout) -> list[int]:
    margins = layout.contentsMargins()
    values = [margins.left(), margins.top(), margins.right(), margins.bottom()]
    if isinstance(layout, QGridLayout | QFormLayout):
        return values + [layout.horizontalSpacing(), layout.verticalSpacing()]
    return values + [layout.spacing()]


def _set_values(layout: QLayout, values: list[int]) -> None:
    layout.setContentsMargins(*values[:4])
    spacing = values[4:]
    if isinstance(layout, QGridLayout | QFormLayout):
        if spacing[0] >= 0:
            layout.setHorizontalSpacing(spacing[0])
        if spacing[1] >= 0:
            layout.setVerticalSpacing(spacing[1])
    elif spacing[0] >= 0:
        layout.setSpacing(spacing[0])


def _tidy(layout: QLayout, tight: bool) -> None:
    """Tighten this layout and those inside it, or give them their designed room back.

    Safe to repeat. A value that is no longer the one set here was set anew by its screen,
    for example for another window shape, and becomes the designed one.
    """
    now = _values(layout)
    full = layout.property(_FULL)
    if full is None:
        full = now
    else:  # value by value: a screen may set its gap anew and leave its margins
        full = [new if new != done else old
                for old, done, new in zip(full, layout.property(_SET), now, strict=True)]
    wanted = [tighten(value) for value in full] if tight else full
    if wanted != now:
        _set_values(layout, wanted)
    if tight:
        layout.setProperty(_FULL, full)
        layout.setProperty(_SET, _values(layout))
    else:
        layout.setProperty(_FULL, None)
        layout.setProperty(_SET, None)
    for place in range(layout.count()):
        inner = layout.itemAt(place).layout()
        if inner is not None:
            _tidy(inner, tight)


def _tidy_widget(widget: QWidget, tight: bool) -> None:
    layout = widget.layout()
    if layout is not None and not widget.property(OWN_DENSITY):
        _tidy(layout, tight)


def retidy(root: QWidget) -> None:
    """For a part made or rearranged after the density was chosen."""
    if _density is Density.COMPACT:
        for widget in (root, *root.findChildren(QWidget)):
            _tidy_widget(widget, True)


def _every_widget(app: QApplication) -> Iterator[QWidget]:
    """Every widget, each fetched from its parent just before its turn. A list of all of them,
    made at the start, once named one that was gone by its turn (2026-12-25, seen once)."""
    waiting = [window for window in app.topLevelWidgets() if window.parentWidget() is None]
    while waiting:
        widget = waiting.pop()
        if not isValid(widget):
            continue
        yield widget
        if isValid(widget):
            waiting += widget.findChildren(
                QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)


def set_density(app: QApplication, chosen: Density) -> None:
    """Change the density of the whole app at once, without a restart."""
    global _density
    if Density(chosen) is _density:
        return
    _density = Density(chosen)
    app.setStyleSheet(stylesheet())  # every widget is told that its style changed
    # Parts of Qt's own in this list are not told apart from deleted ones by Python. So nothing
    # may be deleted while it is gone through: neither by the garbage collector, which can end
    # a closed window at any moment, nor by a part that rebuilds itself.
    gc.collect()
    collecting = gc.isenabled()
    gc.disable()
    try:
        own_sizes = []
        for widget in _every_widget(app):
            _tidy_widget(widget, _density is Density.COMPACT)
            if hasattr(widget, "fit_density"):
                own_sizes.append(widget)
    finally:
        if collecting:
            gc.enable()
    for widget in own_sizes:
        if isValid(widget):
            widget.fit_density()


def _set_text(app: QApplication) -> None:
    """The size of all text that has none of its own, once for each run. Whoever has made
    text larger in Windows gets as much more here."""
    if app.property("pageText"):
        return
    app.setProperty("pageText", True)
    font = app.font()
    more = max(0.0, font.pointSizeF() - _WINDOWS)
    font.setPointSizeF(TYPE["text"] + more)
    app.setFont(font)


def apply_theme(app: QApplication) -> None:
    """Make the whole application dark, whatever Windows itself is set to.

    Only once: doing it again would restyle everything that is open, which is slow.
    """
    c = COLOURS
    sheet = stylesheet()
    if app.styleSheet() == sheet and app.palette().color(QPalette.ColorRole.Window) == QColor(
            c["window"]):
        return
    _set_text(app)
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)  # also the Windows title bar
    # Fusion looks the same on every Windows version and obeys the palette.
    app.setStyle(_ThemeStyle(c))

    palette = QPalette()
    roles = {
        "Window": "window", "WindowText": "text", "Base": "surface",
        "AlternateBase": "alternate", "Text": "text", "Button": "surface",
        "ButtonText": "text", "Highlight": "accent", "HighlightedText": "on_accent",
        "ToolTipBase": "surface", "ToolTipText": "text", "PlaceholderText": "muted",
    }
    for role, name in roles.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(c[name]))
    for role in ("WindowText", "Text", "ButtonText"):
        palette.setColor(
            QPalette.ColorGroup.Disabled,
            getattr(QPalette.ColorRole, role),
            QColor(c["disabled"]),
        )
    app.setPalette(palette)
    app.setStyleSheet(sheet)
