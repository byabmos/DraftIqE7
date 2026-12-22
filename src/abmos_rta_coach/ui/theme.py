"""Light and dark themes: one stylesheet, two sets of colours."""

from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

LIGHT, DARK = "light", "dark"
THEME_LABELS = {LIGHT: "Light", DARK: "Dark"}

COLOURS = {
    LIGHT: {
        "window": "#f4f6fa", "surface": "#ffffff", "alternate": "#f8f9fc",
        "text": "#1b2233", "muted": "#5b6478", "disabled": "#9aa1b2",
        "border": "#dce0ea", "hover": "#eef1f8", "accent": "#3457d5",
        "accent_hover": "#2946b8", "on_accent": "#ffffff",
        "notice": "#fff4d6", "notice_border": "#ecd28a", "notice_text": "#5c4300",
    },
    DARK: {
        "window": "#12151c", "surface": "#1a1f29", "alternate": "#1e2430",
        "text": "#e7eaf2", "muted": "#a3abbd", "disabled": "#646c7e",
        "border": "#313849", "hover": "#262d3b", "accent": "#7b9bff",
        "accent_hover": "#96b0ff", "on_accent": "#0d1220",
        "notice": "#332b14", "notice_border": "#6b5a22", "notice_text": "#f3dc99",
    },
}

STYLESHEET = Template("""
QMainWindow, QDialog { background: $window; }
QLabel#appTitle { font-size: 18pt; font-weight: 600; }
QLabel#muted, QLabel#description { color: $muted; }
QLabel#notice {
    background: $notice; color: $notice_text; border: 1px solid $notice_border;
    border-radius: 8px; padding: 10px 14px;
}
QPushButton {
    background: $surface; color: $text; border: 1px solid $border;
    border-radius: 7px; padding: 7px 16px;
}
QPushButton:hover { background: $hover; border-color: $accent; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $disabled; border-color: $border; background: $window; }
QPushButton#primary { background: $accent; color: $on_accent; border-color: $accent; font-weight: 600; }
QPushButton#primary:hover { background: $accent_hover; }
QLineEdit {
    background: $surface; color: $text; border: 1px solid $border;
    border-radius: 7px; padding: 7px 10px;
}
QLineEdit:focus { border-color: $accent; }
QTabWidget::pane { background: $surface; border: 1px solid $border; border-radius: 10px; top: -1px; }
QTabBar::tab {
    background: transparent; color: $muted; padding: 9px 22px; margin-right: 4px;
    border: none; border-bottom: 3px solid transparent; font-weight: 600;
}
QTabBar::tab:hover { color: $text; }
QTabBar::tab:selected { color: $accent; border-bottom-color: $accent; }
QTableWidget {
    background: $surface; alternate-background-color: $alternate; color: $text;
    border: 1px solid $border; border-radius: 8px;
}
QTableWidget::item { padding: 0 10px; border-bottom: 1px solid $border; }
QHeaderView::section {
    background: $surface; color: $muted; border: none; border-bottom: 2px solid $border;
    padding: 9px 10px; font-weight: 600;
}
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#card:hover { border-color: $accent; }
QFrame#card QCheckBox { font-weight: 600; }
QScrollArea, QWidget#scrollBody { background: transparent; border: none; }
QToolTip { background: $surface; color: $text; border: 1px solid $accent; padding: 8px; }
""")


class _ThemeStyle(QProxyStyle):
    """Fusion, with checkboxes that stay clearly visible in both themes."""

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


def apply_theme(app: QApplication, theme: str) -> str:
    """Apply a theme and return the one used. Unknown names fall back to light."""
    theme = theme if theme in COLOURS else LIGHT
    c = COLOURS[theme]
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
    return theme
