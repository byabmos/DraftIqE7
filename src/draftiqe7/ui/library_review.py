"""The owner's review of the knowledge library, one entry at a time."""

import logging
from collections.abc import Callable, Iterable, Mapping
from datetime import date
from pathlib import Path

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QFontMetricsF, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QBoxLayout,
    QCheckBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from draftiqe7.draft.rules import Trust
from draftiqe7.draft.state import Side
from draftiqe7.knowledge.book import Item, KnowledgeBook
from draftiqe7.knowledge.entries import Confidence, Kind, KnowledgeError, Status
from draftiqe7.knowledge.reviews import Verdict
from draftiqe7.roster import RosterEntry, is_eligible
from draftiqe7.ui.cards import sized
from draftiqe7.ui.controls import Button, Empty, FadeLabel, NoticeArea
from draftiqe7.ui.icons import icon
from draftiqe7.ui.library_parts import (
    CONFIDENCE,
    TRUST,
    Form,
    HeroChip,
    Tag,
    browser,
    counted,
    evidence,
    open_link,
    row_of,
    texts_now,
    wrapped,
)
from draftiqe7.ui.theme import GAP

log = logging.getLogger("draftiqe7")


class ReviewView(QWidget):
    """The owner's review: one entry at a time, everything it stands on in view."""

    changed = Signal(object)  # the KnowledgeBook after a decision or a note
    said = Signal(str)  # worth a short confirmation

    GUIDE = ("Does the claim follow from the skill texts and the sources? Approve it and the "
             "library shows it. Reject it and it is kept as withdrawn. When unsure, take Later. "
             "Every decision is saved at once, you can stop at any time, and Z takes back the "
             "last one.")

    def __init__(self, chip: Callable[[str, Side, Iterable[str]], HeroChip]) -> None:
        super().__init__()
        self._chip = chip
        self.book = KnowledgeBook()
        self.item: Item | None = None
        self._about: str | None = None  # a hero whose entries come first
        self._roster: Mapping[str, RosterEntry] = {}  # entries for the player's heroes follow
        self._low = False  # no room for the guide once the owner knows how it works
        self._made: list[str] = []  # decided since the view was opened; these can be taken back

        self.progress = FadeLabel(14)
        self.progress.setMinimumHeight(28)
        self.guide = wrapped(self.GUIDE, "muted")
        self.export_button = Button("Export decisions", toolTip=(
            "Save your decisions and notes as a file, so that they can become part of the "
            "library in the next version"))
        self.export_button.clicked.connect(self._ask_export)

        self.panel = QFrame(objectName="panel")
        self._heroes = QVBoxLayout()
        self._heroes.setSpacing(6)
        self._holder: QWidget | None = None
        self.claim = wrapped()
        self.claim.setFont(sized(self.font(), 2, True))
        self._tags = QHBoxLayout()
        self._tag_row: QWidget | None = None
        self.notice = NoticeArea()
        self.evidence = browser("Evidence")
        self.texts = browser("Skill texts now")
        for page in (self.evidence, self.texts):
            page.anchorClicked.connect(open_link)
        self._pages = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._pages.setSpacing(GAP)
        for title, page in (("WHAT IT STANDS ON", self.evidence),
                            ("THE SKILLS TODAY", self.texts)):
            side = QVBoxLayout()
            side.setSpacing(4)
            side.addWidget(QLabel(title, objectName="caption"))
            side.addWidget(page, 1)
            self._pages.addLayout(side, 1)
        self.note = QPlainTextEdit(
            placeholderText="Your note (N), for example why you reject it. Esc: done")
        self.note.setAccessibleName("Your note about this entry")
        self.note.setTabChangesFocus(True)
        self.note.setFixedHeight(QFontMetricsF(self.font()).lineSpacing() * 2 + 24)
        self.note.installEventFilter(self)
        self.seen = QCheckBox("Seen working in the game (G)")
        self.seen.setToolTip("Only then is an entry called verified")

        self.approve = Button(icon("done", "on_accent"), "Approve (A)", objectName="primary")
        self.reject = Button(icon("ban"), "Reject (R)")
        self.later = Button(icon("history"), "Later (L)")
        self.undo_button = Button(icon("undo"), "Take back (Z)")
        self.approve.clicked.connect(lambda: self.decide(Verdict.APPROVED))
        self.reject.clicked.connect(lambda: self.decide(Verdict.REJECTED))
        self.later.clicked.connect(lambda: self.decide(Verdict.LATER))
        self.undo_button.clicked.connect(self.undo)
        body = QWidget(objectName="scrollBody")
        area = QScrollArea(widgetResizable=True)  # for low windows; the buttons stay in view
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(body)
        area.setMinimumSize(80, 150)
        outside = QVBoxLayout(self.panel)
        outside.setContentsMargins(1, 1, 1, 1)
        outside.addWidget(area)
        self._area = area
        inside = QVBoxLayout(body)
        inside.setContentsMargins(14, 12, 14, 12)
        inside.setSpacing(8)
        inside.addLayout(self._heroes)
        inside.addWidget(self.claim)
        inside.addLayout(self._tags)
        inside.addWidget(self.notice)
        inside.addLayout(self._pages, 1)
        inside.addWidget(self.note)
        self.actions = row_of(self.approve, self.reject, self.later, self.seen)
        self.empty = Empty("done")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        top = QHBoxLayout()
        top.addWidget(self.progress, 1)
        top.addWidget(self.export_button)
        self._top, self._layout = top, layout
        layout.addLayout(top)
        layout.addWidget(self.guide)
        layout.addWidget(self.panel, 1)
        layout.addWidget(self.empty, 1)
        bottom = QHBoxLayout()
        bottom.addWidget(self.actions, 1)
        bottom.addWidget(self.undo_button, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(bottom)

        for key, action in (("A", lambda: self.decide(Verdict.APPROVED)),
                            ("R", lambda: self.decide(Verdict.REJECTED)),
                            ("L", lambda: self.decide(Verdict.LATER)),
                            ("Z", self.undo), ("Ctrl+Z", self.undo), ("G", self.seen.toggle),
                            ("N", self._write_note)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.setAutoRepeat(False)  # a key held down must not decide about the next one
            shortcut.activated.connect(action)

    def set_roster(self, roster: Mapping[str, RosterEntry]) -> None:
        self._roster = roster
        if not self.isVisible() and not self._made:  # never under the owner's eyes
            self.set_book(self.book)

    def _use(self, item: Item) -> int:
        """How much an entry can do for this player: 0 is most."""
        entry = item.entry
        mine = [self._roster.get(hero) for hero in entry.heroes]
        if all(owned is not None for owned in mine):
            return 0 if all(is_eligible(owned) for owned in mine) else 1
        return 2 if any(hero in self._roster for hero in entry.against) else 3

    def _turn(self, item: Item) -> tuple:
        """What helps this player comes first, the best supported before the weak."""
        return (self._about not in item.entry.named, self.book.put_off(item), self._use(item),
                list(Confidence).index(item.confidence))

    def start(self, book: KnowledgeBook, about: str | None = None) -> None:
        self._about, self._made = about, []
        self.set_book(book)

    def look_again(self, book: KnowledgeBook, entry_id: str) -> None:
        """Begin with one entry, decided about or not. The earlier decision holds until then."""
        self._about, self._made = None, []
        self.set_book(book, stay=entry_id)

    def set_book(self, book: KnowledgeBook, stay: str | None = None) -> None:
        """Show the entry to stay with, or the next one that waits."""
        self.book = book
        queue = sorted(book.to_review(), key=self._turn)
        self.item = (book.get(stay) if stay else None) or next(iter(queue), None)
        self._show(len(queue))

    def _show(self, left: int) -> None:
        item, book = self.item, self.book
        late = sum(book.put_off(waiting) for waiting in book.to_review())
        mine = sum(self._use(waiting) < 2 for waiting in book.to_review())
        self.progress.setText(
            f"{left} to review" + (f", {mine} of them for heroes you own" if mine else "")
            + (f", {late} of them put off" if late else "")
            + (f" · {len(self._made)} done now" if self._made else ""))
        self.undo_button.setEnabled(bool(self._made))
        self.export_button.setEnabled(bool(book.reviews.decisions or book.reviews.notes))
        for widget in (self.panel, self.actions):
            widget.setVisible(item is not None)
        self.guide.setVisible(item is not None and not (self._low and book.reviews.decisions))
        self.empty.setVisible(item is None)
        if item is None:
            self.empty.say("Nothing waits for your review" if book.items
                           else "There are no entries yet",
                           "Export your decisions to make them part of the next version."
                           if book.reviews.decisions else
                           "New proposals and changed entries will appear here.")
            return
        entry = item.entry
        roles = dict(entry.roles)
        rows = [("WHO DOES IT" if entry.kind is Kind.COUNTER else entry.kind.value.upper(),
                 [self._chip(hero, Side.MINE, roles.get(hero, ())) for hero in entry.heroes])]
        if entry.against:
            rows.append(("AGAINST", [self._chip(hero, Side.THEIRS, roles.get(hero, ()))
                                     for hero in entry.against]))
        groups = []
        for caption, chips in rows:
            groups += [QLabel(caption, objectName="caption"), *chips]
        self._holder = self._swap(self._heroes, self._holder, row_of(*groups))
        self.claim.setText(entry.claim)
        words, emblem, tone = TRUST[item.trust]
        if item.status is Status.PROPOSED:
            state = "Proposal, not reviewed", "question", "accent_hover"
        elif item.status is Status.WITHDRAWN:
            state = "Withdrawn", "ban", "danger"
        elif item.check_again:
            state = "Approved, but the game has changed", "report", "accent_hover"
        else:
            state = f"Approved {item.reviewed_on}", "done", "accent"
        self._tag_row = self._swap(self._tags, self._tag_row, row_of(
            Tag(*state), Tag(words, emblem, tone),
            Tag(CONFIDENCE[item.confidence], "balance", "muted"),
            Tag(entry.season, "history", "muted")))
        told = list(item.to_check)
        if item.changed:
            told.insert(0, "You have decided about an earlier version. This one is different: "
                           "see its history below.")
        if item.unknown:
            told.append("Not in the installed hero data: " + ", ".join(item.unknown) + ".")
        if told:
            self.notice.say("\n".join(told), "warning")
        else:
            self.notice.hide()
        self.evidence.setHtml(evidence(item, book, warned=True))
        self.texts.setHtml(texts_now(item, book))
        self.note.setPlainText(item.note)
        self.seen.setChecked(item.trust is Trust.VERIFIED)

    @staticmethod
    def _swap(layout: QLayout, old: QWidget | None, new: QWidget) -> QWidget:
        if old is not None:
            layout.removeWidget(old)
            old.hide()
            old.deleteLater()
        layout.addWidget(new)
        return new

    def _attempt(self, action: Callable[[], object]) -> bool:
        """What could not be saved is said, and the entry stays where it is."""
        try:
            action()
            return True
        except KnowledgeError as error:
            log.warning("A review was not saved: %s", error)
            self.notice.say(f"{error}. Nothing was changed.", "error")
            return False

    def decide(self, verdict: Verdict) -> None:
        item = self.item
        if item is None or not self.keep_note():
            return
        if verdict is Verdict.LATER and not item.waits:  # it was only looked at again
            self.set_book(self.book)
            return
        after: list[KnowledgeBook] = []
        if self._attempt(lambda: after.append(self.book.decide(
                item, verdict, date.today(), seen_in_game=self.seen.isChecked()))):
            self._made.append(item.id)
            self.set_book(after[0])
            self.evidence.setFocus()  # the arrow keys scroll, and the letters decide
            self.changed.emit(self.book)

    def undo(self) -> None:
        if self._made and self._attempt(self.book.reviews.undo):
            self.set_book(self.book.renewed(), stay=self._made.pop())
            self.changed.emit(self.book)

    def _write_note(self) -> None:
        self.note.setFocus()
        self._area.ensureWidgetVisible(self.note)  # in a low window it is below the edge

    def keep_note(self) -> bool:
        """Save the note if it has changed. Called whenever it is left."""
        if self.item is None or self.note.toPlainText().strip() == self.item.note:
            return True
        if not self._attempt(
                lambda: self.book.reviews.set_note(self.item.id, self.note.toPlainText())):
            return False
        self.book = self.book.renewed()
        self.item = self.book.get(self.item.id)
        self.export_button.setEnabled(True)
        self.changed.emit(self.book)
        return True

    def eventFilter(self, watched, event) -> bool:
        if watched is self.note:
            if event.type() == QEvent.Type.FocusOut:
                self.keep_note()
            elif event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self.evidence.setFocus()
                return True
            elif event.type() == QEvent.Type.ShortcutOverride and (
                    event.key() == Qt.Key.Key_Escape):
                event.accept()  # Esc leaves the note, not the review
                return True
        return super().eventFilter(watched, event)

    def _ask_export(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, "Export decisions", "draftiqe7-review.json", "Review decisions (*.json)")
        if name:
            self.export(Path(name))

    def export(self, path: Path) -> None:
        many: list[int] = []
        if self._attempt(lambda: many.append(self.book.reviews.export(path))):
            self.said.emit(f"{counted(many[0], 'decision')} exported")

    def resizeEvent(self, event) -> None:
        """In a narrow window the count is read whole: the export button goes under it."""
        super().resizeEvent(event)
        under = self.window().width() < 861
        if under == (self._top.indexOf(self.export_button) < 0):
            return
        if under:
            self._top.removeWidget(self.export_button)
            self._layout.insertWidget(1, self.export_button, 0, Qt.AlignmentFlag.AlignRight)
        else:
            self._layout.removeWidget(self.export_button)
            self._top.addWidget(self.export_button)
        self.progress.setToolTip(self.progress.text())

    def arrange(self, form: Form) -> None:
        stacked = form is Form.PORTRAIT
        self.progress.setToolTip(self.GUIDE)
        self._low = form is Form.SMALL
        self.guide.setVisible(
            self.item is not None and not (self._low and bool(self.book.reviews.decisions)))
        self._pages.setDirection(QBoxLayout.Direction.TopToBottom if stacked
                                 else QBoxLayout.Direction.LeftToRight)
