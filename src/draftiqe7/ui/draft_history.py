"""The player's earlier drafts: result, note, deletion and consent."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.draft.rules import RuleSet
from draftiqe7.draft.state import Draft, Side
from draftiqe7.models.hero import Hero
from draftiqe7.ui.cards import TeamFaces
from draftiqe7.ui.controls import Button, Empty
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save

HEADERS = ["Started", "League", "First pick", "My team", "Opponent", "Result", "Note"]
STARTED, LEAGUE, FIRST, MY_TEAM, THEIR_TEAM, RESULT, NOTE = range(len(HEADERS))


class DraftHistory(QDialog):
    def __init__(
        self,
        drafts: DraftRepository,
        profile_id: int,
        rules: dict[str, RuleSet],
        name: Callable[[str], str],
        parent=None,
        hero: Callable[[str], Hero | None] = lambda _: None,
        pictures: HeroPictures | None = None,
        free: Callable[[], bool] = lambda: True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("My drafts")
        self.resize(1080, 520)
        self._drafts, self._profile_id = drafts, profile_id
        self._rules, self._name, self._hero = rules, name, hero
        self._free = free  # whether no draft is on the screen, saved or not

        self.summary = QLabel(objectName="muted")
        self.empty = Empty("history")
        self.empty.say("No drafts yet", "A draft appears here after End draft.")
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for column in (MY_TEAM, THEIR_TEAM, NOTE):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(RESULT, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(RESULT, 130)
        if pictures is not None:
            faces = TeamFaces(pictures, self)
            for column in (MY_TEAM, THEIR_TEAM):
                self.table.setItemDelegateForColumn(column, faces)
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)

        self.consent = QCheckBox("The app may learn from my drafts in a later version")
        self.consent.setToolTip(
            "Nothing learns from them yet. Your drafts stay on this PC either way.")
        self.consent.setChecked(drafts.may_learn(profile_id))
        self.consent.clicked.connect(self._set_consent)
        self.reopened = False
        self.reopen_button = Button(icon("undo"), "Correct selected")
        self.reopen_button.setToolTip("Open this draft again to correct a step")
        self.reopen_button.clicked.connect(self._reopen)
        self.delete_button = Button(icon("delete"), "Delete selected")
        self.delete_button.clicked.connect(self._ask_delete)
        self.delete_all_button = Button("Delete all")
        self.delete_all_button.clicked.connect(self._ask_delete_all)
        close = Button("Close", objectName="primary")
        close.clicked.connect(self.accept)
        buttons = QHBoxLayout()
        buttons.addWidget(self.consent)
        buttons.addStretch()
        for button in (self.reopen_button, self.delete_button, self.delete_all_button, close):
            button.setAutoDefault(False)  # Enter in a note must not press one of these
            buttons.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(QLabel("My drafts", objectName="dialogTitle"))
        heading.addWidget(self.summary)
        layout.addLayout(heading)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty, 1)
        layout.addLayout(buttons)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.reload()
        close.setFocus()

    def reload(self) -> None:
        self.entries = self._drafts.history(self._profile_id)
        self.controls: dict[int, tuple[QComboBox, QLineEdit]] = {}
        self._unreadable: set[int] = set()
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.entries))
        for row, entry in enumerate(self.entries):
            self._show(row, entry)
        self.table.resizeRowsToContents()
        self.summary.setText(
            f"Ended drafts of this profile: {len(self.entries)}. They are stored only on this PC."
            if self.entries else "Your drafts are stored only on this PC.")
        self.table.setVisible(bool(self.entries))
        self.empty.setVisible(not self.entries)
        self._selection_changed()
        self.delete_all_button.setEnabled(bool(self.entries))

    def showEvent(self, event):
        super().showEvent(event)
        self.table.resizeRowsToContents()  # the widths are only known now
        reveal(self.table if self.entries else self.empty)

    def _team(self, draft: Draft, side: Side) -> str:
        fighting = draft.lineup(side)
        return ", ".join(self._name(hero) + ("" if hero in fighting else " (banned)")
                         for hero in draft.picks(side)) or "No picks"

    def _show(self, row: int, entry: StoredDraft) -> None:
        try:
            draft = Draft.read(entry.record, self._rules)
            teams = {column: [(self._hero(hero), hero not in draft.lineup(side))
                              for hero in draft.picks(side)]
                     for column, side in ((MY_TEAM, Side.MINE), (THEIR_TEAM, Side.THEIRS))}
            texts = [entry.started, (draft.league or "Not set").capitalize(),
                     "Me" if draft.first is Side.MINE else "Opponent",
                     self._team(draft, Side.MINE), self._team(draft, Side.THEIRS)]
        except ValueError:  # still shown, so that it can be deleted
            teams = {}
            self._unreadable.add(entry.id)
            texts = [entry.started, "", "", "This draft cannot be read", ""]
        for column, text in enumerate(texts):
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            item.setData(TeamFaces.TEAM, teams.get(column))
            self.table.setItem(row, column, item)

        result = QComboBox()
        for text, value in (("Not set", None), ("Won", WON), ("Lost", LOST)):
            result.addItem(text, value)
        result.setCurrentIndex(max(result.findData(entry.result), 0))
        result.setAccessibleName(f"Result of the draft of {entry.started}")
        note = QLineEdit(entry.note)
        note.setMaxLength(500)
        note.setAccessibleName(f"Note about the draft of {entry.started}")

        def store() -> None:
            save(self, lambda: self._drafts.describe(
                self._profile_id, entry.id, result.currentData(), note.text().strip()))

        result.currentIndexChanged.connect(store)
        note.editingFinished.connect(store)
        for column, control in ((RESULT, result), (NOTE, note)):
            holder = QWidget()  # keeps the control at its own height in a tall row
            inside = QVBoxLayout(holder)
            inside.setContentsMargins(0, 4, 0, 4)
            inside.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            self.table.setCellWidget(row, column, holder)
        self.controls[entry.id] = result, note

    def _selected(self) -> StoredDraft | None:
        rows = self.table.selectionModel().selectedRows()
        return self.entries[rows[0].row()] if rows else None

    def _selection_changed(self) -> None:
        entry = self._selected()
        self.delete_button.setEnabled(entry is not None)
        self.reopen_button.setEnabled(entry is not None and entry.id not in self._unreadable)

    def _reopen(self) -> None:
        entry = self._selected()
        done = []
        if entry is None or (self._free() and not save(self, lambda: done.append(
                self._drafts.reopen(self._profile_id, entry.id)))):
            return
        if done != [True]:
            QMessageBox.information(
                self, self.windowTitle(),
                "Another draft is still in progress. End it first, then open this one again.")
            return
        self.reopened = True
        self.accept()

    def _set_consent(self, allowed: bool) -> None:
        if not save(self, lambda: self._drafts.set_may_learn(self._profile_id, allowed)):
            self.consent.setChecked(not allowed)

    def _confirmed(self, question: str) -> bool:
        return QMessageBox.question(
            self, self.windowTitle(), f"{question} This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _ask_delete(self) -> None:
        entry = self._selected()
        if entry and self._confirmed(f"Delete the draft of {entry.started}?"):
            save(self, lambda: self._drafts.delete(self._profile_id, entry.id))
            self.reload()

    def _ask_delete_all(self) -> None:
        if self._confirmed(f"Delete all {len(self.entries)} ended drafts of this profile?"):
            save(self, lambda: self._drafts.delete_history(self._profile_id))
            self.reload()
