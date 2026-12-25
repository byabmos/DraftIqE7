"""One page that holds others, with a quiet switch between them unless they have ways of
their own."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from draftiqe7.ui.controls import Button


class Halves(QWidget):
    changed = Signal()  # another half is in view

    def __init__(self, name: str, switch: bool = True) -> None:
        """`switch`: False where the pages lead to each other with buttons of their own."""
        super().__init__()
        self._switch = switch
        self.setAccessibleName(name)
        self.pages = QStackedWidget()
        self.buttons: dict[str, Button] = {}
        self._apart: set[str] = set()
        self._group = QButtonGroup(self)
        self._bar = QWidget()
        self._row = QHBoxLayout(self._bar)
        self._row.setContentsMargins(12, 4, 12, 0)
        self._row.setSpacing(4)
        self._row.addStretch(1)
        self._row.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._bar)
        layout.addWidget(self.pages, 1)
        self._bar.hide()

    def put(self, name: str, widget: QWidget) -> None:
        """The first one is in view at the start."""
        button = Button(name, checkable=True, objectName="switch")
        button.setAccessibleName(f"{self.accessibleName()}: {name}")
        button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        button.clicked.connect(lambda _=False, one=name: self.show_page(self._at(one)))
        self._group.addButton(button)
        self._row.insertWidget(1 + len(self.buttons), button)
        self.buttons[name] = button
        self.pages.addWidget(widget)
        button.setChecked(len(self.buttons) == 1)
        self._bar.setVisible(self._switch and len(self.buttons) > 1)

    def set_apart(self, name: str) -> None:
        """This one opens from another page; only while it is in view it stands in the switch."""
        self._apart.add(name)
        self._show_buttons()

    def _show_buttons(self) -> None:
        for name in self._apart:
            self.buttons[name].setVisible(self._at(name) is self.pages.currentWidget())

    def _at(self, name: str) -> QWidget:
        return self.pages.widget(list(self.buttons).index(name))

    def replace(self, old: QWidget, new: QWidget) -> None:
        shown = self.pages.currentWidget() is old
        self.pages.insertWidget(self.pages.indexOf(old), new)
        self.pages.removeWidget(old)
        if shown:
            self.pages.setCurrentWidget(new)

    def show_page(self, widget: QWidget) -> None:
        if widget is self.pages.currentWidget():
            return
        self.pages.setCurrentWidget(widget)
        list(self.buttons.values())[self.pages.indexOf(widget)].setChecked(True)
        self._show_buttons()
        self.changed.emit()  # the window lets the new page rise into place
