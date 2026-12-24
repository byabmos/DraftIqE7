"""The one-time offer to set a roster from gear that is stored already.

For accounts imported with 0.9. It stands above the pages until it is answered, makes a
checked safety copy before it changes anything, and can be undone in one step.
"""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.backup.problems import BackupFileError
from draftiqe7.backup.restoring import copy_before_repair
from draftiqe7.db.repair import Plan, Repair
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.roster import Readiness
from draftiqe7.ui.controls import Button, Notice
from draftiqe7.ui.icons import icon
from draftiqe7.ui.saving import save

WORDS = {Readiness.READY: "Ready", Readiness.BUILT: "Built",
         Readiness.IN_PROGRESS: "In progress", Readiness.PLANNED: "Planned"}
LIST_HEIGHT = 150  # of the names under "Show"; longer lists are scrolled


def _plain(name: str = "") -> QLabel:
    label = QLabel(objectName=name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


def _speeds(count: int) -> str:
    return f"{count} hero gets its speed" if count == 1 else f"{count} heroes get their speed"


def summary(plan: Plan) -> str:
    """For example "16 become Planned (no gear). 61 heroes get their speed." """
    said = []
    for level, word in WORDS.items():
        found = [p for p in plan.readiness.values() if p.readiness is level]
        if found:
            why = " (no gear)" if level is Readiness.PLANNED else ""
            said.append(f"{len(found)} {'becomes' if len(found) == 1 else 'become'} "
                        f"{word}{why}.")
    if plan.speeds:
        said.append(f"{_speeds(len(plan.speeds))}.")
    if plan.by_hand:
        said.append(f"{len(plan.by_hand)} you set yourself stay as they are.")
    return " ".join(said)


class RepairStrip(QFrame):
    changed = Signal()  # heroes were set from their gear, or set back

    def __init__(self, connection: sqlite3.Connection, directory: Path,
                 catalog: Callable[[], HeroCatalog], parent=None) -> None:
        super().__init__(parent, objectName="panel")
        self._connection, self._directory, self._catalog = connection, directory, catalog
        self._repair = Repair(connection)
        self._profile_id: int | None = None
        self._done = False  # this run did the repair, and says so until closed

        self.title = _plain()
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        self.words = _plain("muted")
        self.problem = Notice(kind="error")
        self.names = _plain()
        self.listed = QScrollArea()
        self.listed.setWidgetResizable(True)
        self.listed.setWidget(self.names)
        self.listed.setMaximumHeight(LIST_HEIGHT)
        self.listed.setAccessibleName("Heroes that would change")
        self.mine = QCheckBox()

        self.yes = Button(icon("done", "on_accent"), "Yes, do it", objectName="primary")
        self.yes.clicked.connect(self.repair)
        self.show_button = Button("Show")
        self.show_button.setCheckable(True)
        self.show_button.toggled.connect(self._reveal)
        self.no = Button("No")
        self.no.clicked.connect(self.decline)
        self.undo_button = Button(icon("undo"), "Undo")
        self.undo_button.clicked.connect(self.undo)
        self.close_button = Button("Close")
        self.close_button.clicked.connect(self._close)
        row = QHBoxLayout()
        row.setSpacing(8)
        for button in (self.yes, self.show_button, self.no, self.undo_button,
                       self.close_button):
            row.addWidget(button)
        row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)
        for part in (self.title, self.words, self.listed, self.mine, self.problem):
            layout.addWidget(part)
        layout.addLayout(row)
        self.hide()

    def show_profile(self, profile_id: int) -> None:
        if profile_id != self._profile_id:
            self._profile_id, self._done = profile_id, False
            self.show_button.setChecked(False)
            self.mine.setChecked(False)
        try:
            plan = self._repair.offer(profile_id)
            undoable = self._repair.undoable(profile_id)
        except sqlite3.Error:
            self.hide()  # the pages report a database that cannot be read
            return
        if self._done and undoable:
            return  # what was said stays
        self._done = False
        if plan is None:
            self.hide()
            return
        self._offer(plan)

    def _offer(self, plan: Plan) -> None:
        self.title.setText("Set your heroes from their gear?")
        self.words.setText(summary(plan))
        names = {hero.id: hero.name for hero in self._catalog().heroes}
        lines = [f"{names.get(hero_id, hero_id)}: {WORDS[found.readiness]} "
                 f"({found.reason.lower()})"
                 for hero_id, found in plan.readiness.items()]
        lines += [f"{names.get(hero_id, hero_id)}: set by you, the gear says "
                  f"{WORDS[found.readiness]}" for hero_id, found in plan.by_hand.items()]
        self.names.setText("\n".join(lines) or "Only speeds are filled in.")
        self.mine.setText(f"Also change the {len(plan.by_hand)} I set myself")
        self.mine.setVisible(bool(plan.by_hand))
        self.problem.hide()
        self._buttons(offer=True)
        self.listed.setVisible(self.show_button.isChecked())
        self.show()

    def _buttons(self, offer: bool) -> None:
        for button in (self.yes, self.show_button, self.no):
            button.setVisible(offer)
        self.undo_button.setVisible(not offer)
        self.close_button.setVisible(not offer)

    def _reveal(self, shown: bool) -> None:
        self.show_button.setText("Hide" if shown else "Show")
        self.listed.setVisible(shown)

    def repair(self) -> None:
        try:
            copy_before_repair(self._connection, self._directory)
        except BackupFileError as error:
            self.problem.say(str(error), "error")
            return
        done: list[Plan] = []
        also = ()

        def apply() -> None:
            nonlocal also
            if self.mine.isChecked():
                also = self._repair.plan(self._profile_id).by_hand
            done.append(self._repair.apply(self._profile_id, also))

        if not save(self, apply):
            return
        self._done = True
        self.title.setText("Done")
        self.words.setText(f"{summary(done[0])} A safety copy of your data was made first.")
        self.listed.hide()
        self.mine.hide()
        self.problem.hide()
        self._buttons(offer=False)
        self.undo_button.setFocus()
        self.changed.emit()

    def decline(self) -> None:
        if save(self, lambda: self._repair.decline(self._profile_id)):
            self.hide()

    def undo(self) -> None:
        if not save(self, lambda: self._repair.undo(self._profile_id)):
            return
        self._done = False
        self.hide()
        self.changed.emit()

    def _close(self) -> None:
        self._done = False
        self.hide()
