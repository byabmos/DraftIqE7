"""The player's earlier drafts: result, note, deletion and consent.

The dialog takes the shape of the window it belongs to. Standard: rows. Wide and very wide:
the chosen draft stands beside the rows. Small and portrait: each draft is a card with the
teams one above the other. In every shape the same table holds the drafts, so choosing,
the keys and the buttons work alike.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.db.drafts import LOST, WON, DraftRepository, StoredDraft
from draftiqe7.draft.outcome import answers_in, in_words
from draftiqe7.draft.rules import RuleSet
from draftiqe7.draft.state import Draft, Kind, Side
from draftiqe7.models.hero import Hero
from draftiqe7.ui import icons
from draftiqe7.ui.cards import TeamFaces
from draftiqe7.ui.controls import Button, Empty, colour
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import Form, form_of, row_of
from draftiqe7.ui.motion import reveal
from draftiqe7.ui.pictures import HeroPictures
from draftiqe7.ui.saving import save
from draftiqe7.ui.theme import GAP, LARGE_TEXT, is_large, pick, retidy

HEADERS = ["Started", "League", "First pick", "My team", "Opponent", "Result", "Note"]
STARTED, LEAGUE, FIRST, MY_TEAM, THEIR_TEAM, RESULT, NOTE = range(len(HEADERS))
CARD = len(HEADERS)  # in small and portrait windows the one column in view
TEAM_TITLES = {Side.MINE: ("MY TEAM", "mineTitle"), Side.THEIRS: ("OPPONENT", "theirsTitle")}
RESULT_WORDS = {None: "Result not set", WON: "Won", LOST: "Lost"}
WIDEST, STANDARD_SIZE = 2800, QSize(1080, 520)


def _muted(text: str) -> QLabel:
    label = QLabel(text, objectName="muted")
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class _Face(QWidget):
    """One hero of a team. A banned one is faded and crossed, and says so in words."""

    def __init__(self, pictures: HeroPictures | None, hero: Hero | None, banned: bool,
                 name: str, size: int) -> None:
        super().__init__()
        self._pictures, self._hero, self._banned = pictures, hero, banned
        self.setFixedSize(size, size)
        said = name + (", banned" if banned else "")
        self.setToolTip(said)
        self.setAccessibleName(said)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing
                               | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect())
        if self._hero is not None and self._pictures is not None:
            painter.setOpacity(0.3 if self._banned else 1)
            self._pictures.icon(self._hero).paint(painter, self.rect())
            painter.setOpacity(1)
        if self._banned or self._hero is None:
            middle = box.center()
            half = box.width() * 0.3
            icons.draw(painter, "ban", QRectF(middle - QPointF(half, half),
                                              QSize(int(2 * half), int(2 * half))),
                       colour("danger" if self._banned else "border_strong"), 2)


class _Card(QWidget):
    """One draft as a card: what it was, the teams one above the other, result and note."""

    def __init__(self, facts: str, teams: list[tuple[Side, list, str]], name,
                 pictures: HeroPictures | None, result: QComboBox, note: QLineEdit,
                 size: int) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 10)
        layout.setSpacing(6)
        head = QHBoxLayout()
        self.facts = QLabel(facts)
        self.facts.setTextFormat(Qt.TextFormat.PlainText)
        self.facts.setWordWrap(True)
        self.mark = QLabel("Selected", objectName="caption")
        self.mark.hide()
        head.addWidget(self.facts, 1)
        head.addWidget(self.mark, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(head)
        for side, heroes, words in teams:
            title = QLabel(TEAM_TITLES[side][0], objectName="caption")
            layout.addWidget(title)
            row = QHBoxLayout()
            row.setSpacing(4)
            for hero, banned in heroes:
                row.addWidget(_Face(pictures, hero, banned,
                                    name(hero.id) if hero else "Unknown hero", size))
            row.addStretch()
            if heroes:
                layout.addLayout(row)
            layout.addWidget(_muted(words))
        entry = QHBoxLayout()
        entry.setSpacing(8)
        entry.addWidget(result)
        entry.addWidget(note, 1)
        layout.addLayout(entry)
        retidy(self)

    def height_at(self, width: int) -> int:
        layout = self.layout()
        if layout.hasHeightForWidth():
            return layout.totalHeightForWidth(width)
        return self.sizeHint().height()


class _Chosen(QScrollArea):
    """The chosen draft in full, beside the rows on wide windows."""

    def __init__(self, pictures: HeroPictures | None) -> None:
        super().__init__(widgetResizable=True)
        self._pictures = pictures
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setAccessibleName("The chosen draft")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.side_by_side = False
        self.face = 44
        self.text = ""  # what is written, for tests and screen readers

    def show_draft(self, facts: str, draft: Draft | None, name: Callable[[str], str],
                   hero: Callable[[str], Hero | None], note: str) -> None:
        body = QFrame(objectName="panel")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)
        heading = QLabel("Chosen draft", objectName="heroName")
        layout.addWidget(heading)
        layout.addWidget(_muted(facts))
        said = [facts]
        if draft is not None:
            teams = QBoxLayout(QBoxLayout.Direction.LeftToRight if self.side_by_side
                               else QBoxLayout.Direction.TopToBottom)
            teams.setSpacing(16)
            for side in Side:
                teams.addWidget(self._team(draft, side, name, hero, said), 1,
                                Qt.AlignmentFlag.AlignTop)
            layout.addLayout(teams)
        if note:
            layout.addWidget(QLabel("YOUR NOTE", objectName="caption"))
            layout.addWidget(_muted(note))
            said.append(note)
        layout.addStretch()
        self.text = "\n".join(said)
        self.setAccessibleDescription(self.text)
        retidy(body)
        self.setWidget(body)

    def _team(self, draft: Draft, side: Side, name, hero, said: list[str]) -> QWidget:
        holder = QWidget()
        grid = QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        grid.setColumnStretch(1, 1)
        caption, style = TEAM_TITLES[side]
        title = QLabel(caption.capitalize(), objectName=style)
        grid.addWidget(title, 0, 0, 1, 2)
        said.append(title.text())
        fighting, protected = draft.lineup(side), draft.protected(side)
        row = 1
        for place, hero_id in enumerate(draft.picks(side), 1):
            banned = hero_id not in fighting
            states = [word for on, word in ((hero_id in protected, "protected"),
                                            (banned, "banned")) if on]
            words = f"{place}. {name(hero_id)}" + (f" ({', '.join(states)})" if states else "")
            grid.addWidget(_Face(self._pictures, hero(hero_id), banned, name(hero_id),
                                 self.face), row, 0)
            label = QLabel(words)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            grid.addWidget(label, row, 1)
            said.append(words)
            row += 1
        if not draft.picks(side):
            grid.addWidget(_muted("No picks"), row, 0, 1, 2)
            said.append("No picks")
            row += 1
        pre = ", ".join(name(h) for h in draft.chosen(Kind.PRE_BAN, side)) or "none"
        words = f"Pre-banned: {pre}"
        grid.addWidget(_muted(words), row, 0, 1, 2)
        said.append(words)
        return holder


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
        report: Callable[[int], None] | None = None,
        deleted: Callable[[], None] = lambda: None,
        ask: Callable[[StoredDraft, QWidget], None] | None = None,
    ) -> None:
        """`report`: makes one about the draft with this number. `deleted`: called after any
        were. `ask`: shows the questions about a draft."""
        super().__init__(parent)
        self.setWindowTitle("My drafts")
        self._drafts, self._profile_id = drafts, profile_id
        self._rules, self._name, self._hero = rules, name, hero
        self._pictures = pictures
        self._free = free  # whether no draft is on the screen, saved or not
        self._deleted = deleted
        self.form = Form.STANDARD
        self.entries: list[StoredDraft] = []
        self.controls: dict[int, tuple[QComboBox, QLineEdit]] = {}

        self.summary = QLabel(objectName="muted")
        self.summary.setWordWrap(True)
        self.empty = Empty("history")
        self.empty.say("No drafts yet", "A draft appears here once it has ended.")
        self.table = QTableWidget(0, len(HEADERS) + 1)
        self.table.setAccessibleName("Your drafts")
        self.table.setHorizontalHeaderLabels([*HEADERS, "Draft"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalScrollBar().setSingleStep(30)
        self.faces = None
        if pictures is not None:
            self.faces = TeamFaces(pictures, self)
            for column in (MY_TEAM, THEIR_TEAM):
                self.table.setItemDelegateForColumn(column, self.faces)
        self.chosen = _Chosen(pictures)
        self.chosen.hide()

        self.consent = QCheckBox("The app may learn from my drafts in a later version")
        self.consent.setToolTip(
            "Nothing learns from them yet. Your drafts stay on this PC either way.")
        self.consent.setChecked(drafts.may_learn(profile_id))
        self.consent.clicked.connect(self._set_consent)
        self.reopened = False
        self.reopen_button = Button(icon("undo"), "Correct selected")
        self.reopen_button.setToolTip("Open this draft again to correct a step")
        self.reopen_button.clicked.connect(self._reopen)
        self.report_button = Button(icon("report"), "Report this draft")
        self.report_button.setToolTip("Make a file about this draft: what was suggested, and "
                                      "what you say about it")
        self.report_button.setVisible(report is not None)
        self.report_button.clicked.connect(lambda: report(self._selected().id))
        self.ask_button = Button(icon("question"), "Questions")
        self.ask_button.setToolTip("Say what was good or wrong in this draft")
        self.ask_button.setVisible(ask is not None)
        self.ask_button.clicked.connect(lambda: self._ask(ask))
        self.delete_button = Button(icon("delete"), "Delete selected")
        self.delete_button.clicked.connect(self._ask_delete)
        self.delete_all_button = Button("Delete all")
        self.delete_all_button.clicked.connect(self._ask_delete_all)
        close = Button("Close", objectName="primary")
        close.clicked.connect(self.accept)
        for button in (self.ask_button, self.report_button, self.reopen_button, self.delete_button,
                       self.delete_all_button, close):
            button.setAutoDefault(False)  # Enter in a note must not press one of these
        buttons = row_of(  # as many rows as this window needs
            self.consent, *([self.ask_button] if ask is not None else []),
            *([self.report_button] if report is not None else []), self.reopen_button,
            self.delete_button, self.delete_all_button, close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(QLabel("My drafts", objectName="dialogTitle"))
        heading.addWidget(self.summary)
        layout.addLayout(heading)
        body = QHBoxLayout()
        body.setSpacing(GAP)
        body.addWidget(self.table, 7)
        body.addWidget(self.empty, 7)
        body.addWidget(self.chosen, 3)
        layout.addLayout(body, 1)
        layout.addWidget(buttons)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.resize(self._opening_size(parent))
        self._set_form(form_of(self.width(), self.height()), again=True)
        retidy(self)
        close.setFocus()

    def _opening_size(self, parent) -> QSize:
        """Most of the window it belongs to, so that it has that window's shape."""
        window = parent.window() if parent is not None else None
        if window is None or not window.isVisible():
            return STANDARD_SIZE
        size = window.size() * 0.92
        return QSize(min(size.width(), WIDEST), size.height())

    # Shape

    @property
    def as_cards(self) -> bool:
        return self.form.in_steps  # small and portrait

    def _set_form(self, form: Form, again: bool = False) -> None:
        cards = self.as_cards
        beside = form in (Form.WIDE, Form.VERY_WIDE)
        moved, self.form = form is not self.form, form
        self.chosen.side_by_side = form is Form.VERY_WIDE
        large = is_large(self.width(), self.height())
        if large != bool(self.styleSheet()):
            self.setStyleSheet(LARGE_TEXT if large else "")
            again = True
        if again or cards != self.as_cards:
            self._keep_notes()
            typing = self._in_focus()
            self.reload()
            self._focus_again(typing)
        elif moved:
            self._selection_changed()
        self.chosen.setVisible(beside and bool(self.entries))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        form = form_of(self.width(), self.height())
        large = is_large(self.width(), self.height())
        if form is not self.form or large != bool(self.styleSheet()):
            self._set_form(form)
        self._fit_rows()

    def showEvent(self, event):
        super().showEvent(event)
        self._set_form(form_of(self.width(), self.height()))
        self._fit_rows()  # the widths are only known now
        reveal(self.table if self.entries else self.empty)

    # Rows

    def reload(self) -> None:
        chosen = self._selected()
        self.entries = self._drafts.history(self._profile_id)
        self.controls = {}
        self._drawn: dict[int, tuple[str, Draft | None]] = {}
        self._unreadable: set[int] = set()
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.entries))
        self._fit_columns()
        for row, entry in enumerate(self.entries):
            self._show(row, entry)
        self._fit_rows()
        self.summary.setText(
            f"Ended drafts of this profile: {len(self.entries)}. They are stored only on this PC."
            if self.entries else "Your drafts are stored only on this PC.")
        self.table.setVisible(bool(self.entries))
        self.empty.setVisible(not self.entries)
        self.chosen.setVisible(self.form in (Form.WIDE, Form.VERY_WIDE) and bool(self.entries))
        ids = [entry.id for entry in self.entries]
        if chosen is not None and chosen.id in ids:
            self.table.selectRow(ids.index(chosen.id))
        elif self.form in (Form.WIDE, Form.VERY_WIDE) and ids:
            self.table.selectRow(0)  # the panel beside the rows always shows a draft
        self._selection_changed()
        self.delete_all_button.setEnabled(bool(self.entries))

    def choose(self, draft_id: int) -> None:
        for row, entry in enumerate(self.entries):
            if entry.id == draft_id:
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, STARTED))

    def _fit_columns(self) -> None:
        large = bool(self.styleSheet())
        if self.faces is not None:
            self.faces.enlarge = 1.4 if large else 1.0
        self.chosen.face = 56 if large else pick(44, 36)
        cards = self.as_cards
        header = self.table.horizontalHeader()
        for column in range(len(HEADERS)):
            self.table.setColumnHidden(column, cards)
        self.table.setColumnHidden(CARD, not cards)
        header.setVisible(not cards)
        self.table.setTabKeyNavigation(not cards)  # in a card, Tab goes to its own fields
        if cards:
            header.setSectionResizeMode(CARD, QHeaderView.ResizeMode.Stretch)
            return
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        flexible = [NOTE] if self.faces is not None else [MY_TEAM, THEIR_TEAM, NOTE]
        for column in flexible:
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(RESULT, QHeaderView.ResizeMode.Fixed)
        probe = QComboBox(self.table)
        probe.addItem("Not set")
        probe.ensurePolished()
        self.table.setColumnWidth(RESULT, max(130, probe.sizeHint().width() + 36))
        probe.deleteLater()

    def _fit_rows(self) -> None:
        if not self.as_cards:
            self.table.resizeRowsToContents()
            return
        width = self.table.viewport().width()
        for row in range(self.table.rowCount()):
            card = self.table.cellWidget(row, CARD)
            if card is not None:
                card.ensurePolished()
                self.table.setRowHeight(row, card.height_at(width) + 6)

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
            where = (f"Mock Battle: {draft.mock.room.name}" if draft.mock
                     else (draft.league or "Not set").capitalize())
            texts = [entry.started, where,
                     "Me" if draft.first is Side.MINE else "Opponent",
                     self._team(draft, Side.MINE), self._team(draft, Side.THEIRS)]
            facts = (f"{entry.started} · League: {texts[1]} · First pick: {texts[2]}")
        except ValueError:  # still shown, so that it can be deleted
            draft, teams = None, {}
            self._unreadable.add(entry.id)
            texts = [entry.started, "", "", "This draft cannot be read", ""]
            facts = f"{entry.started} · This draft cannot be read"
        said = in_words(answers_in(entry.record))  # what the player tapped after the battle
        if said:
            facts += f" · {said}"
        self._drawn[entry.id] = facts, draft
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
        note.setCursorPosition(0)  # the note is read from its beginning
        note.setPlaceholderText(said or ("Your note" if self.as_cards else ""))
        note.setToolTip(said)
        note.setAccessibleName(f"Note about the draft of {entry.started}")

        def store() -> None:
            save(self, lambda: self._drafts.describe(
                self._profile_id, entry.id, result.currentData(), note.text().strip()))
            if self.chosen.isVisible() and self._selected() is not None:
                self._selection_changed()

        result.currentIndexChanged.connect(store)
        note.editingFinished.connect(store)
        for control in (result, note):
            control.setProperty("row", row)
            control.installEventFilter(self)  # working on a draft chooses it
        self.controls[entry.id] = result, note
        if self.as_cards:
            item = QTableWidgetItem()
            item.setData(Qt.ItemDataRole.AccessibleTextRole, ". ".join(filter(None, (
                facts, texts[3] and f"My team: {texts[3]}",
                texts[4] and f"Opponent: {texts[4]}"))))
            self.table.setItem(row, CARD, item)
            sides = [(side, teams.get(column, []), texts[column] or "Unknown")
                     for column, side in ((MY_TEAM, Side.MINE), (THEIR_TEAM, Side.THEIRS))]
            size = 56 if self.styleSheet() else pick(44, 36)
            self.table.setCellWidget(row, CARD, _Card(
                facts, sides, self._name, self._pictures, result, note, size))
            return
        for column, control in ((RESULT, result), (NOTE, note)):
            holder = QWidget()  # keeps the control at its own height in a tall row
            inside = QVBoxLayout(holder)
            inside.setContentsMargins(0, 4, 0, 4)
            inside.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
            self.table.setCellWidget(row, column, holder)

    def eventFilter(self, watched, event) -> bool:
        if event.type() == QEvent.Type.FocusIn and watched.property("row") is not None:
            self.table.selectRow(watched.property("row"))
        return super().eventFilter(watched, event)

    def _in_focus(self) -> tuple[int, int] | None:
        """The draft and field that have the keys: (draft id, 0 result or 1 note)."""
        focus = self.focusWidget()
        return next(((entry, place) for entry, fields in self.controls.items()
                     for place, field in enumerate(fields) if field is focus), None)

    def _focus_again(self, typing: tuple[int, int] | None) -> None:
        """After the rows were built anew: the same field, and the chosen draft in view."""
        rows = self.table.selectionModel().selectedRows()
        if rows:
            self.table.scrollTo(rows[0])
        if typing is not None and typing[0] in self.controls:
            self.controls[typing[0]][typing[1]].setFocus()

    def _keep_notes(self) -> None:
        """Before the rows are built anew: a note still being typed is stored."""
        for entry in self.entries:
            if entry.id in self.controls:
                result, note = self.controls[entry.id]
                if note.text().strip() != entry.note:
                    save(self, lambda e=entry, r=result, n=note: self._drafts.describe(
                        self._profile_id, e.id, r.currentData(), n.text().strip()))

    def _selected(self) -> StoredDraft | None:
        rows = self.table.selectionModel().selectedRows()
        return self.entries[rows[0].row()] if rows and rows[0].row() < len(self.entries) else None

    def _selection_changed(self) -> None:
        entry = self._selected()
        self.delete_button.setEnabled(entry is not None)
        readable = entry is not None and entry.id not in self._unreadable
        self.reopen_button.setEnabled(readable)
        self.report_button.setEnabled(readable)
        self.ask_button.setEnabled(readable)
        if self.as_cards:
            for row, each in enumerate(self.entries):
                card = self.table.cellWidget(row, CARD)
                if card is not None:
                    card.mark.setVisible(entry is not None and each.id == entry.id)
        if entry is not None and self.form in (Form.WIDE, Form.VERY_WIDE):
            facts, draft = self._drawn[entry.id]
            result, note = self.controls[entry.id]
            self.chosen.show_draft(
                f"{facts} · {RESULT_WORDS[result.currentData()]}", draft, self._name,
                self._hero, note.text().strip())

    # Actions

    def _ask(self, ask: Callable[[StoredDraft, QWidget], None]) -> None:
        self._keep_notes()
        number = self._selected().id
        self.entries = self._drafts.history(self._profile_id)  # the result may be new
        ask(next(entry for entry in self.entries if entry.id == number), self)
        self.reload()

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
            self._deleted()
            self.reload()

    def _ask_delete_all(self) -> None:
        if self._confirmed(f"Delete all {len(self.entries)} ended drafts of this profile?"):
            save(self, lambda: self._drafts.delete_history(self._profile_id))
            self._deleted()
            self.reload()
