"""The dark theme: the palette and stylesheet for the whole application."""

from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

# The one look: charcoal, gold, and purple as the second accent.
COLOURS = {
    "window": "#131315", "surface": "#1c1c1f", "alternate": "#212125",
    "text": "#ece9e2", "muted": "#aca7b0", "disabled": "#6b6770",
    "border": "#35333a", "hover": "#2a2830", "accent": "#d4af37",
    "accent_hover": "#e6c660", "on_accent": "#171307", "secondary": "#9d82d6",
    "notice": "#252030", "notice_border": "#5c4b86", "notice_text": "#ded4f4",
}

STYLESHEET = Template("""
QMainWindow, QDialog { background: $window; }
QLabel#appTitle { color: $accent; font-size: 18pt; font-weight: 700; }
QLabel#muted, QLabel#description { color: $muted; }
QLabel#notice {
    background: $notice; color: $notice_text; border: 1px solid $notice_border;
    border-radius: 8px; padding: 10px 14px;
}
QPushButton {
    background: $surface; color: $text; border: 1px solid $border;
    border-radius: 7px; padding: 7px 16px;
}
QPushButton:hover { background: $hover; border-color: $secondary; }
QPushButton:focus { border-color: $secondary; }
QPushButton:disabled { color: $disabled; border-color: $border; background: $window; }
QPushButton#primary { background: $accent; color: $on_accent; border-color: $accent; font-weight: 600; }
QPushButton#primary:hover { background: $accent_hover; }
QLineEdit {
    background: $surface; color: $text; border: 1px solid $border;
    border-radius: 7px; padding: 7px 10px;
}
QLineEdit:focus { border-color: $secondary; }
QTabWidget::pane { background: $surface; border: 1px solid $border; border-radius: 10px; top: -1px; }
QTabBar::tab {
    background: transparent; color: $muted; padding: 9px 22px; margin-right: 4px;
    border: none; border-bottom: 3px solid transparent; font-weight: 600;
}
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $accent; border-bottom-color: $secondary; }
QTableWidget {
    background: $surface; alternate-background-color: $alternate; color: $text;
    border: 1px solid $border; border-radius: 8px;
}
QTableWidget::item { padding: 0 10px; border-bottom: 1px solid $border; }
QHeaderView::section {
    background: $surface; color: $muted; border: none; border-bottom: 2px solid $border;
    padding: 9px 10px; font-weight: 600;
}
QTableWidget::item:selected { background: $notice; color: $text; }
QFrame#heroPanel { background: $window; border: 1px solid $notice_border; border-radius: 10px; }
QLabel#heroName { color: $accent; font-size: 14pt; font-weight: 700; }
QPushButton#closePanel { padding: 0; font-size: 13pt; }
QTabWidget#heroTabs QTabBar::tab { padding: 8px 12px; }
QTextBrowser#heroText { background: $surface; border: none; border-radius: 10px; padding: 6px; }
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#card:hover { border-color: $secondary; }
QFrame#card QCheckBox { font-weight: 600; }
QScrollArea, QWidget#scrollBody { background: transparent; border: none; }
QToolTip { background: $surface; color: $text; border: 1px solid $secondary; padding: 8px; }
""")


class _ThemeStyle(QProxyStyle):
    """Fusion, with checkboxes that stay clearly visible on the dark background."""

    def __init__(self, colours: dict[str, str]):
        super().__init__("Fusion")
        self._colours = colours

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
    """Make the whole application dark, whatever Windows itself is set to."""
    c = COLOURS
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
    app.setStyleSheet(STYLESHEET.substitute(c))
