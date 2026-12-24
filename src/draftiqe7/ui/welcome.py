"""First steps: from no data to the first draft, shown above the screens until it is left.

It is a strip, not a box in the way: every screen stays usable, "Leave" closes it at any
time and Settings brings it back. Whether a step is done is read from what is really there.
"""

import json
import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QLabel, QSizePolicy, QVBoxLayout, QWidget

from draftiqe7.db.drafts import DraftRepository
from draftiqe7.db.repositories import AppSettings, ProfileRepository
from draftiqe7.draft.rules import current_rules
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import eligible_hero_ids
from draftiqe7.stats.rank import load_rank
from draftiqe7.ui.controls import Button
from draftiqe7.ui.icons import icon
from draftiqe7.ui.updates_section import Flow
from draftiqe7.updates.heroes import FIRST_SIZE

log = logging.getLogger("draftiqe7")

SETTING = "first_steps"  # "open" or "left"; absent on an installation that never saw them
OPEN, LEFT = "open", "left"

DATA, HEROES, PLAYSTYLE, LEAGUE, DRAFT = "data", "heroes", "playstyle", "league", "draft"


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    done: bool
    text: str  # what to do, or what was done


def _drafts_with_steps(drafts: DraftRepository, profile_id: int) -> list[dict]:
    """The stored drafts that hold at least one step."""
    found = []
    running = drafts.running(profile_id)
    for stored in [*([running] if running else []), *drafts.history(profile_id)]:
        try:
            record = json.loads(stored.record)
            if record["actions"]:
                found.append(record)
        except (ValueError, KeyError, TypeError, RecursionError):
            continue
    return found


def first_steps(profiles: ProfileRepository, drafts: DraftRepository, settings: AppSettings,
                catalog: HeroCatalog, profile_id: int) -> tuple[Step, ...]:
    """The five steps for one profile, as they stand."""
    profile = profiles.get(profile_id)
    ready = len(eligible_hero_ids(
        profiles.roster(profile_id), [hero.id for hero in catalog.heroes],
        include_built=profile.include_built))
    team = current_rules().team_size
    stored = _drafts_with_steps(drafts, profile_id)
    league = load_rank(settings, profile_id).current or next(
        (record.get("league") for record in stored if record.get("league")), None)
    styles = profiles.playstyles(profile_id)
    return (
        Step(DATA, "Hero data", bool(catalog.heroes),
             f"{len(catalog.heroes)} heroes are installed." if catalog.heroes else
             f"Press Collect hero data ({FIRST_SIZE}, once, needs the internet). If another PC "
             "of your household has it, press Import a data pack instead."),
        Step(HEROES, "Your heroes", ready >= team,
             f"{ready} of your heroes can be suggested." if ready >= team else
             f"On Roster, choose each hero you have geared and set it to Ready. A team needs "
             f"{team}; you have {ready}. Only Ready heroes are suggested."),
        Step(PLAYSTYLE, "Playstyle", bool(styles),
             "Chosen. It changes the order of suggestions, never who may be picked."
             if styles else
             "On Playstyle, tick how you like to win. You may tick several, or none."),
        Step(LEAGUE, "League", league is not None,
             "Set. The Draft screen has its own League box for the number of pre-bans."
             if league is not None else
             "On Statistics, set Your league now, so that figures of your league are used. On "
             "Draft, the League box sets the number of pre-bans."),
        Step(DRAFT, "First draft", bool(stored),
             "You have entered a draft. Suggestions appear beside the hero list."
             if stored else
             "On Draft, choose who picks first, type part of a hero's name and press Enter. "
             "Suggestions for your picks appear beside the list."),
    )


def is_open(settings: AppSettings, profiles: ProfileRepository,
            drafts: DraftRepository) -> bool:
    """Whether to show the steps at a start: until left, and on a fresh installation."""
    stated = settings.get(SETTING)
    if stated is not None:
        return stated == OPEN
    return not any(profiles.roster(profile.id) or drafts.history(profile.id)
                   or drafts.running(profile.id) for profile in profiles.list())


class WelcomeGuide(QFrame):
    """The strip. `steps` is asked for the state whenever `refresh` is called."""

    go = Signal(str)  # the key of the step the player wants to work on
    left = Signal()

    def __init__(self, steps: Callable[[], tuple[Step, ...]], parent: QWidget | None = None):
        super().__init__(parent, objectName="panel")
        self.setAccessibleName("First steps")
        # Only as high as its words: the screens below keep every other line.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self._steps = steps
        self._asked: str | None = None  # the step the player pressed
        self._asked_done = False  # whether it was done at that moment
        self.steps: tuple[Step, ...] = ()
        self.title = QLabel("First steps", objectName="heroName")
        self.buttons: dict[str, Button] = {}
        row = Flow(6)
        row.addWidget(self.title)
        for key in (DATA, HEROES, PLAYSTYLE, LEAGUE, DRAFT):
            button = Button()
            button.clicked.connect(lambda _=False, k=key: self._pressed(k))
            self.buttons[key] = button
            row.addWidget(button)
        self.leave_button = Button(icon("close"), "Leave")
        self.leave_button.setAccessibleName("Leave the first steps")
        self.leave_button.setToolTip("Close this. It comes back from Settings, First steps.")
        self.leave_button.clicked.connect(self.left)
        row.addWidget(self.leave_button)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setMinimumWidth(1)
        layout = QVBoxLayout(self)
        layout.setSpacing(5)
        layout.addLayout(row)
        layout.addWidget(self.text)
        self.set_compact(False)

    def set_compact(self, compact: bool) -> None:
        """One row only, while a notice above takes room: the window must still fit a small
        screen. The words of each step stay in its tooltip."""
        self.layout().setContentsMargins(12, *((2, 12, 2) if compact else (6, 12, 8)))
        self.text.setVisible(not compact)

    def _pressed(self, key: str) -> None:
        self._asked = key
        self._asked_done = any(step.key == key and step.done for step in self.steps)
        self.go.emit(key)
        self.refresh()

    def refresh(self) -> None:
        try:
            self.steps = self._steps()
        except (sqlite3.Error, ValueError):
            log.warning("The first steps could not be read", exc_info=True)
            return
        for number, step in enumerate(self.steps, 1):
            button = self.buttons[step.key]
            # A tick or a ring as well as the word, so that colour is never needed.
            button.setText(f"{'✓' if step.done else '○'} {number}. {step.title}")
            state = "done" if step.done else "open"
            button.setAccessibleName(f"Step {number}, {step.title}: {state}")
            button.setToolTip(f"<p style='width: 320px'>{state.capitalize()}. {step.text}</p>")
            button.setAccessibleDescription(step.text)
        asked = next((s for s in self.steps if s.key == self._asked), None)
        if asked is None or (asked.done and not self._asked_done):  # done: on to the next
            asked = next((s for s in self.steps if not s.done), None)
        if asked is None:
            self.text.setText("All steps are done. You can leave this; the user guide tells "
                              "the rest.")
            return
        number = self.steps.index(asked) + 1
        self.text.setText(f"{'Done' if asked.done else 'Next'} ({number}): {asked.text}")
