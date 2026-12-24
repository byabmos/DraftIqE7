"""Entering a live draft by hand: both teams, bans, corrections and the result."""

import json
import logging
import sqlite3
from dataclasses import replace

from PySide6.QtCore import QAbstractListModel, QEvent, QModelIndex, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QPainter, QRegion, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.catalog import HeroIndex
from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.db.repositories import ProfileRepository
from draftiqe7.draft.choices import (
    Choice,
    Target,
    choices,
    common_reason,
    left_out,
    means_refused,
    next_target,
)
from draftiqe7.draft.report import describe
from draftiqe7.draft.rules import FIRST, RulesError, load_rules
from draftiqe7.draft.state import Action, Draft, DraftError, IllegalAction, Kind, Side
from draftiqe7.models.hero import HeroCatalog
from draftiqe7.ui.art import ArtLoader
from draftiqe7.ui.cards import HeroCard, HeroGrid, HeroTile, Lineup, Spotlight, TurnTrack
from draftiqe7.ui.controls import Button, Empty, FadeLabel, NoticeArea, colour, paint_halo
from draftiqe7.ui.draft_history import DraftHistory
from draftiqe7.ui.icons import icon
from draftiqe7.ui.motion import SLOW, Blend
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save, save_quietly
from draftiqe7.ui.theme import GAP, PAGE, RADIUS

log = logging.getLogger("draftiqe7")

TEAM = {Side.MINE: "My team", Side.THEIRS: "Opponent"}
WHOSE = {Side.MINE: "Your", Side.THEIRS: "Opponent's"}
STEP = {Kind.PRE_BAN: "pre-ban", Kind.PICK: "pick", Kind.FINAL_BAN: "final ban"}
DONE = {Kind.PRE_BAN: "pre-banned", Kind.PICK: "picked", Kind.FINAL_BAN: "banned"}
TEAM_WIDTH = (224, 380)  # least and most
SPOTLIGHT_FROM = 820  # width of the middle at which one hero is shown in full
ARROWS = (Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right)


class _ChoiceModel(QAbstractListModel):
    def __init__(self) -> None:
        super().__init__()
        self.items: list[Choice] = []

    def show(self, items: list[Choice]) -> None:
        self.beginResetModel()
        self.items = items
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        choice = self.items[index.row()]
        if role == HeroTile.HERO:
            return choice.hero
        if role == HeroTile.REMARK:
            return choice.remark
        if role == Qt.ItemDataRole.DisplayRole:
            return choice.hero.name
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return ". ".join(filter(None, (choice.hero.name, choice.remark)))
        return None


