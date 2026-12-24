"""The one settings screen. Sections are added with `add_section`; there is never a second."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from draftiqe7.ui.theme import GAP, PAGE

WIDEST = 1560  # on very wide windows the settings stay together in the middle


class SettingsPage(QWidget):
    """A column of titled sections.

    A new section is one line in the main window:
    `self.settings_page.add_section("Display", DisplaySection(self.settings))`.
    A section is any widget that can become 600 wide and brings no scroll bar of its own.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        body = QWidget(objectName="scrollBody")
        self.column = QWidget(objectName="scrollBody")
        self.column.setMaximumWidth(WIDEST)
        middle = QHBoxLayout(body)
        middle.setContentsMargins(0, 0, 6, 12)
        middle.addStretch(1)
        middle.addWidget(self.column, 1000)
        middle.addStretch(1)
        self._sections = QVBoxLayout(self.column)
        self._sections.setContentsMargins(0, 0, 0, 0)
        self._sections.setSpacing(GAP)
        self._sections.addStretch()
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.addWidget(self.scroll)
        self.sections: dict[str, QWidget] = {}
        self._headings: dict[str, QLabel] = {}

    def add_section(self, title: str, content: QWidget) -> None:
        """Below the sections that are there already."""
        heading = QLabel(title, objectName="heroName")
        place = self._sections.count() - 1  # the stretch stays last
        self._sections.insertWidget(place, heading)
        self._sections.insertWidget(place + 1, content)
        content.setAccessibleName(title)
        self.sections[title], self._headings[title] = content, heading

    def show_section(self, title: str) -> None:
        self.scroll.verticalScrollBar().setValue(self._headings[title].y())
