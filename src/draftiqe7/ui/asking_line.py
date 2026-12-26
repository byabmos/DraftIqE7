"""The one switch for the questions after a draft, in Settings."""

from collections.abc import Callable

from draftiqe7.asking import switch
from draftiqe7.ui.controls import Button
from draftiqe7.ui.saving import save
from draftiqe7.ui.settings_page import Line

TITLE = "Ask me after a draft"
WORDS = "Why you went your own way, and what decided the battle. Answers stay on this PC."


class AskingLine(Line):
    def __init__(self, settings, changed: Callable[[], object]) -> None:
        self._settings, self._changed = settings, changed
        self.buttons = {on: Button(words, checkable=True)
                        for on, words in ((True, "On"), (False, "Off"))}
        for on, button in self.buttons.items():
            button.setAccessibleName(f"{TITLE}: {button.text()}")
            button.clicked.connect(lambda _=False, value=on: self.turn(value))
        super().__init__("question", TITLE, WORDS, tuple(self.buttons.values()))
        self._show(switch.is_on(settings))

    def turn(self, on: bool) -> None:
        if save(self, lambda: switch.turn(self._settings, on)):
            self._show(on)
            self._changed()
        else:
            self._show(not on)

    def _show(self, on: bool) -> None:
        for value, button in self.buttons.items():
            button.setChecked(value is on)
            button.setText(f"{'✓ ' if value is on else ''}{'On' if value else 'Off'}")