class DraftPage(QWidget):
    kept = Signal(str)  # something worth a short confirmation

    def __init__(
        self,
        profiles: ProfileRepository,
        drafts: DraftRepository,
        catalog: HeroCatalog,
        pictures: HeroPictures,
        art: ArtLoader,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._profiles = profiles
        self._drafts = drafts
        self._heroes = {hero.id: hero for hero in catalog.heroes}
        self._index = HeroIndex(catalog)
        self._pictures, self._art = pictures, art
        self._known_rules = load_rules()
        self._rules = list(self._known_rules.values())[-1]  # the newest
        self._profile_id: int | None = None
        self._roster: dict = {}
        self._include_built = False
        self._chosen: Target | None = None  # a place the player clicked
        self.draft = Draft(self._rules, Side.MINE)

        # Top bar
        self.first = {side: Button(text, checkable=True)
                      for side, text in ((Side.MINE, "Me"), (Side.THEIRS, "Opponent"))}
        group = QButtonGroup(self)
        for side, button in self.first.items():
            group.addButton(button)
            button.setAccessibleName(f"First pick: {button.text()}")
            button.clicked.connect(lambda _=False, s=side: self.set_first(s))
        self.league = QComboBox()
        self.league.setAccessibleName("League")
        self.league.addItem("League not set", None)
        for league in self._rules.leagues:
            self.league.addItem(league.capitalize(), league)
        self.league.currentIndexChanged.connect(self._set_league)
        self.step = FadeLabel(15)
        self.step.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.track = TurnTrack()
        self.undo_button = Button(
            icon("undo"), "Undo", toolTip="Take back the last step (Ctrl+Z)")
        self.undo_button.clicked.connect(self.undo)
        self.redo_button = Button(icon("redo"), "Redo", toolTip="Put it back (Ctrl+Y)")
        self.redo_button.clicked.connect(self.redo)
        self.end_button = Button(
            icon("finish"), "End draft", toolTip="Keep this draft and start a new one")
        self.end_button.clicked.connect(self.end_draft)
        self.history_button = Button(
            icon("history"), "My drafts", toolTip="Earlier drafts, their results and your notes")
        self.history_button.clicked.connect(self.open_history)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addWidget(QLabel("FIRST PICK", objectName="caption"))
        for button in self.first.values():
            bar.addWidget(button)
        bar.addWidget(self.league)
        turn = QVBoxLayout()
        turn.setSpacing(3)
        turn.addWidget(self.step)
        turn.addWidget(self.track)
        bar.addLayout(turn, 1)
        for button in (self.undo_button, self.redo_button, self.end_button, self.history_button):
            bar.addWidget(button)
        self._labelled = {}
        for button in (self.undo_button, self.redo_button, self.end_button, self.history_button):
            self._labelled[button] = button.text()
            button.setAccessibleName(button.text())
            button.setMinimumWidth(38)  # narrow windows show only the icon

        # Centre
        self.where = FadeLabel(13)
        self.where.setMinimumHeight(self.where.sizeHint().height() + 8)
        self.remove_button = Button(icon("delete"), "Remove it")
        self.remove_button.clicked.connect(self.remove_step)
        self.cancel_button = Button("Cancel")
        self.cancel_button.clicked.connect(self.follow_rules)
        self.skip_button = Button("Go to the picks")
        self.skip_button.clicked.connect(self.skip_pre_bans)
        top = QHBoxLayout()
        top.addWidget(self.where, 1)
        for button in (self.skip_button, self.remove_button, self.cancel_button):
            top.addWidget(button)
        self.search = QLineEdit(
            placeholderText="Type a hero name, press Enter", objectName="search")
        self.search.addAction(icon("search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Hero name")
        self.search.textChanged.connect(self._show_choices)
        self.search.installEventFilter(self)
        self.model = _ChoiceModel()
        self.grid = HeroGrid(pictures, art)
        self.grid.setAccessibleName("Heroes to choose from")
        self.grid.setModel(self.model)
        self.empty = Empty("search")
        self.empty.hide()
        self.refused = QLabel(objectName="muted")  # why a hero with the typed name is not listed
        self.refused.setWordWrap(True)
        self.refused.hide()
        self.spotlight = Spotlight(pictures, art)
        # Waits for a pause in typing, so that heroes only typed past are not loaded.
        self._pause = QTimer(self, singleShot=True, interval=150)
        self._pause.timeout.connect(self._show_spotlight)
        self.grid.selectionModel().currentChanged.connect(lambda *_: self._pause.start())
        self.lineup = Lineup(pictures, art)
        self.grid.clicked.connect(self._enter_index)
        self.grid.activated.connect(self._enter_index)
        self._entering = False
        self.message = NoticeArea()
        self.message.hide()
        self.advice = QLabel(objectName="muted")
        self.advice.setText(
            "No suggestions yet: this version records the draft and checks its rules.")
        self.advice.setWordWrap(True)

        self.result_row = QWidget()
        result = QHBoxLayout(self.result_row)
        result.setContentsMargins(0, 0, 0, 0)
        result.addWidget(QLabel("How did the battle go?"))
        self.results = {value: Button(text, checkable=True)
                        for value, text in ((WON, "Won"), (LOST, "Lost"))}
        for value, button in self.results.items():
            button.clicked.connect(lambda checked, v=value: self._set_result(v if checked else None))
            result.addWidget(button)
        self.note = QLineEdit(placeholderText="Your note, if you like")
        self.note.setMaxLength(500)
        self.note.setAccessibleName("Note about this draft")
        self.note.editingFinished.connect(self._keep)
        result.addWidget(self.note, 1)

        self.centre = QFrame(objectName="panel")
        middle = QVBoxLayout(self.centre)
        middle.setContentsMargins(14, 10, 14, 10)
        middle.setSpacing(8)
        middle.addLayout(top)
        choosing = QHBoxLayout()
        choosing.setSpacing(GAP)
        finding = QVBoxLayout()
        finding.setSpacing(8)
        finding.addWidget(self.search)
        finding.addWidget(self.refused)
        finding.addWidget(self.grid, 1)
        finding.addWidget(self.empty, 1)
        choosing.addLayout(finding, 1)
        choosing.addWidget(self.spotlight)
        middle.addLayout(choosing, 1)
        middle.addWidget(self.lineup, 1)
        middle.addWidget(self.message)
        middle.addWidget(self.result_row)
        middle.addWidget(self.advice)

        # Teams
        self.slots: dict[tuple[Kind, Side, int], HeroCard] = {}
        self._pre_ban_rows: dict[Side, QHBoxLayout] = {}
        body = QHBoxLayout()
        body.setSpacing(GAP)
        # The teams grow with the window, but the list keeps most of the room.
        self._panels = {side: self._team(side) for side in Side}
        body.addWidget(self._panels[Side.MINE], 23)
        body.addWidget(self.centre, 54)
        body.addWidget(self._panels[Side.THEIRS], 23)
        # Light behind the team whose turn it is.
        self._light = {side: Blend(self, self._redraw_edges, ms=SLOW) for side in Side}

        self.rules_line = QLabel(objectName="muted")
        self.rules_line.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE)
        layout.setSpacing(GAP)
        layout.addLayout(bar)
        layout.addLayout(body, 1)
        layout.addWidget(self.rules_line)

        for keys, action in ((QKeySequence.StandardKey.Undo, self.undo),
                             (QKeySequence.StandardKey.Redo, self.redo)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

    def _team(self, side: Side) -> QFrame:
        frame = QFrame(objectName=side.value)
        frame.setMinimumWidth(TEAM_WIDTH[0])
        frame.setMaximumWidth(TEAM_WIDTH[1])
        inside = QWidget(objectName="scrollBody")
        area = QScrollArea(widgetResizable=True)  # for low screens
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(inside)
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.addWidget(area)
        column = QVBoxLayout(inside)
        column.setContentsMargins(10, 6, 10, 8)
        column.setSpacing(5)
        column.addWidget(QLabel(TEAM[side], objectName=f"{side.value}Title"))
        column.addWidget(QLabel("PRE-BANS", objectName="caption"))
        self._pre_ban_rows[side] = QHBoxLayout()
        self._pre_ban_rows[side].setSpacing(6)
        column.addLayout(self._pre_ban_rows[side])
        column.addWidget(QLabel("PICKS", objectName="caption"))
        for number in range(self._rules.team_size):
            column.addWidget(self._add_slot(Kind.PICK, side, number), 1)
        column.addWidget(QLabel("FINAL BAN", objectName="caption"))
        column.addWidget(self._add_slot(Kind.FINAL_BAN, side, 0))
        column.addStretch()
        for label in inside.findChildren(QLabel):
            label.setFixedHeight(label.sizeHint().height())
        return frame

    def _add_slot(self, kind: Kind, side: Side, number: int) -> HeroCard:
        slot = HeroCard(side, self._pictures, self._art,
                        number + 1 if kind is Kind.PICK else None)
        slot.clicked.connect(lambda _=False: self.choose_slot(kind, side, number))
        self.slots[kind, side, number] = slot
        return slot

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for button, text in self._labelled.items():
            button.setText(text if self.width() >= 1130 else "")
        self._fit_spotlight()

    def _redraw_edges(self) -> None:
        """Only the strips around the two teams, not the whole page."""
        for panel in self._panels.values():
            box, reach = panel.geometry(), 12
            outer = box.adjusted(-reach, -reach, reach, reach)
            self.update(QRegion(outer).subtracted(QRegion(box)))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for panel in (*self._panels.values(), self.centre):
            paint_halo(painter, QRectF(panel.geometry()).translated(0, 2), RADIUS,
                       colour("black"), 0.4)
        for side, ink in ((Side.MINE, "accent"), (Side.THEIRS, "secondary")):
            paint_halo(painter, QRectF(self._panels[side].geometry()), RADIUS, colour(ink),
                       0.42 * self._light[side].value, 11)

    def _fit_spotlight(self) -> None:
        team = max(TEAM_WIDTH[0], min(TEAM_WIDTH[1], round(self.width() * 0.23)))
        middle = self.width() - 2 * team - 2 * GAP
        self.spotlight.setVisible(self.target is not None and middle >= SPOTLIGHT_FROM)

    # Profile and roster

    def load(self, profile_id: int):
        """Read everything this screen shows for a profile."""
        return (self._profiles.get(profile_id), self._profiles.roster(profile_id),
                self._drafts.running(profile_id))

    def show_profile(self, profile_id: int, loaded=None) -> None:
        profile, roster, running = loaded or self.load(profile_id)
        self._profile_id = profile_id
        self._roster, self._include_built = roster, profile.include_built
        self._chosen = None
        self.draft = self._open(running)
        self._show_result(running.result if running else None, running.note if running else "")
        self.search.clear()
        self.refresh()

    def _open(self, running: StoredDraft | None) -> Draft:
        if running is not None:
            try:
                return Draft.from_dict(json.loads(running.record), self._known_rules)
            except (ValueError, RulesError):
                # Kept in the history rather than overwritten by the next draft.
                log.warning("The draft in progress could not be opened", exc_info=True)
                save_quietly(lambda: self._drafts.end(self._profile_id))
        return self._new_draft()

    def _new_draft(self) -> Draft:
        league = None
        try:
            for stored in self._drafts.history(self._profile_id)[:1]:
                league = json.loads(stored.record)["league"]
            return Draft(self._rules, Side.MINE, league)
        except (sqlite3.Error, ValueError, KeyError, TypeError):  # only a convenience
            return Draft(self._rules, Side.MINE)

    def roster_changed(self) -> None:
        try:
            profile = self._profiles.get(self._profile_id)
            self._roster = self._profiles.roster(self._profile_id)
            self._include_built = profile.include_built
        except sqlite3.Error:
            log.warning("Could not reread the roster", exc_info=True)
        self._show_choices()

    # Steps

    @property
    def target(self) -> Target | None:
        return self._chosen or next_target(self.draft)

    def _change(self, draft: Draft) -> None:
        self.draft = draft
        self._chosen = None
        self.search.clear()
        self._keep()
        self.refresh()

    def _attempt(self, change) -> bool:
        """Make a change, or say why it is not possible and leave everything as it is."""
        try:
            draft = change()
        except (IllegalAction, DraftError) as error:
            self.message.say(str(error), "error")
            return False
        self._change(draft)
        return True

    def enter(self, hero_id: str) -> bool:
        target = self.target
        if target is None:
            return False
        if target.place is not None:
            return self._attempt(lambda: self.draft.correct(target.place, hero_id))
        return self._attempt(
            lambda: self.draft.add(Action(target.kind, target.side, hero_id)))

    def _enter_index(self, index: QModelIndex) -> None:
        # One click can arrive as both "clicked" and "activated".
        if index.isValid() and not self._entering:
            self._entering = True
            try:
                self.enter(self.model.items[index.row()].hero.id)
            finally:
                self._entering = False
            self.search.setFocus()

    def undo(self) -> None:
        self._change(self.draft.undo())

    def redo(self) -> None:
        self._change(self.draft.redo())

    def remove_step(self) -> None:
        if self._chosen is not None and self._chosen.place is not None:
            self._attempt(lambda: self.draft.remove(self._chosen.place))

    def set_first(self, side: Side) -> None:
        if side is not self.draft.first:
            self._change(self.draft.swap_first())

    def _set_league(self) -> None:
        self._attempt(lambda: replace(self.draft, league=self.league.currentData()))

    def choose_slot(self, kind: Kind, side: Side, number: int) -> None:
        """Enter the next hero here instead, or correct the one that is here."""
        places = [n for n, a in enumerate(self.draft.actions) if a.kind is kind and a.side is side]
        self._chosen = Target(kind, side, places[number] if number < len(places) else None)
        self.search.clear()
        self.refresh()
        self.search.setFocus()

    def skip_pre_bans(self) -> None:
        side = self.draft.first
        self.choose_slot(Kind.PICK, side, len(self.draft.picks(side)))

    def follow_rules(self) -> None:
        self._chosen = None
        self.search.clear()
        self.refresh()
        self.search.setFocus()

    # Keeping it

    def _result(self) -> str | None:
        return next((value for value, button in self.results.items() if button.isChecked()), None)

    def _show_result(self, result: str | None, note: str) -> None:
        for value, button in self.results.items():
            button.setChecked(value == result)
        self.note.setText(note)

    def _set_result(self, result: str | None) -> None:
        self._show_result(result, self.note.text())
        self._keep()

    def _keep(self) -> None:
        """Every step is stored, so a crash or a restart loses nothing."""
        if self._profile_id is None:
            return
        if self.draft.actions:
            record = json.dumps(self.draft.to_dict())
            save_quietly(lambda: self._drafts.keep(
                self._profile_id, record, self._result(), self.note.text().strip()))
        else:
            self._show_result(None, "")
            save_quietly(lambda: self._drafts.discard(self._profile_id))

    def end_draft(self) -> None:
        if not self.draft.finished and self.draft.actions:
            answer = QMessageBox.question(
                self, "End draft",
                "This draft is not finished. End it and start a new one?\n\n"
                "It stays in My drafts, but cannot be continued.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
        if self.draft.actions:
            record, result, note = (
                json.dumps(self.draft.to_dict()), self._result(), self.note.text().strip())

            def store() -> None:
                self._drafts.keep(self._profile_id, record, result, note)
                self._drafts.end(self._profile_id)

            if not save(self, store):
                return  # nothing is lost: it is still on the screen
            self.kept.emit("Draft kept in My drafts")
        self._show_result(None, "")
        self._change(self._new_draft())
        self.search.setFocus()

    def open_history(self) -> None:
        self.history_dialog().exec()

    def history_dialog(self) -> DraftHistory:
        return DraftHistory(self._drafts, self._profile_id, self._known_rules, self._name, self,
                            self._heroes.get, self._pictures)

    def report_text(self) -> str:
        """The draft on the screen for a problem report, or else the last one."""
        draft = self.draft
        try:
            if not draft.actions and self._profile_id is not None:
                for stored in self._drafts.history(self._profile_id)[:1]:
                    draft = Draft.from_dict(json.loads(stored.record), self._known_rules)
            return describe(draft, self._name) if draft.actions else ""
        except (sqlite3.Error, ValueError) as error:
            return f"The last draft could not be read ({type(error).__name__}).\n"

    # Showing it

    def _name(self, hero_id: str) -> str:
        hero = self._heroes.get(hero_id)
        return hero.name if hero else f"Unknown hero ({hero_id})"

    def refresh(self) -> None:
        draft, target = self.draft, self.target
        turn = draft.turn()
        for side, button in self.first.items():
            button.setChecked(side is draft.first)
        self.league.blockSignals(True)
        self.league.setCurrentIndex(max(self.league.findData(draft.league), 0))
        self.league.blockSignals(False)
        self.undo_button.setEnabled(bool(draft.actions))
        self.redo_button.setEnabled(bool(draft.undone))
        self.end_button.setEnabled(bool(draft.actions))
        self.step.setText(self._step_text())
        now = turn.side if turn else None
        for side, light in self._light.items():
            light.to(side is now)
        self.step.set_ink({Side.MINE: "accent_hover", Side.THEIRS: "opponent"}.get(now, "text"))

        self._fit_pre_bans()
        for (kind, side, number), slot in self.slots.items():
            self._show_slot(slot, kind, side, number, target)

        correcting = self._chosen is not None and self._chosen.place is not None
        self.remove_button.setVisible(correcting)
        self.cancel_button.setVisible(self._chosen is not None)
        self.skip_button.setVisible(
            self._chosen is None and turn is not None and turn.kind is Kind.PRE_BAN)
        self.where.setText(self._where_text(target))
        self.search.setVisible(target is not None)
        self._fit_spotlight()
        if target is None:
            self.grid.hide()  # never beside the line-ups, which would push the window taller
        self.lineup.setVisible(target is None)
        if target is None:
            self.lineup.show_teams(*(
                [(self._heroes.get(hero), self._name(hero)) for hero in draft.lineup(side)]
                for side in Side))
        self._show_track()
        self.result_row.setVisible(draft.finished)
        confirmed = {rule.enforced for rule in draft.rules.rules.values()
                     if rule.value is not None}
        self.rules_line.setText(
            f"Draft rules of {draft.rules.version}. "
            + ("Confirmed in the game: a step against them is refused." if confirmed == {True}
               else "Not confirmed in the game yet: a step against them is marked, not refused."
               if confirmed == {False}
               else "A step against a rule confirmed in the game is refused; "
                    "against the others it is only marked."))
        self._show_choices()

    def _step_text(self) -> str:
        turn = self.draft.turn()
        if turn is None:
            return "Draft finished"
        if turn.side is None:
            return {Kind.PRE_BAN: "Pre-bans", Kind.FINAL_BAN: "Final bans"}[turn.kind]
        many = f"{turn.left} {STEP[turn.kind]}s" if turn.left > 1 else f"1 {STEP[turn.kind]}"
        return f"{WHOSE[turn.side]} turn: {many}"

    def _where_text(self, target: Target | None) -> str:
        if target is None:
            return "Final line-ups"
        what = f"{WHOSE[target.side]} {STEP[target.kind]}"
        if target.place is not None:
            return f"Change {what.lower()}: {self._name(self.draft.actions[target.place].hero)}"
        if target.kind is Kind.PICK:
            what += f" {len(self.draft.picks(target.side)) + 1}"
        return what

    def _fit_pre_bans(self) -> None:
        """As many places as the rules give, or more if more were entered."""
        allowed = self.draft.rules.pre_bans(self.draft.league).value or 0
        for side, row in self._pre_ban_rows.items():
            wanted = max(allowed, len(self.draft.chosen(Kind.PRE_BAN, side)), 1)
            present = [key for key in self.slots if key[0] is Kind.PRE_BAN and key[1] is side]
            for number in range(len(present), wanted):
                row.addWidget(self._add_slot(Kind.PRE_BAN, side, number))
            for key in present[wanted:]:
                slot = self.slots.pop(key)
                row.removeWidget(slot)
                slot.hide()
                slot.deleteLater()

    def _show_track(self) -> None:
        """One mark per pick, in the order of the rules."""
        left = {side: len(self.draft.picks(side)) for side in Side}
        sides, done = [], []
        for who in self.draft.rules.order:
            side = self.draft.first if who == FIRST else self.draft.first.other
            sides.append(side)
            done.append(left[side] > 0)
            left[side] -= 1
        turn = self.draft.turn()
        now = done.index(False) if turn and turn.kind is Kind.PICK and False in done else None
        self.track.show_order(sides, done, now)

    def _show_slot(self, slot: HeroCard, kind: Kind, side: Side, number: int,
                   target: Target | None) -> None:
        heroes = self.draft.chosen(kind, side)
        hero_id = heroes[number] if number < len(heroes) else None
        what = f"{WHOSE[side]} {STEP[kind]}"
        if kind is not Kind.FINAL_BAN:
            what += f" {number + 1}"
        pick = kind is Kind.PICK
        slot.show_step(
            what, self._heroes.get(hero_id), "" if hero_id is None else self._name(hero_id),
            banned=pick and hero_id in self.draft.chosen(Kind.FINAL_BAN, side.other),
            protected=pick and number + 1 in (self.draft.rules["protected_picks"].value or []))
        here = False
        if target is not None and target.kind is kind and target.side is side:
            if target.place is None:
                here = number == len(heroes)
            else:
                here = hero_id == self.draft.actions[target.place].hero
        slot.setChecked(here)

    def _show_problems(self) -> None:
        """Steps that break a rule stay marked until they are corrected. All are listed."""
        newest_first = sorted(self.draft.problems(), key=lambda entry: -entry[0])
        found = [f"{self._name(self.draft.actions[place].hero)}: {problem.message}"
                 for place, problem in newest_first]
        if len(found) > 1:
            found.insert(0, f"{len(found)} violations, newest first:")
        if found:
            self.message.say("\n".join(found), "warning")
        else:
            self.message.hide()

    def _show_choices(self) -> None:
        self.model.show(choices(
            self.draft, self.target, self._index, self.search.text(), self._roster,
            self._include_built))
        typed = self.search.text().strip()
        choosing, some = self.target is not None, bool(self.model.items)
        self.grid.set_large(
            choosing and self.target.kind is Kind.FINAL_BAN and self.target.place is None)
        refused = left_out(self.draft, self.target, self._index, typed) if typed or not some else []
        self.refused.setText(self._why(refused, 2) if some else "")
        self.refused.setVisible(bool(self.refused.text()))
        if refused and not typed:
            self.empty.say("No hero can be entered here now", common_reason(refused))
        elif refused:
            who = refused[0].hero.name if len(refused) == 1 else "These heroes"
            self.empty.say(
                f"{who} cannot be {DONE[self.target.kind]}",
                refused[0].remark if len(refused) == 1 else self._why(refused, 3))
        elif typed:
            self.empty.say(f"No hero fits “{typed}”", "Check the spelling, or press Esc to clear it.")
        else:
            self.empty.say("No heroes to choose from", "Use Import hero data to add them.")
        self.grid.setVisible(choosing and some)
        self.empty.setVisible(choosing and not some)
        self._show_problems()
        # Nothing is preselected before a name is typed, so that pressing Enter once
        # too often cannot enter a hero, nor when the name means a hero who is refused.
        if typed and self.model.items and not means_refused(self.model.items, refused):
            self.grid.setCurrentIndex(self.model.index(0))
        self.grid.scrollToTop()
        self._pause.start()

    @staticmethod
    def _why(refused: list[Choice], most: int) -> str:
        lines = [f"{choice.hero.name}: {choice.remark}" for choice in refused[:most]]
        if len(refused) > most:
            lines.append(f"And {len(refused) - most} more. Type more of the name.")
        return "\n".join(lines)

    def _show_spotlight(self) -> None:
        """The marked hero, or else the one entered last."""
        index = self.grid.currentIndex()
        if index.isValid():
            choice = self.model.items[index.row()]
            self.spotlight.show_hero(choice.hero, choice.remark)
        else:
            last = self.draft.actions[-1].hero if self.draft.actions else None
            self.spotlight.show_hero(self._heroes.get(last))

    def eventFilter(self, watched, event):
        """Everything can be done from the search field without the mouse."""
        if watched is self.search and event.type() == QEvent.Type.KeyPress:
            if event.matches(QKeySequence.StandardKey.Undo):
                self.undo()
            elif event.matches(QKeySequence.StandardKey.Redo):
                self.redo()
            elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._enter_index(self.grid.currentIndex())
            elif event.key() in ARROWS and not event.modifiers() & (
                    Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier):
                self.grid.event(event)
            elif event.key() == Qt.Key.Key_Escape:
                if self.search.text():
                    self.search.clear()
                else:
                    self.follow_rules()
            else:
                return super().eventFilter(watched, event)
            return True
        return super().eventFilter(watched, event)

    def hideEvent(self, event):
        super().hideEvent(event)
        if self.draft.actions:  # closing may save, for example a note, but never delete
            self._keep()

    def showEvent(self, event):
        super().showEvent(event)
        self.search.setFocus()
