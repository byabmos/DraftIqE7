"""Movement, the room between things and restoring defaults, in Settings.

Movement is a line of its own there; the rest stands under Advanced.

The choices belong to the installation and are stored with its other settings. A value that
cannot be read is taken as its default, so a damaged setting never keeps the app from
starting.

Restoring defaults sets these choices back and clears remembered filters, nothing else:
never the roster, readiness, playstyles, drafts, notes, consent, league or reviews.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QButtonGroup, QLabel, QVBoxLayout, QWidget

from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.ui import motion, theme
from draftiqe7.ui.controls import Button
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import row_of
from draftiqe7.ui.library_page import FILTERS as LIBRARY_FILTERS
from draftiqe7.ui.roster_page import FILTERS as ROSTER_FILTERS
from draftiqe7.ui.saving import save
from draftiqe7.ui.settings_page import Line

log = logging.getLogger("draftiqe7")

ANIMATIONS, DENSITY = "display_animations", "display_density"
STATS_FILTERS = "stats_filters:{}"  # as profile_stats stores them; a test keeps the two alike
# Where screens remember their filters, one place for each profile.
REMEMBERED = (ROSTER_FILTERS, LIBRARY_FILTERS, STATS_FILTERS)

ANIMATION_CHOICES = {
    motion.Mode.SYSTEM: ("Like Windows", "Moves unless Windows has animation effects off."),
    motion.Mode.ON: ("On", "Always moves."),
    motion.Mode.OFF: ("Off", "Nothing moves. Every colour, mark and message still shows."),
}
DENSITY_CHOICES = {
    theme.Density.COMFORTABLE: ("Normal", "The usual room between things."),
    theme.Density.COMPACT: ("Less", "Less room, so that more heroes and rows are in view. "
                                       "Text stays the same size."),
}


@dataclass(frozen=True)
class Display:
    animations: motion.Mode = motion.Mode.SYSTEM
    density: theme.Density = theme.Density.COMFORTABLE


def _read(settings: AppSettings, key: str, kind, default):
    try:
        return kind(settings.get(key))
    except (sqlite3.Error, ValueError, TypeError):
        return default  # nothing stored, or nothing this version knows


def load_display(settings: AppSettings) -> Display:
    return Display(_read(settings, ANIMATIONS, motion.Mode, Display.animations),
                   _read(settings, DENSITY, theme.Density, Display.density))


def _no_tick() -> QIcon:
    """An empty place as wide as the tick, so that choosing moves no button."""
    place = QPixmap(16, 16)
    place.fill(Qt.GlobalColor.transparent)
    return QIcon(place)


def apply_animations(app: QApplication, chosen: motion.Mode) -> None:
    motion.set_mode(chosen)
    motion.apply_system_effects(app)  # dropdown lists and tooltips follow


def apply_display(app: QApplication, display: Display) -> None:
    """Put the stored choices into use, as the app starts."""
    apply_animations(app, display.animations)
    theme.set_density(app, display.density)


class DisplaySection(QWidget):
    """Choices that count at once.

    One exception: while a draft is on the screen (`busy`), a new density waits until that
    draft is ended, so that nothing the player is about to click moves.
    """

    restored = Signal()  # remembered filters were cleared; screens showing them read anew

    def __init__(self, settings: AppSettings, profiles: ProfileRepository,
                 busy: Callable[[], bool] = lambda: False, parent=None) -> None:
        super().__init__(parent)
        self._settings, self._profiles, self._busy = settings, profiles, busy
        self._shown = load_display(settings)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.animations = self._choice("Movement", ANIMATION_CHOICES, self.choose_animations)
        self.movement = Line("play", "Movement", " ", tuple(self.animations.values()))
        self.animation_words = self.movement.words
        layout.addWidget(QLabel("ROOM BETWEEN THINGS", objectName="caption"))
        self.densities = self._choice("Room between things", DENSITY_CHOICES, self.choose_density)
        layout.addWidget(row_of(*self.densities.values()))
        self.density_words = QLabel(objectName="muted")
        self.density_words.setWordWrap(True)
        layout.addWidget(self.density_words)
        self.waiting = QLabel(
            "This comes into use when the draft that is open has ended, "
            "so that nothing moves under your hand.")
        self.waiting.setWordWrap(True)
        self.waiting.hide()
        layout.addWidget(self.waiting)

        self.restore_button = Button(icon("undo"), "Restore defaults")
        self.restore_button.clicked.connect(self.restore_defaults)
        layout.addSpacing(8)
        layout.addWidget(row_of(self.restore_button))
        about = QLabel(
            "Sets movement and the room between things back and clears the filters every "
            "screen remembers. Your heroes, readiness, playstyles, drafts, notes, consent, league and reviews "
            "stay as they are.", objectName="muted")
        about.setWordWrap(True)
        layout.addWidget(about)
        # Looks now and then whether a waiting density can be put into use.
        self._wait = QTimer(self, interval=500)
        self._wait.timeout.connect(self.apply_waiting)
        self._show()

    def _choice(self, name, choices, chosen):
        group = QButtonGroup(self)
        buttons = {}
        for value, (text, _) in choices.items():
            button = Button(text, checkable=True)
            button.setAccessibleName(f"{name}: {text}")
            button.clicked.connect(lambda _=False, v=value: chosen(v))
            group.addButton(button)
            buttons[value] = button
        return buttons

    def _show(self) -> None:
        for buttons, words, choices, value in (
            (self.animations, self.animation_words, ANIMATION_CHOICES, self._shown.animations),
            (self.densities, self.density_words, DENSITY_CHOICES, self._shown.density)):
            for each, button in buttons.items():
                button.setChecked(each is value)
                # the chosen one carries a tick: colour is never the only sign
                button.setIcon(icon("done", "accent") if each is value else _no_tick())
            words.setText(choices[value][1])

    def choose_animations(self, chosen: motion.Mode) -> None:
        if save(self, lambda: self._settings.set(ANIMATIONS, chosen.value)):
            self._shown = Display(chosen, self._shown.density)
            apply_animations(QApplication.instance(), chosen)
        self._show()  # also undoes on screen a choice that was not stored

    def choose_density(self, chosen: theme.Density) -> None:
        if save(self, lambda: self._settings.set(DENSITY, chosen.value)):
            self._shown = Display(self._shown.animations, chosen)
            self._use_density()
        self._show()

    def _use_density(self) -> None:
        wanted = self._shown.density
        later = wanted is not theme.density() and self._busy()
        self.waiting.setVisible(later)
        if later:
            self._wait.start()
        else:
            self._wait.stop()
            theme.set_density(QApplication.instance(), wanted)

    def apply_waiting(self) -> None:
        """Called while a density waits for the draft on the screen to end."""
        self._use_density()

    def restore_defaults(self) -> None:
        def clear() -> None:
            self._settings.set(ANIMATIONS, "")
            self._settings.set(DENSITY, "")
            for profile in self._profiles.list():
                for place in REMEMBERED:  # an empty choice, which a backup reads too
                    self._settings.set(place.format(profile.id), "{}")

        save(self, clear)
        self._shown = load_display(self._settings)
        apply_animations(QApplication.instance(), self._shown.animations)
        self._use_density()
        self._show()
        self.restored.emit()
