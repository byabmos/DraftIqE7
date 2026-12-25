"""The boxes that narrow a list of heroes, the same in the pictures and in the list."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QSpinBox

from draftiqe7.catalog import ANY

FASTEST, SLOWEST = "fastest", "slowest"
ORDERS = {FASTEST: "Fastest first", SLOWEST: "Slowest first"}
TOP_SPEED = 999


class SteadyComboBox(QComboBox):
    """Ignores the mouse wheel so scrolling the list cannot change a choice."""

    def wheelEvent(self, event):
        event.ignore()


class SteadySpinBox(QSpinBox):
    def wheelEvent(self, event):
        event.ignore()


def choice_box(label: str, lines: list[tuple[str, object]]) -> QComboBox:
    box = SteadyComboBox()
    box.setAccessibleName(f"Filter by {label}")
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    box.addItem(f"Any {label}", ANY)
    for text, value in lines:
        box.addItem(text, value)
    return box


def filter_box(label: str, values: tuple[str, ...], unknown: bool) -> QComboBox:
    lines = [(value, value) for value in values]
    return choice_box(label, lines + ([(f"Unknown {label}", None)] if unknown else []))


def order_box() -> QComboBox:
    box = SteadyComboBox()
    box.setAccessibleName("Order of the list")
    box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
    box.addItem("Usual order", ANY)
    for value, text in ORDERS.items():
        box.addItem(text, value)
    return box


def speed_box(name: str) -> QSpinBox:
    box = SteadySpinBox()
    box.setRange(0, TOP_SPEED)
    box.setSpecialValueText("any")
    box.setKeyboardTracking(False)
    box.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
    box.setAccessibleName(name)
    return box


def choose(box: QComboBox, value: object) -> None:
    """The line that stands for this value; the first one, "any", if there is none."""
    place = next((n for n in range(box.count()) if value is not ANY and type(
        box.itemData(n)) is type(value) and box.itemData(n) == value), 0)
    box.blockSignals(True)
    box.setCurrentIndex(place)
    box.blockSignals(False)


def stored_speed(value: object) -> int:
    """A speed as it was stored, or 0 for any."""
    return value if type(value) is int and 0 < value <= TOP_SPEED else 0
