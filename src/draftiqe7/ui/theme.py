"""The dark theme: the palette and stylesheet for the whole application."""

from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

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
    "danger": "#c4606a",
    # Hints beside the written element name, never the only sign of it.
    "element_fire": "#d9694a", "element_ice": "#5aa7d6", "element_earth": "#7fae55",
    "element_light": "#e3cf86", "element_dark": "#9a78cf", "element_aether": "#6fc3b8",
}
RADIUS = 10  # of panels and cards; buttons and fields use 7
GAP = 12  # between panels; 8 inside them
PAGE = (12, 8, 12, 0)  # margins of every page; room for the light around the panels

# Titles use a serif that every Windows 10 and 11 has; everything else is Segoe UI.
TITLE_FONT = ["Palatino Linotype", "Book Antiqua", "Georgia", "serif"]
_TITLE = ", ".join(f'"{name}"' for name in TITLE_FONT)


def title_font(points: float, bold: bool = True) -> QFont:
    font = QFont(TITLE_FONT)
    font.setPointSizeF(points)
    font.setBold(bold)
    return font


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
QLabel#muted, QLabel#description { color: $muted; }
QLabel#caption { color: $muted; font-size: 8pt; font-weight: 600; letter-spacing: 1px; }

/* Buttons in the app draw themselves (controls.py). This also gives them their size, and
   covers the buttons of message boxes. */
QPushButton {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 1 $surface);
    color: $text; border: 1px solid $border; border-radius: 7px; padding: 7px 14px;
}
QPushButton:hover { background: $hover; border-color: $secondary; }
QPushButton:pressed { background: $window; }
QPushButton:focus, QPushButton:default { border-color: $secondary; }
QPushButton#primary { font-weight: 600; }
QPushButton#tool { padding: 6px; }

QLineEdit, QPlainTextEdit {
    background: $window; color: $text; border: 1px solid $border;
    border-radius: 7px; padding: 7px 10px; selection-background-color: $secondary_deep;
    selection-color: $text;
}
QLineEdit:hover, QPlainTextEdit:hover { border-color: $border_strong; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: $secondary; }
QLineEdit#search { font-size: 12pt; padding: 8px 10px; }

QTabWidget::pane { background: $surface; border: 1px solid $border; border-radius: 10px; top: -1px; }
QTabWidget#pages::pane { background: transparent; border: none; }
QTabBar::tab {
    background: transparent; color: $muted; padding: 9px 20px; margin-right: 2px;
    border: none; border-bottom: 2px solid transparent; font-weight: 600;
}
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $accent; }
QTabBar::tab:selected:focus { color: $accent_hover; }
QTabWidget#pages > QTabBar::tab { font-size: 11pt; padding: 12px 20px; }
QTabWidget#pages > QTabBar[tight="true"]::tab { padding: 12px 9px; margin-right: 0; }

QTableWidget {
    background: $surface; alternate-background-color: $alternate; color: $text;
    border: 1px solid $border; border-radius: 10px;
}
QTableWidget::item { padding: 0 10px; border-bottom: 1px solid #24222a; }
QTableWidget::item:hover { background: #211f28; }
QTableWidget::item:selected { background: $notice; color: $text; }
QHeaderView::section {
    background: $raised; color: $muted; border: none; border-bottom: 1px solid $border_strong;
    padding: 9px 10px; font-weight: 600;
}
QTableCornerButton::section { background: $raised; border: none; }

QFrame#panel, QFrame#heroPanel {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 0.35 $surface);
    border: 1px solid $border; border-radius: 10px;
}
QFrame#mine, QFrame#theirs {
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 $raised, stop: 0.35 $surface);
    border: 1px solid $border; border-radius: 10px;
}
QFrame#mine { border-top: 2px solid $accent; }
QFrame#theirs { border-top: 2px solid $secondary; }
QLabel#mineTitle, QLabel#theirsTitle, QLabel#dialogTitle { font-family: $title; font-size: 13pt; font-weight: 700; }
QLabel#mineTitle { color: $accent; }
QLabel#theirsTitle { color: $secondary; }
QLabel#dialogTitle { font-size: 16pt; color: $accent; }

QLabel#heroName { color: $accent; font-family: $title; font-size: 16pt; font-weight: 700; }
QPushButton#closePanel { padding: 0; }
QTabWidget#heroTabs QTabBar::tab { padding: 8px 12px; }
QTextBrowser#heroText { background: $surface; border: none; border-radius: 10px; padding: 6px; }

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
QComboBox QAbstractItemView::item { min-height: 28px; padding: 0 8px; border-radius: 5px; }
QComboBox QAbstractItemView::item:hover { background: $hover; }
QComboBox QAbstractItemView::item:selected { background: $secondary_deep; color: $accent_hover; }
QMessageBox QLabel { font-size: 10pt; }
QMessageBox QPushButton { min-width: 72px; }
""")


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

    def sizeFromContents(self, kind, option, size, widget=None):
        result = super().sizeFromContents(kind, option, size, widget)
        if kind == QStyle.ContentsType.CT_ComboBox:
            result.setHeight(max(result.height(), 30))  # as high as the buttons beside it
        return result

    def standardIcon(self, kind, option=None, widget=None):
        if kind not in self._MESSAGES:
            return super().standardIcon(kind, option, widget)
        from draftiqe7.ui.icons import icon  # it needs the colours of this module

        name, colour = self._MESSAGES[kind]
        return icon(name, colour)

    def drawComplexControl(self, control, option, painter, widget=None):
        spin = control == QStyle.ComplexControl.CC_SpinBox
        if control != QStyle.ComplexControl.CC_ComboBox and not spin:
            super().drawComplexControl(control, option, painter, widget)
            return
        c = self._colours
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        over = enabled and bool(option.state & QStyle.StateFlag.State_MouseOver)
        box = QRectF(option.rect).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        border = c["secondary"] if focused or over else c["border"]
        painter.setPen(QPen(QColor(border), 1))
        painter.setBrush(QColor(c["hover"] if over else c["raised"] if enabled else c["window"]))
        painter.drawRoundedRect(box, 7, 7)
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
        painter.restore()

    def drawPrimitive(self, element, option, painter, widget=None):
        if element != QStyle.PrimitiveElement.PE_IndicatorCheckBox:
            super().drawPrimitive(element, option, painter, widget)
            return
        c = self._colours
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        checked = bool(option.state & QStyle.StateFlag.State_On)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        border = c["accent"] if checked or focused else c["muted"]
        fill = c["accent"] if checked else c["surface"]
        if not enabled:
            border, fill = c["border"], c["disabled"] if checked else c["window"]

        box = QRectF(option.rect).adjusted(1, 1, -1, -1)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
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
        painter.restore()


def apply_theme(app: QApplication) -> None:
    """Make the whole application dark, whatever Windows itself is set to.

    Only once: doing it again would restyle everything that is open, which is slow.
    """
    c = COLOURS
    sheet = STYLESHEET.substitute(c, title=_TITLE)
    if app.styleSheet() == sheet and app.palette().color(QPalette.ColorRole.Window) == QColor(
            c["window"]):
        return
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
